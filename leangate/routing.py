"""Layer 2: Routing. Picks the small or big model by how hard the question is, learned from the pairs in routes.yml.

Each pair is an easy and a hard question on the same topic. The average step from easy to hard gives a direction,
and a new question is placed along it. No AI call is needed.
"""
from pathlib import Path

import yaml

from local import alike, embed

PAIRS = yaml.safe_load(Path("routes.yml").read_text(encoding="utf-8"))
_learned = []


async def learn():
    easy, hard = [await embed([pair[i] for pair in PAIRS]) for i in (0, 1)]
    step = [sum(h) / len(hard) - sum(e) / len(easy) for h, e in zip(zip(*hard), zip(*easy))]
    low, high = [sum(alike(step, v) for v in group) / len(group) for group in (easy, hard)]
    return step, low, high


async def pick(vector) -> tuple[str, str]:
    """Returns (small or big, why). 0% is like the easy examples, 100% is like the hard ones."""
    if not _learned:
        _learned.append(await learn())
    step, low, high = _learned[0]
    hard = (alike(step, vector) - low) / (high - low)
    return ("big" if hard > 0.5 else "small"), f"difficulty {min(max(hard, 0), 1):.0%}"
