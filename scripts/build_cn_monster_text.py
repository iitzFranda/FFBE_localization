"""Add official Simplified Chinese monster names and bestiary descriptions."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from build_cn_archive_zh_cn import match_text, record_names
from build_cn_quest_names import label_catalog, tables, unique_rows
from ffbe_utils import load_manifest_cache_from_paths


DICTIONARY_MASTER = "1r6jb9wB"
DESCRIPTION_MASTER = "Svq1K0rh"
DICTIONARY_NAMES = "F1VQsGpG"
BATTLE_NAMES = "0xkPiwVI"
SHORT_DESCRIPTIONS = "zf7USTwU"
LONG_DESCRIPTIONS = "xe6RH45K"
DICTIONARY_PREFIX = "MST_MONSTERDICTIONARY_NAME_"
BATTLE_PREFIX = "MST_MONSTER_NAME_"


def build_monster_text(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    en, cn = tables(data, base, manifest, (
        DICTIONARY_MASTER, DESCRIPTION_MASTER, DICTIONARY_NAMES, BATTLE_NAMES,
        SHORT_DESCRIPTIONS, LONG_DESCRIPTIONS,
    ))
    # Compare the original name, race and resource reference for each bestiary ID.
    en_monsters = unique_rows(en[DICTIONARY_MASTER], ("V9j8wJcC", "G4L0YIB2", "a9qg8vnP", "DYTx1Is3"))
    cn_monsters = unique_rows(cn[DICTIONARY_MASTER], ("h85idd4TBl", "VDxso0SkA5", "S8rPJ1GRSX", "48NlD0aruC"))
    monsters = {key for key, identity in en_monsters.items() if cn_monsters.get(key) == identity}
    en_descriptions = unique_rows(en[DESCRIPTION_MASTER], ("V9j8wJcC", "T7aEx3Mj", "VC9F3eJn"))
    cn_descriptions = unique_rows(cn[DESCRIPTION_MASTER], ("h85idd4TBl", "9A5BHnmr9b", "B8s7rP0DlB"))
    descriptions = {key for key, identity in en_descriptions.items()
                    if key in monsters and cn_descriptions.get(key) == identity}
    catalog = label_catalog(en, cn, manifest, (
        (DICTIONARY_NAMES, DICTIONARY_PREFIX, monsters),
        (SHORT_DESCRIPTIONS, "MST_MONSTERDICTIONARY_SHORTDESCRIPTION_", descriptions),
        (LONG_DESCRIPTIONS, "MST_MONSTERDICTIONARY_LONGDESCRIPTION_", descriptions),
    ))

    dictionary = re.compile(rf"{DICTIONARY_PREFIX}[0-9]+")
    battle = re.compile(rf"{BATTLE_PREFIX}[0-9]+")
    en_dictionary = record_names(en[DICTIONARY_NAMES], 1, dictionary)
    originals = record_names(en[BATTLE_NAMES], 1, battle)
    matches = {}
    for key, text in match_text(originals, record_names(cn[BATTLE_NAMES], 2, battle)).items():
        # The last two digits identify a battle variant within the same bestiary entry.
        parent = DICTIONARY_PREFIX + key[len(BATTLE_PREFIX):-2]
        if catalog.get(parent) == text and originals[key] == en_dictionary.get(parent):
            matches[key] = text
    print(f"{manifest[BATTLE_NAMES]['table']}: {len(matches)}/{len(originals)} matched")
    return catalog | matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed bestiary master and English DAT directory")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing master-text JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        texts = build_monster_text(data, args.base, manifest)
    if not texts:
        parser.error("No matching monster text was found")
    base = json.loads(args.mst_text.read_text(encoding="utf-8"))
    if any(key in base and base[key] != text for key, text in texts.items()):
        parser.error("Conflicting monster entries in the existing master-text JSON")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(base | texts, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
