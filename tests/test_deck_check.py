"""Run:  .venv/bin/python -m unittest discover tests"""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cart_helper.catalog import Catalog
from cart_helper.deck_check import check, parse, read_cards
from cart_helper.deck_code import DeckCodeError, decode

FIXTURES = Path(__file__).with_name("fixtures")  # from Piltover-Archive/RiftboundDeckCodes
CATALOG = Catalog.load()

# One real deck, as exported in both formats.
VEX_CODE = ("CMAAAAAAAAAACAQAAAVKMAIAAABQGAAAFU5ESAQFAAVSYAQGAAOWEAYDAAAEGTNMAEBQIABEQAAY2AIDAYAGI23NAIBAAAEXAKQ"
            "AEAYEACLADTYB5AAQEAIDAAWQCBQAMUBACAAAIAAQKADGAAAQIAEWAE")
VEX_TEXT = """Legend:
1 Vex, Gloomist

Champion:
1 Vex, Apathetic

MainDeck:
3 Defy
3 Discipline
3 Steel Paws
3 Astral Heron
3 Life from Stone
3 Siren's Song
2 Zhonya's Hourglass
2 Rebuke
2 Mutated Mouser
2 Star-Crossed
2 The Waters' Wage
2 Bedeviling Stranger
3 Sona, Harmonious
2 Blitzcrank, Impassive
2 Evelynn, Entrancing
2 Evelynn, in Control

Battlefields:
1 Fortified Position
1 Startipped Peak
1 Amateur Recital

Runes:
6 Calm Rune
6 Chaos Rune

Sideboard:
3 Not So Fast
3 An Offer You Can't Refuse
2 Wind Wall
2 Ravenbloom Prefect
"""


def totals(text):
    out = Counter()
    for e in parse(text, CATALOG).entries:
        out[e.name, e.section] += e.quantity
    return out


def names(text):
    out = Counter()
    for e in parse(text, CATALOG).entries:
        out[e.name] += e.quantity
    return dict(out)


class DeckCodes(unittest.TestCase):
    def test_matches_reference_fixtures(self):
        def pairs(cards):
            return sorted((c["cardCode"].replace("s", "*"), c["count"]) for c in cards)

        for file in ("golden.json", "golden-v6.json"):
            for case in json.loads((FIXTURES / file).read_text()):
                with self.subTest(case["name"]):
                    deck, want = decode(case["code"]), case["decoded"]
                    self.assertEqual(sorted(deck.main), pairs(want["mainDeck"]))
                    self.assertEqual(sorted(deck.sideboard), pairs(want["sideboard"]))
                    self.assertEqual(deck.champion, want.get("chosenChampion"))
                    self.assertEqual(deck.extra_legends, want.get("additionalLegends") or [])

    def test_every_truncation_is_rejected(self):
        for n in range(1, len(VEX_CODE) - 2):
            with self.assertRaises(DeckCodeError):
                decode(VEX_CODE[:n])

    def test_bad_code_is_reported(self):
        self.assertEqual(len(parse(VEX_CODE[:60], CATALOG).errors), 1)


