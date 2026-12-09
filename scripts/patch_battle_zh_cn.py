"""Build a bilingual battle text table from an r39 localized text DAT."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import re
from pathlib import Path

from ffbe_cpk import _PLACEHOLDER_RE, to_fullwidth_display
from ffbe_utils import read_dat_as_plains


SEPARATOR = "~ZH_CN~"
DIALOGUE = re.compile(r'((\d+),(?:"[^"]*"|[^,"]*),")(.*)("(?:,-?\d+)*,?)')
CJK = re.compile(r"[\u3400-\u9fff]")
CONTROL_TAG = re.compile(r"<(?!br>)[^>]+>")
SCRIPT_SIGNATURE = ("P_BATTLE_SCRIPT_INFO", "P_COND", "P_COND_PARAM", "P_COMMAND")
PUNCTUATION_OR_COUNTDOWN = re.compile(r"[\d .?!]+")


def signature(row: dict) -> tuple[str, ...]:
    return tuple(row[key] for key in SCRIPT_SIGNATURE)


def compatible(original: str, localized: str) -> bool:
    return (bool(localized.strip())
            and SEPARATOR not in localized
            and not any(char in localized for char in '\r\n^|"')
            and CONTROL_TAG.findall(original) == CONTROL_TAG.findall(localized)
            and [match.group() for match in _PLACEHOLDER_RE.finditer(original)]
            == [match.group() for match in _PLACEHOLDER_RE.finditer(localized)])


def speaker_label(dialogue: re.Match) -> str:
    return dialogue[1].split(",", 1)[1][:-2].strip().strip('"')


def reference_index(blocks: list[str], convert) -> tuple[dict, dict]:
    candidates = defaultdict(set)
    names = defaultdict(set)
    for block in blocks:
        for line in block.splitlines():
            if not line.startswith("{"):
                continue
            row = json.loads(line)
            columns = row["P_COMMAND_PARAM_LOCAL"].split("^")
            if len(columns) != 2:
                continue
            english, chinese = (column.split("|") for column in columns)
            if len(english) != len(chinese):
                continue
            script = signature(row)
            for index, (source, target) in enumerate(zip(english, chinese)):
                original = DIALOGUE.fullmatch(source)
                localized = DIALOGUE.fullmatch(target)
                if not original or not localized or (original[2], original[4]) != (localized[2], localized[4]):
                    continue
                label = speaker_label(localized)
                original_label = speaker_label(original)
                if original_label and CJK.search(label) and compatible("", label):
                    names[original[2], original_label].add(convert(label))
                if not CJK.search(localized[3]) or not compatible(original[3], localized[3]):
                    continue
                candidates[script, index, original[3]].add(convert(localized[3]))
    return tuple({key: next(iter(values)) for key, values in group.items() if len(values) == 1}
                 for group in (candidates, names))


def patch_table(original: str, catalog: dict[str, dict[str, str]], reference: dict | None = None,
                speaker_names: dict[str, str] | None = None, reference_names: dict | None = None) -> tuple[str, dict]:
    reference = reference or {}
    pending = {(script_id, text) for script_id, entries in catalog.items() for text in entries}
    stats = dict(script_rows=0, patched_rows=0, dialogue=0, archived=0, reviewed=0, typography=0,
                 fallback=0, speakers=0, unrecognized_quoted_commands=0)
    patched = []
    for line in original.splitlines(keepends=True):
        if not line.startswith("{"):
            patched.append(line)
            continue
        row = json.loads(line)
        script = signature(row)
        script_id = script[0]
        translations = catalog.get(script_id, {})
        stats["script_rows"] += 1
        contents = row["P_COMMAND_PARAM_LOCAL"]
        if SEPARATOR in contents:
            raise ValueError(f"Battle script {script_id} already has a Simplified Chinese variant")
        variants = []
        for column, source in enumerate(contents.split("^")):
            translated = []
            for index, command in enumerate(source.split("|")):
                dialogue = DIALOGUE.fullmatch(command)
                if dialogue and dialogue[3].strip():
                    text = dialogue[3]
                    key = text
                    if translations and key not in translations:
                        key = "sha256:" + sha256(text.encode("utf-8")).hexdigest()
                    if key in translations:
                        visible = translations[key]
                        if not compatible(text, visible):
                            raise ValueError(f"Invalid Simplified Chinese dialogue for {script_id}")
                        pending.discard((script_id, key))
                        source_kind = "reviewed"
                    else:
                        visible = reference.get((script, index, text))
                        source_kind = "archived" if visible and compatible(text, visible) else "fallback"
                    if source_kind == "fallback":
                        visible = None
                        if PUNCTUATION_OR_COUNTDOWN.fullmatch(text):
                            visible = to_fullwidth_display(re.sub(r"\.{3,}", "……", text))
                            if visible != text:
                                source_kind = "typography"
                    if column == 0:
                        stats["dialogue"] += 1
                        stats[source_kind] += 1
                    label = None
                    if speaker_names is not None:
                        original_label = speaker_label(dialogue)
                        label = speaker_names.get(original_label) or (reference_names or {}).get(
                            (dialogue[2], original_label))
                    prefix = dialogue[1]
                    if label and compatible("", label):
                        prefix = f'{dialogue[2]},"{to_fullwidth_display(label)}","'
                        if prefix != dialogue[1] and column == 0:
                            stats["speakers"] += 1
                    command = prefix + (to_fullwidth_display(visible) if visible else text) + dialogue[4]
                elif column == 0 and not dialogue and '"' in command:
                    stats["unrecognized_quoted_commands"] += 1
                translated.append(command)
            result = "|".join(translated)
            variants.append(source if result == source else source + SEPARATOR + result)
        if all(SEPARATOR not in variant for variant in variants):
            patched.append(line)
            continue
        row["P_COMMAND_PARAM_LOCAL"] = "^".join(variants)
        stats["patched_rows"] += 1
        ending = line[len(line.rstrip("\r\n")):]
        patched.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + ending)
    if pending:
        raise ValueError(f"Battle dialogue not found: {sorted(pending)}")
    return "".join(patched), stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--reference", type=Path, help="Archived Traditional Chinese battle DAT")
    parser.add_argument("--reference-apk", type=Path, help="Global APK with the archived DAT decoding manifest")
    parser.add_argument("--speakers", type=Path, help="Local speaker catalogue. Enables speaker localization.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("Choose a different output path")
    reference, reference_names = {}, {}
    if args.reference:
        from opencc import OpenCC
        from make_zh_patch import load_manifest_cached

        manifest = load_manifest_cached(args.reference_apk, args.reference.parent) if args.reference_apk else {}
        _, blocks = read_dat_as_plains(args.reference, manifest.get("dhR7sSxt"))
        if not blocks:
            parser.error("Could not read the reference DAT. Supply --reference-apk for an encrypted archive.")
        reference, reference_names = reference_index(blocks, OpenCC("t2s").convert)
        if not reference:
            parser.error("The reference DAT contains no compatible Chinese dialogue")
    patched, stats = patch_table(args.source.read_bytes().decode("utf-8"),
                                 json.loads(args.catalog.read_text(encoding="utf-8")), reference,
                                 json.loads(args.speakers.read_text(encoding="utf-8")) if args.speakers else None,
                                 reference_names)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(patched.encode("utf-8"))
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
