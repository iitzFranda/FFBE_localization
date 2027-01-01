"""Keep local Japanese script references separate from the r54 language rows."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

from ffbe_cpk import _TocParser, decomp_crilayla
from prepare_story_rows import checked, document, read_originals


ANCHOR_HASH = "678a1614e8755cdd7ed8217cbdf4339b9e91692225e29ee1bc9dc6a4e8013bc0"


def checked_anchors(data):
    if hashlib.sha256(data).hexdigest() != ANCHOR_HASH:
        raise ValueError("Unrecognized r54 script anchors")
    return data


def script_lines(text):
    out, duplicates = {}, set()
    for line in text.splitlines():
        key, _, value = line.partition(",")
        if not key.isdecimal() or not value:
            continue
        if key in out:
            duplicates.add(key)
        out[key] = value
    for key in duplicates:
        del out[key]
    return out


def native_tables(data):
    archive = _TocParser(data)
    tables = {}
    for entry in archive.iter_rows():
        name = entry["FileName"][0]
        if not re.fullmatch(r"(?:\d+_event|map)_(?:text|teller)\.txt", name):
            continue
        start = archive.toc_idx + entry["FileOffset"][0]
        body = decomp_crilayla(data[start:start + entry["FileSize"][0]])
        if not body:
            continue
        try:
            text = body.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        records = script_lines(text)
        target = name[:-4] + "_sg.txt"
        if target in tables:
            raise ValueError("Duplicate original script table: " + target)
        if records:
            tables[target] = records
    return tables


def prepare(cache, folder, bundle, base):
    rows = json.loads(checked(cache.read_bytes()))
    prior = {p: native_tables((folder / Path(p).name).read_bytes()) for p in rows["references"]}
    active, earlier = read_originals(bundle, base, native_tables)
    return checked_anchors(document({
        "archive": prior,
        "installed": {key: active[key] for key in rows["installed"]},
        "prior": {key: earlier[key] for key in rows["earlier"]},
    }))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cache", "folder", "bundle", "base", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() in {v.resolve() for v in (args.cache, args.bundle, args.base)}:
        parser.error("Choose a dedicated output file")
    data = prepare(args.cache, args.folder, args.bundle, args.base)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_bytes(data)
    print("Verified r54 and Global original script tables.")
