"""Align r54 recaps and same-version event translations using local script evidence."""
from __future__ import annotations

import re
import unicodedata


MAIN = re.compile(r"common_lang/sd/event[2-5]?/\d+/Ver\d+_\d+\.cpk")
RECAP = re.compile(r"common_lang/sd/event3/digest/Ver\d+_\d+\.cpk")
LOCAL_NAME = re.compile(r"<name=([23])(\d{5})>")
CUE = re.compile(r"<(?!br>)[^<>]+>")
SPACE = re.compile(r"[\s\u3000]+")
JAPANESE = re.compile(r"[ぁ-んァ-ヺ\u3400-\u9fff]")
WAIT = re.compile(r"<wait=\d{1,3}>")


def compact(line):
    # Keep punctuation and spelling. The same spoken text can wrap at
    # different positions or use normal versus full-width spaces.
    return SPACE.sub("", unicodedata.normalize("NFC", line.replace("<br>", "")))


def native(book, table, key):
    return book.get(table, {}).get(key, "")


def choices(index, key, text):
    if index.setdefault(key, text) != text:
        index[key] = None


def bind_speaker(original, current, translated, actors):
    """Limit renumbering to the observed 2xxxxx -> 3xxxxx migration."""
    if compact(original) == compact(current):
        return translated
    left, right = LOCAL_NAME.findall(original), LOCAL_NAME.findall(current)
    if len(left) != 1 or len(right) != 1 or left[0][0] != "2" or right[0] != ("3", left[0][1]):
        return None
    old, new = "2" + left[0][1], "3" + left[0][1]
    if old in actors or new not in actors:
        return None
    before, after = f"<name={old}>", f"<name={new}>"
    if compact(original.replace(before, after)) != compact(current):
        return None
    return translated.replace(before, after)


def projection(target, translation):
    """Transfer only text. Every pause, speaker and instruction must follow r54."""
    before, after = CUE.findall(translation), CUE.findall(target)
    if before == after:
        return translation
    if len(before) != len(after):
        return None
    if any(a != b and not (WAIT.fullmatch(a) and WAIT.fullmatch(b)) for a, b in zip(before, after)):
        return None
    stream = iter(after)
    return CUE.sub(lambda _: next(stream), translation)


def archive_text(cache, refs, path, file, key, en, render, valid_table):
    table = cache["references"].get(path, {}).get(file, {})
    if key not in table or not valid_table(path, file):
        return None
    source = native(refs["archive"].get(path, {}), file, key)
    target = native(refs["installed"].get(path, {}), file, key)
    if not source or not target or not JAPANESE.search(source):
        return None
    actors = cache["installed"][path].get(file.replace("_text_sg.", "_teller_sg."), {})
    text = bind_speaker(source, target, table[key][1], actors)
    if not text:
        return None
    text = projection(en, text)
    return render(en, text) if text else None


def keys(key, en, original):
    # The recaps do not all use the same English edition. An exact original
    # or English script match with the same row number is a strong anchor.
    # Short interjections cannot be reused by text alone after renumbering.
    eng, jp = compact(en), compact(original)
    yield "english", key, eng
    if jp and JAPANESE.search(jp):
        yield "original", key, jp
        if len(CUE.sub("", jp)) >= 8:
            yield "both", eng, jp


def recap_index(cache, refs, chosen):
    index = {}
    for section, group in (("earlier", "prior"), ("installed", "installed")):
        for path, tables in cache[section].items():
            if not MAIN.fullmatch(path):
                continue
            jp = refs[group].get(path, {})
            for file, lines in tables.items():
                if not file.endswith("_text_sg.txt"):
                    continue
                for key, row in lines.items():
                    columns = row.split("^")
                    en = columns[1]
                    zh = chosen.get(row, columns[9] if len(columns) == 10 else "")
                    if not zh or en == zh or "※" in zh:
                        continue
                    for anchor in keys(key, en, native(jp, file, key)):
                        choices(index, anchor, zh)
                    # For some third-season files r54 replaced the original
                    # Japanese script with English. Recover the original from
                    # that exact archive row only when its English still agrees.
                    previous = cache["references"].get(path, {}).get(file, {}).get(key)
                    if (previous and not JAPANESE.search(native(jp, file, key))
                            and compact(previous[0]) == compact(en)):
                        previous_jp = native(refs["archive"].get(path, {}), file, key)
                        for anchor in keys(key, en, previous_jp):
                            if anchor[0] != "english":
                                choices(index, anchor, zh)
    return index


def recap_text(index, current, key, en):
    hits = set()
    for anchor in keys(key, en, current):
        if anchor not in index:
            continue
        text = index[anchor]
        if not text:
            continue
        rendered = projection(en, text)
        if rendered:
            hits.add(rendered)
    return next(iter(hits)) if len(hits) == 1 else None
