import json
from pathlib import Path
import tempfile
import unittest

from extend_unit_catalog import (
    DETAILS, HEADER, REFERENCE_SCOPE, ROW, TERMS, UI_TABLE, ability_fingerprint,
    awakening_items, changed_abilities, check_equipment_variables, check_gear_effects,
    coverage_rows, crafting_books, dated_label, detail_translations,
    effect_fingerprint, english_index, important_item, item_fingerprint, item_name, load_json, match_rows,
    matching_templates, PHRASES, repeats, reviewed_ability_descriptions, reviewed_effects, specific_ability_names,
    reviewed_item_names, supplement, translate_template, unit_profile_exceptions,
)
from ffbe_cpk import to_fullwidth_display
from prepare_unit_inputs import reference_members
from unit_effects import describe, field_description


def sample_index(key=b"MST_UNIT_NAME_12", text=b"Name"):
    pool = key + b"\0" + text + b"\0"
    rows = HEADER.size + 64
    index = rows + ROW.size
    header = HEADER.pack(b"EXVTXT01", 1, 0, index + 4 + len(pool), 1, 1, 1, 0,
                         HEADER.size, rows, index, index + 4, len(pool))
    return header + bytes(64) + ROW.pack(0, len(key), len(key) + 1, len(text), 0) + bytes(4) + pool


