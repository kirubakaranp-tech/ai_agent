# AI agent with a tool registry

Course project: AI Agents + Multi-Step Workflows. Task 1 is the tool registry: one place that holds
every tool, its schema for the LLM and whether a person must approve it. Task 2 is the agent loop that
uses it, with three ways to stop. Task 3 runs tools in parallel with asyncio and lets the agent
recover from a failing tool. Task 4 writes every step to an audit log with sensitive values masked.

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
| `search_company(name)` | Mock: facts about 3 made-up companies (Acme Analytics, Northwind Software, Globex Logistics) and a mock Zoho entry with 18,000 employees for Task 2. Finds by part of the name. | no |
| `get_weather(city)` | Mock: weather for Chennai, Bengaluru, Mumbai, Delhi and London | no |
| `calculate(expression)` | Safe calculator: numbers, brackets and `+ - * / // % **` only | no |
| `send_email(to, body)` | Mock: checks the address and saves the email in a list; nothing is really sent | yes |

The mock data uses made-up companies, so nobody can mistake it for real company facts. Zoho is a real
company, but its entry is mock data as the task asks; the 18,000 is not a real figure. Every mock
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

## Task 2: Agent loop and stopping conditions

```
python -m agent.loop              runs the 3 tasks with the real LLM (Groq)
python -m agent.loop zoho         runs one task
python -m agent.loop --offline    the same 3 tasks with a scripted LLM, no key needed
```

```
Step 1
  Thought: I need the employee count of Zoho first.
  Action: search_company('Zoho')
  Observation: {name: Zoho Corporation, industry: Business software, headquarters: Chennai, employees: 18000}
Step 2
  Thought: Zoho has the employee count now; I will calculate 15% of it.
  Action: calculate('18000*0.15')
  Observation: 2700
Final answer: 15% of Zoho's employees is 2700.

Summary
Step 1: Action search_company('Zoho') -> {name: Zoho Corporation, ..., employees: 18000}
Step 2: Action calculate('18000*0.15') -> 2700
Final answer: 15% of Zoho's employees is 2700.
```

### The loop (`agent/loop.py`, `run_agent`)

```
while iterations < MAX_ITERATIONS:
    response = llm(messages, tool schemas)
    no tool call      -> final answer, stop
    for each tool call:
        parse the JSON arguments
        observation = execute_tool(name, args)
        print Thought / Action / Observation
        append the observation to messages (role "tool", same tool_call_id)
        terminal signal -> stop
stop safely: MAX_ITERATIONS reached
```

The LLM uses native function calling (the schemas from Task 1), so "parse" means reading the tool name
and the JSON arguments from the reply. The Thought is the short sentence the system prompt asks for
before each tool call; if the model leaves it empty, its reasoning text is used instead.

### Three stopping conditions

| Stop | When | Status |
|---|---|---|
| Final answer | The LLM replies without a tool call | `final_answer` |
| Limit | 8 LLM calls (`MAX_ITERATIONS`) without a final answer | `max_iterations` |
| Terminal signal | A tool result says the loop must not go on: `send_email` waiting for approval, or any tool returning `{"terminal": True}` | `terminal_signal` |

`run_agent` returns the status, the reason, every step and the number of LLM calls, so the caller
always knows why the agent stopped.

### The 3 test tasks

| Task | Expected stop |
|---|---|
| `zoho`: Find the size of company Zoho (mock) and calculate 15% of its employee count | final answer: 2700 |
| `stuck`: Check the weather in Chennai again and again until it reaches 40°C | the limit of 8 |
| `approval`: Get the weather in Chennai and email it to priya@example.com | terminal signal: approval required |

The mock weather is always 31°C, so the `stuck` task can never be finished. A real LLM may still stop
early and say so in a final answer, which is good behaviour, but it does not prove the limit. The
offline mode uses a scripted LLM that never gives up, and that shows the loop stops after exactly 8
calls. The tests check all 3 stops the same way.

## Task 3: Parallel execution and error recovery

```
python -m agent.parallel              with the real LLM (Groq)
python -m agent.parallel --offline    with a scripted LLM, no key needed
python -m agent.parallel --random     the failures are really random instead of seeded
```

