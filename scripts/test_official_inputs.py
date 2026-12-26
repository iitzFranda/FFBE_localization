import json
import unittest

from PIL import Image

from build_official_catalog import (
    LOCALE, battle_variants, challenge_text, digest, help_text, mainland_help, mainland_supplement,
    place_names, preserve_quest_lists, proofread_details, regional_text, special_quests, step_titles,
)
from build_official_frames import POPUP_BANNER, chinese_frame, match_pixels, paint_popup_banner, digest as image_digest
from build_official_scenes import SCENE, field_text, project_controls
from ffbe_cpk import to_fullwidth_display
from official_terms import equivalent_descriptions, normalize_names


def locale(stem):
    return json.loads((LOCALE / (stem + ".json")).read_text(encoding="utf8"))


class PinnedMasterTests(unittest.TestCase):
    def test_proofreading_requires_original_and_previous_translation(self):
        key = "MST_SPCHALLENGE_DES_1"
        en, old, updated = "Use magic!", "使用魔法（魔法）！", "使用魔法！"
        pages = {"en": {key: en}, "zh-CN": {key: old}}
        edits = {key: [digest(en), digest(old), updated]}
        self.assertEqual(proofread_details(pages, edits), {key: updated})
        for lang in ("en", "zh-CN"):
            with self.assertRaises(ValueError):
                proofread_details(pages | {lang: {key: "其他任务"}}, edits)
        with self.assertRaises(ValueError):
            proofread_details(pages, {key: [digest(en), digest(old), updated+"%s"]})

    def test_quest_pages_keep_english_and_use_the_same_native_keys(self):
        title = "MST_SPCHALLENGE_NAME_7"
        description = "MST_SPCHALLENGE_DES_7"
        group = "MST_SPCHALLENGE_SCHEDULE_NAME_7"
        blank = "MST_SPCHALLENGE_SYS_DES_7"
        source = {title: "Quest", description: "Clear one!", group: "Season", blank: "N/A"}
        active = {title: "任务"}
        base = {"en": {title: " Quest"}, "zh-CN": active}
        glossary = {digest("Clear one!"): "完成１次！", digest("Season"): "赛季"}
        extra, web = special_quests(source, active, glossary, base)
        self.assertEqual(extra, {description: "完成１次！", group: "赛季"})
        self.assertEqual(web["zh-CN"], {title: "任务", description: "完成１次！"})
        self.assertEqual(web["en"], {title: " Quest", description: "Clear one!", blank: "N/A"})
        with self.assertRaises(ValueError):
            special_quests(source | {title: "Campaign"}, active, glossary, base)
        with self.assertRaises(ValueError):
            special_quests(source, active, glossary | {digest("Old"): "旧"}, base)

    def test_quest_markup_repairs_only_known_malformed_styles(self):
        key = "MST_SPCHALLENGE_DES_1"
        source = '<font size="4">Arena'
        target = '<font size="4">斗技场</font>'
        self.assertEqual(special_quests({key: source}, {}, {digest(source): target},
                                       {"en": {}, "zh-CN": {}})[0], {key: target})
        with self.assertRaises(ValueError):
            special_quests({key: source}, {}, {digest(source): "斗技场<param=count>"},
                           {"en": {}, "zh-CN": {}})

    def test_names_use_only_verified_translations_and_compatible_families(self):
        key = "MST_MAGIC_NAME_1"
        en = {key: "Firaga", "MST_MONSTER_SKILL_NAME_1": "Firaga", "MST_AREA_NAME_1": "Firaga",
              "MST_MAGIC_NAME_2": "Fira", "MST_ABILITY_SHORTDESCRIPTION_1": "Use Firaga",
              "MST_ABILITY_SHORTDESCRIPTION_2": "A dazzling light", "MST_ABILITY_NAME_5": "Firaga"}
        existing = {k: "大火焰" for k in en}
        existing["MST_ABILITY_SHORTDESCRIPTION_1"] = "发动「大火焰」<br><param=unit>"
        existing["MST_ABILITY_NAME_5"] = "敌方魔法"
        pins = {"MAGIC": [[digest("Firaga"), digest("大火焰"), digest("爆炎")]]}
        changed, origins = normalize_names(en, existing, {key: {"爆炎"}}, pins)
        self.assertEqual(changed, {key: "爆炎", "MST_MONSTER_SKILL_NAME_1": "爆炎",
                                   "MST_ABILITY_SHORTDESCRIPTION_1": "发动「爆炎」<br><param=unit>"})
        self.assertEqual(origins["exact_name_reuse"], 1)
        with self.assertRaisesRegex(ValueError, "unverified terms"):
            normalize_names(en, existing, {key: {"烈炎"}}, pins)

    def test_personal_names_in_composite_units_and_generated_shops(self):
        key = "MST_UNIT_NAME_7"
        en = {key: "Yuna", "MST_UNIT_NAME_8": "Yunalesca", "MST_UNIT_NAME_9": "Summoner Yuna"}
        old = {key: "优娜", "MST_UNIT_NAME_8": "优娜蕾丝卡", "MST_UNIT_NAME_9": "召唤士优娜",
               "MST_NVSHOP_PRODUCT_NAME_1": "优娜蕾丝卡的碎片", "MST_NVSHOP_PRODUCT_LONG_DES_2": "兑换召唤士优娜的碎片×５０。"}
        pins = {"UNIT": [[digest("Yuna"), digest("优娜"), digest("尤娜")]]}
        changed, _ = normalize_names(en, old, {key: {"尤娜"}}, pins)
        self.assertNotIn("MST_UNIT_NAME_8", changed)
        self.assertNotIn("MST_NVSHOP_PRODUCT_NAME_1", changed)
        self.assertEqual(changed["MST_NVSHOP_PRODUCT_LONG_DES_2"], "兑换召唤士尤娜的碎片×５０。")

    def test_description_language_must_not_change_magnitude_or_commands(self):
        key = "MST_ABILITY_SHORTDESCRIPTION_21"
        original = {key: "<color=1>恢复５０ＨＰ</color>"}
        en = {key: "<color=1>Restore 50 HP</color>"}
        good = "<color=1>恢复５０生命值</color>"
        self.assertEqual(equivalent_descriptions(en, original, {key: {good}}), {key: good})
        for values in ({good.replace("５", "９")}, {good, "全体恢复"}, {good.replace("=1", "=2")}):
            self.assertFalse(equivalent_descriptions(en, original, {key: values}))

    def test_step_labels_require_matching_number_and_never_touch_prices(self):
        key = "MST_GACHA_DETAIL_NAME_31"
        text = "Ｓｔｅｐ Ｕｐ 召唤 （Ｓｔｅｐ ３）"
        en = {key: "Step Up Summon (Step 3)", "MST_GACHA_COST_31": "Step Up Summon (Step 3)"}
        values = {k: text for k in en}
        self.assertEqual(step_titles(en, values), {key: "阶梯召唤 （第３阶）"})
        self.assertNotIn("第４阶", step_titles({key: "Step Up Summon Step 4"}, values)[key])
        self.assertFalse(step_titles({key: "Featured Summon"}, values))

    def test_regional_clashes_preserve_r54_parameters(self):
        key = "MST_RULE_COND_1"
        source = "<param=item> x<param=count>"
        label = "<param=item> ｘ<param=count>"
        reviewed = {key: [digest(source), label]}
        self.assertEqual(regional_text({key: source}, {}, reviewed), {key: label})
        with self.assertRaises(ValueError):
            regional_text({key: source}, {key: "已翻译"}, reviewed)
        with self.assertRaises(ValueError):
            regional_text({key: source}, {}, {key: [digest(source), "只需１个"]})

    def test_region_collisions_and_prior_choices(self):
        en = {"A": "Wing", "B": "Booster", "C": "Charge", "D": "Login"}
        candidates = {"A": {"羽翼", "翼"}, "B": {"加速器"}, "C": {"突击"}, "D": {"登录"}}
        additional = {"A": "羽翼", "B": "强化药", "D": "登入"}
        checked = {"C": [digest("Charge"), digest("突击")]}
        count = mainland_supplement(en, {"X": "保留"}, additional, candidates, checked)
        self.assertEqual(count, {"reviewed": 1, "corroborated": 1})
        self.assertEqual(additional, {"A": "羽翼", "B": "强化药", "C": "突击", "D": "登录"})
        for old, source, opts in [
            ({"C": "冲锋"}, en, candidates), ({}, en | {"C": "Recover"}, candidates),
            ({}, en, candidates | {"C": {"冲锋"}}),
        ]:
            with self.assertRaises(ValueError):
                mainland_supplement(source, old, {}, opts, checked)

    def test_help_style_repairs_are_scoped_balanced_and_double_pinned(self):
        name = "MST_SPCHALLENGE_DES_1"
        zh = '＂任务<br><font size=""4"">完成</font>＂'
        pins = {name: (digest("Quest"), digest(zh))}
        self.assertEqual(mainland_help({name: "Quest"}, set(), {name: {zh}}, pins),
                         {name: '任务<br><font size="4">完成</font>'})
        with self.assertRaises(ValueError):
            mainland_help({name: "Quest"}, set(), {name: {"其他任务"}}, pins)
        for bad in ("<span>任务", "<b>任务</span>", "<page>任务", "任务%s", "任务<param=a>",
                    "任务<color=255:0:0>限定", "任务1", "任务</font>", "任务<script>"):
            with self.assertRaises(ValueError):
                help_text(name, "Quest", bad)
        with self.assertRaises(ValueError):
            help_text("MST_UNIT_NAME_1", "Quest", zh)
        with self.assertRaises(ValueError):
            help_text(name, "<param=s> Quest", zh)

    def test_counter_scope_and_variant_names(self):
        self.assertEqual(challenge_text("Clear within 2 turns"), "在２回合内通关")
        self.assertEqual(challenge_text("Clear the final battle within 2 turns"), "在２回合内完成最终战斗")
        self.assertIsNone(challenge_text("Clear the final battle within 2 turns using no items"))
        base = "MST_MONSTER_NAME_1"
        src = {base: "Wolf", base+"A": "Wolf", base+"B": "Wolf King", base+"C": "Wolf"}
        self.assertEqual(battle_variants(src, {base: "狼", base+"C": "灰狼"}, {}), {base+"A": "狼"})

    def test_area_names_match_both_key_kind_and_complete_label(self):
        src = {"MST_AREA_NAME_1": "Keep", "MST_DUNGEONS_NAME_2": "Keep",
               "MST_SKILL_NAME_3": "Keep", "MST_AREA_NAME_4": "Keep II"}
        self.assertEqual(place_names(src, {"MST_AREA_NAME_1"}, {"Keep": "要塞"}),
                         {"MST_DUNGEONS_NAME_2": "要塞"})

    def test_quest_parameter_separator_is_not_display_punctuation(self):
        key = "MST_QUESTSUB_TARGET_PARAM_"
        en = {key+"1": "red,blue", key+"2": "old,new", "MST_QUEST_NAME_1": "Quest"}
        entries = {key+"1": "红，蓝", key+"2": "老新", "MST_QUEST_NAME_1": "第一，第二"}
        preserve_quest_lists(en, entries)
        self.assertEqual(entries, {key+"1": "红,蓝", "MST_QUEST_NAME_1": "第一，第二"})


