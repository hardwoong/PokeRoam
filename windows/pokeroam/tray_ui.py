"""System tray icon and 4-tab dashboard window (Home, Box, Pokédex, Settings) for Windows."""
from __future__ import annotations

import datetime
import threading
import time
import webbrowser
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QRectF, Qt, QSize, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import autostart, updater
from .catalog import (
    ALL_EVO_ITEMS,
    EVO_ITEM_BY_ID,
    EVOLUTION_CATEGORIES,
    KEY_ITEMS,
    OTHER_CATEGORIES,
    EvoShopItemDef,
    PokemonCatalog,
    PokemonSpecialForm,
    PokemonSpecies,
    evo_category_title,
)
from .fusion import fusion_recipes
from .l10n import L
from .living_desktop import EXPEDITION_DESTINATIONS
from .friend_sync import FriendEntry, hidden_note
from .game_state import SHOP_ITEMS, GameStore, OwnedPokemon, ProgressionConfig
from .sprite_manager import PokemonSpriteSet, QtSpriteManager

ROW_TEXT_WIDTH = 222  # Room for the name and the rarity in a row of the Home tab

POKEBALL_GRID = [
    "................",
    ".....kkkkkk.....",
    "...kkrrrrrrkk...",
    "..krrRRRRRRrrk..",
    ".krRRrrrrrrRRrk.",
    ".krRrrrrrrrrRrk.",
    ".krrrkrrrrkrrrk.",
    ".kkkkkwwwwkkkkk.",
    ".kkkkkwWWwkkkkk.",
    ".kwwwkwwwwkwwwk.",
    ".kwWWwwwwwwWWwk.",
    ".kwWWwwwwwwWWwk.",
    "..kwwWWWWWWwwk..",
    "...kkwwwwwwkk...",
    ".....kkkkkk.....",
    "................",
]

POKEBALL_PALETTE = {
    ".": (0, 0, 0, 0),
    "k": (30, 32, 42, 255),
    "r": (229, 57, 53, 255),
    "R": (255, 110, 100, 255),
    "w": (235, 240, 246, 255),
    "W": (255, 255, 255, 255),
}


def build_pokeball_pixmap(size: int = 12, grayscale: bool = False) -> QPixmap:
    pal = (
        {
            ".": (0, 0, 0, 0),
            "k": (70, 75, 85, 130),
            "r": (135, 140, 150, 130),
            "R": (165, 170, 180, 130),
            "w": (190, 195, 205, 130),
            "W": (215, 220, 228, 130),
        }
        if grayscale
        else POKEBALL_PALETTE
    )
    img = QImage(16, 16, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)
    for gy, row in enumerate(POKEBALL_GRID):
        for gx, ch in enumerate(row):
            r, g, b, a = pal[ch]
            if a:
                img.setPixelColor(gx, gy, QColor(r, g, b, a))
    return QPixmap.fromImage(img).scaled(
        QSize(size, size),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )


MARK_GRID = (
    "kkkkk",
    "kyyyk",
    "kyyyk",
    "kyyyk",
    "kyyyk",
    "kkkkk",
    "kyyyk",
    "kyyyk",
    "kkkkk",
)


def build_marked_icon(color: QColor, size: int = 64) -> QIcon:
    """The tray icon with an exclamation mark, shown while a click on it does something in the overlay."""
    pm = build_pokeball_icon(size).pixmap(size, size)
    colors = {"k": QColor(30, 32, 42), "y": color}
    cell = size * 13 / 16 / len(MARK_GRID)
    p = QPainter(pm)
    for gy, row in enumerate(MARK_GRID):
        for gx, ch in enumerate(row):
            p.fillRect(QRectF(size - (len(row) - gx) * cell, gy * cell, cell, cell), colors[ch])
    p.end()
    return QIcon(pm)


