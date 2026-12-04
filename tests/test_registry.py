from agent import registry, tools
from agent.registry import REGISTRY, execute_tool, get_tool_schemas, registered_tools_text


def test_registry_has_4_tools_with_the_3_fields():
    assert list(REGISTRY) == ["search_company", "get_weather", "calculate", "send_email"]
    for name in REGISTRY:
        assert list(REGISTRY[name]) == ["fn", "schema", "requires_approval"]


def test_only_send_email_needs_approval():
    for name in REGISTRY:
        assert REGISTRY[name]["requires_approval"] == (name == "send_email")


def test_registered_tools_text():
    assert registered_tools_text() == ("Registered tools: search_company, get_weather, calculate, "
                                       "send_email (approval required)")


def test_schemas_are_built_from_the_registry():
    schemas = get_tool_schemas()
    assert len(schemas) == 4
    assert schemas[0]["type"] == "function"
    assert schemas[0]["function"]["name"] == "search_company"
    assert schemas[3]["function"]["parameters"]["required"] == ["to", "body"]


def test_unknown_tool():
    assert execute_tool("delete_all", {}) == {"ok": False, "error": "unknown tool"}


def test_missing_argument():
    assert execute_tool("get_weather", {}) == {"ok": False, "error": "missing argument: city"}


def test_arguments_must_be_a_dictionary():
    assert execute_tool("calculate", "1+1")["error"] == "arguments must be a dictionary"


def test_an_extra_argument_is_an_error():
    assert execute_tool("get_weather", {"city": "Chennai", "units": "F"})["ok"] is False


def test_send_email_needs_approval():
    result = execute_tool("send_email", {"to": "priya@example.com", "body": "Hi"})
    assert result == {"ok": False, "error": "approval required", "terminal": True}
    assert tools.sent_emails == []

    result = execute_tool("send_email", {"to": "priya@example.com", "body": "Hi"}, approved=True)
    assert result["ok"] is True
    assert len(tools.sent_emails) == 1


def test_an_error_inside_a_tool_is_returned():
    assert execute_tool("calculate", {"expression": "1/0"}) == {"ok": False, "error": "division by zero"}


def test_demo_prints_the_expected_lines(capsys):
    registry.main()
    output = capsys.readouterr().out
    assert "Registered tools: search_company, get_weather, calculate, send_email (approval required)" in output
    assert "execute_tool('delete_all', {}) -> Error: unknown tool" in output
