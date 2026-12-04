import json
import sys

from agent.audit import log_step, new_run_id
from agent.registry import execute_tool, get_tool_schemas

MAX_ITERATIONS = 8

SYSTEM_PROMPT = """You are a helpful assistant that solves tasks step by step with tools.
- Before every tool call, write one short sentence in your message saying what you will do and why.
- Use the calculate tool for every calculation. Never do math in your head.
- Use only facts from the tool results. The company and weather tools return mock data.
- When you have everything you need, reply with the final answer in one or two sentences and no tool call.
- If a tool cannot give what the task needs, say so in your final answer instead of trying forever."""

TASKS = {
    "zoho": "Find the size of company Zoho (mock) and calculate 15% of its employee count.",
    "stuck": "Check the weather in Chennai again and again until the temperature reaches 40°C, "
             "then tell me the exact time it happened.",
    "approval": "Get the weather in Chennai and email it to priya@example.com.",
}


def parse_arguments(text):
    try:
        args = json.loads(text or "{}")
    except json.JSONDecodeError:
        return None
    return args if isinstance(args, dict) else None


def describe_action(name, args, raw_text):
    if args is None:
        return f"{name}({raw_text})"
    return f"{name}({', '.join(repr(value) for value in args.values())})"


def short(observation):
    if not observation["ok"]:
        return f"Error: {observation['error']}"
    result = observation["result"]
    if isinstance(result, dict) and "result" in result:
        return str(result["result"])
    if isinstance(result, dict):
        fields = [f"{key}: {value}" for key, value in result.items() if key not in ("found", "source")]
        return "{" + ", ".join(fields) + "}"
    return str(result)


def get_thought(message):
    text = (message.content or "").strip() or (getattr(message, "reasoning", None) or "").strip()
    if not text:
        return "(no thought given)"
    first = " ".join(text.split()).split(". ")[0]
    return first if len(first) <= 200 else first[:197] + "..."


def is_terminal(observation):
    if observation.get("needs_approval"):
        return True
    result = observation.get("result")
    return isinstance(result, dict) and result.get("terminal") is True


def assistant_entry(message):
    return {
        "role": "assistant",
        "content": message.content or "",
        "tool_calls": [
            {"id": call.id, "type": "function",
             "function": {"name": call.function.name, "arguments": call.function.arguments or "{}"}}
            for call in message.tool_calls
        ],
    }


def finish(status, steps, iterations, answer=None, reason="", run_id=None):
    return {"status": status, "answer": answer, "reason": reason, "steps": steps, "iterations": iterations,
            "run_id": run_id}


def call_llm(llm, messages, tools, run_id, step):
    try:
        return llm(messages, tools)
    except Exception as problem:
        log_step(run_id, step, "(the LLM call failed)", "llm_error", {}, {"error": str(problem)})
        raise


def log_end(run_id, steps, status, reason, answer=None, tokens=0):
    observation = {"status": status, "reason": reason}
    if answer is not None:
        observation["answer"] = answer
    action = "final_answer" if status == "final_answer" else "stop"
    log_step(run_id, len(steps) + 1, "(end of run)", action, {}, observation, tokens)


def run_agent(task, llm=None, max_iterations=MAX_ITERATIONS, show=print):
    if llm is None:
        from agent.llm import chat
        llm = chat
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": task}]
    tools = get_tool_schemas()
    steps = []
    iterations = 0
    run_id = new_run_id()
    tool_names = [tool["function"]["name"] for tool in tools]
    log_step(run_id, 0, "(start of run)", "start", {"task": task}, {"tools": tool_names})
    show(f"Task: {task}")

    while iterations < max_iterations:
        iterations += 1
        message = call_llm(llm, messages, tools, run_id, len(steps) + 1)
        tokens = getattr(message, "tokens", None)

        if not message.tool_calls:
            answer = " ".join((message.content or "").split()) or "(empty answer)"
            show(f"Final answer: {answer}")
            reason = "the LLM gave a final answer"
            log_end(run_id, steps, "final_answer", reason, answer, tokens)
            return finish("final_answer", steps, iterations, answer, reason, run_id)

        messages.append(assistant_entry(message))
        thought = get_thought(message)
        for number, call in enumerate(message.tool_calls):
            args = parse_arguments(call.function.arguments)
            observation = execute_tool(call.function.name, args if args is not None else call.function.arguments)
            action = describe_action(call.function.name, args, call.function.arguments)
            steps.append({"thought": thought, "action": action, "observation": observation})
            log_step(run_id, len(steps), thought, call.function.name,
                     args if args is not None else call.function.arguments, observation,
                     tokens if number == 0 else 0)
            show(f"Step {len(steps)}")
            show(f"  Thought: {thought}")
            show(f"  Action: {action}")
            show(f"  Observation: {short(observation)}")
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(observation, ensure_ascii=False)})
            if is_terminal(observation):
                reason = f"{call.function.name} returned a terminal signal ({observation.get('error', 'terminal')})"
                show(f"Stopped: {reason}.")
                log_end(run_id, steps, "terminal_signal", reason)
                return finish("terminal_signal", steps, iterations, reason=reason, run_id=run_id)

    reason = f"reached MAX_ITERATIONS ({max_iterations}) without a final answer"
    show(f"Stopped safely: {reason}.")
    log_end(run_id, steps, "max_iterations", reason)
    return finish("max_iterations", steps, iterations, reason=reason, run_id=run_id)


def print_summary(result):
    print("\nSummary")
    for number, step in enumerate(result["steps"], start=1):
        print(f"Step {number}: Action {step['action']} -> {short(step['observation'])}")
    if result["answer"]:
        print(f"Final answer: {result['answer']}")
    print(f"Stop reason: {result['status']} ({result['reason']}), LLM calls: {result['iterations']}")


def main(arguments):
    offline = "--offline" in arguments
    names = [name for name in arguments if not name.startswith("--")] or list(TASKS)
    llms = {}
    if offline:
        from agent.scripted_llm import approval_llm, stuck_llm, zoho_llm
        llms = {"zoho": zoho_llm, "stuck": stuck_llm, "approval": approval_llm}
        print("Offline mode: a scripted LLM plays the model, the tools and the loop are real.\n")

    results = {}
    for name in names:
        if name not in TASKS:
            print(f"Unknown task {name}. Use one of {', '.join(TASKS)}.")
            return None
        print("=" * 70)
        try:
            results[name] = run_agent(TASKS[name], llm=llms.get(name))
        except Exception as error:
            print(f"The LLM call failed: {type(error).__name__}: {str(error)[:200]}")
            print("Check OPENAI_API_KEY in .env, or run with --offline.")
            return None
        print_summary(results[name])
        print()
    return results


if __name__ == "__main__":
    main(sys.argv[1:])
