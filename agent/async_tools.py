import asyncio
import random

from agent.registry import REGISTRY, check_call, error
from agent.tools import calculate, get_weather, search_company

DELAY_SECONDS = 1.0
FAILURE_RATE = 0.5
rng = random.Random()


async def search_company_async(name):
    await asyncio.sleep(DELAY_SECONDS)
    return search_company(name)


async def get_weather_async(city):
    await asyncio.sleep(DELAY_SECONDS)
    if FAILURE_RATE and rng.random() < FAILURE_RATE:
        raise TimeoutError("timeout")
    return get_weather(city)


async def calculate_async(expression):
    await asyncio.sleep(DELAY_SECONDS)
    return calculate(expression)


ASYNC_TOOLS = {
    "search_company": search_company_async,
    "get_weather": get_weather_async,
    "calculate": calculate_async,
}


async def execute_tool_async(name, args, approved=False):
    args, problem = check_call(name, args, approved)
    if problem:
        return problem
    function = ASYNC_TOOLS.get(name)
    try:
        if function is None:
            return {"ok": True, "result": REGISTRY[name]["fn"](**args)}
        return {"ok": True, "result": await function(**args)}
    except ValueError as problem:
        return error(str(problem))
