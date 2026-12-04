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
