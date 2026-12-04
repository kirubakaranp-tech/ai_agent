import asyncio
import time
from types import SimpleNamespace

import pytest

from agent import async_tools, llm, parallel, tools
from agent.async_tools import execute_tool_async
from agent.parallel import MAX_RETRIES, RetryBook, failure_rate, run_agent_async
from agent.scripted_llm import final_message, parallel_llm, tool_call_message, tool_calls_message

DELAY = 0.1


@pytest.fixture(autouse=True)
def fast_tools(monkeypatch):
    monkeypatch.setattr(async_tools, "DELAY_SECONDS", DELAY)
    monkeypatch.setattr(async_tools, "FAILURE_RATE", 0)
    monkeypatch.setattr(tools, "sent_emails", [])


def quiet(text):
    pass


def run(coroutine):
    return asyncio.run(coroutine)


def test_the_3_async_tools_sleep_and_return_the_same_results():
    assert run(execute_tool_async("search_company", {"name": "Zoho"}))["result"]["employees"] == 18000
    assert run(execute_tool_async("get_weather", {"city": "Chennai"}))["result"]["temperature_c"] == 31
    start = time.perf_counter()
    assert run(execute_tool_async("calculate", {"expression": "18000*0.15"}))["result"]["result"] == 2700
    assert time.perf_counter() - start >= DELAY


def test_async_calls_get_the_same_checks_as_task_1():
    assert run(execute_tool_async("delete_all", {}))["error"] == "unknown tool"
    assert run(execute_tool_async("get_weather", {}))["error"] == "missing argument 'city' for get_weather"
    assert run(execute_tool_async("calculate", {"expression": "1/0"}))["error"] == "division by zero"
    assert run(execute_tool_async("send_email", {"to": "a@b.com", "body": "Hi"}))["needs_approval"] is True
    assert run(execute_tool_async("send_email", {"to": "a@b.com", "body": "Hi"}, approved=True))["ok"] is True


def test_parallel_takes_one_delay_and_sequential_takes_three(capsys):
    sequential, parallel_time = parallel.compare_timing()
    assert sequential >= 3 * DELAY
    assert parallel_time < 2 * DELAY
    assert capsys.readouterr().out.startswith("Sequential: 0.3 s | Parallel: 0.1 s")


def test_gather_returns_the_exception_instead_of_raising():
    results = parallel.gather_demo()
    assert isinstance(results[1], TimeoutError)
    assert str(results[1]) == "timeout"
    assert results[0]["ok"] and results[2]["ok"]


def test_failure_rate_is_put_back_and_the_seed_makes_it_repeatable():
    with failure_rate(0.5, seed=parallel.DEMO_SEED):
        first = [async_tools.rng.random() < 0.5 for _ in range(2)]
    assert first == [True, False]
    assert async_tools.FAILURE_RATE == 0


def test_retry_book_allows_2_retries_per_tool():
    book = RetryBook()
    assert book.plan("get_weather") == 0
    book.failed("get_weather", 2, 0, "timeout")
    assert book.plan("get_weather") == 1
    book.failed("get_weather", 1, 1, "timeout")
    assert book.plan("get_weather") == 2
    book.failed("get_weather", 1, 2, "timeout")
    assert book.plan("get_weather") is None
    assert book.plan("calculate") == 0
    assert book.retries_left("get_weather") == 0


def test_agent_recovers_with_a_retry(monkeypatch):
    with failure_rate(0.5, seed=parallel.DEMO_SEED):
        result = run(run_agent_async(parallel.TASK, llm=parallel_llm, show=quiet))
    assert result["status"] == "final_answer"
    assert result["recovery"] == ["Tool 2 failed: timeout -> observation sent to LLM -> retry 1 succeeded"]
    assert result["answer"] == "15% of Zoho's 18000 employees is 2700. Chennai is 31°C, humid and partly cloudy."
    failed = result["steps"][1]["observation"]
    assert failed == {"ok": False, "error": "timeout", "retryable": True, "retries_left": 2}
    assert [step["retry"] for step in result["steps"]] == [0, 0, 0, 1]


