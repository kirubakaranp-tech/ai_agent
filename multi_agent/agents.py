import json

from openai import OpenAI

from agent.llm import MODEL, ask_llm
from agent.loop import assistant_message, read_arguments
from multi_agent.tools import count_tickets, count_words, get_customer, get_template, web_search

MAX_ITERATIONS = 5

TOOL_FUNCTIONS = {
    "web_search": web_search,
    "get_template": get_template,
    "count_words": count_words,
    "count_tickets": count_tickets,
    "get_customer": get_customer,
}

TOOL_SCHEMAS = {
    "web_search": {
        "description": "Search recent news.",
        "arguments": {"query": "string"},
    },
    "get_template": {
        "description": "Get an email template: follow-up, cold or thank-you.",
        "arguments": {"kind": "string"},
    },
    "count_words": {
        "description": "Count the words in a text.",
        "arguments": {"text": "string"},
    },
    "count_tickets": {
        "description": "Count support tickets with a status: open or closed.",
        "arguments": {"status": "string"},
    },
    "get_customer": {
        "description": "Get a customer's details by full name.",
        "arguments": {"name": "string"},
    },
}

AGENTS = {
    "research": {
        "prompt": "You are a research agent. Use web_search to find facts, then give a short summary with dates. "
                  "Only use facts from the tool results.",
        "tools": ["web_search"],
    },
    "writing": {
        "prompt": "You are a writing agent for a sales team. Write short, friendly business messages. "
                  "Use get_template as a starting point when it fits, and count_words to keep it under 120 words.",
        "tools": ["get_template", "count_words"],
    },
    "data-lookup": {
        "prompt": "You are a data agent. Answer questions about tickets and customers only with the tools. "
                  "Give the number or the value and nothing more.",
        "tools": ["count_tickets", "get_customer"],
    },
    "fallback": {
        "prompt": "You are a fallback agent. The request is not research, writing or a data lookup. "
                  "Politely say what you can help with: research, writing business messages and looking up "
                  "tickets or customers.",
        "tools": [],
    },
}


def schemas_for(agent_name):
    schemas = []
    for tool_name in AGENTS[agent_name]["tools"]:
        info = TOOL_SCHEMAS[tool_name]
        properties = {}
        for argument in info["arguments"]:
            properties[argument] = {"type": info["arguments"][argument]}
        schemas.append({
            "type": "function",
            "function": {
                "name": tool_name,
                "description": info["description"],
                "parameters": {"type": "object", "properties": properties, "required": list(info["arguments"])},
            },
        })
    return schemas


def chat_text(system_prompt, text):
    client = OpenAI()
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": text}],
        temperature=0,
    )
    return response.choices[0].message.content or ""


def run_tool(agent_name, name, args):
    if name not in AGENTS[agent_name]["tools"]:
        return {"error": f"the {agent_name} agent can not use {name}"}
    try:
        return TOOL_FUNCTIONS[name](**args)
    except Exception as problem:
        return {"error": str(problem)}


def run_specialist(agent_name, request, llm=ask_llm, text_llm=chat_text):
    agent = AGENTS[agent_name]
    if not agent["tools"]:
        return text_llm(agent["prompt"], request)

    messages = [
        {"role": "system", "content": agent["prompt"]},
        {"role": "user", "content": request},
    ]
    iterations = 0
    while iterations < MAX_ITERATIONS:
        iterations = iterations + 1
        reply = llm(messages, schemas_for(agent_name))
        if not reply["tool_calls"]:
            return reply["text"]

        messages.append(assistant_message(reply))
        for call in reply["tool_calls"]:
            result = run_tool(agent_name, call["name"], read_arguments(call["arguments"]))
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
    return "Sorry, I could not finish this request."
