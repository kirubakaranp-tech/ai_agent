from multi_agent import router
from multi_agent.agents import AGENTS, run_specialist, run_tool, schemas_for
from multi_agent.router import ROUTER_PROMPT_V1, ROUTER_PROMPT_V2, evaluate, route
from tests.fake_llm import fallback_text_llm, router_v1_llm, router_v2_llm, specialist_llm


def test_route_and_fallback():
    assert route("Find news about Acme", text_llm=router_v2_llm) == "research"
    assert route("Write a follow-up email", text_llm=router_v2_llm) == "writing"
    assert route("How many open tickets?", text_llm=router_v2_llm) == "data-lookup"
    assert route("Tell me a joke", text_llm=router_v2_llm) == "fallback"


def test_accuracy_weak_and_fixed_prompt():
    assert evaluate(ROUTER_PROMPT_V1, router_v1_llm) == 7
    assert evaluate(ROUTER_PROMPT_V2, router_v2_llm) == 9


def test_main_uses_the_fixed_prompt_below_90(capsys):
    def text_llm(prompt, text):
        if prompt == ROUTER_PROMPT_V1:
            return router_v1_llm(prompt, text)
        return fallback_text_llm(prompt, text)

    assert router.main(text_llm, specialist_llm) == 9
    output = capsys.readouterr().out
    assert "Routing accuracy: 7/9 (78%)" in output
    assert "Routing accuracy: 9/9 (100%)" in output
    assert "[fallback] Tell me a joke" in output


def test_each_agent_has_its_own_prompt_and_tools():
    assert schemas_for("research")[0]["function"]["name"] == "web_search"
    assert schemas_for("fallback") == []
    assert run_tool("writing", "get_customer", {"name": "Priya Raman"}) == {
        "error": "the writing agent can not use get_customer"}
    assert run_specialist("data-lookup", "How many open tickets?", specialist_llm).endswith(": 3")
    assert len(AGENTS) == 4
