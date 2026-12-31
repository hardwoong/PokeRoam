#!/usr/bin/env python3
"""
Builds pokemon_catalog.json by cross-referencing PMDCollab/SpriteCollab tracker.json
with official PokéAPI CSV metadata (Korean/English names, capture rates, gender_rate,
full authentic evolution conditions, Mega/Gigantamax forms) for Generations 1-9.
"""
import csv
import io
import json
import os
import re
import urllib.request
from collections import defaultdict

TRACKER_URL = "https://raw.githubusercontent.com/PMDCollab/SpriteCollab/master/tracker.json"
SPECIES_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_species.csv"
NAMES_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_species_names.csv"
EVOLUTION_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_evolution.csv"
TYPES_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_types.csv"
POKEMON_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon.csv"
FLAVOR_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_species_flavor_text.csv"
ITEMS_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/items.csv"

# Canonical evolution items sold in the Evolution Shop:
# key -> (nameKo, category, price, pokeapi_sprite_slug)
EVO_ITEMS = {
    # 10 Evolution Stones (300 coins)
    "fire-stone": ("불꽃의돌", "stone", 300, "fire-stone"),
    "water-stone": ("물의돌", "stone", 300, "water-stone"),
    "thunder-stone": ("천둥의돌", "stone", 300, "thunder-stone"),
    "leaf-stone": ("리프의돌", "stone", 300, "leaf-stone"),
    "moon-stone": ("달의돌", "stone", 300, "moon-stone"),
    "sun-stone": ("태양의돌", "stone", 300, "sun-stone"),
    "shiny-stone": ("빛의돌", "stone", 300, "shiny-stone"),
    "dusk-stone": ("어둠의돌", "stone", 300, "dusk-stone"),
    "dawn-stone": ("각성의돌", "stone", 300, "dawn-stone"),
    "ice-stone": ("얼음의돌", "stone", 300, "ice-stone"),
    # Trade evolution (400 coins)
    "linking-cord": ("연결의 끈", "trade", 400, "linking-cord"),
    # Dedicated Evolution Items (350 coins)
    "prism-scale": ("고운비늘", "special", 350, "prism-scale"),
    "razor-claw": ("예리한손톱", "special", 350, "razor-claw"),
    "razor-fang": ("예리한이빨", "special", 350, "razor-fang"),
    "oval-stone": ("동글동글돌", "special", 350, "oval-stone"),
    "strawberry-sweet": ("딸기사탕공예", "special", 350, "strawberry-sweet"),
    "tart-apple": ("새콤한사과", "special", 350, "tart-apple"),
    "sweet-apple": ("달콤한사과", "special", 350, "sweet-apple"),
    "syrupy-apple": ("꿀맛사과", "special", 350, "syrupy-apple"),
    "auspicious-armor": ("축복받은갑옷", "special", 350, "auspicious-armor"),
    "malicious-armor": ("저주받은갑옷", "special", 350, "malicious-armor"),
    "black-augurite": ("검은휘석", "special", 350, "black-augurite"),
    "peat-block": ("피트블록", "special", 350, "peat-block"),
    "cracked-pot": ("깨진포트", "special", 350, "cracked-pot"),
    "unremarkable-teacup": ("범작찻잔", "special", 350, "unremarkable-teacup"),
    "metal-alloy": ("복합금속", "special", 350, "metal-alloy"),
}

# Gen 8-9 modernized location evolutions -> corresponding stone
LOCATION_TO_STONE = {
    462: "thunder-stone",  # 레어코일 -> 자포코일
    476: "thunder-stone",  # 코코파스 -> 대코파스
    738: "thunder-stone",  # 전지충이 -> 투구뿌논
    470: "leaf-stone",     # 이브이 -> 리피아
    471: "ice-stone",      # 이브이 -> 글레이시아
    740: "ice-stone",      # 오기지게 -> 모단단게
}

# Gen 9 "Let's Go! 1,000 steps" evolutions -> real desktop walking steps!
WALK_STEP_EVOLUTIONS = {
    923: 1000,  # 빠모트 -> 빠르모트
    954: 1000,  # 구르데 -> 베라카스
    947: 1000,  # 그푸리 -> 공푸리
}

