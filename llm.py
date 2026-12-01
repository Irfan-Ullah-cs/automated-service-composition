import os
import anthropic
from dotenv import load_dotenv

load_dotenv()

_client = anthropic.Anthropic()

MODEL = "claude-sonnet-4-6"

# Temperature 0 reduces run-to-run variation, but outputs can still differ between runs.
DEFAULT_TEMPERATURE = 0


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
    if response.stop_reason == "max_tokens":
        raise RuntimeError(f"LLM output was cut off at max_tokens={max_tokens}")
    return response.content[0].text.strip()