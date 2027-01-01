"""Build a display-only Chinese story dictionary for the pinned r54 scripts."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re

from build_shop_catalog import digest, load
from ffbe_cpk import to_fullwidth_display
from prepare_story_rows import checked, document
from prepare_script_anchors import checked_anchors
from puzzle_scenes import EVENT, MAP, controls, packed_prompts
from script_matches import RECAP, archive_text, native, recap_index, recap_text
from scene_inventory import check_numbered, check_story_events, inventory
from r54_display import simplified_prose


LOCALE = Path(__file__).resolve().parents[1] / "locales/zh-CN"
TAG = re.compile(r"<[^<>]*>")
LAYOUT = re.compile(r"<(?:br|wait=[0-9]{1,3})>")
MARKS = re.compile(r"<[^<>]*>|%(?:\d+\$)?[dsuf]|{\d+}")
SPEAKER = re.compile(r"<name(?:_npc)?=\d+>")
HAN = re.compile(r"[\u3400-\u9fff]")
KANA = re.compile(r"[ぁ-んァ-ヺゝゞ々ヾ]")
# These Japanese forms are common even in labels without kana.
JAPANESE = re.compile(r"[戦闘竜剣姉図団鉄帰気発拠転変覚関読実広専騒抜辺撃権伝沢経円栄顔県観桜歳駅対薬]")
PUNCT = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "—": "--"})
SPACE = re.compile(r"\s+")
ASCII_WORDS = re.compile(r"(?:[a-zA-Z]{3,}\s+){2,}[a-zA-Z]{3,}")
FILLER = re.compile(r"(?:test\d*|dummy|placeholder|debug|xxx|none|null|n/a|tbd|not used|[-?？_.*\s]+)", re.I)


def body(text):
    return TAG.sub("", text).strip()


def canonical(line):
    # Allow typographic variants and language-specific line/voice timings.
    # No fuzzy text, translation by position or case-insensitive name matches.
    return SPACE.sub(" ", LAYOUT.sub(" ", line.translate(PUNCT))).strip()


def hard(text):
    return MARKS.findall(LAYOUT.sub("", text))


def broken(text):
    return any(ch in text for ch in ("\0", "^", "\ufffd", "\r", "\n", "://")) or any(
        ch in TAG.sub("", text) for ch in "<>")


def trustworthy(text):
    plain = body(text)
    return bool(HAN.search(plain) and not (KANA.search(plain) or ASCII_WORDS.search(plain)
                                         or broken(text) or "{{" in plain))


def applicable(en, text):
    if not text or broken(text) or hard(en) != hard(text):
        return False
    if len(text.encode("utf8")) > 8192 or text != to_fullwidth_display(text):
        return False
    return text != en and bool(body(text)) and not KANA.search(body(text))


def clean_reference(english, translated, convert):
    if not trustworthy(translated) or hard(english) != hard(translated):
        return None
    # Keep all control tags byte-for-byte. In particular the Chinese edition
    # often has its own line breaks and short pauses around an ellipsis.
    parts = re.split(r"(<[^<>]*>)", translated)
    clean = "".join(line if i % 2 else to_fullwidth_display(convert(line)) for i, line in enumerate(parts))
    # Repeated 的 is a source typo in some labels. 目的的 is grammatical.
    clean = re.sub("(?<!目)的的", "的", clean).replace("啊ー啊", "啊——啊")
    return clean.replace("米莉埃塔", "米莉耶塔").replace("阿乌露", "奥尔")


def roles(table):
    """Exclude whole Japanese dialogues, including their kana-free interjections."""
    cn = kana = 0
    for _, label in table.values():
        v = body(label)
        if KANA.search(v):
            kana += 1
        elif HAN.search(v):
            cn += 1
    return not kana or cn >= 4 * kana


def add_reference(unique, en, text):
    if unique.setdefault(en, text) != text:
        unique[en] = None


def sources(cache, convert):
    for path, tables in cache["installed"].items():
        for name, rows in tables.items():
            teller = name.endswith("_teller_sg.txt")
            installed = {key: line.split("^")[1:3] for key, line in rows.items()}
            archive = cache["references"].get(path, {}).get(name, {})
            for origin, entries in (("global", archive), ("r54", installed)):
                if not roles(entries):
                    continue
                for key, (en, zh) in entries.items():
                    if not en or en == zh or JAPANESE.search(zh):
                        continue
                    # Some repair packs reuse an old Chinese place name for a
                    # newly inserted confirmation question or menu option.
                    if origin == "r54" and key in archive and canonical(archive[key][0]) != canonical(en):
                        continue
                    text = clean_reference(en, zh, convert)
                    if text:
                        yield path, name, teller, origin, key, en, text


def references(cache, convert):
    exact, inside, names = {}, {}, {}
    for path, name, teller, origin, key, en, text in sources(cache, convert):
        norm = canonical(en)
        if not norm:
            continue
        exact.setdefault((path, name, key, norm), (origin, text))
        add_reference(inside, (path, name, norm), text)
        if teller:
            add_reference(names, en, text)
    return exact, inside, names


# Keys are the SHA-256 prefixes of the complete r54 source rows. Correct only
# the display copy. The lookup key and the English fallback keep the original.
PAUSE_TYPOS = {
    "d62e6ceab0252259": ("<wait-20>", "<wait=20>"),
    "efdee8ad4cc0d461": ("<wait-30>", "<wait=30>"),
    "7d91ed83f0c42847": ("<wait110>", "<wait=110>"),
    "a7aa32e8f7e5ca13": ("<wait120>", "<wait=120>"),
    "e4b851b74646f82d": ("<wait40>", "<wait=40>"),
    "58eb7b4d72ef31e6": ("<wait40>", "<wait=40>"),
    "18a966d9b6e7d8d2": ("<wait100>", "<wait=100>"),
    "b1c1083726e8b9a9": ("<wait0=110>", "<wait=110>"),
}
BROKEN_BRACKETS = {
    "f891cd3f0d32666c": ("<br<invalid_touchwait>", "<br><invalid_touchwait>"),
    "ee92ca56c434dbdd": ("<<wait=140>", "<wait=140>"),
    "201c32423cb291e7": ("<wait=60 ", "<wait=60> "),
    "932d492e91d550c3": ("<wait=50<", "<wait=50><"),
    "084450f4e9413aa6": ("<wait=30<", "<wait=30><"),
    "e49b61a886d28181": ("<With ", "With "),
    "3b1f374db5d526b7": ("<wait=30>>", "<wait=30>"),
    "d0444581a9d71ed6": ("<wait=60<", "<wait=60><"),
    "f5a886b28a051708": ("<wait=60<", "<wait=60><"),
    "b87e3a7ae02425e9": ("<wait=60<", "<wait=60><"),
    "e074535d7b195631": ("<wait=45<", "<wait=45><"),
}


# In SPR35 the same raw teller 300001 is reused for an actual soldier
# in SPR34. Bind just these six replies to Elle's existing NPC entry.
ELLE_REPLIES = {
    "05fd4c5a25302513", "f41a1e592d51f489", "c7b069f6a6c55394",
    "0f820b2f7a85bedc", "c84e769e237b9bec", "6230bebef65e9ca7",
}


def corrected_source(key, en):
    repair = PAUSE_TYPOS.get(key) or BROKEN_BRACKETS.get(key)
    if key in ELLE_REPLIES:
        repair = ("<name=300001>", "<name_npc=100002600>")
    if not repair:
        return en
    if en.count(repair[0]) != 1:
        raise ValueError("Review damaged source marker: " + key)
    return en.replace(*repair)


def check_quiz_colors(source, translation):
    """Keep the player's red/green/blue portals aligned with the original answers."""
    colors = {"red": "红", "green": "绿", "blue": "蓝"}
    order = re.findall(r"(red|green|blue):", source, re.I)
    if len(order) < 2:
        return
    lines = [s.strip() for s in translation.split("<br>") if body(s)]
    if len(lines) != len(order) or any(
            not re.fullmatch(colors[color.lower()] + "：.+", TAG.sub("", line))
            for line, color in zip(lines, order)):
        raise ValueError("Check the order and layout of the colored quiz answers")


