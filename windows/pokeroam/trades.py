"""Trades between friends. PokemonTrade.swift follows the same rules, and both talk to the same server.

A trade is saved from my request or my yes until both sides have it. A closed app or a lost connection only delays it:
my Pokémon stays here, locked, until the server says how the trade ended."""
from __future__ import annotations

import copy
import math
import threading
import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Generator, List, Optional

from .catalog import PokemonCatalog
from .friend_sync import FriendRoamingPet
from .l10n import L
from .living_desktop import NATURE_BY_ID

if TYPE_CHECKING:
    from .game_state import OwnedPokemon

# These evolve in the original games just by being traded: Kadabra, Machoke, Graveler, Haunter, Boldore, Gurdurr,
# Phantump, Pumpkaboo. Those that also have to hold an item still need the Linking Cord.
EVOLVES_WHEN_TRADED = frozenset({64, 67, 75, 93, 525, 533, 708, 710})

SENDING = "sending"  # My request is on its way
WAITING = "waiting"  # The friend decides
CANCELLING = "cancelling"  # I take my request back. The friend may have been faster
ACCEPTING = "accepting"  # My yes is on its way
DONE = "done"  # Over. The server still has to hear that I know
_ACTION = {SENDING: "offer", CANCELLING: "cancel", ACCEPTING: "accept", DONE: "done"}


