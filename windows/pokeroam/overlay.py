"""Transparent 8-direction Pokémon roaming overlay for Windows (PySide6), one window for each monitor."""
from __future__ import annotations

import ctypes
import math
import random
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor, QCursor, QFont, QFontMetrics, QImage, QPainter, QPixmap, QRegion, QTransform,
)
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
    windows_in_front,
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


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), max(low, high))


@dataclass(frozen=True)
class Monitor:
    """Qt keeps the real position of a monitor and divides only its size by the scale. Monitors with different
    scales therefore have gaps between them in Qt coordinates, and nothing placed in a gap can be seen."""
    area: QRect  # Without the taskbar
    full: QRect
    ratio: float

    def bounds(self, margin: float = 46.0) -> Tuple[float, float, float, float]:
        a = self.area
        left, top = a.x() + margin, a.y() + margin
        return left, top, max(left + 100.0, a.x() + a.width() - margin), max(top + 100.0, a.y() + a.height() - margin)

    def pixels(self) -> QRectF:
        return QRectF(self.full.x(), self.full.y(), self.full.width() * self.ratio, self.full.height() * self.ratio)

    def to_pixels(self, x: float, y: float) -> Tuple[float, float]:
        o = self.full.topLeft()
        return o.x() + (x - o.x()) * self.ratio, o.y() + (y - o.y()) * self.ratio

    def from_pixels(self, x: float, y: float) -> Tuple[float, float]:
        o = self.full.topLeft()
        return o.x() + (x - o.x()) / self.ratio, o.y() + (y - o.y()) / self.ratio


@dataclass(frozen=True)
class Door:
    """The way from the edge of one monitor to the edge of the next, and where the walk goes on to."""
    monitor: Monitor
    x: float
    y: float
    target_x: float
    target_y: float


@dataclass
class Look:
    """Everything drawn for one Pokémon in one frame. A look equal to the last one needs no new drawing."""
    pixmap: QPixmap
    is_front_art: bool
    body: Tuple[float, float, float, float]  # Middle, width and height
    tilt: float
    grow: float
    shadow: Tuple[float, float, float, float, int]
    clouds: tuple
    pills: tuple
    bounds: QRect = field(default_factory=QRect)

    def transform(self) -> QTransform:
        t = QTransform.fromTranslate(self.body[0], self.body[1])
        t.rotate(self.tilt)
        return t.scale(self.grow, self.grow)

    def measure(self) -> "Look":
        _, _, w, h = self.body
        rect = self.transform().mapRect(QRectF(-w * 0.5, -h * 0.5, w, h))
        rect = rect.united(QRectF(*self.shadow[:4]))
        for _, *cloud in self.clouds:
            rect = rect.united(QRectF(*cloud))
        for *_, x, y, pw, ph in self.pills:
            rect = rect.united(QRectF(x, y, pw, ph))
        self.bounds = rect.toAlignedRect().adjusted(-2, -2, 2, 2)
        return self


def merged(rects: List[QRect]) -> List[QRect]:
    """Joins the rectangles that touch each other."""
    out: List[QRect] = []
    for r in rects:
        i = 0
        while i < len(out):
            if out[i].intersects(r):
                r = r.united(out.pop(i))
                i = 0
            else:
                i += 1
        out.append(r)
    return out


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
    monitor: Optional[Monitor] = None
    door: Optional[Door] = None  # Set while the target is an edge that leads to another monitor

    def show_bubble(self, text: str, duration: float, now: float) -> None:
        self.bubble_text = text
        self.bubble_until = now + duration


