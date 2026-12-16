"""System tray icon and 4-tab dashboard window (Home, Box, Pokédex, Settings) for Windows."""
from __future__ import annotations

import datetime
import webbrowser
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .catalog import (
    ALL_EVO_ITEMS,
    EVO_CATEGORY_TITLE_KO,
    EVO_ITEM_BY_ID,
    GENDER_SYMBOL,
    EvoShopItemDef,
    PokemonCatalog,
    PokemonSpecialForm,
    PokemonSpecies,
)
from .friend_sync import FriendEntry
from .game_state import SHOP_ITEMS, GameStore, OwnedPokemon
from .sprite_manager import PokemonSpriteSet, QtSpriteManager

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
    ) -> None:
        super().__init__()
        self.species = species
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
        self._anim_frames = [
            pm.scaled(
                QSize(self._size - 4, self._size - 4),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            for pm in frames
        ]
        self._anim_delays = delays
        self._anim_idx = 0
        self.setText("")
        self.setPixmap(self._anim_frames[0])
        if len(self._anim_frames) > 1:
            self._anim_timer = QTimer(self)
            self._anim_timer.setSingleShot(True)
            self._anim_timer.timeout.connect(self._advance_anim)
            self._anim_timer.start(self._anim_delays[0])

    def _advance_anim(self) -> None:
        if not self._anim_frames or self._anim_timer is None:
            return
        self._anim_idx = (self._anim_idx + 1) % len(self._anim_frames)
        self.setPixmap(self._anim_frames[self._anim_idx])
        self._anim_timer.start(self._anim_delays[self._anim_idx])

    def _apply_pixmap(self, pm: QPixmap) -> None:
        scaled = pm.scaled(
            QSize(self._size - 4, self._size - 4),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self.setText("")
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


class DashboardWindow(QWidget):
    def __init__(
        self,
        store: GameStore,
        sprites: QtSpriteManager,
        on_refresh_tokens,
        on_quit,
    ) -> None:
        super().__init__(None)
        self.store = store
        self.sprites = sprites
        self.on_refresh_tokens = on_refresh_tokens
        self.on_quit = on_quit
        self._selected_gen = 0
        self._dex_query = ""
        self._shop_sub_tab = "general"

        self.setWindowTitle("PokeRoam")
        self.setWindowIcon(build_pokeball_icon(64))
        self.setFixedSize(410, 580)
        self.setStyleSheet(
            """
            QWidget { background-color: #1C1F26; color: #ECEFF4; font-family: "Malgun Gothic", "Segoe UI"; }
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
        self._update_btn = QPushButton("")
        self._update_btn.setStyleSheet(
            "background-color: rgba(34,197,94,0.22); color: #4ADE80; font-size: 10px; font-weight: bold; padding: 2px 7px; border-radius: 8px;"
        )
        self._update_btn.clicked.connect(lambda: webbrowser.open("https://github.com/hardwoong/PokeRoam"))
        self._update_btn.setVisible(False)
        title_row.addWidget(self._update_btn)
        title_row.addStretch()
        self._sub_lbl = QLabel("")
        self._sub_lbl.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        title_box.addLayout(title_row)
        title_box.addWidget(self._sub_lbl)
        hdr.addLayout(title_box)
        hdr.addStretch()

        coin_box = QFrame()
        coin_box.setToolTip("모으령의 코인 (토큰 1M당 +0.35코인)")
        coin_box.setStyleSheet(
            "background: rgba(245,158,11,0.18); border-radius: 10px;"
        )
        cbl = QHBoxLayout(coin_box)
        cbl.setContentsMargins(7, 3, 8, 3)
        cbl.setSpacing(4)
        cbl.addWidget(ItemIconLabel("gimmighoul-coin", self.sprites, size=14))
        self._coin_lbl = QLabel("0")
        self._coin_lbl.setStyleSheet("color: #F59E0B; font-weight: bold; font-size: 11px; background: transparent;")
        cbl.addWidget(self._coin_lbl)
        hdr.addWidget(coin_box)

        refresh_btn = QPushButton("↻")
        refresh_btn.setToolTip("토큰 로그 지금 새로고침")
        refresh_btn.setFixedWidth(30)
        refresh_btn.clicked.connect(self.on_refresh_tokens)
        hdr.addWidget(refresh_btn)

        self._boss_btn = QPushButton("보스 키")
        self._boss_btn.setToolTip("화면 공유용 전체 숨기기/보이기 (Ctrl+Alt+Shift+P)")
        self._boss_btn.clicked.connect(self.store.toggle_boss_key)
        hdr.addWidget(self._boss_btn)
        root.addLayout(hdr)

        # Tabs
        self._tabs = QTabWidget()
        self._home_tab = QWidget()
        self._box_tab = QWidget()
        self._shop_tab = QWidget()
        self._friends_tab = QWidget()
        self._dex_tab = QWidget()
        self._settings_tab = QWidget()
        self._tabs.addTab(self._home_tab, "홈")
        self._tabs.addTab(self._box_tab, "보유")
        self._tabs.addTab(self._shop_tab, "상점")
        self._tabs.addTab(self._friends_tab, "친구")
        self._tabs.addTab(self._dex_tab, "도감")
        self._tabs.addTab(self._settings_tab, "설정")
        self._tabs.currentChanged.connect(lambda _idx: self.refresh_ui())
        root.addWidget(self._tabs)

        self._build_home_skeleton()
        self._build_box_skeleton()
        self._build_shop_skeleton()
        self._build_friends_skeleton()
        self._build_dex_skeleton()
        self._build_settings_skeleton()
        self.refresh_ui()

    def closeEvent(self, event) -> None:
        # Minimize to tray instead of quitting
        event.ignore()
        self.hide()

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
        hdr.addWidget(QLabel("<b>🤝 내 파티 공유 (macOS ↔ Windows)</b>"))
        hdr.addStretch()
        tok_btn = QPushButton("토큰 발급")
        tok_btn.setStyleSheet("font-size: 10px; padding: 2px 7px;")
        tok_btn.clicked.connect(
            lambda: webbrowser.open("https://github.com/settings/tokens/new?scopes=gist&description=PokeRoam")
        )
        hdr.addWidget(tok_btn)
        sl.addLayout(hdr)

        r_nick = QHBoxLayout()
        r_nick.addWidget(QLabel("닉네임"))
        self._friend_nick_edit = QLineEdit(self.store.friend_share.nickname)
        self._friend_nick_edit.setPlaceholderText("트레이너")
        r_nick.addWidget(self._friend_nick_edit, 1)
        sl.addLayout(r_nick)

        r_tok = QHBoxLayout()
        r_tok.addWidget(QLabel("토큰  "))
        self._friend_token_edit = QLineEdit(self.store.friend_sync.load_token())
        self._friend_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._friend_token_edit.setPlaceholderText("GitHub PAT (gist 권한만 필요)")
        r_tok.addWidget(self._friend_token_edit, 1)
        self._tok_eye_btn = QPushButton("👁")
        self._tok_eye_btn.setFixedWidth(28)
        self._tok_eye_btn.setToolTip("토큰 표시/숨기기")
        self._tok_eye_btn.clicked.connect(self._toggle_token_visibility)
        r_tok.addWidget(self._tok_eye_btn)
        paste_tok_btn = QPushButton("붙여넣기")
        paste_tok_btn.setStyleSheet("font-size: 10px; padding: 3px 6px;")
        paste_tok_btn.clicked.connect(self._paste_token_from_clipboard)
        r_tok.addWidget(paste_tok_btn)
        sl.addLayout(r_tok)

        self._chk_auto_pub = QCheckBox("부화·진화 시 비공개 Gist 자동 갱신")
        self._chk_auto_pub.setChecked(self.store.friend_share.auto_publish)
        self._chk_auto_pub.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        sl.addWidget(self._chk_auto_pub)

        self._chk_share_tokens = QCheckBox("오늘·누적 토큰 사용량도 친구에게 공유")
        self._chk_share_tokens.setChecked(self.store.friend_share.share_tokens)
        self._chk_share_tokens.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        sl.addWidget(self._chk_share_tokens)

        btn_row = QHBoxLayout()
        self._pub_btn = QPushButton("내 파티 공유 / 갱신")
        self._pub_btn.setStyleSheet("background-color: #2E64B5; font-weight: bold; font-size: 11px;")
        self._pub_btn.clicked.connect(self._on_publish_profile)
        btn_row.addWidget(self._pub_btn)

        self._copy_url_btn = QPushButton("공유 주소 복사")
        self._copy_url_btn.setStyleSheet("background-color: rgba(20,184,166,0.25); color: #5EEAD4; font-weight: bold; font-size: 11px;")
        self._copy_url_btn.clicked.connect(self._on_copy_share_url)
        btn_row.addWidget(self._copy_url_btn)
        btn_row.addStretch()
        sl.addLayout(btn_row)

        self._friend_status_lbl = QLabel("")
        self._friend_status_lbl.setStyleSheet("font-size: 10px; color: #5EEAD4;")
        self._friend_status_lbl.setWordWrap(True)
        sl.addWidget(self._friend_status_lbl)
        lay.addWidget(share_card)

        # Add friend bar
        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self._friend_src_edit = QLineEdit()
        self._friend_src_edit.setPlaceholderText("친구 Gist 주소 또는 ID 붙여넣기 (토큰 불필요)")
        add_row.addWidget(self._friend_src_edit, 1)
        add_btn = QPushButton("추가")
        add_btn.setStyleSheet("background-color: #4C9AFF; font-weight: bold;")
        add_btn.clicked.connect(self._on_add_friend)
        add_row.addWidget(add_btn)
        ref_btn = QPushButton("↻")
        ref_btn.setFixedWidth(30)
        ref_btn.setToolTip("친구 파티 전체 새로고침")
        ref_btn.clicked.connect(self.store.refresh_all_friends)
        add_row.addWidget(ref_btn)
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
        self._dex_search.setPlaceholderText("이름 또는 번호 검색 (예: 피카츄, 0025)")
        self._dex_search.textChanged.connect(self._on_dex_search_changed)
        lay.addWidget(self._dex_search)

        gen_row = QHBoxLayout()
        gen_row.setSpacing(4)
        self._gen_combo = QComboBox()
        self._gen_combo.addItem("전체 세대 (1~9세대)", 0)
        for g in range(1, 10):
            self._gen_combo.addItem(f"{g}세대", g)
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
        lay = QVBoxLayout(self._settings_tab)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(10)

        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setSpacing(8)

        # Sprite scale
        r1 = QHBoxLayout()
        self._scale_lbl = QLabel("도트 크기: 2.0x")
        self._scale_slider = QSlider(Qt.Orientation.Horizontal)
        self._scale_slider.setRange(6, 12)  # * 0.25 -> 1.5..3.0
        self._scale_slider.valueChanged.connect(self._on_scale_changed)
        r1.addWidget(self._scale_lbl)
        r1.addWidget(self._scale_slider)
        cl.addLayout(r1)

        # Walk speed
        r2 = QHBoxLayout()
        self._speed_lbl = QLabel("이동 속도: 1.0x")
        self._speed_slider = QSlider(Qt.Orientation.Horizontal)
        self._speed_slider.setRange(2, 8)  # * 0.25 -> 0.5..2.0
        self._speed_slider.valueChanged.connect(self._on_speed_changed)
        r2.addWidget(self._speed_lbl)
        r2.addWidget(self._speed_slider)
        cl.addLayout(r2)

        # Max roaming
        r3 = QHBoxLayout()
        r3.addWidget(QLabel("바탕화면 최대 마릿수"))
        self._max_spin = QSpinBox()
        self._max_spin.setRange(1, 30)
        self._max_spin.valueChanged.connect(self._on_max_changed)
        r3.addStretch()
        r3.addWidget(self._max_spin)
        cl.addLayout(r3)

        # Pace multiplier
        r4 = QHBoxLayout()
        r4.addWidget(QLabel("성장 페이스"))
        self._pace_combo = QComboBox()
        for val, text in [
            (0.5, "0.5x (초장기전)"),
            (1.0, "1.0x (묵직함 · 기본)"),
            (1.5, "1.5x (적당함)"),
            (2.5, "2.5x (쾌속)"),
        ]:
            self._pace_combo.addItem(text, val)
        self._pace_combo.currentIndexChanged.connect(self._on_pace_changed)
        r4.addStretch()
        r4.addWidget(self._pace_combo)
        cl.addLayout(r4)

        self._chk_mouse = QCheckBox("마우스 근처에 오면 반응 (♥ + 깡총)")
        self._chk_mouse.toggled.connect(lambda v: self._set_setting("mouse_reaction_enabled", v))
        cl.addWidget(self._chk_mouse)

        self._chk_hover = QCheckBox("마우스 올리면 이름·레벨 표시")
        self._chk_hover.toggled.connect(lambda v: self._set_setting("show_name_labels_on_hover", v))
        cl.addWidget(self._chk_hover)

        self._chk_multi = QCheckBox("멀티 모니터 전체 돌아다니기")
        self._chk_multi.toggled.connect(lambda v: self._set_setting("show_across_all_screens", v))
        cl.addWidget(self._chk_multi)

        self._chk_top = QCheckBox("항상 앱 창 위에 표시 (기본: 바탕화면만)")
        self._chk_top.toggled.connect(lambda v: self._set_setting("always_on_top", v))
        cl.addWidget(self._chk_top)

        lay.addWidget(card)

        # Cloud Save Sync Card (macOS <-> Windows)
        cloud_card = QFrame()
        cloud_card.setObjectName("card")
        ccl = QVBoxLayout(cloud_card)
        ccl.setSpacing(6)
        ccl.addWidget(QLabel("<b>☁️ 클라우드 세이브 동기화 (macOS ↔ Windows)</b>"))
        cdesc = QLabel(
            "전용 비공개 Gist(pokeroam_save.json)에 포켓몬·도감·코인·알 진행도를 백업합니다. "
            "다른 PC에서 같은 GitHub 토큰으로 불러오면 로컬 토큰 기준선과 화면 설정은 유지한 채 이어할 수 있어요."
        )
        cdesc.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        cdesc.setWordWrap(True)
        ccl.addWidget(cdesc)

        crow = QHBoxLayout()
        self._cloud_push_btn = QPushButton("☁️ 클라우드에 백업")
        self._cloud_push_btn.setStyleSheet("background-color: #2E64B5; font-weight: bold; font-size: 11px;")
        self._cloud_push_btn.clicked.connect(self.store.push_cloud_save)
        crow.addWidget(self._cloud_push_btn)

        self._cloud_pull_btn = QPushButton("⬇️ 클라우드에서 불러오기")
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

        info = QLabel(
            "• 보스 키 (전체 숨기기/보이기): Ctrl + Alt + Shift + P\n"
            "• 모든 토큰 통계는 로컬 파일만 읽기 전용으로 확인합니다.\n"
            "• 저장 경로: %LOCALAPPDATA%\\PokeRoam\\state.json"
        )
        info.setStyleSheet("font-size: 11px; color: #9AA4B2; padding: 6px;")
        info.setWordWrap(True)
        lay.addWidget(info)

        lay.addStretch()
        quit_btn = QPushButton("PokeRoam 종료")
        quit_btn.setStyleSheet("background-color: #C93B3B; font-weight: bold; padding: 7px;")
        quit_btn.clicked.connect(self.on_quit)
        lay.addWidget(quit_btn)

    # MARK: - Refresh Logic

    def refresh_ui(self) -> None:
        cat = PokemonCatalog.shared()
        self._coin_lbl.setText(f"{self.store.coins}")
        self._sub_lbl.setText(
            f"도감 {len(self.store.discovered_species_ids)} / {len(cat.all_species)} · "
            f"바탕화면 {len(self.store.roaming_pokemon) + len(self.store.visiting_guests)}마리"
        )
        upd = self.store.available_update
        if upd is not None:
            self._update_btn.setText(f"⬆️ v{upd.version} pull")
            self._update_btn.setToolTip(
                f"새 업데이트 있음 (현재 v{self.store.local_app_version} → v{upd.version})\n"
                f"{upd.notes}\n클릭해서 GitHub 열기 (git pull 후 재실행)"
            )
            self._update_btn.setVisible(True)
        else:
            self._update_btn.setVisible(False)
        if self.store.settings.is_hidden_by_boss_key:
            self._boss_btn.setText("🙈 숨김 중")
            self._boss_btn.setStyleSheet("background-color: #B45309; color: white; font-weight: bold;")
        else:
            self._boss_btn.setText("보스 키")
            self._boss_btn.setStyleSheet("")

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
        self._clear_layout(self._home_layout)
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
        top.addWidget(QLabel("부화 중인 알"))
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
        l2 = QLabel(f"시간 {100 - tok_pct}% · 토큰 가속 {tok_pct}%")
        l2.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        bot.addWidget(l1)
        bot.addStretch()
        bot.addWidget(l2)
        el.addLayout(bot)
        self._home_layout.addWidget(egg_card)

        # Token Card
        tok_card = QFrame()
        tok_card.setObjectName("card")
        tl = QVBoxLayout(tok_card)
        th = QHBoxLayout()
        th.addWidget(QLabel("⚡ 오늘의 토큰 가속"))
        th.addStretch()
        tt = QLabel(format_tokens(self.store.today_total_tokens))
        tt.setStyleSheet("font-weight: bold;")
        th.addWidget(tt)
        tl.addLayout(th)

        pills = QHBoxLayout()
        for label, val, color in [
            ("Claude Code", self.store.today_claude_tokens, "#F59E0B"),
            ("Antigravity (agy)", self.store.today_antigravity_tokens, "#4C9AFF"),
        ]:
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
            pills.addWidget(pill)
        tl.addLayout(pills)
        self._home_layout.addWidget(tok_card)

        # Roaming Party Card
        party = self.store.roaming_pokemon
        party_card = QFrame()
        party_card.setObjectName("card")
        pl = QVBoxLayout(party_card)
        pl.setSpacing(6)
        pl.addWidget(
            QLabel(
                f"🐾 바탕화면 활동 중 ({len(party)}/{self.store.settings.max_roaming_count})  "
                "<span style='color:#9AA4B2;font-size:10px;'>· 도트 클릭 시 대표</span>"
            )
        )
        if not party:
            empty = QLabel("현재 바탕화면에 나와 있는 포켓몬이 없어요. 보유 탭에서 꺼내줄 수 있습니다.")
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
            gh = QLabel(f"🤝 놀러온 친구 포켓몬 ({len(guests)}/{self.store.max_visiting_guests})")
            gh.setStyleSheet("font-size: 11px; color: #5EEAD4; font-weight: bold; padding-top: 4px;")
            pl.addWidget(gh)
            for guest in guests:
                gsp = PokemonCatalog.shared().species(guest.pet.species_id)
                if gsp:
                    pl.addWidget(self._make_visiting_guest_row(guest, gsp))
        self._home_layout.addWidget(party_card)

        # Recent Events
        if self.store.recent_events:
            ev_card = QFrame()
            ev_card.setObjectName("card")
            evl = QVBoxLayout(ev_card)
            evl.setSpacing(4)
            evl.addWidget(QLabel("📜 최근 소식"))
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
        self._clear_layout(self._box_layout)
        hdr = QLabel(
            f"보유 포켓몬 {len(self.store.owned)}마리 · 활동 중 {len(self.store.roaming_pokemon)}/{self.store.settings.max_roaming_count}"
        )
        hdr.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        self._box_layout.addWidget(hdr)

        for pet in self.store.owned:
            sp = PokemonCatalog.shared().species(pet.species_id)
            if sp:
                self._box_layout.addWidget(self._make_pet_row(pet, sp))
        self._box_layout.addStretch()

    def _make_pet_row(self, pet: OwnedPokemon, sp: PokemonSpecies) -> QFrame:
        active_form = pet.active_special_form
        row = QFrame()
        row.setObjectName("petRow")
        outer = QVBoxLayout(row)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(5)

        roaming_list = self.store.roaming_pokemon
        is_lead = bool(roaming_list and roaming_list[0].id == pet.id)
        pid_lead = pet.id

        hl = QHBoxLayout()
        hl.setSpacing(8)
        thumb = PokemonThumbLabel(
            sp, pet.is_shiny, self.sprites, size=44, special_form=active_form, animated=True
        )
        thumb.setToolTip(
            "현재 대표 포켓몬 (파티 최상단 · 친구 방문 대표)"
            if is_lead
            else "클릭해서 대표 포켓몬으로 지정"
        )
        if not is_lead:
            thumb.setCursor(Qt.CursorShape.PointingHandCursor)
            thumb.mousePressEvent = lambda _e, p=pid_lead: self.store.set_lead_pokemon(p)
        hl.addWidget(thumb)

        mid = QVBoxLayout()
        mid.setSpacing(3)
        top = QHBoxLayout()
        shiny = " ✨" if pet.is_shiny else ""
        f_icon = ("💎 " if active_form.kind == "mega" else "🌋 ") if active_form else ""
        lead_html = (
            " <span style='background:rgba(245,158,11,0.22);color:#F59E0B;font-size:9px;font-weight:bold;padding:1px 4px;border-radius:4px;'>👑 대표</span>"
            if is_lead
            else ""
        )
        g_html = ""
        if pet.gender == "male":
            g_html = " <span style='color:#60A5FA;font-weight:bold;'>♂</span>"
        elif pet.gender == "female":
            g_html = " <span style='color:#F472B6;font-weight:bold;'>♀</span>"
        name_lbl = QLabel(
            f"<b>{f_icon}{pet.display_name_ko}</b>{lead_html}{g_html}{shiny}  <span style='color:#9AA4B2;'>Lv.{pet.level}</span>"
        )
        name_lbl.setStyleSheet("font-size: 12px;")
        rarity_lbl = QLabel(sp.rarity_label_ko)
        rarity_lbl.setStyleSheet(
            f"font-size: 10px; padding: 1px 6px; border-radius: 6px; background: rgba(255,255,255,0.08); color: {sp.rarity_color_hex};"
        )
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
            txt = "진화 잠금" if pet.is_holding_everstone else label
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

        btn = QPushButton("쉬기" if pet.is_roaming else "출동")
        btn.setFixedWidth(48)
        if not pet.is_roaming:
            btn.setStyleSheet("background-color: #2E64B5; font-weight: bold;")
        pid = pet.id
        btn.clicked.connect(lambda: self.store.toggle_roaming(pid))
        hl.addWidget(btn)
        outer.addLayout(hl)

        # Item usage, Evolution Items, Everstone & Mega/Gigantamax form controls
        # Only show actionable buttons (when item is owned or form is unlocked) to keep rows clean
        pet_gender = pet.gender or "genderless"
        usable_item_evos = [
            evo
            for evo in sp.eligible_item_evolutions(pet_gender)
            if evo.item_id and self.store.inventory.count(evo.item_id) > 0
        ]
        visible_special_forms = [
            form
            for form in sp.special_forms
            if (form.form_id in pet.unlocked_form_ids)
            or (
                self.store.inventory.mega_stones > 0
                if form.kind == "mega"
                else self.store.inventory.max_soups > 0
            )
        ]
        can_evolve_gimmighoul = sp.id == 999 and self.store.coins >= 999
        can_equip_everstone = (
            sp.has_any_evolution(pet_gender)
            and not pet.is_holding_everstone
            and self.store.inventory.everstones > 0
        )
        has_actions = (
            bool(usable_item_evos)
            or bool(visible_special_forms)
            or (self.store.inventory.rare_candies > 0 and not pet.is_mastered)
            or pet.is_holding_everstone
            or can_equip_everstone
            or can_evolve_gimmighoul
        )
        if has_actions:
            act_row = QHBoxLayout()
            act_row.setSpacing(5)

            cat = PokemonCatalog.shared()
            for evo in usable_item_evos:
                if not evo.item_id or evo.item_id not in EVO_ITEM_BY_ID:
                    continue
                item_def = EVO_ITEM_BY_ID[evo.item_id]
                target_sp = cat.species(evo.to_id)
                if target_sp is None:
                    continue
                qty = self.store.inventory.count(evo.item_id)
                evbtn = QPushButton(f"{item_def.name_ko} → {target_sp.name_ko}")
                evbtn.setToolTip(f"클릭해서 {target_sp.name_ko}(으)로 진화 (보유 {qty}개)")
                evbtn.setStyleSheet(
                    "font-size: 10px; padding: 3px 7px; background: rgba(20,184,166,0.25); color: #5EEAD4;"
                )
                evbtn.clicked.connect(lambda _c=False, p=pid, e=evo: self.store.use_evo_item(p, e))
                act_row.addWidget(evbtn)

            if pet.is_holding_everstone or can_equip_everstone:
                ebtn = QPushButton("진화 잠금 해제" if pet.is_holding_everstone else "변함없는돌 장착")
                ebtn.setStyleSheet(
                    "font-size: 10px; padding: 3px 7px; background: rgba(245,158,11,0.24); color: #F59E0B;"
                    if pet.is_holding_everstone
                    else "font-size: 10px; padding: 3px 7px;"
                )
                ebtn.clicked.connect(lambda: self.store.toggle_everstone(pid))
                act_row.addWidget(ebtn)

            if self.store.inventory.rare_candies > 0 and not pet.is_mastered:
                cbtn = QPushButton("🍬 사탕 +5Lv")
                cbtn.setStyleSheet(
                    "font-size: 10px; padding: 3px 7px; background: rgba(76,154,255,0.22); color: #7CC0FF;"
                )
                cbtn.clicked.connect(lambda: self.store.use_rare_candy(pid))
                act_row.addWidget(cbtn)

            if can_evolve_gimmighoul:
                gbtn = QPushButton("🪙999 타부자고 진화")
                gbtn.setStyleSheet(
                    "font-size: 10px; padding: 3px 7px; background: rgba(245,158,11,0.24); color: #F59E0B;"
                )
                gbtn.clicked.connect(lambda: self.store.evolve_gimmighoul_with_999_coins(pid))
                act_row.addWidget(gbtn)

            if pet.unlocked_form_ids and pet.active_form_id is not None:
                nbtn = QPushButton("일반 폼")
                nbtn.setStyleSheet("font-size: 10px; padding: 3px 7px;")
                nbtn.clicked.connect(lambda: self.store.set_active_form(pid, None))
                act_row.addWidget(nbtn)

            for form in visible_special_forms:
                unlocked = form.form_id in pet.unlocked_form_ids
                is_active = pet.active_form_id == form.form_id
                icon = "💎" if form.kind == "mega" else "🌋"
                label = (
                    (f"{icon} {form.name_ko} 적용중" if is_active else f"{icon} {form.name_ko}")
                    if unlocked
                    else f"{icon} {form.name_ko} 해금"
                )
                fbtn = QPushButton(label)
                if form.kind == "mega":
                    fbtn.setStyleSheet(
                        "font-size: 10px; padding: 3px 7px; background: rgba(168,85,247,0.26); color: #D8B4FE;"
                    )
                else:
                    fbtn.setStyleSheet(
                        "font-size: 10px; padding: 3px 7px; background: rgba(239,68,68,0.26); color: #FCA5A5;"
                    )
                if unlocked:
                    next_fid = None if is_active else form.form_id
                    fbtn.clicked.connect(lambda _c=False, p=pid, fid=next_fid: self.store.set_active_form(p, fid))
                else:
                    fbtn.clicked.connect(lambda _c=False, p=pid, fm=form: self.store.unlock_special_form(p, fm))
                act_row.addWidget(fbtn)

            act_row.addStretch()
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
        dname = sform.name_ko if sform else sp.name_ko
        nl = QLabel(
            f"<span style='color:#5EEAD4;font-size:10px;'>[{guest.friend_nickname}]</span> "
            f"<b>{dname}</b>{g_html}{shiny}"
        )
        nl.setStyleSheet("font-size: 12px; background: transparent;")
        mid.addWidget(nl)
        sl = QLabel(f"Lv.{guest.pet.level} · <span style='color:{sp.rarity_color_hex};'>{sp.rarity_label_ko}</span>")
        sl.setStyleSheet("font-size: 10px; color: #9AA4B2; background: transparent;")
        mid.addWidget(sl)
        hl.addLayout(mid, 1)

        fid = guest.friend_id
        btn = QPushButton("돌려보내기")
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
        top.addWidget(QLabel("<b>모으령의 코인</b>"))
        top.addStretch()
        clbl = QLabel(f"{self.store.coins} 코인")
        clbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #F59E0B;")
        top.addWidget(clbl)
        bl.addLayout(top)

        sub = QLabel(
            f"토큰 1M당 +0.35 · 시간당 +0.5 · 부화 +15(이로치 +60) · 진화 +25 · 누적 {self.store.total_coins_earned}코인"
        )
        sub.setStyleSheet("font-size: 10px; color: #9AA4B2;")
        sub.setWordWrap(True)
        bl.addWidget(sub)

        inv_row = QHBoxLayout()
        inv_row.setSpacing(8)
        for key, label, cnt in [
            ("mega-stone", "메가스톤", self.store.inventory.mega_stones),
            ("max-soup", "다이수프", self.store.inventory.max_soups),
            ("rare-candy", "사탕", self.store.inventory.rare_candies),
            ("everstone", "변함없는돌", self.store.inventory.everstones),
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

        if self.store.next_egg_shiny_boost or self.store.next_egg_rare_boost:
            boosts = []
            if self.store.next_egg_shiny_boost:
                boosts.append("다음 알 이로치 16배 활성")
            if self.store.next_egg_rare_boost:
                boosts.append("다음 알 레어+ 부스터 활성")
            b_lbl = QLabel("  ·  ".join(boosts))
            b_lbl.setStyleSheet("font-size: 10px; color: #F59E0B; font-weight: bold;")
            bl.addWidget(b_lbl)

        self._shop_layout.addWidget(bal)

        # Sub-tab switcher: 일반 상점 vs 진화 상점
        sub_row = QHBoxLayout()
        sub_row.setSpacing(6)
        for sub_key, sub_label in [("general", "일반 상점"), ("evolution", "진화 상점")]:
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
                self._shop_layout.addWidget(self._make_general_shop_row(item))

            tip = QLabel("구매한 이상한사탕·변함없는돌은 [홈] 또는 [보유] 탭에서 해당 포켓몬 아래 버튼으로 사용할 수 있어요.")
            tip.setStyleSheet("font-size: 10px; color: #9AA4B2; padding: 2px;")
            tip.setWordWrap(True)
            self._shop_layout.addWidget(tip)
        else:
            self._render_evolution_shop()

        self._shop_layout.addStretch()

    def _make_general_shop_row(
        self, item, subtitle: Optional[str] = None, highlight: bool = False
    ) -> QFrame:
        already = (
            (item.item_id == "shinyCharm" and self.store.next_egg_shiny_boost)
            or (item.item_id == "rareEggCharm" and self.store.next_egg_rare_boost)
        )
        can_buy = self.store.coins >= item.price and not already
        owned_cnt = 0
        if item.item_id == "megaStone":
            owned_cnt = self.store.inventory.mega_stones
        elif item.item_id == "maxSoup":
            owned_cnt = self.store.inventory.max_soups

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
        qty_html = (
            f"  <span style='color:#5EEAD4;font-size:10px;'>보유 x{owned_cnt}</span>"
            if owned_cnt > 0
            else ""
        )
        nl = QLabel(f"<b>{item.name_ko}</b>{qty_html}")
        nl.setStyleSheet("font-size: 12px;")
        dl = QLabel(subtitle or item.desc_ko)
        dl.setStyleSheet(f"font-size: 10px; color: {'#5EEAD4' if highlight else '#9AA4B2'};")
        dl.setWordWrap(True)
        info.addWidget(nl)
        info.addWidget(dl)
        hl.addLayout(info, 1)

        bbtn = QPushButton("적용중" if already else f"{item.price} 코인")
        bbtn.setEnabled(can_buy)
        bbtn.setFixedWidth(74)
        if can_buy:
            bbtn.setStyleSheet("background-color: rgba(245,158,11,0.25); color: #F59E0B; font-weight: bold;")
        iid = item.item_id
        bbtn.clicked.connect(lambda _c=False, k=iid: self.store.buy_item(k))
        hl.addWidget(bbtn)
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
            if has_locked and sp.name_ko not in names:
                names.append(sp.name_ko)
        return names

    def _owned_names_using_evo_item(self, item_id: str) -> List[str]:
        cat = PokemonCatalog.shared()
        names: List[str] = []
        for pet in self.store.owned:
            sp = cat.species(pet.species_id)
            if sp is None:
                continue
            if any(e.item_id == item_id for e in sp.eligible_item_evolutions(pet.gender or "genderless")):
                if sp.name_ko not in names:
                    names.append(sp.name_ko)
        return names

    def _make_evo_shop_row(
        self, item: EvoShopItemDef, subtitle: Optional[str] = None, highlight: bool = False
    ) -> QFrame:
        can_buy = self.store.coins >= item.price
        owned_cnt = self.store.inventory.count(item.item_id)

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
        qty_html = (
            f"  <span style='color:#5EEAD4;font-size:10px;'>보유 x{owned_cnt}</span>"
            if owned_cnt > 0
            else ""
        )
        nl = QLabel(f"<b>{item.name_ko}</b>{qty_html}")
        nl.setStyleSheet("font-size: 12px;")
        dl = QLabel(subtitle or item.desc_ko)
        dl.setStyleSheet(f"font-size: 10px; color: {'#5EEAD4' if highlight else '#9AA4B2'};")
        dl.setWordWrap(True)
        info.addWidget(nl)
        info.addWidget(dl)
        hl.addLayout(info, 1)

        bbtn = QPushButton(f"{item.price} 코인")
        bbtn.setEnabled(can_buy)
        bbtn.setFixedWidth(74)
        if can_buy:
            bbtn.setStyleSheet("background-color: rgba(245,158,11,0.25); color: #F59E0B; font-weight: bold;")
        iid = item.item_id
        bbtn.clicked.connect(lambda _c=False, k=iid: self.store.buy_evo_item(k))
        hl.addWidget(bbtn)
        return card

    def _render_evolution_shop(self) -> None:
        recommended = self.store.recommended_evo_items_for_owned()
        mega_targets = self._owned_names_needing_special_form("mega")
        gmax_targets = self._owned_names_needing_special_form("gmax")
        mega_item = next(x for x in SHOP_ITEMS if x.item_id == "megaStone")
        gmax_item = next(x for x in SHOP_ITEMS if x.item_id == "maxSoup")
        total_rec = len(recommended) + (1 if mega_targets else 0) + (1 if gmax_targets else 0)

        rec_box = QFrame()
        rec_box.setStyleSheet("background: rgba(20,184,166,0.10); border-radius: 10px;")
        rl = QVBoxLayout(rec_box)
        rl.setContentsMargins(10, 8, 10, 8)
        rl.setSpacing(6)
        rh = QLabel(f"<b>⭐ 지금 내 포켓몬에게 쓸 수 있는 아이템</b> ({total_rec}종)")
        rh.setStyleSheet("font-size: 11px; color: #5EEAD4; background: transparent;")
        rl.addWidget(rh)

        if total_rec == 0:
            empty = QLabel("현재 보유한 포켓몬 중 진화·특수폼 도구가 필요한 포켓몬이 없어요. 아래에서 미리 구매해 둘 수 있습니다.")
            empty.setStyleSheet("font-size: 10px; color: #9AA4B2; background: transparent;")
            empty.setWordWrap(True)
            rl.addWidget(empty)
        else:
            if mega_targets:
                rl.addWidget(
                    self._make_general_shop_row(
                        mega_item, subtitle=f"사용 가능: {', '.join(mega_targets)}", highlight=True
                    )
                )
            if gmax_targets:
                rl.addWidget(
                    self._make_general_shop_row(
                        gmax_item, subtitle=f"사용 가능: {', '.join(gmax_targets)}", highlight=True
                    )
                )
            for item in recommended:
                targets = ", ".join(self._owned_names_using_evo_item(item.item_id))
                rl.addWidget(self._make_evo_shop_row(item, subtitle=f"사용 가능: {targets}", highlight=True))
        self._shop_layout.addWidget(rec_box)

        shdr = QLabel("<b>특수 진화 (메가진화 · 거다이맥스)</b>")
        shdr.setStyleSheet("font-size: 11px; color: #9AA4B2; padding: 4px 2px 0px 2px;")
        self._shop_layout.addWidget(shdr)
        self._shop_layout.addWidget(self._make_general_shop_row(mega_item))
        self._shop_layout.addWidget(self._make_general_shop_row(gmax_item))

        for cat_key in ("stone", "trade", "special"):
            hdr = QLabel(f"<b>{EVO_CATEGORY_TITLE_KO[cat_key]}</b>")
            hdr.setStyleSheet("font-size: 11px; color: #9AA4B2; padding: 4px 2px 0px 2px;")
            self._shop_layout.addWidget(hdr)
            for item in ALL_EVO_ITEMS:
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

    def _on_publish_profile(self) -> None:
        self.store.update_friend_share_config(
            nickname=self._friend_nick_edit.text(),
            auto_publish=self._chk_auto_pub.isChecked(),
            share_tokens=self._chk_share_tokens.isChecked(),
            token=self._friend_token_edit.text(),
        )
        self.store.publish_my_profile(force=True)

    def _on_copy_share_url(self) -> None:
        url = self.store.friend_share.share_url
        if not url:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(url)
        self.store.friend_status_message = "공유 주소를 클립보드에 복사했어요!"
        self._render_friends()

    def _on_add_friend(self) -> None:
        raw = self._friend_src_edit.text().strip()
        if not raw:
            return
        self._friend_src_edit.clear()
        self.store.add_friend(raw)

    def _render_friends(self) -> None:
        self._pub_btn.setEnabled(not self.store.is_publishing_profile)
        self._pub_btn.setText(
            "업로드 중…"
            if self.store.is_publishing_profile
            else ("내 파티 공유 시작" if not self.store.friend_share.gist_id else "지금 갱신")
        )
        self._copy_url_btn.setVisible(bool(self.store.friend_share.share_url))
        status_msg = self.store.friend_status_message or ""
        if not status_msg and self.store.friend_share.last_published_at:
            ts = datetime.datetime.fromtimestamp(self.store.friend_share.last_published_at).strftime("%H:%M")
            status_msg = f"마지막 공유 {ts}"
        self._friend_status_lbl.setText(status_msg)
        self._friend_status_lbl.setVisible(bool(status_msg))

        self._clear_layout(self._friends_layout)
        hdr = QLabel(
            f"친구 {len(self.store.friends)}명 · 바탕화면 놀러오기 {len(self.store.visiting_guests)}/{self.store.max_visiting_guests}"
        )
        hdr.setStyleSheet("font-size: 11px; color: #9AA4B2;")
        self._friends_layout.addWidget(hdr)

        if not self.store.friends:
            empty = QLabel(
                "친구의 공유 주소(Gist URL 또는 ID)를 추가하면 친구의 파티·도감을 구경하고 "
                "대표 포켓몬을 내 바탕화면으로 초대할 수 있어요."
            )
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
        nick = prof.nickname if prof else "불러오는 중…"
        plat_html = ""
        if prof:
            plat_txt = "Windows" if prof.platform == "windows" else "macOS"
            plat_html = f"  <span style='color:#4C9AFF;font-size:10px;'>{plat_txt}</span>"
        top.addWidget(QLabel(f"<b>{nick}</b>{plat_html}"))
        top.addStretch()

        fid = friend.id
        if prof is not None:
            vbtn = QPushButton("돌려보내기" if friend.is_visiting else "놀러오기")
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
                f"도감 {prof.discovered_count}종 · ✨ {prof.shiny_count}종 · 보유 {prof.total_owned}마리"
                + (f"  ({ts})" if ts else "")
            )
            stat.setStyleSheet("font-size: 10px; color: #9AA4B2;")
            vl.addWidget(stat)

            if prof.today_tokens is not None:
                total_part = f" · 누적 {format_tokens(prof.total_tokens)}" if prof.total_tokens is not None else ""
                tlbl = QLabel(f"⚡ 오늘 {format_tokens(prof.today_tokens)}{total_part}")
                tlbl.setStyleSheet("font-size: 10px; color: #F59E0B; font-weight: bold;")
                vl.addWidget(tlbl)

            if prof.roaming:
                cat = PokemonCatalog.shared()
                prow = QHBoxLayout()
                prow.setSpacing(6)
                for idx, rpet in enumerate(prof.roaming[:5]):
                    sp = cat.species(rpet.species_id)
                    if sp is None:
                        continue
                    sform = sp.special_form(rpet.active_form_id) if rpet.active_form_id else None
                    cell = QFrame()
                    cell.setStyleSheet(
                        "background: rgba(20,184,166,0.18); border-radius: 8px;"
                        if (idx == 0 and friend.is_visiting)
                        else "background: rgba(255,255,255,0.05); border-radius: 8px;"
                    )
                    cl = QVBoxLayout(cell)
                    cl.setContentsMargins(4, 4, 4, 4)
                    cl.setSpacing(1)
                    cl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    cl.addWidget(
                        PokemonThumbLabel(
                            sp, rpet.is_shiny, self.sprites, size=38, special_form=sform, animated=True
                        ),
                        alignment=Qt.AlignmentFlag.AlignCenter,
                    )
                    dname = (sform.name_ko if sform else sp.name_ko)
                    nl = QLabel(("✨" if rpet.is_shiny else "") + dname)
                    nl.setStyleSheet("font-size: 9px; font-weight: bold; background: transparent;")
                    nl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    cl.addWidget(nl)
                    gs = GENDER_SYMBOL.get(rpet.gender, "")
                    ll = QLabel(f"{gs} Lv.{rpet.level}".strip())
                    ll.setStyleSheet("font-size: 9px; color: #9AA4B2; background: transparent;")
                    ll.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    cl.addWidget(ll)
                    prow.addWidget(cell)
                prow.addStretch()
                vl.addLayout(prow)
        elif friend.last_error:
            el = QLabel(friend.last_error)
            el.setStyleSheet("font-size: 10px; color: #F59E0B;")
            el.setWordWrap(True)
            vl.addWidget(el)

        return card

    def _render_dex(self) -> None:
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
        seen_part = f" · 미포획 {seen_only_count}" if seen_only_count > 0 else ""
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
                cell.setToolTip("친구 파티에서 본 포켓몬 (미포획)")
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
                label_txt = f"✨{sp.name_ko}" if shiny else sp.name_ko
                nm_style = "font-size: 10px; background: transparent;"
            elif seen_only:
                label_txt = sp.name_ko
                nm_style = "font-size: 10px; color: #9AA4B2; background: transparent;"
            else:
                label_txt = "???"
                nm_style = "font-size: 10px; color: #7C8596; background: transparent;"
            nm = QLabel(label_txt)
            nm.setStyleSheet(nm_style)
            nm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.addWidget(nm)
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
        self._scale_slider.blockSignals(True)
        self._scale_slider.setValue(int(round(s.sprite_scale / 0.25)))
        self._scale_lbl.setText(f"도트 크기: {s.sprite_scale:.2f}x")
        self._scale_slider.blockSignals(False)

        self._speed_slider.blockSignals(True)
        self._speed_slider.setValue(int(round(s.walk_speed / 0.25)))
        self._speed_lbl.setText(f"이동 속도: {s.walk_speed:.2f}x")
        self._speed_slider.blockSignals(False)

        self._max_spin.blockSignals(True)
        self._max_spin.setValue(s.max_roaming_count)
        self._max_spin.blockSignals(False)

        self._pace_combo.blockSignals(True)
        for i in range(self._pace_combo.count()):
            if abs(float(self._pace_combo.itemData(i)) - s.pace_multiplier) < 0.05:
                self._pace_combo.setCurrentIndex(i)
                break
        self._pace_combo.blockSignals(False)

        for chk, val in [
            (self._chk_mouse, s.mouse_reaction_enabled),
            (self._chk_hover, s.show_name_labels_on_hover),
            (self._chk_multi, s.show_across_all_screens),
            (self._chk_top, s.always_on_top),
        ]:
            chk.blockSignals(True)
            chk.setChecked(val)
            chk.blockSignals(False)

        self._cloud_push_btn.setEnabled(not self.store.is_cloud_syncing)
        self._cloud_pull_btn.setEnabled(not self.store.is_cloud_syncing)
        cmsg = self.store.cloud_sync_message or ""
        if not cmsg and self.store.friend_share.last_cloud_sync_at:
            ts = datetime.datetime.fromtimestamp(self.store.friend_share.last_cloud_sync_at).strftime("%H:%M")
            cmsg = f"마지막 동기화 {ts}"
        self._cloud_status_lbl.setText(cmsg)
        self._cloud_status_lbl.setVisible(bool(cmsg))

    def _on_scale_changed(self, val: int) -> None:
        self.store.settings.sprite_scale = val * 0.25
        self._scale_lbl.setText(f"도트 크기: {self.store.settings.sprite_scale:.2f}x")
        self.store.notify_settings_updated()

    def _on_speed_changed(self, val: int) -> None:
        self.store.settings.walk_speed = val * 0.25
        self._speed_lbl.setText(f"이동 속도: {self.store.settings.walk_speed:.2f}x")
        self.store.notify_settings_updated()

    def _on_max_changed(self, val: int) -> None:
        self.store.settings.max_roaming_count = val
        self.store.notify_settings_updated()

    def _on_pace_changed(self, _idx: int) -> None:
        val = self._pace_combo.currentData()
        if val is not None:
            self.store.settings.pace_multiplier = float(val)
            self.store.notify_settings_updated()

    def _set_setting(self, attr: str, value: bool) -> None:
        setattr(self.store.settings, attr, value)
        self.store.notify_settings_updated()


class TrayController:
    def __init__(
        self,
        store: GameStore,
        dashboard: DashboardWindow,
        on_quit,
    ) -> None:
        self.store = store
        self.dashboard = dashboard
        self.tray = QSystemTrayIcon(build_pokeball_icon(64))
        self.tray.setToolTip("PokeRoam")

        menu = QMenu()
        open_act = QAction("대시보드 열기", menu)
        open_act.triggered.connect(self.toggle_dashboard)
        menu.addAction(open_act)

        self.boss_act = QAction("보스 키 (숨기기/보이기)", menu)
        self.boss_act.triggered.connect(self.store.toggle_boss_key)
        menu.addAction(self.boss_act)

        menu.addSeparator()
        quit_act = QAction("종료", menu)
        quit_act.triggered.connect(on_quit)
        menu.addAction(quit_act)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()
        self.update_tooltip()

    def update_tooltip(self) -> None:
        pct = int(self.store.egg.progress * 100.0)
        if self.store.settings.is_hidden_by_boss_key:
            self.tray.setToolTip(f"PokeRoam (숨김 중 · 알 {pct}%)")
        else:
            self.tray.setToolTip(
                f"PokeRoam · 알 {pct}% · 바탕화면 {len(self.store.roaming_pokemon)}마리"
            )

    def _on_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_dashboard()

    def toggle_dashboard(self) -> None:
        if self.dashboard.isVisible():
            self.dashboard.hide()
        else:
            self.dashboard.refresh_ui()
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
