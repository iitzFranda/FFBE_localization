"""Fill missing ability and materia text from matching mainland master data."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from build_cn_quest_names import label_catalog, tables, unique_rows
from ffbe_utils import load_manifest_cache_from_paths


ABILITY_MASTER = "TK61DudV"
ABILITY_EXPLAIN = "7FGj2bCh"
ABILITY_NAMES = "eSB5Ry3E"
ABILITY_SHORT = "8GJBzdQV"
MATERIA_MASTER = "Af46DrVW"
MATERIA_TEXT = (
    ("2Eg5s20D", "MST_MATERIA_NAME_"),
    ("8g18k8jD", "MST_MATERIA_SHORTDESCRIPTION_"),
    ("QEbXmDTD", "MST_MATERIA_LONGDESCRIPTION_"),
)

# Compare shared ability master fields, omitting the translated display name
# and columns that occur only in the newer client.
ABILITY_EN = (
    "Ga5V42LZ", "52KBR9qV", "Z0EN6jSh", "8cY9hejo", "6p90IFnC", "a4hXTIm0",
    "oPD4yL58", "oL6zdpD0", "Jn6BbR2P", "Isb1GDe2", "J35nicFV", "z1q8AIXD",
    "yjY4GK3X", "aR5i4ewA", "KosY4a18", "Af2Pc0Jz", "2kq0BpnD", "PI18xnkD",
    "Ha9G5sCS", "H4zD2IQ5", "5w1o9DPV", "5A8SmwyC", "a9DvZ70c", "7irj9hAb",
    "0HUPxDf1", "t5Q4wZ7v", "2QoE3PtB", "DQ87jGPz", "fwChg17k", "iUIxB65H",
    "58bfqWsR", "LNjKzg51", "Q9uV5zqc", "6ZEyK95f", "n1eAG69i", "juA0Z4m7",
)
ABILITY_CN = (
    "gCjApEgC7X", "T0nT4AgAnb", "kQq0rB23JT", "6nMqpE42ll", "2paXvXyHwU", "BaVoPD5HXA",
    "SCSKgLmCAF", "Bc6fIkEKdL", "q8L0TRDpfS", "aETLtq2k27", "u1K9LOtEnZ", "Bb1MhCL4Nx",
    "U4C5uLVnav", "I82WzLcbhA", "HU5LiAF8mE", "199cOY7Unj", "B6KZcFPHF2", "Dg7M6ra9nU",
    "kf9C5tuXFs", "ynC6ZpOGL5", "6L8FcbEdE0", "TuB64VvNsy", "OstTKcgBS4", "yYCiMb9se7",
    "w77Fihwt2C", "rT16yJH60l", "xxkhC1gZeL", "3FaxZlK7R5", "QecmAKFMoT", "0FF6x4eADP",
    "6Cn22ESA2g", "hdIOOup8Dv", "6GyxhZOyvA", "nAhi4ypsXY", "E8994HgE44", "DlXABMJmg0",
)


def build_ability_text(data: ZipFile, base: Path, manifest: dict) -> dict[str, str]:
    tokens = (ABILITY_MASTER, ABILITY_EXPLAIN, ABILITY_NAMES, ABILITY_SHORT, MATERIA_MASTER,
              *(token for token, _ in MATERIA_TEXT))
    en, cn = tables(data, base, manifest, tokens)
    en_master = unique_rows(en[ABILITY_MASTER], ABILITY_EN)
    cn_master = unique_rows(cn[ABILITY_MASTER], ABILITY_CN)
    en_explain = unique_rows(en[ABILITY_EXPLAIN], (ABILITY_EN[0], "T7aEx3Mj"))
    cn_explain = unique_rows(cn[ABILITY_EXPLAIN], (ABILITY_CN[0], "9A5BHnmr9b"))
    shared = {key for key, identity in en_master.items()
              if cn_master.get(key) == identity and key in en_explain
              and en_explain[key][0].strip() and en_explain[key] == cn_explain.get(key)}
    # Materia uses its own text IDs even when it shares an ability's name.
    # Check its reading, category, linked ability and icon in both masters.
    en_materia = unique_rows(en[MATERIA_MASTER], ("H5jBL0Vf", "cnLF6Cz1", "6m9jvhMF", "t42Xb3jV", "0HUPxDf1"))
    cn_materia = unique_rows(cn[MATERIA_MASTER], ("BPG9w1CKPE", "2BCg2wfDAI", "AJ2OhBSdnU", "yPzVSlwpid", "w77Fihwt2C"))
    materia = {key for key, identity in en_materia.items()
               if cn_materia.get(key) == identity and identity[2] in shared}
    return label_catalog(en, cn, manifest, (
        (ABILITY_NAMES, "MST_ABILITY_NAME_", shared),
        (ABILITY_SHORT, "MST_ABILITY_SHORTDESCRIPTION_", shared),
        *((token, prefix, materia) for token, prefix in MATERIA_TEXT),
    ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True, help="Installed ability master and English DAT directory")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing master-text JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_manifest_cache_from_paths(args.manifest)
    with ZipFile(args.cn_apk) as apk, ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        texts = build_ability_text(data, args.base, manifest)
    if not texts:
        parser.error("No matching ability text was found")
    base = json.loads(args.mst_text.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(texts | base, ensure_ascii=False, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(f"{len(texts.keys() - base.keys())} new ability and materia text entries")


if __name__ == "__main__":
    main()
