"""Run:  .venv/bin/python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cart_helper.inventory import locate


def deck(id, played, **cards):
    return {"id": id, "name": id.title(), "last_played": played,
            "cards": [{"key": k, "quantity": n} for k, n in cards.items()]}


def own(**cards):
    return [{"key": k, "quantity": n} for k, n in cards.items()]


class InventoryTest(unittest.TestCase):
    def assertBalanced(self, result):
        for view in result["decks"].values():
            for row in view.values():
                total = row["here"] + row["loose"] + sum(t["count"] for t in row["take"]) + row["missing"]
                self.assertEqual(total, row["need"], row)

    def test_shared_copies_sit_in_last_played_deck(self):
        decks = [deck("mel", "2026-12-10", hwei=2), deck("diana", "2026-12-19", hwei=2)]
        r = locate(own(hwei=2), decks)
        self.assertEqual(r["order"], ["diana", "mel"])
        self.assertEqual(r["cards"]["hwei"], {"owned": 2, "decks": [{"id": "diana", "name": "Diana", "count": 2}], "loose": 0})
        self.assertEqual(r["decks"]["mel"]["hwei"], {"need": 2, "here": 0, "loose": 0,
                                                    "take": [{"id": "diana", "name": "Diana", "count": 2}], "missing": 0})
        self.assertEqual(r["decks"]["diana"]["hwei"]["here"], 2)
        self.assertBalanced(r)

        decks[0]["last_played"] = "2026-12-20T09:30:00Z"   # now Mel was played last
        r = locate(own(hwei=2), decks)
        self.assertEqual(r["order"], ["mel", "diana"])
        self.assertEqual(r["cards"]["hwei"]["decks"], [{"id": "mel", "name": "Mel", "count": 2}])
        self.assertEqual(r["decks"]["diana"]["hwei"]["take"], [{"id": "mel", "name": "Mel", "count": 2}])

    def test_partial_ownership_across_three_decks(self):
        decks = [deck("a", "2026-12-01", hwei=2), deck("b", "2026-12-05", hwei=3), deck("c", "2026-12-03", hwei=2)]
        r = locate(own(hwei=4), decks)
        self.assertEqual(r["order"], ["b", "c", "a"])
        self.assertEqual(r["cards"]["hwei"]["decks"], [{"id": "b", "name": "B", "count": 3},
                                                      {"id": "c", "name": "C", "count": 1}])
        self.assertEqual(r["cards"]["hwei"]["loose"], 0)
        # C has 1, takes the other from B; A has none and takes from C (least recent) before B.
        self.assertEqual(r["decks"]["c"]["hwei"], {"need": 2, "here": 1, "loose": 0,
                                                  "take": [{"id": "b", "name": "B", "count": 1}], "missing": 0})
        self.assertEqual(r["decks"]["a"]["hwei"]["take"], [{"id": "c", "name": "C", "count": 1},
                                                          {"id": "b", "name": "B", "count": 1}])
        self.assertBalanced(r)

    def test_never_played_decks_come_last_in_given_order(self):
        decks = [deck("x", None, hwei=1), deck("y", "2026-01-01", hwei=1), deck("z", None, hwei=1)]
        decks[2].pop("last_played")
        r = locate(own(hwei=2), decks)
        self.assertEqual(r["order"], ["y", "x", "z"])
        self.assertEqual([h["id"] for h in r["cards"]["hwei"]["decks"]], ["y", "x"])
        self.assertEqual(r["decks"]["z"]["hwei"]["take"], [{"id": "x", "name": "X", "count": 1}])
        self.assertBalanced(r)

    def test_card_not_owned_is_missing(self):
        r = locate([], [deck("d", "2026-12-01", sona=3)])
        self.assertEqual(r["cards"]["sona"], {"owned": 0, "decks": [], "loose": 0})
        self.assertEqual(r["decks"]["d"]["sona"], {"need": 3, "here": 0, "loose": 0, "take": [], "missing": 3})

    def test_leftover_copies_are_loose(self):
        decks = [deck("a", "2026-12-02", hwei=1), deck("b", "2026-12-01", hwei=3)]
        r = locate(own(hwei=3, defy=2), decks)
        self.assertEqual(r["cards"]["hwei"]["loose"], 0)
        self.assertEqual(r["cards"]["defy"], {"owned": 2, "decks": [], "loose": 2})
        r = locate(own(hwei=5), decks)
        self.assertEqual(r["cards"]["hwei"]["loose"], 1)

        # Copies are only short when none are loose, so takes come from other decks, least recent first.
        r = locate(own(hwei=3), [deck("a", "2026-12-02", hwei=2), deck("b", "2026-12-01", hwei=2), deck("c", None, hwei=3)])
        self.assertEqual(r["cards"]["hwei"]["loose"], 0)
        self.assertEqual(r["decks"]["c"]["hwei"], {"need": 3, "here": 0, "loose": 0,
                                                  "take": [{"id": "b", "name": "B", "count": 1},
                                                           {"id": "a", "name": "A", "count": 2}], "missing": 0})
        r = locate(own(hwei=6), [deck("a", "2026-12-02", hwei=2), deck("b", None, hwei=3)])
        self.assertEqual(r["cards"]["hwei"]["loose"], 1)
        self.assertEqual(r["decks"]["b"]["hwei"], {"need": 3, "here": 3, "loose": 0, "take": [], "missing": 0})
        self.assertBalanced(r)

    def test_duplicate_keys_in_one_deck_add_up(self):
        d = {"id": "d", "name": "D", "last_played": None,
             "cards": [{"key": "hwei", "quantity": 1}, {"key": "hwei", "quantity": 2}, {"key": "defy", "quantity": 0},
                       {"key": "rune", "quantity": -1}, {"quantity": 3}, {"key": "sona"}]}
        r = locate(own(hwei=1) + [{"key": "hwei", "quantity": 1}], [d])
        self.assertEqual(r["cards"]["hwei"]["owned"], 2)
        self.assertEqual(r["decks"]["d"], {"hwei": {"need": 3, "here": 2, "loose": 0, "take": [], "missing": 1}})


class EndpointTest(unittest.TestCase):
    def test_locations(self):
        from app import app
        body = {"owned": own(hwei=2), "decks": [deck("mel", "2026-12-10", hwei=2), deck("diana", "2026-12-19", hwei=2)]}
        resp = app.test_client().post("/api/inventory/locations", json=body)
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["order"], ["diana", "mel"])
        self.assertEqual(data["decks"]["mel"]["hwei"]["take"], [{"id": "diana", "name": "Diana", "count": 2}])

    def test_empty_body(self):
        from app import app
        resp = app.test_client().post("/api/inventory/locations", data="nope")
        self.assertEqual(resp.get_json(), {"order": [], "cards": {}, "decks": {}})


if __name__ == "__main__":
    unittest.main()
