"""The Party tab, laid out like the Pokédex, and the buttons of an owned Pokémon."""
from __future__ import annotations

from itertools import groupby
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .catalog import EVO_ITEM_BY_ID, RELEASE_COIN_REFUND, PokemonCatalog, PokemonSpecies, change_icon, look_name
from .detail_view import CENTER, GRAY, _text, on_click
from .game_state import OWNED_SORTS, GameStore, OwnedPokemon
from .l10n import L
from .sprite_manager import QtSpriteManager
from .tray_ui import PokemonThumbLabel

COLUMNS = 4
NAME_WIDTH = 68  # Four fit next to each other


def is_lead(store: GameStore, pet: OwnedPokemon) -> bool:
    party = store.roaming_pokemon
    return bool(party) and party[0].id == pet.id


def can_send_away(store: GameStore, pet: OwnedPokemon) -> bool:
    return len(store.owned) > 1 and not store.is_on_expedition(pet.id) and not store.is_in_trade(pet.id) and not store.is_fused(pet.id)


def refund(pet: OwnedPokemon, sp: PokemonSpecies) -> int:
    return RELEASE_COIN_REFUND.get(sp.rarity, 30) * (2 if pet.is_shiny else 1)


def sort_title(sort: str) -> str:
    return {"generation": L("세대별", "Generation"), "level": L("레벨순", "Level"), "newest": L("최근순", "Newest")}[sort]


def owned_groups(owned: List[OwnedPokemon], sort: str) -> List[Tuple[Optional[int], List[Tuple[OwnedPokemon, PokemonSpecies]]]]:
    """Sorted lists with their generation, or one without. `owned` itself keeps its order, since the first one that roams is the lead."""
    cat = PokemonCatalog.shared()
    known = [(pet, sp) for pet, sp in ((pet, cat.species(pet.species_id)) for pet in owned) if sp]
    keys = {"generation": lambda p: (p[1].id, -p[0].level), "level": lambda p: (-p[0].level, p[1].id), "newest": lambda p: -p[0].hatched_at}
    known.sort(key=keys[sort])  # Equal ones stay in the order they have in `owned`
    if sort != "generation":
        return [(None, known)]
    known.sort(key=lambda p: p[1].generation)
    return [(generation, list(members)) for generation, members in groupby(known, key=lambda p: p[1].generation)]


def sort_row(store: GameStore) -> QWidget:
    bar = QWidget()
    row = QHBoxLayout(bar)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(5)

    def choose(sort: str) -> None:
        store.settings.owned_sort = sort
        store.notify_settings_updated()

    for sort in OWNED_SORTS:
        on = store.settings.owned_sort == sort
        row.addWidget(_small(sort_title(sort), "#2E64B5" if on else "rgba(255,255,255,0.10)", "#FFFFFF" if on else "#ECEFF4",
                             lambda chosen=sort: choose(chosen)))
    row.addStretch()
    return bar


def _group_header(generation: int, count: int) -> QWidget:
    header = QWidget()
    row = QHBoxLayout(header)
    row.setContentsMargins(2, 4, 2, 0)
    row.setSpacing(5)
    row.addWidget(_text(L(f"{generation}세대", f"Gen {generation}"), 11, bold=True))
    row.addWidget(_text(L(f"{count}마리", str(count)), 11, GRAY))
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background: rgba(255,255,255,0.14); border: none;")
    row.addWidget(line, 1)
    return header


