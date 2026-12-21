"""Translate complete, recognized clauses in Global ability descriptions."""
from __future__ import annotations

import re

from ffbe_cpk import to_fullwidth_display


STATS = {"HP": "生命值", "MP": "法力值", "ATK": "攻击", "DEF": "防御", "MAG": "魔力", "SPR": "精神"}
LOWER_STATS = {key.lower(): value for key, value in STATS.items()}
TARGETS = {"All allies": "全体队员", "All enemies": "全体敌人", "Self": "自身", "Caster": "自身",
           "Party": "队伍",
           "One ally and the caster": "１名队员和自身",
           "The caster": "自身", "Self and one ally": "自身和１名队员",
           "All allies except the user": "除自身外的全体队员",
           "1 enemy": "１名敌人", "One enemy": "１名敌人", "1 ally": "１名队员", "One ally": "１名队员"}
TYPES = {"physical": "物理", "magic": "魔法", "physical and magic": "物理和魔法",
         "hybrid": "混合", "evocation": "召唤"}
ELEMENTS = {"fire": "火", "ice": "冰", "water": "水", "lightning": "雷",
            "wind": "风", "earth": "土", "light": "光", "dark": "暗"}
RESISTS = {"sword": "剑", "great sword": "大剑", "katana": "刀", "axe": "斧", "bow": "弓",
           "rod": "魔棒", "staff": "手杖", "spear": "长枪", "gun": "火枪", "dagger": "短剑",
           "fist": "格斗武器", "whip": "鞭", "mace": "权杖", "hammer": "锤子",
           "throwing weapon": "投掷武器", "instrument": "乐器"}
RACES = {"human": "人系", "beast": "兽系", "dragon": "龙系", "demon": "恶魔系", "avian": "鸟系",
         "aquatic": "水生系", "machine": "机械系", "undead": "亡灵系", "reaper": "亡灵系",
         "stone": "岩石系", "insect": "虫系", "plant": "植物系", "fairy": "精灵系"}
