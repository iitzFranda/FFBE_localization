"""Add official Simplified Chinese labels for matching special quests."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from build_cn_archive_zh_cn import base_table, match_text
from build_cn_quest_names import tables, unique_rows
from ffbe_utils import get_latest_files, load_manifest_cache_from_paths


MASTER = "4b6NcpLo"
TEXT = "hge62ssc"
CHALLENGE = re.compile(r"MST_SPCHALLENGE_(?:NAME|DES|SYS_DES)_([0-9]+)")
SCHEDULE = "MST_SPCHALLENGE_SCHEDULE_NAME_"
SCHEDULES = {
    "10011": ("1001", "Rookie Quests"),
    "11011": ("1101", "Advanced Quests"),
    "12011": ("1201", "Expert Quests"),
}


def quest_text(blocks: list[str], column: int) -> dict[str, set[str]]:
    names = defaultdict(set)
    for block in blocks:
        for row in csv.reader(StringIO(block), delimiter="^"):
            if len(row) > column and row[0].startswith("MST_SPCHALLENGE_") and row[column]:
                names[row[0]].add(row[column])
    return names


def build_catalog(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    en, cn = tables(data, base, manifest, (MASTER, TEXT))
    # Compare group, ordering, rank, progress rules, targets and rewards.
    en_rows = unique_rows(en[MASTER], (
        "V36ygRYs", "zF6QIY2r", "Z0EN6jSh", "H27Vr9UD", "Y4VoF8yu", "52KBR9qV",
        "Pzn5h0Ga", "xYij5P9C", "oz5Vt6AR", "0iWgxc1X", "B2FW5Qjq", "dX6cor8j", "0HUPxDf1",
    ))
    cn_rows = unique_rows(cn[MASTER], (
        "jCEDPXEKn4", "WheD81QBVX", "kQq0rB23JT", "NdB4hwCZNP", "DQlhnBWD1O", "T0nT4AgAnb",
        "ePMk6QdFTn", "B5HE5XUEuw", "4FQLFYSA4w", "54p59LLgi3", "llomB6AFhw", "jR61rSOs4G", "w77Fihwt2C",
    ))
    shared = {key for key, identity in en_rows.items() if cn_rows.get(key) == identity}
    groups = {en_rows[key][0] for key in shared}
    originals = quest_text(en[TEXT], 1)
    labels = match_text(originals, quest_text(cn[TEXT], 2))
    catalog = {key: value for key, value in labels.items()
               if (match := CHALLENGE.fullmatch(key)) and match[1] in shared}
    for schedule, (group, english) in SCHEDULES.items():
        key = SCHEDULE + schedule
        if group in groups and originals.get(key) == {english} and key in labels:
            catalog[key] = labels[key]
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed special quest master and English DAT directory")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing master-text JSON")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--details-output", type=Path, help="Local bilingual data for the offline detail page")
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        names = build_catalog(data, args.base, manifest)
    if not names:
        parser.error("No matching special quest labels were found")
    catalog = json.loads(args.mst_text.read_text(encoding="utf-8"))
    if any(key in catalog and catalog[key] != text for key, text in names.items()):
        parser.error("Conflicting special quest labels in the existing master-text JSON")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(catalog | names, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    if args.details_output:
        _, original_path = get_latest_files(args.base)[TEXT]
        originals = quest_text(base_table(original_path, manifest[TEXT]), 1)
        english = {key: next(iter(values)) for key, values in originals.items()
                   if CHALLENGE.fullmatch(key) and len(values) == 1}
        details = {"en": english, "zh-CN": {key: names[key] for key in english if key in names}}
        args.details_output.parent.mkdir(parents=True, exist_ok=True)
        args.details_output.write_text(json.dumps(details, ensure_ascii=False, sort_keys=True) + "\n",
                                       encoding="utf-8")
    print(f"{len(names)} matched special quest entries")


if __name__ == "__main__":
    main()