def chapter_edits(cache, book, *, revisions=False):
    """Anchor authored lines to one pack, table, row ID and all source columns."""
    result = {}
    for path, entries in book.items():
        m = re.fullmatch(r"common_lang/sd/(map|event)[2-5]?/(?:(?:sub|floor|chara|SPR)?[0-9]+|SP[0-9]?|SG|rtg|digest|ex)/Ver[0-9]+_([0-9]+)\.cpk", path)
        if not m:
            raise ValueError("Unexpected chapter path: " + path)
        name = "map_text_sg.txt" if m[1] == "map" else m[2] + "_event_text_sg.txt"
        tables = cache["earlier"].get(path, {})
        if not revisions:
            tables = cache["installed"].get(path, tables)
        original = tables.get(name, {})
        for key, (expected, text) in entries.items():
            row = original.get(key)
            if "/event/SG/" in path:
                # Short stories can also carry a map table in the event pack.
                other = tables.get("map_text_sg.txt", {}).get(key)
                if other and digest(other) == expected:
                    if row and digest(row) == expected:
                        raise ValueError("Ambiguous short-story table: " + path)
                    row = other
            if not row or digest(row) != expected:
                raise ValueError(f"Review source for {path}:{key}")
            fields = row.split("^")
            if len(fields) not in (7, 8, 9, 10) or fields[0] != key or not fields[1]:
                raise ValueError(f"Invalid chapter row: {path}:{key}")
            translated = len(fields) == 10 and fields[9] not in ("", fields[1])
            if revisions and (not translated or fields[9] == text):
                raise ValueError(f"Expected a changed previous translation: {path}:{key}")
            if translated and not revisions:
                raise ValueError(f"Chapter row already has a translation: {path}:{key}")
            # Validate the approved display source, including pinned repairs,
            # then allow only discretionary line wrapping.
            en = corrected_source(expected, fields[1])
            if any(p in path for p in ("/event/SP2/", "/event4/SP7/", "/map4/SP7/")):
                check_quiz_colors(en, text)
            if broken(en) or not applicable(en, text) or controls(en) != controls(text):
                raise ValueError(f"Unexpected chapter controls or display text at {path}:{key}")
            if result.setdefault(row, text) != text:
                raise ValueError(f"Duplicate row with different translations at {path}:{key}")
    return result


