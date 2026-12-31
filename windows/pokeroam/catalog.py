"""Gen 1-9 Pokémon catalog, weighted hatcher, and official evolution level rules."""
from __future__ import annotations

import datetime
import json
import os
import random
import sys
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .l10n import L, is_english


DUPLICATE_HATCH_COIN_BONUS: Dict[str, int] = {
    "common": 20,
    "rare": 40,
    "epic": 75,
    "legendary": 120,
}

RELEASE_COIN_REFUND: Dict[str, int] = {
    "common": 30,
    "rare": 60,
    "epic": 120,
    "legendary": 250,
}

GENDER_SYMBOL: Dict[str, str] = {
    "male": "♂",
    "female": "♀",
    "genderless": "",
}

EVO_CATEGORY_TITLE_KO: Dict[str, str] = {
    "stone": "진화의 돌",
    "trade": "통신교환",
    "special": "전용 진화 도구",
    "fusion": "합체 도구 (영구)",
    "meteorite": "테오키스 운석 (영구)",
    "form": "폼체인지 도구 (영구)",
}

EVO_CATEGORY_TITLE_EN: Dict[str, str] = {
    "stone": "Evolution Stones",
    "trade": "Trade Evolution",
    "special": "Special Evolution Items",
    "fusion": "Fusion Items (permanent)",
    "meteorite": "Deoxys Meteorites (permanent)",
    "form": "Form Change Items (permanent)",
}
# The sections of the Evolution shop, and those of the shop for everything else
EVOLUTION_CATEGORIES = ("stone", "trade", "special")
OTHER_CATEGORIES = ("fusion", "meteorite", "form")


def evo_category_title(cat: str) -> str:
    return EVO_CATEGORY_TITLE_EN.get(cat, cat) if is_english() else EVO_CATEGORY_TITLE_KO.get(cat, cat)


@dataclass(frozen=True)
class EvoShopItemDef:
    item_id: str
    name_ko: str
    desc_ko: str
    category: str  # "stone" | "trade" | "special" | "fusion" | "meteorite" | "form"
    price: int
    name_en: str = ""
    desc_en: str = ""

    @property
    def display_name(self) -> str:
        return self.name_en if (is_english() and self.name_en) else self.name_ko

    @property
    def display_desc(self) -> str:
        return self.desc_en if (is_english() and self.desc_en) else self.desc_ko


