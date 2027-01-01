import json
import unittest

from build_r54_routes import CHAPTER, LOCALE, chapters, digest, route_labels


class Routes(unittest.TestCase):
    def test_source_id_and_number_must_agree(self):
        key = "MST_MISSION_NAME_3010196"
        title = "Vault of Hidden Treasures 12/21"
        text = "秘密的宝物库 １２／２１"
        patch = {key: (digest(title), text)}
        self.assertEqual(route_labels({key: title}, {}, {}, patch), {key: text})
        for wrong in ("秘密的宝物库 １２／１１", "秘密的宝物库 12/21", "秘密的宝物库", "秘密<name=5>１２／２１"):
            with self.assertRaises(ValueError):
                route_labels({key: title}, {}, {}, {key: (digest(title), wrong)})
        with self.assertRaises(ValueError):
            route_labels({key: title + "!"}, {}, {}, patch)
        with self.assertRaises(ValueError):
            route_labels({key: title}, {}, {key}, patch)
        with self.assertRaises(ValueError):
            route_labels({key: title}, {}, {}, {"MST_DEFINE_ID": (digest(title), text)})

    def test_japanese_title_resolves_mistranslated_dates(self):
        key = "MST_MISSION_NAME_3010001"
        en = "Find Chocolate! -Beach- VIII/3"
        cn = "寻找陆行鸟！海岸篇 ８／３"
        patch = {key: (digest(en), cn)}
        self.assertEqual(route_labels({key: en}, {key: "チョコボを探せ！-海岸- 8/3"}, {}, patch), {key: cn})
        with self.assertRaisesRegex(ValueError, "number"):
            route_labels({key: en}, {key: "別の任務 9/3"}, {}, patch)

    def test_chapter_order_and_part_names_are_unique(self):
        self.assertIsNone(CHAPTER.fullmatch("Chapter II of World Edition"))
        titles = []
        for world in ("パラデイア", "狭間の世界"):
            for n, count in enumerate((3, 2, 3, 3, 2, 3, 2, 2, 2, 1), 1):
                for part in {3: ("前編", "中編", "後編"), 2: ("前編", "後編"), 1: ("",)}[count]:
                    titles.append(f"{world}編{n}章{part}")
        titles = titles[:45] + [f"リヴォーニア編{i}章" for i in range(1, 13)]
        ref = {f"MST_DUNGEONS_NAME_{i}": t for i, t in enumerate(titles, 60012)}
        output = chapters(ref, {k: "title" for k in ref})
        self.assertEqual(output["MST_DUNGEONS_NAME_60015"], "帕拉迪亚 第二章前篇")
        self.assertEqual(output["MST_DUNGEONS_NAME_60020"], "帕拉迪亚 第四章前篇")
        self.assertEqual(output["MST_DUNGEONS_NAME_60068"], "利波尼亚篇 第１２章")
        with self.assertRaisesRegex(ValueError, "identical"):
            chapters(ref | {"MST_DUNGEONS_NAME_60015": "パラデイア編1章前編"}, ref)
        with self.assertRaisesRegex(ValueError, "missing"):
            chapters({}, ref)

    def test_template_and_data_fields_are_not_route_labels(self):
        areas = json.loads((LOCALE / "r54-areas.json").read_text(encoding="utf8"))
        self.assertTrue(all(k.startswith("MST_AREA_NAME_") for k in areas))
        self.assertIn("拉比斯", {v[1] for v in areas.values()})
        self.assertEqual({v[1] for v in areas.values() if v[1].startswith("寻找陆行鸟！")},
                         {"寻找陆行鸟！海岸篇", "寻找陆行鸟！幽灵船篇", "寻找陆行鸟！沙漠篇"})

    def test_two_identical_english_titles_have_distinct_stage_records(self):
        missions = json.loads((LOCALE / "r54-missions.json").read_text(encoding="utf8"))
        for left, right, first, second in [(5000107, 5000109, "ＦＦＶＩＩ", "ＦＦＩＸ"),
                                          (8790101, 8790102, "中级", "上级")]:
            a = missions["MST_MISSION_NAME_" + str(left)]
            b = missions["MST_MISSION_NAME_" + str(right)]
            self.assertEqual(a[0], b[0])
            self.assertTrue(a[1].endswith(first))
            self.assertTrue(b[1].endswith(second))
