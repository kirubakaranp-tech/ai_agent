import asyncio
import time

from agent.audit import log_step, new_run_id
from multi_agent.agents import chat_text

DELAY = 3

NEWS = {
    "Acme": "Acme opened a new office in Chennai in November 2026 and is hiring 40 sales staff.",
    "Globex": "Globex signed a deal with three retail chains in September 2026.",
}
PRODUCTS = {
    "Acme": "Acme sells warehouse robots: the A1 picker and the new smaller A2 robot.",
    "Globex": "Globex sells delivery tracking software for retail shops.",
}
LEADERSHIP = {
    "Acme": "CEO: Ravi Menon (since 2019). Head of Sales: Anita Shah.",
    "Globex": "CEO: Laura Diaz. CTO: Sam Lee.",
}

SUMMARY_PROMPT = """You combine research notes about a company into one short summary (at most 5 sentences)
for a sales person. Use only the notes. If a part is marked as missing, say in one sentence that this
information is not available."""


async def news_agent(company):
    await asyncio.sleep(DELAY)
    return NEWS.get(company, "No news found.")


async def products_agent(company):
    await asyncio.sleep(DELAY)
    return PRODUCTS.get(company, "No products found.")


async def leadership_agent(company):
    await asyncio.sleep(DELAY)
    return LEADERSHIP.get(company, "No leadership found.")


SUB_AGENTS = {
    "news": news_agent,
    "products": products_agent,
    "leadership": leadership_agent,
}


async def run_sub_agent(name, company, failing):
    if name in failing:
        await asyncio.sleep(DELAY)
        raise RuntimeError(f"the {name} source is not available")
    return await SUB_AGENTS[name](company)


async def run_one_by_one(company, failing):
    results = []
    for name in SUB_AGENTS:
        try:
            results.append(await run_sub_agent(name, company, failing))
        except Exception as problem:
            results.append(problem)
    return results


async def run_together(company, failing):
    jobs = []
    for name in SUB_AGENTS:
        jobs.append(run_sub_agent(name, company, failing))
    return await asyncio.gather(*jobs, return_exceptions=True)


def aggregate(company, results, run_id, text_llm=chat_text):
    notes = []
    missing = []
    step = 0
    names = list(SUB_AGENTS)
    for number in range(len(names)):
        name = names[number]
        result = results[number]
        step = step + 1
        if isinstance(result, Exception):
            missing.append(name)
            notes.append(f"{name}: MISSING ({result})")
            log_step(run_id, step, "", f"{name}_agent", {"company": company}, {"ok": False, "error": str(result)}, 0)
        else:
            notes.append(f"{name}: {result}")
            log_step(run_id, step, "", f"{name}_agent", {"company": company}, {"ok": True, "result": result}, 0)

    summary = text_llm(SUMMARY_PROMPT, f"Company: {company}\n" + "\n".join(notes))
    if missing:
        summary = summary + f"\n(Missing information: {', '.join(missing)}.)"
    sources = len(names) - len(missing)
    log_step(run_id, step + 1, "", "aggregate", {"sources": sources}, summary, 0)
    return {"summary": summary, "sources": sources, "missing": missing}


def run_research(company, failing=None, text_llm=chat_text, parallel=True):
    if failing is None:
        failing = []
    run_id = new_run_id()
    log_step(run_id, 0, "", "start", {"task": f"Research {company} with 3 sub-agents"}, "", 0)

    start = time.time()
    if parallel:
        results = asyncio.run(run_together(company, failing))
    else:
        results = asyncio.run(run_one_by_one(company, failing))
    seconds = time.time() - start

    result = aggregate(company, results, run_id, text_llm)
    result["seconds"] = seconds
    result["run_id"] = run_id
    return result


def main(company="Acme", text_llm=chat_text):
    sequential = run_research(company, text_llm=text_llm, parallel=False)
    parallel = run_research(company, text_llm=text_llm, parallel=True)
    print(f"Sequential: {sequential['seconds']:.1f} s | Parallel: {parallel['seconds']:.1f} s")
    print(f"Summary produced with {parallel['sources']}/3 sources")
    print(parallel["summary"])

    print("\nWhen the leadership sub-agent fails:")
    failed = run_research(company, failing=["leadership"], text_llm=text_llm)
    print(f"Summary produced with {failed['sources']}/3 sources")
    print(failed["summary"])
    print(f"\nEvery sub-agent output is in the audit log. Show a run: python -m agent.audit_demo {failed['run_id']}")
    return sequential, parallel, failed


if __name__ == "__main__":
    main()
