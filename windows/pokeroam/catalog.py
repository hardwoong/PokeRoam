"""Gen 1-9 Pokémon catalog, weighted hatcher, and official evolution level rules."""
from __future__ import annotations

import json
import os
import random
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


RARITY_LABEL_KO: Dict[str, str] = {
    "common": "일반",
    "uncommon": "언커먼",
    "rare": "레어",
    "legendary": "전설/환상",
}

RARITY_COLOR_HEX: Dict[str, str] = {
    "common": "#8E9AAF",
    "uncommon": "#38B000",
    "rare": "#3A86FF",
    "legendary": "#F59E0B",
}

RARITY_MAX_EP: Dict[str, float] = {
    "common": 220_000.0,
    "uncommon": 360_000.0,
    "rare": 520_000.0,
    "legendary": 850_000.0,
}


@dataclass(frozen=True)
class PokemonSpecialForm:
    form_id: str
    kind: str  # "mega" | "gmax"
    name_ko: str
    sprite_path: Optional[str]
    shiny_path: Optional[str]
    has_custom_sprite: bool


@dataclass(frozen=True)
class PokemonEvolution:
    to_id: int
    level: int
    method: str


@dataclass(frozen=True)
class PokemonSpecies:
    id: int
    dex: str
    name_ko: str
    name_en: str
    generation: int
    capture_rate: int
    is_legendary: bool
    is_mythical: bool
    rarity: str
    evolves_from: Optional[int]
    evolves_to: Tuple[int, ...]
    evolutions: Tuple[PokemonEvolution, ...]
    shiny_path: Optional[str]
    special_forms: Tuple[PokemonSpecialForm, ...] = ()

    @property
    def has_evolution(self) -> bool:
        return len(self.evolutions) > 0

    @property
    def is_base_form(self) -> bool:
        return self.evolves_from is None

    def special_form(self, form_id: str) -> Optional[PokemonSpecialForm]:
        for f in self.special_forms:
            if f.form_id == form_id:
                return f
        return None

    @property
    def rarity_label_ko(self) -> str:
        return RARITY_LABEL_KO.get(self.rarity, self.rarity)

    @property
    def rarity_color_hex(self) -> str:
        return RARITY_COLOR_HEX.get(self.rarity, "#8E9AAF")


class PokemonCatalog:
    _instance: Optional["PokemonCatalog"] = None

    def __init__(self, catalog_path: Optional[Path] = None) -> None:
        raw = self._load_raw_json(catalog_path)
        species_list: List[PokemonSpecies] = []
        for item in raw:
            evos = tuple(
                PokemonEvolution(
                    to_id=int(e["toId"]),
                    level=int(e["level"]),
                    method=str(e.get("method", f"Lv.{e['level']}")),
                )
                for e in item.get("evolutions", [])
            )
            sforms = tuple(
                PokemonSpecialForm(
                    form_id=str(sf["formId"]),
                    kind=str(sf["kind"]),
                    name_ko=str(sf["nameKo"]),
                    sprite_path=sf.get("spritePath"),
                    shiny_path=sf.get("shinyPath"),
                    has_custom_sprite=bool(sf.get("hasCustomSprite", False)),
                )
                for sf in item.get("specialForms", [])
            )
            species_list.append(
                PokemonSpecies(
                    id=int(item["id"]),
                    dex=str(item["dex"]),
                    name_ko=str(item["nameKo"]),
                    name_en=str(item["nameEn"]),
                    generation=int(item["generation"]),
                    capture_rate=int(item.get("captureRate", 45)),
                    is_legendary=bool(item.get("isLegendary", False)),
                    is_mythical=bool(item.get("isMythical", False)),
                    rarity=str(item.get("rarity", "common")),
                    evolves_from=item.get("evolvesFrom"),
                    evolves_to=tuple(int(x) for x in item.get("evolvesTo", [])),
                    evolutions=evos,
                    shiny_path=item.get("shinyPath"),
                    special_forms=sforms,
                )
            )
        self.all_species: List[PokemonSpecies] = species_list
        self._by_id: Dict[int, PokemonSpecies] = {s.id: s for s in species_list}
        self.base_species: List[PokemonSpecies] = [s for s in species_list if s.is_base_form]

    @classmethod
    def shared(cls) -> "PokemonCatalog":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @staticmethod
    def _load_raw_json(override_path: Optional[Path]) -> list:
        here = Path(__file__).resolve().parent
        candidates: List[Path] = []
        if override_path:
            candidates.append(override_path)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "pokemon_catalog.json")
        candidates.extend(
            [
                here.parent / "pokemon_catalog.json",
                here.parent / "resources" / "pokemon_catalog.json",
                here.parent.parent / "Sources" / "PokeRoam" / "Resources" / "pokemon_catalog.json",
            ]
        )
        for p in candidates:
            if p.is_file():
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
        raise FileNotFoundError(
            f"pokemon_catalog.json not found. Checked: {[str(c) for c in candidates]}"
        )

    def species(self, species_id: int) -> Optional[PokemonSpecies]:
        return self._by_id.get(species_id)

    def roll_random_hatch(
        self, shiny_odds: int = 256, rare_boost: bool = False
    ) -> Tuple[PokemonSpecies, bool]:
        non_legendaries_all = [
            s for s in self.base_species if not (s.is_legendary or s.is_mythical)
        ]
        non_legendaries = (
            [s for s in non_legendaries_all if s.rarity in ("rare", "legendary")]
            if rare_boost
            else non_legendaries_all
        )
        legendaries = [s for s in self.base_species if (s.is_legendary or s.is_mythical)]

        leg_chance = 0.034 if rare_boost else 0.0085
        pick_legendary = bool(legendaries) and random.random() < leg_chance
        pool = legendaries if pick_legendary else (non_legendaries or non_legendaries_all)
        if not pool:
            pool = self.all_species

        weights = [float(max(s.capture_rate, 3)) for s in pool]
        chosen = random.choices(pool, weights=weights, k=1)[0]
        is_shiny = (chosen.shiny_path is not None) and (random.randrange(max(shiny_odds, 1)) == 0)
        return chosen, is_shiny

    def line_max_growth_ep(self, species_id: int) -> float:
        current = self.species(species_id)
        hops = 0
        while current and current.evolves_from is not None and hops < 4:
            parent = self.species(current.evolves_from)
            if parent is None:
                break
            current = parent
            hops += 1
        if current is None:
            return RARITY_MAX_EP["common"]
        return RARITY_MAX_EP.get(current.rarity, RARITY_MAX_EP["common"])

    def target_evolution(self, species: PokemonSpecies, pet_id: str) -> Optional[PokemonEvolution]:
        if not species.evolutions:
            return None
        if len(species.evolutions) == 1:
            return species.evolutions[0]
        # Deterministic FNV-1a over UUID bytes (matches macOS PokeRoam)
        try:
            raw = uuid.UUID(pet_id).bytes
        except Exception:
            raw = pet_id.encode("utf-8")
        h = 14695981039346656037
        for b in raw:
            h ^= b
            h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
        return species.evolutions[h % len(species.evolutions)]

    def next_evolution(
        self, species: PokemonSpecies, pet_id: str
    ) -> Optional[Tuple[float, PokemonEvolution]]:
        evo = self.target_evolution(species, pet_id)
        if evo is None:
            return None
        max_ep = self.line_max_growth_ep(species.id)
        lvl = max(2, min(100, evo.level))
        threshold_ep = max_ep * float(lvl - 1) / 99.0
        return threshold_ep, evo
