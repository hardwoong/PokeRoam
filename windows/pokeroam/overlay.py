"""Full-screen transparent 8-direction Pokémon roaming overlay for Windows (PySide6)."""
from __future__ import annotations

import ctypes
import math
import random
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from .catalog import GENDER_SYMBOL, PokemonCatalog, PokemonSpecialForm, PokemonSpecies
from .desktop_games import DesktopGames
from .friend_sync import VisitingGuest
from .game_state import GameStore, OwnedPokemon
from .l10n import L
from .living_desktop import (
    ARCHETYPE_PARAMS,
    deterministic_nature,
    nature_archetype,
)
from .sprite_manager import PokemonSpriteSet, QtSpriteManager
from .win_desktop import (
    IS_WINDOWS,
    WM_WINDOWPOSCHANGING,
    configure_overlay_window,
    force_bottom_in_wm_windowposchanging,
    pin_to_bottom_if_needed,
    set_click_through,
)


CLOUD_GRID = (
    "...........mm....mmmm.........",
    ".........mmwpmm.mwwppm........",
    "........mwpppppmwpppppm.......",
    ".......mppppprrpppprrrm.......",
    "....mmmpppprrrppprrrrrpmmmm...",
    "...mwpppprrrpwwpppprrpwppppm..",
    "..mpppppppppwppppprppppppprm..",
    "..mppprpwppppppprrpwpppprrrm..",
    "..mrrrrpppprrprrrrpppprrrrrm..",
    "..drrrrprrrrrrrrrrprrrrrrrmm..",
    "...ddddddddddddddddddddddddd..",
)
CLOUD_PALETTE = {"d": "#5E0F2A", "m": "#96183C", "r": "#CE2652", "p": "#F26082", "w": "#FFBECC"}


