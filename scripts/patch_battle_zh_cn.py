"""Build a bilingual battle text table from an r39 localized text DAT."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from ffbe_cpk import to_fullwidth_display


SEPARATOR = "~ZH_CN~"
DIALOGUE = re.compile(r'(\d+,"[^"]*",")(.*)(")')


def patch_table(original: str, catalog: dict[str, dict[str, str]]) -> tuple[str, int]:
    pending = {(script_id, text) for script_id, entries in catalog.items() for text in entries}
    patched = []
    for line in original.splitlines(keepends=True):
        if not line.startswith("{"):
            patched.append(line)
            continue
        row = json.loads(line)
        script_id = row.get("P_BATTLE_SCRIPT_INFO")
        translations = catalog.get(script_id)
        if not translations:
            patched.append(line)
            continue
        contents = row["P_COMMAND_PARAM_LOCAL"]
        if SEPARATOR in contents:
            raise ValueError(f"Battle script {script_id} already has a Simplified Chinese variant")
        variants = []
        for source in contents.split("^"):
            translated = []
            for command in source.split("|"):
                dialogue = DIALOGUE.fullmatch(command)
                if dialogue and dialogue[2] in translations:
                    visible = translations[dialogue[2]]
                    if not visible or any(char in visible for char in '\r\n^|"'):
                        raise ValueError(f"Invalid Simplified Chinese dialogue for {script_id}")
                    original_tags = re.findall(r"<[^>]+>", dialogue[2])
                    if re.findall(r"<[^>]+>", visible) != original_tags:
                        raise ValueError(f"Changed battle dialogue control tags for {script_id}")
                    pending.discard((script_id, dialogue[2]))
                    command = dialogue[1] + to_fullwidth_display(visible) + dialogue[3]
                translated.append(command)
            result = "|".join(translated)
            variants.append(source if result == source else source + SEPARATOR + result)
        if all(SEPARATOR not in variant for variant in variants):
            patched.append(line)
            continue
        row["P_COMMAND_PARAM_LOCAL"] = "^".join(variants)
        ending = line[len(line.rstrip("\r\n")):]
        patched.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + ending)
    if pending:
        raise ValueError(f"Battle dialogue not found: {sorted(pending)}")
    return "".join(patched), sum(map(len, catalog.values()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("Choose a different output path")
    patched, count = patch_table(args.source.read_bytes().decode("utf-8"),
                                 json.loads(args.catalog.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(patched.encode("utf-8"))
    print(f"Patched {count} battle dialogue lines")


if __name__ == "__main__":
    main()
