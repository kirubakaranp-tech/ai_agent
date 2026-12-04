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
- Risk levels: `python -m safety.registry`

## Risk levels

| Risk | Tools | What happens |
|---|---|---|
| READ | search_customer, read_invoice | runs automatically |
| WRITE | update_phone, create_ticket | runs, then log + message |
| DELETE_SEND | delete_customer, send_email, refund_payment, export_report | never runs without approval |

The full table with the reason for each tool is saved in `results/risk_classification.md`.

## Tests

```
python -m pytest
```

How each file works is explained in `HOW_IT_WORKS.md`.
