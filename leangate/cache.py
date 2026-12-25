"""Layer 4: Cache. Reuses a checked answer when the same app gets a question that means the same.

Kept in memory. Questions or answers with private data, and answers that were not checked, are never saved.
"""
import re
from collections import defaultdict, deque

from local import alike

SAME = 0.93  # how alike two questions must be. Lower saves more but risks a wrong answer.
saved = defaultdict(lambda: deque(maxlen=500))  # (app, instructions) -> (vector, numbers and negatives, answer)
EXACT = re.compile(r"\d+|\b(?:not|no|never|without|\w+n't)\b", re.I)


def _exact(question):
    """Two questions with different numbers, or only one with a 'not', never match."""
    return sorted(w.lower() for w in EXACT.findall(question))


def find(place, question, vector):
    """Returns the saved answer, or None."""
    same = [(alike(vector, v), a) for v, exact, a in saved[place] if exact == _exact(question)]
    score, answer = max(same, default=(0, None))
    return answer if score >= SAME else None


def save(place, question, vector, answer):
    saved[place].append((vector, _exact(question), answer))
