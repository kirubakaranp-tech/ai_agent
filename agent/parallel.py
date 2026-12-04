import asyncio
import json
import random
import time

from agent.audit import log_step, new_run_id
from agent.llm import ask_llm
from agent.loop import MAX_ITERATIONS, SYSTEM_PROMPT, action_text, assistant_message, read_arguments
from agent.registry import execute_tool, get_tool_schemas, show
from agent.tools import calculate, get_weather, search_company

DELAY = 1
FAIL_CHANCE = 0.5
MAX_RETRIES = 2
DEMO_SEED = 3

PARALLEL_PROMPT = SYSTEM_PROMPT + """
When you need tools that do not depend on each other, call them in the same reply.
If a tool fails, you may call it again, but at most 2 times.
If "retries_left" is 0, do not call that tool again. Answer with what you have."""

TASK = "Find Zoho's employee count (mock), calculate 15% of it, and get the weather in Chennai."


async def search_company_async(name):
    await asyncio.sleep(DELAY)
    return search_company(name)


async def get_weather_async(city):
    await asyncio.sleep(DELAY)
    if random.random() < FAIL_CHANCE:
        raise TimeoutError("timeout")
    return get_weather(city)


async def calculate_async(expression):
    await asyncio.sleep(DELAY)
    return calculate(expression)


ASYNC_TOOLS = {
    "search_company": search_company_async,
    "get_weather": get_weather_async,
    "calculate": calculate_async,
}


async def run_one_by_one():
    results = []
    results.append(await search_company_async("Zoho"))
    results.append(await get_weather_async("Chennai"))
    results.append(await calculate_async("18000*0.15"))
    return results


async def run_together():
    return await asyncio.gather(
        search_company_async("Zoho"),
        get_weather_async("Chennai"),
        calculate_async("18000*0.15"),
        return_exceptions=True,
    )


def compare_times():
    global FAIL_CHANCE
    old_chance = FAIL_CHANCE
    FAIL_CHANCE = 0

    start = time.time()
    asyncio.run(run_one_by_one())
    sequential = time.time() - start

    start = time.time()
    asyncio.run(run_together())
    parallel = time.time() - start

    FAIL_CHANCE = old_chance
    print(f"Sequential: {sequential:.1f} s | Parallel: {parallel:.1f} s")
    return sequential, parallel


def show_gather_error():
    global FAIL_CHANCE
    old_chance = FAIL_CHANCE
    FAIL_CHANCE = 1
    results = asyncio.run(run_together())
    FAIL_CHANCE = old_chance

    names = ["search_company", "get_weather", "calculate"]
    for number in range(3):
        result = results[number]
        if isinstance(result, Exception):
            print(f"Tool {number + 1} {names[number]}: caught {type(result).__name__}: {result}")
        else:
            print(f"Tool {number + 1} {names[number]}: {result}")
    return results


async def run_tool(name, args):
    if name in ASYNC_TOOLS:
        result = await ASYNC_TOOLS[name](**args)
        return {"ok": True, "result": result}
    return execute_tool(name, args)


async def blocked_tool(name):
    return {"ok": False, "error": f"retry limit reached for {name}, do not call it again", "retries_left": 0}


def add_event(history, name, text):
    if name not in history:
        history[name] = []
    history[name].append(text)