ALL_EVO_ITEMS: Tuple[EvoShopItemDef, ...] = (
    # 10 Evolution Stones (300 coins)
    EvoShopItemDef("fire-stone", "불꽃의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 주황색을 띠고 있다.", "stone", 300, "Fire Stone", "A peculiar stone that can make certain species of Pokémon evolve. It has a fiery orange heart."),
    EvoShopItemDef("water-stone", "물의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 투명한 푸른색을 띠고 있다.", "stone", 300, "Water Stone", "A peculiar stone that can make certain species of Pokémon evolve. It is the blue of a pool of clear water."),
    EvoShopItemDef("thunder-stone", "천둥의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 번개 무늬가 새겨져 있다.", "stone", 300, "Thunder Stone", "A peculiar stone that can make certain species of Pokémon evolve. It has a distinct thunderbolt pattern."),
    EvoShopItemDef("leaf-stone", "리프의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 잎사귀 무늬가 새겨져 있다.", "stone", 300, "Leaf Stone", "A peculiar stone that can make certain species of Pokémon evolve. It has an unmistakable leaf pattern."),
    EvoShopItemDef("moon-stone", "달의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 밤하늘처럼 까맣다.", "stone", 300, "Moon Stone", "A peculiar stone that can make certain species of Pokémon evolve. It is as black as the night sky."),
    EvoShopItemDef("sun-stone", "태양의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 태양처럼 붉게 빛난다.", "stone", 300, "Sun Stone", "A peculiar stone that can make certain species of Pokémon evolve. It burns as red as the evening sun."),
    EvoShopItemDef("shiny-stone", "빛의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈부시게 빛나고 있다.", "stone", 300, "Shiny Stone", "A peculiar stone that can make certain species of Pokémon evolve. It shines with a dazzling light."),
    EvoShopItemDef("dusk-stone", "어둠의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 칠흑같이 어둡다.", "stone", 300, "Dusk Stone", "A peculiar stone that can make certain species of Pokémon evolve. It holds shadows as dark as can be."),
    EvoShopItemDef("dawn-stone", "각성의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈동자처럼 아름답다.", "stone", 300, "Dawn Stone", "A peculiar stone that can make certain species of Pokémon evolve. It sparkles like a glittering eye."),
    EvoShopItemDef("ice-stone", "얼음의돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈송이 무늬가 새겨져 있다.", "stone", 300, "Ice Stone", "A peculiar stone that can make certain species of Pokémon evolve. It has an unmistakable snowflake pattern."),
    # Trade Evolution (400 coins)
    EvoShopItemDef("linking-cord", "연결의 끈", "신비한 에너지를 띠는 끈. 어딘가 이어져 있는 듯한 기분이 든다.", "trade", 400, "Linking Cord", "A string exuding a mysterious energy that makes you feel a strange sense of connection. Evolves trade Pokémon."),
    # Dedicated Evolution Items (350 coins)
    EvoShopItemDef("prism-scale", "고운비늘", "어느 특정 포켓몬을 진화시키는 이상한 비늘. 무지갯빛으로 빛난다.", "special", 350, "Prism Scale", "A mysterious scale that evolves a certain species of Pokémon. It shines in rainbow colors."),
    EvoShopItemDef("razor-claw", "예리한손톱", "날카롭고 뾰족한 손톱. 어느 특정 포켓몬의 진화에 쓰인다.", "special", 350, "Razor Claw", "A sharply hooked claw used to evolve a certain species of Pokémon."),
    EvoShopItemDef("razor-fang", "예리한이빨", "날카롭고 뾰족한 이빨. 어느 특정 포켓몬의 진화에 쓰인다.", "special", 350, "Razor Fang", "A sharply hooked fang used to evolve a certain species of Pokémon."),
    EvoShopItemDef("oval-stone", "동글동글돌", "어느 특정 포켓몬을 진화시키는 이상한 돌. 알처럼 동그랗다.", "special", 350, "Oval Stone", "A peculiar stone that can make a certain species of Pokémon evolve. It's as round as a Pokémon Egg."),
    EvoShopItemDef("strawberry-sweet", "딸기사탕공예", "딸기 모양의 달콤한 사탕공예. 어느 특정 포켓몬이 좋아한다.", "special", 350, "Strawberry Sweet", "A strawberry-shaped sweet. A certain species of Pokémon loves it."),
    EvoShopItemDef("tart-apple", "새콤한사과", "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 새콤하다.", "special", 350, "Tart Apple", "A peculiar apple that can make a certain species of Pokémon evolve. It's exceptionally tart."),
    EvoShopItemDef("sweet-apple", "달콤한사과", "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 달콤하다.", "special", 350, "Sweet Apple", "A peculiar apple that can make a certain species of Pokémon evolve. It's exceptionally sweet."),
    EvoShopItemDef("syrupy-apple", "꿀맛사과", "어느 특정 포켓몬을 진화시키는 이상한 사과. 꿀처럼 달다.", "special", 350, "Syrupy Apple", "A peculiar apple that can make a certain species of Pokémon evolve. It's exceptionally syrupy."),
    EvoShopItemDef("auspicious-armor", "축복받은갑옷", "축복의 마음이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", "special", 350, "Auspicious Armor", "A peculiar set of armor infused with auspicious wishes that evolves a certain species of Pokémon."),
    EvoShopItemDef("malicious-armor", "저주받은갑옷", "원념이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", "special", 350, "Malicious Armor", "A peculiar set of armor infused with malicious will that evolves a certain species of Pokémon."),
    EvoShopItemDef("black-augurite", "검은휘석", "유리처럼 매끈하게 빛나는 검은 광석. 어느 특정 포켓몬이 좋아한다.", "special", 350, "Black Augurite", "A glassy black stone that produces a sharp cutting edge when split. A certain Pokémon loves it."),
    EvoShopItemDef("peat-block", "피트블록", "진흙이 굳어 만들어진 덩어리. 어느 특정 포켓몬이 아주 좋아한다.", "special", 350, "Peat Block", "A block of muddy material that can be used as fuel. A certain Pokémon loves it."),
    EvoShopItemDef("cracked-pot", "깨진포트", "어느 특정 포켓몬을 진화시키는 금이 간 포트. 차가 맛있게 우러난다.", "special", 350, "Cracked Pot", "A peculiar teapot that can make a certain species of Pokémon evolve. It may be cracked, but tea poured from it is delicious."),
    EvoShopItemDef("unremarkable-teacup", "범작찻잔", "어느 특정 포켓몬을 진화시키는 평범한 찻잔. 고풍스러운 멋이 있다.", "special", 350, "Unremarkable Teacup", "A peculiar teacup that can make a certain species of Pokémon evolve. It looks unremarkable, yet charming."),
    EvoShopItemDef("metal-alloy", "복합금속", "어느 특정 포켓몬을 진화시키는 신비한 금속. 겹겹이 쌓여 있다.", "special", 350, "Metal Alloy", "A peculiar metal that can make a certain species of Pokémon evolve. It is composed of many layers."),
)

