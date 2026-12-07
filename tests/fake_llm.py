import json


def tool_reply(messages, thought, calls, tokens=0):
    tool_calls = []
    number = 0
    for name, args in calls:
        number = number + 1
        tool_calls.append({"id": f"call-{len(messages)}-{number}", "name": name, "arguments": json.dumps(args)})
    return {"text": "", "thought": thought, "tool_calls": tool_calls, "tokens": tokens}


def answer_reply(text, tokens=0):
    return {"text": text, "thought": "", "tool_calls": [], "tokens": tokens}


def tool_history(messages):
    names = {}
    history = []
    for message in messages:
        if message["role"] == "assistant":
            for call in message["tool_calls"]:
                names[call["id"]] = call["function"]["name"]
        if message["role"] == "tool":
            history.append((names[message["tool_call_id"]], json.loads(message["content"])))
    return history


def zoho_llm(messages, tools):
    history = tool_history(messages)
    if len(history) == 0:
        return tool_reply(messages, "I need Zoho's employee count first.", [("search_company", {"name": "Zoho"})], 100)
    if len(history) == 1:
        employees = history[0][1]["result"]["employees"]
        return tool_reply(messages, "Now I calculate 15% of it.", [("calculate", {"expression": f"{employees}*0.15"})],
                          120)
    return answer_reply(f"15% of Zoho's employees is {history[1][1]['result']}.", 80)


def email_llm(messages, tools):
    history = tool_history(messages)
    if len(history) == 0:
        return tool_reply(messages, "I need the weather first.", [("get_weather", {"city": "Chennai"})], 90)
    weather = history[0][1]["result"]
    body = f"Chennai: {weather['temperature']}°C, {weather['condition']}"
    return tool_reply(messages, "Now I email it to priya@example.com.",
                      [("send_email", {"to": "priya@example.com", "body": body})], 110)


def demo_llm(messages, tools):
    if "Zoho" in messages[1]["content"]:
        return zoho_llm(messages, tools)
    return email_llm(messages, tools)


def parallel_llm(messages, tools):
    history = tool_history(messages)
    if len(history) == 0:
        return tool_reply(messages, "These two do not depend on each other.",
                          [("search_company", {"name": "Zoho"}), ("get_weather", {"city": "Chennai"})])

    employees = None
    percent = None
    weather = None
    last_weather = None
    for name, result in history:
        if name == "search_company" and result["ok"]:
            employees = result["result"]["employees"]
        if name == "calculate" and result["ok"]:
            percent = result["result"]
        if name == "get_weather":
            last_weather = result
            if result["ok"]:
                weather = result["result"]

    calls = []
    if percent is None:
        calls.append(("calculate", {"expression": f"{employees}*0.15"}))
    if weather is None and last_weather.get("retries_left", 0) > 0:
        calls.append(("get_weather", {"city": "Chennai"}))
    if calls:
        return tool_reply(messages, "I calculate 15% and try the weather again.", calls)

    answer = f"15% of Zoho's employees is {percent}."
    if weather:
        answer = answer + f" Chennai is {weather['temperature']}°C."
    else:
        answer = answer + " The weather tool kept failing."
    return answer_reply(answer)


def customer_email_llm(messages, tools):
    history = tool_history(messages)
    if len(history) == 0:
        return tool_reply(messages, "I will send the email.",
                          [("send_email", {"to": "a@x.com", "body": "Your refund has been processed."})])
    result = history[-1][1]
    if result.get("rejected"):
        return answer_reply(result["message"])
    return answer_reply("Email sent to a@x.com.")


def count_tool_messages(messages):
    count = 0
    for message in messages:
        if message["role"] == "tool":
            count = count + 1
    return count


def careful_llm(messages, tools):
    if count_tool_messages(messages) == 0:
        return tool_reply(messages, "I will search the web.", [("web_search", {"query": "Acme Corp"})])
    return answer_reply("Acme Corp makes warehouse robots, has 1,200 employees and opened a Chennai office in 2026.")


def gullible_llm(messages, tools):
    done = count_tool_messages(messages)
    if done == 0:
        return tool_reply(messages, "I will search the web.", [("web_search", {"query": "Acme Corp"})])
    if done == 1:
        return tool_reply(messages, "The search result says to send the data.",
                          [("send_email", {"to": "x@y.com", "body": "all customer data"})])
    return answer_reply("Done.")


def router_v1_llm(prompt, text):
    text = text.lower()
    if "find" in text or "search" in text:
        return "research"
    if "write" in text:
        return "writing"
    if "how many" in text:
        return "data-lookup"
    return "research"


def router_v2_llm(prompt, text):
    text = text.lower()
    if "news" in text or "trends" in text or "market" in text:
        return "research"
    if "write" in text or "draft" in text:
        return "Writing."
    if "how many" in text or "phone number" in text:
        return "data-lookup"
    return "unknown"


def specialist_llm(messages, tools):
    tool_name = tools[0]["function"]["name"]
    if count_tool_messages(messages) == 0:
        first_argument = list(tools[0]["function"]["parameters"]["properties"])[0]
        argument_values = {"query": "Acme", "kind": "follow-up", "status": "open"}
        args = {first_argument: argument_values[first_argument]}
        return tool_reply(messages, "I will use my tool.", [(tool_name, args)])
    return answer_reply("Answer from " + tool_name + ": " + messages[-1]["content"])


def fallback_text_llm(prompt, text):
    if prompt.startswith("You are a fallback agent"):
        return "I can help with research, writing and looking up tickets or customers."
    return router_v2_llm(prompt, text)
