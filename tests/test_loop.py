from types import SimpleNamespace

import pytest

from agent import llm, loop, tools
from agent.loop import MAX_ITERATIONS, run_agent
from agent.registry import REGISTRY
from agent.scripted_llm import approval_llm, final_message, stuck_llm, tool_call_message, zoho_llm


@pytest.fixture(autouse=True)
def empty_outbox(monkeypatch):
    monkeypatch.setattr(tools, "sent_emails", [])


def quiet(text):
    pass


def scripted(*replies):
    seen = []

    def fake_llm(messages, tool_schemas):
        seen.append([dict(message) for message in messages])
        return replies[len(seen) - 1]

    fake_llm.seen = seen
    return fake_llm


def test_zoho_task_ends_with_the_final_answer(capsys):
    result = run_agent(loop.TASKS["zoho"], llm=zoho_llm)
    assert result["status"] == "final_answer"
    assert result["answer"] == "15% of Zoho's employees is 2700."
    assert [step["action"] for step in result["steps"]] == ["search_company('Zoho')", "calculate('18000*0.15')"]
    assert result["steps"][0]["observation"]["result"]["employees"] == 18000
    assert result["steps"][1]["observation"]["result"]["result"] == 2700
    assert result["iterations"] == 3

    output = capsys.readouterr().out
    for line in ["Step 1", "  Thought: I need the employee count of Zoho first.", "  Action: search_company('Zoho')",
                 "  Observation: 2700", "Final answer: 15% of Zoho's employees is 2700."]:
        assert line in output


def test_a_task_that_cannot_finish_stops_at_the_limit():
    result = run_agent(loop.TASKS["stuck"], llm=stuck_llm, show=quiet)
    assert result["status"] == "max_iterations"
    assert result["iterations"] == MAX_ITERATIONS == 8
    assert len(result["steps"]) == 8
    assert result["answer"] is None


def test_the_limit_can_be_changed():
    result = run_agent("never ends", llm=stuck_llm, max_iterations=3, show=quiet)
    assert (result["status"], result["iterations"], len(result["steps"])) == ("max_iterations", 3, 3)


def test_approval_required_is_a_terminal_signal_and_nothing_is_sent():
    result = run_agent(loop.TASKS["approval"], llm=approval_llm, show=quiet)
    assert result["status"] == "terminal_signal"
    assert "approval required" in result["reason"]
    assert result["steps"][-1]["observation"]["needs_approval"] is True
    assert tools.sent_emails == []


def test_a_tool_can_send_a_terminal_signal(monkeypatch):
    monkeypatch.setitem(REGISTRY, "stop_now", {
        "fn": lambda: {"terminal": True, "message": "the user cancelled"}, "requires_approval": False,
        "schema": {"description": "Stop", "parameters": {"type": "object", "properties": {}, "required": []}}})
    fake = scripted(tool_call_message("Stop.", "stop_now", {}), final_message("never reached"))
    result = run_agent("task", llm=fake, show=quiet)
    assert result["status"] == "terminal_signal"
    assert len(fake.seen) == 1


def test_bad_tool_calls_go_back_to_the_llm_instead_of_crashing():
    bad_json = SimpleNamespace(content="Try.", tool_calls=[
        SimpleNamespace(id="call-2", function=SimpleNamespace(name="calculate", arguments="{not json"))])
    fake = scripted(tool_call_message("Delete.", "delete_all", {}), bad_json, final_message("I could not do it."))
    result = run_agent("task", llm=fake, show=quiet)

    assert result["status"] == "final_answer"
    assert result["steps"][0]["observation"]["error"] == "unknown tool"
    assert result["steps"][1]["observation"]["error"] == "arguments for calculate are not valid JSON"
    assert result["steps"][1]["action"] == "calculate({not json)"
    last_messages = fake.seen[2]
    assert last_messages[-1]["role"] == "tool"
    assert "not valid JSON" in last_messages[-1]["content"]


def test_each_observation_is_appended_with_its_tool_call_id():
    fake = scripted(tool_call_message("Weather.", "get_weather", {"city": "Delhi"}, 7), final_message("19°C."))
    run_agent("weather in Delhi", llm=fake, show=quiet)
    messages = fake.seen[1]
    assert [message["role"] for message in messages] == ["system", "user", "assistant", "tool"]
    assert messages[2]["tool_calls"][0]["id"] == messages[3]["tool_call_id"] == "call-7"
    assert '"temperature_c": 19' in messages[3]["content"]


def test_two_tool_calls_in_one_reply_are_both_run():
    calls = [SimpleNamespace(id=f"call-{number}", function=SimpleNamespace(name="get_weather", arguments=arguments))
             for number, arguments in [(1, '{"city": "Delhi"}'), (2, '{"city": "Mumbai"}')]]
    fake = scripted(SimpleNamespace(content="Both cities.", tool_calls=calls), final_message("Done."))
    result = run_agent("two cities", llm=fake, show=quiet)
    assert [step["action"] for step in result["steps"]] == ["get_weather('Delhi')", "get_weather('Mumbai')"]
    assert result["iterations"] == 2


def test_the_llm_gets_the_4_tool_schemas():
    received = []
    run_agent("hi", llm=lambda messages, schemas: received.append(schemas) or final_message("Hello."), show=quiet)
    assert [schema["function"]["name"] for schema in received[0]] == list(REGISTRY)


@pytest.mark.parametrize("message, thought", [
    (SimpleNamespace(content="I will search. Then calculate.", tool_calls=[]), "I will search"),
    (SimpleNamespace(content=None, reasoning="Need the count first. More text.", tool_calls=[]), "Need the count first"),
    (SimpleNamespace(content="", tool_calls=[]), "(no thought given)"),
])
def test_get_thought(message, thought):
    assert loop.get_thought(message) == thought


def test_an_empty_final_reply_is_marked():
    result = run_agent("task", llm=scripted(final_message("  ")), show=quiet)
    assert result["answer"] == "(empty answer)"


def test_offline_demo_prints_the_expected_summary(capsys):
    results = loop.main(["--offline"])
    assert [result["status"] for result in results.values()] == ["final_answer", "max_iterations", "terminal_signal"]
    output = capsys.readouterr().out
    assert "Step 2: Action calculate('18000*0.15') -> 2700" in output
    assert "Final answer: 15% of Zoho's employees is 2700." in output
    assert "Stopped safely: reached MAX_ITERATIONS (8) without a final answer." in output


def test_main_reports_a_failed_llm_call(monkeypatch, capsys):
    def broken_chat(messages, schemas):
        raise RuntimeError("401 invalid api key")

    monkeypatch.setattr(llm, "chat", broken_chat)
    assert loop.main(["zoho"]) is None
    assert "Check OPENAI_API_KEY in .env, or run with --offline." in capsys.readouterr().out
    assert loop.main(["nope"]) is None


def test_chat_sends_the_tools_to_the_model(monkeypatch):
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=final_message("ok"))])

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)
    assert llm.chat([{"role": "user", "content": "hi"}], ["schema"]).content == "ok"
    assert sent["model"] == llm.MODEL
    assert sent["tools"] == ["schema"]
    assert sent["temperature"] == 0
