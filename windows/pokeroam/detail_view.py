"""Detail page of one Pokémon, opened from the Pokédex, from the name of an owned Pokémon, or from a friend's list."""
from __future__ import annotations

import datetime
import math
from html import escape
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPixmap, QPolygonF, QShortcut, QTransform
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .catalog import GENDER_SYMBOL, PokedexText, PokemonCatalog, PokemonEvolution, PokemonSpecies
from .friend_sync import FriendRoamingPet
from .game_state import APPLE_EPOCH_OFFSET, GameStore, OwnedPokemon
from .l10n import L
from .living_desktop import EXPEDITION_DESTINATIONS, TYPE_COLOR_HEX, TYPE_NAMES
from .sprite_manager import QtSpriteManager
from .trades import EVOLVES_WHEN_TRADED
from .tray_ui import EvoItemIconLabel, PokemonThumbLabel, build_pokeball_pixmap

CENTER = Qt.AlignmentFlag.AlignCenter
GRAY = "#9AA4B2"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class PortraitLabel(PokemonThumbLabel):
    """Large moving picture without the empty border of the frames."""

    def _on_anim_loaded(self, data) -> None:
        from .front_art import trimmed

        if data and data[0]:
            data = [QPixmap.fromImage(f) for f in trimmed([pm.toImage() for pm in data[0]])], data[1]
        super()._on_anim_loaded(data)


class SilhouetteLabel(PokemonThumbLabel):
    """Shape only, for Pokémon that have not been met yet."""

    def _apply_pixmap(self, pm: QPixmap) -> None:
        from .front_art import trimmed

        shape = QPixmap.fromImage(trimmed([pm.toImage()])[0])
        p = QPainter(shape)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(shape.rect(), QColor(116, 126, 146))
        p.end()
        super()._apply_pixmap(shape)


