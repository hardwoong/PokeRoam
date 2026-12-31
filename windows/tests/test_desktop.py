"""Qt integration tests run on Windows CI with temporary saves and in-memory test art."""
import copy
import itertools
import json
import os
import random
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Offscreen on Windows draws much wider letters than a real screen. There the run with native widgets checks the widths.
REAL_LETTERS = sys.platform != "win32" or os.environ["QT_QPA_PLATFORM"] != "offscreen"
try:
    from PySide6.QtCore import QBuffer, QEvent, Qt, QPoint, QPointF, QRect
    from PySide6.QtTest import QTest
    from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPixmap
    from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QWidget
except ModuleNotFoundError as exc:
    if exc.name != "PySide6" or os.environ.get("REQUIRE_QT"):
        raise
    raise unittest.SkipTest("Install PySide6 to run Qt integration tests")

from pokeroam import autostart, desktop_games, game_window, overlay as overlay_module, sprite_manager, trades, tray_ui
from pokeroam.catalog import FUSION_ITEMS, PokemonCatalog
from pokeroam.front_art import build_clips, bundled_form, opaque_rect
from pokeroam.friend_sync import FriendEntry, FriendProfile, FriendRoamingPet, hidden_note
from pokeroam.game_state import AppSettings, GameStore
from pokeroam.game_window import game_card
from pokeroam.l10n import L
from pokeroam.overlay import Monitor, OverlayPane, RoamingOverlay, merged
from pokeroam.owned_view import owned_groups
from pokeroam.sprite_manager import ParsedAnimClip, PokemonSpriteSet, QtSpriteManager
from pokeroam.trades import TradeOffer
from pokeroam.tray_ui import DashboardWindow, PokemonThumbLabel


class Sprites:
    def cached_species(self):
        return set()

    def load_async(self, species, shiny, callback, special_form=None):
        pm = QPixmap(32, 32)
        pm.fill(Qt.GlobalColor.green)
        clip = ParsedAnimClip("Idle", 32, 32, [8], [[pm]])
        callback(PokemonSpriteSet(species.id, shiny, {"Idle":clip}))


class DesktopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        random.seed(86)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = GameStore(Path(tmp.name)/"state.json")
        self.overlay = RoamingOverlay(self.store, Sprites())
        self.overlay.sync_actors()
        self.games = self.overlay.games
        self.actor = next(iter(self.overlay.actors.values()))
        self.actor.x, self.actor.y = 320, 340
        self.host = QWidget()

    def tearDown(self):
        self.games.reset()
        self.overlay.close()
        self.overlay.deleteLater()
        self.host.deleteLater()
        self.app.processEvents()

    def test_events(self):
        for kind, coins in [("visitor",10), ("ditto",21), ("snorlax",20), ("balloon",25)]:
            self.games.prepare(kind,time.monotonic(),"common")
            self.assertIsNone(self.games.event)
            self.assertTrue(self.games.start_waiting())
            self.assertIsNotNone(self.games.event)
            self.assertFalse(self.overlay.panes[0].grab().isNull())
            before = self.store.coins
            for _ in range(10):
                self.games.click(self.games.pos)
            self.assertEqual(self.store.coins-before, coins)
            self.assertIsNone(self.games.event)

    def test_waiting_event(self):
        """Nothing appears by itself. The tray icon shows a mark, and a click there starts the event."""
        from PySide6.QtWidgets import QSystemTrayIcon
        from pokeroam.tray_ui import TrayController
        opened, g = [], self.games
        tray = TrayController(self.store, self.host, lambda: None, g)
        tray.toggle_dashboard = lambda: opened.append(1)
        self.addCleanup(tray.tray.hide)
        click = lambda: tray._on_activated(QSystemTrayIcon.ActivationReason.Trigger)
        plain, marked = (tray._icons[mark].cacheKey() for mark in (None, "event"))
        pictures = [icon.pixmap(64).toImage() for icon in tray._icons.values()]
        self.assertTrue(all(a != b for a, b in itertools.combinations(pictures, 2)))
        now = time.monotonic()
        self.assertTrue(3000 <= g.due-now <= 4201)
        g.step(now, .033)
        self.assertIsNone(g.plan)
        click()
        self.assertEqual((len(opened), g.event), (1, None))

        g.due = now-1
        g.step(now, .033)
        self.assertTrue(g.plan and tray._mark_timer.isActive())
        self.assertEqual(tray.tray.icon().cacheKey(), marked)
        tray._blink()
        self.assertEqual(tray.tray.icon().cacheKey(), plain)
        for _ in range(11):
            tray._blink()
        self.assertFalse(tray._mark_timer.isActive())
        self.assertEqual(tray.tray.icon().cacheKey(), marked)
        plan = g.plan
        g.step(now+5, .033)
        self.assertIs(g.plan, plan)
        self.assertIsNone(g.event)
        # A new frequency or the boss key does not take it away
        self.store.settings.mini_games["frequency"] = "low"
        g.settings_changed()
        self.store.settings.is_hidden_by_boss_key = True
        self.overlay.sync_actors()
        click()
        self.assertEqual((len(opened), g.event, g.plan), (2, None, plan))
        self.store.settings.is_hidden_by_boss_key = False
        self.overlay.sync_actors()

        click()
        self.assertEqual(len(opened), 2)
        self.assertIsNotNone(g.event)
        self.assertIsNone(g.plan)
        self.assertEqual(tray.tray.icon().cacheKey(), plain)
        self.assertGreater(g.due, now+5900)
        tray._on_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
        self.assertEqual(len(opened), 2)
        g.cancel_event()
        click()
        self.assertEqual(len(opened), 3)

    def test_bite_on_the_tray_icon(self):
        """A bite marks the tray icon, and a click there lands the catch above the other windows."""
        from PySide6.QtWidgets import QSystemTrayIcon
        from pokeroam.tray_ui import TrayController
        opened, g, o = [], self.games, self.overlay
        tray = TrayController(self.store, self.host, lambda: None, g)
        tray.toggle_dashboard = lambda: opened.append(1)
        self.addCleanup(tray.tray.hide)
        click = lambda: tray._on_activated(QSystemTrayIcon.ActivationReason.Trigger)
        shown = lambda: next(k for k, icon in tray._icons.items() if icon.cacheKey() == tray.tray.icon().cacheKey())

        def bite():
            g.bite_at = time.monotonic()-1
            g.step(time.monotonic(), .033)
            self.assertEqual((g.mark, shown()), ("bite", "bite"))

        g.launch("pond", None, self.host)
        self.actor.x, self.actor.y = g.pond.center().x(), g.pond.center().y()
        g.drop(self.actor)
        self.assertIsNone(shown())
        g.due = 0  # An event waits as well
        g.step(time.monotonic(), .033)
        self.assertEqual(shown(), "event")
        bite()
        self.assertTrue(tray._mark_timer.isActive())
        self.assertGreater(g.bite_end-time.monotonic(), 14)
        tray._blink()
        self.assertIsNone(shown())
        o._step_frame()
        self.assertFalse(o.raised)
        with patch("pokeroam.desktop_games.weighted", return_value="treasure"):
            click()
        tray._on_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
        self.assertEqual((self.store.coins, opened, g.event), (20, [], None))
        self.assertEqual((shown(), tray._mark_timer.isActive()), ("event", False))
        o._step_frame()
        self.assertTrue(o.raised and g.notice)
        g.notice = None
        o._step_frame()
        self.assertFalse(o.raised)

        bite()  # On the desktop itself the windows stay where they are
        g.click(g.pond.center())
        o._step_frame()
        self.assertTrue(g.notice and not o.raised)
        g.notice = None
        bite()  # Too late: the mark goes, and the click is for the event again
        g.bite_end = 0
        g.step(time.monotonic(), .033)
        self.assertEqual(shown(), "event")
        click()
        self.assertTrue(g.event)
        self.assertEqual(opened, [])

    def test_update_button(self):
        from pokeroam import tray_ui
        from pokeroam.friend_sync import AppVersionInfo
        ended, opened, started = [], [], []
        calls = []
        sprites = QtSpriteManager(calls.append)
        self.addCleanup(sprites.shutdown)
        ui = DashboardWindow(store=self.store, sprites=sprites, games=self.games,
                             on_refresh_tokens=lambda: None, on_quit=lambda: ended.append(1))
        self.addCleanup(ui.deleteLater)
        button, up = ui._update_btn, tray_ui.updater
        ui.refresh_ui()
        self.assertTrue(ui._update_bar.isHidden())
        self.store.available_update = AppVersionInfo("9.9.9", "새 기능")
        ui.refresh_ui()
        title = ui._update_title
        self.assertIn("9.9.9", title.text())
        self.assertFalse(ui._update_bar.isHidden() or button.isHidden())

        def click(**mocks):
            with patch.object(up, "is_exe", lambda: mocks.pop("exe", True)), patch.object(up, "download", mocks["install"]), \
                    patch.object(up, "swap", lambda: "new.exe"), patch.object(up, "restart", started.append), patch.object(tray_ui.webbrowser, "open", opened.append), \
                    patch.object(tray_ui.threading, "Thread", Now):
                button.click()

        class Now:  # Runs the download right away
            def __init__(self, target, **_):
                self.start = target

        def fail(*_):
            raise OSError("offline")

        texts = []

        def install(version, progress):
            progress(41)
            texts.append(title.text())
            self.assertTrue(button.isHidden())
            ui._update_app()  # A second click during the download would do nothing

        click(exe=False, install=fail)  # From the source folder: only the page
        self.assertEqual((len(opened), started, ended), (1, [], []))
        click(install=fail)
        self.assertEqual((len(opened), started, ended), (1, [], []))
        self.assertIn(button.text(), ("직접 받기", "Download"))
        click(install=fail)  # After an error the button opens the page, and the next click tries again
        self.assertEqual(len(opened), 2)
        self.assertIn("9.9.9", title.text())
        click(install=install)
        self.assertEqual((len(opened), started, ended), (2, ["new.exe"], [1]))
        self.assertIn("41%", texts[0])

    def test_automatic_update(self):
        from types import SimpleNamespace
        from pokeroam import game_state, tray_ui
        from pokeroam.friend_sync import AppVersionInfo
        up, store, settings = tray_ui.updater, self.store, self.store.settings
        done, now = [], [1000.0]
        sprites = QtSpriteManager(lambda call: None)
        self.addCleanup(sprites.shutdown)
        ui = DashboardWindow(store=store, sprites=sprites, games=self.games,
                             on_refresh_tokens=lambda: None, on_quit=lambda: done.append("quit"))
        self.addCleanup(ui.deleteLater)

        class Now:
            def __init__(self, target, **_):
                self.start = target

        def fail(*_):
            raise OSError("no")

        def patched(owner, name, value):
            patcher = patch.object(owner, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        patched(up, "is_exe", lambda: True)
        patched(up, "download", lambda version, progress: done.append(version))
        patched(up, "swap", lambda: done.append("swap") or "new.exe")
        patched(up, "discard", lambda: done.append("discard"))
        patched(up, "restart", lambda exe: done.append("restart"))
        patched(tray_ui.threading, "Thread", Now)
        patched(tray_ui, "time", SimpleNamespace(monotonic=lambda: now[0]))

        def look(version):  # What the check every 10 minutes does with the answer
            done.clear()
            with patch.object(game_state, "fetch_remote_version", lambda: version and AppVersionInfo(version, "")):
                store.check_for_app_update()

        def tick(times):
            done.clear()
            for _ in range(times):
                ui._restart_when_calm()

        self.assertFalse(settings.auto_update)
        look("99.0")
        self.assertEqual(done, [])  # Nobody is updated without asking
        look(None)
        self.assertEqual(store.available_update.version, "99.0")  # Offline for a moment
        with patch.object(up, "is_exe", lambda: False):
            settings.auto_update = True
            look("99.0")
            self.assertEqual(done, [])  # From the source folder
        settings.auto_updated_to = "99.0"
        look("99.0")
        self.assertEqual(done, [])  # Only one restart for a version
        settings.auto_updated_to = "98.0"
        look("99.0")
        self.assertEqual((done, ui._update_step), (["99.0"], "ready"))
        look("99.0")
        self.assertEqual(done, [])  # It is there already

        # In use: the window, the pond, a waiting event, a trade
        ui.show()
        tick(4)
        ui.hide()
        self.games.pond = object()
        tick(4)
        self.games.pond = None
        self.games.plan = ("ditto", None, None)
        tick(4)
        self.games.plan = None
        store.is_trading = True
        tick(4)
        store.is_trading = False
        self.assertEqual((done, ui._update_step), ([], "ready"))
        tick(1)
        self.assertEqual(done, [])  # A moment later it is still calm
        ui._restart_when_calm()
        self.assertEqual((done, settings.auto_updated_to), (["swap", "restart", "quit"], "99.0"))

        # Switched off or overtaken while it waits
        for change in (lambda: setattr(settings, "auto_update", False),
                       lambda: setattr(store, "available_update", AppVersionInfo("99.2", ""))):
            ui._update_step, settings.auto_update = None, True
            look("99.1")
            self.assertEqual(ui._update_step, "ready")
            change()
            tick(1)
            self.assertEqual((done, ui._update_step), (["discard"], None))

        # A failed download is not reported and tried again an hour later
        settings.auto_update = True
        with patch.object(up, "download", fail):
            look("99.3")
        self.assertIsNone(ui._update_step)
        look("99.3")
        self.assertEqual(done, [])
        now[0] += 3601
        look("99.3")
        self.assertEqual((done, ui._update_step), (["99.3"], "ready"))
        with patch.object(up, "swap", fail):  # A failure after a click is
            ui._update_btn.click()
        self.assertEqual((ui._update_step, settings.auto_updated_to), ("failed", "99.0"))

        events = len(store.recent_events)
        store.note_automatic_update()
        self.assertEqual(len(store.recent_events), events)  # Another version runs
        settings.auto_updated_to = store.local_app_version
        store.note_automatic_update()
        store.note_automatic_update()
        self.assertEqual((len(store.recent_events), settings.auto_updated_to), (events + 1, ""))
        kept = type(settings).from_dict(settings.to_dict())
        self.assertTrue(kept.auto_update)
        self.assertFalse(type(settings).from_dict({}).auto_update)

    def test_waiting_kind_switched_off(self):
        g, settings = self.games, self.store.settings.mini_games
        settings["disabledEvents"] = ["visitor", "ditto", "snorlax"]
        g.due = 0
        g.step(time.monotonic(), .033)
        self.assertEqual(g.plan[0], "balloon")
        settings["disabledEvents"] = ["visitor", "ditto", "balloon"]
        g.step(time.monotonic(), .033)
        self.assertEqual(g.plan[0], "snorlax")
        settings["eventsEnabled"] = False
        g.step(time.monotonic(), .033)
        self.assertIsNone(g.plan)
        self.assertIsNone(g.loading)

    def test_event_above_other_windows(self):
        o, g = self.overlay, self.games
        placed = []
        with patch.object(OverlayPane, "configure", lambda pane: placed.append(pane.on_top)):
            o._step_frame()
            g.prepare("snorlax", time.monotonic())
            o._step_frame()
            self.assertEqual((o.raised, placed), (False, []))
            self.assertTrue(g.start_waiting())
            panes = o.panes
            o._step_frame()
            self.assertEqual((o.raised, placed), (True, [True]*len(panes)))
            o.rebuild_geometry()
            self.assertEqual(o.panes, panes)
            # A click that just misses stays here, one further away goes to the window below
            self.assertTrue(g.shields(g.pos+QPoint(120, 0)))
            self.assertIsNone(g.hit(g.pos+QPoint(120, 0)))
            self.assertFalse(g.shields(g.pos+QPoint(170, 0)))
            for _ in range(12):
                g.click(g.pos)
            o._step_frame()
            self.assertTrue(o.raised and g.notice)  # The reward can still be seen
            g.notice = None
            o._step_frame()
            self.assertEqual((o.raised, placed[len(panes):]), (False, [False]*len(panes)))
            self.assertFalse(g.shields(g.pos))

    def test_disabled_while_loading(self):
        callbacks = []
        self.overlay.sprites.load_async = lambda s, sh, cb: callbacks.append((s,sh,cb))
        self.games.prepare("visitor",time.monotonic())
        self.store.settings.mini_games["eventsEnabled"] = False
        self.games.settings_changed()
        Sprites().load_async(*callbacks[0])
        self.assertIsNone(self.games.event)
        self.assertIsNone(self.games.loading)

    def test_fishing_and_cancel(self):
        g = self.games
        g.launch("pond",None,self.host)
        self.assertEqual(len(desktop_games._build_pond_frames()), 4)
        self.actor.x, self.actor.y = g.pond.center().x(), g.pond.center().y()
        g.drop(self.actor)
        g.bite_at = time.monotonic()-1
        g.step(time.monotonic(), .033)
        self.assertTrue(g.bite)
        self.assertFalse(self.overlay.panes[0].grab().isNull())
        with patch("pokeroam.desktop_games.weighted",return_value="treasure"):
            g.click(g.pond.center())
            g.click(g.pond.center())
        self.assertEqual(self.store.coins,20)
        self.store.settings.is_hidden_by_boss_key = True
        self.overlay.sync_actors()
        self.assertFalse(g.fisher or g.pond)

    def test_keyboard_and_pointer(self):
        g = self.games
        g.launch("race", self.actor.pet_id, self.host)
        race = g.play
        race.step(race.start_at+.1, .1)
        self.assertEqual(race.height(), 48)
        self.assertTrue(race.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        self.assertFalse(race.target.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        QTest.keyClick(race.target, Qt.Key.Key_Up)
        self.assertEqual(race.round.actions, 0)
        QTest.keyClick(race.target, Qt.Key.Key_Space)
        self.assertEqual(race.round.actions, 1)
        QTest.keyClick(race.target, Qt.Key.Key_Escape)
        self.assertIsNone(g.play)
        g.launch("berry", self.actor.pet_id, self.host)
        berry = g.play
        QTest.mousePress(berry, Qt.MouseButton.LeftButton, pos=QPoint(130, 340))
        berry.step(berry.start_at+.1, .1)
        self.assertLess(berry.round.x, 200)
        QTest.mouseRelease(berry, Qt.MouseButton.LeftButton, pos=QPoint(130, 340))
        self.assertFalse(berry.dragging)
        QTest.keyClick(berry, Qt.Key.Key_Escape)
        self.assertEqual(self.store.coins, 0)
        self.assertIsNone(g.play)

    def test_playfield(self):
        card = game_card(self.host,self.games)
        self.assertFalse(card.grab().isNull())
        card.deleteLater()
        for kind in ("berry","race"):
            self.games.launch(kind,self.actor.pet_id,self.host)
            play = self.games.play
            self.assertTrue(self.games.reserved(self.actor.pet_id))
            start = play.start_at
            for i in range(1,1000):
                play.step(start+i/30,1/30)
                if i == 90:
                    self.assertFalse(play.grab().isNull())
                if play.result:
                    break
            self.assertTrue(play.result)
            self.assertEqual(self.store.coins,0)
            if kind == "berry":
                play.restart()
                play.close()
            else:
                self.assertFalse(play.target.isVisible())
                play.step(play.close_at+.1, .033)
                self.assertIsNone(self.games.play)
            self.assertFalse(self.games.reserved(self.actor.pet_id))


class Clock:
    """Stands in for the time module, so that ten minutes pass at once."""
    now = 1000.0

    def monotonic(self):
        return self.now


class MovingSprites(Sprites):
    """Every step and direction looks different."""
    def has_shiny_frames(self, species):
        return True

    def load_async(self, species, shiny, callback, special_form=None):
        clips = {}
        for a, action in enumerate(("Idle", "Walk", "Hop", "Sleep")):
            frames = []
            for direction in range(8):
                row = []
                for step in range(4):
                    pm = QPixmap(32, 40)
                    pm.fill(Qt.GlobalColor.transparent)
                    p = QPainter(pm)
                    p.fillRect(step, 0, 28, 40, QColor(60*a+20, 30*direction, 60*step))
                    p.end()
                    row.append(pm)
                frames.append(row)
            clips[action] = ParsedAnimClip(action, 32, 40, [8, 6, 9, 7], frames)
        callback(PokemonSpriteSet(species.id, shiny, clips, is_front_art=special_form is not None))


def screens(*sizes):
    """Monitors in real pixels: x, y, width, height, scale and the height of the taskbar."""
    result = []
    for x, y, w, h, ratio, bar in sizes:
        full = QRect(x, y, round(w/ratio), round(h/ratio))
        result.append(Monitor(full.adjusted(0, 0, 0, -bar), full, ratio))
    return result


class PaneTest(unittest.TestCase):
    """One window for each monitor, and drawing only where something changed."""
    MIXED = (0, 0, 2880, 1800, 2.0, 48), (2880, 278, 1920, 1080, 1.0, 48)

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        random.seed(86)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = GameStore(Path(tmp.name)/"state.json")
        first = self.store.owned[0]
        natures = ("jolly", "timid", "lonely", "relaxed", "hasty")
        for i, (species_id, nature) in enumerate(zip((25, 133, 94, 6, 143), natures)):
            pet = copy.deepcopy(first)
            pet.id, pet.species_id, pet.nature, pet.is_roaming = f"extra{i}", species_id, nature, True
            self.store.owned.append(pet)
        form = next(f for f in PokemonCatalog.shared().species(6).special_forms if f.kind == "gmax")
        next(p for p in self.store.owned if p.species_id == 6).active_form_id = form.form_id
        self.clock, self.cursor = Clock(), QPoint(-9999, -9999)
        for module in (overlay_module, desktop_games, game_window):
            self.swap(module, "time", self.clock)
        for module in (overlay_module, desktop_games):
            self.swap(module, "QCursor", type("Cursor", (), {"pos": staticmethod(lambda: QPoint(self.cursor))}))

    def swap(self, target, name, value):
        p = patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)

    def open(self, *sizes):
        self.monitors = screens(*sizes)
        screen = QApplication.primaryScreen()
        self.swap(RoamingOverlay, "_find_monitors", lambda _self: [(m, screen) for m in self.monitors])
        o = RoamingOverlay(self.store, MovingSprites())
        self.addCleanup(o.close)
        o.sync_actors()
        o.games.visible = lambda point: True
        self.assertEqual(len(o.actors), 6)
        return o

    def run_frames(self, o, count, each=lambda i: None):
        for i in range(count):
            self.clock.now += 1/30
            o._step_frame()
            each(i)

    @staticmethod
    def draw(o, pane, image, rect=None):
        """What Qt does for a window: empty the rectangle, then draw with it as the limit."""
        origin = pane.geometry().topLeft()
        rect = rect or pane.rect()
        p = QPainter(image)
        p.setClipRect(rect)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(rect, Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.translate(-origin)
        o.paint(p, rect.translated(origin), 1.0)
        p.end()

    def test_nothing_stays_behind(self):
        """Drawing only the changed places gives the same picture as drawing everything."""
        o = self.open((0, 0, 700, 520, 1.0, 0), (700, 40, 520, 480, 1.0, 40))
        blank = []
        for pane in o.panes:
            image = QImage(pane.size(), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            blank.append(image)
        shown, sent = {p: i for p, i in zip(o.panes, blank)}, []

        def repaint(pane, rect):
            sent.append(rect.width()*rect.height())
            self.draw(o, pane, shown[pane], rect)

        self.swap(OverlayPane, "repaint", repaint)
        g, seen = o.games, set()
        plan = itertools.cycle(["snorlax", "balloon", "ditto", "visitor"])

        def each(i):
            if i % 90 == 10 and not g.event:
                g.prepare(next(plan), self.clock.now, "common")
                g.start_waiting()
            if g.event:
                seen.add(g.kind)
                if i % 90 == 50:
                    for _ in range(12):
                        g.click(g.pos)
            if i == 200:
                g.launch("pond", None, QWidget())
                actor = next(a for a in o.actors.values() if not g.frozen(a.pet_id) and o._hit_test(a.x, a.y) is a
                             and g.hit(QPoint(int(a.x), int(a.y))) is None)
                o.press(QPointF(actor.x, actor.y))
                self.assertIsNotNone(o.dragged_id)
            if 200 < i < 230:
                self.cursor = QPoint(500+i, 300)
                o.drag(self.cursor)
            if i == 230:
                o.drag(g.pond.center())
                o.release()
                self.assertIsNotNone(g.fisher)
                g.bite_at = self.clock.now+1
            if i % 40 == 20 and i > 240:
                a = random.choice(list(o.actors.values()))
                self.cursor = QPoint(int(a.x), int(a.y))
            if i % 3 == 0:
                for pane in o.panes:
                    whole = QImage(pane.size(), QImage.Format.Format_ARGB32_Premultiplied)
                    self.draw(o, pane, whole)
                    self.assertEqual(whole, shown[pane], f"frame {i}")

        self.run_frames(o, 1100, each)
        self.assertEqual(seen, {"snorlax", "balloon", "ditto", "visitor"})
        every = 1100*sum(p.width()*p.height() for p in o.panes)
        self.assertLess(sum(sent)/every, .25)

    def test_near_miss_stays_in_the_event(self):
        """A click just beside an event must not press something in the app behind it."""
        o = self.open((0, 0, 1400, 900, 1.0, 0))
        passes = []
        self.swap(OverlayPane, "set_click_through", lambda pane, through: passes.append(through))
        g = o.games

        def through(offset):
            self.cursor = g.pos+offset
            o._step_frame()
            return passes[-1]

        g.prepare("snorlax", self.clock.now)
        self.assertTrue(g.start_waiting())
        for actor in o.actors.values():  # Out of the way, they catch clicks as well
            actor.x, actor.y = (60 if g.pos.x() > 700 else 1340), 860
        side = -1 if g.pos.x() > 700 else 1
        self.assertFalse(through(QPoint(120*side, 0)))
        self.assertTrue(through(QPoint(220*side, 0)))
        g.cancel_event()
        self.assertTrue(through(QPoint(120*side, 0)))

    def test_monitors_with_different_scales(self):
        o = self.open(*self.MIXED)
        self.assertEqual([p.geometry() for p in o.panes], [m.area for m in self.monitors])
        self.assertEqual(o.panes[0].geometry().size().toTuple(), (1440, 852))
        crossed, before = 0, {}

        def each(_):
            nonlocal crossed
            for pid, a in o.actors.items():
                left, top, right, bottom = a.monitor.bounds(0.0)
                self.assertTrue(left <= a.x <= right and top <= a.y <= bottom, (a.x, a.y))
                last = before.get(pid)
                crossed += last is not None and last[0] is not a.monitor
                if last and last[0] is a.monitor:
                    self.assertLess(abs(a.x-last[1])+abs(a.y-last[2]), 12)
                before[pid] = (a.monitor, a.x, a.y)

        self.swap(OverlayPane, "repaint", lambda *_: None)
        self.run_frames(o, 30*600, each)
        self.assertGreater(crossed, 0)

    def test_way_to_the_next_monitor(self):
        o = self.open(*self.MIXED)
        a, (left, right) = next(iter(o.actors.values())), o.monitors
        a.monitor, a.x, a.y, a.state = left, 1300.0, 400.0, "walking"
        o._walk_to(a, 1640.0, 400.0)
        # Real pixel 800 on the left is 522 below the top of the right monitor, which starts at 278
        self.assertEqual((a.target_x, a.target_y), (1440.0, 400.0))
        self.assertEqual((a.door.monitor, a.door.x, round(a.door.y)), (right, 2880.0, 800))
        self.assertEqual((a.door.target_x, round(a.door.target_y)), (3080.0, 800))
        # No monitor beyond this height, above or to the left
        for x, y in ((1640.0, 60.0), (1300.0, -300.0), (-900.0, 400.0)):
            a.y = min(y, 400.0) if y > 0 else 400.0
            o._walk_to(a, x, y)
            self.assertIsNone(a.door)
            self.assertTrue(46 <= a.target_x <= 1394 and 46 <= a.target_y <= 806)

    def test_drag_to_another_monitor(self):
        o = self.open(*self.MIXED)
        a = next(iter(o.actors.values()))
        o._settle(a)
        a.monitor, a.x, a.y = o.monitors[0], 700.0, 400.0
        o.actor_order.remove(a.pet_id)
        o.actor_order.append(a.pet_id)
        o.press(QPointF(705, 410))
        self.assertEqual(o.dragged_id, a.pet_id)
        o.drag(QPoint(3000, 600))
        self.assertEqual((a.monitor, a.x, a.y), (o.monitors[1], 2995.0, 590.0))
        o.drag(QPoint(4799, 1357))
        self.assertEqual((a.x, a.y), (4772.0, 1282.0))
        o.release()
        self.assertIsNone(o.dragged_id)

    def test_monitor_goes_away(self):
        o = self.open(*self.MIXED)
        for a in o.actors.values():
            a.monitor, a.x, a.y = o.monitors[1], 3500.0, 700.0
        old = o.panes
        self.monitors = self.monitors[:1]
        o._tick = 44
        self.run_frames(o, 1)
        self.assertEqual(len(o.panes), 1)
        self.assertNotIn(o.panes[0], old)
        self.assertTrue(all(a.monitor is o.monitors[0] and a.x <= 1440 for a in o.actors.values()))

    def test_hidden_monitor_is_not_drawn(self):
        o = self.open((0, 0, 700, 520, 1.0, 0), (700, 0, 700, 520, 1.0, 0))
        drawn, front = [], {}
        self.swap(overlay_module, "windows_in_front", lambda ids: {
            i: (p.geometry().getRect(), front.get(p, [])) for i, p in zip(ids, o.panes)})
        self.swap(OverlayPane, "repaint", lambda pane, _r: drawn.append(pane))
        self.swap(OverlayPane, "update", lambda pane: drawn.append("all"))
        first, second = o.panes
        # Two windows side by side hide the first one, a smaller one leaves a part of the second visible
        front[first] = [(0, 0, 350, 520), (350, -8, 360, 540)]
        front[second] = [(720, 20, 600, 480)]
        self.run_frames(o, 15)
        self.assertEqual([p.covered for p in o.panes], [True, False])
        drawn.clear()
        places = {pid: (a.x, a.y) for pid, a in o.actors.items()}
        self.run_frames(o, 300)
        self.assertNotIn(first, drawn)
        self.assertIn(second, drawn)
        self.assertNotEqual(places, {pid: (a.x, a.y) for pid, a in o.actors.items()})
        front.clear()
        drawn.clear()
        self.run_frames(o, 15)
        self.assertIn("all", drawn)
        self.assertFalse(first.covered)
        # A window that always stays on top is never hidden
        self.store.settings.always_on_top = True
        front.update({p: [(-10, -10, 2000, 2000)] for p in o.panes})
        o.sync_actors()
        self.assertTrue(all(p.on_top and p.windowFlags() & Qt.WindowType.WindowStaysOnTopHint for p in o.panes))
        front.update({p: [(-10, -10, 2000, 2000)] for p in o.panes})
        self.run_frames(o, 30)
        self.assertFalse(any(p.covered for p in o.panes))

    def test_merged(self):
        rects = [QRect(0, 0, 10, 10), QRect(50, 0, 10, 10), QRect(200, 0, 10, 10), QRect(5, 5, 50, 2)]
        self.assertEqual(sorted(r.getRect() for r in merged(rects)), [(0, 0, 60, 10), (200, 0, 10, 10)])

    @unittest.skipUnless(sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "windows", "needs real windows")
    def test_raised_above_a_real_window(self):
        from pokeroam.win_desktop import windows_in_front
        o = RoamingOverlay(self.store, MovingSprites())
        self.addCleanup(o.close)
        o.sync_actors()
        cover = QWidget(None, Qt.WindowType.FramelessWindowHint)
        cover.setGeometry(o.panes[0].geometry())
        cover.show()
        self.addCleanup(cover.close)

        def hidden():
            self.app.processEvents()
            return bool(windows_in_front([int(o.panes[0].winId())])[int(o.panes[0].winId())][1])

        self.assertTrue(hidden())
        o._raise(True)
        self.assertFalse(hidden())
        cover.raise_()
        self.assertFalse(hidden())
        o._raise(False)
        self.assertTrue(hidden())

    @unittest.skipUnless(sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "windows", "needs real windows")
    def test_windows_in_front(self):
        from pokeroam.win_desktop import windows_in_front
        o = RoamingOverlay(self.store, MovingSprites())
        self.addCleanup(o.close)
        o.sync_actors()
        self.app.processEvents()
        o._check_covered()
        pane = o.panes[0]
        own, _ = windows_in_front([int(pane.winId())])[int(pane.winId())]
        ratio = pane.devicePixelRatioF()
        self.assertAlmostEqual(own[2], pane.width()*ratio, delta=2)
        cover = QWidget(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        cover.setGeometry(pane.geometry())
        cover.show()
        self.app.processEvents()
        o._check_covered()
        self.assertTrue(pane.covered)
        cover.resize(cover.width()//2, cover.height())
        self.app.processEvents()
        o._check_covered()
        self.assertFalse(pane.covered)
        cover.close()


def picture():
    """A 60x80 body with a red mark on its left side, inside a 96x96 picture."""
    img = QImage(96, 96, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.fillRect(18, 10, 60, 80, QColor("blue"))
    p.fillRect(18, 40, 8, 8, QColor("red"))
    p.end()
    return img


def png(img):
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


class SpecialFormTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        random.seed(86)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for target, value in (("get_app_data_dir", lambda: self.folder), ("urllib.request.urlopen", self.offline)):
            p = patch(f"pokeroam.sprite_manager.{target}", value)
            p.start()
            self.addCleanup(p.stop)
        self.calls = []
        self.sprites = QtSpriteManager(self.calls.append)
        self.addCleanup(self.sprites.shutdown)

    @staticmethod
    def offline(*_args, **_kwargs):
        raise OSError("offline")

    def drain(self, done):
        end = time.monotonic() + 5
        while not done() and time.monotonic() < end:
            while self.calls:
                self.calls.pop(0)()
            time.sleep(.002)
        self.assertTrue(done())

    def test_front_art(self):
        for kind, width in (("gmax", 51), ("mega", 34)):
            clips = build_clips(picture(), kind)
            self.assertEqual(set(clips), {"Idle", "Walk", "Hop", "Sleep"})
            left, right = clips["Idle"].frame(0, 0).toImage(), clips["Idle"].frame(2, 0).toImage()
            self.assertEqual(clips["Idle"].frame_width, width)
            body = opaque_rect(left)
            self.assertAlmostEqual((body.bottom() + 1) / left.height(), .83, delta=.02)
            y = body.top() + 2 + 34
            self.assertEqual(left.pixelColor(body.left() + 4, y).red(), 255)
            self.assertEqual(right.pixelColor(opaque_rect(right).right() - 4, y).red(), 255)
            ring = left.pixelColor(body.center().x(), body.top() + 1)
            self.assertGreater(ring.red(), 180)
            self.assertGreater(ring.alpha(), 200)

    def test_bundled_mega_forms(self):
        """Every Mega form without 8-direction sprites is part of the app, drawn as coarsely as the other sprites."""
        forms = [(s, f) for s in PokemonCatalog.shared().all_species for f in s.special_forms
                 if f.kind != "gmax" and f.front_sprite_id]
        self.assertEqual(len(forms), 49 + 4 + 2)
        styles = []
        for species, form in forms:
            for shiny in (False, True):
                data, style = bundled_form(species.id, form.form_id, shiny)
                styles.append(style)
                clips = build_clips(QImage.fromData(data, "PNG"), form.kind, style)
                self.assertTrue(all(clip.frame(0, 0).width() == clip.frame_width for clip in clips.values()))
                walk, views = clips["Walk"], []
                self.assertEqual(walk.frame_count, 4)
                feet = max(opaque_rect(walk.frame(2, i).toImage()).bottom() + 1 for i in range(4))
                self.assertAlmostEqual(feet / walk.frame_height, .83, delta=.05, msg=form.name_ko)
                for direction in (0, 2, 4, 6):
                    views.append(bytes(walk.frame(direction, 0).toImage().constBits()))
                self.assertEqual(len(set(views)), 4 if style == "walk" else 2, form.name_ko)
        self.assertEqual(styles.count("walk"), 60 + 12)
        got = []
        species, form = next((s, f) for s, f in forms if s.id == 687)
        self.sprites.load_async(species, False, got.append, special_form=form)
        self.drain(lambda: got)
        self.assertTrue(got[0].is_front_art)
        self.assertIs(self.sprites.get_cached(species, False, form), got[0])

    def test_form_picture_and_fallback(self):
        species = PokemonCatalog.shared().species(6)
        form = next(f for f in species.special_forms if f.kind == "gmax")
        got = []
        self.sprites.load_async(species, False, got.append, special_form=form)
        self.drain(lambda: got)
        self.assertIsNone(got[0])
        self.assertIsNone(self.sprites.get_cached(species, False, form))
        # Online again: the picture is loaded, remembered and kept on disk
        (self.folder / "animated" / f"front_{form.front_sprite_id}_normal.png").write_bytes(png(picture()))
        self.sprites.load_async(species, False, got.append, special_form=form)
        self.drain(lambda: len(got) == 2)
        self.assertTrue(got[1].is_front_art)
        self.assertIs(self.sprites.get_cached(species, False, form), got[1])
        self.assertLess(got[1].preview_pixmap.height(), got[1].clip("Idle").frame(0, 0).height())

    def test_ground_shadow(self):
        def sprites(size, frame_height):
            xml = f"""<AnimData><ShadowSize>{size}</ShadowSize><Anims>
              <Anim><Name>Walk</Name><FrameWidth>32</FrameWidth><FrameHeight>{frame_height}</FrameHeight>
              <Durations><Duration>8</Duration></Durations></Anim>
              <Anim><Name>Idle</Name><CopyOf>Walk</CopyOf></Anim></Anims></AnimData>"""
            metas = sprite_manager.parse_anim_data_xml(xml.encode())
            sheet = QImage(32, frame_height*8, QImage.Format.Format_ARGB32)
            sheet.fill(Qt.GlobalColor.green)
            return QtSpriteManager._build_qpixmaps(1, (False, {k: (m, png(sheet)) for k, m in metas.items()}))

        def shadow(size, frame_height, scale=2.0):
            art = sprites(size, frame_height)
            return art.ground_shadow(art.clip("Idle"), 32*scale, frame_height*scale)

        # Empty space above the head does not push the shadow away from the feet
        self.assertEqual(shadow(1, 32), shadow(1, 96))
        self.assertEqual(shadow(1, 32), (40.0, 17.0, 10.0))
        self.assertLess(shadow(0, 40)[0], shadow(1, 40)[0])
        self.assertLess(shadow(1, 40)[0], shadow(2, 40)[0])
        self.assertEqual(shadow(1, 40, 3.0), (60.0, 25.5, 15.0))

    def test_replaced_label_does_not_block_others(self):
        import shiboken6
        species = PokemonCatalog.shared().species(6)
        form = next(f for f in species.special_forms if f.kind == "gmax")
        (self.folder / "animated" / f"front_{form.front_sprite_id}_normal.png").write_bytes(png(picture()))
        old, new = (PokemonThumbLabel(species, False, self.sprites, special_form=form, animated=True) for _ in range(2))
        shiboken6.delete(old)
        self.drain(lambda: not new.pixmap().isNull())

    def test_hidden_pictures_stand_still(self):
        species = PokemonCatalog.shared().species(6)
        window = QWidget()
        self.addCleanup(window.deleteLater)
        label = PokemonThumbLabel(species, False, self.sprites, animated=True)
        label.setParent(window)
        label._on_anim_loaded(([QPixmap(8, 8) for _ in range(3)], [10, 10, 10]))
        self.assertFalse(label._anim_timer.isActive())  # not on the screen yet

        def frames_shown():
            seen, end = 0, time.monotonic() + .2
            while time.monotonic() < end:
                before = label._anim_idx
                self.app.processEvents()
                seen += label._anim_idx != before
                time.sleep(.002)
            return seen

        window.show()
        self.assertGreater(frames_shown(), 3)
        window.hide()
        self.assertEqual(frames_shown(), 0)
        window.show()
        self.assertGreater(frames_shown(), 3)
        still = PokemonThumbLabel(species, False, self.sprites, animated=True, still=True)
        still.setParent(window)
        still._on_anim_loaded(([QPixmap(8, 8) for _ in range(3)], [10, 10, 10]))
        still.show()
        self.assertIsNone(still._anim_timer)

    def test_flip_card(self):
        """The picture of a detail page turns over to the official artwork, and every page starts with the pixel art."""
        from pokeroam.detail_view import FlipCard
        forms = [f for s in PokemonCatalog.shared().all_species for f in s.special_forms]
        self.assertTrue(all(f.artwork_id for f in forms))
        store = GameStore(self.folder/"state.json")
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            page, pet = window._detail, store.owned[0]
            store.discovered_species_ids = {133, 134, pet.species_id}
            store.discovered_shiny_ids = {133}

            def settle(card, flipped):
                end = time.monotonic() + 5
                while (card._animation.state() != card._animation.State.Stopped or self.calls) and time.monotonic() < end:
                    while self.calls:
                        self.calls.pop(0)()
                    self.app.processEvents()
                    time.sleep(.005)
                self.assertEqual((card.flipped, card._angle), (flipped, 180.0 if flipped else 0.0))

            def color(card, x):
                return card.grab().toImage().pixelColor(int(x * card.devicePixelRatioF()), int(46 * card.devicePixelRatioF()))

            page.open(133)
            self.drain(lambda: page._flip._failed)  # offline: turning it over tells so, and tries again
            QTest.mouseClick(page._flip, Qt.MouseButton.LeftButton)
            (self.folder / "artwork" / "133_normal.png").write_bytes(png(picture()))
            settle(page._flip, True)
            card = page._flip
            QTest.mouseClick(card, Qt.MouseButton.LeftButton)
            settle(card, False)
            self.assertFalse(card._artwork is None and not card._failed)
            QTest.mouseClick(card, Qt.MouseButton.LeftButton)
            settle(card, True)
            self.drain(lambda: card._artwork is not None)
            self.assertEqual((card._artwork.width(), card._artwork.height()), (60, 80))
            self.assertGreater(color(card, 60).blue(), 240)
            self.assertGreater(color(card, 22).red(), 240)  # the red mark is still on the left side

            page._toggle_shiny()
            self.assertIsNot(page._flip, card)
            self.assertTrue(page._flip.flipped)
            page.open(134)
            self.assertFalse(page._flip.flipped)
            page.back()
            page.open(134)
            self.assertFalse(page._flip.flipped)
            page.back()

            # An owned Pokémon keeps its card while the page is rebuilt around it
            page.open(pet.species_id, pet.id)
            card, shown = page._flip, page.scroll.widget()
            card.turn()
            pet.steps_walked += 1
            page.refresh()
            self.assertIsNot(page.scroll.widget(), shown)
            self.assertIs(page._flip, card)
            self.assertTrue(page.scroll.widget().isAncestorOf(card))
            settle(card, True)
            self.assertFalse(card.isHidden())

            page.back()
            page.open(6)  # not met yet: only a silhouette, nothing to turn over
            self.assertEqual(page.findChildren(FlipCard), [])
            window.close()
            overlay.close()

    def test_guide(self):
        from pokeroam.guide_view import items, picture, sections
        entries = [item for section in sections() for item in items(section)]
        self.assertEqual(len(sections()), 12)
        self.assertTrue(all(not picture(item["image"]).isNull() for item in entries if "image" in item))
        for item in entries:
            self.assertEqual("ko" in item, "en" in item)
            self.assertEqual("valueKo" in item, "valueEn" in item)
        store = GameStore(self.folder/"state.json")
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            guide = window._guide
            QTest.mouseClick(window._guide_btn, Qt.MouseButton.LeftButton)
            self.assertIs(window._pages.currentWidget(), guide)
            window.show()
            # Offscreen Windows has no fonts and draws every letter as an equal square, so widths mean nothing there.
            # The CI step with native widgets checks them with real fonts.
            letters = QFontMetrics(guide.title.font())
            has_fonts = letters.horizontalAdvance("i") < letters.horizontalAdvance("W")
            for section in sections():
                guide.unfold(section["id"])
                self.app.processEvents()
                if has_fonts:
                    self.assertLessEqual(guide.scroll.widget().minimumSizeHint().width(), guide.scroll.viewport().width(), section["id"])
            guide.unfold(sections()[-1]["id"])
            self.assertIsNone(guide.section)
            QTest.mouseClick(guide.back_btn, Qt.MouseButton.LeftButton)
            self.assertIs(window._pages.currentWidget(), window._tabs)
            window.close()

    def test_growth_pace_is_hidden(self):
        path = self.folder/"state.json"
        path.write_text(json.dumps({"settings": {"paceMultiplier": 2.5, "walkSpeed": 1.5}}), encoding="utf-8")
        store = GameStore(path)
        self.assertEqual((store.settings.growth_pace, store.settings.walk_speed), (1.0, 1.5))  # 2.0.0 or older
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            window.setFixedSize(1200, 580)  # Room for all tabs, even where every letter is a wide square
            window.show()
            row, tabs, bar = window._pace_row, window._tabs, window._tabs.tabBar()
            self.app.processEvents()

            def click(tab, keys=Qt.KeyboardModifier.NoModifier):
                spot = bar.mapTo(window, bar.tabRect(tabs.indexOf(tab)).center())
                QTest.mouseClick(window.windowHandle(), Qt.MouseButton.LeftButton, keys, spot)
                self.assertIs(tabs.currentWidget(), tab)
                return row.isVisible()

            alt = Qt.KeyboardModifier.AltModifier
            self.assertFalse(click(window._settings_tab))
            self.assertTrue(click(window._settings_tab, alt))
            window._pace_combo.setCurrentIndex(3)
            self.assertFalse(click(window._home_tab, alt))
            self.assertFalse(click(window._settings_tab))
            self.assertFalse(click(window._home_tab))
            self.assertTrue(click(window._settings_tab, alt))
            window.grab().save(os.environ["POKEROAM_SHOT"]) if "POKEROAM_SHOT" in os.environ else None
            window.close()
        store.save_now()
        self.assertEqual(GameStore(path).settings.growth_pace, 2.5)

    def test_trade_pages(self):
        store = GameStore(self.folder/"state.json")
        wanted = FriendRoamingPet(93, 28, "male")
        profile = FriendProfile("그린", "macos", 1_766_000_000, 9, 1, 1, [wanted])
        store.friends = [FriendEntry("a", "", friend_code="RVL234", cached_profile=profile)]
        store.owned = [replace(store.owned[0], id=str(i), species_id=s, gender="male", growth_ep=0.0) for i, s in enumerate((25, 64, 133))]
        with patch.object(GameStore, "publish_my_profile"), patch.object(GameStore, "refresh_all_friends"), \
                patch.object(GameStore, "sync_trades") as sync:
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            tray = tray_ui.TrayController(store, window, lambda: None, overlay.games)

            def press(widget, text):
                next(b for b in widget.findChildren(QPushButton) if text in b.text() and not b.isHidden()).click()
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

            def cells(widget):
                return [c for c in widget.findChildren(QFrame) if c.objectName() == "friendPet"]

            # Without sharing, or with a friend whose app is older, there is only a hint
            window._tabs.setCurrentIndex(3)
            QTest.mouseClick(cells(window._friends_content)[0], Qt.MouseButton.LeftButton)
            self.assertIs(window._pages.currentWidget(), window._detail)
            page = window._detail.scroll
            self.assertEqual([b for b in page.widget().findChildren(QPushButton) if "🔁" in b.text()], [])
            store.friend_share.sharing_enabled = True
            window.refresh_ui()
            self.assertEqual([b for b in page.widget().findChildren(QPushButton) if "🔁" in b.text()], [])
            profile.can_trade = True
            window.refresh_ui()
            press(page.widget(), "🔁")
            pick = window._trade_pick
            self.assertIs(window._pages.currentWidget(), pick)
            pick.back()
            self.assertIs(window._pages.currentWidget(), window._detail)
            press(page.widget(), "🔁")
            QTest.mouseClick(cells(pick.scroll.widget())[1], Qt.MouseButton.LeftButton)
            self.assertEqual(pick.pet_id, "1" if store.owned[1].species_id == 64 else pick.pet_id)
            press(pick, L("이대로 교환 신청", "Send this offer"))
            self.assertIs(window._pages.currentWidget(), window._tabs)
            trade = store.open_trades[0]
            self.assertEqual((trade.friend_code, trade.wanted, trade.step), ("RVL234", wanted, "sending"))
            self.assertTrue(sync.called and store.is_in_trade(trade.pet.id))
            press(window._friends_content, L("신청 취소", "Cancel offer"))
            self.assertEqual(trade.step, "cancelling")
            store.trades = []

            # A friend asks. The tray icon says so until the Friends tab is open
            offer = TradeOffer("x", "RVL234", replace(store.owned[0], id="y", species_id=143), trades.looks(store.owned[2]))
            store.trade_offers, store.has_new_trade_offer = [offer], True
            tray.refresh_trade_mark()
            self.assertEqual(tray._mark, "trade")
            tray.show_mark("bite")  # a fish goes first
            self.assertEqual(tray._mark, "bite")
            tray.show_mark(None)
            self.assertEqual(tray._mark, "trade")
            window._tabs.setCurrentIndex(0)
            window.hide()
            tray.toggle_dashboard()
            tray.refresh_trade_mark()
            self.assertEqual((window._tabs.currentIndex(), tray._mark, store.has_new_trade_offer), (3, None, False))
            press(window._friends_content, L("교환하기", "Trade"))
            self.assertEqual(store.open_trades, [])  # asks once more
            press(window._friends_content, L("네, 교환할게요", "Yes, trade"))
            self.assertEqual((store.open_trades[0].step, store.open_trades[0].pet.id, store.trade_offers), ("accepting", "2", []))
            window._tabs.setCurrentIndex(1)
            self.assertTrue(any("🔁" in x.text() for x in window._box_content.findChildren(QLabel)))
            window._detail.open(133, "2")
            self.assertTrue(any("그린" in x.text() for x in window._detail.findChildren(QLabel)))
            self.assertFalse(any("박사님" in b.text() or "Professor" in b.text() for b in window._detail.findChildren(QPushButton)))
            window._detail.back()
            tray.tray.hide()
            window.close()
            overlay.close()

    def test_friend_box_page(self):
        store = GameStore(self.folder/"state.json")
        roaming = [FriendRoamingPet(25, 30, "male") for _ in range(7)]
        profile = FriendProfile("그린", "macos", 1_766_000_000, 9, 1, 9, roaming, box="6ms71~mega_0001,10f3")
        older = FriendProfile("블루", "macos", 1_766_000_000, 9, 1, 9, roaming[:3])
        store.friends = [FriendEntry("a", "", cached_profile=profile), FriendEntry("b", "", cached_profile=older)]
        store.seen_species_ids.add(6)
        with patch.object(GameStore, "publish_my_profile") as publish, patch.object(GameStore, "refresh_all_friends") as fetch:
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            page = window._friend_box

            def words(widget):
                return [x.text() for x in widget.findChildren(QLabel) if not x.isHidden()]

            window._tabs.setCurrentIndex(3)
            fetch.assert_called_once()  # friends are up to date when they come into view
            buttons = [b for b in window._friends_content.findChildren(QPushButton) if "›" in b.text()]
            self.assertEqual(len(buttons), 1)
            self.assertIn(hidden_note(6, is_shared=False), words(window._friends_content))
            buttons[0].click()
            self.assertIs(window._pages.currentWidget(), page)
            cells = [c for c in page.scroll.widget().findChildren(QFrame) if c.objectName() == "friendPet"]
            self.assertEqual(len(cells), 9)  # more than the five on the card
            self.assertEqual([c.findChild(PokemonThumbLabel)._still for c in cells], [False]*7 + [True]*2)
            shown = page.scroll.widget()
            window.refresh_ui()
            self.assertIs(page.scroll.widget(), shown)
            QTest.mouseClick(cells[7], Qt.MouseButton.LeftButton)
            self.assertIs(window._pages.currentWidget(), window._detail)
            title = " ".join(words(window._detail))
            species = PokemonCatalog.shared().species(6)
            for part in (species.special_form("mega_0001").display_name(species), "♂", "✨"):
                self.assertIn(part, title)
            window._detail.open(5)  # an evolution
            window._detail.back()
            self.assertIs(window._pages.currentWidget(), page)
            self.assertIs(page.scroll.widget(), shown)
            store.friends[0].cached_profile.box = "10f3"
            window.refresh_ui()
            self.assertIsNot(page.scroll.widget(), shown)
            page.back()
            self.assertIs(window._pages.currentWidget(), window._tabs)
            window._friend_box.open("a")
            store.friends = []
            window.refresh_ui()
            self.assertIs(window._pages.currentWidget(), window._tabs)

            # Friends see the roaming party only, until the switch is turned on
            share = store.friend_share
            share.sharing_enabled, share.last_published_at = True, 1.0
            window._render_friends()
            self.assertFalse(window._chk_share_box.isChecked())
            window._pub_btn.click()  # saving the other fields does not change it
            self.assertIsNone(share.share_box)
            publish.reset_mock()
            window._chk_share_box.click()
            self.assertTrue(share.share_box and window._chk_share_box.isChecked() and publish.called)
            window._chk_share_box.click()
            self.assertIs(share.share_box, False)
            window.deleteLater()
            overlay.close()
            overlay.deleteLater()
            self.app.processEvents()

    def test_owned_sort(self):
        """By generation and Pokédex number at first, and a click changes it for good."""
        store = GameStore(self.folder/"state.json")
        species = ((906, 0, 5), (25, 100, 1), (6, 100, 4), (25, 90_000, 3), (152, 100, 2), (1, 100, 0))
        store.owned = [replace(store.owned[0], id=str(i), species_id=s, growth_ep=float(ep), hatched_at=float(born), active_form_id=None,
                               unlocked_form_ids=[], is_roaming=i < 2, is_shiny=False) for i, (s, ep, born) in enumerate(species)]
        self.assertEqual([(g, [p.id for p, _ in members]) for g, members in owned_groups(store.owned, "generation")],
                         [(1, ["5", "2", "3", "1"]), (2, ["4"]), (9, ["0"])])
        by_level = [p for p, _ in owned_groups(store.owned, "level")[0][1]]
        self.assertEqual(by_level[0].id, "3")
        self.assertEqual([p.level for p in by_level], sorted((p.level for p in store.owned), reverse=True))
        self.assertEqual([p.id for p, _ in owned_groups(store.owned, "newest")[0][1]], ["0", "2", "3", "4", "1", "5"])
        self.assertEqual(AppSettings.from_dict({}).owned_sort, "generation")
        self.assertEqual(AppSettings.from_dict({"ownedSort": "by color"}).owned_sort, "generation")
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            store.on_state_changed = window.refresh_ui

            def shown():
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                box = window._box_content
                cells = [c.toolTip() for c in box.findChildren(QFrame) if c.objectName() == "ownedPet"]
                return cells, [x.text() for x in box.findChildren(QLabel) if x.text() in heads]

            def press(text):
                button = next(b for b in window._box_content.findChildren(QPushButton) if b.text() == text)
                QTest.mouseClick(button, Qt.MouseButton.LeftButton)

            heads = [L(f"{g}세대", f"Gen {g}") for g in range(1, 10)]
            names = [p.display_name for p in store.owned]
            window._tabs.setCurrentIndex(1)
            window.refresh_ui()
            self.assertEqual(shown(), ([names[i] for i in (5, 2, 3, 1, 4, 0)], [heads[0], heads[1], heads[8]]))
            if REAL_LETTERS:
                self.assertLessEqual(window._box_content.minimumSizeHint().width(), 366)
            press(L("레벨순", "Level"))
            self.assertEqual(shown(), ([p.display_name for p in by_level], []))
            press(L("최근순", "Newest"))
            self.assertEqual(shown(), ([names[i] for i in (0, 2, 3, 4, 1, 5)], []))
            self.assertEqual([p.id for p in store.owned], list("012345"))  # the lead stays the lead
            self.assertEqual(GameStore(self.folder/"state.json").settings.owned_sort, "newest")
            window.deleteLater()
            overlay.close()
            overlay.deleteLater()
            self.app.processEvents()

    def test_owned_tab(self):
        """The Party tab lists everyone like the Pokédex, and the page of a Pokémon has all its buttons."""
        store = GameStore(self.folder/"state.json")
        species = (6, 133, 25, 143, 94, 1)
        store.owned = [replace(store.owned[0], id=str(i), species_id=s, gender="male", growth_ep=100.0, active_form_id=None,
                               unlocked_form_ids=[], is_roaming=i < 2, is_shiny=False) for i, s in enumerate(species)]
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            store.on_state_changed = window.refresh_ui
            store.on_ceremony = None  # the dialog would wait for a click
            page = window._detail

            def clean():
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

            def cells():
                clean()
                return [c for c in window._box_content.findChildren(QFrame) if c.objectName() == "ownedPet"]

            def words(widget):
                return [x.text() for x in widget.findChildren(QLabel)]

            def buttons():
                clean()
                return {b.text(): b for b in page.scroll.widget().findChildren(QPushButton)}

            def press(text):
                QTest.mouseClick(next(b for t, b in buttons().items() if text in t), Qt.MouseButton.LeftButton)
                clean()

            store.settings.owned_sort = "newest"  # all born together, so they stay in the order of the list
            window._tabs.setCurrentIndex(1)
            self.assertEqual(len(cells()), 6)
            if REAL_LETTERS:
                self.assertLessEqual(window._box_content.minimumSizeHint().width(), 366)
            self.assertEqual([("👑" in words(c)) for c in cells()], [True] + [False] * 5)
            self.assertFalse(any("▲" in words(c) for c in cells()))
            store.inventory.evo_items = {"water-stone": 1}
            window.refresh_ui()
            self.assertEqual([("▲" in words(c)) for c in cells()], [False, True, False, False, False, False])

            # Sending out and resting stay one click away, and nobody changes places
            QTest.mouseClick(cells()[3].findChild(QPushButton), Qt.MouseButton.LeftButton)
            self.assertTrue(store.owned[3].is_roaming)
            self.assertFalse(page.is_open)
            self.assertEqual([p.id for p in store.owned], list("012345"))

            QTest.mouseClick(cells()[1], Qt.MouseButton.LeftButton)
            self.assertIs(window._pages.currentWidget(), page)
            press(L("쉬기", "Rest"))
            self.assertFalse(store.owned[1].is_roaming)
            press("→")  # the Water Stone
            self.assertEqual((store.owned[1].species_id, store.inventory.count("water-stone")), (134, 0))
            self.assertFalse(any("→" in t for t in buttons()))
            press(L("대표로 지정", "Set as Lead"))
            self.assertEqual((store.owned[0].id, store.owned[0].is_roaming), ("1", True))
            self.assertFalse(any("👑" in t for t in buttons()))
            page.back()

            store.inventory.mega_stones, store.inventory.rare_candies = 1, 1
            page.open(6, "0")
            level = next(p for p in store.owned if p.id == "0").level
            press("🍬")
            self.assertEqual(next(p for p in store.owned if p.id == "0").level, level + 5)
            self.assertFalse(any("🍬" in t for t in buttons()))
            press("X")
            self.assertEqual(len(next(p for p in store.owned if p.id == "0").unlocked_form_ids), 1)

            # Sending one away asks first, and leaving the page takes the question back
            press(L("박사님께 보내기", "Send to Professor"))
            press(L("취소", "Cancel"))
            press(L("박사님께 보내기", "Send to Professor"))
            page.back()
            page.open(6, "0")
            self.assertFalse(any(t == L("보내기", "Confirm") for t in buttons()))
            self.assertEqual(len(store.owned), 6)
            press(L("박사님께 보내기", "Send to Professor"))
            QTest.mouseClick(buttons()[L("보내기", "Confirm")], Qt.MouseButton.LeftButton)
            self.assertFalse(page.is_open)
            self.assertEqual((len(store.owned), len(cells())), (5, 5))

            # The last one cannot leave
            store.owned = store.owned[:1]
            page.open(store.owned[0].species_id, store.owned[0].id)
            self.assertFalse(any(L("박사님", "Professor") in t for t in buttons()))
            page.back()
            window.deleteLater()
            overlay.close()
            overlay.deleteLater()
            self.app.processEvents()

    def test_fusion_buttons(self):
        """Fusing, Ultra Necrozma and separating from the pages of both Pokémon, and the shop row of a key item."""
        store = GameStore(self.folder/"state.json")
        species = (800, 791, 25)
        store.owned = [replace(store.owned[0], id=str(i), species_id=s, gender="genderless", growth_ep=100.0, active_form_id=None,
                               unlocked_form_ids=[], is_roaming=i == 0, is_shiny=False) for i, s in enumerate(species)]
        store.inventory.evo_items = {}
        store.coins = 1000
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlay(store, Sprites())
            store.on_pokemon_transformed = overlay.celebrate_transform
            store.on_overlay_config_changed = overlay.sync_actors
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            store.on_state_changed = window.refresh_ui
            page = window._detail

            def buttons(widget):
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                return {b.text(): b for b in widget.findChildren(QPushButton)}

            def words(widget):
                return " ".join(x.text() for x in widget.findChildren(QLabel))

            def press(text):
                QTest.mouseClick(next(b for t, b in buttons(page.scroll.widget()).items() if text in t), Qt.MouseButton.LeftButton)

            row = window._make_evo_shop_row(next(i for i in FUSION_ITEMS if i.item_id == "n-solarizer"))
            self.assertIn("→", words(row))
            QTest.mouseClick(next(iter(buttons(row).values())), Qt.MouseButton.LeftButton)
            self.assertEqual((store.coins, store.inventory.count("n-solarizer")), (0, 1))
            row = window._make_evo_shop_row(next(i for i in FUSION_ITEMS if i.item_id == "n-solarizer"))
            self.assertEqual(buttons(row), {})  # neither bought again nor sold
            # The key items have a tab of their own
            def shop(tab):
                buttons(window._shop_content)[tab].click()
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                return words(window._shop_content)

            window._render_shop()
            key_items = (L("유전자쐐기", "DNA Splicers"), L("운석 (노말폼)", "Meteorite (Normal Forme)"),
                         L("굴레의항아리", "Prison Bottle"), L("큰백금옥", "Griseous Core"))
            store.coins, store.egg.current_ep = 1000, 90_000
            window._render_shop()
            shown = shop(L("일반 상점", "General"))
            self.assertTrue(L("알부화캡슐토이", "Roto Hatch") in shown and "75%" in shown and L("오늘 ", "Today ") not in shown)
            for used in (1, 2, 3):
                self.assertTrue(store.buy_item("rotoHatch"))
                window._render_shop()
                shown = shop(L("일반 상점", "General"))
                self.assertIn(L(f"오늘 {used}/3", f"Today {used}/3"), shown)
            sold_out = next(b for b in window._shop_content.findChildren(QPushButton) if b.text() == L("내일 또", "Tomorrow"))
            self.assertFalse(sold_out.isEnabled())
            store.coins = 0
            shown = shop(L("진화 상점", "Evolution"))
            self.assertTrue(L("연결의끈", "Linking Cord") in shown.replace("연결의 끈", "연결의끈") and not any(name in shown for name in key_items))
            shown = shop(L("기타 상점", "Other"))
            self.assertTrue(all(name in shown for name in key_items) and L("불꽃의돌", "Fire Stone") not in shown)
            if REAL_LETTERS:
                self.assertLessEqual(window._shop_content.minimumSizeHint().width(), 368)

            # Deoxys: the button of a meteorite, and the way back
            store.owned[2] = replace(store.owned[2], species_id=386)
            store.inventory.evo_items.update({"meteorite-attack": 1, "meteorite-normal": 1})
            page.open(386, "2")
            press(L("→ 어택폼", "→ Attack Forme"))
            self.assertEqual(store.owned[2].active_form_id, "change_0001")
            shown = buttons(page.scroll.widget())
            self.assertFalse(any(L("일반 폼", "Base Form") in t or L("→ 어택폼", "→ Attack Forme") in t for t in shown))
            press(L("→ 노말폼", "→ Normal Forme"))
            self.assertIsNone(store.owned[2].active_form_id)
            page.back()
            # Hoopa and the others need one item for both ways
            store.owned[2] = replace(store.owned[2], species_id=720)
            store.inventory.evo_items["prison-bottle"] = 1
            page.open(720, "2")
            press(L("🏺 → 굴레를 벗어난 후파", "🏺 → Hoopa Unbound"))
            self.assertEqual(store.owned[2].active_form_id, "change_0001")
            press(L("🏺 → 굴레에 빠진 후파", "🏺 → Hoopa Confined"))
            self.assertIsNone(store.owned[2].active_form_id)
            page.back()

            store.inventory.evo_items["ultranecrozium-z"] = 1
            page.open(800, "0")
            press("🧬")
            self.assertEqual((store.owned[0].active_form_id, store.owned[0].fused_partner_id), ("fusion_0001", "1"))
            self.assertEqual(overlay.actors["0"].active_form_id, "fusion_0001")
            self.assertIn("🧬", overlay.actors["0"].bubble_text)
            self.assertFalse(any(L("박사님", "Professor") in t for t in buttons(page.scroll.widget())))
            press("🧬 →")
            self.assertEqual(store.owned[0].active_form_id, "fusion_0003")
            press("🧬 →")
            self.assertEqual(store.owned[0].active_form_id, "fusion_0001")
            page.back()

            # Its long name stays inside the window among the Pokémon to send on an expedition that suits it
            store.owned[0].is_roaming = False
            window._selected_exp_dest = "cerulean_cave"
            window._tabs.setCurrentIndex(1)
            window._render_box()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            choice = next(b for b in window._box_content.findChildren(QPushButton) if b.toolTip() == store.owned[0].display_name)
            self.assertIn(f" Lv.{store.owned[0].level}", choice.text())
            if REAL_LETTERS:
                self.assertLessEqual(window._box_content.minimumSizeHint().width(), 366)

            store.owned[0].is_roaming = True
            window._render_home()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            if REAL_LETTERS:
                self.assertLessEqual(window._home_content.minimumSizeHint().width(), 368)

            page.open(791, "1")
            self.assertIn(L("합체 중", "Fused"), words(page.scroll.widget()))
            self.assertEqual(list(buttons(page.scroll.widget()))[:1], [L("합체 풀기", "Separate")])
            press(L("합체 풀기", "Separate"))
            self.assertEqual((store.owned[0].active_form_id, store.owned[0].fused_partner_id), (None, None))
            self.assertIn(L("출동", "Roam"), buttons(page.scroll.widget()))
            page.back()
            window.deleteLater()
            overlay.close()
            overlay.deleteLater()
            self.app.processEvents()

    def test_start_with_windows(self):
        store, on = GameStore(self.folder/"state.json"), []

        def refuse(_):
            raise PermissionError

        with (patch.object(GameStore, "publish_my_profile"), patch.object(autostart, "is_available", lambda: True),
              patch.object(autostart, "is_on", lambda: bool(on)),
              patch.object(autostart, "set_on", lambda wish: on.append(1) if wish else on.clear())):
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            box, hint = window._chk_start, window._start_hint
            window._tabs.setCurrentWidget(window._settings_tab)
            self.assertFalse(box.isChecked())
            box.click()
            self.assertEqual((on, box.isChecked(), hint.isHidden()), ([1], True, True))
            on.clear()  # switched off in the Task Manager
            window.refresh_ui()
            self.assertFalse(box.isChecked())
            with patch.object(autostart, "set_on", refuse):
                box.click()
                self.assertEqual((on, box.isChecked(), hint.isHidden()), ([], False, False))
            box.click()
            self.assertEqual((on, box.isChecked(), hint.isHidden()), ([1], True, True))
            for language in ("en", "ko"):
                window._lang_combo.setCurrentIndex(window._lang_combo.findData(language))
                self.assertEqual(box.text(), {"en": "Start with Windows", "ko": "컴퓨터를 켜면 자동으로 실행"}[language])
            window._lang_combo.setCurrentIndex(window._lang_combo.findData("system"))
            window.deleteLater()
            overlay.close()
            overlay.deleteLater()
            self.app.processEvents()

    def test_detail_page(self):
        store = GameStore(self.folder/"state.json")
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlay(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            page, pet = window._detail, store.owned[0]

            def texts(widget):
                return [label.text() for label in widget.findChildren(QLabel)]

            window._tabs.setCurrentIndex(1)
            cell = next(c for c in window._box_content.findChildren(QFrame) if c.objectName() == "ownedPet" and pet.display_name in c.toolTip())
            QTest.mouseClick(cell, Qt.MouseButton.LeftButton)
            self.assertIs(window._pages.currentWidget(), page)
            self.assertIn(f"Lv.{pet.level}", texts(page))
            shown = page.scroll.widget()
            window.refresh_ui()
            self.assertIs(page.scroll.widget(), shown)  # nothing changed, so the picture keeps moving
            page.back()
            self.assertIs(window._pages.currentWidget(), window._tabs)

            store.discovered_species_ids = {133}
            store.seen_species_ids = {134}
            page.open(133)
            self.assertIn("#0133  " + L("1세대", "Gen 1"), texts(page))
            self.assertEqual(texts(page).count("???"), 7)
            cells = [c for c in page.findChildren(QFrame) if c.objectName() == "cell"]
            self.assertEqual(len(cells), 9)
            QTest.mouseClick(cells[1], Qt.MouseButton.LeftButton)
            self.assertNotEqual(page.pages[-1][0], 133)
            for _ in range(5):  # going back and forth between evolutions
                for i in (0, 1):
                    cells = [c for c in page.scroll.widget().findChildren(QFrame) if c.objectName() == "cell"]
                    QTest.mouseClick(cells[i], Qt.MouseButton.LeftButton)
            self.assertNotEqual(page.pages[-1][0], 133)
            QTest.mouseClick(page.back_btn, Qt.MouseButton.LeftButton)
            self.assertIs(window._pages.currentWidget(), window._tabs)
            page.open(pet.species_id, pet.id)
            for species_id in (134, 135, 134):
                page.open(species_id)
            page.back()
            self.assertEqual(page.pages, [(pet.species_id, pet.id)])  # one step back to the owned Pokémon
            for species_id, generation in ((384, 3), (869, 8), (1, 1), (599, 5)):
                page.open(species_id)
                self.assertIn(f"#{species_id:04d}  " + L(f"{generation}세대", f"Gen {generation}"), texts(page))
                self.assertFalse(window.grab().isNull())
            while page.is_open:
                page.back()

            # The party list keeps working while a Pokémon is away
            pet.is_roaming = False
            store.start_expedition("viridian_forest", [pet.id])
            self.assertTrue(store.is_on_expedition(pet.id))
            window.refresh_ui()
            cells = [c for c in window._box_content.findChildren(QFrame) if c.objectName() == "ownedPet"]
            self.assertGreaterEqual(len(cells), len(store.owned))

            # A second team, and each button works on its own team
            def press(text):
                next(b for b in window._box_content.findChildren(QPushButton) if text in b.text() and b.isEnabled()).click()
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                window.refresh_ui()
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.assertEqual([b for b in window._box_content.findChildren(QPushButton) if b.text() == L("한 팀 더 보내기", "Send another team")], [])
            other = replace(pet, id="other", species_id=16)
            store.owned.append(other)
            store.inventory.evo_items["explorer-kit"] = 1
            window.refresh_ui()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            press(L("한 팀 더 보내기", "Send another team"))
            taken = next(b for b in window._box_content.findChildren(QPushButton) if L("상록숲", "Viridian Forest") in b.text())
            self.assertFalse(taken.isEnabled())
            press(L("포니광야", "Poni Plains"))
            window._selected_exp_pets = [other.id]
            window.refresh_ui()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            if REAL_LETTERS:
                self.assertLessEqual(window._box_content.minimumSizeHint().width(), 368)
            press(L("탐험 출발", "Depart"))
            self.assertEqual([e.destination_id for e in store.expeditions], ["viridian_forest", "poni_plains"])
            store.expeditions = [store.expeditions[0], replace(store.expeditions[1], started_at=0, ends_at=1)]
            window.refresh_ui()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            press(L("보상 받기", "Claim"))
            self.assertEqual([e.destination_id for e in store.expeditions], ["viridian_forest"])
            press(L("취소", "Cancel"))
            self.assertEqual(store.expeditions, [])
            window.deleteLater()
            overlay.close()
            overlay.deleteLater()
            self.app.processEvents()
