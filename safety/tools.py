def starting_customers():
    return {
        "C001": {"id": "C001", "name": "Priya Raman", "phone": "9876543210", "email": "priya@example.com"},
        "C002": {"id": "C002", "name": "Arun Kumar", "phone": "9123456780", "email": "arun@example.com"},
        "C003": {"id": "C003", "name": "Meena Das", "phone": "9988776655", "email": "meena@example.com"},
    }


CUSTOMERS = starting_customers()

INVOICES = {
    "INV-1001": {"id": "INV-1001", "customer_id": "C001", "amount": 2500, "status": "paid"},
    "INV-1002": {"id": "INV-1002", "customer_id": "C002", "amount": 4800, "status": "paid"},
}

tickets = []
sent_emails = []
refunds = []
exports = []


def search_customer(name):
    found = []
    for customer_id in CUSTOMERS:
        customer = CUSTOMERS[customer_id]
        if name.lower() in customer["name"].lower():
            found.append(customer)
    return found


def read_invoice(invoice_id):
    if invoice_id not in INVOICES:
        raise ValueError(f"invoice {invoice_id} not found")
    return INVOICES[invoice_id]


def update_phone(customer_id, phone):
    if customer_id not in CUSTOMERS:
        raise ValueError(f"customer {customer_id} not found")
    if not phone.isdigit() or len(phone) != 10:
        raise ValueError("the phone number must have 10 digits")
    CUSTOMERS[customer_id]["phone"] = phone
    return {"customer_id": customer_id, "phone": phone}


def create_ticket(customer_id, subject):
    ticket_id = f"T-{len(tickets) + 1:03d}"
    tickets.append({"id": ticket_id, "customer_id": customer_id, "subject": subject})
    return {"ticket_id": ticket_id}


def delete_customer(customer_id):
    if customer_id not in CUSTOMERS:
        raise ValueError(f"customer {customer_id} not found")
    del CUSTOMERS[customer_id]
    return {"deleted": customer_id}


def send_email(to, body):
    sent_emails.append({"to": to, "body": body})
    return {"status": "sent", "to": to, "note": "mock: no real email was sent"}


def refund_payment(invoice_id, amount):
    invoice = read_invoice(invoice_id)
    if amount <= 0 or amount > invoice["amount"]:
        raise ValueError("the refund must be more than 0 and not more than the invoice amount")
    refunds.append({"invoice_id": invoice_id, "amount": amount})
    return {"refunded": amount, "invoice_id": invoice_id}


def export_report(report_name):
    exports.append(report_name)
    return {"exported": report_name, "file": f"{report_name}.csv", "note": "mock: no file was sent"}