def restore_tellers(cache, book):
    """Use the original speaker ID when the old translation references a missing one."""
    corrected = {}
    for path, keys in book.items():
        match = re.fullmatch(r"common_lang/sd/event/(?:sub)?[0-9]+/Ver[0-9]+_([0-9]+)\.cpk", path)
        if not match:
            raise ValueError("Invalid speaker repair path: " + path)
        table = cache["earlier"].get(path, {})
        names = table.get(match[1] + "_event_teller_sg.txt", {})
        lines = table.get(match[1] + "_event_text_sg.txt", {})
        entries = corrected.setdefault(path, {})
        for key, signature in keys.items():
            row = lines.get(key, "")
            fields = row.split("^")
            if digest(row) != signature or len(fields) != 10:
                raise ValueError(f"Review previous speaker row at {path}:{key}")
            current = re.findall(r"<name=(3[0-9]{5})>", fields[1])
            stale = re.findall(r"<name=(2[0-9]{5})>", fields[9])
            if (len(current) != 1 or len(stale) != 1 or current[0] not in names or stale[0] in names):
                raise ValueError(f"Ambiguous speaker repair at {path}:{key}")
            text = fields[9].replace("<name=" + stale[0] + ">", "<name=" + current[0] + ">")
            entries[key] = [signature, text]
    return chapter_edits(cache, corrected, revisions=True)


def mainland_wording(text):
    """Mainland wording in dialogue only. Do not touch tags or formatted identifiers."""
    text = simplified_prose(text)
    if not re.search(r"Ｇ[Ｉｉ][Ｌｌ]", text) or "://" in text or "\\" in TAG.sub("", text):
        return text
    def revise(match):
        if match[0].startswith("<"):
            return match[0]
        return re.sub("Ｇ[Ｉｉ][Ｌｌ]", "金币", match[0])
    return re.sub(r"<[^<>]*>|[^<>]+", revise, text)


