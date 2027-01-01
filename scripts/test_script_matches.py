import unittest

from build_scene_rows import (
    ELLE_REPLIES, chapter_edits, check_quiz_colors, corrected_source, digest, generate, mainland_wording,
)
from puzzle_scenes import TABLE, checked_prompts
from prepare_script_anchors import checked_anchors, script_lines
from scene_inventory import check_story_events, inventory, layout_check
from script_matches import bind_speaker, projection


def row(en, key="10"):
    return "^".join([key, en] + [""] * 7)


class OriginalScriptTests(unittest.TestCase):
    def test_two_or_three_quiz_options_follow_their_original_colors(self):
        check_quiz_colors("<name=7><br>Green: A<br>Blue: B", "<name=7><br>绿：甲<br>蓝：乙")
        en = "Red: A<br>Green: B<br>Blue: C<keywait>"
        check_quiz_colors(en, "红：甲<br>绿：乙<br>蓝：丙<keywait>")
        for bad in ("绿：乙<br>红：甲<br>蓝：丙", "红：甲<br>蓝：丙", "红：甲绿：乙蓝：丙"):
            with self.assertRaisesRegex(ValueError, "quiz"):
                check_quiz_colors(en, bad)

    def test_map_quiz_cannot_reorder_or_merge_answer_colors(self):
        path = "common_lang/sd/map4/SP7/Ver0_5165010100.cpk"
        src = row("Green: Gold<br>Blue: Silver<keywait>")
        cache = {"earlier": {}, "installed": {path: {TABLE: {"10": src}}}}
        book = {path: {"10": [digest(src), "绿：金<br>蓝：银<keywait>"]}}
        self.assertEqual(chapter_edits(cache, book)[src], book[path]["10"][1])
        book[path]["10"][1] = "蓝：银<br>绿：金<keywait>"
        with self.assertRaisesRegex(ValueError, "quiz"):
            chapter_edits(cache, book)

    def test_map_pagination_keeps_page_breaks_waits_and_parameter(self):
        path = "common_lang/sd/map/SP/Ver31_221010310.cpk"
        src = row("One. Two.<keywait><page><br><keywait><page>Three <param=4>.")
        cache = {"earlier": {}, "installed": {path: {TABLE: {"10": src}}}}
        text = "一。<keywait><page><br>二。<keywait><page>三。<param=4>"
        for v in (text, text.replace("<page>", "", 1), text.replace("param=4", "param=3"),
                  text.replace("<keywait><page>", "<page><keywait>", 1)):
            book = {path: {"10": [digest(src), v]}}
            if v == text:
                self.assertEqual(chapter_edits(cache, book), {src: text})
            else:
                with self.assertRaisesRegex(ValueError, "controls"):
                    chapter_edits(cache, book)

    def test_puzzle_inventory_reads_actual_tenth_column_by_path_and_table(self):
        path = "common_lang/sd/map/SP4/Ver13_3033010100.cpk"
        source, empty = row("First?"), row("", "11")
        other = row("OP", "120001")
        cached = {"10": source, "120001": other}
        labels = {"10": "第一个？", "11": "第二个？"}
        blob = (source + "^第一个？\r\n" + empty + "^第二个？\r\n" + other + "^OP").encode()
        actual = checked_prompts(path, blob, cached, labels)
        self.assertEqual(actual, {"10": "第一个？"})
        archive = {"earlier": {}, "installed": {path: {TABLE: cached, "map_teller_sg.txt": {"10": source}},
                                               path.replace("13_", "12_"): {TABLE: cached}}}
        report = inventory(archive, {}, packed_maps={path: actual})["map/SP4"]
        self.assertEqual(report["text"]["localized"], 1)
        self.assertEqual(report["text"]["packed_puzzle"], 1)
        self.assertEqual(report["text"]["fallback"], 3)
        self.assertEqual(report["text"]["map_label_fallback"], 2)
        self.assertEqual(report["speaker"]["fallback"], 1)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            inventory(archive, {source: "另一个？"}, packed_maps={path: actual})
        for damage in (blob.replace(b"First", b"Worst"), blob.replace("第二个".encode(), b""),
                       blob.splitlines()[0], blob + b"\n" + blob, source.encode(),
                       blob.replace(b"First?", b"")):
            with self.assertRaises(ValueError):
                checked_prompts(path, damage, cached, labels)

    def test_story_event_check_includes_tellers_and_separate_map_recaps(self):
        for label in ("event/SPR1", "event3/SPR55", "event4/SPR62", "map/digest", "event3/digest"):
            group = {"speaker": {}, "text": {"localized": 3}}
            check_story_events({label: group})
            for kind in group:
                group[kind]["fallback"] = 1
                with self.assertRaisesRegex(ValueError, label + " " + kind):
                    check_story_events({label: group})
                del group[kind]["fallback"]

    def test_elle_rebinding_does_not_edit_shared_tellers_or_other_replies(self):
        source = "<name=300001><br>Here!<wait=50>"
        for key in ELLE_REPLIES:
            self.assertEqual(corrected_source(key, source), "<name_npc=100002600><br>Here!<wait=50>")
            with self.assertRaisesRegex(ValueError, "source marker"):
                corrected_source(key, source.replace("300001", "300002"))
        self.assertEqual(corrected_source(digest(source), source), source)

    def test_name_correction_beats_archive_only_for_the_pinned_teller_row(self):
        p = "common_lang/sd/event2/SPR33/Ver9_12.cpk"
        file = "12_event_teller_sg.txt"
        a, b = row("Guard"), row("Guard", "11")
        cache = {"earlier": {}, "installed": {p: {file: {"10": a, "11": b}}},
                 "references": {p: {file: {"10": ["Guard", "守卫"], "11": ["Guard", "守卫"]}}}}
        edits = {"teller-row:" + digest(a): "卫兵"}
        text, _, _ = generate(cache, str, {}, edits, {})
        self.assertEqual(text, {a: "卫兵", b: "守卫"})
        cache["installed"][p][file]["10"] = a + "^"
        with self.assertRaisesRegex(ValueError, "Unmatched scene amendments"):
            generate(cache, str, {}, edits, {})

    def test_source_tables_preserve_commas_and_exclude_duplicate_keys(self):
        self.assertEqual(script_lines("10,a,b\r\n9,a\r\n9,b\nnope,foo\n11,"), {"10": "a,b"})
        with self.assertRaisesRegex(ValueError, "anchors"):
            checked_anchors(b"{}")

    def test_match_a_retranslated_line_only_on_exact_original(self):
        p = "common_lang/sd/event2/sub05/Ver1_30.cpk"
        name = "30_event_text_sg.txt"
        en = "<name=300015>Can you see it?<wait=30><keywait>"
        jp = "<name=300015>見えますか？<wait=30><keywait>"
        cn = "<name=200015>看得見嗎？<wait=60><keywait>"
        old = jp.replace("300015", "200015")
        raw = row(en)
        people = {"300015": row("Scout", "300015")}
        cache = {"earlier": {}, "installed": {p: {name: {"10": raw}, "30_event_teller_sg.txt": people}},
                 "references": {p: {name: {"10": ["Do you see it?", cn]}}}}
        refs = {"installed": {p: {name: {"10": jp}}}, "archive": {p: {name: {"10": old}}}, "prior": {}}
        def run():
            return generate(cache, lambda x: x.replace("見嗎", "见吗"), {}, {}, {}, anchors=refs)[0]
        self.assertEqual(run()[raw], "<name=300015>看得见吗？<wait=30><keywait>")
        people["200015"] = row("Other", "200015")
        self.assertNotIn(raw, run())
        del people["200015"]
        refs["archive"][p][name]["10"] = old.replace("？", "！")
        self.assertNotIn(raw, run())
        self.assertIsNone(bind_speaker(old, jp.replace("15", "16"), cn, people))
        self.assertIsNone(projection(en, cn))
        self.assertIsNone(projection(en, en.replace("keywait", "page")))

    def test_recap_uses_same_id_and_japanese_when_english_was_edited(self):
        p = "common_lang/sd/event3/02/Ver1_100.cpk"
        q = "common_lang/sd/event3/digest/Ver0_30.cpk"
        text = "100_event_text_sg.txt"
        recap = "30_event_text_sg.txt"
        en = "<name=100001>Wait!<wait=30>"
        revised = "<name=100001>Stop!<wait=50>"
        cn = "<name=100001>等一下！<wait=30>"
        jp = "<name=100001>待って！<wait=60>"
        target = row(revised)
        cache = {"earlier": {p: {text: {"10": row(en) + "^" + cn}}},
                 "installed": {q: {recap: {"10": target}}}, "references": {}}
        refs = {"installed": {q: {recap: {"10": jp}}}, "prior": {p: {text: {"10": jp}}}, "archive": {}}
        def run():
            return generate(cache, str, {}, {}, {}, anchors=refs)
        got, status, missing = run()
        self.assertEqual(got, {target: "<name=100001>等一下！<wait=50>"})
        self.assertEqual(status["matched_keys"], {"recap": 1})
        self.assertFalse(missing)
        second = "common_lang/sd/event3/03/Ver1_100.cpk"
        cache["earlier"][second] = {text: {"10": row(en) + "^" + cn.replace("等一下", "站住")}}
        refs["prior"][second] = refs["prior"][p]
        self.assertNotIn(target, run()[0])
        refs["installed"][q][recap]["10"] = jp.replace("100001", "100002")
        self.assertNotIn(target, run()[0])

    def test_recap_recovers_an_original_only_from_the_matching_edition(self):
        p = "common_lang/sd/event3/01/Ver1_123.cpk"
        q = "common_lang/sd/event3/digest/Ver0_456.cpk"
        text, recap = "123_event_text_sg.txt", "456_event_text_sg.txt"
        en, jp, cn = "<name=1>One day.", "<name=1>ある日。", "<name=1>有一天。"
        target = row("<name=1>Once.")
        cache = {"earlier": {p: {text: {"10": row(en) + "^" + cn}}},
                 "installed": {q: {recap: {"10": target}}},
                 "references": {p: {text: {"10": [en, cn]}}}}
        refs = {"installed": {q: {recap: {"10": jp}}}, "prior": {p: {text: {"10": en}}},
                "archive": {p: {text: {"10": jp}}}}
        def run():
            return generate(cache, str, {}, {}, {}, anchors=refs)[0]
        self.assertEqual(run().get(target), cn)
        refs["prior"][p][text]["10"] = "<name=1>別の日に。"
        self.assertNotIn(target, run())
        refs["prior"][p][text]["10"] = en
        cache["references"][p][text]["10"][0] = "<name=1>Some day."
        self.assertNotIn(target, run())

    def test_recap_diagnostics_are_identified_by_file_id_and_content(self):
        p = "common_lang/sd/event3/digest/Ver0_650010101.cpk"
        en = "Auto-advance check<br>Text advances after a wait of 120.<wait=120>"
        self.assertTrue(layout_check(p, "210836", en))
        self.assertFalse(layout_check(p, "210831", en))
        self.assertFalse(layout_check(p, "210836", "Look out!"))
        self.assertFalse(layout_check(p.replace("Ver0", "Ver1"), "210836", en))

    def test_inventory_counts_positions_separately_from_keys_and_skips_internal_rows(self):
        live = row("<name=1>Over here!")
        tables = {"map_text_sg.txt": {"10": live, "11": row("test", "11"), "12": row("...", "12")}}
        data = {"earlier": {}, "installed": {"common_lang/sd/map/01/Ver0_1.cpk": tables,
                                            "common_lang/sd/map/02/Ver0_2.cpk": tables}}
        report = inventory(data, {live: "<name=1>这边！"})["map/numbered"]["text"]
        self.assertEqual((report["distinct"], report["positions"], report["localized"]), (1, 2, 2))
        self.assertEqual((report["internal"], report["other_input"]), (2, 2))

    def test_pronouns_and_currency_avoid_lexical_and_formatting_changes(self):
        self.assertEqual(mainland_wording("妳看著牠。<wait=50>著名，显著。２Ｇｉｌ。"),
                         "你看着它。<wait=50>著名，显著。２金币。")
        self.assertEqual(mainland_wording("刻著名字<note=妳>"), "刻着名字<note=妳>")
        self.assertEqual(mainland_wording("https://example.invalid/著"), "https://example.invalid/著")
