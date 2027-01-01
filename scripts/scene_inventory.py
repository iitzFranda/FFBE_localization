"""Inspect r54 script coverage by actual directory, independent of patch sizes."""
from __future__ import annotations

from collections import Counter, defaultdict
import re


CONTROL = re.compile(r"<[^<>]*>")
LATIN = re.compile("[a-zA-Z]")
WIDE_LATIN = re.compile("[Ａ-Ｚａ-ｚ]{3,}")
TEST = re.compile(r"(?:test\d*|dummy|placeholder|debug|xxx|none|null|n/a|tbd|not used|aaaa|a|stop)", re.I)
TITLE = {"FINAL FANTASY", "BRAVE EXVIUS"}
LAYOUT_CHECKS = {
    "210833": "Maximum character count per line check",
    "210834": "Maximum line count check",
    "210836": "Auto-advance check",
    "210837": "Automatic advancement and next-page check",
    "210838": "Movie scheduled to play<br>(Currently hidden due to an error)",
}


def layout_check(path, key, en):
    # Keep the width, timing, and placeholder media probes in their original form.
    if path != "common_lang/sd/event3/digest/Ver0_650010101.cpk":
        return False
    return key in LAYOUT_CHECKS and en.startswith(LAYOUT_CHECKS[key])


def inventory(cache, choices, *, packed_maps=None):
    packed_maps = packed_maps or {}
    groups = defaultdict(Counter)
    occurrences = defaultdict(set)
    packs = defaultdict(set)
    for section in ("installed", "earlier"):
        for path, tables in cache[section].items():
            _, _, family, area, _ = path.split("/")
            label = family + "/" + ("numbered" if area.isdecimal() else area)
            for name, lines in tables.items():
                kind = "speaker" if name.endswith("_teller_sg.txt") else "text"
                dest = (label, kind)
                count = groups[dest]
                packs[dest].add(path)
                for key, row in lines.items():
                    fields = row.split("^")
                    en = fields[1]
                    printable = CONTROL.sub("", en).strip()
                    if not LATIN.search(printable):
                        count["other_input"] += 1
                        continue
                    if TEST.fullmatch(printable) or layout_check(path, key, en):
                        count["internal"] += 1
                        continue
                    if printable in TITLE:
                        count["brand"] += 1
                        continue
                    text = choices.get(row, fields[9] if len(fields) == 10 else "")
                    if name == "map_text_sg.txt" and key in packed_maps.get(path, {}):
                        if text and text != packed_maps[path][key]:
                            raise ValueError(f"Conflicting puzzle labels at {path}:{key}")
                        text = packed_maps[path][key]
                        count["packed_puzzle"] += 1
                    count["positions"] += 1
                    occurrences[dest].add(row)
                    if not text or text == en:
                        count["fallback"] += 1
                        # Retain scene labels (including OP, ED and map codes)
                        # in the fallback total, but expose their separate count.
                        if name == "map_text_sg.txt" and re.fullmatch(r"120\d{3}", key):
                            count["map_label_fallback"] += 1
                    else:
                        count["localized"] += 1
                        display = CONTROL.sub("", text).strip()
                        if LATIN.search(display) or WIDE_LATIN.search(display):
                            count["latin_review"] += 1
    return {label: {kind: dict(groups[label, kind], distinct=len(occurrences[label, kind]),
                               packs=len(packs[label, kind])) for kind in ("text", "speaker")}
            for label in sorted({label for label, _ in groups})}


def check_numbered(report):
    for family in ("event", "event2", "event3", "event4", "event5"):
        rows = report[family + "/numbered"]
        for field in ("text", "speaker"):
            info = rows[field]
            if not info.get("localized") or info.get("fallback"):
                raise ValueError(f"Missing translations in {family} {field}")


def check_story_events(report):
    """Require complete r54 story-event and recap display inputs, including names."""
    for label, rows in report.items():
        if not re.fullmatch(r"(?:event[2-5]?/SPR\d+|(?:event3|map)/digest)", label):
            continue
        for kind in ("text", "speaker"):
            if rows[kind].get("fallback"):
                raise ValueError(f"Missing translations in {label} {kind}")
