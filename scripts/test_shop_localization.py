import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from build_shop_catalog import (
    LOCALE, MASTER, apply_review, build_master, checked, digest, entity_names,
    offline_banners, offline_labels, permanent_products, product_description, reference_text,
    reward_name, summon_description, summon_title, visible,
)
from build_shop_captions import LABELS, price_button, render
from extend_unit_catalog import UI_TABLE, english_index
from ffbe_cpk import to_fullwidth_display
from prepare_shop_inputs import BUTTONS, REFERENCE, STANDALONE, unpack_buttons
from prepare_unit_inputs import reference_members
from test_extend_unit_catalog import sample_index


class ShopCatalogTests(unittest.TestCase):
    def test_scope_is_opt_in_and_cannot_pick_up_transaction_fields(self):
        data = sample_index(b"MST_GACHA_NAME_123", b"Summon")
        self.assertEqual(english_index(data), {})
        self.assertEqual(english_index(data, include=MASTER.fullmatch), {"MST_GACHA_NAME_123": "Summon"})
        for key in ("MST_NVSHOP_PRODUCT_PRICE_12", "MST_GACHA_COST_123",
                    "MST_BUNDLE_NAME_1_OTHER", "MST_TOWNSTORE_COMMENT_2"):
            self.assertIsNone(MASTER.fullmatch(key))
        self.assertTrue(MASTER.fullmatch("MST_TOWNSTORE_COMMENT_12_1"))

    def test_reference_is_the_newest_requested_locale_only(self):
        manifest = {"abcdefg1": {"table": UI_TABLE}, "abcdefg2": {"table": "F_TEXT_TOWN_STORE_COMMENT"},
                    "abcdefg3": {"table": "F_TEXT_UNITS_NAME"}}
        files = ["localized_texts/zh/Ver1_abcdefg1.dat", "localized_texts/zh/Ver2_abcdefg2.dat",
                 "localized_texts/en/Ver4_abcdefg2.dat", "localized_texts/zh/Ver1_abcdefg2.dat",
                 "../localized_texts/zh/Ver9_abcdefg2.dat"]
        self.assertEqual(reference_members(files, manifest, REFERENCE), files[:2])

    def test_fullwidth_does_not_change_countdown_or_tokens(self):
        src = "<center>NV %02d:%.2d %1$s {0} 50%</center>\n"
        dst = "<center>ＮＶ %02d：%.2d %1$s {0} ５０％</center>\n"
        self.assertEqual(to_fullwidth_display(src), dst)
        self.assertTrue(checked(src, dst))
        for bad in (dst.replace("%.2d", "%d"), dst.replace("%1$s", "％１＄ｓ"),
                    dst.replace("</center>", ""), dst.replace("ＮＶ", "NV")):
            self.assertFalse(checked(src, bad))
        self.assertFalse(checked("https://game.example/example", "商店"))
        self.assertFalse(checked("assets/main.png", "商店"))
        self.assertFalse(checked("a@b", "甲乙"))
        self.assertFalse(visible("<na>"))
        self.assertFalse(visible("NA"))

    def test_stale_sources_ambiguous_and_previously_translated_rows_are_ignored(self):
        rows = [("a", "changed", "商店"), ("b", "b", "商店"), ("b", "b", "礼包"),
                ("old", "old", "不要覆盖"), ("new", "new", "礼包10")]
        sources = {k: k for k in ("a", "b", "old", "new")}
        self.assertEqual(reference_text(rows, sources, {"old"}, str), {"new": "礼包１０"})
        with self.assertRaisesRegex(ValueError, "Unexpected r54"):
            apply_review(sources, {}, {"a": [digest("old"), "召唤"]}, set())

    def test_titles_and_item_descriptions_require_a_unique_name(self):
        english = {"MST_UNIT_NAME_1": "Hero", "MST_UNIT_NAME_2": "Hero", "MST_ITEM_NAME_3": "Token"}
        base = {"MST_UNIT_NAME_1": "英雄甲", "MST_UNIT_NAME_2": "英雄乙", "MST_ITEM_NAME_3": "代币"}
        names = entity_names(english, base)
        self.assertNotIn("Hero", names)
        self.assertIsNone(summon_title("Hero Featured Summon", names, {}))
        self.assertEqual(product_description("Exchange for Token x12.", names, {}), "兑换代币×１２。")
        self.assertIsNone(product_description("Exchange for Hero.", names, {}))
        english["MST_GACHA_NAME_3"] = "Hero Step-Up Summon"
        english["MST_GACHA_NAME_4"] = "Hero Step-Up Summon"
        result = build_master(english, base, {}, {"Hero": "英雄"}, {}, reserved={"MST_GACHA_NAME_4"})
        self.assertEqual(result, {"MST_GACHA_NAME_3": "英雄阶梯召唤"})

    def test_generated_descriptions_require_the_specific_event_and_currency(self):
        source = "Use Token to acquire rewards in the Festival Box Summon!"
        titles = {"Festival Box Summon": "庆典箱召唤"}
        self.assertEqual(summon_description(source, titles, {"Token": "代币"}),
                         "使用代币，即可在「庆典箱召唤」中获得奖励！")
        self.assertIsNone(summon_description(source, {}, {"Token": "代币"}))
        self.assertIsNone(summon_description(source, titles, {}))
        self.assertEqual(summon_description("7-step summon. Review each step's contents above.", {}, {}),
                         "本次召唤共７阶。各阶内容请查看上方说明。")

    def test_permanent_products_follow_the_pinned_order_and_never_replace_master_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "shops.json"
            source = json.dumps({"shops": [{"products": [{"reward": "20:8:10,23:8:1", "price": 99}]}]})
            path.write_text(source, encoding="utf8")
            previous = {"MST_ITEM_NAME_8": "碎片", "MST_IMPORTANT_ITEM_NAME_8": "兑换券"}
            with patch("build_shop_catalog.SHOPS_SHA256", hashlib.sha256(source.encode()).hexdigest()):
                got = permanent_products(path, previous, {"MST_NVSHOP_PRODUCT_NAME_940001000"})
                self.assertEqual(got, {"MST_NVSHOP_PRODUCT_LONG_DES_940001000": "兑换碎片×１０、兑换券。",
                                       "MST_NVSHOP_PRODUCT_SHORT_DES_940001000": "碎片×１０、兑换券"})
                path.write_text(source.replace("20:8", "21:8"), encoding="utf8")
                with self.assertRaisesRegex(ValueError, "ordering"):
                    permanent_products(path, previous, set())

    def test_quantities_and_trust_are_independent_of_price(self):
        existing = {"MST_UNIT_NAME_904000105": "信赖度莫古利", "MST_UNIT_NAME_900020401": "金属小仙人掌王"}
        self.assertEqual(reward_name("10:904000105:1:100:1:500:0:0:100000050", existing),
                         "信赖度莫古利（通用５０％）")
        self.assertEqual(reward_name("10:900020401:10:100:60", existing), "金属小仙人掌王×１０")
        with self.assertRaisesRegex(ValueError, "affinity"):
            reward_name("10:904000105:1:100:1:1500", existing)
        with self.assertRaisesRegex(ValueError, "quantity"):
            reward_name("10:904000105:0", existing)

    def test_reviewed_labels_use_fullwidth_and_keep_source_signatures(self):
        raw = json.loads((LOCALE / "shop-ui.json").read_text("utf8"))
        for key, (expected, text) in raw.items():
            self.assertRegex(expected, r"^[a-f0-9]{16}$")
            self.assertEqual(text, to_fullwidth_display(text), key)
        terms = json.loads((LOCALE / "shop-terms.json").read_text("utf8"))
        self.assertEqual(terms["offline"]["MST_BUNDLE_NAME_990000113"], "超级豪华礼包")
        for group in (*terms.values(), offline_labels(), offline_banners()):
            for key, value in group.items():
                self.assertEqual(to_fullwidth_display(value), value, key)
        self.assertEqual(offline_labels()["STEP 1 / 7"], "第１／７阶")
        self.assertEqual(offline_labels()["10+1 summons"], "１０＋１次召唤")


