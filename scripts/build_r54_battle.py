"""Finish the r54 Chinese battle display layer, keeping every original command in place."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from build_shop_catalog import digest, load
from ffbe_cpk import to_fullwidth_display
from patch_battle_zh_cn import DIALOGUE, SEPARATOR, compatible, speaker_label


CATALOG = Path(__file__).resolve().parents[1] / "locales/zh-CN/r54-battle.json"
ENTRY = "native/localized_texts/en/Ver127_dhR7sSxt.dat"
BASE_HASH = "5360aa21fcf11196e18b25563c571f501c35addb2b7d53e323b17c9bf2947da1"
FIELD = "P_COMMAND_PARAM_LOCAL"
# A few GL commands leave a second unquoted fragment after their quoted caption.
# Treat that fragment as opaque. Do not shift or trim any trailing parameters.
EXTRA = re.compile(r'(\d+),"([^"]*)","([^"]*)"(, [^"|^]+)')
SUPPORT = re.compile(r'([0-9&#]+,")([^"]+)(",[-0-9,#]+)')
EMPTY = re.compile(r"[0-9]*,*[0-9]*")
LATIN = re.compile(r"[a-zA-Z]")
INVALID = re.compile(r'''[<>"^|#\x00\r\n]''')
WIDTH = 23


def display(text, *, name=False):
    pieces = text.split("<br>")
    if (not text or len(pieces) > (1 if name else 2) or text != to_fullwidth_display(text)
            or SEPARATOR in text or INVALID.search("".join(pieces)) or LATIN.search("".join(pieces))
            or any(not line.strip() or len(line) > WIDTH for line in pieces)
            or any(line[0] in "，。、：？！；）」』" for line in pieces[1:])):
        raise ValueError("Invalid r54 battle caption or line break: " + text[:48])
    return text


def simplify(text):
    # The supplied table already uses Simplified Chinese except for a few
    # pronouns and the aspect particle. Preserve lexical uses such as 著称.
    text = text.replace("妳", "你").replace("牠", "它")
    text = text.replace("阿鲁荷那", "阿尔赫那").replace("米莉埃塔", "米莉耶塔")
    text = text.replace("一翻痛苦", "一番痛苦")
    return re.sub("(?<!原)(?<!名)(?<!显)著(?!称|名|作|述|者)", "着", text)


class Captions:
    def __init__(self, book):
        self.book = book
        self.used = defaultdict(set)
        self.stats = Counter()

    def take(self, field, key):
        value = self.book[field].get(key)
        if not value:
            raise ValueError("Missing r54 battle " + field + ": " + key)
        self.used[field].add(key)
        return display(value, name=field == "labels")

    def name(self, speaker):
        if not speaker.strip():
            return speaker
        if speaker in self.book["labels"]:
            if LATIN.search(speaker):
                self.stats["english_labels"] += 1
            else:
                self.stats["punctuation_labels"] += 1
            return self.take("labels", speaker)
        value = simplify(speaker)
        if value != speaker:
            self.stats["name_edits"] += 1
        return display(value, name=True)

    def ordinary(self, english, localized):
        if not english[3].strip():
            return localized[0]
        if english[2] != localized[2] or english[4] != localized[4]:
            raise ValueError("Battle actor or parameters changed")
        self.stats["quoted_lines"] += 1
        if digest(english[0]) == "a4ccb7696999100c":
            # Two Moogle tips put the entire sentence in the name plate.
            if english[3] != "Moogle" or localized[3] != "莫古利":
                raise ValueError("Review swapped Moogle message")
            self.stats["reversed_tips"] += 1
            return f'{localized[2]},"莫古利","用弱化效果降低它的能力值，<br>很有效哦，库啵！{localized[4]}'
        old = localized[3]
        if old == english[3]:
            visible = self.take("dialogue", digest(english[3]))
            self.stats["formerly_english"] += 1
        elif digest(old) in self.book["edits"]:
            visible = self.take("edits", digest(old))
            self.stats["layout_edits"] += 1
        else:
            visible = display(simplify(old))
            if visible != old:
                self.stats["wording"] += 1
        if not compatible(english[3], visible):
            raise ValueError("Changed battle control text")
        name = speaker_label(localized)
        revised = self.name(name)
        prefix = localized[1] if name == revised else f'{localized[2]},"{revised}","'
        return prefix + visible + localized[4]

    def other(self, op, command):
        mark = digest(command)
        if op == "31":
            if mark not in self.book["support"]:
                # Keep empty fields and the developer's equipment/phonetic test.
                if '"' in command:
                    raise ValueError("Unknown support command")
                if LATIN.search(command):
                    self.stats["equipment_test"] += 1
                return command
            match = SUPPORT.fullmatch(command)
            if not match or len(set(match[2].split("#"))) != 1:
                raise ValueError("Unknown support variants")
            self.stats["support_lines"] += 1
            caption = self.take("support", mark)
            return match[1] + "#".join([caption] * len(match[2].split("#"))) + match[3]
        if op not in ("1", "2") or command.lower() in ("none", "noen") or EMPTY.fullmatch(command):
            return command
        if mark in self.book["extra"]:
            match = EXTRA.fullmatch(command)
            if not match:
                raise ValueError("Malformed trailing parameter")
            self.stats["legacy_lines"] += 1
            return f'{match[1]},"{self.name(match[2])}","{self.take("extra", mark)}"{match[4]}'
        if not LATIN.search(command) and '"' not in command:
            return command
        parts = command.split(",")
        if (not parts[0].isdecimal() or len(parts) not in (3, 4, 5) or '"' in command
                or (len(parts) >= 4 and parts[-1] != "1")
                or (len(parts) == 5 and parts[2] != parts[3])):
            raise ValueError("Unreviewed unquoted format: " + mark)
        replacement = self.take("plain", mark)
        if "," in replacement:
            raise ValueError("Unquoted separator")
        parts[1] = self.name(parts[1])
        parts[2] = replacement
        if len(parts) == 5:
            parts[3] = replacement
        self.stats["plain_lines"] += 1
        return ",".join(parts)

    def column(self, value, ops):
        source, _, translated = value.partition(SEPARATOR)
        en = source.split("|")
        zh = (translated or source).split("|")
        if len(en) != len(zh) or len(ops) < len(en) or SEPARATOR in translated:
            raise ValueError("Unexpected r54 column sizes")
        for i, cmd in enumerate(en):
            original = DIALOGUE.fullmatch(cmd)
            if original:
                previous = DIALOGUE.fullmatch(zh[i])
                if not previous:
                    raise ValueError("Missing bilingual dialogue")
                zh[i] = self.ordinary(original, previous)
            else:
                if cmd != zh[i]:
                    raise ValueError("Unrecognized earlier battle change")
                zh[i] = self.other(ops[i], cmd)
        value = "|".join(zh)
        return source if value == source else source + SEPARATOR + value


def read_base(path):
    if path.suffix.lower() == ".apk":
        with ZipFile(path) as apk, ZipFile(BytesIO(apk.read("assets/story-preview.zip"))) as story:
            data = story.read(ENTRY)
    else:
        data = path.read_bytes()
    if sha256(data).hexdigest() != BASE_HASH:
        raise ValueError("Expected the unmodified 9150 bilingual battle table")
    return data


def build(data, book):
    captions = Captions(book)
    result = []
    for line in data.decode("utf8").splitlines(keepends=True):
        row = json.loads(line)
        columns = row[FIELD].split("^")
        if len(columns) != 2 or columns[0] != columns[1]:
            raise ValueError("Unexpected language layout in " + row["P_BATTLE_SCRIPT_INFO"])
        localized = captions.column(columns[0], row["P_COMMAND"].split(":"))
        row[FIELD] = "^".join([localized] * len(columns))
        ending = line[len(line.rstrip("\r\n")):]
        result.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + ending)
        captions.stats["script_rows"] += 1
    for key, entries in book.items():
        missing = entries.keys() - captions.used[key]
        if missing:
            raise ValueError("Unused " + key + ": " + str(sorted(missing)))
    return "".join(result).encode("utf8"), dict(captions.stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True, help="9150 APK or its bilingual DAT")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.base.resolve() == args.output.resolve():
        parser.error("Choose a separate destination")
    updated, stats = build(read_base(args.base), load(CATALOG))
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_bytes(updated)
    print(json.dumps(dict(stats, sha256=sha256(updated).hexdigest()), sort_keys=True))
