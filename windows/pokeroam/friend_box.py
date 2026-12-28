"""Every Pokémon of one friend, opened from the friend's card."""
from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .catalog import GENDER_SYMBOL, PokemonCatalog
from .detail_view import CENTER, GRAY, _text, on_click
from .friend_sync import FriendEntry, FriendRoamingPet, hidden_note
from .game_state import GameStore
from .l10n import L
from .sprite_manager import QtSpriteManager
from .tray_ui import PokemonThumbLabel

COLUMNS = 4
NAME_WIDTH = 76  # Four fit next to each other


def pet_cell(pet: FriendRoamingPet, sprites: QtSpriteManager, still: bool = False, highlighted: bool = False) -> Optional[QFrame]:
    species = PokemonCatalog.shared().species(pet.species_id)
    if species is None:
        return None
    form = species.special_form(pet.active_form_id) if pet.active_form_id else None
    cell = QFrame()
    cell.setObjectName("friendPet")
    shade = "rgba(20,184,166,0.18)" if highlighted else "rgba(255,255,255,0.05)"
    cell.setStyleSheet(f"QFrame#friendPet {{ background: {shade}; border-radius: 8px; }} QLabel {{ background: transparent; }}")
    box = QVBoxLayout(cell)
    box.setContentsMargins(4, 4, 4, 4)
    box.setSpacing(1)
    box.addWidget(PokemonThumbLabel(species, pet.is_shiny, sprites, size=38, special_form=form, animated=True, still=still), alignment=CENTER)
    name = _text(("✨" if pet.is_shiny else "") + (form.display_name(species) if form else species.display_name), 9, bold=True)
    level = _text(f"{GENDER_SYMBOL.get(pet.gender, '')} Lv.{pet.level}".strip(), 9, GRAY)
    name.ensurePolished()  # for the right font
    full = name.text()
    name.setText(name.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, NAME_WIDTH))
    if name.text() != full:
        cell.setToolTip(full)
    for label in (name, level):
        label.setAlignment(CENTER)
        box.addWidget(label)
    return cell


class FriendBoxPage(QWidget):
    def __init__(self, store: GameStore, sprites: QtSpriteManager, on_change: Callable[[], None],
                 open_pet: Callable[[FriendRoamingPet, str], None]) -> None:
        super().__init__()
        self.store, self.sprites, self.on_change, self.open_pet = store, sprites, on_change, open_pet
        self.friend_id: Optional[str] = None
        self._shown = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        top = QHBoxLayout()
        self.back_btn = QPushButton()
        self.back_btn.setStyleSheet("background: transparent; color: #6FB1FF; font-weight: bold; padding: 4px 6px; text-align: left;")
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.clicked.connect(self.back)
        top.addWidget(self.back_btn)
        self.title = _text("", 13, bold=True)
        top.addWidget(self.title, 1)
        root.addLayout(top)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.back)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(self.scroll)

    def _friend(self) -> Optional[FriendEntry]:
        return next((f for f in self.store.friends if f.id == self.friend_id and f.cached_profile), None)

    @property
    def is_open(self) -> bool:
        return self._friend() is not None

    def open(self, friend_id: str) -> None:
        self.friend_id, self._shown = friend_id, None
        self.on_change()

    def back(self) -> None:
        self.friend_id = None
        self.on_change()

    def refresh(self) -> None:
        """Rebuilds the list only when it changed, so it keeps its place and the pictures keep moving."""
        friend = self._friend()
        if friend is None:
            return
        profile = friend.cached_profile
        state = (friend.id, profile.nickname, profile.total_owned, profile.roaming, profile.box, L("ko", "en"))
        if state == self._shown:
            return
        position = self.scroll.verticalScrollBar().value() if self._shown and self._shown[0] == friend.id else 0
        self._shown = state
        self.back_btn.setText(L("‹ 뒤로", "‹ Back"))
        self.title.setText(L(f"{profile.nickname}님의 포켓몬", f"{profile.nickname}'s Pokémon"))
        party, box = profile.roaming, profile.box_pets
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)
        self._section(lay, L(f"활동 중 {len(party)}마리", f"Roaming: {len(party)}"), party)
        self._section(lay, L(f"보유함 {len(box)}마리", f"In the box: {len(box)}"), box, still=True)
        if profile.hidden_count:
            note = _text(hidden_note(profile.hidden_count, profile.box is not None), 11, GRAY)
            note.setWordWrap(True)
            lay.addWidget(note)
        lay.addStretch()
        self.scroll.setWidget(page)
        page.adjustSize()
        self.scroll.verticalScrollBar().setValue(position)

    def _section(self, lay: QVBoxLayout, title: str, pets: List[FriendRoamingPet], still: bool = False) -> None:
        cells = [(pet, pet_cell(pet, self.sprites, still)) for pet in pets]
        cells = [(pet, cell) for pet, cell in cells if cell]
        if not cells:
            return
        lay.addWidget(_text(title, 11, GRAY, bold=True))
        grid = QGridLayout()
        grid.setSpacing(6)
        for i in range(COLUMNS):
            grid.setColumnStretch(i, 1)
            grid.setColumnMinimumWidth(i, 84)
        for i, (pet, cell) in enumerate(cells):
            on_click(cell, lambda p=pet: self.open_pet(p, self.friend_id))
            grid.addWidget(cell, i // COLUMNS, i % COLUMNS)
        lay.addLayout(grid)
