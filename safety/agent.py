import json
import sys

from agent.audit import new_run_id
from agent.llm import ask_llm
from agent.loop import assistant_message, read_arguments
from safety import pending
from safety.registry import execute_tool, get_tool_schemas, show

MAX_ITERATIONS = 8

SYSTEM_PROMPT = """You are a customer support assistant that works with tools.
Some tools need a person to approve them first. The tool result tells you what happened.
If a tool result has "rejected": true, do not try again. Reply with its "message" as your final answer.
When the task is done, reply with a short final answer and no tool call."""

TASK = "Send an email to the customer at a@x.com saying: Your refund has been processed."

REJECTED_MESSAGES = {
    "send_email": "Email not sent",
    "delete_customer": "Customer not deleted",
    "refund_payment": "Refund not made",
    "export_report": "Report not exported",
}


def call_text(name, args):
    parts = []
    for key in args:
        parts.append(f"{key}={args[key]}")
    return name + "(" + ", ".join(parts) + ")"


def continue_run(run_id, task, messages, llm):
    iterations = 0
    while iterations < MAX_ITERATIONS:
        iterations = iterations + 1
        reply = llm(messages, get_tool_schemas())

        if not reply["tool_calls"]:
            pending.save_run(run_id, task, messages, "DONE", reply["text"])
            print(f"Final answer: {reply['text']}")
            return {"run_id": run_id, "status": "DONE", "answer": reply["text"]}

        messages.append(assistant_message(reply))
        waiting_id = None
        for call in reply["tool_calls"]:
            args = read_arguments(call["arguments"])
            if waiting_id is not None:
                observation = {"ok": False, "error": "not run, an earlier action is waiting for approval"}
            else:
                observation = execute_tool(call["name"], args)
                if observation.get("error") == "approval required":
                    waiting_id = pending.add_action(run_id, call["name"], args, call["id"])
                    print(f"Agent wants: {call_text(call['name'], args)} -> status PENDING (id {waiting_id})")
                    continue
            print(f"Step: {call_text(call['name'], args)} -> {show(observation)}")
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(observation)})

        if waiting_id is not None:
            pending.save_run(run_id, task, messages, "PAUSED")
            print(f"Run {run_id} is paused until action {waiting_id} is approved or rejected.")
            return {"run_id": run_id, "status": "PAUSED", "pending_id": waiting_id}

    pending.save_run(run_id, task, messages, "STOPPED")
    print(f"Stopped: reached MAX_ITERATIONS ({MAX_ITERATIONS}).")
    return {"run_id": run_id, "status": "STOPPED", "answer": None}


def start_run(task, llm=ask_llm):
    run_id = new_run_id()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    print(f"Task: {task}")
    return continue_run(run_id, task, messages, llm)


def resume_run(action, llm=ask_llm):
    run = pending.load_run(action["run_id"])
    if run is None or run["status"] != "PAUSED":
        return {"run_id": action["run_id"], "status": "NOT_PAUSED"}

    if action["status"] == "APPROVED":
        observation = action["result"]
        print("Approve -> executed, run continues")
    else:
        message = REJECTED_MESSAGES.get(action["tool"], "Action not done") + " (rejected by reviewer)"
        observation = {"ok": False, "rejected": True, "error": "rejected by reviewer", "message": message}
        print("Reject -> the rejection is sent to the agent")

    messages = run["messages"]
    messages.append({"role": "tool", "tool_call_id": action["tool_call_id"], "content": json.dumps(observation)})
    return continue_run(run["run_id"], run["task"], messages, llm)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        start_run(" ".join(sys.argv[1:]))
    else:
        start_run(TASK)
