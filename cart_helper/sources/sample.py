"""Made-up listings for trying the app without live data.

Prices and sellers are generated from each card's name, so the same list always
gives the same results. Shipping rules mimic what TCGplayer sellers commonly
use: a ~$1-2 fee, free over $5 or $35, and TCGplayer Direct free over $50.
"""
from __future__ import annotations

import random
import zlib

from ..models import Listing, MarketData, Seller, WantedCard

_NAMES = [
    "Big Top Games", "Rift Runners", "Nexus Cards", "Piltover Trading", "Zaun Underground",
    "Card Kingdom Plus", "Shurima Sands", "Ionia Collectibles", "Freljord Frost", "Demacia Deals",
    "Noxus Gaming", "Bilgewater Bargains", "Targon Peak TCG", "Void Card Shop", "Bandle City Cards",
    "Shadow Isles Singles", "Ixtal Games", "Mount Card Co", "Lane Swap TCG", "Baron Buff Cards",
    "Dragon Pit Singles", "Turret Dive Games", "Blue Buff Bazaar", "Jungle Camp Cards", "Rune Cards",
    "Elder Drake Trading", "Herald Hobby", "Inhibitor Games", "Minion Wave TCG", "Recall Retail",
]


def _sellers() -> dict[str, Seller]:
    rng = random.Random(7)
    out = {}
    for i, name in enumerate(_NAMES):
        threshold = rng.choice([5.0, 5.0, 35.0, 35.0, None])
        out[f"s{i}"] = Seller(f"s{i}", name, rng.choice([0.99, 1.29, 1.49, 1.99]), threshold)
    out["direct"] = Seller("direct", "TCGplayer Direct", 3.99, 50.0)
    return out


def fetch(cards: list[WantedCard]) -> MarketData:
    sellers = _sellers()
    market = MarketData(sellers=sellers)
    ids = list(sellers)
    for card in cards:
        rng = random.Random(zlib.crc32(card.name.casefold().encode()))
        base = round(rng.choice([0.1, 0.15, 0.25, 0.5, 1, 2, 4, 9, 18]) * rng.uniform(0.8, 1.3), 2)
        listings = []
        for sid in rng.sample(ids, rng.randint(8, 22)):
            lp = rng.random() < 0.35
            price = max(0.05, round(base * rng.uniform(0.85, 1.6) * (0.85 if lp else 1), 2))
            listings.append(Listing(
                id=f"{sid}:{card.name}", card_name=card.name, product_name=card.name,
                seller_id=sid, price=price, quantity=rng.randint(1, 6),
                condition="Lightly Played" if lp else "Near Mint", set_name="Sample",
            ))
        market.listings[card.name] = listings
    return market
