"""Add matching official Simplified Chinese names for quest and town screens."""
from __future__ import annotations

import argparse
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from build_cn_archive_zh_cn import base_table, cn_table, match_text, record_names
from ffbe_utils import get_latest_files, load_manifest_cache_from_paths


DUNGEON_MASTER = "1Bj4oy5Q"
MISSION_MASTER = "24Eka6wL"
DUNGEON_NAMES = "AyVqkz2B"
MISSION_NAMES = "pa6vblsG"
AREA_MASTER = "Fvix6V0n"
TOWN_MASTER = "6P9XZ7ts"
TOWN_DESCRIPTION = "QJF37LcR"
TOWN_STORE = "v34C8PdG"
TELEPORT_MASTER = "zw0kb3To"
STORE_COMMENT_MASTER = "ASh8IH0b"

# ID, parent region, area, master name and the first stage ID.
DUNGEON_EN = ("U9iHsau3", "Esxe71j3", "uv60hgDW", "G4L0YIB2", "0HUPxDf1")
DUNGEON_CN = ("L3FKM9tr0y", "4615m2cyv9", "I4CsoPSVv2", "VDxso0SkA5", "w77Fihwt2C")
# ID, parent dungeon, area, position, completion switch and story reference.
MISSION_EN = ("qo3PECw6", "U9iHsau3", "uv60hgDW", "Z0EN6jSh", "dIPkNn61", "DYTx1Is3")
MISSION_CN = ("aJXBQ5g6xK", "L3FKM9tr0y", "I4CsoPSVv2", "kQq0rB23JT", "J04EELDz9D", "48NlD0aruC")


def unique_rows(blocks: list[str], columns: tuple[str, ...], key_count: int = 1) -> dict[str, tuple[str, ...]]:
    rows, duplicates = {}, set()
    for block in blocks:
        for line in block.splitlines():
            row = json.loads(line)
            if not all(column in row for column in columns):
                continue
            values = tuple(row[column] for column in columns)
            key = "_".join(values[:key_count])
            if key in rows:
                duplicates.add(key)
            rows[key] = values[key_count:]
    return {key: identity for key, identity in rows.items() if key not in duplicates}


def tables(data: ZipFile, base: Path, manifest: dict, tokens: tuple[str, ...]) -> tuple[dict, dict]:
    latest = get_latest_files(base)
    if missing := [token for token in tokens if token not in latest or token not in manifest]:
        raise ValueError(f"Missing quest source tables: {', '.join(missing)}")
    en = {token: base_table(latest[token][1], manifest[token]) for token in tokens}
    cn = {token: cn_table(data, token, manifest[token]) for token in tokens}
    return en, cn


def label_catalog(en: dict, cn: dict, manifest: dict, labels: tuple) -> dict[str, str]:
    translations = {}
    for token, prefix, ids in labels:
        pattern = re.compile(rf"{prefix}[0-9]+(?:_[0-9]+)?")
        originals = record_names(en[token], 1, pattern)
        names = match_text(originals, record_names(cn[token], 2, pattern))
        matches = {key: value for key, value in names.items()
                   if key[len(prefix):] in ids and len(value.encode("utf-8")) <= 1024}
        translations.update(matches)
        print(f"{manifest[token]['table']}: {len(matches)}/{len(originals)} matched")
    return translations