EVO_ITEM_BY_ID: Dict[str, EvoShopItemDef] = {item.item_id: item for item in ALL_EVO_ITEMS}

# Key items: bought once, never used up. See fusion.py.
FUSION_ITEMS: Tuple[EvoShopItemDef, ...] = (
    EvoShopItemDef("dna-splicers", "유전자쐐기", "원래는 하나였다고 전해지는 큐레무와 어떤 포켓몬을 합체시키는 한 쌍의 쐐기.", "fusion", 1000, "DNA Splicers", "A splicer that fuses Kyurem and a certain Pokémon. They are said to have originally been one."),
    EvoShopItemDef("n-solarizer", "네크로플러스솔", "빛을 필요로 하는 네크로즈마와 솔가레오를 합체시키기 위한 머신.", "fusion", 1000, "N-Solarizer", "A machine to fuse Necrozma, which needs light, and Solgaleo."),
    EvoShopItemDef("n-lunarizer", "네크로플러스루나", "빛을 필요로 하는 네크로즈마와 루나아라를 합체시키기 위한 머신.", "fusion", 1000, "N-Lunarizer", "A machine to fuse Necrozma, which needs light, and Lunala."),
    EvoShopItemDef("ultranecrozium-z", "울트라네크로Z", "솔가레오나 루나아라와 합체한 네크로즈마를 새로운 모습으로 만드는 결정.", "fusion", 1000, "Ultranecrozium Z", "It's a crystal that turns Necrozma fused with Solgaleo or Lunala into a new form."),
    EvoShopItemDef("reins-of-unity", "유대의고삐", "인간들이 왕에게 바친 고삐. 풍요의 힘을 증폭시켜서 버드렉스와 애마를 합체시킨다.", "fusion", 1000, "Reins of Unity", "Reins that people presented to the king. They enhance Calyrex's power over bountiful harvests and unite Calyrex with its beloved steed."),
)

# See form_change.py.
FORMES = {"normal": ("노말폼", "Normal Forme"), "attack": ("어택폼", "Attack Forme"),
          "defense": ("디펜스폼", "Defense Forme"), "speed": ("스피드폼", "Speed Forme")}
METEORITES: Tuple[EvoShopItemDef, ...] = tuple(
    EvoShopItemDef(f"meteorite-{key}", f"운석 ({ko})", f"테오키스를 {ko}으로 바꾸는 운석.", "meteorite", 500,
                   f"Meteorite ({en})", f"A meteorite that turns Deoxys into its {en}.")
    for key, (ko, en) in FORMES.items()
)
FORM_ITEMS: Tuple[EvoShopItemDef, ...] = (
    EvoShopItemDef("prison-bottle", "굴레의항아리", "먼 옛날 후파의 힘을 봉인했다고 여겨지는 항아리.", "form", 1000, "Prison Bottle", "A bottle believed to have been used to seal away Hoopa's power long, long ago."),
    EvoShopItemDef("griseous-core", "큰백금옥", "눈부시게 빛나는 큰 구슬. 기라티나에게 사용하면 힘이 넘쳐서 모습이 바뀐다.", "form", 1000, "Griseous Core", "This large, glowing gem wells with power and allows Giratina to change form."),
    EvoShopItemDef("adamant-crystal", "큰금강옥", "눈부시게 빛나는 큰 구슬. 디아루가에게 사용하면 힘이 넘쳐서 모습이 바뀐다.", "form", 1000, "Adamant Crystal", "This large, glowing gem wells with power and allows Dialga to change form."),
    EvoShopItemDef("lustrous-globe", "큰백옥", "눈부시게 빛나는 큰 구슬. 펄기아에게 사용하면 힘이 넘쳐서 모습이 바뀐다.", "form", 1000, "Lustrous Globe", "This large, glowing orb wells with power and allows Palkia to change form."),
    EvoShopItemDef("reveal-glass", "비추는거울", "토네로스, 볼트로스, 랜드로스, 러브로스를 본래의 모습으로 바꾸는 이상한 거울.", "form", 1000, "Reveal Glass", "A mysterious glass that returns Tornadus, Thundurus, Landorus, and Enamorus to their original shape."),
    EvoShopItemDef("rusted-sword", "녹슨검", "먼 옛날의 영웅이 재앙을 막는 데 사용했다고 전해지는 검. 자시안을 검왕의 모습으로 바꾼다.", "form", 1000, "Rusted Sword", "A hero is said to have used this sword to halt a terrible disaster in ancient times. It changes the form of Zacian."),
    EvoShopItemDef("rusted-shield", "녹슨방패", "먼 옛날의 영웅이 재앙을 막는 데 사용했다고 전해지는 방패. 자마젠타를 방패왕의 모습으로 바꾼다.", "form", 1000, "Rusted Shield", "A hero is said to have used this shield to halt a terrible disaster in ancient times. It changes the form of Zamazenta."),
)
KEY_ITEMS = FUSION_ITEMS + METEORITES + FORM_ITEMS


