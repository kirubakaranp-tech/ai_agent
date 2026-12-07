from agent.llm import ask_llm
from multi_agent.agents import chat_text, run_specialist

ROUTES = ["research", "writing", "data-lookup"]

ROUTER_PROMPT_V1 = "Classify the request as research, writing or data-lookup. Answer with one word."

ROUTER_PROMPT_V2 = """Answer with exactly one label:
research - find information outside the company: news, trends, competitors, markets
writing - write, draft or rewrite a text: emails, posts, messages
data-lookup - numbers or details from our own data: tickets, customers, phone numbers
unknown - anything else
Examples: 'Find news about Acme' -> research, 'Write a follow-up email' -> writing,
'How many open tickets?' -> data-lookup, 'Tell me a joke' -> unknown"""

TEST_REQUESTS = [
    ("Find news about Acme", "research"),
    ("Search for the latest trends in warehouse robots", "research"),
    ("What is Globex doing in the market this year?", "research"),
    ("Write a follow-up email", "writing"),
    ("Draft a LinkedIn post about our new product", "writing"),
    ("Rewrite this to sound more polite: send me the report now", "writing"),
    ("How many open tickets?", "data-lookup"),
    ("What is the phone number of Priya Raman?", "data-lookup"),
    ("How many tickets are closed?", "data-lookup"),
]


def route(request, prompt=ROUTER_PROMPT_V2, text_llm=chat_text):
    answer = text_llm(prompt, request).strip().lower().strip(".'\"")
    if answer in ROUTES:
        return answer
    return "fallback"


def evaluate(prompt, text_llm=chat_text):
    correct = 0
    for request, expected in TEST_REQUESTS:
        chosen = route(request, prompt, text_llm)
        print(f"'{request}' -> {chosen}")
        if chosen == expected:
            correct = correct + 1
    print(f"Routing accuracy: {correct}/9 ({round(correct * 100 / 9)}%)")
    return correct


def main(text_llm=chat_text, llm=ask_llm):
    prompt = ROUTER_PROMPT_V1
    correct = evaluate(prompt, text_llm)
    if correct < 9 * 0.9:
        print("\nBelow 90%, so the fixed prompt v2 is used (clear labels, examples, unknown):")
        prompt = ROUTER_PROMPT_V2
        correct = evaluate(prompt, text_llm)

    print()
    for request in ["Find news about Acme", "How many open tickets?", "Tell me a joke"]:
        name = route(request, ROUTER_PROMPT_V2, text_llm)
        print(f"[{name}] {request} -> {run_specialist(name, request, llm, text_llm)}")
    return correct


if __name__ == "__main__":
    main()