RACES.update({label + "s": value for label, value in RACES.items() if label not in {"fairy", "undead"}})
RACES.update({"machina": "机械系", "birds": "鸟系", "fairies": "精灵系", "spirits": "精灵系"})
TURNS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
FIXED = {
    "The effect of LB changes": "改变极限技效果",
    "Equipping two one-handed weapons increases equipment ATK": "双持单手武器时提高装备攻击",
    "Fill the caster's LB gauge": "增加自身极限技槽", "Store magic power": "积蓄魔力",
    "Increase damage on consecutive uses": "连续使用时伤害提高",
    "Boost a specific Limit Burst": "强化特定极限技", "specific abilities' power up": "提高特定能力的威力",
    "specific LB's power up": "提高特定极限技的威力", "+LB Damage Up": "进一步提高极限技伤害",
    "Mitigate damage taken": "减轻所受伤害", "Fill evocation gauge": "增加召唤槽",
    "Normal attack": "普通攻击", "Deal partial unmitigated damage to one enemy": "对１名敌人造成部分无视减伤的伤害",
    "[Combo Ability]": "【组合能力】", "[Multicast]": "【多重施放】", "[At battle start]": "【战斗开始时】",
    "[At start of battle]": "【战斗开始时】", "[Upon revival]": "【复活时】",
    "[When using Dual Wield]": "【双持武器时】", "[Attack]": "【攻击】",
    "Restore HP and MP": "恢复生命值和法力值",
    "Recover HP and MP every turn": "每回合恢复生命值和法力值",
    "Restore HP each turn": "每回合恢复生命值", "Restore MP each turn": "每回合恢复法力值",
    "Restore MP to self each turn": "每回合恢复自身法力值",
    "Store MAG": "积蓄魔力", "Store magical power": "积蓄魔力",
    "Fill own LB gauge": "增加自身极限技槽", "LB damage increases": "提高极限技伤害",
    "Change LB effects": "改变极限技效果", "Boost a specific LB": "强化特定极限技",
    "Increase LB Gauge every turn": "每回合增加极限技槽",
    "Remove some status effects": "解除部分状态效果", "Grant a barrier": "赋予护盾",
    "Deal physical damage to one enemy and fill own LB gauge": "对１名敌人造成物理伤害，并增加自身极限技槽",
    "physical damage": "造成物理伤害", "magic damage": "造成魔法伤害",
    "At battle start": "战斗开始时", "At the start of battle": "战斗开始时",
    "[Attack]": "［攻击］", "[Normal Attack]": "［普通攻击］",
    "Boost certain LBs": "强化特定极限技", "Boost certain abilities": "强化特定能力",
    "Boost specific abilities": "强化特定能力", "Enable certain abilities": "可使用特定能力",
    "Enable specific abilities": "可使用特定能力", "Boost LB damage": "提高极限技伤害",
    "LB damage boost": "提高极限技伤害", "Boost LB gauge fill rate": "提高极限技槽累积速度",
    "Boost evoke damage": "提高召唤伤害", "Remove certain status effects": "解除部分状态效果",
    "Increase damage of specific abilities": "提高特定能力的伤害",
    "The damage of specific abilities is increased": "提高特定能力的伤害",
    "Fill LB gauge": "增加极限技槽", "Fill esper gauge": "增加召唤槽",
    "Reduce damage taken": "减轻所受伤害", "Reduce physical damage taken": "减轻所受物理伤害",
    "Reduce magic damage taken": "减轻所受魔法伤害", "Grant an HP barrier": "赋予生命护盾",
    "Grant magic cover": "发动魔法掩护", "Grant physical cover": "发动物理掩护",
    "Grant cover against all damage types": "发动全伤害类型掩护",
    "Restore MP": "恢复法力值", "Restore HP": "恢复生命值",
    "Recover MP every turn": "每回合恢复法力值", "Recover HP every turn": "每回合恢复生命值",
    "Perform one additional normal attack": "额外进行１次普通攻击",
    "Survive fatal damage once when HP is above the required threshold": "生命值高于指定值时，可承受１次致命伤害",
    "Charge MAG for the next attack": "为下次攻击积蓄魔力",
    "Boost MAG by 25% and MP by 15%": "提高２５％魔力和１５％法力值",
    "Boost MAG by 50% and flat MAG by 2,000, and boost LB damage by 100%":
        "提高５０％魔力和２０００点固定魔力，并提高１００％极限技伤害",
    "Boost HP and SPR by 50% and DEF by 20%. Changes the normal attack to fire evocation damage for one enemy and fills the party’s esper gauge":
        "提高５０％生命值和精神、２０％防御。普通攻击改为对１名敌人造成火属性召唤伤害并增加队伍召唤槽",
    "Boost physical and magic damage against humans and boost stats, with an additional boost when equipped with a great sword":
        "提高对人系敌人的物理和魔法伤害，并提高各项属性，装备大剑时进一步提升",
    "Fill LB gauge and boost ATK, LB gauge fill rate, and LB damage for caster":
        "增加自身极限技槽，提高自身攻击、极限技槽累积速度和极限技伤害",
    "Ally area, boost fire/lightning/light physical and magic damage": "我方区域内提高火、雷、光属性物理和魔法伤害",
    "Enable a certain ability": "可使用特定能力", "Boost certain Limit Bursts": "强化特定极限技",
    "Reduce cooldown ability timers": "缩短能力冷却时间", "Reduce physical accuracy": "降低物理命中率",
    "Fill evocation gauge": "增加召唤槽", "Fill the esper gauge": "增加召唤槽",
    "Increase the evocation gauge": "增加召唤槽", "Gradually restore HP": "逐渐恢复生命值",
    "Gradually restore MP": "逐渐恢复法力值", "Fill caster's LB gauge": "增加自身极限技槽",
    "Enhance specific Limit Bursts for the caster at the start of battle and after revival":
        "战斗开始和复活时强化自身特定极限技",
    "Boost ATK and LB damage": "提高攻击和极限技伤害", "Boost MAG and LB damage": "提高魔力和极限技伤害",
    "Grant physical and magic damage mitigation": "减轻所受物理和魔法伤害",
    "Refer to long description for full details": "完整效果请查看详细说明",
    "[Tag Attack]": "【ＴＡＧ联合攻击】", "【Tag Attack】": "【ＴＡＧ联合攻击】",
}

