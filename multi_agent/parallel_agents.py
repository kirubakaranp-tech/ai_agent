import asyncio
import time

from agent.audit import log_step, new_run_id
from multi_agent.agents import chat_text

DELAY = 3
SOURCES = {
    "news": {"Acme": "Acme opened a new office in Chennai in November 2026 and is hiring 40 sales staff."},
    "products": {"Acme": "Acme sells warehouse robots: the A1 picker and the new smaller A2 robot."},
    "leadership": {"Acme": "CEO: Ravi Menon (since 2019). Head of Sales: Anita Shah."},
}
SUMMARY_PROMPT = ("Combine the notes into one short summary for a sales person. Use only the notes. "
                  "If a part is MISSING, say that this information is not available.")


async def sub_agent(name, company, failing):
    await asyncio.sleep(DELAY)
    if name in failing:
        raise RuntimeError(f"the {name} source is not available")
    return SOURCES[name].get(company, f"No {name} found.")


async def run_all(company, failing, parallel):
    if parallel:
        jobs = [sub_agent(name, company, failing) for name in SOURCES]
        return await asyncio.gather(*jobs, return_exceptions=True)
    results = []
    for name in SOURCES:
        try:
            results.append(await sub_agent(name, company, failing))
        except Exception as problem:
            results.append(problem)
    return results


def run_research(company, failing=(), text_llm=chat_text, parallel=True):
    run_id = new_run_id()
    start = time.time()
    results = asyncio.run(run_all(company, failing, parallel))
    seconds = time.time() - start

    notes = []
    missing = []
    for step, (name, result) in enumerate(zip(SOURCES, results), start=1):
        if isinstance(result, Exception):
            missing.append(name)
            notes.append(f"{name}: MISSING")
        else:
            notes.append(f"{name}: {result}")
        log_step(run_id, step, "", f"{name}_agent", {"company": company}, str(result), 0)

    summary = text_llm(SUMMARY_PROMPT, "\n".join(notes))
    if missing:
        summary = summary + f"\n(Missing information: {', '.join(missing)}.)"
    log_step(run_id, 4, "", "aggregate", {"sources": 3 - len(missing)}, summary, 0)
    return {"summary": summary, "sources": 3 - len(missing), "missing": missing, "seconds": seconds,
            "run_id": run_id}


def main(company="Acme", text_llm=chat_text):
    sequential = run_research(company, text_llm=text_llm, parallel=False)
    parallel = run_research(company, text_llm=text_llm)
    print(f"Sequential: {sequential['seconds']:.1f} s | Parallel: {parallel['seconds']:.1f} s")
    print(f"Summary produced with {parallel['sources']}/3 sources\n{parallel['summary']}")

    failed = run_research(company, failing=["leadership"], text_llm=text_llm)
    print(f"\nWith a failed sub-agent: summary produced with {failed['sources']}/3 sources\n{failed['summary']}")


if __name__ == "__main__":
    main()
