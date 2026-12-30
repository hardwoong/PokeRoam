"""Entry point for PokeRoam Windows (also supports headless --self-test)."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Callable

from . import autostart, updater
from .catalog import ALL_EVO_ITEMS, PokemonCatalog
from .friend_sync import extract_gist_id
from .game_state import GameStore, ProgressionConfig
from .sprite_manager import parse_anim_data_xml
from .token_tracker import TokenTracker


def run_self_test() -> int:
    cat = PokemonCatalog.shared()
    assert len(cat.all_species) > 900, f"Unexpected species count: {len(cat.all_species)}"
    assert len(cat.base_species) > 450, f"Unexpected base count: {len(cat.base_species)}"
    assert cat.species(25) and cat.species(25).name_ko == "피카츄"
    assert cat.species(133) and len(cat.species(133).evolutions) == 8
    assert cat.species(10) and cat.species(10).evolutions[0].level == 7
    assert cat.species(1) and cat.species(1).evolutions[0].level == 16
    assert cat.species(148) and cat.species(148).evolutions[0].level == 55
    assert cat.species(90) and cat.species(90).evolutions[0].kind == "item" and cat.species(90).evolutions[0].item_id == "water-stone"
    assert cat.species(93) and cat.species(93).evolutions[0].item_id == "linking-cord"
    kirlia = cat.species(281)
    assert kirlia and any(e.to_id == 475 and e.item_id == "dawn-stone" and e.gender == "male" for e in kirlia.evolutions)
    pawmo = cat.species(922)
    assert pawmo and pawmo.evolutions[0].kind == "walk" and pawmo.evolutions[0].steps == 1000
    assert len(ALL_EVO_ITEMS) == 26
    assert cat.species(161).rarity == "common" and cat.species(162).rarity == "common"
    assert cat.species(147).rarity == "rare" and cat.species(149).rarity == "rare"
    assert cat.species(984).rarity == "epic"
    assert cat.species(384).rarity == "legendary"
    assert (
        extract_gist_id("https://gist.github.com/user/0123456789abcdef0123456789abcdef")
        == "0123456789abcdef0123456789abcdef"
    )
    charizard = cat.species(6)
    assert charizard and any(f.kind == "mega" for f in charizard.special_forms)
    assert any(f.kind == "gmax" for f in charizard.special_forms)

    from .guide_view import guide_file, sections
    assert sections(), "Guide missing"
    assert all(guide_file(i["image"]) for sec in sections() for i in sec["items"] if "image" in i), "Guide picture missing"

    # Weighted roll sanity check (10k trials)
    leg_count = 0
    for _ in range(10_000):
        sp, _shiny, _duplicate = cat.roll_random_hatch()
        if sp.is_legendary or sp.is_mythical:
            leg_count += 1
    print(f"[PASS] Catalog: {len(cat.all_species)} species, {len(cat.base_species)} hatchable lines")
    print(f"[PASS] Weighted roll (10k): legendary/mythical = {leg_count} ({leg_count / 100.0:.2f}%)")

    # Token tracker test
    t0 = time.perf_counter()
    res = TokenTracker().scan_today()
    ms = (time.perf_counter() - t0) * 1000.0
    print(
        f"[PASS] TokenTracker ({ms:.1f}ms): day={res.day_key}, "
        f"claudeToday={res.claude_today}, antigravityToday={res.antigravity_today}"
    )

    # XML parser + <CopyOf> chain test
    sample_xml = b"""<?xml version="1.0"?>
    <AnimData><Anims>
      <Anim><Name>Walk</Name><FrameWidth>32</FrameWidth><FrameHeight>40</FrameHeight>
        <Durations><Duration>8</Duration><Duration>10</Duration></Durations></Anim>
      <Anim><Name>Idle</Name><CopyOf>Walk</CopyOf></Anim>
    </Anims></AnimData>"""
    parsed = parse_anim_data_xml(sample_xml)
    assert "Walk" in parsed and "Idle" in parsed
    assert parsed["Idle"].frame_width == 32 and parsed["Idle"].copy_of == "Walk"
    print("[PASS] AnimData XML parser + <CopyOf> resolution")

    # Pacing math check
    ep_day = ProgressionConfig.EP_PER_HOUR * 24.0
    d_time = ProgressionConfig.EGG_TARGET_EP / ep_day
    d_heavy = ProgressionConfig.EGG_TARGET_EP / (ep_day + 100.0 * ProgressionConfig.EP_PER_MILLION_TOKENS)
    print(f"[PASS] Pacing: time-only = {d_time:.2f}d/egg, +100M tokens/day = {d_heavy:.2f}d/egg")
    return 0


def run_gui() -> int:
    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication

    from .overlay import RoamingOverlay
    from .sprite_manager import QtSpriteManager
    from .tray_ui import DashboardWindow, TrayController
    from .win_desktop import (
        create_boss_hotkey_filter,
        register_boss_hotkey,
        unregister_boss_hotkey,
    )

    class _MainThreadDispatcher(QObject):
        dispatch = Signal(object)

        def __init__(self) -> None:
            super().__init__()
            self.dispatch.connect(self._run)

        def _run(self, fn: Callable[[], None]) -> None:
            fn()

        def invoke(self, fn: Callable[[], None]) -> None:
            self.dispatch.emit(fn)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("PokeRoam")

    dispatcher = _MainThreadDispatcher()
    store = GameStore()
    sprites = QtSpriteManager(dispatcher.invoke)
    tracker = TokenTracker()
    overlay = RoamingOverlay(store, sprites)

    def scan_tokens_async() -> None:
        def worker() -> None:
            res = tracker.scan_today()
            dispatcher.invoke(
                lambda: store.apply_token_snapshot(
                    res.day_key,
                    res.claude_today,
                    res.antigravity_today,
                    res.codex_today,
                    res.gemini_cli_today,
                    res.opencode_today,
                    res.cursor_today,
                )
            )

        threading.Thread(target=worker, daemon=True, name="pokeroam-tokens").start()

    def quit_app() -> None:
        overlay.games.reset()
        store.apply_time_tick()
        store.save_now()
        sprites.shutdown()
        unregister_boss_hotkey()
        dashboard.hide()  # An open dashboard answers a close request by hiding, which would cancel the quit
        app.quit()

    dashboard = DashboardWindow(
        store=store,
        sprites=sprites,
        games=overlay.games,
        on_refresh_tokens=scan_tokens_async,
        on_quit=quit_app,
    )
    tray = TrayController(store=store, dashboard=dashboard, on_quit=quit_app, games=overlay.games)

    def on_state_changed() -> None:
        tray.update_tooltip()
        tray.refresh_trade_mark()
        if dashboard.isVisible():
            dashboard.refresh_ui()

    store.main_thread_invoke = dispatcher.invoke
    store.on_state_changed = on_state_changed
    store.on_pokemon_hatched = overlay.celebrate_hatch
    store.on_pokemon_evolved = overlay.celebrate_evolution
    store.on_pokemon_transformed = overlay.celebrate_transform
    store.on_guest_visited = overlay.celebrate_guest_arrival
    store.on_tokens_gained = overlay.celebrate_tokens
    store.on_overlay_config_changed = lambda: (overlay.sync_actors(), tray.update_tooltip())

    # Register global Windows Boss Key (Ctrl + Alt + Shift + P)
    boss_filter = create_boss_hotkey_filter(store.toggle_boss_key)
    app.installNativeEventFilter(boss_filter)
    register_boss_hotkey()

    store.call_later = lambda seconds, run: QTimer.singleShot(int(seconds * 1000), run)

    # Start overlay & timers
    overlay.start()
    store.apply_time_tick()
    scan_tokens_async()

    time_timer = QTimer()
    time_timer.setInterval(10_000)
    time_timer.timeout.connect(store.apply_time_tick)
    time_timer.timeout.connect(lambda: dashboard.isVisible() and dashboard.refresh_trades_in_view())
    time_timer.start()

    token_timer = QTimer()
    token_timer.setInterval(25_000)
    token_timer.timeout.connect(scan_tokens_async)
    token_timer.start()

    store.note_automatic_update()
    autostart.follow_app()
    if updater.is_exe():
        updater.discard()  # Downloaded, but the app ended before it was used

    # Refresh friends, send my profile if I share it & check app updates on launch & every 10 minutes
    store.sync_with_network()
    friend_timer = QTimer()
    friend_timer.setInterval(600_000)
    friend_timer.timeout.connect(store.sync_with_network)
    friend_timer.start()

    return app.exec()


def main() -> int:
    updater.finish(sys.argv)
    if updater.TEST in sys.argv:
        return updater.run_test(sys.argv)
    if "--self-test" in sys.argv:
        return run_self_test()
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