BONUSES = {
    "LB damage": "极限技伤害", "evoke damage": "召唤伤害", "esper damage": "幻兽伤害",
    "LB fill rate": "极限技槽累积速度", "LB gauge fill rate": "极限技槽累积速度",
    "initial chain multiplier": "初始连击倍率", "initial elemental chain multiplier": "初始属性连击倍率",
    "chain cap": "连击倍率上限", "chain damage limit": "连击伤害上限",
    "physical evasion": "物理闪避率", "magic evasion": "魔法闪避率", "jump damage": "跳跃伤害",
}


def listed(value, vocabulary):
    parts = re.split(r"/|, and |, | and ", value)
    if all(word in vocabulary for word in parts):
        return "、".join(vocabulary[word] for word in parts)
    return None


FIELD_TITLES = {
    "element resistance reduction": "降低属性耐性",
    "elemental physical and magic damage boost": "提高属性物理和魔法伤害",
    "category damage boost": "提高指定分类兵员的伤害",
    "lb damage boost": "提高极限技伤害",
    "all element resistance reduction": "降低全属性耐性",
    "boost damage against the target category": "提高对指定分类目标的伤害",
    "bring the new year to those who overcome the trial of the rabbit": "为通过玉兔试炼的人们带来新年",
    "bringer of the new year": "报春使者",
    "reduce evasion of some physical attacks": "降低部分物理攻击的闪避率",
    "boost all eight elements’ physical and magic damage": "提高全部８种属性的物理和魔法伤害",
    "boost physical and magic damage of all elements": "提高全属性物理和魔法伤害",
    "boost physical damage": "提高物理伤害", "boost magic damage": "提高魔法伤害",
    "boost lb damage": "提高极限技伤害",
}


def field_description(source):
    """Translate a complete field title or effect. Use values from the installed table."""
    clause = source.removesuffix(".").lower()
    m = re.fullmatch(r"boost damage dealt by (\d+%) for (the affected category|[a-z]+ category units)", clause)
    if m:
        if m[2] == "the affected category":
            return to_fullwidth_display(f"指定分类兵员造成的伤害提高{m[1]}")
        if label := ELEMENTS.get(m[2].removesuffix(" category units")):
            return to_fullwidth_display(f"「{label}」分类兵员造成的伤害提高{m[1]}")
        return None
    duration = ""
    if turns := re.search(r" for (\d+) turns?$", clause):
        duration = f"，持续{turns[1]}回合"
        clause = clause[:turns.start()]
    value = ""
    if amount := re.search(r" by (\d+%)$", clause):
        value = amount[1]
        clause = clause[:amount.start()]
    text = FIELD_TITLES.get(clause)
    if not text and (m := re.fullmatch(r"(boost|reduce|reduces|lower) (.+)", clause)):
        label = "提高" if m[1] == "boost" else "降低"
        if m[2] in {"resistance to all elements", "all element resistance", "all elemental resistances",
                     "all eight elemental resistances"}:
            text = label + "全属性耐性"
        elif m[2].endswith(" resistance") and (elements := listed(m[2].removesuffix(" resistance"), ELEMENTS)):
            text = label + elements + "属性耐性"
        elif m[1] == "boost" and (stats := listed(m[2], LOWER_STATS)):
            text = "提高" + stats
    if not text and (m := re.fullmatch(r"(.+) (damage boost|resistance down|resistance reduction|damage and resistance boost)", clause)):
        if elements := listed(m[1], ELEMENTS):
            if m[2].startswith("resistance"):
                text = "降低" + elements + "属性耐性"
            else:
                text = "提高" + elements + "属性伤害" + ("和耐性" if "resistance" in m[2] else "")
    if not text:
        for pattern in (r"boosts? (.+?) physical and magic damage", r"boost physical and magic (.+) damage",
                        r"boost damage dealt by (.+) physical and magic attacks",
                        r"increases physical and magic damage of the (.+) elements"):
            if (m := re.fullmatch(pattern, clause)) and (elements := listed(m[1], ELEMENTS)):
                text = "提高" + elements + "属性物理和魔法伤害"
                break
    if not text and (m := re.fullmatch(r"boost (.+) magic damage", clause)) and (elements := listed(m[1], ELEMENTS)):
        text = "提高" + elements + "属性魔法伤害"
    if not text and (m := re.fullmatch(r"boost ([a-z]+) physical and magic damage and \1 resistance", clause)):
        if m[1] in ELEMENTS:
            text = f"提高{ELEMENTS[m[1]]}属性物理和魔法伤害及{ELEMENTS[m[1]]}属性耐性"
    return to_fullwidth_display(text + value + duration) if text else None


