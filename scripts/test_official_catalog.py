from hashlib import sha256
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from build_official_catalog import (
    LOCALE, digest, display, localized_banner_titles, mainland_rows, safe, same_family, ui_catalog,
    unique_pairs,
)
from ffbe_cpk import to_fullwidth_display


class TextSelectionTests(unittest.TestCase):
    def test_engine_list_delimiters_and_visible_colons_are_distinct(self):
        key = "BATTLE_TEXT_ELEMENT_RESIST_LIST"
        en = ":".join(element + " Resistance" for element in
                      ("Fire", "Ice", "Lightning", "Water", "Wind", "Earth", "Light", "Dark"))
        en += ":Non-Elemental"
        values = [element + "属性耐性" for element in "火冰雷水风土光暗无"]
        src = {key: en, "TIME": "Time: 13:00"}
        archive = {key: (en, ":".join(values)), "TIME": (src["TIME"], "时间: 13:00")}
        localized, _ = ui_catalog(src, {}, archive, {}, {}, str)
        self.assertEqual(localized[key].split(":"), values)
        self.assertEqual(localized["TIME"], "时间： １３：００")
        for malformed in (values[:-1], list(reversed(values)), values+["其他"]):
            with self.assertRaisesRegex(ValueError, "element order"):
                ui_catalog(src, {}, {key: (en, ":".join(malformed))}, {}, {}, str)

    def test_non_unique_and_empty_rows_never_pick_the_last_translation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "main.csv"
            path.write_text("A^^新任务^^^^\nA^^新任务^^^^\nB^^斗技场^^^^\nB^^竞技场^^^^\n"
                            "C^^none^^^^\nD^^兵员^^^^\n", encoding="utf-8-sig")
            self.assertEqual(mainland_rows(path), {"A": "新任务", "D": "兵员"})
        self.assertEqual(unique_pairs([("A", "Help", "帮助"), ("A", "Help", "帮助"),
                                       ("B", "X", "甲"), ("B", "Y", "乙")]), {"A": ("Help", "帮助")})

    def test_priority_exclusions_and_local_file_wording(self):
        source = {"FRIEND_GIFT": "Send Gifts", "OLD": "Old", "NETWORK_FAIL": "Cannot load local files",
                  "TITLE_DELETE_DATA": "Load local data?", "BTN_SUPPORT": "Support",
                  "LANGUAGE_CHINESE": "Chinese", "AD": " ", "KEY": "Test", "URL": "https://example.net/",
                  "EVENT": "Soon", "EMPTY": "<blank>"}
        cn = {"FRIEND_GIFT": "赠送礼物", "OLD": "旧", "NETWORK_FAIL": "网络错误",
              "TITLE_DELETE_DATA": "删除所有资料？", "BTN_SUPPORT": "登出", "AD": "公历",
              "LANGUAGE_CHINESE": "繁体中文", "EMPTY": "领取"}
        archive = {k: (v, "参考文本") for k, v in source.items()}
        archive.update({"TITLE_DELETE_DATA": ("Download again?", "重新下载？"),
                        "EVENT": ("Closed", "已结束"), "BTN_SUPPORT": ("Support", "客服")})
        review = {"NETWORK_FAIL": [digest(source["NETWORK_FAIL"]), "本机数据加载失败。"]}
        dst, evidence = ui_catalog(source, cn, archive, {"OLD"}, review, str)
        self.assertEqual(dst, {"FRIEND_GIFT": "赠送礼物", "BTN_SUPPORT": "客服",
                               "NETWORK_FAIL": "本机数据加载失败。"})
        self.assertEqual(evidence["FRIEND_GIFT"], "mainland")
        with self.assertRaisesRegex(ValueError, "changed"):
            ui_catalog(source, cn, archive, {}, {"NETWORK_FAIL": ["old", "错误"]}, str)

    def test_placeholder_order_markup_and_escaped_percent(self):
        for src, text in [
            ("Success Rate: %d%%", "成功率：%d%%"),
            ("x%NUM% obtained.", "获得%NUM%个"),
            (r"%2\$s on %1\$s", r"等级%2\$s，日期%1\$s"),
            ("<color=0:255:0>+%02d</color>@<param=unit>", "<color=0:255:0>＋%02d</color>@<param=unit>"),
        ]:
            self.assertTrue(safe(src, text))
            self.assertEqual(text, display(text, str))
        self.assertEqual(display("NV %d%%@<param=num> 12!\n%s", str), "ＮＶ %d%%@<param=num> １２！\n%s")
        self.assertFalse(safe("%d%%", "成功率%d％"))
        self.assertFalse(safe("%NUM%", "％ＮＵＭ％"))
        self.assertFalse(safe("<param=x> %s", "<param=y> %s"))
        self.assertFalse(safe("<param=x>", "属性"))
        self.assertFalse(safe("Name", "数量%d"))
        self.assertFalse(safe("Name", "名称" * 180))
        self.assertFalse(safe("Unknown", "未知"))
        self.assertFalse(safe("A@B", "甲乙"))

    def test_exact_family_reuse_does_not_cross_type_or_override_ambiguity(self):
        src = {"MST_MONSTER_NAME_1": "Wolf", "MST_MONSTER_NAME_2": "Wolf",
               "MST_MONSTER_NAME_3": "Wolf", "MST_MONSTER_NAME_4": "Wolf ",
               "MST_MONSTER_SKILL_NAME_1": "Wolf", "MST_MONSTER_NAME_5": "Wing",
               "MST_MONSTER_NAME_6": "Wing", "MST_MONSTER_NAME_7": "Wing"}
        old = {"MST_MONSTER_NAME_1": "狼", "MST_MONSTER_NAME_5": "翼"}
        extra = {"MST_MONSTER_NAME_2": "狼", "MST_MONSTER_NAME_6": "飞翼"}
        self.assertEqual(same_family(src, old, extra), {"MST_MONSTER_NAME_3": "狼"})

    def test_banner_identity_and_specific_unit_names(self):
        rows = [{"name": "ABC Featured Summon", "name_override": True, "id": 7, "detail_id": 17},
                {"name": "ZZ", "id": 6, "name_override": False}]
        current = {"MST_GACHA_NAME_7": "Ｓｔｅｐ Ｕｐ 召唤", "MST_UNIT_NAME_5": "主人公"}
        en = {"MST_GACHA_NAME_7": "Step Up Summon", "MST_UNIT_NAME_5": "ABC"}
        terms = {"terms": {}, "exact": {}}
        fingerprint = sha256(b'[["7","ABC Featured Summon","17"]]').hexdigest()
        with patch("build_official_catalog.BANNER_ORDER", fingerprint):
            self.assertEqual(localized_banner_titles(en, current, rows, terms),
                             {"MST_GACHA_NAME_7": "主人公阶梯召唤"})
            rows[0]["detail_id"] = 18
            with self.assertRaisesRegex(ValueError, "associations"):
                localized_banner_titles(en, current, rows, terms)

    def test_fixed_text_has_only_fullwidth_display_characters(self):
        records = json.loads((LOCALE / "official-ui.json").read_text(encoding="utf8"))
        for key, (fingerprint, text) in records.items():
            self.assertRegex(fingerprint, "^[0-9a-f]{16}$")
            self.assertEqual(text, to_fullwidth_display(text), key)
        self.assertIn("保留存档", records["TITLE_DELETE_DATA"][1])
        self.assertEqual(records["TITLE_DELETE_MAP_DATA"][0], "9d403f89babd1e40")
        self.assertTrue(records["TITLE_DELETE_MAP_DATA"][1].endswith("是否继续？"))
        self.assertNotIn("Ｐｒｏｃｅｅｄ", records["TITLE_DELETE_MAP_DATA"][1])
        self.assertNotIn("装置", records["TITLE_DELETE_MAP_DATA"][1])
        self.assertNotIn("记忆体", records["TITLE_DELETE_MAP_DATA"][1])
        self.assertIn("设备存储空间", records["TITLE_DELETE_MAP_DATA"][1])
