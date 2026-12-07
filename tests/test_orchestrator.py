import pytest

from multi_agent import orchestrator
from multi_agent.orchestrator import make_plan, run_orchestrator
from tests.fake_llm import specialist_llm


@pytest.fixture(autouse=True)
def temporary_results(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator, "RESULTS_FOLDER", str(tmp_path / "results"))


def review_llm(prompt, text):
    return "No problems.\nFinal email: Hi Acme team, can we meet next week?"


def test_the_plan_has_research_draft_and_review():
    plan = make_plan("Acme")
    agents = []
    for step in plan:
        agents.append(step["agent"])
    assert agents == ["research", "writing", "review"]


def test_each_sub_agent_starts_with_a_fresh_short_conversation():
    first_messages = []

    def recording_llm(messages, tools):
        if len(messages) == 2:
            first_messages.append(list(messages))
        return specialist_llm(messages, tools)

    run_orchestrator("Acme", recording_llm, review_llm)
    assert len(first_messages) == 2
    for messages in first_messages:
        assert [message["role"] for message in messages] == ["system", "user"]


def test_only_the_needed_context_is_passed():
    result = run_orchestrator("Acme", specialist_llm, review_llm)
    contexts = result["contexts"]
    outputs = result["outputs"]

    assert contexts["research"].startswith("Find recent news and facts about Acme.")
    assert outputs["research"] in contexts["writing"]
    assert "tool_call" not in contexts["writing"]
    assert outputs["writing"] in contexts["review"]
    assert outputs["research"] in contexts["review"]
    assert "Plan" not in contexts["review"]


def test_the_final_brief_has_all_parts_and_is_saved():
    result = run_orchestrator("Acme", specialist_llm, review_llm)
    brief = result["brief"]
    for heading in ["# Outreach brief: Acme", "## Plan", "## Research notes", "## Draft email",
                    "## Review and final email"]:
        assert heading in brief
    assert "Acme opens a new office in Chennai" in brief
    with open(result["path"], encoding="utf-8") as file:
        assert file.read() == brief
    assert result["path"].endswith("outreach_brief_acme.md")
