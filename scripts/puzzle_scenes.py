"""r54 Dollhouse puzzles have partially blank SG rows and kana choices."""
from __future__ import annotations

import hashlib
import re
from zipfile import ZipFile

from ffbe_cpk import _TocParser, decomp_crilayla, iter_sg_records, patch_cpk_sg_zh_cn_column, to_fullwidth_display


MAP = re.compile(r"common_lang/sd/map/SP4/Ver(?:12|13)_3033010[1-8]00\.cpk")
EVENT = re.compile(r"common_lang/sd/event3/SPR36/Ver\d+_3033010[1-9]0[1-3]\.cpk")
TABLE = "map_text_sg.txt"


def map_script(blob):
    archive = _TocParser(blob)
    for entry in archive.iter_rows():
        if entry["FileName"][0] == "map_text.txt":
            start = archive.toc_idx + entry["FileOffset"][0]
            end = start + entry["FileSize"][0]
            rows = {}
            for line in decomp_crilayla(blob[start:end]).decode("utf-8-sig").splitlines():
                key, sep, text = line.partition(",")
                if sep and key.isdecimal() and text:
                    if key in rows:
                        raise ValueError("Duplicate map prompt: " + key)
                    rows[key] = text
            return rows
    raise ValueError("Missing puzzle script")


def controls(line):
    return re.findall(r"<(?!br>)[^>]+>", line)


def validate_answer(original, text):
    if (not text.strip() or any(ch in text for ch in "^|\0\r\n")
            or len(text.encode("utf8")) > 8192 or to_fullwidth_display(text) != text
            or controls(text) != controls(original)):
        raise ValueError("Invalid puzzle text or altered prompt controls")
    # A single Japanese syllable is a puzzle token. The offline English
    # column can contain a machine translation of the syllable in isolation.
    if re.fullmatch("[ぁ-んァ-ヺＡ-Ｚ]", original) and original != text:
        raise ValueError("Changed a puzzle choice")


def tables(blob):
    return {name: data for name, data, *_ in _TocParser(blob).sg_entries()}


def patch_map(blob, labels):
    script = map_script(blob)
    before = tables(blob)
    expected = []
    filled = 0
    used = set()
    for record, ending in iter_sg_records(before[TABLE].decode("utf8")):
        cols = record.split("^")
        if len(cols) != 9 or not cols[0].isdecimal():
            raise ValueError("Unexpected r54 map text format")
        key = cols[0]
        if key in labels:
            validate_answer(script[key], labels[key])
            used.add(key)
            filled += int(not cols[1])
        expected.append(record + "^" + labels.get(key, cols[1]) + ending)
    if used != labels.keys():
        raise ValueError("Unmatched puzzle labels")
    result, _ = patch_cpk_sg_zh_cn_column(blob, {TABLE: labels}, skip_unlisted=True)
    before[TABLE] = "".join(expected).encode("utf8")
    if tables(result) != before or map_script(result) != script:
        raise ValueError("Unexpected puzzle map changes")
    return result, filled


def map_additions(bundle, specs):
    if len(specs) != 8:
        raise ValueError("Review all eight puzzle maps")
    with bundle.open("r54/data-003.zip") as stream, ZipFile(stream) as pack:
        for path, spec in sorted(specs.items()):
            if not MAP.fullmatch(path) or spec["source"] != "r54/data-003.zip":
                raise ValueError("Unexpected puzzle path: " + path)
            original = pack.read("native/" + path)
            if hashlib.sha256(original).hexdigest() != spec["digest"]:
                raise ValueError("Unexpected puzzle input: " + path)
            data, filled = patch_map(original, spec["labels"])
            yield path, data, len(spec["labels"]), filled