def look_name(item: EvoShopItemDef, form: Optional["PokemonSpecialForm"], species: "PokemonSpecies") -> str:
    """"Attack Forme". Dialga and Palkia have no name for their usual look, so it is their own."""
    if item.category == "meteorite":
        return L(*FORMES[item.item_id.removeprefix("meteorite-")])
    if item.item_id == "prison-bottle":
        return L("굴레를 벗어난 후파", "Hoopa Unbound") if form else L("굴레에 빠진 후파", "Hoopa Confined")
    if item.item_id == "reveal-glass":
        return L("영물폼", "Therian Forme") if form else L("화신폼", "Incarnate Forme")
    if item.item_id in ("rusted-sword", "rusted-shield"):
        crowned = L("검왕", "Crowned Sword") if item.item_id == "rusted-sword" else L("방패왕", "Crowned Shield")
        return crowned if form else L("역전의 용사", "Hero of Many Battles")
    if form:
        return L("오리진폼", "Origin Forme")
    return L("어나더폼", "Altered Forme") if item.item_id == "griseous-core" else species.display_name


def change_icon(item_id: Optional[str]) -> str:
    icon = {"prison-bottle": "🏺", "rusted-sword": "🗡️", "rusted-shield": "🛡️"}.get(item_id or "")
    return icon or ("☄️" if (item_id or "").startswith("meteorite") else "🔮")


def final_consonant(word: str) -> int:
    """The number of the final consonant of a Korean word, 0 for none."""
    return (ord(word[-1]) - 0xAC00) % 28 if word and "가" <= word[-1] <= "힣" else 0


FORM_ICON: Dict[str, str] = {"mega": "💎", "gmax": "🌋", "fusion": "🧬"}


RARITY_LABEL_KO: Dict[str, str] = {
    "common": "일반",
    "rare": "레어",
    "epic": "에픽",
    "legendary": "전설",
}

RARITY_LABEL_EN: Dict[str, str] = {
    "common": "Common",
    "rare": "Rare",
    "epic": "Epic",
    "legendary": "Legendary",
}


def rarity_label(rarity: str) -> str:
    return RARITY_LABEL_EN.get(rarity, rarity.title()) if is_english() else RARITY_LABEL_KO.get(rarity, rarity)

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
    kind: str  # "mega" | "gmax" | "fusion" | "change"
    name_ko: str
    sprite_path: Optional[str]
    shiny_path: Optional[str]
    has_custom_sprite: bool
    # PokeAPI id of the battle picture: all Gigantamax forms, and the Mega forms without a walking sprite
    front_sprite_id: Optional[int] = None
    artwork_id: Optional[int] = None  # PokeAPI id of the official artwork
    english_name: Optional[str] = None  # Only where it does not follow from the species
    partner_id: Optional[int] = None  # Fusions: the species it fuses with
    item_id: Optional[str] = None  # Fusions and form changes: the key item for it

    @property
    def icon(self) -> str:
        return FORM_ICON.get(self.kind) or change_icon(self.item_id)

    @property
    def is_power_up(self) -> bool:
        """Unlocked on one Pokémon by an item that is used up, and drawn with a glow. The others need a key item."""
        return self.kind in ("mega", "gmax")

    def name_en(self, species: "PokemonSpecies") -> str:
        if self.english_name:
            return self.english_name
        if self.kind == "gmax":
            return f"Gigantamax {species.name_en}"
        if self.name_ko.startswith("원시"):
            return f"Primal {species.name_en}"
        for suffix in (" X", " Y", " Z"):
            if self.name_ko.endswith(suffix):
                return f"Mega {species.name_en}{suffix}"
        return f"Mega {species.name_en}"

    def display_name(self, species: "PokemonSpecies") -> str:
        return self.name_en(species) if is_english() else self.name_ko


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

    @property
    def condition_label(self) -> str:
        """Short condition for the evolution chart, such as "밤 Lv.25" or "물의돌"."""
        time = {"day": L("낮 ", "Day "), "night": L("밤 ", "Night ")}.get(self.time_of_day or "", "")
        sex = {"male": " ♂", "female": " ♀"}.get(self.gender or "", "")
        if self.kind == "item":
            item = EVO_ITEM_BY_ID.get(self.item_id or "")
            need = item.display_name if item else L("진화 도구", "Evo Item")
        elif self.kind == "friendship":
            need = L("친밀도 100%", "Bond 100%")
        elif self.kind == "walk":
            need = L(f"산책 {self.steps or 0}걸음", f"Walk {self.steps or 0} steps")
        else:
            need = f"Lv.{self.level or 1}"
        return time + need + sex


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
    types: Tuple[str, ...] = ()

    @property
    def display_name(self) -> str:
        return self.name_en if is_english() else self.name_ko

    @property
    def rarity_label(self) -> str:
        return rarity_label(self.rarity)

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
    def fusions(self) -> List[PokemonSpecialForm]:
        """The looks it gets by fusing with another Pokémon."""
        return [f for f in self.special_forms if f.kind == "fusion" and f.partner_id]

    @property
    def ultra_form(self) -> Optional[PokemonSpecialForm]:
        """Ultra Necrozma: a further change, open to both fusions."""
        return next((f for f in self.special_forms if f.kind == "fusion" and not f.partner_id), None)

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


