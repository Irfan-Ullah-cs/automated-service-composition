from typing import List
from llm import chat

VALID_DOMAINS = {"SmartCity", "SmartHome", "Hospital", "Campus"}

PROMPT = """Classify the following IoT query into one or more domains.
Output ONLY these exact words, comma-separated: SmartCity, SmartHome, Hospital, Campus
Do not output subcategories, explanations, or anything else.
If the query clearly involves two domains, output both of them.

Examples:
"a street light has failed" -> SmartCity
"the living room thermostat is too warm" -> SmartHome
"a ventilator alarm on the ward" -> Hospital
"the lecture hall is overheating" -> Campus
"campus parking and a hospital ward monitor" -> Campus, Hospital
"city traffic lights and home lighting" -> SmartCity, SmartHome
"a hospital generator and the city power grid" -> Hospital, SmartCity

Query: {query}
Domains:"""


def classify(query: str) -> List[str]:
    response = chat(PROMPT.format(query=query), max_tokens=20)
    raw = [d.strip() for d in response.split(",") if d.strip()]
    cleaned = [d.split(".")[0].strip() for d in raw]
    valid = [d for d in cleaned if d in VALID_DOMAINS]
    return valid if valid else ["SmartCity"]