class OverlayPane(QWidget):
    """A transparent window over one monitor. It shows the part of the overlay that lies there."""

    def __init__(self, overlay: "RoamingOverlay", monitor: Monitor, screen, on_top: bool) -> None:
        super().__init__(None)
        self.overlay = overlay
        self.on_top = on_top
        self.covered = False
        self._click_through = True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        # No WindowStaysOnBottomHint: Qt would push the window back down when an event raises it.
        # nativeEvent and configure keep it at the bottom.
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        self.setWindowFlags(flags | Qt.WindowType.WindowStaysOnTopHint if on_top else flags)
        self.setScreen(screen)
        self.setGeometry(monitor.area)

    def configure(self) -> None:
        configure_overlay_window(int(self.winId()), always_on_top=self.on_top, click_through=self._click_through)

    def set_click_through(self, enabled: bool) -> None:
        if enabled != self._click_through:
            self._click_through = enabled
            set_click_through(int(self.winId()), enabled)

    def refresh(self, rects: List[QRect]) -> None:
        """Windows takes one rectangle at a time for a transparent window. Pokémon that are far apart are
        sent one by one, because a single rectangle around all of them could be most of the monitor."""
        if self.covered:
            return
        mine = self.geometry()
        for r in merged([r.intersected(mine) for r in rects if r.intersects(mine)]):
            self.repaint(r.translated(-mine.topLeft()))

    def paintEvent(self, event) -> None:
        origin = self.geometry().topLeft()
        painter = QPainter(self)
        try:
            painter.translate(-origin)
            self.overlay.paint(painter, event.rect().translated(origin), self.devicePixelRatioF())
        finally:
            painter.end()

    # Keep strictly below normal app windows
    def nativeEvent(self, eventType, message):
        if IS_WINDOWS and not self.on_top:
            if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                from ctypes import wintypes

                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == WM_WINDOWPOSCHANGING:
                    force_bottom_in_wm_windowposchanging(msg.lParam)
        return super().nativeEvent(eventType, message)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.overlay.press(event.position() + QPointF(self.geometry().topLeft()))
            if self.overlay.dragged_id is not None:
                self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, _event) -> None:
        self.overlay.drag(QCursor.pos())

    def mouseReleaseEvent(self, _event) -> None:
        self.unsetCursor()
        self.overlay.release()


