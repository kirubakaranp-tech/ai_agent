import pytest

from agent import audit, audit_demo, tools


@pytest.fixture(autouse=True)
def clean_start(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "LOG_FILE", str(tmp_path / "logs" / "audit_log.jsonl"))
    monkeypatch.setattr(audit_demo, "TRAIL_FILE", str(tmp_path / "results" / "audit_trail.txt"))
    monkeypatch.setattr(tools, "sent_emails", [])
