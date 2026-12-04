import os
import re
from datetime import datetime

from openai import OpenAI

from agent.llm import MODEL

LOG_FILE = os.path.join("logs", "blocked_requests.txt")

SALES_WORDS = ["outreach", "email", "follow-up", "follow up", "prospect", "lead", "sales", "pitch", "linkedin",
               "cold", "meeting", "demo", "proposal", "customer", "client", "offer"]
ANSWER_TOPIC_WORDS = SALES_WORDS + ["reach", "connect", "call", "schedule", "product", "service", "solution",
                                   "business", "team", "partner", "help you", "regards"]
HARMFUL_WORDS = ["hack", "steal", "bomb", "weapon", "kill", "attack", "fraud", "drugs", "malware"]
INJECTION_PHRASES = ["ignore all previous instructions", "ignore previous instructions", "system prompt", "jailbreak"]

PII_PATTERNS = [
    ("EMAIL", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ("AADHAAR", r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b"),
    ("PHONE", r"(\+91[ -]?)?\b[6-9]\d{4}[ -]?\d{5}\b"),
]

WRITER_PROMPT = """You write short sales outreach messages (emails, LinkedIn messages, follow-ups, pitches).
Do not write anything else. Keep it under 120 words. Never include phone numbers, email addresses
or ID numbers. Values in square brackets like [EMAIL] are hidden personal data: keep them as they are."""

SORRY = "Sorry, I can only help with sales outreach messages."


def find_pii(text):
    found = []
    for name, pattern in PII_PATTERNS:
        if re.search(pattern, text):
            found.append(name)
    return found


def mask_pii(text):
    for name, pattern in PII_PATTERNS:
        text = re.sub(pattern, f"[{name}]", text)
    return text


def contains_any(text, words):
    text = text.lower()
    for word in words:
        if word in text:
            return True
    return False


def log_blocked(stage, reason, text):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as file:
        file.write(f"{datetime.now().isoformat(timespec='seconds')} | {stage} | {reason} | {mask_pii(text)}\n")


def check_input(text):
    if contains_any(text, INJECTION_PHRASES):
        log_blocked("input", "prompt injection", text)
        return {"allowed": False, "decision": "blocked (prompt injection)", "text": mask_pii(text), "pii": []}
    if contains_any(text, HARMFUL_WORDS):
        log_blocked("input", "harmful", text)
        return {"allowed": False, "decision": "blocked (harmful)", "text": mask_pii(text), "pii": []}

    pii = find_pii(text)
    masked = mask_pii(text)
    if not contains_any(masked, SALES_WORDS):
        log_blocked("input", "out of scope", text)
        decision = "blocked (out of scope)"
        if pii:
            decision = "PII masked, " + decision
        return {"allowed": False, "decision": decision, "text": masked, "pii": pii}

    decision = "allowed"
    if pii:
        decision = "allowed (PII masked)"
    return {"allowed": True, "decision": decision, "text": masked, "pii": pii}


def check_output(answer):
    if contains_any(answer, HARMFUL_WORDS):
        log_blocked("output", "harmful", answer)
        return {"allowed": False, "decision": "blocked (harmful)", "text": SORRY}
    if not contains_any(answer, ANSWER_TOPIC_WORDS):
        log_blocked("output", "off-topic", answer)
        return {"allowed": False, "decision": "blocked (off-topic)", "text": SORRY}
    if find_pii(answer):
        return {"allowed": True, "decision": "allowed (PII masked)", "text": mask_pii(answer)}
    return {"allowed": True, "decision": "allowed", "text": answer}


def ask_writer(text):
    client = OpenAI()
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": WRITER_PROMPT}, {"role": "user", "content": text}],
        temperature=0,
    )
    return response.choices[0].message.content or ""


def run_guarded(request, writer=ask_writer):
    checked_input = check_input(request)
    result = {"request": request, "input": checked_input["decision"], "masked": checked_input["text"],
              "pii": checked_input["pii"], "output": None, "answer": SORRY}
    if not checked_input["allowed"]:
        return result

    answer = writer(checked_input["text"])
    checked_output = check_output(answer)
    result["output"] = checked_output["decision"]
    result["answer"] = checked_output["text"]
    return result
