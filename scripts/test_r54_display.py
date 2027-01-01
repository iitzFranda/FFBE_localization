import unittest

from build_shop_catalog import digest
from r54_display import additions, check_label, numbers, panel_labels


class PanelQuestText(unittest.TestCase):
    def test_additions_are_tied_to_display_keys_and_untranslated_sources(self):
        key, en = "MST_MISSION_NAME_30330101", "Invitation to the Strange Mansion"
        patch = {key: [digest(en), "神秘宅邸的邀请函"]}
        self.assertEqual(additions({key: en}, set(), patch), {key: "神秘宅邸的邀请函"})
        with self.assertRaisesRegex(ValueError, "already translated"):
            additions({key: en}, {key}, patch)
        with self.assertRaisesRegex(ValueError, "Review"):
            additions({key: "Other mission"}, set(), patch)
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            additions({"MST_DEFINE_START": en}, set(), {"MST_DEFINE_START": patch[key]})
        with self.assertRaisesRegex(ValueError, "numeric"):
            additions({key: "Clear 10"}, set(), {key: [digest("Clear 10"), "通关９次"]})

    def test_pair_uses_current_amount_and_ignores_lookalikes(self):
        src = {
            "MST_PANEL_QUEST_NAME_1020103": "Spend 40950 Lapis",
            "MST_PANEL_QUEST_DES_1020103": "Spend a total of 40950 Lapis anywhere in the game. Every purchase counts.",
            "MST_ITEM_NAME_1020103": "Spend 40950 Lapis",
            "MST_PANEL_QUEST_NAME_100": "Spend 10 Lapis on items",
        }
        translated = panel_labels(src, {}, {})
        self.assertEqual(translated, {
            "MST_PANEL_QUEST_NAME_1020103": "花４０９５０宝石",
            "MST_PANEL_QUEST_DES_1020103": "在游戏中累计使用４０９５０宝石。每次消费都会计入进度。",
        })
        self.assertEqual(panel_labels(src, translated, {}), {})
        self.assertLessEqual(len(translated["MST_PANEL_QUEST_NAME_1020103"]), 8)
        with self.assertRaisesRegex(ValueError, "disagree"):
            panel_labels(src | {"MST_PANEL_QUEST_NAME_1020103": "Spend 41 Lapis"}, {}, {})
        with self.assertRaisesRegex(ValueError, "Missing paired"):
            panel_labels({"MST_PANEL_QUEST_NAME_1020103": "Spend 7499 Lapis"}, {}, {})

    def test_correct_region_and_quantities(self):
        key = "MST_PANEL_QUEST_NAME_111"
        source = "Get a total of 50 element chains!"
        text = "累计发动５０次属性连锁！"
        edits = {key: [digest(source), text]}
        self.assertEqual(panel_labels({key: source}, {}, edits), {key: text})
        with self.assertRaisesRegex(ValueError, "Review changed"):
            panel_labels({key: "Clear 50 quests!"}, {}, edits)
        with self.assertRaisesRegex(ValueError, "count"):
            panel_labels({key: source}, {}, {key: [digest(source), "累计发动５次属性连锁！"]})
        with self.assertRaisesRegex(ValueError, "Unknown"):
            panel_labels({}, {}, edits)
        self.assertEqual(numbers("Unit ATK 6,000+"), numbers("兵员攻击６０００以上"))
        self.assertEqual(numbers("1,200,000"), numbers("１２０００００"))
        self.assertNotEqual(numbers("1,2"), numbers("１２"))
        self.assertNotEqual(numbers("EX+１ × ５"), numbers("EX+１ × ４"))

    def test_control_sequences_and_fullwidth(self):
        check_label("example", "Acquire %d <param=item>!", "获得%d个<param=item>！")
        for broken in ("获得ｄ个<param=item>！", "获得%d个<param=other>！",
                       "获得%d个<param=item>!", "获得%d个<param=item>！^", "获得%d个<param=item>！\0"):
            with self.assertRaises(ValueError):
                check_label("example", "Acquire %d <param=item>!", broken)
