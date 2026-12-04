import asyncio
import json
from types import SimpleNamespace

import pytest

from agent import async_tools, audit, llm, loop, parallel, tools
from agent.audit import FIELDS, find_leaks, get_run, log_step, mask, read_log, run_records, verify_run
from agent.scripted_llm import approval_llm, final_message, tool_calls_message, zoho_llm

FAKE_KEY = "gsk_TestKey1234567890abcdef"


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(tools, "sent_emails", [])
    monkeypatch.setattr(async_tools, "DELAY_SECONDS", 0.01)
    monkeypatch.setattr(async_tools, "FAILURE_RATE", 0)


def quiet(text):
    pass


def with_tokens(message, tokens):
    message.tokens = tokens
    return message


@pytest.mark.parametrize("value, masked", [
    ("Email priya@example.com now", "Email p***@example.com now"),
    ("to: arun.kumar+hr@acme-analytics.co.in", "to: a***@acme-analytics.co.in"),
    (f"Incorrect API key provided: {FAKE_KEY}", "Incorrect API key provided: gsk_****"),
    ("other key sk-proj-abcdefghijklmnop", "other key sk-p****"),
    ("Authorization: Bearer abc.def.ghi", "Authorization: Bearer ****"),
    ("Weather in Chennai: 31°C", "Weather in Chennai: 31°C"),
])
def test_mask_text(value, masked):
    assert mask(value) == masked


def test_mask_goes_into_dicts_and_lists_and_hides_secret_keys():
    value = {"to": "priya@example.com", "api_key": "anything", "Password": "x", "count": 3,
             "list": ["a@b.com", None, 2.5], "nested": {"body": f"key {FAKE_KEY}"}}
    assert mask(value) == {"to": "p***@example.com", "api_key": "****",
                           "Password": "****", "count": 3, "list": ["a***@b.com", None, 2.5],
                           "nested": {"body": "key gsk_****"}}


def test_log_step_writes_one_masked_jsonl_line_with_the_schema():
    record = log_step("run-1", 2, "Email priya@example.com", "send_email",
                      {"to": "priya@example.com", "body": "Hi"}, {"ok": True}, 120)
    assert list(record) == FIELDS
    lines = audit.AUDIT_FILE.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    stored = json.loads(lines[0])
    assert stored == record
    assert stored["thought"] == "Email p***@example.com"
    assert stored["action_input"]["to"] == "p***@example.com"
    assert stored["tokens"] == 120
    assert stored["timestamp"].endswith("+00:00")


def test_get_run_prints_only_that_run_in_step_order(capsys):
    log_step("run-b", 0, "", "start", {"task": "other"}, {})
    log_step("run-a", 2, "third", "final_answer", {}, {"answer": "done"}, 30)
    log_step("run-a", 0, "first", "start", {"task": "my task"}, {}, None)
    log_step("run-a", 1, "second", "calculate", {"expression": "1+1"}, {"ok": True, "result": 2}, 50)
    records = get_run("run-a")
    assert [record["step"] for record in records] == [0, 1, 2]
    output = capsys.readouterr().out
    assert output.startswith("Audit trail for run-a\nTask: my task")
    assert output.index("Thought: first") < output.index("Thought: second") < output.index("Thought: third")
    assert "3 records, 80 tokens" in output
    assert "other" not in output


def test_get_run_of_an_unknown_run(capsys):
    assert get_run("missing") == []
    assert "No steps found for this run." in capsys.readouterr().out


def test_every_step_of_the_zoho_run_is_stored():
    result = loop.run_agent(loop.TASKS["zoho"], llm=zoho_llm, show=quiet)
    records = run_records(result["run_id"])
    assert [record["action"] for record in records] == ["start", "search_company", "calculate", "final_answer"]
    assert [record["step"] for record in records] == [0, 1, 2, 3]
    assert records[1]["action_input"] == {"name": "Zoho"}
    assert records[2]["observation"]["result"]["result"] == 2700
    assert records[3]["observation"]["answer"] == "15% of Zoho's employees is 2700."
    assert verify_run(result) == (True, 4, 4)


