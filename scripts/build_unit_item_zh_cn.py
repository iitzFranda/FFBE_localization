"""Match Simplified Chinese unit, item, equipment and ability text for the preview."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

from ffbe_cpk import _PLACEHOLDER_RE, to_fullwidth_display
from ffbe_utils import get_latest_files, read_dat_as_plains
from make_zh_patch import load_manifest_cached


TABLE = re.compile(r"F_TEXT_(?:UNITS_NAME|(?:ITEM(?:_EQUIP)?|IMPORTANT_ITEM|ABILITY|MAGIC)"
                   r"_(?:NAME|EXPLAIN_(?:SHORT|LONG)|SHORT|LONG))")
CONTROL = re.compile(r"<(?!br>)[^>]+>")
HAN = re.compile(r"[\u3400-\u9fff]")


def same_format(original: str, translation: str) -> bool:
    return (CONTROL.findall(original) == CONTROL.findall(translation)
            and [x.group() for x in _PLACEHOLDER_RE.finditer(original)]
            == [x.group() for x in _PLACEHOLDER_RE.finditer(translation)])


def build_catalog(base_dir: Path, reference_dir: Path, apk: Path, convert) -> tuple[dict, dict]:
    manifest = load_manifest_cached(apk, reference_dir)
    references = get_latest_files(reference_dir)
    translations, source_values, report = defaultdict(set), defaultdict(set), {}
    for token, entry in manifest.items():
        table = entry["table"]
        if not TABLE.fullmatch(table):
            continue
        base = base_dir / f"{table}.ndjson"
        if not base.is_file() or token not in references:
            continue
        _, raw = read_dat_as_plains(references[token][1], entry)
        if not raw:
            raise ValueError(f"Could not decode the archive reference for {table}")
        matching = defaultdict(set)
        for block in raw:
            for line in block.splitlines():
                fields = line.split("^")
                if len(fields) >= 3 and HAN.search(fields[2]) and same_format(fields[1], fields[2]):
                    matching[fields[0], fields[1]].add(to_fullwidth_display(convert(fields[2])))
        total = translated = 0
        for line in base.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            key, columns = row["key"], row["v"]
            if not columns or not columns[0] or not key.startswith("MST_"):
                continue
            total += 1
            source_values[key].add(columns[0])
            candidates = matching.get((key, columns[0]), ())
            if len(candidates) != 1:
                continue
            text = next(iter(candidates))
            if "\0" in text or len(text.encode("utf-8")) > 8192:
                continue
            translations[key].add(text)
            translated += 1
        report[table] = {"matched": translated, "total": total}
    catalog = {key: next(iter(values)) for key, values in translations.items()
               if len(values) == 1 and len(source_values[key]) == 1}
    return catalog, report


def main() -> None:
    from opencc import OpenCC

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True, help="Installed r39 text_decoded directory")
    parser.add_argument("--reference", type=Path, required=True, help="Archived Chinese localized_texts DAT files")
    parser.add_argument("--apk", type=Path, required=True, help="Global APK with the archive decoding manifest")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    catalog, report = build_catalog(args.base, args.reference, args.apk, OpenCC("t2s").convert)
    if not catalog:
        parser.error("No matching unit, item or ability text was found")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalog, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"matched_keys": len(catalog), "tables": report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
