"""Add matching official Simplified Chinese dungeon and stage names."""
from __future__ import annotations

import argparse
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

# ID, parent region, area, master name and the first stage ID.
DUNGEON_EN = ("U9iHsau3", "Esxe71j3", "uv60hgDW", "G4L0YIB2", "0HUPxDf1")
DUNGEON_CN = ("L3FKM9tr0y", "4615m2cyv9", "I4CsoPSVv2", "VDxso0SkA5", "w77Fihwt2C")
# ID, parent dungeon, area, position, completion switch and story reference.
MISSION_EN = ("qo3PECw6", "U9iHsau3", "uv60hgDW", "Z0EN6jSh", "dIPkNn61", "DYTx1Is3")
MISSION_CN = ("aJXBQ5g6xK", "L3FKM9tr0y", "I4CsoPSVv2", "kQq0rB23JT", "J04EELDz9D", "48NlD0aruC")


def unique_rows(blocks: list[str], columns: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    rows, duplicates = {}, set()
    for block in blocks:
        for line in block.splitlines():
            row = json.loads(line)
            if not all(column in row for column in columns):
                continue
            key, *identity = (row[column] for column in columns)
            if key in rows:
                duplicates.add(key)
            rows[key] = tuple(identity)
    return {key: identity for key, identity in rows.items() if key not in duplicates}


def build_names(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    latest = get_latest_files(base)
    tokens = (DUNGEON_MASTER, MISSION_MASTER, DUNGEON_NAMES, MISSION_NAMES)
    if missing := [token for token in tokens if token not in latest or token not in manifest]:
        raise ValueError(f"Missing quest source tables: {', '.join(missing)}")
    en = {token: base_table(latest[token][1], manifest[token]) for token in tokens}
    cn = {token: cn_table(data, token, manifest[token]) for token in tokens}

    en_dungeons = unique_rows(en[DUNGEON_MASTER], DUNGEON_EN)
    cn_dungeons = unique_rows(cn[DUNGEON_MASTER], DUNGEON_CN)
    dungeons = {key for key, identity in en_dungeons.items() if cn_dungeons.get(key) == identity}
    en_missions = unique_rows(en[MISSION_MASTER], MISSION_EN)
    cn_missions = unique_rows(cn[MISSION_MASTER], MISSION_CN)
    missions = {key for key, identity in en_missions.items()
                if identity[0] in dungeons and cn_missions.get(key) == identity}

    translations = {}
    for token, prefix, ids in ((DUNGEON_NAMES, "MST_DUNGEONS_NAME_", dungeons),
                               (MISSION_NAMES, "MST_MISSION_NAME_", missions)):
        pattern = re.compile(rf"{prefix}[0-9]+")
        originals = record_names(en[token], 1, pattern)
        names = match_text(originals, record_names(cn[token], 2, pattern))
        matches = {key: value for key, value in names.items()
                   if key[len(prefix):] in ids and len(value.encode("utf-8")) <= 1024}
        translations.update(matches)
        print(f"{manifest[token]['table']}: {len(matches)}/{len(originals)} matched")
    return translations


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed quest master and English DAT directory")
    parser.add_argument("--navigation", type=Path, required=True, help="Existing navigation JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        names = build_names(data, args.base, manifest)
    if not names:
        parser.error("No matching dungeon or stage names were found")

    navigation = json.loads(args.navigation.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(navigation | names, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
