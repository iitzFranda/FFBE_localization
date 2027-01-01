"""Prepare an offline, local-only snapshot of the input rows for r54 display matching."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
from zipfile import ZipFile

from ffbe_cpk import _TocParser, iter_sg_records
from puzzle_scenes import MAP


SCENE = re.compile(r"common_lang/sd/(?:map|event)[2-5]?/[A-Za-z0-9_]+/Ver\d+_\d+\.cpk")
TABLE = re.compile(r"(?:map|\d+_event)_(?:text|teller)_sg\.txt")
# Only the rows needed to match scripts are used. Do not distribute this cache.
CACHE_HASH = "112edd631ce57d6f621c4f54a6453e8509263c6788ed8007e64681b95892ded5"


def document(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf8")


def checked(data):
    if hashlib.sha256(data).hexdigest() != CACHE_HASH:
        raise ValueError("Unexpected r54 or Global text snapshot. Review the inputs and script version.")
    return data


def script_tables(blob, reference=False):
    tables = {}
    for name, raw, *_ in _TocParser(blob).sg_entries():
        if not TABLE.fullmatch(name):
            continue
        if name in tables:
            raise ValueError("Duplicate text file: " + name)
        records, duplicates = {}, set()
        for body, _ in iter_sg_records(raw.decode("utf-8-sig")):
            columns = body.split("^")
            if len(columns) not in (7, 8, 9, 10) or not columns[1] or not re.fullmatch("[0-9]+", columns[0]):
                continue
            if "\0" in body or "\n" in body or "\r" in body:
                continue
            if columns[0] in records:
                duplicates.add(columns[0])
                continue
            records[columns[0]] = columns[1:3] if reference else body
        for key in duplicates:
            del records[key]
        if records:
            tables[name] = records
    return tables


def read_originals(bundle, base, extract=script_tables):
    installed, earlier, owner = {}, {}, {}
    with tarfile.open(base, "r:*") as source:
        for member in source:
            # The puzzle maps add an explicit tenth column to blank rows.
            # Keep the unpatched source snapshot stable across these edits.
            if not member.isfile() or not SCENE.fullmatch(member.name) or MAP.fullmatch(member.name):
                continue
            if member.name in earlier:
                raise ValueError("Duplicate base scene: " + member.name)
            earlier[member.name] = extract(source.extractfile(member).read())
    with ZipFile(bundle) as outer:
        # The phone import ZIP lists the separate data packages in installation
        # order. In particular a late repair supersedes an identically named CPK.
        packages = outer.namelist()
        if len(packages) != 46 or len(set(packages)) != 46 or not all(
                re.fullmatch(r"r54/[a-zA-Z0-9_.-]+\.zip", p) for p in packages):
            raise ValueError("Expected the r54 offline import bundle")
        for package in packages:
            with outer.open(package) as raw, ZipFile(raw) as inner:
                for path in inner.namelist():
                    name = path.removeprefix("native/")
                    if path != name and SCENE.fullmatch(name) and name not in earlier:
                        owner[name] = package
        groups = defaultdict(list)
        for path, package in owner.items():
            groups[package].append(path)
        for package, paths in groups.items():
            with outer.open(package) as raw, ZipFile(raw) as inner:
                for path in sorted(paths, key=lambda p: inner.getinfo("native/" + p).header_offset):
                    tables = extract(inner.read("native/" + path))
                    if tables:
                        installed[path] = tables
    return installed, earlier


def select_members(listing, paths):
    members = {}
    basenames = set()
    for name in listing:
        path = name.replace("\\", "/")
        prefix, sep, rest = path.partition("/common_lang/")
        relative = "common_lang/" + rest
        if (not sep or not re.fullmatch(r"[a-zA-Z0-9_./-]+", prefix)
                or any(part in ("", ".", "..") for part in prefix.split("/"))
                or not SCENE.fullmatch(relative) or relative not in paths):
            continue
        filename = Path(relative).name
        if filename in basenames:
            raise ValueError("Duplicate Global scene: " + relative)
        members[relative] = name
        basenames.add(filename)
    return members


def read_references(archive, unrar, paths, folder):
    sources = subprocess.check_output([unrar, "lb", "-p-", "-c-", archive.resolve(), "*.cpk"])
    selected = select_members(sources.decode("ascii", "replace").splitlines(), paths)
    if not selected:
        raise ValueError("No same-version Global scenes found")
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / Path(k).name).is_file() for k in selected):
        if any(folder.iterdir()):
            raise ValueError("Use an empty extraction folder or a complete reference snapshot")
        with tempfile.TemporaryDirectory() as tmp:
            members = Path(tmp) / "scenes.lst"
            members.write_text("\n".join(selected.values()) + "\n", encoding="ascii")
            subprocess.run([unrar, "e", "-o-", "-idq", "-p-", "-ai", archive.resolve(),
                            "@" + str(members)], cwd=folder, check=True)
    return {name: script_tables((folder / Path(name).name).read_bytes(), reference=True) for name in selected}


def prepare(bundle, base, archive, unrar, folder):
    installed, earlier = read_originals(bundle, base)
    references = read_references(archive, unrar, installed.keys(), folder)
    return document(dict(installed=installed, earlier=earlier, references=references))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("bundle", "base", "archive", "unrar", "folder", "output"):
        parser.add_argument("--" + argument, required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve() in {p.resolve() for p in (args.bundle, args.base, args.archive, args.unrar)}:
        parser.error("Select a separate output file")
    data = prepare(args.bundle, args.base, args.archive, args.unrar, args.folder)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_bytes(checked(data))
    print("Verified local r54 scene snapshot.")
