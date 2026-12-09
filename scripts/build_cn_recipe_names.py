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


def build_names(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    en, cn = tables(data, base, manifest, (BOOK_MASTER, RECIPE_MASTER, BOOK_NAMES))
    # Require the same result type, result item ID, quantity and ingredients.
    en_recipes = unique_rows(en[RECIPE_MASTER], ("MpNE6gB5", "gak9Gb3N", "6uIYE15X", "Qy5EvcK1", "HS7V6Ww1"))
    cn_recipes = unique_rows(cn[RECIPE_MASTER],
                             ("BzE91FPnBv", "04q2Pu5WAx", "iD9iO5zlQ7", "5Ay1Sq8YC4", "FagV1s4FUw"))
    recipes = {key for key, identity in en_recipes.items() if cn_recipes.get(key) == identity}
    en_books = unique_rows(en[BOOK_MASTER], ("staFu8U1", "8Qt4Ccew", "A86KwrGh"))
    cn_books = unique_rows(cn[BOOK_MASTER], ("sl5A7gAcjQ", "UhpHELxlDr", "DPez0pK69x"))
    books = {key for key, identity in en_books.items() if identity[0] in recipes and cn_books.get(key) == identity}
    return label_catalog(en, cn, manifest, ((BOOK_NAMES, "MST_RECIPEBOOK_NAME_", books),))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed recipe master and English DAT directory")
    parser.add_argument("--navigation", type=Path, required=True, help="Existing navigation JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        names = build_names(data, args.base, manifest)
    if not names:
        parser.error("No matching recipe book names were found")
    navigation = json.loads(args.navigation.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(navigation | names, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
