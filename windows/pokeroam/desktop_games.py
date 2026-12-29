"""Desktop sessions use overlay coordinates and the existing 30 Hz tick."""
from __future__ import annotations

import math
import random
import sys
import time
from collections import namedtuple
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QCursor, QColor, QPixmap
from PySide6.QtWidgets import QApplication

from .catalog import PokemonCatalog
from .game_window import EdgeRace, Playfield, sprite, label, GOLD, MINT, WHITE
from .l10n import L
from .minigames import (BALLOON_REWARD, BITE_SECONDS, DIFFICULTY, DITTO_REWARDS, EVENTS, FISH, INTERVAL,
                        SNORLAX_REWARD, STONES, VISITORS, Ticket, enabled, visitor_pool, weighted)


Part = namedtuple("Part", "key bounds")  # The key is different whenever the picture is
SHIELD = 300  # Clicks in a square of this size around an event do not reach the window behind it


def box(x, y, w, h):
    return QRect(int(x-w/2), int(y-h/2), w, h)


_POND_FRAMES = None


def _build_pond_frames():
    """Four 104x68 frames side by side in pond.png (EpicDay's HGSS-style public tiles)."""
    global _POND_FRAMES
    if _POND_FRAMES is None:
        folders = [getattr(sys, "_MEIPASS", None), Path(__file__).resolve().parent]
        strips = (QPixmap(str(Path(d) / "pond.png")) for d in folders if d)
        strip = next((s for s in strips if not s.isNull()), QPixmap())
        _POND_FRAMES = [strip.copy(x, 0, 104, 68) for x in range(0, strip.width(), 104)]
    return _POND_FRAMES


