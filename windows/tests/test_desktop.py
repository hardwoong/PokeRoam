"""Qt integration tests run on Windows CI with temporary saves and in-memory test art."""
import os
import random
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QBuffer, Qt, QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPixmap
    from PySide6.QtWidgets import QApplication, QFrame, QLabel, QWidget
except ModuleNotFoundError as exc:
    if exc.name != "PySide6" or os.environ.get("REQUIRE_QT"):
        raise
    raise unittest.SkipTest("Install PySide6 to run Qt integration tests")

from pokeroam import desktop_games, sprite_manager
from pokeroam.catalog import PokemonCatalog
from pokeroam.front_art import build_clips, opaque_rect
from pokeroam.game_state import GameStore
from pokeroam.game_window import game_card
from pokeroam.overlay import RoamingOverlayWindow
from pokeroam.sprite_manager import ParsedAnimClip, PokemonSpriteSet, QtSpriteManager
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
        self.overlay = RoamingOverlayWindow(self.store, Sprites())
        self.overlay.sync_actors()
        self.games = self.overlay.games
        self.games.visible = lambda point: True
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
        for kind, coins in [("visitor",3), ("ditto",4), ("snorlax",4), ("balloon",5)]:
            self.games.prepare(kind,time.monotonic(),"common")
            self.assertIsNotNone(self.games.event)
            self.assertFalse(self.overlay.grab().isNull())
            before = self.store.coins
            for _ in range(10):
                self.games.click(self.games.pos)
            self.assertEqual(self.store.coins-before, coins)
            self.assertIsNone(self.games.event)

    def test_event_mark(self):
        from pokeroam.tray_ui import TrayController
        tray = TrayController(self.store, None, lambda: None)
        self.games.on_event = tray.show_event_mark
        plain, marked = (icon.cacheKey() for icon in tray._icons)
        self.assertNotEqual(tray._icons[0].pixmap(64).toImage(), tray._icons[1].pixmap(64).toImage())
        self.games.prepare("snorlax", time.monotonic())
        self.assertTrue(tray._mark_timer.isActive() and tray._mark_shown)
        self.assertEqual(tray.tray.icon().cacheKey(), marked)
        tray._blink()
        self.assertEqual(tray.tray.icon().cacheKey(), plain)
        self.games.cancel_event()
        self.assertFalse(tray._mark_timer.isActive() or tray._mark_shown)
        self.assertEqual(tray.tray.icon().cacheKey(), plain)
        tray.tray.hide()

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
        self.assertFalse(self.overlay.grab().isNull())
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

    def test_replaced_label_does_not_block_others(self):
        import shiboken6
        species = PokemonCatalog.shared().species(6)
        form = next(f for f in species.special_forms if f.kind == "gmax")
        (self.folder / "animated" / f"front_{form.front_sprite_id}_normal.png").write_bytes(png(picture()))
        old, new = (PokemonThumbLabel(species, False, self.sprites, special_form=form, animated=True) for _ in range(2))
        shiboken6.delete(old)
        self.drain(lambda: not new.pixmap().isNull())

    def test_guide(self):
        from pokeroam.guide_view import items, picture, sections
        entries = [item for section in sections() for item in items(section)]
        self.assertEqual(len(sections()), 11)
        self.assertTrue(all(not picture(item["image"]).isNull() for item in entries if "image" in item))
        for item in entries:
            self.assertEqual("ko" in item, "en" in item)
            self.assertEqual("valueKo" in item, "valueEn" in item)
        store = GameStore(self.folder/"state.json")
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlayWindow(store, Sprites())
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

    def test_detail_page(self):
        store = GameStore(self.folder/"state.json")
        with patch.object(GameStore, "publish_my_profile"):
            overlay = RoamingOverlayWindow(store, Sprites())
            window = DashboardWindow(store, self.sprites, lambda: None, overlay.games, lambda: None)
            page, pet = window._detail, store.owned[0]

            def texts(widget):
                return [label.text() for label in widget.findChildren(QLabel)]

            window._tabs.setCurrentIndex(1)
            name = next(n for n in window._box_content.findChildren(QLabel) if pet.display_name in n.text())
            QTest.mouseClick(name, Qt.MouseButton.LeftButton)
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
            self.assertEqual(texts(page).count("???"), 7)
            cells = [c for c in page.findChildren(QFrame) if c.objectName() == "cell"]
            self.assertEqual(len(cells), 9)
            QTest.mouseClick(cells[1], Qt.MouseButton.LeftButton)
            self.assertEqual(len(page.pages), 2)
            self.assertNotEqual(page.pages[-1][0], 133)
            for species_id in (384, 869, 1):
                page.open(species_id)
                self.assertFalse(window.grab().isNull())
            while page.is_open:
                page.back()

            # The party list keeps working while a Pokémon is away
            pet.is_roaming = False
            store.start_expedition("viridian_forest", [pet.id])
            self.assertTrue(store.is_on_expedition(pet.id))
            window.refresh_ui()
            rows = [r for r in window._box_content.findChildren(QFrame) if r.objectName() == "petRow"]
            self.assertGreaterEqual(len(rows), len(store.owned))
            window.deleteLater()
            overlay.close()
            overlay.deleteLater()
            self.app.processEvents()