class SceneTests(unittest.TestCase):
    def test_preserve_script_timing_and_speaker(self):
        src = "<name=2><br>Hi<wait=90><keywait><page>Bye"
        local = "<name=2><br>你<wait=10>好！<wait=90><keywait><page>再见"
        self.assertEqual(field_text(src, local, {}, str), (None, "incompatible"))
        cues = [digest(local), [0, 2, 3, 4]]
        self.assertEqual(field_text(src, local, {}, str, {digest(src): cues}),
                         (local.replace("<wait=10>", ""), "mainland_timed"))
        for indices in ([0, 1, 3, 4], [0, -1], [0, 2, 4, 3], [0, 2, 3, 3, 4], [0, 5]):
            with self.assertRaises(ValueError):
                project_controls(src, local, [digest(local), indices])
        with self.assertRaises(ValueError):
            project_controls(src, local.replace("你", "我"), cues)
        self.assertEqual(field_text(src, local.replace("name=2", "name=3"), {}, str),
                         (None, "incompatible"))

    def test_blank_unknown_delimiters_and_bad_replacements(self):
        self.assertEqual(field_text("<blank>", "空", {}, str), (None, "blank"))
        self.assertEqual(field_text("Hello", "", {}, str), (None, "missing"))
        self.assertEqual(field_text("Hello", "你好1！", {}, str), ("你好１！", "mainland"))
        self.assertEqual(field_text("Hello", "你^好", {}, str), (None, "incompatible"))
        with self.assertRaises(ValueError):
            field_text("A<keywait>", "", {digest("A<keywait>"): "你好"}, str)
        self.assertFalse(SCENE.fullmatch("common_lang/sd/map/../Ver2_000.cpk"))

    def test_locale_input_consistency(self):
        glossary = locale("official-field")
        self.assertFalse(glossary.keys() & locale("official-timing").keys())
        for key, value in glossary.items():
            self.assertRegex(key, r"^[0-9a-f]{16}$")
            self.assertEqual(value, to_fullwidth_display(value))
        for key, (archive, sha) in locale("official-scenes").items():
            self.assertIsNotNone(SCENE.fullmatch(key))
            self.assertRegex(archive, r"^r54/[a-zA-Z0-9_-]+\.zip$")
            self.assertRegex(sha, r"^[0-9a-f]{64}$")


