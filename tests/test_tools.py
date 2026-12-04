import pytest

from agent import tools
from agent.tools import calculate, get_weather, search_company, send_email


def test_search_company():
    assert search_company("Zoho")["employees"] == 18000
    assert search_company("zoho corporation")["employees"] == 18000
    assert search_company("Unknown Ltd")["found"] is False


def test_get_weather():
    assert get_weather(" chennai ")["temperature"] == 31
    assert get_weather("Atlantis")["found"] is False


@pytest.mark.parametrize("expression, answer", [
    ("(1200 * 18) / 100", 216),
    ("18000*0.15", 2700),
    ("10 / 4", 2.5),
    ("-5 + 2", -3),
    ("1/3", 0.3333),
])
def test_calculate(expression, answer):
    assert calculate(expression) == answer


@pytest.mark.parametrize("expression, message", [
    ("__import__('os').system('dir')", "not allowed"),
    ("open('secret.txt')", "not allowed"),
    ("2 ** 1000", "powers"),
    ("1 / 0", "division by zero"),
    ("2 +", "not a valid"),
    ("()", "not a valid"),
    ("1" * 101, "too long"),
])
def test_calculate_refuses_bad_input(expression, message):
    with pytest.raises(ValueError, match=message):
        calculate(expression)


def test_send_email_is_only_a_mock():
    assert send_email("priya@example.com", "Hi")["status"] == "sent"
    assert tools.sent_emails == [{"to": "priya@example.com", "body": "Hi"}]
    with pytest.raises(ValueError):
        send_email("priya", "Hi")
