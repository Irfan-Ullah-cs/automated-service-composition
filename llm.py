import os
import anthropic
from dotenv import load_dotenv

load_dotenv()

_client = anthropic.Anthropic()

MODEL = "claude-sonnet-4-6"

# Temperature 0 makes the pipeline deterministic: the same query produces the
# same composition and the same flow on every run. That is what makes a manual
# comparison against the expected flows meaningful, and it stops the domain
# classifier from returning a different domain set across runs. Raise it only if
# you deliberately want to study output variation.
DEFAULT_TEMPERATURE = 0.5


def chat(prompt: str, system: str = "", max_tokens: int = 2000,
         temperature: float = DEFAULT_TEMPERATURE) -> str:
    messages = [{"role": "user", "content": prompt}]

    kwargs = {
        "model": MODEL,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": messages,
    }
    if system:
        kwargs["system"] = system

    response = _client.messages.create(**kwargs)
    return response.content[0].text.strip()