```
1. Sequential vs parallel (3 tools, 1 second each)
Sequential: 3.0 s | Parallel: 1.0 s

2. asyncio.gather(..., return_exceptions=True) when get_weather fails
Tool 2 get_weather: caught TimeoutError('timeout') as a value, the other tools still finished

3. Agent: get_weather fails at random (50%), the error goes back to the LLM
...
Recovery
Tool 2 failed: timeout -> observation sent to LLM -> retry 1 succeeded

4. Agent: get_weather always fails, so the retry limit of 2 stops it
...
Tool 2 failed: timeout -> ... -> retry 2 failed: timeout -> observation sent to LLM -> LLM answered without it
```

### Async tools (`agent/async_tools.py`)

`search_company`, `get_weather` and `calculate` have async versions that `await asyncio.sleep(1)` and
then call the Task 1 function, so the results are the same. `get_weather` also fails at random with
`TimeoutError("timeout")` (50%, after the 1 second, like a real timeout). `execute_tool_async` uses
the same checks as Task 1 (`check_call`), so unknown tools, wrong arguments and approval work the same.
`send_email` has no async version and runs the normal function.

### Sequential vs parallel (`agent/parallel.py`)

- Sequential: `await` each tool one after the other, so the waits add up: about 3 s.
- Parallel: `asyncio.gather(*calls, return_exceptions=True)` starts all 3 at once, so the waits overlap:
  about 1 s.

With `return_exceptions=True`, a tool that raises does not cancel the others or crash the program:
`gather` puts the exception object in its place in the result list, and the code turns it into an
observation.

### Error as observation, and the retry limit

`run_agent_async` is the Task 2 loop with two changes:

1. All tool calls in one LLM reply run in parallel with `gather`.
2. A failed call becomes an observation the LLM can read:

```json
{"ok": false, "error": "timeout", "retryable": true, "retries_left": 2}
```

The LLM then decides: retry the tool, or take another path. The system prompt tells it both are
allowed. `RetryBook` counts the retries per tool: a call to a tool whose last call failed is a retry,
and each tool gets at most 2. After the second failed retry the observation says `"retries_left": 0`,
and if the LLM still calls the tool, the call is blocked without running and the observation says
`retry limit reached`. In the demo the LLM then answers with the 15% and says the weather is missing.

The demo uses seed 3, so the first `get_weather` call fails and the retry succeeds every time it is
run. `--random` drops the seed. With the real LLM the tool numbers depend on the order in which the
model asks for the tools.

## Task 4: Audit log

```
python -m agent.audit                 runs the 3 Task 2 tasks with the real LLM and checks the log
python -m agent.audit --offline       the same with the scripted LLM (no token counts)
python -m agent.audit list            every run in the log
python -m agent.audit show <run_id>   the full trail of one run, in order
```

The submission, a printed trail of one run, is saved to `results/audit_trail.txt`.

### The log (`logs/audit_log.jsonl`)

One JSON object per line, with this schema:

| Field | What |
|---|---|
| `run_id` | `run-20261204-120501-8f552e`: date, time and 6 random characters, new for every run |
| `timestamp` | UTC time of the step |
| `step` | 0 = start (the task), 1..n = tool steps, last = final answer or stop |
| `thought` | The LLM's short sentence before the tool call |
| `action` | Tool name, or `start`, `final_answer`, `stop`, `llm_error` |
| `action_input` | The arguments as an object |
| `observation` | The full tool result, the final answer or the stop reason |
| `tokens` | Tokens of the LLM call (prompt + completion) |

JSONL means every step is one `append` to the end of the file, a step that is written stays written
even if the program crashes later, and the file is easy to read line by line or load into pandas.

### log_step and the loops

`log_step(run_id, step, thought, action, action_input, observation, tokens)` masks the values, adds the
timestamp and appends the line. Both loops (`run_agent` from Task 2 and `run_agent_async` from Task 3)
call it at the start, after every tool call, and at the end (final answer, limit or terminal signal).
A failed LLM call is logged as `llm_error` before the error is raised, so even a crash leaves a trace.

When one LLM reply asks for two tools, the tokens go on the first of the two steps and the second gets
0, so the tokens of a run add up to what the LLM really used.

### Checking that every step is stored

`verify_run` reads the log back and checks that a run has exactly start + one record per step + end,
numbered 0..n with no gap. The demo runs the 3 tasks (final answer, limit, approval) and prints:

```
zoho      run-...  final_answer     4/4 records stored (start + 2 steps + end) -> OK
stuck     run-...  max_iterations   10/10 records stored (start + 8 steps + end) -> OK
approval  run-...  terminal_signal  4/4 records stored (start + 2 steps + end) -> OK
Every step stored: yes
Raw email addresses or API keys in the log: 0
```

