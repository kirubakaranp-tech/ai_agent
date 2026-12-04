import json

import pytest
from fastapi.testclient import TestClient

from safety import api, pending, registry, tools
from safety.agent import TASK, start_run
from tests.fake_llm import customer_email_llm


@pytest.fixture(autouse=True)
def fresh_start(tmp_path, monkeypatch):
    monkeypatch.setattr(pending, "DB_FILE", str(tmp_path / "data" / "agent.db"))
    monkeypatch.setattr(registry, "LOG_FILE", str(tmp_path / "logs" / "risk_log.txt"))
    monkeypatch.setattr(tools, "sent_emails", [])
    monkeypatch.setattr(api, "llm", customer_email_llm)


@pytest.fixture
def client():
    return TestClient(api.app)


def test_the_agent_pauses_with_a_pending_action():
    run = start_run(TASK, llm=customer_email_llm)
    assert run["status"] == "PAUSED"

    action = pending.get_action(run["pending_id"])
    assert action["run_id"] == run["run_id"]
    assert action["tool"] == "send_email"
    assert action["args"]["to"] == "a@x.com"
    assert action["status"] == "PENDING"
    assert action["created_at"]
    assert tools.sent_emails == []
    assert pending.load_run(run["run_id"])["status"] == "PAUSED"


def test_get_pending_actions_lists_it(client):
    run = start_run(TASK, llm=customer_email_llm)
    actions = client.get("/pending-actions").json()
    assert len(actions) == 1
    assert actions[0]["id"] == run["pending_id"]
    assert actions[0]["status"] == "PENDING"


def test_approve_executes_the_tool_and_the_run_continues(client):
    run = start_run(TASK, llm=customer_email_llm)
    response = client.post(f"/pending-actions/{run['pending_id']}/approve")
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "APPROVED"
    assert body["result"]["ok"] is True
    assert body["run"]["status"] == "DONE"
    assert body["run"]["answer"] == "Email sent to a@x.com."
    assert tools.sent_emails == [{"to": "a@x.com", "body": "Your refund has been processed."}]

    action = pending.get_action(run["pending_id"])
    assert action["status"] == "APPROVED"
    assert action["result"]["result"]["status"] == "sent"
    assert client.get("/pending-actions").json() == []


def test_reject_returns_the_rejection_to_the_agent(client):
    run = start_run(TASK, llm=customer_email_llm)
    response = client.post(f"/pending-actions/{run['pending_id']}/reject")
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "REJECTED"
    assert body["run"]["answer"] == "Email not sent (rejected by reviewer)"
    assert tools.sent_emails == []

    messages = pending.load_run(run["run_id"])["messages"]
    last_tool_result = json.loads(messages[-1]["content"])
    assert last_tool_result["rejected"] is True


def test_a_decision_can_only_be_made_once(client):
    run = start_run(TASK, llm=customer_email_llm)
    client.post(f"/pending-actions/{run['pending_id']}/approve")
    assert client.post(f"/pending-actions/{run['pending_id']}/approve").status_code == 409
    assert client.post(f"/pending-actions/{run['pending_id']}/reject").status_code == 409
    assert len(tools.sent_emails) == 1


def test_an_unknown_action_gives_404(client):
    assert client.post("/pending-actions/999/approve").status_code == 404


def test_the_llm_is_not_called_while_the_run_is_paused():
    calls = []

    def counting_llm(messages, schemas):
        calls.append(1)
        return customer_email_llm(messages, schemas)

    start_run(TASK, llm=counting_llm)
    assert len(calls) == 1
