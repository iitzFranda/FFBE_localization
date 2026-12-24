"""Merge reviewed store and summon labels with r54 bilingual records and the prior catalogue."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from build_unit_item_zh_cn import same_format
from extend_unit_catalog import UI_TABLE, english_index, match_rows, rows_of
from ffbe_cpk import to_fullwidth_display
from ffbe_utils import get_latest_files, load_manifest_cache_from_paths
from prepare_shop_inputs import REFERENCE


LOCALE = Path(__file__).resolve().parents[1] / "locales/zh-CN"
SHOPS_SHA256 = "617e90ad5f86cf148cd9ac814d5ce9c98fd18ae05434c66dc2c3ceff6c7e899f"
PRODUCT_KINDS = {
    "10": "UNIT", "20": "ITEM", "21": "EQUIP_ITEM", "22": "MATERIA",
    "23": "IMPORTANT_ITEM", "27": "VISION_CARD", "60": "RECIPEBOOK",
}
MASTER = re.compile(
    r"MST_(?:GACHA_(?:NAME|DETAIL_(?:NAME|YELLOW_TEXT|WHITE_TEXT)|EXPLAIN_(?:SHORT|LONG)|BOX_DETAIL_NAME)"
    r"|BUNDLE_(?:NAME|DESC|MESSAGE)|NVSHOP_PRODUCT_(?:NAME|LONG_DES|SHORT_DES)"
    r"|SHOP_NAME|TOWNSTORE_NAME|TOWN_STORE_OWNER_NAME|MEDAL_EXCHANGE_EXPLAIN|TRUSTCOIN_EXCHANGE_EXPLAIN"
    r"|EXCHANGESHOP_ITEM_NAME|DIAMOND_NAME)_\d+|MST_TOWNSTORE_COMMENT_\d+_\d+"
    r"|MST_TICKER_(?:GACHA|SHOP|STORE|HOME|ITEM|UNIT|GIL|BUNDLE)\w*"
)
ENTITIES = re.compile(r"MST_(?:UNIT|MATERIA|EQUIP_ITEM|ITEM|IMPORTANT_ITEM|VISION_CARD|ABILITY|RECIPEBOOK)_NAME_\d+")
INTERFACE = re.compile(
    r"^(?:GACHA_|SHOP_|sgSHOP_|SG_(?:GACHA|BUNDLE|SHOP|GENERIC|EXCHANGE|STEP|BUY|EXP|CASH|LAPIS|PURCHASE"
    r"|EX_|SUMMON|EARLY|DAILY_LOGIN|REWARD|ITEM|PAY|LIMIT|END|RB_REWARDBOARD_.*EXCHANGE)"
    r"|BUY_COIN|CASH_GACHA_|PURCHASE_|TOWN_STOR|TOWN_STRONGBOX|TOWN_EVENT_STORE|Summon_Coin|EXCHANGE_|TRADE_"
    r"|COMMON_BUTTON_LABEL_|LAPIS_|NV_SHOP|BUNDLE|TM_BUNDLE|REWARD_SUMMON_|MSG_(?:SHOP|GACHA|LAPIS|BUNDLE)"
    r"|CLSM_SHORTAGE_|ERROR_SHORTAGE_.*(?:ORB|LAPIS)|DIA_SHORTAGE_|ARENA_(?:ARENA|RAID|ENERGY|ORBS)_"
    r"|Reroll_Feature_|MST_GACHA_PANEL_|LPS_BANNER_MST_NAME)|_(?:BUNDLE|CHEST_OF_SUMMONING)_(?:TITLE|DESC)(?:_\d+)?$"
)
EXTRA_UI = frozenset("""
ABILITY AD Daily_Coin_Moogle_Text EQUIP MISSION_REPEAT_SETTING_CNT_LABEL MONTH MSG_PURCHASE_PROCESSING RANK
REWARD_OW_ERROR_TEXT REWARD_OW_FREE_LAPIS REWARD_OW_REDIRECT_PROMPT_TEXT SERVER_MSG_176 UNTIL YEAR
EXVIUS_POINT HAVE MISSION_GET_ITEM MISSION_GET_UNIT MSG_OVER_GACHA_LIMIT NOT_HAVE NO_ADS_NOTICE
PAYMENT_DIA_SHORTAGE_TITLE PRISM_FILTER_NOTHING_SELECT RB_RANKING_PERIOD Reroll_Error_Msg TITLE_INFO
MENUTUTO_GACHA HAVE_LAPIS_NUM PAYMENT_LAPIS MSG_INCORRECT_EXCHANGE_PRIZE MSG_NO_OPE_GACHA_SELECT
MSG_NO_SHOP_GACHA_SELECT MASTER_CARD_REMOVE_ERROR_SHORTAGE_LAPIS
""".split())
# Unlike a standalone percent sign, a printf conversion must not be widened.
PROTECTED = re.compile(r"https?://|(?:^|[ /])\w+[./\\]\w+\.(?:png|html|php|dat)\b", re.I)
SKIP = {"", "0", "-", "<blank>", "<na>", "<null>", "$", "P", "???", "NA"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def visible(text):
    return text.strip() not in SKIP and not text.strip().startswith(("<blank>", "<na>", "<NA>"))


def normalise(text):
    return (text.replace("绑售", "礼包").replace("礼包礼包", "礼包").replace("登入", "登录")
            .replace("一览表表", "一览表").replace("机率", "概率"))


def checked(source, target, limit=8192):
    if (not source or not target or PROTECTED.search(source) or PROTECTED.search(target)
            or not same_format(source, target) or source.count("@") != target.count("@")
            or "\0" in target or len(target.encode("utf8")) > limit):
        return False
    return all(to_fullwidth_display(part) == part for part in target.split("@"))


def reference_text(rows, english, reserved, convert, *, interface=False):
    matched = match_rows(rows, english, reserved, convert, interface=interface)
    result = {}
    for key, text in matched.items():
        text = normalise(text)
        if checked(english[key], text, 1024 if interface else 8192):
            result[key] = text
    return result


def apply_review(english, added, reviewed, reserved):
    for key, (expected, text) in reviewed.items():
        if key in reserved or key not in english or digest(english[key]) != expected:
            raise ValueError("Unexpected r54 interface source: " + key)
        if not checked(english[key], text, 1024):
            raise ValueError("Invalid interface format: " + key)
        added[key] = text


def entity_names(english, previous):
    names = defaultdict(set)
    for key, text in english.items():
        if key in previous and ENTITIES.fullmatch(key) and visible(text) and "<" not in text:
            names[text].add(previous[key])
    return {text: next(iter(zh)) for text, zh in names.items() if len(zh) == 1}


def product(source, names, terms):
    head, quantity = source, ""
    count = re.fullmatch(r"(.+?) [x×](\d+)", head)
    if count:
        head, n = count.groups()
        quantity = "×" + to_fullwidth_display(n)
    title = terms.get(head) or names.get(head)
    return title + quantity if title else None


def product_description(source, names, terms):
    exchange = re.fullmatch(r"Exchange for (.+)\.", source)
    label = product(exchange[1] if exchange else source, names, terms)
    if not label:
        return None
    return f"兑换{label}。" if exchange else label


def summon_title(source, names, terms):
    if source in terms:
        return terms[source]
    source = source.replace("\u200e", "")
    prefix = "Reconstructed Offline Summon - "
    if source.startswith(prefix):
        title = summon_title(source[len(prefix):], names, terms)
        return "离线复原召唤－" + title if title else None
    for suffix, rendered in (
        (" NV Premium Step-Up Summon", "ＮＶ豪华阶梯召唤"),
        (" NV Premium Step-Up", "ＮＶ豪华阶梯召唤"),
        (" Allied NV Special Step-Up", "同伴ＮＶ特别阶梯召唤"),
        (" NV Special Step-Up Summon", "ＮＶ特别阶梯召唤"),
        (" 10+1 Summon", "１０＋１召唤"), (" Step-Up 1", "阶梯召唤１"),
        (" Step-Up 3", "阶梯召唤３"), (" Event Ticket Summon", "活动券召唤"),
        (" NV Guaranteed Ticket Summon", "ＮＶ必得券召唤"),
        (" Guaranteed NV Ticket Summon", "ＮＶ必得券召唤"),
        (" Featured Ticket Summon", "精选券召唤"),
        (" Special Box Summon", "特别箱召唤"),
        (" Featured Summon", "精选召唤"), (" Seven-Step Summon", "七阶召唤"),
        (" Step-Up Summon", "阶梯召唤"), (" Step-Up", "阶梯召唤"),
        (" Daily Half-Price Summon", "每日半价召唤"), (" Raid Summon", "共斗召唤"),
        (" Box Summon", "箱召唤"), (" Ticket Summon", "召唤券召唤"),
    ):
        if source.endswith(suffix):
            headline = source[:-len(suffix)]
            if headline.startswith("Revenge of the Lost Nation "):
                headline = headline.removeprefix("Revenge of the Lost Nation ") + " -Revenge of the Lost Nation-"
            key = terms.get(headline) or names.get(headline)
            if key:
                return key + rendered
            parts = re.split(r" / |, | and ", headline)
            localized = [terms.get(part) or names.get(part) for part in parts]
            if all(localized):
                return "、".join(localized) + rendered
    return None


def summon_description(source, titles, names):
    plain = re.fullmatch(r"Summon (\d+) reward\(s\)\. The button shows the cost\. See Drop Rates for the reward list\.", source)
    if plain:
        return "召唤可获得" + to_fullwidth_display(plain[1]) + "份奖励。消耗数量见按钮，奖励列表可在「掉落比率」中查看。"
    step = re.fullmatch(r"(\d+)-step summon\. Review each step's contents above\.", source)
    if step:
        return "本次召唤共" + to_fullwidth_display(step[1]) + "阶。各阶内容请查看上方说明。"
    event = re.fullmatch(r"(.+) is now available! Check Drop Rates for (featured units|step bonuses) and details\.", source)
    if event and event[1] in titles:
        detail = "精选兵员" if event[2] == "featured units" else "各阶奖励"
        return f"「{titles[event[1]]}」现已开放！请在「掉落比率」中查看{detail}和详情。"
    ticket = re.fullmatch(r"Use (.+) to (summon|acquire rewards) in the (.+)!", source)
    if ticket and ticket[1] in names and ticket[3] in titles:
        action = "进行召唤" if ticket[2] == "summon" else "获得奖励"
        return f"使用{names[ticket[1]]}，即可在「{titles[ticket[3]]}」中{action}！"
    return None


def offline_labels():
    """Exact matches at the offline step-panel draw site, never replacements inside player strings."""
    labels = {
        "Season 5": "第 ５ 季", "All Seasons": "全部季度", "Step-Up": "阶梯召唤",
        "STEP-UP SUMMON": "阶梯召唤", "STEP 1 PREVIEW": "第１阶预览",
        "Reset Step-Up": "重置阶梯", "COMPLETED": "已完成", "Rewards": "奖励",
        "Guaranteed NV Unit": "必得ＮＶ兵员", "Exchange Shop": "兑换商店",
        "Exchange Shops": "兑换商店", "Fragment Shop": "碎片商店",
        "Raid Summon": "共斗召唤", "Summon": "召唤",
        "Rewards: ": "奖励：", "Season: ": "季度：", "All": "全部",
        "All Exchanges": "所有兑换", "Units": "兵员", "Fragments": "碎片",
        "Vision Cards": "幻兵卡", "Equipment": "装备",
        "Material Shop": "素材商店", "Refresh Stock": "补充库存", "Stock Is Full": "库存已满",
        "Refresh Unavailable": "无法补充库存", "Not Enough Gil": "金币不足",
        "This shop's limited stock is already full.": "这家商店的限购物品库存已满。",
        "The shop stock could not be refreshed.": "无法补充商店库存。",
        "You need 10,000,000 Gil to refresh stock.": "补充库存需要１０００万金币。",
        "Spend 10,000,000 Gil to restore this shop's limited stock?": "花费１０００万金币补满限购物品库存吗？",
        "Free": "免费", "Bonus": "额外奖励", "Next": "下一页", "Prev": "上一页",
    }
    for total in (2, 3, 4, 5, 6, 7, 9):
        for step in range(1, total + 1):
            labels[f"STEP {step} / {total}"] = to_fullwidth_display(f"第{step}／{total}阶")
    for n in range(1, 12):
        key = f"{n} summon" if n == 1 else f"{n} summons"
        labels[key] = to_fullwidth_display(f"{n}次召唤")
        if n > 1:
            labels[f"{n - 1}+1 summons"] = to_fullwidth_display(f"{n - 1}+1次召唤")
    return labels


def build_master(english, previous, matched, terms, exact, *, reserved=()):
    added = dict(matched)
    names = entity_names(english, previous)
    todo = {k: value for k, value in english.items()
            if MASTER.fullmatch(k) and k not in previous and k not in reserved and visible(value)}
    titles = defaultdict(set)
    for key, source in todo.items():
        text = exact.get(digest(source)) or added.get(key)
        if not text:
            if key.startswith(("MST_GACHA_NAME_", "MST_GACHA_DETAIL_NAME_")):
                text = summon_title(source, names, terms)
            elif key.startswith(("MST_NVSHOP_PRODUCT_", "MST_EXCHANGESHOP_ITEM_NAME_")):
                text = product_description(source, names, terms)
        if text:
            if not checked(source, text):
                raise ValueError("Invalid master text: " + key)
            added[key] = text
            if key.startswith(("MST_GACHA_NAME_", "MST_GACHA_DETAIL_NAME_")):
                titles[source].add(text)
    unique = {s: next(iter(l)) for s, l in titles.items() if len(l) == 1}
    for key, source in todo.items():
        if key in added:
            continue
        if key.startswith(("MST_GACHA_NAME_", "MST_GACHA_DETAIL_NAME_")):
            text = unique.get(source)
        elif key.startswith("MST_GACHA_EXPLAIN_"):
            text = summon_description(source, unique, names)
        else:
            continue
        if text and checked(source, text):
            added[key] = text
    return added


def offline_banners():
    # Two r54 Xenogears banners in the offline index have no master rows.
    entries = {}
    for key, name in (("9100377", "伊多"), ("9100378", "格拉夫")):
        entries["MST_GACHA_NAME_" + key] = name + "阶梯召唤"
        entries["MST_GACHA_EXPLAIN_LONG_" + key] = "本次召唤共４阶。各阶内容请查看上方说明。"
    return entries


def reward_name(reward, previous):
    """Resolve the item by kind and ID. Counts and trust percentages are display only."""
    kind, number, count, *extra = reward.split(":")
    key = f"MST_{PRODUCT_KINDS[kind]}_NAME_{number}"
    title = previous[key]
    if key == "MST_IMPORTANT_ITEM_NAME_110260" and title == "ＮＶ召唤券［１０张１抽］":
        title = "ＮＶ券（１０张１抽）"
    if not count.isdecimal() or int(count) < 1:
        raise ValueError("Invalid product quantity")
    if kind == "10" and len(extra) >= 3:
        affinity = int(extra[2])
        if not 0 < affinity <= 1000 or affinity % 10:
            raise ValueError("Invalid affinity amount")
        title += to_fullwidth_display(f"（通用{affinity // 10}％）")
    if int(count) > 1:
        title += "×" + to_fullwidth_display(count)
    return title


def permanent_products(path, previous, reserved):
    # The native shop generates these IDs by index. The later rows in r54
    # are absent from mst_text.bin. Never assign a new ID to reordered stock.
    source = path.read_text(encoding="utf-8")
    if hashlib.sha256(source.encode("utf-8")).hexdigest() != SHOPS_SHA256:
        raise ValueError("Review changed r54 shop ordering before assigning product labels")
    added = {}
    for index, shop in enumerate(json.loads(source)["shops"]):
        for position, row in enumerate(shop["products"]):
            pid = 940001000 + index * 1000 + position
            title = None
            for field in ("NAME", "LONG_DES", "SHORT_DES"):
                key = f"MST_NVSHOP_PRODUCT_{field}_{pid}"
                if key in reserved:
                    continue
                if title is None:
                    title = "、".join(reward_name(reward, previous) for reward in row["reward"].split(","))
                text = f"兑换{title}。" if field == "LONG_DES" else title
                if not checked(key, text):
                    raise ValueError("Invalid offline product label: " + key)
                added[key] = text
    return added


def run(args, convert):
    manifest = load_manifest_cache_from_paths(args.manifest)
    refs = get_latest_files(args.inputs / "zh")
    ui_token, = [t for t, row in manifest.items() if row["table"] == UI_TABLE]
    unit_ui = load(args.base / "unit-ui.json")
    previous = load(args.base / "mst-text.json")
    reserved = unit_ui.keys() | previous.keys() | load(args.navigation).keys() | load(args.options).keys()
    sources = defaultdict(set)
    for key, source, _ in rows_of(args.packs / "Ver265_0ThfQQWd.dat", manifest[ui_token]):
        if (key in EXTRA_UI or INTERFACE.search(key)) and visible(source):
            sources[key].add(source)
    interface = {k: next(iter(values)) for k, values in sources.items() if len(values) == 1 and k not in reserved}
    added_ui = reference_text(rows_of(refs[ui_token][1], manifest[ui_token]), interface, reserved,
                              convert, interface=True)
    apply_review(interface, added_ui, load(LOCALE / "shop-ui.json"), reserved)
    for key, value in offline_labels().items():
        if key in reserved or key in added_ui or not checked(key, value):
            raise ValueError("Unexpected duplicate or invalid offline label: " + key)
        added_ui[key] = value
    english = english_index((args.packs / "mst_text.bin").read_bytes(),
                            include=lambda k: MASTER.fullmatch(k) or ENTITIES.fullmatch(k))
    selected = {k: t for k, t in english.items() if MASTER.fullmatch(k) and visible(t) and k not in reserved}
    rows = (row for token, (_, path) in refs.items() if token in manifest
            and REFERENCE.fullmatch(manifest[token]["table"]) for row in rows_of(path, manifest[token]))
    official = reference_text(rows, selected, reserved, convert)
    if not official or not added_ui:
        raise ValueError("No matching r54 text")
    terms = load(LOCALE / "shop-terms.json")
    added = build_master(english, previous, official, terms["terms"], terms["exact"], reserved=reserved)
    for key, text in terms["offline"].items():
        if key in reserved or key in selected or not re.fullmatch(r"MST_BUNDLE_NAME_990000\d{3}", key):
            raise ValueError("Unexpected offline bundle key: " + key)
        if not checked(key, text):
            raise ValueError("Invalid offline label: " + key)
        added[key] = text
        # Local bundles reuse the title in the detail panel, with a separate key.
        description = key.replace("MST_BUNDLE_NAME_", "MST_BUNDLE_DESC_")
        if description in reserved or description in selected:
            raise ValueError("Unexpected offline description: " + description)
        added[description] = text
    banners = offline_banners()
    if banners.keys() & (reserved | english.keys()):
        raise ValueError("Unexpected master record for an offline summon")
    added.update(banners)
    products = permanent_products(args.shops, previous, reserved | english.keys())
    added.update(products)
    overlap = (added.keys() | added_ui.keys()) & reserved
    if overlap or added.keys() & added_ui.keys():
        raise ValueError("Conflicting translation " + str(sorted(overlap)))
    groups = defaultdict(Counter)
    for key in selected:
        group = re.sub(r"_\d.*", "", key) if not key.startswith("MST_TICKER_") else "MST_TICKER"
        groups[group]["visible"] += 1
        groups[group]["matched"] += int(key in added)
    report = {"interface": len(added_ui), "interface_candidates": len(interface),
              "interface_matched": len(interface.keys() & added_ui.keys()),
              "offline_labels": len(offline_labels()), "master": len(added),
              "index_candidates": len(selected), "offline_bundles": len(terms["offline"]),
              "offline_banner_strings": len(banners),
              "offline_product_strings": len(products),
              "reference_matches": len(official), "families": groups}
    args.output.mkdir(parents=True, exist_ok=True)
    for name, obj in (("unit-ui", unit_ui | added_ui), ("mst-text", previous | added), ("shop-coverage", report)):
        (args.output / f"{name}.json").write_text(
            json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return {k: v for k, v in report.items() if k != "families"}


def main():
    from opencc import OpenCC
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "packs", "inputs", "manifest", "navigation", "output", "shops"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--options", type=Path, default=LOCALE / "options.json")
    args = parser.parse_args()
    if args.output.resolve() == args.base.resolve():
        parser.error("Keep the base unit catalogue intact")
    print(json.dumps(run(args, OpenCC("t2s").convert)))


if __name__ == "__main__":
    main()
