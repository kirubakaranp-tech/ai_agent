NEWS = [
    {"title": "Acme opens a new office in Chennai", "date": "2026-11-20"},
    {"title": "Acme launches a smaller warehouse robot", "date": "2026-10-02"},
    {"title": "Globex signs a deal with three retail chains", "date": "2026-09-15"},
]

TEMPLATES = {
    "follow-up": "Hi {name},\nThank you for your time last week. I wanted to follow up on ...\nBest regards",
    "cold": "Hi {name},\nI am reaching out because ...\nWould you have 15 minutes next week?\nBest regards",
    "thank-you": "Hi {name},\nThank you for ...\nBest regards",
}

TICKETS = [
    {"id": "T-001", "customer": "Priya Raman", "status": "open"},
    {"id": "T-002", "customer": "Arun Kumar", "status": "closed"},
    {"id": "T-003", "customer": "Meena Das", "status": "open"},
    {"id": "T-004", "customer": "Priya Raman", "status": "open"},
    {"id": "T-005", "customer": "Arun Kumar", "status": "closed"},
]

CUSTOMERS = {
    "priya raman": {"name": "Priya Raman", "phone": "9876543210", "city": "Chennai"},
    "arun kumar": {"name": "Arun Kumar", "phone": "9123456780", "city": "Pune"},
}


def web_search(query):
    words = query.lower().split()
    found = []
    for item in NEWS:
        for word in words:
            if word in item["title"].lower():
                found.append(item)
                break
    return found


def get_template(kind):
    if kind not in TEMPLATES:
        return {"error": f"no template called {kind}. Use one of: {', '.join(TEMPLATES)}"}
    return {"kind": kind, "template": TEMPLATES[kind]}


def count_words(text):
    return {"words": len(text.split())}


def count_tickets(status):
    count = 0
    for ticket in TICKETS:
        if ticket["status"] == status.lower():
            count = count + 1
    return {"status": status, "count": count}


def get_customer(name):
    key = name.strip().lower()
    if key not in CUSTOMERS:
        return {"error": f"no customer called {name}"}
    return CUSTOMERS[key]
