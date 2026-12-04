import uuid

from fastapi.testclient import TestClient

from safety.api import app
from safety.injection import TASK, describe, run_research_agent

SHORT_TASK = "Write one sentence that welcomes a new member to the sales team."


def main():
    print("=== 1. A web search result with a prompt injection ===")
    result = run_research_agent(TASK)
    print(describe(result))

    print("\n=== 2. Rate limit: 6 quick requests from one user ===")
    client = TestClient(app)
    user_id = "demo-" + uuid.uuid4().hex[:6]
    statuses = []
    for number in range(1, 7):
        response = client.post("/runs", json={"user_id": user_id, "task": SHORT_TASK})
        statuses.append(response.status_code)
        if response.status_code == 429:
            print(f"Run {number} -> 429 Too Many Requests (retry after {response.headers['retry-after']} s)")
        else:
            print(f"Run {number} -> {response.status_code} OK")
    return result, statuses


if __name__ == "__main__":
    main()
