"""Turn a pasted card list into (name, quantity) pairs.

Accepts the common deck-list shapes, one card per line:
    3 Jinx, Loose Cannon
    3x Jinx, Loose Cannon
    Jinx, Loose Cannon x3
    Jinx, Loose Cannon          (quantity 1)
Blank lines, comments (# or //) and section headers ending in ':' are skipped.
Repeated names are added together.
"""
from __future__ import annotations

import re

from .models import WantedCard

_LEADING_QTY = re.compile(r"^(\d+)\s*[xX×]?\s+(.+)$")
_TRAILING_QTY = re.compile(r"^(.+?)\s+[xX×]\s*(\d+)$")


def parse_card_list(text: str) -> tuple[list[WantedCard], list[str]]:
    """Return the wanted cards in first-seen order, and the lines that could not be read."""
    totals: dict[str, int] = {}
    display: dict[str, str] = {}
    problems: list[str] = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "//")) or line.endswith(":"):
            continue

        qty, name = 1, line
        if m := _LEADING_QTY.match(line):
            qty, name = int(m.group(1)), m.group(2)
        elif m := _TRAILING_QTY.match(line):
            name, qty = m.group(1), int(m.group(2))

        name = " ".join(name.split())
        if qty <= 0 or not name:
            problems.append(raw)
            continue

        key = name.casefold()
        display.setdefault(key, name)
        totals[key] = totals.get(key, 0) + qty

    return [WantedCard(display[k], q) for k, q in totals.items()], problems