# Gen 1-9 gender-specific evolution species (PokéAPI gender_id: 1=female, 2=male)
GENDER_ID_MAP = {"1": "female", "2": "male"}


# PokeAPI type_id 1..18
TYPE_SLUGS = dict(enumerate((
    "normal", "fighting", "flying", "poison", "ground", "rock", "bug", "ghost", "steel",
    "fire", "water", "grass", "electric", "psychic", "ice", "dragon", "dark", "fairy",
), start=1))


def fetch_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "PokeRoamCatalogBuilder/2.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8")


def fetch_pokerogue_tiers():
    """Fetches official PokéRogue EggTier (COMMON/RARE/EPIC/LEGENDARY) per National Dex ID."""
    print("Fetching PokéRogue official species-id.ts + generation-01..09.ts...")
    base = "https://raw.githubusercontent.com/pagefaultgames/pokerogue/main/src"
    enum_txt = fetch_text(f"{base}/enums/species-id.ts")
    name_to_id = {}
    cur_val = 0
    for line in enum_txt.splitlines():
        m_eq = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(\d+)\s*,?", line)
        if m_eq:
            cur_val = int(m_eq.group(2))
            name_to_id[m_eq.group(1)] = cur_val
            continue
        m_inc = re.match(r"^\s*([A-Z0-9_]+)\s*,", line)
        if m_inc and cur_val > 0:
            cur_val += 1
            name_to_id[m_inc.group(1)] = cur_val

    tier_map = {
        "COMMON": "common",
        "RARE": "rare",
        "EPIC": "epic",
        "MANAPHY": "epic",
        "LEGENDARY": "legendary",
    }
    id_to_tier = {}
    entry_re = re.compile(r"\[SpeciesId\.([A-Z0-9_]+)\]\s*=\s*\{")
    tier_re = re.compile(r"eggTier\s*:\s*EggTier\.([A-Z]+)")
    cost_re = re.compile(r"starterCost\s*:\s*(\d+)")

    for gen in range(1, 10):
        txt = fetch_text(f"{base}/data/balance/species/generation-0{gen}.ts")
        matches = list(entry_re.finditer(txt))
        for idx, m in enumerate(matches):
            sp_name = m.group(1)
            dex_id = name_to_id.get(sp_name)
            if dex_id is None:
                continue
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(txt)
            block = txt[start:end]
            tm = tier_re.search(block)
            if tm and tm.group(1) in tier_map:
                id_to_tier[dex_id] = tier_map[tm.group(1)]
                continue
            cm = cost_re.search(block)
            if cm:
                cost = int(cm.group(1))
                if cost >= 8:
                    id_to_tier[dex_id] = "legendary"
                elif cost >= 6:
                    id_to_tier[dex_id] = "epic"
                elif cost >= 4:
                    id_to_tier[dex_id] = "rare"
                else:
                    id_to_tier[dex_id] = "common"

    print(f"Loaded PokéRogue official tiers for {len(id_to_tier)} starter species.")
    return id_to_tier


def has_valid_sprite(entry):
    if not isinstance(entry, dict):
        return False
    if entry.get("sprite_complete", 0) >= 1:
        return True
    files = entry.get("sprite_files")
    if isinstance(files, dict) and ("Walk" in files or "Idle" in files):
        return True
    actions = entry.get("sprite_actions")
    if isinstance(actions, dict) and ("Walk" in actions or "Idle" in actions):
        return True
    return False


