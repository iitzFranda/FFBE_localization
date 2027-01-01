import unittest

from build_shop_catalog import digest
from r54_display import (additions, canonical_actors, check_label, numbers, panel_labels,
                         prose_changes, simplified_prose)
from verify_challenge_text import check_condition


class ConditionTests(unittest.TestCase):
    def test_simplify_display_prose_without_changing_authors_or_markup(self):
        source = ("著名剧作家编著的名著，战功卓著，疗效显著。穿著者持有著名为"
                  "「剑」的武器。<color=1>妳让牠麻痺了。</color>{妳}%1$s"
                  "配合著使用。莫古力量与莫古力卫队。")
        expected = ("著名剧作家编著的名著，战功卓著，疗效显著。穿着者持有着名为"
                    "「剑」的武器。<color=1>你让它麻痹了。</color>{妳}%1$s"
                    "配合着使用。莫古力量与莫古力卫队。")
        self.assertEqual(simplified_prose("臭名昭著、恶名昭着、土着蛮族"), "臭名昭著、恶名昭著、土著蛮族")
        self.assertEqual(simplified_prose("伊尔梅亚的枯萎病"), "伊鲁米亚的枯木病")
        self.assertEqual(simplified_prose(source), expected)
        self.assertEqual(simplified_prose(expected), expected)
        for value in ("https://example.invalid/牠", r"C:\素材\妳", "assets/穿著", "<note=妳>原著"):
            self.assertEqual(simplified_prose(value), value)

    def test_display_changes_respect_source_and_skip_data_fields(self):
        changes = {"MST_ITEM_LONGDESCRIPTION_5": "带著麻痺箭",
                   "MST_ITEM_LONGDESCRIPTION_6": "沃尔斯托克的安洁莉丝剧团",
                   "MST_MONSTER_NAME_3A": "迷你莫古力抓捕者",
                   "MST_QUESTSUB_TARGET_PARAM_4": "带著麻痺箭"}
        english = dict.fromkeys(changes, "Text")
        english["MST_ITEM_LONGDESCRIPTION_5"] = changes["MST_ITEM_LONGDESCRIPTION_5"]
        self.assertEqual(prose_changes(english, changes),
                         {"MST_ITEM_LONGDESCRIPTION_6": "弗尔斯特克的安洁莉克剧团",
                          "MST_MONSTER_NAME_3A": "迷你莫古利抓捕者"})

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
