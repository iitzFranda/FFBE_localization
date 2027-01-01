"""Merge verified Mainland and archived Global Chinese text into the r54 release inputs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from unicodedata import normalize
from zipfile import ZipFile

from build_cn_archive_zh_cn import cn_table
from build_shop_catalog import digest, load, summon_title
from build_unit_item_zh_cn import same_format
from extend_unit_catalog import HAN, PROTECTED, SKIP, TAG, UI_TABLE, english_index, match_rows, rows_of
from ffbe_cpk import to_fullwidth_display
from ffbe_utils import FILE_PAT, get_latest_files, load_manifest_cache_from_paths
from prepare_official_inputs import TABLE_SCOPE
from official_terms import equivalent_descriptions, normalize_names
from r54_catalog_terms import catalog_terms, shared_labels
from r54_display import additions, canonical_actors, panel_labels, prose_changes, simplified_prose


LOCALE = Path(__file__).resolve().parents[1] / "locales/zh-CN"
PLAIN_KEY = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,95}")
# These are sentinels, language codes, client identifiers or resource paths,
# not UI text. In particular, leave English and the active locale alone.
SPECIAL = {"Server text", "CHALLENGE_COND_14", "LINK_SHARING_MESSAGE", "RB_RULE_INFO_RANK_RANGE"}
# Identical English keys on different servers can describe different rewards,
# deadlines, account services and transactions. Prefer the matching GL campaign.
REGIONAL = re.compile(
    r"^(?:LOGIN_BONUS_|EXPLAIN_REWARD_|SERVER_MSG_|LPS_|TRANSFER_|POLICY_|"
    r"Pop_Up_Account_|Account_login_|FACEBOOK_|WORLD_MAP_MISSION_RESET_|"
    r"SEASON_EVENT_|RB_RULE_|SG_NEWPLAYERLOGIN_|FRIEND_HELPED_COUNT_|"
    r"CHALLENGE_COND_|MISSION_EQUIP_GROW_|SUSPEND_DELETE_|SG_SHARE_|"
    r"MENUSETTING_BATTLE_|APP_NEW_VERSION_|BTN_SUPPORT$|INFO_SERVER_TIME_LABEL)"
)
REPEATABLE = re.compile(
    r"(MST_(?:MONSTER_NAME|MONSTER_SKILL_NAME|MONSTERDICTIONARY_NAME|CHALLENGE_NAME|"
    r"MISSION_NAME|AREA_NAME|DUNGEONS_NAME|NPC_NAME|QUEST_NAME|QUESTSUB_NAME|"
    r"QUESTSUB_GOAL_DETAIL|SPCHALLENGE_NAME|SPCHALLENGE_DES|CHALLENGE_REWARD_DETAIL|"
    r"CAPTURE_INFO|SEASON_EVENT_NAME|SEASON_EVENT_DESCRIPTION|MEDAL_EXCHANGE_EXPLAIN|"
    r"EMBLEM_ITEM|EMBLEM_ITEM_EXPLAIN|RECIPE_BOOK_NAME))_[0-9_]+"
)
INTERNAL = re.compile(r"(?:\b[A-Z][A-Z0-9]+_[A-Z0-9_]+\b|[{}]|https?://|\\[rnt])")


def visible(source):
    value = source.strip()
    return bool(value and value.lower() not in SKIP - {"none"}
                and not value.lower().startswith(("<blank>", "<na>", "<null>"))
                and not PROTECTED.search(source) and not re.fullmatch(r"[A-Z]+(?:_[A-Z0-9]+)+", value))


def display(text, convert):
    """Widen visible punctuation only. Keep text markup and vocabulary separators."""
    def clean(m):
        if m[1]:
            return m[1]
        return "@".join(to_fullwidth_display(convert(t)) for t in m[2].split("@"))
    return re.sub(r"(<[^>]+>)|([^<]+)", clean, text)


def safe(source, text, limit=1024):
    if not (visible(source) and text.strip() and "\0" not in text and not PROTECTED.search(text)
            and len(text.encode("utf-8")) <= limit and same_format(source, text)
            and source.count("@") == text.count("@")
            and display(text, str) == text):
        return False
    # Escaped positional specifiers and %% must survive too. A half-width
    # lone percent sign must never become a new printf conversion.
    return text.count("%") <= source.count("%")


def unique_pairs(rows):
    values = defaultdict(set)
    for key, source, zh in rows:
        values[key].add((source, zh))
    return {k: next(iter(v)) for k, v in values.items() if len(v) == 1}


def mainland_rows(path):
    candidates = defaultdict(set)
    for row in path.read_text(encoding="utf-8-sig").splitlines():
        cells = row.split("^")
        if len(cells) >= 3 and HAN.search(cells[2]):
            candidates[cells[0]].add(cells[2])
    return {k: next(iter(v)) for k, v in candidates.items() if len(v) == 1}


def resistance_list(source, text):
    # BattleUI splits this field on an ASCII colon before rendering each
    # resistance beside its percentage. A time or a caption uses visible punctuation.
    elements = ("Fire", "Ice", "Lightning", "Water", "Wind", "Earth", "Light", "Dark")
    expected = [name + " Resistance" for name in elements] + ["Non-Elemental"]
    translated = text.split("：")
    if (source.split(":") != expected or len(translated) != len(expected)
            or any(not value.startswith(element) for value, element in zip(translated, "火冰雷水风土光暗无"))):
        raise ValueError("Review the r54 battle resistance list and element order")
    return ":".join(translated)


def ui_catalog(english, mainland, archive, existing, fixes, convert):
    result, sources = {}, {}
    for key, source in english.items():
        if key in existing or not PLAIN_KEY.fullmatch(key) or not visible(source):
            continue
        if key.startswith("LANGUAGE_") or key in SPECIAL:
            continue
        local = mainland.get(key)
        reference, traditional = archive.get(key, (None, None))
        if key in fixes:
            expected, text = fixes[key]
            if expected != digest(source) or not safe(source, text):
                raise ValueError("Review changed r54 UI label: " + key)
            result[key], sources[key] = text, "reviewed"
            continue
        if reference != source:
            continue
        both = local and traditional and HAN.search(traditional)
        if local and (not REGIONAL.search(key) or
                      (both and normalize("NFKC", local) == normalize("NFKC", convert(traditional)))):
            text = display(local, str)
            if safe(source, text):
                result[key], sources[key] = text, "mainland"
                continue
        if traditional and HAN.search(traditional):
            text = display(traditional, convert)
            if safe(source, text):
                result[key], sources[key] = text, "archive"
    unused = fixes.keys() - result.keys()
    if unused:
        raise ValueError(f"Unused r54 UI corrections: {sorted(unused)}")
    key = "BATTLE_TEXT_ELEMENT_RESIST_LIST"
    if key in result:
        result[key] = resistance_list(english[key], result[key])
    return result, sources


def same_family(english, previous, added):
    """Only reuse an exact, unambiguous translation of the same kind of string."""
    translations = defaultdict(set)
    todo = []
    for key, source in english.items():
        group = REPEATABLE.fullmatch(key)
        if not group or not visible(source) or INTERNAL.search(TAG.sub("", source)):
            continue
        item = (group[1], source)
        if key in previous or key in added:
            target = added.get(key) or previous.get(key)
            if target and HAN.search(target) and "测试" not in target and safe(source, target, 8192):
                translations[item].add(target)
        else:
            todo.append((key, item))
    return {k: next(iter(translations[pair])) for k, pair in todo if len(translations.get(pair, ())) == 1}


def archive_catalog(english, refs, manifest, existing, convert):
    aligned, conflicts, stats = {}, set(), {}
    for token, entry in sorted(manifest.items()):
        table = entry["table"]
        if table == UI_TABLE or not TABLE_SCOPE.fullmatch(table):
            continue
        rows = rows_of(refs[token][1], entry)
        # match_rows requires identical IDs, English source and valid parameters.
        matches = match_rows(rows, english, existing, convert)
        count = 0
        for key, text in matches.items():
            if key.startswith("MST_MONSTER_NAME_") and "测试" in text:
                continue
            if (not key.startswith("MST_") or not PLAIN_KEY.fullmatch(key)
                    or not safe(english[key], text, 8192)):
                continue
            if key in aligned and aligned[key] != text:
                conflicts.add(key)
            aligned[key] = text
            count += 1
        stats[table] = count
    for key in conflicts:
        del aligned[key]
    return aligned, stats, len(conflicts)


def mainland_catalogue(path, manifest, english):
    """Keep all Chinese alternatives until the current r54 text has identified the record."""
    found = defaultdict(set)
    with ZipFile(path) as archive:
        tokens = {m[2] for name in archive.namelist() if (m := FILE_PAT.fullmatch(name))}
        for token in sorted(tokens & manifest.keys()):
            entry = manifest[token]
            if not TABLE_SCOPE.fullmatch(entry["table"]) or entry["table"] == UI_TABLE:
                continue
            for block in cn_table(archive, token, entry):
                for line in block.splitlines():
                    fields = line.split("^")
                    if (len(fields) < 3 or fields[0] not in english or not fields[0].startswith("MST_")
                            or not HAN.search(fields[2])):
                        continue
                    found[fields[0]].add(display(fields[2], str))
    return found


def mainland_supplement(english, previous, added, candidates, reviewed):
    """Use the Mainland translation when independently corroborated or individually reviewed."""
    def equivalent(t):
        return (normalize("NFKC", t).replace("ㄧ", "一").replace("登入", "登录")
                .replace("机率", "概率").replace("几率", "概率").replace("·", "・"))

    report = Counter()
    for key, choices in candidates.items():
        if key in previous or key not in added or len(choices) != 1:
            continue
        text, = choices
        if equivalent(text) == equivalent(added[key]) and safe(english[key], text, 8192):
            added[key] = text
            report["corroborated"] += 1
    for key, (en_hash, cn_hash) in reviewed.items():
        choices = [t for t in candidates.get(key, ()) if digest(t) == cn_hash]
        if (key in previous or len(choices) != 1 or digest(english.get(key, "")) != en_hash
                or not safe(english[key], choices[0], 8192)):
            raise ValueError("Unverified Mainland master label: " + key)
        added[key] = choices[0]
        report["reviewed"] += 1
    for key in added:
        if key.startswith("MST_EXPN_DESC_"):
            added[key] = added[key].replace("ㄧ", "一")
    return report


FORMATTED_HELP = re.compile(r"MST_(?:CAPTURE_INFO|SPCHALLENGE_(?:SYS_)?DES)_\d+")
HELP_STYLE = re.compile(r'<(b|span|color=(?:255:0:0|255:255:[01]|0:255:102)|font (?:size="4"|color="#00ff00"))>')


def help_text(key, source, text):
    """Repair presentation-only styles on pinned CN strategies and help pages.

    Different localizations highlight different words. This exception never
    applies to scene cues, parameter substitutions, commands or combat data.
    """
    if (not FORMATTED_HELP.fullmatch(key) or not visible(source) or not HAN.search(text)
            or re.search(r"[%@{}^\x00]|<(?:param|wait|speed|keywait|page|name)", source + text)
            or len(text.encode("utf8")) > 8192):
        raise ValueError("Invalid help text: " + key)
    if key.startswith("MST_SPCHALLENGE_"):
        if text.startswith("＂") and text.endswith("＂"):
            text = text[1:-1].replace('""', '"')
        text = (text.replace("极限技（极限技）", "极限技")
                .replace('。<br><br><b><font size="4">【 注意事项 】</b>',
                         '。</span><br><br><font size="4"><b>【注意事项】</b>'))
    else:
        text = (text.replace("ｃｏｌｏｒ＝２５５：２５５：０＞", "<color=255:255:0>")
                .replace("／ｃｏｌｏｒ＞", "</color>").replace("</ color>", "</color>"))
    stack = []
    for block in re.split(r"(<[^>]+>)", text):
        if block == "<br>":
            continue
        if match := HELP_STYLE.fullmatch(block):
            stack.append(re.split("[= ]", match[1])[0])
        elif block.startswith("</") and stack and block == f"</{stack[-1]}>":
            stack.pop()
        elif "<" in block or ">" in block or block != to_fullwidth_display(block):
            raise ValueError("Broken help markup: " + key)
    if stack:
        raise ValueError("Unclosed help markup: " + key)
    return text


def mainland_help(english, existing, candidates, pins):
    result = {}
    for key, (en_hash, cn_hash) in pins.items():
        matches = [v for v in candidates.get(key, ()) if digest(v) == cn_hash]
        if key in existing or len(matches) != 1 or digest(english.get(key, "")) != en_hash:
            raise ValueError("Review changed strategy or tutorial: " + key)
        result[key] = help_text(key, english[key], matches[0])
    return result


def place_names(english, existing, glossary):
    """Cover paired area/dungeon titles only where the full source label matches."""
    result = {}
    for key, title in english.items():
        if key in existing or not re.fullmatch(r"MST_(?:AREA|DUNGEONS)_NAME_\d+", key):
            continue
        if title in glossary:
            if not safe(title, glossary[title]):
                raise ValueError("Incorrect area title: " + key)
            result[key] = glossary[title]
    return result


def regional_text(english, existing, reviewed):
    """Corresponding Mainland rows are missing text, malformed, or a different event."""
    patches = {}
    for key, (fingerprint, text) in reviewed.items():
        if (key in existing or not key.startswith("MST_") or not PLAIN_KEY.fullmatch(key)
                or digest(english.get(key, "")) != fingerprint or not safe(english[key], text, 8192)):
            raise ValueError("Review regional r54 display text: " + key)
        patches[key] = text
    return patches


# Use the unambiguous Mainland rendering of a repeated condition, never the
# most frequent answer to an ID collision. Turn counts refer to different scopes.
CHALLENGES = {
    "Complete the quest": "完成任务", "Clear the quest": "完成任务",
    "No continues": "禁止接关", "Clear without continuing": "禁止接关",
    "No items": "不使用道具", "Clear without using items": "不使用道具",
    "Clear without an ally being KO'd": "战斗时无队员陷入无法战斗状态",
    "Clear without any allies being KO'd": "战斗时无队员陷入无法战斗状态",
}


def challenge_text(source):
    text = CHALLENGES.get(source.replace("’", "'"))
    if text:
        return text
    m = re.fullmatch(r"Clear (the final battle )?within ([1-9]\d{0,2}) turns?", source)
    if m:
        target = "完成最终战斗" if m[1] else "通关"
        return f"在{to_fullwidth_display(m[2])}回合内{target}"
    chain = re.fullmatch(r"Activate an element chain (\d+) times or more in 1 turn", source)
    if chain:
        return "在１回合内发动至少" + to_fullwidth_display(chain[1]) + "次属性连锁"


def battle_variants(english, previous, added):
    """Variants A, B, etc. must have exactly the parent's English name."""
    matched = {}
    for key, source in english.items():
        if key in previous or key in added:
            continue
        variant = re.fullmatch(r"(MST_MONSTER_NAME_\d+)[A-Z]", key)
        if variant and english.get(variant[1]) == source:
            text = previous.get(variant[1]) or added.get(variant[1])
        elif re.fullmatch(r"MST_CHALLENGE_NAME_\d+", key):
            text = challenge_text(source)
        else:
            continue
        if text and "测试" not in text and safe(source, text, 8192):
            matched[key] = text
    return matched


