import asyncio
import random
import time

import pytest

from agent import parallel
from agent.parallel import MAX_RETRIES, run_agent_async
from tests.fake_llm import answer_reply, parallel_llm, tool_reply


@pytest.fixture(autouse=True)
def fast_tools(monkeypatch):
    monkeypatch.setattr(parallel, "DELAY", 0.1)
    monkeypatch.setattr(parallel, "FAIL_CHANCE", 0)


def test_parallel_is_faster_than_one_by_one(capsys):
    sequential, together = parallel.compare_times()
    assert sequential >= 0.3
    assert together < 0.2
    assert "Sequential: 0.3 s | Parallel: 0.1 s" in capsys.readouterr().out


def test_gather_returns_the_error_as_a_value():
    results = parallel.show_gather_error()
    assert results[0]["employees"] == 18000
    assert isinstance(results[1], TimeoutError)
    assert results[2] == 2700


def test_calls_in_one_reply_run_together():
    calls = [("search_company", {"name": "Zoho"}), ("get_weather", {"city": "Chennai"}),
             ("calculate", {"expression": "18000*0.15"})]
    replies = [tool_reply([], "All three.", calls), answer_reply("Done.")]
    used = []

    def fake_llm(messages, schemas):
        used.append(1)
        return replies[len(used) - 1]

    start = time.time()
    result = asyncio.run(run_agent_async("three tools", llm=fake_llm))
    assert len(result["steps"]) == 3
    assert time.time() - start < 0.2


def test_the_agent_retries_and_succeeds(monkeypatch):
    monkeypatch.setattr(parallel, "FAIL_CHANCE", 0.5)
    random.seed(parallel.DEMO_SEED)
    result = asyncio.run(run_agent_async(parallel.TASK, llm=parallel_llm))
    events = " -> ".join(result["history"]["get_weather"])
    assert events == "Tool 2 failed: timeout -> observation sent to LLM -> retry 1 succeeded"
    assert result["answer"] == "15% of Zoho's employees is 2700. Chennai is 31°C."


def test_the_agent_gives_up_after_2_retries(monkeypatch):
    monkeypatch.setattr(parallel, "FAIL_CHANCE", 1)
    result = asyncio.run(run_agent_async(parallel.TASK, llm=parallel_llm))
    weather_steps = []
    for step in result["steps"]:
        if step["action"].startswith("get_weather"):
            weather_steps.append(step)
    assert len(weather_steps) == 1 + MAX_RETRIES
    assert weather_steps[-1]["observation"]["retries_left"] == 0
    assert result["answer"] == "15% of Zoho's employees is 2700. The weather tool kept failing."
    assert result["history"]["get_weather"][-1] == "LLM answered without it"


def test_a_call_after_the_limit_is_blocked(monkeypatch):
    monkeypatch.setattr(parallel, "FAIL_CHANCE", 1)

    def always_weather(messages, schemas):
        return tool_reply(messages, "Again.", [("get_weather", {"city": "Chennai"})])

    result = asyncio.run(run_agent_async("weather", llm=always_weather))
    assert result["stop"] == "max iterations"
    assert "retry limit reached" in result["steps"][3]["observation"]["error"]