def add_matches(cache, anchors, chosen, records, conflicts, convert):
    """Fill remaining gaps, never override an existing choice or a known conflict."""
    index = recap_index(cache, anchors, chosen)
    candidates, origin = {}, {}

    @lru_cache(maxsize=None)
    def valid_table(path, file):
        return roles(cache["references"][path][file])

    def render(source, translated):
        if JAPANESE.search(translated):
            return None
        return clean_reference(source, translated, convert)

    for row, path, _, teller, section, _, _, name in records:
        if section != "installed" or teller or row in chosen or row in conflicts:
            continue
        key, en = row.split("^", 2)[:2]
        if RECAP.fullmatch(path):
            current = native(anchors["installed"].get(path, {}), name, key)
            text = recap_text(index, current, key, en)
            source = "recap"
        else:
            text = archive_text(cache, anchors, path, name, key, en, render, valid_table)
            source = "same_original"
        if (text and applicable(en, text) and controls(en) == controls(text)
                and not re.search(r"※|[Ａ-Ｚａ-ｚ]{6,}", body(text))):
            add_reference(candidates, row, text)
            origin[row] = source
    for row, value in candidates.items():
        if value is not None:
            chosen[row] = value
        else:
            del origin[row]
    return origin


def generate(cache, convert, speakers, edits, field, puzzles=None, chapters=None, resolutions=None, anchors=None):
    puzzles = puzzles or {}
    chapters = chapters or {}
    resolutions = resolutions or {}
    puzzle_rows = set()
    exact, inside, names = references(cache, lru_cache(maxsize=60000)(convert))
    chosen = {}
    conflicts = set()
    missing = {}
    wording = set()
    used = set()
    records = []
    for section in ("earlier", "installed"):
        for path, tables in cache[section].items():
            group = path.split("/")[2]
            for name, lines in tables.items():
                teller = name.endswith("_teller_sg.txt")
                if not teller and MAP.fullmatch(path):
                    continue
                for key, row in lines.items():
                    cols = row.split("^")
                    en = cols[1]
                    polish = None
                    if section == "earlier" and cols[9] and cols[9] != en and row not in chapters:
                        polish = None if teller else mainland_wording(cols[9])
                        if not polish or polish == cols[9] or not applicable(en, polish):
                            continue
                    plain = body(en)
                    puzzle = EVENT.fullmatch(path) and not teller and digest(row) in puzzles
                    hidden = teller and plain == "???"
                    authored = not teller and row in chapters
                    if not puzzle and not hidden and not authored and (
                            not plain or FILLER.fullmatch(plain) or not re.search(r"[a-zA-Z]", plain)):
                        continue
                    if len(row.encode("utf8")) > 65535 or (not authored and broken(en)):
                        continue
                    norm = canonical(en)
                    mark = ("teller:" if teller else "line:") + digest(en)
                    # A localized speaker may disagree with the unit and NPC
                    # tables. Pin such corrections to the *entire* source row.
                    fixed_name = "teller-row:" + digest(row) if teller else None
                    source, text = exact.get((path, name, key, norm), ("", None))
                    if polish:
                        source, text = "wording", polish
                        wording.add(row)
                    elif authored:
                        source, text = "chapter", chapters[row]
                    elif puzzle:
                        source, text = "dollhouse", puzzles[digest(row)]
                        puzzle_rows.add(digest(row))
                        # Letter puzzles intentionally retain their individual kana.
                        if (not text.strip() or broken(text) or text != to_fullwidth_display(text)
                                or controls(en) != controls(text)):
                            raise ValueError("Invalid Dollhouse prompt " + digest(row))
                    elif hidden:
                        source, text = "unknown_speaker", "？？？"
                    elif fixed_name and fixed_name in edits:
                        source, text = "review", edits[fixed_name]
                        used.add(fixed_name)
                    elif mark in edits and (not teller or not text):
                        source, text = "review", edits[mark]
                        used.add(mark)
                    elif teller and en in speakers:
                        source, text = "speaker", speakers[en]
                    elif not text and inside.get((path, name, norm)):
                        source, text = "same_table", inside[path, name, norm]
                    elif not text and teller and names.get(en):
                        source, text = "same_name", names[en]
                    elif not text and digest(en) in field:
                        source, text = "field", field[digest(en)]
                    source_text = corrected_source(digest(row), en) if authored else en
                    if text and not puzzle and not applicable(source_text, text):
                        if source in ("review", "speaker", "chapter"):
                            raise ValueError("Invalid reviewed scene row: " + mark)
                        text = None
                    if text:
                        if not authored and "<wait" in en:
                            typo = PAUSE_TYPOS.get(digest(row))
                            if typo:
                                text = text.replace(*typo)
                        if chosen.setdefault(row, text) != text:
                            conflicts.add(row)
                    records.append((row, path, group, teller, section, source, mark, name))
    if used != edits.keys():
        raise ValueError("Unmatched scene amendments: " + ", ".join(sorted(edits.keys() - used)))
    if puzzle_rows != puzzles.keys():
        raise ValueError("Unknown Dollhouse line: " + ", ".join(sorted(puzzles.keys() - puzzle_rows)))
    resolved = set()
    for key in conflicts:
        marker = digest(key)
        if marker not in resolutions:
            del chosen[key]
            continue
        text = resolutions[marker]
        source = key.split("^")[1]
        if not applicable(source, text) or controls(source) != controls(text):
            raise ValueError("Invalid reviewed conflict: " + marker)
        chosen[key] = text
        resolved.add(marker)
    if resolved != resolutions.keys():
        raise ValueError("Unmatched reviewed conflict")
    if not chapters.keys() <= chosen.keys():
        raise ValueError("Missing or conflicting authored chapter text")
    added = add_matches(cache, anchors, chosen, records, conflicts, convert) if anchors else {}
    for row, text in chosen.items():
        revised = mainland_wording(text)
        if revised != text:
            if hard(revised) != hard(text) or controls(revised) != controls(text):
                raise ValueError("Unexpected control change while normalizing a line")
            chosen[row] = revised
            wording.add(row)
    totals = Counter()
    by_source, by_group = Counter(), defaultdict(Counter)
    paths = set()
    for row, path, group, teller, section, source, mark, name in records:
        totals["candidate_rows"] += 1
        by_group[group]["candidates"] += 1
        if row not in chosen:
            key, en = row.split("^", 2)[:2]
            missing.setdefault(mark, [en, []])[1].append([path, name, key])
            continue
        paths.add(path)
        totals["speaker_rows" if teller else "dialogue_rows"] += 1
        totals["existing_pack_rows" if section == "earlier" else "additional_pack_rows"] += 1
        by_source[added.get(row) or source or "identical"] += 1
        by_group[group]["localized"] += 1
    totals["packs"] = len(paths)
    totals["distinct_rows"] = len(chosen)
    totals["ambiguous_rows"] = len(conflicts) - len(resolved)
    totals["resolved_conflicts"] = len(resolved)
    totals["authored_chapter_keys"] = len(chapters)
    totals["matched_keys"] = dict(Counter(added.values()))
    totals["mainland_wording"] = len(wording)
    return chosen, dict(totals, by_source=by_source, by_group=by_group), missing


