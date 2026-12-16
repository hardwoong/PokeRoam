"""On-demand downloader, disk cache, and 8-direction frame slicer for PMDCollab/SpriteCollab."""
from __future__ import annotations

import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from .catalog import PokemonSpecialForm, PokemonSpecies
from .game_state import get_app_data_dir

SPRITE_BASE_URL = "https://raw.githubusercontent.com/PMDCollab/SpriteCollab/master/sprite"
POKEAPI_SPRITE_BASE = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites"
ACTIONS = ("Walk", "Idle", "Sleep", "Hop")

ITEM_SPRITE_PATHS: Dict[str, str] = {
    "gimmighoul-coin": "items/gimmighoul-coin.png",
    "mega-stone": "items/charizardite-x.png",
    "max-soup": "items/max-mushrooms.png",
    "rare-candy": "items/rare-candy.png",
    "everstone": "items/everstone.png",
    "shiny-charm": "items/shiny-charm.png",
    "pokemon-egg": "pokemon/egg.png",
}


@dataclass
class RawAnimMeta:
    name: str
    frame_width: int
    frame_height: int
    durations: List[int]
    copy_of: Optional[str] = None


def parse_anim_data_xml(xml_bytes: bytes) -> Dict[str, RawAnimMeta]:
    """Parses PMDCollab AnimData.xml and resolves chained <CopyOf> entries."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return {}

    raw: Dict[str, RawAnimMeta] = {}
    for anim_el in root.findall(".//Anim"):
        name = (anim_el.findtext("Name") or "").strip()
        if not name:
            continue
        fw = int((anim_el.findtext("FrameWidth") or "0").strip() or 0)
        fh = int((anim_el.findtext("FrameHeight") or "0").strip() or 0)
        copy_of = (anim_el.findtext("CopyOf") or "").strip() or None
        durations: List[int] = []
        for dur_el in anim_el.findall("./Durations/Duration"):
            txt = (dur_el.text or "").strip()
            if txt.isdigit():
                durations.append(int(txt))
        raw[name] = RawAnimMeta(
            name=name,
            frame_width=fw,
            frame_height=fh,
            durations=durations,
            copy_of=copy_of,
        )

    resolved: Dict[str, RawAnimMeta] = {}
    for name, meta in raw.items():
        target = meta
        hops = 0
        while target.copy_of and target.copy_of in raw and hops < 4:
            target = raw[target.copy_of]
            hops += 1
        if target.frame_width > 0 and target.frame_height > 0:
            resolved[name] = RawAnimMeta(
                name=name,
                frame_width=target.frame_width,
                frame_height=target.frame_height,
                durations=list(target.durations),
                copy_of=target.name if target.name != name else None,
            )
    return resolved


class SpriteDiskCache:
    """Thread-safe disk fetcher/cache for SpriteCollab files (no Qt dependency)."""

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self.cache_dir = cache_dir or (get_app_data_dir() / "sprites")
        self.item_cache_dir = get_app_data_dir() / "items"
        self.animated_cache_dir = get_app_data_dir() / "animated"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.item_cache_dir.mkdir(parents=True, exist_ok=True)
        self.animated_cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch_bw_animated_gif(self, species_id: int, is_shiny: bool) -> Optional[bytes]:
        tag = "shiny" if is_shiny else "normal"
        local = self.animated_cache_dir / f"{species_id}_{tag}.gif"
        if local.is_file():
            try:
                data = local.read_bytes()
                if data:
                    return data
            except OSError:
                pass
        sub = (
            f"pokemon/versions/generation-v/black-white/animated/shiny/{species_id}.gif"
            if is_shiny
            else f"pokemon/versions/generation-v/black-white/animated/{species_id}.gif"
        )
        url = f"{POKEAPI_SPRITE_BASE}/{sub}"
        req = urllib.request.Request(url, headers={"User-Agent": "PokeRoam-Win/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status != 200:
                    return None
                data = resp.read()
                if not data:
                    return None
                local.write_bytes(data)
                return data
        except Exception:
            return None

    def fetch_item_png(self, item_key: str) -> Optional[bytes]:
        rel = ITEM_SPRITE_PATHS.get(item_key)
        if not rel:
            return None
        local = self.item_cache_dir / f"{item_key}.png"
        if local.is_file():
            try:
                data = local.read_bytes()
                if data:
                    return data
            except OSError:
                pass
        url = f"{POKEAPI_SPRITE_BASE}/{rel}"
        req = urllib.request.Request(url, headers={"User-Agent": "PokeRoam-Win/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status != 200:
                    return None
                data = resp.read()
                if not data:
                    return None
                local.write_bytes(data)
                return data
        except Exception:
            return None

    def fetch_evo_item_png(self, slug: str) -> Optional[bytes]:
        local = self.item_cache_dir / f"evo_{slug}.png"
        if local.is_file():
            try:
                data = local.read_bytes()
                if data:
                    return data
            except OSError:
                pass
        url = f"{POKEAPI_SPRITE_BASE}/items/{slug}.png"
        req = urllib.request.Request(url, headers={"User-Agent": "PokeRoam-Win/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status != 200:
                    return None
                data = resp.read()
                if not data:
                    return None
                local.write_bytes(data)
                return data
        except Exception:
            return None

    def fetch_file(self, remote_subpath: str) -> Optional[bytes]:
        local = self.cache_dir / remote_subpath
        if local.is_file():
            try:
                data = local.read_bytes()
                if data:
                    return data
            except OSError:
                pass

        marker_404 = self.cache_dir / (remote_subpath + ".404")
        if marker_404.is_file():
            return None

        url = f"{SPRITE_BASE_URL}/{remote_subpath}"
        req = urllib.request.Request(url, headers={"User-Agent": "PokeRoam-Win/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status != 200:
                    return None
                data = resp.read()
                if not data:
                    return None
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(data)
                return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                try:
                    marker_404.parent.mkdir(parents=True, exist_ok=True)
                    marker_404.write_bytes(b"")
                except OSError:
                    pass
            return None
        except Exception:
            return None

    def fetch_species_raw(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        special_form: Optional[PokemonSpecialForm] = None,
    ) -> Optional[Tuple[bool, Dict[str, Tuple[RawAnimMeta, bytes]]]]:
        custom_form = special_form if (special_form and special_form.has_custom_sprite and special_form.sprite_path) else None
        if custom_form is not None:
            use_shiny = is_shiny and (custom_form.shiny_path is not None)
            primary = custom_form.shiny_path if (use_shiny and custom_form.shiny_path) else custom_form.sprite_path
            fallback = custom_form.sprite_path
        else:
            use_shiny = is_shiny and (species.shiny_path is not None)
            primary = species.shiny_path if (use_shiny and species.shiny_path) else species.dex
            fallback = species.dex

        xml_data = self.fetch_file(f"{primary}/AnimData.xml")
        if xml_data is None and primary != fallback:
            xml_data = self.fetch_file(f"{fallback}/AnimData.xml")
        if xml_data is None and fallback != species.dex:
            xml_data = self.fetch_file(f"{species.dex}/AnimData.xml")
        if xml_data is None:
            return None

        metas = parse_anim_data_xml(xml_data)
        if not metas:
            return None

        clips_raw: Dict[str, Tuple[RawAnimMeta, bytes]] = {}
        for action in ACTIONS:
            meta = metas.get(action)
            if meta is None:
                continue
            src_name = meta.copy_of or meta.name
            png_name = f"{src_name}-Anim.png"
            png_data = self.fetch_file(f"{primary}/{png_name}")
            if png_data is None and primary != fallback:
                png_data = self.fetch_file(f"{fallback}/{png_name}")
            if png_data is None and fallback != species.dex:
                png_data = self.fetch_file(f"{species.dex}/{png_name}")
            if png_data:
                clips_raw[action] = (meta, png_data)

        if not clips_raw:
            for name, meta in metas.items():
                if meta.copy_of is not None:
                    continue
                png_data = self.fetch_file(f"{primary}/{name}-Anim.png")
                if png_data:
                    clips_raw["Walk"] = (meta, png_data)
                    break

        if not clips_raw:
            return None
        return use_shiny, clips_raw


@dataclass
class ParsedAnimClip:
    name: str
    frame_width: int
    frame_height: int
    durations: List[int]
    frames: List[List[object]]  # List[List[QPixmap]]

    @property
    def row_count(self) -> int:
        return len(self.frames)

    @property
    def frame_count(self) -> int:
        return len(self.frames[0]) if self.frames else 0

    def frame(self, direction: int, index: int):
        if not self.frames:
            return None
        row = direction if direction < len(self.frames) else 0
        row_frames = self.frames[row]
        if not row_frames:
            return None
        return row_frames[index % len(row_frames)]

    def duration_seconds(self, index: int) -> float:
        if not self.durations:
            return 0.14
        ticks = max(self.durations[index % len(self.durations)], 2)
        return float(ticks) / 55.0


@dataclass
class PokemonSpriteSet:
    species_id: int
    is_shiny: bool
    clips: Dict[str, ParsedAnimClip]

    def clip(self, action: str) -> Optional[ParsedAnimClip]:
        if action in self.clips:
            return self.clips[action]
        if action in ("Idle", "Hop") and "Walk" in self.clips:
            return self.clips["Walk"]
        if action == "Sleep":
            return self.clips.get("Idle") or self.clips.get("Walk")
        return next(iter(self.clips.values()), None)

    @property
    def preview_pixmap(self):
        c = self.clip("Idle") or self.clip("Walk")
        return c.frame(0, 0) if c else None


class QtSpriteManager:
    """Async QPixmap sprite loader & cache for PySide6 UI and overlay."""

    def __init__(self, invoker: Callable[[Callable[[], None]], None]) -> None:
        self._disk = SpriteDiskCache()
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="pokeroam-sprite")
        self._invoker = invoker
        self._memory: Dict[str, PokemonSpriteSet] = {}
        self._anim_thumb_memory: Dict[str, Tuple[List[object], List[int]]] = {}
        self._anim_thumb_pending: Dict[str, List[Callable[[Optional[Tuple[List[object], List[int]]]], None]]] = {}
        self._item_memory: Dict[str, object] = {}
        self._item_pending: Dict[str, List[Callable[[Optional[object]], None]]] = {}
        self._pending: Dict[str, List[Callable[[Optional[PokemonSpriteSet]], None]]] = {}

    def get_cached_item(self, item_key: str):
        return self._item_memory.get(item_key)

    def get_cached_evo_item(self, slug: str):
        return self._item_memory.get(f"evo:{slug}")

    def load_evo_item_async(self, slug: str, callback: Callable[[Optional[object]], None]) -> None:
        key = f"evo:{slug}"
        if key in self._item_memory:
            callback(self._item_memory[key])
            return
        if key in self._item_pending:
            self._item_pending[key].append(callback)
            return
        self._item_pending[key] = [callback]

        def worker() -> None:
            raw = self._disk.fetch_evo_item_png(slug)

            def on_main() -> None:
                pm = None
                if raw:
                    from PySide6.QtGui import QImage, QPixmap

                    img = QImage()
                    if img.loadFromData(raw, "PNG"):
                        strip_halo = slug in ("strawberry-sweet", "tart-apple", "sweet-apple", "cracked-pot")
                        img = self._process_item_qimage(img, strip_white_halo=strip_halo)
                        pm = QPixmap.fromImage(img)
                if pm is not None:
                    self._item_memory[key] = pm
                cbs = self._item_pending.pop(key, [])
                for cb in cbs:
                    cb(pm)

            self._invoker(on_main)

        self._executor.submit(worker)

    def load_item_async(self, item_key: str, callback: Callable[[Optional[object]], None]) -> None:
        if item_key in self._item_memory:
            callback(self._item_memory[item_key])
            return
        if item_key == "gimmighoul-coin":
            pm = self._build_gimmighoul_coin_pixmap()
            self._item_memory[item_key] = pm
            callback(pm)
            return
        if item_key in self._item_pending:
            self._item_pending[item_key].append(callback)
            return
        self._item_pending[item_key] = [callback]

        def worker() -> None:
            raw = self._disk.fetch_item_png(item_key)

            def on_main() -> None:
                pm = None
                if raw:
                    from PySide6.QtGui import QImage, QPixmap

                    img = QImage()
                    if img.loadFromData(raw, "PNG"):
                        img = self._process_item_qimage(img, strip_white_halo=(item_key == "max-soup"))
                        pm = QPixmap.fromImage(img)
                if pm is not None:
                    self._item_memory[item_key] = pm
                cbs = self._item_pending.pop(item_key, [])
                for cb in cbs:
                    cb(pm)

            self._invoker(on_main)

        self._executor.submit(worker)

    def _cache_key(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        special_form: Optional[PokemonSpecialForm],
    ) -> Tuple[str, bool, Optional[PokemonSpecialForm]]:
        custom_form = special_form if (special_form and special_form.has_custom_sprite and special_form.sprite_path) else None
        if custom_form is not None:
            use_shiny = is_shiny and (custom_form.shiny_path is not None)
            ftag = custom_form.form_id
        else:
            use_shiny = is_shiny and (species.shiny_path is not None)
            ftag = "base"
        return f"{species.dex}-{ftag}-{'shiny' if use_shiny else 'normal'}", use_shiny, custom_form

    def get_cached_animated_thumb(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        special_form: Optional[PokemonSpecialForm] = None,
    ) -> Optional[Tuple[List[object], List[int]]]:
        key, _, _ = self._cache_key(species, is_shiny, special_form)
        return self._anim_thumb_memory.get(key)

    def load_animated_thumb_async(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        callback: Callable[[Optional[Tuple[List[object], List[int]]]], None],
        special_form: Optional[PokemonSpecialForm] = None,
    ) -> None:
        key, use_shiny, custom_form = self._cache_key(species, is_shiny, special_form)
        if key in self._anim_thumb_memory:
            callback(self._anim_thumb_memory[key])
            return
        if key in self._anim_thumb_pending:
            self._anim_thumb_pending[key].append(callback)
            return
        self._anim_thumb_pending[key] = [callback]

        def worker() -> None:
            gif_bytes: Optional[bytes] = None
            if special_form is None and species.id <= 649:
                gif_bytes = self._disk.fetch_bw_animated_gif(species.id, is_shiny)
            raw_res = None if gif_bytes else self._disk.fetch_species_raw(species, use_shiny, custom_form)

            def on_main() -> None:
                result: Optional[Tuple[List[object], List[int]]] = None
                if gif_bytes:
                    result = self._decode_gif_frames(gif_bytes)
                if result is None and raw_res:
                    sprite_set = self._build_qpixmaps(species.id, raw_res)
                    if sprite_set:
                        self._memory[key] = sprite_set
                        clip = sprite_set.clip("Idle") or sprite_set.clip("Walk")
                        if clip and clip.frame_count > 0:
                            frames = []
                            delays = []
                            for i in range(clip.frame_count):
                                f = clip.frame(0, i)
                                if f is not None:
                                    frames.append(f)
                                    delays.append(max(int(clip.duration_seconds(i) * 1000), 50))
                            if frames:
                                result = (frames, delays)
                if result is not None:
                    self._anim_thumb_memory[key] = result
                cbs = self._anim_thumb_pending.pop(key, [])
                for cb in cbs:
                    cb(result)

            self._invoker(on_main)

        self._executor.submit(worker)

    @staticmethod
    def _decode_gif_frames(gif_bytes: bytes) -> Optional[Tuple[List[object], List[int]]]:
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtGui import QImageReader, QPixmap

        ba = QByteArray(gif_bytes)
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        reader = QImageReader(buf, b"gif")
        frames: List[object] = []
        delays: List[int] = []
        while reader.canRead():
            img = reader.read()
            if img.isNull():
                break
            frames.append(QPixmap.fromImage(img))
            d = reader.nextImageDelay()
            delays.append(max(d, 50) if d > 0 else 80)
        buf.close()
        return (frames, delays) if frames else None

    def get_cached(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        special_form: Optional[PokemonSpecialForm] = None,
    ) -> Optional[PokemonSpriteSet]:
        key, _, _ = self._cache_key(species, is_shiny, special_form)
        return self._memory.get(key)

    def load_async(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        callback: Callable[[Optional[PokemonSpriteSet]], None],
        special_form: Optional[PokemonSpecialForm] = None,
    ) -> None:
        key, use_shiny, custom_form = self._cache_key(species, is_shiny, special_form)

        if key in self._memory:
            callback(self._memory[key])
            return

        if key in self._pending:
            self._pending[key].append(callback)
            return

        self._pending[key] = [callback]

        def worker() -> None:
            raw_res = self._disk.fetch_species_raw(species, use_shiny, custom_form)

            def on_main() -> None:
                sprite_set = self._build_qpixmaps(species.id, raw_res) if raw_res else None
                if sprite_set is not None:
                    self._memory[key] = sprite_set
                cbs = self._pending.pop(key, [])
                for cb in cbs:
                    cb(sprite_set)

            self._invoker(on_main)

        self._executor.submit(worker)

    @staticmethod
    def _build_qpixmaps(
        species_id: int,
        raw_res: Tuple[bool, Dict[str, Tuple[RawAnimMeta, bytes]]],
    ) -> Optional[PokemonSpriteSet]:
        from PySide6.QtGui import QImage, QPixmap

        use_shiny, clips_raw = raw_res
        clips: Dict[str, ParsedAnimClip] = {}

        for action, (meta, png_bytes) in clips_raw.items():
            img = QImage()
            if not img.loadFromData(png_bytes, "PNG"):
                continue
            fw, fh = meta.frame_width, meta.frame_height
            if fw <= 0 or fh <= 0 or img.width() < fw or img.height() < fh:
                continue
            cols = max(1, img.width() // fw)
            rows = max(1, img.height() // fh)
            expected_cols = min(cols, len(meta.durations)) if meta.durations else cols

            frames: List[List[object]] = []
            for r in range(rows):
                row_frames: List[object] = []
                for c in range(expected_cols):
                    sub = img.copy(c * fw, r * fh, fw, fh)
                    row_frames.append(QPixmap.fromImage(sub))
                if row_frames:
                    frames.append(row_frames)

            if frames:
                clips[action] = ParsedAnimClip(
                    name=meta.name,
                    frame_width=fw,
                    frame_height=fh,
                    durations=meta.durations if meta.durations else [8] * expected_cols,
                    frames=frames,
                )

        if not clips:
            return None
        return PokemonSpriteSet(species_id=species_id, is_shiny=use_shiny, clips=clips)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _process_item_qimage(img, strip_white_halo: bool):
        from collections import deque
        from PySide6.QtGui import QColor, QImage

        img = img.convertToFormat(QImage.Format.Format_RGBA8888)
        w, h = img.width(), img.height()
        if w <= 2 or h <= 2:
            return img

        if strip_white_halo:
            visited = bytearray(w * h)
            q = deque()
            for x in range(w):
                for y in (0, h - 1):
                    idx = y * w + x
                    if not visited[idx]:
                        visited[idx] = 1
                        q.append((x, y))
            for y in range(h):
                for x in (0, w - 1):
                    idx = y * w + x
                    if not visited[idx]:
                        visited[idx] = 1
                        q.append((x, y))
            transparent = QColor(0, 0, 0, 0)
            while q:
                x, y = q.popleft()
                c = img.pixelColor(x, y)
                removable = (c.alpha() < 40) or (c.red() >= 215 and c.green() >= 190 and c.blue() >= 195)
                if not removable:
                    continue
                img.setPixelColor(x, y, transparent)
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if not visited[ni]:
                            visited[ni] = 1
                            q.append((nx, ny))

        min_x, min_y, max_x, max_y = w, h, -1, -1
        for y in range(h):
            for x in range(w):
                if img.pixelColor(x, y).alpha() > 16:
                    if x < min_x:
                        min_x = x
                    if y < min_y:
                        min_y = y
                    if x > max_x:
                        max_x = x
                    if y > max_y:
                        max_y = y
        if max_x >= min_x and max_y >= min_y:
            pad = 1
            cx = max(0, min_x - pad)
            cy = max(0, min_y - pad)
            cw = min(w - cx, (max_x - min_x + 1) + pad * 2)
            ch = min(h - cy, (max_y - min_y + 1) + pad * 2)
            return img.copy(cx, cy, cw, ch)
        return img

    @staticmethod
    def _build_gimmighoul_coin_pixmap():
        import sys
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QImage, QPixmap

        here = Path(__file__).resolve().parent
        meipass = getattr(sys, "_MEIPASS", None)
        candidates = [here / "gimmighoul_coin.png"]
        if meipass:
            candidates.insert(0, Path(meipass) / "gimmighoul_coin.png")
        for p in candidates:
            if p.is_file():
                pm = QPixmap(str(p))
                if not pm.isNull():
                    return pm

        grid = [
            "........kkkkkkkk........",
            ".....kkkhhyyyyyggkk.....",
            "....khyyybybybyyggdk....",
            "...khyybbbbbbbbbbggdk...",
            "..khyybggggggggggbddgk..",
            ".khyybggggbbbbggggbddgk.",
            ".kyybgggbbggggbbgggbddk.",
            "khybgggbggggggggbgggbddk",
            "kyybgbggbbbbbbbbggbgbddk",
            "kyybbbbyybyyybyybbbbdddk",
            "kyybbyhhybhhhybyhybbdddk",
            "kyybbyhyybhhhybyyybbdddk",
            "kyybbyyyybyyyybyyybbdddk",
            "kyybbbbyybyyybyybbbbdddk",
            "kgybgbggbbbbbbbbggbgbddk",
            "kgybgggbggggggggbgggbddk",
            ".kgybgggbbggggbbgggbddk.",
            ".kggybggggbbbbggggbddgk.",
            "..kggybggggggggggbddgk..",
            "...kggdbbbbbbbbbbddgk...",
            "....kggdbdbdbdddddgk....",
            ".....kkkddddddddkkk.....",
            "........kkkkkkkk........",
            "........................",
        ]
        pal = {
            ".": (0, 0, 0, 0),
            "k": (58, 38, 22, 255),
            "b": (136, 94, 24, 255),
            "d": (188, 138, 22, 255),
            "g": (236, 194, 44, 255),
            "y": (252, 228, 88, 255),
            "h": (255, 250, 190, 255),
        }
        img = QImage(24, 24, QImage.Format.Format_RGBA8888)
        img.fill(Qt.GlobalColor.transparent)
        for y, row in enumerate(grid):
            for x, ch in enumerate(row):
                r, g, b, a = pal[ch]
                if a:
                    img.setPixelColor(x, y, QColor(r, g, b, a))
        return QPixmap.fromImage(img)
