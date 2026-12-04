import os
from types import SimpleNamespace

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "openai/gpt-oss-120b")

_client = None


def get_client():
    global _client
    if _client is None:
        _client = OpenAI()
    return _client


def chat(messages, tools):
    response = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=tools,
        tool_choice="auto",
        temperature=0,
    )
    message = response.choices[0].message
    usage = getattr(response, "usage", None)
    return SimpleNamespace(
        content=message.content,
        tool_calls=message.tool_calls,
        reasoning=getattr(message, "reasoning", None),
        tokens=usage.total_tokens if usage else None,
    )
