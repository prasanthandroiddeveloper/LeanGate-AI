"""AI providers. One is used only if its key is set in .env."""
import os
from pathlib import Path

import httpx
import yaml

ALL = {
    "groq": {"url": os.getenv("GROQ_URL") or "https://api.groq.com/openai/v1", "key": "GROQ_API_KEY",
             "small": os.getenv("GROQ_MODEL"), "big": os.getenv("GROQ_BIG_MODEL"),
             "safety": os.getenv("GROQ_SAFETY_MODEL") or os.getenv("GROQ_MODEL"),
             "small_options": {"reasoning_effort": "low"}},  # simple questions need little thinking
    "nvidia": {"url": os.getenv("NVIDIA_URL") or "https://integrate.api.nvidia.com/v1", "key": "NVIDIA_API_KEY",
               "small": os.getenv("NVIDIA_MODEL"), "big": os.getenv("NVIDIA_BIG_MODEL"),
               "safety": os.getenv("NVIDIA_MODEL")},
}
PRICES = yaml.safe_load(Path("prices.yml").read_text(encoding="utf-8"))


class Unavailable(Exception):
    """Nothing could do this step, so the request must stop."""


def ready(*order):
    return [(name, ALL[name]) for name in order if os.getenv(ALL[name]["key"])]


def use(model, tokens_in, tokens_out):
    """What one AI call used. The cost is None if the model has no published price."""
    price = PRICES.get(model)
    cost = (tokens_in * price["in"] + tokens_out * price["out"]) / 1_000_000 if price else None
    return {"model": model, "tokens": tokens_in + tokens_out, "cost": cost}


async def answer(messages, size="small"):
    """Returns (text, model, use). Tries the chosen size on Groq, then Groq's other size, then NVIDIA."""
    sizes = (size, "small" if size == "big" else "big")
    async with httpx.AsyncClient(timeout=45, transport=httpx.AsyncHTTPTransport(retries=2)) as client:
        for name, p, model in [(n, p, p[s]) for n, p in ready("groq", "nvidia") for s in sizes if p[s]]:
            try:
                r = await client.post(p["url"] + "/chat/completions",
                                      headers={"Authorization": f"Bearer {os.environ[p['key']]}"},
                                      json={"model": model, "messages": messages,
                                            **(p.get("small_options", {}) if model == p["small"] else {})})
                r.raise_for_status()
                data = r.json()
                if text := data["choices"][0]["message"]["content"]:
                    used = data["usage"]
                    return (text, f"{name}: {model.split('/')[-1]}",
                            use(model, used["prompt_tokens"], used["completion_tokens"]))
            except (httpx.HTTPError, ValueError, KeyError, IndexError) as error:
                print(f"{name} {model} answer failed: {error!r}", flush=True)
    raise Unavailable("No AI model could answer. Check the keys in .env.")
