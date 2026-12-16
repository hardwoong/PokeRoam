"""Gen 1-9 Pokémon catalog, weighted hatcher, and official evolution level rules."""
from __future__ import annotations

import datetime
import json
import os
import random
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


GENDER_SYMBOL: Dict[str, str] = {
    "male": "♂",
    "female": "♀",
    "genderless": "",
}

EVO_CATEGORY_TITLE_KO: Dict[str, str] = {
    "stone": "진화의 돌",
    "trade": "통신교환",
    "special": "전용 진화 도구",
}


@dataclass(frozen=True)
class EvoShopItemDef:
    item_id: str
    name_ko: str
    desc_ko: str
    category: str  # "stone" | "trade" | "special"
    price: int


ALL_EVO_ITEMS: Tuple[EvoShopItemDef, ...] = (
    # 10 Evolution Stones (300 coins)
    EvoShopItemDef("fire-stone", "불꽃의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 주황색을 띠고 있다.", "stone", 300),
    EvoShopItemDef("water-stone", "물의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 투명한 푸른색을 띠고 있다.", "stone", 300),
    EvoShopItemDef("thunder-stone", "천둥의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 번개 무늬가 새겨져 있다.", "stone", 300),
    EvoShopItemDef("leaf-stone", "리프의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 잎사귀 무늬가 새겨져 있다.", "stone", 300),
    EvoShopItemDef("moon-stone", "달의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 밤하늘처럼 까맣다.", "stone", 300),
    EvoShopItemDef("sun-stone", "태양의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 태양처럼 붉게 빛난다.", "stone", 300),
    EvoShopItemDef("shiny-stone", "빛의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈부시게 빛나고 있다.", "stone", 300),
    EvoShopItemDef("dusk-stone", "어둠의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 칠흑같이 어둡다.", "stone", 300),
    EvoShopItemDef("dawn-stone", "각성의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈동자처럼 아름답다.", "stone", 300),
    EvoShopItemDef("ice-stone", "얼음의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈송이 무늬가 새겨져 있다.", "stone", 300),
    # Trade Evolution (400 coins)
    EvoShopItemDef("linking-cord", "연결의 끈", "신비한 에너지를 띠는 끈. 어딘가 이어져 있는 듯한 기분이 든다.", "trade", 400),
    # Dedicated Evolution Items (350 coins)
    EvoShopItemDef("prism-scale", "고운비늘", "어느 특정 포켓몬을 진화시키는 이상한 비늘. 무지갯빛으로 빛난다.", "special", 350),
    EvoShopItemDef("razor-claw", "예리한손톱", "날카롭고 뾰족한 손톱. 어느 특정 포켓몬의 진화에 쓰인다.", "special", 350),
    EvoShopItemDef("razor-fang", "예리한이빨", "날카롭고 뾰족한 이빨. 어느 특정 포켓몬의 진화에 쓰인다.", "special", 350),
    EvoShopItemDef("oval-stone", "동글동글돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 알처럼 동그랗다.", "special", 350),
    EvoShopItemDef("strawberry-sweet", "딸기사탕공예", "딸기 모양의 달콤한 사탕공예. 어느 특정 포켓몬이 좋아한다.", "special", 350),
    EvoShopItemDef("tart-apple", "새콤한사과", "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 새콤하다.", "special", 350),
    EvoShopItemDef("sweet-apple", "달콤한사과", "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 달콤하다.", "special", 350),
    EvoShopItemDef("syrupy-apple", "꿀맛사과", "어느 특정 포켓몬을 진화시키는 이상한 사과. 꿀처럼 달다.", "special", 350),
    EvoShopItemDef("auspicious-armor", "축복받은갑옷", "축복의 마음이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", "special", 350),
    EvoShopItemDef("malicious-armor", "저주받은갑옷", "원념이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", "special", 350),
    EvoShopItemDef("black-augurite", "검은휘석", "유리처럼 매끈하게 빛나는 검은 광석. 어느 특정 포켓몬이 좋아한다.", "special", 350),
    EvoShopItemDef("peat-block", "피트블록", "진흙이 굳어 만들어진 덩어리. 어느 특정 포켓몬이 아주 좋아한다.", "special", 350),
    EvoShopItemDef("cracked-pot", "깨진포트", "어느 특정 포켓몬을 진화시키는 금이 간 포트. 차가 맛있게 우러난다.", "special", 350),
    EvoShopItemDef("unremarkable-teacup", "범작찻잔", "어느 특정 포켓몬을 진화시키는 평범한 찻잔. 고풍스러운 멋이 있다.", "special", 350),
    EvoShopItemDef("metal-alloy", "복합금속", "어느 특정 포켓몬을 진화시키는 신비한 금속. 겹겹이 쌓여 있다.", "special", 350),
)

EVO_ITEM_BY_ID: Dict[str, EvoShopItemDef] = {item.item_id: item for item in ALL_EVO_ITEMS}


