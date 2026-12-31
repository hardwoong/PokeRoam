"""Deoxys and its four meteorites, and the looks with a single item. The same rules are checked in MiniGameSelfTest.swift."""
import random
import tempfile
import unittest
from pathlib import Path

from pokeroam.catalog import ALL_EVO_ITEMS, EVO_ITEM_BY_ID, EVOLUTION_CATEGORIES, FORM_ITEMS, KEY_ITEMS, METEORITES, OTHER_CATEGORIES, PokemonCatalog, look_name
from pokeroam.game_state import GameStore, OwnedPokemon
from pokeroam.l10n import set_language
from pokeroam.living_desktop import EXPEDITION_DESTINATIONS
from pokeroam.trades import WAITING, PokemonTrade, fits, looks

NORMAL, ATTACK, DEFENSE, SPEED = (item.item_id for item in METEORITES)


def pet(species_id, roaming=False):
    return OwnedPokemon(id=str(random.getrandbits(64)), species_id=species_id, is_shiny=False, hatched_at=7e8, growth_ep=5000, is_roaming=roaming)


class FormChangeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"state.json"
        self.store = GameStore(self.path)
        self.deoxys, self.other = pet(386, True), pet(133)
        self.store.owned, self.store.inventory.evo_items = [self.deoxys, self.other], {}

    def offered(self):
        return [item.item_id for item, _ in self.store.form_changes(self.deoxys)]

    def recommended(self):
        return [item.item_id for item, _ in self.store.recommended_key_items()]

    def test_catalog(self):
        changing = [s for s in PokemonCatalog.shared().all_species if any(f.kind == "change" for f in s.special_forms)]
        self.assertEqual({s.id: [f.item_id for f in s.special_forms] for s in changing},
                         {386: [ATTACK, DEFENSE, SPEED], 483: ["adamant-crystal"], 484: ["lustrous-globe"], 487: ["griseous-core"], 720: ["prison-bottle"],
                          **{genie: ["reveal-glass"] for genie in (641, 642, 645, 905)},
                          888: ["rusted-sword"], 889: ["rusted-shield"]})
        self.assertEqual({s.id for s in changing for f in s.special_forms if not (f.has_custom_sprite and f.shiny_path)}, {641, 642})
        self.assertTrue(all(f.has_custom_sprite or f.front_sprite_id for s in changing for f in s.special_forms))
        self.assertTrue(all(i.item_id not in EVO_ITEM_BY_ID and i.category in OTHER_CATEGORIES for i in KEY_ITEMS))
        self.assertTrue(all(i.category in EVOLUTION_CATEGORIES for i in ALL_EVO_ITEMS))

    def test_there_and_back(self):
        s, deoxys = self.store, self.deoxys
        s.coins = 1100
        self.assertFalse(s.change_form(deoxys.id, ATTACK))
        self.assertEqual(self.recommended(), [ATTACK, DEFENSE, SPEED])
        self.assertTrue(s.buy_evo_item(ATTACK))
        self.assertFalse(s.buy_evo_item(ATTACK))
        self.assertIsNone(s.sell_evo_item(ATTACK))
        self.assertTrue(s.change_form(deoxys.id, ATTACK))
        self.assertEqual((deoxys.display_name_ko, s.coins, s.inventory.count(ATTACK), deoxys.is_roaming), ("테오키스 어택폼", 600, 1, True))
        self.assertEqual((self.offered(), self.recommended()), ([], [NORMAL, DEFENSE, SPEED]))
        self.assertFalse(s.unlock_special_form(deoxys.id, PokemonCatalog.shared().species(386).special_forms[1]))
        self.assertEqual([p.to_dict() for p in GameStore(self.path).owned], [p.to_dict() for p in s.owned])

        self.assertTrue(s.buy_evo_item(NORMAL))
        self.assertEqual(self.offered(), [NORMAL])
        self.assertTrue(s.change_form(deoxys.id, NORMAL))
        self.assertEqual((deoxys.active_form_id, deoxys.unlocked_form_ids, deoxys.display_name_ko), (None, [], "테오키스"))
        s.inventory.evo_items = {item.item_id: 1 for item in METEORITES}
        for item, form in s.form_changes(deoxys):
            self.assertTrue(s.change_form(deoxys.id, item.item_id))
            self.assertIs(deoxys.active_special_form, form)
            self.assertEqual(len(self.offered()), 3)
        self.assertEqual((self.recommended(), s.form_changes(self.other)), ([], []))

    def test_one_item_for_both_ways(self):
        set_language("ko")
        self.addCleanup(set_language, "system")
        self.assertEqual(len(FORM_ITEMS), 7)
        for species_id, item, there, back in ((720, "prison-bottle", "굴레를 벗어난 후파", "굴레에 빠진 후파"), (487, "griseous-core", "오리진폼", "어나더폼"),
                                              (483, "adamant-crystal", "오리진폼", "디아루가"), (484, "lustrous-globe", "오리진폼", "펄기아"),
                                              *((genie, "reveal-glass", "영물폼", "화신폼") for genie in (641, 642, 645, 905)),
                                              (888, "rusted-sword", "검왕", "역전의 용사"), (889, "rusted-shield", "방패왕", "역전의 용사")):
            with self.subTest(item, species=species_id):
                s, one, species = self.store, pet(species_id, True), PokemonCatalog.shared().species(species_id)
                s.owned, s.inventory.evo_items, s.coins, before = [one, self.other], {}, 1000, one.to_dict()

                def buttons():
                    return [look_name(i, form, species) for i, form in s.form_changes(one)]

                self.assertEqual((buttons(), s.change_form(one.id, item), self.recommended()), ([], False, [item]))
                self.assertTrue(s.buy_evo_item(item))
                self.assertFalse(s.buy_evo_item(item))
                self.assertIsNone(s.sell_evo_item(item))
                self.assertEqual((buttons(), self.recommended(), s.coins), ([there], [], 0))
                self.assertTrue(s.change_form(one.id, item))
                self.assertEqual(one.display_name_ko, species.special_forms[0].name_ko)
                self.assertTrue(fits(one, looks(one)))
                self.assertEqual((buttons(), self.recommended(), s.inventory.count(item)), ([back], [], 1))
                if species_id == 888:
                    self.assertIn("자시안이 검왕으로 변했어요", s.recent_events[0].message)
                self.assertTrue(s.change_form(one.id, item))
                self.assertEqual(one.to_dict(), before)
                self.assertFalse(s.change_form(one.id, NORMAL) or s.change_form(self.other.id, item))

    def test_away_or_promised(self):
        s, deoxys = self.store, self.deoxys
        s.inventory.evo_items = {ATTACK: 1}
        deoxys.is_roaming = False
        self.assertTrue(s.start_expedition(EXPEDITION_DESTINATIONS[0].id, [deoxys.id]))
        self.assertFalse(s.change_form(deoxys.id, ATTACK))
        s.active_expedition = None
        s.trades = [PokemonTrade("t", "ABC123", "", "DEF456", "x" * 16, deoxys, looks(pet(25)), WAITING)]
        self.assertFalse(s.change_form(deoxys.id, ATTACK))

    def test_traded_with_its_look(self):
        """The friend who asked for this look gets it, and the server lets it pass."""
        self.store.inventory.evo_items = {ATTACK: 1, NORMAL: 1}
        self.store.change_form(self.deoxys.id, ATTACK)
        want = looks(self.deoxys)
        self.assertTrue(fits(self.deoxys, want))
        self.assertIn(want.active_form_id, self.deoxys.to_dict()["unlockedFormIds"])
        got = self.store._arrived(self.deoxys.to_dict(), want, False)
        self.assertEqual((got.active_form_id, got.display_name_ko), ("change_0001", "테오키스 어택폼"))
        self.store.change_form(self.deoxys.id, NORMAL)
        self.assertFalse(fits(self.deoxys, want))


if __name__ == "__main__":
    unittest.main()
