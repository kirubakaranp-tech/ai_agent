# AI Agent

A simple AI agent that uses tools to finish tasks, with safety checks.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Add your Groq API key in `.env`.

## How to run

| Task | Command |
|---|---|
| Tool registry | `python -m agent.registry` |
| Agent loop | `python -m agent.loop` |
| Parallel calls and retries | `python -m agent.parallel` |
| Audit log | `python -m agent.audit_demo` |
| Risk levels | `python -m safety.registry` |
| Approval flow | `python -m safety.approval_demo` |
| Input and output guards | `python -m safety.guards_demo` |
| Prompt injection and rate limit | `python -m safety.injection_demo` |
| Router with specialist agents | `python -m multi_agent.router` |

API for approvals and runs: `uvicorn safety.api:app --reload`

## Tests

```
python -m pytest
```

See `HOW_IT_WORKS.md` for a short explanation of each file.
