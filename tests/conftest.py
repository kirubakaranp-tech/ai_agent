import pytest

from agent import audit


@pytest.fixture(autouse=True)
def audit_in_temp_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "AUDIT_FILE", tmp_path / "logs" / "audit_log.jsonl")
    monkeypatch.setattr(audit, "TRAIL_FILE", tmp_path / "results" / "audit_trail.txt")
    return tmp_path
