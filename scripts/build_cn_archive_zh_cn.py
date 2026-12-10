"""Add official Simplified Chinese text for player records, trophies and emblems."""
from __future__ import annotations

import argparse
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from build_unit_item_zh_cn import HAN, same_format
from ffbe_cpk import to_fullwidth_display
from ffbe_utils import (
    FILE_PAT,
    decrypt_dat_lines,
    get_latest_files,
    key16,
    load_manifest_cache_from_paths,
    read_dat_as_plains,
)


TOKEN = "QR3zeiJr"
TABLE = "F_TEXT_ARCHIVE_NAME"
RECORD_KEY = re.compile(r"MST_ARCHIVE_NAME_([A-Z0-9_]+)")
TROPHY_TABLE = "9ZN4Eo1m"
AWARD_TABLE = "xH4WGNk8"
AWARD_TEXT = {
    "mGPBqPdv": re.compile(r"MST_AWARD_NAME_([0-9]+)"),
    "TlrlvFx5": re.compile(r"MST_AWARD_DESCRIPTION_([0-9]+)"),
}
EMBLEM_MASTER = "SuM2XA05"
EMBLEM_TEXT = "qnfEz2Ah"
EMBLEM_KEY = re.compile(r"MST_EMBLEM_ITEM_(?:EXPLAIN_)?([0-9]+)")


def record_names(
    blocks: list[str], column: int, pattern: re.Pattern[str] = RECORD_KEY
) -> dict[str, set[str]]:
    names = defaultdict(set)
    for block in blocks:
        for line in block.splitlines():
            fields = line.split("^")
            key = fields[0]
            if len(fields) > column and pattern.fullmatch(key) and len(key) <= 96:
                name = fields[column]
                if name.strip():
                    names[key].add(name)
    return names


def cn_table(data: ZipFile, token: str, entry: dict) -> list[str]:
    versions = [(int(match[1]), path) for path in data.namelist()
                if (match := FILE_PAT.fullmatch(path)) and match[2] == token]
    if not versions:
        raise ValueError(f"No {entry['table']} table in the Chinese master archive")
    _, blocks = decrypt_dat_lines(data.read(max(versions)[1]), key16(entry["key"]))
    if not blocks:
        raise ValueError(f"Could not decode the Chinese {entry['table']} table")
    return blocks


def base_table(base: Path, entry: dict) -> list[str]:
    _, blocks = read_dat_as_plains(base, entry)
    if not blocks:
        raise ValueError(f"Could not decode {base}")
    return blocks


def match_text(base_names: dict[str, set[str]], cn_names: dict[str, set[str]]) -> dict[str, str]:
    translated = {}
    for key, originals in base_names.items():
        candidates = cn_names.get(key, ())
        if len(originals) != 1 or len(candidates) != 1:
            continue
        original, translation = next(iter(originals)), next(iter(candidates))
        if not HAN.search(translation) or not same_format(original, translation):
            continue
        text = to_fullwidth_display(translation)
        if "\0" not in text and len(text.encode("utf-8")) <= 8192:
            translated[key] = text
    return translated


def group_awards(blocks: list[str], id_column: str, columns: tuple[str, ...]) -> dict:
    groups = defaultdict(list)
    for block in blocks:
        for line in block.splitlines():
            row = json.loads(line)
            groups[row[id_column]].append(tuple(row[column] for column in columns))
    return {award_id: sorted(rows) for award_id, rows in groups.items()}


