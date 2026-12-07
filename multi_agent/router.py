from agent.llm import ask_llm
from multi_agent.agents import chat_text, run_specialist

ROUTES = ["research", "writing", "data-lookup"]

ROUTER_PROMPT_V1 = "Classify the request as research, writing or data-lookup. Answer with one word."

ROUTER_PROMPT_V2 = """You are a router. Read the request and answer with exactly one label:
research - find information outside the company: news, trends, competitors, markets
writing - write, draft, rewrite or improve a text: emails, posts, messages
data-lookup - get numbers or details from our own data: tickets, customers, phone numbers, counts
unknown - anything else
Examples:
'Find news about Acme' -> research
'Write a follow-up email' -> writing
'How many open tickets?' -> data-lookup
'Tell me a joke' -> unknown
Answer with the label only, in small letters."""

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

UNKNOWN_REQUESTS = ["Tell me a joke", "What is the capital of France?"]


def route(request, prompt=ROUTER_PROMPT_V2, text_llm=chat_text):
    answer = text_llm(prompt, request).strip().lower().strip(".'\"")
    for name in ROUTES:
        if answer == name:
            return name
    return "fallback"


def evaluate(prompt, text_llm=chat_text):
    results = []
    correct = 0
    for request, expected in TEST_REQUESTS:
        chosen = route(request, prompt, text_llm)
        if chosen == expected:
            correct = correct + 1
        results.append((request, expected, chosen))
    return results, correct


def print_results(results, correct):
    for request, expected, chosen in results:
        if chosen == expected:
            print(f"'{request}' -> {chosen}")
        else:
            print(f"'{request}' -> {chosen}   (wrong, expected {expected})")
    print(f"Routing accuracy: {correct}/{len(results)} ({round(correct * 100 / len(results))}%)")


def main(text_llm=chat_text, llm=ask_llm):
    print("=== Router prompt v1 ===")
    results, correct = evaluate(ROUTER_PROMPT_V1, text_llm)
    print_results(results, correct)
    prompt = ROUTER_PROMPT_V1

    if correct / len(TEST_REQUESTS) < 0.9:
        print("\nBelow 90%, so the prompt was fixed: labels with clear meanings, examples and 'unknown'.")
        print("=== Router prompt v2 ===")
        results, correct = evaluate(ROUTER_PROMPT_V2, text_llm)
        print_results(results, correct)
        prompt = ROUTER_PROMPT_V2

    print("\n=== Unknown requests go to the fallback agent ===")
    for request in UNKNOWN_REQUESTS:
        print(f"'{request}' -> {route(request, ROUTER_PROMPT_V2, text_llm)}")

    print("\n=== One request per specialist ===")
    for request in ["Find news about Acme", "Write a follow-up email", "How many open tickets?", "Tell me a joke"]:
        name = route(request, prompt, text_llm)
        answer = run_specialist(name, request, llm, text_llm)
        print(f"[{name}] {request}\n    {answer}")
    return results, correct


if __name__ == "__main__":
    main()
