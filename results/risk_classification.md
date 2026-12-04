# Risk classification

| Tool | Risk | What happens | Why |
|---|---|---|---|
| search_customer | READ | runs automatically | only reads customer data |
| read_invoice | READ | runs automatically | only reads an invoice |
| update_phone | WRITE | runs, then log + message | changes one field, the old value can be put back |
| create_ticket | WRITE | runs, then log + message | adds an internal record, it can be closed again |
| delete_customer | DELETE_SEND | never runs without approval | deletes data, it can not be undone |
| send_email | DELETE_SEND | never runs without approval | the message leaves the company, it can not be taken back |
| refund_payment | DELETE_SEND | never runs without approval | money leaves the company, it can not be undone |
| export_report | DELETE_SEND | never runs without approval | company data leaves the system |
