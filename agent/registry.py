from agent.tools import calculate, get_weather, search_company, send_email

REGISTRY = {
    "search_company": {
        "fn": search_company,
        "schema": {
            "description": "Find facts about a company: industry, city and number of employees.",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Company name, for example Zoho"}},
                "required": ["name"],
            },
        },
        "requires_approval": False,
    },
    "get_weather": {
        "fn": get_weather,
        "schema": {
            "description": "Get the current weather in a city.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string", "description": "City name, for example Chennai"}},
                "required": ["city"],
            },
        },
        "requires_approval": False,
    },
    "calculate": {
        "fn": calculate,
        "schema": {
            "description": "Calculate a math expression with numbers, brackets and + - * /.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string", "description": "For example 18000*0.15"}},
                "required": ["expression"],
            },
        },
        "requires_approval": False,
    },
    "send_email": {
        "fn": send_email,
        "schema": {
            "description": "Send an email. A person must approve every email first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Email address"},
                    "body": {"type": "string", "description": "Text of the email"},
                },
                "required": ["to", "body"],
            },
        },
        "requires_approval": True,
    },
}


def get_tool_schemas():
    schemas = []
    for name in REGISTRY:
        tool = REGISTRY[name]
        schemas.append({
            "type": "function",
            "function": {
                "name": name,
                "description": tool["schema"]["description"],
                "parameters": tool["schema"]["parameters"],
            },
        })
    return schemas


def execute_tool(name, args, approved=False):
    if name not in REGISTRY:
        return {"ok": False, "error": "unknown tool"}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a dictionary"}

    tool = REGISTRY[name]
    for argument in tool["schema"]["parameters"]["required"]:
        if argument not in args:
            return {"ok": False, "error": f"missing argument: {argument}"}

    if tool["requires_approval"] and not approved:
        return {"ok": False, "error": "approval required", "terminal": True}

    try:
        result = tool["fn"](**args)
    except Exception as problem:
        return {"ok": False, "error": str(problem)}
    return {"ok": True, "result": result}


def registered_tools_text():
    names = []
    for name in REGISTRY:
        if REGISTRY[name]["requires_approval"]:
            names.append(name + " (approval required)")
        else:
            names.append(name)
    return "Registered tools: " + ", ".join(names)


def show(result):
    if result["ok"]:
        return str(result["result"])
    return "Error: " + result["error"]


def main():
    print(registered_tools_text())
    print("Schemas for the LLM:", len(get_tool_schemas()))
    print()

    examples = [
        ("search_company", {"name": "Zoho"}),
        ("get_weather", {"city": "Chennai"}),
        ("calculate", {"expression": "(1200 * 18) / 100"}),
        ("calculate", {"expression": "__import__('os')"}),
        ("send_email", {"to": "priya@example.com", "body": "Hello"}),
        ("get_weather", {}),
        ("delete_all", {}),
    ]
    for name, args in examples:
        result = execute_tool(name, args)
        print(f"execute_tool('{name}', {args}) -> {show(result)}")

    result = execute_tool("send_email", {"to": "priya@example.com", "body": "Hello"}, approved=True)
    print(f"send_email with approved=True -> {show(result)}")


if __name__ == "__main__":
    main()
