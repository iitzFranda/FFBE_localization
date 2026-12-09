"""Add official Simplified Chinese names for detailed player records."""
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
from ffbe_utils import decrypt_dat_lines, key16, load_manifest_cache_from_paths, read_dat_as_plains


TOKEN = "QR3zeiJr"
TABLE = "F_TEXT_ARCHIVE_NAME"
FILENAME = re.compile(rf"Ver(\d+)_{TOKEN}\.dat")
RECORD_KEY = re.compile(r"MST_ARCHIVE_NAME_[A-Z0-9_]+")


def record_names(blocks: list[str], column: int) -> dict[str, set[str]]:
    names = defaultdict(set)
    for block in blocks:
        for line in block.splitlines():
            fields = line.split("^")
            key = fields[0]
            if len(fields) > column and RECORD_KEY.fullmatch(key) and len(key) <= 96:
                name = fields[column]
                if name.strip():
                    names[key].add(name)
    return names


def build_names(cn_apk: Path, base: Path, entry: dict) -> tuple[dict[str, str], int]:
    _, base_blocks = read_dat_as_plains(base, entry)
    with ZipFile(cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        versions = [(int(match[1]), path) for path in data.namelist()
                    if (match := FILENAME.fullmatch(path))]
        if not versions:
            raise ValueError(f"No {TABLE} table in {cn_apk}")
        _, cn_blocks = decrypt_dat_lines(data.read(max(versions)[1]), key16(entry["key"]))
    if not base_blocks or not cn_blocks:
        raise ValueError(f"Could not decode both {TABLE} tables")

    base_names, cn_names = record_names(base_blocks, 1), record_names(cn_blocks, 2)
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
    return translated, len(base_names)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed English archive-name DAT")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing master-text JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    entry = load_manifest_cache_from_paths(args.manifest).get(TOKEN, {})
    if entry.get("table") != TABLE or not entry.get("key"):
        parser.error(f"Missing {TABLE} entry in the manifest cache")
    translated, total = build_names(args.cn_apk, args.base, entry)
    if not translated:
        parser.error("No matching player record names were found")

    catalog = json.loads(args.mst_text.read_text(encoding="utf-8"))
    conflicts = [key for key in translated.keys() & catalog.keys() if translated[key] != catalog[key]]
    if conflicts:
        parser.error(f"Conflicting master-text entries: {', '.join(sorted(conflicts))}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(catalog | translated, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"{TABLE}: {len(translated)}/{total} matched")


if __name__ == "__main__":
    main()
