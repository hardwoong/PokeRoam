"""Trades of two Windows apps through the real server code (scripts/sync_test_server.mjs) with a bad connection."""
import json
import random
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from pokeroam import friend_sync
from pokeroam.catalog import PokemonCatalog
from pokeroam.friend_sync import FriendEntry, FriendProfile
from pokeroam.game_state import GameStore, OwnedPokemon
from pokeroam.trades import EVOLVES_WHEN_TRADED, WAITING, _read_pet, looks, sent_dict

ROOT = Path(__file__).resolve().parents[2]
# The same text is checked in MiniGameSelfTest.swift
PET = ('{"id":"8B2A4A0E-5B0B-4E0C-9F43-0A6F4E0B7C11","speciesId":6,"isShiny":true,"hatchedAt":781692800.5,"growthEP":150000.5,'
       '"isRoaming":false,"unlockedFormIds":["mega_0001"],"activeFormId":"mega_0001","isHoldingEverstone":true,"gender":"male",'
       '"nature":"jolly","friendship":80,"stepsWalked":1234,"masteryRewardClaimed":true,"level":LEVEL}')


def someone(species_id, level=30, everstone=False, **more):
    ep = PokemonCatalog.shared().ep_threshold(species_id, level) + 1
    return OwnedPokemon(id=str(random.getrandbits(64)), species_id=species_id, is_shiny=False, hatched_at=7e8, growth_ep=ep,
                        is_roaming=False, gender="male", nature="jolly", is_holding_everstone=everstone, friendship=80.0, **more)


class SharedFormatTest(unittest.TestCase):
    def test_a_pokemon_looks_the_same_to_the_mac_app(self):
        pet = OwnedPokemon.from_dict(json.loads(PET.replace("LEVEL", "1")))
        self.assertEqual(sent_dict(pet), json.loads(PET.replace("LEVEL", str(pet.level))))

    def test_both_ways_to_evolve(self):
        for species_id in EVOLVES_WHEN_TRADED:
            evolutions = PokemonCatalog.shared().species(species_id).evolutions
            self.assertTrue(any(e.item_id == "linking-cord" for e in evolutions), species_id)

    def test_what_cannot_be_read(self):
        for bad in (None, [], {}, {"id": "a"}, {"id": "a", "speciesId": "x"}, {"id": "a", "speciesId": 1, "growthEP": []}):
            self.assertIsNone(_read_pet(bad))


class TradeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node or subprocess.run([node, "-e", "require('node:sqlite')"], capture_output=True).returncode:
            raise unittest.SkipTest("needs Node.js with node:sqlite")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.url = f"http://127.0.0.1:{port}"
        cls.server = subprocess.Popen([node, str(ROOT / "scripts/sync_test_server.mjs"), str(port)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        cls.server.stdout.readline()

    @classmethod
    def tearDownClass(cls):
        cls.server.kill()
        cls.server.wait()
        cls.server.stdout.close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.later = Path(tmp.name), []
        for p in (patch.object(friend_sync, "WORKER_BASE_URL", self.url), patch.object(friend_sync.FriendSyncService, "load_token", lambda _s: "")):
            p.start()
            self.addCleanup(p.stop)
        self.ask("/__mode")
        self.a, self.b = self.open("a"), self.open("b")
        for store, name in ((self.a, "레드"), (self.b, "그린")):
            store.friend_share.nickname = name
            store.start_sharing()
        self.settle()
        for store, other in ((self.a, self.b), (self.b, self.a)):
            store.friends = [FriendEntry(id="f", source_url="", gist_id=None, friend_code=other.friend_share.friend_code,
                                         cached_profile=FriendProfile(other.friend_share.nickname, "windows", 0, 0, 0, 1))]
            store.save_now()

    def ask(self, path):
        with urllib.request.urlopen(self.url + path) as r:
            return r.read()

    def open(self, name):
        store = GameStore(self.dir / f"{name}.json")
        store.main_thread_invoke = self.later.append
        return store

    def settle(self):
        end = time.monotonic() + 8
        while self.later or any(s.is_trading or s.is_publishing_profile for s in (self.a, self.b) if s):
            while self.later:
                self.later.pop(0)()
            self.assertLess(time.monotonic(), end, "timed out")
            time.sleep(.001)

    a = b = None

    def sync(self, *stores):
        for store in stores or (self.a, self.b):
            store.sync_trades()
            self.settle()

    def rows(self):
        return {r["id"]: r for r in json.loads(self.ask("/__trades"))}

    def test_a_trade(self):
        a, b, ceremonies = self.a, self.b, []
        mine, other = someone(6, 40, True, unlocked_form_ids=["mega_0001"], active_form_id="mega_0001", steps_walked=77), someone(25)
        mine.is_roaming = True
        a.owned, b.owned = [other, mine], [someone(93, 50), someone(93, 35)]
        a.on_ceremony = ceremonies.append
        a.inventory.rare_candies = a.inventory.everstones = 1
        a.offer_trade(mine.id, looks(someone(93, 28)), "f")
        self.assertTrue(a.is_in_trade(mine.id))
        self.settle()
        self.assertEqual(a.trades[0].step, WAITING)
        self.assertEqual(self.open("a").trades, a.trades)  # it is in the save
        self.assertIsNone(a.send_to_professor(mine.id))
        for refused in (a.use_rare_candy(mine.id), a.toggle_everstone(mine.id), a.trigger_manual_evolution(mine.id),
                        a.start_expedition("viridian_forest", [mine.id])):
            self.assertFalse(refused)
        self.assertEqual((a.inventory.rare_candies, a.inventory.everstones), (1, 1))
        a.offer_trade(mine.id, looks(someone(93, 28)), "f")
        self.assertEqual(len(a.trades), 1)

        self.sync(b)
        self.assertTrue(b.has_new_trade_offer)
        b.mark_trade_offers_seen()
        self.sync(b)
        self.assertFalse(b.has_new_trade_offer)
        given = b.pet_for(b.trade_offers[0])
        self.assertEqual(given.level, 35)  # of two that fit, the one with the lower level goes
        b.accept_trade(b.trade_offers[0])
        self.assertTrue(b.is_in_trade(given.id))
        self.settle()
        got = b.owned[1]
        self.assertEqual((got.species_id, got.level, got.unlocked_form_ids, got.active_form_id, got.is_holding_everstone, got.steps_walked,
                          got.nature, got.friendship, got.is_roaming), (6, 40, ["mega_0001"], "mega_0001", True, 77, "jolly", 0.0, False))
        self.assertEqual((b.trades, b.trade_offers), ([], []))
        self.sync(a)
        new = a.owned[1]
        self.assertEqual((new.species_id, new.level, new.is_roaming), (94, 35, True))  # Haunter evolves by the trade alone
        self.assertEqual([c["kind"] for c in ceremonies], ["evolution"])
        self.assertTrue({93, 94} <= a.discovered_species_ids)
        self.assertEqual(a.trades, [])
        before = [p.id for p in a.owned + b.owned]
        self.sync()
        self.assertEqual([p.id for p in a.owned + b.owned], before)  # it happens once

        # The Linking Cord still works for those who play alone
        alone = someone(64)
        a.owned.append(alone)
        a.inventory.evo_items["linking-cord"] = 1
        evolution = PokemonCatalog.shared().species(64).eligible_item_evolutions("male")[0]
        self.assertTrue(a.use_evo_item(alone.id, evolution))
        self.assertEqual(alone.species_id, 65)

    def test_no_trade(self):
        a, b = self.a, self.b
        a.owned, b.owned = [someone(129)], [someone(133)]
        want, pet = looks(b.owned[0]), a.owned[0]

        def offer():
            a.offer_trade(pet.id, want, "f")
            self.settle()
            self.sync(b)
            self.assertEqual(len(b.trade_offers), 1)

        offer()
        b.decline_trade(b.trade_offers[0])
        end = time.monotonic() + 5
        while self.rows()[a.trades[0].id]["status"] == "offered" and time.monotonic() < end:
            time.sleep(.01)
        self.settle()
        self.sync()
        self.assertEqual((a.trades, b.trade_offers, a.owned), ([], [], [pet]))
        offer()
        a.cancel_trade(a.trades[0].id)
        self.settle()
        b.accept_trade(b.trade_offers[0])  # still on the screen there
        self.settle()
        self.assertEqual((a.trades, b.trades, a.owned, b.owned[0].species_id), ([], [], [pet], 133))
        offer()
        self.ask("/__age?days=8")
        self.sync()
        self.assertEqual((a.trades, b.trade_offers, a.owned), ([], [], [pet]))
        offer()
        a.stop_sharing()  # nothing stays on offer
        self.settle()
        self.sync(b)
        self.assertEqual((a.trades, b.trade_offers, a.owned), ([], [], [pet]))
        a.start_sharing()
        self.settle()
        b.friends = []  # only friends on my list can ask
        a.offer_trade(pet.id, want, "f")
        self.settle()
        self.sync(b)
        self.assertEqual(b.trade_offers, [])

    def test_bad_connection(self):
        """Requests that never arrive, lost answers and closed apps on both sides. Nothing may vanish or double."""
        rng, ends = random.Random(20261228), {}
        for round_ in range(40):
            mine, theirs = someone(129), someone(133, 30, True)
            self.a.owned, self.b.owned = [mine], [theirs]
            self.a.save_now()
            self.b.save_now()
            self.ask(f"/__mode?trade={rng.choice(['', 'fail', 'lose'])}")
            self.a.offer_trade(mine.id, looks(theirs), "f")
            trade_id = self.a.trades[0].id
            for _ in range(8):
                if rng.random() < .5:
                    self.settle()
                what = rng.randrange(6)
                if what == 0:  # Both apps are closed and opened again
                    self.settle()
                    self.a, self.b = self.open("a"), self.open("b")
                elif what == 1 and rng.random() < .5:
                    self.a.cancel_trade(trade_id)
                elif what in (2, 3) and self.b.trade_offers:
                    self.b.accept_trade(self.b.trade_offers[0])
                self.ask(f"/__mode?trade={rng.choice(['', '', 'fail', 'lose'])}")
                rng.choice((self.a, self.b)).sync_trades()
            self.settle()
            self.ask("/__mode")
            self.sync()
            if self.a.trades and self.a.trades[0].step == WAITING:
                self.a.cancel_trade(trade_id)
            self.settle()
            self.sync()
            row = self.rows().get(trade_id)
            end = row["status"] if row else "none"
            swapped = end == "accepted"
            self.assertEqual([p.species_id for p in self.a.owned + self.b.owned], [133, 129] if swapped else [129, 133], (round_, end))
            self.assertEqual((self.a.trades, self.b.trades), ([], []), round_)
            ends[end] = ends.get(end, 0) + 1
        self.assertGreaterEqual(min(ends.get("accepted", 0), ends.get("cancelled", 0)), 5, ends)


if __name__ == "__main__":
    unittest.main()
