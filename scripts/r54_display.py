"""Reviewed display-only amendments for the offline r54 data set."""
from __future__ import annotations

from collections import Counter
import re
from unicodedata import normalize

from build_shop_catalog import digest
from build_unit_item_zh_cn import same_format
from ffbe_cpk import to_fullwidth_display


PANEL = re.compile(r"MST_PANEL_QUEST_(NAME|DES)_(\d+)")
PANEL_COST = {
    "NAME": re.compile(r"Spend ([1-9]\d{0,8}) Lapis"),
    "DES": re.compile(r"Spend a total of ([1-9]\d{0,8}) Lapis anywhere in the game\. Every purchase counts\."),
}
PANEL_LABEL = re.compile(r"MST_PANEL_QUEST_(?:NAME|DES|MOOGLE_TEXT|SCHEDULE_NAME|SCHEDULE_DES)_\d+"
                         r"|MST_ITEM_NAME_120900186[89]")
NPC_UNITS = {
    "MST_NPC_NAME_100024800": ("MST_UNIT_NAME_100028404", "Milietta"),
    "MST_NPC_NAME_100028100": ("MST_UNIT_NAME_100030305", "Owl"),
}
DISPLAY = re.compile(
    r"MST_(?:(?:MISSION|DUNGEONS|AREA|NPC|MONSTER|MONSTER_SKILL|MONSTERDICTIONARY|STORY|STORYSUB"
    r"|LAND|TOWN|RECIPE_BOOK|BEAST|QUEST|BEASTSKILL)_NAME|CHALLENGE_(?:NAME|COND_INFO_DETAIL|REWARD_DETAIL)"
    r"|CAPTURE_INFO|(?:MONSTERDICTIONARY|MATERIA)_(?:SHORT|LONG)DESCRIPTION|BEASTSKILL_DESCRIPTION"
    r"|SEASON_EVENT_(?:ABILITY_(?:TYPE_)?(?:NAME|DESCRIPTION)|NAME|DESCRIPTION)"
    r"|EMBLEM_ITEM(?:_EXPLAIN)?|RULE_(?:COND|DESC|UNIT_DES|NAME)|QUESTSUB_(?:NAME|STORY|TARGET_PARAM|GOAL_DETAIL)"
    r"|DAILY_QUEST_DETAIL|MONSTERPARTDICTIONARY_NAME|MONSTER_PARTS_BREAK_DESCRIPTION"
    r"|MORALE_BEFORE_BATTLE_RULE|TELEPO_NAME)_\d+[A-Z]?"
    r"|MST_ARCHIVE_NAME_AWARD_(?:ARENA|COLOSSEUM|EXPLOIT|QUEST)_TROPHY_CNT"
)


def numbers(text):
    clean = re.sub(r"<[^>]*>", "", normalize("NFKC", text))
    # The four Dark Visions ranks include the month in words in English.
    clean = clean.replace("November 2024", "11 2024")
    # Compare campaign amounts in base units and the standard Chinese
    # series spelling with its English equivalent.
    clean = re.sub(r"\b(\d+) [Mm]illion\b", lambda m: str(int(m[1]) * 1000000), clean)
    clean = re.sub(r"(\d+)万", lambda m: str(int(m[1]) * 10000), clean)
    clean = clean.replace("FF零式", "FF Type-0")
    # Join only thousands groups. A list such as 1,2 must never turn into 12.
    clean = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", clean)
    return Counter(re.findall(r"\d+", clean))


def check_label(key, source, text):
    if (not isinstance(text, str) or not text.strip() or len(text.encode("utf8")) > 8192
            or any(t in text for t in ("\0", "^", "://")) or not same_format(source, text)
            or source.count("@") != text.count("@") or text.count("%") > source.count("%")
            or text != to_fullwidth_display(text)):
        raise ValueError(f"Invalid Chinese display text for {key}")


def additions(english, occupied, reviewed):
    """Only fill missing, individually reviewed r54 display fields."""
    result = {}
    for key, (expected, text) in reviewed.items():
        if not DISPLAY.fullmatch(key) or key not in english or key in occupied:
            raise ValueError("Unsupported or already translated r54 field: " + key)
        source = english[key]
        if digest(source) != expected:
            raise ValueError("Review updated r54 text: " + key)
        check_label(key, source, text)
        if numbers(source) != numbers(text):
            raise ValueError("Changed numeric data: " + key)
        result[key] = text
    return result


def canonical_actors(english, localized):
    """Use the display name players can find on the required unit's detail page."""
    out = {}
    for key, (unit, name) in NPC_UNITS.items():
        if english.get(key) != name or english.get(unit) != name or not localized.get(unit):
            raise ValueError("Review the NPC and unit pairing: " + key)
        if localized.get(key) != localized[unit]:
            check_label(key, name, localized[unit])
            out[key] = localized[unit]
    return out


def panel_labels(english, localized, reviewed):
    """r54 supplies the actual Lapis targets. Never reuse an amount from another release."""
    changes, costs, used = {}, {}, set()
    for key, source in english.items():
        if not PANEL_LABEL.fullmatch(key):
            continue
        m = PANEL.fullmatch(key)
        cost = PANEL_COST[m[1]].fullmatch(source) if m else None
        if cost:
            amount = cost[1]
            if costs.setdefault(m[2], amount) != amount:
                raise ValueError("Panel name and instruction disagree: " + key)
            number = to_fullwidth_display(amount)
            # The same title is used in an eight-glyph grid and in a
            # single-line details header. Keep the amount in one piece.
            text = (f"花{number}宝石" if m[1] == "NAME" else
                    f"在游戏中累计使用{number}宝石。每次消费都会计入进度。")
        elif key in reviewed:
            expected, text = reviewed[key]
            if expected != digest(source):
                raise ValueError("Review changed panel: " + key)
            used.add(key)
        else:
            continue
        check_label(key, source, text)
        if numbers(source) != numbers(text):
            raise ValueError("Changed panel count: " + key)
        if localized.get(key) != text:
            changes[key] = text
    if used != reviewed.keys():
        raise ValueError("Unknown panel entries: " + ", ".join(sorted(reviewed.keys() - used)))
    for suffix in costs:
        if any(not PANEL_COST[kind].fullmatch(english.get(f"MST_PANEL_QUEST_{kind}_{suffix}", ""))
               for kind in PANEL_COST):
            raise ValueError("Missing paired Lapis objective: " + suffix)
    return changes
