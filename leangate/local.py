"""Turns sentences into numbers with the small model on this computer. Used by the cache and routing."""
import os

import httpx

URL = os.getenv("MODELS_URL", "http://models:8000") + "/v1/embed"


async def embed(texts: list[str]) -> list[list[float]]:
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(URL, json={"texts": texts})
        r.raise_for_status()
        return r.json()["vectors"]


def alike(a, b) -> float:
    """1 means the same meaning, near 0 means unrelated."""
    return sum(x * y for x, y in zip(a, b))
