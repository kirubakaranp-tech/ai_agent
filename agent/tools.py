import ast
import operator
import re

COMPANIES = {
    "acme analytics": {
        "name": "Acme Analytics Pvt Ltd",
        "industry": "Data and reporting software",
        "headquarters": "Bengaluru",
        "employees": 420,
        "founded": 2014,
    },
    "northwind software": {
        "name": "Northwind Software",
        "industry": "HR and payroll software",
        "headquarters": "Chennai",
        "employees": 180,
        "founded": 2017,
    },
    "zoho": {
        "name": "Zoho Corporation",
        "industry": "Business software",
        "headquarters": "Chennai",
        "employees": 18000,
    },
    "globex logistics": {
        "name": "Globex Logistics",
        "industry": "Warehousing and transport",
        "headquarters": "Pune",
        "employees": 2300,
        "founded": 2006,
    },
}

WEATHER = {
    "chennai": {"temperature_c": 31, "condition": "Humid and partly cloudy", "humidity": 78},
    "bengaluru": {"temperature_c": 24, "condition": "Light rain", "humidity": 82},
    "mumbai": {"temperature_c": 30, "condition": "Sunny", "humidity": 70},
    "delhi": {"temperature_c": 19, "condition": "Hazy", "humidity": 55},
    "london": {"temperature_c": 8, "condition": "Cloudy", "humidity": 85},
}

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
SIGNS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
MAX_EXPRESSION_LENGTH = 200
MAX_EXPONENT = 100
EMAIL_PATTERN = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")

sent_emails = []


def search_company(name):
    query = name.strip().lower()
    for key, company in COMPANIES.items():
        if query and (query in key or key in query):
            return {"found": True, "source": "mock data", **company}
    return {"found": False, "source": "mock data", "message": f"No company called {name!r} in the mock data"}


def get_weather(city):
    weather = WEATHER.get(city.strip().lower())
    if weather is None:
        return {"found": False, "source": "mock data", "message": f"No weather for {city!r} in the mock data"}
    return {"found": True, "source": "mock data", "city": city.strip().title(), **weather}


def evaluate(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in SIGNS:
        return SIGNS[type(node.op)](evaluate(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left = evaluate(node.left)
        right = evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError(f"the exponent can be at most {MAX_EXPONENT}")
        return OPERATORS[type(node.op)](left, right)
    raise ValueError("only numbers, brackets and + - * / // % ** are allowed")


def calculate(expression):
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise ValueError(f"the expression can be at most {MAX_EXPRESSION_LENGTH} characters")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        raise ValueError("this is not a valid math expression") from None
    try:
        value = evaluate(tree.body)
    except ZeroDivisionError:
        raise ValueError("division by zero") from None
    except OverflowError:
        raise ValueError("the result is too large") from None
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 6)
    return {"expression": expression, "result": value}


def send_email(to, body):
    if not EMAIL_PATTERN.match(to.strip()):
        raise ValueError(f"{to!r} is not a valid email address")
    message_id = f"MOCK-{len(sent_emails) + 1:04d}"
    sent_emails.append({"message_id": message_id, "to": to.strip(), "body": body})
    return {"status": "sent", "message_id": message_id, "to": to.strip(), "note": "mock: no real email was sent"}
