<div align="center">

<img src="assets/icon.png" width="112" alt="PokeRoam icon">

# PokeRoam

**Gen 1–9 pixel Pokémon roaming your desktop — raised by wall-clock time and your AI coding tokens.**

[![Release](https://img.shields.io/github/v/release/hardwoong/PokeRoam?color=444d56&label=release)](https://github.com/hardwoong/PokeRoam/releases)
[![macOS](https://img.shields.io/badge/macOS-14%2B%20Swift%20Native-0969da?logo=apple&logoColor=white)](#quick-start)
[![Windows](https://img.shields.io/badge/Windows-10%2F11%20PySide6%20%2B%20Win32-0078D6?logo=windows&logoColor=white)](#quick-start)
[![Pokédex](https://img.shields.io/badge/Pok%C3%A9dex-Gen%201--9%20(984%20species)-ef5350)](#pokérogue-4-tier-rarity--pacing)
[![Privacy](https://img.shields.io/badge/Privacy-Local%20Read--Only-22c55e)](#privacy--network-transparency)
[![License](https://img.shields.io/badge/license-MIT-3fb950)](LICENSE)

[한국어](README.md) · **English**

<br>

<img src="assets/demo-roam-en.gif" width="720" alt="PokeRoam desktop roaming demo — Pikachu token boost ⚡ +12.4M hop, Eevee nap, visiting friend Gengar">

</div>

---

**PokeRoam** is a lightweight, **macOS & Windows** desktop Pokémon companion that hatches eggs and raises **984 Gen 1–9 Pokémon** right on your wallpaper using passive time plus **Claude Code, Antigravity (`agy`), Codex CLI, Gemini CLI, OpenCode, and Cursor** token acceleration.

Unlike always-on-top pets that block your editor, PokeRoam lives strictly on the **desktop layer** (`desktopIconWindow + 1` on macOS / `HWND_BOTTOM` on Windows) with dynamic click-through, authentic mainline evolution mechanics, official **PokéRogue 4-tier rarity**, **Gimmighoul Coin** economy (Mega Evolution & Gigantamax), **zero-setup 6-char Friend Codes** for cross-platform desktop visits, and optional GitHub Secret Gist Cloud Save Sync.

> Token usage is scanned strictly read-only from local logs across **6 AI coding tools** (Claude Code, Antigravity, Codex CLI, Gemini CLI, OpenCode, and Cursor). Prompts, code, and project paths are never read or transmitted. Unofficial, non-commercial fan project — see [License & Disclaimer](#license--disclaimer).

---

## Highlights

- **8-Directional Desktop Roaming:** PMDCollab/SpriteCollab `Walk`, `Idle`, `Sleep` (`zZz`), and `Hop` animations across **984 species** (522 base lines, 975 shinies). Drag any Pokémon across the screen, pet them with your cursor (`♥`), or hide everything instantly with the global **Boss Key** (`⌘⌥⇧P` / `Ctrl+Alt+Shift+P`).
- **Living Desktop — 25 Natures, Social Interactions, Diary & Box Expeditions (`v1.9.0`):**
  - Every Pokémon rolls one of the **25 canonical Pokémon Natures** mapped to 8 behavior archetypes (Timid scurries from the cursor, Lonely seeks friends & co-naps, Playful initiates tag chases, Relaxed takes long naps, Hasty darts quickly).
  - Calm, concurrency-controlled **Pokémon-to-Pokémon interactions** (Co-Napping, Playful Chase, Friendly Greet) and a persistent **📖 Adventure Diary** recording hatches, evolutions, naps, chases, and expeditions.
  - **🎒 Box Expeditions:** Send up to 3 rested Box Pokémon to 5 iconic destinations (Viridian Forest, Mt. Moon, Power Plant, Cerulean Cave, Distortion World) for Gimmighoul Coins, Evolution Items, Rare Candies, Egg EP, and Friendship.
  - **Smart Egg Pacing:** Default 6-Pokémon party (preserves existing saves, configurable 1–30) with smooth daily token diminishing returns on Egg hatching (`100% / 70% / 30% / 10%`) while leveling & coins stay 100%.
- **Animated Popover Sprites:** Official **Gen 5 (BW) animated battle pixel GIFs** for `#001–#649` (including shiny), with seamless **PMDCollab multi-frame fallback** for Gen 6–9 and Mega/Gigantamax forms.
- **Authentic Mainline Evolutions:**
  - **Canonical Gender (`♂` / `♀` / genderless):** Rolled from PokéAPI `gender_rate` on hatch, enforcing gender-specific evolutions (Gallade, Froslass, Vespiquen, Salazzle, Mothim/Wormadam).
  - **356 Level Evolutions:** Mainline levels + real system-clock day/night splits + equalized 50/50 split branches (Yamask Lv.34, Nincada Lv.20).
  - **86 Item & Trade Evolutions:** Evolution Shop with **10 Evolution Stones**, **Linking Cord** (unifying all 24 trade evos), and **15 Dedicated Evolution Items** — with auto-recommendations for your owned Pokémon.
  - **19 Friendship Evolutions:** Build friendship (`0 → 100%`) passively while roaming (`+2/hr`), petting (`+2`, 60s cooldown), or feeding Rare Candies (`+15`), with real day/night splits (Espeon/Umbreon, Lucario, etc.).
  - **Real Desktop Walk Steps:** Tracks actual pixels walked across your desktop (~48pt/step) for **1,000-step** evolutions (Pawmo → Pawmot).
- **Gimmighoul Coin Economy & Shop:** Earn coins from coding (`+0.35 / 1M tokens`), time (`+0.5/hr`), hatches (`+15` / `+60` shiny), evolutions (`+25`), and **Lv.100 mastery bonuses**. Unlock **93 Mega / Primal forms** (branch-selectable X/Y/Z with iridescent aura), **31 Gigantamax forms** (crimson aura + 3 orbiting clouds), **Everstone** (reusable), **Rare Candy**, **Rare Egg Booster**, **Shiny Charm**, or evolve Gimmighoul `#0999` with **999 coins**!
- **English & Korean UI (Auto-Detect + Live Switch):** Automatically matches your OS language (English on non-Korean systems, Korean on Korean systems) and lets you switch between `Auto / 한국어 / English` anytime in Config — including all 984 Pokémon names, Mega/Gigantamax forms, and 26 evolution items.
- **Cross-Platform Friends & Cloud Save (`macOS ↔ Windows`):**
  - Share your auto-generated **6-char Friend Code** (zero GitHub token or signup required — powered by an open-source Cloudflare Workers + D1 relay in `server/` with change-only uploads and single-request batch sync), invite up to **3 friends' 👑 Lead Pokémon** onto your desktop, and register unseen friend Pokémon in your Pokédex with **PokéRogue-style dimmed pixel Pokéballs**. Legacy GitHub Gist URLs/IDs remain supported.
  - Optionally sync your full save across devices via a **private GitHub Gist** (`pokeroam_save.json`) while keeping each PC's local token baseline and display settings intact.

---

## Tour

<div align="center">
<table>
<tr>
<td align="center" width="50%">
<img src="assets/screenshot-home.png" width="340" alt="PokeRoam Home tab — Egg progress, today's AI token boost, roaming party, and visiting friend guest"><br>
<sub><b>Home</b> — Egg progress · 6 AI coding tools token boost · 👑 Lead Pokémon · Visiting friend</sub>
</td>
<td align="center" width="50%">
<img src="assets/screenshot-shop.png" width="340" alt="PokeRoam Evolution Shop tab — Gimmighoul Coins, owned-Pokémon recommendations, Mega Stone, Max Soup, Linking Cord"><br>
<sub><b>Evolution Shop</b> — Owned-Pokémon recommendations · Mega Stone · Max Soup · Linking Cord</sub>
</td>
</tr>
</table>
</div>

---

## PokéRogue 4-Tier Rarity & Pacing

Every evolution line uses a fixed official [PokéRogue](https://github.com/pagefaultgames/pokerogue) Egg Tier (rarity never shifts upon evolving):

| Tier | PokéRogue Cost | Standard Hatch | Rare Booster | Lv.100 EP | Lv.100 Coin Bonus |
| :--- | :--- | :---: | :---: | ---: | ---: |
| **Common** | 1–3 | `67.0%` | `0%` | `220,000 EP` | **+80 coins** |
| **Rare** | 4–5 | `25.0%` | `68.0%` | `380,000 EP` | **+160 coins** |
| **Epic** | 6–7 (Sub-leg / Mythical / Paradox / UB) | `6.8%` | `27.0%` | `580,000 EP` | **+300 coins** |
| **Legendary** | 8–10 (Box-art Legendaries) | `1.2%` | `5.0%` | `900,000 EP` | **+500 coins** |

- **Egg Hatching (`100,000 EP` at `1.0x`):** ~3.5 days pure time (`1,200 EP/hr`), ~1.9 days at 50M tokens/day (`+450 EP/1M`), ~1.35 days at 100M tokens/day.

---

## Quick Start

### macOS (Native Swift · Zero External Dependencies)
Requires **macOS 14+**. Download the prebuilt `PokeRoam-v1.9.0-macOS-arm64.zip` from [GitHub Releases](https://github.com/hardwoong/PokeRoam/releases/latest), or build from source with Xcode Command Line Tools (`swift`):
```bash
git clone https://github.com/hardwoong/PokeRoam.git
cd PokeRoam
bash scripts/build_app.sh
open ./PokeRoam.app
```

### Windows (PySide6 + Win32)
Requires **Windows 10/11** and **Python 3.10+** (includes `\\?\` extended-length path handling for >260-char Claude subagent JSONL logs):
```powershell
git clone https://github.com/hardwoong/PokeRoam.git
cd PokeRoam\windows
.\run_win.bat        # Auto-creates .venv, installs PySide6, launches in system tray
.\build_exe.bat      # Optional: builds standalone windows\dist\PokeRoam.exe
```

---

## Privacy & Network Transparency

- **Read-Only Local Token Scanning (6 AI Coding Tools):** Only token counters are scanned locally from the paths below — prompts, code, and project paths are never read or transmitted:
  - **Claude Code:** `~/.claude/projects/**/*.jsonl`
  - **Antigravity (`agy`):** `~/.gemini/antigravity*/conversations/*.db`
  - **Codex CLI:** `~/.codex/sessions/**/*.jsonl`
  - **Gemini CLI:** `~/.gemini/tmp/**/chats/session-*.json`
  - **OpenCode:** `~/.local/share/opencode/storage/message/**/*.json`
  - **Cursor:** `~/Library/Application Support/Cursor/User/globalStorage/state.vscdb` *(Windows: `%APPDATA%\Cursor\User\globalStorage\state.vscdb`)*
- **Outbound Hosts (only 3):**
  1. `raw.githubusercontent.com` — On-demand sprite caching (`PMDCollab/SpriteCollab`, `PokeAPI/sprites`) and update check (`version.json`).
  2. `pokeroam-sync.swpark0430.workers.dev` — Lightweight open-source Cloudflare Workers + D1 relay (`server/`) for zero-setup 6-char Friend Codes. Stores only nickname, roaming party, Pokédex count, and optional token totals (off by default) — never prompts, code, or paths.
  3. `api.github.com` — Used only when you explicitly enable optional Cloud Save Sync (or legacy Gist friends).
- **100% Save Compatibility (`state.json`):** macOS (`~/Library/Application Support/PokeRoam/state.json`) and Windows (`%LOCALAPPDATA%\PokeRoam\state.json`) share an identical format; optional GitHub PAT is stored separately in `gist_token.txt` (`0600`).

---

## License & Disclaimer

**MIT License** — covers original source code only (see [LICENSE](LICENSE)).

PokeRoam is an **unofficial, non-commercial fan project** not affiliated with Nintendo, Creatures Inc., GAME FREAK inc., or The Pokémon Company. All Pokémon trademarks and sprite assets belong to their respective owners and are fetched on demand from [PMDCollab/SpriteCollab](https://github.com/PMDCollab/SpriteCollab) (CC BY-NC 4.0) and [PokéAPI](https://pokeapi.co).
