"""Add official mainland titles for matching r39 picture-story tutorials."""
from __future__ import annotations

import argparse
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import re
from unicodedata import normalize
from zipfile import ZipFile

from build_cn_archive_zh_cn import base_table, cn_table, match_text, record_names
from ffbe_utils import load_manifest_cache_from_paths


STORY = "PSDIR8b1"
TEXT = "j525zYCH"
TITLE = re.compile(r"MST_PICTURE_STORY_NAME_([0-9]+)")
EN_FIELDS = ("2Gszu9xN", "G4L0YIB2", "Hb8v3xnI", "SjF52z7N", "juA0Z4m7", "1C7GDEv4", "r3s2vGfq")
CN_FIELDS = ("x1EjU4B4EV", "VDxso0SkA5", "0rRsaZBEiW", "Q4t21guP6r", "E8994HgE44", "YhrVcb71G9", "LJ16AFTDTB")


def tutorial_rows(blocks: list[str], fields: tuple[str, ...]) -> dict[str, list[tuple]]:
    rows = defaultdict(list)
    for block in blocks:
        for line in block.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            story_id, name, scene, opened, required, completed, images = (row[key] for key in fields)
            identity = (normalize("NFKC", name).casefold(), scene, opened, required, completed)
            rows[story_id].append((identity, images.split(",") if images else []))
    return rows


def same_tutorial(story_id: str, english: list[tuple], chinese: list[tuple]) -> bool:
    if len(english) != 1 or len(chinese) != 1:
        return False
    english_id, english_pages = english[0]
    chinese_id, chinese_pages = chinese[0]
    if english_id != chinese_id or not english_pages or not chinese_pages:
        return False
    if english_pages == chinese_pages:
        return True
    # Some mainland lessons condense the same topic into China-specific slides.
    return (
        all(re.fullmatch(rf"tuto{story_id}_[0-9]+\.png", page) for page in english_pages)
        and all(re.fullmatch(rf"china_tuto_{story_id}(?:_[0-9]+)?\.png", page) for page in chinese_pages)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--story-master", type=Path, required=True, help="r39 Ver89_PSDIR8b1.dat")
    parser.add_argument("--story-text", type=Path, required=True, help="r39 Ver17_j525zYCH.dat")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing master-text JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    if any(manifest.get(token, {}).get("table") != table for token, table in (
        (STORY, "F_PICTURE_STORY_MST"), (TEXT, "F_TEXT_PICTURE_STORY_NAME"),
    )):
        parser.error("The manifest must include the picture-story master and title tables")

    english = tutorial_rows(base_table(args.story_master, manifest[STORY]), EN_FIELDS)
    names = record_names(base_table(args.story_text, manifest[TEXT]), 1, TITLE)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        chinese = tutorial_rows(cn_table(data, STORY, manifest[STORY]), CN_FIELDS)
        official = record_names(cn_table(data, TEXT, manifest[TEXT]), 2, TITLE)
    translated = {
        key: text for key, text in match_text(names, official).items()
        if same_tutorial(story_id := key.rsplit("_", 1)[1], english.get(story_id, []), chinese.get(story_id, []))
    }
    if not translated:
        parser.error("No matching picture-story titles were found")

    catalog = json.loads(args.mst_text.read_text(encoding="utf-8"))
    conflicts = [key for key in translated.keys() & catalog.keys() if translated[key] != catalog[key]]
    if conflicts:
        parser.error(f"Conflicting master-text entries: {', '.join(sorted(conflicts))}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalog | translated, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Picture-story titles: {len(translated)}/{len(names)} matched")


if __name__ == "__main__":
    main()
