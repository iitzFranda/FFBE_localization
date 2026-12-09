"""Add unambiguous common challenge titles from the mainland client."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import zipfile

from ffbe_cpk import to_fullwidth_display


EXACT_CONDITIONS = {
    "Use an item": "0",
    "No items": "1",
    "Use magic": "5",
    "No magic": "6",
    "Use a limit burst": "16",
    "No limit bursts": "17",
    "Evoke an esper": "28",
    "No espers": "29",
    "Clear without an ally being KO'd": "33",
    "No KOs": "33",
    "No continues": "38",
    "Complete the quest": "68",
}
ELEMENTS = (
    ("fire", "FIRE"), ("ice", "ICE"), ("lightning", "THUNDER"), ("water", "WATER"),
    ("wind", "WIND"), ("earth", "EARTH"), ("light", "LIGHT"), ("dark", "DARK"),
)
ELEMENT_CONDITION = "CHALLENGE_COND_26"
ELEMENT_LABEL_PREFIX = "SUMMON_BEAST_BOARD_RESIST_ELEMENT_"
MAGIC_KINDS = ("white", "black", "green", "blue")
# Minimum-use predicates store an exclusive lower bound. Maximums and total
# turn limits store the displayed inclusive bound.
COUNT_RULES = {
    "39": ("Use {count} or more items", 1, "以上"),
    "40": ("Use no more than {count} items", 0, "以下"),
    "41": ("Use magic {count} or more times", 1, "以上"),
    "42": ("Use magic no more than {count} times", 0, "以下"),
    "45": ("Evoke an esper {count} times or more", 1, "以上"),
    "46": ("Evoke an esper no more than {count} times", 0, "以下"),
    "49": ("Use {count} or more limit bursts", 1, "以上"),
    "50": ("Use no more than {count} limit bursts", 0, "以下"),
    "73": ("Clear within {count} turns", 0, "以下"),
}
TITLE_PREFIX = "MST_CHALLENGE_NAME_"
CHALLENGE_ID = "V36ygRYs"
CHALLENGE_CONDITION = "Pzn5h0Ga"


def ndjson(path: Path):
    with path.open(encoding="utf-8") as source:
        yield from map(json.loads, source)


def build_catalog(cn_apk: Path, master: Path, names: Path) -> dict[str, str]:
    codes = {*EXACT_CONDITIONS.values(), *COUNT_RULES, "13"}
    wanted = {f"CHALLENGE_COND_{condition}" for condition in codes}
    wanted |= {ELEMENT_CONDITION, *(ELEMENT_LABEL_PREFIX + key for _, key in ELEMENTS)}
    wanted |= {f"UNIT_SORT_MAGIC_LV_{kind.upper()}" for kind in MAGIC_KINDS}
    original_labels = defaultdict(set)
    with zipfile.ZipFile(cn_apk) as apk:
        source = apk.read("assets/cpk/Localized_Texts/text_Text_En.csv").decode("utf-8-sig")
    for line in source.splitlines():
        fields = line.split("^")
        if len(fields) > 2 and fields[0] in wanted and fields[2]:
            original_labels[fields[0]].add(fields[2])
    if any(len(original_labels[key]) != 1 for key in wanted):
        raise ValueError("The mainland APK has missing or ambiguous common challenge labels")
    labels = {key: next(iter(values)) for key, values in original_labels.items()}
    rules = {english: (condition, labels[f"CHALLENGE_COND_{condition}"])
             for english, condition in EXACT_CONDITIONS.items()}
    element_slot = "属性攻击(指定属性)"
    template = labels[ELEMENT_CONDITION]
    if template.count(element_slot) != 1:
        raise ValueError("Unexpected mainland elemental challenge label")
    for element_id, (english, key) in enumerate(ELEMENTS, start=1):
        resistance = labels[ELEMENT_LABEL_PREFIX + key]
        if not resistance.endswith("属性耐性"):
            raise ValueError(f"Unexpected mainland element label: {key}")
        title = template.replace(element_slot, resistance.removesuffix("耐性") + "攻击")
        rules[f"Deal {english} damage to an enemy"] = (f"26:{element_id}", title)
    magic_slot = "魔法(指定种类)"
    template = labels["CHALLENGE_COND_13"]
    if template.count(magic_slot) != 1:
        raise ValueError("Unexpected mainland magic-kind challenge label")
    for kind_id, kind in enumerate(MAGIC_KINDS, start=1):
        level_label = labels[f"UNIT_SORT_MAGIC_LV_{kind.upper()}"]
        if not level_label.endswith("魔法等级"):
            raise ValueError(f"Unexpected mainland magic-kind label: {kind}")
        rules[f"Use {kind} magic"] = (f"13:{kind_id}", template.replace(magic_slot, level_label.removesuffix("等级")))

    conditions, titles = defaultdict(set), defaultdict(set)
    for row in ndjson(master):
        conditions[str(row[CHALLENGE_ID])].add(str(row[CHALLENGE_CONDITION]))
    for values in conditions.values():
        if len(values) != 1:
            continue
        condition = next(iter(values))
        code, _, argument = condition.partition(":")
        if code not in COUNT_RULES or not (argument.isascii() and argument.isdecimal()):
            continue
        english, offset, bound = COUNT_RULES[code]
        count = int(argument) + offset
        template = labels[f"CHALLENGE_COND_{code}"]
        if template.count(f"({bound})") != 1:
            raise ValueError(f"Unexpected mainland count challenge label: {code}")
        title = template.replace(f"({bound})", f"({count}{bound})")
        rules[english.format(count=count)] = (condition, title)
    for row in ndjson(names):
        key, values = row["key"], row["v"]
        if key.startswith(TITLE_PREFIX) and values:
            titles[key].add(values[0])
    catalog = {}
    for key, english in titles.items():
        if len(english) != 1:
            continue
        rule = rules.get(next(iter(english)))
        if rule is not None:
            condition, title = rule
            if conditions[key.removeprefix(TITLE_PREFIX)] == {condition}:
                catalog[key] = to_fullwidth_display(title)
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--master", type=Path, required=True, help="r39 F_CHALLENGE_MST.ndjson")
    parser.add_argument("--names", type=Path, required=True, help="r39 F_TEXT_CHALLENGE_NAME.ndjson")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing preview master text catalog")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = json.loads(args.mst_text.read_text(encoding="utf-8"))
    challenges = build_catalog(args.cn_apk, args.master, args.names)
    if not challenges:
        parser.error("No unambiguous common challenge titles were found")
    conflicts = {key for key in challenges.keys() & base.keys() if challenges[key] != base[key]}
    if conflicts:
        parser.error(f"Conflicting master text for {len(conflicts)} challenge keys")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(base | challenges, ensure_ascii=False, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(f"{len(challenges)} matched common challenge titles")


if __name__ == "__main__":
    main()
