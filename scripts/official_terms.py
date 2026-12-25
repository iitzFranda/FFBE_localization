"""Prefer reviewed Mainland names over a literal conversion of the archive.

The Mainland release sometimes reuses a Global ID for a different skill or
mission. Each accepted term binds the table, r54 display string, existing
translation and actual local Mainland value. Names embedded in prose need
their own evidence as well.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import re

from build_shop_catalog import digest
from build_unit_item_zh_cn import same_format
from ffbe_cpk import to_fullwidth_display


NAME = re.compile(
    r"MST_(CHALLENGE|UNIT|ABILITY|MAGIC|MATERIA|EQUIP_ITEM|ITEM|JOB|"
    r"MONSTER|MONSTER_SKILL|MONSTERPARTDICTIONARY|MONSTERDICTIONARY)_NAME_\d+[A-Z]?"
)
# These names can also occur in translated descriptions, challenges or
# exchange titles. A matching English word and the previous Chinese rendering
# are both required. A common word like "fire" is not a safe prose alias.
PROPER_NAMES = {
    "Sephiroth", "Yuna", "Ashe", "Vaan", "Aranea", "Gladiolus", "Prompto", "Golbez",
    "Black Mage Golbez", "Lotus Mage Fina", "Dark Mage Exdeath", "Holy Wand", "Lightbringer",
}
MAGIC_TERMS = {
    "Aero", "Aeroga", "Aeroja", "Aerora", "Bio", "Bioga", "Biora", "Blizzaga", "Blizzaja",
    "Blizzara", "Blizzard", "Cura", "Curada", "Curaga", "Cure", "Darkga", "Darkra", "Fira",
    "Firaga", "Firaja", "Fire", "Quake", "Stonga", "Stonja", "Stonra", "Stone", "Thundaga",
    "Thundaja", "Thundara", "Thunder", "Watera", "Waterga", "Waterja",
}
COMPOUND_SPELLS = {
    "firaga", "blizzaga", "thundaga", "waterga", "aeroga", "stonga", "darkga",
    "firaja", "blizzaja", "thundaja", "waterja", "aeroja", "stonja",
}
# In these r54 descriptions the English refers to the boss or hero by a
# pronoun, while the Chinese explicitly spells out the name.
IMPLIED_NAMES = {
    "MST_UNIT_EXPLAIN_DESCRIPTION_810002007": "Sephiroth",
    "MST_UNIT_EXPLAIN_DESCRIPTION_810002027": "Sephiroth",
    "MST_CAPTURE_INFO_90911181": "Sephiroth",
    "MST_CAPTURE_INFO_994601011": "Sephiroth",
    "MST_CAPTURE_INFO_996001011": "Sephiroth",
}
SKILL_TABLES = {"ABILITY", "MAGIC", "MONSTER_SKILL", "MATERIA"}
CREATURE_TABLES = {"MONSTER", "MONSTERPARTDICTIONARY", "MONSTERDICTIONARY"}
TAG_OR_FIELD = re.compile(r"(<[^>]+>|\{[^{}]+\})")
SKIP_INLINE = re.compile(
    r"MST_(?:DESCRIPTION_FORMAT|RULE_COND|QUESTSUB_TARGET_PARAM|DEFINE|MONSTERSKILL_PARAM)_"
)
DESCRIPTION = re.compile(
    r"MST_(?:(?:ABILITY|MAGIC|EQUIP_ITEM|ITEM|MATERIA)_(?:SHORT|LONG)DESCRIPTION|"
    r"LIMITBURST_DESCRIPTION|UNIT_EXPLAIN_(?:DESCRIPTION|AFFINITY|SUMMON|FUSION|SHOP|EVOLUTION)|"
    r"CAPTURE_INFO|SUBLIMATION_(?:BEFORE|AFTER)_EXPLAIN)_\d+"
)


def equivalent_descriptions(english, catalog, mainland):
    """Prefer CN prose for identical content even when the GL edition uses HP/MP."""
    def canonical(text):
        for old, new in (("ＨＰ", "生命值"), ("ＭＰ", "法力值"), ("可以", "可"), ("几率", "概率"),
                         ("机率", "概率"), ("雷射", "激光"), ("著", "着"), ("於", "于"), ("・", "·")):
            text = text.replace(old, new)
        return text

    changes = {}
    for key, candidates in mainland.items():
        if len(candidates) != 1 or key not in catalog or not DESCRIPTION.fullmatch(key):
            continue
        local, = candidates
        prior = catalog[key]
        if (local == prior or len(local.encode("utf8")) > 8192 or local != to_fullwidth_display(local)
                or any(ch in local for ch in ("^", "\0", "@", "{", "}", "%"))
                or canonical(local) != canonical(prior) or not same_format(english[key], local)
                or not same_format(prior, local)):
            continue
        changes[key] = local
    return changes


def family(group):
    if group in SKILL_TABLES:
        return "SKILL"
    if group in CREATURE_TABLES:
        return "CREATURE"
    return group


def normalize_names(english, catalog, mainland, reviewed):
    """Return changed strings only, without modifying any catalogue input."""
    pins = {(table, source, old): target
            for table, rows in reviewed.items() for source, old, target in rows}
    if len(pins) != sum(len(rows) for rows in reviewed.values()):
        raise ValueError("Duplicate reviewed term")
    matched = set()
    aliases, names = defaultdict(set), defaultdict(set)
    direct = {}
    for key, candidates in mainland.items():
        match = NAME.fullmatch(key)
        if not match or key not in catalog or match[1] not in reviewed:
            continue
        group = match[1]
        source, old = english[key], catalog[key]
        token = (group, digest(source), digest(old))
        if token not in pins:
            continue
        found = [s for s in candidates if digest(s) == pins[token]]
        if not found:
            continue
        new, = found
        if (not new or new != to_fullwidth_display(new) or not same_format(source, new)
                or re.search(r"[<>{}%@^\\\x00]", source+new+old) or len(new.encode("utf8")) > 512):
            raise ValueError("Invalid approved name in " + key)
        matched.add(token)
        direct[key] = new
        aliases[family(group), source, old].add(new)
        if ((source in PROPER_NAMES and group in {"UNIT", "EQUIP_ITEM"})
                or (source in MAGIC_TERMS and group == "MAGIC")):
            names[source, old].add(new)
    if stale := pins.keys() - matched:
        raise ValueError(f"Recheck {len(stale)} unverified terms, starting with {min(stale)}")

    # Every accepted equivalence must be unique for its family and its
    # prior localized form. Never pick a majority translation for a collision.
    replacements = {k: next(iter(v)) for k, v in aliases.items() if len(v) == 1}
    inline = {(term, old): next(iter(values)) for (term, old), values in names.items() if len(values) == 1}
    label_changes = dict(direct)
    origins = Counter(mainland_names=len(direct))
    proper = {name.lower() for name in PROPER_NAMES}
    if inline:
        pattern = re.compile(r"(?<![a-zA-Z])(?:" + "|".join(
            re.escape(t) for t in sorted({x[0] for x in inline}, key=lambda t: (-len(t), t))
        ) + r")(?![a-zA-Z])", re.I)
        by_source = defaultdict(list)
        for (term, old), new in inline.items():
            by_source[term.lower()].append((old, new))
    for key, current in catalog.items():
        source = english.get(key)
        if not source or key in direct:
            continue
        name = NAME.fullmatch(key)
        if name:
            target = replacements.get((family(name[1]), source, current))
            if target:
                label_changes[key] = target
                origins["exact_name_reuse"] += 1
                continue
        if (not inline or not key.startswith("MST_") or SKIP_INLINE.match(key)
                or (not name and source.lower() in by_source)):
            continue
        terms = pattern.findall(source)
        if key in IMPLIED_NAMES:
            terms.append(IMPLIED_NAMES[key])
        if not terms:
            continue
        chunks = TAG_OR_FIELD.split(current)
        for term in dict.fromkeys(terms):
            for old, new in by_source[term.lower()]:
                if not old or old == new:
                    continue
                # Inflected common terms are only changed in skill labels
                # or when explicitly quoted in the text.
                quoted = (term.lower() not in proper and term.lower() not in COMPOUND_SPELLS
                          and not (name and name[1] in SKILL_TABLES))
                for i in range(0, len(chunks), 2):
                    if quoted:
                        chunks[i] = chunks[i].replace("「"+old+"」", "「"+new+"」")
                        if i >= 2 and chunks[i-1].startswith("<color=") and chunks[i] == old:
                            chunks[i] = new
                    else:
                        chunks[i] = chunks[i].replace(old, new)
        updated = "".join(chunks)
        if updated != current:
            if not same_format(current, updated) or len(updated.encode("utf-8")) > 8192:
                raise ValueError("Unexpected change outside a display name: " + key)
            label_changes[key] = updated
            origins["name_references"] += 1
    # Locally generated NV exchange entries don't have an English master row.
    # Only substitute a full, unambiguous unit label, optionally followed by
    # the known shard suffix. "Yuna" must not also rename "Yunalesca".
    unit_names = defaultdict(set)
    for key, old in catalog.items():
        if key.startswith("MST_UNIT_NAME_"):
            unit_names[old].add(label_changes.get(key, old))
    swaps = {k: next(iter(values)) for k, values in unit_names.items() if len(values) == 1 and k not in values}
    for key, current in catalog.items():
        if key in english or not key.startswith("MST_NVSHOP_PRODUCT_"):
            continue
        parts = re.fullmatch(r"(兑换)?(.+?)(的碎片(?:×[０-９]+)?)?(。)?", current)
        if parts and parts[2] in swaps:
            label_changes[key] = f"{parts[1] or ''}{swaps[parts[2]]}{parts[3] or ''}{parts[4] or ''}"
            origins["local_exchange_names"] += 1
    return label_changes, dict(origins)
