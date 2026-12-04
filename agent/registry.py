import json

from agent.tools import calculate, get_weather, search_company, send_email

REGISTRY = {
    "search_company": {
        "fn": search_company,
        "schema": {
            "description": "Look up basic facts about a company: industry, headquarters, employees, founded year.",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Company name, for example Acme Analytics"}},
                "required": ["name"],
            },
        },
        "requires_approval": False,
    },
    "get_weather": {
        "fn": get_weather,
        "schema": {
            "description": "Get the current weather for a city.",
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
            "description": "Calculate a math expression with numbers, brackets and + - * / // % **.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string", "description": "For example (1200 * 18) / 100"}},
                "required": ["expression"],
            },
        },
        "requires_approval": False,
    },
    "send_email": {
        "fn": send_email,
        "schema": {
            "description": "Send an email. A person must approve every email before it is sent.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Email address of the receiver"},
                    "body": {"type": "string", "description": "Text of the email"},
                },
                "required": ["to", "body"],
            },
        },
        "requires_approval": True,
    },
}

TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool}


def get_tool_schemas():
    return [{"type": "function", "function": {"name": name, **tool["schema"]}} for name, tool in REGISTRY.items()]


def error(message, **details):
    return {"ok": False, "error": message, **details}


def check_arguments(name, args):
    parameters = REGISTRY[name]["schema"]["parameters"]
    properties = parameters["properties"]
    for key in parameters["required"]:
        if key not in args:
            return f"missing argument '{key}' for {name}"
    for key, value in args.items():
        if key not in properties:
            return f"unexpected argument '{key}' for {name}"
        expected = properties[key]["type"]
        if not isinstance(value, TYPES[expected]) or isinstance(value, bool) and expected != "boolean":
            return f"argument '{key}' must be a {expected}"
        if expected == "string" and not value.strip():
            return f"argument '{key}' must not be empty"
    return None


def check_call(name, args, approved=False):
    if name not in REGISTRY:
        return None, error("unknown tool", tool=name, available=list(REGISTRY))
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except json.JSONDecodeError:
            return None, error(f"arguments for {name} are not valid JSON")
    if not isinstance(args, dict):
        return None, error(f"arguments for {name} must be an object")

    problem = check_arguments(name, args)
    if problem:
        return None, error(problem)
    if REGISTRY[name]["requires_approval"] and not approved:
        return None, error("approval required", needs_approval=True, tool=name, args=args)
    return args, None


def execute_tool(name, args, approved=False):
    args, problem = check_call(name, args, approved)
    if problem:
        return problem
    try:
        return {"ok": True, "result": REGISTRY[name]["fn"](**args)}
    except ValueError as problem:
        return error(str(problem))


def describe_registry():
    names = [f"{name} (approval required)" if tool["requires_approval"] else name for name, tool in REGISTRY.items()]
    return "Registered tools: " + ", ".join(names)


def show(result):
    if result["ok"]:
        return json.dumps(result["result"], ensure_ascii=False)
    return f"Error: {result['error']}"


def run(name, args, approved=False):
    text = f"execute_tool({name!r}, {args!r}{', approved=True' if approved else ''})"
    print(f"{text} -> {show(execute_tool(name, args, approved))}")


def main():
    print(describe_registry())
    print(f"\nSchemas sent to the LLM: {len(get_tool_schemas())}")
    print(json.dumps(get_tool_schemas()[0], indent=2))
    print()
    run("search_company", {"name": "Acme Analytics"})
    run("get_weather", {"city": "Chennai"})
    run("calculate", {"expression": "(1200 * 18) / 100"})
    run("calculate", {"expression": "__import__('os').system('dir')"})
    run("send_email", {"to": "priya@example.com", "body": "The report is ready."})
    run("send_email", {"to": "priya@example.com", "body": "The report is ready."}, approved=True)
    run("get_weather", {})
    run("delete_all", {})


if __name__ == "__main__":
    main()
