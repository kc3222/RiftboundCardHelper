"""Plain data types shared by the parser, data sources and optimizer."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class WantedCard:
    name: str
    quantity: int


@dataclass(frozen=True)
class Seller:
    """One package: a marketplace seller, or TCGplayer Direct as a single seller.

    Shipping is a flat fee per order, waived when the product subtotal reaches
    `free_shipping_threshold` (None means the seller never ships free).
    """

    id: str
    name: str
    shipping_cost: float
    free_shipping_threshold: float | None = None
    url: str | None = None

    def shipping_for(self, subtotal: float) -> float:
        if subtotal <= 0:
            return 0.0
        if self.free_shipping_threshold is not None and subtotal >= self.free_shipping_threshold - 1e-9:
            return 0.0
        return self.shipping_cost


@dataclass(frozen=True)
class Listing:
    id: str
    card_name: str          # the name from the user's list this listing satisfies
    product_name: str       # the product as the marketplace names it
    seller_id: str
    price: float
    quantity: int           # copies available
    condition: str = "Near Mint"
    printing: str = "Normal"
    set_name: str = ""
    url: str | None = None


@dataclass
class MarketData:
    """Everything the optimizer needs: who sells what, and how each seller ships."""

    sellers: dict[str, Seller] = field(default_factory=dict)
    listings: dict[str, list[Listing]] = field(default_factory=dict)  # by card name
    not_found: list[str] = field(default_factory=list)
