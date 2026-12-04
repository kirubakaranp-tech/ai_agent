# AI agent: tools, agent loop, parallel calls and audit log

Course project: AI Agents + Multi-Step Workflows.
The code is written to be simple: plain functions, dictionaries and lists.
`HOW_IT_WORKS.md` explains every file and function in plain words.

## Setup (Windows)

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
```

Put your Groq key after `OPENAI_API_KEY=` in `.env`. Task 1 needs no key.

## Task 1: Tool registry

```
python -m agent.registry
```

```
Registered tools: search_company, get_weather, calculate, send_email (approval required)
...
execute_tool('delete_all', {}) -> Error: unknown tool
```

- `agent/tools.py`: the 4 tools. `search_company` and `get_weather` use mock data, `calculate` only
  accepts numbers and `+ - * / ( ) .`, and `send_email` is a mock that only saves the email in a list.
- `agent/registry.py`: `REGISTRY` holds `fn`, `schema` and `requires_approval` for every tool.
  `get_tool_schemas()` builds the list for the LLM. `execute_tool(name, args)` checks that the tool
  exists, the arguments are there and approval is given, and returns an error instead of crashing.

## Task 2: Agent loop and stopping conditions

```
python -m agent.loop
```

```
Step 1: Action search_company('Zoho') -> {..., 'employees': 18000}
Step 2: Action calculate('18000*0.15') -> 2700
Final answer: 15% of Zoho's employees is 2700.
```

`run_agent(task)` in `agent/loop.py` repeats: ask the LLM, run the tool it asks for, add the result
to the messages. Every step prints Thought / Action / Observation. It stops in 3 ways:

| Stop | When |
|---|---|
| final answer | the LLM replies without asking for a tool |
| max iterations | 8 LLM calls without a final answer |
| terminal signal | a tool result has `"terminal": True` (send_email waiting for approval) |

The demo runs 3 tasks: the Zoho task, a task that can never finish (the mock weather is always 31°C,
so it can never reach 40°C), and an email task that stops for approval. A real LLM usually gives up
on the impossible task and says so, so the demo uses a small fake LLM (`stubborn_llm`) that never
gives up, to show that the loop stops at 8.

## Task 3: Parallel execution and error recovery

```
python -m agent.parallel
```

```
Sequential: 3.0 s | Parallel: 1.0 s
Tool 2 failed: timeout -> observation sent to LLM -> retry 1 succeeded
```

- 3 async tools, each waits 1 second. One after another takes 3 seconds; with `asyncio.gather()`
  they wait at the same time, so it takes 1 second.
- `get_weather` fails at random (50%) with a timeout. `return_exceptions=True` makes `gather`
  return the error as a value instead of stopping everything.
- The error goes back to the LLM as the observation, with `retries_left`. The LLM can try again
  or answer without the weather. Each tool gets at most 2 retries; a third retry is blocked.
- `random.seed(3)` makes the demo repeat the same way: the first weather call fails, the retry works.

## Task 4: Audit log

```
python -m agent.audit_demo              runs 3 tasks, checks the log, prints one trail
python -m agent.audit_demo <run_id>     prints the trail of one run
```

- Every step is one line in `logs/audit_log.jsonl` with
  `run_id, timestamp, step, thought, action, action_input, observation, tokens`.
- `log_step(...)` is called on every step of both agent loops, plus a start line (the task) and an
  end line (the answer or why it stopped).
- `get_run(run_id)` prints the whole trail in step order.
- Before a line is written, `mask()` hides email addresses (`***@example.com`) and API keys (`****`).
- The demo checks that every step of the 3 runs is stored and that no email or key is left in the log.
- Submission: the printed trail of the email run is saved to `results/audit_trail.txt`.

## Tests

```
python -m pytest
```

42 tests. They use fake LLM replies from `tests/fake_llm.py`, so no test calls Groq.

## Project structure

```
agent/
  tools.py        Task 1: the 4 tools
  registry.py     Task 1: REGISTRY, get_tool_schemas, execute_tool
  llm.py          ask_llm: one call to Groq, returns a simple dictionary
  loop.py         Task 2: run_agent with the 3 stop conditions
  parallel.py     Task 3: async tools, gather, retries
  audit.py        Task 4: log_step, mask, get_run
  audit_demo.py   Task 4: runs 3 tasks and checks the log
tests/
  fake_llm.py     fake LLM replies for the tests
  conftest.py     every test writes its log to a temporary folder
  test_*.py       one test file per part
HOW_IT_WORKS.md   plain explanation of every file
```
