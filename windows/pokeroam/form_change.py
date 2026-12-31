"""Looks that change with a key item, as in the original games.

Deoxys has four meteorites, one for each look: the usual one has its own, too. All others have a single item for there
and back.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Tuple

from .catalog import FORM_ITEMS, METEORITES, EvoShopItemDef, PokemonCatalog, PokemonSpecialForm, change_icon, final_consonant, look_name
from .l10n import L

if TYPE_CHECKING:
    from .game_state import OwnedPokemon


class FormChangeMixin:
    """The part of GameStore that changes looks back and forth."""

    def form_changes(self, pet: "OwnedPokemon") -> List[Tuple[EvoShopItemDef, Optional[PokemonSpecialForm]]]:
        """The items that would change it right now, with the look they give. That is None for the usual one."""
        if not self._can_change(pet.id):
            return []
        return [change for change in self._other_looks(pet) if self.inventory.count(change[0].item_id) > 0]

    @staticmethod
    def _other_looks(pet: "OwnedPokemon") -> List[Tuple[EvoShopItemDef, Optional[PokemonSpecialForm]]]:
        sp = PokemonCatalog.shared().species(pet.species_id)
        looks = {f.item_id: f for f in sp.special_forms if f.kind == "change"} if sp else {}
        if not looks:
            return []
        now = pet.active_special_form
        single = [(item, None if looks[item.item_id] == now else looks[item.item_id]) for item in FORM_ITEMS if item.item_id in looks]
        return single or [(item, looks.get(item.item_id)) for item in METEORITES if looks.get(item.item_id) != now]

    def change_form(self, pet_id: str, item_id: str) -> bool:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        change = next((c for c in self.form_changes(pet) if c[0].item_id == item_id), None) if pet else None
        if change is None:
            return False
        item, form = change
        # In a trade the server looks here for the look my friend asked for. None of them has other forms.
        pet.unlocked_form_ids = [form.form_id] if form else []
        pet.active_form_id = form.form_id if form else None
        species, icon = PokemonCatalog.shared().species(pet.species_id), change_icon(item_id)
        name, look = species.display_name, look_name(item, form, species)
        who = name + ("이" if final_consonant(name) else "가")
        if form is None and item.category == "form":
            self.push_event(L(f"{icon} {who} 원래 모습으로 돌아왔어요!", f"{icon} {name} went back to its usual look!"))
        else:
            to = "으로" if final_consonant(look) else "로"
            into = f"its {look}" if look.endswith("Forme") else form.english_name if form else look
            self.push_event(L(f"{icon} {who} {look}{to} 변했어요!", f"{icon} {name} changed into {into}!"))
        self._changed_look(pet)
        return True

    def recommended_key_items(self) -> List[Tuple[EvoShopItemDef, str]]:
        """Items I do not have although they would work on one of my Pokémon, with its name."""
        found = self.recommended_fusion_items()
        for item in METEORITES + FORM_ITEMS:
            pet = next((p for p in self.owned if any(i is item for i, _ in self._other_looks(p))), None)
            if pet and self.inventory.count(item.item_id) == 0:
                found.append((item, pet.display_name))
        return found