def extract_special_forms(dex_id, name_ko, entry):
    sgs = entry.get("subgroups")
    if not isinstance(sgs, dict):
        return []
    forms = []
    seen_labels = set()
    for fid in sorted(sgs.keys()):
        if fid == "0000":
            continue
        fe = sgs[fid]
        if not isinstance(fe, dict):
            continue
        raw_name = (fe.get("name") or "").strip()
        low = raw_name.lower()
        if "altcolor" in low or "alt" in low or "shadow" in low or "cape" in low:
            continue

        kind = None
        form_name_ko = None
        if low in ("mega", "mega_x", "mega_y", "mega_z"):
            kind = "mega"
            suffix = raw_name.split("_")[1] if "_" in raw_name else ""
            form_name_ko = f"메가{name_ko}" + (f" {suffix}" if suffix else "")
        elif low == "primal" and dex_id in (382, 383):
            kind = "mega"
            form_name_ko = f"원시{name_ko}"
        elif "gigantamax" in low or low == "gmax":
            kind = "gmax"
            form_name_ko = f"거다이맥스 {name_ko}"

        if kind is None or form_name_ko in seen_labels:
            continue
        seen_labels.add(form_name_ko)

        custom_sprite = has_valid_sprite(fe)
        sfiles = fe.get("sprite_files")
        if isinstance(sfiles, dict) and sfiles and not ("Walk" in sfiles or "Idle" in sfiles):
            custom_sprite = False

        sprite_path = f"{dex_id:04d}/{fid}" if custom_sprite else None
        shiny_path = None
        if custom_sprite:
            sub_sg = fe.get("subgroups") or {}
            if isinstance(sub_sg, dict) and has_valid_sprite(sub_sg.get("0001")):
                shiny_path = f"{dex_id:04d}/{fid}/0001"

        forms.append({
            "formId": f"{kind}_{fid}",
            "kind": kind,
            "nameKo": form_name_ko,
            "spritePath": sprite_path,
            "shinyPath": shiny_path,
            "hasCustomSprite": custom_sprite,
        })
    return forms


def add_form_pictures(catalog, pokemon_csv):
    """Stores the PokeAPI id of special forms: `artworkId` for the official artwork on detail pages, and
    `frontSpriteId` for the battle picture.

    All Gigantamax forms use the battle picture, Mega forms only when SpriteCollab has no walking sprite.
    The first match wins when a form has several looks (Single Strike, male Meowstic).
    """
    ids = {}
    for row in csv.DictReader(io.StringIO(pokemon_csv)):
        ids.setdefault(int(row["species_id"]), []).append((row["identifier"], int(row["id"])))
    for species in catalog:
        for form in species["specialForms"]:
            if form["kind"] == "gmax":
                ending = "-gmax"
            elif form["nameKo"].startswith("원시"):
                ending = "-primal"
            else:
                version = form["nameKo"].rpartition(" ")[2]
                ending = f"-mega-{version.lower()}" if version in ("X", "Y", "Z") else "-mega"
            form["artworkId"] = next((i for name, i in ids[species["id"]] if name.endswith(ending)), None)
            if form["kind"] == "gmax" or not form["hasCustomSprite"]:
                form["frontSpriteId"] = form["artworkId"]


# Fusions of the original games: species, SpriteCollab form, PokeAPI form, partner, key item, names.
# Ultra Necrozma has no partner of its own: it is reached from the other two. The names are those of the Pokedex and,
# for Calyrex, of the cards.
FUSIONS = [
    (646, "0001", "kyurem-black", 644, "dna-splicers", "블랙큐레무", "Black Kyurem"),
    (646, "0002", "kyurem-white", 643, "dna-splicers", "화이트큐레무", "White Kyurem"),
    (800, "0001", "necrozma-dusk", 791, "n-solarizer", "네크로즈마 황혼의 갈기", "Dusk Mane Necrozma"),
    (800, "0002", "necrozma-dawn", 792, "n-lunarizer", "네크로즈마 새벽의 날개", "Dawn Wings Necrozma"),
    (800, "0003", "necrozma-ultra", None, "ultranecrozium-z", "울트라네크로즈마", "Ultra Necrozma"),
    (898, "0001", "calyrex-ice", 896, "reins-of-unity", "백마 버드렉스", "Ice Rider Calyrex"),
    (898, "0002", "calyrex-shadow", 897, "reins-of-unity", "흑마 버드렉스", "Shadow Rider Calyrex"),
]


