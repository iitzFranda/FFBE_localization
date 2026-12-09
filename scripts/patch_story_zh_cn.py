"""Append Simplified Chinese story text from the CN server APK to offline story CPKs.

The offline client's zh-CN language entry reads the appended text column for
map/event scripts. English and every original column stay untouched. Rows
without a CN translation receive the original English text as the fallback.

This script only builds patched CPK files in a local output directory. It does
not touch the game installation or commit original assets.
"""
from __future__ import annotations

import argparse
import json
import re
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ffbe_cpk import _TocParser, iter_sg_records, patch_cpk_sg_zh_cn_column, strip_ver

MAIN_STORY_DIRS = (
    "event/11", "event/12", "event/13",
    "event/21", "event/22",
    "event/31", "event/32", "event/33",
    "event/41", "event/42",
    "event/51", "event/52",
    "event/61", "event/62",
    "event/71", "event/81", "event/91", "event/92",
    "event/sub11", "event/sub12", "event/sub13",
    "event/sub21", "event/sub22",
    "event/sub31", "event/sub32",
    "event/sub41", "event/sub42",
    "event/sub51", "event/sub61", "event/sub71", "event/sub81",
    "event/floor", "event/floor2",
    "map/11",
)
STORY_PACK_RE = re.compile(r"^1\d{8,}$")
STORY_EVENT_DIRS = tuple(f"event/{suffix}" for suffix in (
    "SP", "SP2", "SP3", "SP4", "SP5", "SPR1", "SPR2", "SPR3", "SPR4", "SPR5",
))
CONTROL_TAG = re.compile(r"<[^>]+>")


def pack_id(filename: str) -> str:
    return strip_ver(filename[:-4] if filename.endswith(".cpk") else filename)


def load_cn_index(apk: Path) -> dict[str, str]:
    index: dict[str, str] = {}
    with zipfile.ZipFile(apk) as archive:
        for name in archive.namelist():
            if not name.endswith(".cpk"):
                continue
            index[name.rsplit("/", 1)[-1][:-4]] = name
    return index


def read_cn_rows(archive: zipfile.ZipFile, member: str) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    parser = _TocParser(archive.read(member))
    for filename, plain, *_ in parser.sg_entries():
        table: dict[str, str] = {}
        for body, _ in iter_sg_records(plain.decode("utf-8", "replace")):
            parts = body.split("^")
            if len(parts) >= 3 and parts[2].strip():
                table[parts[0]] = parts[2]
        if table:
            rows[filename] = table
    return rows


def verify_pack(path: Path, column: int) -> tuple[int, list[str]]:
    """Return (data rows checked, rows missing the appended column)."""
    parser = _TocParser(path.read_bytes())
    checked = 0
    bad: list[str] = []
    for filename, plain, *_ in parser.sg_entries():
        for body, _ in iter_sg_records(plain.decode("utf-8", "replace")):
            parts = body.split("^")
            if len(parts) < 3:
                continue
            checked += 1
            if len(parts) != column + 1:
                bad.append(f"{filename}:{parts[0]}={len(parts)}")
    return checked, bad


