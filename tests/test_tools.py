import pytest

from agent import tools
from agent.tools import calculate, get_weather, search_company, send_email


def test_search_company_finds_by_part_of_the_name():
    assert search_company("acme")["headquarters"] == "Bengaluru"
    assert search_company("  Northwind Software ")["employees"] == 180
    assert search_company("Unknown Corp")["found"] is False


def test_get_weather_ignores_case_and_spaces():
    assert get_weather(" chennai ")["temperature_c"] == 31
    assert get_weather("Atlantis")["found"] is False


@pytest.mark.parametrize("expression, result", [
    ("(1200 * 18) / 100", 216),
    ("2 + 3 * 4", 14),
    ("-5 + 2", -3),
    ("10 / 4", 2.5),
    ("7 // 2", 3),
    ("7 % 3", 1),
    ("2 ** 10", 1024),
    ("1 / 3", 0.333333),
])
def test_calculate(expression, result):
    assert calculate(expression)["result"] == result


@pytest.mark.parametrize("expression, message", [
    ("__import__('os').system('dir')", "only numbers"),
    ("open('secret.txt').read()", "only numbers"),
    ("x + 1", "only numbers"),
    ("'a' * 3", "only numbers"),
    ("[1, 2]", "only numbers"),
    ("2 +", "not a valid math expression"),
    ("1 / 0", "division by zero"),
    ("9 ** 9 ** 9", "exponent can be at most 100"),
    ("1" * 201, "at most 200 characters"),
])
def test_calculate_rejects_unsafe_or_bad_input(expression, message):
    with pytest.raises(ValueError, match=message):
        calculate(expression)


def test_send_email_is_a_mock_that_checks_the_address(monkeypatch):
    monkeypatch.setattr(tools, "sent_emails", [])
    result = send_email("priya@example.com", "Hello")
    assert result["status"] == "sent"
    assert result["message_id"] == "MOCK-0001"
    assert tools.sent_emails == [{"message_id": "MOCK-0001", "to": "priya@example.com", "body": "Hello"}]
    with pytest.raises(ValueError, match="not a valid email address"):
        send_email("priya at example", "Hello")
