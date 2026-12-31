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


def numbers(text):
    clean = re.sub(r"<[^>]*>", "", normalize("NFKC", text))
    # Join only thousands groups. A list such as 1,2 must never turn into 12.
    clean = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", clean)
    return Counter(re.findall(r"\d+", clean))


def check_label(key, source, text):
    if (not isinstance(text, str) or not text.strip() or len(text.encode("utf8")) > 8192
            or any(t in text for t in ("\0", "^", "://")) or not same_format(source, text)
            or source.count("@") != text.count("@") or text.count("%") > source.count("%")
            or text != to_fullwidth_display(text)):
        raise ValueError(f"Invalid Chinese display text for {key}")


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
            text = (f"累计使用{number}宝石" if m[1] == "NAME" else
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