def keep_compatible_scene_rows(raw: bytes, cn_rows: dict[str, dict[str, str]]) -> int:
    rejected = 0
    for name, plain, *_ in _TocParser(raw).sg_entries():
        translations = cn_rows.get(name, {})
        for body, _ in iter_sg_records(plain.decode("utf-8")):
            parts = body.split("^")
            if len(parts) < 3 or parts[0] not in translations:
                continue
            original = CONTROL_TAG.findall(parts[1].replace("<br>", ""))
            translated = CONTROL_TAG.findall(translations[parts[0]].replace("<br>", ""))
            if original != translated:
                del translations[parts[0]]
                rejected += 1
    return rejected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True, help="CN server APK containing assets/cpk/common_lang")
    parser.add_argument("--source-root", type=Path, required=True,
                        help="Directory with original common_lang/... CPKs pulled from the game data")
    parser.add_argument("--output-root", type=Path, required=True, help="Directory for patched CPKs")
    parser.add_argument("--column", type=int, default=9,
                        help="Zero-based ^ field for the appended text column (default 9)")
    parser.add_argument("--dir", action="append", dest="dirs", metavar="EVENT_DIR",
                        help="Story event directory under common_lang/sd, repeatable")
    parser.add_argument("--story-events", action="store_true",
                        help="Patch activity scenes in SP and SPR using matching paths and control tags")
    args = parser.parse_args()

    if not 0 <= args.column < 32:
        parser.error("--column must be between 0 and 31")
    dirs = tuple(args.dirs) if args.dirs else (STORY_EVENT_DIRS if args.story_events else MAIN_STORY_DIRS)
    allowed = {f"common_lang/sd/{d}" for d in dirs}

    cn_index = load_cn_index(args.cn_apk)
    source_root = args.source_root.resolve()
    output_root = args.output_root.resolve()

    by_dir: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    results: list[dict] = []
    fallback_rows: list[dict] = []
    missing_cn: list[dict] = []
    no_sg: list[dict] = []
    errors: list[dict] = []
    total_rows = total_tr = total_fb = 0

    with zipfile.ZipFile(args.cn_apk) as archive:
        members = set(archive.namelist())
        for path in sorted(source_root.rglob("*.cpk")):
            rel = path.relative_to(source_root)
            rel_posix = rel.as_posix()
            parent = str(rel.parent).replace("\\", "/")
            if parent not in allowed:
                continue
            target_id = pack_id(path.name)
            if not (target_id.isdecimal() if args.story_events else STORY_PACK_RE.match(target_id)):
                continue

            bucket = by_dir[parent]
            bucket["targets"] += 1
            if args.story_events:
                exact_path = f"assets/cpk/{parent}/{target_id}.cpk"
                cn_member = exact_path if exact_path in members else None
            else:
                cn_member = cn_index.get(target_id)
            if cn_member is None:
                missing_cn.append({"pack": rel_posix, "id": target_id, "reason": "no_cn_pack"})
                bucket["no_cn_pack"] += 1
                continue

            try:
                cn_rows = read_cn_rows(archive, cn_member)
                gl_raw = path.read_bytes()
                if args.story_events:
                    bucket["incompatible_controls"] += keep_compatible_scene_rows(gl_raw, cn_rows)
                patched, stats = patch_cpk_sg_zh_cn_column(gl_raw, cn_rows, args.column)
            except Exception as exc:  # noqa: BLE001 - report per-pack and continue
                errors.append({"pack": rel_posix, "id": target_id, "error": str(exc)})
                bucket["errors"] += 1
                continue

            if not stats["changed"]:
                no_sg.append({"pack": rel_posix, "id": target_id, "reason": "no_sg_rows"})
                bucket["no_sg"] += 1
                continue

            out_path = output_root / rel
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(patched)
            checked, bad = verify_pack(out_path, args.column)
            if bad:
                errors.append({"pack": rel_posix, "id": target_id, "error": "column_verify_failed",
                               "rows": bad[:10]})
                bucket["errors"] += 1
                continue

            total_rows += stats["rows"]
            total_tr += stats["translated"]
            total_fb += stats["fallback"]
            bucket["patched"] += 1
            bucket["rows"] += stats["rows"]
            bucket["translated"] += stats["translated"]
            bucket["fallback"] += stats["fallback"]
            bucket["verified_rows"] += checked
            results.append({"pack": rel_posix, "id": target_id, **stats})

            # Records without a CN translation are collected per pack below.
            gl_parser = _TocParser(gl_raw)
            for filename, plain, *_ in gl_parser.sg_entries():
                table = cn_rows.get(filename, {})
                for body, _ in iter_sg_records(plain.decode("utf-8", "replace")):
                    parts = body.split("^")
                    if len(parts) >= 3 and not table.get(parts[0], "").strip():
                        fallback_rows.append({
                            "pack": rel_posix,
                            "file": filename,
                            "id": parts[0],
                            "english": parts[1],
                        })

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cn_apk": str(args.cn_apk),
        "source_root": str(source_root),
        "output_root": str(output_root),
        "appended_column": args.column,
        "client_story_column_index": args.column - 1,
        "event_dirs": list(dirs),
        "packs": {
            "targets": sum(v["targets"] for v in by_dir.values()),
            "patched": sum(v["patched"] for v in by_dir.values()),
            "missing_cn_pack": len(missing_cn),
            "no_sg_rows": len(no_sg),
            "errors": len(errors),
        },
        "rows": {
            "total": total_rows,
            "translated": total_tr,
            "fallback": total_fb,
            "incompatible_controls": sum(v["incompatible_controls"] for v in by_dir.values()),
        },
        "by_dir": {k: dict(v) for k, v in sorted(by_dir.items())},
        "patched_packs": results,
        "missing_cn_packs": missing_cn,
        "no_sg_packs": no_sg,
        "errors": errors,
        "fallback_rows": fallback_rows,
    }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")

    print(json.dumps({k: report[k] for k in ("packs", "rows")}, ensure_ascii=False, indent=2))
    if missing_cn:
        print(f"missing CN packs: {len(missing_cn)}")
    if no_sg:
        print(f"packs without story rows: {len(no_sg)}")
    if errors:
        print(f"errors: {len(errors)}")
    print(f"report: {output_root / 'report.json'}")


if __name__ == "__main__":
    main()