def area_effect(clause):
    enemy = re.fullmatch(
        r"(?:\[(?:Enemy [Ff]ield|Enemy area)\] (?:Deploy a field that (?:reduces|lowers) |Deploy a )?"
        r"|(?:Create|Deploy) (?:an enemy field|a field on the enemy side) that (?:reduces|lowers) )"
        r"([a-z/, ]+) resistance(?:-reducing (?:elemental )?field| by (\d+%))?", clause)
    if enemy and (elements := listed(enemy[1], ELEMENTS)):
        return f"展开敌方区域：降低{elements}属性耐性" + (enemy[2] or "")
    ally = re.fullmatch(
        r"(?:\[(?:Allied|Ally) [Ff]ield\] (?:Deploy an? (?:field that boosts )?)?"
        r"|(?:Create|Deploy) (?:an (?:ally|allied) field|a field on the allied side) that boosts )"
        r"(.+?) damage(?:-boosting (?:elemental )?field| by (\d+%))?", clause)
    if not ally:
        return None
    amount = ally[2] or ""
    if ally[1] == "LB":
        return "展开我方区域：提高极限技伤害" + amount
    m = re.fullmatch(r"([a-z/, ]+?) (physical and magic|physical|magic)", ally[1])
    if m:
        names, kind = m.groups()
    else:
        m = re.fullmatch(r"(physical and magic|physical|magic) ([a-z/, ]+)", ally[1])
        if not m:
            return None
        kind, names = m.groups()
    if elements := listed(names, ELEMENTS):
        return f"展开我方区域：提高{elements}属性{TYPES[kind]}伤害" + amount
    return None


def versus(clause):
    m = re.fullmatch(r"(Raise the cap for|Boost|Increase) (physical and magic|physical|magic) damage against "
                     r"([a-z0-9/, ]+?)(?: by (\d+%))?( beyond the killer cap| \(ignores the killer cap\))?", clause)
    if not m:
        return None
    if m[3] in {"all races", "all 12 races", "all 12 enemy races"}:
        race = "全部１２种族" if "12" in m[3] else "所有种族"
    else:
        names = re.sub(r" (?:enemies|monsters)(?=$| and |, |/)", "", m[3])
        race = listed(names, RACES)
    if not race:
        return None
    cap = "上限" if m[1] == "Raise the cap for" else ""
    extra = "（可突破种族杀手上限）" if m[5] else ""
    return f"提高对{race}的{TYPES[m[2]]}伤害{cap}" + (m[4] or "") + extra


