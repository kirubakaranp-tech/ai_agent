import os
import re
import sys

from agent import audit
from agent.audit import get_run, read_run, trail_lines
from agent.llm import ask_llm
from agent.loop import TASKS, run_agent, stubborn_llm

TRAIL_FILE = os.path.join("results", "audit_trail.txt")


def all_steps_stored(result):
    records = read_run(result["run_id"])
    expected = len(result["steps"]) + 2
    return len(records) == expected, len(records), expected


def find_unmasked_values():
    with open(audit.LOG_FILE, encoding="utf-8") as file:
        text = file.read()
    found = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", text)
    api_key = os.getenv("OPENAI_API_KEY", "")
    if len(api_key) > 8 and api_key in text:
        found.append("OPENAI_API_KEY")
    return found


def save_trail(run_id):
    os.makedirs(os.path.dirname(TRAIL_FILE), exist_ok=True)
    with open(TRAIL_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(trail_lines(run_id)) + "\n")


def main(llm=ask_llm):
    results = {
        "zoho": run_agent(TASKS["zoho"], llm=llm),
        "impossible": run_agent(TASKS["impossible"], llm=stubborn_llm),
        "email": run_agent(TASKS["email"], llm=llm),
    }

    print(f"\nRan 3 agent tasks. Every step was written to {audit.LOG_FILE}")
    for name in results:
        result = results[name]
        stored, count, expected = all_steps_stored(result)
        status = "OK" if stored else "MISSING STEPS"
        print(f"{name:10} {result['run_id']}  stopped by {result['stop']:15} {count}/{expected} records -> {status}")

    unmasked = find_unmasked_values()
    print(f"Email addresses or API keys that are not masked: {len(unmasked)}")

    print()
    get_run(results["email"]["run_id"])
    save_trail(results["email"]["run_id"])
    print(f"\nSaved this trail to {TRAIL_FILE}")
    return results


if __name__ == "__main__":
    if len(sys.argv) > 1:
        get_run(sys.argv[1])
    else:
        main()