### Masking

`mask()` goes through every string, also inside dicts and lists, before anything is written:

| Value | In the log |
|---|---|
| `priya@example.com` | `p***@example.com` |
| The `OPENAI_API_KEY` from `.env`, anywhere in a text | `gsk_****` |
| Anything that looks like a key: `gsk_...`, `sk-...`, `pk_...`, `ghp_...` | first 4 characters + `****` |
| `Bearer <token>` | `Bearer ****` |
| A field called `api_key`, `password`, `secret`, `authorization` or `access_token` | `****` |

The first letter and the domain of an email stay, so a reader can still tell `priya@` and `arun@` mails
apart and see the company, without the full address. After the run, `find_leaks` searches the whole
file for any full email address or key that got through.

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
- **The limit counts LLM calls,** not tool calls, because each LLM call costs time and money. One reply
  with two tool calls is one iteration with two steps.
- **Bad tool calls do not stop the loop:** an unknown tool or broken JSON arguments become an
  observation, so the LLM can correct itself on the next step. Only the 3 conditions above stop it.
- **Approval stops the loop instead of waiting inside it,** so the agent never blocks while holding a
  half-finished task; the caller can ask a person and start again.
- **`temperature=0`,** so the same task gives the same steps when it is run again.
- **The system prompt says "use calculate for every calculation",** so the 15% comes from the tool and
  not from the model's own arithmetic.
- **The timeout is raised after the 1 second wait,** like a real timeout, so a failing tool still costs
  its time and the parallel timing stays honest.
- **Only unexpected exceptions (timeouts, crashes) are marked `retryable`.** A `ValueError` such as
  division by zero is returned as a normal error, because retrying the same input gives the same error.
- **The retry limit is checked by the code, not only by the prompt,** so an LLM that ignores the
  instruction still cannot call a failing tool forever. MAX_ITERATIONS is still the last safety net.
- **The LLM call runs in `asyncio.to_thread`,** so the sync Groq client does not block the event loop.
- **Masking happens inside `log_step`,** so no caller can forget it, and the raw value never reaches the
  disk. The masking is one-way: the log cannot be used to recover an address or a key.
- **The start and the end are logged as steps too,** so a trail always shows the task and why the run
  stopped, and a run with a missing end record is visibly unfinished.
- **`logs/` is not committed** (it grows with every run); the one-run trail in `results/` is.

## Setup (Windows)

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
```

Put your Groq key in `OPENAI_API_KEY` in `.env`. Task 1 and the offline mode need no key.

## Tests

```
python -m pytest
```

87 tests: each tool, the unsafe calculator inputs, the registry shape, the schemas, unknown tools,
missing / extra / wrong arguments, JSON arguments, approval, and for the loop: the Zoho task, the limit,
both terminal signals, bad tool calls, two tool calls in one reply, the messages sent back to the LLM
a failed LLM call, and for Task 3: the timing (with a 0.1 s delay so the tests are fast), gather with
an exception, the retry book, recovery after one failure, giving up after 2 retries, a blocked call over
the limit, and a crash in one of three parallel tools, and for Task 4: masking, the JSONL schema, the order of a trail,
every step of the 3 runs stored, tokens per LLM call, a failed LLM call with the key masked, the async
loop, a missing step and a leaked value being detected. No test calls the real LLM. The tests write the
log to a temporary folder.

## Project structure

```
ai-agent/
├── agent/
│   ├── tools.py        the 4 tools (3 mocks and a safe calculator)
│   ├── registry.py     REGISTRY, get_tool_schemas, execute_tool, demo
│   ├── llm.py          chat() with the Groq (OpenAI-compatible) API
│   ├── loop.py         run_agent: the loop, the 3 stops, Thought / Action / Observation
│   ├── async_tools.py  3 async tools (1 second each), get_weather fails at random
│   ├── parallel.py     sequential vs parallel, gather, run_agent_async with retries
│   ├── audit.py        log_step, masking, get_run, verify_run, the 3-task demo
│   └── scripted_llm.py scripted LLMs for the offline mode and the tests
├── tests/
│   ├── test_tools.py
│   ├── test_registry.py
│   ├── test_loop.py
│   ├── test_parallel.py
│   ├── test_audit.py
│   └── conftest.py     the audit log goes to a temporary folder in every test
├── logs/               audit_log.jsonl (not committed)
├── results/            audit_trail.txt, the printed trail of one run
├── requirements.txt
├── .env.example
└── pyproject.toml
```
