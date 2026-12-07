import json

from openai import OpenAI

from agent.llm import MODEL, ask_llm
from agent.loop import assistant_message, read_arguments
from multi_agent.tools import count_tickets, count_words, get_customer, get_template, web_search
from safety.registry import make_schema

TOOLS = {
    "web_search": {"fn": web_search, "schema": make_schema("Search recent news.", {"query": "string"})},
    "get_template": {"fn": get_template, "schema": make_schema("Get an email template.", {"kind": "string"})},
    "count_words": {"fn": count_words, "schema": make_schema("Count the words in a text.", {"text": "string"})},
    "count_tickets": {"fn": count_tickets, "schema": make_schema("Count tickets by status.", {"status": "string"})},
    "get_customer": {"fn": get_customer, "schema": make_schema("Get a customer by full name.", {"name": "string"})},
}

AGENTS = {
    "research": {"prompt": "You are a research agent. Use web_search and give a short summary with dates.",
                 "tools": ["web_search"]},
    "writing": {"prompt": "You are a writing agent. Write short, friendly sales messages under 120 words.",
                "tools": ["get_template", "count_words"]},
    "data-lookup": {"prompt": "You are a data agent. Answer about tickets and customers only with the tools.",
                    "tools": ["count_tickets", "get_customer"]},
    "fallback": {"prompt": "You are a fallback agent. Politely say you can help with research, writing and "
                           "looking up tickets or customers.", "tools": []},
}


def schemas_for(agent_name):
    schemas = []
    for name in AGENTS[agent_name]["tools"]:
        schema = TOOLS[name]["schema"]
        schemas.append({"type": "function", "function": {"name": name, **schema}})
    return schemas


def chat_text(system_prompt, text):
    response = OpenAI().chat.completions.create(
        model=MODEL, temperature=0,
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": text}])
    return response.choices[0].message.content or ""


def run_tool(agent_name, name, args):
    if name not in AGENTS[agent_name]["tools"]:
        return {"error": f"the {agent_name} agent can not use {name}"}
    try:
        return TOOLS[name]["fn"](**args)
    except Exception as problem:
        return {"error": str(problem)}


def run_specialist(agent_name, request, llm=ask_llm, text_llm=chat_text):
    prompt = AGENTS[agent_name]["prompt"]
    if not AGENTS[agent_name]["tools"]:
        return text_llm(prompt, request)

    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": request}]
    for round_number in range(5):
        reply = llm(messages, schemas_for(agent_name))
        if not reply["tool_calls"]:
            return reply["text"]
        messages.append(assistant_message(reply))
        for call in reply["tool_calls"]:
            result = run_tool(agent_name, call["name"], read_arguments(call["arguments"]))
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
    return "Sorry, I could not finish this request."
