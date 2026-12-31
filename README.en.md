<div align="center">

[한국어](README.md) · **English**

# PokeRoam

**Your Pokémon roam behind your windows. Using Claude Code or Cursor helps their Eggs hatch faster.**

**[Apple Silicon Mac · ZIP](https://github.com/hardwoong/PokeRoam/releases/download/v2.6.0/PokeRoam-v2.6.0-macOS-arm64.zip)** &nbsp; · &nbsp; **[Windows x64 (Beta) · EXE](https://github.com/hardwoong/PokeRoam/releases/download/v2.6.0/PokeRoam-v2.6.0-Windows-x64.exe)**

<sub>v2.6.0 · macOS 14+ / Windows 10–11 · Unsigned builds · [First launch](#quick-start)</sub>

<img src="assets/demo-roam-en.gif" width="800" alt="A real recording: the editor goes down and Pokémon walk around the desktop behind it">

</div>

You start with one Pokémon. Eggs hatch and your party levels up over time, even if you never use an AI tool. Open the menu bar Egg or the system tray Poké Ball to check on them.

Free, unofficial fan project. No account required. Token usage is calculated locally. PokeRoam never stores or sends your prompts or code. [Privacy](#privacy--network-transparency) · [Guide](docs/GUIDE.en.md)

## Highlights

<details>
<summary>Explore growth, evolution, mini-games and friend visits</summary>

- **8-Directional Desktop Roaming:** PMDCollab/SpriteCollab `Walk`, `Idle`, `Sleep` (`zZz`), and `Hop` animations across **984 species** (522 base lines, 975 shinies). Drag any Pokémon across the screen, pet them with your cursor (`♥`), or hide everything instantly with the global **Boss Key** (`⌘⌥⇧P` / `Ctrl+Alt+Shift+P`).
- **Living Desktop — 25 Natures, Social Interactions, Diary & Box Expeditions (`v1.9.0`):**
  - Every Pokémon rolls one of the **25 canonical Pokémon Natures** mapped to 8 behavior archetypes (Timid scurries from the cursor, Lonely seeks friends & co-naps, Playful initiates tag chases, Relaxed takes long naps, Hasty darts quickly).
  - Calm, concurrency-controlled **Pokémon-to-Pokémon interactions** (Co-Napping, Playful Chase, Friendly Greet) and a persistent **📖 Adventure Diary** recording hatches, evolutions, naps, chases, and expeditions.
  - **🎒 Box Expeditions:** Send up to 3 rested Box Pokémon to 8 iconic destinations (Viridian Forest, Poni Plains, Mt. Moon, Shoal Cave, Power Plant, Mt. Chimney, Cerulean Cave, Distortion World) for Gimmighoul Coins, Evolution Items, Rare Candies, Egg EP, and Friendship. Each destination favors certain types (Fire at Mt. Chimney, Water and Ice at Shoal Cave, and so on): every matching Pokémon adds `+10%` coins and `+5%p` Evolution Item chance.
  - **Growth pace** — Hatching and leveling earn a flat 450 EP per million tokens. Your party defaults to 6 Pokémon (adjustable from 1 to 30). Existing eggs keep their original target. Overflow carries over to subsequent eggs.
- **Pokémon Detail Pages:** Click a Pokédex cell or the name of an owned Pokémon for its generation, types, category, size, Pokédex entry, evolution conditions, and good expeditions. Owned Pokémon also show nature, bond, steps, and days together. Click the picture to turn it over like a card and see the official artwork. Pokémon you have not met show only a silhouette, types, and rarity.
- **Desktop Events and Mini-games:** A mystery visitor, a disguised Ditto, a sleeping Snorlax, or Team Rocket may show up on your desktop, and Berry Catch, a 1v1 Race, and Fishing earn extra coins. Missing one costs nothing.
- **Animated Popover Sprites:** Official **Gen 5 (BW) animated battle pixel GIFs** for `#001–#649` (including shiny), with seamless **PMDCollab multi-frame fallback** for Gen 6–9 and Mega/Gigantamax forms.
- **Authentic Mainline Evolutions:**
  - **Canonical Gender (`♂` / `♀` / genderless):** Rolled from PokéAPI `gender_rate` on hatch, enforcing gender-specific evolutions (Gallade, Froslass, Vespiquen, Salazzle, Mothim/Wormadam).
  - **356 Level Evolutions:** Mainline levels + real system-clock day/night splits + equalized 50/50 split branches (Yamask Lv.34, Nincada Lv.20).
  - **86 Item & Trade Evolutions:** Evolution Shop with **10 Evolution Stones**, **Linking Cord** (unifying all 24 trade evos), and **15 Dedicated Evolution Items** — with auto-recommendations for your owned Pokémon.
  - **19 Friendship Evolutions:** Build friendship (`0 → 100%`) passively while roaming (`+2/hr`), petting (`+2`, 60s cooldown), or feeding Rare Candies (`+15`), with real day/night splits (Espeon/Umbreon, Lucario, etc.).
  - **Real Desktop Walk Steps:** Tracks actual pixels walked across your desktop (~48pt/step) for **1,000-step** evolutions (Pawmo → Pawmot).
- **Gimmighoul Coin Economy & Shop:** Earn coins from coding (`+0.35 / 1M tokens`), time (`+0.5/hr`), hatches (`+15` / `+60` shiny), evolutions (`+25`), and **Lv.100 mastery bonuses**. Unlock **93 Mega / Primal forms** (branch-selectable X/Y/Z with a rainbow outline), **31 Gigantamax forms** (own pixel art, crimson outline + 3 orbiting clouds), **7 fusions** of Kyurem, Necrozma, and Calyrex, the **4 formes** of Deoxys, the **Origin Forme** of Dialga, Palkia, and Giratina, **Hoopa Unbound**, the **Therian Forme** of Tornadus, Thundurus, Landorus, and Enamorus, **Crowned Sword Zacian** and **Crowned Shield Zamazenta**, **Everstone** (reusable), **Rare Candy**, **Roto Hatch** (+10% Egg progress, 3 a day), **Rare Egg Booster**, **Explorer Kit** (up to 3 expeditions at once), **Shiny Charm**, or evolve Gimmighoul `#0999` with **999 coins**!
- **English & Korean UI (Auto-Detect + Live Switch):** Automatically matches your OS language (English on non-Korean systems, Korean on Korean systems) and lets you switch between `Auto / 한국어 / English` anytime in Config — including all 984 Pokémon names, Mega/Gigantamax forms, and 26 evolution items.
- **Cross-Platform Friends & Cloud Save (`macOS ↔ Windows`):**
  - Press `Start Sharing My Profile` to get a **6-character Friend Code**, with no sign-up or GitHub token. Friends with your code can see your party and, only if you turn it on, all your other Pokémon. You can enter a friend's code without sharing your own profile. The small server behind it is open source in `server/`. Invite up to **3 friends' 👑 Lead Pokémon** onto your desktop, and register unseen friend Pokémon in your Pokédex with **PokéRogue-style dimmed pixel Pokéballs**. Legacy GitHub Gist URLs/IDs remain supported.
  - **Trade Pokémon:** press a friend's Pokémon, then `Ask for a trade`, and pick the one to give. When your friend accepts, the two change places with their level, shiny color, forms, and Everstone. You don't have to be online together, and a lost connection never loses or doubles a Pokémon. Haunter, Kadabra, Machoke, Graveler, and four others evolve right away, and the **Linking Cord** still evolves them if you play alone.
  - Optionally sync your full save across devices via a **private GitHub Gist** (`pokeroam_save.json`) while keeping each PC's local token baseline and display settings intact.

</details>

## Tour

<div align="center">
<img src="docs/images/en/home.png" width="300" alt="Home showing Egg progress, token boosts and an example party"><br>
<sub><b>Home</b>: the Egg, today's token boost, and the Pokémon on your desktop</sub><br><br>
<img src="docs/images/en/shop.png" width="340" alt="PokeRoam Evolution Shop tab — Gimmighoul Coins, owned-Pokémon recommendations, Mega Stone, Max Soup, Linking Cord"><br>
<sub><b>Evolution Shop</b> — Owned-Pokémon recommendations · Mega Stone · Max Soup · Linking Cord</sub>
</div>

See the **[Feature Guide](docs/GUIDE.en.md)** for expeditions, Pokémon pages, mini-games, and how everything works.

---

## PokéRogue 4-Tier Rarity & Pacing

Every evolution line uses a fixed official [PokéRogue](https://github.com/pagefaultgames/pokerogue) Egg Tier (rarity never shifts upon evolving):

| Tier | PokéRogue Cost | Standard Hatch | Rare Booster | Lv.100 EP | Lv.100 Coin Bonus |
| :--- | :--- | :---: | :---: | ---: | ---: |
| **Common** | 1–3 | `67.0%` | `0%` | `220,000 EP` | **+80 coins** |
| **Rare** | 4–5 | `25.0%` | `68.0%` | `380,000 EP` | **+160 coins** |
| **Epic** | 6–7 (Sub-leg / Mythical / Paradox / UB) | `6.8%` | `27.0%` | `580,000 EP` | **+300 coins** |
| **Legendary** | 8–10 (Box-art Legendaries) | `1.2%` | `5.0%` | `900,000 EP` | **+500 coins** |

- **Today's tokens and tokens counted for growth:** today's number on the Home tab counts from midnight, while `Counted for growth since tracking began` only counts tokens used after you first opened the app. Tokens used before that do not add growth. If you used 1M before installing and 200K after, today shows 1.2M and growth shows 200K.
- **Egg Hatching (`120,000 EP`):** ~4.17 days pure time (`1,200 EP/hr`), ~2.34 days at 50M tokens/day (`+450 EP/1M`), ~1.63 days at 100M tokens/day.

---

## Desktop Events & Mini-games (macOS and Windows)

On Windows, choose a player or open game settings from the Home card. Ignoring or failing an event costs nothing. Turn them off or tune frequency, difficulty, sound and effects in `[Settings]`.

- **Desktop events** (about once an hour): an exclamation mark appears next to the Egg in the menu bar, or on the tray icon on Windows. Click it whenever you like, and the event shows up above your windows. Click a mystery visitor before it flees, spot the Ditto among your party, wake a sleeping Snorlax, stop Team Rocket's claw.
- **Mini-games** (Games tab): Berry Catch (drag your Pokémon) and a 1v1 race just below the macOS menu bar or above the Windows taskbar. Press `Space` to jump and `Esc` to quit. Well-timed jumps boost your speed.
- **Rewards**: drag at least 80 points and catch fruit, or finish a race with at least two jumps. Berry Catch and Race share a daily rate of 100% for the first 60 base coins, 50% for the next 60 and 10% thereafter. Fractions accrue until midnight.
- **Fishing**: open the pond and drop a Pokémon on it. When a fish bites, click the pond or the 🎣 in the menu bar (a blue exclamation mark on the tray icon on Windows).

---

## Quick Start

### macOS (Native Swift · Zero External Dependencies)
Requires **macOS 14 or later on a Mac with Apple Silicon (M1 or later)**. There is no download for Intel Macs. Get the latest `macOS-arm64.zip` from [GitHub Releases](https://github.com/hardwoong/PokeRoam/releases/latest), unzip it, and move `PokeRoam.app` to your Applications folder.

The first time only, macOS blocks the app because it is not signed with an Apple developer account:
1. Open `PokeRoam.app` once and close the message that appears.
2. In `System Settings` > `Privacy & Security`, scroll down and click `Open Anyway`. The button is available for about an hour after you try to open the app.
3. Enter your login password. After that, it opens normally. ([Apple's guide](https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac))

Or build from source with Xcode Command Line Tools (`swift`):
```bash
git clone https://github.com/hardwoong/PokeRoam.git
cd PokeRoam
bash scripts/build_app.sh
open ./PokeRoam.app
```

### Windows (PySide6 + Win32)
Requires **Windows 10/11 (64-bit)**. Download the latest `Windows-x64.exe` from [GitHub Releases](https://github.com/hardwoong/PokeRoam/releases/latest) and run it (v2.0.0 and later, no Python needed). If `Windows protected your PC` appears the first time, click `More info`, then `Run anyway`. It shows up because the app is not signed.

Or run from source with **Python 3.10+** (includes `\\?\` extended-length path handling for >260-char Claude subagent JSONL logs):
```powershell
git clone https://github.com/hardwoong/PokeRoam.git
cd PokeRoam\windows
.\run_win.bat        # Auto-creates .venv, installs PySide6, launches in system tray
.\build_exe.bat      # Optional: builds standalone windows\dist\PokeRoam.exe
```

---

## Privacy & Network Transparency

- **Token logs (on this computer only):** The files below are opened read-only, and only the token numbers are used. The prompts, chats, code, and project paths in the same files are never saved or sent.
  - **Claude Code:** `~/.claude/projects/**/*.jsonl`
  - **Antigravity (`agy`):** `~/.gemini/antigravity*/conversations/*.db`
  - **Codex CLI:** `~/.codex/sessions/**/*.jsonl`
  - **Gemini CLI:** `~/.gemini/tmp/**/chats/session-*.json`
  - **OpenCode:** `~/.local/share/opencode/storage/message/**/*.json`
  - **Cursor:** `~/Library/Application Support/Cursor/User/globalStorage/state.vscdb` *(Windows: `%APPDATA%\Cursor\User\globalStorage\state.vscdb`)*
- **What goes over the internet:** this is the full list.

  | What | When | Where | What is sent |
  | :--- | :--- | :--- | :--- |
  | **Sharing my profile** | After you press `Start Sharing My Profile`, when your Pokémon or Pokédex change while sharing is on | `pokeroam-sync.swpark0430.workers.dev` *(and your old Gist, if you once shared that way)* | Name, operating system, roaming party and other Pokémon you own (species, level, gender, shiny, form), and Pokédex, shiny, and owned counts. The other Pokémon only while `Show all my Pokémon` is on, token counts only if you turn them on |
  | **Getting friends' profiles** | When you add a friend, when you open the Friends tab, at launch, and every 10 minutes | Same as above *(`api.github.com` for older Gist friends)* | The codes of the friends you added |
  | **Trading Pokémon** | When you offer, accept, decline, or cancel. While you share your profile, it also checks for offers at launch, every 10 minutes, and every 15 to 20 seconds while the Friends tab is open | `pokeroam-sync.swpark0430.workers.dev` | Both Friend Codes and the two Pokémon (species, level, gender, nature, shiny, form, steps, hatch date, Everstone). Only the two of you can see them |
  | **Getting pictures** | When a Pokémon or item appears for the first time | `raw.githubusercontent.com` | The address of the picture |
  | **Checking for updates** | At launch and every 10 minutes | `raw.githubusercontent.com` | Nothing. It only downloads `version.json` |
  | **Installing an update** | When you press `Update`, or when a new version is out if you turned on automatic updates | `api.github.com`, `github.com` | Nothing. It downloads the new version and checks it against the checksum on GitHub |
  | **Cloud Save** | Only when you press it in Settings | `api.github.com` | Your whole save, to your own secret Gist |

- **Who can see a shared profile:** anyone who has your 6-character code. All of the server code is in `server/`.
- **When you stop sharing:** updates stop, and your name, party, and counts on the server are overwritten with an empty profile, and your open trade offers are cancelled. If that fails because you are offline, a `Clear Server Profile` button stays on the Friends tab so you can try again. The code itself stays on the server, and friends may see the old profile until their app refreshes. Anything you once shared as a Gist has to be deleted on GitHub.
- **When loading a cloud save changes your Friend Code:** the profile under your earlier code is overwritten with an empty one. If that fails, it is tried again at launch and every 10 minutes until it works. Whether to share your profile and token counts is chosen on each computer, and a loaded save does not change it.
- **If you used 1.9.3 or earlier:** older versions uploaded your profile on first launch without asking. From 2.0, sharing starts off and only begins when you press the button. A profile that was already uploaded is not removed by itself. Press `Clear Server Profile` on the Friends tab, or `Start Sharing My Profile` to keep using it.
- **Save file (`state.json`):** macOS (`~/Library/Application Support/PokeRoam/state.json`) and Windows (`%LOCALAPPDATA%\PokeRoam\state.json`) share an identical format; optional GitHub PAT is stored separately in `gist_token.txt` (`0600`).

---

## Thanks

- The idea of raising Pokémon with AI coding tokens was inspired by [PokeTokenBar](https://github.com/chattymin/PokeTokenBar). PokeRoam focuses on Pokémon that walk around your desktop and on friends inviting each other's Pokémon across macOS and Windows.
- The people behind the sprites, data, and rarity tiers are listed under [License & Disclaimer](#license--disclaimer).

---

## License & Disclaimer

**MIT License** — covers original source code only (see [LICENSE](LICENSE)).

PokeRoam is an **unofficial, non-commercial fan project** not affiliated with Nintendo, Creatures Inc., GAME FREAK inc., or The Pokémon Company. All Pokémon trademarks and sprite assets belong to their respective owners and are fetched on demand from [PMDCollab/SpriteCollab](https://github.com/PMDCollab/SpriteCollab) (CC BY-NC 4.0) and [PokéAPI](https://pokeapi.co). The fishing pond is built from the HGSS-style [Public Tiles by EpicDay](https://www.deviantart.com/epicday/art/Public-Tiles-159959856), free to use with credit. 49 Mega forms are bundled with the app: 19 walking sprites from [pokeemerald-expansion](https://github.com/rh-hideout/pokeemerald-expansion) (princess-phoenix, larryturbo, kidkatt), 11 from the [Gmax, Mega and Primal OW Sprites Pack + ZA Mega](https://eeveeexpo.com/resources/1475/) on Eevee Expo, and 19 small sprites from [PokéRogue assets](https://github.com/pagefaultgames/pokerogue-assets) (CC BY-NC-SA 4.0). Four fused forms of Necrozma and Calyrex and the Therian Forme of Tornadus and Thundurus are bundled too, from the Gen 5, 7, and 8 overworld sprites in the [Generation 9 Resource Pack](https://www.pokecommunity.com/threads/generation-9-resource-pack-v21-1.527398/) (MissingLukey, help-14, Kymoyonian, cSc-A7X, 2and2makes5, Pokegirl4ever, Fernandojl, Silver-Skies, TyranitarDark, Getsuei-H, Kid1513, Milomilotic11, Kyt666, kdiamo11, Chocosrawlooid, Syledude, Gallanty, Gizamimi-Pichu, Zyon17, spritesstealer, LarryTurbo, princess-phoenix, SageDeoxys, Wolfang62, tammyclaydon).
