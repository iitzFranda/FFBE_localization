"""Fill missing speaker labels in an existing Simplified Chinese story bundle."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile

from ffbe_cpk import _TocParser, iter_sg_records, patch_cpk_sg_zh_cn_column, to_fullwidth_display
from ffbe_utils import read_dat_as_plains


CJK = re.compile(r"[\u3400-\u9fff]")
NPC_NAME_TAG = re.compile(rb"<name_npc=(\d+)>")


def patch_bundle(source: Path, output: Path, names: dict[str, str], convert) -> tuple[int, int, set[str]]:
    packs = labels = 0
    npc_keys = set()
    with tarfile.open(source, "r:*") as original, tarfile.open(output, "w") as patched:
        for member in original:
            if not member.isfile() or not member.name.endswith(".cpk"):
                continue
            raw = original.extractfile(member).read()
            replacements = {}
            for name, plain, *_ in _TocParser(raw).sg_entries():
                npc_keys.update("MST_NPC_NAME_" + value.decode("ascii") for value in NPC_NAME_TAG.findall(plain))
                if not name.endswith("_teller_sg.txt"):
                    continue
                labels_for_table = {}
                for body, _ in iter_sg_records(plain.decode("utf-8")):
                    fields = body.split("^")
                    if len(fields) != 10 or (fields[9] and fields[9] != fields[1]):
                        continue
                    label = names.get(fields[1])
                    if not label and CJK.search(fields[2]):
                        label = convert(fields[2])
                    if label:
                        labels_for_table[fields[0]] = label
                if labels_for_table:
                    replacements[name] = labels_for_table
            if replacements:
                raw, stats = patch_cpk_sg_zh_cn_column(raw, replacements, teller_names_only=True)
                packs += 1
                labels += stats["translated"]
            info = tarfile.TarInfo(member.name)
            info.size = len(raw)
            patched.addfile(info, BytesIO(raw))
    return packs, labels, npc_keys


def build_npc_catalog(base: Path, reference: Path, apk: Path, keys: set[str], convert) -> dict[str, str]:
    from make_zh_patch import load_manifest_cached

    manifest = load_manifest_cached(apk, reference.parent)
    _, blocks = read_dat_as_plains(reference, manifest.get("A55coosK"))
    if not blocks:
        raise ValueError("The archived NPC name table could not be decoded")
    originals = {}
    for line in base.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["key"] in keys and row.get("v"):
            originals[row["key"]] = row["v"][0]
    names = {}
    for block in blocks:
        for line in block.splitlines():
            fields = line.split("^")
            if len(fields) < 3 or fields[0] not in originals or originals[fields[0]] != fields[1]:
                continue
            if CJK.search(fields[2]):
                names[fields[0]] = to_fullwidth_display(convert(fields[2]))
    return names


def main() -> None:
    from opencc import OpenCC

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--names", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--npc-base", type=Path, help="Installed F_TEXT_NPC_NAME.ndjson")
    parser.add_argument("--npc-reference", type=Path, help="Archived Traditional Chinese NPC name DAT")
    parser.add_argument("--reference-apk", type=Path, help="Global APK containing the decoding manifest")
    parser.add_argument("--npc-output", type=Path, help="Local NPC catalogue for the preview APK builder")
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("Choose a different output path")
    npc_options = (args.npc_base, args.npc_reference, args.reference_apk, args.npc_output)
    if any(npc_options) and not all(npc_options):
        parser.error("Supply --npc-base, --npc-reference, --reference-apk and --npc-output together")
    convert = OpenCC("t2s").convert
    packs, labels, npc_keys = patch_bundle(args.source, args.output, json.loads(args.names.read_text(encoding="utf-8")),
                                           convert)
    print(f"Filled {labels} missing speaker labels in {packs} packs")
    if args.npc_output:
        names = build_npc_catalog(args.npc_base, args.npc_reference, args.reference_apk, npc_keys, convert)
        args.npc_output.write_text(json.dumps(names, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Localized {len(names)} of {len(npc_keys)} referenced NPC name keys")


if __name__ == "__main__":
    main()
