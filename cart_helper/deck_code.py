"""Decode Riftbound deck codes (the "CMAAAA..." strings shared by deck builders).

Python port of the decoder in https://github.com/Piltover-Archive/RiftboundDeckCodes
(Apache 2.0), format 1, versions 1 to 6.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field

_SETS = {0: "OGN", 1: "OGS", 2: "ARC", 3: "SFD", 4: "UNL", 5: "VEN", 6: "RAD", 7: "LGC"}
_VARIANTS = {0: "", 1: "a", 2: "*", 3: "b"}
_MAX_VERSION = 6


class DeckCodeError(ValueError):
    pass


@dataclass
class DecodedDeck:
    main: list[tuple[str, int]] = field(default_factory=list)       # (card code, copies)
    sideboard: list[tuple[str, int]] = field(default_factory=list)
    champion: str | None = None                                     # normally also in `main`
    extra_legends: list[str] = field(default_factory=list)


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def byte(self) -> int:
        if self.pos >= len(self.data):
            raise DeckCodeError("the code is cut short")
        self.pos += 1
        return self.data[self.pos - 1]

    def varint(self) -> int:
        value = shift = 0
        while True:
            b = self.byte()
            value |= (b & 0x7F) << shift
            if not b & 0x80:
                return value
            shift += 7

    def group(self) -> tuple[str, str]:
        set_id, variant_id = self.varint(), self.varint()
        if set_id not in _SETS or variant_id not in _VARIANTS:
            raise DeckCodeError("it uses a set or variant this app doesn't know")
        return _SETS[set_id], _VARIANTS[variant_id]

    def number(self, flagged: bool) -> str:
        flag = self.byte() if flagged else 0
        n = self.varint()
        if flag == 0:
            return f"{n:03d}"
        if flag == 1:
            return f"R{n:02d}"
        if flag == 2:
            return f"SP{n}"
        raise DeckCodeError("it uses a card numbering this app doesn't know")

    def card(self, flagged: bool) -> str:
        set_code, variant = self.group()
        return f"{set_code}-{self.number(flagged)}{variant}"

    def copies(self, count: int, flagged: bool) -> list[tuple[str, int]]:
        """Every card that appears `count` times."""
        out = []
        for _ in range(self.varint()):
            size = self.varint()
            set_code, variant = self.group()
            out += [(f"{set_code}-{self.number(flagged)}{variant}", count) for _ in range(size)]
        return out

    def section(self, max_count: int, flagged: bool) -> list[tuple[str, int]]:
        return [c for n in range(max_count, 0, -1) for c in self.copies(n, flagged)]

    def sparse_section(self, flagged: bool) -> list[tuple[str, int]]:
        return [c for _ in range(self.varint()) for c in self.copies(self.varint(), flagged)]


def decode(code: str) -> DecodedDeck:
    code = code.strip().rstrip("=").upper()
    try:
        data = base64.b32decode(code + "=" * (-len(code) % 8))
    except binascii.Error:
        raise DeckCodeError("it isn't a valid deck code") from None

    r = _Reader(data)
    head = r.byte()
    fmt, version = head >> 4, head & 0x0F
    if fmt != 1 or version < 1:
        raise DeckCodeError("it isn't a Riftbound deck code")
    if version > _MAX_VERSION:
        raise DeckCodeError(f"it uses a newer deck code version ({version}) than this app supports")

    deck = DecodedDeck()
    if version >= 5:
        prefix = r.byte()
        if prefix > 1:
            raise DeckCodeError("it isn't a valid deck code")
        flagged = prefix == 1
        deck.main = r.sparse_section(flagged)
        deck.sideboard = r.sparse_section(flagged)
    else:
        flagged = version == 4
        deck.main = r.section(12, flagged)
        if version >= 2:
            deck.sideboard = r.section(3, flagged)

    if version >= 3 and r.byte() == 1:
        deck.champion = r.card(flagged)
    if version >= 6:
        deck.extra_legends = [r.card(flagged) for _ in range(r.varint())]
    return deck