async def run_agent_async(task, llm=ask_llm):
    run_id = new_run_id()
    messages = [
        {"role": "system", "content": PARALLEL_PROMPT},
        {"role": "user", "content": task},
    ]
    failures = {}
    history = {}
    steps = []
    print(f"Task: {task}")
    log_step(run_id, 0, "", "start", {"task": task}, "", 0)

    iterations = 0
    while iterations < MAX_ITERATIONS:
        iterations = iterations + 1
        reply = llm(messages, get_tool_schemas())

        if not reply["tool_calls"]:
            for name in failures:
                if failures[name] > 0:
                    add_event(history, name, "LLM answered without it")
            print(f"Final answer: {reply['text']}")
            log_step(run_id, len(steps) + 1, "", "final_answer", {}, reply["text"], reply["tokens"])
            return {"run_id": run_id, "stop": "final answer", "answer": reply["text"], "steps": steps,
                    "history": history}

        messages.append(assistant_message(reply))
        print(f"Thought: {reply['thought']}")

        jobs = []
        retry_numbers = []
        blocked = []
        for call in reply["tool_calls"]:
            name = call["name"]
            args = read_arguments(call["arguments"])
            failed_before = failures.get(name, 0)
            retry_numbers.append(failed_before)
            if failed_before > MAX_RETRIES:
                jobs.append(blocked_tool(name))
                blocked.append(True)
            else:
                jobs.append(run_tool(name, args))
                blocked.append(False)

        start = time.time()
        results = await asyncio.gather(*jobs, return_exceptions=True)
        print(f"  ({len(jobs)} tool call(s) finished in {time.time() - start:.1f} s)")

        tokens = reply["tokens"]
        for number in range(len(jobs)):
            call = reply["tool_calls"][number]
            name = call["name"]
            args = read_arguments(call["arguments"])
            retry = retry_numbers[number]
            result = results[number]

            if blocked[number]:
                observation = result
                add_event(history, name, "retry limit reached")
            elif isinstance(result, Exception):
                failures[name] = failures.get(name, 0) + 1
                retries_left = max(MAX_RETRIES + 1 - failures[name], 0)
                observation = {"ok": False, "error": str(result), "retries_left": retries_left}
                if retry == 0:
                    add_event(history, name, f"Tool {number + 1} failed: {result}")
                else:
                    add_event(history, name, f"retry {retry} failed: {result}")
                add_event(history, name, "observation sent to LLM")
            else:
                observation = result
                if retry > 0:
                    add_event(history, name, f"retry {retry} succeeded")
                    failures[name] = 0

            action = action_text(name, args)
            if retry > 0 and not blocked[number]:
                action = action + f"  (retry {retry})"
            steps.append({"action": action, "observation": observation})
            print(f"Step {len(steps)}")
            print(f"  Action: {action}")
            print(f"  Observation: {show(observation)}")
            log_step(run_id, len(steps), reply["thought"], name, args, observation, tokens)
            tokens = 0
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(observation)})

            if observation.get("terminal"):
                print(f"Stopped: {name} sent a terminal signal ({observation['error']}).")
                log_step(run_id, len(steps) + 1, "", "stop", {}, "terminal signal: " + observation["error"], 0)
                return {"run_id": run_id, "stop": "terminal signal", "answer": None, "steps": steps,
                        "history": history}

    print(f"Stopped safely: reached MAX_ITERATIONS ({MAX_ITERATIONS}) without a final answer.")
    log_step(run_id, len(steps) + 1, "", "stop", {}, "reached MAX_ITERATIONS", 0)
    return {"run_id": run_id, "stop": "max iterations", "answer": None, "steps": steps, "history": history}


def print_history(result):
    print("Recovery:")
    if not result["history"]:
        print("no tool failed")
    for name in result["history"]:
        print(" -> ".join(result["history"][name]))


def main():
    global FAIL_CHANCE

    print("=== 1. Sequential vs parallel (3 tools, 1 second each) ===")
    compare_times()

    print("\n=== 2. asyncio.gather with return_exceptions=True ===")
    show_gather_error()

    print("\n=== 3. Agent: get_weather fails at random, the error goes back to the LLM ===")
    random.seed(DEMO_SEED)
    result = asyncio.run(run_agent_async(TASK))
    print_history(result)

    print("\n=== 4. Agent: get_weather always fails, so the retry limit stops it ===")
    FAIL_CHANCE = 1
    result = asyncio.run(run_agent_async(TASK))
    print_history(result)
    FAIL_CHANCE = 0.5


if __name__ == "__main__":
    main()