def owned_grid(store: GameStore, sprites: QtSpriteManager, open_page: Callable[[int, str], None]) -> QWidget:
    page = QWidget()
    grid = QGridLayout(page)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(6)
    for i in range(COLUMNS):
        grid.setColumnStretch(i, 1)
        grid.setColumnMinimumWidth(i, NAME_WIDTH + 8)
    line = 0
    for generation, members in owned_groups(store.owned, store.settings.owned_sort):
        if generation is not None:
            grid.addWidget(_group_header(generation, len(members)), line, 0, 1, COLUMNS)
            line += 1
        for i, (pet, sp) in enumerate(members):
            grid.addWidget(_cell(store, sprites, pet, sp, open_page), line + i // COLUMNS, i % COLUMNS)
        line += -(-len(members) // COLUMNS)
    return page


def _cell(store: GameStore, sprites: QtSpriteManager, pet: OwnedPokemon, sp: PokemonSpecies,
          open_page: Callable[[int, str], None]) -> QFrame:
    """A click opens the page with all the buttons."""
    cell = QFrame()
    cell.setObjectName("ownedPet")
    shade = "rgba(76,154,255,0.16)" if pet.is_roaming else "rgba(255,255,255,0.05)"
    cell.setStyleSheet(f"QFrame#ownedPet {{ background: {shade}; border-radius: 8px; }} QLabel {{ background: transparent; }}")
    box = QVBoxLayout(cell)
    box.setContentsMargins(4, 5, 4, 6)
    box.setSpacing(2)

    top = QGridLayout()
    top.addWidget(PokemonThumbLabel(sp, pet.is_shiny, sprites, size=44, special_form=pet.active_special_form, animated=True,
                                    still=not pet.is_roaming), 0, 0, CENTER)
    corner = Qt.AlignmentFlag.AlignTop
    if is_lead(store, pet):
        top.addWidget(_text("👑", 10), 0, 0, corner | Qt.AlignmentFlag.AlignLeft)
    if store.is_in_trade(pet.id):
        top.addWidget(_text("🔁", 10), 0, 0, corner | Qt.AlignmentFlag.AlignRight)
    elif can_evolve_now(store, pet, sp):
        mark = _text("▲", 11, "#FACC15", bold=True)
        mark.setToolTip(L("지금 진화할 수 있어요", "Ready to evolve"))
        top.addWidget(mark, 0, 0, corner | Qt.AlignmentFlag.AlignRight)
    box.addLayout(top)

    name = _text(("✨" if pet.is_shiny else "") + pet.display_name, 10, bold=True)
    name.ensurePolished()  # for the right font
    full = name.text()
    name.setText(name.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, NAME_WIDTH))
    cell.setToolTip(full)
    for label in (name, _text(f"{pet.gender_symbol} Lv.{pet.level}".strip(), 9, GRAY)):
        label.setAlignment(CENTER)
        box.addWidget(label)
    box.addWidget(roam_widget(store, pet), alignment=CENTER)
    on_click(cell, lambda: open_page(pet.species_id, pet.id))
    return cell


def roam_widget(store: GameStore, pet: OwnedPokemon) -> QWidget:
    """Sends a Pokémon to the desktop or lets it rest."""
    if store.is_away(pet.id):
        away = QLabel(L("탐험 중", "Away") if store.is_on_expedition(pet.id) else L("합체 중", "Fused"))
        away.setStyleSheet(
            "font-size: 10px; font-weight: bold; padding: 3px 7px; border-radius: 6px; "
            "background: rgba(20,184,166,0.22); color: #5EEAD4;"
        )
        return away
    button = QPushButton(L("쉬기", "Rest") if pet.is_roaming else L("출동", "Roam"))
    button.setFixedWidth(52)
    button.setStyleSheet("font-size: 11px; padding: 4px 2px;" + ("" if pet.is_roaming else " background-color: #2E64B5; font-weight: bold;"))
    button.clicked.connect(lambda: store.toggle_roaming(pet.id))
    return button


def trade_note(store: GameStore, pet: OwnedPokemon) -> Optional[QLabel]:
    trade = next((t for t in store.open_trades if t.pet.id == pet.id), None)
    if trade is None:
        return None
    return _text(L(f"🔁 {trade.friend_name}님과 교환 중이에요. 끝날 때까지 이대로 있어요.",
                   f"🔁 In a trade with {trade.friend_name}. It stays as it is until then."), 10, "#A5B4FC")


def fused_row(store: GameStore, pet: OwnedPokemon) -> Optional[QHBoxLayout]:
    """On the page of a Pokémon that is part of another one."""
    host = store.fused_host(pet.id)
    if host is None:
        return None
    name = PokemonCatalog.shared().species(host.species_id).display_name
    row = QHBoxLayout()
    row.setSpacing(6)
    row.addWidget(_text(L(f"🧬 {name}와 합체 중이에요. 풀면 그대로 돌아와요.", f"🧬 Fused with {name}. It comes back unchanged."), 10, "#A5B4FC"))
    if store.can_separate(host):
        row.addWidget(_fusion_button(L("합체 풀기", "Separate"), lambda: store.separate(host.id)))
    row.addStretch()
    return row


def _fusion_button(text: str, action: Callable[[], None]) -> QPushButton:
    button = QPushButton()
    button.setStyleSheet("font-size: 10px; padding: 3px 7px; background: rgba(99,102,241,0.28); color: #C7D2FE;")
    button.ensurePolished()
    shown = button.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 290)  # One line of the page
    button.setText(shown)
    if shown != text:
        button.setToolTip(text)
    button.clicked.connect(lambda _checked=False: action())
    return button


def _fusion_buttons(store: GameStore, pet: OwnedPokemon, sp: PokemonSpecies) -> List[QPushButton]:
    buttons = []
    for form, partner in store.fusions(pet):
        who, look = f"{partner.display_name} Lv.{partner.level}", form.display_name(sp)
        buttons.append(_fusion_button(L(f"🧬 합체: {who} → {look}", f"🧬 Fuse: {who} → {look}"),
                                      lambda fid=form.form_id: store.fuse(pet.id, fid)))
    change = store.ultra_change(pet)
    if change:
        buttons.append(_fusion_button(f"🧬 → {change.display_name(sp)}", lambda: store.change_ultra(pet.id)))
    if store.can_separate(pet):
        buttons.append(_fusion_button(L("합체 풀기", "Separate"), lambda: store.separate(pet.id)))
    for item, form in store.form_changes(pet):
        buttons.append(_fusion_button(f"{change_icon(item.item_id)} → {look_name(item, form, sp)}", lambda key=item.item_id: store.change_form(pet.id, key)))
    return buttons


