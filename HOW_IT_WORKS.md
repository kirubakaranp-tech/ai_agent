# How it works

An agent is a loop: ask the LLM, run the tool it asks for, give the result back, and repeat until
the LLM gives the final answer.

## agent/

**tools.py** - 4 simple tools. Company and weather use mock data. `calculate` only allows numbers and
`+ - * / ( )`, so no Python code can run. `send_email` only saves the email in a list.

**registry.py** - `REGISTRY` stores each tool's function, schema and `requires_approval`.
`get_tool_schemas()` makes the tool list for the LLM. `execute_tool()` checks the tool name and
arguments, then runs the tool. It returns an error instead of crashing.

**llm.py** - `ask_llm()` sends the messages to Groq and returns a simple dictionary:
text, thought, tool calls and tokens.

**loop.py** - `run_agent()` is the agent loop. It stops when the LLM gives the final answer,
after 8 rounds, or when a tool needs approval.

**parallel.py** - 3 async tools wait 1 second each. `asyncio.gather()` runs them together
(1 second instead of 3). `get_weather` fails at random; the error goes back to the LLM,
which can retry at most 2 times.

**audit.py** - `log_step()` saves every step as one JSON line in `logs/audit_log.jsonl`.
Emails and API keys are masked first. `get_run()` prints all steps of one run.

**audit_demo.py** - runs 3 tasks and checks that every step was saved.

## safety/

**tools.py** - 8 mock customer tools (search, invoice, phone, ticket, delete, email, refund, export).

**registry.py** - every tool has a risk level:
- READ: runs automatically
- WRITE: runs, then logs and sends a message
- DELETE_SEND: never runs unless `approved=True`

A tool without a valid risk level is blocked.

**pending.py** - SQLite tables in `data/agent.db`: `pending_actions` (actions waiting for a person)
and `runs` (saved conversations).

**agent.py** - when the agent picks a DELETE_SEND tool, it saves a PENDING row and pauses.
`resume_run()` continues after the decision: approved gives the tool result, rejected gives
"Email not sent (rejected by reviewer)".

**api.py** - FastAPI endpoints: `GET /pending-actions`, `POST /pending-actions/{id}/approve`,
`POST /pending-actions/{id}/reject` and `POST /runs`.

**guards.py** - the input guard allows only sales outreach requests and blocks harmful requests and
prompt injection. Emails, phone numbers and Aadhaar-like numbers are masked before the LLM sees them.
The output guard checks the answer. Blocked requests are logged in `logs/blocked_requests.txt`.

**injection.py** - tool results are wrapped in `<tool_output>` tags, and the system message says this
is untrusted data. A fake web result tries to make the agent send customer data, and the agent ignores it.

**rate_limit.py** - at most 5 runs per user per hour (saved in SQLite). Run 6 gets error 429.

**\*_demo.py** - small scripts that show each task.

## multi_agent/

**tools.py** - mock tools: news search, email templates, word count, ticket count and customer lookup.

**agents.py** - 3 specialist agents (research, writing, data-lookup) and a fallback agent. Each has
its own system prompt and only its own tools. `run_specialist()` runs one of them.

**router.py** - `route()` asks the LLM for one label: research, writing or data-lookup. Any other
answer goes to the fallback agent. `evaluate()` routes the 9 test requests and counts the correct ones.
If prompt v1 is below 90%, the fixed prompt v2 is used. v2 explains each label and gives examples.

**orchestrator.py** - `make_plan()` makes 3 steps: research, writing and review. `run_orchestrator()`
gives each step to a sub-agent. `context_for()` builds only what that step needs: the company name for
research, the research notes for writing, and the notes plus the draft for review. No sub-agent sees
the full history. `build_brief()` puts the plan and all outputs together and saves them in `results/`.

**parallel_agents.py** - 3 mock sub-agents (news, products, leadership) each wait 3 seconds.
`run_together()` runs them with `asyncio.gather()`, so it takes 3 seconds instead of 9.
`aggregate()` makes one summary with an LLM call. A failed sub-agent is marked as MISSING, the summary
is still made and says what is missing. Every sub-agent output is saved with `log_step()`.

## tests/

`fake_llm.py` gives fixed LLM answers, so tests never call Groq. There is one test file for each part.
Run `python -m pytest`.
