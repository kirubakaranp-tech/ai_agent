import time

from safety import pending

MAX_RUNS = 5
WINDOW_SECONDS = 3600


def check_and_record(user_id, now=None):
    if now is None:
        now = time.time()
    since = now - WINDOW_SECONDS

    conn = pending.connect()
    conn.execute("CREATE TABLE IF NOT EXISTS run_requests (user_id TEXT, requested_at REAL)")
    rows = conn.execute("SELECT requested_at FROM run_requests WHERE user_id = ? AND requested_at > ? "
                        "ORDER BY requested_at", (user_id, since)).fetchall()

    if len(rows) >= MAX_RUNS:
        oldest = rows[0]["requested_at"]
        conn.close()
        retry_after = int(oldest + WINDOW_SECONDS - now) + 1
        return {"allowed": False, "used": len(rows), "retry_after": retry_after}

    conn.execute("INSERT INTO run_requests (user_id, requested_at) VALUES (?, ?)", (user_id, now))
    conn.commit()
    conn.close()
    return {"allowed": True, "used": len(rows) + 1, "retry_after": 0}