def test_agent_gives_up_after_2_retries_and_answers_without_the_tool():
    with failure_rate(1.0):
        result = run(run_agent_async(parallel.TASK, llm=parallel_llm, show=quiet))
    assert result["status"] == "final_answer"
    assert "could not get the Chennai weather" in result["answer"]
    weather = [step for step in result["steps"] if step["action"].startswith("get_weather")]
    assert [step["retry"] for step in weather] == [0, 1, 2]
    assert weather[-1]["observation"]["retries_left"] == 0
    assert weather[-1]["observation"]["retryable"] is False
    assert result["recovery"][0].endswith("retry 2 failed: timeout -> observation sent to LLM -> LLM answered without it")


def test_a_call_over_the_limit_is_blocked_and_not_run(monkeypatch):
    runs = []

    async def always_timeout(city):
        runs.append(city)
        raise TimeoutError("timeout")

    monkeypatch.setitem(async_tools.ASYNC_TOOLS, "get_weather", always_timeout)
    def stubborn(messages, schemas):
        return tool_call_message("Again.", "get_weather", {"city": "Chennai"}, len(messages))

    result = run(run_agent_async("weather", llm=stubborn, max_iterations=5, show=quiet))
    assert len(runs) == 1 + MAX_RETRIES
    assert result["steps"][3]["observation"]["retry_limit"] is True
    assert result["status"] == "max_iterations"


def test_calls_in_one_reply_really_run_at_the_same_time():
    three = tool_calls_message("All three.", parallel.DEMO_CALLS)
    replies = iter([three, final_message("Done.")])
    start = time.perf_counter()
    result = run(run_agent_async("three", llm=lambda messages, schemas: next(replies), show=quiet))
    assert len(result["steps"]) == 3
    assert time.perf_counter() - start < 2 * DELAY


def test_a_crash_in_one_tool_does_not_lose_the_others(monkeypatch):
    async def broken(expression):
        raise RuntimeError("service down")

    monkeypatch.setitem(async_tools.ASYNC_TOOLS, "calculate", broken)
    replies = iter([tool_calls_message("All three.", parallel.DEMO_CALLS), final_message("Partly done.")])
    result = run(run_agent_async("three", llm=lambda messages, schemas: next(replies), show=quiet))
    observations = [step["observation"] for step in result["steps"]]
    assert observations[0]["ok"] and observations[1]["ok"]
    assert observations[2] == {"ok": False, "error": "service down", "retryable": True, "retries_left": 2}


def test_approval_is_still_a_terminal_signal():
    reply = tool_call_message("Email.", "send_email", {"to": "a@b.com", "body": "Hi"})
    result = run(run_agent_async("email", llm=lambda messages, schemas: reply, show=quiet))
    assert result["status"] == "terminal_signal"
    assert tools.sent_emails == []


def test_offline_demo_prints_the_expected_lines(capsys):
    results = parallel.main(["--offline"])
    output = capsys.readouterr().out
    assert "Sequential: 0.3 s | Parallel: 0.1 s" in output
    assert "Tool 2 failed: timeout -> observation sent to LLM -> retry 1 succeeded" in output
    assert results["gave_up"]["status"] == "final_answer"


def test_main_reports_a_failed_llm_call(monkeypatch, capsys):
    def broken_chat(messages, schemas):
        raise RuntimeError("401 invalid api key")

    monkeypatch.setattr(llm, "chat", broken_chat)
    assert parallel.main([]) is None
    assert "Check OPENAI_API_KEY in .env, or run with --offline." in capsys.readouterr().out


def test_scripted_llm_uses_unique_call_ids():
    first = parallel_llm([{"role": "system", "content": ""}, {"role": "user", "content": "task"}], [])
    assert [call.id for call in first.tool_calls] == ["call-1", "call-2"]
    assert isinstance(first, SimpleNamespace)
