"""A small focusable playfield. The desktop overlay itself never takes keyboard focus."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import Qt, QRect, QPoint
from PySide6.QtGui import QPainter, QColor, QFont, QCursor, QPolygon, QRegion
from PySide6.QtWidgets import QWidget, QApplication, QPushButton, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QFrame, QDialog, QCheckBox

from .minigames import Berry, Race, Ticket, EVENTS, INTERVAL, DIFFICULTY, today_base
from .l10n import L
from .win_desktop import restore_work_window

CENTER = Qt.AlignmentFlag.AlignCenter
GOLD = QColor("#ffda69")
MINT = QColor("#75e4bd")
WHITE = QColor("#f1f5fa")


def label(p, box, text, color=WHITE, size=10):
    p.setPen(color)
    p.setFont(QFont("Malgun Gothic", size, QFont.Weight.Bold))
    p.drawText(box, CENTER, text)


def sprite(p, art, x, y, size, action="Idle", direction=0):
    clip = art.clip(action) if art else None
    image = clip.frame(direction, int(time.monotonic()*8)) if clip else None
    if image is None or image.isNull():
        return False
    wh = image.size().scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, image.width() > wh.width())
    p.drawPixmap(QRect(int(x-wh.width()/2), int(y-wh.height()/2), wh.width(), wh.height()), image, image.rect())
    return True


class Playfield(QWidget):
    def __init__(self, manager, kind, actor):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint |
                        Qt.WindowType.FramelessWindowHint)
        self.manager, self.kind, self.actor = manager, kind, actor
        self.setFixedSize(620, 418)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(area.center().x()-310, area.bottom()-self.height()-12)
        self.team = [actor.sprite_set]
        self.quit = QPushButton("×", self)
        self.quit.setGeometry(577, 6, 34, 30)
        self.quit.clicked.connect(self.close)
        self.again = QPushButton(L("다시 하기", "Play again"), self)
        self.again.setGeometry(242, 220, 136, 36)
        self.again.clicked.connect(self.restart)
        for b in (self.quit, self.again):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet("background: #344659; color: white; border-radius: 7px; font-weight: bold")
        self.restart()

    def restart(self):
        pet = self.manager.pet(self.actor.pet_id)
        if not pet:
            self.close()
            return
        self.round = Berry()
        self.ticket = Ticket(self.manager.store, self.kind)
        self.start_at = time.monotonic()+2.4
        self.dragging = False
        self.result = ""
        self.again.hide()
        self.setFocus()

    def step(self, now, dt):
        if self.result:
            if now > self.close_at:
                self.close()
            return
        if now >= self.start_at:
            r = self.round
            r.step(dt)
            if r.time >= r.duration:
                coins, score = r.result()
                paid = self.ticket.settle(coins or None, score)
                detail = L(f"{score}점 · 최고 콤보 {r.best}", f"{score} pts · Best combo {r.best}")
                self.result = f"{detail}    +{paid}"
                self.close_at = now+15
                self.again.show()
                if paid:
                    self.manager.sound()
        self.update()

    def closeEvent(self, event):
        self.manager.play = None
        self.ticket.settle()
        self.manager.hold()
        self.deleteLater()
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            return
        k = event.key()
        if k == Qt.Key.Key_Escape:
            self.close()
        elif self.result and k == Qt.Key.Key_Return:
            self.restart()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and isinstance(self.round, Berry):
            self.dragging = True
            self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.round.goal = max(24, min(596, event.position().x()))

    def mouseReleaseEvent(self, event):
        self.dragging = False

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), QColor("#182337"))
            self.paint_berry(p, self.round)
            wait = self.start_at-time.monotonic()
            if wait > 0 or self.result:
                p.fillRect(QRect(60, 137, 500, 134), QColor("#ed111b29"))
                label(p, QRect(60, 147, 500, 63), self.result or str(int(wait)+1), GOLD, 16)
        finally:
            p.end()

    def paint_berry(self, p, r):
        label(p, QRect(0, 0, 570, 42), f"{max(0,math.ceil(r.duration-r.time))}s      {r.points} pts      × {r.combo}", GOLD)
        p.fillRect(QRect(0, 42, 620, 342), QColor("#1a4648"))
        for drop in r.drops:
            x, y = int(drop.x), int(drop.y)
            c = {"normal": "#78aaff", "bad": "#382e3c", "gold": "#ffd049"}[drop.kind]
            p.fillRect(x-8, y-11, 16, 22, QColor(c))
            p.fillRect(x-11, y-7, 22, 14, QColor(c))
            p.fillRect(x, y-15, 9, 5, MINT)
            if drop.kind == "bad":
                label(p, QRect(x-10, y-12, 20, 24), "×", QColor("#ff8585"))
            else:
                p.fillRect(x-6, y-6, 4, 4, WHITE)
        sprite(p, self.team[0], r.x, 346, 72, "Walk" if self.dragging else "Idle")
        label(p, QRect(0, 382, 620, 36), L("드래그로 이동   ·   황금 5배   ·   × 피하기    ESC 종료",
                                             "Drag to move   ·   Gold ×5   ·   Avoid ×    ESC quit"), MINT)

def settings_dialog(parent, games):
    dialog = QDialog(parent)
    dialog.setWindowTitle(L("돌발 이벤트와 미니게임", "Events and games"))
    layout = QVBoxLayout(dialog)
    settings = games.settings
    checks = {}
    for key, title in [
        ("eventsEnabled", L("바탕화면 돌발 이벤트", "Desktop events")),
        ("visitor", L("수상한 방문객", "Visitor")), ("ditto", L("메타몽 찾기", "Find Ditto")),
        ("snorlax", L("잠만보 깨우기", "Wake Snorlax")), ("balloon", L("로켓단 습격", "Rocket balloon")),
        ("soundEnabled", L("효과음", "Sound")), ("effectsEnabled", L("동전 효과", "Coin effects"))
    ]:
        box = QCheckBox(title)
        box.setChecked(key not in settings.get("disabledEvents", []) if key in EVENTS else
                       settings.get(key, key != "soundEnabled"))
        layout.addWidget(box)
        checks[key] = box
    combos = {}
    for key, values, labels in [
        ("frequency", INTERVAL, L(["가끔", "보통", "자주"], ["Rare", "Normal", "Often"])),
        ("difficulty", DIFFICULTY, L(["쉬움", "보통", "어려움"], ["Easy", "Normal", "Hard"]))
    ]:
        combo = QComboBox()
        for value, text in zip(values, labels):
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, combo.findData(settings.get(key, "normal"))))
        layout.addWidget(QLabel(L("발생 빈도", "Frequency") if key == "frequency" else L("난이도", "Difficulty")))
        layout.addWidget(combo)
        combos[key] = combo
    records = [v for k, v in games.store.mini_game_stats.get("records", {}).items() if k.startswith("visitor.")]
    wins, total = [sum(r.get(k, 0) for r in records) for k in ("success", "shown")]
    layout.addWidget(QLabel(L("방문객 발견 ", "Visitors caught ") + f"{wins}/{total}"))
    save = QPushButton(L("저장", "Save"))
    save.clicked.connect(dialog.accept)
    layout.addWidget(save)
    if dialog.exec():
        settings.update({k: v.isChecked() for k, v in checks.items() if k not in EVENTS})
        settings["disabledEvents"] = [k for k in EVENTS if not checks[k].isChecked()]
        settings.update({k: v.currentData() for k, v in combos.items()})
        games.settings_changed()
        games.store.save_now()
    dialog.deleteLater()


def game_card(parent, games):
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    row = QHBoxLayout()
    base = today_base(games.store.mini_game_stats)
    rate = 100 if base < 60 else 50 if base < 120 else 10
    rate_label = QLabel(L("미니게임", "Games") + f"   {rate}%")
    rate_label.setToolTip(L("하루 기본 보상 60개까지 100%, 120개까지 50%, 이후 10%. 소수점은 오늘 안에 누적돼요.",
                            "Daily base coins 1–60 pay 100%, 61–120 pay 50%, then 10%. Fractions carry until midnight."))
    row.addWidget(rate_label)
    pets = QComboBox()
    for pet in games.store.roaming_pokemon:
        actor = games.overlay.actors.get(pet.id)
        if actor and actor.sprite_set:
            pets.addItem(f"{actor.species.display_name} Lv.{pet.level}", pet.id)
    pets.setCurrentIndex(max(0, pets.findData(games.selected)))
    pets.currentIndexChanged.connect(lambda _: setattr(games, "selected", pets.currentData()))
    row.addWidget(pets, 1)
    prefs = QPushButton(L("설정", "Settings"))
    prefs.clicked.connect(lambda: settings_dialog(parent, games))
    row.addWidget(prefs)
    layout.addLayout(row)
    actions = QHBoxLayout()
    for kind, title in [("berry", L("나무열매 받기", "Berries")), ("race", L("달리기 경주", "Race")),
                        ("pond", L("연못 닫기", "Close pond") if games.pond else L("낚시", "Fish"))]:
        button = QPushButton(title)
        if kind == "race":
            button.setToolTip(L("Space로 점프하고 Esc로 종료하세요. 타이밍이 맞으면 자동 가속해요.",
                                "Space to jump, Esc to quit. Time jumps to boost."))
        button.setEnabled(not games.store.settings.is_hidden_by_boss_key and
                          (kind == "pond" or bool(pets.count()) and not games.play))
        button.clicked.connect(lambda checked=False, k=kind: games.launch(k, pets.currentData(), parent))
        actions.addWidget(button)
    layout.addLayout(actions)
    return frame


# Keep the visual strip passive. Only the small runner window receives input.
EDGE_FLAGS = (Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint |
              Qt.WindowType.FramelessWindowHint)


class RunnerTarget(QWidget):
    def __init__(self, race):
        super().__init__(race, EDGE_FLAGS)
        self.race = race
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(56, 46)

    def keyPressEvent(self, event):
        if event.isAutoRepeat() or self.race.result:
            return
        if event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return super().keyPressEvent(event)
        if event.key() == Qt.Key.Key_Escape:
            self.race.close()
        elif event.key() == Qt.Key.Key_Space:
            if self.race.round.time:
                self.race.round.jump()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        # Fully transparent pixels in layered Windows windows pass through clicks.
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.race.close()
        elif event.button() == Qt.MouseButton.LeftButton and self.race.round.time and not self.race.result:
            self.race.round.jump()


class EdgeRace(QWidget):
    def __init__(self, manager, actor, previous=None):
        super().__init__(None, EDGE_FLAGS | Qt.WindowType.WindowTransparentForInput |
                        Qt.WindowType.WindowDoesNotAcceptFocus)
        self.previous = previous
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.manager, self.actor = manager, actor
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        self.align(screen.availableGeometry())
        screen.availableGeometryChanged.connect(self.align)
        self.target = RunnerTarget(self)
        rival = next((a for a in manager.overlay.actors.values() if a is not actor and a.sprite_set), actor)
        self.team = [actor.sprite_set, rival.sprite_set]
        self.frames = {}
        pet = manager.pet(actor.pet_id)
        bonus = .03*(min(1, pet.friendship/100)+min(1, pet.level/100))
        self.round = Race(manager.difficulty, bonus)
        self.ticket = Ticket(manager.store, "race")
        self.start_at = time.monotonic()+1.35
        self.result = ""

    def align(self, area):
        self.setGeometry(area.left(), area.bottom()-47, area.width(), 48)

    def track_x(self, distance):
        return round(32+(self.width()-64)*min(1, distance/self.round.distance))

    def follow(self):
        self.target.move(self.track_x(self.round.runners[0].distance)+self.geometry().left()-28, self.geometry().top()+2)

    def showEvent(self, event):
        super().showEvent(event)
        self.follow()
        self.target.show()

    def release_input(self):
        if self.target.isVisible():
            restore_work_window(self.previous, int(self.target.winId()))
            self.target.hide()

    def closeEvent(self, event):
        self.release_input()
        self.manager.play = None
        self.ticket.settle()
        self.manager.hold()
        self.deleteLater()
        super().closeEvent(event)

    def step(self, now, dt):
        if self.result:
            if now >= self.close_at:
                self.close()
            return
        if now >= self.start_at:
            r = self.round
            r.step(dt)
            if r.time >= r.timeout or math.isfinite(r.runners[0].finish):
                coins, score = r.result()
                paid = self.ticket.settle(coins or None, score)
                self.result = L(f"{r.rank}등  +{paid}", f"#{r.rank}  +{paid}")
                self.close_at = now+1.45
                self.release_input()
        self.follow()
        self.update()

    def runner_frame(self, index, action):
        clip = self.team[index].clip(action)
        pm = clip.frame(2, int(self.round.time*10)) if clip else None
        if pm is None or pm.isNull():
            return None
        key = pm.cacheKey()
        if key not in self.frames:
            # Remove the animation sheet padding once per frame, so small species stay legible.
            bounds = QRegion(pm.mask()).boundingRect() if pm.hasAlphaChannel() else pm.rect()
            self.frames[key] = pm.copy(bounds) if not bounds.isEmpty() else pm
        return self.frames[key]

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            self.paint_strip(p)
        finally:
            p.end()

    def paint_strip(self, p):
        r = self.round
        me = r.runners[0]
        ink = QColor("#202636")
        for i, h in enumerate(r.hurdles):
            x = self.track_x(h)
            p.setOpacity(.3 if i < me.hurdle else 1)
            p.fillRect(x-5, 35, 10, 11, ink)
            p.fillRect(x-4, 36, 8, 4, QColor("#f58053"))
            p.fillRect(x-1, 36, 2, 4, WHITE)
            p.fillRect(x-3, 41, 6, 5, WHITE)
        p.setOpacity(1)
        finish = self.track_x(r.distance)
        p.fillRect(finish, 24, 2, 22, ink)
        for i in range(4):
            for j in range(3):
                p.fillRect(finish+2+i*3, 24+j*3, 3, 3, WHITE if (i+j)%2 else ink)
        x = self.track_x(me.distance)
        for i in (1, 0):
            runner = r.runners[i]
            height = runner.height(r.time)
            frame = self.runner_frame(i, "Hop" if height else "Walk" if r.time else "Idle")
            rx = self.track_x(runner.distance)
            proximity = min(1, max(0, (34-abs(rx-x))/16)) if i else 0
            y = 34 - round(11*proximity + height*(14-4*proximity))
            rx -= round(14*proximity)
            if frame:
                size = 20 if i else 24
                wh = frame.size().scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio)
                p.setOpacity(.78 if i else 1)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, frame.width() > wh.width())
                p.drawPixmap(QRect(rx-wh.width()//2, y-wh.height()//2, wh.width(), wh.height()), frame, frame.rect())
        boosted = r.time < me.boost
        p.setOpacity(1)
        p.setPen(ink)
        p.setBrush(GOLD if boosted else MINT)
        p.drawPolygon(QPolygon([QPoint(x-4,y-17), QPoint(x+4,y-17), QPoint(x,y-12)]))
        if self.result or not r.time or boosted:
            message = self.result or (f"✦ ×{me.streak}" if boosted else L("Space 점프 · Esc 종료", "Space jump · Esc quit"))
            width = 68 if self.result else 50 if boosted else 205
            rect = QRect(self.width()-136 if self.result else x+18, 15, width, 22)
            p.setBrush(QColor(20, 27, 38, 205))
            p.drawRoundedRect(rect, 7, 7)
            label(p, rect, message, WHITE, 9)
