import json
import os
import re
import uuid
from datetime import datetime

LOG_FILE = os.path.join("logs", "audit_log.jsonl")


def new_run_id():
    return "run-" + uuid.uuid4().hex[:8]


def mask(text):
    api_key = os.getenv("OPENAI_API_KEY", "")
    if len(api_key) > 8:
        text = text.replace(api_key, "****")
    text = re.sub(r"\b(gsk|sk)[_-][A-Za-z0-9_-]{8,}", "****", text)
    text = re.sub(r"[A-Za-z0-9._%+-]+@", "***@", text)
    return text


def log_step(run_id, step, thought, action, action_input, observation, tokens):
    record = {
        "run_id": run_id,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "step": step,
        "thought": thought,
        "action": action,
        "action_input": action_input,
        "observation": observation,
        "tokens": tokens,
    }
    line = mask(json.dumps(record, ensure_ascii=False))

    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as file:
        file.write(line + "\n")
    return json.loads(line)


def step_number(record):
    return record["step"]


def read_run(run_id):
    records = []
    if not os.path.exists(LOG_FILE):
        return records
    with open(LOG_FILE, encoding="utf-8") as file:
        for line in file:
            record = json.loads(line)
            if record["run_id"] == run_id:
                records.append(record)
    records.sort(key=step_number)
    return records


def trail_lines(run_id):
    records = read_run(run_id)
    lines = [f"Audit trail for {run_id}"]
    if records:
        lines.append(f"Task: {records[0]['action_input'].get('task', '')}")

    total_tokens = 0
    for record in records:
        lines.append("")
        lines.append(f"Step {record['step']} | {record['timestamp']} | tokens: {record['tokens']}")
        lines.append(f"  Thought: {record['thought']}")
        lines.append(f"  Action: {record['action']}")
        lines.append(f"  Action input: {record['action_input']}")
        lines.append(f"  Observation: {record['observation']}")
        total_tokens = total_tokens + record["tokens"]

    lines.append("")
    lines.append(f"{len(records)} steps stored, {total_tokens} tokens")
    return lines


def get_run(run_id):
    lines = trail_lines(run_id)
    for line in lines:
        print(line)
    return read_run(run_id)
