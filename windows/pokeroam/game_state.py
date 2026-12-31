"""Persistent game state & time + token acceleration engine (macOS state.json compatible)."""
from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

from .minigames import load_stats, load_settings
from .catalog import (
    ALL_EVO_ITEMS,
    DUPLICATE_HATCH_COIN_BONUS,
    EVO_ITEM_BY_ID,
    GENDER_SYMBOL,
    KEY_ITEMS,
    RELEASE_COIN_REFUND,
    EvoShopItemDef,
    PokemonCatalog,
    PokemonEvolution,
    PokemonSpecialForm,
    PokemonSpecies,
)
from .friend_sync import (
    AppVersionInfo,
    FriendEntry,
    FriendProfile,
    FriendRoamingPet,
    FriendShareConfig,
    FriendSyncService,
    MAX_ROAMING,
    encode_box,
    VisitingGuest,
    fetch_remote_version,
    is_remote_newer,
    load_local_version,
    extract_friend_code,
    normalized_source,
)
from .form_change import FormChangeMixin
from .fusion import FusionMixin
from .l10n import L, is_english, set_language
from .trades import TradeMixin, looks
from .living_desktop import (
    EXPEDITION_BY_ID,
    EXPEDITION_TYPE_ITEM_BONUS,
    ActiveExpedition,
    DiaryEntry,
    ExpeditionClaimResult,
    PendingEgg,
    deterministic_nature,
    expedition_coin_multiplier,
    nature_display_name,
    nature_name_en,
    nature_name_ko,
    random_nature,
)

# Apple NSDate reference epoch (2001-01-01 00:00:00 UTC) for cross-compatibility with macOS state.json
APPLE_EPOCH_OFFSET = 978307200.0


class ProgressionConfig:
    EGG_TARGET_EP: float = 120_000.0
    EP_PER_HOUR: float = 1_200.0
    EP_PER_MILLION_TOKENS: float = 450.0
    COINS_PER_HOUR: float = 0.5
    COINS_PER_MILLION_TOKENS: float = 0.35
    HATCH_COIN_BONUS: int = 15
    SHINY_HATCH_COIN_BONUS: int = 60
    EVOLUTION_COIN_BONUS: int = 25
    # A whole Egg bought like this costs 1,000 coins, more than any Pokémon from it brings back
    ROTO_HATCH_SHARE: float = 0.1
    ROTO_HATCHES_PER_DAY: int = 3
    # The second and the third expedition team
    EXPLORER_KIT_PRICES: Tuple[int, ...] = (3000, 8000)
    MAX_OFFLINE_CATCHUP_HOURS: float = 16.0
    FRIENDSHIP_PER_HOUR: float = 2.0
    FRIENDSHIP_PER_PETTING: float = 2.0
    FRIENDSHIP_PER_RARE_CANDY: float = 15.0


@dataclass
class ItemInventory:
    mega_stones: int = 0
    max_soups: int = 0
    rare_candies: int = 0
    everstones: int = 0
    shiny_charms: int = 0
    evo_items: Dict[str, int] = field(default_factory=dict)

    def count(self, item_id: str) -> int:
        return int(self.evo_items.get(item_id, 0))

    def to_dict(self) -> dict:
        return {
            "megaStones": self.mega_stones,
            "maxSoups": self.max_soups,
            "rareCandies": self.rare_candies,
            "everstones": self.everstones,
            "shinyCharms": min(max(self.shiny_charms, 0), 4),
            "evoItems": {k: v for k, v in self.evo_items.items() if v > 0},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ItemInventory":
        raw_evos = d.get("evoItems") or {}
        evo_items = {str(k): int(v) for k, v in raw_evos.items() if int(v) > 0}
        return cls(
            mega_stones=int(d.get("megaStones", 0)),
            max_soups=int(d.get("maxSoups", 0)),
            rare_candies=int(d.get("rareCandies", 0)),
            everstones=int(d.get("everstones", 0)),
            shiny_charms=min(max(int(d.get("shinyCharms", 0)), 0), 4),
            evo_items=evo_items,
        )


@dataclass(frozen=True)
class ShopItemDef:
    item_id: str
    icon: str
    name_ko: str
    desc_ko: str
    price: int
    name_en: str = ""
    desc_en: str = ""

    @property
    def display_name(self) -> str:
        return self.name_en if (is_english() and self.name_en) else self.name_ko

    @property
    def display_desc(self) -> str:
        return self.desc_en if (is_english() and self.desc_en) else self.desc_ko


EXPLORER_KIT = "explorer-kit"

SHOP_ITEMS: Tuple[ShopItemDef, ...] = (
    ShopItemDef("megaStone", "💎", "메가스톤", "메가진화 가능한 포켓몬의 원하는 갈래(X/Y/Z 등) 1개 영구 해금", 700, "Mega Stone", "Permanently unlocks 1 Mega Evolution branch (X/Y/Z, etc.)"),
    ShopItemDef("maxSoup", "🍲", "다이수프", "거다이맥스 가능한 포켓몬의 거다이맥스 폼을 영구 해금", 800, "Max Soup", "Permanently unlocks Gigantamax form for eligible Pokémon"),
    ShopItemDef("rareCandy", "🍬", "이상한사탕", "선택한 포켓몬에게 +5레벨 분량 경험치 즉시 지급", 250, "Rare Candy", "Instantly grants +5 levels of XP & +15 Friendship"),
    ShopItemDef("everstone", "🪨", "변함없는돌", "지니게 하면 진화 레벨을 넘겨도 현재 모습 유지 (해제 시 회수)", 300, "Everstone", "Prevents evolution while held (reusable when removed)"),
    ShopItemDef("rotoHatch", "🥚", "알부화캡슐토이", "알 경험치 +10%, 하루 3개까지", 100, "Roto Hatch", "+10% Egg progress, up to 3 a day"),
    ShopItemDef("shinyCharm", "✨", "빛나는 부적", "영구 패시브 (최대 4중첩): 모든 알의 이로치 확률 상승 (1/256 → 1/128 → 1/64 → 1/32 → 1/16)", 1200, "Shiny Charm", "Permanent passive (up to 4x): boosts Shiny odds for all Eggs (1/256 → 1/16)"),
    ShopItemDef("rareEggCharm", "🥚", "레어 알 부스터", "다음 알 1개에서 레어 이상 확정 (전설/환상 확률 4배)", 500, "Rare Egg Booster", "Guarantees Rare+ from your next Egg (4x Legendary odds)"),
    ShopItemDef("explorerKit", "🎒", "탐험세트", "영구: 탐험을 동시에 1팀 더 (최대 3팀)", ProgressionConfig.EXPLORER_KIT_PRICES[0], "Explorer Kit", "Permanent: 1 more expedition at a time (up to 3)"),
)


def _now_apple_ts() -> float:
    return time.time() - APPLE_EPOCH_OFFSET


def get_app_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        d = Path(base) / "PokeRoam"
    elif sys.platform == "darwin":
        d = Path.home() / "Library" / "Application Support" / "PokeRoam"
    else:
        d = Path.home() / ".local" / "share" / "PokeRoam"
    d.mkdir(parents=True, exist_ok=True)
    return d


PUBLISH_DELAY = 2.0  # seconds. Several changes in a row go up together.
PUBLISH_RETRY = 60.0


@dataclass
class OwnedPokemon:
    id: str
    species_id: int
    is_shiny: bool
    hatched_at: float
    growth_ep: float
    is_roaming: bool
    unlocked_form_ids: List[str] = field(default_factory=list)
    active_form_id: Optional[str] = None
    is_holding_everstone: bool = False
    gender: Optional[str] = None
    nature: Optional[str] = None
    friendship: float = 0.0
    steps_walked: int = 0
    mastery_reward_claimed: bool = False
    fused_partner_id: Optional[str] = None  # The Pokémon it is fused with, which stays in `owned` too

    def __post_init__(self) -> None:
        if self.gender is None:
            sp = PokemonCatalog.shared().species(self.species_id)
            self.gender = sp.roll_gender() if sp else "genderless"
        if not self.nature:
            self.nature = random_nature()

    @property
    def nature_display(self) -> str:
        return nature_display_name(self.nature or "hardy")

    @property
    def gender_symbol(self) -> str:
        return GENDER_SYMBOL.get(self.gender or "genderless", "")

    @property
    def active_special_form(self) -> Optional[PokemonSpecialForm]:
        if not self.active_form_id:
            return None
        sp = PokemonCatalog.shared().species(self.species_id)
        return sp.special_form(self.active_form_id) if sp else None

    @property
    def display_name_ko(self) -> str:
        form = self.active_special_form
        if form:
            return form.name_ko
        sp = PokemonCatalog.shared().species(self.species_id)
        return sp.name_ko if sp else "포켓몬"

    @property
    def display_name(self) -> str:
        sp = PokemonCatalog.shared().species(self.species_id)
        if sp:
            form = self.active_special_form
            if form:
                return form.display_name(sp)
            return sp.display_name
        return L("포켓몬", "Pokémon")

    @property
    def max_growth_ep(self) -> float:
        return PokemonCatalog.shared().line_max_growth_ep(self.species_id)

    @property
    def level(self) -> int:
        ratio = min(max(self.growth_ep / self.max_growth_ep, 0.0), 1.0)
        return max(1, min(100, 1 + int(math.floor(ratio * 99.0))))

    @property
    def level_progress(self) -> float:
        if self.level >= 100:
            return 1.0
        exact = min(max(self.growth_ep / self.max_growth_ep, 0.0), 1.0) * 99.0
        return min(max(exact - math.floor(exact), 0.0), 1.0)

    @property
    def auto_evolution_display(self) -> Optional[Tuple[float, str, str]]:
        """Returns (progress 0..1, label, kind) for primary auto-evolution (level/walk/friendship)."""
        cat = PokemonCatalog.shared()
        sp = cat.species(self.species_id)
        if sp is None:
            return None
        autos = sp.eligible_auto_evolutions(self.gender or "genderless")
        if not autos:
            return None

        lvl_evo = next((e for e in autos if e.kind == "level" and e.level is not None), None)
        if lvl_evo is not None and lvl_evo.level is not None:
            ep_needed = cat.ep_threshold(sp.id, lvl_evo.level)
            prog = min(max(self.growth_ep / ep_needed, 0.0), 1.0) if ep_needed > 0 else 1.0
            tod = ""
            if lvl_evo.time_of_day == "day":
                tod = L("낮 ", "Day ")
            elif lvl_evo.time_of_day == "night":
                tod = L("밤 ", "Night ")
            return prog, L(f"{tod}Lv.{lvl_evo.level} 진화", f"{tod}Lv.{lvl_evo.level} Evo"), "level"

        walk_evo = next((e for e in autos if e.kind == "walk"), None)
        if walk_evo is not None:
            req = walk_evo.steps or 1000
            prog = min(max(float(self.steps_walked) / float(req), 0.0), 1.0)
            return prog, L(f"산책 {min(self.steps_walked, req)}/{req}", f"Walk {min(self.steps_walked, req)}/{req}"), "walk"

        fr_evo = next((e for e in autos if e.kind == "friendship"), None)
        if fr_evo is not None:
            prog = min(max(self.friendship / 100.0, 0.0), 1.0)
            return prog, L(f"♥ 친밀 {int(self.friendship)}%", f"♥ Bond {int(self.friendship)}%"), "friendship"

        return None

    @property
    def is_mastered(self) -> bool:
        sp = PokemonCatalog.shared().species(self.species_id)
        if sp is None:
            return False
        return (not sp.has_any_evolution(self.gender or "genderless")) and (
            self.growth_ep >= self.max_growth_ep
        )

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "speciesId": self.species_id,
            "isShiny": self.is_shiny,
            "hatchedAt": self.hatched_at,
            "growthEP": self.growth_ep,
            "isRoaming": self.is_roaming,
            "unlockedFormIds": list(self.unlocked_form_ids),
            "isHoldingEverstone": self.is_holding_everstone,
            "gender": self.gender or "genderless",
            "nature": self.nature or deterministic_nature(self.id),
            "friendship": self.friendship,
            "stepsWalked": self.steps_walked,
            "masteryRewardClaimed": self.mastery_reward_claimed,
        }
        if self.active_form_id is not None:
            d["activeFormId"] = self.active_form_id
        if self.fused_partner_id is not None:
            d["fusedPartnerId"] = self.fused_partner_id
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "OwnedPokemon":
        pid = str(d["id"])
        return cls(
            id=pid,
            species_id=int(d["speciesId"]),
            is_shiny=bool(d.get("isShiny", False)),
            hatched_at=float(d.get("hatchedAt", _now_apple_ts())),
            growth_ep=float(d.get("growthEP", 0.0)),
            is_roaming=bool(d.get("isRoaming", True)),
            unlocked_form_ids=[str(x) for x in d.get("unlockedFormIds", [])],
            active_form_id=d.get("activeFormId"),
            is_holding_everstone=bool(d.get("isHoldingEverstone", False)),
            gender=d.get("gender"),
            nature=d.get("nature") or deterministic_nature(pid),
            friendship=float(d.get("friendship", 0.0)),
            steps_walked=int(d.get("stepsWalked", 0)),
            mastery_reward_claimed=bool(d.get("masteryRewardClaimed", False)),
            fused_partner_id=str(d["fusedPartnerId"]) if d.get("fusedPartnerId") else None,
        )