def build_trophy_text(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    latest = get_latest_files(base)
    entries = (AWARD_TABLE, TROPHY_TABLE, *AWARD_TEXT)
    if missing := [token for token in entries if token not in latest or token not in manifest]:
        raise ValueError(f"Missing trophy source tables: {', '.join(missing)}")
    en = {token: base_table(latest[token][1], manifest[token]) for token in entries}
    cn = {token: cn_table(data, token, manifest[token]) for token in entries}

    en_awards = group_awards(en[AWARD_TABLE], "ds08vefa", ("G4L0YIB2",))
    cn_awards = group_awards(cn[AWARD_TABLE], "RzCxOy1FGB", ("VDxso0SkA5",))
    # Tier number, statistic key and threshold identify the rule in each region.
    en_tiers = group_awards(en[TROPHY_TABLE], "ds08vefa", ("XYG0uFv5", "NYb0Cri6", "nw2FXyo8"))
    cn_tiers = group_awards(cn[TROPHY_TABLE], "RzCxOy1FGB", ("GFzAuuUPye", "Y6D60b52VH", "abNBsoR1QL"))
    shared = {award_id for award_id, identity in en_awards.items()
              if len(identity) == 1 and cn_awards.get(award_id) == identity
              and award_id in en_tiers and cn_tiers.get(award_id) == en_tiers[award_id]}

    translated = {}
    for token, pattern in AWARD_TEXT.items():
        base_names = record_names(en[token], 1, pattern)
        cn_names = record_names(cn[token], 2, pattern)
        matched = {key: text for key, text in match_text(base_names, cn_names).items()
                   if pattern.fullmatch(key)[1] in shared}
        translated.update(matched)
        print(f"{manifest[token]['table']}: {len(matched)}/{len(base_names)} matched")
    return translated


def build_emblem_text(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    latest = get_latest_files(base)
    entries = (EMBLEM_MASTER, EMBLEM_TEXT)
    if missing := [token for token in entries if token not in latest or token not in manifest]:
        raise ValueError(f"Missing emblem source tables: {', '.join(missing)}")
    en = {token: base_table(latest[token][1], manifest[token]) for token in entries}
    cn = {token: cn_table(data, token, manifest[token]) for token in entries}

    # Match the original name, reward description, display order and icon.
    en_emblems = group_awards(en[EMBLEM_MASTER], "0w6XzofV", ("G4L0YIB2", "T7aEx3Mj", "Z0EN6jSh", "0HUPxDf1"))
    cn_emblems = group_awards(cn[EMBLEM_MASTER], "79Fh61p5hN", ("VDxso0SkA5", "9A5BHnmr9b", "kQq0rB23JT", "w77Fihwt2C"))
    shared = {key for key, identity in en_emblems.items()
              if len(identity) == 1 and cn_emblems.get(key) == identity}
    originals = record_names(en[EMBLEM_TEXT], 1, EMBLEM_KEY)
    names = match_text(originals, record_names(cn[EMBLEM_TEXT], 2, EMBLEM_KEY))
    matched = {key: text for key, text in names.items() if EMBLEM_KEY.fullmatch(key)[1] in shared}
    # Zero is the list option for clearing the selected emblem.
    empty = "MST_EMBLEM_ITEM_0"
    if originals.get(empty) == {"No emblem"} and empty in names:
        matched[empty] = names[empty]
    print(f"{manifest[EMBLEM_TEXT]['table']}: {len(matched)}/{len(originals)} matched")
    return matched


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed English archive-name DAT")
    parser.add_argument("--trophies-base", type=Path, help="Directory with installed trophy master and English text DATs")
    parser.add_argument("--emblems-base", type=Path, help="Directory with installed emblem master and English text DATs")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing master-text JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    entry = manifest.get(TOKEN, {})
    if entry.get("table") != TABLE or not entry.get("key"):
        parser.error(f"Missing {TABLE} entry in the manifest cache")
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        base_names = record_names(base_table(args.base, entry), 1)
        translated = match_text(base_names, record_names(cn_table(data, TOKEN, entry), 2))
        if not translated:
            parser.error("No matching player record names were found")
        print(f"{TABLE}: {len(translated)}/{len(base_names)} matched")
        if args.trophies_base:
            trophies = build_trophy_text(data, args.trophies_base, manifest)
            if not trophies:
                parser.error("No matching trophy text was found")
            translated.update(trophies)
        if args.emblems_base:
            emblems = build_emblem_text(data, args.emblems_base, manifest)
            if not emblems:
                parser.error("No matching emblem text was found")
            translated.update(emblems)

    catalog = json.loads(args.mst_text.read_text(encoding="utf-8"))
    conflicts = [key for key in translated.keys() & catalog.keys() if translated[key] != catalog[key]]
    if conflicts:
        parser.error(f"Conflicting master-text entries: {', '.join(sorted(conflicts))}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(catalog | translated, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
