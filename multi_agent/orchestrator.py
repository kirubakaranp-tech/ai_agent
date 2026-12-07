import os
import sys

from agent.llm import ask_llm
from multi_agent.agents import chat_text, run_specialist

RESULTS_FOLDER = "results"

REVIEW_PROMPT = """You are a reviewer. You get research notes and a draft outreach email.
First list at most 3 short problems (wrong facts, too long, no clear next step), or write 'No problems'.
Then write the final improved email. Use only facts from the research notes."""


def make_plan(company):
    return [
        {"step": 1, "agent": "research", "task": f"Find recent news and facts about {company}."},
        {"step": 2, "agent": "writing", "task": f"Draft a short outreach email to {company} using the research."},
        {"step": 3, "agent": "review", "task": "Check the draft against the research and write the final email."},
    ]


def context_for(step, company, outputs):
    if step["agent"] == "research":
        return f"Find recent news and facts about {company}. Give at most 3 short bullet points with dates."
    if step["agent"] == "writing":
        return (f"Write a short outreach email to {company} (under 120 words) with one clear next step.\n"
                f"Research notes:\n{outputs['research']}")
    return f"Research notes:\n{outputs['research']}\n\nDraft email:\n{outputs['writing']}"


def run_step(step, context, llm, text_llm):
    if step["agent"] == "review":
        return text_llm(REVIEW_PROMPT, context)
    return run_specialist(step["agent"], context, llm, text_llm)


def build_brief(company, plan, outputs):
    lines = [f"# Outreach brief: {company}", "", "## Plan"]
    for step in plan:
        lines.append(f"{step['step']}. {step['agent']}: {step['task']}")
    lines += ["", "## Research notes", outputs["research"],
              "", "## Draft email", outputs["writing"],
              "", "## Review and final email", outputs["review"]]
    return "\n".join(lines) + "\n"


def run_orchestrator(company, llm=ask_llm, text_llm=chat_text):
    plan = make_plan(company)
    print(f"Goal: Prepare an outreach brief for {company}")
    print("Plan:")
    for step in plan:
        print(f"  {step['step']}. {step['agent']}: {step['task']}")

    outputs = {}
    contexts = {}
    for step in plan:
        context = context_for(step, company, outputs)
        contexts[step["agent"]] = context
        print(f"\nStep {step['step']} -> {step['agent']} agent (context sent: {len(context)} characters)")
        outputs[step["agent"]] = run_step(step, context, llm, text_llm)
        print(outputs[step["agent"]])

    brief = build_brief(company, plan, outputs)
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    path = os.path.join(RESULTS_FOLDER, f"outreach_brief_{company.lower().replace(' ', '_')}.md")
    with open(path, "w", encoding="utf-8") as file:
        file.write(brief)
    print(f"\nSaved the plan and the final brief to {path}")
    return {"plan": plan, "contexts": contexts, "outputs": outputs, "brief": brief, "path": path}


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_orchestrator(" ".join(sys.argv[1:]))
    else:
        run_orchestrator("Acme")
