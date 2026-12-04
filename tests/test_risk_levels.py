import pytest

from safety import registry, tools
from safety.registry import REGISTRY, RISK_LEVELS, execute_tool

EXPECTED_RISK = {
    "search_customer": "READ",
    "read_invoice": "READ",
    "update_phone": "WRITE",
    "create_ticket": "WRITE",
    "delete_customer": "DELETE_SEND",
    "send_email": "DELETE_SEND",
    "refund_payment": "DELETE_SEND",
    "export_report": "DELETE_SEND",
}

DELETE_SEND_CALLS = [
    ("delete_customer", {"customer_id": "C002"}),
    ("send_email", {"to": "priya@example.com", "body": "Hello"}),
    ("refund_payment", {"invoice_id": "INV-1001", "amount": 500}),
    ("export_report", {"report_name": "all_customers"}),
]


@pytest.fixture(autouse=True)
def fresh_data(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "CUSTOMERS", tools.starting_customers())
    monkeypatch.setattr(tools, "tickets", [])
    monkeypatch.setattr(tools, "sent_emails", [])
    monkeypatch.setattr(tools, "refunds", [])
    monkeypatch.setattr(tools, "exports", [])
    monkeypatch.setattr(registry, "notifications", [])
    monkeypatch.setattr(registry, "LOG_FILE", str(tmp_path / "logs" / "risk_log.txt"))
    monkeypatch.setattr(registry, "TABLE_FILE", str(tmp_path / "results" / "risk_classification.md"))


def read_log():
    with open(registry.LOG_FILE, encoding="utf-8") as file:
        return file.read()


def test_every_tool_has_a_risk_level():
    for name in REGISTRY:
        assert REGISTRY[name]["risk"] in RISK_LEVELS


def test_the_8_tools_are_classified():
    classified = {}
    for name in REGISTRY:
        classified[name] = REGISTRY[name]["risk"]
    assert classified == EXPECTED_RISK


def test_read_tools_run_automatically_without_a_message():
    result = execute_tool("search_customer", {"name": "Priya"})
    assert result["ok"] is True
    assert result["result"][0]["id"] == "C001"
    assert execute_tool("read_invoice", {"invoice_id": "INV-1001"})["result"]["amount"] == 2500
    assert registry.notifications == []


def test_write_tools_run_and_notify():
    result = execute_tool("update_phone", {"customer_id": "C001", "phone": "9000000001"})
    assert result["ok"] is True
    assert tools.CUSTOMERS["C001"]["phone"] == "9000000001"
    assert result["notification"] == registry.notifications[0]
    assert "WRITE update_phone" in read_log()

    execute_tool("create_ticket", {"customer_id": "C001", "subject": "Wrong bill"})
    assert len(tools.tickets) == 1
    assert len(registry.notifications) == 2


@pytest.mark.parametrize("name, args", DELETE_SEND_CALLS)
def test_a_delete_send_tool_is_not_executed_without_approval(name, args, monkeypatch):
    calls = []

    def spy(**arguments):
        calls.append(arguments)

    monkeypatch.setitem(REGISTRY[name], "fn", spy)
    result = execute_tool(name, args)
    assert result == {"ok": False, "error": "approval required", "risk": "DELETE_SEND", "terminal": True}
    assert calls == []


def test_nothing_changes_without_approval():
    for name, args in DELETE_SEND_CALLS:
        execute_tool(name, args)
    assert "C002" in tools.CUSTOMERS
    assert tools.sent_emails == []
    assert tools.refunds == []
    assert tools.exports == []
    assert read_log().count("BLOCKED") == 4


def test_approval_inside_the_arguments_does_not_count():
    result = execute_tool("delete_customer", {"customer_id": "C002", "approved": True})
    assert result["error"] == "approval required"
    assert "C002" in tools.CUSTOMERS


def test_only_true_counts_as_approval():
    result = execute_tool("delete_customer", {"customer_id": "C002"}, approved="yes")
    assert result["error"] == "approval required"
    assert "C002" in tools.CUSTOMERS


def test_with_approval_the_tool_runs_and_is_logged():
    result = execute_tool("delete_customer", {"customer_id": "C002"}, approved=True)
    assert result["ok"] is True
    assert "C002" not in tools.CUSTOMERS
    assert "APPROVED delete_customer" in read_log()


def test_a_tool_without_a_valid_risk_level_is_blocked(monkeypatch):
    calls = []

    def spy():
        calls.append(1)

    new_tool = {"fn": spy, "schema": registry.make_schema("Test tool.", {}), "risk": "ADMIN", "reason": "test"}
    monkeypatch.setitem(REGISTRY, "mystery_tool", new_tool)
    result = execute_tool("mystery_tool", {})
    assert result["ok"] is False
    assert calls == []


def test_emails_are_masked_in_the_log():
    execute_tool("send_email", {"to": "priya@example.com", "body": "Hi"})
    assert "***@example.com" in read_log()
    assert "priya@example.com" not in read_log()


def test_unknown_tool_is_rejected():
    assert execute_tool("drop_database", {}) == {"ok": False, "error": "unknown tool"}


def test_demo_prints_and_saves_the_table(capsys):
    registry.main()
    output = capsys.readouterr().out
    assert "| delete_customer | DELETE_SEND | never runs without approval |" in output
    assert "delete_customer({'customer_id': 'C002'}) -> Error: approval required" in output
    with open(registry.TABLE_FILE, encoding="utf-8") as file:
        assert "| search_customer | READ | runs automatically |" in file.read()