def build(cache, destination, anchors=None, story=None):
    from opencc import OpenCC
    material = json.loads(checked(cache.read_bytes()))
    companion = anchors or cache.with_name("r54-anchors.cache")
    scripts = json.loads(checked_anchors(companion.read_bytes()))
    chapters = restore_tellers(material, load(LOCALE / "restore-tellers.json"))
    stats_by_file = {"restore-tellers.json": len(chapters)}
    edited = LOCALE / "revisions"
    for file in sorted([*(LOCALE / "chapters").glob("*.json"), *edited.glob("*.json")]):
        rows = chapter_edits(material, load(file), revisions=file.parent == edited)
        for key, value in rows.items():
            if chapters.setdefault(key, value) != value:
                raise ValueError("Inconsistent chapter translations in " + file.name)
        stats_by_file[file.relative_to(LOCALE).as_posix()] = len(rows)
    data, stats, missing = generate(material, OpenCC("t2s").convert, load(LOCALE / "speaker-names.json"),
                                    load(LOCALE / "scene-edits.json"), load(LOCALE / "official-field.json"),
                                    load(LOCALE / "dollhouse-lines.json"), chapters,
                                    load(LOCALE / "scene-resolutions.json"), scripts)
    stats["authored_files"] = stats_by_file
    prompts = packed_prompts(story or destination / "official-story.tar", material,
                             load(LOCALE / "dollhouse-maps.json"))
    report = inventory(material, data, packed_maps=prompts)
    check_numbered(report)
    check_story_events(report)
    destination.mkdir(exist_ok=True, parents=True)
    (destination / "scene-inventory.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf8")
    (destination / "scene-rows.json").write_bytes(document(data))
    (destination / "scene-coverage.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf8")
    (destination / "scene-unmatched.json").write_bytes(document(missing))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--anchors", type=Path, help="Verified original scripts (default alongside --cache)")
    parser.add_argument("--story", type=Path, help="Verified official-story.tar (default inside --output)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.cache, args.output, args.anchors, args.story), ensure_ascii=False))