class Parsing(unittest.TestCase):
    def test_text_and_code_give_the_same_deck(self):
        self.assertEqual(totals(VEX_TEXT), totals(VEX_CODE))
        self.assertEqual(sum(totals(VEX_TEXT).values()), 1 + 40 + 3 + 12 + 10)
        self.assertEqual(parse(VEX_TEXT, CATALOG).unknown, [])

    def test_line_shapes(self):
        for line in ("3 Defy", "3x Defy", "3 x Defy", "Defy x3", "defy\t3", "3\tDefy", "3,Defy", "3 OGN-045",
                     "3 ogn-045/298", "3 Defy (OGN-045)", "OGN-045 x3", "3 Defy [OGN]",
                     "OGN-045-1 OGN-045-1 OGN-045-1", "1 Defy\n2 DEFY", "\ufeff3 Defy\r\n"):
            with self.subTest(line):
                self.assertEqual(names(line), {"Defy": 3})

    def test_name_shapes(self):
        for line in ("Jinx, Loose Cannon", "Jinx - Loose Cannon", "Jinx Loose Cannon", "Loose Cannon",
                     "Jinx - Loose Cannon (Signature)", "1 Jinx, Loose Cannon (OPP-251)", "OGN-301*"):
            with self.subTest(line):
                self.assertEqual(names(line), {"Jinx, Loose Cannon": 1})
        self.assertEqual(names("1 Kai’Sa, Daughter of the Void"), {"Kai'Sa, Daughter of the Void": 1})

    def test_every_card_name_and_code_round_trips(self):
        for code, card in CATALOG.by_code.items():
            self.assertEqual(names(f"2 {card.name}"), {CATALOG.find_name(card.name).name: 2})
            self.assertEqual(names(f"2 {code}"), {card.name: 2})

    def test_headers_without_colon(self):
        self.assertEqual(totals("Main Deck (3)\n3 Defy\nSideboard\n1 Defy"),
                         {("Defy", "Main deck"): 3, ("Defy", "Sideboard"): 1})


class Check(unittest.TestCase):
    def rows(self, *args, **kw):
        return {c["name"]: (c["need"], c["have"], c["missing"]) for c in check(*args, CATALOG, **kw)["cards"]}

    def test_missing_amounts(self):
        self.assertEqual(self.rows("1 Defy\n5 Discipline", "3 Defy\n3 Discipline\n2 Rebuke"),
                         {"Defy": (3, 1, 2), "Discipline": (3, 5, 0), "Rebuke": (2, 0, 2)})

    def test_printings_are_pooled(self):
        self.assertEqual(self.rows("1 OGN-202a\n1 OGN-202", "3 Jinx, Rebel"), {"Jinx, Rebel": (3, 2, 1)})

    def test_variant_notes_name_the_same_card(self):
        have = ("1 Ahri, Alluring - Alternate Art\n1 Ahri, Alluring Alt Art\n1 Ahri, Alluring Signature Foil\n"
                "1 Ahri, Alluring (Showcase)\n1 Ahri, Alluring: Overnumbered")
        self.assertEqual(self.rows(have, "3 OGN-066\n3 OGN-066a"), {"Ahri, Alluring": (6, 5, 1)})
        self.assertEqual(read_cards(have, CATALOG)["cards"][0]["type"], "Unit")

    def test_main_and_sideboard_share_copies(self):
        deck = "MainDeck:\n2 Defy\nSideboard:\n1 Defy"
        self.assertEqual(self.rows("2 Defy", deck), {"Defy": (3, 2, 1)})
        self.assertEqual(self.rows("2 Defy", deck, skip={"Sideboard"}), {"Defy": (2, 2, 0)})

    def test_unknown_cards_still_compare_and_are_flagged(self):
        result = check("1 Made Up Card", "3 made up card\n1 Dfy", CATALOG)
        self.assertEqual(result["missing"], 3)
        self.assertEqual([u["text"] for u in result["unknown"]], ["made up card", "Dfy"])
        self.assertIn("Defy", result["unknown"][1]["suggestions"])

    def test_read_cards_adds_up_copies(self):
        result = read_cards("1 OGN-202a\n2 Jinx, Rebel\nSideboard:\n1 Jinx, Rebel\n1 Dfy\nhttps://x.test/deck", CATALOG)
        self.assertEqual([(c["name"], c["type"], c["quantity"]) for c in result["cards"]],
                         [("Jinx, Rebel", "Unit", 4), ("Dfy", "Unknown", 1)])
        self.assertIn("Defy", result["cards"][1]["suggestions"])
        self.assertEqual([e["line"] for e in result["errors"]], ["https://x.test/deck"])

    def test_every_card_has_an_image(self):
        self.assertTrue(all(c.image.startswith("https://") for c in CATALOG.by_name.values()))

    def test_deck_against_itself(self):
        self.assertEqual(check(VEX_CODE, VEX_TEXT, CATALOG)["missing"], 0)


if __name__ == "__main__":
    unittest.main()
