import pytest

from multi_agent import orchestrator
from multi_agent.orchestrator import run_orchestrator
from tests.fake_llm import specialist_llm


@pytest.fixture(autouse=True)
def temporary_results(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator, "RESULTS_FOLDER", str(tmp_path))


def review_llm(prompt, text):
    return "No problems.\nFinal email: Hi Acme team, can we meet next week?"


def test_plan_context_and_brief():
    result = run_orchestrator("Acme", specialist_llm, review_llm)
    contexts = result["contexts"]
    outputs = result["outputs"]

    assert [step["agent"] for step in result["plan"]] == ["research", "writing", "review"]
    assert contexts["research"].startswith("Find recent news and facts about Acme.")
    assert outputs["research"] in contexts["writing"]
    assert outputs["writing"] in contexts["review"]
    assert "tool_call" not in contexts["writing"]

    for heading in ["## Plan", "## Research notes", "## Draft email", "## Review and final email"]:
        assert heading in result["brief"]
    with open(result["path"], encoding="utf-8") as file:
        assert file.read() == result["brief"]


def test_each_sub_agent_starts_a_fresh_conversation():
    first_calls = []

    def recording_llm(messages, tools):
        if len(messages) == 2:
            first_calls.append([message["role"] for message in messages])
        return specialist_llm(messages, tools)

    run_orchestrator("Acme", recording_llm, review_llm)
    assert first_calls == [["system", "user"], ["system", "user"]]