def preserve_quest_lists(english, entries):
    # The client splits these parameters on literal commas before displaying
    # the individual goals. Do not turn separators into visible punctuation.
    for key in list(entries):
        if not key.startswith("MST_QUESTSUB_TARGET_PARAM_"):
            continue
        source, text = english[key], entries[key]
        if source.count(",") != text.count("，"):
            del entries[key]
            continue
        entries[key] = text.replace("，", ",")

# Only the r54 rows whose local index provides a specific display name and
# whose master title is a generic "Featured Summon" or "Step Up Summon".
BANNER_ORDER = "a70333beba02da5f306df73785c35c4f7e9a727a4a4fd76bc40c9b06d0fc557d"


def localized_banner_titles(english, current, banners, terms):
    selected = [b for b in banners if b.get("name_override") and
                current.get("MST_GACHA_NAME_" + str(b["id"])) in ("精选召唤", "Ｓｔｅｐ Ｕｐ 召唤")]
    identity = sorted((str(b["id"]), b["name"], str(b["detail_id"])) for b in selected)
    encoded = json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()
    if hashlib.sha256(encoded).hexdigest() != BANNER_ORDER:
        raise ValueError("Recheck the r54 banner, detail and featured-unit associations")
    units = defaultdict(set)
    for key, source in english.items():
        if key in current and re.fullmatch(r"MST_UNIT_NAME_\d+", key):
            units[source].add(current[key])
    names = {s: next(iter(v)) for s, v in units.items() if len(v) == 1}
    glossary = terms["terms"] | {"March on Ifrit": "讨伐伊弗利特", "March on Titan": "讨伐泰坦"}
    result = {}
    for banner in selected:
        source = banner["name"]
        key = "MST_GACHA_NAME_" + str(banner["id"])
        detail = "MST_GACHA_DETAIL_NAME_" + str(banner["detail_id"])
        if english.get(key) not in {"Featured Summon", "Step Up Summon"}:
            raise ValueError("Unexpected generic summon title: " + key)
        translated = current.get(detail) if english.get(detail) == source else None
        title = translated or terms["exact"].get(digest(source)) or summon_title(source, names, glossary)
        if not title or not safe(source, title):
            raise ValueError("Missing or invalid title for " + key)
        if english[key] == "Step Up Summon":
            title = title.removesuffix("精选召唤") + "阶梯召唤"
        result[key] = title
    return result


