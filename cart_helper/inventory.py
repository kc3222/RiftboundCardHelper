"""Where each owned card physically is, when decks share copies.

You own some copies of a card and several decks may list it. The copies sit in
whichever deck was played most recently; a deck that wasn't played last has to
take them back (from loose copies first, then from other decks) to be assembled.
"""
from __future__ import annotations

from datetime import datetime, timezone


def _count(cards) -> dict[str, int]:
    """Copies per card key, adding up repeated keys and skipping bad or non-positive quantities."""
    out: dict[str, int] = {}
    for c in cards or []:
        if not isinstance(c, dict):
            continue
        key = c.get("key")
        try:
            n = int(c.get("quantity", 0))
        except (TypeError, ValueError):
            continue
        if key and n > 0:
            out[key] = out.get(key, 0) + n
    return out


def _played_at(value) -> datetime | None:
    """The deck's last play time, or None if it was never played or the time can't be read."""
    if not isinstance(value, str) or not value:
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def rank(decks: list[dict]) -> list[dict]:
    """Decks played most recently first; never-played decks after, in the order given."""
    played = [d for d in decks if d["played"] is not None]
    never = [d for d in decks if d["played"] is None]
    return sorted(played, key=lambda d: d["played"], reverse=True) + never


def locate(owned: list[dict], decks: list[dict]) -> dict:
    """Which decks hold each owned card, and where each deck gets the copies it's short of."""
    have = _count(owned)
    seen: set[str] = set()
    clean = []
    for i, d in enumerate(decks or []):
        if not isinstance(d, dict):
            continue
        deck_id = str(d.get("id") or i)
        if deck_id in seen:
            continue
        seen.add(deck_id)
        clean.append({"id": deck_id, "name": d.get("name") or "", "played": _played_at(d.get("last_played")),
                      "need": _count(d.get("cards"))})
    ranked = rank(clean)

    keys = list(have)
    for d in ranked:
        keys += [k for k in d["need"] if k not in have and k not in keys]

    cards: dict[str, dict] = {}
    for key in keys:
        left = have.get(key, 0)
        holders = []
        for d in ranked:
            n = min(d["need"].get(key, 0), left)
            if n > 0:
                holders.append({"id": d["id"], "name": d["name"], "count": n})
                left -= n
        cards[key] = {"owned": have.get(key, 0), "decks": holders, "loose": left}

    views: dict[str, dict] = {}
    for d in ranked:
        view = {}
        for key, need in d["need"].items():
            card = cards[key]
            here = next((h["count"] for h in card["decks"] if h["id"] == d["id"]), 0)
            short = need - here
            from_loose = min(short, card["loose"])
            short -= from_loose
            take = []
            for h in reversed(card["decks"]):   # least recently played first
                if short <= 0:
                    break
                if h["id"] != d["id"]:
                    n = min(short, h["count"])
                    take.append({"id": h["id"], "name": h["name"], "count": n})
                    short -= n
            view[key] = {"need": need, "here": here, "loose": from_loose, "take": take,
                         "missing": max(0, need - card["owned"])}
        views[d["id"]] = view

    return {"order": [d["id"] for d in ranked], "cards": cards, "decks": views}
