import unittest

from build_shop_catalog import digest
from r54_display import additions, canonical_actors, check_label, numbers, panel_labels
from verify_challenge_text import check_condition


class ConditionTests(unittest.TestCase):
    def test_target_and_role_names(self):
        master = {"MST_UNIT_NAME_401008507": "海斗", "MST_ABILITY_NAME_910487": "黑雾",
                  "MST_UNIT_SUB_CATEGORY_NAME_10000003": "雷"}
        self.assertEqual(check_condition("36:401008507", "将海斗编入队伍", master), "unit")
        self.assertEqual(check_condition("21:910487", "使用「黑雾」后通关", master), "skill")
        self.assertEqual(check_condition("170:10000003", "仅用「雷」类别兵员通关（含同行者）", master),
                         "category")
        for rule, label in (("36:401008507", "将苇切编入队伍"), ("170:10000003", "仅用光类别（含同行者）"),
                            ("172:3:10000003", "３名雷类别兵员（含同行者）"), ("21:910487", "全体攻击提升")):
            with self.assertRaises(ValueError):
                check_condition(rule, label, master)

    def test_action_thresholds_and_duplicate_element_checks(self):
        self.assertEqual(check_condition("122:7", "达成８次以上连锁", {}), "chain")
        self.assertEqual(check_condition("59:1:1,59:2:1", "火、冰属性伤害各２次以上", {}), "elements")
        self.assertEqual(check_condition("77:123:5", "５回合内通关", {}), "turn_limit")
        self.assertEqual(check_condition("18:1:2:1", "用极限技击败目标", {}), "finisher_only")
        for rule, label in (("122:7", "达成７次连锁"), ("59:1:1,59:2:1", "冰属性伤害２次"),
                            ("77:123:5", "１５回合内通关"), ("15:1:2:1", "用极限技击败目标")):
            with self.assertRaises(ValueError):
                check_condition(rule, label, {})

    def test_actors_require_both_same_name_sources(self):
        pair = {"MST_NPC_NAME_100024800": "Milietta", "MST_UNIT_NAME_100028404": "Milietta",
                "MST_NPC_NAME_100028100": "Owl", "MST_UNIT_NAME_100030305": "Owl"}
        labels = {"MST_UNIT_NAME_100028404": "米莉耶塔", "MST_UNIT_NAME_100030305": "奥尔"}
        result = canonical_actors(pair, labels)
        self.assertEqual(result["MST_NPC_NAME_100024800"], "米莉耶塔")
        self.assertEqual(canonical_actors(pair, labels | result), {})
        with self.assertRaises(ValueError):
            canonical_actors(pair | {"MST_NPC_NAME_100028100": "A different character"}, labels)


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
        self.assertEqual(numbers("1,000 (November 2024)"), numbers("２０２４年１１月，第１０００名"))
        self.assertNotEqual(numbers("November 2024"), numbers("２０２４年１２月"))
        self.assertEqual(numbers("35 Million"), numbers("３５００万"))
        self.assertNotEqual(numbers("35 Million"), numbers("３５万"))
        self.assertEqual(numbers("FF Type-0"), numbers("ＦＦ零式"))
        self.assertNotEqual(numbers("1,2"), numbers("１２"))
        self.assertNotEqual(numbers("EX+１ × ５"), numbers("EX+１ × ４"))

    def test_control_sequences_and_fullwidth(self):
        check_label("example", "Acquire %d <param=item>!", "获得%d个<param=item>！")
        for broken in ("获得ｄ个<param=item>！", "获得%d个<param=other>！",
                       "获得%d个<param=item>!", "获得%d个<param=item>！^", "获得%d个<param=item>！\0"):
            with self.assertRaises(ValueError):
                check_label("example", "Acquire %d <param=item>!", broken)