def step_titles(english, catalog):
    """Translate display-only step labels after identifying named banners."""
    result = {}
    for key, old in catalog.items():
        if not key.startswith(("MST_GACHA_NAME_", "MST_GACHA_DETAIL_NAME_", "MST_GACHA_EXPLAIN_SHORT_")):
            continue
        source = english.get(key, "")
        if "ＳＴＥＰ" not in old.upper() or not re.search(r"\bstep\b", source, re.I):
            continue
        title = old
        if re.search(r"\bstep[ -]up summon\b", source, re.I):
            title = re.sub("ＳＴＥＰ ＵＰ ?召唤", "阶梯召唤", title, flags=re.I)
        step = re.search(r"\bstep (\d+)\)?$", source, re.I)
        if step:
            count = to_fullwidth_display(step[1])
            title = re.sub(rf"ＳＴＥＰ ?{count}(?=）?$)", f"第{count}阶", title, flags=re.I)
        if title != old and safe(source, title):
            result[key] = title
    return result


SPECIAL_QUEST = re.compile(r"MST_SPCHALLENGE_(NAME|DES|SYS_DES|SCHEDULE_NAME)_\d+")


def special_quests(english, available, glossary, base):
    """Feed both the native task list and the separate offline WebView resource."""
    pages, localized, additions, seen = {}, {}, {}, set()
    for key, source in english.items():
        match = SPECIAL_QUEST.fullmatch(key)
        if not match:
            continue
        text = available.get(key)
        if text is None and source != "N/A":
            fingerprint = digest(source)
            text = glossary.get(fingerprint)
            # The old page has a </type> closer for a <span> and some
            # instructions end without closing the final font size span.
            # Preserve the exact original on the English side.
            expected = source.replace("</type>", "</span>")
            if (expected.count("<font ") == 1 and "</font>" not in expected
                    and re.search(r'<font size=(?:4|"4")>', expected)):
                expected += "</font>"
            if not text or not safe(expected, text, 8192):
                raise ValueError("Review changed or missing special quest: " + key)
            seen.add(fingerprint)
            additions[key] = text
        if match[1] == "SCHEDULE_NAME":
            continue
        pages[key] = source
        if text:
            localized[key] = text
    if seen != glossary.keys():
        raise ValueError("Stale r54 quest translations")
    for key, original in base["en"].items():
        if key not in pages or original.strip() != pages[key].strip():
            raise ValueError("Unmatched prior quest source: " + key)
        pages[key] = original
    for key, prior in base["zh-CN"].items():
        if localized.get(key) != prior:
            raise ValueError("Review change to prior quest page: " + key)
    return additions, {"en": pages, "zh-CN": localized}


