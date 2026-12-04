import pytest

from agent import registry, tools
from agent.registry import REGISTRY, describe_registry, execute_tool, get_tool_schemas


@pytest.fixture(autouse=True)
def empty_outbox(monkeypatch):
    monkeypatch.setattr(tools, "sent_emails", [])


def test_the_registry_has_4_tools_with_fn_schema_and_approval_flag():
    assert list(REGISTRY) == ["search_company", "get_weather", "calculate", "send_email"]
    for tool in REGISTRY.values():
        assert set(tool) == {"fn", "schema", "requires_approval"}
        assert callable(tool["fn"])
    assert [name for name, tool in REGISTRY.items() if tool["requires_approval"]] == ["send_email"]


def test_describe_registry_matches_the_expected_output():
    assert describe_registry() == ("Registered tools: search_company, get_weather, calculate, "
                                   "send_email (approval required)")


def test_schemas_are_built_from_the_registry():
    schemas = get_tool_schemas()
    assert [schema["function"]["name"] for schema in schemas] == list(REGISTRY)
    for schema in schemas:
        assert schema["type"] == "function"
        function = schema["function"]
        assert function["description"]
        assert function["parameters"]["type"] == "object"
        assert set(function["parameters"]["required"]) <= set(function["parameters"]["properties"])


def test_schemas_follow_a_new_tool(monkeypatch):
    new_tool = {"fn": lambda: "pong", "requires_approval": False,
                "schema": {"description": "Ping", "parameters": {"type": "object", "properties": {}, "required": []}}}
    monkeypatch.setitem(REGISTRY, "ping", new_tool)
    assert get_tool_schemas()[-1]["function"]["name"] == "ping"
    assert execute_tool("ping", {}) == {"ok": True, "result": "pong"}


def test_unknown_tool_is_rejected():
    result = execute_tool("delete_all", {})
    assert result["ok"] is False
    assert result["error"] == "unknown tool"
    assert result["available"] == list(REGISTRY)
    assert registry.show(result) == "Error: unknown tool"


@pytest.mark.parametrize("name, args, message", [
    ("get_weather", {}, "missing argument 'city' for get_weather"),
    ("send_email", {"to": "a@b.com"}, "missing argument 'body' for send_email"),
    ("get_weather", {"city": "Chennai", "units": "F"}, "unexpected argument 'units' for get_weather"),
    ("get_weather", {"city": 42}, "argument 'city' must be a string"),
    ("get_weather", {"city": "   "}, "argument 'city' must not be empty"),
    ("calculate", "not json", "arguments for calculate are not valid JSON"),
    ("calculate", ["1 + 1"], "arguments for calculate must be an object"),
])
def test_arguments_are_checked_before_the_tool_runs(name, args, message):
    assert execute_tool(name, args) == {"ok": False, "error": message}


def test_arguments_can_come_as_json_text_from_the_llm():
    assert execute_tool("calculate", '{"expression": "6 * 7"}')["result"]["result"] == 42
    assert execute_tool("get_weather", "")["error"] == "missing argument 'city' for get_weather"


def test_send_email_needs_approval_before_it_runs():
    args = {"to": "priya@example.com", "body": "The report is ready."}
    waiting = execute_tool("send_email", args)
    assert waiting == {"ok": False, "error": "approval required", "needs_approval": True,
                       "tool": "send_email", "args": args}
    assert tools.sent_emails == []

    sent = execute_tool("send_email", args, approved=True)
    assert sent["ok"] is True
    assert len(tools.sent_emails) == 1


def test_errors_from_a_tool_are_returned_not_raised():
    assert execute_tool("calculate", {"expression": "1 / 0"}) == {"ok": False, "error": "division by zero"}
    assert execute_tool("send_email", {"to": "nobody", "body": "Hi"}, approved=True)["error"] == (
        "'nobody' is not a valid email address")


def test_demo_prints_the_expected_lines(capsys):
    registry.main()
    output = capsys.readouterr().out
    assert "Registered tools: search_company, get_weather, calculate, send_email (approval required)" in output
    assert "execute_tool('delete_all', {}) -> Error: unknown tool" in output
