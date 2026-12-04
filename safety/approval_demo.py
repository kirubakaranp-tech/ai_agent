from fastapi.testclient import TestClient

from safety.agent import TASK, start_run
from safety.api import app


def main():
    client = TestClient(app)

    print("=== 1. The reviewer approves ===")
    run = start_run(TASK)
    print("GET /pending-actions ->", client.get("/pending-actions").json())
    response = client.post(f"/pending-actions/{run['pending_id']}/approve")
    approved = response.json()
    print(f"Run status: {approved['run']['status']}, answer: {approved['run']['answer']}")

    print("\n=== 2. The reviewer rejects ===")
    run = start_run(TASK)
    response = client.post(f"/pending-actions/{run['pending_id']}/reject")
    rejected = response.json()
    print(f"Run status: {rejected['run']['status']}, answer: {rejected['run']['answer']}")
    return approved, rejected


if __name__ == "__main__":
    main()
