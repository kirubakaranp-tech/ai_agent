COMPANIES = {
    "acme analytics": {"name": "Acme Analytics", "industry": "Data software", "city": "Bengaluru", "employees": 420},
    "northwind software": {"name": "Northwind Software", "industry": "HR software", "city": "Chennai", "employees": 180},
    "globex logistics": {"name": "Globex Logistics", "industry": "Transport", "city": "Pune", "employees": 2300},
    "zoho": {"name": "Zoho", "industry": "Business software", "city": "Chennai", "employees": 18000},
}

WEATHER = {
    "chennai": {"city": "Chennai", "temperature": 31, "condition": "Humid"},
    "bengaluru": {"city": "Bengaluru", "temperature": 24, "condition": "Light rain"},
    "mumbai": {"city": "Mumbai", "temperature": 30, "condition": "Sunny"},
    "delhi": {"city": "Delhi", "temperature": 19, "condition": "Hazy"},
}

ALLOWED_CHARACTERS = "0123456789+-*/(). "

sent_emails = []


def search_company(name):
    for key in COMPANIES:
        if key in name.lower():
            return COMPANIES[key]
    return {"found": False, "message": f"{name} is not in the mock data"}


def get_weather(city):
    key = city.strip().lower()
    if key in WEATHER:
        return WEATHER[key]
    return {"found": False, "message": f"{city} is not in the mock data"}


def calculate(expression):
    if len(expression) > 100:
        raise ValueError("the expression is too long")
    for character in expression:
        if character not in ALLOWED_CHARACTERS:
            raise ValueError(f"the character {character} is not allowed")
    if "**" in expression:
        raise ValueError("powers (**) are not allowed")

    try:
        result = eval(expression, {"__builtins__": {}})
    except ZeroDivisionError:
        raise ValueError("division by zero")
    except Exception:
        raise ValueError("this is not a valid math expression")

    if type(result) not in (int, float):
        raise ValueError("this is not a valid math expression")
    result = round(result, 4)
    if result == int(result):
        result = int(result)
    return result


def send_email(to, body):
    if "@" not in to:
        raise ValueError(f"{to} is not a valid email address")
    sent_emails.append({"to": to, "body": body})
    return {"status": "sent", "to": to, "note": "mock: no real email was sent"}