def add_fusions(catalog, pokemon_csv, tracker):
    """Adds the fused forms. Those that SpriteCollab does not have are drawn from `Resources/forms`, like the Mega forms."""
    ids = {row["identifier"]: int(row["id"]) for row in csv.DictReader(io.StringIO(pokemon_csv))}
    by_id = {species["id"]: species for species in catalog}
    for sid, fid, identifier, partner, item, name_ko, name_en in FUSIONS:
        entry = tracker.get(f"{sid:04d}", {}).get("subgroups", {}).get(fid, {})
        walks = has_valid_sprite(entry)
        shiny = walks and has_valid_sprite((entry.get("subgroups") or {}).get("0001"))
        form = {
            "formId": f"fusion_{fid}",
            "kind": "fusion",
            "nameKo": name_ko,
            "englishName": name_en,
            "spritePath": f"{sid:04d}/{fid}" if walks else None,
            "shinyPath": f"{sid:04d}/{fid}/0001" if shiny else None,
            "hasCustomSprite": walks,
            "artworkId": ids[identifier],
            "partnerId": partner,
            "itemId": item,
        }
        if not walks:
            form["frontSpriteId"] = form["artworkId"]
        by_id[sid]["specialForms"].append(form)


# Looks that change back and forth: species, SpriteCollab form, PokeAPI form, key item, names.
FORM_CHANGES = [
    (386, "0001", "deoxys-attack", "meteorite-attack", "테오키스 어택폼", "Attack Forme Deoxys"),
    (386, "0002", "deoxys-defense", "meteorite-defense", "테오키스 디펜스폼", "Defense Forme Deoxys"),
    (386, "0003", "deoxys-speed", "meteorite-speed", "테오키스 스피드폼", "Speed Forme Deoxys"),
    (483, "0001", "dialga-origin", "adamant-crystal", "디아루가 오리진폼", "Origin Forme Dialga"),
    (484, "0001", "palkia-origin", "lustrous-globe", "펄기아 오리진폼", "Origin Forme Palkia"),
    (487, "0001", "giratina-origin", "griseous-core", "기라티나 오리진폼", "Origin Forme Giratina"),
    (720, "0001", "hoopa-unbound", "prison-bottle", "굴레를 벗어난 후파", "Hoopa Unbound"),
    (641, "0001", "tornadus-therian", "reveal-glass", "토네로스 영물폼", "Therian Forme Tornadus"),
    (642, "0001", "thundurus-therian", "reveal-glass", "볼트로스 영물폼", "Therian Forme Thundurus"),
    (645, "0001", "landorus-therian", "reveal-glass", "랜드로스 영물폼", "Therian Forme Landorus"),
    (905, "0001", "enamorus-therian", "reveal-glass", "러브로스 영물폼", "Therian Forme Enamorus"),
    (888, "0001", "zacian-crowned", "rusted-sword", "자시안 검왕", "Crowned Sword Zacian"),
    (889, "0001", "zamazenta-crowned", "rusted-shield", "자마젠타 방패왕", "Crowned Shield Zamazenta"),
]
# Not in SpriteCollab: drawn from `Resources/forms`, like some of the fusions.
BUNDLED_FORM_CHANGES = {641, 642}


def add_form_changes(catalog, pokemon_csv):
    """All of them have walking sprites, Shiny too."""
    ids = {row["identifier"]: int(row["id"]) for row in csv.DictReader(io.StringIO(pokemon_csv))}
    by_id = {species["id"]: species for species in catalog}
    for sid, fid, identifier, item, name_ko, name_en in FORM_CHANGES:
        walks = sid not in BUNDLED_FORM_CHANGES
        form = {
            "formId": f"change_{fid}",
            "kind": "change",
            "nameKo": name_ko,
            "englishName": name_en,
            "spritePath": f"{sid:04d}/{fid}" if walks else None,
            "shinyPath": f"{sid:04d}/{fid}/0001" if walks else None,
            "hasCustomSprite": walks,
            "artworkId": ids[identifier],
            "itemId": item,
        }
        if not walks:
            form["frontSpriteId"] = form["artworkId"]
        by_id[sid]["specialForms"].append(form)


