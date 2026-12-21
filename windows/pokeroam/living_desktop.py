"""v1.9.0 Living Desktop models: 25 canonical Pokémon natures, egg diminishing returns,
adventure diary, and boxed Pokémon expeditions (100% compatible with macOS state.json)."""
from __future__ import annotations

import random
import time
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .l10n import L

# MARK: - 8 Behavior Archetypes

ARCHETYPE_PARAMS: Dict[str, Tuple[float, float, float]] = {
    # archetype: (speed_multiplier, walk_weight, idle_weight) — remainder is sleep_weight
    "timid": (1.08, 0.58, 0.30),
    "lonely": (0.96, 0.56, 0.24),
    "jolly": (1.18, 0.72, 0.20),
    "playful": (1.12, 0.70, 0.20),
    "relaxed": (0.78, 0.44, 0.24),
    "hasty": (1.28, 0.76, 0.16),
    "cautious": (0.92, 0.50, 0.38),
    "carefree": (0.95, 0.58, 0.24),
}

# MARK: - Canonical 25 Pokémon Natures (same order & raw values as Swift PokemonNature)

NATURES_LIST: Tuple[Tuple[str, str, str, str], ...] = (
    # (id, name_ko, name_en, archetype)
    ("hardy", "노력", "Hardy", "cautious"),
    ("lonely", "외로움", "Lonely", "lonely"),
    ("brave", "용감", "Brave", "jolly"),
    ("adamant", "고집", "Adamant", "hasty"),
    ("naughty", "개구쟁이", "Naughty", "playful"),
    ("bold", "대담", "Bold", "carefree"),
    ("docile", "온순", "Docile", "lonely"),
    ("relaxed", "무사태평", "Relaxed", "relaxed"),
    ("impish", "장난꾸러기", "Impish", "playful"),
    ("lax", "촐랑", "Lax", "hasty"),
    ("timid", "겁쟁이", "Timid", "timid"),
    ("hasty", "성급", "Hasty", "hasty"),
    ("serious", "성실", "Serious", "cautious"),
    ("jolly", "명랑", "Jolly", "jolly"),
    ("naive", "천진난만", "Naive", "jolly"),
    ("modest", "조심", "Modest", "cautious"),
    ("mild", "의젓", "Mild", "relaxed"),
    ("quiet", "냉정", "Quiet", "relaxed"),
    ("bashful", "수줍음", "Bashful", "timid"),
    ("rash", "덜렁", "Rash", "playful"),
    ("calm", "차분", "Calm", "relaxed"),
    ("gentle", "얌전", "Gentle", "lonely"),
    ("sassy", "건방", "Sassy", "carefree"),
    ("careful", "신중", "Careful", "cautious"),
    ("quirky", "변덕", "Quirky", "playful"),
)

NATURE_BY_ID: Dict[str, Tuple[str, str, str, str]] = {n[0]: n for n in NATURES_LIST}


def nature_display_name(nature_id: str) -> str:
    n = NATURE_BY_ID.get(nature_id, NATURES_LIST[0])
    return L(n[1], n[2])


def nature_name_ko(nature_id: str) -> str:
    return NATURE_BY_ID.get(nature_id, NATURES_LIST[0])[1]


def nature_name_en(nature_id: str) -> str:
    return NATURE_BY_ID.get(nature_id, NATURES_LIST[0])[2]


def nature_archetype(nature_id: str) -> str:
    return NATURE_BY_ID.get(nature_id, NATURES_LIST[0])[3]


def deterministic_nature(id_str: str) -> str:
    """DJB2 hash identical to Swift PokemonNature.deterministic(from:)."""
    h = 5381
    for b in id_str.encode("utf-8"):
        h = (((h << 5) + h) + b) & 0xFFFFFFFFFFFFFFFF
    return NATURES_LIST[h % len(NATURES_LIST)][0]


def random_nature() -> str:
    return random.choice(NATURES_LIST)[0]


# MARK: - Egg Hatching Daily Token Diminishing Returns

EGG_TOKEN_BRACKETS: Tuple[Tuple[int, float], ...] = (
    (50_000_000, 1.0),
    (100_000_000, 0.7),
    (300_000_000, 0.3),
    (10**18, 0.1),
)


def effective_egg_tokens(prev_applied_today: int, delta: int) -> float:
    if delta <= 0:
        return 0.0
    remaining = int(delta)
    cursor = max(0, int(prev_applied_today))
    effective = 0.0
    for limit, rate in EGG_TOKEN_BRACKETS:
        if remaining <= 0:
            break
        if cursor >= limit:
            continue
        room = limit - cursor
        take = min(remaining, room)
        effective += float(take) * rate
        cursor += take
        remaining -= take
    return effective


def current_egg_rate_percent(applied_today: int) -> int:
    for limit, rate in EGG_TOKEN_BRACKETS:
        if applied_today < limit:
            return int(round(rate * 100.0))
    return 10


# MARK: - Persistent Adventure Diary


@dataclass
class DiaryEntry:
    id: str
    icon: str
    message_ko: str
    message_en: str
    timestamp: float

    @property
    def display_message(self) -> str:
        return L(self.message_ko, self.message_en)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "icon": self.icon,
            "messageKo": self.message_ko,
            "messageEn": self.message_en,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "DiaryEntry":
        return cls(
            id=str(d.get("id") or uuid.uuid4()),
            icon=str(d.get("icon", "📖")),
            message_ko=str(d.get("messageKo", "")),
            message_en=str(d.get("messageEn", "")),
            timestamp=float(d.get("timestamp", time.time())),
        )


# MARK: - Boxed Pokémon Expeditions


