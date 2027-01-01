import json
from pathlib import Path
import tempfile
import unittest

from build_r54_battle import CATALOG, Captions, build, digest, display, load, read_base, simplify
from patch_battle_zh_cn import SEPARATOR


class R54Battle(unittest.TestCase):
    def test_full_rows_retain_flags_repeated_columns_and_english(self):
        old = '88,"Guard","Halt!",1|none|77,Mage,Now!,1'
        book = {"extra": {}, "dialogue": {digest("Halt!"): "站住！"}, "labels": {"Guard": "守卫", "Mage": "魔道士"},
                "plain": {digest("77,Mage,Now!,1"): "趁现在！"}}
        row = {"P_BATTLE_SCRIPT_INFO": "112", "P_SKIP_FLG": "1", "P_COND": "5", "P_COND_PARAM": "6",
               "P_COMMAND": "1:2:1", "P_COMMAND_PARAM_LOCAL": old + "^" + old}
        data, stats = build((json.dumps(row) + "\r\n").encode(), book)
        self.assertTrue(data.endswith(b"\r\n"))
        expected = old + SEPARATOR + '88,"守卫","站住！",1|none|77,魔道士,趁现在！,1'
        self.assertEqual(json.loads(data), dict(row, P_COMMAND_PARAM_LOCAL=expected + "^" + expected))
        self.assertEqual(stats["formerly_english"], 1)
        self.assertEqual(stats["plain_lines"], 1)
        self.assertEqual(stats["english_labels"], 2)
        with self.assertRaisesRegex(ValueError, "Unused"):
            build(json.dumps(row).encode(), dict(book, extra={"unknown": "先回去。"}))
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder) / "other.dat"
            base.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "9150"):
                read_base(base)

    def test_typography_and_unchanged_command_fragments(self):
        data = load(CATALOG)
        for section, entries in data.items():
            for value in entries.values():
                display(value, name=section == "labels")
        self.assertEqual(simplify("牠看著妳。以勇气著称。"), "它看着你。以勇气著称。")
        for value in ("错|误", "错^误", "不<br>应<br>有", "错<br>。", "ABC", "～<name=3>", "字" * 24):
            with self.assertRaises(ValueError):
                display(value)
        early = '6,"Guard","Be ready.", Unused fragment'
        repeated = "1,Mage,Help!,Help!,1"
        support = '1&22#1&33,"Help!#Help!",50,1,800,-1#10,0'
        captions = Captions({"extra": {digest(early): "准备好。"}, "support": {digest(support): "支援！"},
                             "plain": {digest(repeated): "救命！"}, "labels": {"Guard": "守卫", "Mage": "法师"}})
        self.assertEqual(captions.other("1", early), '6,"守卫","准备好。", Unused fragment')
        self.assertEqual(captions.other("1", repeated), "1,法师,救命！,救命！,1")
        self.assertEqual(captions.other("31", support), '1&22#1&33,"支援！#支援！",50,1,800,-1#10,0')
        with self.assertRaises(ValueError):
            captions.other("1", repeated.replace("Help!,1", "Now!,1"))
        with self.assertRaises(ValueError):
            captions.column('1,G,"No!"' + SEPARATOR + '2,G,"不行！"', ["1"])

    def test_known_width_regression(self):
        raw = "如果这也是水晶破碎所致，那接下来的旅途恐怕不会顺利。"
        key = digest(raw)
        updated = load(CATALOG)["edits"][key]
        self.assertEqual(updated.replace("<br>", ""), raw)
        self.assertEqual(len(updated.split("<br>")), 2)
        self.assertTrue(all(6 <= len(part) <= 23 for part in updated.split("<br>")))