class RoamingOverlay(QObject):
    """Moves the Pokémon in Qt's desktop coordinates and tells the windows what to draw again."""

    def __init__(self, store: GameStore, sprites: QtSpriteManager) -> None:
        super().__init__()
        self.store = store
        self.sprites = sprites
        self.monitors: List[Monitor] = [Monitor(QRect(0, 0, 1920, 1080), QRect(0, 0, 1920, 1080), 1.0)]
        self.panes: List[OverlayPane] = []
        self.actors: Dict[str, RoamingActor] = {}
        self.actor_order: List[str] = []
        self.dragged_id: Optional[str] = None
        self.drag_offset: Tuple[float, float] = (0.0, 0.0)
        self.raised = False  # True while an event is shown above the other windows
        self.games = DesktopGames(self)
        self._looks: Dict[str, Look] = {}
        self._parts: dict = {}
        self._last_time = time.monotonic()
        self._last_social_check = 0.0
        self._next_social_allowed = self._last_time + 14.0
        self._tick = 0

        self._bubble_font = QFont("Malgun Gothic", 9, QFont.Weight.Bold)
        self._name_font = QFont("Malgun Gothic", 8, QFont.Weight.DemiBold)

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS low-CPU loop
        self._timer.timeout.connect(self._step_frame)

        app = QApplication.instance()
        if app is not None:
            app.screenAdded.connect(self._screens_changed)
            app.screenRemoved.connect(self._screens_changed)

    def start(self) -> None:
        self.sync_actors()
        self._timer.start()
        for sid in (132, 143):
            self.sprites.load_async(PokemonCatalog.shared().species(sid), False, lambda _: None)

    def close(self) -> None:
        self._timer.stop()
        self._drop_panes()

    # MARK: - Monitors

    def _screens_changed(self, _screen) -> None:
        self.rebuild_geometry(force=True)

    def _find_monitors(self) -> list:
        """The monitors to roam on with their screens. The main one comes first."""
        primary = QApplication.primaryScreen()
        if primary is None:
            return []
        screens = [primary]
        if self.store.settings.show_across_all_screens:
            screens += [s for s in QApplication.screens() if s is not primary]
        return [(Monitor(s.availableGeometry(), s.geometry(), s.devicePixelRatio()), s) for s in screens]

    @property
    def on_top(self) -> bool:
        return self.store.settings.always_on_top or self.raised

    def _raise(self, raised: bool) -> None:
        """Puts the windows above all others or back on the desktop. The keyboard stays with the app in use."""
        if raised == self.raised:
            return
        self.raised = raised
        for pane in self.panes:
            pane.on_top = self.on_top
            pane.configure()
        self._check_covered()

    def _drop_panes(self) -> None:
        panes, self.panes = self.panes, []
        for pane in panes:
            pane.hide()
            pane.deleteLater()

    def rebuild_geometry(self, force: bool = False) -> None:
        found = self._find_monitors()
        monitors = [m for m, _ in found]
        on_top = self.on_top
        moved = monitors != self.monitors
        if not found or not (force or moved or not self.panes or self.panes[0].on_top != on_top):
            return
        if moved:
            self.games.reset()
        self.release()
        self.monitors = monitors
        self._drop_panes()
        self.panes = [OverlayPane(self, m, screen, on_top) for m, screen in found]
        if not self.store.settings.is_hidden_by_boss_key:
            for pane in self.panes:
                pane.show()
                pane.configure()
        for actor in self.actors.values():
            self._settle(actor)

    def _settle(self, actor: RoamingActor) -> None:
        """Puts a Pokémon on the monitor it stands on, or on the closest one if that is gone."""
        def distance(m: Monitor) -> float:
            left, top, right, bottom = m.bounds(0.0)
            return math.hypot(actor.x - clamp(actor.x, left, right), actor.y - clamp(actor.y, top, bottom))

        actor.monitor = min(self.monitors, key=distance)
        left, top, right, bottom = actor.monitor.bounds(48.0)
        actor.x, actor.y = clamp(actor.x, left, right), clamp(actor.y, top, bottom)
        self._walk_to(actor, actor.target_x, actor.target_y)

    def _place(self) -> dict:
        """A random place for a Pokémon that has just come out. Larger monitors get more of them."""
        areas = [m.area for m in self.monitors]
        monitor = random.choices(self.monitors, [max(1, a.width() * a.height()) for a in areas])[0]
        a = monitor.area
        return {
            "monitor": monitor,
            "x": a.x() + random.uniform(80.0, max(120.0, a.width() - 80.0)),
            "y": a.y() + random.uniform(80.0, max(120.0, a.height() - 80.0)),
        }

    def _walk_to(self, actor: RoamingActor, x: float, y: float) -> None:
        """Sets the target. One past the edge leads to the monitor next to it, or stops before the edge if there is none."""
        actor.door = None
        if len(self.monitors) > 1 and self._through_door(actor, x, y):
            return
        left, top, right, bottom = actor.monitor.bounds()
        actor.target_x, actor.target_y = clamp(x, left, right), clamp(y, top, bottom)

    def _through_door(self, actor: RoamingActor, x: float, y: float) -> bool:
        here = actor.monitor
        left, top, right, bottom = here.bounds(0.0)
        dx, dy = x - actor.x, y - actor.y
        sides = []  # Share of the way at which the path leaves on each side
        if x > right and dx > 0:
            sides.append(((right - actor.x) / dx, 1, 0))
        if x < left and dx < 0:
            sides.append(((left - actor.x) / dx, -1, 0))
        if y > bottom and dy > 0:
            sides.append(((bottom - actor.y) / dy, 0, 1))
        if y < top and dy < 0:
            sides.append(((top - actor.y) / dy, 0, -1))
        if not sides:
            return False
        share, side_x, side_y = min(sides)
        share = max(share, 0.0)
        edge_x, edge_y = actor.x + dx * share, actor.y + dy * share
        # Look just past the real edge of the monitor. The taskbar may lie in between.
        px, py = here.to_pixels(edge_x, edge_y)
        whole = here.pixels()
        if side_x:
            px = whole.right() + 2 if side_x > 0 else whole.left() - 2
        else:
            py = whole.bottom() + 2 if side_y > 0 else whole.top() - 2
        there = next((m for m in self.monitors if m is not here and m.pixels().contains(QPointF(px, py))), None)
        if there is None:
            return False
        in_x, in_y = there.from_pixels(px, py)
        left, top, right, bottom = there.bounds(0.0)
        if side_x:
            in_x, in_y = left if side_x > 0 else right, clamp(in_y, top, bottom)
        else:
            in_x, in_y = clamp(in_x, left, right), top if side_y > 0 else bottom
        left, top, right, bottom = there.bounds()
        actor.door = Door(there, in_x, in_y,
                          clamp(in_x + x - edge_x, left, right), clamp(in_y + y - edge_y, top, bottom))
        actor.target_x, actor.target_y = edge_x, edge_y
        return True

    def _check_covered(self) -> None:
        """Nothing is drawn on a monitor that other windows hide completely. The Pokémon keep walking."""
        frames = {} if not self.panes or self.panes[0].on_top else windows_in_front([int(p.winId()) for p in self.panes])
        for pane in self.panes:
            own, others = frames.get(int(pane.winId()), (None, []))
            covered = False
            if own:
                # A maximized window can end a pixel earlier than ours when the scale is not a whole number
                left = QRegion(QRect(*own).adjusted(2, 2, -2, -2))
                for r in others:
                    left -= QRect(*r)
                covered = left.isEmpty()
            if pane.covered and not covered:
                pane.update()
            pane.covered = covered

    def sync_actors(self) -> None:
        settings = self.store.settings
        self.games.settings_changed()
        if settings.is_hidden_by_boss_key:
            self.games.reset()
            for pane in self.panes:
                pane.hide()
            return

        self.rebuild_geometry()
        for pane in self.panes:
            if not pane.isVisible():
                pane.show()
            pane.configure()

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
                actor = RoamingActor(
                    pet_id=pet.id,
                    species_id=pet.species_id,
                    is_shiny=pet.is_shiny,
                    species=sp,
                    **self._place(),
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
                actor = RoamingActor(
                    pet_id=guest.friend_id,
                    species_id=guest.pet.species_id,
                    is_shiny=guest.pet.is_shiny,
                    species=sp,
                    **self._place(),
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
        actor.monitor, actor.door = self.monitors[0], None
        middle = QRectF(actor.monitor.area)
        actor.x = middle.center().x() + random.uniform(-90.0, 90.0)
        actor.y = middle.y() + middle.height() * 0.65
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

    def press(self, pt: QPointF) -> None:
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

    def drag(self, cursor: QPoint) -> None:
        actor = self.actors.get(self.dragged_id or "")
        if actor is None:
            return
        actor.monitor = next((m for m in self.monitors if m.full.contains(cursor)), actor.monitor)
        left, top, right, bottom = actor.monitor.bounds(28.0)
        actor.x = clamp(cursor.x() + self.drag_offset[0], left, right)
        actor.y = clamp(cursor.y() + self.drag_offset[1], top, bottom)

    def release(self) -> None:
        if self.dragged_id is None:
            return
        actor = self.actors.get(self.dragged_id)
        self.dragged_id = None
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

    # MARK: - 30 FPS Animation & AI Loop

    def _step_frame(self) -> None:
        settings = self.store.settings
        if settings.is_hidden_by_boss_key or not self.panes:
            return

        now = time.monotonic()
        dt = min(max(now - self._last_time, 0.001), 0.1)
        self._last_time = now

        self._tick += 1
        if self._tick % 45 == 0:
            # Follow a changed resolution, scale or taskbar, and stay at the bottom in desktop mode
            self.rebuild_geometry()
            for pane in self.panes:
                pin_to_bottom_if_needed(int(pane.winId()), pane.on_top)
        if self._tick % 15 == 0:
            self._check_covered()

        cursor = QCursor.pos()
        mx, my = float(cursor.x()), float(cursor.y())

        # Dynamic click-through: accept mouse ONLY when dragging or hovering directly over a Pokémon
        self.games.step(now, dt)
        # The reward is still shown for a moment after an event
        self._raise(self.games.event is not None
                    or ((self.raised or self.games.above) and self.games.notice is not None))
        should_accept = (self.dragged_id is not None or self._hit_test(mx, my) is not None
                         or self.games.hit(cursor) is not None or self.games.shields(cursor) or bool(
                             self.games.fisher and self.games.pond.contains(cursor)))
        for pane in self.panes:
            here = self.dragged_id is not None or pane.geometry().contains(cursor)
            pane.set_click_through(not (should_accept and here))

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
                    self._walk_to(actor, actor.x + (dx_m / ln) * 115.0, actor.y + (dy_m / ln) * 115.0)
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
                    door, actor.door = actor.door, None
                    if door is not None:
                        actor.monitor, actor.x, actor.y = door.monitor, door.x, door.y
                        actor.target_x, actor.target_y = door.target_x, door.target_y
                    else:
                        self._pick_next_behavior(actor, now)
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
                if now >= actor.state_until or target_actor is None or target_actor.monitor is not actor.monitor:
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
                    self._pick_next_behavior(actor, now)
            elif actor.state == "sleeping":
                actor.action = "Sleep"
                if now - actor.last_zzz > 1.3:
                    actor.last_zzz = now
                    actor.zzz_phase = (actor.zzz_phase + 1) % 3
                    actor.show_bubble(["z", "zZ", "zZz"][actor.zzz_phase], 1.4, now)
                if now >= actor.state_until:
                    actor.bubble_text = ""
                    self._pick_next_behavior(actor, now)
            elif actor.state == "hopping":
                actor.action = "Hop"
                if now >= actor.state_until:
                    self._pick_next_behavior(actor, now)

            if actor.bubble_text and now >= actor.bubble_until:
                actor.bubble_text = ""

            clip = actor.sprite_set.clip(actor.action) if actor.sprite_set else None
            if clip is not None and clip.frame_count > 0:
                actor.frame_elapsed += dt
                dur = clip.duration_seconds(actor.frame_index)
                if actor.frame_elapsed >= dur:
                    actor.frame_elapsed -= dur
                    actor.frame_index = (actor.frame_index + 1) % clip.frame_count

        self._refresh(now, mx, my)

        if now - self._last_social_check >= 1.2 and now >= self._next_social_allowed and len(self.actors) >= 2 and self.dragged_id is None:
            self._last_social_check = now
            self._try_social_interaction(now)

    def _try_social_interaction(self, now: float) -> None:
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
                if a.state not in ("walking", "idle") or a.monitor is not sleeper.monitor:
                    continue
                dist = math.hypot(a.x - sleeper.x, a.y - sleeper.y)
                arch = nature_archetype(a.nature)
                if 48.0 < dist < 340.0 and (arch in ("lonely", "relaxed") or random.random() < 0.25):
                    offset_x = 38.0 if a.x >= sleeper.x else -38.0
                    left, top, right, bottom = a.monitor.bounds()
                    a.door = None
                    a.target_x = clamp(sleeper.x + offset_x, left, right)
                    a.target_y = clamp(sleeper.y, top, bottom)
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
                if runner.monitor is not chaser.monitor:
                    continue
                if math.hypot(runner.x - chaser.x, runner.y - chaser.y) < 230.0:
                    dur = random.uniform(3.2, 4.5)
                    left, top, right, bottom = runner.monitor.bounds()
                    runner.door = None
                    runner.target_x = clamp(runner.x + (runner.x - chaser.x) * 0.9, left, right)
                    runner.target_y = clamp(runner.y + (runner.y - chaser.y) * 0.9, top, bottom)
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

    def _pick_next_behavior(self, actor: RoamingActor, now: float) -> None:
        left, top, right, bottom = actor.monitor.bounds(28.0)
        if not (left <= actor.x <= right and top <= actor.y <= bottom):
            # Interrupted on the way to another monitor: do not rest half hidden at the edge
            left, top, right, bottom = actor.monitor.bounds()
            self._walk_to(actor, clamp(actor.x, left, right), clamp(actor.y, top, bottom))
            actor.state = "walking"
            actor.action = "Walk"
            return
        arch = nature_archetype(actor.nature)
        _spd, walk_w, idle_w = ARCHETYPE_PARAMS.get(arch, (1.0, 0.64, 0.23))
        roll = random.random()
        if roll < walk_w:
            if arch == "lonely" and len(self.actors) >= 2 and random.random() < 0.55:
                buddies = [a for a in self.actors.values() if a.pet_id != actor.pet_id]
                if buddies:
                    buddy = random.choice(buddies)
                    self._walk_to(actor, buddy.x + random.uniform(-85.0, 85.0), buddy.y + random.uniform(-70.0, 70.0))
                    actor.state = "walking"
                    actor.action = "Walk"
                    return
            max_rx = 220.0 if arch == "hasty" else (260.0 if arch == "relaxed" else 420.0)
            max_ry = 180.0 if arch == "hasty" else (220.0 if arch == "relaxed" else 340.0)
            left, top, right, bottom = actor.monitor.bounds()
            rx = min((right - left) * 0.45, max_rx)
            ry = min((bottom - top) * 0.45, max_ry)
            self._walk_to(actor, actor.x + random.uniform(-rx, rx), actor.y + random.uniform(-ry, ry))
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

    def _refresh(self, now: float, mx: float, my: float) -> None:
        """Draws again only where something looks different from the last frame."""
        pets = {p.id: p for p in self.store.owned}
        looks: Dict[str, Look] = {}
        for pid in self.actor_order:
            actor = self.actors.get(pid)
            if actor is None or actor.sprite_set is None or self.games.reserved(pid):
                continue
            look = self._look(actor, pets.get(pid), now, mx, my)
            if look is not None:
                looks[pid] = look
        parts = self.games.looks(now)
        changed: List[QRect] = []
        for old, new in ((self._looks, looks), (self._parts, parts)):
            for name in {**old, **new}:
                before, after = old.get(name), new.get(name)
                if before != after:
                    changed += [x.bounds for x in (before, after) if x is not None]
        self._looks, self._parts = looks, parts
        if changed:
            for pane in self.panes:
                pane.refresh(changed)

    def _look(
        self, actor: RoamingActor, pet: Optional[OwnedPokemon], now: float, mx: float, my: float
    ) -> Optional[Look]:
        settings = self.store.settings
        scale = settings.sprite_scale
        clip = actor.sprite_set.clip(actor.action)
        pm: Optional[QPixmap] = clip.frame(actor.direction, actor.frame_index) if clip else None
        if pm is None or pm.isNull():
            return None

        is_dragged = actor.pet_id == self.dragged_id
        front = actor.sprite_set.is_front_art
        form = actor.active_form
        if form is not None and not front:
            if form.kind == "gmax":
                form_boost = 1.28 if form.has_custom_sprite else 1.55
            else:
                form_boost = 1.06 if form.has_custom_sprite else 1.22
        else:
            form_boost = 1.0
        w = clip.frame_width * scale * form_boost
        h = clip.frame_height * scale * form_boost

        # Ground shadow
        sw, sh, drop = actor.sprite_set.ground_shadow(clip, w, h)
        if is_dragged:
            sw, sh, drop = sw * 0.72, sh * 0.72, drop + 8.0
        sy = actor.y + drop
        shadow = (actor.x - sw * 0.5, sy - sh * 0.5, sw, sh, 32 if is_dragged else 58)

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
                clouds.append((math.sin(phase) > 0, cx - cw / 2, cy - ch / 2, cw, ch))

        # Speech bubble
        pills = []
        if actor.bubble_text:
            pills.append(self._pill(
                actor.bubble_text,
                actor.x,
                actor.y - h * 0.56 - (20.0 if is_dragged else 10.0),
                self._bubble_font,
                (20, 108, 132, 200) if actor.is_guest else (0, 0, 0, 175),
            ))

        # Hover name + level tag
        if settings.show_name_labels_on_hover and (is_dragged or math.hypot(mx - actor.x, my - actor.y) < 46.0):
            shiny = "✨ " if actor.is_shiny else ""
            f_prefix = ("💎 " if form.kind == "mega" else "🌋 ") if form else ""
            d_name = form.display_name(actor.species) if form else actor.species.display_name
            if actor.is_guest:
                owner = actor.guest_owner_nickname or L("친구", "Friend")
                g_sym = f" {GENDER_SYMBOL.get(actor.guest_gender, '')}" if GENDER_SYMBOL.get(actor.guest_gender) else ""
                tag = f"🤝 [{owner}] {f_prefix}{shiny}{d_name}{g_sym} Lv.{actor.guest_level}"
                color = (20, 108, 132, 190)
            else:
                lvl = pet.level if pet else 1
                g_sym = f" {pet.gender_symbol}" if (pet and pet.gender_symbol) else ""
                tag = f"{f_prefix}{shiny}{d_name}{g_sym} Lv.{lvl}"
                color = (0, 0, 0, 150)
            pills.append(self._pill(
                tag, actor.x, actor.y + h * 0.45 + (16.0 if is_dragged else 10.0), self._name_font, color))

        x, y = actor.x, actor.y + lift_y
        return Look(
            pixmap=pm,
            is_front_art=front,
            body=(round(x), round(y), w, h) if front else (x, y, w, h),
            tilt=math.sin(now * 14.0) * 6.5 if is_dragged else 0.0,
            grow=1.12 if is_dragged else 1.0,
            shadow=shadow,
            clouds=tuple(clouds),
            pills=tuple(pills),
        ).measure()

    def _pill(self, text: str, cx: float, cy: float, font: QFont, color: Tuple[int, int, int, int]) -> tuple:
        fm = QFontMetrics(font)
        w, h = fm.horizontalAdvance(text) + 14.0, fm.height() + 6.0
        return text, font is self._name_font, color, cx - w * 0.5, cy - h * 0.5, w, h

    def paint(self, painter: QPainter, rect: QRect, ratio: float) -> None:
        """Draws what lies in this rectangle, for a monitor with this scale."""
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        for look in self._looks.values():
            if look.bounds.intersects(rect):
                self._paint_look(painter, look, ratio)
        self.games.paint(painter, self._last_time)

    def _paint_look(self, painter: QPainter, look: Look, ratio: float) -> None:
        *oval, alpha = look.shadow
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, alpha))
        painter.drawEllipse(QRectF(*oval))

        def draw_clouds(behind: bool) -> None:
            for is_behind, *cloud in look.clouds:
                if is_behind == behind:
                    painter.drawPixmap(QRectF(*cloud), dynamax_cloud(), QRectF(dynamax_cloud().rect()))

        draw_clouds(True)

        # Pixel-crisp sprite
        pm = look.pixmap
        _, _, w, h = look.body
        painter.save()
        if look.is_front_art:
            size = w * ratio / pm.width()
            if abs(size - round(size)) > 0.01:
                pm = enlarged(pm, math.ceil(size))
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setTransform(look.transform(), True)
        painter.drawPixmap(QRectF(-w * 0.5, -h * 0.5, w, h), pm, QRectF(pm.rect()))
        painter.restore()

        draw_clouds(False)

        for text, is_name, color, *box in look.pills:
            painter.setFont(self._name_font if is_name else self._bubble_font)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*color))
            painter.drawRoundedRect(QRectF(*box), 6.0, 6.0)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(QRectF(*box), Qt.AlignmentFlag.AlignCenter, text)