def effect(clause):
    if clause in FIXED:
        return FIXED[clause]
    m = re.fullmatch(r"\[(?:Usable|Available) once every (\d+) turns?\]", clause)
    if m:
        return f"【每{m[1]}回合可用１次】"
    if "field" in clause.lower() or clause.startswith("[Enemy area]"):
        return area_effect(clause)
    m = re.fullmatch(r"Flat ([A-Z/]+) boost: *(\d+(?:,\d{3})*)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"{stats}固定值提高{m[2]}"
    m = re.fullmatch(r"([A-Z/]+) boost: *(\d+%)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"{stats}提高{m[2]}"
    m = re.fullmatch(r"(Boost|Increase|Reduce) (flat |static )?([A-Z/, and]+)(?: by (\d+(?:,\d{3})*%?))?", clause)
    if m and (stats := listed(m[3], STATS)):
        return ("降低" if m[1] == "Reduce" else "提高") + ("固定" if m[2] else "") + stats + (m[4] or "")
    m = re.fullmatch(r"Boost own ([A-Z/, and]+)( at the start of battle)?", clause)
    if m and (stats := listed(m[1], STATS)):
        return ("战斗开始时" if m[2] else "") + "提高自身" + stats
    m = re.fullmatch(r"([A-Z/, and]+) (Down|reduction|Up|boost)", clause)
    if m and (stats := listed(m[1], STATS)):
        return ("降低" if m[2] in {"Down", "reduction"} else "提高") + stats
    m = re.fullmatch(r"Restore (?:(\d+%) (HP|MP) each turn|(HP|MP) each turn by (\d+%))", clause)
    if m:
        return "每回合恢复" + (m[1] or m[4]) + STATS[m[2] or m[3]]
    m = re.fullmatch(r"Enable specific abilities to be used (\d+) times in one turn", clause)
    if m:
        return f"１回合内可使用{m[1]}次特定能力"
    m = re.fullmatch(r"([A-Z]+) fixed value up: (\d+(?:,\d{3})*)", clause)
    if m and m[1] in STATS:
        return "提高固定" + STATS[m[1]] + m[2]
    m = re.fullmatch(r"Resist ([A-Z/]+) breaks", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"抵抗{stats}降低效果"
    m = re.fullmatch(r"(?:LB Damage Up|Boost LB damage): (\d+%)", clause)
    if m:
        return f"提高{m[1]}极限技伤害"
    m = re.fullmatch(r"(?:Boost (.+?) by |(.+?) boost: *)(\d+%)", clause)
    if m and (bonus := BONUSES.get(m[1] or m[2])):
        return f"提高{m[3]}{bonus}"
    m = re.fullmatch(r"Fill LB gauge each turn by (\d+)", clause)
    if m:
        return f"每回合增加{m[1]}点极限技槽"
    m = re.fullmatch(r"(Boost|Reduce) ([a-z/, ]+) resistance(?: by (\d+%))?", clause)
    if m:
        name = listed(m[2], ELEMENTS)
        label = name + "属性" if name else listed(m[2], RESISTS)
        if label:
            return ("提高" if m[1] == "Boost" else "降低") + (m[3] or "") + label + "耐性"
    m = re.fullmatch(r"Add ([a-z/]+)(?: element)? to physical attacks", clause)
    if m and (elements := listed(m[1], ELEMENTS)):
        return f"为物理攻击附加{elements}属性"
    m = re.fullmatch(r"Boost ([a-z/, ]+?) damage (?:of LBs and |from LBs and |for LBs and )(abilities|magic)", clause)
    if not m:
        m = re.fullmatch(r"(?:Boost )?([a-z/, ]+?) (?:damage |elemental damage boost *)\(LB/(abilities|magic)\)", clause)
    if m and (elements := listed(m[1], ELEMENTS)):
        return "提高极限技和" + ("能力" if m[2] == "abilities" else "魔法") + f"的{elements}属性伤害"
    if " damage against " in clause:
        return versus(clause)
    m = re.fullmatch(r"([A-Za-z/]+(?:, [a-z]+)* )?(physical|magic|evocation|hybrid) damage( every turn)?",
                     clause, re.IGNORECASE)
    if m:
        elements = listed(m[1].strip().lower(), ELEMENTS) if m[1] else ""
        if elements is not None:
            return (("每回合" if m[3] else "") + "造成" + (elements + "属性" if elements else "")
                    + TYPES[m[2].lower()] + "伤害")
    m = re.fullmatch(r"Reduce (physical|magic) damage from ([a-z/]+) enemies", clause)
    if m and (race := listed(m[2], RACES)):
        return f"减轻来自{race}敌人的{TYPES[m[1]]}伤害"
    # Parse the attack type before trying an optional element. "Physical" alone is not an element.
    m = re.fullmatch(r"Deal (?:(?!physical |magic |hybrid |evocation )([a-z/]+) )?"
                     r"(?:(physical|magic|hybrid|evocation) )?damage"
                     r"(?: that (partially )?ignores (DEF|SPR))?(?: to (one enemy|all enemies))?", clause)
    if m:
        target = {"one enemy": "对１名敌人", "all enemies": "对全体敌人"}.get(m[5], "")
        pierce = ("无视" + ("部分" if m[3] else "") + STATS[m[4]] + "，") if m[4] else ""
        elements = listed(m[1], ELEMENTS) if m[1] else ""
        if elements is not None:
            return pierce + target + "造成" + (elements + "属性" if elements else "") + TYPES.get(m[2], "") + "伤害"
    m = re.fullmatch(r"(?:Use|Cast) (?:specific|certain) abilities (\d+) times( in one turn)?", clause)
    if m:
        return ("１回合内" if m[2] else "") + f"可使用{m[1]}次特定能力"
    m = re.fullmatch(r"Trigger a follow-up after (\d+) turns?", clause)
    if m:
        return f"{m[1]}回合后发动追加效果"
    m = re.fullmatch(r"(?:When single wielding, boost|\[When single wielding\] Boost) equipment ([A-Z/]+) by (\d+%)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"单持武器时提高{m[2]}装备{stats}"
    m = re.fullmatch(r"(?:When dual wielding, boost|\[When dual[ -]wielding\] Boost) equipment ([A-Z/]+) by (\d+%)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"双持武器时提高{m[2]}装备{stats}"
    m = re.fullmatch(r"Boost equipment ([A-Z/]+) by (\d+%) when (single[ -]wielding|dual[ -]wielding|doublehanding)", clause)
    if m and (stats := listed(m[1], STATS)):
        condition = {"single": "单持武器", "dual": "双持武器", "doublehanding": "双手持同一把武器"}
        return condition[re.split(r"[ -]", m[3])[0]] + f"时提高{m[2]}装备{stats}"
    m = re.fullmatch(r"With one weapon, boost equipment ([A-Z/]+) by (\d+%)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"仅装备１把武器时提高{m[2]}装备{stats}"
    m = re.fullmatch(r"Boost equipment ([A-Z/]+) when (single|dual) wielding", clause)
    if m and (stats := listed(m[1], STATS)):
        return ("单持" if m[2] == "single" else "双持") + f"武器时提高装备{stats}"
    m = re.fullmatch(r"\[When single wielding\] equipment ([A-Z/]+) boost: *(\d+%)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"单持武器时提高{m[2]}装备{stats}"
    m = re.fullmatch(r"\[When wielding a single weapon with no shield\] Boost equipment ([A-Z/]+): *(\d+%)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"单持武器且未装备盾牌时提高{m[2]}装备{stats}"
    m = re.fullmatch(r"Boost equipment ([A-Z/]+) by (\d+%) when wielding a single weapon in both hands", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"双手持同一把武器时提高{m[2]}装备{stats}"
    m = re.fullmatch(r"Boost ([A-Z/]+) by (\d+%) when equipped with (?:a |an )?([a-z ]+)", clause)
    if m and (stats := listed(m[1], STATS)) and (weapon := RESISTS.get(m[3].replace("greatsword", "great sword"))):
        return f"装备{weapon}时提高{m[2]}{stats}"
    m = re.fullmatch(r"With a great sword, boost ([A-Z/]+) by (\d+%)", clause)
    if m and (stats := listed(m[1], STATS)):
        return f"装备大剑时提高{m[2]}{stats}"
    return None


def describe(source):
    """A single unknown effect makes the whole description fall back to English."""
    prefix = ""
    use = re.match(r"^\((?:One|1) use (?:per battle|every (\d+) turns?)\) ", source)
    if use:
        prefix = f"【每{use[1]}回合可用１次】" if use[1] else "【每场战斗可用１次】"
        source = source[use.end():]
    lines = []
    for clause in source.split("<br>"):
        clause = clause.removesuffix(".")
        if clause in FIXED:
            lines.append(FIXED[clause])
            continue
        when = ""
        use = re.match(r"^\[(?:Usable|Available) once every (\d+) turns?\] ", clause)
        if use:
            when = f"【每{use[1]}回合可用１次】"
            clause = clause[use.end():]
        timing = re.match(r"^\[(?:At battle start|At start of battle)\](?: ?(\[Upon revival\]))? ", clause)
        if timing:
            when += "【战斗开始时、复活时】" if timing[1] else "【战斗开始时】"
            clause = clause[timing.end():]
        duration = ""
        turns = re.search(r" for (\d+|one|two|three|four|five|six|seven|eight|nine|ten) turns?$", clause)
        if turns:
            duration = f"，持续{TURNS.get(turns[1], turns[1])}回合"
            clause = clause[:turns.start()]
        target = ""
        label = re.match(r"^([A-Za-z1 ]+?)(?: - |: )", clause)
        if label and label[1] in TARGETS:
            target = TARGETS[label[1]] + "："
            clause = clause[label.end():]
        else:
            recipient = re.search(r" (?:for|to) (one ally and the caster|self and one ally|all allies except the user"
                                  r"|all allies|one ally|the caster|caster|self)$"
                                  r"| for (one enemy|all enemies)$", clause)
            if recipient:
                target = TARGETS[(recipient[1] or recipient[2]).capitalize()] + "："
                clause = clause[:recipient.start()]
        translated = effect(clause)
        if not translated:
            return None
        lines.append(when + target + translated + duration)
    return to_fullwidth_display(prefix + "<br>".join(lines))
