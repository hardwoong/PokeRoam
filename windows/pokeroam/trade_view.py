"""What trades look like: the cards on top of the friends, the button on a friend's Pokémon, and the page to pick mine."""
from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .catalog import PokemonCatalog
from .detail_view import CENTER, GRAY, _text, on_click
from .friend_box import COLUMNS, pet_cell
from .friend_sync import FriendEntry, FriendRoamingPet
from .game_state import GameStore, OwnedPokemon
from .l10n import L
from .sprite_manager import QtSpriteManager
from .trades import ACCEPTING, CANCELLING, EVOLVES_WHEN_TRADED, SENDING, WAITING, PokemonTrade, TradeOffer, looks

TINT = "#A5B4FC"


def _note(text: str) -> QWidget:
    label = _text(text, 10, GRAY)
    label.setWordWrap(True)
    return label


def _button(text: str, action: Callable[[], None], is_main: bool = False) -> QPushButton:
    button = QPushButton(text)
    colors = f"background: rgba(99,102,241,0.30); color: {TINT};" if is_main else "background: rgba(255,255,255,0.08); color: #ECEFF4;"
    button.setStyleSheet(f"font-size: 11px; padding: 6px; font-weight: bold; {colors}")
    button.clicked.connect(lambda _checked=False: action())
    return button


def _everstone_note() -> str:
    return L("지니고 있는 변함없는돌도 함께 가요.", "The Everstone it holds goes with it.")


def swap_row(give: FriendRoamingPet, get: FriendRoamingPet, sprites: QtSpriteManager) -> QWidget:
    """Two Pokémon and the arrows between them."""
    row = QWidget()
    row.setObjectName("swap")
    row.setStyleSheet("QWidget#swap { background: transparent; }")
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(10)
    lay.addStretch()
    for i, (title, pet) in enumerate(((L("보내는 포켓몬", "You give"), give), (L("받는 포켓몬", "You get"), get))):
        if i:
            lay.addWidget(_text("⇄", 18, TINT, bold=True))
        side = QVBoxLayout()
        side.setSpacing(3)
        side.addWidget(_text(title, 10, GRAY), alignment=CENTER)
        cell = pet_cell(pet, sprites, still=True)
        if cell:
            cell.setFixedWidth(118)
            side.addWidget(cell)
        lay.addLayout(side)
    lay.addStretch()
    return row


def _card(title: str) -> tuple:
    card = QFrame()
    card.setObjectName("trade")
    card.setStyleSheet("QFrame#trade { background: rgba(99,102,241,0.14); border-radius: 10px; }")
    card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    lay = QVBoxLayout(card)
    lay.setContentsMargins(10, 8, 10, 10)
    lay.setSpacing(7)
    lay.addWidget(_text(title, 12, bold=True))
    return card, lay


