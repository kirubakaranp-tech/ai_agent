import json

from agent import audit, audit_demo, loop
from agent.audit import get_run, log_step, mask, read_run
from tests.fake_llm import demo_llm, zoho_llm

FAKE_KEY = "gsk_TestKey1234567890"


def test_mask_hides_emails_and_keys(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    assert mask("mail priya@example.com") == "mail ***@example.com"
    assert mask("key " + FAKE_KEY) == "key ****"
    assert mask("other key sk-proj-abcdefghijk") == "other key ****"
    assert mask("31°C in Chennai") == "31°C in Chennai"


def test_log_step_writes_one_json_line():
    record = log_step("run-1", 1, "Email priya@example.com", "send_email",
                      {"to": "priya@example.com"}, {"ok": True}, 50)
    assert list(record) == ["run_id", "timestamp", "step", "thought", "action", "action_input", "observation",
                            "tokens"]

    with open(audit.LOG_FILE, encoding="utf-8") as file:
        lines = file.readlines()
    assert len(lines) == 1
    stored = json.loads(lines[0])
    assert stored["thought"] == "Email ***@example.com"
    assert stored["action_input"] == {"to": "***@example.com"}
    assert stored["tokens"] == 50


def test_get_run_prints_one_run_in_step_order(capsys):
    log_step("run-a", 2, "third", "final_answer", {}, "done", 30)
    log_step("run-b", 0, "", "start", {"task": "other task"}, "", 0)
    log_step("run-a", 0, "", "start", {"task": "my task"}, "", 0)
    log_step("run-a", 1, "second", "calculate", {"expression": "1+1"}, {"ok": True, "result": 2}, 50)

    records = get_run("run-a")
    assert [record["step"] for record in records] == [0, 1, 2]
    output = capsys.readouterr().out
    assert "Task: my task" in output
    assert "3 steps stored, 80 tokens" in output
    assert "other task" not in output


def test_every_step_of_a_run_is_stored_with_tokens():
    result = loop.run_agent(loop.TASKS["zoho"], llm=zoho_llm)
    records = read_run(result["run_id"])
    assert [record["action"] for record in records] == ["start", "search_company", "calculate", "final_answer"]
    assert [record["tokens"] for record in records] == [0, 100, 120, 80]


def test_the_demo_stores_all_3_runs_and_masks_the_email(capsys):
    results = audit_demo.main(llm=demo_llm)
    output = capsys.readouterr().out
    assert output.count("-> OK") == 3
    assert "Email addresses or API keys that are not masked: 0" in output

    with open(audit_demo.TRAIL_FILE, encoding="utf-8") as file:
        trail = file.read()
    assert trail.startswith("Audit trail for " + results["email"]["run_id"])
    assert "***@example.com" in trail
    assert "priya@example.com" not in trail
