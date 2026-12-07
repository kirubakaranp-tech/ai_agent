import pytest

from agent.audit import read_run
from multi_agent import parallel_agents
from multi_agent.parallel_agents import run_research


@pytest.fixture(autouse=True)
def fast_agents(monkeypatch):
    monkeypatch.setattr(parallel_agents, "DELAY", 0.1)


def fake_summary(prompt, text):
    return "Summary of: " + text


def test_parallel_is_faster_and_uses_3_sources():
    sequential = run_research("Acme", text_llm=fake_summary, parallel=False)
    parallel = run_research("Acme", text_llm=fake_summary)
    assert sequential["seconds"] >= 0.3
    assert parallel["seconds"] < 0.2
    assert parallel["sources"] == 3
    assert "Ravi Menon" in parallel["summary"]


def test_a_failed_sub_agent_is_mentioned_and_logged():
    result = run_research("Acme", failing=["leadership"], text_llm=fake_summary)
    assert result["sources"] == 2
    assert result["summary"].endswith("(Missing information: leadership.)")

    actions = [record["action"] for record in read_run(result["run_id"])]
    assert actions == ["news_agent", "products_agent", "leadership_agent", "aggregate"]


def test_main_prints_the_expected_lines(capsys):
    parallel_agents.main(text_llm=fake_summary)
    output = capsys.readouterr().out
    assert "Sequential: 0.3 s | Parallel: 0.1 s" in output
    assert "Summary produced with 3/3 sources" in output
