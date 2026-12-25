"""Layer 3: Private data and secrets. Hidden before any AI sees the text, and put back in the reply.

Fixed patterns find numbers and keys. GLiNER, an AI model on this computer, finds names and addresses.
The real values live in memory for one request only.
"""
import os
import re
from collections import Counter
from pathlib import Path

import yaml
from nemoguardrails.library.gliner.request import gliner_request

from providers import Unavailable

RULES = yaml.safe_load(Path("private.yml").read_text(encoding="utf-8"))
KEEP = {w.casefold() for w in RULES["never_hide"]}
KINDS = {**{k: "" for k in RULES["patterns"]}, **{v: "" for v in RULES["ai_labels"].values()}}
TAG = re.compile(r"<?\b((?:%s)_\d+)\b>?" % "|".join(KINDS))
URL = os.getenv("MODELS_URL", "http://models:8000") + "/v1/extract"


async def find(text):
    """Returns (start, end, kind). Exact patterns come first, then what the AI model found."""
    found = [(*m.span(m.lastindex or 0), kind) for kind, p in RULES["patterns"].items() for m in re.finditer(p, text)]
    try:
        result = await gliner_request(text, URL, [*RULES["ai_labels"], *RULES["not_private"]], RULES["threshold"])
    except Exception as error:  # never send text that was not checked
        raise Unavailable("The private data check could not run.") from error
    best = sorted(result["entities"], key=lambda e: -e["score"])
    return found + [(e["start_position"], e["end_position"], RULES["ai_labels"][e["suggested_label"]])
                    for e in best if e["suggested_label"] in RULES["ai_labels"]]


class Session:
    """One per request, so the same value always gets the same tag."""

    def __init__(self):
        self.tags = {}  # (kind, value in lower case) -> (tag, real value)
        self.secret = set()  # tags from the app's instructions that must never reach a user

    async def hide(self, text: str, instructions=False) -> str:
        chosen, tagged = [], [m.span() for m in TAG.finditer(text)]  # a tag is never hidden again

        def add(start, end, kind):
            if text[start:end].casefold() not in KEEP and all(
                    end <= s or start >= e for s, e, *_ in chosen + tagged):
                chosen.append((start, end, kind))

        for span in await find(text):
            add(*span)
        known = {(v, k) for k, v in self.tags} | {(text[s:e], k) for s, e, k in chosen}
        for value, kind in known:  # hide every repeat of a value already found
            for m in re.finditer(rf"(?<!\w){re.escape(value)}(?!\w)", text, re.I):
                add(*m.span(), kind)

        for start, end, kind in sorted(chosen, reverse=True):
            value = text[start:end]
            tag = f"{kind}_{sum(k == kind for k, _ in self.tags) + 1}"
            tag, _ = self.tags.setdefault((kind, value.casefold()), (tag, value))
            if instructions and kind not in RULES["show_from_instructions"]:
                self.secret.add(tag)
            text = f"{text[:start]}<{tag}>{text[end:]}"
        return text

    def restore(self, text: str) -> str:
        real = dict(self.tags.values())
        return TAG.sub(lambda m: "[hidden]" if m[1] in self.secret else real.get(m[1], m[0]), text)

    def counts(self) -> dict:
        return dict(Counter(kind for kind, _ in self.tags))
