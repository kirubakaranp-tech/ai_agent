from multi_agent import router
from multi_agent.agents import AGENTS, run_specialist, run_tool, schemas_for
from multi_agent.router import ROUTER_PROMPT_V1, ROUTER_PROMPT_V2, TEST_REQUESTS, evaluate, route
from multi_agent.tools import count_tickets, get_customer, web_search
from tests.fake_llm import fallback_text_llm, router_v1_llm, router_v2_llm, specialist_llm


def test_there_are_9_test_requests_3_per_type():
    counts = {"research": 0, "writing": 0, "data-lookup": 0}
    for request, expected in TEST_REQUESTS:
        counts[expected] = counts[expected] + 1
    assert counts == {"research": 3, "writing": 3, "data-lookup": 3}


def test_route_reads_the_label():
    assert route("Find news about Acme", text_llm=router_v2_llm) == "research"
    assert route("Write a follow-up email", text_llm=router_v2_llm) == "writing"
    assert route("How many open tickets?", text_llm=router_v2_llm) == "data-lookup"


def test_unknown_or_unclear_answers_go_to_the_fallback():
    assert route("Tell me a joke", text_llm=router_v2_llm) == "fallback"
    assert route("anything", text_llm=lambda prompt, text: "I think it is research and writing") == "fallback"


def test_accuracy_of_the_weak_prompt_is_below_90():
    results, correct = evaluate(ROUTER_PROMPT_V1, router_v1_llm)
    assert correct == 7


def test_accuracy_of_the_fixed_prompt_is_9_of_9():
    results, correct = evaluate(ROUTER_PROMPT_V2, router_v2_llm)
    assert correct == 9


def test_main_switches_to_the_fixed_prompt(capsys):
    def text_llm(prompt, text):
        if prompt == ROUTER_PROMPT_V1:
            return router_v1_llm(prompt, text)
        return fallback_text_llm(prompt, text)

    results, correct = router.main(text_llm, specialist_llm)
    output = capsys.readouterr().out
    assert "Routing accuracy: 7/9 (78%)" in output
    assert "Routing accuracy: 9/9 (100%)" in output
    assert "'Find news about Acme' -> research" in output
    assert "'Write a follow-up email' -> writing" in output
    assert "'How many open tickets?' -> data-lookup" in output
    assert "'Tell me a joke' -> fallback" in output
    assert correct == 9


def test_each_specialist_has_its_own_prompt_and_tools():
    assert schemas_for("research")[0]["function"]["name"] == "web_search"
    assert [schema["function"]["name"] for schema in schemas_for("data-lookup")] == ["count_tickets", "get_customer"]
    assert schemas_for("fallback") == []
    prompts = []
    for name in AGENTS:
        prompts.append(AGENTS[name]["prompt"])
    assert len(set(prompts)) == 4


def test_an_agent_can_not_use_another_agents_tool():
    assert run_tool("writing", "get_customer", {"name": "Priya Raman"}) == {
        "error": "the writing agent can not use get_customer"}


def test_specialists_use_their_tools():
    answer = run_specialist("data-lookup", "How many open tickets?", specialist_llm)
    assert '"count": 3' in answer
    answer = run_specialist("research", "Find news about Acme", specialist_llm)
    assert "Acme opens a new office in Chennai" in answer


def test_the_fallback_agent_answers_without_tools():
    answer = run_specialist("fallback", "Tell me a joke", specialist_llm, fallback_text_llm)
    assert answer == "I can help with research, writing and looking up tickets or customers."


def test_the_tools():
    assert len(web_search("Acme news")) == 2
    assert count_tickets("open") == {"status": "open", "count": 3}
    assert get_customer("priya raman")["phone"] == "9876543210"
    assert "error" in get_customer("Nobody")
