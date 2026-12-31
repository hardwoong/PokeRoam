"""Desktop loops for special forms without 8-direction sprites, and the glow of all special forms.

Gigantamax forms come as one still battle picture (PokeAPI, 96x96). Mega forms and fusions are in `Resources/forms`, drawn as
coarsely as the walking sprites.

Everything here works on QImage, so it may run outside the GUI thread.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QTransform

# Battle art is finer than the walking sprites, so one art pixel is drawn smaller than a sprite pixel.
# Gigantamax Pokémon tower over the party; Mega Pokémon are about as big as a fully evolved one.
DENSITY = {"gmax": 0.75, "mega": 0.5, "fusion": 0.5, "change": 0.5}
CRIMSON = QColor(214, 28, 78)
# Top to bottom: the rainbow of the Mega Evolution symbol.
RAINBOW = (QColor(244, 98, 160), QColor(250, 190, 74), QColor(110, 214, 122), QColor(74, 176, 246), QColor(164, 112, 246))

# Ticks per frame, then (pixels off the ground, rows squashed out of the body, step of the walk) for each frame.
MOTIONS = {
    "battle": {
        "Idle": (16, ((0, 0, 0), (0, 1, 0), (0, 2, 0), (0, 1, 0))),
        "Walk": (9, ((0, 2, 0), (2, 0, 0), (4, 0, 0), (2, 0, 0))),
        "Hop": (7, ((0, 4, 0), (5, 0, 0), (9, 0, 0), (5, 0, 0))),
        "Sleep": (34, ((0, 4, 0), (0, 5, 0), (0, 6, 0), (0, 5, 0))),
    },
    "still": {
        "Idle": (32, ((0, 0, 0), (0, 1, 0))),
        "Walk": (9, ((0, 1, 0), (1, 0, 0), (2, 0, 0), (1, 0, 0))),
        "Hop": (7, ((0, 2, 0), (3, 0, 0), (5, 0, 0), (3, 0, 0))),
        "Sleep": (68, ((0, 2, 0), (0, 3, 0))),
    },
    "walk": {
        "Idle": (32, ((0, 0, 0), (0, 1, 0))),
        "Walk": (9, ((0, 0, 0), (0, 0, 1), (0, 0, 2), (0, 0, 3))),
        "Hop": (7, ((0, 2, 0), (3, 0, 1), (5, 0, 1), (3, 0, 1))),
        "Sleep": (68, ((0, 2, 0), (0, 3, 0))),
    },
}

MIRROR = QTransform().scale(-1, 1)
_ARGB = QImage.Format.Format_ARGB32_Premultiplied
_ALPHA = QImage.Format.Format_Alpha8
_VISIBLE = bytes(255 if a > 8 else 0 for a in range(256))
_BODY = bytes(255 if a > 100 else 0 for a in range(256))
_AROUND = (QPoint(-1, 0), QPoint(1, 0), QPoint(0, -1), QPoint(0, 1))


def _canvas(width: int, height: int) -> QImage:
    image = QImage(width, height, _ARGB)
    image.fill(Qt.GlobalColor.transparent)
    return image


def opaque_rect(image: QImage) -> Optional[QRect]:
    """Bounds of the visible pixels."""
    alpha = image.convertToFormat(_ALPHA)
    data, step, width = bytes(alpha.constBits()).translate(_VISIBLE), alpha.bytesPerLine(), alpha.width()
    rows = [(y, data[y * step:y * step + width]) for y in range(alpha.height())]
    rows = [(y, row) for y, row in rows if any(row)]
    if not rows:
        return None
    left = min(width - len(row.lstrip(b"\0")) for _, row in rows)
    right = max(len(row.rstrip(b"\0")) for _, row in rows)
    return QRect(left, rows[0][0], right - left, rows[-1][0] - rows[0][0] + 1)


def trimmed(images: List[QImage]) -> List[QImage]:
    """Cuts the empty border off all frames alike, so the loop does not jitter."""
    bounds = QRect()
    for image in images:
        bounds = bounds.united(opaque_rect(image) or QRect())
    return images if bounds.isEmpty() else [image.copy(bounds) for image in images]


def outlined(image: QImage, kind: str, pad: int = 0) -> QImage:
    """A glow as a pixel outline around the body: crimson for Gigantamax, rainbow for Mega Evolution, none for the others."""
    if kind not in ("mega", "gmax"):
        return image
    base = _canvas(image.width() + pad * 2, image.height() + pad * 2)
    p = QPainter(base)
    p.drawImage(pad, pad, image)
    p.end()

    alpha = base.convertToFormat(_ALPHA)
    solid = bytes(alpha.constBits()).translate(_BODY)
    body = QImage(solid, alpha.width(), alpha.height(), alpha.bytesPerLine(), _ALPHA)

    def grown(mask: QImage) -> QImage:
        out = _canvas(base.width(), base.height())
        painter = QPainter(out)
        painter.drawImage(0, 0, mask)
        for step in _AROUND:
            painter.drawImage(step, mask)
        painter.end()
        return out

    near = grown(body)
    far = grown(near)
    result = _canvas(base.width(), base.height())
    p = QPainter(result)
    p.setOpacity(0.35)
    p.drawImage(0, 0, far)
    p.setOpacity(1.0)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
    p.drawImage(0, 0, near)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    p.setOpacity(0.92)
    p.drawImage(0, 0, near)
    p.setOpacity(1.0)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
    p.drawImage(0, 0, body)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    if kind == "gmax":
        p.fillRect(result.rect(), CRIMSON)
    else:
        tint = QLinearGradient(0, 0, 0, result.height())
        for i, color in enumerate(RAINBOW):
            tint.setColorAt(i / (len(RAINBOW) - 1), color)
        p.fillRect(result.rect(), tint)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    p.drawImage(0, 0, base)
    p.end()
    return result


def _round_up(value: float) -> int:
    return math.ceil(value / 4) * 4


def bundled_form(species_id: int, form_id: str, shiny: bool) -> Optional[Tuple[bytes, str]]:
    """The PNG of a form in `Resources/forms` and its style, "walk" or "still"."""
    here = Path(__file__).resolve().parent
    for folder in (Path(getattr(sys, "_MEIPASS", here)), here.parent.parent / "Sources" / "PokeRoam" / "Resources"):
        for style in ("walk", "still"):
            path = folder / "forms" / f"{species_id}_{form_id}_{style}{'_shiny' if shiny else ''}.png"
            if path.is_file():
                return path.read_bytes(), style
    return None


def build_clips(picture: QImage, kind: str, style: str = "battle") -> Dict[str, object]:
    """Idle, walk, hop and sleep loops for a picture that looks to the left, or for a sheet of the "walk" style:
    four steps (columns) facing down, left, right and up (rows)."""
    from PySide6.QtGui import QPixmap

    from .sprite_manager import ParsedAnimClip

    if style == "walk":
        w, h = picture.width() // 4, picture.height() // 4
        down, left, right, up = (
            [outlined(picture.copy(x * w, y * h, w, h), kind, pad=2) for x in range(4)] for y in range(4))
        poses = [down, right, right, right, up, left, left, left]
    else:
        left = [outlined(trimmed([picture])[0], kind, pad=2)]
        right = [art.transformed(MIRROR) for art in left]
        poses = [right if d in (1, 2, 3) else left for d in range(8)]  # Directions 1 to 3 face right
    density = DENSITY[kind] if style == "battle" else 1

    art = poses[0][0]
    # The overlay puts the ground shadow a third of the frame below the middle.
    height = _round_up((art.height() + 10) / 0.83)
    width = _round_up(art.width() + 2)
    ground = height - round(height * 0.17)

    clips: Dict[str, object] = {}
    for action, (ticks, steps) in MOTIONS[style].items():
        loops: Dict[int, List[object]] = {}
        for row in poses:
            if id(row) in loops:
                continue
            loops[id(row)] = frames = []
            for lift, squash, pose in steps:
                frame = _canvas(width, height)
                body = art.height() - squash
                p = QPainter(frame)
                p.drawImage(QRect((width - art.width()) // 2, ground - lift - body, art.width(), body), row[pose])
                p.end()
                frames.append(QPixmap.fromImage(frame))
        clips[action] = ParsedAnimClip(
            name=action,
            frame_width=int(width * density),
            frame_height=int(height * density),
            durations=[ticks] * len(steps),
            frames=[loops[id(row)] for row in poses],
        )
    return clips
