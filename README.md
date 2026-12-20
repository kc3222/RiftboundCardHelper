# RiftboundCardHelper

A local web app for Riftbound cards.

- **My cards** (`/cards`): the cards you own, saved in the browser, and which deck each copy is in.
- **Decks** (`/decks`): your saved decks. Cards shared between decks sit in the one you played last, so each deck shows where to take its cards from and what's missing.
- **To buy** (`/to-buy`): cards you still need, from a deck's missing cards or added by hand. Mark them bought to add them to My cards.
- **Deck check** (`/`): paste a deck list or deck code, see what you own and what you're missing.
- **Buy** (`/cart`): get the cheapest set of sellers for a card list. Uses sample prices for now.

All pages share `templates/base.html`, `static/style.css` and `static/app.js`.

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Then open http://127.0.0.1:5050.

## After a new set is released

```bash
.venv/bin/python scripts/update_cards.py
```

This refreshes card names, codes and images from the official card gallery. The app picks it up by itself.

## Tests

```bash
.venv/bin/python -m unittest discover tests
```

Deck code decoding is ported from [RiftboundDeckCodes](https://github.com/Piltover-Archive/RiftboundDeckCodes)
by Piltover Archive (Apache 2.0), which the files in `tests/fixtures` also come from.