@dataclass(frozen=True)
class ExpeditionDestination:
    id: str
    icon: str
    sprite_slug: str
    name_ko: str
    name_en: str
    desc_ko: str
    desc_en: str
    duration_seconds: float
    min_coins: int
    max_coins: int
    egg_ep_bonus: float
    item_drop_chance: float
    possible_evo_items: Tuple[str, ...]
    rare_candy_chance: float

    @property
    def display_name(self) -> str:
        return L(self.name_ko, self.name_en)

    @property
    def display_desc(self) -> str:
        return L(self.desc_ko, self.desc_en)

    @property
    def duration_label(self) -> str:
        hrs = int(self.duration_seconds // 3600)
        return L(f"{hrs}시간", f"{hrs}h")


EXPEDITION_DESTINATIONS: Tuple[ExpeditionDestination, ...] = (
    ExpeditionDestination(
        "viridian_forest", "🌲", "miracle-seed", "상록숲", "Viridian Forest",
        "가볍게 다녀오는 숲속 산책 · 코인 & 리프/태양의돌",
        "Quick forest stroll · Coins & Leaf/Sun Stone chance",
        3600.0, 25, 45, 1500.0, 0.22,
        ("leaf-stone", "sun-stone", "sweet-apple", "tart-apple"), 0.12,
    ),
    ExpeditionDestination(
        "mt_moon", "🌙", "moon-stone", "달맞이산", "Mt. Moon",
        "신비한 돌이 잠든 동굴 · 코인 & 달/빛의돌",
        "Mysterious moonlit cave · Coins & Moon/Shiny Stone",
        7200.0, 50, 85, 3500.0, 0.35,
        ("moon-stone", "shiny-stone", "oval-stone", "water-stone"), 0.18,
    ),
    ExpeditionDestination(
        "power_plant", "⚡", "magnet", "무인발전소", "Power Plant",
        "전기가 흐르는 폐발전소 · 코인 & 천둥의돌/연결의 끈",
        "Abandoned power plant · Coins & Thunder Stone / Linking Cord",
        10800.0, 80, 130, 5500.0, 0.45,
        ("thunder-stone", "fire-stone", "linking-cord", "metal-alloy"), 0.25,
    ),
    ExpeditionDestination(
        "cerulean_cave", "💎", "star-piece", "블루시티 동굴", "Cerulean Cave",
        "강한 포켓몬의 비경 · 높은 코인 & 진화 도구/이상한사탕",
        "Deep hidden cavern · Big coins & Evo Item / Rare Candy",
        14400.0, 120, 185, 8500.0, 0.60,
        ("dawn-stone", "dusk-stone", "ice-stone", "linking-cord", "prism-scale"), 0.35,
    ),
    ExpeditionDestination(
        "distortion_world", "🌌", "griseous-orb", "깨어진 세계", "Distortion World",
        "시공이 뒤틀린 원정 · 대량 코인 & 희귀 진화 도구",
        "Long rift expedition · Huge coins & rare Evo Items",
        21600.0, 185, 270, 13000.0, 0.80,
        ("auspicious-armor", "malicious-armor", "black-augurite", "peat-block", "cracked-pot", "unremarkable-teacup", "linking-cord"),
        0.45,
    ),
)

EXPEDITION_BY_ID: Dict[str, ExpeditionDestination] = {d.id: d for d in EXPEDITION_DESTINATIONS}


@dataclass
class ActiveExpedition:
    id: str
    destination_id: str
    pokemon_ids: List[str]
    started_at: float
    ends_at: float

    @property
    def destination(self) -> Optional[ExpeditionDestination]:
        return EXPEDITION_BY_ID.get(self.destination_id)

    def progress(self, now: Optional[float] = None) -> float:
        t = time.time() if now is None else now
        total = max(self.ends_at - self.started_at, 1.0)
        return min(max((t - self.started_at) / total, 0.0), 1.0)

    def is_complete(self, now: Optional[float] = None) -> bool:
        t = time.time() if now is None else now
        return t >= self.ends_at

    def remaining_seconds(self, now: Optional[float] = None) -> float:
        t = time.time() if now is None else now
        return max(0.0, self.ends_at - t)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "destinationId": self.destination_id,
            "pokemonIds": list(self.pokemon_ids),
            "startedAt": self.started_at,
            "endsAt": self.ends_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ActiveExpedition":
        return cls(
            id=str(d.get("id") or uuid.uuid4()),
            destination_id=str(d.get("destinationId", "viridian_forest")),
            pokemon_ids=[str(x) for x in d.get("pokemonIds", [])],
            started_at=float(d.get("startedAt", time.time())),
            ends_at=float(d.get("endsAt", time.time())),
        )


@dataclass
class ExpeditionClaimResult:
    destination: ExpeditionDestination
    coins_earned: int
    egg_ep_bonus: float
    rare_candy_earned: bool
    evo_item_id_earned: Optional[str]
    participant_names: List[str]


@dataclass
class PendingEgg:
    id: str
    created_at: float
    shiny_boosted: bool = False
    rare_boosted: bool = False
    stored_ep: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "createdAt": self.created_at,
            "shinyBoosted": self.shiny_boosted,
            "rareBoosted": self.rare_boosted,
            "storedEP": self.stored_ep,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PendingEgg":
        return cls(
            id=str(d.get("id") or uuid.uuid4()),
            created_at=float(d.get("createdAt", time.time())),
            shiny_boosted=bool(d.get("shinyBoosted", False)),
            rare_boosted=bool(d.get("rareBoosted", False)),
            stored_ep=float(d.get("storedEP", 0.0)),
        )