def build_pokeball_icon(size: int = 64) -> QIcon:
    scale = max(1, size // 16)
    img = QImage(16 * scale, 16 * scale, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)
    for gy, row in enumerate(POKEBALL_GRID):
        for gx, ch in enumerate(row):
            r, g, b, a = POKEBALL_PALETTE[ch]
            if a == 0:
                continue
            c = QColor(r, g, b, a)
            for dy in range(scale):
                for dx in range(scale):
                    img.setPixelColor(gx * scale + dx, gy * scale + dy, c)
    return QIcon(QPixmap.fromImage(img))


def format_tokens(count: int) -> str:
    if count >= 1_000_000_000:
        return f"{count / 1_000_000_000.0:.2f}B"
    if count >= 1_000_000:
        return f"{count / 1_000_000.0:.1f}M"
    if count >= 1_000:
        return f"{count / 1_000.0:.1f}K"
    return str(count)


def format_ep(ep: float) -> str:
    if ep >= 1_000:
        return f"{ep / 1_000.0:.1f}K"
    return str(int(ep))


SHOP_ITEM_SPRITE_KEY = {
    "megaStone": "mega-stone",
    "maxSoup": "max-soup",
    "rareCandy": "rare-candy",
    "everstone": "everstone",
    "shinyCharm": "shiny-charm",
    "rareEggCharm": "pokemon-egg",
    "rotoHatch": "roto-hatch",
    "explorerKit": "explorer-kit",
}


class ItemIconLabel(QLabel):
    def __init__(self, item_key: str, sprites: QtSpriteManager, size: int = 24) -> None:
        super().__init__()
        self._item_key = item_key
        self._size = size
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cached = sprites.get_cached_item(item_key)
        if cached:
            self._apply(cached)
        else:
            sprites.load_item_async(item_key, self._on_loaded)

    def _on_loaded(self, pm) -> None:
        if pm is not None:
            self._apply(pm)

    def _apply(self, pm: QPixmap) -> None:
        mode = (
            Qt.TransformationMode.SmoothTransformation
            if self._item_key == "gimmighoul-coin"
            else Qt.TransformationMode.FastTransformation
        )
        scaled = pm.scaled(
            QSize(self._size, self._size),
            Qt.AspectRatioMode.KeepAspectRatio,
            mode,
        )
        self.setPixmap(scaled)


class EvoItemIconLabel(QLabel):
    def __init__(self, slug: str, sprites: QtSpriteManager, size: int = 24) -> None:
        super().__init__()
        self._slug = slug
        self._size = size
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cached = sprites.get_cached_evo_item(slug)
        if cached:
            self._apply(cached)
        else:
            sprites.load_evo_item_async(slug, self._on_loaded)

    def _on_loaded(self, pm) -> None:
        if pm is not None:
            self._apply(pm)

    def _apply(self, pm: QPixmap) -> None:
        scaled = pm.scaled(
            QSize(self._size, self._size),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self.setPixmap(scaled)


class PokemonThumbLabel(QLabel):
    def __init__(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        sprites: QtSpriteManager,
        size: int = 40,
        dimmed: bool = False,
        special_form: Optional[PokemonSpecialForm] = None,
        animated: bool = False,
        still: bool = False,
    ) -> None:
        """`still` shows the first frame of the animated picture, for long lists."""
        super().__init__()
        self.species = species
        self._still = still
        self.is_shiny = is_shiny
        self.dimmed = dimmed
        self._size = size
        self._anim_frames: List[QPixmap] = []
        self._anim_delays: List[int] = []
        self._anim_idx = 0
        self._anim_timer: Optional[QTimer] = None
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background: rgba(255,255,255,0.06); border-radius: 8px; color: #888; font-size: 11px;"
        )
        if dimmed:
            self.setText("?")
            return

        self.setText("…")
        if animated:
            cached_anim = sprites.get_cached_animated_thumb(species, is_shiny, special_form=special_form)
            if cached_anim:
                self._on_anim_loaded(cached_anim)
            else:
                sprites.load_animated_thumb_async(
                    species, is_shiny, self._on_anim_loaded, special_form=special_form
                )
        else:
            cached = sprites.get_cached(species, is_shiny, special_form=special_form)
            if cached and cached.preview_pixmap:
                self._apply_pixmap(cached.preview_pixmap)
            else:
                sprites.load_async(species, is_shiny, self._on_loaded, special_form=special_form)

    def _on_loaded(self, sprite_set: Optional[PokemonSpriteSet]) -> None:
        if sprite_set and sprite_set.preview_pixmap:
            self._apply_pixmap(sprite_set.preview_pixmap)

    def _on_anim_loaded(self, data) -> None:
        if not data:
            return
        frames, delays = data
        if not frames:
            return
        self._anim_frames = [self._fitted(pm) for pm in frames]
        self._anim_delays = delays
        self._anim_idx = 0
        self.setText("")
        self.setPixmap(self._anim_frames[0])
        if len(self._anim_frames) > 1 and not self._still:
            self._anim_timer = QTimer(self)
            self._anim_timer.setSingleShot(True)
            self._anim_timer.timeout.connect(self._advance_anim)
            if self.isVisible():
                self._anim_timer.start(self._anim_delays[0])

    # The picture stands still while nobody can see it: on another tab or in the closed window.
    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._anim_timer is not None:
            self._anim_timer.start(self._anim_delays[self._anim_idx])

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._anim_timer is not None:
            self._anim_timer.stop()

    def _advance_anim(self) -> None:
        if not self._anim_frames or self._anim_timer is None:
            return
        self._anim_idx = (self._anim_idx + 1) % len(self._anim_frames)
        self.setPixmap(self._anim_frames[self._anim_idx])
        self._anim_timer.start(self._anim_delays[self._anim_idx])

    def _apply_pixmap(self, pm: QPixmap) -> None:
        self.setText("")
        self.setPixmap(self._fitted(pm))

    def _fitted(self, pm: QPixmap) -> QPixmap:
        """Enlarged pixels stay sharp. Pictures larger than the label are shrunk smoothly, or they lose whole rows."""
        room = self._size - 4
        shrinks = pm.width() > room or pm.height() > room
        return pm.scaled(
            QSize(room, room),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation if shrinks else Qt.TransformationMode.FastTransformation,
        )


class EvoItemIconLabel(QLabel):
    def __init__(self, slug: str, sprites: QtSpriteManager, size: int = 24) -> None:
        super().__init__()
        self._slug = slug
        self._size = size
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cached = sprites.get_cached_evo_item(slug)
        if cached:
            self._apply(cached)
        else:
            sprites.load_evo_item_async(slug, self._on_loaded)

    def _on_loaded(self, pm) -> None:
        if pm is not None:
            self._apply(pm)

    def _apply(self, pm: QPixmap) -> None:
        scaled = pm.scaled(
            QSize(self._size, self._size),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self.setPixmap(scaled)


class DashboardWindow(QWidget):
    def __init__(
        self,
        store: GameStore,
        sprites: QtSpriteManager,
        on_refresh_tokens,
        games,
        on_quit,
    ) -> None:
        super().__init__(None)
        self.store = store
        self.sprites = sprites
        self.games = games
        self.on_refresh_tokens = on_refresh_tokens
        self.on_quit = on_quit
        self._selected_gen = 0
        self._dex_query = ""
        self._shop_sub_tab = "general"
        self._selected_exp_dest = "viridian_forest"
        self._selected_exp_pets: List[str] = []
        # Opened with a button while another team is out, so the Pokémon below stay close
        self._exp_picker_open = False
        self._show_all_diary = False

        self.setWindowTitle("PokeRoam")
        self.setWindowIcon(build_pokeball_icon(64))
        self.setFixedSize(410, 580)
        self.setStyleSheet(
            """
            QWidget { background-color: #1C1F26; color: #ECEFF4; font-family: "Malgun Gothic", "Segoe UI"; }
            QLabel { background: transparent; }
            QCheckBox, QSlider { background-color: #252932; }
            QFrame#card { background-color: #252932; border-radius: 10px; }
            QFrame#petRow { background-color: #2D323E; border-radius: 8px; }
            QPushButton { background-color: #343A46; border: none; border-radius: 6px; padding: 5px 10px; color: #ECEFF4; }
            QPushButton:hover { background-color: #434B5B; }
            QProgressBar { background-color: #1A1D24; border-radius: 4px; height: 8px; text-align: center; }
            QProgressBar::chunk { background-color: #4C9AFF; border-radius: 4px; }
            QLineEdit { background-color: #252932; border: 1px solid #3B4252; border-radius: 6px; padding: 5px 8px; }
            QTabWidget::pane { border: none; }
            QTabBar::tab { background: #252932; color: #A0A8B8; padding: 6px 14px; border-radius: 6px; margin-right: 4px; }
            QTabBar::tab:selected { background: #4C9AFF; color: #FFFFFF; font-weight: bold; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        t_lbl = QLabel("PokeRoam")
        t_lbl.setStyleSheet("font-size: 15px; font-weight: bold;")
        title_row.addWidget(t_lbl)
        self._guide_btn = QPushButton("📖")
        self._guide_btn.setStyleSheet("background: transparent; font-size: 12px; padding: 0px;")
        self._guide_btn.setFixedSize(22, 20)
        self._guide_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._guide_btn.setToolTip(L("가이드 보기", "Open the guide"))
        self._guide_btn.setAccessibleName(L("가이드", "Guide"))
        self._guide_btn.clicked.connect(lambda: self._guide.toggle())
        title_row.addWidget(self._guide_btn)
        title_row.addStretch()
        self._sub_lbl = QLabel("")
        self._sub_lbl.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        title_box.addLayout(title_row)
        title_box.addWidget(self._sub_lbl)
        hdr.addLayout(title_box)
        hdr.addStretch()

        self._coin_box = QFrame()
        self._coin_box.setToolTip(L("모으령의 코인 (토큰 1M당 +0.35코인)", "Gimmighoul Coins (+0.35 per 1M tokens)"))
        self._coin_box.setStyleSheet(
            "background: rgba(245,158,11,0.18); border-radius: 10px;"
        )
        cbl = QHBoxLayout(self._coin_box)
        cbl.setContentsMargins(7, 3, 8, 3)
        cbl.setSpacing(4)
        cbl.addWidget(ItemIconLabel("gimmighoul-coin", self.sprites, size=14))
        self._coin_lbl = QLabel("0")
        self._coin_lbl.setStyleSheet("color: #F59E0B; font-weight: bold; font-size: 11px; background: transparent;")
        cbl.addWidget(self._coin_lbl)
        hdr.addWidget(self._coin_box)

        self._refresh_btn = QPushButton("↻")
        self._refresh_btn.setToolTip(L("토큰 로그 지금 새로고침", "Refresh token logs now"))
        self._refresh_btn.setFixedWidth(30)
        self._refresh_btn.clicked.connect(self.on_refresh_tokens)
        hdr.addWidget(self._refresh_btn)

        self._boss_btn = QPushButton(L("보스 키", "Boss Key"))
        self._boss_btn.setToolTip(L("화면 공유용 전체 숨기기/보이기 (Ctrl+Alt+Shift+P)", "Hide/show all desktop Pokémon (Ctrl+Alt+Shift+P)"))
        self._boss_btn.clicked.connect(self.store.toggle_boss_key)
        hdr.addWidget(self._boss_btn)
        root.addLayout(hdr)

        # A row of its own while a newer version is out
        # Percent of the download while it runs, "ready" while an automatic update waits, "failed" after an error
        self._update_step = None
        self._update_retry_at = 0.0
        self._waiting_version, self._was_calm = "", False
        self._calm_timer = QTimer(self)
        self._calm_timer.setInterval(5_000)
        self._calm_timer.timeout.connect(self._restart_when_calm)
        self._update_bar = QFrame()
        self._update_bar.setObjectName("updateBar")
        self._update_bar.setStyleSheet("QFrame#updateBar { background-color: #1D3A2B; border-radius: 8px; }")
        ubl = QHBoxLayout(self._update_bar)
        ubl.setContentsMargins(10, 6, 8, 6)
        words = QVBoxLayout()
        words.setSpacing(1)
        self._update_title, self._update_detail = QLabel(""), QLabel("")
        self._update_title.setStyleSheet("font-size: 12px; font-weight: bold;")
        self._update_detail.setStyleSheet("font-size: 11px; color: #A7B8AE;")
        words.addWidget(self._update_title)
        words.addWidget(self._update_detail)
        ubl.addLayout(words, 1)
        self._update_btn = QPushButton("")
        self._update_btn.setStyleSheet("background-color: #22C55E; color: #0B1F13; font-weight: bold;")
        self._update_btn.clicked.connect(lambda: self._update_app())
        ubl.addWidget(self._update_btn)
        self._update_bar.setVisible(False)
        root.addWidget(self._update_bar)

        # Tabs
        self._tabs = QTabWidget()
        self._home_tab = QWidget()
        self._box_tab = QWidget()
        self._shop_tab = QWidget()
        self._friends_tab = QWidget()
        self._dex_tab = QWidget()
        self._settings_tab = QWidget()
        self._tabs.addTab(self._home_tab, L("홈", "Home"))
        self._tabs.addTab(self._box_tab, L("보유", "Party"))
        self._tabs.addTab(self._shop_tab, L("상점", "Shop"))
        self._tabs.addTab(self._friends_tab, L("친구", "Friends"))
        self._tabs.addTab(self._dex_tab, L("도감", "Dex"))
        self._tabs.addTab(self._settings_tab, L("설정", "Config"))
        self._tabs.tabBarClicked.connect(self._on_tab_clicked)
        self._tabs.currentChanged.connect(self._on_tab_changed)

        # A page takes the place of the tabs while it is open
        from .detail_view import PokemonDetailPage
        from .friend_box import FriendBoxPage
        from .guide_view import GuidePage
        from .trade_view import TradeCards, TradePickPage
        self._detail = PokemonDetailPage(self.store, self.sprites, self.refresh_ui)
        self._guide = GuidePage(self.sprites, self.refresh_ui)
        self._friend_box = FriendBoxPage(
            self.store, self.sprites, self.refresh_ui, self._open_friend_pet)
        self._trade_pick = TradePickPage(self.store, self.sprites, self.refresh_ui, self._show_friends)
        self._trade_cards = TradeCards(self.store, self.sprites, self.refresh_ui)
        self._detail.on_trade = self._trade_pick.open
        self._pages = QStackedWidget()
        self._pages.addWidget(self._tabs)
        self._pages.addWidget(self._detail)
        self._pages.addWidget(self._guide)
        self._pages.addWidget(self._friend_box)
        self._pages.addWidget(self._trade_pick)
        root.addWidget(self._pages)

        self._build_home_skeleton()
        self._build_box_skeleton()
        self._build_shop_skeleton()
        self._build_friends_skeleton()
        self._build_dex_skeleton()
        self._build_settings_skeleton()
        self.store.on_ceremony = self._show_ceremony_dialog
        self.store.on_new_version = self._update_if_automatic
        self.refresh_ui()

    def _show_ceremony_dialog(self, payload: dict) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("PokeRoam")
        dlg.setFixedSize(330, 320)
        dlg.setStyleSheet("QDialog { background-color: #141720; color: #FFFFFF; }")
        lay = QVBoxLayout(dlg)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(12)

        title = QLabel("")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 14px; font-weight: bold; color: #FFFFFF;")
        lay.addWidget(title)

        stage = QFrame()
        stage.setObjectName("stage")
        stage.setFixedSize(120, 120)
        stage.setStyleSheet("QFrame#stage { background: rgba(255,255,255,0.06); border-radius: 60px; }")
        sl = QVBoxLayout(stage)
        sl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(stage, alignment=Qt.AlignmentFlag.AlignCenter)

        info = QLabel("")
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info.setWordWrap(True)
        info.setStyleSheet("font-size: 12px; color: #E5E7EB;")
        lay.addWidget(info)

        ok_btn = QPushButton(L("확인", "OK"))
        ok_btn.setVisible(False)
        ok_btn.setStyleSheet("background-color: #4C9AFF; color: white; font-weight: bold; padding: 6px 22px; border-radius: 12px;")
        ok_btn.clicked.connect(dlg.accept)
        lay.addWidget(ok_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        kind = payload.get("kind")
        pet: OwnedPokemon = payload["pet"]
        coin_bonus = int(payload.get("coin_bonus", 0))
        step = {"n": 0}

        def _set_stage_widget(w: QWidget) -> None:
            while sl.count():
                it = sl.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            sl.addWidget(w, alignment=Qt.AlignmentFlag.AlignCenter)

        if kind == "hatch":
            sp: PokemonSpecies = payload["species"]
            title.setText(L("어라…? 알의 상태가…!", "Oh? The Egg is hatching!"))
            _set_stage_widget(ItemIconLabel("pokemon-egg", self.sprites, size=76))
            info.setText(L("두근두근…", "Crack… crack…"))

            timer = QTimer(dlg)
            def _tick_hatch() -> None:
                step["n"] += 1
                if step["n"] < 14:
                    pad = 8 if step["n"] % 2 == 0 else -8
                    sl.setContentsMargins(max(0, pad), 0, max(0, -pad), 0)
                elif step["n"] == 14:
                    sl.setContentsMargins(0, 0, 0, 0)
                    stage.setStyleSheet("QFrame#stage { background: rgba(255,255,255,0.92); border-radius: 60px; }")
                else:
                    timer.stop()
                    stage.setStyleSheet("QFrame#stage { background: rgba(76,154,255,0.18); border: 2px solid #F59E0B; border-radius: 60px; }")
                    _set_stage_widget(PokemonThumbLabel(sp, pet.is_shiny, self.sprites, size=88, animated=True))
                    title.setText(L("✨ 이로치 탄생!" if pet.is_shiny else "🎉 알에서 부화했어요!", "✨ Shiny Hatched!" if pet.is_shiny else "🎉 It Hatched!"))
                    info.setText(
                        f"<b>{sp.display_name}</b> {pet.gender_symbol} Lv.{pet.level} · {pet.nature_display} [{sp.rarity_label}]<br>"
                        + L(f"모으령의 코인 +🪙{coin_bonus} 획득!", f"Earned +🪙{coin_bonus} Gimmighoul Coins!")
                    )
                    ok_btn.setVisible(True)
            timer.timeout.connect(_tick_hatch)
            timer.start(100)
        else:
            old_sp: PokemonSpecies = payload["old_species"]
            new_sp: PokemonSpecies = payload["new_species"]
            title.setText(L(f"어라…? {old_sp.name_ko}의 상태가…!", f"What? {old_sp.name_en} is evolving!"))
            _set_stage_widget(PokemonThumbLabel(old_sp, pet.is_shiny, self.sprites, size=82, animated=True))
            info.setText("✨ ✨ ✨")

            timer = QTimer(dlg)
            def _tick_evo() -> None:
                step["n"] += 1
                if step["n"] < 16:
                    show_new = step["n"] % 2 == 1
                    _set_stage_widget(PokemonThumbLabel(new_sp if show_new else old_sp, pet.is_shiny, self.sprites, size=82, animated=False))
                    stage.setStyleSheet("QFrame#stage { background: rgba(56,189,248,0.32); border-radius: 60px; }")
                elif step["n"] == 16:
                    stage.setStyleSheet("QFrame#stage { background: rgba(255,255,255,0.95); border-radius: 60px; }")
                else:
                    timer.stop()
                    stage.setStyleSheet("QFrame#stage { background: rgba(245,158,11,0.20); border: 2px solid #F59E0B; border-radius: 60px; }")
                    _set_stage_widget(PokemonThumbLabel(new_sp, pet.is_shiny, self.sprites, size=88, animated=True))
                    title.setText(L("✨ 진화 완료!", "✨ Evolution Complete!"))
                    info.setText(
                        L(f"축하합니다! {old_sp.name_ko}은(는) <b>{new_sp.name_ko}</b>(으)로 진화했다!<br>+🪙{coin_bonus} 획득!",
                          f"Congratulations! {old_sp.name_en} evolved into <b>{new_sp.name_en}</b>!<br>+🪙{coin_bonus} earned!")
                    )
                    ok_btn.setVisible(True)
            timer.timeout.connect(_tick_evo)
            timer.start(115)

        dlg.exec()

    def closeEvent(self, event) -> None:
        # Minimize to tray instead of quitting
        event.ignore()
        self.hide()

    def _refresh_update_bar(self) -> None:
        upd, step = self.store.available_update, self._update_step
        self._update_bar.setVisible(upd is not None)
        if upd is None:
            return
        title = L(f"새 버전이 나왔어요: v{upd.version}", f"A new version is out: v{upd.version}")
        button = L("업데이트", "Update")
        if isinstance(step, int):
            title = L(f"v{upd.version} 받는 중 {step}%", f"Downloading v{upd.version}: {step}%")
            detail = L("다 받으면 앱이 다시 켜져요.", "The app restarts when it is done.")
        elif step == "ready":
            title, button = L(f"v{upd.version} 준비됐어요", f"v{upd.version} is ready"), L("지금 다시 켜기", "Restart Now")
            detail = L("쓰지 않을 때 앱이 알아서 다시 켜져요.", "The app restarts when you are not using it.")
        elif step == "failed":
            title, button = L("업데이트하지 못했어요", "The update did not work"), L("직접 받기", "Download")
            detail = L("지금 앱은 그대로예요. 직접 받아 주세요.", "Nothing was changed. Please download it.")
        elif updater.is_exe():
            detail = L("받아서 앱을 다시 켜요. 저장 데이터는 그대로예요.", "Downloads it and restarts. Your save stays.")
        else:
            button = "GitHub"
            detail = L("받은 폴더에서 git pull을 하고 다시 켜 주세요.", "Run git pull in the folder and restart.")
        self._update_title.setText(title)
        self._update_detail.setText(detail)
        self._update_bar.setToolTip(upd.notes)
        self._update_btn.setText(button)
        self._update_btn.setVisible(not isinstance(step, int))

    def _update_app(self) -> None:
        """Downloads the new exe, takes its place and restarts. When that is not possible the download page opens."""
        upd = self.store.available_update
        if upd is None or isinstance(self._update_step, int):
            return
        if not updater.is_exe() or self._update_step == "failed":
            self._show_update_step(None)
            webbrowser.open(updater.RELEASE_PAGE)
        elif self._update_step == "ready":
            self._restart_updated(self._waiting_version)
        else:
            self._download_update(upd.version, self._restart_updated, lambda: self._show_update_step("failed"))

    def _update_if_automatic(self) -> None:
        """The checkbox in the settings: does the same alone, at a moment when nobody uses the app. It restarts only
        once for a version. If the new app turns out to be an old one, the rest is up to the button."""
        upd, settings = self.store.available_update, self.store.settings
        if (upd and settings.auto_update and settings.auto_updated_to != upd.version and self._update_step is None
                and time.monotonic() >= self._update_retry_at and updater.is_exe()):
            self._download_update(upd.version, lambda: self._wait_for_calm(upd.version), self._try_update_later)

    def _download_update(self, version: str, done, failed) -> None:
        self._show_update_step(0)
        on_main = self.store.main_thread_invoke

        def worker() -> None:
            try:
                updater.download(version, lambda p: on_main(lambda: self._show_update_step(p)))
            except Exception:
                on_main(failed)
            else:
                on_main(done)

        threading.Thread(target=worker, daemon=True, name="pokeroam-update").start()

    def _try_update_later(self) -> None:
        """Nobody asked for it right now, so there is nothing to report. The button is still there."""
        self._update_retry_at = time.monotonic() + 3600
        self._show_update_step(None)

    def _wait_for_calm(self, version: str) -> None:
        self._waiting_version, self._was_calm = version, False
        self._show_update_step("ready")
        self._calm_timer.start()

    def _restart_when_calm(self) -> None:
        upd = self.store.available_update
        if not self.store.settings.auto_update or not upd or upd.version != self._waiting_version:
            # Switched off, or an even newer version came out
            self._calm_timer.stop()
            updater.discard()
            self._show_update_step(None)
            return
        in_use = (self.isVisible() and not self.isMinimized()) or QApplication.activeModalWidget() is not None \
            or self.games.in_use or self.store.is_trading or self.store.is_cloud_syncing
        if not in_use and self._was_calm:
            self._restart_updated(self._waiting_version, self._try_update_later)
        self._was_calm = not in_use

    def _restart_updated(self, automatic_version: str = "", failed=None) -> None:
        self._calm_timer.stop()
        try:
            exe = updater.swap()
            if automatic_version:
                self.store.settings.auto_updated_to = automatic_version
                self.store.save_now()
            updater.restart(exe)
        except OSError:
            failed() if failed else self._show_update_step("failed")
        else:
            self.on_quit()

    def _show_update_step(self, step) -> None:
        self._update_step = step
        self._refresh_update_bar()

    # MARK: - Tab Skeletons

    def _build_home_skeleton(self) -> None:
        lay = QVBoxLayout(self._home_tab)
        lay.setContentsMargins(0, 6, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._home_content = QWidget()
        self._home_layout = QVBoxLayout(self._home_content)
        self._home_layout.setContentsMargins(0, 0, 4, 0)
        self._home_layout.setSpacing(10)
        scroll.setWidget(self._home_content)
        lay.addWidget(scroll)

    def _build_box_skeleton(self) -> None:
        lay = QVBoxLayout(self._box_tab)
        lay.setContentsMargins(0, 6, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._box_content = QWidget()
        self._box_layout = QVBoxLayout(self._box_content)
        self._box_layout.setContentsMargins(0, 0, 4, 0)
        self._box_layout.setSpacing(8)
        scroll.setWidget(self._box_content)
        lay.addWidget(scroll)

    def _build_shop_skeleton(self) -> None:
        lay = QVBoxLayout(self._shop_tab)
        lay.setContentsMargins(0, 6, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._shop_content = QWidget()
        self._shop_layout = QVBoxLayout(self._shop_content)
        self._shop_layout.setContentsMargins(0, 0, 4, 0)
        self._shop_layout.setSpacing(8)
        scroll.setWidget(self._shop_content)
        lay.addWidget(scroll)

    def _build_friends_skeleton(self) -> None:
        lay = QVBoxLayout(self._friends_tab)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(8)

        # Share setup card (persistent inputs so typing is never lost on refresh)
        share_card = QFrame()
        share_card.setObjectName("card")
        sl = QVBoxLayout(share_card)
        sl.setSpacing(6)
        hdr = QHBoxLayout()
        self._share_hdr_lbl = QLabel(L("<b>🤝 내 프로필 공유</b>", "<b>🤝 Share My Profile</b>"))
        hdr.addWidget(self._share_hdr_lbl)
        hdr.addStretch()
        self._tok_btn = QPushButton(L("클라우드 PAT", "Cloud PAT"))
        self._tok_btn.setStyleSheet("font-size: 10px; padding: 2px 7px;")
        self._tok_btn.clicked.connect(
            lambda: webbrowser.open("https://github.com/settings/tokens/new?scopes=gist&description=PokeRoam")
        )
        hdr.addWidget(self._tok_btn)
        sl.addLayout(hdr)

        self._share_info_lbl = QLabel()
        self._share_info_lbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        self._share_info_lbl.setWordWrap(True)
        sl.addWidget(self._share_info_lbl)

        code_row = QHBoxLayout()
        self._friend_code_lbl = QLabel(self.store.friend_share.friend_code)
        self._friend_code_lbl.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 15px; font-weight: bold; color: #5EEAD4; "
            "background: rgba(20,184,166,0.16); padding: 3px 10px; border-radius: 6px;"
        )
        self._friend_code_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        code_row.addWidget(self._friend_code_lbl)

        self._copy_url_btn = QPushButton(L("코드 복사", "Copy Code"))
        self._copy_url_btn.setStyleSheet("background-color: rgba(20,184,166,0.25); color: #5EEAD4; font-weight: bold; font-size: 11px;")
        self._copy_url_btn.clicked.connect(self._on_copy_share_url)
        code_row.addWidget(self._copy_url_btn)

        self._pub_btn = QPushButton(L("지금 갱신", "Sync Now"))
        self._pub_btn.setStyleSheet("background-color: #2E64B5; font-weight: bold; font-size: 11px;")
        self._pub_btn.clicked.connect(self._on_save_share_settings)
        code_row.addWidget(self._pub_btn)

        # My profile leaves this computer only after the start button
        self._start_share_btn = QPushButton()
        self._start_share_btn.setStyleSheet("background-color: rgba(20,184,166,0.25); color: #5EEAD4; font-weight: bold; font-size: 11px;")
        self._start_share_btn.clicked.connect(self._on_start_sharing)
        code_row.addWidget(self._start_share_btn)
        self._stop_share_btn = QPushButton()
        self._stop_share_btn.setStyleSheet("background: rgba(245,158,11,0.24); color: #F59E0B; font-weight: bold; font-size: 11px;")
        self._stop_share_btn.clicked.connect(self.store.stop_sharing)
        code_row.addWidget(self._stop_share_btn)
        self._clear_share_btn = QPushButton()
        self._clear_share_btn.setStyleSheet("background: rgba(245,158,11,0.24); color: #F59E0B; font-weight: bold; font-size: 11px;")
        self._clear_share_btn.clicked.connect(self.store.clear_shared_profile)
        code_row.addWidget(self._clear_share_btn)
        code_row.addStretch()
        sl.addLayout(code_row)

        # Shown while a profile under an earlier code is still waiting to be emptied
        self._abandoned_lbl = QLabel()
        self._abandoned_lbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        self._abandoned_lbl.setWordWrap(True)
        sl.addWidget(self._abandoned_lbl)
        abandoned_row = QHBoxLayout()
        self._abandoned_btn = QPushButton()
        self._abandoned_btn.setStyleSheet("background: rgba(245,158,11,0.24); color: #F59E0B; font-weight: bold; font-size: 11px;")
        self._abandoned_btn.clicked.connect(self.store.empty_abandoned_profiles)
        abandoned_row.addWidget(self._abandoned_btn)
        abandoned_row.addStretch()
        sl.addLayout(abandoned_row)

        r_nick = QHBoxLayout()
        self._nick_lbl = QLabel(L("닉네임", "Name"))
        r_nick.addWidget(self._nick_lbl)
        self._friend_nick_edit = QLineEdit(self.store.friend_share.nickname)
        self._friend_nick_edit.setPlaceholderText(L("트레이너", "Trainer"))
        r_nick.addWidget(self._friend_nick_edit, 1)
        self._save_share_btn = QPushButton(L("저장", "Save"))
        self._save_share_btn.setStyleSheet("font-size: 10px; padding: 3px 10px;")
        self._save_share_btn.clicked.connect(self._on_save_share_settings)
        r_nick.addWidget(self._save_share_btn)
        sl.addLayout(r_nick)

        r_tok = QHBoxLayout()
        self._tok_lbl = QLabel(L("PAT(선택)", "PAT(Opt)"))
        r_tok.addWidget(self._tok_lbl)
        self._friend_token_edit = QLineEdit(self.store.friend_sync.load_token())
        self._friend_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._friend_token_edit.setPlaceholderText(L("(선택) 클라우드 세이브용 GitHub PAT", "(Optional) GitHub PAT for Cloud Save"))
        r_tok.addWidget(self._friend_token_edit, 1)
        self._tok_eye_btn = QPushButton("👁")
        self._tok_eye_btn.setFixedWidth(28)
        self._tok_eye_btn.setToolTip(L("토큰 표시/숨기기", "Show/Hide token"))
        self._tok_eye_btn.clicked.connect(self._toggle_token_visibility)
        r_tok.addWidget(self._tok_eye_btn)
        self._paste_tok_btn = QPushButton(L("붙여넣기", "Paste"))
        self._paste_tok_btn.setStyleSheet("font-size: 10px; padding: 3px 6px;")
        self._paste_tok_btn.clicked.connect(self._paste_token_from_clipboard)
        r_tok.addWidget(self._paste_tok_btn)
        sl.addLayout(r_tok)

        self._chk_share_box = QCheckBox()
        self._chk_share_box.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        self._chk_share_box.clicked.connect(self._on_share_box)
        sl.addWidget(self._chk_share_box)
        self._chk_share_tokens = QCheckBox(L("오늘 사용량과 성장에 반영된 토큰도 친구에게 공유", "Also share today's tokens and tokens counted for growth"))
        self._chk_share_tokens.setChecked(self.store.friend_share.share_tokens)
        self._chk_share_tokens.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        self._chk_share_tokens.clicked.connect(self._on_save_share_settings)
        sl.addWidget(self._chk_share_tokens)

        self._friend_status_lbl = QLabel("")
        self._friend_status_lbl.setStyleSheet("font-size: 10px; color: #5EEAD4;")
        self._friend_status_lbl.setWordWrap(True)
        sl.addWidget(self._friend_status_lbl)
        lay.addWidget(share_card)

        # Add friend bar
        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self._friend_src_edit = QLineEdit()
        self._friend_src_edit.setPlaceholderText(L("6자리 친구 코드 또는 Gist 주소 입력", "Enter 6-char Friend Code or Gist URL"))
        add_row.addWidget(self._friend_src_edit, 1)
        self._add_friend_btn = QPushButton(L("추가", "Add"))
        self._add_friend_btn.setStyleSheet("background-color: #4C9AFF; font-weight: bold;")
        self._add_friend_btn.clicked.connect(self._on_add_friend)
        add_row.addWidget(self._add_friend_btn)
        self._ref_friends_btn = QPushButton("↻")
        self._ref_friends_btn.setFixedWidth(30)
        self._ref_friends_btn.setToolTip(L("친구 파티 전체 새로고침", "Refresh all friends"))
        self._ref_friends_btn.clicked.connect(self.store.refresh_all_friends)
        add_row.addWidget(self._ref_friends_btn)
        lay.addLayout(add_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._friends_content = QWidget()
        self._friends_layout = QVBoxLayout(self._friends_content)
        self._friends_layout.setContentsMargins(0, 0, 4, 0)
        self._friends_layout.setSpacing(8)
        scroll.setWidget(self._friends_content)
        lay.addWidget(scroll, 1)

    def _build_dex_skeleton(self) -> None:
        lay = QVBoxLayout(self._dex_tab)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(6)

        self._dex_search = QLineEdit()
        self._dex_search.setPlaceholderText(L("이름 또는 번호 검색 (예: 피카츄, 0025)", "Search name or # (e.g. Pikachu, 0025)"))
        self._dex_search.textChanged.connect(self._on_dex_search_changed)
        lay.addWidget(self._dex_search)

        gen_row = QHBoxLayout()
        gen_row.setSpacing(4)
        self._gen_combo = QComboBox()
        self._gen_combo.addItem(L("전체 세대 (1~9세대)", "All Gens (1–9)"), 0)
        for g in range(1, 10):
            self._gen_combo.addItem(L(f"{g}세대", f"Gen {g}"), g)
        self._gen_combo.currentIndexChanged.connect(self._on_gen_changed)
        gen_row.addWidget(self._gen_combo)
        self._dex_stat_lbl = QLabel("")
        self._dex_stat_lbl.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        gen_row.addStretch()
        gen_row.addWidget(self._dex_stat_lbl)
        lay.addLayout(gen_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._dex_content = QWidget()
        self._dex_grid = QGridLayout(self._dex_content)
        self._dex_grid.setContentsMargins(0, 0, 4, 0)
        self._dex_grid.setSpacing(6)
        scroll.setWidget(self._dex_content)
        lay.addWidget(scroll)

    def _build_settings_skeleton(self) -> None:
        page = QVBoxLayout(self._settings_tab)
        page.setContentsMargins(0, 6, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(10)
        scroll.setWidget(content)
        page.addWidget(scroll)

        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setSpacing(8)

        # Language selector
        r0 = QHBoxLayout()
        self._lang_lbl = QLabel(L("언어 / Language", "Language / 언어"))
        self._lang_combo = QComboBox()
        for val, text in [
            ("system", L("자동 (OS)", "Auto (OS)")),
            ("ko", "한국어"),
            ("en", "English"),
        ]:
            self._lang_combo.addItem(text, val)
        self._lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        r0.addWidget(self._lang_lbl)
        r0.addStretch()
        r0.addWidget(self._lang_combo)
        cl.addLayout(r0)

        # Start with Windows
        self._chk_start = QCheckBox()
        self._chk_start.setEnabled(autostart.is_available())
        self._chk_start.toggled.connect(self._on_autostart)
        cl.addWidget(self._chk_start)
        self._start_hint = QLabel()
        self._start_hint.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        self._start_hint.setWordWrap(True)
        self._start_hint.hide()
        cl.addWidget(self._start_hint)
        self._show_autostart_texts()

        # Updates
        r0 = QHBoxLayout()
        self._chk_update = QCheckBox()
        self._chk_update.toggled.connect(self._on_auto_update)
        r0.addWidget(self._chk_update)
        r0.addStretch()
        version = QLabel(f"v{self.store.local_app_version}")
        version.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        r0.addWidget(version)
        cl.addLayout(r0)
        self._update_hint = QLabel("")
        self._update_hint.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        self._update_hint.setWordWrap(True)
        cl.addWidget(self._update_hint)
        self._show_auto_update_texts()

        # Sprite scale
        r1 = QHBoxLayout()
        self._scale_lbl = QLabel(L("도트 크기: 2.0x", "Sprite Scale: 2.0x"))
        self._scale_slider = QSlider(Qt.Orientation.Horizontal)
        self._scale_slider.setRange(6, 12)  # * 0.25 -> 1.5..3.0
        self._scale_slider.valueChanged.connect(self._on_scale_changed)
        r1.addWidget(self._scale_lbl)
        r1.addWidget(self._scale_slider)
        cl.addLayout(r1)

        # Walk speed
        r2 = QHBoxLayout()
        self._speed_lbl = QLabel(L("이동 속도: 1.0x", "Walk Speed: 1.0x"))
        self._speed_slider = QSlider(Qt.Orientation.Horizontal)
        self._speed_slider.setRange(2, 8)  # * 0.25 -> 0.5..2.0
        self._speed_slider.valueChanged.connect(self._on_speed_changed)
        r2.addWidget(self._speed_lbl)
        r2.addWidget(self._speed_slider)
        cl.addLayout(r2)

        # Max roaming
        r3 = QHBoxLayout()
        self._max_lbl = QLabel(L("바탕화면 최대 마릿수", "Max Roaming Pokémon"))
        r3.addWidget(self._max_lbl)
        self._max_spin = QSpinBox()
        self._max_spin.setRange(1, 30)
        self._max_spin.valueChanged.connect(self._on_max_changed)
        r3.addStretch()
        r3.addWidget(self._max_spin)
        cl.addLayout(r3)

        # Growth pace, only listed after the settings tab was clicked with the Alt key held down
        self._pace_row = QWidget()
        self._pace_row.setObjectName("paceRow")
        self._pace_row.setStyleSheet("#paceRow { background: transparent; }")
        self._pace_row.hide()
        r4 = QHBoxLayout(self._pace_row)
        r4.setContentsMargins(0, 0, 0, 0)
        self._pace_lbl = QLabel(L("성장 페이스", "Growth Pacing"))
        r4.addWidget(self._pace_lbl)
        self._pace_combo = QComboBox()
        for val, text in [
            (0.5, L("0.5x (초장기전)", "0.5x (Slow)")),
            (1.0, L("1.0x (묵직함 · 기본)", "1.0x (Default)")),
            (1.5, L("1.5x (적당함)", "1.5x (Moderate)")),
            (2.5, L("2.5x (쾌속)", "2.5x (Fast)")),
        ]:
            self._pace_combo.addItem(text, val)
        self._pace_combo.currentIndexChanged.connect(self._on_pace_changed)
        r4.addStretch()
        r4.addWidget(self._pace_combo)
        cl.addWidget(self._pace_row)

        self._chk_mouse = QCheckBox(L("마우스 근처에 오면 반응 (♥ + 깡총)", "React to cursor nearby (♥ + Hop)"))
        self._chk_mouse.toggled.connect(lambda v: self._set_setting("mouse_reaction_enabled", v))
        cl.addWidget(self._chk_mouse)

        self._chk_hover = QCheckBox(L("마우스 올리면 이름·레벨 표시", "Show name && level on hover"))
        self._chk_hover.toggled.connect(lambda v: self._set_setting("show_name_labels_on_hover", v))
        cl.addWidget(self._chk_hover)

        self._chk_multi = QCheckBox(L("멀티 모니터 전체 돌아다니기", "Roam across all monitors"))
        self._chk_multi.toggled.connect(lambda v: self._set_setting("show_across_all_screens", v))
        cl.addWidget(self._chk_multi)

        self._chk_top = QCheckBox(L("항상 앱 창 위에 표시 (기본: 바탕화면만)", "Always on top of windows (default: desktop only)"))
        self._chk_top.toggled.connect(lambda v: self._set_setting("always_on_top", v))
        cl.addWidget(self._chk_top)

        self._chk_manual = QCheckBox(L("부화·진화 직접 눌러서 연출 보기 (경험치 무손실)", "Watch hatching && evolution manually (zero XP loss)"))
        self._chk_manual.toggled.connect(lambda v: self._set_setting("manual_hatch_and_evo", v))
        cl.addWidget(self._chk_manual)

        lay.addWidget(card)

        # Cloud Save Sync Card (macOS <-> Windows)
        cloud_card = QFrame()
        cloud_card.setObjectName("card")
        ccl = QVBoxLayout(cloud_card)
        ccl.setSpacing(6)
        self._cloud_hdr_lbl = QLabel(L("<b>☁️ 클라우드 세이브 동기화 (macOS ↔ Windows)</b>", "<b>☁️ Cloud Save Sync (macOS ↔ Windows)</b>"))
        ccl.addWidget(self._cloud_hdr_lbl)
        self._cloud_desc_lbl = QLabel(L(
            "전용 비공개 Gist(pokeroam_save.json)에 포켓몬·도감·코인·알 진행도를 백업합니다. "
            "다른 PC에서 같은 GitHub 토큰으로 불러오면 로컬 토큰 기준선과 화면 설정은 유지한 채 이어할 수 있어요.",
            "Backs up Pokémon, Pokédex, coins, and egg progress to a separate private Gist (pokeroam_save.json). "
            "Pull on another PC with the same GitHub token to continue seamlessly.",
        ))
        self._cloud_desc_lbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        self._cloud_desc_lbl.setWordWrap(True)
        ccl.addWidget(self._cloud_desc_lbl)

        crow = QHBoxLayout()
        self._cloud_push_btn = QPushButton(L("☁️ 클라우드에 백업", "☁️ Push Backup"))
        self._cloud_push_btn.setStyleSheet("background-color: #2E64B5; font-weight: bold; font-size: 11px;")
        self._cloud_push_btn.clicked.connect(self.store.push_cloud_save)
        crow.addWidget(self._cloud_push_btn)

        self._cloud_pull_btn = QPushButton(L("⬇️ 클라우드에서 불러오기", "⬇️ Pull Backup"))
        self._cloud_pull_btn.setStyleSheet("background-color: rgba(20,184,166,0.25); color: #5EEAD4; font-weight: bold; font-size: 11px;")
        self._cloud_pull_btn.clicked.connect(self.store.pull_cloud_save)
        crow.addWidget(self._cloud_pull_btn)
        crow.addStretch()
        ccl.addLayout(crow)

        self._cloud_status_lbl = QLabel("")
        self._cloud_status_lbl.setStyleSheet("font-size: 10px; color: #5EEAD4;")
        self._cloud_status_lbl.setWordWrap(True)
        ccl.addWidget(self._cloud_status_lbl)
        lay.addWidget(cloud_card)

        self._info_lbl = QLabel(L(
            "• 보스 키 (전체 숨기기/보이기): Ctrl + Alt + Shift + P\n"
            "• 모든 토큰 통계는 로컬 파일만 읽기 전용으로 확인합니다.\n"
            "• 저장 경로: %LOCALAPPDATA%\\PokeRoam\\state.json",
            "• Boss Key (hide/show all): Ctrl + Alt + Shift + P\n"
            "• Token stats are scanned read-only from local logs.\n"
            "• Save path: %LOCALAPPDATA%\\PokeRoam\\state.json",
        ))
        self._info_lbl.setStyleSheet("font-size: 11px; color: #9AA4B2; padding: 6px;")
        self._info_lbl.setWordWrap(True)
        lay.addWidget(self._info_lbl)

        lay.addStretch()
        self._quit_btn = QPushButton(L("PokeRoam 종료", "Quit PokeRoam"))
        self._quit_btn.setStyleSheet("background-color: #C93B3B; font-weight: bold; padding: 7px;")
        self._quit_btn.clicked.connect(self.on_quit)
        lay.addWidget(self._quit_btn)

    # MARK: - Refresh Logic

    def refresh_ui(self) -> None:
        cat = PokemonCatalog.shared()
        self._coin_lbl.setText(f"{self.store.coins}")
        self._sub_lbl.setText(L(
            f"도감 {len(self.store.discovered_species_ids)} / {len(cat.all_species)} · "
            f"바탕화면 {len(self.store.roaming_pokemon) + len(self.store.visiting_guests)}마리",
            f"Dex {len(self.store.discovered_species_ids)} / {len(cat.all_species)} · "
            f"Roaming {len(self.store.roaming_pokemon) + len(self.store.visiting_guests)}",
        ))
        self._refresh_update_bar()
        if self.store.settings.is_hidden_by_boss_key:
            self._boss_btn.setText(L("🙈 숨김 중", "🙈 Hidden"))
            self._boss_btn.setStyleSheet("background-color: #B45309; color: white; font-weight: bold;")
        else:
            self._boss_btn.setText(L("보스 키", "Boss Key"))
            self._boss_btn.setStyleSheet("")

        if self._guide.is_open:
            self._pages.setCurrentWidget(self._guide)
            self._guide.refresh()
            return
        for page in (self._trade_pick, self._detail, self._friend_box):
            if page.is_open:
                self._pages.setCurrentWidget(page)
                page.refresh()
                return
        self._pages.setCurrentWidget(self._tabs)
        idx = self._tabs.currentIndex()
        if idx == 0:
            self._render_home()
        elif idx == 1:
            self._render_box()
        elif idx == 2:
            self._render_shop()
        elif idx == 3:
            self._render_friends()
        elif idx == 4:
            self._render_dex()
        elif idx == 5:
            self._sync_settings_controls()

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _render_home(self) -> None:
        from .game_window import game_card
        self._clear_layout(self._home_layout)
        self._home_layout.addWidget(game_card(self, self.games))
        egg = self.store.egg
        pct = int(egg.progress * 100.0)
        contrib = max(egg.time_contributed_ep + egg.token_contributed_ep, 1.0)
        tok_pct = int(round((egg.token_contributed_ep / contrib) * 100.0))

        # Egg Card
        egg_card = QFrame()
        egg_card.setObjectName("card")
        el = QVBoxLayout(egg_card)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(ItemIconLabel("pokemon-egg", self.sprites, size=17))
        top.addWidget(QLabel(L("부화 중인 알", "Incubating Egg")))
        top.addStretch()
        p_lbl = QLabel(f"{pct}%")
        p_lbl.setStyleSheet("color: #4C9AFF; font-weight: bold;")
        top.addWidget(p_lbl)
        el.addLayout(top)

        bar = QProgressBar()
        bar.setRange(0, 1000)
        bar.setValue(int(egg.progress * 1000))
        bar.setTextVisible(False)
        el.addWidget(bar)

        bot = QHBoxLayout()
        l1 = QLabel(f"{format_ep(egg.current_ep)} / {format_ep(egg.target_ep)} EP")
        l1.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        l2 = QLabel(L(f"시간 {100 - tok_pct}% · 토큰 가속 {tok_pct}%", f"Time {100 - tok_pct}% · Token Boost {tok_pct}%"))
        l2.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        bot.addWidget(l1)
        bot.addStretch()
        bot.addWidget(l2)
        el.addLayout(bot)

        if self.store.pending_eggs:
            p_row = QHBoxLayout()
            pl = QLabel(L(
                f"✨ 부화 대기 알 {len(self.store.pending_eggs)}개 준비 완료!",
                f"✨ {len(self.store.pending_eggs)} Egg(s) ready to hatch!",
            ))
            pl.setStyleSheet("font-size: 11px; font-weight: bold; color: #F59E0B;")
            p_row.addWidget(pl)
            p_row.addStretch()
            hbtn = QPushButton(L("🥚 부화시키기!", "🥚 Hatch Now!"))
            hbtn.setStyleSheet("background: rgba(245,158,11,0.28); color: #F59E0B; font-weight: bold; font-size: 11px;")
            hbtn.clicked.connect(self.store.hatch_pending_egg)
            p_row.addWidget(hbtn)
            el.addLayout(p_row)

        self._home_layout.addWidget(egg_card)

        # Ready Expedition Banner
        for exp in self.store.expeditions:
            if not exp.is_complete() or exp.destination is None:
                continue
            dest = exp.destination
            bcard = QFrame()
            bcard.setStyleSheet("background: rgba(34,197,94,0.12); border-radius: 10px;")
            bl = QHBoxLayout(bcard)
            bl.setContentsMargins(10, 8, 10, 8)
            bl.addWidget(QLabel(f"{dest.icon} " + L(f"{dest.name_ko} 탐험 완료!", f"{dest.name_en} complete!")))
            bl.addStretch()
            cbtn = QPushButton(L("🎁 보상 받기", "🎁 Claim"))
            cbtn.setStyleSheet("background: rgba(34,197,94,0.28); color: #4ADE80; font-weight: bold; font-size: 11px;")
            def _claim_and_open(_c=False, e_id=exp.id) -> None:
                self.store.claim_expedition_reward(e_id)
                self._tabs.setCurrentIndex(1)
            cbtn.clicked.connect(_claim_and_open)
            bl.addWidget(cbtn)
            self._home_layout.addWidget(bcard)

        # Token Card
        tok_card = QFrame()
        tok_card.setObjectName("card")
        tl = QVBoxLayout(tok_card)
        th = QHBoxLayout()
        th.addWidget(QLabel(L("⚡ 오늘의 토큰 가속", "⚡ Today's Token Boost")))
        th.addStretch()
        tt = QLabel(format_tokens(self.store.today_total_tokens))
        tt.setStyleSheet("font-weight: bold;")
        th.addWidget(tt)
        tl.addLayout(th)

        all_providers = [
            ("Claude Code", self.store.today_claude_tokens, "#F59E0B"),
            ("Antigravity (agy)", self.store.today_antigravity_tokens, "#4C9AFF"),
            ("Codex CLI", self.store.today_codex_tokens, "#22C55E"),
            ("Gemini CLI", self.store.today_gemini_cli_tokens, "#A855F7"),
            ("OpenCode", self.store.today_opencode_tokens, "#14B8A6"),
            ("Cursor", self.store.today_cursor_tokens, "#EC4899"),
        ]
        active_providers = [p for p in all_providers if p[1] > 0]
        shown = active_providers if len(active_providers) >= 2 else all_providers[:2]
        pills = QGridLayout()
        pills.setSpacing(6)
        for idx, (label, val, color) in enumerate(shown):
            pill = QFrame()
            pill.setStyleSheet("background: rgba(255,255,255,0.05); border-radius: 8px; padding: 6px;")
            pl = QVBoxLayout(pill)
            pl.setContentsMargins(6, 4, 6, 4)
            pl.setSpacing(2)
            a = QLabel(label)
            a.setStyleSheet("font-size: 10px; color: #9AA4B2;")
            b = QLabel(format_tokens(val))
            b.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {color};")
            pl.addWidget(a)
            pl.addWidget(b)
            pills.addWidget(pill, idx // 2, idx % 2)
        tl.addLayout(pills)
        self._home_layout.addWidget(tok_card)

        # Roaming Party Card
        party = self.store.roaming_pokemon
        party_card = QFrame()
        party_card.setObjectName("card")
        pl = QVBoxLayout(party_card)
        pl.setSpacing(6)
        pl.addWidget(
            QLabel(L(
                f"🐾 바탕화면 활동 중 ({len(party)}/{self.store.settings.max_roaming_count})  "
                "<span style='color:#9AA4B2;font-size:10px;'>· 도트 클릭 시 대표</span>",
                f"🐾 Roaming ({len(party)}/{self.store.settings.max_roaming_count})  "
                "<span style='color:#9AA4B2;font-size:10px;'>· Click sprite for Lead</span>",
            ))
        )
        if not party:
            empty = QLabel(L(
                "현재 바탕화면에 나와 있는 포켓몬이 없어요. 보유 탭에서 꺼내줄 수 있습니다.",
                "No Pokémon roaming right now. Send them out from the Party tab.",
            ))
            empty.setStyleSheet("font-size: 11px; color: #9AA4B2;")
            empty.setWordWrap(True)
            pl.addWidget(empty)
        else:
            for pet in party:
                sp = PokemonCatalog.shared().species(pet.species_id)
                if sp:
                    pl.addWidget(self._make_pet_row(pet, sp))

        guests = self.store.visiting_guests
        if guests:
            gh = QLabel(L(
                f"🤝 놀러온 친구 포켓몬 ({len(guests)}/{self.store.max_visiting_guests})",
                f"🤝 Visiting Friends ({len(guests)}/{self.store.max_visiting_guests})",
            ))
            gh.setStyleSheet("font-size: 11px; color: #5EEAD4; font-weight: bold; padding-top: 4px;")
            pl.addWidget(gh)
            for guest in guests:
                gsp = PokemonCatalog.shared().species(guest.pet.species_id)
                if gsp:
                    pl.addWidget(self._make_visiting_guest_row(guest, gsp))
        self._home_layout.addWidget(party_card)

        # Adventure Diary (or fallback Recent Events)
        if self.store.diary:
            d_card = QFrame()
            d_card.setObjectName("card")
            dl = QVBoxLayout(d_card)
            dl.setSpacing(4)
            dh = QHBoxLayout()
            dh.addWidget(QLabel(L("📖 모험 일기", "📖 Adventure Diary")))
            dh.addStretch()
            if len(self.store.diary) > 5:
                mbtn = QPushButton(
                    L("접기", "Show Less")
                    if self._show_all_diary
                    else L(f"더 보기 ({len(self.store.diary)})", f"More ({len(self.store.diary)})")
                )
                mbtn.setStyleSheet("font-size: 10px; padding: 2px 6px; background: transparent; color: #4C9AFF;")
                def _toggle_diary() -> None:
                    self._show_all_diary = not self._show_all_diary
                    self.refresh_ui()
                mbtn.clicked.connect(_toggle_diary)
                dh.addWidget(mbtn)
            dl.addLayout(dh)
            limit = 20 if self._show_all_diary else 5
            for entry in self.store.diary[:limit]:
                ts = datetime.datetime.fromtimestamp(entry.timestamp).strftime("%H:%M")
                row = QHBoxLayout()
                ml = QLabel(f"{entry.icon} {entry.display_message}")
                ml.setStyleSheet("font-size: 11px;")
                ml.setWordWrap(True)
                tlbl = QLabel(ts)
                tlbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
                row.addWidget(ml, 1)
                row.addWidget(tlbl)
                dl.addLayout(row)
            self._home_layout.addWidget(d_card)
        elif self.store.recent_events:
            ev_card = QFrame()
            ev_card.setObjectName("card")
            evl = QVBoxLayout(ev_card)
            evl.setSpacing(4)
            evl.addWidget(QLabel(L("📜 최근 소식", "📜 Recent Activity")))
            for ev in self.store.recent_events[:4]:
                ts = datetime.datetime.fromtimestamp(ev.timestamp).strftime("%H:%M")
                row = QHBoxLayout()
                ml = QLabel(ev.message)
                ml.setStyleSheet("font-size: 11px;")
                tlbl = QLabel(ts)
                tlbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
                row.addWidget(ml)
                row.addStretch()
                row.addWidget(tlbl)
                evl.addLayout(row)
            self._home_layout.addWidget(ev_card)

        self._home_layout.addStretch()

    def _render_box(self) -> None:
        from .owned_view import owned_grid, sort_row
        self._clear_layout(self._box_layout)
        self._box_layout.addWidget(self._make_expedition_card())

        hdr = QLabel(L(
            f"보유 포켓몬 {len(self.store.owned)}마리 · 활동 중 {len(self.store.roaming_pokemon)}/{self.store.settings.max_roaming_count}",
            f"Owned: {len(self.store.owned)} · Roaming {len(self.store.roaming_pokemon)}/{self.store.settings.max_roaming_count}",
        ))
        hdr.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        self._box_layout.addWidget(hdr)

        self._box_layout.addWidget(sort_row(self.store))
        self._box_layout.addWidget(owned_grid(self.store, self.sprites, self._detail.open))
        self._box_layout.addStretch()

    def _make_expedition_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(5)
        hdr.addWidget(EvoItemIconLabel("town-map", self.sprites, size=18))
        hdr.addWidget(QLabel(L("<b>보유함 탐험</b>", "<b>Box Expedition</b>")))
        hdr.addStretch()
        running, slots = self.store.expeditions, self.store.expedition_slots
        if not running or slots > 1:
            sub = QLabel(L(f"{len(running)}/{slots}팀 탐험 중", f"{len(running)}/{slots} teams out") if running
                         else L("쉬는 포켓몬 최대 3마리", "Up to 3 rested Pokémon"))
            sub.setStyleSheet("font-size: 10px; color: #9AA4B2;")
            hdr.addWidget(sub)
        lay.addLayout(hdr)

        rew = self.store.last_expedition_reward
        if rew is not None:
            rf = QFrame()
            rf.setStyleSheet("background: rgba(34,197,94,0.12); border-radius: 8px;")
            rl = QHBoxLayout(rf)
            rl.setContentsMargins(8, 5, 8, 5)
            parts = [f"🪙+{rew.coins_earned}"]
            if rew.type_matches:
                parts.append(L(f"타입 보너스 코인 +{rew.type_matches * 10}%", f"Type bonus +{rew.type_matches * 10}% coins"))
            if rew.egg_ep_bonus > 0:
                parts.append(L(f"알 +{int(rew.egg_ep_bonus)}EP", f"Egg +{int(rew.egg_ep_bonus)}EP"))
            if rew.evo_item_id_earned and rew.evo_item_id_earned in EVO_ITEM_BY_ID:
                parts.append(EVO_ITEM_BY_ID[rew.evo_item_id_earned].display_name)
            if rew.rare_candy_earned:
                parts.append(L("이상한사탕 x1", "Rare Candy x1"))
            rlbl = QLabel(f"{rew.destination.icon} <b>" + L(f"{rew.destination.name_ko} 보상!", f"{rew.destination.name_en} Rewards!") + "</b> " + " · ".join(parts))
            rlbl.setStyleSheet("font-size: 11px; color: #4ADE80;")
            rlbl.setWordWrap(True)
            rl.addWidget(rlbl, 1)
            xbtn = QPushButton("✕")
            xbtn.setFixedWidth(24)
            def _clear_rew() -> None:
                self.store.last_expedition_reward = None
                self.refresh_ui()
            xbtn.clicked.connect(_clear_rew)
            rl.addWidget(xbtn)
            lay.addWidget(rf)

        for exp in running:
            if exp.destination is None:
                continue
            dest = exp.destination
            done = exp.is_complete()
            rem = int(exp.remaining_seconds())
            rem_txt = f"{rem // 3600:02d}:{(rem % 3600) // 60:02d}:{rem % 60:02d}"
            top = QHBoxLayout()
            top.addWidget(QLabel(f"{dest.icon} {dest.display_name}"))
            top.addStretch()
            t_lbl = QLabel(L("완료!", "Ready!") if done else rem_txt)
            t_lbl.setStyleSheet(f"font-size: 11px; font-weight: bold; color: {'#4ADE80' if done else '#4C9AFF'};")
            top.addWidget(t_lbl)
            lay.addLayout(top)

            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setValue(int(exp.progress() * 1000))
            bar.setTextVisible(False)
            lay.addWidget(bar)

            act = QHBoxLayout()
            names = [p.display_name for p in self.store.owned if p.id in exp.pokemon_ids]
            plbl = QLabel(", ".join(names))
            plbl.setStyleSheet("font-size: 11px; color: #9AA4B2;")
            act.addWidget(plbl, 1)
            if done:
                cbtn = QPushButton(L("🎁 보상 받기", "🎁 Claim"))
                cbtn.setStyleSheet("background: rgba(34,197,94,0.28); color: #4ADE80; font-weight: bold; font-size: 11px;")
                cbtn.clicked.connect(lambda _c=False, e_id=exp.id: self.store.claim_expedition_reward(e_id))
                act.addWidget(cbtn)
            else:
                xbtn = QPushButton(L("취소", "Cancel"))
                xbtn.setStyleSheet("font-size: 10px;")
                xbtn.clicked.connect(lambda _c=False, e_id=exp.id: self.store.cancel_expedition(e_id))
                act.addWidget(xbtn)
            lay.addLayout(act)

        if len(running) >= slots:
            return card
        if running and not self._exp_picker_open:
            more = QPushButton(L("한 팀 더 보내기", "Send another team"))
            more.setStyleSheet("background: rgba(20,184,166,0.22); color: #5EEAD4; font-weight: bold; font-size: 11px;")
            def _open_picker(_c=False) -> None:
                self._exp_picker_open = True
                self.refresh_ui()
            more.clicked.connect(_open_picker)
            lay.addWidget(more)
            return card

        # The picked destination, or the first one no team is at
        free = [d for d in EXPEDITION_DESTINATIONS if not self.store.has_expedition(d.id)]
        cur_dest = next((d for d in free if d.id == self._selected_exp_dest), free[0])

        # Destination selector buttons with pixel item icons
        drow = QGridLayout()
        drow.setSpacing(4)
        for n, dest in enumerate(EXPEDITION_DESTINATIONS):
            sel, taken = cur_dest.id == dest.id, self.store.has_expedition(dest.id)
            dbtn = QPushButton(f"{dest.display_name}\n{L('탐험 중', 'Team out') if taken else dest.duration_label}\n{dest.types_label}")
            dbtn.setEnabled(not taken)
            dbtn.setStyleSheet(
                "font-size: 10px; padding: 4px 1px; background: rgba(76,154,255,0.28); color: #FFFFFF; font-weight: bold;"
                if sel
                else "font-size: 10px; padding: 4px 1px;" + (" color: #5B6472;" if taken else "")
            )
            # Four equal columns that never push the card wider than the window
            dbtn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            drow.setColumnStretch(n % 4, 1)
            did = dest.id
            def _pick_dest(_c=False, d_id=did) -> None:
                self._selected_exp_dest = d_id
                self.refresh_ui()
            dbtn.clicked.connect(_pick_dest)
            drow.addWidget(dbtn, n // 4, n % 4)
        lay.addLayout(drow)

        dlbl = QLabel(cur_dest.display_desc + "\n" + L(
            "타입이 맞으면 1마리당 코인 +10%, 진화 도구 확률 +5%p",
            "Each type match: +10% coins, +5%p Evo Item chance",
        ))
        dlbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        dlbl.setWordWrap(True)
        lay.addWidget(dlbl)

        eligible = self.store.expedition_eligible_pokemon
        if not eligible:
            elbl = QLabel(L(
                "탐험 보낼 쉬는 포켓몬이 없어요. 아래에서 포켓몬을 [쉬기]로 전환하면 탐험을 보낼 수 있어요.",
                "No rested Pokémon available. Rest a Pokémon below to send it on an expedition.",
            ))
            elbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
            elbl.setWordWrap(True)
            lay.addWidget(elbl)
            return card

        prow = QGridLayout()
        prow.setSpacing(4)
        # Pokémon that suit the destination come first; picked ones always stay visible
        catalog = PokemonCatalog.shared()
        suits = {p.id for p in eligible if cur_dest.matches(catalog.species(p.species_id))}
        ordered = sorted(eligible, key=lambda p: p.id not in suits)
        shown = ordered[:6] + [p for p in ordered[6:] if p.id in self._selected_exp_pets]
        for n, pet in enumerate(shown):
            picked = pet.id in self._selected_exp_pets
            tag = L(" (타입 +10%)", " (Type +10%)") if pet.id in suits else ""
            rest = f" Lv.{pet.level}{tag}"
            pbtn = QPushButton()
            pbtn.setStyleSheet(
                "font-size: 10px; padding: 3px 6px; background: rgba(20,184,166,0.28); color: #5EEAD4; font-weight: bold;"
                if picked
                else "font-size: 10px; padding: 3px 6px;"
            )
            # Two equal columns that never push the card wider than the window. A long name is cut, not the level.
            pbtn.ensurePolished()
            font = pbtn.fontMetrics()
            room = max(30, 146 - font.horizontalAdvance(rest))
            pbtn.setText(font.elidedText(pet.display_name, Qt.TextElideMode.ElideRight, room) + rest)
            pbtn.setToolTip(pet.display_name)
            pbtn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            prow.setColumnStretch(n % 2, 1)
            pid = pet.id
            def _toggle_pick(_c=False, p_id=pid) -> None:
                if p_id in self._selected_exp_pets:
                    self._selected_exp_pets.remove(p_id)
                elif len(self._selected_exp_pets) < 3:
                    self._selected_exp_pets.append(p_id)
                self.refresh_ui()
            pbtn.clicked.connect(_toggle_pick)
            prow.addWidget(pbtn, n // 2, n % 2)
        lay.addLayout(prow)

        elig_ids = {p.id for p in eligible}
        valid_sel = [pid for pid in self._selected_exp_pets if pid in elig_ids]
        foot = QHBoxLayout()
        hits = sum(1 for pid in valid_sel if pid in suits)
        bonus = L(f", 타입 보너스 코인 +{hits * 10}%", f", type bonus +{hits * 10}% coins") if hits else ""
        flbl = QLabel(L(f"선택됨 {len(valid_sel)}/3 (인원↑ 보상 보너스)", f"Selected {len(valid_sel)}/3 (more = bigger bonus)") + bonus)
        flbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        flbl.setWordWrap(True)
        foot.addWidget(flbl, 1)
        go_btn = QPushButton(L("탐험 출발", "Depart"))
        go_btn.setEnabled(bool(valid_sel))
        go_btn.setStyleSheet("background: rgba(20,184,166,0.28); color: #5EEAD4; font-weight: bold; font-size: 11px;")
        def _depart() -> None:
            if self.store.start_expedition(cur_dest.id, valid_sel):
                self._selected_exp_pets, self._exp_picker_open = [], False
                self.refresh_ui()
        go_btn.clicked.connect(_depart)
        foot.addWidget(go_btn)
        lay.addLayout(foot)
        return card

    def _make_pet_row(self, pet: OwnedPokemon, sp: PokemonSpecies) -> QFrame:
        from .detail_view import on_click
        from .owned_view import action_buttons, button_lines, roam_widget, trade_note
        active_form = pet.active_special_form
        row = QFrame()
        row.setObjectName("petRow")
        outer = QVBoxLayout(row)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(5)

        roaming_list = self.store.roaming_pokemon
        is_lead = bool(roaming_list and roaming_list[0].id == pet.id)
        pid_lead = pet.id

        hl = QHBoxLayout()
        hl.setSpacing(6)
        thumb = PokemonThumbLabel(
            sp, pet.is_shiny, self.sprites, size=44, special_form=active_form, animated=True
        )
        thumb.setToolTip(
            L("현재 대표 포켓몬 (파티 최상단 · 친구 방문 대표)", "Current Lead Pokémon (top of party & friend visits)")
            if is_lead
            else L("클릭해서 대표 포켓몬으로 지정", "Click to set as Lead Pokémon")
        )
        if not is_lead:
            thumb.setCursor(Qt.CursorShape.PointingHandCursor)
            thumb.mousePressEvent = lambda _e, p=pid_lead: self.store.set_lead_pokemon(p)
        hl.addWidget(thumb)

        mid = QVBoxLayout()
        mid.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(2)
        shiny = " ✨" if pet.is_shiny else ""
        f_icon = active_form.icon + " " if active_form else ""
        lead_txt = L("👑 대표", "👑 Lead")
        lead_html = (
            f" <span style='background:rgba(245,158,11,0.22);color:#F59E0B;font-size:9px;font-weight:bold;padding:1px 4px;border-radius:4px;'>{lead_txt}</span>"
            if is_lead
            else ""
        )
        g_html = ""
        if pet.gender == "male":
            g_html = " <span style='color:#60A5FA;font-weight:bold;'>♂</span>"
        elif pet.gender == "female":
            g_html = " <span style='color:#F472B6;font-weight:bold;'>♀</span>"
        def headline(name: str) -> str:
            return (
                f"<b>{f_icon}{name}</b> <span style='color:#7C8596;'>›</span>{lead_html}{g_html}{shiny}  "
                f"<span style='color:#9AA4B2;'>Lv.{pet.level}</span> "
                f"<span style='background:rgba(255,255,255,0.08);color:#9AA4B2;font-size:9px;padding:1px 4px;border-radius:4px;'>{pet.nature_display}</span>"
            )

        name_lbl = QLabel(headline(pet.display_name))
        name_lbl.setStyleSheet("font-size: 12px;")
        name_lbl.setToolTip(L("클릭해서 상세페이지 보기", "Click to open its page"))
        on_click(name_lbl, lambda p=pet: self._detail.open(p.species_id, p.id))
        rarity_lbl = QLabel(sp.rarity_label)
        rarity_lbl.setStyleSheet(
            f"font-size: 10px; padding: 1px 6px; border-radius: 6px; background: rgba(255,255,255,0.08); color: {sp.rarity_color_hex};"
        )
        # A long name is cut, so that the row never gets wider than the window
        over = name_lbl.sizeHint().width() + rarity_lbl.sizeHint().width() - ROW_TEXT_WIDTH
        if over > 0:
            bold = QFont(name_lbl.font())
            bold.setBold(True)
            metrics = QFontMetrics(bold)
            room = max(30, metrics.horizontalAdvance(pet.display_name) - over)
            name_lbl.setText(headline(metrics.elidedText(pet.display_name, Qt.TextElideMode.ElideRight, room)))
        top.addWidget(name_lbl)
        top.addStretch()
        top.addWidget(rarity_lbl)
        mid.addLayout(top)

        prog_row = QHBoxLayout()
        bar = QProgressBar()
        bar.setRange(0, 1000)
        bar.setTextVisible(False)
        auto_evo = pet.auto_evolution_display
        if auto_evo is not None:
            prog, label, kind = auto_evo
            bar.setValue(int(prog * 1000))
            if pet.is_holding_everstone:
                chunk_color = "#6B7280"
            elif kind == "friendship":
                chunk_color = "#F472B6"
            elif kind == "walk":
                chunk_color = "#14B8A6"
            else:
                chunk_color = "#4C9AFF"
            bar.setStyleSheet(
                "QProgressBar { background-color: #1A1D24; border-radius: 4px; height: 8px; }"
                f"QProgressBar::chunk {{ background-color: {chunk_color}; border-radius: 4px; }}"
            )
            txt = L("진화 잠금", "Evo Locked") if pet.is_holding_everstone else label
        else:
            lvl_prog = pet.level_progress
            bar.setValue(int(lvl_prog * 1000))
            bar.setStyleSheet(
                "QProgressBar { background-color: #1A1D24; border-radius: 4px; height: 8px; }"
                "QProgressBar::chunk { background-color: #22C55E; border-radius: 4px; }"
            )
            txt = "MAX ★" if pet.level >= 100 else ""
        prog_row.addWidget(bar)
        if txt:
            pl = QLabel(txt)
            pl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
            pl.setMinimumWidth(52)
            pl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            prog_row.addWidget(pl)
        mid.addLayout(prog_row)
        hl.addLayout(mid, 1)

        hl.addWidget(roam_widget(self.store, pet))
        outer.addLayout(hl)
        note = trade_note(self.store, pet)
        if note:
            outer.addWidget(note)
        else:
            for act_row in button_lines(action_buttons(self.store, pet, sp), width=310):
                outer.addLayout(act_row)
        return row

    def _make_visiting_guest_row(self, guest, sp: PokemonSpecies) -> QFrame:
        sform = sp.special_form(guest.pet.active_form_id) if guest.pet.active_form_id else None
        row = QFrame()
        row.setStyleSheet("background: rgba(20,184,166,0.12); border-radius: 8px;")
        hl = QHBoxLayout(row)
        hl.setContentsMargins(8, 6, 8, 6)
        hl.setSpacing(8)
        hl.addWidget(
            PokemonThumbLabel(sp, guest.pet.is_shiny, self.sprites, size=40, special_form=sform, animated=True)
        )
        mid = QVBoxLayout()
        mid.setSpacing(2)
        g_html = ""
        if guest.pet.gender == "male":
            g_html = " <span style='color:#60A5FA;font-weight:bold;'>♂</span>"
        elif guest.pet.gender == "female":
            g_html = " <span style='color:#F472B6;font-weight:bold;'>♀</span>"
        shiny = " ✨" if guest.pet.is_shiny else ""
        dname = sform.display_name(sp) if sform else sp.display_name
        nl = QLabel(
            f"<span style='color:#5EEAD4;font-size:10px;'>[{guest.friend_nickname}]</span> "
            f"<b>{dname}</b>{g_html}{shiny}"
        )
        nl.setStyleSheet("font-size: 12px; background: transparent;")
        mid.addWidget(nl)
        sl = QLabel(f"Lv.{guest.pet.level} · <span style='color:{sp.rarity_color_hex};'>{sp.rarity_label}</span>")
        sl.setStyleSheet("font-size: 10px; color: #9AA4B2; background: transparent;")
        mid.addWidget(sl)
        hl.addLayout(mid, 1)

        fid = guest.friend_id
        btn = QPushButton(L("돌려보내기", "Send Home"))
        btn.setStyleSheet("font-size: 10px; padding: 3px 8px; background: rgba(245,158,11,0.24); color: #F59E0B;")
        btn.clicked.connect(lambda _c=False, k=fid: self.store.toggle_friend_visiting(k))
        hl.addWidget(btn)
        return row

    def _render_shop(self) -> None:
        self._clear_layout(self._shop_layout)

        bal = QFrame()
        bal.setObjectName("card")
        bl = QVBoxLayout(bal)
        bl.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(ItemIconLabel("gimmighoul-coin", self.sprites, size=18))
        top.addWidget(QLabel(L("<b>모으령의 코인</b>", "<b>Gimmighoul Coins</b>")))
        top.addStretch()
        clbl = QLabel(L(f"{self.store.coins} 코인", f"{self.store.coins} Coins"))
        clbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #F59E0B;")
        top.addWidget(clbl)
        bl.addLayout(top)

        sub = QLabel(L(
            f"토큰 1M당 +0.35 · 시간당 +0.5 · 부화 +15(이로치 +60) · 진화 +25 · 누적 {self.store.total_coins_earned}코인",
            f"+0.35 / 1M tokens · +0.5/hr · Hatch +15 (Shiny +60) · Evo +25 · Total {self.store.total_coins_earned}",
        ))
        sub.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        sub.setWordWrap(True)
        bl.addWidget(sub)

        inv_row = QHBoxLayout()
        inv_row.setSpacing(8)
        for key, label, cnt in [
            ("mega-stone", L("메가스톤", "Mega"), self.store.inventory.mega_stones),
            ("max-soup", L("다이수프", "Soup"), self.store.inventory.max_soups),
            ("rare-candy", L("사탕", "Candy"), self.store.inventory.rare_candies),
            ("everstone", L("변함없는돌", "Everstone"), self.store.inventory.everstones),
        ]:
            pill = QFrame()
            pill.setStyleSheet("background: rgba(255,255,255,0.06); border-radius: 8px;")
            pl = QHBoxLayout(pill)
            pl.setContentsMargins(6, 3, 7, 3)
            pl.setSpacing(4)
            pl.addWidget(ItemIconLabel(key, self.sprites, size=13))
            lbl = QLabel(f"{label} x{cnt}")
            lbl.setStyleSheet("font-size: 10px; background: transparent;")
            pl.addWidget(lbl)
            inv_row.addWidget(pill)
        inv_row.addStretch()
        bl.addLayout(inv_row)

        if self.store.inventory.shiny_charms > 0 or self.store.next_egg_rare_boost:
            boosts = []
            if self.store.inventory.shiny_charms > 0:
                boosts.append(L(
                    f"빛나는 부적 {self.store.inventory.shiny_charms}/4 (영구 1/{self.store.current_shiny_odds_denominator})",
                    f"Shiny Charm {self.store.inventory.shiny_charms}/4 (Perm 1/{self.store.current_shiny_odds_denominator})",
                ))
            if self.store.next_egg_rare_boost:
                boosts.append(L("다음 알 레어+ 부스터 활성", "Next Egg: Rare+ Active"))
            b_lbl = QLabel("  ·  ".join(boosts))
            b_lbl.setStyleSheet("font-size: 10px; color: #F59E0B; font-weight: bold;")
            bl.addWidget(b_lbl)

        self._shop_layout.addWidget(bal)

        # Sub-tab switcher: 일반 상점, 진화 상점, 기타 상점
        sub_row = QHBoxLayout()
        sub_row.setSpacing(6)
        for sub_key, sub_label in [("general", L("일반 상점", "General")), ("evolution", L("진화 상점", "Evolution")),
                                   ("other", L("기타 상점", "Other"))]:
            sbtn = QPushButton(sub_label)
            active = self._shop_sub_tab == sub_key
            sbtn.setStyleSheet(
                "background-color: #4C9AFF; color: white; font-weight: bold; padding: 5px;"
                if active
                else "background-color: #252932; color: #A0A8B8; padding: 5px;"
            )
            sbtn.clicked.connect(lambda _c=False, k=sub_key: self._set_shop_sub_tab(k))
            sub_row.addWidget(sbtn, 1)
        sub_wrap = QWidget()
        sub_wrap.setLayout(sub_row)
        sub_row.setContentsMargins(0, 0, 0, 0)
        self._shop_layout.addWidget(sub_wrap)

        if self._shop_sub_tab == "general":
            for item in SHOP_ITEMS:
                if item.item_id in ("megaStone", "maxSoup"):
                    continue
                percent = int(self.store.egg.progress * 100)
                self._shop_layout.addWidget(self._make_general_shop_row(
                    item, item.display_desc + L(f" (지금 알 {percent}%)", f" (Egg at {percent}%)") if item.item_id == "rotoHatch" else None))

            tip = QLabel(L(
                "구매한 이상한사탕과 변함없는돌은 [홈]의 포켓몬 아래 버튼이나, [보유]에서 포켓몬을 누르면 나오는 화면에서 써요.",
                "Use Rare Candies & Everstones under each Pokémon on the Home tab, or click a Pokémon on the Party tab.",
            ))
            tip.setStyleSheet("font-size: 10px; color: #9AA4B2; padding: 2px;")
            tip.setWordWrap(True)
            self._shop_layout.addWidget(tip)
        elif self._shop_sub_tab == "evolution":
            self._render_evolution_shop()
        else:
            self._render_other_shop()

        self._shop_layout.addStretch()

    def _make_general_shop_row(
        self, item, subtitle: Optional[str] = None, highlight: bool = False
    ) -> QFrame:
        price = self.store.price_of(item)
        maxed = (
            (item.item_id == "shinyCharm" and self.store.inventory.shiny_charms >= 4)
            or (item.item_id == "explorerKit" and self.store.expedition_slots > len(ProgressionConfig.EXPLORER_KIT_PRICES))
        )
        used_up = item.item_id == "rotoHatch" and self.store.roto_hatches_left == 0
        already = (
            maxed
            or used_up
            or (item.item_id == "rareEggCharm" and self.store.next_egg_rare_boost)
        )
        can_buy = self.store.coins >= price and not already
        owned_cnt = 0
        if item.item_id == "megaStone":
            owned_cnt = self.store.inventory.mega_stones
        elif item.item_id == "maxSoup":
            owned_cnt = self.store.inventory.max_soups
        elif item.item_id == "rareCandy":
            owned_cnt = self.store.inventory.rare_candies
        elif item.item_id == "everstone":
            owned_cnt = self.store.inventory.everstones
        elif item.item_id == "shinyCharm":
            owned_cnt = self.store.inventory.shiny_charms
        can_sell = item.item_id in ("megaStone", "maxSoup", "rareCandy", "everstone") and owned_cnt > 0

        card = QFrame()
        card.setObjectName("petRow" if highlight else "card")
        hl = QHBoxLayout(card)
        hl.setContentsMargins(10, 8, 10, 8)
        hl.setSpacing(10)

        icon_box = QFrame()
        icon_box.setStyleSheet("background: rgba(255,255,255,0.06); border-radius: 8px;")
        icon_box.setFixedSize(36, 36)
        il = QVBoxLayout(icon_box)
        il.setContentsMargins(3, 3, 3, 3)
        il.addWidget(
            ItemIconLabel(SHOP_ITEM_SPRITE_KEY[item.item_id], self.sprites, size=24),
            alignment=Qt.AlignmentFlag.AlignCenter,
        )
        hl.addWidget(icon_box)

        info = QVBoxLayout()
        info.setSpacing(2)
        if item.item_id == "shinyCharm" and owned_cnt > 0:
            qty_html = f"  <span style='color:#F59E0B;font-size:10px;'>{owned_cnt}/4 (1/{self.store.current_shiny_odds_denominator})</span>"
        elif item.item_id == "rotoHatch" and self.store.roto_hatches_left < ProgressionConfig.ROTO_HATCHES_PER_DAY:
            used = f"{ProgressionConfig.ROTO_HATCHES_PER_DAY - self.store.roto_hatches_left}/{ProgressionConfig.ROTO_HATCHES_PER_DAY}"
            qty_html = f"  <span style='color:#5EEAD4;font-size:10px;'>{L(f'오늘 {used}', f'Today {used}')}</span>"
        elif item.item_id == "explorerKit" and self.store.expedition_slots > 1:
            teams = L(f"탐험 {self.store.expedition_slots}팀", f"{self.store.expedition_slots} teams")
            qty_html = f"  <span style='color:#5EEAD4;font-size:10px;'>{teams}</span>"
        elif owned_cnt > 0:
            qty_txt = L(f"보유 x{owned_cnt}", f"Owned x{owned_cnt}")
            qty_html = f"  <span style='color:#5EEAD4;font-size:10px;'>{qty_txt}</span>"
        else:
            qty_html = ""
        nl = QLabel(f"<b>{item.display_name}</b>{qty_html}")
        nl.setStyleSheet("font-size: 12px;")
        dl = QLabel(subtitle or item.display_desc)
        dl.setStyleSheet(f"font-size: 10px; color: {'#5EEAD4' if highlight else '#9AA4B2'};")
        dl.setWordWrap(True)
        info.addWidget(nl)
        info.addWidget(dl)
        hl.addLayout(info, 1)

        btn_col = QVBoxLayout()
        btn_col.setSpacing(4)
        bbtn = QPushButton("MAX ★" if maxed else L("내일 또", "Tomorrow") if used_up else (L("적용중", "Active") if already else L(f"{price} 코인", f"{price}")))
        bbtn.setEnabled(can_buy)
        bbtn.setFixedWidth(74)
        if can_buy:
            bbtn.setStyleSheet("background-color: rgba(245,158,11,0.25); color: #F59E0B; font-weight: bold;")
        iid = item.item_id
        bbtn.clicked.connect(lambda _c=False, k=iid: self.store.buy_item(k))
        btn_col.addWidget(bbtn)
        if can_sell:
            refund = max(1, item.price // 2)
            sbtn = QPushButton(L(f"판매 +{refund}", f"Sell +{refund}"))
            sbtn.setFixedWidth(74)
            sbtn.setStyleSheet("font-size: 9px; padding: 2px 4px; color: #9AA4B2;")
            sbtn.clicked.connect(lambda _c=False, k=iid: self.store.sell_shop_item(k))
            btn_col.addWidget(sbtn)
        hl.addLayout(btn_col)
        return card

    def _set_shop_sub_tab(self, sub_key: str) -> None:
        if self._shop_sub_tab != sub_key:
            self._shop_sub_tab = sub_key
            self._render_shop()

    def _owned_names_needing_special_form(self, kind: str) -> List[str]:
        cat = PokemonCatalog.shared()
        names: List[str] = []
        for pet in self.store.owned:
            sp = cat.species(pet.species_id)
            if sp is None:
                continue
            has_locked = any(
                f.kind == kind and f.form_id not in pet.unlocked_form_ids for f in sp.special_forms
            )
            if has_locked and sp.display_name not in names:
                names.append(sp.display_name)
        return names

    def _owned_names_using_evo_item(self, item_id: str) -> List[str]:
        cat = PokemonCatalog.shared()
        names: List[str] = []
        for pet in self.store.owned:
            sp = cat.species(pet.species_id)
            if sp is None:
                continue
            if any(e.item_id == item_id for e in sp.eligible_item_evolutions(pet.gender or "genderless")):
                if sp.display_name not in names:
                    names.append(sp.display_name)
        return names

    def _make_evo_shop_row(
        self, item: EvoShopItemDef, subtitle: Optional[str] = None, highlight: bool = False
    ) -> QFrame:
        can_buy = self.store.coins >= item.price
        owned_cnt = self.store.inventory.count(item.item_id)
        is_key_item = item.category in OTHER_CATEGORIES

        card = QFrame()
        card.setObjectName("petRow" if highlight else "card")
        hl = QHBoxLayout(card)
        hl.setContentsMargins(10, 7, 10, 7)
        hl.setSpacing(10)

        icon_box = QFrame()
        icon_box.setStyleSheet("background: rgba(255,255,255,0.06); border-radius: 8px;")
        icon_box.setFixedSize(36, 36)
        il = QVBoxLayout(icon_box)
        il.setContentsMargins(3, 3, 3, 3)
        il.addWidget(
            EvoItemIconLabel(item.item_id, self.sprites, size=24),
            alignment=Qt.AlignmentFlag.AlignCenter,
        )
        hl.addWidget(icon_box)

        info = QVBoxLayout()
        info.setSpacing(2)
        if item.item_id == "shinyCharm" and owned_cnt > 0:
            qty_html = f"  <span style='color:#F59E0B;font-size:10px;'>{owned_cnt}/4 (1/{self.store.current_shiny_odds_denominator})</span>"
        elif owned_cnt > 0:
            qty_txt = L("보유 중", "Owned") if is_key_item else L(f"보유 x{owned_cnt}", f"Owned x{owned_cnt}")
            qty_html = f"  <span style='color:#5EEAD4;font-size:10px;'>{qty_txt}</span>"
        else:
            qty_html = ""
        nl = QLabel(f"<b>{item.display_name}</b>{qty_html}")
        nl.setStyleSheet("font-size: 12px;")
        dl = QLabel(subtitle or item.display_desc)
        dl.setStyleSheet(f"font-size: 10px; color: {'#5EEAD4' if highlight else '#9AA4B2'};")
        dl.setWordWrap(True)
        info.addWidget(nl)
        info.addWidget(dl)
        if item.category == "fusion" and not highlight:
            recipes = QLabel("\n".join(fusion_recipes(item.item_id)))
            recipes.setStyleSheet("font-size: 10px; color: #5EEAD4;")
            recipes.setWordWrap(True)
            info.addWidget(recipes)
        hl.addLayout(info, 1)

        btn_col = QVBoxLayout()
        btn_col.setSpacing(4)
        bbtn = QPushButton(L(f"{item.price} 코인", f"{item.price}"))
        bbtn.setEnabled(can_buy)
        bbtn.setFixedWidth(74)
        if can_buy:
            bbtn.setStyleSheet("background-color: rgba(245,158,11,0.25); color: #F59E0B; font-weight: bold;")
        iid = item.item_id
        bbtn.clicked.connect(lambda _c=False, k=iid: self.store.buy_evo_item(k))
        if not is_key_item or owned_cnt == 0:
            btn_col.addWidget(bbtn)
        if owned_cnt > 0 and not is_key_item:
            refund = max(1, item.price // 2)
            sbtn = QPushButton(L(f"판매 +{refund}", f"Sell +{refund}"))
            sbtn.setFixedWidth(74)
            sbtn.setStyleSheet("font-size: 9px; padding: 2px 4px; color: #9AA4B2;")
            sbtn.clicked.connect(lambda _c=False, k=iid: self.store.sell_evo_item(k))
            btn_col.addWidget(sbtn)
        hl.addLayout(btn_col)
        return card

    def _render_evolution_shop(self) -> None:
        recommended = self.store.recommended_evo_items_for_owned()
        mega_targets = self._owned_names_needing_special_form("mega")
        gmax_targets = self._owned_names_needing_special_form("gmax")
        mega_item = next(x for x in SHOP_ITEMS if x.item_id == "megaStone")
        gmax_item = next(x for x in SHOP_ITEMS if x.item_id == "maxSoup")
        total_rec = len(recommended) + (1 if mega_targets else 0) + (1 if gmax_targets else 0)

        rl = self._add_recommended_box(total_rec)
        if total_rec == 0:
            empty = QLabel(L(
                "현재 보유한 포켓몬 중 진화·특수폼 도구가 필요한 포켓몬이 없어요. 아래에서 미리 구매해 둘 수 있습니다.",
                "None of your Pokémon need an evolution or special form item right now. You can stock up below.",
            ))
            empty.setStyleSheet("font-size: 10px; color: #9AA4B2; background: transparent;")
            empty.setWordWrap(True)
            rl.addWidget(empty)
        else:
            if mega_targets:
                rl.addWidget(
                    self._make_general_shop_row(
                        mega_item,
                        subtitle=L(f"사용 가능: {', '.join(mega_targets)}", f"Usable on: {', '.join(mega_targets)}"),
                        highlight=True,
                    )
                )
            if gmax_targets:
                rl.addWidget(
                    self._make_general_shop_row(
                        gmax_item,
                        subtitle=L(f"사용 가능: {', '.join(gmax_targets)}", f"Usable on: {', '.join(gmax_targets)}"),
                        highlight=True,
                    )
                )
            for item in recommended:
                targets = ", ".join(self._owned_names_using_evo_item(item.item_id))
                rl.addWidget(self._make_evo_shop_row(item, subtitle=L(f"사용 가능: {targets}", f"Usable on: {targets}"), highlight=True))

        shdr = QLabel(L("<b>특수 진화 (메가진화 · 거다이맥스)</b>", "<b>Special Forms (Mega · Gigantamax)</b>"))
        shdr.setStyleSheet("font-size: 11px; color: #9AA4B2; padding: 4px 2px 0px 2px;")
        self._shop_layout.addWidget(shdr)
        self._shop_layout.addWidget(self._make_general_shop_row(mega_item))
        self._shop_layout.addWidget(self._make_general_shop_row(gmax_item))

        self._add_shop_sections(EVOLUTION_CATEGORIES, ALL_EVO_ITEMS)

    def _render_other_shop(self) -> None:
        """What is not for evolving: key items that change the look."""
        recommended = self.store.recommended_key_items()
        if recommended:
            box = self._add_recommended_box(len(recommended))
            for item, use in recommended:
                box.addWidget(self._make_evo_shop_row(item, subtitle=L(f"사용 가능: {use}", f"Usable on: {use}"), highlight=True))
        self._add_shop_sections(OTHER_CATEGORIES, KEY_ITEMS)

    def _add_recommended_box(self, count: int) -> QVBoxLayout:
        box = QFrame()
        box.setStyleSheet("background: rgba(20,184,166,0.10); border-radius: 10px;")
        rows = QVBoxLayout(box)
        rows.setContentsMargins(10, 8, 10, 8)
        rows.setSpacing(6)
        title = QLabel(L(
            f"<b>⭐ 지금 내 포켓몬에게 쓸 수 있는 아이템</b> ({count}종)",
            f"<b>⭐ Usable on Your Pokémon Now</b> ({count})",
        ))
        title.setStyleSheet("font-size: 11px; color: #5EEAD4; background: transparent;")
        rows.addWidget(title)
        self._shop_layout.addWidget(box)
        return rows

    def _add_shop_sections(self, categories: Tuple[str, ...], items: Tuple[EvoShopItemDef, ...]) -> None:
        for cat_key in categories:
            hdr = QLabel(f"<b>{evo_category_title(cat_key)}</b>")
            hdr.setStyleSheet("font-size: 11px; color: #9AA4B2; padding: 4px 2px 0px 2px;")
            self._shop_layout.addWidget(hdr)
            for item in items:
                if item.category == cat_key:
                    self._shop_layout.addWidget(self._make_evo_shop_row(item))

    def _toggle_token_visibility(self) -> None:
        if self._friend_token_edit.echoMode() == QLineEdit.EchoMode.Password:
            self._friend_token_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self._tok_eye_btn.setText("🙈")
        else:
            self._friend_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self._tok_eye_btn.setText("👁")

    def _paste_token_from_clipboard(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            txt = cb.text().strip()
            if txt:
                self._friend_token_edit.setText(txt)

    def _save_share_fields(self) -> None:
        self.store.update_friend_share_config(
            nickname=self._friend_nick_edit.text(),
            share_tokens=self._chk_share_tokens.isChecked(),
            token=self._friend_token_edit.text(),
        )

    def _on_save_share_settings(self) -> None:
        """The fields only go to the server while sharing is on."""
        self._save_share_fields()
        if self.store.friend_share.sharing_enabled:
            self.store.publish_my_profile()
        else:
            self.store.friend_status_message = L("이 컴퓨터에 저장했어요.", "Saved on this computer.")
            self._render_friends()

    def _on_share_box(self, on: bool) -> None:
        self.store.update_friend_share_config(self._friend_nick_edit.text(), share_box=on)
        if self.store.friend_share.sharing_enabled:
            self.store.publish_my_profile()
        self._render_friends()

    def _on_start_sharing(self) -> None:
        self._save_share_fields()
        self.store.start_sharing()

    def _on_copy_share_url(self) -> None:
        code = self.store.friend_share.friend_code
        if not code:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(code)
        self.store.friend_status_message = L(f"친구 코드({code})를 복사했어요!", f"Copied Friend Code ({code})!")
        self._render_friends()

    def _on_add_friend(self) -> None:
        raw = self._friend_src_edit.text().strip()
        if not raw:
            return
        self._friend_src_edit.clear()
        self.store.add_friend(raw)

    def _render_share_card(self) -> None:
        share, busy = self.store.friend_share, self.store.is_publishing_profile
        on, on_server = share.sharing_enabled, share.last_published_at is not None
        # The code appears once friends can find me with it
        self._friend_code_lbl.setText(share.friend_code)
        self._friend_code_lbl.setVisible(on and on_server)
        self._copy_url_btn.setVisible(on and on_server)
        self._pub_btn.setVisible(on)
        self._pub_btn.setEnabled(not busy)
        self._pub_btn.setText(L("올리는 중…", "Uploading…") if busy else L("지금 갱신", "Sync Now"))
        self._stop_share_btn.setVisible(on)
        self._stop_share_btn.setText(L("공유 중지", "Stop Sharing"))
        self._start_share_btn.setVisible(not on)
        self._start_share_btn.setEnabled(not busy)
        self._start_share_btn.setText(L("내 프로필 공유 시작", "Start Sharing My Profile"))
        self._clear_share_btn.setVisible(not on and on_server)
        self._clear_share_btn.setEnabled(not busy)
        self._clear_share_btn.setText(L("비우는 중…", "Clearing…") if busy else L("서버 프로필 비우기", "Clear Server Profile"))
        self._chk_share_box.setText(L("보유 포켓몬 모두 보여주기 (끄면 활동 파티만)", "Show all my Pokémon (off: roaming party only)"))
        self._chk_share_box.setChecked(share.share_box is True)
        self._share_info_lbl.setVisible(not (on and on_server))
        info = L("프로필이 서버에 올라가면 친구 코드가 여기에 나와요.", "Your Friend Code appears here once your profile is on the server.") if on else L(
            "친구가 내 코드로 내 포켓몬을 부를 수 있게 해요. 시작하기 전에는 내 프로필을 보내지 않아요.\n"
            "보내는 것: 닉네임, 운영체제(Windows), 내 포켓몬(종, 레벨, 성별, 이로치, 폼), 도감과 이로치와 보유 수. "
            "코드를 아는 사람은 누구나 볼 수 있고, 켜 두는 동안 바뀌면 자동으로 갱신돼요.",
            "Lets friends invite your Pokémon with your code. Your profile is not sent until you start.\n"
            "What is sent: your name, your system (Windows), your Pokémon (species, level, gender, shiny, form), "
            "and your Pokédex, shiny, and owned counts. Anyone with the code can see it, and it updates by itself while sharing is on.",
        )
        if on_server and not on:
            info += "\n\n" + L(
                "전에 올린 프로필이 서버에 남아 있어요. 비우면 닉네임과 파티가 서버에서 지워져요. 친구 앱에는 새로고침하기 전까지 보일 수 있어요.",
                "A profile uploaded earlier is still on the server. Clearing it removes your name and party there. "
                "Friends may still see it until their app refreshes.",
            )
            if share.gist_id:
                info += " " + L(
                    "예전에 Gist로 공유한 프로필은 GitHub에서 직접 지워 주세요.",
                    "A profile you once shared as a Gist has to be deleted on GitHub.",
                )
        self._share_info_lbl.setText(info)
        self._abandoned_lbl.setVisible(bool(share.abandoned_profiles))
        self._abandoned_lbl.setText(L(
            "클라우드 세이브를 불러오기 전에 쓰던 코드의 프로필이 아직 서버에 남아 있어요. 비워질 때까지 자동으로 다시 시도해요.",
            "The profile under the code you used before loading the cloud save is still on the server. "
            "Clearing it is tried again automatically until it works.",
        ))
        self._abandoned_btn.setVisible(bool(share.abandoned_profiles))
        self._abandoned_btn.setEnabled(not busy)
        self._abandoned_btn.setText(L("지금 다시 비우기", "Try Clearing Now"))

    def _render_friends(self) -> None:
        self._render_share_card()
        status_msg = self.store.friend_status_message or ""
        if not status_msg and self.store.friend_share.sharing_enabled and self.store.friend_share.last_published_at:
            ts = datetime.datetime.fromtimestamp(self.store.friend_share.last_published_at).strftime("%H:%M")
            status_msg = L(f"마지막 공유 {ts}", f"Last synced {ts}")
        self._friend_status_lbl.setText(status_msg)
        self._friend_status_lbl.setVisible(bool(status_msg))

        self._clear_layout(self._friends_layout)
        for card in self._trade_cards.cards():
            self._friends_layout.addWidget(card)
        hdr = QLabel(L(
            f"친구 {len(self.store.friends)}명 · 바탕화면 놀러오기 {len(self.store.visiting_guests)}/{self.store.max_visiting_guests}",
            f"Friends ({len(self.store.friends)}) · Visiting {len(self.store.visiting_guests)}/{self.store.max_visiting_guests}",
        ))
        hdr.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        self._friends_layout.addWidget(hdr)

        if not self.store.friends:
            empty = QLabel(L(
                "친구의 6자리 코드를 추가하면 친구의 파티를 구경하고 대표 포켓몬을 내 바탕화면으로 초대할 수 있어요. "
                "내 프로필을 공유하지 않아도 돼요.",
                "Add a friend's 6-character code to see their party and invite their Lead Pokémon onto your desktop. "
                "You don't have to share your own profile.",
            ))
            empty.setStyleSheet("font-size: 11px; color: #9AA4B2; padding: 8px;")
            empty.setWordWrap(True)
            self._friends_layout.addWidget(empty)
        else:
            for f in self.store.friends:
                self._friends_layout.addWidget(self._make_friend_card(f))
        self._friends_layout.addStretch()

    def _make_friend_card(self, friend: FriendEntry) -> QFrame:
        prof = friend.cached_profile
        card = QFrame()
        card.setObjectName("card")
        vl = QVBoxLayout(card)
        vl.setContentsMargins(10, 8, 10, 8)
        vl.setSpacing(6)

        top = QHBoxLayout()
        nick = prof.nickname if prof else L("불러오는 중…", "Loading…")
        plat_html = ""
        if prof:
            plat_txt = "Windows" if prof.platform == "windows" else "macOS"
            plat_html = f"  <span style='color:#4C9AFF;font-size:10px;'>{plat_txt}</span>"
        top.addWidget(QLabel(f"<b>{nick}</b>{plat_html}"))
        top.addStretch()

        fid = friend.id
        if prof is not None:
            vbtn = QPushButton(L("돌려보내기", "Send Home") if friend.is_visiting else L("놀러오기", "Invite"))
            vbtn.setEnabled(bool(prof.roaming))
            vbtn.setStyleSheet(
                "font-size: 10px; padding: 3px 8px; background: rgba(245,158,11,0.24); color: #F59E0B; font-weight: bold;"
                if friend.is_visiting
                else "font-size: 10px; padding: 3px 8px; background: rgba(20,184,166,0.25); color: #5EEAD4; font-weight: bold;"
            )
            vbtn.clicked.connect(lambda _c=False, k=fid: self.store.toggle_friend_visiting(k))
            top.addWidget(vbtn)

        rbtn = QPushButton("↻")
        rbtn.setFixedWidth(26)
        rbtn.setStyleSheet("font-size: 10px; padding: 3px;")
        rbtn.clicked.connect(lambda _c=False, k=fid: self.store.refresh_friend(k))
        top.addWidget(rbtn)

        dbtn = QPushButton("✕")
        dbtn.setFixedWidth(26)
        dbtn.setStyleSheet("font-size: 10px; padding: 3px; color: #9AA4B2;")
        dbtn.clicked.connect(lambda _c=False, k=fid: self.store.remove_friend(k))
        top.addWidget(dbtn)
        vl.addLayout(top)

        if prof is not None:
            ts = datetime.datetime.fromtimestamp(prof.updated_at).strftime("%H:%M") if prof.updated_at else ""
            stat = QLabel(
                L(
                    f"도감 {prof.discovered_count}종 · ✨ {prof.shiny_count}종 · 보유 {prof.total_owned}마리",
                    f"Dex {prof.discovered_count} · ✨ {prof.shiny_count} · Owned {prof.total_owned}",
                )
                + (f"  ({ts})" if ts else "")
            )
            stat.setStyleSheet("font-size: 10px; color: #9AA4B2;")
            vl.addWidget(stat)

            if prof.today_tokens is not None:
                total_part = L(f", 성장 반영 {format_tokens(prof.total_tokens)}", f", for growth {format_tokens(prof.total_tokens)}") if prof.total_tokens is not None else ""
                tlbl = QLabel(L(f"⚡ 오늘 {format_tokens(prof.today_tokens)}{total_part}", f"⚡ Today {format_tokens(prof.today_tokens)}{total_part}"))
                tlbl.setStyleSheet("font-size: 10px; color: #F59E0B; font-weight: bold;")
                vl.addWidget(tlbl)

            if prof.roaming:
                from .detail_view import on_click
                from .friend_box import pet_cell
                prow = QHBoxLayout()
                prow.setSpacing(6)
                for idx, rpet in enumerate(prof.roaming[:5]):
                    cell = pet_cell(rpet, self.sprites, highlighted=idx == 0 and friend.is_visiting)
                    if cell:
                        on_click(cell, lambda p=rpet, k=fid: self._open_friend_pet(p, k))
                        prow.addWidget(cell)
                prow.addStretch()
                vl.addLayout(prow)

            if prof.total_owned and (prof.box is not None or len(prof.roaming) > 5):
                abtn = QPushButton(L(f"보유 포켓몬 모두 보기 ({prof.total_owned}마리)  ›", f"See all Pokémon ({prof.total_owned})  ›"))
                abtn.setStyleSheet("font-size: 11px; padding: 5px; background: rgba(76,154,255,0.16); color: #6FB1FF; font-weight: bold;")
                abtn.clicked.connect(lambda _c=False, k=fid: self._friend_box.open(k))
                vl.addWidget(abtn)
            elif prof.hidden_count:
                hlbl = QLabel(hidden_note(prof.hidden_count, is_shared=False))
                hlbl.setStyleSheet("font-size: 10px; color: #9AA4B2;")
                hlbl.setWordWrap(True)
                vl.addWidget(hlbl)
        elif friend.last_error:
            el = QLabel(friend.last_error)
            el.setStyleSheet("font-size: 10px; color: #F59E0B;")
            el.setWordWrap(True)
            vl.addWidget(el)

        return card

    def _render_dex(self) -> None:
        from .detail_view import on_click
        self._clear_layout(self._dex_grid)
        q = self._dex_query.strip().lower()
        all_sp = PokemonCatalog.shared().all_species
        filtered = [
            sp
            for sp in all_sp
            if (self._selected_gen == 0 or sp.generation == self._selected_gen)
            and (
                not q
                or q in sp.name_ko.lower()
                or q in sp.name_en.lower()
                or q in sp.dex
                or str(sp.id) == q
            )
        ]

        disc_count = sum(1 for sp in filtered if sp.id in self.store.discovered_species_ids)
        seen_only_count = sum(
            1
            for sp in filtered
            if sp.id not in self.store.discovered_species_ids and sp.id in self.store.seen_species_ids
        )
        seen_part = L(f" · 미포획 {seen_only_count}", f" · Seen {seen_only_count}") if seen_only_count > 0 else ""
        self._dex_stat_lbl.setText(
            f"{disc_count}/{len(filtered)}{seen_part} · ✨ {len(self.store.discovered_shiny_ids)}"
        )

        caught_ball_pm = build_pokeball_pixmap(12, grayscale=False)
        seen_ball_pm = build_pokeball_pixmap(12, grayscale=True)

        # Render discovered first when unfiltered, or cap grid to 160 items per view for snappy scroll
        display_list = filtered[:160]
        for i, sp in enumerate(display_list):
            r, c = divmod(i, 4)
            discovered = sp.id in self.store.discovered_species_ids
            seen_only = (not discovered) and (sp.id in self.store.seen_species_ids)
            shiny = sp.id in self.store.discovered_shiny_ids
            cell = QFrame()
            cell.setObjectName("petRow" if discovered else "card")
            if seen_only:
                cell.setToolTip(L("친구에게서 본 포켓몬 (미포획)", "Seen with a friend (not caught)"))
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(4, 6, 4, 6)
            cl.setSpacing(2)
            cl.setAlignment(Qt.AlignmentFlag.AlignCenter)

            thumb = PokemonThumbLabel(sp, shiny, self.sprites, size=42, dimmed=not (discovered or seen_only))
            cl.addWidget(thumb, alignment=Qt.AlignmentFlag.AlignCenter)

            meta_row = QHBoxLayout()
            meta_row.setSpacing(3)
            meta_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if discovered or seen_only:
                ball_lbl = QLabel()
                ball_lbl.setPixmap(caught_ball_pm if discovered else seen_ball_pm)
                ball_lbl.setStyleSheet("background: transparent;")
                meta_row.addWidget(ball_lbl)
            num = QLabel(f"#{sp.dex}")
            num.setStyleSheet("font-size: 9px; color: #7C8596; background: transparent;")
            meta_row.addWidget(num)
            cl.addLayout(meta_row)

            if discovered:
                label_txt = f"✨{sp.display_name}" if shiny else sp.display_name
                nm_style = "font-size: 10px; background: transparent;"
            elif seen_only:
                label_txt = sp.display_name
                nm_style = "font-size: 10px; color: #9AA4B2; background: transparent;"
            else:
                label_txt = "???"
                nm_style = "font-size: 10px; color: #7C8596; background: transparent;"
            nm = QLabel(label_txt)
            nm.setStyleSheet(nm_style)
            nm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.addWidget(nm)
            on_click(cell, lambda s=sp.id: self._detail.open(s))
            self._dex_grid.addWidget(cell, r, c)

    def _on_dex_search_changed(self, text: str) -> None:
        self._dex_query = text
        if self._tabs.currentIndex() == 4:
            self._render_dex()

    def _on_gen_changed(self, _idx: int) -> None:
        self._selected_gen = int(self._gen_combo.currentData() or 0)
        if self._tabs.currentIndex() == 4:
            self._render_dex()

    def _sync_settings_controls(self) -> None:
        s = self.store.settings
        self._lang_combo.blockSignals(True)
        for i in range(self._lang_combo.count()):
            if str(self._lang_combo.itemData(i)) == s.language:
                self._lang_combo.setCurrentIndex(i)
                break
        self._lang_combo.blockSignals(False)

        self._scale_slider.blockSignals(True)
        self._scale_slider.setValue(int(round(s.sprite_scale / 0.25)))
        self._scale_lbl.setText(L(f"도트 크기: {s.sprite_scale:.2f}x", f"Sprite Scale: {s.sprite_scale:.2f}x"))
        self._scale_slider.blockSignals(False)

        self._speed_slider.blockSignals(True)
        self._speed_slider.setValue(int(round(s.walk_speed / 0.25)))
        self._speed_lbl.setText(L(f"이동 속도: {s.walk_speed:.2f}x", f"Walk Speed: {s.walk_speed:.2f}x"))
        self._speed_slider.blockSignals(False)

        self._max_spin.blockSignals(True)
        self._max_spin.setValue(s.max_roaming_count)
        self._max_spin.blockSignals(False)

        self._pace_combo.blockSignals(True)
        for i in range(self._pace_combo.count()):
            if abs(float(self._pace_combo.itemData(i)) - s.growth_pace) < 0.05:
                self._pace_combo.setCurrentIndex(i)
                break
        self._pace_combo.blockSignals(False)
        self._pace_combo.setToolTip(L(
            "기본 1배에서 시간당 1,200 EP, 토큰 100만 개당 450 EP를 얻어요. 선택한 배율은 부화와 레벨업에 모두 적용돼요.",
            "At 1x, earn 1,200 EP per hour and 450 EP per million tokens. Pace applies to both hatching and leveling.",
        ))

        for chk, val in [
            (self._chk_mouse, s.mouse_reaction_enabled),
            (self._chk_hover, s.show_name_labels_on_hover),
            (self._chk_multi, s.show_across_all_screens),
            (self._chk_top, s.always_on_top),
            (self._chk_manual, s.manual_hatch_and_evo),
            (self._chk_update, s.auto_update and updater.is_exe()),
            (self._chk_start, autostart.is_on()),
        ]:
            chk.blockSignals(True)
            chk.setChecked(val)
            chk.blockSignals(False)

        self._cloud_push_btn.setEnabled(not self.store.is_cloud_syncing)
        self._cloud_pull_btn.setEnabled(not self.store.is_cloud_syncing)
        cmsg = self.store.cloud_sync_message or ""
        if not cmsg and self.store.friend_share.last_cloud_sync_at:
            ts = datetime.datetime.fromtimestamp(self.store.friend_share.last_cloud_sync_at).strftime("%H:%M")
            cmsg = L(f"마지막 동기화 {ts}", f"Last synced {ts}")
        self._cloud_status_lbl.setText(cmsg)
        self._cloud_status_lbl.setVisible(bool(cmsg))

    def _apply_language_texts(self) -> None:
        self._guide_btn.setToolTip(L("가이드 보기", "Open the guide"))
        self._guide_btn.setAccessibleName(L("가이드", "Guide"))
        self._coin_box.setToolTip(L("모으령의 코인 (토큰 1M당 +0.35코인)", "Gimmighoul Coins (+0.35 per 1M tokens)"))
        self._refresh_btn.setToolTip(L("토큰 로그 지금 새로고침", "Refresh token logs now"))
        self._boss_btn.setToolTip(L("화면 공유용 전체 숨기기/보이기 (Ctrl+Alt+Shift+P)", "Hide/show all desktop Pokémon (Ctrl+Alt+Shift+P)"))
        for i, (ko, en) in enumerate([("홈", "Home"), ("보유", "Party"), ("상점", "Shop"), ("친구", "Friends"), ("도감", "Dex"), ("설정", "Config")]):
            self._tabs.setTabText(i, L(ko, en))
        self._share_hdr_lbl.setText(L("<b>🤝 내 프로필 공유</b>", "<b>🤝 Share My Profile</b>"))
        self._tok_btn.setText(L("클라우드 PAT", "Cloud PAT"))
        self._nick_lbl.setText(L("닉네임", "Name"))
        self._friend_nick_edit.setPlaceholderText(L("트레이너", "Trainer"))
        self._tok_lbl.setText(L("PAT(선택)", "PAT(Opt)"))
        self._friend_token_edit.setPlaceholderText(L("(선택) 클라우드 세이브용 GitHub PAT", "(Optional) GitHub PAT for Cloud Save"))
        self._tok_eye_btn.setToolTip(L("토큰 표시/숨기기", "Show/Hide token"))
        self._paste_tok_btn.setText(L("붙여넣기", "Paste"))
        self._save_share_btn.setText(L("저장", "Save"))
        self._chk_share_tokens.setText(L("오늘 사용량과 성장에 반영된 토큰도 친구에게 공유", "Also share today's tokens and tokens counted for growth"))
        self._copy_url_btn.setText(L("코드 복사", "Copy Code"))
        self._friend_src_edit.setPlaceholderText(L("6자리 친구 코드 또는 Gist 주소 입력", "Enter 6-char Friend Code or Gist URL"))
        self._add_friend_btn.setText(L("추가", "Add"))
        self._ref_friends_btn.setToolTip(L("친구 파티 전체 새로고침", "Refresh all friends"))
        self._dex_search.setPlaceholderText(L("이름 또는 번호 검색 (예: 피카츄, 0025)", "Search name or # (e.g. Pikachu, 0025)"))
        self._gen_combo.setItemText(0, L("전체 세대 (1~9세대)", "All Gens (1–9)"))
        for g in range(1, 10):
            self._gen_combo.setItemText(g, L(f"{g}세대", f"Gen {g}"))
        self._lang_lbl.setText(L("언어 / Language", "Language / 언어"))
        self._lang_combo.setItemText(0, L("자동 (OS)", "Auto (OS)"))
        self._max_lbl.setText(L("바탕화면 최대 마릿수", "Max Roaming Pokémon"))
        self._pace_lbl.setText(L("성장 페이스", "Growth Pacing"))
        for i, (ko, en) in enumerate([
            ("0.5x (초장기전)", "0.5x (Slow)"),
            ("1.0x (묵직함 · 기본)", "1.0x (Default)"),
            ("1.5x (적당함)", "1.5x (Moderate)"),
            ("2.5x (쾌속)", "2.5x (Fast)"),
        ]):
            self._pace_combo.setItemText(i, L(ko, en))
        self._show_autostart_texts()
        self._show_auto_update_texts()
        self._chk_mouse.setText(L("마우스 근처에 오면 반응 (♥ + 깡총)", "React to cursor nearby (♥ + Hop)"))
        self._chk_hover.setText(L("마우스 올리면 이름·레벨 표시", "Show name && level on hover"))
        self._chk_multi.setText(L("멀티 모니터 전체 돌아다니기", "Roam across all monitors"))
        self._chk_top.setText(L("항상 앱 창 위에 표시 (기본: 바탕화면만)", "Always on top of windows (default: desktop only)"))
        self._chk_manual.setText(L("부화·진화 직접 눌러서 연출 보기 (경험치 무손실)", "Watch hatching && evolution manually (zero XP loss)"))
        self._cloud_hdr_lbl.setText(L("<b>☁️ 클라우드 세이브 동기화 (macOS ↔ Windows)</b>", "<b>☁️ Cloud Save Sync (macOS ↔ Windows)</b>"))
        self._cloud_desc_lbl.setText(L(
            "전용 비공개 Gist(pokeroam_save.json)에 포켓몬·도감·코인·알 진행도를 백업합니다. "
            "다른 PC에서 같은 GitHub 토큰으로 불러오면 로컬 토큰 기준선과 화면 설정은 유지한 채 이어할 수 있어요.",
            "Backs up Pokémon, Pokédex, coins, and egg progress to a separate private Gist (pokeroam_save.json). "
            "Pull on another PC with the same GitHub token to continue seamlessly.",
        ))
        self._cloud_push_btn.setText(L("☁️ 클라우드에 백업", "☁️ Push Backup"))
        self._cloud_pull_btn.setText(L("⬇️ 클라우드에서 불러오기", "⬇️ Pull Backup"))
        self._info_lbl.setText(L(
            "• 보스 키 (전체 숨기기/보이기): Ctrl + Alt + Shift + P\n"
            "• 모든 토큰 통계는 로컬 파일만 읽기 전용으로 확인합니다.\n"
            "• 저장 경로: %LOCALAPPDATA%\\PokeRoam\\state.json",
            "• Boss Key (hide/show all): Ctrl + Alt + Shift + P\n"
            "• Token stats are scanned read-only from local logs.\n"
            "• Save path: %LOCALAPPDATA%\\PokeRoam\\state.json",
        ))
        self._quit_btn.setText(L("PokeRoam 종료", "Quit PokeRoam"))

    def _on_lang_changed(self, _idx: int) -> None:
        val = self._lang_combo.currentData()
        if val is not None:
            self.store.settings.language = str(val)
            self.store.notify_settings_updated()
            self._apply_language_texts()
            self.refresh_ui()

    def _on_scale_changed(self, val: int) -> None:
        self.store.settings.sprite_scale = val * 0.25
        self._scale_lbl.setText(L(f"도트 크기: {self.store.settings.sprite_scale:.2f}x", f"Sprite Scale: {self.store.settings.sprite_scale:.2f}x"))
        self.store.notify_settings_updated()

    def _on_speed_changed(self, val: int) -> None:
        self.store.settings.walk_speed = val * 0.25
        self._speed_lbl.setText(L(f"이동 속도: {self.store.settings.walk_speed:.2f}x", f"Walk Speed: {self.store.settings.walk_speed:.2f}x"))
        self.store.notify_settings_updated()

    def _on_max_changed(self, val: int) -> None:
        self.store.settings.max_roaming_count = val
        self.store.notify_settings_updated()

    def _on_tab_clicked(self, idx: int) -> None:
        alt = QApplication.keyboardModifiers() & Qt.KeyboardModifier.AltModifier
        self._pace_row.setVisible(bool(alt) and self._tabs.widget(idx) is self._settings_tab)

    def _on_tab_changed(self, _idx: int) -> None:
        if self._tabs.currentWidget() is not self._settings_tab:
            self._pace_row.hide()
        self.refresh_ui()
        self.refresh_friends_in_view()

    def refresh_friends_in_view(self) -> None:
        if self._tabs.currentWidget() is self._friends_tab:
            self.store.refresh_friends_if_stale()
            self.refresh_trades_in_view()

    def refresh_trades_in_view(self) -> None:
        """Friends who trade are often there at the same time, so the open tab shows their answer soon."""
        if self._tabs.currentWidget() is self._friends_tab:
            self.store.mark_trade_offers_seen()
            self.store.refresh_trades_if_stale()

    def _open_friend_pet(self, pet, friend_id: str) -> None:
        self._detail.open(pet.species_id, friend_pet=pet, friend_id=friend_id)

    def _show_friends(self) -> None:
        """Closes the pages. A new offer is on top of the Friends tab."""
        self._detail.pages, self._friend_box.friend_id = [], None
        self._tabs.setCurrentWidget(self._friends_tab)
        self.refresh_ui()

    def _on_pace_changed(self, _idx: int) -> None:
        val = self._pace_combo.currentData()
        if val is not None:
            self.store.settings.growth_pace = float(val)
            self.store.notify_settings_updated()

    def _show_autostart_texts(self) -> None:
        self._chk_start.setText(L("컴퓨터를 켜면 자동으로 실행", "Start with Windows"))
        self._start_hint.setText(L("켜거나 끄지 못했어요. Windows가 막았어요.", "Windows did not allow this change."))

    def _on_autostart(self, on: bool) -> None:
        try:
            autostart.set_on(on)
        except OSError:
            pass
        self._start_hint.setVisible(autostart.is_on() != on)
        self.refresh_ui()

    def _show_auto_update_texts(self) -> None:
        self._chk_update.setText(L("새 버전이 나오면 자동으로 업데이트", "Update automatically"))
        self._chk_update.setEnabled(updater.is_exe())
        self._update_hint.setText(L(
            "미리 받아 두고, 이 창을 닫고 게임이나 낚시도 하지 않을 때 앱을 다시 켜요. 저장 데이터는 그대로예요.",
            "Downloads the new version, then restarts while this window is closed and no game or fishing is on. Your save stays.",
        ) if updater.is_exe() else L(
            "소스로 실행 중이라 쓸 수 없어요. 받은 폴더에서 git pull을 해 주세요.",
            "Not available when run from source. Run git pull in the folder instead.",
        ))

    def _on_auto_update(self, on: bool) -> None:
        self._set_setting("auto_update", on)
        if on:
            self.store.check_for_app_update()

    def _set_setting(self, attr: str, value: bool) -> None:
        setattr(self.store.settings, attr, value)
        self.store.notify_settings_updated()


class TrayController:
    def __init__(
        self,
        store: GameStore,
        dashboard: DashboardWindow,
        on_quit,
        games,
    ) -> None:
        self.store = store
        self.dashboard = dashboard
        self.games = games
        games.on_mark = self.show_mark
        self._blinks_left = 0
        self._icons = {None: build_pokeball_icon(64), "event": build_marked_icon(QColor(255, 206, 46)),
                       "bite": build_marked_icon(QColor(92, 214, 255)), "trade": build_marked_icon(QColor(165, 180, 252))}
        self._mark = self._shown = None
        self._mark_timer = QTimer()
        self._mark_timer.setInterval(400)
        self._mark_timer.timeout.connect(self._blink)
        self.tray = QSystemTrayIcon(self._icons[None])
        self.tray.setToolTip("PokeRoam")

        menu = QMenu()
        open_act = QAction(L("대시보드 열기", "Open Dashboard"), menu)
        open_act.triggered.connect(self.toggle_dashboard)
        menu.addAction(open_act)

        self.boss_act = QAction(L("보스 키 (숨기기/보이기)", "Boss Key (Hide/Show)"), menu)
        self.boss_act.triggered.connect(self.store.toggle_boss_key)
        menu.addAction(self.boss_act)

        menu.addSeparator()
        quit_act = QAction(L("종료", "Quit"), menu)
        quit_act.triggered.connect(on_quit)
        menu.addAction(quit_act)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()
        self.update_tooltip()

    def refresh_trade_mark(self) -> None:
        """A friend asks for a trade. Events and fish go first, as they do not wait."""
        if self._mark in (None, "trade"):
            wanted = "trade" if self.store.has_new_trade_offer else None
            if wanted != self._mark:
                self.show_mark(wanted)

    def update_tooltip(self) -> None:
        pct = int(self.store.egg.progress * 100.0)
        if self.store.settings.is_hidden_by_boss_key:
            self.tray.setToolTip(L(f"PokeRoam (숨김 중 · 알 {pct}%)", f"PokeRoam (Hidden · Egg {pct}%)"))
        elif self.games.mark == "bite":
            self.tray.setToolTip(L("입질이 왔어요! 눌러서 낚아 올리세요", "A bite! Click to reel it in"))
        elif self.games.mark:
            self.tray.setToolTip(L("무언가 나타났어요. 눌러서 확인해 보세요", "Something showed up. Click to take a look"))
        elif self._mark == "trade":
            self.tray.setToolTip(L("친구가 교환을 신청했어요. 눌러서 확인해 보세요", "A friend wants to trade. Click to take a look"))
        else:
            self.tray.setToolTip(L(
                f"PokeRoam · 알 {pct}% · 바탕화면 {len(self.store.roaming_pokemon)}마리",
                f"PokeRoam · Egg {pct}% · Roaming {len(self.store.roaming_pokemon)}",
            ))

    def show_mark(self, mark) -> None:
        """Yellow while an event waits, blue while a fish bites, violet for a trade offer. It blinks at first to catch the eye."""
        mark = mark or ("trade" if self.store.has_new_trade_offer else None)
        is_new = mark and self._mark != "bite"  # Back to an event that waited behind a bite
        self._mark_timer.start() if is_new else self._mark_timer.stop()
        self._blinks_left = 12
        self._mark = self._shown = mark
        self.tray.setIcon(self._icons[mark])
        self.update_tooltip()

    def _blink(self) -> None:
        self._blinks_left -= 1
        if self._blinks_left <= 0:
            self._mark_timer.stop()
        self._shown = None if self._shown and self._blinks_left > 0 else self._mark
        self.tray.setIcon(self._icons[self._shown])

    def _on_activated(self, reason) -> None:
        single = reason == QSystemTrayIcon.ActivationReason.Trigger
        if single and self.games.start_waiting():
            self.dashboard.hide()
        elif single or (reason == QSystemTrayIcon.ActivationReason.DoubleClick
                        and not self.games.event and not self.games.notice):
            self.toggle_dashboard()

    def toggle_dashboard(self) -> None:
        if self.dashboard.isVisible():
            self.dashboard.hide()
        else:
            from .win_desktop import previous_work_window
            self.dashboard.previous_work_window = previous_work_window()
            if self.store.has_new_trade_offer:
                self.dashboard._show_friends()
            self.dashboard.refresh_ui()
            self.dashboard.refresh_friends_in_view()
            self.refresh_trade_mark()
            # Position near bottom-right tray area
            screen = QApplication.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                x = geo.right() - self.dashboard.width() - 12
                y = geo.bottom() - self.dashboard.height() - 12
                self.dashboard.move(x, y)
            self.dashboard.show()
            self.dashboard.raise_()
            self.dashboard.activateWindow()
