from types import SimpleNamespace

from agent import llm, loop, tools
from agent.loop import MAX_ITERATIONS, run_agent, stubborn_llm
from tests.fake_llm import answer_reply, email_llm, tool_reply, zoho_llm


def test_zoho_task_gives_the_final_answer(capsys):
    result = run_agent(loop.TASKS["zoho"], llm=zoho_llm)
    assert result["stop"] == "final answer"
    assert result["answer"] == "15% of Zoho's employees is 2700."
    assert result["steps"][0]["action"] == "search_company('Zoho')"
    assert result["steps"][1]["action"] == "calculate('18000*0.15')"

    output = capsys.readouterr().out
    assert "  Thought: I need Zoho's employee count first." in output
    assert "  Action: calculate('18000*0.15')" in output
    assert "  Observation: 2700" in output


def test_a_task_that_cannot_finish_stops_at_the_limit():
    result = run_agent(loop.TASKS["impossible"], llm=stubborn_llm)
    assert result["stop"] == "max iterations"
    assert len(result["steps"]) == MAX_ITERATIONS == 8


def test_approval_required_is_a_terminal_signal():
    result = run_agent(loop.TASKS["email"], llm=email_llm)
    assert result["stop"] == "terminal signal"
    assert result["steps"][-1]["observation"]["error"] == "approval required"
    assert tools.sent_emails == []


def test_a_bad_tool_call_goes_back_to_the_llm():
    replies = [tool_reply([], "Delete it.", [("delete_all", {})]), answer_reply("I cannot do that.")]
    seen = []

    def fake_llm(messages, schemas):
        seen.append(list(messages))
        return replies[len(seen) - 1]

    result = run_agent("task", llm=fake_llm)
    assert result["steps"][0]["observation"]["error"] == "unknown tool"
    assert result["answer"] == "I cannot do that."
    assert seen[1][-1]["role"] == "tool"
    assert seen[1][-1]["tool_call_id"] == seen[1][-2]["tool_calls"][0]["id"]


def test_ask_llm_returns_a_simple_dictionary(monkeypatch):
    call = SimpleNamespace(id="call-1", function=SimpleNamespace(name="calculate", arguments='{"expression": "1+1"}'))
    message = SimpleNamespace(content=None, reasoning="I will add the numbers.", tool_calls=[call])
    response = SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=SimpleNamespace(total_tokens=55))
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: response)))
    monkeypatch.setattr(llm, "OpenAI", lambda: fake_client)

    reply = llm.ask_llm([], [])
    assert reply == {
        "text": "",
        "thought": "I will add the numbers.",
        "tool_calls": [{"id": "call-1", "name": "calculate", "arguments": '{"expression": "1+1"}'}],
        "tokens": 55,
    }