class TradeCards:
    """On top of the friends: what they ask for, and what I am waiting for."""

    def __init__(self, store: GameStore, sprites: QtSpriteManager, on_change: Callable[[], None]) -> None:
        self.store, self.sprites, self.on_change = store, sprites, on_change
        self.asking: Optional[str] = None  # The offer whose yes has to be pressed once more

    def cards(self) -> List[QFrame]:
        return [self._offer(o) for o in self.store.trade_offers] + [self._open(t) for t in self.store.open_trades]

    def _ask(self, offer_id: Optional[str]) -> None:
        self.asking = offer_id
        self.on_change()

    def _accept(self, offer: TradeOffer) -> None:
        self.asking = None
        self.store.accept_trade(offer)

    def _offer(self, offer: TradeOffer) -> QFrame:
        name, mine = self.store.friend_name(offer.friend_code), self.store.pet_for(offer)
        card, lay = _card(L(f"🔁 {name}님의 교환 신청", f"🔁 {name} wants to trade"))
        lay.addWidget(swap_row(looks(mine) if mine else offer.want, looks(offer.give), self.sprites))
        buttons = QHBoxLayout()
        if mine is None:
            lay.addWidget(_note(L("이 포켓몬이 지금은 없거나, 탐험이나 다른 교환 중이에요.",
                                  "You don't have this Pokémon right now, or it is exploring or in another trade.")))
            buttons.addWidget(_button(L("거절", "Decline"), lambda: self.store.decline_trade(offer)))
        elif self.asking == offer.id:
            lay.addWidget(_note(L("교환하면 되돌릴 수 없어요.", "A trade cannot be undone.")
                                + (" " + _everstone_note() if mine.is_holding_everstone else "")))
            buttons.addWidget(_button(L("취소", "Back"), lambda: self._ask(None)))
            buttons.addWidget(_button(L("네, 교환할게요", "Yes, trade"), lambda: self._accept(offer), True))
        else:
            buttons.addWidget(_button(L("거절", "Decline"), lambda: self.store.decline_trade(offer)))
            buttons.addWidget(_button(L("교환하기", "Trade"), lambda: self._ask(offer.id), True))
        lay.addLayout(buttons)
        return card

    def _open(self, trade: PokemonTrade) -> QFrame:
        name = trade.friend_name
        card, lay = _card({
            SENDING: L(f"🔁 {name}님에게 신청하는 중", f"🔁 Asking {name}"),
            CANCELLING: L("🔁 신청을 취소하는 중", "🔁 Cancelling your offer"),
            ACCEPTING: L(f"🔁 {name}님과 교환하는 중", f"🔁 Trading with {name}"),
        }.get(trade.step, L(f"🔁 {name}님의 답을 기다려요", f"🔁 Waiting for {name}")))
        lay.addWidget(swap_row(looks(trade.pet), trade.wanted, self.sprites))
        if trade.step == WAITING:
            lay.addWidget(_note(L(f"{name}님도 나를 친구로 등록해야 신청이 보여요. 7일 동안 답이 없으면 끝나요.",
                                  f"{name} sees it if you are on their friends list too. It ends after 7 days without an answer.")))
        else:
            lay.addWidget(_note(L("서버의 답을 기다려요. 연결이 끊겨도 자동으로 이어져요.",
                                  "Waiting for the server. It goes on by itself after a lost connection.")))
        if trade.step in (WAITING, SENDING):
            lay.addWidget(_button(L("신청 취소", "Cancel offer"), lambda: self.store.cancel_trade(trade.id)))
        return card


def request_widget(store: GameStore, friend: FriendEntry, want: FriendRoamingPet, on_ask: Callable[[], None]) -> QWidget:
    """On the page of a friend's Pokémon."""
    if not store.friend_share.sharing_enabled:
        return _note("🔁 " + L("친구 탭에서 내 프로필 공유를 시작하면 교환할 수 있어요.", "Start sharing your profile on the Friends tab to trade."))
    if not friend.friend_code or not friend.cached_profile or not friend.cached_profile.can_trade:
        return _note("🔁 " + L("친구가 앱을 새 버전으로 업데이트하면 교환할 수 있어요.", "You can trade once your friend has the new version."))
    species = PokemonCatalog.shared().species(want.species_id)
    form = species.special_form(want.active_form_id) if species and want.active_form_id else None
    if form and form.kind == "fusion":
        return _note("🔁 " + L("합체한 포켓몬은 교환할 수 없어요.", "Fused Pokémon cannot be traded."))
    return _button(L("🔁 내 포켓몬과 교환 신청", "🔁 Ask for a trade"), on_ask, True)


