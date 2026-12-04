# AI Agent

A simple AI agent that uses tools to finish a task step by step.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Add your Groq API key in `.env`.

## How to run

- Task 1 - Tool registry: `python -m agent.registry`
- Task 2 - Agent loop: `python -m agent.loop`
- Task 3 - Parallel calls and retries: `python -m agent.parallel`
- Task 4 - Audit log: `python -m agent.audit_demo`

## Tests

```
python -m pytest
```

How each file works is explained in `HOW_IT_WORKS.md`.
