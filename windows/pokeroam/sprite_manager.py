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
# The pictures of these items have another name.
ITEM_PICTURES = {"n-solarizer": "n-solarizer--merge", "n-lunarizer": "n-lunarizer--merge", "ultranecrozium-z": "ultranecrozium-z--bag",
                 "meteorite-normal": "meteorite", "meteorite-attack": "meteorite", "meteorite-defense": "meteorite",
                 "meteorite-speed": "meteorite"}

ITEM_SPRITE_PATHS: Dict[str, str] = {
    "gimmighoul-coin": "items/gimmighoul-coin.png",
    "mega-stone": "items/charizardite-x.png",
    "max-soup": "items/max-mushrooms.png",
    "rare-candy": "items/rare-candy.png",
    "everstone": "items/everstone.png",
    "shiny-charm": "items/shiny-charm.png",
    "pokemon-egg": "pokemon/egg.png",
    "roto-hatch": "items/roto-hatch.png",
    "explorer-kit": "items/explorer-kit.png",
}


@dataclass
class RawAnimMeta:
    name: str
    frame_width: int
    frame_height: int
    durations: List[int]
    copy_of: Optional[str] = None
    shadow_size: int = 1


def parse_anim_data_xml(xml_bytes: bytes) -> Dict[str, RawAnimMeta]:
    """Parses PMDCollab AnimData.xml and resolves chained <CopyOf> entries."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return {}

    shadow = (root.findtext("ShadowSize") or "").strip()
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
                shadow_size=int(shadow) if shadow.isdigit() else 1,
            )
    return resolved


class SpriteDiskCache:
    """Thread-safe disk fetcher/cache for SpriteCollab files (no Qt dependency)."""

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self.cache_dir = cache_dir or (get_app_data_dir() / "sprites")
        self.item_cache_dir = get_app_data_dir() / "items"
        self.animated_cache_dir = get_app_data_dir() / "animated"
        self.artwork_cache_dir = get_app_data_dir() / "artwork"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.item_cache_dir.mkdir(parents=True, exist_ok=True)
        self.animated_cache_dir.mkdir(parents=True, exist_ok=True)
        self.artwork_cache_dir.mkdir(parents=True, exist_ok=True)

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

    def fetch_front_picture(self, front_id: int, is_shiny: bool) -> Optional[bytes]:
        """Battle picture of a special form (same cache name as on macOS)."""
        return self._fetch_picture(
            self.animated_cache_dir / f"front_{front_id}_{'shiny' if is_shiny else 'normal'}.png",
            f"pokemon/{'shiny/' if is_shiny else ''}{front_id}.png",
        )

    def fetch_artwork(self, artwork_id: int, is_shiny: bool) -> Optional[bytes]:
        """Official artwork. Only downloaded when a detail page is opened, and kept on disk after that."""
        return self._fetch_picture(
            self.artwork_cache_dir / f"{artwork_id}_{'shiny' if is_shiny else 'normal'}.png",
            f"pokemon/other/official-artwork/{'shiny/' if is_shiny else ''}{artwork_id}.png",
        )

    @staticmethod
    def _fetch_picture(local: Path, remote_path: str) -> Optional[bytes]:
        try:
            data = local.read_bytes()
            if data:
                return data
        except OSError:
            pass
        url = f"{POKEAPI_SPRITE_BASE}/{remote_path}"
        req = urllib.request.Request(url, headers={"User-Agent": "PokeRoam-Win/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read() if resp.status == 200 else b""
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
        url = f"{POKEAPI_SPRITE_BASE}/items/{ITEM_PICTURES.get(slug, slug)}.png"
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
    is_front_art: bool = False
    thumb_frames: Optional[List[object]] = None  # Idle frames without the empty border
    shadow_size: int = 1  # 0, 1 or 2 for a small, medium or large ground shadow, as set in AnimData.xml

    def ground_shadow(self, clip: ParsedAnimClip, w: float, h: float) -> Tuple[float, float, float]:
        """Width and height of the ground shadow of a frame drawn at this size, and how far below the middle it lies.
        Walking sprites stand on the same spot of every frame, no matter how much empty space the frame has."""
        if self.is_front_art:
            width = max(w * 0.44, 18.0)
            return width, max(width * 0.34, 6.0), h * 0.33
        pixel = h / max(clip.frame_height, 1)
        width, height = ((11.0, 5.5), (20.0, 8.5), (31.0, 11.0))[min(max(self.shadow_size, 0), 2)]
        return width * pixel, height * pixel, 5.0 * pixel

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
        if self.thumb_frames:
            return self.thumb_frames[0]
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

    @staticmethod
    def _notify(callbacks, result) -> None:
        for callback in callbacks:
            try:
                callback(result)
            except RuntimeError:  # its widget was replaced while the picture was loading
                pass

    def has_shiny_frames(self, species):
        return bool(species.shiny_path and next((self._disk.cache_dir/species.shiny_path).glob("*-Anim.png"), None))

    def cached_species(self):
        try:
            return {int(d.name) for d in self._disk.cache_dir.iterdir() if d.name.isdigit()}
        except OSError:
            return set()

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
                        strip_halo = slug in ("strawberry-sweet", "tart-apple", "sweet-apple", "cracked-pot", "reins-of-unity", "rusted-sword", "rusted-shield")
                        img = self._process_item_qimage(img, strip_white_halo=strip_halo)
                        pm = QPixmap.fromImage(img)
                if pm is not None:
                    self._item_memory[key] = pm
                cbs = self._item_pending.pop(key, [])
                self._notify(cbs, pm)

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
                self._notify(cbs, pm)

            self._invoker(on_main)

        self._executor.submit(worker)

    def _cache_key(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        special_form: Optional[PokemonSpecialForm],
    ) -> Tuple[str, bool, Optional[PokemonSpecialForm]]:
        if special_form and special_form.front_sprite_id:
            return f"{species.dex}-{special_form.form_id}-{'shiny' if is_shiny else 'normal'}", is_shiny, special_form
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
            fetched = None if gif_bytes else self._fetch(species, use_shiny, custom_form)

            def on_main() -> None:
                result: Optional[Tuple[List[object], List[int]]] = None
                if gif_bytes:
                    result = self._decode_gif_frames(gif_bytes)
                keep = True
                if result is None and fetched:
                    sprite_set = self._build(species, custom_form, use_shiny, fetched)
                    if sprite_set:
                        keep = self._is_final(sprite_set, custom_form)
                        if keep:
                            self._memory[key] = sprite_set
                        clip = sprite_set.clip("Idle") or sprite_set.clip("Walk")
                        if clip and clip.frame_count > 0:
                            frames = []
                            delays = []
                            for i in range(clip.frame_count):
                                f = sprite_set.thumb_frames[i] if sprite_set.thumb_frames else clip.frame(0, i)
                                if f is not None:
                                    frames.append(f)
                                    delays.append(max(int(clip.duration_seconds(i) * 1000), 50))
                            if frames:
                                result = (frames, delays)
                if result is not None and keep:
                    self._anim_thumb_memory[key] = result
                cbs = self._anim_thumb_pending.pop(key, [])
                self._notify(cbs, result)

            self._invoker(on_main)

        self._executor.submit(worker)

    def load_artwork_async(
        self,
        species: PokemonSpecies,
        is_shiny: bool,
        callback: Callable[[Optional[object]], None],
        special_form: Optional[PokemonSpecialForm] = None,
    ) -> None:
        """Official artwork without its empty border, for the back of the card on a detail page."""
        artwork_id = special_form.artwork_id if special_form else species.id

        def worker() -> None:
            raw = self._disk.fetch_artwork(artwork_id, is_shiny) if artwork_id else None

            def on_main() -> None:
                from PySide6.QtGui import QImage, QPixmap
                from .front_art import trimmed

                image = QImage()
                loaded = bool(raw) and image.loadFromData(raw, "PNG")
                self._notify([callback], QPixmap.fromImage(trimmed([image])[0]) if loaded else None)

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
            fetched = self._fetch(species, use_shiny, custom_form)

            def on_main() -> None:
                sprite_set = self._build(species, custom_form, use_shiny, fetched)
                if sprite_set is not None and self._is_final(sprite_set, custom_form):
                    self._memory[key] = sprite_set
                cbs = self._pending.pop(key, [])
                self._notify(cbs, sprite_set)

            self._invoker(on_main)

        self._executor.submit(worker)

    def _fetch(self, species: PokemonSpecies, use_shiny: bool, form: Optional[PokemonSpecialForm]):
        """((picture, its style), walking sprites). A special form without its picture falls back to the plain sprites."""
        if form is not None and form.front_sprite_id:
            from .front_art import bundled_form

            art = bundled_form(species.id, form.form_id, use_shiny)
            if art:
                return art, None
            picture = self._disk.fetch_front_picture(form.front_sprite_id, use_shiny)
            return (picture, "battle") if picture else None, None if picture else self._disk.fetch_species_raw(species, use_shiny, None)
        return None, self._disk.fetch_species_raw(species, use_shiny, form)

    @staticmethod
    def _is_final(sprite_set: PokemonSpriteSet, form: Optional[PokemonSpecialForm]) -> bool:
        """A fallback is not remembered, so the real picture is tried again next time."""
        return sprite_set.is_front_art == bool(form is not None and form.front_sprite_id)

    def _build(self, species: PokemonSpecies, form: Optional[PokemonSpecialForm], use_shiny: bool, fetched):
        art, raw_res = fetched
        if art and form is not None:
            from PySide6.QtGui import QImage, QPixmap
            from .front_art import build_clips, trimmed

            picture = QImage()
            if picture.loadFromData(art[0], "PNG"):
                clips = build_clips(picture, form.kind, art[1])
                idle = [pm.toImage() for pm in clips["Idle"].frames[0]]
                return PokemonSpriteSet(
                    species.id, use_shiny, clips, is_front_art=True,
                    thumb_frames=[QPixmap.fromImage(f) for f in trimmed(idle)],
                )
            return None
        built = self._build_qpixmaps(species.id, raw_res, form.kind if form else None) if raw_res else None
        if built and form is not None and not form.is_power_up and "Idle" in built.clips:
            # Their frames are mostly empty, so they would look tiny in a list
            from PySide6.QtGui import QPixmap
            from .front_art import trimmed

            built.thumb_frames = [QPixmap.fromImage(f) for f in trimmed([pm.toImage() for pm in built.clips["Idle"].frames[0]])]
        return built

    @staticmethod
    def _build_qpixmaps(
        species_id: int,
        raw_res: Tuple[bool, Dict[str, Tuple[RawAnimMeta, bytes]]],
        glow: Optional[str] = None,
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
                    if glow:
                        from .front_art import outlined

                        sub = outlined(sub, glow)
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
        shadow_size = next(iter(clips_raw.values()))[0].shadow_size
        return PokemonSpriteSet(species_id=species_id, is_shiny=use_shiny, clips=clips, shadow_size=shadow_size)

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

            def pure_white(x: int, y: int) -> bool:
                if not (0 <= x < w and 0 <= y < h):
                    return False
                c = img.pixelColor(x, y)
                return c.alpha() > 0 and min(c.red(), c.green(), c.blue()) >= 250

            while q:
                x, y = q.popleft()
                c = img.pixelColor(x, y)
                removable = (c.alpha() < 40) or (c.red() >= 215 and c.green() >= 190 and c.blue() >= 195)
                if not removable:
                    continue
                img.setPixelColor(x, y, transparent)
                # Around a corner only pure white belongs to the halo, the rest may be a highlight of the item
                corners = [(x + dx, y + dy) for dx in (-1, 1) for dy in (-1, 1) if pure_white(x + dx, y + dy)]
                for nx, ny in [(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)] + corners:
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
