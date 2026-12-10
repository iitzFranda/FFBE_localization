"""Add unambiguous common challenge titles from the mainland client."""
from __future__ import annotations

import argparse
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import re
import zipfile

from build_cn_archive_zh_cn import cn_table, match_text, record_names
from build_cn_monster_text import BATTLE_PREFIX
from build_cn_quest_names import build_names as build_quest_names, unique_rows
from ffbe_cpk import to_fullwidth_display
from ffbe_utils import load_manifest_cache_from_paths


EXACT_CONDITIONS = {
    "Use an item": "0",
    "No items": "1",
    "No items used": "1",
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
# Whole labels from F_TEXT_CHALLENGE_NAME, checked against the mainland
# F_CHALLENGE_MST rules. Recovery is a skill type, separate from magic color.
MAGIC_RESTRICTIONS = {
    "No recovery magic": ("12:3", "不使用「恢复魔法」"),
    "No white magic": ("14:1", "不使用「白魔法」"),
    "No black magic": ("14:2", "不使用「黑魔法」"),
    "No green magic": ("14:3", "不使用「绿魔法」"),
}
ELEMENTS = (
    ("fire", "FIRE"), ("ice", "ICE"), ("lightning", "THUNDER"), ("water", "WATER"),
    ("wind", "WIND"), ("earth", "EARTH"), ("light", "LIGHT"), ("dark", "DARK"),
)
ELEMENT_CONDITION = "CHALLENGE_COND_26"
ELEMENT_COUNT_CONDITION = "CHALLENGE_COND_59"
ELEMENT_LABEL_PREFIX = "SUMMON_BEAST_BOARD_RESIST_ELEMENT_"
NAMED_MAGIC_CONDITION = "CHALLENGE_COND_7"
MAGIC_NAME_PREFIX = "MST_MAGIC_NAME_"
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
FINISH_METHODS = {
    "4": "item", "15": "magic", "18": "a limit burst", "23": "ability", "32": "an esper",
}
FINISH_CONDITION = re.compile(r"([0-9]+):[0-9]+:([0-9]+):1")
PARTY_SIZE_CONDITION = re.compile(r"(34|35):([0-9]+)")
PARTY_SIZE_RULES = {"34": ("or more", 1, "以上"), "35": ("or less", 0, "以下")}
PARTY_UNIT_CONDITION = re.compile(r"36:([0-9]+)")
PARTY_UNIT_COMPANION_TITLES = (
    "{unit} in party (companion included)",
    "assemble {unit} (include companion)",
    "assemble {unit} (including companions)",
    "include {unit} in the party (including companions)",
    "include {unit} in your party (including companions)",
    "form a party with {unit} (including companion)",
)
UNIT_NAME_PREFIX = "MST_UNIT_NAME_"
MONSTER_KEY = re.compile(rf"{BATTLE_PREFIX}[0-9]+")
WAVE_LIMIT = "CHALLENGE_COND_75"
WAVE_CONDITION = re.compile(r"75:([1-9][0-9]*):([1-9][0-9]*)")
TITLE_PREFIX = "MST_CHALLENGE_NAME_"
CHALLENGE_ID = "V36ygRYs"
CHALLENGE_CONDITION = "Pzn5h0Ga"
CHALLENGE_MASTER_TOKEN = "GL9t6cMF"
CHALLENGE_NAME_TOKEN = "4bQbA2FH"
TITLE_KEY = re.compile(rf"{TITLE_PREFIX}[0-9]+")


def ndjson(path: Path):
    with path.open(encoding="utf-8") as source:
        yield from map(json.loads, source)


def untranslated_titles(names: Path, existing: dict[str, str]) -> dict[str, set[str]]:
    titles = defaultdict(set)
    for row in ndjson(names):
        key, values = row["key"], row["v"]
        if TITLE_KEY.fullmatch(key) and key not in existing and values and values[0]:
            titles[key].add(values[0])
    return titles


def read_official_labels(cn_apk: Path, wanted: set[str]) -> dict[str, str]:
    original_labels = defaultdict(set)
    with zipfile.ZipFile(cn_apk) as apk:
        source = apk.read("assets/cpk/Localized_Texts/text_Text_En.csv").decode("utf-8-sig")
    for line in source.splitlines():
        fields = line.split("^")
        if len(fields) > 2 and fields[0] in wanted and fields[2]:
            original_labels[fields[0]].add(fields[2])
    if any(len(original_labels[key]) != 1 for key in wanted):
        raise ValueError("The mainland APK has missing or ambiguous common challenge labels")
    return {key: next(iter(values)) for key, values in original_labels.items()}


def element_attack_title(labels: dict[str, str], key: str) -> str:
    slot = "属性攻击(指定属性)"
    template = labels[ELEMENT_CONDITION]
    resistance = labels[ELEMENT_LABEL_PREFIX + key]
    if template.count(slot) != 1 or not resistance.endswith("属性耐性"):
        raise ValueError(f"Unexpected mainland elemental challenge label: {key}")
    return template.replace(slot, resistance.removesuffix("耐性") + "攻击")


def build_catalog(cn_apk: Path, master: Path, names: Path) -> dict[str, str]:
    codes = {*EXACT_CONDITIONS.values(), *COUNT_RULES, "13"}
    wanted = {f"CHALLENGE_COND_{condition}" for condition in codes}
    wanted |= {ELEMENT_CONDITION, *(ELEMENT_LABEL_PREFIX + key for _, key in ELEMENTS)}
    wanted |= {f"UNIT_SORT_MAGIC_LV_{kind.upper()}" for kind in MAGIC_KINDS}
    labels = read_official_labels(cn_apk, wanted)
    rules = {english: (condition, labels[f"CHALLENGE_COND_{condition}"])
             for english, condition in EXACT_CONDITIONS.items()}
    rules.update(MAGIC_RESTRICTIONS)
    for element_id, (english, key) in enumerate(ELEMENTS, start=1):
        title = element_attack_title(labels, key)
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
        if code == "73":
            rules[f"Clear within {count} turns total"] = (condition, title)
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


def build_attack_catalog(cn_apk: Path, master: Path, names: Path, magic_names: Path | None,
                         existing: dict[str, str]) -> dict[str, str]:
    wanted = {ELEMENT_CONDITION, ELEMENT_COUNT_CONDITION, *(ELEMENT_LABEL_PREFIX + key for _, key in ELEMENTS)}
    if magic_names:
        wanted.add(NAMED_MAGIC_CONDITION)
    labels = read_official_labels(cn_apk, wanted)
    if labels[ELEMENT_COUNT_CONDITION] != "属性指定攻击使用次数(以上)":
        raise ValueError("Unexpected mainland elemental count label")
    spells = record_names([magic_names.read_text(encoding="utf-8-sig")], 1,
                          re.compile(rf"{MAGIC_NAME_PREFIX}[0-9]+")) if magic_names else {}
    magic_slot = "魔法(指定身份编号)"
    if magic_names and labels[NAMED_MAGIC_CONDITION].count(magic_slot) != 1:
        raise ValueError("Unexpected mainland named magic label")
    element_titles = {str(i): (english, element_attack_title(labels, key))
                      for i, (english, key) in enumerate(ELEMENTS, start=1)}
    conditions = unique_rows([master.read_text(encoding="utf-8")], (CHALLENGE_ID, CHALLENGE_CONDITION))
    result = {}
    for key, values in untranslated_titles(names, existing).items():
        rule = conditions.get(key.removeprefix(TITLE_PREFIX))
        if rule is None or len(values) != 1:
            continue
        english = next(iter(values))
        fields = rule[0].split(":")
        if len(fields) == 2 and fields[0] == "7":
            spell_key = MAGIC_NAME_PREFIX + fields[1]
            originals = spells.get(spell_key, ())
            translation = existing.get(spell_key)
            if len(originals) == 1 and translation and english.casefold() == f"Use {next(iter(originals))}".casefold():
                result[key] = to_fullwidth_display(labels[NAMED_MAGIC_CONDITION].replace(magic_slot, translation))
        elif len(fields) == 2 and fields[0] == "26" and fields[1] in element_titles:
            element, title = element_titles[fields[1]]
            if english in {f"Deal {element} damage", f"Deal {element} damage to enemies"}:
                result[key] = to_fullwidth_display(title)
        elif (len(fields) == 3 and fields[0] == "59" and fields[1] in element_titles
              and re.fullmatch(r"[0-9]+", fields[2])):
            element, title = element_titles[fields[1]]
            count = int(fields[2]) + 1
            if english == f"Deal {element} damage {count} times or more to an enemy":
                result[key] = to_fullwidth_display(f"{title}({count}次以上)")
    return result


def build_party_size_catalog(cn_apk: Path, master: Path, names: Path,
                             existing: dict[str, str]) -> dict[str, str]:
    labels = read_official_labels(cn_apk, {f"CHALLENGE_COND_{code}" for code in PARTY_SIZE_RULES})
    conditions = unique_rows([master.read_text(encoding="utf-8")], (CHALLENGE_ID, CHALLENGE_CONDITION))
    result = {}
    for key, values in untranslated_titles(names, existing).items():
        rule = conditions.get(key.removeprefix(TITLE_PREFIX))
        if rule is None or len(values) != 1:
            continue
        condition = PARTY_SIZE_CONDITION.fullmatch(rule[0])
        if condition is None:
            continue
        code, argument = condition.groups()
        comparison, offset, bound = PARTY_SIZE_RULES[code]
        count = int(argument) + offset
        caption = f"Party of {count} {comparison}"
        if values == {caption}:
            companion = ""
        elif values == {f"{caption} (Companion included)"}:
            companion = "，含同行者"
        else:
            continue
        template = labels[f"CHALLENGE_COND_{code}"]
        if template.count(f"({bound})") != 1:
            raise ValueError(f"Unexpected mainland party size label: {code}")
        result[key] = to_fullwidth_display(template.replace(f"({bound})", f"({count}人{bound}{companion})"))
    return result


def build_party_unit_catalog(cn_apk: Path, master: Path, names: Path, unit_names: Path,
                             existing: dict[str, str]) -> dict[str, str]:
    template = read_official_labels(cn_apk, {"CHALLENGE_COND_36"})["CHALLENGE_COND_36"]
    slot = "(指定系列)"
    if template.count(slot) != 1:
        raise ValueError("Unexpected mainland party unit label")
    originals = record_names([unit_names.read_text(encoding="utf-8-sig")], 1,
                             re.compile(rf"{UNIT_NAME_PREFIX}[0-9]+"))
    conditions = unique_rows([master.read_text(encoding="utf-8")], (CHALLENGE_ID, CHALLENGE_CONDITION))
    result = {}
    for key, values in untranslated_titles(names, existing).items():
        rule = conditions.get(key.removeprefix(TITLE_PREFIX))
        if rule is None or len(values) != 1:
            continue
        condition = PARTY_UNIT_CONDITION.fullmatch(rule[0])
        if condition is None:
            continue
        unit_key = UNIT_NAME_PREFIX + condition[1]
        english_names = originals.get(unit_key, ())
        translation = existing.get(unit_key)
        if len(english_names) != 1 or not translation:
            continue
        unit = next(iter(english_names)).casefold()
        english = next(iter(values)).casefold()
        if english == f"{unit} in party":
            companion = ""
        elif english in {form.format(unit=unit) for form in PARTY_UNIT_COMPANION_TITLES}:
            companion = "，含同行者"
        else:
            continue
        result[key] = to_fullwidth_display(template.replace(slot, f"({translation}{companion})"))
    return result


def build_finish_catalog(cn_apk: Path, master: Path, names: Path, monster_names: Path,
                         existing: dict[str, str]) -> dict[str, str]:
    labels = read_official_labels(cn_apk, {f"CHALLENGE_COND_{code}" for code in FINISH_METHODS})
    names_by_enemy = record_names([monster_names.read_text(encoding="utf-8-sig")], 1, MONSTER_KEY)
    conditions, titles = defaultdict(set), defaultdict(set)
    for row in ndjson(master):
        conditions[str(row[CHALLENGE_ID])].add(str(row[CHALLENGE_CONDITION]))
    for row in ndjson(names):
        key, values = row["key"], row["v"]
        if TITLE_KEY.fullmatch(key) and key not in existing and values and values[0]:
            titles[key].add(values[0].casefold())

    result = {}
    for key, english in titles.items():
        rules = conditions[key.removeprefix(TITLE_PREFIX)]
        if len(english) != 1 or len(rules) != 1:
            continue
        condition = FINISH_CONDITION.fullmatch(next(iter(rules)))
        if condition is None or condition[1] not in FINISH_METHODS:
            continue
        code, enemy_id = condition.groups()
        enemy_key = BATTLE_PREFIX + enemy_id
        originals = names_by_enemy.get(enemy_key, ())
        translation = existing.get(enemy_key)
        if len(originals) != 1 or not translation:
            continue
        enemy = next(iter(originals)).casefold()
        method = FINISH_METHODS[code]
        candidates = {f"defeat {article}{enemy} with {method}" for article in ("", "a ", "an ", "the ")}
        if next(iter(english)) in candidates:
            result[key] = to_fullwidth_display(labels[f"CHALLENGE_COND_{code}"] + translation)
    return result


def build_wave_catalog(cn_apk: Path, master: Path, names: Path, mission_master: Path,
                       existing: dict[str, str]) -> dict[str, str]:
    template = read_official_labels(cn_apk, {WAVE_LIMIT})[WAVE_LIMIT]
    if template != "指定WAVE回合数(以下)":
        raise ValueError("Unexpected mainland wave-turn challenge label")
    stages = unique_rows([mission_master.read_text(encoding="utf-8-sig")], ("qo3PECw6", "8xi6Xvyk"))
    rows = unique_rows([master.read_text(encoding="utf-8")], (CHALLENGE_ID, "qo3PECw6", CHALLENGE_CONDITION))
    result = {}
    for key, english in untranslated_titles(names, existing).items():
        row = rows.get(key.removeprefix(TITLE_PREFIX))
        if row is None or len(english) != 1:
            continue
        mission, rule = row
        condition = WAVE_CONDITION.fullmatch(rule)
        if condition is None:
            continue
        wave, turns = condition.groups()
        if stages.get(mission) != (wave,):
            continue
        if english == {f"Clear the last battle within {turns} turns"}:
            target = "最后一场战斗"
        elif wave == "1" and english == {f"Clear within {turns} turns"}:
            target = "战斗"
        else:
            continue
        title = template.replace("指定WAVE", target).replace("(以下)", f"({turns}以下)")
        result[key] = to_fullwidth_display(title)
    return result


def build_official_catalog(cn_apk: Path, base: Path, master: Path, names: Path, manifest: dict) -> dict[str, str]:
    with zipfile.ZipFile(cn_apk) as apk, zipfile.ZipFile(BytesIO(apk.read("assets/adx/mstdata.zip"))) as data:
        quest_names = build_quest_names(data, base, manifest)
        cn_rows = unique_rows(cn_table(data, CHALLENGE_MASTER_TOKEN, manifest[CHALLENGE_MASTER_TOKEN]),
                              ("jCEDPXEKn4", "aJXBQ5g6xK", "kQq0rB23JT", "ePMk6QdFTn"))
        cn_titles = record_names(cn_table(data, CHALLENGE_NAME_TOKEN, manifest[CHALLENGE_NAME_TOKEN]),
                                 2, TITLE_KEY)

    # Challenge ID followed by stage ID, slot and the complete rule.
    en_rows = unique_rows([master.read_text(encoding="utf-8")],
                          (CHALLENGE_ID, "qo3PECw6", "Z0EN6jSh", CHALLENGE_CONDITION))
    en_titles = defaultdict(set)
    for row in ndjson(names):
        if TITLE_KEY.fullmatch(row["key"]) and row["v"] and row["v"][0]:
            en_titles[row["key"]].add(row["v"][0])
    ids = {key for key, identity in en_rows.items()
           if f"MST_MISSION_NAME_{identity[0]}" in quest_names and cn_rows.get(key) == identity}
    return {key: text for key, text in match_text(en_titles, cn_titles).items()
            if key.removeprefix(TITLE_PREFIX) in ids}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--master", type=Path, required=True, help="r39 F_CHALLENGE_MST.ndjson")
    parser.add_argument("--names", type=Path, required=True, help="r39 F_TEXT_CHALLENGE_NAME.ndjson")
    parser.add_argument("--manifest", type=Path, help="Local manifest_cache.json")
    parser.add_argument("--quest-base", type=Path, help="Installed quest master and English DAT directory")
    parser.add_argument("--monster-names", type=Path, help="Decoded r39 F_TEXT_MONSTER_NAME DAT for target checks")
    parser.add_argument("--magic-names", type=Path, help="Decoded r39 F_TEXT_MAGIC_NAME DAT for named spell checks")
    parser.add_argument("--unit-names", type=Path, help="Decoded r39 F_TEXT_UNITS_NAME DAT for party unit checks")
    parser.add_argument("--mission-master", type=Path, help="Decoded r39 F_MISSION_MST DAT for wave counts")
    parser.add_argument("--mst-text", type=Path, required=True, help="Existing preview master text catalog")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.manifest is None) != (args.quest_base is None):
        parser.error("--manifest and --quest-base must be supplied together")
    base = json.loads(args.mst_text.read_text(encoding="utf-8"))
    challenges = build_catalog(args.cn_apk, args.master, args.names)
    if not challenges:
        parser.error("No unambiguous common challenge titles were found")
    conflicts = {key for key in challenges.keys() & base.keys() if challenges[key] != base[key]}
    if conflicts:
        parser.error(f"Conflicting master text for {len(conflicts)} challenge keys")
    catalog = base | challenges
    if args.quest_base:
        official = build_official_catalog(args.cn_apk, args.quest_base, args.master, args.names,
                                          load_manifest_cache_from_paths(args.manifest))
        if not official:
            parser.error("No official challenge titles matched both versions")
        added = len(official.keys() - catalog.keys())
        catalog = official | catalog
        print(f"{added} additional official challenge titles")
    if args.monster_names:
        finish = build_finish_catalog(args.cn_apk, args.master, args.names, args.monster_names, catalog)
        catalog.update(finish)
        print(f"{len(finish)} matched enemy-specific finishing conditions")
    if args.mission_master:
        waves = build_wave_catalog(args.cn_apk, args.master, args.names, args.mission_master, catalog)
        catalog.update(waves)
        print(f"{len(waves)} verified wave-turn challenges")
    attacks = build_attack_catalog(args.cn_apk, args.master, args.names, args.magic_names, catalog)
    catalog.update(attacks)
    print(f"{len(attacks)} additional elemental and named-magic challenges")
    size_limits = build_party_size_catalog(args.cn_apk, args.master, args.names, catalog)
    catalog.update(size_limits)
    print(f"{len(size_limits)} matched party size challenges")
    if args.unit_names:
        party_units = build_party_unit_catalog(args.cn_apk, args.master, args.names, args.unit_names, catalog)
        catalog.update(party_units)
        print(f"{len(party_units)} matched named party unit challenges")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalog, ensure_ascii=False, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(f"{len(challenges)} matched common challenge titles")


if __name__ == "__main__":
    main()
