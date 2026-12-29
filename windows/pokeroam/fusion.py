"""Kyurem, Necrozma and Calyrex become one with another Pokémon through a key item, as in the original games.

Both stay in `owned`. The one that changes its look remembers the other, so nobody is lost when an older version of the
app opens the save.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Tuple

from .catalog import FUSION_ITEMS, EvoShopItemDef, PokemonCatalog, PokemonSpecialForm
from .l10n import L

if TYPE_CHECKING:
    from .game_state import OwnedPokemon


def fusion_recipes(item_id: str) -> List[str]:
    """What an item does, one line for each look: "Kyurem + Zekrom → Black Kyurem"."""
    cat = PokemonCatalog.shared()
    lines = []
    for sp in cat.all_species:
        for form in sp.special_forms:
            if form.kind == "fusion" and form.item_id == item_id:
                partner = cat.species(form.partner_id) if form.partner_id else None
                before = f"{sp.display_name} + {partner.display_name}" if partner else ", ".join(f.display_name(sp) for f in sp.fusions)
                lines.append(f"{before} → {form.display_name(sp)}")
    return lines


class FusionMixin:
    """The part of GameStore that fuses Pokémon."""

    def _repair_fusions(self) -> None:
        """Undoes fusions that cannot be, after an older version of the app or another computer changed the save."""
        by_id = {p.id: p for p in self.owned}
        partners = set()
        for pet in self.owned:
            form = pet.active_special_form
            is_fused = form is not None and form.kind == "fusion"
            if not is_fused and pet.fused_partner_id is None:
                continue
            partner = by_id.get(pet.fused_partner_id)
            sp = PokemonCatalog.shared().species(pet.species_id)
            look = next((f for f in sp.fusions if partner and f.partner_id == partner.species_id), None) if sp else None
            if (is_fused and look and (form == look or form.partner_id is None) and partner.id not in partners
                    and not self.is_in_trade(pet.id) and not self.is_in_trade(partner.id)):
                partners.add(partner.id)
                continue
            if is_fused:
                pet.active_form_id = None
            pet.fused_partner_id = None
        for pet_id in partners:
            by_id[pet_id].is_roaming = False

    def fused_host(self, pet_id: str) -> Optional["OwnedPokemon"]:
        """The Pokémon this one is part of right now."""
        return next((p for p in self.owned if p.fused_partner_id == pet_id), None)

    def is_away(self, pet_id: str) -> bool:
        """Not here to roam or to be sent anywhere: on an expedition, or part of another Pokémon."""
        return self.is_on_expedition(pet_id) or self.fused_host(pet_id) is not None

    def is_fused(self, pet_id: str) -> bool:
        """Either half of a fusion. Neither can be given away before they are separated."""
        return any(p.fused_partner_id is not None and pet_id in (p.id, p.fused_partner_id) for p in self.owned)

    def _can_change(self, pet_id: str) -> bool:
        return not self.is_on_expedition(pet_id) and not self.is_in_trade(pet_id)

    def fusions(self, pet: "OwnedPokemon") -> List[Tuple[PokemonSpecialForm, "OwnedPokemon"]]:
        """The looks it can take right now, and with whom: the highest level, and rather one that is resting."""
        sp = PokemonCatalog.shared().species(pet.species_id)
        if sp is None or pet.fused_partner_id is not None or not self._can_change(pet.id):
            return []
        found = []
        for form in sp.fusions:
            if self.inventory.count(form.item_id) <= 0:
                continue
            partner = max((p for p in self.owned if p.species_id == form.partner_id and self._can_change(p.id) and not self.is_fused(p.id)),
                          key=lambda p: (not p.is_roaming, p.level), default=None)
            if partner:
                found.append((form, partner))
        return found

    def fuse(self, pet_id: str, form_id: str) -> bool:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        form, partner = next((f for f in self.fusions(pet) if f[0].form_id == form_id), (None, None)) if pet else (None, None)
        if form is None:
            return False
        name = pet.display_name
        # One of them on the desktop is enough for the two of them to stay there.
        pet.is_roaming = pet.is_roaming or partner.is_roaming
        partner.is_roaming = False
        pet.fused_partner_id = partner.id
        pet.active_form_id = form_id
        self.push_event(L(f"🧬 {name}와 {partner.display_name}가 합체했어요!", f"🧬 {name} and {partner.display_name} fused!"))
        self._changed_look(pet)
        return True

    def ultra_change(self, pet: "OwnedPokemon") -> Optional[PokemonSpecialForm]:
        """What the item for Ultra Necrozma would turn it into: the ultra form, or back."""
        partner = next((p for p in self.owned if p.id == pet.fused_partner_id), None)
        sp = PokemonCatalog.shared().species(pet.species_id)
        ultra = sp.ultra_form if sp else None
        if partner is None or ultra is None or not self._can_change(pet.id) or self.inventory.count(ultra.item_id) <= 0:
            return None
        if pet.active_form_id == ultra.form_id:
            return next((f for f in sp.fusions if f.partner_id == partner.species_id), None)
        return ultra

    def change_ultra(self, pet_id: str) -> None:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        form = self.ultra_change(pet) if pet else None
        if form:
            pet.active_form_id = form.form_id
            self._changed_look(pet)

    def can_separate(self, pet: "OwnedPokemon") -> bool:
        return pet.fused_partner_id is not None and self._can_change(pet.id)

    def separate(self, pet_id: str) -> None:
        """The partner is back as it was, and rests."""
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None or not self.can_separate(pet):
            return
        partner = next((p for p in self.owned if p.id == pet.fused_partner_id), None)
        pet.fused_partner_id = None
        pet.active_form_id = None
        if partner:
            self.push_event(L(f"🧬 {pet.display_name}와 {partner.display_name}가 다시 둘이 됐어요!",
                              f"🧬 {pet.display_name} and {partner.display_name} are two again!"))
        self._changed_look(pet)

    def _changed_look(self, pet: "OwnedPokemon") -> None:
        self.save_now()
        if pet.active_special_form and self.on_pokemon_transformed:
            self.on_pokemon_transformed(pet, pet.active_special_form)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def recommended_fusion_items(self) -> List[Tuple[EvoShopItemDef, str]]:
        """Items I do not have although both Pokémon are here, with their names."""
        found = []
        for item in FUSION_ITEMS:
            use = self._fusion_use(item.item_id) if self.inventory.count(item.item_id) == 0 else None
            if use:
                found.append((item, use))
        return found

    def _fusion_use(self, item_id: str) -> Optional[str]:
        cat = PokemonCatalog.shared()
        here = {p.species_id for p in self.owned}
        for pet in self.owned:
            sp = cat.species(pet.species_id)
            if sp is None:
                continue
            if sp.ultra_form and sp.ultra_form.item_id == item_id and pet.fused_partner_id is not None:
                return pet.display_name
            for form in sp.fusions:
                if form.item_id == item_id and form.partner_id in here:
                    return f"{sp.display_name} + {cat.species(form.partner_id).display_name}"
        return None
