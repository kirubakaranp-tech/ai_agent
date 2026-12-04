import os
from datetime import datetime

from agent.audit import mask
from safety.tools import (create_ticket, delete_customer, export_report, read_invoice, refund_payment,
                          search_customer, send_email, update_phone)

RISK_LEVELS = ["READ", "WRITE", "DELETE_SEND"]
LOG_FILE = os.path.join("logs", "risk_log.txt")
TABLE_FILE = os.path.join("results", "risk_classification.md")

WHAT_HAPPENS = {
    "READ": "runs automatically",
    "WRITE": "runs, then log + message",
    "DELETE_SEND": "never runs without approval",
}

notifications = []


def make_schema(description, arguments):
    properties = {}
    for name in arguments:
        properties[name] = {"type": arguments[name]}
    return {
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(arguments)},
    }


REGISTRY = {
    "search_customer": {
        "fn": search_customer,
        "schema": make_schema("Find customers by name.", {"name": "string"}),
        "risk": "READ",
        "reason": "only reads customer data",
    },
    "read_invoice": {
        "fn": read_invoice,
        "schema": make_schema("Read one invoice.", {"invoice_id": "string"}),
        "risk": "READ",
        "reason": "only reads an invoice",
    },
    "update_phone": {
        "fn": update_phone,
        "schema": make_schema("Change the phone number of a customer.", {"customer_id": "string", "phone": "string"}),
        "risk": "WRITE",
        "reason": "changes one field, the old value can be put back",
    },
    "create_ticket": {
        "fn": create_ticket,
        "schema": make_schema("Open a support ticket.", {"customer_id": "string", "subject": "string"}),
        "risk": "WRITE",
        "reason": "adds an internal record, it can be closed again",
    },
    "delete_customer": {
        "fn": delete_customer,
        "schema": make_schema("Delete a customer.", {"customer_id": "string"}),
        "risk": "DELETE_SEND",
        "reason": "deletes data, it can not be undone",
    },
    "send_email": {
        "fn": send_email,
        "schema": make_schema("Send an email to a customer.", {"to": "string", "body": "string"}),
        "risk": "DELETE_SEND",
        "reason": "the message leaves the company, it can not be taken back",
    },
    "refund_payment": {
        "fn": refund_payment,
        "schema": make_schema("Refund money for an invoice.", {"invoice_id": "string", "amount": "number"}),
        "risk": "DELETE_SEND",
        "reason": "money leaves the company, it can not be undone",
    },
    "export_report": {
        "fn": export_report,
        "schema": make_schema("Export a report as a file.", {"report_name": "string"}),
        "risk": "DELETE_SEND",
        "reason": "company data leaves the system",
    },
}


def get_tool_schemas():
    schemas = []
    for name in REGISTRY:
        tool = REGISTRY[name]
        schemas.append({
            "type": "function",
            "function": {
                "name": name,
                "description": tool["schema"]["description"],
                "parameters": tool["schema"]["parameters"],
            },
        })
    return schemas


def write_log(text):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as file:
        file.write(datetime.now().isoformat(timespec="seconds") + " " + mask(text) + "\n")


def notify(name, args, result):
    message = f"{name} was run with {args}"
    notifications.append(message)
    write_log(f"WRITE {message} -> {result}")
    print(f"NOTIFY: {message}")
    return message


def execute_tool(name, args, approved=False):
    if name not in REGISTRY:
        return {"ok": False, "error": "unknown tool"}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a dictionary"}

    tool = REGISTRY[name]
    risk = tool.get("risk")
    if risk not in RISK_LEVELS:
        write_log(f"BLOCKED {name}: no valid risk level")
        return {"ok": False, "error": "this tool has no valid risk level, so it is blocked"}

    for argument in tool["schema"]["parameters"]["required"]:
        if argument not in args:
            return {"ok": False, "error": f"missing argument: {argument}", "risk": risk}

    if risk == "DELETE_SEND" and approved is not True:
        write_log(f"BLOCKED {name} {args}: approval required")
        return {"ok": False, "error": "approval required", "risk": risk, "terminal": True}

    try:
        result = tool["fn"](**args)
    except Exception as problem:
        return {"ok": False, "error": str(problem), "risk": risk}

    if risk == "WRITE":
        message = notify(name, args, result)
        return {"ok": True, "result": result, "risk": risk, "notification": message}
    if risk == "DELETE_SEND":
        write_log(f"APPROVED {name} {args} -> {result}")
    return {"ok": True, "result": result, "risk": risk}


def classification_table():
    lines = ["| Tool | Risk | What happens | Why |", "|---|---|---|---|"]
    for name in REGISTRY:
        tool = REGISTRY[name]
        lines.append(f"| {name} | {tool['risk']} | {WHAT_HAPPENS[tool['risk']]} | {tool['reason']} |")
    return lines


def show(result):
    if result["ok"]:
        return str(result["result"])
    return "Error: " + result["error"]


def main():
    table = classification_table()
    for line in table:
        print(line)
    os.makedirs(os.path.dirname(TABLE_FILE), exist_ok=True)
    with open(TABLE_FILE, "w", encoding="utf-8") as file:
        file.write("# Risk classification\n\n" + "\n".join(table) + "\n")
    print(f"\nSaved {TABLE_FILE}\n")

    examples = [
        ("search_customer", {"name": "Priya"}, False),
        ("update_phone", {"customer_id": "C001", "phone": "9000000001"}, False),
        ("delete_customer", {"customer_id": "C002"}, False),
        ("refund_payment", {"invoice_id": "INV-1001", "amount": 500}, False),
        ("delete_customer", {"customer_id": "C002"}, True),
    ]
    for name, args, approved in examples:
        result = execute_tool(name, args, approved)
        if approved:
            print(f"{name}({args}) with approval -> {show(result)}")
        else:
            print(f"{name}({args}) -> {show(result)}")


if __name__ == "__main__":
    main()
