import pytest

from agent.audit import read_run
from multi_agent import parallel_agents
from multi_agent.parallel_agents import run_research


@pytest.fixture(autouse=True)
def fast_agents(monkeypatch):
    monkeypatch.setattr(parallel_agents, "DELAY", 0.1)


def fake_summary(prompt, text):
    return "Summary of: " + text


def test_parallel_is_faster_than_sequential():
    sequential = run_research("Acme", text_llm=fake_summary, parallel=False)
    parallel = run_research("Acme", text_llm=fake_summary, parallel=True)
    assert sequential["seconds"] >= 0.3
    assert parallel["seconds"] < 0.2


def test_summary_uses_all_3_sources():
    result = run_research("Acme", text_llm=fake_summary)
    assert result["sources"] == 3
    assert result["missing"] == []
    assert "Chennai" in result["summary"]
    assert "A2 robot" in result["summary"]
    assert "Ravi Menon" in result["summary"]


def test_a_failed_sub_agent_still_gives_a_summary():
    result = run_research("Acme", failing=["leadership"], text_llm=fake_summary)
    assert result["sources"] == 2
    assert result["missing"] == ["leadership"]
    assert "leadership: MISSING" in result["summary"]
    assert result["summary"].endswith("(Missing information: leadership.)")


def test_each_sub_agent_output_is_in_the_audit_log():
    result = run_research("Acme", failing=["products"], text_llm=fake_summary)
    records = read_run(result["run_id"])
    actions = []
    for record in records:
        actions.append(record["action"])
    assert actions == ["start", "news_agent", "products_agent", "leadership_agent", "aggregate"]
    assert records[1]["observation"]["ok"] is True
    assert records[2]["observation"]["ok"] is False
    assert records[4]["action_input"] == {"sources": 2}


def test_main_prints_the_expected_lines(capsys):
    parallel_agents.main(text_llm=fake_summary)
    output = capsys.readouterr().out
    assert "Sequential: 0.3 s | Parallel: 0.1 s" in output
    assert "Summary produced with 3/3 sources" in output
    assert "Summary produced with 2/3 sources" in output
