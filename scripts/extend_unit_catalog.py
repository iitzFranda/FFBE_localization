"""Extend the local unit, inventory and skill catalogues using the installed English index."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import struct
import unicodedata

from build_unit_item_zh_cn import HAN, same_format
from ffbe_cpk import _PLACEHOLDER_RE, to_fullwidth_display
from ffbe_utils import get_latest_files, load_manifest_cache_from_paths, read_dat_as_plains
from unit_effects import STATS, describe, field_description


HEADER = struct.Struct("<8sIIQIIII5Q")
ROW = struct.Struct("<8x5I4x")
UI_TABLE = "F_TEXT_TEXT_EN"
REFERENCE_SCOPE = re.compile(
    r"F_TEXT_(?:UNITS?_.*|ABILITY_.*|MAGIC_.*|ITEM_.*|IMPORTANT_ITEM_.*|MATERIA_.*|"
    r"LIMIT_BURST_.*|VISION_CARD_.*|SUBLIMATION_.*|NV_UNIT_CLASS_UP|HIDDEN_SKILL_UPGRADE|"
    r"CHARACTER_NAME|JOB_NAME|TRIBE|GAME_TITLE_NAME|CHAIN_FAMILY_NAME|RECIPE_(?:BOOK_NAME|EXPLAIN_LONG)|"
    r"(?:AREA_)?PROCESS_(?:PASSIVE_)?TYPE_EXPLAIN_LONG|FIELD_EFFECT_EXPLAIN_(?:LONG|SHORT)|DESCRIPTION_FORMAT_[1-5])"
)
UI_SCOPE = re.compile(
    r"^(?:UNIT_|ITEM_|MATERIAL_|EQUIP_|ABILITY_|VISION_CARD_|CRAFT_|MAGIC_|SKILL_|"
    r"CHANGE_EQUIP_|MATERIA_|LIMIT_BURST_|SUBLIMATION_|WAREHOUSE_|TRUST_MASTER_)"
)
MASTER_SCOPE = re.compile(
    r"MST_(?:UNIT_|ABILITY_|MAGIC_|EQUIP_ITEM_|ITEM_|IMPORTANT_ITEM_|MATERIA_|"
    r"LIMITBURST_|VISION_CARD_|SUBLIMATION_|NV_CLASS_UP_|EP_UPGRADE_|TRIBE_|"
    r"CHARACTER_NAME_|JOB_NAME_|GAME_TITLE_NAME_|CHAIN_FAMILY_NAME_|RECIPEBOOK_NAME_|RECIPE_EXPLAINLONG_|"
    r"PICTURE_STORY_NAME_)"
    r"[A-Z0-9_]+"
)
TEMPLATE = re.compile(
    r"MST_(?:(?:AREA_)?PROCESS_(?:PASSIVE_)?TYPE_EXPLAIN_LONG_\d+|DESCRIPTION_FORMAT_[12](?:,\d+)+)"
)
FIELD = re.compile(r"FIELD_EFFECT_EXPLAIN_(?:LONG|SHORT)_\d+")
TAG = re.compile(r"<[^>]+>")
# The engine also substitutes bare names in three equipment captions. They
# have no angle brackets, unlike the usual <param=...> syntax.
EQUIPMENT_VARIABLES = {
    "EQUIP_ITEM_COND_LIMIT_OWNER_FORMAT": "equip_cond",
    "EQUIP_ITEM_SKILL_LIMIT_OWNER_FORMAT": "unit_name",
    "EQUIP_NG_REQUIRED_EQUIPMENT": "item_name",
}
ARCHIVE_REPAIRS = {
    "MST_LIMITBURST_DESCRIPTION_205000807": ("提高自身的的攻击防御魔力精神", "提高自身的攻击、防御、魔力和精神"),
    "MST_UNIT_EXPLAIN_DESCRIPTION_207000407": ("神罗公司的的精锐部队", "神罗公司的精锐部队"),
    "MST_UNIT_EXPLAIN_DESCRIPTION_401007005": ("以道德规范的的帝国", "以道德为准则的帝国"),
    "MST_UNIT_EXPLAIN_FUSION_207001407": ("心血完成的的新作品", "心血完成的新作品"),
}
VARIABLE = re.compile(r"<(?:param|status|tribe|equip|atk_type|get_param|get_tribe|get_equip|get_status|get_badstate)\b")
# A repeat must be an exact match in a single field of a single family.
# Never recycle dialogue, lore, or parameterized messages between characters.
REPEAT = re.compile(
    r"(MST_(?:UNIT_NAME|(?:ABILITY|MAGIC|EQUIP_ITEM|ITEM|MATERIA)_(?:NAME|SHORTDESCRIPTION)"
    r"|LIMITBURST_(?:NAME|DESCRIPTION)))_[0-9]+"
)
SKIP = {"na", "n/a", "none", "dummy", "null", "test", "test data", "testdata", "unknown", "???", "-", "?"}
PROTECTED = re.compile(r"(?:https?://|www\.|[A-Za-z]:[\\/]|[a-zA-Z0-9_]+/[a-zA-Z0-9_.-]+\.\w+)")
TERMS = Path(__file__).resolve().parents[1] / "locales/zh-CN/unit-terms.json"
REVIEWED = TERMS.with_name("unit-reviewed-effects.json")
REVIEWED_ABILITIES = TERMS.with_name("unit-reviewed-abilities.json")
REVIEWED_ITEMS = TERMS.with_name("unit-reviewed-items.json")
DETAILS = TERMS.with_name("unit-details.json")
PHRASES = TERMS.with_name("unit-template-phrases.json")
POWER_ITEMS = {
    "Burst Pot": "爆破罐", "Tough Pot": "健体罐", "Magi Pot": "增魔罐", "Power Pot": "强力罐",
    "Shield Pot": "防身罐", "Smart Pot": "魔力罐", "Soul Pot": "提神罐", "HP Door": "健体门",
    "MP Door": "增魔门", "ATK Door": "强力门", "DEF Door": "防身门", "MAG Door": "魔力门", "SPR Door": "提神门",
}
TICKETS = {
    "SP Summon Ticket": "特别召唤券", "Gift Summon Ticket": "赠礼召唤券",
    "NV SP Summon Ticket": "ＮＶ特别召唤券", "★5 NV SP Summon Ticket": "５星／ＮＶ特别召唤券",
    "★★4-★★5 NV SP Summon Ticket": "４至５星／ＮＶ特别召唤券",
    "★4 and ★5 NV SP Summon Tickets": "４星及５星／ＮＶ特别召唤券",
    "Dark Visions NV SP Summon Ticket": "暗黑幻境ＮＶ特别召唤券",
    "Dark Visions SP Summon Ticket": "暗黑幻境特别召唤券",
    "Vision's World NV SP Summon Ticket": "幻兵之境ＮＶ特别召唤券",
    "Vision's World SP Summon Ticket": "幻兵之境特别召唤券",
    "End-of-Month Special Exchange Ticket": "月末特别兑换券",
    "Treasure Summon Ticket": "宝藏召唤券", "Map Summon Ticket": "地图召唤券",
    "FFBE New Unit Confirmation Summon Ticket": "ＦＦＢＥ新兵员必中召唤券",
}
MONTHS = "January February March April May June July August September October November December".split()
LICENSES = {"Summon": "召唤许可", "Exvius": "Ｅｘｖｉｕｓ许可", "Call": "召唤许可", "Brave": "勇气许可"}
CRAFT_FAMILIES = {"20": "MST_ITEM_NAME_", "21": "MST_EQUIP_ITEM_NAME_", "22": "MST_MATERIA_NAME_"}
# The offline book and the item can use different English translations. Only
# permit reviewed pairs, with the target still determined by the recipe itself.
CRAFT_ALIASES = {
    "Magic Cloak": "Magical Cloak",
    "Maria's Clothes": "Maria's Garment",
    "God King's Great Crown": "God King's Imperial Diadem",
    "Divine Emperor's Crown": "God King's Imperial Diadem",
    "Icelands Suite Mechanical Armor": "Ice Terrain-Specific Mech Armor",
    "Brother's Research Book of Scar": "Brother of Scar's Research Book",
    "Olivie's Sword": "Olivia's Sword",
    "Eye of the Dragon of Darkness": "Dragon of Darkness Eye",
    "Dragon of Darkness Eyes": "Dragon of Darkness Eye",
    "Double Haken (FFXIV)": "Double Haekens",
    "Omni Rod (FFXIV)": "Omni Rod (FFBE)",
    "Nidhogg Dagger (FFXIV)": "Needle Hedge Dagger (FFBE)",
    "Water Crystal Seal": "Aquatic Pavilion Emblem",
    "64th Pattern": "64th Form",
    "Proof of Transmission": "Proof of Universal Transmission",
    "Armor of Light (Emblem of Roto)": "Emblem of Roto",
    "Orb of Light (Emblem of Roto)": "Emblem of Roto (Light Orb)",
    "Silphy Hand (FFVII REBIRTH)": "Sylph Hand (FFVII REBIRTH)",
    "SilфиHand (FFVII REBIRTH)": "Sylph Hand (FFVII REBIRTH)",
    "Spinning Dagger (FFVII REBIRTH)": "Spin Dagger (FFVII REBIRTH)",
    "Devil's Bangler": "Devil's Banglet",
    "Demon's Bangler": "Devil's Banglet",
    "Graffiti Bracer": "Devil's Banglet",
    "Source Sealed Thoughts": "Source of Hope V",
    "Prayer Child Awakened": "Cavern of the Fayth V",
    "Corrupt Emperor": "Emperor Subjugator V",
    "Break Dark Turtle": "Darktoise Destroyer V",
    "Luna Flare's Voyage": "Flare Voyage",
    "Control Over Destruction": "Fighting the Urge to Destroy",
}


def english_index(data: bytes, *, include=None) -> dict[str, str]:
    """Read EXVTXT01 rather than stale text_decoded exports from earlier packs."""
    if len(data) < HEADER.size:
        raise ValueError("Truncated master text header")
    magic, version, _, size, files, count, buckets, _, start, rows, index, pool, length = HEADER.unpack_from(data)
    if not (magic == b"EXVTXT01" and version == 1 and size == len(data)
            and start == HEADER.size and start + files * 64 == rows
            and rows + count * ROW.size == index and index + buckets * 4 == pool
            and pool + length == size):
        raise ValueError("Unsupported or damaged English master text index")

    def string_at(offset: int, n: int) -> str:
        if offset + n >= length or data[pool + offset + n] != 0:
            raise ValueError("Invalid master string boundary")
        raw = data[pool + offset:pool + offset + n]
        if b"\0" in raw:
            raise ValueError("Unexpected NUL in master text")
        return raw.decode("utf-8")

    result = {}
    for key, n, value, m, table in ROW.iter_unpack(memoryview(data)[rows:index]):
        name = string_at(key, n)
        if table >= files or name in result:
            raise ValueError(f"Invalid source table or duplicate key: {name}")
        if include is not None:
            if include(name):
                result[name] = string_at(value, m)
        elif MASTER_SCOPE.fullmatch(name) or TEMPLATE.fullmatch(name) or FIELD.fullmatch(name):
            result[name] = string_at(value, m)
    return result


def rows_of(path, entry):
    _, blocks = read_dat_as_plains(path, entry)
    if not blocks:
        raise ValueError(f"No text for {entry['table']} in {path}")
    for block in blocks:
        for line in block.splitlines():
            fields = line.split("^")
            if len(fields) == 3:
                yield tuple(fields)


def compatible(source, text, limit):
    return (source.strip().lower() not in SKIP and source.strip() and text.strip()
            and not source.startswith(("<na>", "<NA>", "<blank>")) and "\0" not in text
            and not PROTECTED.search(text) and len(text.encode("utf-8")) <= limit
            and same_format(source, text) and source.count("@") == text.count("@"))


def check_equipment_variables(english, localized):
    for key, token in EQUIPMENT_VARIABLES.items():
        if key not in localized:
            continue
        source, text = english.get(key, ""), localized[key]
        visible = text.replace(token, "")
        if (TAG.sub("", source).count(token) != 1 or TAG.sub("", text).count(token) != 1
                or not compatible(source, text, 1024) or visible != to_fullwidth_display(visible)):
            raise ValueError(f"Invalid equipment variable {token} for {key}")


def template_signature(text):
    """Only displayed variables may move within a single uninterrupted text run.

    These strings contain executable conditional and arithmetic tags. Keep all
    branches, formulas, markup, newlines and argument boundaries in their source
    order. Never move a variable past one of those boundaries.
    """
    variables = []
    for tag in TAG.findall(text):
        if VARIABLE.match(tag):
            variables.append(tag)
        else:
            yield tuple(sorted(variables)), tag
            variables.clear()
    yield tuple(sorted(variables)), ""


def matching_templates(source, text):
    if not text or "\0" in text or not HAN.search(text) or source.count("@") != text.count("@"):
        return False
    if list(template_signature(source)) != list(template_signature(text)):
        return False
    visible = [unicodedata.normalize("NFKC", TAG.sub(" ", value)) for value in (source, text)]
    # Some archived % values differ from the installed edition even at the same ID.
    if any(PROTECTED.search(value) for value in visible):
        return False
    def numbers(value):
        return sorted(re.findall(r"\d+(?:\.\d+)?%", value))
    return (numbers(visible[0]) == numbers(visible[1])
            and _PLACEHOLDER_RE.findall(visible[0]) == _PLACEHOLDER_RE.findall(visible[1]))


def translate_template(source, phrases):
    """Localize whole display runs only. Never evaluate or rewrite a formula."""
    if not source or not source.strip() or PROTECTED.search(TAG.sub(" ", source)):
        return None
    parts = re.split(r"(<[^>]+>)", source)
    for i in range(0, len(parts), 2):
        run = parts[i]
        core = run.strip()
        if not core:
            continue
        key = core if len(core) <= 55 else "sha256:" + hashlib.sha256(core.encode()).hexdigest()[:16]
        value = phrases.get(key)
        if value is None:
            if not re.fullmatch(r"[0-9 /.,:%~+*()\[\]：×\-]+", core):
                return None
            value = to_fullwidth_display(core).replace("．", "。")
        if not value or "<" in value or ">" in value or value != to_fullwidth_display(value):
            return None
        # Preserve whitespace immediately adjacent to markup, including line breaks.
        parts[i] = run.replace(core, value, 1)
    text = "".join(parts)
    if len(text.encode("utf-8")) <= 65535 and matching_templates(source, text):
        return text
    return None


def match_rows(rows, english, existing, convert, *, interface=False):
    by_key = defaultdict(set)
    limit = 1024 if interface else 8192
    for key, source, text in rows:
        if key not in existing and key in english and len(key) <= 96:
            by_key[key].add((source, text))
    @lru_cache(maxsize=16384)
    def display(fragment):
        return "@".join(to_fullwidth_display(convert(part)) for part in fragment.split("@"))

    added = {}
    for key, pairs in by_key.items():
        if len(pairs) != 1:
            continue
        source, text = next(iter(pairs))
        if english[key] != source or not HAN.search(text):
            continue
        if not interface and (TEMPLATE.fullmatch(key) or FIELD.fullmatch(key)):
            if not matching_templates(source, text):
                continue
            # OpenCC must not rewrite text inside tags or formula arguments.
            result = re.sub(r"(<[^>]+>)|([^<]+)", lambda m: m[1] or display(m[2]), text)
            if len(result.encode("utf-8")) <= (65535 if TEMPLATE.fullmatch(key) else limit):
                added[key] = result
            continue
        if not compatible(source, text, limit):
            continue
        # The game tokenizes vocabulary lists on literal ASCII @.
        token = EQUIPMENT_VARIABLES.get(key)
        result = token.join(display(part) for part in text.split(token)) if token else display(text)
        if key in ARCHIVE_REPAIRS:
            result = result.replace(*ARCHIVE_REPAIRS[key])
        if compatible(source, result, limit):
            added[key] = result
    return added


def repeats(english, catalog):
    known = defaultdict(set)
    pending = {}
    for key, source in english.items():
        match = REPEAT.fullmatch(key)
        if not match or not source.strip() or source.lower() in SKIP or "<" in source or "{" in source:
            continue
        identity = (match[1], source)
        if key in catalog:
            known[identity].add(catalog[key])
        else:
            pending[key] = identity
    additions = {}
    for key, identity in pending.items():
        values = known.get(identity, ())
        if len(values) == 1:
            text = next(iter(values))
            if compatible(identity[1], text, 8192):
                additions[key] = text
    return additions


def important_item(source, terms):
    license_code = re.fullmatch(r"(Summon|Exvius|Call|Brave) License (SP|GP|EX|BX|CX|AX)([0-9]*)", source)
    if license_code:
        return LICENSES[license_code[1]] + " " + to_fullwidth_display(license_code[2] + license_code[3])
    dated = re.fullmatch(r"(.+?) (20\d{2}/\d{1,2}(?:/\d{1,2})?)", source)
    label = dated[1] if dated else source
    text = terms.get(label)
    festival = re.fullmatch(r"(?:Pickup|Featured) (FF(?:BE|[XVI]+(?:-2)?)) "
                            r"(?:Summon Festival|Invocation Festival|Summon Fest) Ticket", label)
    if festival:
        text = to_fullwidth_display(festival[1]) + "精选召唤庆典券"
    if text:
        return text + (" " + to_fullwidth_display(dated[2]) if dated else "")
    return None


def dated_label(source):
    month = re.fullmatch(r"(.+?) \(([A-Z][a-z]+) (?:(\d{1,2}), )?(20\d{2})\)", source)
    numeric = re.fullmatch(r"(.+?) \((\d{1,2})/(?:(\d{1,2})/)?(20\d{2})\)", source)
    if month and month[2] in MONTHS:
        label, number, day, year = month[1], MONTHS.index(month[2]) + 1, month[3], month[4]
    elif numeric:
        label, number, day, year = numeric[1], int(numeric[2]), numeric[3], numeric[4]
    else:
        return None
    try:
        date(int(year), number, int(day or "1"))
    except ValueError:
        return None
    stamp = f"{year}年{number}月" + (f"{int(day)}日" if day else "")
    return label, to_fullwidth_display(f"（{stamp}）")


def item_name(source, units, glossary=None):
    event = dated_label(source)
    if event and glossary and event[0] in glossary:
        return glossary[event[0]] + event[1]
    # Event dates are part of the name. Reuse a reviewed base label only if
    # the entire suffix is a date and preserve the original parentheses.
    dated = re.fullmatch(r"(.+?) (20\d{2}/\d{1,2}(?:/\d{1,2})?|\(20\d{2}/\d{1,2}(?:/\d{1,2})?\))", source)
    if dated and glossary and dated[1] in glossary:
        return glossary[dated[1]] + " " + to_fullwidth_display(dated[2])
    monthly = re.fullmatch(r"([A-Za-z]+) (20\d{2}) Special Exchange Ticket", source)
    if monthly and monthly[1] in MONTHS:
        return to_fullwidth_display(f"{monthly[2]}年{MONTHS.index(monthly[1]) + 1}月特别兑换券")
    match = re.fullmatch(r"(.+?)(?:'s)? (Fragment|Master's Crown|Master Crown|Prism)", source)
    if match and match[1] in units:
        suffix = {"Fragment": "碎片", "Prism": "辉源"}.get(match[2], "大师王冠")
        return units[match[1]] + "的" + suffix
    match = re.fullmatch(r"(.+) (20[0-9]{2}[/-][0-9]{1,2}(?:/[0-9]{1,2})?)", source)
    if not match:
        return None
    label = TICKETS.get(match[1])
    series = re.fullmatch(r"(FF ?(?:BE|[XVI]+(?:-2| TZA)?|Type-0)) Special Exchange Ticket", match[1])
    if series:
        label = series[1] + "特别兑换券"
    stars = re.fullmatch(r"(\d)★/(\d)★/NV SP Summon Ticket", match[1])
    if stars:
        label = f"{stars[1]}星／{stars[2]}星／ＮＶ特别召唤券"
    rate = re.fullmatch(r"FFBE New NV Summon Ticket (?:Appearance Rate Total|Total Appearance Rate) (\d+)%", match[1])
    if rate:
        label = f"ＦＦＢＥ新ＮＶ出现率合计{rate[1]}％召唤券"
    return to_fullwidth_display(label + " " + match[2]) if label else None


def stat_text(field, source):
    if field.endswith("_NAME"):
        stat = re.fullmatch(r"(HP|MP|ATK|DEF|MAG|SPR) *\+(\d+%?)", source)
        if stat:
            return STATS[stat[1]] + "＋" + to_fullwidth_display(stat[2])
    elif field.endswith("_SHORTDESCRIPTION") or field == "MST_LIMITBURST_DESCRIPTION":
        return describe(source)
    return None


def supplement(english, catalog, terms):
    """Apply reviewed terms only to the specified field and exact source wording."""
    added = {}
    names = defaultdict(set)
    for key, source in english.items():
        if key.startswith("MST_UNIT_NAME_"):
            text = catalog.get(key) or terms["MST_UNIT_NAME"].get(source)
            if text:
                names[source].add(text)
    units = {name: next(iter(values)) for name, values in names.items() if len(values) == 1}
    for key, source in english.items():
        if key in catalog or not source:
            continue
        field, _, ident = key.rpartition("_")
        if not ident.isdigit():
            continue
        lookup = terms.get(field, {})
        text = lookup.get(source)
        if FIELD.fullmatch(key):
            text = field_description(source)
        if not text and field == "MST_ABILITY_NAME":
            # An equipped materia and its granted ability can have separate IDs.
            # Share only curated titles, never the effect text or an archive match.
            text = terms["MST_MATERIA_NAME"].get(source) or terms["MST_LIMITBURST_NAME"].get(source)
        if not text and field in {"MST_UNIT_SUB_CATEGORY_NAME", "MST_GAME_TITLE_NAME"}:
            text = terms["MST_GAME_TITLE_NAME"].get(source)
            if not text and re.fullmatch(r"FF(?:[XVI]+(?:-2)?|BE|T)", source):
                text = to_fullwidth_display(source)
        if not text and field.endswith(("SHORTDESCRIPTION", "LONGDESCRIPTION", "LIMITBURST_DESCRIPTION")):
            # Keep long original paragraphs out of version control.
            text = lookup.get("sha256:" + hashlib.sha256(source.encode()).hexdigest()[:16])
            if not text and field == "MST_ABILITY_SHORTDESCRIPTION":
                text = terms.get("MST_MATERIA_SHORTDESCRIPTION", {}).get(
                    "sha256:" + hashlib.sha256(source.encode()).hexdigest()[:16])
        if not text and field == "MST_EQUIP_ITEM_NAME":
            level = re.fullmatch(r"(.+)\+(\d+)", source)
            if level and level[1] in lookup:
                text = lookup[level[1]] + "＋" + to_fullwidth_display(level[2])
        if not text and field == "MST_ITEM_NAME":
            text = item_name(source, units, lookup)
        if not text and field == "MST_ITEM_SHORTDESCRIPTION":
            fragment = re.fullmatch(r"A fragment used to awaken (.+)\.", source)
            if fragment and fragment[1] in units:
                text = f"用于觉醒「{units[fragment[1]]}」的碎片。"
        if not text and field.startswith("MST_IMPORTANT_ITEM_"):
            text = important_item(source, terms["MST_IMPORTANT_ITEM_NAME"])
        if not text and field == "MST_UNIT_POWER_UP_NAME":
            power = re.fullmatch(r"(.+) \((.+)\)", source)
            if power and power[1] in POWER_ITEMS and power[2] in units:
                text = f"{POWER_ITEMS[power[1]]}（{units[power[2]]}）"
        if not text and field == "MST_UNIT_EXPLAIN_SHOP" and source == "some text":
            # Several unrelated units share this stub in the shop. Use the
            # name of the unit being shown, never another row with that stub.
            name = "MST_UNIT_NAME_" + ident
            text = catalog.get(name) or added.get(name) or terms["MST_UNIT_NAME"].get(english.get(name))
        if not text and field in {"MST_ABILITY_NAME", "MST_ABILITY_SHORTDESCRIPTION",
                                  "MST_MATERIA_NAME", "MST_MATERIA_SHORTDESCRIPTION",
                                  "MST_LIMITBURST_DESCRIPTION"}:
            text = stat_text(field, source)
        if text:
            if not compatible(source, text, 8192) or to_fullwidth_display(text) != text:
                raise ValueError(f"Invalid supplemental translation for {key}")
            added[key] = text
    # A few records use a verbatim copy in the detail pane and the list.
    # Share a translation only between the two descriptions of the same item.
    for key, source in english.items():
        if key in catalog or key in added or not key.startswith(
                ("MST_MATERIA_LONGDESCRIPTION_", "MST_ITEM_LONGDESCRIPTION_", "MST_EQUIP_ITEM_LONGDESCRIPTION_")):
            continue
        short = key.replace("LONGDESCRIPTION_", "SHORTDESCRIPTION_")
        if source and source == english.get(short):
            text = added.get(short) or catalog.get(short)
            if text and compatible(source, text, 8192):
                added[key] = text
    return added


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def awakening_items(units, class_up, ex_up, english, catalog, protected):
    """Resolve same-named prisms and fragments against the actual awakening recipes."""
    series = defaultdict(set)
    for row in units:
        series[row["JPW8Vs40"]].add(row["3HriTp6B"])
    owners = defaultdict(set)
    for rows, suffix in ((class_up, "辉源"), (ex_up, "碎片")):
        for row in rows:
            for material in row["KCk8u0am"].split(","):
                match = re.fullmatch(r"20:((?:250|300|310)\d{6}):[1-9]\d*", material)
                if not match:
                    continue
                key = "MST_ITEM_NAME_" + match[1]
                if key in protected or key not in english:
                    continue
                ids = (row["t74crqAL"],) if suffix == "辉源" else series.get(row["JPW8Vs40"], ())
                for unit in ids:
                    owners[key].add((catalog.get("MST_UNIT_NAME_" + unit), suffix))
    overrides = {}
    for key, candidates in owners.items():
        if len(candidates) != 1:
            continue
        name, suffix = next(iter(candidates))
        if not name or not catalog.get(key, "").endswith(suffix):
            continue
        label = name + "的" + suffix
        if label != catalog[key] and compatible(english[key], label, 8192):
            overrides[key] = label
    return overrides


def read_masters(directory, table):
    with (directory / (table + ".ndjson")).open(encoding="utf-8") as stream:
        for row in stream:
            if row.strip():
                yield json.loads(row)


def effect_fingerprint(materia, ability, rows, details, english):
    """Bind a corrected tooltip to its item, granted ability and cooldown payload."""
    ids = [ability]
    if rows[ability]["2kq0BpnD"] == "130":
        ids.append(rows[ability]["Ha9G5sCS"].split(",", 1)[0])
    parts = [materia, english["MST_MATERIA_SHORTDESCRIPTION_" + materia]]
    for ident in ids:
        row = rows[ident]
        parts.extend([ident, row["2kq0BpnD"], row["Ha9G5sCS"], details[ident],
                      english["MST_ABILITY_SHORTDESCRIPTION_" + ident]])
    return ids, hashlib.sha256("\0".join(parts).encode()).hexdigest()[:24]


def reviewed_effects(directory, english, reviewed, *, check_equipment=False):
    """Some offline English tooltips contradict the r54 effects. Never generalize these fixes."""
    links = {r["H5jBL0Vf"]: r["t42Xb3jV"] for r in read_masters(directory, "F_MATERIA_MST")
             if r["H5jBL0Vf"] in reviewed}
    rows = {r["Ga5V42LZ"]: r for r in read_masters(directory, "F_ABILITY_MST")}
    if check_equipment:
        gear = {r["J1YX9kmM"]: r for r in read_masters(directory, "F_EQUIP_ITEM_MST")
                if r["J1YX9kmM"] in {"301003700", "405006900"}}
        check_gear_effects(gear, rows)
    details = {r["Ga5V42LZ"]: r["T7aEx3Mj"] for r in read_masters(directory, "F_ABILITY_EXPLAIN_MST")}
    output = {}
    for ident, (expected, text) in reviewed.items():
        ids, actual = effect_fingerprint(ident, links[ident], rows, details, english)
        if expected != actual or text != to_fullwidth_display(text):
            raise ValueError(f"Review changed effects for materia {ident}")
        short = "MST_MATERIA_SHORTDESCRIPTION_" + ident
        long = "MST_MATERIA_LONGDESCRIPTION_" + ident
        if english[short] != english.get(long):
            raise ValueError(f"Different detail text for materia {ident}")
        for key in (short, long, *("MST_ABILITY_SHORTDESCRIPTION_" + i for i in ids)):
            if not compatible(english[key], text, 8192) or output.get(key, text) != text:
                raise ValueError(f"Invalid or conflicting reviewed effect: {key}")
            output[key] = text
    return output


def item_fingerprint(key, title, english):
    """Bind a title correction to both source names and both descriptions."""
    prefix, ident = key.rsplit("_NAME_", 1)
    parts = [key, title, english[key], english.get(prefix + "_SHORTDESCRIPTION_" + ident, ""),
             english.get(prefix + "_LONGDESCRIPTION_" + ident, "")]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:24]


def reviewed_item_names(directory, english, reviewed):
    result = {}
    for family, id_column in (("ITEM", "tL6G9egd"), ("EQUIP_ITEM", "J1YX9kmM")):
        for row in read_masters(directory, f"F_{family}_MST"):
            key = f"MST_{family}_NAME_" + row[id_column]
            if key not in reviewed:
                continue
            digest, label = reviewed[key]
            if key in result or item_fingerprint(key, row["G4L0YIB2"], english) != digest:
                raise ValueError(f"Review changed item {key}")
            if not compatible(english[key], label, 8192) or label != to_fullwidth_display(label):
                raise ValueError(f"Invalid item name: {key}")
            result[key] = label
    if missing := reviewed.keys() - result.keys():
        raise ValueError(f"Missing reviewed items: {sorted(missing)}")
    return result


def check_gear_effects(gear, abilities):
    """The English tooltips for these two items describe unrelated effects."""
    dagger = gear["301003700"]
    if (dagger["8DZGF4Nn"] != "1" or dagger["Jn6BbR2P"] != "1,0,0,0,0,0,0,0"
            or dagger["t42Xb3jV"]):
        raise ValueError("Review the Flame Dagger element and effects")
    uniform = gear["405006900"]
    stats = tuple(uniform[k] for k in ("fh31sk7B", "PC97pWQj", "Pn5w9dfh", "T8xMDAZ4"))
    if stats != ("500", "100", "40", "40") or uniform["t42Xb3jV"] != "100740,100020":
        raise ValueError("Review Charlotte's uniform stats and granted abilities")
    for ident, operation, values in (("100740", "32", "5"), ("100020", "1", "0,0,0,0,20,0,0")):
        row = abilities[ident]
        if (row["a4hXTIm0"], row["oPD4yL58"], row["2kq0BpnD"], row["Ha9G5sCS"]) != (
                "3", "1", operation, values):
            raise ValueError(f"Review effect {ident} on Charlotte's uniform")


def detail_translations(english, catalog, details):
    """Keep longer source paragraphs local. Do not reuse a digest across fields."""
    result = {}
    for key, source in english.items():
        if not source.strip() or key in catalog:
            continue
        field = re.sub(r"_\d.*", "", key)
        if field not in details:
            continue
        digest = hashlib.sha256(source.encode()).hexdigest()[:24]
        text = details[field].get(digest)
        if text is None:
            continue
        if (not compatible(source, text, 8192) or text != to_fullwidth_display(text)
                or TAG.findall(source) != TAG.findall(text)):
            raise ValueError(f"Invalid detail text: {key}")
        result[key] = text
    return result


def unit_profile_exceptions(english, catalog):
    """Keep placeholder records and the r54 Rabite mix-up out of shared translations."""
    result = {}
    for key, source in english.items():
        if not key.startswith("MST_UNIT_EXPLAIN_") or source not in {"SD3 collab NA", "Colabo"}:
            continue
        name = catalog.get("MST_UNIT_NAME_" + key.rsplit("_", 1)[1])
        if name and key not in catalog:
            result[key] = "联动兵员：" + name

    # Both of these IDs carry the Rabite bio verbatim, including one already
    # present in the earlier Chinese data. Use only facts in Kevin's own lines.
    rabite = english.get("MST_UNIT_EXPLAIN_DESCRIPTION_304000503")
    for ident, unit, summary in (
        ("312000307", "Kevin", "来自兽人王国的少年凯文。他绝不抛下朋友，立志变得更强，终有一天要超越兽人王。"),
        ("312000807", "Divine Fist Kevin", "来自兽人王国、拥有一半人类血统的凯文。与好友卡尔相遇后，"
         "他懂得了温暖与善良。为了保护弱小和珍视的伙伴，他决心不再逃避，继续修炼拳法，向超越兽人王的目标迈进。"),
    ):
        key = "MST_UNIT_EXPLAIN_DESCRIPTION_" + ident
        if (rabite and english.get("MST_UNIT_NAME_304000503") == "Rabite"
                and english.get("MST_UNIT_NAME_" + ident) == unit and english.get(key) == rabite
                and "rabite" in rabite.lower() and compatible(rabite, summary, 8192)):
            result[key] = summary
    return result


def crafting_books(books, recipes, english, catalog):
    """Join each book to a unique product and keep its upgrade tier exactly once."""
    products = defaultdict(set)
    for row in recipes:
        family = CRAFT_FAMILIES.get(row["gak9Gb3N"])
        products[row["MpNE6gB5"]].add(family + row["6uIYE15X"] if family else None)
    targets = defaultdict(set)
    for row in books:
        key = "MST_RECIPEBOOK_NAME_" + row["staFu8U1"]
        if key in english and key not in catalog:
            targets[key].update(products.get(row["8Qt4Ccew"], {None}))
    result = {}
    for key, candidates in targets.items():
        if len(candidates) != 1:
            continue
        product, = candidates
        if product not in catalog or product not in english:
            continue
        source = english[key]
        name = re.sub(r" *\+\d+$", "", source)
        item = re.sub(r" *\+\d+$", "", english[product])
        if name != item and CRAFT_ALIASES.get(name) != item:
            continue
        label = catalog[product]
        level = re.search(r"\+(\d+)$", source)
        item_level = re.search(r"\+(\d+)$", english[product])
        if item_level and (not level or level[1] != item_level[1]):
            continue
        if level:
            suffix = to_fullwidth_display(level[0])
            if not label.endswith(suffix):
                if re.search(r"＋[０-９]+$", label):
                    continue
                label += suffix
        if compatible(source, label, 8192):
            result[key] = label
    return result


def changed_abilities(previous, current):
    changed = set()
    for line in previous.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key = row["key"]
        if key in current and row["v"] and row["v"][0].strip() != current[key].strip():
            changed.add(key)
    return changed


def ability_fingerprint(row, english):
    """Bind edits to the title, original tooltip, targets, attack type and effects."""
    ident = row["Ga5V42LZ"]
    parts = [ident, english["MST_ABILITY_NAME_" + ident], english["MST_ABILITY_SHORTDESCRIPTION_" + ident]]
    parts.extend(row[key] for key in ("a4hXTIm0", "oPD4yL58", "Isb1GDe2", "Af2Pc0Jz", "2kq0BpnD", "Ha9G5sCS"))
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:24]


def reviewed_ability_descriptions(rows, english, reviewed):
    """Never use an upstream placeholder such as 'Something' as a translation key."""
    result = {}
    pending = set(reviewed)
    for row in rows:
        ident = row["Ga5V42LZ"]
        if ident not in reviewed:
            continue
        key = "MST_ABILITY_SHORTDESCRIPTION_" + ident
        expected, text = reviewed[ident]
        if ident not in pending or ability_fingerprint(row, english) != expected:
            raise ValueError(f"Review changed ability {ident}")
        if (not compatible(english[key], text, 8192) or to_fullwidth_display(text) != text
                or TAG.findall(english[key]) != TAG.findall(text)):
            raise ValueError(f"Invalid reviewed ability description: {key}")
        result[key] = text
        pending.remove(ident)
    if pending:
        raise ValueError(f"Missing reviewed abilities: {sorted(pending)}")
    return result


def specific_ability_names(rows, english, new_names):
    """Resolve underspecified labels only for reviewed operations and parameters."""
    effects = {
        ("Human Strike", "11", "5,75,0"): "对人系物理增伤",
        ("Human Strike", "11", "5,0,75"): "对人系魔法增伤",
        ("Machine Striker", "11", "6,75,0"): "对机械系物理增伤",
        ("Machine Striker", "11", "6,0,75"): "对机械系魔法增伤",
        ("Magic Attack Fixed Boost: +900", "89", "900,0,900,900,0,0"): "攻击、魔力与精神固定值＋９００",
        ("Magic Attack Fixed Boost: +1000", "89", "1000,0,1000,1000,0,0"): "攻击、魔力与精神固定值＋１０００",
    }
    # English sometimes omits W/T even for two different tiers of one spell.
    reviewed = {
        "Invocation Magic": "召唤魔法", "Secret Fist": "秘拳", "Illusion": "幻影",
        "Darkness Blade": "暗黑剑", "Devilish Spell": "魔奏法", "Puppetry": "傀儡术",
        "Black Magic": "漆黑魔法", "Queen Force": "女王之力", "Power of the Crystal": "水晶之力",
        "Red Thief": "赤色怪盗", "Dragon Knight Spear Skill": "龙骑士枪技", "Blue Magic": "青魔法",
        "Self-Taught Swordsmanship": "自创剑技", "Triple Puppetry": "傀儡术",
        "IV Magical Melody": "魔奏法",
    }
    prefixes = {"2": ("W", "双重"), "3": ("T", "三重"), "4": ("IV", "四重")}
    result = {}
    for row in rows:
        key = "MST_ABILITY_NAME_" + row["Ga5V42LZ"]
        if key not in new_names:
            continue
        title = english[key]
        operation, payload = row["2kq0BpnD"], row["Ha9G5sCS"]
        if title == "Attack Reels" and row.get("G4L0YIB2") == "アタックリール・参" and operation == "3@165@1":
            result[key] = "攻击转轮·叁"
            continue
        if title == "Young Tree Theme" and row.get("G4L0YIB2") == "若木のテーマ" and operation == "64@3@97":
            result[key] = "小树的主题曲"
            continue
        if label := effects.get((title, operation, payload)):
            result[key] = label
            continue
        if title == "Spark: NA" and operation == "1@100":
            grant = re.fullmatch(r"0,0,0,0,0,0,40000,0@2,(\d+),99999,99999,1,3", payload)
            if grant and english.get("MST_ABILITY_NAME_" + grant[1]) == "Headwind":
                result[key] = "闪悟·逆风"
            continue
        base = reviewed.get(title)
        if not base or operation not in {"53", "98"}:
            continue
        count, _, _ = payload.partition(",")
        if count in prefixes and row["G4L0YIB2"].startswith(prefixes[count][0]):
            result[key] = prefixes[count][1] + base
    return result


def coverage_rows(english, prior, catalog, reserved):
    """Report exact-key coverage separately from blank and markup-only source rows."""
    groups = defaultdict(Counter)
    for key, value in english.items():
        if not value or value.lower() in SKIP or value.startswith(("<blank>", "<na>", "<NA>")):
            continue
        group = groups[re.sub(r"_\d.*", "", key)]
        group["total"] += 1
        group["before"] += int(key in prior or key in reserved)
        group["after"] += int(key in catalog or key in reserved)
        visible = bool(TAG.sub("", value).strip())
        group["visible"] += int(visible)
        group["visible_missing"] += int(visible and key not in catalog and key not in reserved)
    return dict(groups)


def extend(args, convert):
    manifest = load_manifest_cache_from_paths(args.manifest)
    master = english_index(args.index.read_bytes())
    ui_token, = [token for token, entry in manifest.items() if entry["table"] == UI_TABLE]
    sources = defaultdict(set)
    for key, source, _ in rows_of(args.ui_en, manifest[ui_token]):
        if UI_SCOPE.match(key):
            sources[key].add(source)
    interface = {key: next(iter(values)) for key, values in sources.items() if len(values) == 1}
    prior = load_json(args.mst_text)
    # Some IDs were rebalanced or repurposed in the offline data. Don't use
    # old values as repeat donors or let them hide updated numbers.
    stale = changed_abilities(args.previous_abilities, master) & prior.keys()
    retained = {key: value for key, value in prior.items() if key not in stale}
    labels = load_json(args.unit_ui)
    reserved = load_json(args.navigation_text)
    blocked = reserved.keys() | retained.keys() | labels.keys()
    references = get_latest_files(args.reference)
    if ui_token not in references:
        raise ValueError("The archive must include the Chinese UI table")
    ui = match_rows(rows_of(references[ui_token][1], manifest[ui_token]),
                    interface, blocked, convert, interface=True)
    check_equipment_variables(interface, labels | ui)
    rows = (row for token, (_, path) in references.items()
            if token in manifest and REFERENCE_SCOPE.fullmatch(manifest[token]["table"])
            for row in rows_of(path, manifest[token]))
    fresh = match_rows(rows, master, blocked, convert)
    if not fresh and not any(key.startswith("MST_UNIT_EXPLAIN_") for key in prior):
        raise ValueError("No matching unit archive data")
    catalog = retained | fresh
    available = {key: value for key, value in master.items() if key not in reserved and key not in labels}
    # Apply these after repeat lookup, so an ambiguous English string cannot
    # donate a hand-checked effect to an unrelated item.
    repeated = repeats(available, catalog)
    catalog.update(repeated)
    extra = supplement(available, catalog, load_json(TERMS))
    catalog.update(extra)
    # A shared English title can also obscure a tier in a matched archive row.
    # Keep all previously accepted titles outside the correction set.
    specific = specific_ability_names(read_masters(args.masters, "F_ABILITY_MST"), available,
                                      catalog.keys() - retained.keys())
    catalog.update(specific)
    phrases = load_json(PHRASES)
    templates = {key: translated for key, source in available.items()
                 if key not in catalog and TEMPLATE.fullmatch(key)
                 and (translated := translate_template(source, phrases)) is not None}
    catalog.update(templates)
    owners = awakening_items(read_masters(args.masters, "F_UNIT_MST"),
                             read_masters(args.masters, "F_UNIT_CLASS_UP_MST"),
                             read_masters(args.masters, "F_NV_EX_CLASS_UP_MST"),
                             available, catalog, retained)
    catalog.update(owners)
    reviewed_items = reviewed_item_names(args.masters, available, load_json(REVIEWED_ITEMS))
    catalog.update(reviewed_items)
    books = crafting_books(read_masters(args.masters, "F_RECIPE_BOOK_MST"),
                           read_masters(args.masters, "F_RECIPE_MST"), available, catalog)
    catalog.update(books)
    checked = reviewed_effects(args.masters, available, load_json(REVIEWED), check_equipment=True)
    catalog.update(checked)
    abilities = reviewed_ability_descriptions(read_masters(args.masters, "F_ABILITY_MST"),
                                              available, load_json(REVIEWED_ABILITIES))
    catalog.update(abilities)
    profiles = unit_profile_exceptions(available, catalog)
    catalog.update(profiles)
    details = detail_translations(available, catalog, load_json(DETAILS))
    catalog.update(details)
    summary = {"archive": len(fresh), "repeated": len(repeated), "interface": len(ui),
               "reviewed_effect_fields": len(checked), "assembled_templates": len(templates),
               "reviewed_ability_descriptions": len(abilities),
               "reviewed_item_names": len(reviewed_items), "reviewed_details": len(details),
               "unit_profile_exceptions": len(profiles),
               "specific_titles": len(specific),
               "awakening_name_corrections": len(owners), "crafting_books": len(books),
               "supplement": len(extra), "changed_abilities": len(stale),
               "changed_fallbacks": len(stale - catalog.keys()),
               "master_total": len(catalog), "interface_total": len(labels) + len(ui)}
    groups = coverage_rows(master, prior, catalog, reserved)
    summary["visible_missing"] = sum(row["visible_missing"] for row in groups.values())
    args.output.mkdir(parents=True, exist_ok=True)
    for name, obj in (("mst-text", catalog), ("unit-ui", labels | ui), ("coverage", groups)):
        (args.output / (name + ".json")).write_text(
            json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    from opencc import OpenCC
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("index", "ui-en", "manifest", "reference", "mst-text", "previous-abilities", "masters",
                 "navigation-text", "unit-ui", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    print(json.dumps(extend(parser.parse_args(), OpenCC("t2s").convert), indent=2))


if __name__ == "__main__":
    main()
