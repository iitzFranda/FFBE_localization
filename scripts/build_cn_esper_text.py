"""Fill matching esper names and summon skill text from the mainland client."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from build_cn_quest_names import label_catalog, tables, unique_rows
from ffbe_utils import load_manifest_cache_from_paths


ESPER_MASTER = "WF57bvfG"
ESPER_STATUS = "tWp7f5Ma"
ESPER_SKILL = "zE1hx53P"
ESPER_NAME = "148O76GI"
SKILL_NAME = "k51drhZ6"
SKILL_DESCRIPTION = "Yjq14lAB"

# Original name, maximum rarity, and illustrations identify the esper.
ESPER_EN = ("Iwfx42Wo", "G4L0YIB2", "3P5gCMaQ", "cyzug01G", "79YMZxpD")
ESPER_CN = ("6kiv6S1lgA", "VDxso0SkA5", "gA4L6tnTX2", "LijAjEHc92", "F7a71BO022")
# The star rank maps each esper to its summon skill.
STATUS_EN = ("Iwfx42Wo", "9fW0TePj", "76LymtEu")
STATUS_CN = ("6kiv6S1lgA", "cVKv8u5tj6", "B3BXEL25hD")
# Match the original skill name and description, combat parameters, and effect resources.
SKILL_EN = (
    "76LymtEu", "G4L0YIB2", "a4hXTIm0", "oPD4yL58", "Jn6BbR2P", "Isb1GDe2",
    "J35nicFV", "yjY4GK3X", "aR5i4ewA", "2kq0BpnD", "PI18xnkD", "Ha9G5sCS",
    "H4zD2IQ5", "KF9Av5yX", "q4f9IdMs", "5A8SmwyC", "a9DvZ70c", "7irj9hAb",
    "0HUPxDf1", "6uvHX2JG",
)
SKILL_CN = (
    "B3BXEL25hD", "VDxso0SkA5", "BaVoPD5HXA", "SCSKgLmCAF", "q8L0TRDpfS", "aETLtq2k27",
    "u1K9LOtEnZ", "U4C5uLVnav", "I82WzLcbhA", "B6KZcFPHF2", "Dg7M6ra9nU", "kf9C5tuXFs",
    "ynC6ZpOGL5", "ZS0J8BUoGa", "A5KEmkk9iV", "TuB64VvNsy", "OstTKcgBS4", "yYCiMb9se7",
    "w77Fihwt2C", "nmEDjdCkP4",
)


def build_esper_text(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    tokens = (ESPER_MASTER, ESPER_STATUS, ESPER_SKILL, ESPER_NAME, SKILL_NAME, SKILL_DESCRIPTION)
    en, cn = tables(data, base, manifest, tokens)
    en_espers = unique_rows(en[ESPER_MASTER], ESPER_EN)
    cn_espers = unique_rows(cn[ESPER_MASTER], ESPER_CN)
    shared = {key for key, identity in en_espers.items() if cn_espers.get(key) == identity}
    en_ranks = unique_rows(en[ESPER_STATUS], STATUS_EN, key_count=2)
    cn_ranks = unique_rows(cn[ESPER_STATUS], STATUS_CN, key_count=2)
    en_skills = unique_rows(en[ESPER_SKILL], SKILL_EN)
    cn_skills = unique_rows(cn[ESPER_SKILL], SKILL_CN)
    skills = {skill for rank, (skill,) in en_ranks.items()
              if rank.split("_", 1)[0] in shared and cn_ranks.get(rank) == (skill,)
              and skill in en_skills and en_skills[skill] == cn_skills.get(skill)}
    return label_catalog(en, cn, manifest, (
        (ESPER_NAME, "MST_BEAST_NAME_", shared),
        (SKILL_NAME, "MST_BEASTSKILL_NAME_", skills),
        (SKILL_DESCRIPTION, "MST_BEASTSKILL_DESCRIPTION_", skills),
    ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True, help="Local manifest_cache.json")
    parser.add_argument("--base", type=Path, required=True, help="Installed esper master and English DAT directory")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing master-text JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        texts = build_esper_text(data, args.base, manifest)
    if not texts:
        parser.error("No matching esper text was found")
    base = json.loads(args.mst_text.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(texts | base, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
