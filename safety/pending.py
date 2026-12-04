import json
import os
import sqlite3
from datetime import datetime

DB_FILE = os.path.join("data", "agent.db")


def connect():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS pending_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        tool TEXT,
        args TEXT,
        tool_call_id TEXT,
        status TEXT,
        created_at TEXT,
        decided_at TEXT,
        result TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY,
        task TEXT,
        messages TEXT,
        status TEXT,
        answer TEXT)""")
    return conn


def now():
    return datetime.now().isoformat(timespec="seconds")


def row_to_action(row):
    action = dict(row)
    action["args"] = json.loads(action["args"])
    if action["result"]:
        action["result"] = json.loads(action["result"])
    return action


def add_action(run_id, tool, args, tool_call_id):
    conn = connect()
    cursor = conn.execute(
        "INSERT INTO pending_actions (run_id, tool, args, tool_call_id, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, tool, json.dumps(args), tool_call_id, "PENDING", now()),
    )
    conn.commit()
    action_id = cursor.lastrowid
    conn.close()
    return action_id


def get_action(action_id):
    conn = connect()
    row = conn.execute("SELECT * FROM pending_actions WHERE id = ?", (action_id,)).fetchone()
    conn.close()
    if row is None:
        return None
    return row_to_action(row)


def list_actions(status="PENDING"):
    conn = connect()
    if status == "ALL":
        rows = conn.execute("SELECT * FROM pending_actions ORDER BY id").fetchall()
    else:
        rows = conn.execute("SELECT * FROM pending_actions WHERE status = ? ORDER BY id", (status,)).fetchall()
    conn.close()
    actions = []
    for row in rows:
        actions.append(row_to_action(row))
    return actions


def decide(action_id, status, result):
    conn = connect()
    conn.execute("UPDATE pending_actions SET status = ?, decided_at = ?, result = ? WHERE id = ?",
                 (status, now(), json.dumps(result), action_id))
    conn.commit()
    conn.close()


def save_run(run_id, task, messages, status, answer=None):
    conn = connect()
    conn.execute("INSERT OR REPLACE INTO runs (run_id, task, messages, status, answer) VALUES (?, ?, ?, ?, ?)",
                 (run_id, task, json.dumps(messages), status, answer))
    conn.commit()
    conn.close()


def load_run(run_id):
    conn = connect()
    row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    conn.close()
    if row is None:
        return None
    run = dict(row)
    run["messages"] = json.loads(run["messages"])
    return run
