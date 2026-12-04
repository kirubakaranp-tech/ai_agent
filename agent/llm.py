import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "openai/gpt-oss-120b")


def short_text(text):
    text = " ".join(text.split())
    if len(text) > 150:
        text = text[:150] + "..."
    return text


def ask_llm(messages, tools):
    client = OpenAI()
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=tools,
        temperature=0,
    )
    message = response.choices[0].message

    tool_calls = []
    if message.tool_calls:
        for call in message.tool_calls:
            tool_calls.append({"id": call.id, "name": call.function.name, "arguments": call.function.arguments})

    thought = message.content or ""
    if thought == "" and getattr(message, "reasoning", None):
        thought = message.reasoning

    tokens = 0
    if response.usage:
        tokens = response.usage.total_tokens

    return {
        "text": message.content or "",
        "thought": short_text(thought),
        "tool_calls": tool_calls,
        "tokens": tokens,
    }
