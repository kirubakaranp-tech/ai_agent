NEWS = [
    {"title": "Acme opens a new office in Chennai", "date": "2026-11-20"},
    {"title": "Acme launches a smaller warehouse robot", "date": "2026-10-02"},
    {"title": "Globex signs a deal with three retail chains", "date": "2026-09-15"},
]
TEMPLATES = {
    "follow-up": "Hi {name},\nThank you for your time last week. I wanted to follow up on ...\nBest regards",
    "cold": "Hi {name},\nI am reaching out because ...\nWould you have 15 minutes next week?\nBest regards",
}
TICKETS = {"T-001": "open", "T-002": "closed", "T-003": "open", "T-004": "open", "T-005": "closed"}
CUSTOMERS = {"priya raman": {"name": "Priya Raman", "phone": "9876543210", "city": "Chennai"}}


def web_search(query):
    found = []
    for item in NEWS:
        if query.lower().split()[0] in item["title"].lower():
            found.append(item)
    return found


def get_template(kind):
    return TEMPLATES.get(kind, f"no template called {kind}, use follow-up or cold")


def count_words(text):
    return len(text.split())


def count_tickets(status):
    count = 0
    for ticket_status in TICKETS.values():
        if ticket_status == status.lower():
            count = count + 1
    return count


def get_customer(name):
    return CUSTOMERS.get(name.strip().lower(), f"no customer called {name}")
