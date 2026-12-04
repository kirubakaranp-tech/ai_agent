import json
from types import SimpleNamespace


def tool_call_message(thought, name, args, number=1):
    call = SimpleNamespace(id=f"call-{number}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))
    return SimpleNamespace(content=thought, tool_calls=[call])


def final_message(answer):
    return SimpleNamespace(content=answer, tool_calls=None)


def last_observation(messages):
    for message in reversed(messages):
        if message["role"] == "tool":
            return json.loads(message["content"])
    return None


def zoho_llm(messages, tools):
    observation = last_observation(messages)
    if observation is None:
        return tool_call_message("I need the employee count of Zoho first.", "search_company", {"name": "Zoho"}, 1)
    result = observation.get("result", {})
    if "employees" in result:
        expression = f"{result['employees']}*0.15"
        return tool_call_message("Zoho has the employee count now; I will calculate 15% of it.", "calculate",
                                 {"expression": expression}, 2)
    return final_message(f"15% of Zoho's employees is {result['result']}.")


def stuck_llm(messages, tools):
    turn = sum(1 for message in messages if message["role"] == "tool") + 1
    return tool_call_message("The temperature is still below 40°C, so I will check again.", "get_weather",
                             {"city": "Chennai"}, turn)


def approval_llm(messages, tools):
    observation = last_observation(messages)
    if observation is None:
        return tool_call_message("I need the weather first.", "get_weather", {"city": "Chennai"}, 1)
    weather = observation["result"]
    body = f"Weather in Chennai: {weather['temperature_c']}°C, {weather['condition']}."
    return tool_call_message("Now I can email the weather to Priya.", "send_email",
                             {"to": "priya@example.com", "body": body}, 2)


def tool_calls_message(thought, calls, first_number=1):
    tool_calls = [SimpleNamespace(id=f"call-{first_number + offset}",
                                  function=SimpleNamespace(name=name, arguments=json.dumps(args)))
                  for offset, (name, args) in enumerate(calls)]
    return SimpleNamespace(content=thought, tool_calls=tool_calls)


def observations_by_tool(messages):
    names = {}
    found = []
    for message in messages:
        for call in message.get("tool_calls") or []:
            names[call["id"]] = call["function"]["name"]
        if message["role"] == "tool":
            found.append((names[message["tool_call_id"]], json.loads(message["content"])))
    return found


def parallel_llm(messages, tools):
    seen = observations_by_tool(messages)
    if not seen:
        return tool_calls_message("Zoho and the weather do not depend on each other, so I will look them up "
                                  "in parallel.", [("search_company", {"name": "Zoho"}),
                                                   ("get_weather", {"city": "Chennai"})])

    company = next(observation["result"] for name, observation in seen
                   if name == "search_company" and observation["ok"])
    calculated = [observation["result"]["result"] for name, observation in seen
                  if name == "calculate" and observation["ok"]]
    weather = [observation for name, observation in seen if name == "get_weather"]
    weather_ok = [observation["result"] for observation in weather if observation["ok"]]
    can_retry = weather[-1].get("retryable", False) and not weather[-1].get("retry_limit")

    calls = []
    if not calculated:
        calls.append(("calculate", {"expression": f"{company['employees']}*0.15"}))
    if not weather_ok and can_retry:
        calls.append(("get_weather", {"city": "Chennai"}))
    if calls:
        thought = ("get_weather timed out, so I will retry it while I calculate 15%." if len(calls) == 2
                   else "get_weather failed again; it still has retries left, so I will try once more.")
        if calls[0][0] == "calculate" and len(calls) == 1:
            thought = "I have the employee count, so I will calculate 15% of it."
        return tool_calls_message(thought, calls, len(seen) + 1)

    answer = f"15% of Zoho's {company['employees']} employees is {calculated[0]}."
    if weather_ok:
        answer += f" Chennai is {weather_ok[0]['temperature_c']}°C, {weather_ok[0]['condition'].lower()}."
    else:
        answer += " I could not get the Chennai weather: the weather tool kept timing out."
    return final_message(answer)