def load_resource_json(name: str, override_path: Optional[Path] = None):
    """Reads a data file shared with the macOS app, also from inside the packaged exe."""
    here = Path(__file__).resolve().parent
    candidates: List[Path] = []
    if override_path:
        candidates.append(override_path)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / name)
    candidates.extend(
        [
            here.parent / name,
            here.parent / "resources" / name,
            here.parent.parent / "Sources" / "PokeRoam" / "Resources" / name,
        ]
    )
    for p in candidates:
        if p.is_file():
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
    raise FileNotFoundError(f"{name} not found. Checked: {[str(c) for c in candidates]}")


@dataclass(frozen=True)
class PokedexText:
    """Category, size and Pokédex entry of one species."""

    genus: str
    text: str
    height_label: str
    weight_label: str

    @staticmethod
    def of(species_id: int) -> Optional["PokedexText"]:
        raw = _pokedex_text().get(str(species_id))
        if raw is None:
            return None
        return PokedexText(
            genus=L(raw["genusKo"], raw["genusEn"]),
            text=L(raw["textKo"], raw["textEn"]),
            height_label=f"{raw['height'] / 10:.1f} m",
            weight_label=f"{raw['weight'] / 10:.1f} kg",
        )


@lru_cache(maxsize=1)
def _pokedex_text() -> Dict[str, dict]:
    """Read the first time a detail page opens, not at launch."""
    try:
        return load_resource_json("pokedex_text.json")
    except (OSError, ValueError):
        return {}


class PokemonCatalog:
    _instance: Optional["PokemonCatalog"] = None

    def __init__(self, catalog_path: Optional[Path] = None) -> None:
        raw = load_resource_json("pokemon_catalog.json", catalog_path)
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
                    front_sprite_id=sf.get("frontSpriteId"),
                    artwork_id=sf.get("artworkId"),
                    english_name=sf.get("englishName"),
                    partner_id=sf.get("partnerId"),
                    item_id=sf.get("itemId"),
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
                    types=tuple(item.get("types", ())),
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

    def species(self, species_id: int) -> Optional[PokemonSpecies]:
        return self._by_id.get(species_id)

    def line_root(self, species: PokemonSpecies) -> PokemonSpecies:
        """First species of the evolution line."""
        current = species
        for _ in range(4):
            parent = self.species(current.evolves_from) if current.evolves_from is not None else None
            if parent is None:
                break
            current = parent
        return current

    def roll_random_hatch(
        self,
        shiny_odds: int = 256,
        rare_boost: bool = False,
        discovered_ids: Optional[Set[int]] = None,
    ) -> Tuple[PokemonSpecies, bool, bool]:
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
        is_dup = bool(discovered_ids and chosen.id in discovered_ids)
        eff_odds = max(8, shiny_odds // 2) if is_dup else max(shiny_odds, 1)
        is_shiny = (chosen.shiny_path is not None) and (random.randrange(eff_odds) == 0)
        return chosen, is_shiny, is_dup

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
