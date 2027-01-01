"""Build the navigation layer with reviewed area, dungeon and mission labels."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

from build_shop_catalog import digest, load
from extend_unit_catalog import english_index
from r54_catalog_terms import shared_labels
from r54_display import check_label, numbers, simplified_prose

LOCALE = Path(__file__).resolve().parents[1] / "locales/zh-CN"
TABLES = {
    "AREA": ("AREA", "uv60hgDW", "r54/content-r49.zip",
             "fd047c9eb54445b7a10878415d951bc36da86d1269a695a2d5a825d10ef8462b"),
    "DUNGEONS": ("DUNGEON", "U9iHsau3", "r54/content-r53.zip",
                 "f2e1eca6045dea26335e2bc36ac82b223eef8c12e349006d2949fa95f3a281ec"),
    "MISSION": ("MISSION", "qo3PECw6", "r54/content-r53.zip",
                "6c763574f5113826978c7d55d845f75c5e88941decf03728609bab2e3e03c67b"),
}
ROUTE = re.compile(r"MST_(AREA|DUNGEONS|MISSION)_NAME_([0-9]+)")
CHAPTER = re.compile(r"(パラデイア|狭間の世界|リヴォーニア)編([0-9]+)章(前編|中編|後編)?")
CHAPTER_WORLD = {"パラデイア": "帕拉迪亚", "狭間の世界": "异界篇", "リヴォーニア": "利波尼亚篇"}
CHAPTER_PART = {None: "", "前編": "前篇", "中編": "中篇", "後編": "后篇"}


def installed_titles(bundle):
    values = {}
    with ZipFile(bundle) as archive:
        for field, (name, key, package, expected) in TABLES.items():
            with archive.open(package) as payload, ZipFile(payload) as source:
                data = source.read(f"static/mst_decoded/F_{name}_MST.ndjson")
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("Review the updated r54 reference table: " + name)
            for line in data.splitlines():
                row = json.loads(line)
                label = "MST_" + field + "_NAME_" + row[key]
                if values.setdefault(label, row["G4L0YIB2"]) != row["G4L0YIB2"]:
                    # Unrelated debug/event IDs can occur in more than one group.
                    values[label] = None
    return values


def chapters(installed, english):
    """The replay menu orders parts by story, even where generated English repeats an index."""
    output = {}
    for index in range(60012, 60069):
        key = "MST_DUNGEONS_NAME_" + str(index)
        match = CHAPTER.fullmatch(installed.get(key) or "")
        if not match or not english.get(key):
            raise ValueError("Review missing chapter: " + key)
        world, chapter, part = match.groups()
        number = int(chapter)
        if not 1 <= number <= 12:
            raise ValueError("Review chapter index: " + key)
        if world == "パラデイア":
            if number > 10:
                raise ValueError("Review Paladia chapter: " + key)
            # Keep the terminology of the preceding chapters on the same page.
            title = "一二三四五六七八九十"[number - 1]
        else:
            title = "".join(chr(0xFF10 + int(ch)) for ch in chapter)
        output[key] = f"{CHAPTER_WORLD[world]} 第{title}章{CHAPTER_PART[part]}"
    if len(set(output.values())) != len(output):
        raise ValueError("Two replay chapters have identical labels")
    return output


def route_labels(english, installed, existing, data):
    result = {}
    for key, (signature, text) in data.items():
        if not ROUTE.fullmatch(key) or key in existing or digest(english.get(key, "")) != signature:
            raise ValueError("Unknown, stale or already translated route: " + key)
        original = english[key]
        check_label(key, original, text)
        if len(text.encode("utf8")) > 1024:
            raise ValueError("Long navigation label: " + key)
        # Some local fallback titles incorrectly repeat a number or use a
        # different index. Only accept counts supported by a pinned source.
        if numbers(text) != numbers(original):
            source = installed.get(key)
            if not source or numbers(text) != numbers(source):
                raise ValueError(f"Unverified route number: {key} {original!r} -> {text!r}")
        result[key] = text
    return result


def build(args):
    navigation = load(args.navigation)
    paralysis = "SUMMON_BEAST_BOARD_RESIST_BAD_STATE_PARALYSIS"
    if paralysis in navigation:
        navigation[paralysis] = simplified_prose(navigation[paralysis])
    rates = "GACHA_DETAIL"
    navigation.update(shared_labels({rates: "Drop Rates"}, navigation,
                                    {rates: load(LOCALE / "r54-shared-ui.json")[rates]}))
    master = load(args.master)
    paths = installed_titles(args.bundle)
    text = english_index((args.packs / "mst_text.bin").read_bytes(), include=lambda k: bool(ROUTE.fullmatch(k)))
    replay = chapters(paths, text)
    if replay.keys() & master.keys():
        raise ValueError("Unexpected replay key in the master catalogue")
    edits = {k: name for k, name in replay.items()
             if navigation.get(k, "").replace(" ", "") != name.replace(" ", "")}
    counts = Counter()
    direct = load(LOCALE / "navigation.json")
    for key in ("All Events", "Other Events"):
        check_label(key, key, direct[key])
        if key in master or navigation.get(key, direct[key]) != direct[key]:
            raise ValueError("Conflicting filter name: " + key)
        navigation[key] = direct[key]
    for entry in ("r54-areas", "r54-dungeons", "r54-missions"):
        changes = route_labels(text, paths, master.keys() | navigation.keys() | replay.keys() | edits.keys(),
                               load(LOCALE / (entry + ".json")))
        edits.update(changes)
        counts[entry] = len(changes)
        counts["verified_against_stage_number"] += sum(
            numbers(text[key]) != numbers(title) for key, title in changes.items())
    counts["replay_additions"] = len(replay.keys() - navigation.keys())
    counts["replay_corrections"] = len(navigation.keys() & edits.keys())
    counts["additions"] = len(edits.keys() - navigation.keys())
    counts["total"] = len(navigation.keys() | edits.keys())
    if args.output.resolve() in (args.navigation.resolve(), args.master.resolve(), args.bundle.resolve()):
        raise ValueError("Keep the existing navigation, master and import files")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(navigation | edits, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                           encoding="utf8")
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("packs", "bundle", "master", "navigation", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    print(json.dumps(build(parser.parse_args()), sort_keys=True))
