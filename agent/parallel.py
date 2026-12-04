import asyncio
import json
import sys
import time
from contextlib import contextmanager

from agent import async_tools
from agent.async_tools import execute_tool_async
from agent.audit import log_step, new_run_id
from agent.loop import (MAX_ITERATIONS, SYSTEM_PROMPT, assistant_entry, call_llm, describe_action, finish,
                        get_thought, is_terminal, log_end, parse_arguments, short)
from agent.registry import error, get_tool_schemas

MAX_RETRIES = 2
DEMO_SEED = 3
RANDOM_FAILURE_RATE = 0.5

PARALLEL_PROMPT = SYSTEM_PROMPT + """
- When you need several tools that do not depend on each other, call them all in the same reply.
  They run in parallel.
- If a tool fails with a temporary error ("retryable": true), you may call it again.
  Each tool may be retried at most 2 times.
- If "retries_left" is 0 or the retry limit is reached, do not call that tool again. Answer with what
  you have and say what is missing."""

DEMO_CALLS = [
    ("search_company", {"name": "Zoho"}),
    ("get_weather", {"city": "Chennai"}),
    ("calculate", {"expression": "18000*0.15"}),
]

TASK = "Find Zoho's employee count (mock), calculate 15% of it, and get the current weather in Chennai."


@contextmanager
def failure_rate(rate, seed=None):
    old_rate = async_tools.FAILURE_RATE
    async_tools.FAILURE_RATE = rate
    if seed is not None:
        async_tools.rng.seed(seed)
    try:
        yield
    finally:
        async_tools.FAILURE_RATE = old_rate


async def run_sequential(calls):
    results = []
    for name, args in calls:
        try:
            results.append(await execute_tool_async(name, args))
        except Exception as problem:
            results.append(problem)
    return results


async def run_parallel(calls):
    return await asyncio.gather(*(execute_tool_async(name, args) for name, args in calls), return_exceptions=True)


def timed(coroutine):
    start = time.perf_counter()
    result = asyncio.run(coroutine)
    return result, time.perf_counter() - start


def compare_timing(calls=DEMO_CALLS):
    with failure_rate(0):
        _, sequential = timed(run_sequential(calls))
        _, parallel = timed(run_parallel(calls))
    print(f"Sequential: {sequential:.1f} s | Parallel: {parallel:.1f} s")
    return sequential, parallel


def gather_demo(calls=DEMO_CALLS):
    with failure_rate(1.0):
        results, seconds = timed(run_parallel(calls))
    for number, ((name, _), result) in enumerate(zip(calls, results), start=1):
        if isinstance(result, Exception):
            print(f"Tool {number} {name}: caught {type(result).__name__}({str(result)!r}) as a value, "
                  "the other tools still finished")
        else:
            print(f"Tool {number} {name}: {short(result)}")
    print(f"All {len(calls)} results back in {seconds:.1f} s; gather did not raise.")
    return results


def blocked_call(name):
    async def answer():
        return error(f"retry limit reached: {name} failed {MAX_RETRIES + 1} times. Do not call it again; "
                     "answer with what you have.", retry_limit=True)
    return answer()


class RetryBook:
    def __init__(self):
        self.last_failed = {}
        self.retries = {}
        self.history = {}

    def plan(self, name):
        if not self.last_failed.get(name):
            return 0
        if self.retries.get(name, 0) >= MAX_RETRIES:
            return None
        self.retries[name] = self.retries.get(name, 0) + 1
        return self.retries[name]

    def retries_left(self, name):
        return MAX_RETRIES - self.retries.get(name, 0)

    def note(self, name, text):
        self.history.setdefault(name, []).append(text)

    def failed(self, name, number, retry, problem):
        self.last_failed[name] = True
        if retry:
            self.note(name, f"retry {retry} failed: {problem}")
        else:
            self.note(name, f"Tool {number} failed: {problem}")
        self.note(name, "observation sent to LLM")

    def succeeded(self, name, retry):
        self.last_failed[name] = False
        if retry:
            self.note(name, f"retry {retry} succeeded")

    def lines(self):
        return [" -> ".join(steps) for steps in self.history.values()]


async def run_batch(calls, book, show):
    jobs = []
    for number, call in enumerate(calls, start=1):
        name = call.function.name
        args = parse_arguments(call.function.arguments)
        retry = book.plan(name)
        if retry is None:
            jobs.append((number, call, args, retry, blocked_call(name)))
        else:
            jobs.append((number, call, args, retry,
                         execute_tool_async(name, args if args is not None else call.function.arguments)))

    start = time.perf_counter()
    outcomes = await asyncio.gather(*(job[4] for job in jobs), return_exceptions=True)
    seconds = time.perf_counter() - start
    show(f"  ({len(jobs)} tool calls in parallel, {seconds:.1f} s)" if len(jobs) > 1 else f"  (1 tool call, {seconds:.1f} s)")

    results = []
    for (number, call, args, retry, _), outcome in zip(jobs, outcomes):
        name = call.function.name
        if retry is None:
            observation = outcome
            book.note(name, "retry limit reached")
        elif isinstance(outcome, Exception):
            problem = str(outcome) or type(outcome).__name__
            left = book.retries_left(name)
            observation = error(problem, retryable=left > 0, retries_left=left)
            book.failed(name, number, retry, problem)
        else:
            observation = outcome
            if observation["ok"]:
                book.succeeded(name, retry)
        results.append((call, args, retry, observation))
    return results