def build_names(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    en, cn = tables(data, base, manifest, (DUNGEON_MASTER, MISSION_MASTER, DUNGEON_NAMES, MISSION_NAMES))

    en_dungeons = unique_rows(en[DUNGEON_MASTER], DUNGEON_EN)
    cn_dungeons = unique_rows(cn[DUNGEON_MASTER], DUNGEON_CN)
    dungeons = {key for key, identity in en_dungeons.items() if cn_dungeons.get(key) == identity}
    en_missions = unique_rows(en[MISSION_MASTER], MISSION_EN)
    cn_missions = unique_rows(cn[MISSION_MASTER], MISSION_CN)
    missions = {key for key, identity in en_missions.items()
                if identity[0] in dungeons and cn_missions.get(key) == identity}

    return label_catalog(en, cn, manifest, (
        (DUNGEON_NAMES, "MST_DUNGEONS_NAME_", dungeons), (MISSION_NAMES, "MST_MISSION_NAME_", missions),
    ))


def build_locations(data: ZipFile, base: Path, manifest: dict, include_town_details: bool = False) -> dict[str, str]:
    en, cn = tables(data, base, manifest, (
        AREA_MASTER, TOWN_MASTER, TOWN_DESCRIPTION, TOWN_STORE,
        "4qiOcmtJ", "N12vEZpN", "KLoYS0Tj", "h23JuUGF", "KFL34pbm",
    ))
    # Match area names and their parent region. For towns, also match the
    # parent area, entry map and story reference.
    en_areas = unique_rows(en[AREA_MASTER], ("uv60hgDW", "G4L0YIB2", "Esxe71j3"))
    cn_areas = unique_rows(cn[AREA_MASTER], ("I4CsoPSVv2", "VDxso0SkA5", "4615m2cyv9"))
    areas = {key for key, identity in en_areas.items() if cn_areas.get(key) == identity}
    en_towns = unique_rows(en[TOWN_MASTER], ("Gh92V3Tx", "uv60hgDW", "G4L0YIB2", "Esxe71j3", "0HUPxDf1", "DYTx1Is3"))
    cn_towns = unique_rows(cn[TOWN_MASTER], ("FAVWo7MRDx", "I4CsoPSVv2", "VDxso0SkA5", "4615m2cyv9", "w77Fihwt2C", "48NlD0aruC"))
    towns = {key for key, identity in en_towns.items() if cn_towns.get(key) == identity}
    en_descriptions = unique_rows(en[TOWN_DESCRIPTION], ("Gh92V3Tx", "ewhBN3D2", "VC9F3eJn"))
    cn_descriptions = unique_rows(cn[TOWN_DESCRIPTION], ("FAVWo7MRDx", "hdQ9FFcx2l", "B8s7rP0DlB"))
    descriptions = {key for key, identity in en_descriptions.items()
                    if key in towns and cn_descriptions.get(key) == identity}
    en_stores = unique_rows(en[TOWN_STORE], ("Z20mNDvL", "Gh92V3Tx", "G4L0YIB2", "mBVN12cS", "kaG4xf3I", "ChNp40MG"))
    cn_stores = unique_rows(cn[TOWN_STORE], ("C6LrMn9aCd", "FAVWo7MRDx", "VDxso0SkA5", "gKC5mOlMHC", "5cP6huDAnR", "B2J5Xu4o6w"))
    stores = {key for key, identity in en_stores.items()
              if identity[0] in towns and cn_stores.get(key) == identity}
    names = label_catalog(en, cn, manifest, (
        ("4qiOcmtJ", "MST_AREA_NAME_", areas),
        ("N12vEZpN", "MST_TOWN_NAME_", towns),
        ("KLoYS0Tj", "MST_TOWN_DESCRIPTION_", descriptions),
        ("h23JuUGF", "MST_TOWNSTORE_NAME_", stores),
        ("KFL34pbm", "MST_TOWN_STORE_OWNER_NAME_", stores),
    ))
    if include_town_details:
        names.update(build_town_details(data, base, manifest, towns, stores))
    return names


def build_town_details(data: ZipFile, base: Path, manifest: dict, towns: set[str], stores: set[str]) -> dict[str, str]:
    en, cn = tables(data, base, manifest, (TELEPORT_MASTER, STORE_COMMENT_MASTER, "ca5XNnWD", "SZXTrTgq"))
    # Compare the destination map, landing coordinates and unlock switch.
    en_teleports = unique_rows(en[TELEPORT_MASTER],
                              ("78KB1cug", "Gh92V3Tx", "G4L0YIB2", "1XRtI2d9", "0HUPxDf1", "juA0Z4m7"))
    cn_teleports = unique_rows(cn[TELEPORT_MASTER],
                              ("NbpX7iHCpL", "FAVWo7MRDx", "VDxso0SkA5", "HaV50343SY", "w77Fihwt2C", "E8994HgE44"))
    teleports = {key for key, identity in en_teleports.items()
                 if identity[0] in towns and cn_teleports.get(key) == identity}
    # Some shared destinations have different record IDs. An alternate ID may
    # be used only when the full destination is unique in both tables.
    en_counts = Counter(en_teleports.values())
    cn_counts = Counter(cn_teleports.values())
    cn_by_destination = {identity: key for key, identity in cn_teleports.items()
                         if cn_counts[identity] == 1 and key not in en_teleports}
    en_names = record_names(en["ca5XNnWD"], 1, re.compile(r"MST_TELEPO_NAME_[0-9]+"))
    cn_names = record_names(cn["ca5XNnWD"], 2, re.compile(r"MST_TELEPO_NAME_[0-9]+"))
    remapped = {}
    for key, identity in en_teleports.items():
        if identity[0] not in towns or key in cn_teleports or en_counts[identity] != 1:
            continue
        if alternate := cn_by_destination.get(identity):
            candidates = cn_names.get(f"MST_TELEPO_NAME_{alternate}")
            if candidates:
                remapped[f"MST_TELEPO_NAME_{key}"] = candidates
    en_comments = unique_rows(en[STORE_COMMENT_MASTER], ("Z20mNDvL", "5uDYV3nK", "85DIQ1nK"), key_count=2)
    cn_comments = unique_rows(cn[STORE_COMMENT_MASTER], ("C6LrMn9aCd", "0l8x65F5s4", "l8F0d3non5"), key_count=2)
    comments = {key for key, identity in en_comments.items()
                if key.partition("_")[0] in stores and cn_comments.get(key) == identity}
    return label_catalog(en, cn, manifest, (
        ("ca5XNnWD", "MST_TELEPO_NAME_", teleports),
        ("SZXTrTgq", "MST_TOWNSTORE_COMMENT_", comments),
    )) | match_text(en_names, remapped)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed quest master and English DAT directory")
    parser.add_argument("--navigation", type=Path, required=True, help="Existing navigation JSON")
    parser.add_argument("--include-locations", action="store_true", help="Add area and town UI text")
    parser.add_argument("--include-town-details", action="store_true", help="Add location UI, teleport names and shop lines")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        names = build_names(data, args.base, manifest)
        if args.include_locations or args.include_town_details:
            names.update(build_locations(data, args.base, manifest, args.include_town_details))
    if not names:
        parser.error("No matching dungeon or stage names were found")

    navigation = json.loads(args.navigation.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(navigation | names, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