@dataclass
class PokemonTrade:
    id: str
    friend_code: str
    friend_name: str
    # The profile the trade was made under. A cloud save may bring another one meanwhile.
    code: str
    secret: str
    pet: "OwnedPokemon"  # Mine, as the friend gets it
    wanted: FriendRoamingPet
    step: str

    def to_dict(self) -> dict:
        return {
            "id": self.id, "friendCode": self.friend_code, "friendName": self.friend_name, "code": self.code,
            "secret": self.secret, "pet": self.pet.to_dict(), "wanted": self.wanted.to_dict(), "step": self.step,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PokemonTrade":
        from .game_state import OwnedPokemon
        return cls(str(d["id"]), str(d["friendCode"]), str(d["friendName"]), str(d["code"]), str(d["secret"]),
                   OwnedPokemon.from_dict(d["pet"]), FriendRoamingPet.from_dict(d["wanted"]), str(d["step"]))


@dataclass
class TradeOffer:
    """A friend asks for one of my Pokémon."""
    id: str
    friend_code: str
    give: "OwnedPokemon"
    want: FriendRoamingPet


def looks(pet: "OwnedPokemon") -> FriendRoamingPet:
    return FriendRoamingPet(pet.species_id, pet.level, pet.gender or "genderless", pet.is_shiny, pet.active_form_id)


def fits(pet: "OwnedPokemon", want: FriendRoamingPet) -> bool:
    """Whether this is what a friend asked for. It may have grown since they saw it."""
    return (pet.species_id == want.species_id and pet.is_shiny == want.is_shiny and pet.gender == want.gender
            and pet.level >= want.level and (not want.active_form_id or want.active_form_id in pet.unlocked_form_ids))


def sent_dict(pet: "OwnedPokemon") -> dict:
    """Everything the friend's app needs to keep raising it. `level` is what the server checks."""
    return {**pet.to_dict(), "level": pet.level}


def _read_pet(d: object) -> Optional["OwnedPokemon"]:
    from .game_state import OwnedPokemon
    try:
        return OwnedPokemon.from_dict(d)
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        return None


def _refusal(reason: str, was_accepting: bool) -> str:
    if reason == "too_many":
        return L("교환 신청은 한 번에 5개까지예요. 기다리는 신청을 취소하고 다시 해 주세요.", "You can have 5 open trade offers. Cancel one and try again.")
    if reason == "friend_busy":
        return L("친구에게 온 신청이 너무 많아요. 나중에 다시 해 주세요.", "Your friend has too many offers right now. Try again later.")
    if reason == "auth":
        return L("내 프로필이 아직 서버에 없어요. '지금 갱신'을 누르고 다시 해 주세요.", "Your profile is not on the server yet. Press Sync Now and try again.")
    if was_accepting:
        return L("친구가 신청을 취소했거나 기간이 지나서 교환하지 못했어요.", "Your friend cancelled the offer or it has expired.")
    return L("교환을 신청하지 못했어요.", "Your trade offer could not be sent.")


class TradeMixin:
    """The part of GameStore that trades."""

    def _init_trades(self) -> None:
        self.trades: List[PokemonTrade] = []
        self.trade_offers: List[TradeOffer] = []  # What friends ask me for right now. Not saved, the server keeps it.
        self.has_new_trade_offer = False
        self.is_trading = False
        self._trades_queued = False
        self._last_trade_sync = 0.0
        self._seen_offer_ids: set = set()

    def _load_trades(self, saved: object) -> None:
        for d in saved if isinstance(saved, list) else []:
            try:
                self.trades.append(PokemonTrade.from_dict(d))
            except (AttributeError, KeyError, TypeError, ValueError):
                continue  # Never costs the whole save

    def is_in_trade(self, pet_id: str) -> bool:
        """A Pokémon promised to a friend stays as it is until the trade is over."""
        return any(t.step != DONE and t.pet.id == pet_id for t in self.trades)

    @property
    def open_trades(self) -> List[PokemonTrade]:
        return [t for t in self.trades if t.step != DONE]

    @property
    def tradable_pokemon(self) -> List["OwnedPokemon"]:
        return [p for p in self.owned if not self.is_in_trade(p.id) and not self.is_on_expedition(p.id) and not self.is_fused(p.id)]

    def pet_for(self, offer: TradeOffer) -> Optional["OwnedPokemon"]:
        """The one I would give: the lowest level that fits."""
        return min((p for p in self.tradable_pokemon if fits(p, offer.want)), key=lambda p: p.level, default=None)

    def friend_name(self, code: str) -> str:
        friend = next((f for f in self.friends if f.friend_code == code and f.cached_profile), None)
        return friend.cached_profile.nickname if friend else code

    def _trade(self, trade_id: str) -> Optional[PokemonTrade]:
        return next((t for t in self.trades if t.id == trade_id), None)

    # MARK: What the user presses

    def offer_trade(self, pet_id: str, wanted: FriendRoamingPet, friend_id: str) -> None:
        friend = next((f for f in self.friends if f.id == friend_id), None)
        if not self.friend_share.sharing_enabled or friend is None or not friend.friend_code:
            return
        self.friend_status_message = L("교환을 신청하는 중…", "Sending your trade offer…")
        self._begin_trade(pet_id, friend.friend_code, str(uuid.uuid4()), wanted, SENDING)

    def accept_trade(self, offer: TradeOffer) -> None:
        pet = self.pet_for(offer)
        if pet is None:
            return
        self.trade_offers = [o for o in self.trade_offers if o.id != offer.id]
        self.friend_status_message = L("교환하는 중…", "Trading…")
        self._begin_trade(pet.id, offer.friend_code, offer.id, looks(offer.give), ACCEPTING)

    def decline_trade(self, offer: TradeOffer) -> None:
        self.trade_offers = [o for o in self.trade_offers if o.id != offer.id]
        code, secret = self.friend_share.friend_code, self.friend_share.device_secret

        def steps() -> Generator:
            yield lambda: self.friend_sync.change_trade(offer.id, "decline", code, secret, {})
            self.sync_trades()

        self._drive_trades(steps())
        self._emit_state_changed()

    def cancel_trade(self, trade_id: str) -> None:
        trade = self._trade(trade_id)
        if trade is None or trade.step not in (SENDING, WAITING):
            return
        trade.step = CANCELLING
        self.save_now()
        self.sync_trades()
        self._emit_state_changed()

    def _begin_trade(self, pet_id: str, friend_code: str, trade_id: str, wanted: FriendRoamingPet, step: str) -> None:
        pet = next((p for p in self.tradable_pokemon if p.id == pet_id), None)
        if pet is None:
            return
        self.trades.append(PokemonTrade(
            trade_id, friend_code, self.friend_name(friend_code), self.friend_share.friend_code,
            self.friend_share.device_secret, copy.deepcopy(pet), wanted, step))
        self.save_now()  # Before the server hears of it
        self.sync_trades()
        self._emit_state_changed()

    # MARK: Server

    def refresh_trades_if_stale(self) -> None:
        if time.monotonic() - self._last_trade_sync >= 15:
            self.sync_trades()

    def sync_trades(self) -> None:
        """Runs at launch, every 10 minutes, on the open Friends tab and after every choice. One round at a time."""
        if self.is_trading:
            self._trades_queued = True
            return
        if not self.friend_share.sharing_enabled and not self.trades:
            self.trade_offers = []
            return
        self.is_trading = True
        self._last_trade_sync = time.monotonic()

        def steps() -> Generator:
            try:
                while True:
                    self._trades_queued = False
                    yield from self._run_trades()
                    if not self._trades_queued:
                        break
            finally:
                self.is_trading = False
            self._emit_state_changed()

        self._drive_trades(steps())

    def _drive_trades(self, steps: Generator, answer: object = None) -> None:
        """`steps` runs on the main thread and yields its requests, which run on another one. No answer comes back as None."""
        try:
            request: Callable[[], object] = steps.send(answer)
        except StopIteration:
            return

        def worker() -> None:
            try:
                result = request()
            except Exception:
                result = None
            self.main_thread_invoke(lambda: self._drive_trades(steps, result))

        threading.Thread(target=worker, daemon=True, name="pokeroam-trade").start()

    def _run_trades(self) -> Generator:
        for trade_id in [t.id for t in self.trades]:
            yield from self._advance_trade(trade_id)
        profiles = {t.code: t.secret for t in self.trades if t.step == WAITING}
        if self.friend_share.sharing_enabled:
            profiles[self.friend_share.friend_code] = self.friend_share.device_secret
        else:
            self.trade_offers = []
        for code, secret in profiles.items():
            answer = yield lambda c=code, s=secret: self.friend_sync.fetch_trades(c, s)
            if not isinstance(answer, dict) or not isinstance(answer.get("sent"), list) or not isinstance(answer.get("received"), list):
                continue
            for sent in answer["sent"]:
                if isinstance(sent, dict):
                    self._settle_trade(sent)
            if code == self.friend_share.friend_code and self.friend_share.sharing_enabled:
                self._show_offers(answer["received"])
        for trade_id in [t.id for t in self.trades if t.step == DONE]:
            yield from self._advance_trade(trade_id)

    def _advance_trade(self, trade_id: str) -> Generator:
        """Sends what the trade is waiting to say. Without an answer it stays as it is and is sent again next time."""
        trade = self._trade(trade_id)
        if trade is None or trade.step not in _ACTION:
            return
        step, body = trade.step, {}
        if step == SENDING:
            body = {"to": trade.friend_code, "give": sent_dict(trade.pet), "want": trade.wanted.to_dict()}
        elif step == ACCEPTING:
            body = {"pet": sent_dict(trade.pet)}
        answer = yield lambda: self.friend_sync.change_trade(trade_id, _ACTION[step], trade.code, trade.secret, body)
        if not isinstance(answer, dict) or not (answer.get("status") or answer.get("reason")):
            return
        if step == DONE:
            self.trades = [t for t in self.trades if t.id != trade_id]
            self.save_now()
        elif answer.get("reason"):
            self._release_trade(trade_id, _refusal(answer["reason"], step == ACCEPTING), is_known_to_server=False)
        elif answer["status"] == "accepted":
            self._finish_trade(trade_id, answer.get("pet"))
        elif answer["status"] == "offered":
            if trade.step == SENDING:  # Not if I took it back while it was on its way
                trade.step = WAITING
                self.friend_status_message = L(f"{trade.friend_name}님에게 교환을 신청했어요.", f"You asked {trade.friend_name} for a trade.")
                self.save_now()
        else:
            self._release_trade(trade_id, L("교환 신청을 취소했어요.", "Your trade offer is cancelled."))
        self._emit_state_changed()

    def _settle_trade(self, sent: dict) -> None:
        """What became of a request I am waiting for."""
        trade = self._trade(str(sent.get("id")))
        if trade is None or trade.step not in (WAITING, CANCELLING):
            return
        name = trade.friend_name
        if sent.get("status") == "accepted":
            self._finish_trade(trade.id, sent.get("pet"))
        elif sent.get("status") == "declined":
            self._release_trade(trade.id, L(f"{name}님이 교환을 거절했어요.", f"{name} declined the trade."))
        elif sent.get("status") == "expired":
            self._release_trade(trade.id, L(f"{name}님이 7일 동안 답하지 않아 교환 신청이 끝났어요.",
                                            f"{name} did not answer for 7 days, so your trade offer has ended."))

    def _show_offers(self, received: list) -> None:
        known = {f.friend_code for f in self.friends if f.friend_code}
        cat, offers = PokemonCatalog.shared(), []
        for d in received:
            # One unreadable entry does not hide the others
            try:
                offer = TradeOffer(str(d["id"]), str(d["from"]), _read_pet(d["give"]), FriendRoamingPet.from_dict(d["want"]))
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if (offer.give and offer.friend_code in known and self._trade(offer.id) is None
                    and cat.species(offer.give.species_id) and cat.species(offer.want.species_id)):
                offers.append(offer)
        self.trade_offers = offers
        if any(o.id not in self._seen_offer_ids for o in offers):
            self.has_new_trade_offer = True

    def mark_trade_offers_seen(self) -> None:
        """The Friends tab is open, so the sign on the tray icon has done its work."""
        self._seen_offer_ids.update(o.id for o in self.trade_offers)
        self.has_new_trade_offer = False

    def _release_trade(self, trade_id: str, why: str, is_known_to_server: bool = True) -> None:
        """My Pokémon is free again."""
        trade = self._trade(trade_id)
        if trade is None:
            return
        if is_known_to_server:
            trade.step = DONE
        else:
            self.trades.remove(trade)
        self.friend_status_message = why
        self.push_event(f"🔁 {why}")
        self.save_now()

    def _finish_trade(self, trade_id: str, received: object) -> None:
        """The one place where Pokémon change hands. Both changes and the end of the trade are saved together."""
        trade = self._trade(trade_id)
        if trade is None or trade.step == DONE:
            return
        slot = next((i for i, p in enumerate(self.owned) if p.id == trade.pet.id), None)
        new = self._arrived(received, trade.wanted, slot is not None and self.owned[slot].is_roaming)
        if slot is None:
            self.owned.append(new)
        else:
            self.owned[slot] = new
        self.discovered_species_ids.add(new.species_id)
        if new.is_shiny:
            self.discovered_shiny_ids.add(new.species_id)
        if trade.step == ACCEPTING:
            self.trades.remove(trade)
        else:
            trade.step = DONE
        self.save_now()

        name, given = trade.friend_name, trade.pet
        message = L(f"{name}님과 교환했어요! {given.display_name} → {new.display_name}",
                    f"Traded with {name}! {given.display_name} → {new.display_name}")
        self.friend_status_message = message
        self.push_event(f"🔁 {message}")
        self.add_diary("🔁", f"{name}님에게 {given.display_name_ko}을(를) 보내고 {new.display_name_ko}을(를) 받았어요!",
                       f"Sent {given.display_name} to {name} and got {new.display_name}!")
        if self.on_overlay_config_changed:
            self.on_overlay_config_changed()
        cat = PokemonCatalog.shared()
        species = cat.species(new.species_id)
        if species and new.species_id in EVOLVES_WHEN_TRADED and not new.is_holding_everstone:
            evolution = next((e for e in species.eligible_item_evolutions(new.gender) if e.item_id == "linking-cord"), None)
            evolved = cat.species(evolution.to_id) if evolution else None
            if evolved:
                self._perform_evolution(new, species, evolved, L("통신교환", "Trade"), show_ceremony=True)
        self.save_now()

    def _arrived(self, received: object, wanted: FriendRoamingPet, is_roaming: bool) -> "OwnedPokemon":
        """The friend's Pokémon as one of mine. It comes from another computer, so what this app cannot have is left out."""
        from .game_state import OwnedPokemon, _now_apple_ts
        cat, now = PokemonCatalog.shared(), _now_apple_ts()
        pet = _read_pet(received) or OwnedPokemon(
            "", wanted.species_id, wanted.is_shiny, now, cat.ep_threshold(wanted.species_id, wanted.level), False, gender=wanted.gender)
        species = cat.species(pet.species_id)
        known = {f.form_id for f in species.special_forms if f.kind != "fusion"} if species else set()
        forms = [form for form in pet.unlocked_form_ids if form in known]
        ep = pet.growth_ep if math.isfinite(pet.growth_ep) else 0.0
        return OwnedPokemon(
            id=str(uuid.uuid4()).upper(), species_id=pet.species_id, is_shiny=pet.is_shiny,
            hatched_at=min(pet.hatched_at, now), growth_ep=min(max(ep, 0.0), pet.max_growth_ep), is_roaming=is_roaming,
            unlocked_form_ids=forms, active_form_id=pet.active_form_id if pet.active_form_id in forms else None,
            is_holding_everstone=pet.is_holding_everstone, gender=pet.gender if pet.gender in ("male", "female") else "genderless",
            nature=pet.nature if pet.nature in NATURE_BY_ID else None, friendship=0.0,  # It has yet to get used to me
            steps_walked=max(0, pet.steps_walked), mastery_reward_claimed=pet.mastery_reward_claimed,
        )