async def run_agent_async(task, llm=None, max_iterations=MAX_ITERATIONS, show=print):
    if llm is None:
        from agent.llm import chat
        llm = chat
    messages = [{"role": "system", "content": PARALLEL_PROMPT}, {"role": "user", "content": task}]
    tools = get_tool_schemas()
    book = RetryBook()
    steps = []
    iterations = 0
    run_id = new_run_id()
    log_step(run_id, 0, "(start of run)", "start", {"task": task},
             {"tools": [tool["function"]["name"] for tool in tools]})
    show(f"Task: {task}")

    while iterations < max_iterations:
        iterations += 1
        message = await asyncio.to_thread(call_llm, llm, messages, tools, run_id, len(steps) + 1)
        tokens = getattr(message, "tokens", None)

        if not message.tool_calls:
            answer = " ".join((message.content or "").split()) or "(empty answer)"
            for name, failed in book.last_failed.items():
                if failed:
                    book.note(name, "LLM answered without it")
            show(f"Final answer: {answer}")
            reason = "the LLM gave a final answer"
            log_end(run_id, steps, "final_answer", reason, answer, tokens)
            return {**finish("final_answer", steps, iterations, answer, reason, run_id), "recovery": book.lines()}

        messages.append(assistant_entry(message))
        thought = get_thought(message)
        show(f"Thought: {thought}")
        batch = await run_batch(message.tool_calls, book, show)
        for number, (call, args, retry, observation) in enumerate(batch):
            action = describe_action(call.function.name, args, call.function.arguments)
            label = f" (retry {retry})" if retry else ""
            steps.append({"thought": thought, "action": action, "observation": observation, "retry": retry})
            log_step(run_id, len(steps), thought, call.function.name,
                     args if args is not None else call.function.arguments, observation,
                     tokens if number == 0 else 0)
            show(f"Step {len(steps)}")
            show(f"  Action: {action}{label}")
            show(f"  Observation: {short(observation)}")
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(observation, ensure_ascii=False)})
        terminal = [observation for _, _, _, observation in batch if is_terminal(observation)]
        if terminal:
            reason = f"a tool returned a terminal signal ({terminal[0].get('error', 'terminal')})"
            show(f"Stopped: {reason}.")
            log_end(run_id, steps, "terminal_signal", reason)
            return {**finish("terminal_signal", steps, iterations, reason=reason, run_id=run_id),
                    "recovery": book.lines()}

    reason = f"reached MAX_ITERATIONS ({max_iterations}) without a final answer"
    show(f"Stopped safely: {reason}.")
    log_end(run_id, steps, "max_iterations", reason)
    return {**finish("max_iterations", steps, iterations, reason=reason, run_id=run_id),
            "recovery": book.lines()}


def run_demo_agent(llm, rate, seed):
    with failure_rate(rate, seed):
        result = asyncio.run(run_agent_async(TASK, llm=llm))
    print("\nRecovery")
    for line in result["recovery"] or ["no tool failed"]:
        print(line)
    print(f"Stop reason: {result['status']}, LLM calls: {result['iterations']}")
    return result


def main(arguments):
    offline = "--offline" in arguments
    seed = None if "--random" in arguments else DEMO_SEED
    llm = None
    if offline:
        from agent.scripted_llm import parallel_llm
        llm = parallel_llm
        print("Offline mode: a scripted LLM plays the model, the tools and the loop are real.")

    print("\n1. Sequential vs parallel (3 tools, 1 second each)")
    timing = compare_timing()
    print("\n2. asyncio.gather(..., return_exceptions=True) when get_weather fails")
    gather_demo()
    try:
        print(f"\n3. Agent: get_weather fails at random ({int(RANDOM_FAILURE_RATE * 100)}%), "
              "the error goes back to the LLM")
        recovered = run_demo_agent(llm, RANDOM_FAILURE_RATE, seed)
        print("\n4. Agent: get_weather always fails, so the retry limit of 2 stops it")
        gave_up = run_demo_agent(llm, 1.0, seed)
    except Exception as problem:
        print(f"The LLM call failed: {type(problem).__name__}: {str(problem)[:200]}")
        print("Check OPENAI_API_KEY in .env, or run with --offline.")
        return None
    return {"timing": timing, "recovered": recovered, "gave_up": gave_up}


if __name__ == "__main__":
    main(sys.argv[1:])
