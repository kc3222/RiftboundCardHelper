"""Refresh cart_helper/data/cards.json from the official Riftbound card gallery.

Run this after a new set is released:  .venv/bin/python scripts/update_cards.py
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

URL = "https://riftbound.leagueoflegends.com/en-us/card-gallery/"
OUT = Path(__file__).resolve().parent.parent / "cart_helper" / "data" / "cards.json"


def gallery_cards(html: str) -> list[dict]:
    match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not match:
        raise SystemExit("Card data not found: the gallery page layout has changed.")
    blades = json.loads(match[1])["props"]["pageProps"]["page"]["blades"]
    for blade in blades:
        if blade.get("type") == "riftboundCardGallery":
            return blade["cards"]["items"]
    raise SystemExit("Card gallery not found: the gallery page layout has changed.")


def card_type(card: dict) -> str:
    types = card["cardType"]["type"]
    if types:
        return types[0]["label"]
    # A few cards have no type, but their image description starts with it.
    match = re.match(r"Riftbound (\w+)", card["cardImage"].get("accessibilityText") or "")
    return match[1] if match else "Unit"


def full_name(card: dict, kind: str) -> str:
    """The name deck lists use: "Jinx, Loose Cannon", not just "Loose Cannon" or "Jinx"."""
    name = card["name"].strip()
    if kind == "Legend":
        tags = (card.get("tags") or {}).get("tags") or []
        return f"{tags[-1]}, {name}" if tags else name
    if kind == "Unit" and card.get("subtitle"):
        return f"{name}, {card['subtitle'].strip()}"
    return name


def main() -> None:
    # curl rather than urllib: python.org builds on macOS ship without root certificates.
    html = subprocess.run(["curl", "-fsSL", "-m", "60", "-A", "Mozilla/5.0", URL],
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout

    cards = {}
    for card in gallery_cards(html):
        kind = card_type(card)
        code = card["publicCode"].split("/")[0]
        image = card["cardImage"]["url"].split("?")[0]
        cards[code] = {"name": full_name(card, kind), "type": kind, "image": image}

    OUT.parent.mkdir(exist_ok=True)
    lines = [f"{json.dumps(c)}: {json.dumps(cards[c], ensure_ascii=False)}" for c in sorted(cards)]
    OUT.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    print(f"Wrote {len(cards)} printings to {OUT}")


if __name__ == "__main__":
    main()
