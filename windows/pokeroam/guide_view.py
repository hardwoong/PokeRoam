"""In-app guide, opened with the book button next to the title. Texts are shared with the macOS app."""
from __future__ import annotations

import re
import sys
import webbrowser
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .catalog import load_resource_json
from .detail_view import GRAY, on_click
from .l10n import L
from .living_desktop import EXPEDITION_DESTINATIONS, TYPE_NAMES
from .sprite_manager import QtSpriteManager
from .tray_ui import EvoItemIconLabel

WEB = "https://github.com/hardwoong/PokeRoam/blob/main/docs/"
PAGE_WIDTH = 336


@lru_cache(maxsize=None)
def sections() -> List[dict]:
    """Read the first time the guide opens, not at launch."""
    return load_resource_json("guide/guide.json")


def items(section: dict) -> List[dict]:
    return [i for i in section["items"] if i.get("os") != "mac"]


def guide_file(name: str) -> Optional[Path]:
    here = Path(__file__).resolve().parent
    for folder in (Path(getattr(sys, "_MEIPASS", here)), here.parent.parent / "Sources" / "PokeRoam" / "Resources"):
        path = folder / "guide" / f"{name}.png"
        if path.is_file():
            return path
    return None


def picture(name: str) -> QPixmap:
    path = guide_file(name)
    return QPixmap(str(path)) if path else QPixmap()


def _say(entry: dict, key: str) -> str:
    ko, en = ("ko", "en") if key == "text" else (f"{key}Ko", f"{key}En")
    return L(entry[ko], entry[en]) if ko in entry else ""


def _label(text: str, size: int = 12, color: str = "#ECEFF4", bold: bool = False, wrap: bool = True) -> QLabel:
    """The texts mark important words with **."""
    marked = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(text)).replace("\n", "<br>")
    label = QLabel(marked)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setWordWrap(wrap)
    label.setStyleSheet(f"font-size: {size}px; color: {color}; font-weight: {'bold' if bold else 'normal'};")
    return label


def _picture_label(name: str, width: int) -> QLabel:
    label = QLabel()
    shown = picture(name)
    if not shown.isNull():
        ratio = label.devicePixelRatioF()
        shown = shown.scaledToWidth(round(width * ratio), Qt.TransformationMode.SmoothTransformation)
        shown.setDevicePixelRatio(ratio)
        label.setPixmap(shown)
    return label


class GuidePage(QWidget):
    def __init__(self, sprites: QtSpriteManager, on_change: Callable[[], None]) -> None:
        super().__init__()
        self.sprites, self.on_change = sprites, on_change
        self.is_open = False
        self.section: Optional[str] = None
        self._shown = None
        self._cards = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        top = QHBoxLayout()
        self.back_btn = QPushButton()
        self.back_btn.setStyleSheet("background: transparent; color: #6FB1FF; font-weight: bold; padding: 4px 6px; text-align: left;")
        self.back_btn.clicked.connect(self.close_guide)
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 13px; font-weight: bold;")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.web_btn = QPushButton()
        self.web_btn.setStyleSheet(f"background: transparent; color: {GRAY}; font-size: 11px; padding: 4px 6px; text-align: right;")
        self.web_btn.clicked.connect(lambda: webbrowser.open(WEB + L("GUIDE.md", "GUIDE.en.md")))
        for button in (self.back_btn, self.web_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedWidth(120)
        top.addWidget(self.back_btn)
        top.addWidget(self.title, 1)
        top.addWidget(self.web_btn)
        root.addLayout(top)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.close_guide)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(self.scroll)

    def toggle(self) -> None:
        self.is_open = not self.is_open
        self.on_change()

    def close_guide(self) -> None:
        self.is_open = False
        self.on_change()

    def unfold(self, section_id: str) -> None:
        """One section is unfolded at a time; clicking it again folds it."""
        self.section = None if self.section == section_id else section_id
        self.refresh()
        if self.section:
            QTimer.singleShot(0, self._scroll_to_section)

    def _scroll_to_section(self) -> None:
        card = self._cards.get(self.section)
        if card is not None:
            self.scroll.verticalScrollBar().setValue(card.y())

    def refresh(self) -> None:
        state = (self.section, L("ko", "en"))
        if state == self._shown:
            return
        self._shown = state
        self.back_btn.setText(L("‹ 뒤로", "‹ Back"))
        self.title.setText(L("가이드", "Guide"))
        self.web_btn.setText(L("웹에서 크게 보기", "Read on the web"))
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(6)
        self._cards = {}
        for section in sections():
            card = self._cards[section["id"]] = self._card(section)
            box.addWidget(card)
        box.addStretch()
        self.scroll.setWidget(page)

    def _card(self, section: dict) -> QFrame:
        is_open = self.section == section["id"]
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        head = QWidget()
        head.setObjectName("guideHead")
        head.setStyleSheet("QWidget#guideHead { background: transparent; }")
        row = QHBoxLayout(head)
        row.setContentsMargins(12, 7, 12, 7)
        row.setSpacing(10)
        row.addWidget(EvoItemIconLabel(section["icon"], self.sprites, size=24))
        names = QVBoxLayout()
        names.setSpacing(1)
        names.addWidget(_label(_say(section, "title"), 12, bold=True, wrap=False))
        names.addWidget(_label(_say(section, "summary"), 10, GRAY, wrap=False))
        row.addLayout(names, 1)
        row.addWidget(_label("⌄" if is_open else "›", 14, GRAY, wrap=False))
        on_click(head, lambda s=section["id"]: self.unfold(s))
        box.addWidget(head)

        if is_open:
            body = QVBoxLayout()
            body.setContentsMargins(12, 2, 12, 12)
            body.setSpacing(9)
            for item in items(section):
                self._add_item(body, item)
            box.addLayout(body)
        return card

    def _add_item(self, body: QVBoxLayout, item: dict) -> None:
        if item.get("live") == "expeditions":
            return self._add_expeditions(body)
        text, value, image = _say(item, "text"), _say(item, "value"), item.get("image")
        if not text:
            body.addWidget(_picture_label(image, PAGE_WIDTH), alignment=Qt.AlignmentFlag.AlignHCenter)
            return
        row = QHBoxLayout()
        row.setSpacing(10)
        if image:
            row.addWidget(_picture_label(image, 68), alignment=Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(_label(text, 12, bold=bool(value)))
        if value:
            words.addWidget(_label(value, 11, "#B4BCC9"))
        words.addStretch()
        row.addLayout(words, 1)
        body.addLayout(row)

    def _add_expeditions(self, body: QVBoxLayout) -> None:
        for dest in EXPEDITION_DESTINATIONS:
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(EvoItemIconLabel(dest.sprite_slug, self.sprites, size=18))
            row.addWidget(_label(dest.display_name, 11, bold=True, wrap=False))
            row.addWidget(_label(", ".join(L(*TYPE_NAMES[t]) for t in dest.types), 10, GRAY, wrap=False))
            row.addStretch()
            coins = L(f"{dest.min_coins}~{dest.max_coins}코인", f"{dest.min_coins} to {dest.max_coins}")
            row.addWidget(_label(f"{dest.duration_label}, {coins}", 10, GRAY, wrap=False))
            body.addLayout(row)
