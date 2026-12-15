"""Persistent game state & time + token acceleration engine (macOS state.json compatible)."""
from __future__ import annotations

import json
import math
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Set, Tuple

from .catalog import PokemonCatalog, PokemonSpecies

# Apple NSDate reference epoch (2001-01-01 00:00:00 UTC) for cross-compatibility with macOS state.json
APPLE_EPOCH_OFFSET = 978307200.0


class ProgressionConfig:
    EGG_TARGET_EP: float = 100_000.0
    EP_PER_HOUR: float = 1_200.0
    EP_PER_MILLION_TOKENS: float = 450.0
    MAX_OFFLINE_CATCHUP_HOURS: float = 16.0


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


@dataclass
class OwnedPokemon:
    id: str
    species_id: int
    is_shiny: bool
    hatched_at: float
    growth_ep: float
    is_roaming: bool

    @property
    def max_growth_ep(self) -> float:
        return PokemonCatalog.shared().line_max_growth_ep(self.species_id)

    @property
    def level(self) -> int:
        ratio = min(max(self.growth_ep / self.max_growth_ep, 0.0), 1.0)
        return max(1, min(100, 1 + int(math.floor(ratio * 99.0))))

    @property
    def next_evolution_info(self) -> Optional[Tuple[float, int, str]]:
        cat = PokemonCatalog.shared()
        sp = cat.species(self.species_id)
        if sp is None:
            return None
        nxt = cat.next_evolution(sp, self.id)
        if nxt is None:
            return None
        ep_needed, evo = nxt
        prog = min(max(self.growth_ep / ep_needed, 0.0), 1.0) if ep_needed > 0 else 1.0
        return prog, evo.level, evo.method

    @property
    def is_mastered(self) -> bool:
        sp = PokemonCatalog.shared().species(self.species_id)
        if sp is None:
            return False
        return (not sp.has_evolution) and (self.growth_ep >= self.max_growth_ep)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "speciesId": self.species_id,
            "isShiny": self.is_shiny,
            "hatchedAt": self.hatched_at,
            "growthEP": self.growth_ep,
            "isRoaming": self.is_roaming,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "OwnedPokemon":
        return cls(
            id=str(d["id"]),
            species_id=int(d["speciesId"]),
            is_shiny=bool(d.get("isShiny", False)),
            hatched_at=float(d.get("hatchedAt", _now_apple_ts())),
            growth_ep=float(d.get("growthEP", 0.0)),
            is_roaming=bool(d.get("isRoaming", True)),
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


@dataclass
class AppSettings:
    sprite_scale: float = 2.0
    walk_speed: float = 1.0
    max_roaming_count: int = 12
    mouse_reaction_enabled: bool = True
    pace_multiplier: float = 1.0
    is_hidden_by_boss_key: bool = False
    show_across_all_screens: bool = False
    show_name_labels_on_hover: bool = True
    always_on_top: bool = False

    def to_dict(self) -> dict:
        return {
            "spriteScale": self.sprite_scale,
            "walkSpeed": self.walk_speed,
            "maxRoamingCount": self.max_roaming_count,
            "mouseReactionEnabled": self.mouse_reaction_enabled,
            "paceMultiplier": self.pace_multiplier,
            "isHiddenByBossKey": self.is_hidden_by_boss_key,
            "showAcrossAllScreens": self.show_across_all_screens,
            "showNameLabelsOnHover": self.show_name_labels_on_hover,
            "alwaysOnTop": self.always_on_top,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "AppSettings":
        return cls(
            sprite_scale=float(d.get("spriteScale", 2.0)),
            walk_speed=float(d.get("walkSpeed", 1.0)),
            max_roaming_count=int(d.get("maxRoamingCount", 12)),
            mouse_reaction_enabled=bool(d.get("mouseReactionEnabled", True)),
            pace_multiplier=float(d.get("paceMultiplier", 1.0)),
            is_hidden_by_boss_key=bool(d.get("isHiddenByBossKey", False)),
            show_across_all_screens=bool(d.get("showAcrossAllScreens", False)),
            show_name_labels_on_hover=bool(d.get("showNameLabelsOnHover", True)),
            always_on_top=bool(d.get("alwaysOnTop", False)),
        )


@dataclass
class TokenBaseline:
    day_key: str = ""
    claude_code_today: int = 0
    antigravity_today: int = 0
    initialized: bool = False

    def to_dict(self) -> dict:
        return {
            "dayKey": self.day_key,
            "claudeCodeToday": self.claude_code_today,
            "antigravityToday": self.antigravity_today,
            "initialized": self.initialized,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TokenBaseline":
        return cls(
            day_key=str(d.get("dayKey", "")),
            claude_code_today=int(d.get("claudeCodeToday", 0)),
            antigravity_today=int(d.get("antigravityToday", 0)),
            initialized=bool(d.get("initialized", False)),
        )


@dataclass
class RecentEvent:
    message: str
    timestamp: float


class GameStore:
    def __init__(self, save_path: Optional[Path] = None) -> None:
        self.save_path: Path = save_path or (get_app_data_dir() / "state.json")
        self.owned: List[OwnedPokemon] = []
        self.discovered_species_ids: Set[int] = set()
        self.discovered_shiny_ids: Set[int] = set()
        self.egg: EggState = EggState()
        self.settings: AppSettings = AppSettings()
        self.token_baseline: TokenBaseline = TokenBaseline()
        self.total_time_seconds: float = 0.0
        self.total_tokens_tracked: int = 0
        self.last_tick_ts: float = _now_apple_ts()

        self.today_claude_tokens: int = 0
        self.today_antigravity_tokens: int = 0
        self.last_token_scan_ts: Optional[float] = None
        self.recent_events: List[RecentEvent] = []

        # Callbacks
        self.on_state_changed: Optional[Callable[[], None]] = None
        self.on_pokemon_hatched: Optional[Callable[[OwnedPokemon, PokemonSpecies], None]] = None
        self.on_pokemon_evolved: Optional[
            Callable[[OwnedPokemon, PokemonSpecies, PokemonSpecies], None]
        ] = None
        self.on_tokens_gained: Optional[Callable[[int], None]] = None
        self.on_overlay_config_changed: Optional[Callable[[], None]] = None

        self._load_or_initialize()

    def _load_or_initialize(self) -> None:
        if self.save_path.is_file():
            try:
                with open(self.save_path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                self.owned = [OwnedPokemon.from_dict(x) for x in d.get("owned", [])]
                self.discovered_species_ids = {int(x) for x in d.get("discoveredSpeciesIds", [])}
                self.discovered_shiny_ids = {int(x) for x in d.get("discoveredShinyIds", [])}
                self.egg = EggState.from_dict(d.get("egg", {}))
                self.settings = AppSettings.from_dict(d.get("settings", {}))
                self.token_baseline = TokenBaseline.from_dict(d.get("tokenBaseline", {}))
                self.total_time_seconds = float(d.get("totalTimeSeconds", 0.0))
                self.total_tokens_tracked = int(d.get("totalTokensTracked", 0))
                self.last_tick_ts = float(d.get("lastTickDate", _now_apple_ts()))
                return
            except Exception:
                pass

        # Fresh start: hatch 1 welcome starter immediately
        sp, is_shiny = PokemonCatalog.shared().roll_random_hatch()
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
        self.push_event(f"첫 파트너 {sp.name_ko}{' ✨(이로치!)' if is_shiny else ''}가 합류했어요!")
        self.save_now()

    @property
    def roaming_pokemon(self) -> List[OwnedPokemon]:
        return [p for p in self.owned if p.is_roaming]

    @property
    def today_total_tokens(self) -> int:
        return self.today_claude_tokens + self.today_antigravity_tokens

    def apply_time_tick(self, now_apple_ts: Optional[float] = None) -> None:
        now_ts = _now_apple_ts() if now_apple_ts is None else now_apple_ts
        elapsed = now_ts - self.last_tick_ts
        if elapsed <= 0:
            return
        self.last_tick_ts = now_ts

        capped = min(elapsed, ProgressionConfig.MAX_OFFLINE_CATCHUP_HOURS * 3600.0)
        self.total_time_seconds += capped
        ep = (capped / 3600.0) * ProgressionConfig.EP_PER_HOUR * self.settings.pace_multiplier
        if ep > 0:
            self._add_progress_ep(time_ep=ep, token_ep=0.0)

    def apply_token_snapshot(
        self, day_key: str, claude_today: int, antigravity_today: int
    ) -> None:
        self.today_claude_tokens = claude_today
        self.today_antigravity_tokens = antigravity_today
        self.last_token_scan_ts = time.time()

        if not self.token_baseline.initialized:
            self.token_baseline = TokenBaseline(
                day_key=day_key,
                claude_code_today=claude_today,
                antigravity_today=antigravity_today,
                initialized=True,
            )
            self.save_now()
            self._emit_state_changed()
            return

        if self.token_baseline.day_key == day_key:
            delta_claude = max(0, claude_today - self.token_baseline.claude_code_today)
            delta_agy = max(0, antigravity_today - self.token_baseline.antigravity_today)
        else:
            delta_claude = min(max(0, claude_today), 150_000_000)
            delta_agy = min(max(0, antigravity_today), 150_000_000)

        self.token_baseline.day_key = day_key
        self.token_baseline.claude_code_today = claude_today
        self.token_baseline.antigravity_today = antigravity_today

        total_delta = delta_claude + delta_agy
        if total_delta <= 0:
            self._emit_state_changed()
            return

        self.total_tokens_tracked += total_delta
        token_ep = (
            (float(total_delta) / 1_000_000.0)
            * ProgressionConfig.EP_PER_MILLION_TOKENS
            * self.settings.pace_multiplier
        )
        self._add_progress_ep(time_ep=0.0, token_ep=token_ep)
        if self.on_tokens_gained:
            self.on_tokens_gained(total_delta)

    def _add_progress_ep(self, time_ep: float, token_ep: float) -> None:
        total_ep = time_ep + token_ep
        if total_ep <= 0:
            return

        self.egg.current_ep += total_ep
        self.egg.time_contributed_ep += time_ep
        self.egg.token_contributed_ep += token_ep

        if self.egg.current_ep >= self.egg.target_ep:
            overflow = min(self.egg.current_ep - self.egg.target_ep, self.egg.target_ep * 0.25)
            self._hatch_egg(overflow_ep=overflow)

        active = [p for p in self.owned if p.is_roaming and not p.is_mastered]
        if active:
            share = 1.0 / math.sqrt(float(len(active)))
            per_pet = total_ep * share
            for pet in active:
                pet.growth_ep += per_pet
                self._check_evolution(pet)

        self.save_now()
        self._emit_state_changed()

    def _hatch_egg(self, overflow_ep: float) -> None:
        sp, is_shiny = PokemonCatalog.shared().roll_random_hatch()
        should_roam = len(self.roaming_pokemon) < self.settings.max_roaming_count
        pet = OwnedPokemon(
            id=str(uuid.uuid4()).upper(),
            species_id=sp.id,
            is_shiny=is_shiny,
            hatched_at=_now_apple_ts(),
            growth_ep=0.0,
            is_roaming=should_roam,
        )
        self.owned.insert(0, pet)
        self.discovered_species_ids.add(sp.id)
        if is_shiny:
            self.discovered_shiny_ids.add(sp.id)

        self.egg = EggState(current_ep=overflow_ep)

        shiny_tag = " ✨이로치" if is_shiny else ""
        rarity_tag = " 🌟전설/환상!" if sp.rarity == "legendary" else ""
        self.push_event(f"알에서 {sp.name_ko}{shiny_tag} 부화!{rarity_tag}")
        if self.on_pokemon_hatched:
            self.on_pokemon_hatched(pet, sp)
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()

    def _check_evolution(self, pet: OwnedPokemon) -> None:
        cat = PokemonCatalog.shared()
        for _ in range(3):
            old_sp = cat.species(pet.species_id)
            if old_sp is None:
                break
            nxt = cat.next_evolution(old_sp, pet.id)
            if nxt is None:
                break
            ep_needed, evo = nxt
            if pet.growth_ep < ep_needed:
                break
            new_sp = cat.species(evo.to_id)
            if new_sp is None:
                break

            pet.species_id = new_sp.id
            self.discovered_species_ids.add(new_sp.id)
            if pet.is_shiny:
                self.discovered_shiny_ids.add(new_sp.id)

            self.push_event(f"✨ Lv.{evo.level} {old_sp.name_ko} → {new_sp.name_ko}(으)로 진화!")
            if self.on_pokemon_evolved:
                self.on_pokemon_evolved(pet, old_sp, new_sp)
            if self.on_overlay_config_changed:
                self.on_overlay_config_changed()

    def toggle_roaming(self, pet_id: str) -> None:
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
        self.enforce_roaming_limit()
        self.save_now()
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        self._emit_state_changed()

    def push_event(self, message: str) -> None:
        self.recent_events.insert(0, RecentEvent(message=message, timestamp=time.time()))
        if len(self.recent_events) > 12:
            self.recent_events = self.recent_events[:12]

    def _emit_state_changed(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    def save_now(self) -> None:
        payload = {
            "version": 1,
            "owned": [p.to_dict() for p in self.owned],
            "discoveredSpeciesIds": sorted(self.discovered_species_ids),
            "discoveredShinyIds": sorted(self.discovered_shiny_ids),
            "egg": self.egg.to_dict(),
            "settings": self.settings.to_dict(),
            "tokenBaseline": self.token_baseline.to_dict(),
            "totalTimeSeconds": self.total_time_seconds,
            "totalTokensTracked": self.total_tokens_tracked,
            "lastTickDate": self.last_tick_ts,
        }
        tmp = self.save_path.with_suffix(".json.tmp")
        try:
            self.save_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.save_path)
        except Exception:
            pass
