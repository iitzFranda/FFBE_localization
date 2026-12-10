"""Add official Simplified Chinese names for matching recipe books."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from build_cn_quest_names import label_catalog, tables, unique_rows
from ffbe_utils import load_manifest_cache_from_paths


BOOK_MASTER = "yu5rvEI3"
RECIPE_MASTER = "27pGMZDm"
BOOK_NAMES = "tFnHkR8G"
RECIPE_ACQUISITION = "DS21iNC5"


def build_names(data: ZipFile, base: Path, manifest: dict, include_acquisition: bool = False) -> dict[str, str]:
    tokens = (BOOK_MASTER, RECIPE_MASTER, BOOK_NAMES)
    if include_acquisition:
        tokens += (RECIPE_ACQUISITION,)
    en, cn = tables(data, base, manifest, tokens)
    # Require the same result type, result item ID, quantity and ingredients.
    en_recipes = unique_rows(en[RECIPE_MASTER], ("MpNE6gB5", "gak9Gb3N", "6uIYE15X", "Qy5EvcK1", "HS7V6Ww1"))
    cn_recipes = unique_rows(cn[RECIPE_MASTER],
                             ("BzE91FPnBv", "04q2Pu5WAx", "iD9iO5zlQ7", "5Ay1Sq8YC4", "FagV1s4FUw"))
    recipes = {key for key, identity in en_recipes.items() if cn_recipes.get(key) == identity}
    en_books = unique_rows(en[BOOK_MASTER], ("staFu8U1", "8Qt4Ccew", "A86KwrGh"))
    cn_books = unique_rows(cn[BOOK_MASTER], ("sl5A7gAcjQ", "UhpHELxlDr", "DPez0pK69x"))
    books = {key for key, identity in en_books.items() if identity[0] in recipes and cn_books.get(key) == identity}
    labels = [(BOOK_NAMES, "MST_RECIPEBOOK_NAME_", books)]
    if include_acquisition:
        # The recipe's acquisition switch must also match, together with its
        # crafting time, fee and additional material requirements.
        en_sources = unique_rows(en[RECIPE_MASTER], (
            "MpNE6gB5", "M5VLKe2F", "7UR4J2SE", "MHNbK26X", "s7AwUk10", "t4Yi1e7B",
        ))
        cn_sources = unique_rows(cn[RECIPE_MASTER], (
            "BzE91FPnBv", "jlDjP3ZXfC", "vBw694pAHu", "x6Thi6to2V", "Q5OyCp28kn", "yE965XOiZc",
        ))
        sources = {key for key in recipes & en_sources.keys()
                   if en_sources[key][-1] not in ("", "0") and cn_sources.get(key) == en_sources[key]}
        labels.append((RECIPE_ACQUISITION, "MST_RECIPE_EXPLAINLONG_", sources))
    return label_catalog(en, cn, manifest, tuple(labels))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed recipe master and English DAT directory")
    parser.add_argument("--acquisition-text", action="store_true", help="Also match acquisition details from Ver166_DS21iNC5.dat")
    parser.add_argument("--navigation", type=Path, required=True, help="Existing navigation JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        names = build_names(data, args.base, manifest, args.acquisition_text)
    if not names:
        parser.error("No matching recipe book names were found")
    navigation = json.loads(args.navigation.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(navigation | names, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
