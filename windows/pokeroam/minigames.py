"""Deterministic game rules shared by the Qt desktop and headless Windows tests."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import date

EVENTS = {"visitor": 45, "ditto": 25, "snorlax": 15, "balloon": 15}
INTERVAL = {"low": (6000, 8400), "normal": (3000, 4200), "high": (1500, 2100)}
# weight, duration, normal reward before rounding
VISITORS = {"common": (70, 1.8, 10), "rare": (20, 1.2, 25),
            "shiny": (9, .9, 50), "legendary": (1, .7, 150)}
DITTO_REWARDS = {"face": 15, "tint": 21, "glitch": 30}
SNORLAX_REWARD, BALLOON_REWARD = 20, 25
BITE_SECONDS = 15  # Long enough to notice the mark on the tray icon and click it
FISH = {"trash": (15, 0), "commonFish": (55, 1), "rareFish": (20, 3),
        "bigFish": (7, 6), "treasure": (2.5, 20), "rareItem": (.5, 0)}
STONES = ("fire", "water", "thunder", "leaf", "moon", "sun", "ice")
DIFFICULTY = {"easy": (1.35, .8), "normal": (1, 1), "hard": (.8, 1.25)}
RACE_REWARDS = (10, 6)


def load_settings(raw):
    """Preserve unknown keys from newer saves, but isolate malformed controls."""
    settings = dict(raw) if isinstance(raw, dict) else {}
    for key, options in (("difficulty", DIFFICULTY), ("frequency", INTERVAL)):
        if key in settings and (not isinstance(settings[key], str) or settings[key] not in options):
            settings[key] = "normal"
    if "disabledEvents" in settings and not isinstance(settings["disabledEvents"], list):
        settings["disabledEvents"] = []
    for key in ("eventsEnabled", "soundEnabled", "effectsEnabled"):
        if key in settings and not isinstance(settings[key], bool):
            settings.pop(key)
    return settings


def load_stats(raw):
    result = dict(raw) if isinstance(raw, dict) else {}
    if "records" in result:
        records = result["records"]
        result["records"] = {k: {field: value for field, value in record.items()
                                 if isinstance(value, (int, float)) and math.isfinite(value) and value >= 0}
                             for k, record in records.items() if isinstance(record, dict)} if isinstance(records, dict) else {}
    base = result.get("activeCoinsToday", 0)
    if not isinstance(base, (int, float)) or not math.isfinite(base) or base < 0:
        result["activeCoinsToday"] = 0
    return result


def enabled(settings, kind):
    return settings.get("eventsEnabled", True) and kind not in settings.get("disabledEvents", [])


def weighted(table):
    return random.choices(list(table), [row[0] for row in table.values()])[0]


def earned(base):
    """Daily cumulative payout with integer arithmetic at both boundaries."""
    return min(base, 60) + min(max(0, base - 60), 60) // 2 + max(0, base - 120) // 10


def today_base(stats):
    return int(stats.get("activeCoinsToday", 0)) if stats.get("activeDayKey") == date.today().isoformat() else 0


class Ticket:
    def __init__(self, store, key):
        self.store, self.key, self.closed = store, key, False
        records = store.mini_game_stats.setdefault("records", {})
        self.record = records.setdefault(key, {})
        self.record["shown"] = self.record.get("shown", 0) + 1

    def settle(self, coins=None, score=0, seconds=0, item=None):
        if self.closed:
            return None
        self.closed = True
        return self.store.finish_minigame(self.key, self.record, coins, score, seconds, item)


def visitor_pool(catalog, used, tier):
    def matches(s):
        if tier == "shiny":
            return s.shiny_path and s.rarity != "legendary"
        return s.rarity == tier or (tier == "rare" and s.rarity == "epic")
    return [s for s in catalog.all_species if s.id not in used and matches(s)]


@dataclass
class Drop:
    x: float
    y: float
    speed: float
    kind: str


class Berry:
    duration = 13

    def __init__(self):
        self.time = self.spawn = self.stun = self.travel = 0
        self.x = self.goal = 310
        self.drops = []
        self.combo = self.best = self.points = 0

    def step(self, dt):
        self.time += dt
        t = min(1, self.time / self.duration)
        if self.time >= self.spawn:
            self.spawn = self.time + (.52 - .22*t) * random.uniform(.85, 1.15)
            kind = random.choices(("gold", "bad", "normal"), (8, 18, 74))[0]
            self.drops.append(Drop(random.uniform(30, 590), 46, (230 + 290*t)*random.uniform(.9, 1.1), kind))
        movement = (self.goal - self.x) * min(1, 22*dt)
        self.travel += abs(movement)
        self.x += movement
        for drop in self.drops[:]:
            old = drop.y
            drop.y += dt * drop.speed
            reach = 32 - 8*min(1, max(0, (drop.speed-230)/290))
            if old <= 350 and drop.y >= 320 and abs(self.x-drop.x) < reach and self.time >= self.stun:
                if drop.kind == "bad":
                    self.combo = 0
                    self.stun = self.time + .35
                else:
                    self.combo += 1
                    self.best = max(self.best, self.combo)
                    self.points += (5 if drop.kind == "gold" else 1) * min(26, 10+4*(self.combo//5))
            elif drop.y > 392:
                if drop.kind != "bad":
                    self.combo = 0
            else:
                continue
            self.drops.remove(drop)

    def result(self):
        return (min(12, max(1, self.points//80)) if self.travel >= 80 and self.points else 0, self.points)


@dataclass
class Runner:
    speed: float
    distance: float = 0
    jump: float = -10
    stumble: float = 0
    boost: float = 0
    boost_speed: float = 1
    streak: int = 0
    hurdle: int = 0
    attempted: int = -1
    finish: float = math.inf

    def height(self, now):
        t = (now-self.jump)/.62
        return math.sin(t*math.pi) if 0 < t < 1 else 0


class Race:
    distance = 1800
    timeout = 14

    def __init__(self, difficulty, bonus):
        lo, hi, self.skill = {
            "easy": (.98, 1.01, .62), "normal": (1.01, 1.04, .82), "hard": (1.04, 1.07, .96)
        }[difficulty]
        self.runners = [Runner(158*(1+bonus)), Runner(158*random.uniform(lo, hi))]
        self.time = self.actions = 0
        self.hurdles = [300*i + random.uniform(-46, 46) for i in range(1, 6)]

    def jump(self):
        p = self.runners[0]
        if p.finish < math.inf or self.time < max(p.stumble, p.jump+.90):
            return False
        p.jump = self.time
        self.actions += 1
        return True

    def step(self, dt):
        self.time += dt
        for i, p in enumerate(self.runners):
            if p.finish != math.inf:
                continue
            hurdle = self.hurdles[p.hurdle] if p.hurdle < len(self.hurdles) else math.inf
            if i and hurdle-p.distance < 49 and p.attempted != p.hurdle:
                p.attempted = p.hurdle
                if random.random() < self.skill:
                    p.jump = self.time + random.uniform(-.05, .06)
            scale = .4 if self.time < p.stumble else p.boost_speed if self.time < p.boost else 1
            p.distance += p.speed * scale * dt
            if p.distance >= hurdle:
                p.hurdle += 1
                height = p.height(self.time)
                if height < .32:
                    p.stumble = self.time+.6
                if i == 0 and height >= .85:
                    p.streak += 1
                    p.boost = self.time+.6
                    p.boost_speed = 1.24 + .06*min(3, p.streak)
                else:
                    p.streak = 0
            if p.distance >= self.distance:
                p.finish = self.time

    @property
    def rank(self):
        me, rival = self.runners
        if rival.finish < math.inf:
            return 2 if rival.finish < me.finish else 1
        return 2 if rival.distance > me.distance else 1

    def result(self):
        eligible = self.runners[0].finish < math.inf and self.actions >= 2
        return (RACE_REWARDS[self.rank-1] if eligible else 0, 5-self.rank)