def build_evolution_edge(cid, evo_rows, items_by_id, child_stage, child_has_further, parent_lvl):
    """
    Produces a rich evolution edge:
      toId, kind ("level" | "item" | "friendship" | "walk"),
      level (int or null), itemId (str or null),
      timeOfDay ("day" | "night" | null), gender ("male" | "female" | null),
      steps (int or null), method (Korean display string)
    """
    # 1. Explicit desktop walk-step evolutions (Gen 9 1,000 steps)
    if cid in WALK_STEP_EVOLUTIONS:
        steps = WALK_STEP_EVOLUTIONS[cid]
        return {
            "toId": cid,
            "kind": "walk",
            "level": None,
            "itemId": None,
            "timeOfDay": None,
            "gender": None,
            "steps": steps,
            "method": f"산책 {steps}보",
        }

    # 2. Modernized location -> Stone (Gen 8-9)
    if cid in LOCATION_TO_STONE:
        item_id = LOCATION_TO_STONE[cid]
        return {
            "toId": cid,
            "kind": "item",
            "level": None,
            "itemId": item_id,
            "timeOfDay": None,
            "gender": None,
            "steps": None,
            "method": EVO_ITEMS[item_id][0],
        }

    # 3. Feebas -> Milotic via Prism Scale (고운비늘)
    if cid == 350:
        return {
            "toId": cid,
            "kind": "item",
            "level": None,
            "itemId": "prism-scale",
            "timeOfDay": None,
            "gender": None,
            "steps": None,
            "method": "고운비늘",
        }

    # Pick most relevant row
    r = evo_rows[0] if evo_rows else {}
    gender = GENDER_ID_MAP.get(r.get("gender_id", ""))
    # If multiple rows exist with different genders (e.g. Meowstic/Oinkologne), don't restrict
    genders_set = {GENDER_ID_MAP.get(x.get("gender_id", "")) for x in evo_rows} - {None}
    if len(genders_set) > 1:
        gender = None
    elif len(genders_set) == 1:
        gender = next(iter(genders_set))

    # Time of day (only if consistent across rows; skip Lycanroc which has 3 forms in 1 species)
    tods = {x.get("time_of_day", "") for x in evo_rows if x.get("time_of_day")}
    tod = next(iter(tods)) if len(tods) == 1 and next(iter(tods)) in ("day", "night") else None
    tod_ko = "낮 " if tod == "day" else ("밤 " if tod == "night" else "")
    gen_ko = "♂ " if gender == "male" else ("♀ " if gender == "female" else "")

    # 4. Official minimum_level (with optional timeOfDay / gender)
    levels = [int(x["minimum_level"]) for x in evo_rows if x.get("minimum_level")]
    if levels:
        lvl = min(levels)
        return {
            "toId": cid,
            "kind": "level",
            "level": lvl,
            "itemId": None,
            "timeOfDay": tod,
            "gender": gender,
            "steps": None,
            "method": f"{gen_ko}{tod_ko}Lv.{lvl}".strip(),
        }

    trig = int(r.get("evolution_trigger_id") or 0)
    t_item_id = int(r["trigger_item_id"]) if r.get("trigger_item_id") else None
    h_item_id = int(r["held_item_id"]) if r.get("held_item_id") else None
    t_slug = items_by_id.get(t_item_id, "") if t_item_id else ""
    h_slug = items_by_id.get(h_item_id, "") if h_item_id else ""

    # 5. Use-Item (Stones & Dedicated items like apples, armors, peat-block, cracked-pot, etc.)
    if trig == 3 and t_slug in EVO_ITEMS:
        return {
            "toId": cid,
            "kind": "item",
            "level": None,
            "itemId": t_slug,
            "timeOfDay": tod,
            "gender": gender,
            "steps": None,
            "method": f"{gen_ko}{EVO_ITEMS[t_slug][0]}".strip(),
        }

    # 6. Trade evolutions (plain + held-item trades -> Linking Cord)
    if trig == 2:
        return {
            "toId": cid,
            "kind": "item",
            "level": None,
            "itemId": "linking-cord",
            "timeOfDay": None,
            "gender": gender,
            "steps": None,
            "method": f"{gen_ko}연결의 끈".strip(),
        }

    # 7. Held-item level-up (Sneasel->Weavile, Gligar->Gliscor, Happiny->Chansey, Milcery->Alcremie)
    if h_slug in EVO_ITEMS:
        return {
            "toId": cid,
            "kind": "item",
            "level": None,
            "itemId": h_slug,
            "timeOfDay": tod,
            "gender": gender,
            "steps": None,
            "method": f"{gen_ko}{tod_ko}{EVO_ITEMS[h_slug][0]}".strip(),
        }

    # 8. Friendship / Affection evolutions (Pichu, Eevee->Espeon/Umbreon/Sylveon, Riolu, Munchlax, etc.)
    has_friendship = any(x.get("minimum_happiness") or x.get("minimum_affection") for x in evo_rows)
    if has_friendship:
        return {
            "toId": cid,
            "kind": "friendship",
            "level": None,
            "itemId": None,
            "timeOfDay": tod,
            "gender": gender,
            "steps": None,
            "method": f"{tod_ko}친밀도 100".strip(),
        }

    # 9. Known-move & remaining quirky gimmick evolutions -> faithful stage-appropriate level
    lvl = 20 if child_has_further else (36 if child_stage >= 2 else 32)
    if parent_lvl is not None and lvl < parent_lvl + 10:
        lvl = min(65, parent_lvl + 12)
    return {
        "toId": cid,
        "kind": "level",
        "level": lvl,
        "itemId": None,
        "timeOfDay": tod,
        "gender": gender,
        "steps": None,
        "method": f"{gen_ko}{tod_ko}Lv.{lvl}".strip(),
    }