class ShopImageTests(unittest.TestCase):
    def test_complete_button_pairs_and_distinct_images(self):
        groups = json.loads(LABELS.read_text("utf8"))
        names = [name for entries in groups.values() for name in entries]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(groups["standalone"]), {Path(n).name for rows in STANDALONE.values() for n in rows})
        for pack in BUTTONS:
            for key, (text, style, expected) in groups[pack].items():
                other = key[:-5] + ("1" if key.endswith("2.png") else "2") + ".png"
                self.assertEqual(groups[pack][other][:2], [text, style])
                self.assertRegex(expected, r"^[a-f0-9]{16}$")
                self.assertEqual(text, to_fullwidth_display(text))

    def test_summon_cost_strip_and_border_are_unchanged(self):
        for size, cost_y in (((204, 96), 53), ((198, 88), 49), ((304, 136), 76)):
            original = Image.new("RGBA", size, (5, 9, 70, 255))
            with patch("build_shop_captions.draw_caption", side_effect=lambda im, *a, **kw: im):
                got = price_button(original.copy(), "gacha_btns_gold_1_1.png", "召唤", "top", None)
            self.assertNotEqual(got.tobytes(), original.tobytes())
            for box in ((0, cost_y, size[0], size[1]), (0, 0, size[0], 10)):
                self.assertEqual(got.crop(box).tobytes(), original.crop(box).tobytes())

    def test_reject_bad_resources_and_unrecognized_style(self):
        with self.assertRaisesRegex(ValueError, "Unsupported label"):
            render("bad.png", Image.new("RGBA", (20, 20)), "测试", "invalid", None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bundle.zip"
            inner = BytesIO()
            with ZipFile(inner, "w") as nested:
                nested.writestr("native/en/sd/gacha/Ver58_gacha1.cpk", b"wrong revision")
            with ZipFile(path, "w") as z:
                z.writestr("r54/data-010.zip", inner.getvalue())
            with patch("prepare_shop_inputs.STANDALONE", {"r54/data-010.zip": ()}):
                with self.assertRaisesRegex(ValueError, "Unexpected r54 button"):
                    unpack_buttons(path, Path(folder))
            self.assertFalse((Path(folder) / "Ver58_gacha1.cpk").exists())


if __name__ == "__main__":
    unittest.main()