class IndexTests(unittest.TestCase):
    def test_only_selected_families(self):
        self.assertEqual(english_index(sample_index()), {"MST_UNIT_NAME_12": "Name"})
        self.assertEqual(english_index(sample_index(b"MST_MISSION_NAME_12")), {})
        self.assertIsNotNone(REFERENCE_SCOPE.fullmatch("F_TEXT_UNITS_NAME"))
        self.assertIsNone(REFERENCE_SCOPE.fullmatch("F_TEXT_MISSION_NAME"))

    def test_malformed_index_never_yields_partial_catalog(self):
        raw = sample_index()
        for data in (b"", raw[:-1], b"BAD" + raw[3:], raw[:-1] + b"!", sample_index(text=b"A\0B")):
            with self.assertRaises(ValueError):
                english_index(data)

    def test_rebalance_not_whitespace(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "previous.ndjson"
            path.write_text(json.dumps({"key": "a", "v": ["20%"]}) + "\n" +
                            json.dumps({"key": "b", "v": ["Text  "]}), encoding="utf-8")
            self.assertEqual(changed_abilities(path, {"a": "25%", "b": "Text"}), {"a"})

    def test_select_only_latest_required_reference_tables(self):
        manifest = {"12345678": {"table": UI_TABLE}, "87654321": {"table": "F_TEXT_MISSION_NAME"}}
        path = r"archive\localized_texts\zh\Ver11_12345678.dat"
        lines = [path, path.replace("11_", "3_"), path.replace("zh", "en").replace("11_", "42_"),
                 path.replace("12345678", "87654321"), path.replace("archive", "..")]
        self.assertEqual(reference_members(lines, manifest), [path])
        with self.assertRaises(ValueError):
            reference_members([lines[2], lines[4]], manifest)
        with self.assertRaises(ValueError):
            reference_members([path, path.replace("archive", "copy")], manifest)


class CatalogueTests(unittest.TestCase):
    def test_missing_counts_exclude_non_display_sources_but_not_text_after_tags(self):
        keys = [f"MST_UNIT_EXPLAIN_FUSION_{n}" for n in range(6)]
        english = dict(zip(keys, [" ", "<br>", "NA", "Old", "<color>New</color>", "Shared"]))
        count = coverage_rows(english, {}, {keys[3]: "旧"}, {keys[5]: "通用"})
        self.assertEqual(count["MST_UNIT_EXPLAIN_FUSION"],
                         {"before": 1, "after": 2, "total": 5, "visible": 3, "visible_missing": 1})

    def test_plain_equipment_tokens_survive_display_conversion(self):
        key = "EQUIP_NG_REQUIRED_EQUIPMENT"
        en = {key: "Equip <color=255:255:0>item_name</color>."}
        label = "装备<color=255:255:0>item_name</color>!"
        output = match_rows([(key, en[key], label)], en, {}, lambda text: text, interface=True)
        self.assertEqual(output, {key: label[:-1] + "！"})
        check_equipment_variables(en, output)
        for bad in (label, to_fullwidth_display(label), "装备<param=item_name>"):
            with self.assertRaises(ValueError):
                check_equipment_variables(en, {key: bad})

    def test_unit_placeholders_and_duplicated_rabite_description(self):
        bio = "MST_UNIT_EXPLAIN_DESCRIPTION_"
        unit = "MST_UNIT_NAME_"
        english = {unit + "304000503": "Rabite", bio + "304000503": "A rabite's ears",
                   unit + "312000307": "Kevin", bio + "312000307": "A rabite's ears",
                   unit + "312000807": "Divine Fist Kevin", bio + "312000807": "New bio",
                   bio + "1": "SD3 collab NA", bio + "2": "SD3 collab NA"}
        catalog = {bio + "312000307": "拉比兔", unit + "1": "甲", unit + "2": "乙"}
        changed = unit_profile_exceptions(english, catalog)
        self.assertIn("凯文", changed[bio + "312000307"])
        self.assertNotIn(bio + "312000807", changed)
        self.assertNotIn(bio + "304000503", changed)
        self.assertEqual(changed[bio + "1"], "联动兵员：甲")
        self.assertEqual(changed[bio + "2"], "联动兵员：乙")

    def test_special_equipment_must_still_have_reviewed_effects(self):
        gear = {"301003700": {"8DZGF4Nn": "1", "Jn6BbR2P": "1,0,0,0,0,0,0,0", "t42Xb3jV": ""},
                "405006900": {"t42Xb3jV": "100740,100020", "fh31sk7B": "500", "PC97pWQj": "100",
                              "Pn5w9dfh": "40", "T8xMDAZ4": "40"}}
        abilities = {"100740": {"a4hXTIm0": "3", "oPD4yL58": "1", "2kq0BpnD": "32", "Ha9G5sCS": "5"},
                     "100020": {"a4hXTIm0": "3", "oPD4yL58": "1", "2kq0BpnD": "1", "Ha9G5sCS": "0,0,0,0,20,0,0"}}
        check_gear_effects(gear, abilities)
        for table in (gear, abilities):
            for row in table.values():
                for key, old in row.items():
                    row[key] = "changed"
                    with self.assertRaises(ValueError):
                        check_gear_effects(gear, abilities)
                    row[key] = old

    def test_item_titles_bind_two_sources_and_cannot_cross_families(self):
        item, gear = "MST_ITEM_NAME_1", "MST_EQUIP_ITEM_NAME_1"
        en = {item: "A", gear: "A", "MST_ITEM_LONGDESCRIPTION_1": "B"}
        reviewed = {item: [item_fingerprint(item, "甲", en), "甲布"]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, ident in (("ITEM", "tL6G9egd"), ("EQUIP_ITEM", "J1YX9kmM")):
                (root / f"F_{name}_MST.ndjson").write_text(
                    json.dumps({ident: "1", "G4L0YIB2": "甲"}), encoding="utf-8")
            self.assertEqual(reviewed_item_names(root, en, reviewed), {item: "甲布"})
            with self.assertRaises(ValueError):
                reviewed_item_names(root, en | {"MST_ITEM_LONGDESCRIPTION_1": "C"}, reviewed)
            with self.assertRaises(ValueError):
                reviewed_item_names(root, en, {gear: reviewed[item]})
            with self.assertRaises(ValueError):
                reviewed_item_names(root, en, {item: [item_fingerprint(item, "乙", en), "乙布"]})

    def test_details_are_field_scoped_exact_and_do_not_rewrite_control_tags(self):
        import hashlib
        field = "MST_ITEM_LONGDESCRIPTION"
        source = "Example<br>Details: %s"
        digest = hashlib.sha256(source.encode()).hexdigest()[:24]
        approved = {field: {digest: "示例<br>详情：%s"}}
        en = {field + "_1": source, field + "_2": source, field + "_3": source + "!",
              "MST_EQUIP_ITEM_LONGDESCRIPTION_1": source}
        self.assertEqual(detail_translations(en, {field + "_2": "已有译文"}, approved),
                         {field + "_1": "示例<br>详情：%s"})
        for bad in ["示例：%s", "示例<br>详情：%d", "示例<br>详情: %s"]:
            with self.assertRaises(ValueError):
                detail_translations(en, {}, {field: {digest: bad}})
        for group in load_json(DETAILS).values():
            for key, value in group.items():
                self.assertRegex(key, r"^[a-f0-9]{24}$")
                self.assertEqual(value, to_fullwidth_display(value))

    def test_placeholder_corrections_require_id_type_target_and_exact_effect(self):
        row = {"Ga5V42LZ": "1", "a4hXTIm0": "3", "oPD4yL58": "0", "Isb1GDe2": "4",
               "Af2Pc0Jz": "4", "2kq0BpnD": "32", "Ha9G5sCS": "5"}
        key = "MST_ABILITY_SHORTDESCRIPTION_1"
        english = {key: "Something", "MST_ABILITY_NAME_1": "Example"}
        label = "每回合恢复５％法力值"
        approved = {"1": [ability_fingerprint(row, english), label]}
        self.assertEqual(reviewed_ability_descriptions([row, row | {"Ga5V42LZ": "2"}], english, approved),
                         {key: label})
        for altered in ([], [row, row], *([row | {field: "99"}] for field in row)):
            with self.assertRaises(ValueError):
                reviewed_ability_descriptions(altered, english, approved)
        for field in english:
            with self.assertRaises(ValueError):
                reviewed_ability_descriptions([row], english | {field: "Updated"}, approved)
        for bad in ("每回合恢复5%法力值", "每回合恢复<br>５％法力值"):
            with self.assertRaises(ValueError):
                reviewed_ability_descriptions([row], english, {"1": [approved["1"][0], bad]})

    def test_multicast_names_require_matching_opcode_count_and_original_title(self):
        english = {f"MST_ABILITY_NAME_{i}": "Secret Fist" for i in range(1, 6)}
        rows = [{"Ga5V42LZ": str(i), "G4L0YIB2": name, "2kq0BpnD": opcode, "Ha9G5sCS": count + ",7"}
                for i, (name, opcode, count) in enumerate([
                    ("W秘拳", "53", "2"), ("T秘拳", "53", "3"), ("T秘拳", "53", "2"),
                    ("W秘拳", "1", "2"), ("W秘拳", "53", "2")], 1)]
        self.assertEqual(specific_ability_names(rows, english, set(english) - {"MST_ABILITY_NAME_5"}),
                         {"MST_ABILITY_NAME_1": "双重秘拳", "MST_ABILITY_NAME_2": "三重秘拳"})

    def test_only_final_reel_has_third_suffix(self):
        en = {f"MST_ABILITY_NAME_{i}": "Attack Reels" for i in (1, 2, 3)}
        rows = [{"Ga5V42LZ": str(i), "G4L0YIB2": jp, "2kq0BpnD": op, "Ha9G5sCS": ""}
                for i, (jp, op) in enumerate((("アタックリール", "29"), ("アタックリール・参", "3@165@1"),
                                              ("アタックリール・参", "29")), 1)]
        self.assertEqual(specific_ability_names(rows, en, en), {"MST_ABILITY_NAME_2": "攻击转轮·叁"})

    def test_same_name_different_killer_type_and_changed_payload(self):
        en = {f"MST_ABILITY_NAME_{i}": "Human Strike" for i in (1, 2, 3)}
        rows = [{"Ga5V42LZ": str(i), "2kq0BpnD": "11", "Ha9G5sCS": effect}
                for i, effect in enumerate(("5,75,0", "5,0,75", "6,0,75"), 1)]
        self.assertEqual(specific_ability_names(rows, en, en),
                         {"MST_ABILITY_NAME_1": "对人系物理增伤", "MST_ABILITY_NAME_2": "对人系魔法增伤"})

    def test_same_tree_title_is_not_a_shared_tier(self):
        en = dict.fromkeys(("MST_ABILITY_NAME_1", "MST_ABILITY_NAME_2"), "Young Tree Theme")
        rows = [{"Ga5V42LZ": str(i), "G4L0YIB2": title, "2kq0BpnD": "64@3@97", "Ha9G5sCS": ""}
                for i, title in enumerate(("幼木のテーマ", "若木のテーマ"), 1)]
        self.assertEqual(specific_ability_names(rows, en, en), {"MST_ABILITY_NAME_2": "小树的主题曲"})

    def test_template_preserves_text_boundaries_and_refuses_unknown_clauses(self):
        phrases = load_json(PHRASES)
        start = "<if cond=param;1/ne/0>"
        end = "</if><br><calc form=var;1/100>"
        source = start + "Boost ATK by <param index=2>%." + end
        self.assertEqual(translate_template(source, phrases),
                         start + "攻击提高 <param index=2>％。" + end)
        self.assertIsNone(translate_template(source + "unknown clause", phrases))
        self.assertIsNone(translate_template(source, {"Boost ATK by": "攻击提高<br>"}))
        self.assertIsNone(translate_template(source, {"Boost ATK by": "攻击提高１００％"}))
        self.assertIsNone(translate_template("<br>", phrases))
        for value in phrases.values():
            self.assertEqual(value, to_fullwidth_display(value))

    def test_display_parameters_may_move_but_never_across_condition_boundaries(self):
        start = "<if cond=param;1/ne/0>"
        end = "</if><br><calc form=var;1/100>"
        source = start + "Boost <status index=1> by <param index=2>%" + end
        target = start + "提高<param index=2>％<status index=1>" + end
        self.assertTrue(matching_templates(source, target))
        for variant in (target.replace("1/100", "1/10"), target.replace("<br>", ""),
                        target.replace("index=2", "index=3"), target.replace("ne", "eq"),
                        start + "提高<param index=2>％" + end + "<status index=1>"):
            self.assertFalse(matching_templates(source, variant))
        self.assertFalse(matching_templates("Reduce wind resistance by 20%", "降低２５％风属性耐性"))
        self.assertEqual(field_description("Reduce wind resistance by 20%"), "降低风属性耐性２０％")
        self.assertEqual(field_description("Boost ATK and MAG by 300% for 3 turns"),
                         "提高攻击、魔力３００％，持续３回合")
        self.assertIsNone(field_description("Boost frost and ice resistance by 3%"))

    def test_id_source_uniqueness_and_format(self):
        english = {"a": "One", "b": "Self", "c": "Own", "d": "Red@Blue", "e": "Power %s",
                   "f": "One", "g": "Wind", "h": "Blue@Red", "i": "Level <param=n>"}
        rows = [("a", "One", "１个"), ("b", "Different", "其他"), ("c", "Own", "自身"),
                ("d", "Red@Blue", "红@蓝"), ("e", "Power %s", "威力"),
                ("f", "One", "一次"), ("f", "One", "一个"), ("g", "Wind", "风+2"),
                ("h", "Blue@Red", "蓝红"), ("i", "Level <param=n>", "等级<param=x>")]
        self.assertEqual(match_rows(rows, english, {"a"}, str, interface=True),
                         {"c": "自身", "d": "红@蓝", "g": "风＋２"})

    def test_repeats_cannot_cross_fields_or_ambiguous_names(self):
        en = {f"MST_UNIT_NAME_{i}": "A" for i in range(3)}
        en.update({"MST_ITEM_NAME_1": "A", "MST_UNIT_EXPLAIN_FUSION_1": "A"})
        zh = {"MST_UNIT_NAME_1": "甲", "MST_UNIT_NAME_2": "乙"}
        self.assertEqual(repeats(en, zh), {})
        zh["MST_UNIT_NAME_2"] = "甲"
        self.assertEqual(repeats(en, zh), {"MST_UNIT_NAME_0": "甲"})

    def test_terms_are_exact_scoped_and_fullwidth(self):
        terms = load_json(TERMS)
        for field in terms.values():
            for text in field.values():
                self.assertEqual(text, to_fullwidth_display(text))
        en = {"MST_EQUIP_ITEM_NAME_1": "Revolver (FFVIII)+4", "MST_EQUIP_ITEM_NAME_2": "Revolver (FFVIII)+X",
              "MST_ITEM_NAME_3": "Revolver (FFVIII)", "MST_UNIT_NAME_4": "Lid",
              "MST_MAGIC_NAME_5": "Healing Effect", "MST_ABILITY_NAME_6": "HP +15%"}
        self.assertEqual(supplement(en, {"MST_UNIT_NAME_4": "已翻译"}, terms), {
            "MST_EQUIP_ITEM_NAME_1": "左轮枪刃（ＦＦＶＩＩＩ）＋４", "MST_MAGIC_NAME_5": "治疗效果",
            "MST_ABILITY_NAME_6": "生命值＋１５％"})

    def test_ticket_date_and_unit_suffix(self):
        self.assertEqual(item_name("FFBE Special Exchange Ticket 2023/8", {}), "ＦＦＢＥ特别兑换券 ２０２３／８")
        self.assertEqual(item_name("A's Fragment", {"A": "甲"}), "甲的碎片")
        self.assertIsNone(item_name("Unknown Fragment", {}))
        self.assertEqual(dated_label("Token (March 5, 2024)"), ("Token", "（２０２４年３月５日）"))
        self.assertEqual(dated_label("Token (12/2020)"), ("Token", "（２０２０年１２月）"))
        self.assertIsNone(dated_label("Token (02/29/2023)"))
        self.assertEqual(important_item("Summon License SP002", {}), "召唤许可 ＳＰ００２")
        self.assertIsNone(important_item("Summon License ZZ002", {}))

    def test_same_named_awakening_items_follow_only_unambiguous_owners(self):
        units = [{"JPW8Vs40": "s", "3HriTp6B": "1"}]
        ex_up = [{"JPW8Vs40": "s", "KCk8u0am": "20:250000001:50,20:250000002:10,21:250000003:5"}]
        class_up = [{"t74crqAL": "2", "KCk8u0am": "20:300000002:1"}]
        source = {"MST_ITEM_NAME_250000001": "A Fragment", "MST_ITEM_NAME_250000002": "A Fragment",
                  "MST_ITEM_NAME_250000003": "B Fragment", "MST_ITEM_NAME_300000002": "A Prism"}
        catalog = dict.fromkeys(source, "甲的碎片")
        catalog.update({"MST_UNIT_NAME_1": "新甲", "MST_UNIT_NAME_2": "乙", "MST_ITEM_NAME_300000002": "甲的辉源"})
        self.assertEqual(awakening_items(units, class_up, ex_up, source, catalog, {"MST_ITEM_NAME_250000002"}),
                         {"MST_ITEM_NAME_250000001": "新甲的碎片", "MST_ITEM_NAME_300000002": "乙的辉源"})
        units.append({"JPW8Vs40": "s", "3HriTp6B": "2"})
        self.assertEqual(awakening_items(units, [], ex_up, source, catalog, set()), {})

    def test_crafting_product_type_and_level_are_preserved(self):
        books = [{"staFu8U1": "1", "8Qt4Ccew": "a"}]
        recipes = [{"MpNE6gB5": "a", "gak9Gb3N": "21", "6uIYE15X": "2"}]
        key = "MST_RECIPEBOOK_NAME_1"
        source = {key: "Magic Cloak+4", "MST_EQUIP_ITEM_NAME_2": "Magical Cloak", "MST_ITEM_NAME_2": "Magic Cloak"}
        catalog = {"MST_EQUIP_ITEM_NAME_2": "魔术斗篷", "MST_ITEM_NAME_2": "另一件道具"}
        self.assertEqual(crafting_books(books, recipes, source, catalog), {key: "魔术斗篷＋４"})
        catalog["MST_EQUIP_ITEM_NAME_2"] += "＋４"
        self.assertEqual(crafting_books(books, recipes, source, catalog), {key: "魔术斗篷＋４"})
        for bad in ("Magic Cloak+3", "Another Cloak+4"):
            self.assertEqual(crafting_books(books, recipes, source | {key: bad}, catalog), {})
        self.assertEqual(crafting_books(books, recipes, source, catalog | {key: "已有译名"}), {})
        recipes.append({"MpNE6gB5": "a", "gak9Gb3N": "20", "6uIYE15X": "2"})
        self.assertEqual(crafting_books(books, recipes, source, catalog), {})

    def test_reviewed_tooltip_is_bound_to_materia_link_and_payload(self):
        en = {"MST_MATERIA_SHORTDESCRIPTION_12": "Incorrect", "MST_MATERIA_LONGDESCRIPTION_12": "Incorrect",
              "MST_ABILITY_SHORTDESCRIPTION_3": "Cooldown", "MST_ABILITY_SHORTDESCRIPTION_4": "Effect"}
        effects = {"3": {"Ga5V42LZ": "3", "2kq0BpnD": "130", "Ha9G5sCS": "4,1,3:3,0"},
                   "4": {"Ga5V42LZ": "4", "2kq0BpnD": "1", "Ha9G5sCS": "25"}}
        details = {"3": "Cooldown", "4": "Effect"}
        _, sig = effect_fingerprint("12", "3", effects, details, en)
        checked = {"12": [sig, "每４回合可用１次"]}
        with tempfile.TemporaryDirectory() as tmp:
            def write(table, rows):
                (Path(tmp) / (table + ".ndjson")).write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

            write("F_MATERIA_MST", [{"H5jBL0Vf": "12", "t42Xb3jV": "3"}])
            write("F_ABILITY_MST", effects.values())
            write("F_ABILITY_EXPLAIN_MST", [{"Ga5V42LZ": key, "T7aEx3Mj": value} for key, value in details.items()])
            self.assertEqual(reviewed_effects(Path(tmp), en, checked), dict.fromkeys(en, checked["12"][1]))
            effects["4"]["Ha9G5sCS"] = "35"
            write("F_ABILITY_MST", effects.values())
            with self.assertRaisesRegex(ValueError, "Review changed effects"):
                reviewed_effects(Path(tmp), en, checked)

    def test_categories_and_game_titles_do_not_override_other_fields(self):
        source = {"MST_UNIT_SUB_CATEGORY_NAME_5": "WOTV FFBE", "MST_UNIT_SUB_CATEGORY_NAME_6": "FFBE S1",
                  "MST_GAME_TITLE_NAME_7": "FFXII", "MST_UNIT_NAME_8": "FFXII"}
        self.assertEqual(supplement(source, {}, load_json(TERMS)), {
            "MST_UNIT_SUB_CATEGORY_NAME_5": "ＦＦＢＥ 幻影战争",
            "MST_UNIT_SUB_CATEGORY_NAME_6": "ＦＦＢＥ 第１季", "MST_GAME_TITLE_NAME_7": "ＦＦＸＩＩ"})

    def test_reviewed_ability_titles_do_not_leak_into_item_names_or_flavor_text(self):
        keys = ["MST_ABILITY_NAME_1", "MST_MATERIA_NAME_2", "MST_ABILITY_SHORTDESCRIPTION_3", "MST_ITEM_NAME_4"]
        terms = load_json(TERMS)
        self.assertEqual(supplement(dict.fromkeys(keys, "M Beast Killer"), {}, terms),
                         {"MST_ABILITY_NAME_1": "Ｍ亡兽", "MST_MATERIA_NAME_2": "Ｍ亡兽"})
        for field in ("MST_MATERIA_NAME", "MST_LIMITBURST_NAME"):
            for title in terms[field].keys() & terms["MST_ABILITY_NAME"].keys():
                self.assertEqual(terms[field][title], terms["MST_ABILITY_NAME"][title])

    def test_description_preserves_targets_numbers_and_breaks(self):
        self.assertEqual(describe("(One use every 5 turns) One enemy - Reduce DEF/SPR<br>Self - Boost ATK by 50%"),
                         "【每５回合可用１次】１名敌人：降低防御、精神<br>自身：提高攻击５０％")
        self.assertEqual(describe("Boost flat ATK by 750"), "提高固定攻击７５０")
        self.assertEqual(describe("Boost MAG by 25% and MP by 15%"), "提高２５％魔力和１５％法力值")
        for text in ("Boost HP by 50%<br>New effect", "Deal unknown damage", "Boost ATK/??? by 40%",
                     "Reduce fire resistance unless immune", "Self - ", "Boost HP by %s"):
            self.assertIsNone(describe(text))

    def test_damage_type_is_not_an_element_and_partial_is_not_full(self):
        self.assertEqual(describe("Deal physical damage to one enemy."), "对１名敌人造成物理伤害")
        self.assertEqual(describe("Deal fire/ice magic damage that partially ignores SPR to all enemies"),
                         "无视部分精神，对全体敌人造成火、冰属性魔法伤害")
        self.assertEqual(describe("One enemy: Deal hybrid damage that ignores DEF"),
                         "１名敌人：无视防御，造成混合伤害")
        self.assertIsNone(describe("Deal physical damage to one enemy<br>Deal chaos damage"))

    def test_flat_percentage_and_wielding_conditions_keep_their_units(self):
        self.assertEqual(describe("Flat MAG boost:1,500<br>MAG boost:100%"),
                         "魔力固定值提高１，５００<br>魔力提高１００％")
        self.assertEqual(describe("Boost equipment ATK by 50% when dual-wielding"),
                         "双持武器时提高５０％装备攻击")
        self.assertEqual(describe("Boost equipment ATK by 50% when doublehanding"),
                         "双手持同一把武器时提高５０％装备攻击")
        self.assertEqual(describe("Boost initial elemental chain multiplier by 60%"),
                         "提高６０％初始属性连击倍率")
        self.assertEqual(describe("1 enemy: Fire magic damage every turn"), "１名敌人：每回合造成火属性魔法伤害")
        self.assertEqual(describe("Self: lightning/water elemental damage boost(LB/abilities)"),
                         "自身：提高极限技和能力的雷、水属性伤害")
        for source in ("Flat MAG boost:10%", "ATK boost:500", "Boost equipment ATK by 30% when armed",
                       "1 enemy: Mist physical damage", "Self: fire/time elemental damage boost(LB/abilities)"):
            self.assertIsNone(describe(source))

    def test_duration_recipient_and_explicit_whole_clauses(self):
        self.assertEqual(describe("Boost ATK, DEF, MAG and SPR by 450% for one ally and the caster for 3 turns."),
                         "１名队员和自身：提高攻击、防御、魔力、精神４５０％，持续３回合")
        self.assertEqual(describe("(One use per battle) Fill LB gauge and boost ATK, LB gauge fill rate, "
                                  "and LB damage for caster"),
                         "【每场战斗可用１次】增加自身极限技槽，提高自身攻击、极限技槽累积速度和极限技伤害")
        self.assertIsNone(describe("Boost DEF and unknown stat for all allies for 2 turns"))

    def test_fields_killers_and_cooldowns_are_not_interchangeable(self):
        self.assertEqual(describe("[Allied field] Deploy a wind/light physical and magic damage-boosting field"),
                         "展开我方区域：提高风、光属性物理和魔法伤害")
        self.assertEqual(describe("Create an enemy field that reduces fire, ice, and light resistance by 40% for five turns."),
                         "展开敌方区域：降低火、冰、光属性耐性４０％，持续５回合")
        self.assertEqual(describe("Increase physical and magic damage against humans and insects by 30% beyond the killer cap."),
                         "提高对人系、虫系的物理和魔法伤害３０％（可突破种族杀手上限）")
        self.assertEqual(describe("[Available once every 4 turns] Deal physical damage to one enemy<br>SPR Down"),
                         "【每４回合可用１次】对１名敌人造成物理伤害<br>降低精神")
        self.assertEqual(describe("Boost physical and magic damage against fairies for self and one ally."),
                         "自身和１名队员：提高对精灵系的物理和魔法伤害")
        for source in ("Create an enemy field that boosts fire damage",
                       "Boost magic damage against humans and unknown enemies",
                       "Boost ATK by 20%<br>Boost magic damage against humans if HP is full"):
            self.assertIsNone(describe(source))


if __name__ == "__main__":
    unittest.main()