def test_the_3_tasks_are_all_stored_and_nothing_leaks():
    results = audit.run_three_tasks(offline=True)
    for result in results.values():
        assert verify_run(result)[0]
    assert len({result["run_id"] for result in results.values()}) == 3
    assert len(read_log()) == 4 + 10 + 4
    assert "priya@example.com" not in audit.AUDIT_FILE.read_text(encoding="utf-8")
    assert find_leaks() == []


def test_tokens_come_from_each_llm_call():
    replies = iter([with_tokens(tool_calls_message("Both.", [("get_weather", {"city": "Delhi"}),
                                                             ("get_weather", {"city": "Pune"})]), 300),
                    with_tokens(final_message("Done."), 120)])
    result = loop.run_agent("weather", llm=lambda messages, schemas: next(replies), show=quiet)
    tokens = [record["tokens"] for record in run_records(result["run_id"])]
    assert tokens == [None, 300, 0, 120]


def test_a_failed_llm_call_is_logged_with_the_key_masked():
    def broken(messages, schemas):
        raise RuntimeError(f"Error code: 401 - Invalid API Key: {FAKE_KEY}")

    with pytest.raises(RuntimeError):
        loop.run_agent("task", llm=broken, show=quiet)
    record = read_log()[-1]
    assert record["action"] == "llm_error"
    assert record["observation"]["error"] == "Error code: 401 - Invalid API Key: gsk_****"
    assert FAKE_KEY not in audit.AUDIT_FILE.read_text(encoding="utf-8")


def test_the_async_agent_logs_every_step_too():
    replies = iter([tool_calls_message("Both.", parallel.DEMO_CALLS[:2]), final_message("Done.")])
    result = asyncio.run(parallel.run_agent_async("two", llm=lambda messages, schemas: next(replies), show=quiet))
    assert [record["action"] for record in run_records(result["run_id"])] == [
        "start", "search_company", "get_weather", "final_answer"]
    assert verify_run(result)[0]


def test_a_missing_step_is_detected():
    result = loop.run_agent(loop.TASKS["approval"], llm=approval_llm, show=quiet)
    lines = audit.AUDIT_FILE.read_text(encoding="utf-8").splitlines()
    audit.AUDIT_FILE.write_text("\n".join(lines[:1] + lines[2:]) + "\n", encoding="utf-8")
    assert verify_run(result) == (False, 3, 4)


def test_find_leaks_finds_raw_values():
    audit.AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    audit.AUDIT_FILE.write_text(f'{{"note": "priya@example.com {FAKE_KEY}"}}\n', encoding="utf-8")
    assert find_leaks() == ["priya@example.com", FAKE_KEY, "OPENAI_API_KEY"]


def test_demo_runs_3_tasks_and_saves_one_trail(capsys):
    results = audit.main(["--offline"])
    output = capsys.readouterr().out
    assert "Every step stored: yes" in output
    assert "Raw email addresses or API keys in the log: 0" in output
    trail = audit.TRAIL_FILE.read_text(encoding="utf-8")
    assert trail.startswith(f"Audit trail for {results['approval']['run_id']}")
    assert "p***@example.com" in trail and "priya@example.com" not in trail

    audit.main(["show", results["zoho"]["run_id"]])
    assert "Action: calculate" in capsys.readouterr().out
    assert len(audit.main(["list"])) == 3


def test_demo_reports_a_failed_llm_call(monkeypatch, capsys):
    def broken_chat(messages, schemas):
        raise RuntimeError(f"401 Invalid API Key: {FAKE_KEY}")

    monkeypatch.setattr(llm, "chat", broken_chat)
    assert audit.main([]) is None
    output = capsys.readouterr().out
    assert "gsk_****" in output and FAKE_KEY not in output


def test_chat_returns_the_token_count(monkeypatch):
    def create(**kwargs):
        message = SimpleNamespace(content="ok", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=SimpleNamespace(total_tokens=321))

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)
    reply = llm.chat([{"role": "user", "content": "hi"}], [])
    assert (reply.content, reply.tool_calls, reply.tokens) == ("ok", None, 321)
