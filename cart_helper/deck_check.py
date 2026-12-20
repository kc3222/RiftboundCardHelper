"""Read card lists, and compare a deck with a collection to find missing cards.

Collections and decks take the same formats, and formats can be mixed line by line:
    Legend: / MainDeck: / Sideboard: ...   section headers, as deck builders export them
    3 Defy    3x Defy    Defy x3    Defy   card names
    3 OGN-045    3 Defy (OGN-045)          card codes, with or without the name
    OGN-045-1 OGN-045-1 ...                Tabletop Simulator export
    CMAAAAAAAAAACAQAAAVK...                deck code
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .catalog import Card, Catalog, name_key
from .deck_code import DeckCodeError, decode

SECTIONS = ["Legend", "Main deck", "Battlefields", "Runes", "Sideboard"]
_SECTION_BY_TYPE = {"Legend": "Legend", "Battlefield": "Battlefields", "Rune": "Runes"}

_HEADER = re.compile(
    r"(legends?|(chosen )?champions?|main ?(deck|board)?|deck|battlefields?|runes?|rune ?deck"
    r"|units?|spells?|gears?|side ?(board|deck)?)\s*(\(\d+\))?\s*:?", re.I)
_DECK_CODE = re.compile(r"[A-Z2-7]{20,}=*", re.I)
_CARD_CODE = re.compile(r"(?<![\w-])([A-Z]{3}-(?:SP|R|T)?\d{1,3}(?:[a-z](?![a-z])|\*)?)(?:[/-]\d+)?(?![\w*])", re.I)
_LEADING_QTY = re.compile(r"(\d+)(?:\s*[x×](?=\s)|\s*[,;\t]|\s)\s*(.+)", re.I)
_TRAILING_QTY = re.compile(r"(.+?)(?:\s+[x×]\s*|\s*[,;\t]\s*)(\d+)", re.I)


@dataclass
class Entry:
    key: str
    name: str
    section: str
    quantity: int
    card: Card | None = None   # None when it isn't in the card database


@dataclass
class CardList:
    entries: list[Entry] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)   # names/codes not in the card database
    errors: list[dict] = field(default_factory=list)   # {line, message} for lines that could not be read

    def fail(self, line: str, message: str) -> None:
        self.errors.append({"line": line, "message": message})

    def add(self, card: Card | None, label: str, quantity: int, sideboard: bool) -> None:
        if card is None:
            # Keep it: it still matches the same text in the other list.
            if label not in self.unknown:
                self.unknown.append(label)
            key, name, section = name_key(label) or label, label, "Main deck"
        else:
            key, name = name_key(card.name), card.name
            section = _SECTION_BY_TYPE.get(card.type, "Main deck")
        self.entries.append(Entry(key, name, "Sideboard" if sideboard else section, quantity, card))


def parse(text: str, catalog: Catalog) -> CardList:
    out = CardList()
    sideboard = False
    for raw in text.splitlines():
        line = raw.strip().strip("\ufeff")
        if not line or line.startswith(("#", "//")):
            continue
        if _HEADER.fullmatch(line) or line.endswith(":"):
            sideboard = line.lower().startswith("side")
        elif line.lower().startswith(("http://", "https://")):
            out.fail(line, "Links can't be opened. Paste the deck's text or code instead.")
        elif _DECK_CODE.fullmatch(line) and not catalog.find_name(line):
            _add_deck_code(out, line, catalog)
        elif all(_CARD_CODE.fullmatch(token) for token in line.split()):
            for token in line.split():
                code = _CARD_CODE.fullmatch(token)[1]
                out.add(catalog.find_code(code), code.upper(), 1, sideboard)
        else:
            _add_line(out, line, catalog, sideboard)
    return out


def _add_deck_code(out: CardList, code: str, catalog: Catalog) -> None:
    try:
        deck = decode(code)
    except DeckCodeError as err:
        out.fail(code, f"This deck code can't be read: {err}.")
        return
    for card_code, n in deck.main:
        out.add(catalog.find_code(card_code), card_code, n, False)
    # The chosen champion is one of the main deck copies, so only add it if it's absent.
    champion = deck.champion and catalog.find_code(deck.champion)
    in_main = any(c == deck.champion or (champion and catalog.find_code(c) == champion) for c, _ in deck.main)
    if deck.champion and not in_main:
        out.add(champion, deck.champion, 1, False)
    for card_code in deck.extra_legends:
        out.add(catalog.find_code(card_code), card_code, 1, False)
    for card_code, n in deck.sideboard:
        out.add(catalog.find_code(card_code), card_code, n, True)


def _add_line(out: CardList, line: str, catalog: Catalog, sideboard: bool) -> None:
    quantity, name = 1, line
    if m := _LEADING_QTY.fullmatch(line):
        quantity, name = int(m[1]), m[2]
    elif m := _TRAILING_QTY.fullmatch(line):
        quantity, name = int(m[2]), m[1]
    name = " ".join(name.split()).strip("\"' ,;")
    if not name_key(name):
        out.fail(line, "This line has no card name.")
        return
    if quantity == 0:
        return

    code = _CARD_CODE.search(name)
    card = catalog.find_code(code[1]) if code else None
    if card is None:
        # Drop the code (e.g. an unlisted promo number) and go by the name.
        bare = " ".join(_CARD_CODE.sub(" ", name).replace("()", "").replace("[]", "").split())
        if name_key(bare):
            name = bare
        card = catalog.find_name(name)
    out.add(card, name, quantity, sideboard)


def _describe(entry: Entry) -> dict:
    card = entry.card
    return {"key": entry.key, "name": entry.name, "type": card.type if card else "Unknown",
            "image": card.image if card else ""}


def read_cards(text: str, catalog: Catalog) -> dict:
    """The cards in a list, with copies added up, for adding to a collection."""
    parsed = parse(text, catalog)
    cards: dict[str, dict] = {}
    for e in parsed.entries:
        card = cards.setdefault(e.key, {**_describe(e), "quantity": 0})
        card["quantity"] += e.quantity
        if e.card is None:
            card["suggestions"] = catalog.suggest(e.name)
    return {"cards": list(cards.values()), "errors": parsed.errors}


def check(have_text: str, deck_text: str, catalog: Catalog, skip: set[str] = frozenset()) -> dict:
    """Compare the deck with the collection, leaving out the sections named in `skip`."""
    have, deck = parse(have_text, catalog), parse(deck_text, catalog)

    owned: dict[str, int] = {}
    for e in have.entries:
        owned[e.key] = owned.get(e.key, 0) + e.quantity

    cards: dict[str, dict] = {}
    for e in deck.entries:
        if e.section in skip:
            continue
        card = cards.setdefault(e.key, {**_describe(e), "sections": {}, "need": 0})
        card["sections"][e.section] = card["sections"].get(e.section, 0) + e.quantity
        card["need"] += e.quantity

    for key, card in cards.items():
        card["have"] = owned.get(key, 0)
        card["missing"] = max(0, card["need"] - card["have"])
        card["section"] = min(card["sections"], key=SECTIONS.index)

    rows = sorted(cards.values(), key=lambda c: (SECTIONS.index(c["section"]), c["name"].casefold()))
    return {
        "cards": rows,
        "need": sum(c["need"] for c in rows),
        "missing": sum(c["missing"] for c in rows),
        "unknown": [{"text": u, "suggestions": catalog.suggest(u)} for u in deck.unknown],
        "errors": deck.errors,
    }
