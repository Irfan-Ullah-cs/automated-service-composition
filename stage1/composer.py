from typing import List
from llm import chat
from stage1.prompts import FEW_SHOT_EXAMPLES, PROMPT_TEMPLATE


def compose(query: str, events: List[str], actions: List[str], properties: List[str]) -> str:
    events_text = "\n".join(f"- {e}" for e in events) if events else "(none)"
    actions_text = "\n".join(f"- {a}" for a in actions) if actions else "(none)"
    properties_text = "\n".join(f"- {p}" for p in properties) if properties else "(none)"

    prompt = (
        PROMPT_TEMPLATE
        .replace("<<<events>>>", events_text)
        .replace("<<<actions>>>", actions_text)
        .replace("<<<properties>>>", properties_text)
        .replace("<<<examples>>>", FEW_SHOT_EXAMPLES)
        .replace("<<<query>>>", query)
    )

    return chat(prompt, max_tokens=1200)