RARITY_LABEL_KO: Dict[str, str] = {
    "common": "일반",
    "rare": "레어",
    "epic": "에픽",
    "legendary": "전설",
}

RARITY_COLOR_HEX: Dict[str, str] = {
    "common": "#8E9AAF",
    "rare": "#3A86FF",
    "epic": "#A855F7",
    "legendary": "#F59E0B",
}

RARITY_MAX_EP: Dict[str, float] = {
    "common": 220_000.0,
    "rare": 380_000.0,
    "epic": 580_000.0,
    "legendary": 900_000.0,
}

RARITY_MASTERY_COIN_BONUS: Dict[str, int] = {
    "common": 80,
    "rare": 160,
    "epic": 300,
    "legendary": 500,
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
    kind: str  # "level" | "item" | "friendship" | "walk"
    level: Optional[int]
    item_id: Optional[str]
    time_of_day: Optional[str]  # "day" | "night" | None
    gender: Optional[str]  # "male" | "female" | None
    steps: Optional[int]
    method: str

    def matches_gender(self, pet_gender: str) -> bool:
        if not self.gender:
            return True
        return self.gender == pet_gender

    def matches_time_of_day(self, now: Optional[datetime.datetime] = None) -> bool:
        if not self.time_of_day:
            return True
        hour = (now or datetime.datetime.now()).hour
        is_day = 6 <= hour < 19
        if self.time_of_day == "day":
            return is_day
        if self.time_of_day == "night":
            return not is_day
        return True


@dataclass(frozen=True)
class PokemonSpecies:
    id: int
    dex: str
    name_ko: str
    name_en: str
    generation: int
    capture_rate: int
    gender_rate: int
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

    def roll_gender(self) -> str:
        if self.gender_rate < 0:
            return "genderless"
        if self.gender_rate == 0:
            return "male"
        if self.gender_rate >= 8:
            return "female"
        return "female" if random.random() * 8.0 < float(self.gender_rate) else "male"

    def eligible_auto_evolutions(self, gender: str) -> List[PokemonEvolution]:
        return [e for e in self.evolutions if e.kind != "item" and e.matches_gender(gender)]

    def eligible_item_evolutions(self, gender: str) -> List[PokemonEvolution]:
        return [e for e in self.evolutions if e.kind == "item" and e.matches_gender(gender)]

    def has_any_evolution(self, gender: str) -> bool:
        return any(e.matches_gender(gender) for e in self.evolutions)

    @property
    def rarity_label_ko(self) -> str:
        return RARITY_LABEL_KO.get(self.rarity, self.rarity)

    @property
    def rarity_color_hex(self) -> str:
        return RARITY_COLOR_HEX.get(self.rarity, "#8E9AAF")

    @property
    def mastery_coin_bonus(self) -> int:
        return RARITY_MASTERY_COIN_BONUS.get(self.rarity, 80)


class PokemonCatalog:
    _instance: Optional["PokemonCatalog"] = None

    def __init__(self, catalog_path: Optional[Path] = None) -> None:
        raw = self._load_raw_json(catalog_path)
        species_list: List[PokemonSpecies] = []
        for item in raw:
            evos = tuple(
                PokemonEvolution(
                    to_id=int(e["toId"]),
                    kind=str(e.get("kind", "level")),
                    level=int(e["level"]) if e.get("level") is not None else None,
                    item_id=e.get("itemId"),
                    time_of_day=e.get("timeOfDay"),
                    gender=e.get("gender"),
                    steps=int(e["steps"]) if e.get("steps") is not None else None,
                    method=str(e.get("method", "")),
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
                    gender_rate=int(item.get("genderRate", -1)),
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
        r = random.random()
        if rare_boost:
            if r < 0.05:
                target_rarity = "legendary"
            elif r < 0.32:
                target_rarity = "epic"
            else:
                target_rarity = "rare"
        else:
            if r < 0.012:
                target_rarity = "legendary"
            elif r < 0.080:
                target_rarity = "epic"
            elif r < 0.330:
                target_rarity = "rare"
            else:
                target_rarity = "common"

        pool = [s for s in self.base_species if s.rarity == target_rarity]
        if not pool:
            pool = self.base_species or self.all_species
        chosen = random.choice(pool)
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

    def ep_threshold(self, species_id: int, level: int) -> float:
        max_ep = self.line_max_growth_ep(species_id)
        lvl = max(2, min(100, level))
        return max_ep * float(lvl - 1) / 99.0

    def deterministic_pick(self, options: List[PokemonEvolution], pet_id: str) -> Optional[PokemonEvolution]:
        if not options:
            return None
        if len(options) == 1:
            return options[0]
        try:
            raw = uuid.UUID(pet_id).bytes
        except Exception:
            raw = pet_id.encode("utf-8")
        h = 14695981039346656037
        for b in raw:
            h ^= b
            h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
        return options[h % len(options)]