def on_click(widget: QWidget, action: Callable[[], None]) -> None:
    """Makes a plain widget work like a button."""
    widget.setCursor(Qt.CursorShape.PointingHandCursor)

    def released(event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and widget.rect().contains(event.position().toPoint()):
            action()

    widget.mousePressEvent = lambda event: event.accept()
    widget.mouseReleaseEvent = released


class FlipCard(PortraitLabel):
    """The picture of a detail page. It starts with the pixel art, and a click turns it over like a card
    to show the official artwork on the back."""

    def __init__(self, species: PokemonSpecies, shiny: bool, sprites: QtSpriteManager, form, tint: QColor, flipped: bool) -> None:
        super().__init__(species, shiny, sprites, size=108, special_form=form, animated=True)
        self.setStyleSheet("background: transparent; font-size: 11px;")  # the card paints its own, which turns with it
        self.flipped = flipped
        self._sprites, self._form, self._tint = sprites, form, tint
        self._artwork: Optional[QPixmap] = None
        self._failed = False
        self._angle = 180.0 if flipped else 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(450)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._animation.valueChanged.connect(self._turn_to)
        on_click(self, self.turn)
        self._load()

    def turn(self) -> None:
        if self._failed:
            self._load()
        self.flipped = not self.flipped
        self._animation.stop()
        self._animation.setStartValue(self._angle)
        self._animation.setEndValue(180.0 if self.flipped else 0.0)
        self._animation.start()

    def _turn_to(self, angle: float) -> None:
        self._angle = angle
        self.update()

    def _load(self) -> None:
        self._failed = False
        self._sprites.load_artwork_async(self.species, self.is_shiny, self._on_artwork, special_form=self._form)

    def _on_artwork(self, picture: Optional[QPixmap]) -> None:
        self._artwork, self._failed = picture, picture is None
        self.update()

    def paintEvent(self, _event) -> None:
        size, back = self.width(), self._angle > 90
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.save()
        # Past the middle the back faces the viewer, so it is drawn the right way round.
        turn = QTransform().translate(size / 2, size / 2)
        turn.rotate(self._angle - 180 if back else self._angle, Qt.Axis.YAxis)
        p.setTransform(turn.translate(-size / 2, -size / 2), True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._tint)
        p.drawRoundedRect(self.rect(), 10, 10)
        picture = self._artwork if back else self.pixmap()
        if picture is None or picture.isNull():
            p.setPen(QColor(GRAY))
            p.drawText(self.rect(), CENTER, L("그림이 없거나\n받지 못했어요", "No artwork,\nor no internet") if back and self._failed else "…")
        elif back:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            sharp = picture.scaled(
                self.size() * self.devicePixelRatioF() * 0.94, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            sharp.setDevicePixelRatio(self.devicePixelRatioF())
            room = sharp.deviceIndependentSize()
            p.drawPixmap(QPointF((size - room.width()) / 2, (size - room.height()) / 2), sharp)
        else:
            p.drawPixmap((size - picture.width()) // 2, (size - picture.height()) // 2, picture)
        p.restore()
        self._draw_hint(p, QRectF(size - 17, size - 17, 10, 10))
        p.end()

    @staticmethod
    def _draw_hint(p: QPainter, box: QRectF) -> None:
        """Two arrows chasing each other in the corner: there is another side."""
        color = QColor(255, 255, 255, 150)
        p.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for start in (20, 200):
            p.drawArc(box, start * 16, 115 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        middle, radius = box.center(), box.width() / 2
        for end in (135, 315):
            p.save()
            p.translate(middle)
            p.rotate(-end)
            p.drawPolygon(QPolygonF([QPointF(radius - 2.6, 0), QPointF(radius + 2.6, 0), QPointF(radius, -4)]))
            p.restore()


def _text(text: str, size: int = 12, color: str = "#ECEFF4", bold: bool = False) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setStyleSheet(f"font-size: {size}px; color: {color}; font-weight: {'bold' if bold else 'normal'};")
    return label


def _rgba(hex_color: str, alpha: float) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


class PokemonDetailPage(QWidget):
    def __init__(self, store: GameStore, sprites: QtSpriteManager, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.store, self.sprites, self.on_change = store, sprites, on_change
        self.pages: List[Tuple[int, Optional[str]]] = []
        self._friend_pet: Optional[FriendRoamingPet] = None  # whose looks the top page shows
        self._shown = None
        self._shiny = False
        self._flip: Optional[FlipCard] = None
        self._flip_shows = None  # species, shiny, and form on the card
        self.setStyleSheet("QLabel { background: transparent; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        self.back_btn = QPushButton()
        self.back_btn.setStyleSheet("background: transparent; color: #6FB1FF; font-weight: bold; padding: 4px 6px; text-align: left;")
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.clicked.connect(self.back)
        root.addWidget(self.back_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.back)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(self.scroll)

    # MARK: Moving between pages

    @property
    def is_open(self) -> bool:
        return bool(self.pages)

    def open(self, species_id: int, pet_id: Optional[str] = None, friend_pet: Optional[FriendRoamingPet] = None,
             friend_id: Optional[str] = None) -> None:
        # Going through evolutions swaps the top page, so one step back leaves them.
        # Only the page of an owned Pokémon stays underneath.
        self.pages = [page for page in self.pages if page[1]] + [(species_id, pet_id)]
        self._start_page()
        self._friend_pet, self._friend_id = friend_pet, friend_id
        self.on_change()

    def back(self) -> None:
        if self.pages:
            self.pages.pop()
            self._start_page()
            self.on_change()

    def _start_page(self) -> None:
        """Every page starts with the ordinary colors and the pixel art."""
        self._shiny = False
        self._asks_send_away = False
        self._flip = self._shown = self._friend_pet = self._friend_id = None

    def _pet(self) -> Optional[OwnedPokemon]:
        return next((p for p in self.store.owned if p.id == self.pages[-1][1]), None)

    def _known(self, species_id: int) -> str:
        if species_id in self.store.discovered_species_ids:
            return "caught"
        return "seen" if species_id in self.store.seen_species_ids else "unknown"

    def refresh(self) -> None:
        """Rebuilds the page only when something on it changed, so the picture keeps moving."""
        pet = self._pet()
        friend = next((f for f in self.store.friends if f.id == self._friend_id), None) if self._friend_pet else None
        # Follows the owned Pokémon if it evolves while its page is open.
        species = PokemonCatalog.shared().species(pet.species_id if pet else self.pages[-1][0])
        if species is None:
            return self.back()
        state = (
            len(self.pages), self.pages[-1], species.id, self._shiny, L("ko", "en"), datetime.date.today(),
            len(self.store.discovered_species_ids), len(self.store.seen_species_ids), len(self.store.discovered_shiny_ids),
            self._friend_pet, friend and (self.store.friend_share.sharing_enabled, friend.cached_profile and friend.cached_profile.can_trade),
            pet and (pet.active_form_id, pet.level, self._exp_to_next(pet), int(pet.friendship), pet.steps_walked),
            pet and self._care_state(pet),
        )
        if state == self._shown:
            return
        same_page = self._shown is not None and self._shown[:2] == state[:2]
        position = self.scroll.verticalScrollBar().value() if same_page else 0
        self._shown = state
        self.back_btn.setText(L("‹ 뒤로", "‹ Back"))

        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(8)
        box.addWidget(self._hero(species, pet))
        if pet:
            from .owned_view import care_card
            box.addWidget(care_card(self.store, pet, species, self._asks_send_away, self._ask_send_away, self.back))
            box.addWidget(self._pet_card(pet))
        if friend:
            from .trade_view import request_widget
            box.addWidget(request_widget(self.store, friend, self._friend_pet, lambda want=self._friend_pet: self.on_trade(friend.id, want)))
        box.addWidget(self._entry_card(species))
        box.addWidget(self._evolution_card(species))
        box.addWidget(self._expedition_card(species))
        box.addStretch()
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()  # its button may be the one that was just pressed
        self.scroll.setWidget(page)
        page.adjustSize()
        self.scroll.verticalScrollBar().setValue(position)

    # MARK: Top

    def _hero(self, species: PokemonSpecies, pet: Optional[OwnedPokemon]) -> QFrame:
        known = self._known(species.id)
        tint = TYPE_COLOR_HEX[species.types[0]] if species.types else "#888888"
        friend_pet = self._friend_pet
        can_show_shiny = pet is None and friend_pet is None and species.id in self.store.discovered_shiny_ids
        shiny = (pet or friend_pet).is_shiny if pet or friend_pet else (can_show_shiny and self._shiny)
        form_id = pet.active_form_id if pet else friend_pet and friend_pet.active_form_id
        form = species.special_form(form_id) if form_id else None

        hero = QFrame()
        hero.setObjectName("hero")
        hero.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        hero.setStyleSheet(
            "QFrame#hero { border-radius: 10px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            f"stop:0 {_rgba(tint, 0.24)}, stop:1 {_rgba(tint, 0.07)}); }}"
        )
        row = QHBoxLayout(hero)
        row.setContentsMargins(10, 10, 10, 10)
        row.setSpacing(12)
        if known == "unknown":
            picture = SilhouetteLabel(species, False, self.sprites, size=108)
            picture.setStyleSheet(f"background: {_rgba(tint, 0.20)}; border-radius: 10px;")
        else:
            picture = self._flip_card(species, shiny, form, tint)
        row.addWidget(picture)

        info = QVBoxLayout()
        info.setSpacing(5)
        info.addStretch()
        number = QHBoxLayout()
        number.setSpacing(5)
        number.addWidget(_text(f"#{species.dex}  " + L(f"{species.generation}세대", f"Gen {species.generation}"), 11, GRAY))
        if known != "unknown":
            ball = QLabel()
            ball.setPixmap(build_pokeball_pixmap(12, grayscale=known == "seen"))
            number.addWidget(ball)
        number.addStretch()
        info.addLayout(number)

        name = "???" if known == "unknown" else (form.display_name(species) if form else species.display_name)
        title = _text("", 17 if len(name) < 14 else 13, bold=True)
        title.setTextFormat(Qt.TextFormat.RichText)
        symbol = pet.gender_symbol if pet else GENDER_SYMBOL.get(friend_pet.gender, "") if friend_pet else ""
        sex_color = "#60A5FA" if symbol == "♂" else "#F472B6"
        title.setText(escape(name) + (f" <span style='color:{sex_color};'>{symbol}</span>" if symbol else "") + (" ✨" if shiny else ""))
        title.setWordWrap(True)
        info.addWidget(title)
        entry = PokedexText.of(species.id)
        if known != "unknown" and entry:
            info.addWidget(_text(entry.genus, 11, GRAY))

        chips = QHBoxLayout()
        chips.setSpacing(5)
        for t in species.types:
            chips.addWidget(self._chip(L(*TYPE_NAMES[t]), TYPE_COLOR_HEX[t], filled=True))
        chips.addWidget(self._chip(species.rarity_label, species.rarity_color_hex))
        chips.addStretch()
        info.addLayout(chips)
        if can_show_shiny:
            swap = self._chip(L("일반 모습 보기", "Show normal") if shiny else L("✨ 이로치 보기", "✨ Show shiny"), "#F59E0B")
            on_click(swap, self._toggle_shiny)
            info.addWidget(swap, alignment=Qt.AlignmentFlag.AlignLeft)
        info.addStretch()
        row.addLayout(info, 1)
        return hero

    def _flip_card(self, species: PokemonSpecies, shiny: bool, form, tint: str) -> FlipCard:
        """The page is rebuilt as an owned Pokémon walks and grows. The same card goes on, so a turn is not cut short."""
        shows = species.id, shiny, form and form.form_id
        if self._flip is None or self._flip_shows != shows:
            color = QColor(tint)
            color.setAlphaF(0.20)
            self._flip = FlipCard(species, shiny, self.sprites, form, color, flipped=self._flip is not None and self._flip.flipped)
            self._flip_shows = shows
        self._flip.setToolTip(L("눌러서 뒤집기", "Click to turn over"))
        return self._flip

    def _toggle_shiny(self) -> None:
        self._shiny = not self._shiny
        self.refresh()

    # MARK: My Pokémon

    def _care_state(self, pet: OwnedPokemon) -> tuple:
        """What decides which buttons there are."""
        store = self.store
        party = store.roaming_pokemon
        return (
            self._asks_send_away, pet.is_roaming, party[0].id if party else None, len(store.owned) > 1,
            store.is_on_expedition(pet.id), store.is_in_trade(pet.id), pet.is_holding_everstone, tuple(pet.unlocked_form_ids),
            store.fused_host(pet.id) and store.can_separate(store.fused_host(pet.id)), store.can_separate(pet),
            [(form.form_id, p.id, p.level) for form, p in store.fusions(pet)],
            repr(store.inventory), store.coins >= 999, store.settings.manual_hatch_and_evo and repr(store.ready_auto_evolution(pet)),
        )

    def _ask_send_away(self, asks: bool) -> None:
        self._asks_send_away = asks
        self.refresh()

    @staticmethod
    def _exp_to_next(pet: OwnedPokemon) -> int:
        goal = PokemonCatalog.shared().ep_threshold(pet.species_id, pet.level + 1)
        return math.ceil(max(0.0, goal - pet.growth_ep))

    @staticmethod
    def _bar(progress: float, color: str) -> QProgressBar:
        bar = QProgressBar()
        bar.setRange(0, 1000)
        bar.setValue(int(progress * 1000))
        bar.setTextVisible(False)
        bar.setStyleSheet(
            "QProgressBar { background-color: #1A1D24; border-radius: 4px; height: 8px; }"
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
        )
        return bar

    def _pet_card(self, pet: OwnedPokemon) -> QFrame:
        card, box = self._card(L("나와 함께한 기록", "Our Journey"))
        line = QHBoxLayout()
        line.addWidget(_text(f"Lv.{pet.level}", 14, bold=True))
        line.addStretch()
        exp = self._exp_to_next(pet)
        line.addWidget(_text(
            L("최고 레벨 달성", "Max level reached") if pet.level >= 100
            else L(f"다음 레벨까지 {exp:,} EP", f"{exp:,} EP to next level"), 11, GRAY,
        ))
        box.addLayout(line)
        box.addWidget(self._bar(pet.level_progress, "#22C55E"))
        evolution = pet.auto_evolution_display
        if evolution:
            progress, label, kind = evolution
            line = QHBoxLayout()
            line.addWidget(_text(L("다음 진화", "Next evolution"), 11))
            line.addStretch()
            locked = pet.is_holding_everstone
            line.addWidget(_text(L("진화 잠금", "Evo Locked") if locked else label, 11, "#F59E0B" if locked else GRAY))
            box.addLayout(line)
            color = "#6B7280" if locked else {"friendship": "#F472B6", "walk": "#14B8A6"}.get(kind, "#4C9AFF")
            box.addWidget(self._bar(progress, color))

        born = datetime.datetime.fromtimestamp(pet.hatched_at + APPLE_EPOCH_OFFSET).date()
        days = max(0, (datetime.date.today() - born).days) + 1  # the day it hatched counts as day 1
        box.addLayout(self._facts(
            (L("성격", "Nature"), pet.nature_display),
            (L("친밀도", "Bond"), f"{int(pet.friendship)}%"),
            (L("함께 걸은 걸음", "Steps walked"), L(f"{pet.steps_walked:,}걸음", f"{pet.steps_walked:,}")),
            (L("태어난 날", "Hatched"), L(f"{born.month}월 {born.day}일 ({days}일째)", f"{MONTHS[born.month - 1]} {born.day} (day {days})")),
        ))
        return card

    # MARK: Pokédex entry

    def _entry_card(self, species: PokemonSpecies) -> QFrame:
        card, box = self._card(L("도감 설명", "Pokédex Entry"))
        known, entry = self._known(species.id), PokedexText.of(species.id)
        if known == "caught" and entry:
            text = _text(entry.text, 12)
            text.setWordWrap(True)
            box.addWidget(text)
            box.addLayout(self._facts((L("키", "Height"), entry.height_label), (L("몸무게", "Weight"), entry.weight_label)))
        else:
            hint = _text(
                L("친구에게서 본 포켓몬이에요. 직접 만나면 설명이 열려요.", "Seen with a friend. Meet one yourself to read its entry.")
                if known == "seen"
                else L("아직 만나지 못한 포켓몬이에요. 알에서 태어나거나 진화하면 도감이 채워져요.", "Not met yet. Hatch or evolve one to fill in its entry."),
                11, GRAY,
            )
            hint.setWordWrap(True)
            box.addWidget(hint)
        return card

    # MARK: Evolution

    def _evolution_card(self, species: PokemonSpecies) -> QFrame:
        card, box = self._card(L("진화", "Evolution"))
        root = PokemonCatalog.shared().line_root(species)
        if root.evolutions:
            box.addWidget(self._branch(root, None, species.id), alignment=Qt.AlignmentFlag.AlignHCenter)
        else:
            box.addWidget(_text(L("진화하지 않는 포켓몬이에요.", "Does not evolve."), 11, GRAY))
        return card

    def _branch(self, species: PokemonSpecies, evo: Optional[PokemonEvolution], current: int) -> QWidget:
        """One species, then an arrow, then everything it can become."""
        cell = self._cell(species, evo, current)
        found = [(e, PokemonCatalog.shared().species(e.to_id)) for e in species.evolutions]
        following = [(e, s) for e, s in found if s is not None]
        if not following:
            return cell
        branch = QWidget()
        branch.setStyleSheet("background: transparent;")
        row = QHBoxLayout(branch)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(cell, alignment=Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(_text("›", 16, "#6B7280", bold=True))
        grid = QGridLayout()
        grid.setSpacing(4)
        columns = 3 if len(following) > 3 else 1
        for i, (e, s) in enumerate(following):
            grid.addWidget(self._branch(s, e, current), i // columns, i % columns)
        row.addLayout(grid)
        return branch

    def _cell(self, species: PokemonSpecies, evo: Optional[PokemonEvolution], current: int) -> QFrame:
        known = self._known(species.id)
        cell = QFrame()
        cell.setObjectName("cell")
        cell.setFixedWidth(76)
        shade = "rgba(76,154,255,0.20)" if species.id == current else "transparent"
        cell.setStyleSheet(f"QFrame#cell {{ background: {shade}; border-radius: 8px; }}")
        box = QVBoxLayout(cell)
        box.setContentsMargins(0, 5, 0, 5)
        box.setSpacing(2)
        kind = SilhouetteLabel if known == "unknown" else PokemonThumbLabel
        picture = kind(species, False, self.sprites, size=44)
        picture.setStyleSheet("background: transparent; color: #888;")
        box.addWidget(picture, alignment=CENTER)
        label = "???" if known == "unknown" else species.display_name
        name = _text(label, 10 if len(label) < 11 else 9, bold=species.id == current)
        name.setAlignment(CENTER)
        name.setWordWrap(True)
        box.addWidget(name)
        if evo:
            is_traded = species.evolves_from in EVOLVES_WHEN_TRADED
            need = _text(L("교환, 연결의 끈", "Trade, Linking Cord") if is_traded else evo.condition_label, 9, GRAY)
            need.setAlignment(CENTER)
            need.setWordWrap(True)
            box.addWidget(need)
        if species.id != current:
            on_click(cell, lambda s=species.id: self.open(s))
        return cell

    # MARK: Expeditions

    def _expedition_card(self, species: PokemonSpecies) -> QFrame:
        card, box = self._card(L("유리한 탐험지", "Good Expeditions"))
        row = QHBoxLayout()
        row.setSpacing(6)
        for dest in EXPEDITION_DESTINATIONS:
            if not dest.matches(species):
                continue
            place = QFrame()
            place.setObjectName("place")
            place.setStyleSheet("QFrame#place { background: rgba(255,255,255,0.08); border-radius: 11px; }")
            inner = QHBoxLayout(place)
            inner.setContentsMargins(8, 3, 9, 3)
            inner.setSpacing(4)
            inner.addWidget(EvoItemIconLabel(dest.sprite_slug, self.sprites, size=16))
            inner.addWidget(_text(dest.display_name, 11))
            row.addWidget(place)
        row.addStretch()
        box.addLayout(row)
        return card

    # MARK: Pieces

    @staticmethod
    def _card(title: str) -> Tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(12, 10, 12, 11)
        box.setSpacing(7)
        box.addWidget(_text(title, 11, GRAY, bold=True))
        return card, box

    @staticmethod
    def _facts(*facts: Tuple[str, str]) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(7)
        for i, (title, value) in enumerate(facts):
            box = QVBoxLayout()
            box.setSpacing(1)
            box.addWidget(_text(title, 10, GRAY))
            box.addWidget(_text(value, 12, bold=True))
            grid.addLayout(box, i // 2, i % 2)
            grid.setColumnStretch(i % 2, 1)
        return grid

    @staticmethod
    def _chip(text: str, color: str, filled: bool = False) -> QLabel:
        chip = QLabel(text)
        chip.setStyleSheet(
            f"font-size: 10px; font-weight: bold; padding: 2px 7px; border-radius: 6px; "
            f"background: {color if filled else _rgba(color, 0.22)}; color: {'#FFFFFF' if filled else color};"
        )
        return chip
