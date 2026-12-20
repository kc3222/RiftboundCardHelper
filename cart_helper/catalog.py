"""Look up cards by printed code or by name. All printings of a card share one name."""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

CARD_DATA = Path(__file__).with_name("data") / "cards.json"


# A printing note at the end of a name, as stores and collection apps write it.
_VARIANT_NOTE = re.compile(
    r"[\s\-–—:|/,]*\b(alt(ernate|ernative)?(\s*-?\s*art)?|signature|sig(ned)?|foil|non-?foil|showcase"
    r"|over-?numbered|promo|full\s*art|extended(\s*art)?|borderless|prerelease|metal|special|variant"
    r"|normal|standard|common|uncommon|rare|epic)\.?\s*$", re.I)


@dataclass(frozen=True)
class Card:
    name: str
    type: str
    image: str = ""


def name_key(name: str) -> str:
    """Ignore case, accents, punctuation and notes like "(Alternate Art)"."""
    name = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", name)
    name = unicodedata.normalize("NFKD", name).casefold()
    return "".join(c for c in name if c.isalnum())


class Catalog:
    def __init__(self, printings: dict[str, dict]):
        # One Card per name, taken from its plainest printing: the earliest one that
        # isn't an "a", "b" or "*" variant. Every printing's code points to that Card.
        self.by_name: dict[str, Card] = {}
        for code in sorted(printings, key=lambda c: (not c[-1].isdigit(), c)):
            c = printings[code]
            self.by_name.setdefault(name_key(c["name"]), Card(c["name"], c["type"], c.get("image", "")))
        self.by_code = {code.upper(): self.by_name[name_key(c["name"])] for code, c in printings.items()}
        # Legends are printed as just "Loose Cannon"; accept that too.
        for card in list(self.by_name.values()):
            if card.type == "Legend" and ", " in card.name:
                self.by_name.setdefault(name_key(card.name.split(", ", 1)[1]), card)

    @classmethod
    def load(cls) -> Catalog:
        return cls(json.loads(CARD_DATA.read_text(encoding="utf-8")))

    def find_code(self, code: str) -> Card | None:
        match = re.fullmatch(r"([A-Z]+)-(SP|R|T)?0*(\d+)([A-Z*]?)", code.upper())
        if not match:
            return None
        set_code, prefix, digits, variant = match.groups()
        width = {None: 3, "R": 2, "T": 2, "SP": 1}[prefix]
        base = f"{set_code}-{prefix or ''}{digits.zfill(width)}"
        variant = "*" if variant == "S" else variant
        # An unlisted variant is still the same card as the base printing.
        return self.by_code.get(base + variant) or self.by_code.get(base)

    def find_name(self, name: str) -> Card | None:
        card = self.by_name.get(name_key(name))
        if card is None:
            # "Ahri, Alluring - Alternate Art", "Ahri, Alluring Signature Foil": the same card.
            bare = name
            while (shorter := _VARIANT_NOTE.sub("", bare)) != bare:
                bare = shorter
            if bare != name:
                card = self.by_name.get(name_key(bare))
        return card

    def suggest(self, name: str) -> list[str]:
        key = name_key(name)
        if not key:
            return []
        keys = [k for k in self.by_name if len(key) >= 3 and k.startswith(key)]
        keys += difflib.get_close_matches(key, self.by_name, n=3, cutoff=0.75)
        return list(dict.fromkeys(self.by_name[k].name for k in keys))[:3]
