"""Local web app with three pages:

/cards  the cards you own
/       paste a deck, see which of its cards you own and which are missing
/cart   paste a card list, get the cheapest way to buy it including shipping

Run:  .venv/bin/python app.py   then open http://127.0.0.1:5050
"""
from __future__ import annotations

import os

from flask import Flask, jsonify, redirect, render_template, request, url_for

from cart_helper.catalog import CARD_DATA, Catalog
from cart_helper.deck_check import check, read_cards
from cart_helper.inventory import locate
from cart_helper.optimizer import optimize
from cart_helper.parser import parse_card_list
from cart_helper.sources import sample

app = Flask(__name__)

# Where listing data comes from. Only the sample source exists for now.
SOURCE = sample
SOURCE_IS_SAMPLE = True

CATALOG = Catalog.load()


@app.get("/")
def deck_page():
    return render_template("deck.html")


@app.get("/deck-check")
def old_deck_page():
    return redirect(url_for("deck_page"))


@app.get("/cards")
def cards_page():
    return render_template("cards.html")


@app.get("/decks")
def decks_page():
    return render_template("decks.html")


@app.get("/to-buy")
def to_buy_page():
    return render_template("to_buy.html")


@app.get("/cart")
def cart_page():
    return render_template("cart.html", sample=SOURCE_IS_SAMPLE)


@app.post("/api/optimize")
def api_optimize():
    text = (request.get_json(silent=True) or {}).get("list", "")
    cards, unreadable = parse_card_list(text)
    if not cards:
        return jsonify({"error": "No cards found in the list."}), 400

    market = SOURCE.fetch(cards)
    result = optimize(cards, market)
    if "error" in result:
        return jsonify(result), 422
    for group in result["groups"]:
        for item in group["items"]:
            card = CATALOG.find_name(item["card"])
            item["image"] = card.image if card else ""
    result["unreadable_lines"] = unreadable
    result["sample_data"] = SOURCE_IS_SAMPLE
    return jsonify(result)


@app.post("/api/read-cards")
def api_read_cards():
    text = (request.get_json(silent=True) or {}).get("text", "")
    return jsonify(read_cards(text, CATALOG))


@app.post("/api/deck-check")
def api_deck_check():
    data = request.get_json(silent=True) or {}
    result = check(data.get("have", ""), data.get("deck", ""), CATALOG, set(data.get("skip", [])))
    return jsonify(result)


@app.post("/api/inventory/locations")
def api_inventory_locations():
    data = request.get_json(silent=True) or {}
    return jsonify(locate(data.get("owned") or [], data.get("decks") or []))

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5050)), debug=True,
            extra_files=[str(CARD_DATA)])  # restart when the card data is refreshed
