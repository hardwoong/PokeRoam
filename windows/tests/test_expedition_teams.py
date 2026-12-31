"""Explorer Kits let two more teams go. The same rules are checked in MiniGameSelfTest.swift."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from pokeroam.game_state import EXPLORER_KIT, SHOP_ITEMS, GameStore, OwnedPokemon


class ExpeditionTeamsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"state.json"
        self.store = GameStore(self.path)
        self.store.owned = [OwnedPokemon(id=str(i), species_id=19, is_shiny=False, hatched_at=7e8, growth_ep=0, is_roaming=False) for i in range(8)]
        self.store.inventory.evo_items = {}

    def places(self):
        return [e.destination_id for e in self.store.expeditions]

    def three_teams(self):
        self.store.inventory.evo_items = {EXPLORER_KIT: 2}
        for place, team in (("mt_moon", ["0", "1"]), ("shoal_cave", ["2", "3"]), ("power_plant", ["4"])):
            self.assertTrue(self.store.start_expedition(place, team))

    def test_buying(self):
        s = self.store
        kit = next(i for i in SHOP_ITEMS if i.item_id == "explorerKit")
        s.coins = 2999
        self.assertEqual((s.expedition_slots, s.price_of(kit), s.buy_item("explorerKit"), s.coins), (1, 3000, False, 2999))
        self.assertTrue(s.start_expedition("mt_moon", ["0", "1"]))
        self.assertFalse(s.start_expedition("shoal_cave", ["2"]))
        s.coins = 11_500
        self.assertTrue(s.buy_item("explorerKit"))
        self.assertEqual((s.expedition_slots, s.price_of(kit), s.coins), (2, 8000, 8500))
        self.assertFalse(s.start_expedition("mt_moon", ["2"]))  # one team at each place
        self.assertFalse(s.start_expedition("shoal_cave", ["0"]))  # nobody goes twice
        self.assertTrue(s.start_expedition("shoal_cave", ["2", "3"]))
        self.assertFalse(s.start_expedition("power_plant", ["4"]))
        self.assertTrue(s.buy_item("explorerKit") and s.start_expedition("power_plant", ["4"]))
        self.assertEqual((s.expedition_slots, s.coins, len(s.expedition_eligible_pokemon)), (3, 500, 3))
        s.coins = 50_000
        self.assertFalse(s.buy_item("explorerKit"))
        self.assertIsNone(s.sell_shop_item("explorerKit"))
        self.assertEqual((s.expedition_slots, s.coins), (3, 50_000))

    def test_saves(self):
        self.three_teams()
        self.store.save_now()
        again = GameStore(self.path)
        self.assertEqual((again.expeditions, again.expedition_slots), (self.store.expeditions, 3))
        self.assertEqual(self.store._serialize_state_dict()["moreExpeditions"], [e.to_dict() for e in self.store.more_expeditions])
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        for more in ("?", [1], 5, None):
            self.path.write_text(json.dumps({**saved, "moreExpeditions": more}), encoding="utf-8")
            again = GameStore(self.path)
            self.assertEqual((len(again.owned), [e.destination_id for e in again.expeditions]), (8, ["mt_moon"]))

    def test_coming_back(self):
        self.three_teams()
        s = self.store
        self.assertIsNone(s.claim_expedition_reward())
        first, second, _ = s.expeditions
        s.expeditions = [first, replace(second, started_at=0, ends_at=1), s.expeditions[2]]
        self.assertIsNone(s.claim_expedition_reward(first.id))
        before = s.coins
        paid = s.claim_expedition_reward(second.id)
        self.assertEqual((paid.destination.id, self.places()), ("shoal_cave", ["mt_moon", "power_plant"]))
        self.assertGreaterEqual(s.coins, before + paid.coins_earned)
        self.assertIsNone(s.claim_expedition_reward(second.id))
        s.cancel_expedition(first.id)
        self.assertEqual((self.places(), s.more_expeditions, s.is_on_expedition("0")), (["power_plant"], [], False))
        s.cancel_expedition("nobody")
        self.assertEqual(self.places(), ["power_plant"])
        self.assertTrue(s.start_expedition("mt_moon", ["0"]))
        s.cancel_expedition()
        self.assertEqual(self.places(), [])


if __name__ == "__main__":
    unittest.main()
