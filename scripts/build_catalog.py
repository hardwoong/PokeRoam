#!/usr/bin/env python3
"""
Builds pokemon_catalog.json by cross-referencing PMDCollab/SpriteCollab tracker.json
with official PokéAPI CSV metadata (Korean/English names, capture rates, real evolution
levels & triggers, legendary/mythical flags) for Generations 1-9.
"""
import csv
import io
import json
import os
import urllib.request

TRACKER_URL = "https://raw.githubusercontent.com/PMDCollab/SpriteCollab/master/tracker.json"
SPECIES_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_species.csv"
NAMES_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_species_names.csv"
EVOLUTION_CSV_URL = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_evolution.csv"

def fetch_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "PokeRoamCatalogBuilder/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8")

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

def infer_evolution_level(evo_rows, child_stage, child_has_further_evo, parent_evo_level):
    """
    Returns (level, is_official_level, method_ko).
    Uses official minimum_level from PokéAPI whenever present; otherwise assigns
    a faithful level based on trigger type (stone/item, trade, friendship, special)
    and evolution stage.
    """
    # 1. Prefer any row with an explicit official minimum_level
    levels = [int(r["minimum_level"]) for r in evo_rows if r.get("minimum_level")]
    if levels:
        lvl = min(levels)
        return lvl, True, f"Lv.{lvl}"

    # 2. Inspect special trigger types when minimum_level is absent
    triggers = {int(r["evolution_trigger_id"]) for r in evo_rows if r.get("evolution_trigger_id")}
    has_happiness = any(r.get("minimum_happiness") or r.get("minimum_affection") for r in evo_rows)
    has_item = any(r.get("trigger_item_id") or r.get("held_item_id") for r in evo_rows)

    if has_happiness:
        lvl = 16 if child_has_further_evo else 28
        method = "친밀도"
    elif 3 in triggers or has_item:  # use-item / stone / held-item
        lvl = 24 if child_has_further_evo else (38 if child_stage >= 2 else 32)
        method = "아이템"
    elif 2 in triggers:  # trade
        lvl = 24 if child_has_further_evo else (38 if child_stage >= 2 else 34)
        method = "통신교환"
    else:
        lvl = 20 if child_has_further_evo else (38 if child_stage >= 2 else 32)
        method = "특수"

    # Never evolve earlier than or immediately on top of parent's own evolution level
    if parent_evo_level is not None and lvl < parent_evo_level + 10:
        lvl = min(65, parent_evo_level + 12)

    return lvl, False, f"{method}→Lv.{lvl}"

def extract_special_forms(dex_id, name_ko, entry):
    """Extracts canonical Mega Evolution, Primal Reversion, and Gigantamax forms from SpriteCollab."""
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
        # Skip altcolor/fan/non-canonical variants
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

def main():
    print("Fetching PMDCollab/SpriteCollab tracker.json...")
    tracker = json.loads(fetch_text(TRACKER_URL))

    print("Fetching PokéAPI CSVs (species, names, evolutions)...")
    species_csv = fetch_text(SPECIES_CSV_URL)
    names_csv = fetch_text(NAMES_CSV_URL)
    evo_csv = fetch_text(EVOLUTION_CSV_URL)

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

    evo_rows_by_child = {}
    for row in csv.DictReader(io.StringIO(evo_csv)):
        cid = int(row["evolved_species_id"])
        evo_rows_by_child.setdefault(cid, []).append(row)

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

    # Build evolution graph restricted to valid sprite IDs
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

    # Compute evolution level per child in stage order (stage 1 before stage 2)
    child_evo_info = {}
    for stage_target in (1, 2, 3):
        for sid in sorted(valid_ids):
            if get_stage(sid) != stage_target:
                continue
            parent = evolves_from_map.get(sid)
            parent_lvl = child_evo_info[parent][0] if parent in child_evo_info else None
            has_further = len(evolves_to_map.get(sid, [])) > 0
            lvl, is_official, method = infer_evolution_level(
                evo_rows_by_child.get(sid, []),
                child_stage=stage_target,
                child_has_further_evo=has_further,
                parent_evo_level=parent_lvl,
            )
            child_evo_info[sid] = (lvl, is_official, method)

    catalog = []
    official_count = 0
    custom_count = 0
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

        if is_legendary or is_mythical or capture_rate < 45:
            rarity = "legendary"
        elif capture_rate < 75:
            rarity = "rare"
        elif capture_rate < 150:
            rarity = "uncommon"
        else:
            rarity = "common"

        evolutions = []
        for cid in sorted(evolves_to_map.get(sid, [])):
            lvl, is_official, method = child_evo_info.get(cid, (32, False, "특수→Lv.32"))
            if is_official:
                official_count += 1
            else:
                custom_count += 1
            evolutions.append({
                "toId": cid,
                "level": lvl,
                "method": method,
            })

        special_forms = extract_special_forms(sid, name_ko, meta["trackerEntry"])

        catalog.append({
            "id": sid,
            "dex": meta["dex"],
            "nameKo": name_ko,
            "nameEn": name_en,
            "generation": s["generation"],
            "captureRate": capture_rate,
            "isLegendary": is_legendary,
            "isMythical": is_mythical,
            "rarity": rarity,
            "evolvesFrom": evolves_from_map.get(sid),
            "evolvesTo": sorted(evolves_to_map.get(sid, [])),
            "evolutions": evolutions,
            "shinyPath": meta["shinyPath"],
            "specialForms": special_forms,
        })

    out_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "Sources", "PokeRoam", "Resources", "pokemon_catalog.json"
    )
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, separators=(",", ":"))

    mega_total = sum(1 for c in catalog for f in c["specialForms"] if f["kind"] == "mega")
    mega_custom = sum(1 for c in catalog for f in c["specialForms"] if f["kind"] == "mega" and f["hasCustomSprite"])
    gmax_total = sum(1 for c in catalog for f in c["specialForms"] if f["kind"] == "gmax")
    gmax_custom = sum(1 for c in catalog for f in c["specialForms"] if f["kind"] == "gmax" and f["hasCustomSprite"])
    print(f"Wrote {len(catalog)} Pokémon to {out_path}")
    print(f"Evolution edges: {official_count} official level-based, {custom_count} special-trigger mapped")
    print(f"Special forms: Mega={mega_total} (custom 8-way sprites: {mega_custom}), Gmax={gmax_total} (custom sprites: {gmax_custom})")
    by_id = {c["id"]: c for c in catalog}
    for sample_id in [1, 4, 10, 11, 25, 90, 92, 93, 133, 147, 148, 172, 447, 633, 634, 906]:
        if sample_id in by_id:
            sp = by_id[sample_id]
            ev_str = ", ".join(f"{by_id[e['toId']]['nameKo']}({e['method']})" for e in sp["evolutions"])
            print(f"  {sp['nameKo']} -> {ev_str}")

if __name__ == "__main__":
    main()
