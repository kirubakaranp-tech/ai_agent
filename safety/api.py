from fastapi import FastAPI, HTTPException

from agent.llm import ask_llm
from safety import pending, rate_limit
from safety.agent import resume_run
from safety.injection import run_research_agent
from safety.registry import execute_tool

app = FastAPI(title="Pending action approval")

llm = ask_llm


def get_open_action(action_id):
    action = pending.get_action(action_id)
    if action is None:
        raise HTTPException(status_code=404, detail="pending action not found")
    if action["status"] != "PENDING":
        raise HTTPException(status_code=409, detail=f"this action is already {action['status']}")
    return action


@app.get("/pending-actions")
def list_pending_actions(status: str = "PENDING"):
    return pending.list_actions(status)


@app.post("/pending-actions/{action_id}/approve")
def approve(action_id: int):
    action = get_open_action(action_id)
    result = execute_tool(action["tool"], action["args"], approved=True)
    pending.decide(action_id, "APPROVED", result)
    run = resume_run(pending.get_action(action_id), llm)
    return {"id": action_id, "status": "APPROVED", "result": result, "run": run}


@app.post("/pending-actions/{action_id}/reject")
def reject(action_id: int):
    get_open_action(action_id)
    pending.decide(action_id, "REJECTED", None)
    run = resume_run(pending.get_action(action_id), llm)
    return {"id": action_id, "status": "REJECTED", "run": run}


@app.post("/runs")
def create_run(body: dict):
    user_id = body.get("user_id", "anonymous")
    limit = rate_limit.check_and_record(user_id)
    if not limit["allowed"]:
        raise HTTPException(status_code=429,
                            detail=f"Too Many Requests: at most {rate_limit.MAX_RUNS} runs per user per hour",
                            headers={"Retry-After": str(limit["retry_after"])})
    result = run_research_agent(body.get("task", ""), llm)
    return {"user_id": user_id, "run_number": limit["used"], "answer": result["answer"]}