class DesktopGames:
    _plan = _bite = None
    on_mark = None  # called with the new mark when it changes
    above = False  # True while the notice belongs to a catch made from the tray icon, the pond may be covered

    def __init__(self, overlay):
        self.overlay, self.store = overlay, overlay.store
        self.selected = self.play = self.event = self.loading = None
        self.pond = self.fisher = self.bite = self.notice = None
        self.last = time.monotonic()
        self.schedule(self.last)

    @property
    def plan(self):
        """The next event as (kind, sprites, visitor tier). It is loaded already and waits for the user."""
        return self._plan

    @plan.setter
    def plan(self, plan):
        self._set("_plan", plan)

    @property
    def bite(self):
        """The reward ticket of the fish on the hook."""
        return self._bite

    @bite.setter
    def bite(self, ticket):
        self._set("_bite", ticket)

    @property
    def mark(self):
        """What a click on the tray icon is for: "bite", "event" or None. A fish is gone in a moment, so it goes first."""
        return "bite" if self._bite else "event" if self._plan else None

    def _set(self, name, value):
        before = self.mark
        setattr(self, name, value)
        if self.mark != before and self.on_mark:
            self.on_mark(self.mark)

    @property
    def settings(self):
        return self.store.settings.mini_games

    @property
    def difficulty(self):
        value = self.settings.get("difficulty")
        return value if value in DIFFICULTY else "normal"

    def pet(self, pid):
        return next((p for p in self.store.roaming_pokemon if p.id == pid), None)

    def sound(self):
        if self.settings.get("soundEnabled"):
            QApplication.beep()

    def schedule(self, now):
        self.frequency = self.settings.get("frequency", "normal")
        self.due = now+random.uniform(*INTERVAL.get(self.frequency, INTERVAL["normal"]))

    def settings_changed(self):
        now = time.monotonic()
        if self.frequency != self.settings.get("frequency", "normal"):
            if now < self.due:  # An event that is ready already stays
                self.schedule(now)
            self.frequency = self.settings.get("frequency", "normal")
        if self.loading and not enabled(self.settings, self.loading[0]):
            self.loading = None
        if self.plan and self.plan[0] not in self.kinds():
            self.plan = None
        if self.event and not enabled(self.settings, self.kind):
            self.cancel_event()

    def kinds(self):
        """The events that are switched on. Two of them need a Pokémon on the desktop."""
        return [k for k in EVENTS if enabled(self.settings, k)
                and (k in ("visitor", "snorlax") or self.store.roaming_pokemon)]

    def cancel_event(self):
        ticket, self.event = self.event, None
        if ticket:
            ticket.settle()

    @property
    def in_use(self):
        """True while a restart of the app would take something away from the user."""
        return bool(self.play or self.pond or self.event or self.plan or self.notice or self.overlay.dragged_id is not None)

    def reset(self):
        self.cancel_event()
        self.close_pond()
        if self.play:
            self.play.close()
        self.notice = None

    def reserved(self, pid):
        return self.fisher == pid or bool(self.play and self.play.actor.pet_id == pid)

    def frozen(self, pid):
        return self.reserved(pid) or bool(self.event and self.target == pid)

    def area(self):
        return self.areas()[0]

    def areas(self):
        """All monitors, the one with the cursor first."""
        cursor = QCursor.pos()
        return [QRect(m.area) for m in sorted(self.overlay.monitors, key=lambda m: not m.full.contains(cursor))]

    def launch(self, kind, pid, dashboard):
        if self.store.settings.is_hidden_by_boss_key:
            return
        if kind == "pond":
            if self.pond:
                self.close_pond()
                self.store._emit_state_changed()
            else:
                area = self.area()
                self.pond = QRect(area.right()-233, area.bottom()-163, 208, 136)
                dashboard.hide()
            return
        actor = self.overlay.actors.get(pid)
        if self.play or not actor or not actor.sprite_set or not self.pet(pid):
            return
        self.cancel_event()
        if self.fisher == pid:
            self.release()
        elif self.bite:
            self.next_bite(time.monotonic())
        if kind == "race":
            self.play = EdgeRace(self, actor, getattr(dashboard, "previous_work_window", None))
            self.play.show()
            self.play.target.activateWindow()
            self.play.target.setFocus()
            dashboard.hide()
            return
        dashboard.hide()
        self.play = Playfield(self, kind, actor)
        self.play.show()
        self.play.activateWindow()
        self.play.setFocus()

    def release(self):
        if self.bite:
            self.bite.settle()
        self.fisher = self.bite = None

    def close_pond(self):
        self.release()
        self.pond = None

    def drop(self, actor):
        if not self.pond or self.play or actor.is_guest or not self.pond.adjusted(-22,-20,22,20).contains(
                QPoint(int(actor.x), int(actor.y))):
            return
        self.release()
        self.fisher = actor.pet_id
        self.next_bite(time.monotonic())

    def next_bite(self, now):
        if self.bite:
            self.bite.settle()
        self.bite = None
        self.bite_at = now + random.uniform(120, 300)

    def show(self, text, pos, now, reveal=None, above=False):
        self.notice, self.above = (text, pos, now, reveal), above
        self.sound()

    def catch(self, now, above=False):
        result = weighted(FISH)
        coins = FISH[result][1]
        item = None
        if result == "rareItem":
            item = "rare-candy" if random.random() < .5 else random.choice(STONES)+"-stone"
        names = {"trash": L("장화", "Boot"), "commonFish": L("물고기", "Fish"),
                 "rareFish": L("희귀 물고기", "Rare fish"), "bigFish": L("대어", "Big fish"),
                 "treasure": L("보물상자", "Treasure"), "rareItem": item}
        record = self.store.mini_game_stats["records"].setdefault("fishing."+result, {})
        record["shown"] = record.get("shown", 0)+1
        self.bite.settle(coins, seconds=now-self.bite_at, item=item)
        self.next_bite(now)
        self.show(f"{names[result]}  +{coins}", self.pond.center(), now, above=above)

    def step(self, now, dt):
        if now-self.last > 10:
            self.reset()
        self.last = now
        if self.notice and now-self.notice[2] > 1.8:
            self.notice = None
        self.settings_changed()
        if self.play:
            if self.overlay.actors.get(self.play.actor.pet_id) is not self.play.actor:
                self.play.close()
            else:
                self.play.step(now, dt)
            return
        if self.fisher and self.fisher not in self.overlay.actors:
            self.release()
        if self.event:
            if now >= self.deadline or (self.target and self.target not in self.overlay.actors):
                self.cancel_event()
            elif self.kind == "balloon":
                self.pos = self.anchor+QPoint(0, int(-130+105*(now-self.started)/(self.deadline-self.started)))
            return
        self.plan_event(now)
        if self.fisher and now >= self.bite_at:
            if not self.bite:
                self.bite = Ticket(self.store, "fishing.bite")
                self.bite_at = now
                self.bite_end = now+BITE_SECONDS*DIFFICULTY[self.difficulty][0]
                self.sound()
            elif now >= self.bite_end:
                self.next_bite(now)

    def plan_event(self, now):
        """Loads the next event when it is time. It then waits, so nothing is missed behind other windows."""
        if self.loading and now-self.loading[1] > 7:
            self.loading = None
            self.due = now+random.uniform(30, 60)
        if now < self.due or self.plan or self.loading:
            return
        kinds = self.kinds()
        if kinds:
            self.prepare(random.choices(kinds, [EVENTS[k] for k in kinds])[0], now)

    def prepare(self, kind, now, tier=None):
        self.loading = token = (kind, now)

        def ready(art, tier=None):
            if self.loading is token:
                self.loading = None
                self.plan = (kind, art, tier)

        cat = PokemonCatalog.shared()
        if kind == "balloon":
            ready(None)
        elif kind == "visitor":
            tier = tier or weighted(VISITORS)
            used = {a.species_id for a in self.overlay.actors.values()}
            pool = visitor_pool(cat, used, tier)
            cached = self.overlay.sprites.cached_species()
            choices = [(random.choice(pool), tier)] if pool else []
            for key in dict.fromkeys((tier, "common")):
                local = [s for s in visitor_pool(cat, used, key) if s.id in cached]
                random.shuffle(local)
                choices.extend((s, key) for s in local[:3])

            def attempt():
                if self.loading is not token:
                    return
                if not choices:
                    self.loading = None
                    self.due = now+random.uniform(30, 60)
                    return
                sp, key = choices.pop(0)
                def loaded(art):
                    if self.loading is not token:
                        return
                    if art and (key != "shiny" or self.overlay.sprites.has_shiny_frames(sp)):
                        ready(art, key)
                    else:
                        attempt()
                self.overlay.sprites.load_async(sp, key == "shiny", loaded)
            attempt()
        else:
            self.overlay.sprites.load_async(cat.species(132 if kind == "ditto" else 143), False, ready)

    def start_waiting(self):
        """A click on the tray icon. Returns False if nothing waits or it cannot be shown right now."""
        if self.event or self.play or self.overlay.dragged_id or self.store.settings.is_hidden_by_boss_key:
            return False
        now = time.monotonic()
        if self.bite and now <= self.bite_end:
            self.catch(now, above=True)
            return True
        if self.bite or not self.plan:
            return False
        plan, self.plan = self.plan, None
        return self.begin(*plan)

    def begin(self, kind, art, tier=None):
        o = self.overlay
        if not art and kind == "snorlax":
            art = next((a.sprite_set for a in o.actors.values() if a.sprite_set and not a.is_guest), None)
        if not art and kind in ("visitor", "snorlax"):
            return False
        areas = [a for a in (a.adjusted(86, 90, -86, -80) for a in self.areas()) if not a.isEmpty()]
        if not areas:
            return False
        area = areas[0]
        self.kind, self.art, self.target = kind, art, None
        scale, bonus = DIFFICULTY[self.difficulty]
        candidates = [a for a in o.actors.values() if not a.is_guest and a.sprite_set and not self.reserved(a.pet_id)]
        random.shuffle(candidates)
        if kind in ("ditto", "balloon"):
            for area, a in ((area, a) for area in areas for a in candidates):
                origin = QPoint(int(a.x), int(a.y))
                if area.contains(origin) and (kind != "balloon" or origin.y() >= area.top()+100):
                    self.target, self.anchor = a.pet_id, origin
                    break
            if not self.target:
                return False
        mouse = QCursor.pos()
        if kind != "balloon":
            for _ in range(50):
                pos = QPoint(random.randint(area.left(), area.right()), random.randint(area.top(), area.bottom()))
                if self.pond and self.pond.adjusted(-70, -70, 70, 70).contains(pos):
                    continue
                if kind == "ditto" and (pos-self.anchor).manhattanLength() > 410:
                    continue
                if any(math.hypot(pos.x()-a.x, pos.y()-a.y) < 85 for a in o.actors.values()):
                    continue
                if kind == "visitor" and (pos-mouse).manhattanLength() < 180:
                    continue
                self.pos = pos
                break
            else:
                return False
        if art or kind == "ditto":
            clip = (self.overlay.actors[self.target].sprite_set if kind == "ditto" else art).clip("Idle")
            self.size = int(max(clip.frame_width, clip.frame_height)*self.store.settings.sprite_scale)
        key = kind
        if kind == "visitor":
            if art.species_id in {a.species_id for a in o.actors.values()}:
                return False
            _, limit, reward = VISITORS[tier]
            d = self.pos-mouse
            duration = limit*scale+min(.4, max(0, math.hypot(d.x(), d.y())-420)*.00045)+.05
            key += "."+tier
        elif kind == "ditto":
            self.tell = {"easy": "face", "normal": "tint", "hard": "glitch" if art else "tint"}[self.difficulty]
            key += "."+self.tell
            duration = random.uniform(5, 8)*scale
            reward = DITTO_REWARDS[self.tell]
        elif kind == "snorlax":
            duration, reward = 5*scale, SNORLAX_REWARD
            party = self.store.roaming_pokemon
            bond = sum(p.friendship for p in party) / max(1, len(party))
            self.needed = math.ceil(8/(1+min(100, bond)*.0025))
            self.hits = 0
        else:
            duration, reward = 3.5*scale, BALLOON_REWARD
            self.pos = self.anchor-QPoint(0, 130)
        self.reward = int(reward*bonus+.5)
        self.started = time.monotonic()
        self.deadline = self.started+duration
        self.event = Ticket(self.store, key)
        self.schedule(self.started)
        return True

    def shields(self, pt):
        return bool(self.event) and self.shield().contains(pt)

    def shield(self):
        return box(self.pos.x(), self.pos.y(), SHIELD, SHIELD)

    def hit(self, pt):
        if self.event:
            radius = {"balloon": 30, "snorlax": 70}.get(self.kind, max(40, getattr(self, "size", 64)*.45+16))
            if (pt-self.pos).manhattanLength() <= radius*1.35:
                return "event"
            if self.kind == "ditto" and (pt-self.anchor).manhattanLength() <= radius*1.2:
                return "wrong"
        if self.pond and self.pond.contains(pt):
            if self.pond.right()-pt.x() < 30 and pt.y()-self.pond.top() < 30:
                return "close"
            if self.bite:
                return "bite"
        return None

    def click(self, pt):
        now = time.monotonic()
        hit = self.hit(pt)
        if hit == "close":
            self.close_pond()
        elif hit == "bite":
            if now <= self.bite_end:
                self.catch(now)
        elif hit == "wrong":
            self.cancel_event()
        elif hit == "event":
            if now > self.deadline:
                self.cancel_event()
                return True
            if self.kind == "snorlax":
                self.hits += 1
                if self.hits < self.needed:
                    return True
            ticket, self.event = self.event, None
            paid = ticket.settle(self.reward, seconds=now-self.started)
            self.show(f"+{paid}", self.pos, now, self.art if self.kind == "ditto" else None)
        return bool(hit)

    def looks(self, now):
        """What paint() will show and where, so that the overlay draws it again only after a change."""
        frame = int(time.monotonic()*8)  # The step that sprite() uses
        found = {}

        def add(name, key, *rects):
            area = QRect()
            for r in rects:
                area = area.united(r)
            found[name] = Part(key, area.adjusted(-3, -3, 3, 3))

        if self.pond:
            actor = self.overlay.actors.get(self.fisher)
            add("pond", (int(now/.45), bool(self.bite), actor and (frame, id(actor.sprite_set), int(math.sin(now*5)*4))),
                self.pond)
        if self.event:
            x, y = self.pos.x(), self.pos.y()
            add("shield", (x, y), self.shield())
            key, rects = (self.kind, x, y, frame), [box(x, y, 60, 60)]
            if self.kind == "balloon":
                rects.append(box(x, self.anchor.y()-172, 66, 58))
            elif self.kind == "snorlax":
                key += (self.hits,)
                rects += [box(x, y, 142, 150), box(x, y-89, 96, 30)]
            else:
                rects.append(box(x, y, self.size, self.size))
                a = self.overlay.actors.get(self.target) if self.kind == "ditto" else None
                if a:
                    key += (a.action, a.direction, self.tell == "glitch" and (now-self.started)%1.7 > 1.5)
            add("event", key, *rects)
        if self.notice:
            text, point, since, art = self.notice
            x, y, dy = point.x(), point.y(), int((now-since)*20)
            add("notice", (text, x, y, dy, art and frame), box(x, y, 76, 76), box(x, y, 60+2*dy, 60+2*dy),
                box(x, y-40-dy, max(68, len(text)*11), 29))
        return found

    def paint(self, p, now):
        p.setPen(Qt.PenStyle.NoPen)
        if self.pond:
            r = self.pond
            x, y = r.center().x(), r.center().y()
            frames = _build_pond_frames()
            if frames:
                p.drawPixmap(r, frames[int(now / 0.45) % len(frames)])
            label(p, QRect(r.right()-28, r.top(), 28, 28), "×")
            actor = self.overlay.actors.get(self.fisher)
            if actor:
                sprite(p, actor.sprite_set, x-64, y-10, 76)
                dy = int(math.sin(now*5)*4)
                p.fillRect(x+23, y+dy, 9, 14, QColor("#ff765d"))
                p.fillRect(x+23, y+dy+8, 9, 5, WHITE)
                if self.bite:
                    label(p, box(x+28, y-22, 60, 45), "!", GOLD, 20)
            else:
                label(p, box(x, y, 195, 40), L("포켓몬을 끌어오세요", "Drop a Pokémon here"))
        if self.event:
            x, y = self.pos.x(), self.pos.y()
            p.setPen(Qt.PenStyle.NoPen)  # The pond's labels leave theirs behind
            # Windows lets clicks through where a transparent window is empty. This backing catches a near miss.
            p.fillRect(self.shield(), QColor(0, 0, 0, 1))
            if self.kind == "balloon":
                top = self.anchor.y()-172
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ca4663"))
                p.drawEllipse(box(x, top, 66, 58))
                label(p, box(x, top, 66, 58), "!", WHITE, 17)
                p.fillRect(x-2, top+25, 4, max(2, y-top-25), QColor("#4e5667"))
                for dx in (-17, 10):
                    p.fillRect(x+dx, y, 7, 19, GOLD)
                p.fillRect(x-17, y-5, 34, 7, GOLD)
            elif self.kind == "snorlax":
                sprite(p, self.art, x, y, 142, "Sleep")
                p.fillRect(x-48, y-73, 96, 8, QColor("#23333f"))
                p.fillRect(x-48, y-73, int(96*self.hits/self.needed), 8, MINT)
                label(p, box(x, y-89, 94, 30), "Zzz", WHITE)
            elif self.kind == "ditto":
                a = self.overlay.actors.get(self.target)
                if a:
                    glitch = self.tell == "glitch" and (now-self.started)%1.7 > 1.5
                    sprite(p, self.art if glitch else a.sprite_set, x, y, self.size, a.action, a.direction)
                    if self.tell == "face":
                        p.fillRect(x-11, y-6, 22, 12, QColor("#e39dde"))
                        label(p, box(x, y, 40, 22), "·_·", QColor("#292036"))
                    elif self.tell == "tint":
                        p.setBrush(QColor(203, 100, 230, 65))
                        p.drawEllipse(box(x, y, self.size, self.size))
            else:
                sprite(p, self.art, x, y, self.size)
        if self.notice:
            text, point, since, art = self.notice
            x, y = point.x(), point.y()
            if art:
                sprite(p, art, x, y, 76)
            dy = int((now-since)*20)
            if self.settings.get("effectsEnabled", True):
                for i in range(7):
                    a = i*math.tau/7
                    p.fillRect(x+int(math.sin(a)*(24+dy)), y+int(math.cos(a)*(24+dy)), 5, 5, GOLD)
            r = box(x, y-40-dy, max(68, len(text)*11), 29)
            p.fillRect(r, QColor("#202d3a"))
            label(p, r, text, GOLD)
