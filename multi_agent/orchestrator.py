import os
import sys

from agent.llm import ask_llm
from multi_agent.agents import chat_text, run_specialist

RESULTS_FOLDER = "results"
REVIEW_PROMPT = ("You are a reviewer. List at most 3 problems in the draft email (wrong facts, too long, no next step) "
                 "or write 'No problems'. Then write the final email, using only the research notes.")


def make_plan(company):
    return [
        {"agent": "research", "task": f"Find recent news and facts about {company}."},
        {"agent": "writing", "task": f"Draft a short outreach email to {company} using the research."},
        {"agent": "review", "task": "Check the draft against the research and write the final email."},
    ]


def run_orchestrator(company, llm=ask_llm, text_llm=chat_text):
    plan = make_plan(company)
    outputs = {}
    contexts = {}
    for step in plan:
        if step["agent"] == "research":
            context = f"Find recent news and facts about {company}. Give at most 3 short bullet points with dates."
        elif step["agent"] == "writing":
            context = f"Write a short outreach email to {company}.\nResearch notes:\n{outputs['research']}"
        else:
            context = f"Research notes:\n{outputs['research']}\n\nDraft email:\n{outputs['writing']}"
        contexts[step["agent"]] = context

        if step["agent"] == "review":
            outputs["review"] = text_llm(REVIEW_PROMPT, context)
        else:
            outputs[step["agent"]] = run_specialist(step["agent"], context, llm, text_llm)
        print(f"{step['agent']} agent (got {len(context)} characters of context):\n{outputs[step['agent']]}\n")

    brief = f"# Outreach brief: {company}\n\n## Plan\n"
    for step in plan:
        brief = brief + f"- {step['agent']}: {step['task']}\n"
    brief = brief + (f"\n## Research notes\n{outputs['research']}\n\n## Draft email\n{outputs['writing']}\n\n"
                     f"## Review and final email\n{outputs['review']}\n")

    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    path = os.path.join(RESULTS_FOLDER, f"outreach_brief_{company.lower()}.md")
    with open(path, "w", encoding="utf-8") as file:
        file.write(brief)
    print(f"Saved the plan and the final brief to {path}")
    return {"plan": plan, "contexts": contexts, "outputs": outputs, "brief": brief, "path": path}


if __name__ == "__main__":
    run_orchestrator(sys.argv[1] if len(sys.argv) > 1 else "Acme")
