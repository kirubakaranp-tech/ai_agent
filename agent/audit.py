import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

AUDIT_FILE = Path("logs") / "audit_log.jsonl"
TRAIL_FILE = Path("results") / "audit_trail.txt"
FIELDS = ["run_id", "timestamp", "step", "thought", "action", "action_input", "observation", "tokens"]

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
API_KEY = re.compile(r"\b(?:gsk|sk|pk|xai|ghp)[_-][A-Za-z0-9_-]{8,}")
BEARER = re.compile(r"(Bearer\s+)\S+", re.IGNORECASE)
SENSITIVE_KEYS = {"api_key", "apikey", "password", "secret", "authorization", "access_token"}


def new_run_id():
    return f"run-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


def mask_email(match):
    local, domain = match.group().split("@", 1)
    return f"{local[0]}***@{domain}"


def mask_text(text):
    key = os.getenv("OPENAI_API_KEY", "")
    if len(key) >= 8:
        text = text.replace(key, key[:4] + "****")
    text = API_KEY.sub(lambda match: match.group()[:4] + "****", text)
    text = BEARER.sub(r"\1****", text)
    return EMAIL.sub(mask_email, text)


def mask(value):
    if isinstance(value, dict):
        return {key: "****" if str(key).lower() in SENSITIVE_KEYS else mask(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mask(item) for item in value]
    if isinstance(value, str):
        return mask_text(value)
    return value


def log_step(run_id, step, thought, action, action_input, observation, tokens=None, path=None):
    record = {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "step": step,
        "thought": mask(thought),
        "action": action,
        "action_input": mask(action_input),
        "observation": mask(observation),
        "tokens": tokens,
    }
    path = Path(path or AUDIT_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_log(path=None):
    path = Path(path or AUDIT_FILE)
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def run_records(run_id, path=None):
    records = [record for record in read_log(path) if record["run_id"] == run_id]
    return sorted(records, key=lambda record: record["step"])


def compact(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def format_run(records):
    if not records:
        return ["No steps found for this run."]
    start = records[0]
    task = start["action_input"].get("task", "") if start["action"] == "start" else ""
    total = sum(record["tokens"] or 0 for record in records)
    lines = [f"Audit trail for {start['run_id']}", f"Task: {task}", ""]
    for record in records:
        tokens = "n/a" if record["tokens"] is None else record["tokens"]
        lines.append(f"Step {record['step']} | {record['timestamp']} | tokens: {tokens}")
        lines.append(f"  Thought: {record['thought']}")
        lines.append(f"  Action: {record['action']}")
        lines.append(f"  Action input: {compact(record['action_input'])}")
        lines.append(f"  Observation: {compact(record['observation'])}")
    lines += ["", f"{len(records)} records, {total} tokens"]
    return lines


def get_run(run_id, path=None, show=print):
    records = run_records(run_id, path)
    for line in format_run(records):
        show(line)
    return records


def verify_run(result, path=None):
    records = run_records(result["run_id"], path)
    numbers = [record["step"] for record in records]
    expected = len(result["steps"]) + 2
    return len(records) == expected and numbers == list(range(expected)), len(records), expected


def find_leaks(path=None, key=None):
    path = Path(path or AUDIT_FILE)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    key = key if key is not None else os.getenv("OPENAI_API_KEY", "")
    leaks = [match.group() for match in EMAIL.finditer(text)]
    leaks += [match.group() for match in API_KEY.finditer(text) if not match.group().endswith("****")]
    if len(key) >= 8 and key in text:
        leaks.append("OPENAI_API_KEY")
    return leaks


def list_runs(path=None):
    runs = {}
    for record in read_log(path):
        runs.setdefault(record["run_id"], []).append(record)
    for run_id, records in runs.items():
        start = next((record for record in records if record["action"] == "start"), records[0])
        print(f"{run_id}  {len(records)} records  {start['action_input'].get('task', '')[:60]}")
    return list(runs)


def run_three_tasks(offline):
    from agent import loop

    llms = {}
    if offline:
        from agent.scripted_llm import approval_llm, stuck_llm, zoho_llm
        llms = {"zoho": zoho_llm, "stuck": stuck_llm, "approval": approval_llm}
    results = {}
    for name, task in loop.TASKS.items():
        results[name] = loop.run_agent(task, llm=llms.get(name), show=lambda text: None)
    return results


def main(arguments):
    if arguments[:1] == ["show"] and len(arguments) > 1:
        return get_run(arguments[1])
    if arguments[:1] == ["list"]:
        return list_runs()

    offline = "--offline" in arguments
    if offline:
        print("Offline mode: a scripted LLM plays the model, so there are no token counts.\n")
    try:
        results = run_three_tasks(offline)
    except Exception as problem:
        print(f"The LLM call failed: {type(problem).__name__}: {mask_text(str(problem))[:200]}")
        print("Check OPENAI_API_KEY in .env, or run with --offline. The failed step is in the audit log.")
        return None

    print(f"Ran 3 agent tasks. Every step was written to {AUDIT_FILE}\n")
    all_stored = True
    for name, result in results.items():
        stored, count, expected = verify_run(result)
        all_stored = all_stored and stored
        print(f"{name:9} {result['run_id']}  {result['status']:16} {count}/{expected} records stored "
              f"(start + {len(result['steps'])} steps + end) -> {'OK' if stored else 'MISSING STEPS'}")
    leaks = find_leaks()
    print(f"\nEvery step stored: {'yes' if all_stored else 'no'}")
    print(f"Raw email addresses or API keys in the log: {len(leaks)}")

    print()
    lines = format_run(run_records(results["approval"]["run_id"]))
    for line in lines:
        print(line)
    TRAIL_FILE.parent.mkdir(parents=True, exist_ok=True)
    TRAIL_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSaved this trail to {TRAIL_FILE}. Show any run with: python -m agent.audit show <run_id>")
    return results


if __name__ == "__main__":
    main(sys.argv[1:])
