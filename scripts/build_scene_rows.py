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
from puzzle_scenes import EVENT, MAP, controls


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


def generate(cache, convert, speakers, edits, field, puzzles=None):
    puzzles = puzzles or {}
    puzzle_rows = set()
    exact, inside, names = references(cache, lru_cache(maxsize=60000)(convert))
    chosen = {}
    conflicts = set()
    missing = {}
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
                    if section == "earlier" and cols[9] and cols[9] != en:
                        continue
                    plain = body(en)
                    puzzle = EVENT.fullmatch(path) and not teller and digest(row) in puzzles
                    hidden = teller and plain == "???"
                    if not puzzle and not hidden and (
                            not plain or FILLER.fullmatch(plain) or not re.search(r"[a-zA-Z]", plain)):
                        continue
                    if len(row.encode("utf8")) > 65535 or broken(en):
                        continue
                    norm = canonical(en)
                    mark = ("teller:" if teller else "line:") + digest(en)
                    source, text = exact.get((path, name, key, norm), ("", None))
                    if puzzle:
                        source, text = "dollhouse", puzzles[digest(row)]
                        puzzle_rows.add(digest(row))
                        # Letter puzzles intentionally retain their individual kana.
                        if (not text.strip() or broken(text) or text != to_fullwidth_display(text)
                                or controls(en) != controls(text)):
                            raise ValueError("Invalid Dollhouse prompt " + digest(row))
                    elif hidden:
                        source, text = "unknown_speaker", "？？？"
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
                    if text and not puzzle and not applicable(en, text):
                        if source in ("review", "speaker"):
                            raise ValueError("Invalid reviewed scene row: " + mark)
                        text = None
                    if text:
                        if chosen.setdefault(row, text) != text:
                            conflicts.add(row)
                    else:
                        missing.setdefault(mark, [en, []])[1].append([path, name, key])
                    records.append((row, path, group, teller, section, source, mark))
    if used != edits.keys():
        raise ValueError("Unmatched scene amendments: " + ", ".join(sorted(edits.keys() - used)))
    if puzzle_rows != puzzles.keys():
        raise ValueError("Unknown Dollhouse line: " + ", ".join(sorted(puzzles.keys() - puzzle_rows)))
    for key in conflicts:
        del chosen[key]
    totals = Counter()
    by_source, by_group = Counter(), defaultdict(Counter)
    paths = set()
    for row, path, group, teller, section, source, mark in records:
        totals["candidate_rows"] += 1
        by_group[group]["candidates"] += 1
        if row not in chosen:
            continue
        paths.add(path)
        totals["speaker_rows" if teller else "dialogue_rows"] += 1
        totals["existing_pack_rows" if section == "earlier" else "additional_pack_rows"] += 1
        by_source[source or "identical"] += 1
        by_group[group]["localized"] += 1
    totals["packs"] = len(paths)
    totals["distinct_rows"] = len(chosen)
    totals["ambiguous_rows"] = len(conflicts)
    return chosen, dict(totals, by_source=by_source, by_group=by_group), missing


def build(cache, destination):
    from opencc import OpenCC
    material = json.loads(checked(cache.read_bytes()))
    data, stats, missing = generate(material, OpenCC("t2s").convert, load(LOCALE / "speaker-names.json"),
                                    load(LOCALE / "scene-edits.json"), load(LOCALE / "official-field.json"),
                                    load(LOCALE / "dollhouse-lines.json"))
    destination.mkdir(exist_ok=True, parents=True)
    (destination / "scene-rows.json").write_bytes(document(data))
    (destination / "scene-coverage.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf8")
    (destination / "scene-unmatched.json").write_bytes(document(missing))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.cache, args.output), ensure_ascii=False))