class FrameTests(unittest.TestCase):
    def test_rotated_atlas_padding_and_bounds(self):
        sheet = Image.new("RGBA", (5, 4))
        sheet.putpixel((2, 1), (255, 0, 0, 255))
        spec = {"frame": "{{1,1},{2,3}}", "rotated": True,
                "sourceSize": "{4,6}", "sourceColorRect": "{{1,2},{2,3}}"}
        tile = chinese_frame(sheet, spec)
        self.assertEqual(tile.size, (4, 6))
        self.assertEqual(tile.getpixel((1, 3)), (255, 0, 0, 255))
        self.assertEqual(tile.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertIsNone(chinese_frame(sheet, spec | {"frame": "{{3,1},{2,3}}"}))
        self.assertIsNone(chinese_frame(sheet, spec | {"sourceSize": "{1,2}"}))

    def test_verified_pair_and_battle_banner_end_caps(self):
        en = Image.new("RGBA", (176, 64))
        cn = Image.new("RGBA", (212, 64), "blue")
        cn.putpixel((211, 0), (255, 255, 0, 255))
        cn.putpixel((42, 0), (255, 0, 0, 255))
        self.assertRaises(ValueError, match_pixels, "battle_buff_a.png", en, cn, ["wrong", "digest"])
        result = match_pixels("battle_buff_a.png", en, cn, [image_digest(en), image_digest(cn)])
        self.assertEqual(result.size, en.size)
        self.assertEqual(result.getpixel((175, 0)), (255, 255, 0, 255))
        self.assertEqual(result.getpixel((24, 0)), (255, 0, 0, 255))

    def test_labels_and_guides_refer_to_one_image_only(self):
        single = locale("official-images")
        self.assertLessEqual(locale("official-guides").keys() | locale("official-labels").keys(), single.keys())
        sources = [single, locale("official-frames"), locale("global-controls"),
                   locale("official-areas"), locale("adapted-guides")]
        self.assertEqual(sum(map(len, sources)), len(set().union(*(d.keys() for d in sources))))
        for guide in (locale("official-guides") | locale("adapted-guides")).values():
            for left, top, right, bottom, _, _, caption in guide["blocks"]:
                self.assertTrue(0 <= left < right <= 640 and 0 <= top < bottom <= 755)
                self.assertEqual(caption, to_fullwidth_display(caption))
            for item in guide.get("diagrams", ()):
                left, top, right, bottom, size, caption = item[:6]
                self.assertTrue(0 <= left < right <= 640 and 168 < top < bottom < 755)
                self.assertGreaterEqual(size, 10)
                self.assertEqual(caption, to_fullwidth_display(caption))

    def test_collaboration_banner_keeps_the_pinned_source_and_fullwidth_lines(self):
        self.assertEqual(POPUP_BANNER["digest"], "aa463cd939edadfc")
        for item in POPUP_BANNER["diagrams"]:
            left, top, right, bottom, size, caption = item[:6]
            self.assertTrue(0 <= left < right <= 640 and 168 < top < bottom < 755)
            self.assertGreaterEqual(size, 10)
            self.assertEqual(caption, to_fullwidth_display(caption))
        self.assertEqual(POPUP_BANNER["diagrams"][0][5], "联动活动")
        self.assertEqual(POPUP_BANNER["diagrams"][1][5], "即将推出……")
        self.assertGreaterEqual(POPUP_BANNER["diagrams"][0][1], 596)
        self.assertLessEqual(POPUP_BANNER["diagrams"][0][3], 654)
        self.assertLessEqual(POPUP_BANNER["diagrams"][0][0], 74)
        self.assertGreaterEqual(POPUP_BANNER["diagrams"][0][2], 555)
        self.assertLessEqual(POPUP_BANNER["diagrams"][1][0], 176)
        self.assertGreaterEqual(POPUP_BANNER["diagrams"][1][0], 160)
        self.assertLessEqual(POPUP_BANNER["diagrams"][1][1], 670)
        self.assertGreaterEqual(POPUP_BANNER["diagrams"][1][2], 460)
        self.assertLessEqual(POPUP_BANNER["diagrams"][1][2], 478)
        self.assertGreaterEqual(POPUP_BANNER["diagrams"][1][3], 724)
        self.assertLessEqual(POPUP_BANNER["diagrams"][1][3], 732)
        source = LOCALE.parents[2] / "local-assets/offline/r54/development/zh-official/inspect-next/full-now/orig-popup_banner.png"
        if source.is_file():
            original = Image.open(source).convert("RGBA")
            painted = paint_popup_banner(original, r"C:/Windows/Fonts/NotoSansSC-VF.ttf")
            self.assertEqual(painted.getpixel((100, 690)), original.getpixel((100, 690)))
            self.assertLess(max(painted.getpixel((190, 690))[:3]), 40)
            self.assertGreater(painted.getpixel((337, 612))[0], 160)
        reward = json.loads((LOCALE / "official-guides.json").read_text(encoding="utf8"))
        tap, nxt = reward["global_rewardsummon_tuto1000_1.png"]["diagrams"]
        self.assertEqual(tap[5], "点击")
        self.assertEqual(nxt[5], "下次 ０")
        self.assertGreaterEqual(tap[1], 540)
        self.assertLessEqual(tap[3], 574)
        self.assertGreaterEqual(nxt[1], 640)
        self.assertGreaterEqual(nxt[3], 658)
