"""Two Pokémon become one and two again, and neither can get lost. The same rules are checked in MiniGameSelfTest.swift."""
import json
import random
import tempfile
import unittest
from pathlib import Path

from pokeroam.catalog import ALL_EVO_ITEMS, EVO_ITEM_BY_ID, FUSION_ITEMS, PokemonCatalog
from pokeroam.fusion import fusion_recipes
from pokeroam.game_state import GameStore, OwnedPokemon
from pokeroam.living_desktop import EXPEDITION_DESTINATIONS
from pokeroam.trades import DONE, WAITING, PokemonTrade, looks

EXPEDITION = EXPEDITION_DESTINATIONS[0].id


def pet(species_id, ep=0.0, roaming=False):
    return OwnedPokemon(id=str(random.getrandbits(64)), species_id=species_id, is_shiny=False, hatched_at=7e8, growth_ep=ep, is_roaming=roaming)


class FusionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"state.json"
        self.store = GameStore(self.path)
        self.store.on_ceremony = None

    def reread(self, pet_id=None, **changes):
        """What the app reads after a restart, with changes to one Pokémon. None removes a value."""
        self.store.save_now()
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        for d in saved["owned"]:
            if d["id"] == pet_id:
                for key, value in changes.items():
                    d.pop(key, None)
                    if value is not None:
                        d[key] = value
        other = self.path.with_name("other.json")
        other.write_text(json.dumps(saved), encoding="utf-8")
        return GameStore(other)

    def test_catalog(self):
        cat = PokemonCatalog.shared()
        forms = [f for s in cat.all_species for f in s.special_forms if f.kind == "fusion"]
        self.assertEqual(len(forms), 7)
        self.assertEqual({f.item_id for f in forms}, {i.item_id for i in FUSION_ITEMS})
        self.assertEqual([{f.partner_id for f in cat.species(s).fusions} for s in (646, 800, 898)], [{643, 644}, {791, 792}, {896, 897}])
        self.assertEqual(len(ALL_EVO_ITEMS), 26)
        for item in FUSION_ITEMS:
            self.assertNotIn(item.item_id, EVO_ITEM_BY_ID)
            self.assertTrue(fusion_recipes(item.item_id))

    def test_buying(self):
        s = self.store
        s.owned, s.coins = [pet(646), pet(644)], 1999
        s.inventory.evo_items = {}
        self.assertEqual([i.item_id for i, _ in s.recommended_fusion_items()], ["dna-splicers"])
        self.assertTrue(s.buy_evo_item("dna-splicers"))
        self.assertFalse(s.buy_evo_item("dna-splicers"))
        self.assertFalse(s.buy_evo_item("reins-of-unity"))
        self.assertIsNone(s.sell_evo_item("dna-splicers"))
        self.assertEqual((s.coins, s.inventory.count("dna-splicers"), s.recommended_fusion_items()), (999, 1, []))
        self.assertEqual(self.reread().inventory.count("dna-splicers"), 1)

    def test_fuse_and_separate(self):
        s = self.store
        kyurem, weak, strong, out = pet(646, 5000, True), pet(644), pet(644, 90000), pet(644, 200000, True)
        s.owned = [kyurem, weak, strong, out]
        s.inventory.evo_items = {}
        self.assertFalse(s.fuse(kyurem.id, "fusion_0001"))
        s.inventory.evo_items = {"dna-splicers": 1}
        self.assertEqual([p.id for _, p in s.fusions(kyurem)], [strong.id])
        self.assertFalse(s.fuse(kyurem.id, "fusion_0002"))
        self.assertTrue(s.fuse(kyurem.id, "fusion_0001"))
        self.assertFalse(s.fuse(kyurem.id, "fusion_0001"))
        self.assertEqual((kyurem.display_name_ko, len(s.owned), s.inventory.count("dna-splicers")), ("블랙큐레무", 4, 1))

        s.toggle_roaming(strong.id)
        s.set_lead_pokemon(strong.id)
        self.assertFalse(strong.is_roaming)
        self.assertIs(s.owned[0], kyurem)
        self.assertFalse(s.start_expedition(EXPEDITION, [strong.id]))
        self.assertNotIn(strong, s.expedition_eligible_pokemon)
        self.assertIsNone(s.send_to_professor(strong.id))
        self.assertIsNone(s.send_to_professor(kyurem.id))
        self.assertEqual({p.id for p in s.tradable_pokemon}, {weak.id, out.id})
        self.assertFalse(s.unlock_special_form(weak.id, PokemonCatalog.shared().species(646).fusions[0]))

        self.assertEqual([p.to_dict() for p in self.reread().owned], [p.to_dict() for p in s.owned])
        # An older version does not know the partner and drops it when it saves
        for changes in ({"fusedPartnerId": None}, {"fusedPartnerId": "missing"}, {"fusedPartnerId": kyurem.id}, {"fusedPartnerId": ["x"]},
                        {"activeFormId": "fusion_0002"}, {"activeFormId": None}):
            read = self.reread(kyurem.id, **changes)
            self.assertEqual(len(read.owned), 4, changes)
            self.assertTrue(all(p.fused_partner_id is None and p.active_special_form is None for p in read.owned), changes)
        read = self.reread(weak.id, speciesId=646, activeFormId="fusion_0001", fusedPartnerId=strong.id)
        self.assertEqual(sum(p.fused_partner_id is not None for p in read.owned), 1)
        read = self.reread(strong.id, isRoaming=True)
        self.assertFalse(next(p for p in read.owned if p.id == strong.id).is_roaming)

        s.separate(kyurem.id)
        self.assertEqual((kyurem.display_name_ko, strong.growth_ep, len(s.tradable_pokemon)), ("큐레무", 90000, 4))
        self.assertIsNotNone(s.send_to_professor(strong.id))

    def test_partner_on_the_desktop(self):
        s = self.store
        kyurem, out = pet(646), pet(643, 0, True)
        s.owned, s.inventory.evo_items = [pet(133, 0, True), kyurem, out], {"dna-splicers": 1}
        self.assertTrue(s.fuse(kyurem.id, "fusion_0002"))
        self.assertEqual((kyurem.is_roaming, out.is_roaming), (True, False))

    def test_away_or_promised(self):
        s = self.store
        kyurem, zekrom = pet(646), pet(644)
        s.owned, s.inventory.evo_items = [pet(133, 0, True), kyurem, zekrom], {"dna-splicers": 1}
        self.assertTrue(s.start_expedition(EXPEDITION, [zekrom.id]))
        self.assertEqual(s.fusions(kyurem), [])
        s.active_expedition = None
        trade = PokemonTrade("t", "ABC123", "", "DEF456", "x" * 16, zekrom, looks(pet(25)), WAITING)
        s.trades = [trade]
        self.assertEqual(s.fusions(kyurem), [])
        trade.step = DONE
        self.assertTrue(s.fuse(kyurem.id, "fusion_0001"))
        self.assertTrue(s.start_expedition(EXPEDITION, [kyurem.id]))
        s.separate(kyurem.id)
        self.assertEqual(kyurem.fused_partner_id, zekrom.id)
        s.active_expedition = None
        trade.step = WAITING
        self.assertIsNone(next(p for p in self.reread().owned if p.id == kyurem.id).fused_partner_id)

    def test_necrozma_and_calyrex(self):
        s = self.store
        necrozma, solgaleo, lunala = pet(800), pet(791), pet(792)
        s.owned, s.inventory.evo_items = [necrozma, solgaleo, lunala], {"n-solarizer": 1, "n-lunarizer": 1}
        self.assertEqual(len(s.fusions(necrozma)), 2)
        self.assertTrue(s.fuse(necrozma.id, "fusion_0002"))
        self.assertIsNone(s.ultra_change(necrozma))
        self.assertEqual([i.item_id for i, _ in s.recommended_fusion_items()], ["ultranecrozium-z"])
        s.inventory.evo_items["ultranecrozium-z"] = 1
        s.change_ultra(necrozma.id)
        self.assertEqual(necrozma.display_name_ko, "울트라네크로즈마")
        self.assertEqual([p.to_dict() for p in self.reread().owned], [p.to_dict() for p in s.owned])
        s.change_ultra(necrozma.id)
        self.assertEqual(necrozma.active_form_id, "fusion_0002")
        s.change_ultra(necrozma.id)
        s.separate(necrozma.id)
        s.change_ultra(necrozma.id)
        self.assertEqual((necrozma.active_form_id, len(s.tradable_pokemon)), (None, 3))
        calyrex = pet(898)
        s.owned, s.inventory.evo_items = [calyrex, pet(896), pet(897)], {"reins-of-unity": 1}
        self.assertEqual({p.species_id for _, p in s.fusions(calyrex)}, {896, 897})

    def test_a_traded_pokemon_comes_without_a_fusion(self):
        sent = pet(646)
        sent.unlocked_form_ids, sent.active_form_id, sent.fused_partner_id = ["fusion_0001"], "fusion_0001", "x"
        got = self.store._arrived(sent.to_dict(), looks(sent), False)
        self.assertEqual((got.unlocked_form_ids, got.active_form_id, got.fused_partner_id), ([], None, None))


if __name__ == "__main__":
    unittest.main()
