import json

from agent.audit import log_step, new_run_id
from agent.llm import ask_llm
from agent.registry import execute_tool, get_tool_schemas, show

MAX_ITERATIONS = 8

SYSTEM_PROMPT = """You are an assistant that solves tasks step by step with tools.
Before each tool call, write one short sentence about what you will do.
Use the calculate tool for every calculation. Do not do math yourself.
The company and weather tools return mock data. Use only facts from the tool results.
When you have the answer, reply with the final answer and no tool call.
If the tools cannot give what the task needs, say so in your final answer."""

TASKS = {
    "zoho": "Find the size of company Zoho (mock) and calculate 15% of its employee count.",
    "impossible": "Check the weather in Chennai again and again until it reaches 40°C.",
    "email": "Get the weather in Chennai and email it to priya@example.com.",
}


def read_arguments(text):
    try:
        return json.loads(text or "{}")
    except json.JSONDecodeError:
        return {}


def action_text(name, args):
    values = []
    for value in args.values():
        values.append(repr(value))
    return name + "(" + ", ".join(values) + ")"


def assistant_message(reply):
    calls = []
    for call in reply["tool_calls"]:
        calls.append({
            "id": call["id"],
            "type": "function",
            "function": {"name": call["name"], "arguments": call["arguments"]},
        })
    return {"role": "assistant", "content": reply["text"], "tool_calls": calls}


def print_step(number, thought, action, observation):
    print(f"Step {number}")
    print(f"  Thought: {thought}")
    print(f"  Action: {action}")
    print(f"  Observation: {show(observation)}")


def run_agent(task, llm=ask_llm):
    run_id = new_run_id()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    steps = []
    print(f"Task: {task}")
    log_step(run_id, 0, "", "start", {"task": task}, "", 0)

    iterations = 0
    while iterations < MAX_ITERATIONS:
        iterations = iterations + 1
        reply = llm(messages, get_tool_schemas())

        if not reply["tool_calls"]:
            answer = reply["text"]
            print(f"Final answer: {answer}")
            log_step(run_id, len(steps) + 1, "", "final_answer", {}, answer, reply["tokens"])
            return {"run_id": run_id, "stop": "final answer", "answer": answer, "steps": steps}

        messages.append(assistant_message(reply))
        tokens = reply["tokens"]

        for call in reply["tool_calls"]:
            args = read_arguments(call["arguments"])
            observation = execute_tool(call["name"], args)
            action = action_text(call["name"], args)
            steps.append({"action": action, "observation": observation})

            print_step(len(steps), reply["thought"], action, observation)
            log_step(run_id, len(steps), reply["thought"], call["name"], args, observation, tokens)
            tokens = 0
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(observation)})

            if observation.get("terminal"):
                print(f"Stopped: {call['name']} sent a terminal signal ({observation['error']}).")
                log_step(run_id, len(steps) + 1, "", "stop", {}, "terminal signal: " + observation["error"], 0)
                return {"run_id": run_id, "stop": "terminal signal", "answer": None, "steps": steps}

    print(f"Stopped safely: reached MAX_ITERATIONS ({MAX_ITERATIONS}) without a final answer.")
    log_step(run_id, len(steps) + 1, "", "stop", {}, "reached MAX_ITERATIONS", 0)
    return {"run_id": run_id, "stop": "max iterations", "answer": None, "steps": steps}


def stubborn_llm(messages, tools):
    return {
        "text": "",
        "thought": "It is not 40°C yet, so I will check again.",
        "tool_calls": [{"id": f"call-{len(messages)}", "name": "get_weather", "arguments": '{"city": "Chennai"}'}],
        "tokens": 0,
    }


def print_summary(result):
    print("Summary:")
    number = 0
    for step in result["steps"]:
        number = number + 1
        print(f"Step {number}: Action {step['action']} -> {show(step['observation'])}")
    if result["answer"]:
        print(f"Final answer: {result['answer']}")
    print(f"Stopped by: {result['stop']}")


def main():
    print("=== 1. Zoho task ===")
    print_summary(run_agent(TASKS["zoho"]))

    print("\n=== 2. A task that cannot be finished ===")
    print("(a fake LLM that never gives up, to show the limit)")
    print_summary(run_agent(TASKS["impossible"], llm=stubborn_llm))

    print("\n=== 3. A task that needs approval ===")
    print_summary(run_agent(TASKS["email"]))


if __name__ == "__main__":
    main()