def write_pokedex_text(species_ids, names_csv, flavor_csv, pokemon_csv, out_path):
    """Category, size and newest Pokédex entry per species, kept apart from the catalog and read on demand."""
    genus, text, size = defaultdict(dict), defaultdict(dict), {}
    for row in csv.DictReader(io.StringIO(names_csv)):
        if row["local_language_id"] in ("3", "9"):
            genus[int(row["pokemon_species_id"])][row["local_language_id"]] = row["genus"]
    for row in csv.DictReader(io.StringIO(flavor_csv)):
        if row["language_id"] in ("3", "9"):
            best = text[int(row["species_id"])]
            version = int(row["version_id"])
            if version >= best.get(row["language_id"], (0, ""))[0]:
                # Game text has hard line breaks, form feeds and soft hyphens
                clean = " ".join(row["flavor_text"].replace("\u00ad\n", "").replace("\u00ad", "").split())
                best[row["language_id"]] = (version, clean)
    for row in csv.DictReader(io.StringIO(pokemon_csv)):
        size[int(row["id"])] = (int(row["height"]), int(row["weight"]))
    out = {
        str(sid): {
            "genusKo": genus[sid]["3"], "genusEn": genus[sid]["9"],
            "textKo": text[sid]["3"][1], "textEn": text[sid]["9"][1],
            "height": size[sid][0], "weight": size[sid][1],  # decimetres, hectograms
        }
        for sid in species_ids
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote Pokédex text for {len(out)} Pokémon to {out_path}")


def main():
    print("Fetching PMDCollab/SpriteCollab tracker.json...")
    tracker = json.loads(fetch_text(TRACKER_URL))

    print("Fetching PokéAPI CSVs (species, names, evolutions, items)...")
    species_csv = fetch_text(SPECIES_CSV_URL)
    names_csv = fetch_text(NAMES_CSV_URL)
    evo_csv = fetch_text(EVOLUTION_CSV_URL)
    items_csv = fetch_text(ITEMS_CSV_URL)
    types_csv = fetch_text(TYPES_CSV_URL)

    # Types of the default form (pokemon_id equals the species id up to 1025)
    type_rows = sorted(csv.DictReader(io.StringIO(types_csv)), key=lambda r: (int(r["pokemon_id"]), int(r["slot"])))
    types_by_id = defaultdict(list)
    for row in type_rows:
        types_by_id[int(row["pokemon_id"])].append(TYPE_SLUGS[int(row["type_id"])])

    items_by_id = {}
    for row in csv.DictReader(io.StringIO(items_csv)):
        items_by_id[int(row["id"])] = row["identifier"]

    species_by_id = {}
    for row in csv.DictReader(io.StringIO(species_csv)):
        sid = int(row["id"])
        if sid > 1025:
            continue
        species_by_id[sid] = {
            "id": sid,
            "identifier": row["identifier"],
            "generation": int(row["generation_id"]) if row["generation_id"] else 1,
            "evolves_from": int(row["evolves_from_species_id"]) if row["evolves_from_species_id"] else None,
            "capture_rate": int(row["capture_rate"]) if row["capture_rate"] else 45,
            "gender_rate": int(row["gender_rate"]) if row.get("gender_rate") not in (None, "") else -1,
            "is_legendary": row["is_legendary"] == "1",
            "is_mythical": row["is_mythical"] == "1",
        }

    names_ko = {}
    names_en = {}
    for row in csv.DictReader(io.StringIO(names_csv)):
        sid = int(row["pokemon_species_id"])
        lang = int(row["local_language_id"])
        if lang == 3:
            names_ko[sid] = row["name"]
        elif lang == 9:
            names_en[sid] = row["name"]

    evo_rows_by_child = defaultdict(list)
    for row in csv.DictReader(io.StringIO(evo_csv)):
        cid = int(row["evolved_species_id"])
        evo_rows_by_child[cid].append(row)

    valid_ids = set()
    sprite_meta = {}
    for dex_str, entry in tracker.items():
        if not dex_str.isdigit():
            continue
        dex_id = int(dex_str)
        if dex_id < 1 or dex_id > 1025:
            continue
        if not has_valid_sprite(entry):
            continue
        sfiles = entry.get("sprite_files")
        if isinstance(sfiles, dict) and sfiles and not ("Walk" in sfiles or "Idle" in sfiles):
            continue

        valid_ids.add(dex_id)
        subgroups = entry.get("subgroups") or {}
        shiny_path = None
        if isinstance(subgroups, dict):
            base_form = subgroups.get("0000")
            if isinstance(base_form, dict):
                form_subs = base_form.get("subgroups") or {}
                if isinstance(form_subs, dict) and has_valid_sprite(form_subs.get("0001")):
                    shiny_path = f"{dex_id:04d}/0000/0001"
            if shiny_path is None and has_valid_sprite(subgroups.get("0001")):
                shiny_path = f"{dex_id:04d}/0001"

        sprite_meta[dex_id] = {
            "dex": f"{dex_id:04d}",
            "shinyPath": shiny_path,
            "trackerEntry": entry,
        }

    evolves_to_map = {sid: [] for sid in valid_ids}
    evolves_from_map = {}
    for sid in sorted(valid_ids):
        s = species_by_id.get(sid)
        if not s:
            continue
        parent = s["evolves_from"]
        while parent is not None and parent not in valid_ids:
            pobj = species_by_id.get(parent)
            parent = pobj["evolves_from"] if pobj else None
        if parent is not None and parent in valid_ids:
            evolves_from_map[sid] = parent
            evolves_to_map[parent].append(sid)

    def get_stage(sid):
        st = 0
        cur = evolves_from_map.get(sid)
        while cur is not None and st < 4:
            st += 1
            cur = evolves_from_map.get(cur)
        return st

    # Compute evolution edges in stage order
    child_edge = {}
    for stage_target in (1, 2, 3):
        for sid in sorted(valid_ids):
            if get_stage(sid) != stage_target:
                continue
            parent = evolves_from_map.get(sid)
            parent_lvl = child_edge[parent].get("level") if parent in child_edge else None
            has_further = len(evolves_to_map.get(sid, [])) > 0
            child_edge[sid] = build_evolution_edge(
                sid,
                evo_rows_by_child.get(sid, []),
                items_by_id,
                child_stage=stage_target,
                child_has_further=has_further,
                parent_lvl=parent_lvl,
            )

    pokerogue_tiers = fetch_pokerogue_tiers()

    def get_root_id(sid):
        cur = sid
        hops = 0
        while cur in evolves_from_map and hops < 4:
            cur = evolves_from_map[cur]
            hops += 1
        return cur

    catalog = []
    kind_counts = defaultdict(int)
    rarity_counts = defaultdict(int)
    for sid in sorted(valid_ids):
        s = species_by_id.get(sid)
        if not s:
            continue
        name_en = names_en.get(sid, s["identifier"].capitalize())
        name_ko = names_ko.get(sid, name_en)
        meta = sprite_meta[sid]
        capture_rate = s["capture_rate"]
        is_legendary = s["is_legendary"]
        is_mythical = s["is_mythical"]

        # Fix rarity across the ENTIRE evolution line using PokéRogue official EggTier
        root_id = get_root_id(sid)
        rarity = pokerogue_tiers.get(root_id) or pokerogue_tiers.get(sid)
        if rarity is None:
            root_s = species_by_id.get(root_id) or s
            if root_s["is_legendary"]:
                rarity = "legendary"
            elif root_s["is_mythical"] or root_s["capture_rate"] < 45:
                rarity = "epic"
            elif root_s["capture_rate"] < 75:
                rarity = "rare"
            else:
                rarity = "common"
        rarity_counts[rarity] += 1

        evolutions = []
        for cid in sorted(evolves_to_map.get(sid, [])):
            edge = dict(child_edge[cid])
            # Equalize split level-evolution pairs so both branches have an equal 50/50 chance
            if sid == 562 and cid == 867:  # 데스마스 -> 데스판 (match 데스니칸 Lv.34)
                edge["level"] = 34
                edge["method"] = "Lv.34"
            elif sid == 290 and cid == 292:  # 토중몬 -> 껍질몬 (match 아이스크 Lv.20)
                edge["level"] = 20
                edge["method"] = "Lv.20"
            kind_counts[edge["kind"]] += 1
            evolutions.append(edge)

        special_forms = extract_special_forms(sid, name_ko, meta["trackerEntry"])

        catalog.append({
            "id": sid,
            "dex": meta["dex"],
            "nameKo": name_ko,
            "nameEn": name_en,
            "generation": s["generation"],
            "captureRate": capture_rate,
            "genderRate": s["gender_rate"],
            "isLegendary": is_legendary,
            "isMythical": is_mythical,
            "rarity": rarity,
            "evolvesFrom": evolves_from_map.get(sid),
            "evolvesTo": sorted(evolves_to_map.get(sid, [])),
            "evolutions": evolutions,
            "shinyPath": meta["shinyPath"],
            "specialForms": special_forms,
            "types": types_by_id[sid],
        })

    out_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "Sources", "PokeRoam", "Resources", "pokemon_catalog.json"
    )
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    pokemon_csv = fetch_text(POKEMON_CSV_URL)
    add_form_pictures(catalog, pokemon_csv)
    add_fusions(catalog, pokemon_csv, tracker)
    add_form_changes(catalog, pokemon_csv)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Wrote {len(catalog)} Pokémon to {out_path}")
    write_pokedex_text(
        [s["id"] for s in catalog], names_csv, fetch_text(FLAVOR_CSV_URL), pokemon_csv,
        os.path.join(os.path.dirname(out_path), "pokedex_text.json"),
    )
    print(f"PokéRogue Rarity distribution: {dict(rarity_counts)}")
    print(f"Evolution kinds: {dict(kind_counts)}")
    by_id = {c["id"]: c for c in catalog}
    for sid in [1, 161, 162, 147, 149, 251, 384, 984]:
        if sid in by_id:
            sp = by_id[sid]
            print(f"  #{sp['dex']} {sp['nameKo']}: rarity={sp['rarity']}")


if __name__ == "__main__":
    main()