@dataclass
class EggState:
    current_ep: float = 0.0
    target_ep: float = ProgressionConfig.EGG_TARGET_EP
    time_contributed_ep: float = 0.0
    token_contributed_ep: float = 0.0
    started_at: float = field(default_factory=_now_apple_ts)

    @property
    def progress(self) -> float:
        if self.target_ep <= 0:
            return 0.0
        return min(max(self.current_ep / self.target_ep, 0.0), 1.0)

    def to_dict(self) -> dict:
        return {
            "currentEP": self.current_ep,
            "targetEP": self.target_ep,
            "timeContributedEP": self.time_contributed_ep,
            "tokenContributedEP": self.token_contributed_ep,
            "startedAt": self.started_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "EggState":
        return cls(
            current_ep=float(d.get("currentEP", 0.0)),
            target_ep=float(d.get("targetEP", ProgressionConfig.EGG_TARGET_EP)),
            time_contributed_ep=float(d.get("timeContributedEP", 0.0)),
            token_contributed_ep=float(d.get("tokenContributedEP", 0.0)),
            started_at=float(d.get("startedAt", _now_apple_ts())),
        )


# How the Party tab lists my Pokémon
OWNED_SORTS = ("generation", "level", "newest")


@dataclass
class AppSettings:
    sprite_scale: float = 2.0
    walk_speed: float = 1.0
    max_roaming_count: int = 6
    mouse_reaction_enabled: bool = True
    # Saved as "paceMultiplier" up to 2.0.0, when everyone could change it. The old value is not read, so all start at 1x.
    growth_pace: float = 1.0
    is_hidden_by_boss_key: bool = False
    show_across_all_screens: bool = False
    show_name_labels_on_hover: bool = True
    always_on_top: bool = False
    language: str = "system"
    manual_hatch_and_evo: bool = True
    # Shared macOS and Windows settings, including disabled event names.
    mini_games: dict = field(default_factory=dict)
    auto_update: bool = False
    # The version the app last restarted for on its own. Empty once that version runs.
    auto_updated_to: str = ""
    owned_sort: str = OWNED_SORTS[0]

    def to_dict(self) -> dict:
        return {
            "spriteScale": self.sprite_scale,
            "walkSpeed": self.walk_speed,
            "maxRoamingCount": self.max_roaming_count,
            "mouseReactionEnabled": self.mouse_reaction_enabled,
            "growthPace": self.growth_pace,
            "isHiddenByBossKey": self.is_hidden_by_boss_key,
            "showAcrossAllScreens": self.show_across_all_screens,
            "showNameLabelsOnHover": self.show_name_labels_on_hover,
            "alwaysOnTop": self.always_on_top,
            "language": self.language,
            "manualHatchAndEvo": self.manual_hatch_and_evo,
            "miniGames": self.mini_games,
            "autoUpdate": self.auto_update,
            "autoUpdatedTo": self.auto_updated_to,
            "ownedSort": self.owned_sort,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "AppSettings":
        return cls(
            sprite_scale=float(d.get("spriteScale", 2.0)),
            walk_speed=float(d.get("walkSpeed", 1.0)),
            max_roaming_count=int(d.get("maxRoamingCount", 6)),
            mouse_reaction_enabled=bool(d.get("mouseReactionEnabled", True)),
            growth_pace=float(d.get("growthPace", 1.0)),
            is_hidden_by_boss_key=bool(d.get("isHiddenByBossKey", False)),
            show_across_all_screens=bool(d.get("showAcrossAllScreens", False)),
            show_name_labels_on_hover=bool(d.get("showNameLabelsOnHover", True)),
            always_on_top=bool(d.get("alwaysOnTop", False)),
            language=str(d.get("language", "system")),
            manual_hatch_and_evo=bool(d.get("manualHatchAndEvo", True)),
            mini_games=load_settings(d.get("miniGames")),
            auto_update=bool(d.get("autoUpdate", False)),
            auto_updated_to=str(d.get("autoUpdatedTo", "")),
            owned_sort=d.get("ownedSort") if d.get("ownedSort") in OWNED_SORTS else OWNED_SORTS[0],
        )


@dataclass
class TokenBaseline:
    day_key: str = ""
    claude_code_today: int = 0
    antigravity_today: int = 0
    codex_today: int = 0
    gemini_cli_today: int = 0
    opencode_today: int = 0
    cursor_today: int = 0
    initialized: bool = False

    def to_dict(self) -> dict:
        return {
            "dayKey": self.day_key,
            "claudeCodeToday": self.claude_code_today,
            "antigravityToday": self.antigravity_today,
            "codexToday": self.codex_today,
            "geminiCliToday": self.gemini_cli_today,
            "openCodeToday": self.opencode_today,
            "cursorToday": self.cursor_today,
            "initialized": self.initialized,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TokenBaseline":
        return cls(
            day_key=str(d.get("dayKey", "")),
            claude_code_today=int(d.get("claudeCodeToday", 0)),
            antigravity_today=int(d.get("antigravityToday", 0)),
            codex_today=int(d.get("codexToday", 0)),
            gemini_cli_today=int(d.get("geminiCliToday", 0)),
            opencode_today=int(d.get("openCodeToday", 0)),
            cursor_today=int(d.get("cursorToday", 0)),
            initialized=bool(d.get("initialized", False)),
        )


@dataclass
class RecentEvent:
    message: str
    timestamp: float


class GameStore(TradeMixin, FusionMixin, FormChangeMixin):
    def __init__(self, save_path: Optional[Path] = None) -> None:
        self.save_path: Path = save_path or (get_app_data_dir() / "state.json")
        self.owned: List[OwnedPokemon] = []
        self.discovered_species_ids: Set[int] = set()
        self.seen_species_ids: Set[int] = set()
        self.discovered_shiny_ids: Set[int] = set()
        self.egg: EggState = EggState()
        self.settings: AppSettings = AppSettings()
        self.token_baseline: TokenBaseline = TokenBaseline()
        self.total_time_seconds: float = 0.0
        self.total_tokens_tracked: int = 0
        self.last_tick_ts: float = _now_apple_ts()
        self.coins: int = 0
        self.total_coins_earned: int = 0
        self.coin_remainder: float = 0.0
        self.inventory: ItemInventory = ItemInventory()
        self.next_egg_shiny_boost: bool = False
        self.next_egg_rare_boost: bool = False
        # How many were used on this day
        self.roto_hatch_day: str = ""
        self.roto_hatch_count: int = 0
        self.friend_share: FriendShareConfig = FriendShareConfig()
        self.friends: List[FriendEntry] = []
        self.diary: List[DiaryEntry] = []
        self.active_expedition: Optional[ActiveExpedition] = None
        # The teams after the first. An older version still knows the first one.
        self.more_expeditions: List[ActiveExpedition] = []
        self.last_expedition_reward: Optional[ExpeditionClaimResult] = None
        self.pending_eggs: List[PendingEgg] = []
        self.on_ceremony: Optional[Callable[[dict], None]] = None
        self.on_new_version: Optional[Callable[[], None]] = None
        self._last_social_diary_ts: float = 0.0
        self.friend_sync: FriendSyncService = FriendSyncService(self.save_path.parent)
        self.is_publishing_profile: bool = False
        self.is_refreshing_friends: bool = False
        self.friend_status_message: Optional[str] = None
        self.is_cloud_syncing: bool = False
        self.cloud_sync_message: Optional[str] = None
        self.local_app_version: str = load_local_version().version
        self.available_update: Optional[AppVersionInfo] = None
        self._profile_sync_queued: bool = False
        self._abandoned_left: List[Tuple[str, str]] = []  # Still to try in this round
        self._last_published_sig: str = ""
        self._uploading_sig: str = ""
        self._publish_ticket = 0
        self._party_looks: Optional[list] = None
        self._last_friends_refresh = 0.0
        # Runs a function on the main thread after some seconds. Set by the app; without it, only the regular check uploads.
        self.call_later: Optional[Callable[[float, Callable[[], None]], None]] = None
        self.max_visiting_guests: int = 3

        # Shared daily reward counter and per-game records
        self.mini_game_stats: dict = {}
        self._init_trades()

        self.today_claude_tokens: int = 0
        self.today_antigravity_tokens: int = 0
        self.today_codex_tokens: int = 0
        self.today_gemini_cli_tokens: int = 0
        self.today_opencode_tokens: int = 0
        self.today_cursor_tokens: int = 0
        self.last_token_scan_ts: Optional[float] = None
        self.recent_events: List[RecentEvent] = []

        # Callbacks
        self.main_thread_invoke: Callable[[Callable[[], None]], None] = lambda fn: fn()
        self.on_state_changed: Optional[Callable[[], None]] = None
        self.on_pokemon_hatched: Optional[Callable[[OwnedPokemon, PokemonSpecies], None]] = None
        self.on_pokemon_evolved: Optional[
            Callable[[OwnedPokemon, PokemonSpecies, PokemonSpecies], None]
        ] = None
        self.on_pokemon_transformed: Optional[
            Callable[[OwnedPokemon, PokemonSpecialForm], None]
        ] = None
        self.on_guest_visited: Optional[Callable[[VisitingGuest], None]] = None
        self.on_tokens_gained: Optional[Callable[[int], None]] = None
        self.on_overlay_config_changed: Optional[Callable[[], None]] = None

        self._load_or_initialize()
        self._watch_party()

    def _load_or_initialize(self) -> None:
        if self.save_path.is_file():
            try:
                with open(self.save_path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                self.owned = [OwnedPokemon.from_dict(x) for x in d.get("owned", [])]
                self.discovered_species_ids = {int(x) for x in d.get("discoveredSpeciesIds", [])}
                self.seen_species_ids = {int(x) for x in d.get("seenSpeciesIds", [])}
                self.discovered_shiny_ids = {int(x) for x in d.get("discoveredShinyIds", [])}
                self.egg = EggState.from_dict(d.get("egg", {}))
                self.settings = AppSettings.from_dict(d.get("settings", {}))
                self.token_baseline = TokenBaseline.from_dict(d.get("tokenBaseline", {}))
                self.total_time_seconds = float(d.get("totalTimeSeconds", 0.0))
                self.total_tokens_tracked = int(d.get("totalTokensTracked", 0))
                self.last_tick_ts = float(d.get("lastTickDate", _now_apple_ts()))
                self.coins = int(d.get("coins", 0))
                self.total_coins_earned = int(d.get("totalCoinsEarned", 0))
                self.coin_remainder = float(d.get("coinRemainder", 0.0))
                self.inventory = ItemInventory.from_dict(d.get("inventory", {}))
                self.next_egg_shiny_boost = bool(d.get("nextEggShinyBoost", False))
                self.next_egg_rare_boost = bool(d.get("nextEggRareBoost", False))
                self.roto_hatch_day = str(d.get("rotoHatchDay", ""))
                self.roto_hatch_count = int(d.get("rotoHatchCount", 0))
                self.friend_share = FriendShareConfig.from_dict(d.get("friendShare") or {})
                self.friends = [FriendEntry.from_dict(x) for x in d.get("friends", [])]
                self.diary = [DiaryEntry.from_dict(x) for x in d.get("diary", [])]
                raw_exp = d.get("activeExpedition")
                self.active_expedition = ActiveExpedition.from_dict(raw_exp) if isinstance(raw_exp, dict) else None
                self._load_more_expeditions(d.get("moreExpeditions"))
                self.pending_eggs = [PendingEgg.from_dict(x) for x in d.get("pendingEggs", [])]
                self.mini_game_stats = load_stats(d.get("miniGameStats"))
                self._load_trades(d.get("trades"))
                self._repair_fusions()
                for f in self.friends:
                    if f.cached_profile:
                        for rpet in f.cached_profile.roaming:
                            self.seen_species_ids.add(rpet.species_id)
                if self.total_coins_earned == 0 and self.total_tokens_tracked > 0:
                    retro = int(
                        (self.total_tokens_tracked / 1_000_000.0)
                        * ProgressionConfig.COINS_PER_MILLION_TOKENS
                    )
                    self.coins += retro
                    self.total_coins_earned += retro
                if self.next_egg_shiny_boost:
                    self.inventory.shiny_charms = max(self.inventory.shiny_charms, 1)
                    self.next_egg_shiny_boost = False
                set_language(self.settings.language)
                return
            except Exception:
                pass

        set_language(self.settings.language)
        # Fresh start: hatch 1 welcome starter immediately
        sp, is_shiny, _is_dup = PokemonCatalog.shared().roll_random_hatch()
        starter = OwnedPokemon(
            id=str(uuid.uuid4()).upper(),
            species_id=sp.id,
            is_shiny=is_shiny,
            hatched_at=_now_apple_ts(),
            growth_ep=0.0,
            is_roaming=True,
        )
        self.owned = [starter]
        self.discovered_species_ids = {sp.id}
        self.discovered_shiny_ids = {sp.id} if is_shiny else set()
        self.egg = EggState()
        self.last_tick_ts = _now_apple_ts()
        self.push_event(L(
            f"첫 파트너 {sp.name_ko}{' ✨(이로치!)' if is_shiny else ''}가 합류했어요!",
            f"Your starter {sp.name_en}{' ✨(Shiny!)' if is_shiny else ''} joined!",
        ))
        self.save_now()

    @property
    def roaming_pokemon(self) -> List[OwnedPokemon]:
        return [p for p in self.owned if p.is_roaming]

    @property
    def today_total_tokens(self) -> int:
        return (
            self.today_claude_tokens
            + self.today_antigravity_tokens
            + self.today_codex_tokens
            + self.today_gemini_cli_tokens
            + self.today_opencode_tokens
            + self.today_cursor_tokens
        )

    def apply_time_tick(self, now_apple_ts: Optional[float] = None) -> None:
        now_ts = _now_apple_ts() if now_apple_ts is None else now_apple_ts
        elapsed = now_ts - self.last_tick_ts
        if elapsed <= 0:
            return
        self.last_tick_ts = now_ts

        capped = min(elapsed, ProgressionConfig.MAX_OFFLINE_CATCHUP_HOURS * 3600.0)
        self.total_time_seconds += capped
        hours = capped / 3600.0
        ep = hours * ProgressionConfig.EP_PER_HOUR * self.settings.growth_pace
        self._earn_coins(hours * ProgressionConfig.COINS_PER_HOUR * self.settings.growth_pace)

        # Roaming Pokémon passively build friendship over time (+2/hr)
        fr_gain = hours * ProgressionConfig.FRIENDSHIP_PER_HOUR * self.settings.growth_pace
        if fr_gain > 0:
            for pet in self.owned:
                if pet.is_roaming and pet.friendship < 100.0:
                    pet.friendship = min(100.0, pet.friendship + fr_gain)
                    self._check_evolution(pet)

        if ep > 0:
            self._add_progress_ep(ep)

    def record_petting(self, pet_id: str) -> None:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None or pet.friendship >= 100.0:
            return
        pet.friendship = min(100.0, pet.friendship + ProgressionConfig.FRIENDSHIP_PER_PETTING)
        self._check_evolution(pet)
        self.save_now()
        self._emit_state_changed()

    def record_walk_steps(self, pet_id: str, steps: int) -> None:
        if steps <= 0:
            return
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None:
            return
        pet.steps_walked += steps
        self._check_evolution(pet)
        self.save_now()
        self._emit_state_changed()

    def apply_token_snapshot(
        self,
        day_key: str,
        claude_today: int,
        antigravity_today: int,
        codex_today: int = 0,
        gemini_cli_today: int = 0,
        opencode_today: int = 0,
        cursor_today: int = 0,
    ) -> None:
        self.today_claude_tokens = claude_today
        self.today_antigravity_tokens = antigravity_today
        self.today_codex_tokens = codex_today
        self.today_gemini_cli_tokens = gemini_cli_today
        self.today_opencode_tokens = opencode_today
        self.today_cursor_tokens = cursor_today
        self.last_token_scan_ts = time.time()

        if not self.token_baseline.initialized:
            self.token_baseline = TokenBaseline(
                day_key=day_key,
                claude_code_today=claude_today,
                antigravity_today=antigravity_today,
                codex_today=codex_today,
                gemini_cli_today=gemini_cli_today,
                opencode_today=opencode_today,
                cursor_today=cursor_today,
                initialized=True,
            )
            self.save_now()
            self._emit_state_changed()
            return

        same_day = self.token_baseline.day_key == day_key

        def _delta(cur: int, prev: int) -> int:
            return max(0, cur - prev) if same_day else max(0, cur)

        total_delta = (
            _delta(claude_today, self.token_baseline.claude_code_today)
            + _delta(antigravity_today, self.token_baseline.antigravity_today)
            + _delta(codex_today, self.token_baseline.codex_today)
            + _delta(gemini_cli_today, self.token_baseline.gemini_cli_today)
            + _delta(opencode_today, self.token_baseline.opencode_today)
            + _delta(cursor_today, self.token_baseline.cursor_today)
        )

        self.token_baseline.day_key = day_key
        self.token_baseline.claude_code_today = claude_today
        self.token_baseline.antigravity_today = antigravity_today
        self.token_baseline.codex_today = codex_today
        self.token_baseline.gemini_cli_today = gemini_cli_today
        self.token_baseline.opencode_today = opencode_today
        self.token_baseline.cursor_today = cursor_today
        if total_delta <= 0:
            self._emit_state_changed()
            return

        self.total_tokens_tracked += total_delta
        token_ep = (total_delta / 1_000_000.0) * ProgressionConfig.EP_PER_MILLION_TOKENS * self.settings.growth_pace
        self._earn_coins((float(total_delta) / 1_000_000.0) * ProgressionConfig.COINS_PER_MILLION_TOKENS)
        self._add_progress_ep(token_ep, from_tokens=True)
        if self.on_tokens_gained:
            self.on_tokens_gained(total_delta)

    def finish_minigame(self, key, record, coins, score, seconds, item):
        from .minigames import earned, today_base

        paid = 0
        if coins is not None:
            paid = max(0, int(coins))
            stats = self.mini_game_stats
            if key in ("berry", "race"):
                base = today_base(stats)
                stats.update(activeDayKey=date.today().isoformat(), activeCoinsToday=base+paid)
                paid = earned(base+paid) - earned(base)
            record["success"] = record.get("success", 0) + 1
            record["coins"] = record.get("coins", 0) + paid
            record["best"] = max(record.get("best", 0), score)
            record["reactionMsTotal"] = record.get("reactionMsTotal", 0) + max(seconds, 0)*1000
            if item == "rare-candy":
                self.inventory.rare_candies += 1
            elif item:
                self.inventory.evo_items[item] = self.inventory.count(item) + 1
            self._earn_coins(paid)
        self.save_now()
        self._emit_state_changed()
        return paid

    def _earn_coins(self, amount: float) -> None:
        if amount <= 0:
            return
        self.coin_remainder += amount
        whole = int(math.floor(self.coin_remainder))
        if whole > 0:
            self.coin_remainder -= whole
            self.coins += whole
            self.total_coins_earned += whole

    def _add_progress_ep(self, amount: float, from_tokens: bool = False, egg_only: bool = False) -> None:
        if not math.isfinite(amount) or amount <= 0:
            return
        remaining = amount
        # A new party member only shares EP earned after its hatch.
        while remaining > 0:
            needed = max(0.0, self.egg.target_ep - self.egg.current_ep)
            chunk = min(remaining, needed)
            self.egg.current_ep += chunk
            if from_tokens:
                self.egg.token_contributed_ep += chunk
            else:
                self.egg.time_contributed_ep += chunk
            if not egg_only:
                self._advance_party(chunk)
            remaining -= chunk
            if chunk < needed:
                break
            if self.settings.manual_hatch_and_evo:
                self._queue_pending_egg()
            else:
                self._hatch_egg()
        self.save_now()
        self._emit_state_changed()

    def _advance_party(self, party_total_ep: float) -> None:
        active = [p for p in self.owned if p.is_roaming and not p.is_mastered]
        open_slots = max(0, self.settings.max_roaming_count - len(self.roaming_pokemon))
        pending_bank = min(open_slots, len(self.pending_eggs))
        total_sharers = len(active) + pending_bank
        if total_sharers > 0 and party_total_ep > 0:
            share = 1.0 / math.sqrt(float(total_sharers))
            per_pet = party_total_ep * share
            for pet in active:
                pet.growth_ep += per_pet
                self._check_evolution(pet)
                self._check_lv100_mastery_reward(pet)
            for idx in range(pending_bank):
                self.pending_eggs[idx].stored_ep += per_pet

        for pet in self.owned:
            if not pet.mastery_reward_claimed and pet.level >= 100:
                self._check_lv100_mastery_reward(pet)

    def _queue_pending_egg(self) -> None:
        pe = PendingEgg(
            id=str(uuid.uuid4()).upper(),
            created_at=time.time(),
            shiny_boosted=self.next_egg_shiny_boost,
            rare_boosted=self.next_egg_rare_boost,
            stored_ep=0.0,
        )
        self.next_egg_shiny_boost = False
        self.next_egg_rare_boost = False
        self.pending_eggs.append(pe)
        self.egg = EggState()
        self.push_event(L(
            f"🥚 알 부화 준비 완료! 대시보드에서 직접 부화시켜 보세요! (대기 {len(self.pending_eggs)}개)",
            f"🥚 An Egg is ready to hatch! Click to watch it hatch! ({len(self.pending_eggs)} ready)",
        ))
        self.save_now()
        self._emit_state_changed()

    @property
    def current_shiny_odds_denominator(self) -> int:
        stacks = min(max(self.inventory.shiny_charms, 0), 4)
        return max(16, 256 >> stacks)

    def hatch_pending_egg(self) -> Optional[OwnedPokemon]:
        if not self.pending_eggs:
            return None
        pe = self.pending_eggs.pop(0)
        shiny_odds = min(16, self.current_shiny_odds_denominator) if pe.shiny_boosted else self.current_shiny_odds_denominator
        sp, is_shiny, is_dup = PokemonCatalog.shared().roll_random_hatch(
            shiny_odds=shiny_odds,
            rare_boost=pe.rare_boosted,
            discovered_ids=self.discovered_species_ids,
        )
        should_roam = len(self.roaming_pokemon) < self.settings.max_roaming_count
        pet = OwnedPokemon(
            id=str(uuid.uuid4()).upper(),
            species_id=sp.id,
            is_shiny=is_shiny,
            hatched_at=_now_apple_ts(),
            growth_ep=pe.stored_ep,
            is_roaming=should_roam,
        )
        insert_idx = 0 if not self.owned else 1
        self.owned.insert(insert_idx, pet)
        self.discovered_species_ids.add(sp.id)
        if is_shiny:
            self.discovered_shiny_ids.add(sp.id)

        base_bonus = (
            ProgressionConfig.SHINY_HATCH_COIN_BONUS
            if is_shiny
            else ProgressionConfig.HATCH_COIN_BONUS
        )
        dup_bonus = DUPLICATE_HATCH_COIN_BONUS.get(sp.rarity, 20) if is_dup else 0
        bonus = base_bonus + dup_bonus
        self._earn_coins(float(bonus))
        shiny_tag = L(" ✨이로치", " ✨Shiny") if is_shiny else ""
        dup_tag = L(" (중복 보너스)", " (Dup Bonus)") if is_dup else ""
        rarity_tag = (
            L(" 🌟전설!", " 🌟Legendary!")
            if sp.rarity == "legendary"
            else (L(" 💜에픽!", " 💜Epic!") if sp.rarity == "epic" else "")
        )
        self.push_event(L(
            f"알에서 {sp.name_ko}{shiny_tag} 부화!{rarity_tag}{dup_tag} (+🪙{bonus})",
            f"{sp.name_en}{shiny_tag} hatched!{rarity_tag}{dup_tag} (+🪙{bonus})",
        ))
        self.add_diary(
            "🥚",
            f"알에서 {sp.name_ko}({nature_name_ko(pet.nature or 'hardy')}){' ✨이로치' if is_shiny else ''}가 태어났어요!{f' (중복 +🪙{dup_bonus})' if is_dup else ''}",
            f"{sp.name_en} ({nature_name_en(pet.nature or 'hardy')}){' ✨Shiny' if is_shiny else ''} hatched!{f' (Dup +🪙{dup_bonus})' if is_dup else ''}",
        )
        if self.on_ceremony:
            self.on_ceremony({"kind": "hatch", "pet": pet, "species": sp, "coin_bonus": bonus})
        if self.on_pokemon_hatched:
            self.on_pokemon_hatched(pet, sp)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self.save_now()
        self._emit_state_changed()
        return pet

    def ready_auto_evolution(self, pet: OwnedPokemon) -> Optional[PokemonEvolution]:
        if pet.is_holding_everstone or self.is_in_trade(pet.id):
            return None
        cat = PokemonCatalog.shared()
        sp = cat.species(pet.species_id)
        if sp is None:
            return None
        for evo in sp.eligible_auto_evolutions(pet.gender or "genderless"):
            if not evo.matches_time_of_day():
                continue
            if evo.kind == "level" and evo.level is not None and pet.growth_ep >= cat.ep_threshold(sp.id, evo.level):
                return evo
            if evo.kind == "friendship" and pet.friendship >= 100.0:
                return evo
            if evo.kind == "walk" and pet.steps_walked >= (evo.steps or 1000):
                return evo
        return None

    def trigger_manual_evolution(self, pet_id: str) -> bool:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None or pet.is_holding_everstone:
            return False
        evo = self.ready_auto_evolution(pet)
        if evo is None:
            return False
        cat = PokemonCatalog.shared()
        old_sp = cat.species(pet.species_id)
        new_sp = cat.species(evo.to_id)
        if old_sp is None or new_sp is None:
            return False
        self._perform_evolution(pet, old_sp, new_sp, evo.method, show_ceremony=True)
        return True

    def _hatch_egg(self) -> None:
        shiny_odds = self.current_shiny_odds_denominator
        rare_boost = self.next_egg_rare_boost
        self.next_egg_shiny_boost = False
        self.next_egg_rare_boost = False

        sp, is_shiny, is_dup = PokemonCatalog.shared().roll_random_hatch(
            shiny_odds=shiny_odds,
            rare_boost=rare_boost,
            discovered_ids=self.discovered_species_ids,
        )
        should_roam = len(self.roaming_pokemon) < self.settings.max_roaming_count
        pet = OwnedPokemon(
            id=str(uuid.uuid4()).upper(),
            species_id=sp.id,
            is_shiny=is_shiny,
            hatched_at=_now_apple_ts(),
            growth_ep=0.0,
            is_roaming=should_roam,
        )
        insert_idx = 0 if not self.owned else 1
        self.owned.insert(insert_idx, pet)
        self.discovered_species_ids.add(sp.id)
        if is_shiny:
            self.discovered_shiny_ids.add(sp.id)

        base_bonus = (
            ProgressionConfig.SHINY_HATCH_COIN_BONUS
            if is_shiny
            else ProgressionConfig.HATCH_COIN_BONUS
        )
        dup_bonus = DUPLICATE_HATCH_COIN_BONUS.get(sp.rarity, 20) if is_dup else 0
        bonus = base_bonus + dup_bonus
        self._earn_coins(float(bonus))
        self.egg = EggState()

        shiny_tag = L(" ✨이로치", " ✨Shiny") if is_shiny else ""
        rarity_tag = (
            L(" 🌟전설!", " 🌟Legendary!")
            if sp.rarity == "legendary"
            else (L(" 💜에픽!", " 💜Epic!") if sp.rarity == "epic" else "")
        )
        self.push_event(L(
            f"알에서 {sp.name_ko}{shiny_tag} 부화!{rarity_tag} (+🪙{bonus})",
            f"{sp.name_en}{shiny_tag} hatched!{rarity_tag} (+🪙{bonus})",
        ))
        self.add_diary(
            "🥚",
            f"알에서 {sp.name_ko}({nature_name_ko(pet.nature or 'hardy')}){' ✨이로치' if is_shiny else ''}가 태어났어요!",
            f"{sp.name_en} ({nature_name_en(pet.nature or 'hardy')}){' ✨Shiny' if is_shiny else ''} hatched from an Egg!",
        )
        if self.on_pokemon_hatched:
            self.on_pokemon_hatched(pet, sp)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()

    def _check_evolution(self, pet: OwnedPokemon) -> None:
        if self.settings.manual_hatch_and_evo:
            return
        cat = PokemonCatalog.shared()
        for _ in range(3):
            if pet.is_holding_everstone or self.is_in_trade(pet.id):
                break
            old_sp = cat.species(pet.species_id)
            if old_sp is None:
                break
            autos = old_sp.eligible_auto_evolutions(pet.gender or "genderless")
            if not autos:
                break

            ready: List[Tuple[PokemonEvolution, str]] = []
            for evo in autos:
                if not evo.matches_time_of_day():
                    continue
                if evo.kind == "level" and evo.level is not None:
                    if pet.growth_ep >= cat.ep_threshold(old_sp.id, evo.level):
                        ready.append((evo, f"Lv.{evo.level}"))
                elif evo.kind == "friendship":
                    if pet.friendship >= 100.0:
                        ready.append((evo, L("친밀도", "Friendship")))
                elif evo.kind == "walk":
                    req = evo.steps or 1000
                    if pet.steps_walked >= req:
                        ready.append((evo, L(f"산책 {req}걸음", f"Walk {req} steps")))

            if not ready:
                break

            picked = cat.deterministic_pick([r[0] for r in ready], pet.id)
            if picked is None:
                break
            reason = next((r[1] for r in ready if r[0] == picked), picked.method)
            new_sp = cat.species(picked.to_id)
            if new_sp is None:
                break
            self._perform_evolution(pet, old_sp, new_sp, reason)

    def _perform_evolution(
        self,
        pet: OwnedPokemon,
        old_sp: PokemonSpecies,
        new_sp: PokemonSpecies,
        reason: str,
        show_ceremony: bool = False,
    ) -> None:
        pet.species_id = new_sp.id
        pet.active_form_id = None
        self.discovered_species_ids.add(new_sp.id)
        if pet.is_shiny:
            self.discovered_shiny_ids.add(new_sp.id)
        self._earn_coins(float(ProgressionConfig.EVOLUTION_COIN_BONUS))

        self.push_event(L(
            f"✨ [{reason}] {old_sp.name_ko} → {new_sp.name_ko}(으)로 진화! (+🪙{ProgressionConfig.EVOLUTION_COIN_BONUS})",
            f"✨ [{reason}] {old_sp.name_en} → {new_sp.name_en} evolved! (+🪙{ProgressionConfig.EVOLUTION_COIN_BONUS})",
        ))
        self.add_diary(
            "✨",
            f"{old_sp.name_ko}이(가) {new_sp.name_ko}(으)로 진화했어요!",
            f"{old_sp.name_en} evolved into {new_sp.name_en}!",
        )
        self.save_now()
        if show_ceremony and self.on_ceremony:
            self.on_ceremony({
                "kind": "evolution",
                "pet": pet,
                "old_species": old_sp,
                "new_species": new_sp,
                "coin_bonus": ProgressionConfig.EVOLUTION_COIN_BONUS,
            })
        if self.on_pokemon_evolved:
            self.on_pokemon_evolved(pet, old_sp, new_sp)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def buy_evo_item(self, item_id: str) -> bool:
        key = next((x for x in KEY_ITEMS if x.item_id == item_id), None)
        item = EVO_ITEM_BY_ID.get(item_id) or key
        if item is None or self.coins < item.price or (key and self.inventory.count(item_id) > 0):
            return False
        self.coins -= item.price
        self.inventory.evo_items[item_id] = self.inventory.count(item_id) + 1
        self.push_event(L(f"🪙 {item.name_ko} 구매! (-{item.price})", f"🪙 Bought {item.name_en}! (-{item.price})"))
        self.save_now()
        self._emit_state_changed()
        return True

    def sell_evo_item(self, item_id: str) -> Optional[int]:
        item = EVO_ITEM_BY_ID.get(item_id)
        if item is None or self.inventory.count(item_id) <= 0:
            return None
        refund = max(1, item.price // 2)
        self.inventory.evo_items[item_id] = max(0, self.inventory.count(item_id) - 1)
        self._earn_coins(float(refund))
        self.push_event(L(f"🪙 {item.name_ko} 판매! (+{refund})", f"🪙 Sold {item.name_en}! (+{refund})"))
        self.save_now()
        self._emit_state_changed()
        return refund

    def sell_shop_item(self, item_id: str) -> Optional[int]:
        item = next((x for x in SHOP_ITEMS if x.item_id == item_id), None)
        if item is None:
            return None
        if item_id == "megaStone":
            if self.inventory.mega_stones <= 0:
                return None
            self.inventory.mega_stones -= 1
        elif item_id == "maxSoup":
            if self.inventory.max_soups <= 0:
                return None
            self.inventory.max_soups -= 1
        elif item_id == "rareCandy":
            if self.inventory.rare_candies <= 0:
                return None
            self.inventory.rare_candies -= 1
        elif item_id == "everstone":
            if self.inventory.everstones <= 0:
                return None
            self.inventory.everstones -= 1
        else:
            return None
        refund = max(1, item.price // 2)
        self._earn_coins(float(refund))
        self.push_event(L(f"🪙 {item.name_ko} 판매! (+{refund})", f"🪙 Sold {item.name_en}! (+{refund})"))
        self.save_now()
        self._emit_state_changed()
        return refund

    def use_evo_item(self, pet_id: str, evolution: PokemonEvolution) -> bool:
        if evolution.kind != "item" or not evolution.item_id:
            return False
        item_id = evolution.item_id
        if self.inventory.count(item_id) <= 0:
            return False
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None or self.is_in_trade(pet_id) or not evolution.matches_gender(pet.gender or "genderless"):
            return False
        cat = PokemonCatalog.shared()
        old_sp = cat.species(pet.species_id)
        new_sp = cat.species(evolution.to_id)
        if old_sp is None or new_sp is None:
            return False

        self.inventory.evo_items[item_id] = max(0, self.inventory.count(item_id) - 1)
        if pet.is_holding_everstone:
            pet.is_holding_everstone = False
            self.inventory.everstones += 1
        item_name = EVO_ITEM_BY_ID[item_id].display_name if item_id in EVO_ITEM_BY_ID else evolution.method
        self._perform_evolution(pet, old_sp, new_sp, item_name, show_ceremony=self.settings.manual_hatch_and_evo)
        return True

    def recommended_evo_items_for_owned(self) -> List[EvoShopItemDef]:
        cat = PokemonCatalog.shared()
        needed: Set[str] = set()
        for pet in self.owned:
            sp = cat.species(pet.species_id)
            if sp is None:
                continue
            for evo in sp.eligible_item_evolutions(pet.gender or "genderless"):
                if evo.item_id:
                    needed.add(evo.item_id)
        return [item for item in ALL_EVO_ITEMS if item.item_id in needed]

    # MARK: - Gimmighoul Coin Shop & Special Forms

    @property
    def roto_hatches_left(self) -> int:
        used = max(0, self.roto_hatch_count) if self.roto_hatch_day == date.today().isoformat() else 0
        return max(0, ProgressionConfig.ROTO_HATCHES_PER_DAY - used)

    def price_of(self, item: ShopItemDef) -> int:
        """The third team costs more than the second."""
        prices = ProgressionConfig.EXPLORER_KIT_PRICES
        return prices[min(self.expedition_slots, len(prices)) - 1] if item.item_id == "explorerKit" else item.price

    def buy_item(self, item_id: str) -> bool:
        item = next((x for x in SHOP_ITEMS if x.item_id == item_id), None)
        if item is None:
            return False
        price = self.price_of(item)
        if self.coins < price:
            return False
        if item_id == "megaStone":
            self.coins -= price
            self.inventory.mega_stones += 1
        elif item_id == "maxSoup":
            self.coins -= price
            self.inventory.max_soups += 1
        elif item_id == "rareCandy":
            self.coins -= price
            self.inventory.rare_candies += 1
        elif item_id == "everstone":
            self.coins -= price
            self.inventory.everstones += 1
        elif item_id == "shinyCharm":
            if self.inventory.shiny_charms >= 4:
                return False
            self.coins -= price
            self.inventory.shiny_charms += 1
        elif item_id == "rareEggCharm":
            if self.next_egg_rare_boost:
                return False
            self.coins -= price
            self.next_egg_rare_boost = True
        elif item_id == "rotoHatch":
            if self.roto_hatches_left <= 0:
                return False
            self.coins -= price
            self.roto_hatch_count = ProgressionConfig.ROTO_HATCHES_PER_DAY - self.roto_hatches_left + 1
            self.roto_hatch_day = date.today().isoformat()
            self._add_progress_ep(self.egg.target_ep * ProgressionConfig.ROTO_HATCH_SHARE, egg_only=True)
        elif item_id == "explorerKit":
            if self.expedition_slots > len(ProgressionConfig.EXPLORER_KIT_PRICES):
                return False
            self.coins -= price
            self.inventory.evo_items[EXPLORER_KIT] = self.expedition_slots
        else:
            return False
        self.push_event(L(f"🪙 {item.name_ko} 구매! (-{price})", f"🪙 Bought {item.name_en}! (-{price})"))
        self.save_now()
        self._emit_state_changed()
        return True

    def unlock_special_form(self, pet_id: str, form: PokemonSpecialForm) -> bool:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None:
            return False
        if form.form_id in pet.unlocked_form_ids:
            self.set_active_form(pet_id, form.form_id)
            return True
        if self.is_in_trade(pet_id) or not form.is_power_up:  # They take a key item: see `fuse` and `change_form`
            return False
        if form.kind == "mega":
            if self.inventory.mega_stones <= 0:
                return False
            self.inventory.mega_stones -= 1
        else:
            if self.inventory.max_soups <= 0:
                return False
            self.inventory.max_soups -= 1

        pet.unlocked_form_ids.append(form.form_id)
        pet.active_form_id = form.form_id
        icon = form.icon
        sp = PokemonCatalog.shared().species(pet.species_id)
        fname = form.display_name(sp) if sp else form.name_ko
        self.push_event(L(f"{icon} {form.name_ko} 해금!", f"{icon} Unlocked {fname}!"))
        self.save_now()
        if self.on_pokemon_transformed:
            self.on_pokemon_transformed(pet, form)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()
        return True

    def set_active_form(self, pet_id: str, form_id: Optional[str]) -> None:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None:
            return
        if form_id is not None and form_id not in pet.unlocked_form_ids:
            return
        pet.active_form_id = form_id
        self.save_now()
        if form_id is not None and pet.active_special_form and self.on_pokemon_transformed:
            self.on_pokemon_transformed(pet, pet.active_special_form)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def use_rare_candy(self, pet_id: str) -> bool:
        if self.inventory.rare_candies <= 0:
            return False
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None or pet.is_mastered or self.is_in_trade(pet_id):
            return False
        self.inventory.rare_candies -= 1
        ep_jump = pet.max_growth_ep * (5.0 / 99.0)
        pet.growth_ep = min(pet.growth_ep + ep_jump, pet.max_growth_ep)
        pet.friendship = min(100.0, pet.friendship + ProgressionConfig.FRIENDSHIP_PER_RARE_CANDY)
        self.push_event(L(
            f"🍬 {pet.display_name}에게 이상한사탕 사용! (Lv.{pet.level}, 친밀도 +{int(ProgressionConfig.FRIENDSHIP_PER_RARE_CANDY)})",
            f"🍬 Used Rare Candy on {pet.display_name}! (Lv.{pet.level}, Bond +{int(ProgressionConfig.FRIENDSHIP_PER_RARE_CANDY)})",
        ))
        self._check_evolution(pet)
        self._check_lv100_mastery_reward(pet)
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()
        return True

    def _check_lv100_mastery_reward(self, pet: OwnedPokemon) -> None:
        if pet.mastery_reward_claimed or pet.level < 100:
            return
        sp = PokemonCatalog.shared().species(pet.species_id)
        if sp is None:
            return
        pet.mastery_reward_claimed = True
        bonus = sp.mastery_coin_bonus
        self._earn_coins(float(bonus))
        self.push_event(L(
            f"🏆 {pet.display_name} Lv.100 달성! [{sp.rarity_label}] (+🪙{bonus})",
            f"🏆 {pet.display_name} reached Lv.100! [{sp.rarity_label}] (+🪙{bonus})",
        ))
        self.add_diary(
            "🏆",
            f"{sp.name_ko}이(가) Lv.100을 달성했어요! (+🪙{bonus})",
            f"{sp.name_en} reached Lv.100! (+🪙{bonus})",
        )

    def toggle_everstone(self, pet_id: str) -> bool:
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None or self.is_in_trade(pet_id):
            return False
        name = pet.display_name
        if pet.is_holding_everstone:
            pet.is_holding_everstone = False
            self.inventory.everstones += 1
            self.push_event(L(f"{name}의 변함없는돌 해제 (회수)", f"Removed Everstone from {name}"))
            self._check_evolution(pet)
        else:
            if self.inventory.everstones <= 0:
                return False
            self.inventory.everstones -= 1
            pet.is_holding_everstone = True
            self.push_event(L(f"{name}에게 변함없는돌 장착 (진화 잠금)", f"Equipped Everstone on {name} (evo locked)"))
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()
        return True

    def evolve_gimmighoul_with_999_coins(self, pet_id: str) -> bool:
        if self.coins < 999:
            return False
        pet = next((p for p in self.owned if p.id == pet_id), None)
        if pet is None or pet.species_id != 999 or self.is_in_trade(pet_id):
            return False
        cat = PokemonCatalog.shared()
        old_sp = cat.species(999)
        new_sp = cat.species(1000)
        if old_sp is None or new_sp is None:
            return False
        self.coins -= 999
        pet.species_id = 1000
        pet.active_form_id = None
        self.discovered_species_ids.add(1000)
        if pet.is_shiny:
            self.discovered_shiny_ids.add(1000)
        self.push_event(L("🪙999 모으령 → 타부자고 진화 달성!", "🪙999 Gimmighoul → Gholdengo evolved!"))
        self.save_now()
        if self.on_pokemon_evolved:
            self.on_pokemon_evolved(pet, old_sp, new_sp)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()
        return True

    def toggle_roaming(self, pet_id: str) -> None:
        if self.is_away(pet_id):
            return
        target = next((p for p in self.owned if p.id == pet_id), None)
        if target is None:
            return
        if target.is_roaming:
            target.is_roaming = False
        else:
            if len(self.roaming_pokemon) >= self.settings.max_roaming_count:
                for p in reversed(self.owned):
                    if p.is_roaming:
                        p.is_roaming = False
                        break
            target.is_roaming = True
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def set_lead_pokemon(self, pet_id: str) -> None:
        if self.is_away(pet_id):
            return
        idx = next((i for i, p in enumerate(self.owned) if p.id == pet_id), None)
        if idx is None:
            return
        pet = self.owned.pop(idx)
        if not pet.is_roaming:
            if len(self.roaming_pokemon) >= self.settings.max_roaming_count:
                for p in reversed(self.owned):
                    if p.is_roaming:
                        p.is_roaming = False
                        break
            pet.is_roaming = True
        self.owned.insert(0, pet)
        self.push_event(L(f"⭐ {pet.display_name}을(를) 대표 포켓몬으로 지정!", f"⭐ Set {pet.display_name} as Lead Pokémon!"))
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def send_to_professor(self, pet_id: str) -> Optional[int]:
        if len(self.owned) <= 1 or self.is_on_expedition(pet_id) or self.is_in_trade(pet_id) or self.is_fused(pet_id):
            return None
        idx = next((i for i, p in enumerate(self.owned) if p.id == pet_id), None)
        if idx is None:
            return None
        pet = self.owned[idx]
        sp = PokemonCatalog.shared().species(pet.species_id)
        if sp is None:
            return None
        self.owned.pop(idx)
        if pet.is_holding_everstone:
            self.inventory.everstones += 1
        refund = RELEASE_COIN_REFUND.get(sp.rarity, 30) * (2 if pet.is_shiny else 1)
        self._earn_coins(float(refund))
        self.push_event(L(
            f"🧪 {pet.display_name}을(를) 박사님께 보냈어요! (+🪙{refund})",
            f"🧪 Sent {pet.display_name} to the Professor! (+🪙{refund})",
        ))
        self.add_diary(
            "🧪",
            f"{sp.name_ko}을(를) 박사님께 보냈어요. (+🪙{refund})",
            f"Sent {sp.name_en} to the Professor. (+🪙{refund})",
        )
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()
        return refund

    def toggle_boss_key(self) -> None:
        self.settings.is_hidden_by_boss_key = not self.settings.is_hidden_by_boss_key
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def enforce_roaming_limit(self) -> None:
        count = 0
        for p in self.owned:
            if p.is_roaming:
                count += 1
                if count > self.settings.max_roaming_count:
                    p.is_roaming = False

    def notify_settings_updated(self) -> None:
        set_language(self.settings.language)
        self.enforce_roaming_limit()
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def push_event(self, message: str) -> None:
        self.recent_events.insert(0, RecentEvent(message=message, timestamp=time.time()))
        if len(self.recent_events) > 12:
            self.recent_events = self.recent_events[:12]

    # MARK: - Adventure Diary & Boxed Pokémon Expeditions

    def add_diary(self, icon: str, message_ko: str, message_en: str) -> None:
        entry = DiaryEntry(
            id=str(uuid.uuid4()).upper(),
            icon=icon,
            message_ko=message_ko,
            message_en=message_en,
            timestamp=time.time(),
        )
        self.diary.insert(0, entry)
        if len(self.diary) > 40:
            self.diary = self.diary[:40]
        self.save_now()

    def record_social_interaction_diary(self, icon: str, message_ko: str, message_en: str) -> None:
        now = time.time()
        if now - self._last_social_diary_ts < 900.0:
            return
        self._last_social_diary_ts = now
        self.add_diary(icon, message_ko, message_en)
        self._emit_state_changed()

    def is_on_expedition(self, pet_id: str) -> bool:
        return any(pet_id in e.pokemon_ids for e in self.expeditions)

    @property
    def expeditions(self) -> List[ActiveExpedition]:
        """Every team that is out, the first one first."""
        return ([self.active_expedition] if self.active_expedition else []) + self.more_expeditions

    @expeditions.setter
    def expeditions(self, teams: List[ActiveExpedition]) -> None:
        self.active_expedition, self.more_expeditions = (teams[0] if teams else None), list(teams[1:])

    def _load_more_expeditions(self, raw) -> None:
        self.more_expeditions = []
        try:
            self.more_expeditions = [ActiveExpedition.from_dict(x) for x in raw or []]
        except (AttributeError, TypeError, ValueError):
            pass  # Never costs the whole save

    @property
    def expedition_slots(self) -> int:
        """How many teams can be out at once. The kits are kept with the key items, which older versions leave alone."""
        return 1 + min(max(self.inventory.count(EXPLORER_KIT), 0), len(ProgressionConfig.EXPLORER_KIT_PRICES))

    def has_expedition(self, destination_id: str) -> bool:
        return any(e.destination_id == destination_id for e in self.expeditions)

    @property
    def expedition_eligible_pokemon(self) -> List[OwnedPokemon]:
        return [p for p in self.owned if not p.is_roaming and not self.is_away(p.id) and not self.is_in_trade(p.id)]

    def start_expedition(self, destination_id: str, pokemon_ids: List[str]) -> bool:
        if len(self.expeditions) >= self.expedition_slots or self.has_expedition(destination_id):
            return False
        dest = EXPEDITION_BY_ID.get(destination_id)
        if dest is None:
            return False
        owned_rested = {p.id for p in self.expedition_eligible_pokemon}
        valid = [pid for pid in pokemon_ids[:3] if pid in owned_rested]
        if not valid:
            return False
        now = time.time()
        self.expeditions = self.expeditions + [ActiveExpedition(
            id=str(uuid.uuid4()).upper(),
            destination_id=dest.id,
            pokemon_ids=valid,
            started_at=now,
            ends_at=now + dest.duration_seconds,
        )]
        cat = PokemonCatalog.shared()
        names_ko, names_en = [], []
        for pid in valid:
            p = next((x for x in self.owned if x.id == pid), None)
            sp = cat.species(p.species_id) if p else None
            if sp:
                names_ko.append(sp.name_ko)
                names_en.append(sp.name_en)
        self.add_diary(
            "🎒",
            f"{', '.join(names_ko)}이(가) {dest.name_ko} 탐험을 떠났어요! ({dest.duration_label})",
            f"{', '.join(names_en)} departed for {dest.name_en}! ({dest.duration_label})",
        )
        self.save_now()
        self._emit_state_changed()
        return True

    def cancel_expedition(self, expedition_id: Optional[str] = None) -> None:
        """Without an id, everyone comes back."""
        staying = [e for e in self.expeditions if expedition_id is not None and e.id != expedition_id]
        if len(staying) == len(self.expeditions):
            return
        self.expeditions = staying
        self.save_now()
        self._emit_state_changed()

    def expedition_type_matches(self, dest, pet_ids) -> int:
        """How many of these Pokémon share a type with the destination."""
        cat = PokemonCatalog.shared()
        return sum(1 for p in self.owned if p.id in pet_ids and dest.matches(cat.species(p.species_id)))

    def claim_expedition_reward(self, expedition_id: Optional[str] = None) -> Optional[ExpeditionClaimResult]:
        import random as _rnd

        exp = next((e for e in self.expeditions if e.is_complete() and expedition_id in (None, e.id)), None)
        if exp is None:
            return None
        dest = exp.destination
        if dest is None:
            return None

        cat = PokemonCatalog.shared()
        participants = [p for p in self.owned if p.id in exp.pokemon_ids]
        count = max(len(participants), 1)
        species = [cat.species(p.species_id) for p in participants]
        type_matches = self.expedition_type_matches(dest, exp.pokemon_ids)
        total_mult = expedition_coin_multiplier(
            [sp.rarity if sp else "common" for sp in species],
            sum(p.level for p in participants) / float(count),
            type_matches,
        )

        coins_earned = max(10, int(round(_rnd.randint(dest.min_coins, dest.max_coins) * total_mult)))
        self._earn_coins(float(coins_earned))

        egg_bonus = round(dest.egg_ep_bonus * (1.5 if count >= 3 else (1.35 if count == 2 else 1.0)))
        if egg_bonus > 0:
            self._add_progress_ep(float(egg_bonus))

        evo_item_earned: Optional[str] = None
        item_chance = dest.item_drop_chance + EXPEDITION_TYPE_ITEM_BONUS * type_matches
        if _rnd.random() < item_chance and dest.possible_evo_items:
            picked = _rnd.choice(dest.possible_evo_items)
            self.inventory.evo_items[picked] = self.inventory.count(picked) + 1
            evo_item_earned = picked

        rare_candy_earned = _rnd.random() < dest.rare_candy_chance
        if rare_candy_earned:
            self.inventory.rare_candies += 1

        names_disp, names_ko, names_en = [], [], []
        for p in participants:
            p.friendship = min(100.0, p.friendship + 10.0)
            if not p.is_mastered:
                p.growth_ep += 2500.0
                self._check_evolution(p)
                self._check_lv100_mastery_reward(p)
            names_disp.append(p.display_name)
            sp = cat.species(p.species_id)
            if sp:
                names_ko.append(sp.name_ko)
                names_en.append(sp.name_en)

        self.expeditions = [e for e in self.expeditions if e.id != exp.id]
        parts_ko = [f"🪙{coins_earned}"]
        parts_en = [f"🪙{coins_earned}"]
        if evo_item_earned and evo_item_earned in EVO_ITEM_BY_ID:
            parts_ko.append(EVO_ITEM_BY_ID[evo_item_earned].name_ko)
            parts_en.append(EVO_ITEM_BY_ID[evo_item_earned].name_en)
        if rare_candy_earned:
            parts_ko.append("이상한사탕")
            parts_en.append("Rare Candy")
        self.add_diary(
            dest.icon,
            f"{dest.name_ko} 탐험 완료! {', '.join(names_ko) or '포켓몬'}이(가) {' · '.join(parts_ko)}을(를) 가져왔어요!",
            f"{dest.name_en} complete! {', '.join(names_en) or 'Pokémon'} brought back {' · '.join(parts_en)}!",
        )
        res = ExpeditionClaimResult(
            destination=dest,
            coins_earned=coins_earned,
            egg_ep_bonus=float(egg_bonus),
            rare_candy_earned=rare_candy_earned,
            evo_item_id_earned=evo_item_earned,
            participant_names=names_disp,
            type_matches=type_matches,
        )
        self.last_expedition_reward = res
        self.save_now()
        self._emit_state_changed()
        return res

    def _watch_party(self) -> None:
        """Whatever changes the Pokémon, friends get to see it. Levels follow with the next check."""
        looks = [(p.species_id, p.active_form_id, p.is_shiny, p.is_roaming) for p in self.owned]
        if looks != self._party_looks:
            if self._party_looks is not None:
                self._publish_later(PUBLISH_DELAY)
            self._party_looks = looks

    def _publish_later(self, seconds: float) -> None:
        """Only the last call counts, so several changes in a row go up together."""
        self._publish_ticket += 1
        ticket = self._publish_ticket

        def run() -> None:
            if ticket == self._publish_ticket:
                self.publish_my_profile(force=False)

        if self.call_later:
            self.call_later(seconds, run)

    def _emit_state_changed(self) -> None:
        self._watch_party()
        if self.on_state_changed:
            self.on_state_changed()

    def save_now(self) -> None:
        self._watch_party()
        payload = {
            "version": 1,
            "owned": [p.to_dict() for p in self.owned],
            "discoveredSpeciesIds": sorted(self.discovered_species_ids),
            "seenSpeciesIds": sorted(self.seen_species_ids),
            "discoveredShinyIds": sorted(self.discovered_shiny_ids),
            "egg": self.egg.to_dict(),
            "settings": self.settings.to_dict(),
            "tokenBaseline": self.token_baseline.to_dict(),
            "totalTimeSeconds": self.total_time_seconds,
            "totalTokensTracked": self.total_tokens_tracked,
            "lastTickDate": self.last_tick_ts,
            "coins": self.coins,
            "totalCoinsEarned": self.total_coins_earned,
            "coinRemainder": self.coin_remainder,
            "inventory": self.inventory.to_dict(),
            "nextEggShinyBoost": self.next_egg_shiny_boost,
            "nextEggRareBoost": self.next_egg_rare_boost,
            "friendShare": self.friend_share.to_dict(),
            "friends": [f.to_dict() for f in self.friends],
            "diary": [e.to_dict() for e in self.diary],
            "activeExpedition": self.active_expedition.to_dict() if self.active_expedition else None,
            "pendingEggs": [pe.to_dict() for pe in self.pending_eggs],
            "miniGameStats": self.mini_game_stats,
            "rotoHatchDay": self.roto_hatch_day,
            "rotoHatchCount": self.roto_hatch_count,
            "moreExpeditions": [e.to_dict() for e in self.more_expeditions],
            "trades": [t.to_dict() for t in self.trades],
        }
        tmp = self.save_path.with_suffix(".json.tmp")
        try:
            self.save_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.save_path)
        except Exception:
            pass

    # MARK: - Friends & Guest Visiting (Cross-Platform Secret Gist)

    @property
    def visiting_guests(self) -> List[VisitingGuest]:
        res: List[VisitingGuest] = []
        for f in self.friends:
            if not f.is_visiting or f.cached_profile is None or not f.cached_profile.roaming:
                continue
            res.append(
                VisitingGuest(
                    friend_id=f.id,
                    friend_nickname=f.cached_profile.nickname,
                    pet=f.cached_profile.roaming[0],
                )
            )
            if len(res) >= self.max_visiting_guests:
                break
        return res

    def build_my_friend_profile(self) -> FriendProfile:
        nick = self.friend_share.nickname.strip() or "트레이너"
        party = self.roaming_pokemon[:MAX_ROAMING]
        party_ids = {p.id for p in party}
        rest = [p for p in self.owned if p.id not in party_ids]
        rest.sort(key=lambda p: (-p.level, p.species_id))  # Highest level first
        return FriendProfile(
            version=1,
            nickname=nick,
            platform="windows",
            updated_at=time.time(),
            discovered_count=len(self.discovered_species_ids),
            shiny_count=len(self.discovered_shiny_ids),
            total_owned=len(self.owned),
            roaming=[looks(p) for p in party],
            today_tokens=self.today_total_tokens if self.friend_share.share_tokens else None,
            total_tokens=self.total_tokens_tracked if self.friend_share.share_tokens else None,
            box=encode_box([looks(p) for p in rest]) if self.friend_share.share_box else None,
            can_trade=True,
        )

    def update_friend_share_config(
        self,
        nickname: str,
        share_tokens: Optional[bool] = None,
        share_box: Optional[bool] = None,
        token: Optional[str] = None,
    ) -> None:
        self.friend_share.nickname = nickname.strip() or "트레이너"
        if share_tokens is not None:
            self.friend_share.share_tokens = share_tokens
        if share_box is not None:
            self.friend_share.share_box = share_box
        if token is not None:
            self.friend_sync.save_token(token)
        self.save_now()

    def sync_with_network(self) -> None:
        """Runs at launch and every 10 minutes."""
        self.refresh_all_friends()
        self.publish_my_profile(force=False)
        self.sync_trades()
        self.empty_abandoned_profiles()
        self.check_for_app_update()

    def start_sharing(self) -> None:
        """The only way sharing turns on. Until then my profile never leaves this computer."""
        self.friend_share.sharing_enabled = True
        self.friend_share.last_published_at = None  # The code is shown again once this upload has arrived
        self.save_now()
        self.publish_my_profile()

    def stop_sharing(self) -> None:
        self.friend_share.sharing_enabled = False
        # An upload that looked failed may still have arrived, so there is always something to clear
        if self.friend_share.last_published_at is None:
            self.friend_share.last_published_at = time.time()
        self.save_now()
        self.clear_shared_profile()
        for trade in self.open_trades:
            self.cancel_trade(trade.id)
        self.sync_trades()

    def clear_shared_profile(self) -> None:
        """Overwrites the server copy with an empty profile. Also for profiles that versions before 2.0 uploaded."""
        if self.friend_share.sharing_enabled:
            return
        if self.is_publishing_profile:
            self._profile_sync_queued = True
            return
        self.is_publishing_profile = True
        self._last_published_sig = ""
        self.friend_status_message = L("서버의 프로필을 비우는 중…", "Clearing your profile on the server…")
        self._emit_state_changed()
        code, secret = self.friend_share.friend_code, self.friend_share.device_secret

        def worker() -> None:
            cleared = self._upload_empty_profile(code, secret)

            def finish() -> None:
                if cleared:
                    if self._is_my_profile(code, secret):
                        self.friend_share.last_published_at = None
                    self.friend_status_message = L(
                        "공유를 멈췄고 서버의 프로필도 비웠어요.",
                        "Sharing is off, and your profile on the server is now empty.",
                    )
                    self.save_now()
                else:
                    self.friend_status_message = L(
                        "공유는 멈췄지만 서버의 프로필을 비우지 못했어요. 인터넷 연결을 확인하고 다시 눌러 주세요.",
                        "Sharing is off, but your profile on the server could not be cleared. Check your connection and try again.",
                    )
                self._profile_sync_finished()

            self.main_thread_invoke(finish)

        threading.Thread(target=worker, daemon=True, name="pokeroam-sync-clear").start()

    def empty_abandoned_profiles(self) -> None:
        """Empties the profiles left under earlier codes after a cloud save brought another one.
        Tried again at launch and every 10 minutes until the server has taken it."""
        self._abandoned_left = list(self.friend_share.abandoned_profiles)
        self._empty_next_abandoned()

    def _empty_next_abandoned(self) -> None:
        """Sends one request and comes back here through _profile_sync_finished for the next. The list is
        checked again before each one, because a cloud save may have brought a code back into use meanwhile."""
        if self.is_publishing_profile:
            return
        self._abandoned_left = [old for old in self._abandoned_left if old in self.friend_share.abandoned_profiles]
        if not self._abandoned_left:
            return
        old = self._abandoned_left.pop(0)
        self.is_publishing_profile = True
        self._emit_state_changed()

        def worker() -> None:
            emptied = self._upload_empty_profile(*old)

            def finish() -> None:
                if emptied and old in self.friend_share.abandoned_profiles:
                    self.friend_share.abandoned_profiles.remove(old)
                    self.save_now()
                if self.friend_share.abandoned_profiles:
                    self.friend_status_message = L(
                        "전에 쓰던 코드의 프로필을 아직 비우지 못했어요.",
                        "The profile under your earlier code could not be cleared yet.",
                    )
                else:
                    self.friend_status_message = L(
                        "전에 쓰던 코드의 프로필을 서버에서 비웠어요.",
                        "The profile under your earlier code is now empty.",
                    )
                self._profile_sync_finished()

            self.main_thread_invoke(finish)

        threading.Thread(target=worker, daemon=True, name="pokeroam-sync-empty").start()

    def _abandon_profile(self, code: str, secret: str) -> None:
        if code != self.friend_share.friend_code and (code, secret) not in self.friend_share.abandoned_profiles:
            self.friend_share.abandoned_profiles.append((code, secret))

    def _is_my_profile(self, code: str, secret: str) -> bool:
        """A cloud save restored while a request is running may have brought another code."""
        return (self.friend_share.friend_code, self.friend_share.device_secret) == (code, secret)

    def _keep_share_choices(self, mine: FriendShareConfig) -> None:
        """Runs right after a cloud save replaced `mine`. What to share is chosen on each computer."""
        share = self.friend_share
        share.sharing_enabled = mine.sharing_enabled
        share.share_tokens = mine.share_tokens
        share.share_box = mine.share_box
        self._last_published_sig = ""
        # Earlier codes stay listed until their profiles are emptied, unless the save brings one of them back.
        # The list belongs to this computer: one in a backup may already be done, or in use elsewhere.
        earlier = mine.abandoned_profiles
        share.abandoned_profiles = []
        if mine.friend_code == share.friend_code:
            if mine.last_published_at is not None:
                share.last_published_at = mine.last_published_at
        elif share.last_published_at is None and any(code == share.friend_code for code, _ in earlier):
            share.last_published_at = time.time()
        for old in earlier:
            self._abandon_profile(*old)
        if mine.friend_code != share.friend_code:
            self._profile_sync_queued = False  # A waiting request was about the earlier code
            if mine.sharing_enabled or mine.last_published_at is not None:
                self._abandon_profile(mine.friend_code, mine.device_secret)

    def _upload_empty_profile(self, code: str, secret: str) -> bool:
        empty = FriendProfile(
            version=1, nickname="트레이너", platform="windows", updated_at=time.time(),
            discovered_count=0, shiny_count=0, total_owned=0, roaming=[],
        )
        try:
            self.friend_sync.publish_to_worker(empty, code, secret, may_take_new_code=False)
            return True
        except Exception:
            return False

    def _profile_sync_finished(self) -> None:
        """One request at a time. A choice made meanwhile is carried out right after it, so a late upload
        can never bring back a profile the user has just taken down."""
        self.is_publishing_profile = False
        self._uploading_sig = ""
        if self._profile_sync_queued:
            self._profile_sync_queued = False
            if self.friend_share.sharing_enabled:
                self.publish_my_profile()
            else:
                self.clear_shared_profile()
        self._empty_next_abandoned()
        self._emit_state_changed()

    def publish_my_profile(self, force: bool = True) -> None:
        if not self.friend_share.sharing_enabled:
            return
        profile = self.build_my_friend_profile()
        sig_dict = profile.to_dict()
        sig_dict["updatedAt"] = 0
        sig = json.dumps(sig_dict, sort_keys=True, ensure_ascii=False)

        if self.is_publishing_profile:
            if force:
                self._profile_sync_queued = True
            elif sig != self._uploading_sig:
                self._publish_later(PUBLISH_DELAY)
            return
        if not force and sig == self._last_published_sig:
            return
        self._uploading_sig = sig
        self.is_publishing_profile = True
        if force:
            self.friend_status_message = L("파티를 동기화하는 중…", "Syncing party…")
            self._emit_state_changed()

        code = self.friend_share.friend_code
        secret = self.friend_share.device_secret
        token = self.friend_sync.load_token()
        existing_gid = self.friend_share.gist_id

        def worker() -> None:
            try:
                final_code = self.friend_sync.publish_to_worker(profile, code, secret)
                new_gid, new_url = existing_gid, self.friend_share.share_url
                if token and existing_gid and self.friend_share.sharing_enabled:
                    try:
                        new_gid, new_url = self.friend_sync.publish_profile(profile, existing_gid, token)
                    except Exception:
                        pass

                def on_ok() -> None:
                    if not self._is_my_profile(code, secret):
                        # This upload has just put my profile under a code I no longer use
                        self._abandon_profile(final_code, secret)
                        self.save_now()
                        self.empty_abandoned_profiles()
                        self._profile_sync_finished()
                        return
                    self.friend_share.friend_code = final_code
                    self.friend_share.gist_id = new_gid
                    self.friend_share.share_url = new_url
                    self.friend_share.last_published_at = time.time()
                    self._last_published_sig = sig
                    if force and self.friend_share.sharing_enabled:
                        self.friend_status_message = L(
                            f"공유 중이에요. 친구에게 친구 코드({final_code})를 알려 주세요.",
                            f"You're sharing. Give your friends your Friend Code ({final_code}).",
                        )
                    self.save_now()
                    self._profile_sync_finished()

                self.main_thread_invoke(on_ok)
            except Exception as e:
                err_msg = str(e)

                def on_err() -> None:
                    if force and self.friend_share.sharing_enabled:
                        self.friend_status_message = L(
                            f"프로필을 올리지 못했어요. 잠시 뒤 자동으로 다시 시도해요. ({err_msg})",
                            f"Your profile could not be uploaded. It will be tried again automatically. ({err_msg})",
                        )
                    self._publish_later(PUBLISH_RETRY)
                    self._profile_sync_finished()

                self.main_thread_invoke(on_err)

        threading.Thread(target=worker, daemon=True, name="pokeroam-sync-pub").start()

    def add_friend(self, source_input: str) -> None:
        parsed = normalized_source(source_input)
        if parsed is None:
            self.friend_status_message = L(
                "올바른 6자리 친구 코드 또는 Gist 주소를 입력해 주세요.",
                "Please enter a valid 6-char Friend Code or Gist URL.",
            )
            self._emit_state_changed()
            return
        src_url, gid, fcode = parsed
        if fcode and fcode == self.friend_share.friend_code:
            self.friend_status_message = L("내 친구 코드는 추가할 수 없어요.", "You can't add your own Friend Code.")
            self._emit_state_changed()
            return
        for f in self.friends:
            if (fcode and f.friend_code == fcode) or (gid and f.gist_id == gid) or f.source_url == src_url:
                self.friend_status_message = L("이미 등록된 친구입니다. 새로고침합니다.", "Friend already added. Refreshing…")
                self._emit_state_changed()
                self.refresh_all_friends()
                return
        entry = FriendEntry(id=str(uuid.uuid4()).upper(), source_url=src_url, gist_id=gid, friend_code=fcode)
        self.friends.insert(0, entry)
        self.friend_status_message = L("친구 파티 불러오는 중…", "Loading friend's party…")
        self.save_now()
        self._emit_state_changed()
        self.refresh_friend(entry.id)

    def remove_friend(self, friend_id: str) -> None:
        was_visiting = any(f.id == friend_id and f.is_visiting for f in self.friends)
        self.friends = [f for f in self.friends if f.id != friend_id]
        self.save_now()
        if was_visiting and self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def toggle_friend_visiting(self, friend_id: str) -> None:
        target = next((f for f in self.friends if f.id == friend_id), None)
        if target is None:
            return
        if target.is_visiting:
            target.is_visiting = False
            self.save_now()
            if self.on_overlay_config_changed:
                self.on_overlay_config_changed()
            self._emit_state_changed()
            return
        if target.cached_profile is None or not target.cached_profile.roaming:
            self.friend_status_message = L("불러온 포켓몬이 없어 초대할 수 없습니다.", "No loaded Pokémon to invite.")
            self._emit_state_changed()
            return
        active = [f for f in self.friends if f.is_visiting]
        if len(active) >= self.max_visiting_guests:
            for f in reversed(self.friends):
                if f.is_visiting:
                    f.is_visiting = False
                    break
        target.is_visiting = True
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        if self.on_guest_visited:
            self.on_guest_visited(
                VisitingGuest(
                    friend_id=target.id,
                    friend_nickname=target.cached_profile.nickname,
                    pet=target.cached_profile.roaming[0],
                )
            )
        self._emit_state_changed()

    def refresh_friend(self, friend_id: str) -> None:
        entry = next((f for f in self.friends if f.id == friend_id), None)
        if entry is None:
            return
        src_url, gid, fcode = entry.source_url, entry.gist_id, entry.friend_code

        def worker() -> None:
            try:
                prof = self.friend_sync.fetch_profile(src_url, gid, fcode)

                def on_ok() -> None:
                    cur = next((f for f in self.friends if f.id == friend_id), None)
                    if cur is None:
                        return
                    cur.cached_profile = prof
                    cur.last_fetched_at = time.time()
                    cur.last_error = None
                    self._record_seen_from_profile(prof)
                    self.friend_status_message = L(f"{prof.nickname}님의 파티를 불러왔어요!", f"Loaded {prof.nickname}'s party!")
                    self.save_now()
                    if cur.is_visiting and self.on_overlay_config_changed:
                        self.on_overlay_config_changed()
                    self._emit_state_changed()

                self.main_thread_invoke(on_ok)
            except Exception as e:
                err_msg = str(e)

                def on_err() -> None:
                    cur = next((f for f in self.friends if f.id == friend_id), None)
                    if cur is not None:
                        cur.last_error = err_msg
                        self.friend_status_message = err_msg
                        self.save_now()
                        self._emit_state_changed()

                self.main_thread_invoke(on_err)

        threading.Thread(target=worker, daemon=True, name="pokeroam-gist-get").start()

    def refresh_friends_if_stale(self) -> None:
        """When the friends come into view."""
        if time.monotonic() - self._last_friends_refresh >= 30:
            self.refresh_all_friends()

    def refresh_all_friends(self) -> None:
        if not self.friends or self.is_refreshing_friends:
            return
        self.is_refreshing_friends = True
        self._last_friends_refresh = time.monotonic()
        snap = [(f.id, f.source_url, f.gist_id, f.friend_code or extract_friend_code(f.source_url)) for f in self.friends]

        def worker() -> None:
            results: List[Tuple[str, Optional[FriendProfile], Optional[str]]] = []
            code_items = [(fid, fc) for fid, _s, _g, fc in snap if fc]
            if code_items:
                try:
                    batch = self.friend_sync.fetch_batch_from_worker([fc for _, fc in code_items])
                    for fid, fc in code_items:
                        if fc in batch:
                            results.append((fid, batch[fc], None))
                except Exception as e:
                    for fid, _ in code_items:
                        results.append((fid, None, str(e)))
            for fid, src, gid, fc in snap:
                if fc:
                    continue
                try:
                    results.append((fid, self.friend_sync.fetch_profile(src, gid, None), None))
                except Exception as e:
                    results.append((fid, None, str(e)))

            def on_done() -> None:
                any_visiting = False
                for fid, prof, err in results:
                    cur = next((f for f in self.friends if f.id == fid), None)
                    if cur is None:
                        continue
                    if prof is not None:
                        cur.cached_profile = prof
                        cur.last_fetched_at = time.time()
                        cur.last_error = None
                        self._record_seen_from_profile(prof)
                        if cur.is_visiting:
                            any_visiting = True
                    elif err is not None:
                        cur.last_error = err
                self.is_refreshing_friends = False
                self.save_now()
                if any_visiting and self.on_overlay_config_changed:
                    self.on_overlay_config_changed()
                self._emit_state_changed()

            self.main_thread_invoke(on_done)

        threading.Thread(target=worker, daemon=True, name="pokeroam-gist-sync").start()

    # MARK: - Cross-Device Cloud Save Sync (Dedicated Private Secret Gist)

    def _serialize_state_dict(self) -> dict:
        return {
            "version": 1,
            "owned": [p.to_dict() for p in self.owned],
            "discoveredSpeciesIds": sorted(self.discovered_species_ids),
            "seenSpeciesIds": sorted(self.seen_species_ids),
            "discoveredShinyIds": sorted(self.discovered_shiny_ids),
            "egg": self.egg.to_dict(),
            "settings": self.settings.to_dict(),
            "tokenBaseline": self.token_baseline.to_dict(),
            "totalTimeSeconds": self.total_time_seconds,
            "totalTokensTracked": self.total_tokens_tracked,
            "lastTickDate": self.last_tick_ts,
            "coins": self.coins,
            "totalCoinsEarned": self.total_coins_earned,
            "coinRemainder": self.coin_remainder,
            "inventory": self.inventory.to_dict(),
            "nextEggShinyBoost": self.next_egg_shiny_boost,
            "nextEggRareBoost": self.next_egg_rare_boost,
            "friendShare": self.friend_share.to_dict(),
            "friends": [f.to_dict() for f in self.friends],
            "diary": [e.to_dict() for e in self.diary],
            "activeExpedition": self.active_expedition.to_dict() if self.active_expedition else None,
            "pendingEggs": [pe.to_dict() for pe in self.pending_eggs],
            "miniGameStats": self.mini_game_stats,
            "rotoHatchDay": self.roto_hatch_day,
            "rotoHatchCount": self.roto_hatch_count,
            "moreExpeditions": [e.to_dict() for e in self.more_expeditions],
        }

    def push_cloud_save(self) -> None:
        token = self.friend_sync.load_token()
        if not token:
            self.cloud_sync_message = L("먼저 [친구] 탭에서 GitHub 토큰(gist 권한)을 입력·저장해 주세요.", "Please save a GitHub token (gist scope) in the Friends tab first.")
            self._emit_state_changed()
            return
        if self.is_cloud_syncing:
            return
        self.apply_time_tick()
        self.is_cloud_syncing = True
        self.cloud_sync_message = L("클라우드에 백업하는 중…", "Backing up to cloud…")
        self._emit_state_changed()

        save = self._serialize_state_dict()
        save["friendShare"].pop("abandonedProfiles", None)  # Only this computer cleans up after itself
        state_json = json.dumps(save, ensure_ascii=False, separators=(",", ":"))
        existing_gid = self.friend_share.cloud_save_gist_id

        def worker() -> None:
            try:
                gid = self.friend_sync.push_cloud_save(state_json, existing_gid, token)

                def on_ok() -> None:
                    self.friend_share.cloud_save_gist_id = gid
                    self.friend_share.last_cloud_sync_at = time.time()
                    self.is_cloud_syncing = False
                    self.cloud_sync_message = L("백업 완료! 다른 기기에서 [불러오기]로 이어할 수 있어요.", "Backup complete! Use Pull on another device to continue.")
                    self.save_now()
                    self._emit_state_changed()

                self.main_thread_invoke(on_ok)
            except Exception as e:
                err = str(e)

                def on_err() -> None:
                    self.is_cloud_syncing = False
                    self.cloud_sync_message = err
                    self._emit_state_changed()

                self.main_thread_invoke(on_err)

        threading.Thread(target=worker, daemon=True, name="pokeroam-cloud-push").start()

    def pull_cloud_save(self) -> None:
        token = self.friend_sync.load_token()
        if not token:
            self.cloud_sync_message = L("먼저 [친구] 탭에서 GitHub 토큰(gist 권한)을 입력·저장해 주세요.", "Please save a GitHub token (gist scope) in the Friends tab first.")
            self._emit_state_changed()
            return
        if self.is_cloud_syncing:
            return
        self.is_cloud_syncing = True
        self.cloud_sync_message = L("클라우드 백업을 찾는 중…", "Looking for cloud backup…")
        self._emit_state_changed()

        existing_gid = self.friend_share.cloud_save_gist_id

        def worker() -> None:
            try:
                gid, d = self.friend_sync.pull_cloud_save(existing_gid, token)

                def on_ok() -> None:
                    # Preserve THIS PC's local token baseline & display settings
                    self.owned = [OwnedPokemon.from_dict(x) for x in d.get("owned", [])]
                    self.discovered_species_ids = {int(x) for x in d.get("discoveredSpeciesIds", [])}
                    self.seen_species_ids = {int(x) for x in d.get("seenSpeciesIds", [])}
                    self.discovered_shiny_ids = {int(x) for x in d.get("discoveredShinyIds", [])}
                    self.egg = EggState.from_dict(d.get("egg", {}))
                    self.total_time_seconds = float(d.get("totalTimeSeconds", 0.0))
                    self.total_tokens_tracked = int(d.get("totalTokensTracked", 0))
                    self.last_tick_ts = _now_apple_ts()
                    self.coins = int(d.get("coins", 0))
                    self.total_coins_earned = int(d.get("totalCoinsEarned", 0))
                    self.coin_remainder = float(d.get("coinRemainder", 0.0))
                    self.inventory = ItemInventory.from_dict(d.get("inventory", {}))
                    self.next_egg_shiny_boost = bool(d.get("nextEggShinyBoost", False))
                    self.next_egg_rare_boost = bool(d.get("nextEggRareBoost", False))
                    self.roto_hatch_day = str(d.get("rotoHatchDay", ""))
                    self.roto_hatch_count = int(d.get("rotoHatchCount", 0))
                    mine = self.friend_share
                    self.friend_share = FriendShareConfig.from_dict(d.get("friendShare") or {})
                    self._keep_share_choices(mine)
                    self.friend_share.cloud_save_gist_id = gid
                    self.friend_share.last_cloud_sync_at = time.time()
                    self.friends = [FriendEntry.from_dict(x) for x in d.get("friends", [])]
                    self.diary = [DiaryEntry.from_dict(x) for x in d.get("diary", [])]
                    raw_exp = d.get("activeExpedition")
                    self.active_expedition = ActiveExpedition.from_dict(raw_exp) if isinstance(raw_exp, dict) else None
                    self._load_more_expeditions(d.get("moreExpeditions"))
                    self.pending_eggs = [PendingEgg.from_dict(x) for x in d.get("pendingEggs", [])]
                    self.mini_game_stats = load_stats(d.get("miniGameStats"))
                    self.is_cloud_syncing = False
                    self.cloud_sync_message = L(f"불러오기 완료! ({len(self.owned)}마리 · {self.coins}코인)", f"Pulled save! ({len(self.owned)} Pokémon · {self.coins} coins)")
                    self.push_event(L(f"☁️ 클라우드 세이브 동기화 완료 ({len(self.owned)}마리)", f"☁️ Cloud save synced ({len(self.owned)} Pokémon)"))
                    self.save_now()
                    if self.on_overlay_config_changed:
                        self.on_overlay_config_changed()
                    self.publish_my_profile()
                    self.empty_abandoned_profiles()
                    self._emit_state_changed()

                self.main_thread_invoke(on_ok)
            except Exception as e:
                err = str(e)

                def on_err() -> None:
                    self.is_cloud_syncing = False
                    self.cloud_sync_message = err
                    self._emit_state_changed()

                self.main_thread_invoke(on_err)

        threading.Thread(target=worker, daemon=True, name="pokeroam-cloud-pull").start()

    def check_for_app_update(self) -> None:
        current = self.local_app_version

        def worker() -> None:
            remote = fetch_remote_version()

            def on_done() -> None:
                if not remote or not remote.version:
                    return  # Offline for a moment, which says nothing about new versions
                newer = is_remote_newer(remote.version, current)
                self.available_update = remote if newer else None
                self._emit_state_changed()
                if newer and self.on_new_version:
                    self.on_new_version()

            self.main_thread_invoke(on_done)

        threading.Thread(target=worker, daemon=True, name="pokeroam-update-check").start()

    def note_automatic_update(self) -> None:
        """At launch: says so when the app was updated while nobody was looking."""
        version = self.local_app_version
        if self.settings.auto_updated_to != version:
            return
        self.settings.auto_updated_to = ""
        self.push_event(L(f"⬆️ v{version}로 자동 업데이트했어요", f"⬆️ Updated to v{version} automatically"))
        self.save_now()

    def _record_seen_from_profile(self, profile: FriendProfile) -> None:
        cat = PokemonCatalog.shared()
        newly_seen: List[str] = []
        for rpet in profile.roaming + profile.box_pets:
            sid = rpet.species_id
            if sid not in self.discovered_species_ids and sid not in self.seen_species_ids:
                self.seen_species_ids.add(sid)
                sp = cat.species(sid)
                if sp is not None:
                    newly_seen.append(sp.display_name)
            else:
                self.seen_species_ids.add(sid)
        if newly_seen:
            summary = newly_seen[0] if len(newly_seen) == 1 else L(f"{newly_seen[0]} 외 {len(newly_seen) - 1}종", f"{newly_seen[0]} +{len(newly_seen) - 1} more")
            self.push_event(L(f"👀 {profile.nickname}의 {summary} 도감에 '본 포켓몬' 등록!", f"👀 Registered {summary} from {profile.nickname} as Seen in Pokédex!"))