def proofread_details(pages, edits):
    result = {}
    for key, (reference, previous, label) in edits.items():
        before = pages["zh-CN"].get(key, "")
        if (not SPECIAL_QUEST.fullmatch(key) or digest(before) != previous
                or digest(pages["en"].get(key, "")) != reference or not safe(before, label, 8192)):
            raise ValueError("Recheck bilingual quest correction: " + key)
        result[key] = label
    return result


def run(args, convert):
    if args.output.resolve() == args.base.resolve():
        raise ValueError("Keep the prior catalogue intact")
    metadata = load_manifest_cache_from_paths(args.manifest)
    refs = get_latest_files(args.inputs / "zh")
    main, = (token for token, row in metadata.items() if row["table"] == UI_TABLE)
    main_rows = unique_pairs(rows_of(args.packs / "Ver265_0ThfQQWd.dat", metadata[main]))
    english_ui = {k: t[0] for k, t in main_rows.items()}
    archived_ui = unique_pairs(rows_of(refs[main][1], metadata[main]))
    mainland = mainland_rows(args.inputs / "cn/main.csv")
    master = load(args.base / "mst-text.json")
    unit_ui = load(args.base / "unit-ui.json")
    navigation = load(args.navigation)
    for group in (unit_ui, navigation):
        for key, value in group.items():
            if key in english_ui and key not in SPECIAL and not key.startswith(("LANGUAGE_", "MST_")):
                revised = simplified_prose(value)
                if revised != value and safe(english_ui[key], revised):
                    group[key] = revised
    widgets = shared_labels(english_ui, unit_ui | navigation, load(LOCALE / "r54-shared-ui.json"))
    for group in (unit_ui, navigation):
        group.update({k: widgets[k] for k in group.keys() & widgets.keys()})
    prior = unit_ui | load(args.options) | navigation | load(args.npc_names)
    protected = master.keys() | prior.keys()
    patches, sources = ui_catalog(english_ui, mainland, archived_ui, protected,
                                  load(LOCALE / "official-ui.json"), convert)
    for key, value in patches.items():
        revised = simplified_prose(value)
        if revised != value and safe(english_ui[key], revised):
            patches[key] = revised
    # Include safe r54 labels previously limited to individual scenes. Do
    # not register literal names, locale identifiers, game data or player strings.
    shared = {k: v for k, v in prior.items()
              if k in english_ui and k not in SPECIAL and not k.startswith(("LANGUAGE_", "MST_"))
              and PLAIN_KEY.fullmatch(k) and safe(english_ui[k], v)}
    english = english_index((args.packs / "mst_text.bin").read_bytes(), include=lambda key: True)
    existing = master | prior
    more, tables, ambiguous = archive_catalog(english, refs, metadata, existing, convert)
    local = mainland_catalogue(args.inputs / "cn/mstdata.zip", metadata, english)
    evidence = mainland_supplement(english, existing, more, local, load(LOCALE / "official-master.json"))
    unclaimed = set(local) - existing.keys() - more.keys()
    help_rows = mainland_help(english, existing.keys() | more.keys(), local, load(LOCALE / "official-help.json"))
    more.update(help_rows)
    regional = regional_text(english, existing.keys() | more.keys(), load(LOCALE / "official-regional.json"))
    more.update(regional)
    extra = place_names(english, existing.keys() | more.keys(), load(LOCALE / "official-places.json"))
    more.update(extra)
    repeats = same_family(english, existing, more)
    more.update(repeats)
    variants = battle_variants(english, existing, more)
    more.update(variants)
    preserve_quest_lists(english, more)
    descriptions = equivalent_descriptions(english, master | more, local)
    changes, terms = normalize_names(english, master | more | descriptions, local, load(LOCALE / "official-terms.json"))
    banners = localized_banner_titles(english, master | changes, load(args.summon_index)["banners"],
                                      load(LOCALE / "shop-terms.json"))
    if more.keys() & (protected | patches.keys()) or patches.keys() & protected:
        raise ValueError("Unexpected overlap with existing display entries")
    output = master | more | descriptions | changes | banners
    steps = step_titles(english, output)
    output.update(steps)
    quest_entries, quest_pages = special_quests(
        english, output | prior, load(LOCALE / "official-quests.json"), load(args.quest_details))
    more.update(quest_entries)
    output.update(quest_entries)
    corrections = proofread_details(quest_pages, load(LOCALE / "official-quest-edits.json"))
    output.update(corrections)
    quest_pages["zh-CN"].update(corrections)
    panels = panel_labels(english, output, load(LOCALE / "r54-panels.json"))
    if panels.keys() & prior.keys():
        raise ValueError("A navigation entry already owns a panel label")
    more.update({k: t for k, t in panels.items() if k not in master})
    output.update(panels)
    reviewed = {}
    for topic in ("dollhouse", "quests", "monsters", "monster-skills", "events", "rewards", "challenges",
                  "battle-hints"):
        labels = additions(english, output.keys() | prior.keys(), load(LOCALE / f"r54-{topic}.json"))
        reviewed[topic] = len(labels)
        more.update(labels)
        output.update(labels)
    actors = canonical_actors(english, output)
    output.update(actors)
    prose = prose_changes(english, output)
    output.update(prose)
    terms_review = catalog_terms(english, output)
    output.update(terms_review)
    for key in (prose.keys() | terms_review.keys()) & quest_pages["zh-CN"].keys():
        quest_pages["zh-CN"][key] = output[key]
    active = output | prior
    missing = {key for key, value in english_ui.items() if key not in protected and key not in patches
               and visible(value) and re.search(r"[a-zA-Z]{2,}", TAG.sub("", value))}
    available = set(mainland) & english_ui.keys()
    report = {
        "mainland_csv": len(mainland), "mainland_current_keys": len(available),
        "mainland_already_covered": len(available & protected),
        "mainland_new_covered": len(available & patches.keys()),
        "ui_additions": len(patches), "new_ui_by_source": dict(Counter(sources.values())),
        "shared_prior_ui": len(shared), "master_additions": len(more),
        "master_same_family": len(repeats), "master_conflicts": ambiguous,
        "mainland_master": dict(evidence), "battle_name_variants": sum(k.startswith("MST_MONSTER_NAME_") for k in variants),
        "challenge_variants": sum(k.startswith("MST_CHALLENGE_NAME_") for k in variants),
        "named_summons": len(banners), "step_labels": len(steps), "reference_tables": len(tables) + 1,
        "quest_additions": len(quest_entries), "quest_pages": len(quest_pages["zh-CN"]),
        "quest_page_keys": len(quest_pages["en"]), "quest_corrections": len(corrections),
        "panel_labels": len(panels),
        "r54_reviewed": reviewed, "catalog_terms": len(terms_review), "shared_widgets": len(widgets),
        "npc_unit_names": len(actors), "simplified_prose": len(prose),
        "mainland_help": len(help_rows), "area_names": len(extra),
        "regional_corrections": len(regional), "terminology": terms, "mainland_prose": len(descriptions),
        "prior_master_changes": sum(output[k] != value for k, value in master.items()),
        "mainland_master_matching": len(local),
        "mainland_master_no_translation": sorted(unclaimed - more.keys()),
        "mainland_master_exact": sum(active.get(k) in choices for k, choices in local.items()),
        "mainland_master_covered": sum(bool(HAN.search(active.get(k, ""))) for k in local),
        "remaining_ui": sorted(missing), "tables": tables,
        "retained_english_keys_from_cn": sorted(available - protected - patches.keys()),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    for name, obj in (("official-ui", shared | patches), ("mst-text", output), ("official-coverage", report),
                      ("official-ui-sources", sources), ("quest-details", quest_pages), ("unit-ui", unit_ui)):
        (args.output / (name + ".json")).write_text(
            json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return {k: v for k, v in report.items() if k not in (
        "tables", "remaining_ui", "retained_english_keys_from_cn", "mainland_master_no_translation")}


if __name__ == "__main__":
    from opencc import OpenCC

    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("inputs", "packs", "manifest", "base", "navigation", "npc-names", "summon-index",
                 "quest-details", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--options", type=Path, default=LOCALE / "options.json")
    cc = OpenCC("t2s")
    print(json.dumps(run(parser.parse_args(), lru_cache(maxsize=32000)(cc.convert))))