class TradePickPage(QWidget):
    """Everything I can give for one of a friend's Pokémon."""

    def __init__(self, store: GameStore, sprites: QtSpriteManager, on_change: Callable[[], None], on_sent: Callable[[], None]) -> None:
        super().__init__()
        self.store, self.sprites, self.on_change, self.on_sent = store, sprites, on_change, on_sent
        self.friend_id: Optional[str] = None
        self.want: Optional[FriendRoamingPet] = None
        self.pet_id: Optional[str] = None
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
        root.addWidget(self.scroll, 1)
        self._bottom = QVBoxLayout()
        root.addLayout(self._bottom)
        self._offer: Optional[QWidget] = None

    @property
    def is_open(self) -> bool:
        return self.want is not None and any(f.id == self.friend_id for f in self.store.friends)

    def open(self, friend_id: str, want: FriendRoamingPet) -> None:
        self.friend_id, self.want, self.pet_id, self._shown = friend_id, want, None, None
        self.on_change()

    def back(self) -> None:
        self.want = None
        self.on_change()

    def _pick(self, pet_id: str) -> None:
        self.pet_id = pet_id
        self.on_change()

    def _send(self) -> None:
        self.store.offer_trade(self.pet_id, self.want, self.friend_id)
        self.want = None
        self.on_sent()

    def refresh(self) -> None:
        """Rebuilds the page only when it changed, so the list keeps its place."""
        pets = sorted(self.store.tradable_pokemon, key=lambda p: (-p.level, p.species_id))
        state = (self.friend_id, self.want, self.pet_id, [(p.id, looks(p), p.is_holding_everstone) for p in pets], L("ko", "en"))
        if state == self._shown:
            return
        position = self.scroll.verticalScrollBar().value() if self._shown else 0
        self._shown = state
        self.back_btn.setText(L("‹ 뒤로", "‹ Back"))
        self.title.setText(L("누구를 보낼까요?", "Which one will you give?"))
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 4, 0)
        grid = QGridLayout()
        grid.setSpacing(6)
        for i in range(COLUMNS):
            grid.setColumnStretch(i, 1)
            grid.setColumnMinimumWidth(i, 84)
        for i, pet in enumerate(pets):
            cell = pet_cell(looks(pet), self.sprites, still=True, highlighted=pet.id == self.pet_id)
            if cell:
                on_click(cell, lambda p=pet.id: self._pick(p))
                grid.addWidget(cell, i // COLUMNS, i % COLUMNS)
        lay.addLayout(grid)
        if not pets:
            lay.addWidget(_note(L("지금 보낼 수 있는 포켓몬이 없어요. 탐험이나 다른 교환이 끝나면 다시 와 주세요.",
                                  "None of your Pokémon is free. Come back after the exploration or the other trade.")))
        lay.addStretch()
        self.scroll.setWidget(page)
        page.adjustSize()
        self._show_offer(next((p for p in pets if p.id == self.pet_id), None))
        self.scroll.verticalScrollBar().setValue(position)

    def _show_offer(self, chosen: Optional[OwnedPokemon]) -> None:
        if self._offer:
            self._bottom.removeWidget(self._offer)
            self._offer.deleteLater()
        self._offer = QWidget()
        lay = QVBoxLayout(self._offer)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)
        if chosen is None:
            lay.addWidget(_note(L("보낼 포켓몬을 골라 주세요. 친구가 수락하면 서로 바뀌어요.",
                                  "Pick the one to give. The two change places when your friend says yes.")))
        else:
            lay.addWidget(swap_row(looks(chosen), self.want, self.sprites))
            lay.addWidget(_note(L("친구가 답할 때까지 이 포켓몬은 진화하거나 박사님께 보낼 수 없어요. 신청은 언제든 취소할 수 있어요.",
                                  "Until your friend answers, it cannot evolve or be sent away. You can cancel at any time.")))
            if self.want.species_id in EVOLVES_WHEN_TRADED:
                lay.addWidget(_note(L("받는 포켓몬은 교환되면 진화해요. 변함없는돌을 지니고 있으면 그대로예요.",
                                      "The one you get evolves when traded, unless it holds an Everstone.")))
            if chosen.is_holding_everstone:
                lay.addWidget(_note(_everstone_note()))
            lay.addWidget(_button(L("이대로 교환 신청", "Send this offer"), self._send, True))
        self._bottom.addWidget(self._offer)