def _ready_evolution(store: GameStore, pet: OwnedPokemon):
    return store.ready_auto_evolution(pet) if store.settings.manual_hatch_and_evo else None


def _usable_item_evolutions(store: GameStore, pet: OwnedPokemon, sp: PokemonSpecies) -> list:
    return [evo for evo in sp.eligible_item_evolutions(pet.gender or "genderless")
            if evo.item_id in EVO_ITEM_BY_ID and store.inventory.count(evo.item_id) > 0]


def can_evolve_now(store: GameStore, pet: OwnedPokemon, sp: PokemonSpecies) -> bool:
    return bool(_ready_evolution(store, pet) or _usable_item_evolutions(store, pet, sp) or (sp.id == 999 and store.coins >= 999))


def action_buttons(store: GameStore, pet: OwnedPokemon, sp: PokemonSpecies) -> List[QPushButton]:
    """Evolutions, items and forms. Only what works right now is listed."""
    pid = pet.id
    buttons: List[QPushButton] = []
    ready_auto_evo = _ready_evolution(store, pet)
    usable_item_evos = _usable_item_evolutions(store, pet, sp)
    visible_special_forms = [
        form
        for form in sp.special_forms
        if form.is_power_up and (
            form.form_id in pet.unlocked_form_ids
            or (store.inventory.mega_stones > 0 if form.kind == "mega" else store.inventory.max_soups > 0)
        )
    ]
    can_evolve_gimmighoul = sp.id == 999 and store.coins >= 999
    can_equip_everstone = (
        sp.has_any_evolution(pet.gender or "genderless")
        and not pet.is_holding_everstone
        and store.inventory.everstones > 0
    )
    cat = PokemonCatalog.shared()
    if ready_auto_evo is not None:
        tsp = cat.species(ready_auto_evo.to_id)
        tname = tsp.display_name if tsp else ""
        mbtn = QPushButton(L(f"✨ 진화! (→ {tname})", f"✨ Evolve! (→ {tname})"))
        mbtn.setStyleSheet(
            "font-size: 10px; font-weight: bold; padding: 3px 8px; background: rgba(245,158,11,0.28); color: #F59E0B;"
        )
        mbtn.clicked.connect(lambda _c=False, p=pid: store.trigger_manual_evolution(p))
        buttons.append(mbtn)
    for evo in usable_item_evos:
        item_def = EVO_ITEM_BY_ID[evo.item_id]
        target_sp = cat.species(evo.to_id)
        if target_sp is None:
            continue
        qty = store.inventory.count(evo.item_id)
        evbtn = QPushButton(f"{item_def.display_name} → {target_sp.display_name}")
        evbtn.setToolTip(L(
            f"클릭해서 {target_sp.name_ko}(으)로 진화 (보유 {qty}개)",
            f"Click to evolve into {target_sp.name_en} (Owned: {qty})",
        ))
        evbtn.setStyleSheet(
            "font-size: 10px; padding: 3px 7px; background: rgba(20,184,166,0.25); color: #5EEAD4;"
        )
        evbtn.clicked.connect(lambda _c=False, p=pid, e=evo: store.use_evo_item(p, e))
        buttons.append(evbtn)

    if pet.is_holding_everstone or can_equip_everstone:
        ebtn = QPushButton(L("진화 잠금 해제", "Remove Everstone") if pet.is_holding_everstone else L("변함없는돌 장착", "Give Everstone"))
        ebtn.setStyleSheet(
            "font-size: 10px; padding: 3px 7px; background: rgba(245,158,11,0.24); color: #F59E0B;"
            if pet.is_holding_everstone
            else "font-size: 10px; padding: 3px 7px;"
        )
        ebtn.clicked.connect(lambda: store.toggle_everstone(pid))
        buttons.append(ebtn)

    if store.inventory.rare_candies > 0 and not pet.is_mastered:
        cbtn = QPushButton(L("🍬 사탕 +5Lv", "🍬 Candy +5Lv"))
        cbtn.setStyleSheet(
            "font-size: 10px; padding: 3px 7px; background: rgba(76,154,255,0.22); color: #7CC0FF;"
        )
        cbtn.clicked.connect(lambda: store.use_rare_candy(pid))
        buttons.append(cbtn)

    if can_evolve_gimmighoul:
        gbtn = QPushButton(L("🪙999 타부자고 진화", "🪙999 → Gholdengo"))
        gbtn.setStyleSheet(
            "font-size: 10px; padding: 3px 7px; background: rgba(245,158,11,0.24); color: #F59E0B;"
        )
        gbtn.clicked.connect(lambda: store.evolve_gimmighoul_with_999_coins(pid))
        buttons.append(gbtn)

    buttons += _fusion_buttons(store, pet, sp)

    active = pet.active_special_form
    if pet.unlocked_form_ids and pet.active_form_id is not None and pet.fused_partner_id is None and not (active and active.kind == "change"):
        nbtn = QPushButton(L("일반 폼", "Base Form"))
        nbtn.setStyleSheet("font-size: 10px; padding: 3px 7px;")
        nbtn.clicked.connect(lambda: store.set_active_form(pid, None))
        buttons.append(nbtn)

    for form in visible_special_forms:
        unlocked = form.form_id in pet.unlocked_form_ids
        is_active = pet.active_form_id == form.form_id
        icon = form.icon
        flbl = form.display_name(sp)
        label = (
            (L(f"{icon} {flbl} 적용중", f"{icon} {flbl} Active") if is_active else f"{icon} {flbl}")
            if unlocked
            else L(f"{icon} {flbl} 해금", f"{icon} Unlock {flbl}")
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
            fbtn.clicked.connect(lambda _c=False, p=pid, fid=next_fid: store.set_active_form(p, fid))
        else:
            fbtn.clicked.connect(lambda _c=False, p=pid, fm=form: store.unlock_special_form(p, fm))
        buttons.append(fbtn)
    return buttons


def care_card(store: GameStore, pet: OwnedPokemon, sp: PokemonSpecies, asks: bool, ask: Callable[[bool], None],
              sent_away: Callable[[], None]) -> QFrame:
    """Everything I can do with an owned Pokémon, on top of its page."""
    card = QFrame()
    card.setObjectName("card")
    box = QVBoxLayout(card)
    box.setContentsMargins(12, 10, 12, 11)
    box.setSpacing(7)
    line = QHBoxLayout()
    line.setSpacing(6)
    line.addWidget(roam_widget(store, pet))
    if is_lead(store, pet):
        line.addWidget(_text(L("👑 대표", "👑 Lead"), 11, "#F59E0B", bold=True))
    elif not store.is_away(pet.id):
        line.addWidget(_small(L("👑 대표로 지정", "👑 Set as Lead"), "rgba(245,158,11,0.24)", "#F59E0B", lambda: store.set_lead_pokemon(pet.id)))
    line.addStretch()
    box.addLayout(line)
    if can_send_away(store, pet):
        coins = refund(pet, sp)
        if asks:
            question = _text(L(f"박사님께 보낼까요? 돌아오지 않아요. (+{coins}코인)", f"Send to Professor? It won't come back. (+{coins} Coins)"), 10, "#F59E0B")
            question.setWordWrap(True)
            confirm = QHBoxLayout()
            confirm.setSpacing(6)
            confirm.addWidget(question, 1)
            confirm.addWidget(_small(L("취소", "Cancel"), "rgba(255,255,255,0.10)", "#ECEFF4", lambda: ask(False)))
            confirm.addWidget(_small(L("보내기", "Confirm"), "rgba(239,68,68,0.26)", "#FCA5A5",
                                     lambda: sent_away() if store.send_to_professor(pet.id) is not None else None))
            box.addLayout(confirm)
        else:
            line.addWidget(_small(L(f"박사님께 보내기 (+{coins} 코인)", f"Send to Professor (+{coins})"), "transparent", GRAY, lambda: ask(True)))
    note = trade_note(store, pet)
    fused = fused_row(store, pet)
    if note:
        box.addWidget(note)
    elif fused:
        box.addLayout(fused)
    else:
        for row in button_lines(action_buttons(store, pet, sp), width=330):
            box.addLayout(row)
    return card


def _small(text: str, background: str, color: str, action: Callable[[], None]) -> QPushButton:
    button = QPushButton(text)
    button.setStyleSheet(f"font-size: 10px; font-weight: bold; padding: 3px 8px; background: {background}; color: {color};")
    button.clicked.connect(lambda _checked=False: action())
    return button


def button_lines(buttons: List[QPushButton], width: int) -> List[QHBoxLayout]:
    """Puts buttons next to each other and starts a new line when there is no more room."""
    lines: List[QHBoxLayout] = []
    used = width
    for button in buttons:
        button.ensurePolished()
        need = button.sizeHint().width() + 5
        if used + need > width:
            lines.append(QHBoxLayout())
            lines[-1].setSpacing(5)
            used = 0
        lines[-1].addWidget(button)
        used += need
    for line in lines:
        line.addStretch()
    return lines
