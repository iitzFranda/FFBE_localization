import unittest

from build_scene_rows import (
    LOCALE, applicable, canonical, chapter_edits, clean_reference, corrected_source,
    digest, generate, hard, load, restore_tellers, roles
)
from prepare_story_rows import checked, select_members
from puzzle_scenes import MAP, validate_answer


def row(number, en, zh=""):
    return "^".join([number, en, zh] + [""] * 6)


def shelf(data):
    return {"installed": data, "references": {}, "earlier": {}}


class StoryText(unittest.TestCase):
    def test_chapter_requires_exact_table_source_and_unchanged_actions(self):
        path = "common_lang/sd/event5/01/Ver1_100.cpk"
        name = "100_event_text_sg.txt"
        sentence = row("10", "<name=1>Are you<br>there?<wait=40><keywait>")
        cn = "<name=1>在吗？<wait=40><keywait>"
        cache = shelf({path: {name: {"10": sentence}}})
        def book(text=cn, source=sentence, route=path):
            return {route: {"10": [digest(source), text]}}
        edits = chapter_edits(cache, book())
        got, stats, _ = generate(cache, str, {}, {}, {}, chapters=edits)
        self.assertEqual(got, {sentence: cn})
        self.assertEqual(stats["by_source"], {"chapter": 1})
        self.assertEqual(stats["authored_chapter_keys"], 1)
        for invalid in (book(source=sentence + "^"), book(route=path.replace("/01/", "/../")),
                        book(route=path.replace("Ver1", "Ver2")),
                        book(cn.replace("40", "50")), book(cn.replace("<name=1>", "<name=2>")),
                        book(cn.replace("<keywait>", "")), book(cn.replace("？", "?"))):
            with self.assertRaises(ValueError):
                chapter_edits(cache, invalid)
        previous = sentence + "^已有翻译"
        cache["installed"][path][name]["10"] = previous
        with self.assertRaisesRegex(ValueError, "already"):
            chapter_edits(cache, book(source=previous))
        with self.assertRaisesRegex(ValueError, "Missing"):
            generate(shelf({}), str, {}, {}, {}, chapters=edits)

    def test_pause_recovery_does_not_change_unreviewed_sources(self):
        malformed = "<wait=50<speed=4>"
        self.assertEqual(corrected_source("932d492e91d550c3", malformed), "<wait=50><speed=4>")
        self.assertEqual(corrected_source("unrelated", malformed), malformed)
        with self.assertRaisesRegex(ValueError, "damaged"):
            corrected_source("932d492e91d550c3", malformed * 2)
        self.assertEqual(corrected_source("efdee8ad4cc0d461", "<wait-30>"), "<wait=30>")

    def test_same_title_different_scripts_and_language_gaps(self):
        en = "<name=300101><br>I’m here!<wait=60><keywait>"
        live = row("100011", en, en)
        old = row("100011", "Morning, friend!") + "^早安！"
        path = "common_lang/sd/event3/02/Ver19_1.cpk"
        table = "1_event_text_sg.txt"
        ref = {path: {table: {
            "100011": ["<name=300101><br>I'm here!<wait=60><keywait>",
                       "<name=300101><br>我來了！<wait=90><br><keywait>"],
            "100012": ["An old name", "某地名"],
        }}}
        cache = {"installed": {path: {table: {
            "100011": live,
            "100012": row("100012", "Continue exploring?", "某地名"),
        }}}, "references": ref, "earlier": {path: {table: {"100011": old}}}}
        data, report, missing = generate(cache, lambda v: v.replace("來", "来"), {}, {}, {})
        self.assertEqual(data, {live: "<name=300101><br>我来了！<wait=90><br><keywait>"})
        self.assertEqual(report["distinct_rows"], 1)
        self.assertEqual(report["by_source"], {"global": 1})
        self.assertEqual(len(missing), 1)

    def test_preserve_speaker_actions_and_existing_translations(self):
        self.assertNotEqual(canonical("I saw you!"), canonical("I saw you?"))
        self.assertEqual(canonical("I’m<br>here…"), canonical("I'm here..."))
        self.assertFalse(applicable("<name=200001>Test<keywait>", "<name=300001>测试<keywait>"))
        self.assertFalse(applicable("A<keywait><page>B", "甲<page>乙"))
        self.assertEqual(hard("<name=1><br>看<wait=9><keywait>"), ["<name=1>", "<keywait>"])
        self.assertEqual(clean_reference("<name=5>Look!", "<name=5>看!<br>", str),
                         "<name=5>看！<br>")
        self.assertIsNone(clean_reference("<name=5>Look!", "<name=5>日本語です", str))
        self.assertIsNone(clean_reference("OK", "<name=5>好的", str))
        self.assertIsNone(clean_reference("Look", "看看<坏标签", str))
        self.assertFalse(roles({"1": ["look", "どれ？"], "2": ["item", "物品"]}))

    def test_conflicts_do_not_choose_by_iteration_order(self):
        line = row("210001", "Take me back.")
        paths = ["common_lang/sd/event2/01/Ver2_1.cpk", "common_lang/sd/event2/02/Ver1_1.cpk"]
        name = "1_event_text_sg.txt"
        cache = shelf({path: {name: {"210001": line}} for path in paths})
        cache["references"] = {p: {name: {"210001": ["Take me back.", text]}}
                               for p, text in zip(paths, ["带我回去。", "带我回家。"])}
        data, report, _ = generate(cache, str, {}, {}, {})
        self.assertEqual(data, {})
        self.assertEqual(report["ambiguous_rows"], 1)
        self.assertNotIn("dialogue_rows", report)
        values, report, _ = generate(cache, str, {}, {}, {}, resolutions={digest(line): "带我回去。"})
        self.assertEqual(values, {line: "带我回去。"})
        self.assertEqual(report["ambiguous_rows"], 0)
        self.assertEqual(report["resolved_conflicts"], 1)
        for bad in ({"unknown": "随意选择。"}, {digest(line): "<page>带我回家。"}):
            with self.assertRaisesRegex(ValueError, "conflict"):
                generate(cache, str, {}, {}, {}, resolutions=bad)

    def test_restore_only_a_missing_id_in_the_previous_display_column(self):
        path = "common_lang/sd/event/sub11/Ver1_10.cpk"
        names = {"300020": row("300020", "Villager") + "^村民"}
        old = row("22", "<name=300020><br>Hi!<keywait>") + "^<name=200001>你好！<keywait>"
        cache = shelf({})
        cache["earlier"][path] = {"10_event_teller_sg.txt": names, "10_event_text_sg.txt": {"22": old}}
        book = {path: {"22": digest(old)}}
        fixes = restore_tellers(cache, book)
        self.assertEqual(fixes, {old: "<name=300020>你好！<keywait>"})
        self.assertEqual(generate(cache, str, {}, {}, {})[0], {})
        self.assertEqual(generate(cache, str, {}, {}, {}, chapters=fixes)[0], fixes)
        names["200001"] = row("200001", "Sage") + "^贤者"
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            restore_tellers(cache, book)
        names.clear()
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            restore_tellers(cache, book)
        with self.assertRaisesRegex(ValueError, "previous"):
            restore_tellers(cache, {path: {"22": digest(old + " ")}})

    def test_roles_keep_scope_and_dont_replace_a_user_name(self):
        labels = {"1": row("1", "Captain"), "2": row("2", "???")}
        path = "common_lang/sd/event4/01/Ver4_3.cpk"
        data = shelf({path: {"3_event_teller_sg.txt": labels, "3_event_text_sg.txt": {
            "3": row("3", "Captain")}}})
        edits = {"teller:" + digest("Captain"): "队长"}
        got, _, _ = generate(data, str, {}, edits, {})
        self.assertEqual(got, {labels["1"]: "队长", labels["2"]: "？？？"})
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            generate(shelf({}), str, {}, edits, {})
        with self.assertRaisesRegex(ValueError, "Unknown Dollhouse"):
            generate(data, str, {}, edits, {}, {"not-a-row": "错误"})

    def test_puzzle_glyphs_and_all_controls_are_preserved(self):
        validate_answer("な", "な")
        validate_answer("Ｆ", "Ｆ")
        validate_answer("答え<wait=30>です<keywait>", "这是<br>答案<wait=30>。<keywait>")
        for orig, bad in [("な", "是"), ("Ｆ", "Ｇ"), ("<wait=30>", "等<wait=60>"),
                          ("<keywait>", "错误"), ("回答", "答案^错误"), ("回答", "ABC")]:
            with self.assertRaises(ValueError):
                validate_answer(orig, bad)
        maps = load(LOCALE / "dollhouse-maps.json")
        self.assertEqual(len(maps), 8)
        self.assertTrue(all(MAP.fullmatch(p) for p in maps))
        self.assertEqual(sum(len(v["labels"]) for v in maps.values()), 494)
        self.assertEqual(len(load(LOCALE / "dollhouse-lines.json")), 358)

    def test_archive_selection_requires_safe_same_version_paths(self):
        name = "common_lang/sd/event3/02/Ver19_1.cpk"
        good = "GL/data/" + name
        wrong = ["../../" + name, "/absolute/" + name, "GL/data/" + name.replace("Ver19", "Ver20"),
                 "GL/../data/" + name, "C:/path/" + name]
        self.assertEqual(select_members([good] + wrong, {name}), {name: good})
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            select_members([good, "GL/other/" + name], {name})
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            checked(b'{}')
