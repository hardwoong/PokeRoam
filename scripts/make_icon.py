#!/usr/bin/env python3
"""Generates a crisp pixel-art Pokéball macOS .icns icon directly (pure Python stdlib)."""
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

def make_png(size):
    scale = size // 16
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        gy = min(15, y // scale)
        row = GRID[gy]
        for x in range(size):
            gx = min(15, x // scale)
            r, g, b, a = PALETTE[row[gx]]
            raw.extend((r, g, b, a))

    def chunk(tag, data):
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

def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_icns = os.path.join(root, "PokeRoam.app", "Contents", "Resources", "AppIcon.icns")
    os.makedirs(os.path.dirname(out_icns), exist_ok=True)

    # Modern macOS ICNS embeds PNG payloads directly in these chunk types
    entries = [
        (b"icp4", 16),
        (b"icp5", 32),
        (b"icp6", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic09", 512),
        (b"ic10", 1024),
    ]
    body = bytearray()
    for tag, sz in entries:
        png = make_png(sz)
        body.extend(tag)
        body.extend(struct.pack(">I", 8 + len(png)))
        body.extend(png)

    icns = b"icns" + struct.pack(">I", 8 + len(body)) + bytes(body)
    with open(out_icns, "wb") as f:
        f.write(icns)
    print(f"Generated {out_icns} ({len(icns)} bytes)")

if __name__ == "__main__":
    main()
