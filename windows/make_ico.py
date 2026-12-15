#!/usr/bin/env python3
"""Generates a crisp pixel-art Pokéball Windows .ico file using pure Python stdlib."""
import os
import struct
import zlib

GRID = [
    "................",
    ".....kkkkkk.....",
    "...kkrrrrrrkk...",
    "..krrRRRRRRrrk..",
    ".krRRrrrrrrRRrk.",
    ".krRrrrrrrrrRrk.",
    ".krrrkrrrrkrrrk.",
    ".kkkkkwwwwkkkkk.",
    ".kkkkkwWWwkkkkk.",
    ".kwwwkwwwwkwwwk.",
    ".kwWWwwwwwwWWwk.",
    ".kwWWwwwwwwWWwk.",
    "..kwwWWWWWWwwk..",
    "...kkwwwwwwkk...",
    ".....kkkkkk.....",
    "................",
]

PALETTE = {
    ".": (0, 0, 0, 0),
    "k": (30, 32, 42, 255),
    "r": (229, 57, 53, 255),
    "R": (255, 110, 100, 255),
    "w": (235, 240, 246, 255),
    "W": (255, 255, 255, 255),
}


def make_png(size: int) -> bytes:
    scale = max(1, size // 16)
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        gy = min(15, y // scale)
        row = GRID[gy]
        for x in range(size):
            gx = min(15, x // scale)
            r, g, b, a = PALETTE[row[gx]]
            raw.extend((r, g, b, a))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    out_ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PokeRoam.ico")
    sizes = [16, 32, 48, 64, 128, 256]
    pngs = [(sz, make_png(sz)) for sz in sizes]

    header = struct.pack("<HHH", 0, 1, len(pngs))
    entries = bytearray()
    offset = 6 + 16 * len(pngs)
    for sz, png in pngs:
        dim = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset))
        offset += len(png)

    with open(out_ico, "wb") as f:
        f.write(header)
        f.write(entries)
        for _sz, png in pngs:
            f.write(png)
    print(f"Generated {out_ico}")


if __name__ == "__main__":
    main()
