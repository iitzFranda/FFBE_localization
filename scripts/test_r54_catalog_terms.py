import unittest

from build_shop_catalog import digest
from r54_catalog_terms import catalog_terms, revise, shared_labels


class CatalogTerminologyTests(unittest.TestCase):
    def test_shared_widgets_require_original_and_previous_translation(self):
        key = "UNIT_SELL_RESULT"
        en, old = "Sold for <param=gil> gil.", "售出获得<param=gil>ＧＩＬ。"
        ui = {key: en}
        current = {key: old}
        text = "已出售兵员，获得<param=gil>金币。"
        def patch(value):
            return {key: [digest(en), digest(old), value]}
        self.assertEqual(shared_labels(ui, current, patch(text)), {key: text})
        for source, before, new in ((ui, current, text.replace("gil", "cost")),
                                    (ui, current, text.replace("金币", "２金币")),
                                    (ui, {key: "售出"}, text),
                                    ({key: en[:-1]}, current, text)):
            with self.assertRaises(ValueError):
                shared_labels(source, before, patch(new))

    def test_guarantees_discounts_and_ticket_steps_keep_different_meanings(self):
        key = "MST_GACHA_EXPLAIN_LONG_164"
        for source, expected in (
                ("ＳＴＥＰ２开始可确保获得１名以上★５兵员！", "从第２阶起，每阶必得至少１名★５兵员！"),
                ("每个ＳＴＥＰ都包含各种优惠、额外道具与更多奖励！", "每一阶都有折扣、额外道具等奖励！"),
                ("可透过ＳＴＥＰ ＵＰ召唤，在ＳＴＥＰ ５获得道具。", "可通过阶梯召唤，在第５阶获得道具。")):
            self.assertEqual(revise(key, source), expected)
            self.assertEqual(revise(key, expected), expected)
        self.assertEqual(revise("MST_ITEM_NAME_7", "碎片ＳＴＥＰ ＵＰ ＩＸ"), "碎片阶梯 ＩＸ")

    def test_only_visible_currency_and_probability_words_change(self):
        key = "MST_DESCRIPTION_FORMAT_1,37,47"
        before = ("<if cond=param;1;1/ne/0>提高从战斗获得ＧＩＬ的量<get_param proc=1 index=1>％。</if>"
                  "<br>掉落机率%1$d％{几率}。<color=机率>Ｇｉｌ</color> ＧＩＬＧＡＭＥＳＨ")
        after = ("<if cond=param;1;1/ne/0>战斗获得的金币增加<get_param proc=1 index=1>％。</if>"
                 "<br>掉落概率%1$d％{几率}。<color=机率>金币</color> ＧＩＬＧＡＭＥＳＨ")
        self.assertEqual(catalog_terms({key: "Currency"}, {key: before}), {key: after})
        self.assertEqual(catalog_terms({key: before}, {key: before}), {})
        self.assertEqual(catalog_terms({}, {key: before}), {})
        self.assertEqual(revise("MST_QUESTSUB_TARGET_PARAM_4", before), before)
        for path in ("https://example.invalid/ＧＩＬ", "assets/几率", r"C:\素材\ＧＩＬ"):
            self.assertEqual(revise(key, path), path)

    def test_replay_and_help_follow_current_dungeon_labels(self):
        self.assertEqual(revise("MST_PLAYBACK_EVENT_NAME_30300401", "盗贼の砦１"), "盗贼巢穴１")
        old = "・完成「次元の狭间」＞「富豪の间」"
        self.assertEqual(revise("MST_SPCHALLENGE_SYS_DES_110117", old), "・通关「次元夹缝」中的「富豪之间」。")
        self.assertEqual(revise("MST_SPCHALLENGE_SYS_DES_110120", old), old)
        self.assertEqual(revise("MST_RULE_NAME_20321", "类别「钢の錬金术师」"), "类别「钢之炼金术师」")


if __name__ == "__main__":
    unittest.main()
