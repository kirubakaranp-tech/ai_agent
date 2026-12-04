# AI agent with a tool registry

Course project: AI Agents + Multi-Step Workflows. This first part is the tool registry the agent loop
will use: one place that holds every tool, its schema for the LLM and whether a person must approve it.

## Task 1: Tool registry

```
python -m agent.registry
```

```
Registered tools: search_company, get_weather, calculate, send_email (approval required)
...
execute_tool('send_email', {...}) -> Error: approval required
execute_tool('get_weather', {}) -> Error: missing argument 'city' for get_weather
execute_tool('delete_all', {}) -> Error: unknown tool
```

### The registry (`agent/registry.py`)

```python
REGISTRY = {
    "search_company": {"fn": search_company, "schema": {...}, "requires_approval": False},
    "get_weather":    {"fn": get_weather,    "schema": {...}, "requires_approval": False},
    "calculate":      {"fn": calculate,      "schema": {...}, "requires_approval": False},
    "send_email":     {"fn": send_email,     "schema": {...}, "requires_approval": True},
}
```

Each `schema` has a description and the JSON Schema of the arguments. Adding a tool means adding one
entry here; the schema list and the checks follow from it.

### The 4 tools (`agent/tools.py`)

| Tool | What it does | Approval |
|---|---|---|
| `search_company(name)` | Mock: facts about 3 made-up companies (Acme Analytics, Northwind Software, Globex Logistics). Finds by part of the name. | no |
| `get_weather(city)` | Mock: weather for Chennai, Bengaluru, Mumbai, Delhi and London | no |
| `calculate(expression)` | Safe calculator: numbers, brackets and `+ - * / // % **` only | no |
| `send_email(to, body)` | Mock: checks the address and saves the email in a list; nothing is really sent | yes |

The mock data uses made-up companies, so nobody can mistake it for real company facts. Every mock
result says `"source": "mock data"`.

### get_tool_schemas()

Builds the list the LLM receives, in the OpenAI / Groq function-calling format:

```json
{"type": "function", "function": {"name": "get_weather", "description": "...", "parameters": {...}}}
```

It is built from the registry every time, so a new tool appears automatically.

### execute_tool(name, args, approved=False)

Checks in this order and stops at the first problem:

1. The tool exists. Otherwise `unknown tool`, with the list of available tools.
2. The arguments are an object. Text from the LLM is read as JSON first.
3. Every required argument is there, there are no extra arguments, and each has the right type and is
   not empty.
4. A tool with `requires_approval` runs only with `approved=True`. Otherwise it returns
   `approval required` and the arguments, so the agent can ask a person.
5. The tool runs. A `ValueError` from the tool (bad email address, division by zero) comes back as an
   error.

It always returns `{"ok": True, "result": ...}` or `{"ok": False, "error": "..."}` and never raises,
so a bad tool call from the LLM cannot crash the agent loop; the error goes back to the LLM instead.

## Decisions

- **`calculate` never uses `eval`.** The expression is parsed with Python's `ast` module and only
  numbers, brackets and the 7 math operators are allowed. `__import__('os')`, names, strings and lists
  are rejected. Exponents are limited to 100 and the expression to 200 characters, so `9 ** 9 ** 9`
  cannot freeze the computer.
- **Approval is checked inside `execute_tool`,** not left to the agent loop, so no code path can send
  an email without `approved=True`.
- **Arguments are checked before the tool runs,** so a tool function never sees a missing or wrong
  argument, and the LLM gets a clear message it can fix.
- **Extra arguments are rejected:** an LLM that invents an argument (`units`) learns it is not
  supported instead of having it silently ignored.

## Setup (Windows)

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

## Tests

```
python -m pytest
```

36 tests: each tool, the unsafe calculator inputs, the registry shape, the schemas, unknown tools,
missing / extra / wrong arguments, JSON arguments, approval and the demo output.

## Project structure

```
ai-agent/
├── agent/
│   ├── tools.py        the 4 tools (3 mocks and a safe calculator)
│   └── registry.py     REGISTRY, get_tool_schemas, execute_tool, demo
├── tests/
│   ├── test_tools.py
│   └── test_registry.py
├── requirements.txt
└── pyproject.toml
```
