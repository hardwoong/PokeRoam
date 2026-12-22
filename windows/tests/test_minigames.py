import random
import tempfile
import unittest
from pathlib import Path

from pokeroam.catalog import PokedexText, PokemonCatalog
from pokeroam.game_state import GameStore
from pokeroam.minigames import (Berry, Drop, Race, Ticket, enabled, earned, visitor_pool,
                                EVENTS, FISH, VISITORS)


class GameRules(unittest.TestCase):
    def setUp(self):
        random.seed(432)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = GameStore(Path(tmp.name)/"state.json")

    def test_detail_page_data(self):
        cat = PokemonCatalog.shared()
        for sp in cat.all_species:
            entry = PokedexText.of(sp.id)
            self.assertTrue(entry and entry.genus and entry.text, sp.name_en)
            self.assertTrue(all(e.condition_label.strip() for e in sp.evolutions), sp.name_en)
        self.assertEqual(cat.line_root(cat.species(3)).id, 1)
        self.assertEqual(cat.line_root(cat.species(196)).id, 133)

    def test_special_forms_have_own_art(self):
        forms = [f for sp in PokemonCatalog.shared().all_species for f in sp.special_forms]
        self.assertGreaterEqual(len(forms), 124)
        self.assertEqual([f.name_ko for f in forms if not (f.has_custom_sprite or f.front_sprite_id)], [])

    def test_odds_and_pool(self):
        self.assertEqual(sum(EVENTS.values()), 100)
        for table in (FISH, VISITORS):
            self.assertEqual(sum(row[0] for row in table.values()), 100)
        for tier in VISITORS:
            pool = visitor_pool(PokemonCatalog.shared(), {1, 25, 150}, tier)
            self.assertTrue(pool)
            self.assertFalse(any(s.id in {1, 25, 150} for s in pool))
            if tier == "shiny":
                self.assertTrue(all(s.shiny_path for s in pool))

    def test_linear_growth(self):
        s = self.store
        s.settings.manual_hatch_and_evo = True
        s.settings.max_roaming_count = 1
        s.owned[0].mastery_reward_claimed = True  # Isolate token coins from the Lv. 100 bonus.
        s.apply_token_snapshot("today", 0, 0)
        for tokens in (100_000_000, 400_000_000, 400_000_000):
            s.apply_token_snapshot("today", tokens, 0)
        self.assertEqual(s.owned[0].growth_ep, 180_000)
        self.assertEqual(len(s.pending_eggs), 1)
        self.assertEqual(s.egg.token_contributed_ep, 60_000)
        self.assertEqual(s.coins, 140)
        s.settings.pace_multiplier = 2.5
        s.apply_token_snapshot("tomorrow", 400_000_000, 0)
        self.assertEqual(len(s.pending_eggs), 5)
        self.assertEqual(s.egg.current_ep, 30_000)
        self.assertEqual(s.coins, 280)

    def test_old_egg_and_batching(self):
        for i, batches in enumerate([[400], [100, 200, 300, 400]]):
            path = self.store.save_path.parent / f"old{i}.json"
            s = GameStore(path)
            s.settings.manual_hatch_and_evo = False
            s.egg.target_ep = 100_000
            s.egg.current_ep = s.egg.time_contributed_ep = 50_000
            s.apply_token_snapshot("today", 0, 0)
            s = GameStore(path)
            for millions in batches:
                s.apply_token_snapshot("today", millions * 1_000_000, 0)
            self.assertEqual(len(s.owned), 3)
            self.assertEqual(s.egg.target_ep, 120_000)
            self.assertEqual(s.egg.current_ep, 10_000)
            self.assertEqual(s.egg.token_contributed_ep, 10_000)
            self.assertEqual(s.egg.time_contributed_ep, 0)

    def test_expedition_types(self):
        from pokeroam.living_desktop import EXPEDITION_BY_ID, EXPEDITION_DESTINATIONS, ActiveExpedition
        species = PokemonCatalog.shared().all_species
        self.assertEqual(len(EXPEDITION_DESTINATIONS), 8)
        self.assertTrue(all(any(d.matches(s) for d in EXPEDITION_DESTINATIONS) for s in species))
        self.assertEqual(EXPEDITION_BY_ID["shoal_cave"].types, ("water", "ice"))

        from pokeroam.game_state import OwnedPokemon
        import uuid
        def rattata():
            return OwnedPokemon.from_dict({"id": str(uuid.uuid4()), "speciesId": 19, "hatchedAt": 0, "growthEP": 0, "isRoaming": False})
        def run(dest):
            coins = []
            for _ in range(40):
                team = [rattata() for _ in range(3)]
                self.store.owned = team
                self.store.active_expedition = ActiveExpedition("t", dest, [p.id for p in team], 0, 1)
                result = self.store.claim_expedition_reward()
                coins.append(result.coins_earned)
            return coins, result.type_matches
        plain, none = run("viridian_forest")
        suited, three = run("poni_plains")
        self.assertEqual((none, three), (0, 3))
        self.assertTrue(all(25 <= c <= 45 for c in plain))
        self.assertTrue(all(31 <= c <= 55 for c in suited) and max(suited) > 45)
        from pokeroam.living_desktop import expedition_coin_multiplier
        self.assertAlmostEqual(expedition_coin_multiplier(["legendary"] * 3, 100, 3), 2.1)
        self.assertAlmostEqual(expedition_coin_multiplier(["common"], 0, 0), 1.0)

    def test_tolerant_save_loading(self):
        import json
        path = self.store.save_path
        state = json.loads(path.read_text(encoding="utf-8"))
        state["settings"]["miniGames"] = {"frequency": {}, "difficulty":"unknown", "disabledEvents": 42}
        state["miniGameStats"] = {"records": [], "activeCoinsToday": "invalid"}
        state["coins"] = 271
        path.write_text(json.dumps(state), encoding="utf-8")
        restored = GameStore(path)
        self.assertEqual(restored.coins, 271)
        self.assertEqual(restored.settings.mini_games["frequency"], "normal")
        self.assertEqual(Ticket(restored, "berry").settle(1), 1)

    def test_daily_limits(self):
        self.assertEqual([earned(v) for v in (0,60,61,62,120,129,130,720)], [0,60,60,61,90,90,91,150])
        store = self.store
        for _ in range(13):
            Ticket(store, "race").settle(10)
        self.assertEqual(store.coins, 91)
        self.assertEqual(sum(Ticket(store, "berry").settle(1) for _ in range(10)), 1)
        store.mini_game_stats["activeDayKey"] = "2000-01-01"
        self.assertEqual(Ticket(store, "race").settle(10), 10)

    def test_save_and_double_click(self):
        store = self.store
        store.settings.mini_games = {"disabledEvents":["ditto"], "frequency":"high"}
        ticket = Ticket(store, "visitor.rare")
        self.assertEqual(ticket.settle(8, seconds=.4), 8)
        self.assertIsNone(ticket.settle(8))
        missed = Ticket(store, "race")
        missed.settle()
        self.assertIsNone(missed.settle(10))
        catch = Ticket(store, "fishing.bite")
        catch.settle(0, item="rare-candy")
        catch.settle(0, item="rare-candy")
        Ticket(store, "fishing.bite").settle(0, item="fire-stone")
        restored = GameStore(store.save_path)
        self.assertEqual(restored.inventory.rare_candies, 1)
        self.assertEqual(restored.inventory.count("fire-stone"), 1)
        self.assertEqual(restored.coins, 8)
        self.assertEqual(restored.total_coins_earned, 8)
        self.assertEqual(restored.mini_game_stats, store.mini_game_stats)
        self.assertFalse(enabled(restored.settings.mini_games, "ditto"))
        self.assertFalse(enabled({"eventsEnabled":False}, "visitor"))
        self.assertTrue(enabled(restored.settings.mini_games, "balloon"))

    def test_berry(self):
        b = Berry()
        b.spawn = 100
        for kind in ("normal", "gold", "bad"):
            b.drops.append(Drop(b.x, 321, 240, kind))
            b.step(1/30)
        self.assertEqual((b.points,b.combo,b.best), (60,0,2))
        self.assertEqual(b.result()[0], 0)
        b.goal = 500
        b.step(1/30)
        self.assertEqual(b.result()[0], 1)

    def test_race(self):
        for difficulty in ("easy","normal","hard"):
            for active in (False,True):
                r = Race(difficulty, 0)
                for _ in range(961):
                    if active:
                        me = r.runners[0]
                        if me.hurdle < len(r.hurdles) and r.hurdles[me.hurdle]-me.distance < 45:
                            r.jump()
                    r.step(1/30)
                    if r.runners[0].distance >= r.distance:
                        break
                self.assertEqual(len(r.runners), 2)
                self.assertTrue(9 <= r.time <= 14)
                self.assertEqual(r.result()[0] > 0, active)
                if active:
                    self.assertEqual(r.runners[0].streak, 5)
                    self.assertEqual(r.result(), (10, 4))


if __name__ == "__main__":
    unittest.main()
