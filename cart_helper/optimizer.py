"""Pick which listing to buy for every card so that cards + shipping is as low as possible.

The search is a local search over *which sellers to buy from*:

1. Start from "cheapest copy of every card" (what you get by just clicking the
   lowest price), then shuffle units between those sellers to cut shipping.
2. Repeatedly try dropping a seller, or adding a seller that carries many of the
   cards and then dropping whichever sellers it makes unnecessary. Keep the best
   change, stop when nothing lowers the total.

Within a fixed set of sellers, each card goes to its cheapest listing, then
single units are moved between sellers (and batches of units are moved to push
a seller over its free-shipping threshold) while that lowers the total.

This is not guaranteed to find the absolute minimum, but it reliably finds the
big wins (consolidating into a few sellers, reaching free-shipping thresholds)
and runs in a second or two for a typical list.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Listing, MarketData, Seller, WantedCard

EPS = 1e-6
MAX_ADD_CANDIDATES = 40
MAX_ROUNDS = 50


@dataclass
class _Plan:
    take: dict[str, int]  # listing id -> copies taken
    cost: float


class _Problem:
    def __init__(self, cards: list[WantedCard], market: MarketData):
        self.cards = [c for c in cards if market.listings.get(c.name)]
        self.sellers: dict[str, Seller] = market.sellers
        self.listing: dict[str, Listing] = {}
        self.by_card: dict[str, list[Listing]] = {}
        for c in self.cards:
            ls = sorted(market.listings[c.name], key=lambda l: l.price)
            self.by_card[c.name] = ls
            for l in ls:
                self.listing[l.id] = l

    # ---- cost -------------------------------------------------------------
    def subtotals(self, take: dict[str, int]) -> dict[str, float]:
        sub: dict[str, float] = {}
        for lid, n in take.items():
            if n:
                l = self.listing[lid]
                sub[l.seller_id] = sub.get(l.seller_id, 0.0) + l.price * n
        return sub

    def cost(self, take: dict[str, int]) -> float:
        sub = self.subtotals(take)
        return sum(sub.values()) + sum(self.sellers[s].shipping_for(v) for s, v in sub.items())

    def _ship_delta(self, seller_id: str, subtotal: float, change: float) -> float:
        s = self.sellers[seller_id]
        return s.shipping_for(subtotal + change) - s.shipping_for(subtotal)

    # ---- assignment within a fixed set of sellers -------------------------
    def cheapest_within(self, open_sellers: set[str]) -> dict[str, int] | None:
        take: dict[str, int] = {}
        for c in self.cards:
            need = c.quantity
            for l in self.by_card[c.name]:
                if l.seller_id not in open_sellers:
                    continue
                n = min(need, l.quantity)
                take[l.id] = n
                need -= n
                if need == 0:
                    break
            if need:
                return None
        return take

    def polish(self, take: dict[str, int], open_sellers: set[str]) -> dict[str, int]:
        take = dict(take)
        for _ in range(200):
            if not (self._move_single_units(take, open_sellers) or self._fill_to_threshold(take, open_sellers)):
                break
        return {k: v for k, v in take.items() if v}

    def _move_single_units(self, take: dict[str, int], open_sellers: set[str]) -> bool:
        sub = self.subtotals(take)
        best = (-EPS, None, None)
        for lid, n in take.items():
            if not n:
                continue
            src = self.listing[lid]
            for dst in self.by_card[src.card_name]:
                if dst.id == lid or dst.seller_id not in open_sellers:
                    continue
                if take.get(dst.id, 0) >= dst.quantity:
                    continue
                if dst.seller_id == src.seller_id:
                    delta = dst.price - src.price
                else:
                    delta = (dst.price - src.price
                             + self._ship_delta(src.seller_id, sub.get(src.seller_id, 0.0), -src.price)
                             + self._ship_delta(dst.seller_id, sub.get(dst.seller_id, 0.0), dst.price))
                if delta < best[0]:
                    best = (delta, lid, dst.id)
        if best[1] is None:
            return False
        take[best[1]] -= 1
        take[best[2]] = take.get(best[2], 0) + 1
        return True

    def _fill_to_threshold(self, take: dict[str, int], open_sellers: set[str]) -> bool:
        """Move several units at once onto a seller to cross its free-shipping line."""
        sub = self.subtotals(take)
        current = self.cost(take)
        for sid, amount in sub.items():
            seller = self.sellers[sid]
            if seller.free_shipping_threshold is None or seller.shipping_for(amount) == 0:
                continue
            # units held elsewhere that this seller could supply, cheapest extra cost first
            options = []
            for lid, n in take.items():
                src = self.listing[lid]
                if not n or src.seller_id == sid:
                    continue
                for dst in self.by_card[src.card_name]:
                    if dst.seller_id == sid:
                        options.extend([(dst.price - src.price, lid, dst.id)] * n)
                        break
            options.sort()
            trial = dict(take)
            gained = amount
            for _, lid, did in options:
                if trial.get(did, 0) >= self.listing[did].quantity:
                    continue
                trial[lid] -= 1
                trial[did] = trial.get(did, 0) + 1
                gained += self.listing[did].price
                if gained >= seller.free_shipping_threshold - 1e-9:
                    break
            if gained >= seller.free_shipping_threshold - 1e-9 and self.cost(trial) < current - EPS:
                take.clear()
                take.update(trial)
                return True
        return False

    def plan_for(self, open_sellers: set[str]) -> _Plan | None:
        take = self.cheapest_within(open_sellers)
        if take is None:
            return None
        take = self.polish(take, open_sellers)
        return _Plan(take, self.cost(take))


def _used_sellers(problem: _Problem, take: dict[str, int]) -> set[str]:
    return {problem.listing[l].seller_id for l, n in take.items() if n}


def _add_candidates(problem: _Problem) -> list[str]:
    """Sellers worth trying to add: the ones carrying the most cards on the list."""
    carried: dict[str, set[str]] = {}
    for card, ls in problem.by_card.items():
        for l in ls:
            carried.setdefault(l.seller_id, set()).add(card)
    ranked = sorted(carried, key=lambda s: -len(carried[s]))
    return ranked[:MAX_ADD_CANDIDATES]


def _drop_what_you_can(problem: _Problem, plan: _Plan) -> _Plan:
    improved = True
    while improved:
        improved = False
        sub = problem.subtotals(plan.take)
        for sid in sorted(sub, key=sub.get):
            trial = problem.plan_for(set(sub) - {sid})
            if trial and trial.cost < plan.cost - EPS:
                plan, improved = trial, True
                break
    return plan


def optimize(cards: list[WantedCard], market: MarketData) -> dict:
    problem = _Problem(cards, market)
    all_sellers = set(problem.sellers)

    baseline = problem.cheapest_within(all_sellers)
    if baseline is None:
        short = [c.name for c in problem.cards
                 if sum(l.quantity for l in problem.by_card[c.name]) < c.quantity]
        return {"error": "Not enough copies listed for: " + ", ".join(short)}

    plan = problem.plan_for(_used_sellers(problem, baseline))
    plan = _drop_what_you_can(problem, plan)
    candidates = _add_candidates(problem)

    for _ in range(MAX_ROUNDS):
        used = _used_sellers(problem, plan.take)
        best = plan
        for sid in candidates:
            if sid in used:
                continue
            trial = problem.plan_for(used | {sid})
            if trial is None:
                continue
            trial = _drop_what_you_can(problem, trial)
            if trial.cost < best.cost - EPS:
                best = trial
        if best is plan:
            break
        plan = best

    return _report(problem, market, baseline, plan)


def _seller_groups(problem: _Problem, take: dict[str, int]) -> list[dict]:
    groups: dict[str, dict] = {}
    for lid, n in take.items():
        if not n:
            continue
        l = problem.listing[lid]
        g = groups.setdefault(l.seller_id, {"items": [], "subtotal": 0.0})
        g["items"].append({
            "card": l.card_name, "product": l.product_name, "set": l.set_name,
            "condition": l.condition, "printing": l.printing,
            "price": round(l.price, 2), "quantity": n, "url": l.url,
        })
        g["subtotal"] += l.price * n

    out = []
    for sid, g in groups.items():
        s = problem.sellers[sid]
        ship = s.shipping_for(g["subtotal"])
        to_free = None
        if ship and s.free_shipping_threshold is not None:
            to_free = round(s.free_shipping_threshold - g["subtotal"], 2)
        g["items"].sort(key=lambda i: i["card"].casefold())
        out.append({
            "seller": s.name, "seller_url": s.url,
            "items": g["items"],
            "card_count": sum(i["quantity"] for i in g["items"]),
            "subtotal": round(g["subtotal"], 2),
            "shipping": round(ship, 2),
            "free_shipping_threshold": s.free_shipping_threshold,
            "short_of_free_shipping": to_free,
            "total": round(g["subtotal"] + ship, 2),
        })
    out.sort(key=lambda g: (-g["card_count"], g["seller"]))
    return out


def _summary(groups: list[dict]) -> dict:
    return {
        "sellers": len(groups),
        "cards": round(sum(g["subtotal"] for g in groups), 2),
        "shipping": round(sum(g["shipping"] for g in groups), 2),
        "total": round(sum(g["total"] for g in groups), 2),
    }


def _report(problem: _Problem, market: MarketData, baseline: dict[str, int], plan: _Plan) -> dict:
    best_groups = _seller_groups(problem, plan.take)
    naive = _summary(_seller_groups(problem, baseline))
    best = _summary(best_groups)
    return {
        "optimized": best,
        "cheapest_each": naive,
        "savings": round(naive["total"] - best["total"], 2),
        "groups": best_groups,
        "not_found": market.not_found,
    }
