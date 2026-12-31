"""Coins become Egg progress. The same rules are checked in MiniGameSelfTest.swift."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from pokeroam.game_state import GameStore, OwnedPokemon


class RotoHatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"state.json"
        self.store = GameStore(self.path)
        self.pet = OwnedPokemon(id="a", species_id=25, is_shiny=False, hatched_at=7e8, growth_ep=5000, is_roaming=True)
        self.store.owned, self.store.pending_eggs = [self.pet], []
        self.store.settings.manual_hatch_and_evo = True
        self.store.egg.current_ep = 90_000

    def test_only_the_egg_and_three_a_day(self):
        s, before = self.store, copy.deepcopy(self.pet)
        s.coins = 99
        self.assertFalse(s.buy_item("rotoHatch"))
        self.assertEqual((s.coins, s.egg.current_ep, s.roto_hatches_left), (99, 90_000, 3))
        s.coins = 1000
        self.assertTrue(s.buy_item("rotoHatch"))
        self.assertEqual((s.coins, s.egg.current_ep, s.roto_hatches_left), (900, 102_000, 2))
        self.assertEqual(self.pet, before)
        self.assertTrue(s.buy_item("rotoHatch") and s.buy_item("rotoHatch"))
        self.assertEqual((len(s.pending_eggs), s.egg.current_ep), (1, 6_000))
        self.assertFalse(s.buy_item("rotoHatch"))
        self.assertIsNone(s.sell_shop_item("rotoHatch"))
        self.assertEqual((s.coins, s.egg.current_ep, s.roto_hatches_left), (700, 6_000, 0))

    def test_saved_and_next_day(self):
        s = self.store
        s.coins = 1000
        s.buy_item("rotoHatch")
        s.save_now()
        self.assertEqual(GameStore(self.path).roto_hatches_left, 2)
        self.assertEqual(s._serialize_state_dict()["rotoHatchCount"], 1)
        s.roto_hatch_day = "2020-01-01"
        self.assertEqual(s.roto_hatches_left, 3)
        self.assertTrue(s.buy_item("rotoHatch"))
        self.assertEqual(s.roto_hatches_left, 2)

    def test_save_from_before(self):
        self.store.save_now()
        old = json.loads(self.path.read_text(encoding="utf-8"))
        old.pop("rotoHatchDay"), old.pop("rotoHatchCount")
        self.path.write_text(json.dumps(old), encoding="utf-8")
        again = GameStore(self.path)
        self.assertEqual((again.roto_hatches_left, len(again.owned)), (3, 1))


if __name__ == "__main__":
    unittest.main()
