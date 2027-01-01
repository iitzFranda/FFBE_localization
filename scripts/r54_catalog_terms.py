"""Review translations of currency, summon steps and probabilities in r54."""
from __future__ import annotations

import re

from build_shop_catalog import digest
from build_unit_item_zh_cn import same_format
from r54_display import PROTECTED_PROSE, check_label, numbers


# These are existing display values, some of them containing executable
# formatting instructions. Apply substitutions only between markup tokens.
FIELDS = re.compile(
    r"(?:MST_(?:[A-Z_]+(?:DESCRIPTION|_NAME|_SHOP|_DES|_DESC|_FUSION|_EVOLUTION|_SUMMON|_DETAIL|_EXPLAIN"
    r"|_EXPLAIN_LONG)|DESCRIPTION_FORMAT|CAPTURE_INFO|GACHA_DETAIL_(?:YELLOW|WHITE)_TEXT)"
    r"|FIELD_EFFECT_EXPLAIN_(?:LONG|SHORT))_[0-9_,]+"
    r"|MST_TICKER_(?:CRAFT_RECIPE_CONFIRM|SUBLIMATION_SKILL_MAIN|UNIT_CLASSUP_MAIN)"
    r"|MST_ARCHIVE_NAME_DARK_VISIONS_ALL_CLEAR_COUNT"
)
CURRENCY = re.compile(r"(?<![Ａ-Ｚａ-ｚ])Ｇ(?:ＩＬ|ｉｌ)(?![Ａ-Ｚａ-ｚ])")
WORDS = re.compile("机率|几率|ＧＩＬ|Ｇｉｌ|ＳＴＥＰ|錬金|ジャボテンダー|ダーク|盗贼の砦|次元の狭间|ＡＬＬ ＡＲＥＡ")
SUMMON = {
    "还能够获得每个ＳＴＥＰ所包含的奖励道具或兵员。": "每完成一阶召唤，都能额外获得道具或兵员。",
    "每个ＳＴＥＰ都包含各种优惠、额外道具与更多奖励！": "每一阶都有折扣、额外道具等奖励！",
    "ＳＴＥＰ２开始可确保获得１名以上★５兵员！": "从第２阶起，每阶必得至少１名★５兵员！",
    "在各ＳＴＥＰ以特别的周年纪念出现概率召唤兵员。": "每一阶召唤均采用周年庆特别概率。",
    "利用此硬币，在交换商店中兑换道具。ＳＴＥＰ ＵＰ召唤中的奖励，通常包含着这些硬币。":
        "可在交换商店兑换道具。这些硬币通常可通过阶梯召唤的奖励获得。",
}


def shared_labels(english, current, reviewed):
    """Match both the original text and the prior translation for shared widgets."""
    result = {}
    for key, (source, previous, text) in reviewed.items():
        if (key not in english or key not in current or key.startswith(("MST_", "LANGUAGE_"))
                or digest(english[key]) != source or digest(current[key]) != previous):
            raise ValueError("Review shared UI label: " + key)
        check_label(key, english[key], text)
        if numbers(current[key]) != numbers(text):
            raise ValueError("Changed UI amount: " + key)
        result[key] = text
    return result


def wording(key, part):
    if key.startswith(("MST_GACHA_EXPLAIN_LONG_", "MST_ITEM_")):
        if part in SUMMON:
            return SUMMON[part]
        if "ＳＴＥＰ" in part:
            part = part.replace("ＳＴＥＰ ＵＰ", "阶梯")
            part = part.replace("３个ＳＴＥＰ的", "共３阶的").replace("》共３阶的阶梯召唤", "》３阶召唤")
            part = re.sub(r"ＳＴＥＰ ?([０-９]+)", r"第\1阶", part)
            part = part.replace("可以透过", "可通过").replace("可透过", "可通过")
            part = part.replace("★５确保", "★５必得")
    part = part.replace("钢の錬金术师", "钢之炼金术师").replace("钢之錬金术师", "钢之炼金术师")
    if key == "MST_CAPTURE_INFO_845030601":
        part = (part.replace("擅长魔法攻击的敌人。由于敌人会使用暗属性单体魔法", "敌人擅长魔法攻击，会使用单体暗属性魔法")
                .replace("ダーク", "黑暗")
                .replace("，所以只要透过提高精神的能力，或是提高暗属性的装备，就能够轻松进行攻略。",
                         "。使用提升精神的能力，穿戴提高暗属性耐性的装备，就能轻松应对。"))
    elif key == "MST_MONSTERDICTIONARY_LONGDESCRIPTION_5110010":
        part = part.replace("超巨大ジャボテンダー", "巨无霸仙人掌")
    elif key.startswith("MST_PLAYBACK_EVENT_NAME_"):
        part = part.replace("盗贼の砦", "盗贼巢穴")
    elif key in ("MST_SPCHALLENGE_SYS_DES_110117", "MST_SPCHALLENGE_SYS_DES_110118"):
        part = {
            "金币是在完成任务时，依据打倒敌人与任务内容决定获得的数量。": "通关时获得的金币数量取决于任务内容和击败的敌人。",
            "其他也有能够大量获得的方法！": "还可以用以下方法赚取大量金币！",
            "・在「次元夹缝」＞「金币龟洞窟」等任务中获得金币龟，并在「售卖兵员」中售卖":
                "・在「次元夹缝」的「金币龟洞窟」等处取得金币龟，然后在「售卖兵员」中出售。",
            "・完成「次元の狭间」＞「富豪の间」": "・通关「次元夹缝」中的「富豪之间」。",
            "・各种任务的完成报酬中也包含了各种金币龟！": "・参加活动，有些活动会奖励金币和金币龟。",
            "在「勋章」＞「详细战绩」中，可以确认游玩的实绩。": "可在「勋章」＞「详细战绩」中查看记录。",
        }.get(part, part)
    elif key == "MST_ARCHIVE_NAME_DARK_VISIONS_ALL_CLEAR_COUNT":
        part = part.replace("暗黑幻境ＡＬＬ ＡＲＥＡ ＣＬＥＡＲ完成次数", "暗黑幻境全区域通关次数")
    part = CURRENCY.sub("金币", part)
    part = part.replace("提高从战斗获得金币的量", "战斗获得的金币增加")
    part = part.replace("打倒敌人时提高获得金币的量", "击败敌人时获得更多金币")
    part = part.replace("提高击败敌人时获得金币的量", "击败敌人时获得更多金币")
    part = part.replace("提高获得金币的量", "提高金币获取量")
    part = part.replace("可透过贩卖获得金币的乌龟", "出售后可获得金币的乌龟")
    return part.replace("机率", "概率").replace("几率", "概率")


def revise(key, text):
    if not WORDS.search(text) or not FIELDS.fullmatch(key):
        return text
    plain = PROTECTED_PROSE.sub("", text)
    if re.search(r"://|[/\\<>]", plain):
        return text
    return re.sub(r"<[^<>]*>|\{[^{}]*\}|[^<>{}]+",
                  lambda m: m[0] if m[0].startswith(("<", "{")) else wording(key, m[0]), text)


def catalog_terms(english, localized):
    result = {}
    for key, before in localized.items():
        if not WORDS.search(before) or key not in english or english[key] == before:
            continue
        after = revise(key, before)
        if after == before:
            continue
        if (not same_format(before, after) or numbers(before) != numbers(after)
                or PROTECTED_PROSE.findall(before) != PROTECTED_PROSE.findall(after)
                or revise(key, after) != after):
            raise ValueError("Changed format or amount in r54 text: " + key)
        result[key] = after
    return result
