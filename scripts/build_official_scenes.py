"""Append checked Mainland field text and r54-only shop choices to the existing story TAR."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile
import tempfile
from zipfile import ZipFile

from build_shop_catalog import digest, load
from build_unit_item_zh_cn import CONTROL, HAN, same_format
from ffbe_cpk import _TocParser, iter_sg_records, patch_cpk_sg_zh_cn_column, to_fullwidth_display
from prepare_official_inputs import MAINLAND_SHA256
from puzzle_scenes import map_additions


LOCALE = Path(__file__).resolve().parents[1] / "locales/zh-CN"
SCENE = re.compile(r"common_lang/sd/(?:map|event)/[A-Za-z0-9_]+/Ver\d+_\d+\.cpk")
COMMON_PACK = "common_lang/sd/common/Ver94_map_common_tutorial.cpk"
COMMON_HASH = "e1bd31319ad5d5a028a51598894e04d3034085b3cd3dd97253b7934d95db5a15"
COMMON_TABLE = "common_teller_sg.txt"
COLUMN = 9  # ID at column 0, original English at 1, dedicated Chinese at 9.


def records(data):
    result = {}
    for file, raw, *_ in _TocParser(data).sg_entries():
        for row, _ in iter_sg_records(raw.decode("utf-8-sig")):
            fields = row.split("^")
            if len(fields) < 3:
                continue
            pair = (file, fields[0])
            if pair in result:
                raise ValueError(f"Conflicting scene text key: {pair}")
            result[pair] = fields
    return result


def project_controls(source, local, spec):
    """Keep individually reviewed control positions from the matching Mainland line.

    One release can include extra pauses, an implicit speaker, or a trailing
    page break. Never infer positions for a different script or a new revision.
    """
    expected, indices = spec
    if not local or digest(local) != expected:
        raise ValueError("Changed Mainland scene cue")
    cues = CONTROL.findall(local)
    if (indices != sorted(set(indices)) or any(i < 0 or i >= len(cues) for i in indices)
            or [cues[i] for i in indices] != CONTROL.findall(source)):
        raise ValueError("Cue selection does not match the r54 scene")
    cursor = iter(range(len(cues)))
    return CONTROL.sub(lambda m: m[0] if next(cursor) in indices else "", local)


def field_text(source, local, glossary, convert, timing=None):
    if not source.strip() or source.lstrip().lower().startswith(("<blank>", "<na>")):
        return None, "blank"
    text = glossary.get(digest(source))
    origin = "reviewed" if text else "mainland"
    if not text:
        if not local or not HAN.search(local):
            return None, "missing"
        if "^" in local or "\0" in local:
            return None, "incompatible"
        # Retain r54's key waits, names, placeholders, timing and scene flow.
        # A pause that exists only in the old rendition can be discarded
        # when there are no waits in the original and every other tag matches.
        text = local
        if timing and digest(source) in timing:
            text = project_controls(source, text, timing[digest(source)])
            origin = "mainland_timed"
        elif "<wait=" not in source and not same_format(source, text):
            text = re.sub(r"<wait=\d+>", "", text)
        text = re.sub(r"(<[^>]+>)|([^<]+)", lambda m: m[1] or convert(m[2]), text)
        text = to_fullwidth_display(text)
    if ("^" in text or "\0" in text or re.search(r"[\r\n]\d+\^", text)
            or not same_format(source, text) or source.count("@") != text.count("@")
            or text != to_fullwidth_display(text) or len(text.encode("utf8")) > 4096):
        if origin != "mainland":
            raise ValueError("Reviewed field string no longer matches the source format")
        return None, "incompatible"
    return text, origin


def localize_pack(english, chinese, glossary, convert, timing=None):
    originals, references = records(english), records(chinese)
    choices = defaultdict(dict)
    counts = Counter()
    for (file, key), row in originals.items():
        if len(row) > COLUMN:
            raise ValueError("Existing translation column in an unexpected r54 pack")
        sibling = references.get((file, key))
        text, origin = field_text(row[1], sibling[2] if sibling else None, glossary, convert, timing)
        counts[origin] += 1
        if text:
            choices[file][key] = text
    if not choices:
        return english, counts
    translated, stats = patch_cpk_sg_zh_cn_column(english, choices, column=COLUMN)
    after = records(translated)
    if not stats["changed"] or after.keys() != originals.keys():
        raise ValueError("Failed scene table verification")
    for (file, key), src in originals.items():
        row = after[file, key]
        target = choices.get(file, {}).get(key, src[1])
        if row != src + [""] * (COLUMN - len(src)) + [target]:
            raise ValueError(f"Unexpected change in {file}/{key}")
    return translated, counts


def common_names(originals, mainland, convert):
    """Resolve the shared 100000 series used by <name=...> across events and maps."""
    out = {}
    for (table, row_id), row in originals.items():
        if (table != COMMON_TABLE or len(row) != 9 or row[0] != row_id or not row_id.isdecimal()
                or not 100000 <= int(row_id) <= 100014):
            raise ValueError("Unexpected shared speaker row: " + row_id)
        if row_id == "100009" and row[1:3] == ["test", "test"]:
            continue
        archived = to_fullwidth_display(convert(row[2]))
        reference = mainland.get((table, row_id))
        if reference is None and int(row_id) < 100010:
            raise ValueError("Missing Mainland speaker: " + row_id)
        text = to_fullwidth_display(reference[2]) if reference else archived
        if text != archived or (text != "？？？" and not re.fullmatch(r"[\u3400-\u9fff]+", text)):
            raise ValueError("Review shared speaker: " + row_id)
        out[row_id] = text
    return out


def shared_speakers(r54, mainland, convert):
    # Mainland has its copy in map_common. r54 moved this table to the tutorial
    # pack and added the five season-three characters. Keep the r54 container.
    with r54.open("r54/data-002.zip") as stream, ZipFile(stream) as pack:
        data = pack.read("native/" + COMMON_PACK)
    if hashlib.sha256(data).hexdigest() != COMMON_HASH:
        raise ValueError("Review the shared r54 speaker pack")
    original = records(data)
    reference = records(mainland.read("assets/cpk/common_lang/sd/common/map_common.cpk"))
    names = common_names(original, reference, convert)
    result, stats = patch_cpk_sg_zh_cn_column(data, {COMMON_TABLE: names})
    if (stats["translated"], stats["fallback"], stats["entries"]) != (14, 1, 1):
        raise ValueError("Incomplete shared speaker table")
    expected = {key: row + [names.get(key[1], row[1])] for key, row in original.items()}
    if records(result) != expected:
        raise ValueError("Shared speaker column verification failed")
    return result, len(names)


def append_fields(apk, bundle, base, output, convert):
    if output.resolve() in (base.resolve(), bundle.resolve(), apk.resolve()):
        raise ValueError("Choose a new story output")
    sha = hashlib.sha256()
    with apk.open("rb") as source:
        for block in iter(lambda: source.read(4 << 20), b""):
            sha.update(block)
    if sha.hexdigest() != MAINLAND_SHA256:
        raise ValueError("Unexpected Mainland package")
    grouped = defaultdict(list)
    for path, (pack, expected) in load(LOCALE / "official-scenes.json").items():
        if not SCENE.fullmatch(path):
            raise ValueError("Invalid scene path")
        grouped[pack].append((path, expected))
    glossary = load(LOCALE / "official-field.json")
    timing = load(LOCALE / "official-timing.json")
    if glossary.keys() & timing.keys():
        raise ValueError("Duplicate reviewed scene line")
    counts = Counter()
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        pending = Path(tmp) / "extended.tar"
        with (tarfile.open(base, "r:*") as earlier, tarfile.open(pending, "w") as target,
              ZipFile(apk) as mainland, ZipFile(bundle) as r54):
            previous = set()
            for entry in earlier:
                if entry.isdir() or entry.name == "report.json":
                    continue
                if not entry.isfile() or entry.name in previous or not SCENE.fullmatch(entry.name):
                    raise ValueError("Unexpected prior archive entry: " + entry.name)
                previous.add(entry.name)
                with earlier.extractfile(entry) as content:
                    target.addfile(entry, content)
            for package, files in sorted(grouped.items()):
                with r54.open(package) as stream, ZipFile(stream) as pack:
                    for path, expected in sorted(files):
                        if path in previous:
                            raise ValueError("Duplicate scene: " + path)
                        original = pack.read("native/" + path)
                        if hashlib.sha256(original).hexdigest() != expected:
                            raise ValueError("Unexpected r54 map: " + path)
                        member = "assets/cpk/" + re.sub(r"/Ver\d+_", "/", path)
                        updated, status = localize_pack(original, mainland.read(member), glossary, convert, timing)
                        counts.update(status)
                        if updated == original:
                            continue
                        info = tarfile.TarInfo(path)
                        info.size = len(updated)
                        target.addfile(info, BytesIO(updated))
                        previous.add(path)
                        counts["new_packs"] += 1
            counts["retained_packs"] = len(previous) - counts["new_packs"]
            shared, counts["common_speakers"] = shared_speakers(r54, mainland, convert)
            info = tarfile.TarInfo(COMMON_PACK)
            info.size = len(shared)
            target.addfile(info, BytesIO(shared))
            counts["new_packs"] += 1
            for path, data, prompt_count, filled in map_additions(r54, load(LOCALE / "dollhouse-maps.json")):
                if path in previous:
                    raise ValueError("Duplicate puzzle map: " + path)
                info = tarfile.TarInfo(path)
                info.size = len(data)
                target.addfile(info, BytesIO(data))
                counts["new_packs"] += 1
                counts["puzzle_maps"] += 1
                counts["puzzle_prompts"] += prompt_count
                counts["puzzle_previously_empty"] += filled
        pending.replace(output)
    return dict(counts)


if __name__ == "__main__":
    from opencc import OpenCC

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("apk", "bundle", "base", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    stats = append_fields(**vars(parser.parse_args()), convert=OpenCC("t2s").convert)
    print(json.dumps(stats, sort_keys=True))
