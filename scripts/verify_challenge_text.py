"""Check new challenge wording against the condition IDs in the r54 import bundle."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from unicodedata import normalize
from zipfile import ZipFile


LOCALE = Path(__file__).resolve().parents[1] / "locales/zh-CN"
TABLE = "static/mst_decoded/F_CHALLENGE_MST.ndjson"
TABLE_SHA256 = "9e87c3a6346b47af3356c4cfbb8c4e9347729ec980416380eacb3597f35b64ed"
ELEMENT = dict(zip("12345678", "火冰雷水风土光暗"))
TARGET = {"36": "UNIT", "21": "ABILITY", "7": "MAGIC"}


def check_condition(spec, label, master):
    def need(text):
        if not text or text not in label:
            raise ValueError(f"Expected {text!r} in {label!r} for {spec}")

    def number(want, suffix=""):
        if not re.search(r"(?<!\d)" + re.escape(str(want)) + suffix + r"(?!\d)", normalize("NFKC", label)):
            raise ValueError(f"Expected {want} {suffix} in {label} for {spec}")

    op, *args = spec.split(":")
    if op in TARGET:
        need(master["MST_" + TARGET[op] + "_NAME_" + args[0]])
        return "unit" if op == "36" else "skill"
    if op in ("170", "171", "172", "173"):
        if op == "172":
            if args[0] == "1":
                need("至少一名")
            else:
                number(args[0], "名")
            args = args[1:]
        for category in args:
            need(master["MST_UNIT_SUB_CATEGORY_NAME_" + category])
        need("不计同行者" if op in ("171", "172") else "含同行者")
        return "category"
    if op in ("75", "77"):
        number(args[-1], "回合")
        return "turn_limit"
    if op == "122":
        number(int(args[0]) + 1, "次")
        need("连锁")
        return "chain"
    if op in ("15", "18", "32"):
        need({"15": "魔法", "18": "极限技", "32": "召唤兽"}[op])
        enemy = master.get("MST_MONSTER_NAME_" + args[1])
        if enemy:
            need(enemy)
            return "finisher_and_enemy"
        return "finisher_only"
    if op in ("26", "59"):
        for item in spec.split(","):
            method, attr, *count = item.split(":")
            need(ELEMENT[attr])
            if method == "59":
                if count[0] == "1" and "两次" in label:
                    continue
                number(int(count[0]) + 1, "次")
        return "elements"
    return "key_only"


def verify(bundle, master):
    with ZipFile(bundle) as outer, outer.open("r54/content-r54.zip") as part, ZipFile(part) as inner:
        data = inner.read(TABLE)
    if hashlib.sha256(data).hexdigest() != TABLE_SHA256:
        raise ValueError("Review the r54 challenge conditions")
    bindings = defaultdict(set)
    for row in data.splitlines():
        record = json.loads(row)
        bindings[record["V36ygRYs"]].add(record["Pzn5h0Ga"])
    counts = Counter()
    for topic in ("challenges", "dollhouse"):
        patch = json.loads((LOCALE / f"r54-{topic}.json").read_text(encoding="utf8"))
        for key, (_, caption) in patch.items():
            if not key.startswith("MST_CHALLENGE_NAME_"):
                continue
            if master.get(key) != caption:
                raise ValueError("Stale challenge output: " + key)
            rule, = bindings[key.split("_")[-1]]
            counts[check_condition(rule, caption, master)] += 1
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--master", required=True, type=Path)
    args = parser.parse_args()
    result = verify(args.bundle, json.loads(args.master.read_text(encoding="utf8")))
    print(json.dumps(result, sort_keys=True))