@lru_cache(maxsize=1)
def dynamax_cloud() -> QPixmap:
    img = QImage(len(CLOUD_GRID[0]), len(CLOUD_GRID), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    for y, row in enumerate(CLOUD_GRID):
        for x, ch in enumerate(row):
            if ch in CLOUD_PALETTE:
                img.setPixelColor(x, y, QColor(CLOUD_PALETTE[ch]))
    return QPixmap.fromImage(img)


@lru_cache(maxsize=48)
def enlarged(pm: QPixmap, times: int) -> QPixmap:
    """Whole-number enlargement. Shrinking it smoothly to the final size keeps all pixels equally wide."""
    return pm.scaled(pm.width() * times, pm.height() * times) if times > 1 else pm


@dataclass
class RoamingActor:
    pet_id: str
    species_id: int
    is_shiny: bool
    species: PokemonSpecies
    x: float
    y: float
    is_guest: bool = False
    guest_owner_nickname: Optional[str] = None
    guest_level: int = 1
    guest_gender: str = "genderless"
    nature: str = "hardy"
    companion_id: Optional[str] = None
    active_form_id: Optional[str] = None
    active_form: Optional[PokemonSpecialForm] = None
    sprite_set: Optional[PokemonSpriteSet] = None
    direction: int = 0  # 0:S, 1:SE, 2:E, 3:NE, 4:N, 5:NW, 6:W, 7:SW
    state: str = "idle"  # walking, idle, sleeping, hopping, dragging
    target_x: float = 0.0
    target_y: float = 0.0
    state_until: float = 0.0
    action: str = "Idle"
    frame_index: int = 0
    frame_elapsed: float = 0.0
    last_mouse_react: float = 0.0
    last_petting_friendship: float = 0.0
    walk_dist_accum: float = 0.0
    pending_walk_steps: int = 0
    bubble_text: str = ""
    bubble_until: float = 0.0
    zzz_phase: int = 0
    last_zzz: float = 0.0

    def show_bubble(self, text: str, duration: float, now: float) -> None:
        self.bubble_text = text
        self.bubble_until = now + duration


class RoamingOverlayWindow(QWidget):
    def __init__(self, store: GameStore, sprites: QtSpriteManager) -> None:
        super().__init__(None)
        self.store = store
        self.sprites = sprites
        self.actors: Dict[str, RoamingActor] = {}
        self.actor_order: List[str] = []
        self.dragged_id: Optional[str] = None
        self.drag_offset: Tuple[float, float] = (0.0, 0.0)
        self.games = DesktopGames(self)
        self._last_time = time.monotonic()
        self._last_social_check = 0.0
        self._next_social_allowed = self._last_time + 14.0
        self._click_through_state = True
        self._bottom_repin_tick = 0

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._apply_window_flags()

        self._bubble_font = QFont("Malgun Gothic", 9, QFont.Weight.Bold)
        self._name_font = QFont("Malgun Gothic", 8, QFont.Weight.DemiBold)

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS low-CPU loop
        self._timer.timeout.connect(self._step_frame)

        app = QApplication.instance()
        if app is not None:
            app.screenAdded.connect(lambda _s: self.rebuild_geometry())
            app.screenRemoved.connect(lambda _s: self.rebuild_geometry())

    def start(self) -> None:
        self.rebuild_geometry()
        self.sync_actors()
        self._timer.start()
        for sid in (132, 143):
            self.sprites.load_async(PokemonCatalog.shared().species(sid), False, lambda _: None)

    def _apply_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.store.settings.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags |= Qt.WindowType.WindowStaysOnBottomHint
        self.setWindowFlags(flags)

    def _hwnd(self) -> int:
        return int(self.winId())

    def rebuild_geometry(self) -> None:
        rect = self._compute_target_rect()
        if self.geometry() != rect:
            self.games.reset()
        self.setGeometry(rect)
        # Clamp existing actors inside new bounds
        margin = 48.0
        max_x = max(margin, rect.width() - margin)
        max_y = max(margin, rect.height() - margin)
        for actor in self.actors.values():
            actor.x = min(max(actor.x, margin), max_x)
            actor.y = min(max(actor.y, margin), max_y)

    def _compute_target_rect(self) -> QRect:
        screens = QApplication.screens()
        if not screens:
            return QRect(0, 0, 1920, 1080)
        if self.store.settings.show_across_all_screens:
            rect = QRect(screens[0].availableGeometry())
            for sc in screens[1:]:
                rect = rect.united(sc.availableGeometry())
            return rect
        primary = QApplication.primaryScreen() or screens[0]
        return QRect(primary.availableGeometry())

    def sync_actors(self) -> None:
        settings = self.store.settings
        self.games.settings_changed()
        if settings.is_hidden_by_boss_key:
            self.games.reset()
            self.hide()
            return

        # Re-apply window flags / z-order if always_on_top changed
        want_top = settings.always_on_top
        has_top = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if want_top != has_top:
            self._apply_window_flags()
            self.rebuild_geometry()

        if not self.isVisible():
            self.show()

        self.rebuild_geometry()
        configure_overlay_window(self._hwnd(), always_on_top=want_top, click_through=self._click_through_state)

        desired = self.store.roaming_pokemon
        desired_guests = self.store.visiting_guests
        desired_ids = {p.id for p in desired} | {g.friend_id for g in desired_guests}

        # Remove rested Pokémon & departed guests
        for pid in list(self.actors.keys()):
            if pid not in desired_ids:
                if self.dragged_id == pid:
                    self.dragged_id = None
                del self.actors[pid]
                self.actor_order = [x for x in self.actor_order if x != pid]

        w = max(self.width(), 200)
        h = max(self.height(), 200)
        now = time.monotonic()

        for pet in desired:
            sp = PokemonCatalog.shared().species(pet.species_id)
            if sp is None:
                continue
            existing = self.actors.get(pet.id)
            if existing is not None:
                if existing.species_id != pet.species_id or existing.active_form_id != pet.active_form_id:
                    existing.species_id = pet.species_id
                    existing.species = sp
                    existing.active_form_id = pet.active_form_id
                    existing.active_form = pet.active_special_form
                    existing.sprite_set = None
                    self._load_sprites(existing)
            else:
                sx = random.uniform(80.0, max(120.0, w - 80.0))
                sy = random.uniform(80.0, max(120.0, h - 80.0))
                actor = RoamingActor(
                    pet_id=pet.id,
                    species_id=pet.species_id,
                    is_shiny=pet.is_shiny,
                    species=sp,
                    x=sx,
                    y=sy,
                    nature=pet.nature or deterministic_nature(pet.id),
                    active_form_id=pet.active_form_id,
                    active_form=pet.active_special_form,
                    state="idle",
                    state_until=now + random.uniform(0.5, 2.0),
                )
                self.actors[pet.id] = actor
                self.actor_order.append(pet.id)
                self._load_sprites(actor)

        # Sync visiting friend guests (max 3)
        for guest in desired_guests:
            sp = PokemonCatalog.shared().species(guest.pet.species_id)
            if sp is None:
                continue
            g_form = sp.special_form(guest.pet.active_form_id) if guest.pet.active_form_id else None
            existing = self.actors.get(guest.friend_id)
            if existing is not None and existing.is_guest:
                existing.guest_owner_nickname = guest.friend_nickname
                existing.guest_level = guest.pet.level
                existing.guest_gender = guest.pet.gender
                if (
                    existing.species_id != guest.pet.species_id
                    or existing.active_form_id != guest.pet.active_form_id
                    or existing.is_shiny != guest.pet.is_shiny
                ):
                    existing.species_id = guest.pet.species_id
                    existing.species = sp
                    existing.is_shiny = guest.pet.is_shiny
                    existing.active_form_id = guest.pet.active_form_id
                    existing.active_form = g_form
                    existing.sprite_set = None
                    self._load_sprites(existing)
            else:
                sx = random.uniform(80.0, max(120.0, w - 80.0))
                sy = random.uniform(80.0, max(120.0, h - 80.0))
                actor = RoamingActor(
                    pet_id=guest.friend_id,
                    species_id=guest.pet.species_id,
                    is_shiny=guest.pet.is_shiny,
                    species=sp,
                    x=sx,
                    y=sy,
                    is_guest=True,
                    guest_owner_nickname=guest.friend_nickname,
                    guest_level=guest.pet.level,
                    guest_gender=guest.pet.gender,
                    nature=deterministic_nature(guest.friend_id),
                    active_form_id=guest.pet.active_form_id,
                    active_form=g_form,
                    state="idle",
                    state_until=now + random.uniform(0.5, 2.0),
                )
                self.actors[guest.friend_id] = actor
                self.actor_order.append(guest.friend_id)
                self._load_sprites(actor)

    def _load_sprites(self, actor: RoamingActor) -> None:
        pet_id = actor.pet_id
        species_id = actor.species_id
        form_id = actor.active_form_id

        def on_loaded(sprite_set: Optional[PokemonSpriteSet]) -> None:
            cur = self.actors.get(pet_id)
            if cur is None or cur.species_id != species_id or cur.active_form_id != form_id:
                return
            cur.sprite_set = sprite_set
            cur.frame_index = 0
            cur.frame_elapsed = 0.0

        self.sprites.load_async(actor.species, actor.is_shiny, on_loaded, special_form=actor.active_form)

    # MARK: - Celebrations

    def celebrate_hatch(self, pet: OwnedPokemon, species: PokemonSpecies) -> None:
        self.sync_actors()
        actor = self.actors.get(pet.id)
        if actor is None:
            return
        now = time.monotonic()
        actor.x = self.width() * 0.5 + random.uniform(-90.0, 90.0)
        actor.y = self.height() * 0.65
        actor.state = "hopping"
        actor.action = "Hop"
        actor.state_until = now + 3.2
        shiny = " ✨" if pet.is_shiny else ""
        actor.show_bubble(L(f"🥚 {species.name_ko}{shiny} 합류!", f"🥚 {species.name_en}{shiny} joined!"), 4.5, now)

    def celebrate_evolution(
        self, pet: OwnedPokemon, _old_sp: PokemonSpecies, new_sp: PokemonSpecies
    ) -> None:
        self.sync_actors()
        actor = self.actors.get(pet.id)
        if actor is None:
            return
        now = time.monotonic()
        actor.state = "hopping"
        actor.action = "Hop"
        actor.state_until = now + 3.5
        actor.show_bubble(L(f"✨ {new_sp.name_ko}(으)로 진화!", f"✨ Evolved into {new_sp.name_en}!"), 5.0, now)

    def celebrate_transform(self, pet: OwnedPokemon, form: PokemonSpecialForm) -> None:
        self.sync_actors()
        actor = self.actors.get(pet.id)
        if actor is None:
            return
        now = time.monotonic()
        actor.state = "hopping"
        actor.action = "Hop"
        actor.state_until = now + 3.2
        icon = "💎" if form.kind == "mega" else "🌋"
        actor.show_bubble(f"{icon} {form.display_name(actor.species)}!", 4.5, now)

    def celebrate_guest_arrival(self, guest: VisitingGuest) -> None:
        self.sync_actors()
        actor = self.actors.get(guest.friend_id)
        if actor is None:
            return
        now = time.monotonic()
        actor.state = "hopping"
        actor.action = "Hop"
        actor.state_until = now + 3.0
        actor.show_bubble(L(f"🤝 {guest.friend_nickname} 놀러옴!", f"🤝 {guest.friend_nickname} visited!"), 4.0, now)

    def celebrate_tokens(self, delta: int) -> None:
        if self.store.settings.is_hidden_by_boss_key or not self.actors:
            return
        now = time.monotonic()
        picks = [a for a in self.actors.values() if not self.games.frozen(a.pet_id)]
        random.shuffle(picks)
        label = f"⚡ +{delta / 1_000_000.0:.1f}M" if delta >= 1_000_000 else f"⚡ +{delta // 1000}K"
        for i, actor in enumerate(picks[:2]):
            if actor.state in ("sleeping", "dragging"):
                continue
            actor.state = "hopping"
            actor.action = "Hop"
            actor.state_until = now + 1.4
            if i == 0:
                actor.show_bubble(label, 2.2, now)

    # MARK: - Win32 Native Event Hook (Keep Strictly Below Normal App Windows)

    def nativeEvent(self, eventType, message):
        if IS_WINDOWS and not self.store.settings.always_on_top:
            if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                from ctypes import wintypes

                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == WM_WINDOWPOSCHANGING:
                    force_bottom_in_wm_windowposchanging(msg.lParam)
        return super().nativeEvent(eventType, message)

    # MARK: - Drag & Drop

    def _hit_test(self, lx: float, ly: float) -> Optional[RoamingActor]:
        scale = self.store.settings.sprite_scale
        for pid in reversed(self.actor_order):
            actor = self.actors.get(pid)
            if actor is None or self.games.reserved(pid):
                continue
            clip = actor.sprite_set.clip(actor.action) if actor.sprite_set else None
            fw = clip.frame_width if clip else 32
            fh = clip.frame_height if clip else 32
            half_w = max(fw * scale * 0.42, 24.0)
            half_h = max(fh * scale * 0.45, 24.0)
            if abs(lx - actor.x) <= half_w and abs(ly - actor.y) <= half_h:
                return actor
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pt = event.position()
        if self.games.click(pt.toPoint()):
            return
        if self.games.pond and self.games.fisher and self.games.pond.contains(pt.toPoint()):
            actor = self.actors.get(self.games.fisher)
            self.games.release()
            if actor:
                actor.x, actor.y = pt.x(), pt.y()
        else:
            actor = self._hit_test(pt.x(), pt.y())
        if actor and self.games.frozen(actor.pet_id):
            return
        if actor is None:
            return
        now = time.monotonic()
        self.dragged_id = actor.pet_id
        self.drag_offset = (actor.x - pt.x(), actor.y - pt.y())
        actor.state = "dragging"
        actor.action = "Hop"
        actor.direction = 0
        actor.frame_index = 0
        actor.frame_elapsed = 0.0
        actor.show_bubble("!", 1.0, now)

        # Bring dragged Pokémon to top of draw order
        self.actor_order = [x for x in self.actor_order if x != actor.pet_id] + [actor.pet_id]
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._set_click_through(False)

    def mouseMoveEvent(self, event) -> None:
        if self.dragged_id is None:
            return
        actor = self.actors.get(self.dragged_id)
        if actor is None:
            return
        pt = event.position()
        margin = 28.0
        actor.x = min(max(pt.x() + self.drag_offset[0], margin), max(margin, self.width() - margin))
        actor.y = min(max(pt.y() + self.drag_offset[1], margin), max(margin, self.height() - margin))

    def mouseReleaseEvent(self, event) -> None:
        if self.dragged_id is None:
            return
        actor = self.actors.get(self.dragged_id)
        self.dragged_id = None
        self.unsetCursor()
        if actor is not None:
            now = time.monotonic()
            actor.state = "hopping"
            actor.action = "Hop"
            actor.state_until = now + 0.9
            actor.frame_index = 0
            actor.frame_elapsed = 0.0
            actor.last_mouse_react = now
            self.games.drop(actor)
            actor.show_bubble("✨♥" if actor.is_shiny else "♥", 1.4, now)

    def _set_click_through(self, enabled: bool) -> None:
        if enabled != self._click_through_state:
            self._click_through_state = enabled
            set_click_through(self._hwnd(), enabled)

    # MARK: - 30 FPS Animation & AI Loop

    def _step_frame(self) -> None:
        settings = self.store.settings
        if settings.is_hidden_by_boss_key or not self.isVisible():
            return

        now = time.monotonic()
        dt = min(max(now - self._last_time, 0.001), 0.1)
        self._last_time = now

        # Periodically ensure HWND_BOTTOM in desktop mode
        self._bottom_repin_tick += 1
        if self._bottom_repin_tick >= 45:
            self._bottom_repin_tick = 0
            pin_to_bottom_if_needed(self._hwnd(), settings.always_on_top)

        gpos = QCursor.pos()
        local_mouse = self.mapFromGlobal(gpos)
        mx, my = float(local_mouse.x()), float(local_mouse.y())

        # Dynamic click-through: accept mouse ONLY when dragging or hovering directly over a Pokémon
        self.games.step(now, dt)
        should_accept = (self.dragged_id is not None or self._hit_test(mx, my) is not None
                         or self.games.hit(local_mouse) is not None or bool(
                             self.games.fisher and self.games.pond.contains(local_mouse)))
        self._set_click_through(not should_accept)

        margin = 46.0
        min_x, min_y = margin, margin
        max_x = max(min_x + 100.0, self.width() - margin)
        max_y = max(min_y + 100.0, self.height() - margin)
        base_speed = 56.0 * settings.walk_speed

        for pid in self.actor_order:
            actor = self.actors.get(pid)
            if actor is None or self.games.frozen(pid):
                continue
            is_dragged = pid == self.dragged_id
            dist_mouse = math.hypot(mx - actor.x, my - actor.y)
            arch = nature_archetype(actor.nature)
            speed_mult = ARCHETYPE_PARAMS.get(arch, (1.0, 0.64, 0.23))[0]
            actor_speed = base_speed * speed_mult

            if not is_dragged and settings.mouse_reaction_enabled:
                if arch == "timid" and 34.0 <= dist_mouse < 82.0 and (now - actor.last_mouse_react) > 12.0:
                    actor.last_mouse_react = now
                    dx_m = actor.x - mx
                    dy_m = actor.y - my
                    ln = max(math.hypot(dx_m, dy_m), 1.0)
                    actor.target_x = min(max(actor.x + (dx_m / ln) * 115.0, min_x), max_x)
                    actor.target_y = min(max(actor.y + (dy_m / ln) * 115.0, min_y), max_y)
                    actor.state = "walking"
                    actor.action = "Walk"
                    actor.show_bubble("💦", 1.3, now)
                elif dist_mouse < 34.0 and (now - actor.last_mouse_react) > 7.5:
                    actor.last_mouse_react = now
                    actor.state = "hopping"
                    actor.action = "Hop"
                    actor.state_until = now + 1.15
                    actor.frame_index = 0
                    actor.frame_elapsed = 0.0
                    heart = "✨♥" if actor.is_shiny else ("♥♪" if arch == "jolly" else "♥")
                    actor.show_bubble(heart, 1.4, now)
                    if not actor.is_guest and now - actor.last_petting_friendship >= 60.0:
                        actor.last_petting_friendship = now
                        self.store.record_petting(actor.pet_id)

            if actor.state == "dragging":
                actor.action = "Hop"
            elif actor.state == "walking":
                dx = actor.target_x - actor.x
                dy = actor.target_y - actor.y
                dist = math.hypot(dx, dy)
                if dist < 6.0:
                    actor.x, actor.y = actor.target_x, actor.target_y
                    self._pick_next_behavior(actor, min_x, min_y, max_x, max_y, now)
                else:
                    step = min(dist, actor_speed * dt)
                    actor.x += (dx / dist) * step
                    actor.y += (dy / dist) * step
                    actor.direction = self._direction8_qt(dx, dy)
                    actor.action = "Walk"

                    if not actor.is_guest:
                        actor.walk_dist_accum += step
                        if actor.walk_dist_accum >= 48.0:
                            gained = int(actor.walk_dist_accum // 48.0)
                            actor.walk_dist_accum -= gained * 48.0
                            actor.pending_walk_steps += gained
                            if actor.pending_walk_steps >= 10:
                                flush = actor.pending_walk_steps
                                actor.pending_walk_steps = 0
                                self.store.record_walk_steps(actor.pet_id, flush)
            elif actor.state == "walking_to_nap":
                dx = actor.target_x - actor.x
                dy = actor.target_y - actor.y
                dist = math.hypot(dx, dy)
                if dist < 8.0:
                    actor.x, actor.y = actor.target_x, actor.target_y
                    actor.state = "sleeping"
                    actor.action = "Sleep"
                    actor.state_until = now + random.uniform(10.0, 18.0)
                    actor.frame_index = 0
                    actor.frame_elapsed = 0.0
                    actor.last_zzz = now
                    actor.show_bubble("💤♥", 2.0, now)
                else:
                    step = min(dist, actor_speed * 0.9 * dt)
                    actor.x += (dx / dist) * step
                    actor.y += (dy / dist) * step
                    actor.direction = self._direction8_qt(dx, dy)
                    actor.action = "Walk"
            elif actor.state == "chasing":
                target_actor = self.actors.get(actor.companion_id or "")
                if now >= actor.state_until or target_actor is None:
                    actor.state = "hopping"
                    actor.action = "Hop"
                    actor.state_until = now + 0.9
                    actor.show_bubble("♥", 1.2, now)
                else:
                    dx = target_actor.x - actor.x
                    dy = target_actor.y - actor.y
                    dist = math.hypot(dx, dy)
                    if dist > 44.0:
                        step = min(dist - 36.0, actor_speed * 1.28 * dt)
                        actor.x += (dx / dist) * step
                        actor.y += (dy / dist) * step
                        actor.direction = self._direction8_qt(dx, dy)
                        actor.action = "Walk"
                    else:
                        actor.action = "Hop"
            elif actor.state == "idle":
                actor.action = "Idle"
                if now >= actor.state_until:
                    self._pick_next_behavior(actor, min_x, min_y, max_x, max_y, now)
            elif actor.state == "sleeping":
                actor.action = "Sleep"
                if now - actor.last_zzz > 1.3:
                    actor.last_zzz = now
                    actor.zzz_phase = (actor.zzz_phase + 1) % 3
                    actor.show_bubble(["z", "zZ", "zZz"][actor.zzz_phase], 1.4, now)
                if now >= actor.state_until:
                    actor.bubble_text = ""
                    self._pick_next_behavior(actor, min_x, min_y, max_x, max_y, now)
            elif actor.state == "hopping":
                actor.action = "Hop"
                if now >= actor.state_until:
                    self._pick_next_behavior(actor, min_x, min_y, max_x, max_y, now)

            if actor.bubble_text and now >= actor.bubble_until:
                actor.bubble_text = ""

            clip = actor.sprite_set.clip(actor.action) if actor.sprite_set else None
            if clip is not None and clip.frame_count > 0:
                actor.frame_elapsed += dt
                dur = clip.duration_seconds(actor.frame_index)
                if actor.frame_elapsed >= dur:
                    actor.frame_elapsed -= dur
                    actor.frame_index = (actor.frame_index + 1) % clip.frame_count

        self.update()

        if now - self._last_social_check >= 1.2 and now >= self._next_social_allowed and len(self.actors) >= 2 and self.dragged_id is None:
            self._last_social_check = now
            self._try_social_interaction(min_x, min_y, max_x, max_y, now)

    def _try_social_interaction(
        self, min_x: float, min_y: float, max_x: float, max_y: float, now: float
    ) -> None:
        all_actors = [a for a in self.actors.values() if not self.games.frozen(a.pet_id)]
        random.shuffle(all_actors)
        if len(all_actors) < 2:
            return

        # 1. Co-Nap
        sleeper = next((a for a in all_actors if a.state == "sleeping"), None)
        if sleeper is not None:
            for a in all_actors:
                if a.pet_id == sleeper.pet_id or nature_archetype(a.nature) == "carefree":
                    continue
                if a.state not in ("walking", "idle"):
                    continue
                dist = math.hypot(a.x - sleeper.x, a.y - sleeper.y)
                arch = nature_archetype(a.nature)
                if 48.0 < dist < 340.0 and (arch in ("lonely", "relaxed") or random.random() < 0.25):
                    offset_x = 38.0 if a.x >= sleeper.x else -38.0
                    a.target_x = min(max(sleeper.x + offset_x, min_x), max_x)
                    a.target_y = min(max(sleeper.y, min_y), max_y)
                    a.companion_id = sleeper.pet_id
                    a.state = "walking_to_nap"
                    a.action = "Walk"
                    self._next_social_allowed = now + random.uniform(28.0, 45.0)
                    self.store.record_social_interaction_diary(
                        "🌙",
                        f"{sleeper.species.name_ko} 옆에서 {a.species.name_ko}이(가) 함께 낮잠을 잤어요.",
                        f"{a.species.name_en} curled up for a nap next to {sleeper.species.name_en}.",
                    )
                    return

        # 2. Playful Chase
        for chaser in all_actors:
            if nature_archetype(chaser.nature) not in ("playful", "jolly") or chaser.state != "walking":
                continue
            for runner in all_actors:
                if runner.pet_id == chaser.pet_id or nature_archetype(runner.nature) == "carefree" or runner.state != "walking":
                    continue
                if math.hypot(runner.x - chaser.x, runner.y - chaser.y) < 230.0:
                    dur = random.uniform(3.2, 4.5)
                    runner.target_x = min(max(runner.x + (runner.x - chaser.x) * 0.9, min_x), max_x)
                    runner.target_y = min(max(runner.y + (runner.y - chaser.y) * 0.9, min_y), max_y)
                    runner.state = "walking"
                    chaser.companion_id = runner.pet_id
                    chaser.state = "chasing"
                    chaser.state_until = now + dur
                    chaser.show_bubble("♪", 1.6, now)
                    self._next_social_allowed = now + random.uniform(24.0, 40.0)
                    self.store.record_social_interaction_diary(
                        "🎵",
                        f"{chaser.species.name_ko}와(과) {runner.species.name_ko}이(가) 바탕화면에서 술래잡기를 했어요!",
                        f"{chaser.species.name_en} and {runner.species.name_en} played tag across the desktop!",
                    )
                    return

        # 3. Friendly Greet
        for i in range(len(all_actors)):
            a = all_actors[i]
            if a.state != "walking":
                continue
            for j in range(i + 1, len(all_actors)):
                b = all_actors[j]
                if b.state != "walking":
                    continue
                if math.hypot(a.x - b.x, a.y - b.y) < 68.0:
                    a.direction = self._direction8_qt(b.x - a.x, b.y - a.y)
                    b.direction = self._direction8_qt(a.x - b.x, a.y - b.y)
                    a.state = "hopping"
                    b.state = "hopping"
                    a.action = "Hop"
                    b.action = "Hop"
                    a.state_until = now + 1.2
                    b.state_until = now + 1.2
                    a.show_bubble("♪", 1.3, now)
                    self._next_social_allowed = now + random.uniform(20.0, 34.0)
                    return

    def _pick_next_behavior(
        self,
        actor: RoamingActor,
        min_x: float,
        min_y: float,
        max_x: float,
        max_y: float,
        now: float,
    ) -> None:
        arch = nature_archetype(actor.nature)
        _spd, walk_w, idle_w = ARCHETYPE_PARAMS.get(arch, (1.0, 0.64, 0.23))
        roll = random.random()
        if roll < walk_w:
            if arch == "lonely" and len(self.actors) >= 2 and random.random() < 0.55:
                buddies = [a for a in self.actors.values() if a.pet_id != actor.pet_id]
                if buddies:
                    buddy = random.choice(buddies)
                    actor.target_x = min(max(buddy.x + random.uniform(-85.0, 85.0), min_x), max_x)
                    actor.target_y = min(max(buddy.y + random.uniform(-70.0, 70.0), min_y), max_y)
                    actor.state = "walking"
                    actor.action = "Walk"
                    return
            max_rx = 220.0 if arch == "hasty" else (260.0 if arch == "relaxed" else 420.0)
            max_ry = 180.0 if arch == "hasty" else (220.0 if arch == "relaxed" else 340.0)
            rx = min((max_x - min_x) * 0.45, max_rx)
            ry = min((max_y - min_y) * 0.45, max_ry)
            actor.target_x = min(max(actor.x + random.uniform(-rx, rx), min_x), max_x)
            actor.target_y = min(max(actor.y + random.uniform(-ry, ry), min_y), max_y)
            actor.state = "walking"
            actor.action = "Walk"
        elif roll < (walk_w + idle_w):
            actor.state = "idle"
            actor.action = "Idle"
            lo, hi = (3.5, 7.5) if arch == "cautious" else ((1.0, 2.5) if arch == "hasty" else (2.0, 5.5))
            actor.state_until = now + random.uniform(lo, hi)
            actor.frame_index = 0
            actor.frame_elapsed = 0.0
        else:
            actor.state = "sleeping"
            actor.action = "Sleep"
            lo, hi = (11.0, 22.0) if arch == "relaxed" else (7.0, 15.0)
            actor.state_until = now + random.uniform(lo, hi)
            actor.frame_index = 0
            actor.frame_elapsed = 0.0
            actor.last_zzz = 0.0

    @staticmethod
    def _direction8_qt(dx: float, dy: float) -> int:
        # Qt +y is South (down), so negate dy to map to standard SpriteCollab 0:S..7:SW
        angle_deg = math.degrees(math.atan2(-dy, dx))
        norm = (angle_deg + 90.0) % 360.0
        return int((norm + 22.5) / 45.0) % 8

    # MARK: - Rendering

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        settings = self.store.settings
        scale = settings.sprite_scale
        now = time.monotonic()
        local_mouse = self.mapFromGlobal(QCursor.pos())
        mx, my = float(local_mouse.x()), float(local_mouse.y())
        owned_by_id = {p.id: p for p in self.store.owned}

        for pid in self.actor_order:
            actor = self.actors.get(pid)
            if actor is None or actor.sprite_set is None or self.games.reserved(pid):
                continue
            clip = actor.sprite_set.clip(actor.action)
            if clip is None:
                continue
            pm: Optional[QPixmap] = clip.frame(actor.direction, actor.frame_index)
            if pm is None or pm.isNull():
                continue

            is_dragged = pid == self.dragged_id
            form = actor.active_form
            if form is not None and not actor.sprite_set.is_front_art:
                if form.kind == "gmax":
                    form_boost = 1.28 if form.has_custom_sprite else 1.55
                else:
                    form_boost = 1.06 if form.has_custom_sprite else 1.22
            else:
                form_boost = 1.0
            w = clip.frame_width * scale * form_boost
            h = clip.frame_height * scale * form_boost

            # Ground shadow
            shadow_scale = 0.72 if is_dragged else 1.0
            sw = max(w * 0.44, 18.0) * shadow_scale
            sh = max(sw * 0.34, 6.0) * shadow_scale
            sy = actor.y + h * 0.33 + (8.0 if is_dragged else 0.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 32 if is_dragged else 58))
            painter.drawEllipse(QPointF(actor.x, sy), sw * 0.5, sh * 0.5)

            # Dynamax clouds. They pass behind the body on the far half of their circle.
            lift_y = -12.0 if is_dragged else 0.0
            clouds = []
            if form is not None and form.kind == "gmax":
                for ci in range(3):
                    phase = now * 1.1 + ci * (2.0 * math.pi / 3.0)
                    pixel = scale * (0.5 if ci == 1 else 0.75)
                    cw, ch = 30 * pixel, 11 * pixel
                    cx = actor.x + math.cos(phase) * w * 0.36
                    cy = actor.y - h * 0.46 - math.sin(phase) * 6.0 + lift_y
                    clouds.append((math.sin(phase) > 0, QRectF(cx - cw / 2, cy - ch / 2, cw, ch)))
                cloud = dynamax_cloud()
                for behind, rect in clouds:
                    if behind:
                        painter.drawPixmap(rect, cloud, QRectF(cloud.rect()))

            # Pixel-crisp sprite
            painter.save()
            if actor.sprite_set.is_front_art:
                ratio = w * self.devicePixelRatioF() / pm.width()
                if abs(ratio - round(ratio)) > 0.01:
                    pm = enlarged(pm, math.ceil(ratio))
                    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                painter.translate(round(actor.x), round(actor.y + lift_y))
            else:
                painter.translate(actor.x, actor.y + lift_y)
            if is_dragged:
                painter.rotate(math.sin(now * 14.0) * 6.5)
                painter.scale(1.12, 1.12)
            painter.drawPixmap(QRectF(-w * 0.5, -h * 0.5, w, h), pm, QRectF(pm.rect()))
            painter.restore()

            for behind, rect in clouds:
                if not behind:
                    painter.drawPixmap(rect, cloud, QRectF(cloud.rect()))

            # Speech bubble
            if actor.bubble_text:
                self._draw_pill(
                    painter,
                    actor.bubble_text,
                    actor.x,
                    actor.y - h * 0.56 - (20.0 if is_dragged else 10.0),
                    self._bubble_font,
                    QColor(20, 108, 132, 200) if actor.is_guest else QColor(0, 0, 0, 175),
                )

            # Hover name + level tag
            dist_mouse = math.hypot(mx - actor.x, my - actor.y)
            if settings.show_name_labels_on_hover and (is_dragged or dist_mouse < 46.0):
                shiny = "✨ " if actor.is_shiny else ""
                f_prefix = ("💎 " if form.kind == "mega" else "🌋 ") if form else ""
                d_name = form.display_name(actor.species) if form else actor.species.display_name
                if actor.is_guest:
                    owner = actor.guest_owner_nickname or L("친구", "Friend")
                    g_sym = f" {GENDER_SYMBOL.get(actor.guest_gender, '')}" if GENDER_SYMBOL.get(actor.guest_gender) else ""
                    tag = f"🤝 [{owner}] {f_prefix}{shiny}{d_name}{g_sym} Lv.{actor.guest_level}"
                    bg_c = QColor(20, 108, 132, 190)
                else:
                    pet = owned_by_id.get(pid)
                    lvl = pet.level if pet else 1
                    g_sym = f" {pet.gender_symbol}" if (pet and pet.gender_symbol) else ""
                    tag = f"{f_prefix}{shiny}{d_name}{g_sym} Lv.{lvl}"
                    bg_c = QColor(0, 0, 0, 150)
                self._draw_pill(
                    painter,
                    tag,
                    actor.x,
                    actor.y + h * 0.45 + (16.0 if is_dragged else 10.0),
                    self._name_font,
                    bg_c,
                )

        self.games.paint(painter, now)
        painter.end()

    @staticmethod
    def _draw_pill(
        painter: QPainter, text: str, cx: float, cy: float, font: QFont, bg: QColor
    ) -> None:
        painter.setFont(font)
        fm = QFontMetrics(font)
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        bw = tw + 14.0
        bh = th + 6.0
        rect = QRectF(cx - bw * 0.5, cy - bh * 0.5, bw, bh)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, 6.0, 6.0)
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
