"""Local web app with four pages:

/cards   the cards you own, and which deck each copy is in
/decks   saved decks; cards are shared and sit in the deck played last
/to-buy  cards your decks still need
/        paste a deck, see which of its cards you own and which are missing

Run:  .venv/bin/python app.py   then open http://127.0.0.1:5050
"""
from __future__ import annotations

import os

from flask import Flask, jsonify, redirect, render_template, request, url_for

from cart_helper.catalog import CARD_DATA, Catalog
from cart_helper.deck_check import check, read_cards
from cart_helper.inventory import locate

app = Flask(__name__)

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
def old_cart_page():
    return redirect(url_for("to_buy_page"))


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
