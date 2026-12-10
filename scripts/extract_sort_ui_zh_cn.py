"""Extract matching official UI sprites for the offline preview."""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import plistlib
import struct
import tempfile
import zipfile

from PIL import Image, ImageDraw

from ffbe_cpk import extract_files_from_cpk, list_cpk_filenames, parse_plist_frame_rect


ATLAS_NAMES = {
    "sort_ext2": (
        "sort_tab_sort", "sort_tab_filter", "sort_label_recovery_l",
        "sort_label_strecovery_l", "sort_label_support_l",
        "sort_label_other_l", "sort_label_special_s", "sort_label_rare_l", "sort_label_rank_l",
        "sort_label_recovery_s", "sort_label_support_s", "sort_label_other_s",
        "sort_label_possible_l",
    ),
    "sort_ext3": (
        "sort_label_asc_l", "sort_label_desc_l", "sort_label_asc_s", "sort_label_desc_s",
        "sort_label_material_l", "sort_label_magic_l",
        "sort_label_evomaterial_l", "sort_label_hp_l", "sort_label_mp_l",
        "sort_label_attack_l", "sort_label_defense_l", "sort_label_mind_l",
        "sort_label_lv_l", "sort_label_no_l", "sort_label_get_l",
        "sort_label_attack_s", "sort_label_defense_s",
        "sort_label_magic_white_s", "sort_label_magic_black_s",
        "sort_label_magic_green_s", "sort_label_magic_blue_s",
        "sort_label_lastplay_l", "sort_label_addfriend_l",
        "sort_label_impossible_l",
    ),
    "sort_ext4": (
        "sort_label_all_s", "sort_label_combat_auxiliary_s",
        "sort_label_status_auxiliary_s", "sort_label_magic_s",
        "sort_label_item_l", "sort_label_name_ability_l", "sort_label_type_l",
        "sort_label_trustname_l", "sort_label_trustvalue_l",
        "sort_label_supertrustname_l", "sort_label_supertrustvalue_l",
        "sort_label_series_l", "sort_label_unitname_l",
        "sort_label_rare3start_s", "sort_label_rare4start_s", "sort_label_rare5start_s",
        "sort_label_on_s", "sort_label_off_s", "sort_label_enlightenment_l",
        "sort_label_numhelp_l",
        "sort_label_possession_l", "sort_label_notpossession_l", "sort_label_kind_l",
    ),
}
EQUIPMENT_SLOTS = (
    "rhand", "lhand", "bothhand", "head", "body", "accessory1", "accessory2",
    "materia1", "materia2", "materia3", "materia4", "materia5", "materia6",
)
UNIT_MENU_LABELS = (
    "middlebutton_label_change.png", "middlebutton_label_powerup.png",
    "middlebutton_label_evo.png", "minibutton_label_leaderchange.png",
)
UNIT_PARTY_LABELS = (
    "unit_chara_label_leader.png", "unit_chara_label_party.png", "unit_chara_label_partysub.png",
    "unit_chara_label_lvmax.png", "unit_notequipped.png",
)
UNIT_SKILL_SOURCE_LABELS = (
    *(f"unit_magic_category_{label}.png" for label in
      ("chara", "materia", "potential", "summons", "trust", "weapon")),
    "unit_special_category_auto.png", "unit_special_category_command.png",
)
UNIT_LIST_TABS = ("normal", "other", "all")
COMPACT_SORT_TABS = {
    f"sort_tab_{tab}_s_{state}.png": f"sort_tab_{tab}_{index}.png"
    for tab in ("sort", "filter")
    for index, state in ((1, "off"), (2, "on"))
}
ABILITY_TAB_LABELS = {
    "sort_ext4": {
        "all": "all", "buttlesupport": "combat_auxiliary", "statussupport": "status_auxiliary",
        "magic": "magic",
    },
    "sort_ext2": {"special": "special"},
}
BATTLE_LABELS = (
    "auto", "memory", "reload", "menu", "item", "magic", "quest",
    "targetmonster", "targetparty", "targetrival",
)
EVENT_LABELS = (
    ("event_skip.png", "event_skipbutton1.png", "event_skipbutton2.png"),
    ("event_pause-08.png",),
)
BATTLE_MENU_LABELS = (
    ("battle_list_return_btn1.png", "battle_list_return_btn2.png"),
)
BATTLE_WAVE_LABELS = (
    "battlenum_battle.png", "battlenum_turn.png",
    "battle_prog_start.png", "battle_prog_boss.png",
)
BATTLE_CHAIN_CELLS = (
    "chain", "ELEchain1", "ELEchain2", "SPchain1", "SPchain2", "bt_spchain_spark",
    "CRITICAL", "GUARD", "MISS", "WEAKNESS", "resist",
    "Mresist1", "Mresist2", "Presist1", "Presist2",
    "OVERKILL", "OVERKILL_eff", "OVERKILL_shadow",
)
QUEST_RESULT_CELLS = (
    "STAGECLEAR", "resRESULT", "resRANKUP",
    "resBONUS", "resBONUS_lb", "resITEM_GET", "resLEVEL_UP", "resLIMITBURST_UP",
    "resMASTER", "resNEWABILITY", "resNEWMAGIC",
)
BATTLE_UNIT_GAUGES = (
    ("battle_unit_limit_gauge.png", "battle_unit_limit_gauge_full.png"),
    ("battle_unit_hp_gauge.png", "battle_unit_mp_gauge.png", "battle_unit_mp_long_gauge.png"),
)
ESPER_CONTROLS = (
    "largebutton_label_sumboard.png",
    "largebutton_label_sumpowerup.png",
    "middlebutton_label_magic.png",
    "middlebutton_label_resist.png",
    "middlebutton_label_special.png",
    "minibutton_long_label_boardreset.png",
    "summon_label_lv_big.png",
)
UNIT_STAT_LABELS = (
    ("unit_status_label_lv.png",),
    ("unit_lvup_info.png",),
    ("unit_status_label_pot.png",),
    ("unit_status_label_flvbonus.png",),
    *((f"unit_resist_label_{label}.png",) for label in ("invalid", "resist", "weak")),
    *(tuple(f"unit_status_label_{stat}{state}.png" for state in ("", "_off"))
      for stat in ("hp", "mp", "attack", "defense", "magic", "mind")),
)
WORLD_UI_LABELS = (
    ("home_icon1.png", "home_icon2.png"),
    ("sp_dungeon_icon1.png", "sp_dungeon_icon2.png"),
    ("largebutton_label_departure.png",),
    ("middlebutton_label_itemedit.png",),
    ("quest_level.png",),
    ("quest_wave.png",),
    ("quest_stamina.png",),
    ("quest_stamina_large.png",),
    ("quest_clear.png",),
    ("quest_clear_big.png",),
    ("quest_new.png",),
    ("quest_nocontinue.png",),
    ("thenumberof_area.png",),
    ("thenumberof_stage.png",),
    ("quest_rankbonus.png",),
    ("campaign_rank.png",),
    ("campaign_stamina.png",),
)
RAID_UI_LABELS = (
    ("raid_gacha_icon1.png", "raid_gacha_icon2.png"),
    *((f"quest_raid_{label}.png",) for label in (
        "full", "hp", "info", "levelbonus", "lv", "orbcost", "orbcost_large", "stamina_large",
    )),
)
ARENA_LABELS = (
    ("rb_colosseum_icon1.png", "rb_colosseum_icon2.png"),
    ("largebutton_label_rb_battlestart.png",),
    ("largebutton_label_rb_ok.png",),
    ("largebutton_label_rb_start.png",),
    ("rb_button_label_partyedit.png",),
    ("rb_button_label_selectopponent.png",),
    ("rb_minibutton_label_currentranking.png",),
    ("rb_minibutton_label_lastranking.png",),
    ("rb_arenapt_total.png",),
    ("rb_result_arenapt.png",),
    ("rb_rankingpt.png",),
    ("rb_rankingpt_total.png",),
    ("rb_result_rankingpt.png",),
    ("rb_result.png",),
    ("rb_result_bonus.png",),
    ("rb_result_unitbonus.png",),
    ("rb_button_ranker1.png", "rb_button_ranker2.png"),
    *(tuple(f"rb_button_{label}{state}.png" for state in (1, 2))
      for label in ("detail", "friend", "oneself")),
    *(tuple(f"rb_tabbutton_{label}{state}.png" for state in (1, 2))
      for label in ("rule", "reward", "weekly_reward", "monthly_reward")),
    *((f"rb_{label}.png",) for label in (
        "period", "rate", "bonus", "unitbonus", "winningstreak", "rewards",
        "attendancerule_frame_top", "reward_frame_top", "specialrule_frame_top", "unitbonusrule_frame_top",
    )),
)
EQUIPMENT_ENHANCEMENT_LABELS = (
    *(tuple(f"eg_button_{label}{state}.png" for state in (1, 2))
      for label in ("select_eg", "depart", "to_battle")),
    ("rareability_icon1.png", "rareability_icon2.png"),
    ("settingequipment_icon1.png", "settingequipment_icon2.png"),
    *((f"eg_{label}.png",) for label in (
        "ability_new", "abilitybg", "acquire", "chooseability_bg_top", "difficulty", "difficulty_large", "floor",
        "frame_big", "frame_small", "growable_frame", "next_arrow", "orbcost", "orbcost_large",
        "rareability_line",
    )),
    ("largebutton_label_challenge.png",),
    *((f"middlebutton_label_{label}.png",) for label in ("giveup", "goback", "growth", "growthequipmen", "remove")),
    *((f"minibutton_label_{label}.png",) for label in ("ability_giveup", "ability_replace", "cancel", "choose", "confirm")),
)
SUMMON_BUTTONS = (
    "a_default", "a_multi", "c_default", "c_multi", "n", "n2", "n_default_l",
    "n_default_r", "r", "r_default_l", "r_default_r", "r_ticket",
    "r_free", "r_multi", "r_2times", "r_3times", "r_4times", "r_5times", "r_6times", "r_7times",
)
SUMMON_BALANCE_FRAMES = (
    ("gacha_arenaticketinfo.png",), ("gacha_bondsinfo.png",),
    ("gacha_ticketinfo_1.png", "gacha_ticketinfo_2.png"),
    ("minibutton_label_campaign.png",), ("minibutton_label_unitlist.png",),
)
SUMMON_TICKET_INFO_FRAMES = (("gacha_lapisticketinfo_1.png", "gacha_lapisticketinfo_2.png"),)
SUMMON_BOX_TABS = tuple(
    tuple(f"gacha_boxtab_{color}_{number}_{state}.png" for state in (1, 2))
    for color in ("green", "red") for number in range(1, 6)
)
TUTORIAL_PAGE_SIZE = (640, 755)
EXPLORATION_TUTORIAL_PAGES = tuple(f"tuto9000_{page}.png" for page in range(1, 4))
TUTORIAL_PAGE_GROUPS = (
    *(tuple(f"tuto{lesson}_{page}.png" for page in range(1, count + 1))
      for lesson, count in ((6000, 1), (8000, 1), (12000, 1), (18000, 2),
                            (19000, 1), (20000, 2), (28000, 3))),
    *(tuple(f"global_expd_tuto{lesson}_{page}.png" for page in range(1, count + 1))
      for lesson, count in ((2000, 3), (3000, 2), (4000, 2), (5000, 2))),
)
QUEST_UNAVAILABLE_LABELS = ("ability", "attack", "item", "limit", "magic", "special", "summon")
COMPANION_TABS = ("favorite", "event1st", "event2nd", "enemy1st", "enemy2nd")
COMPANION_STATS = ("hp", "mp", "attack", "defense", "magic", "mind")
QUEST_RESULT_LABELS = ("result_txt_exp.png", "result_txt_gil.png", "result_txt_unitexp.png", "result_rankup_info.png")
MISSION_LABELS = (
    "middlebutton_red_label_details.png", "middlebutton_red_label_receivingreward.png",
    "largebutton_label_getreward.png", "middlebutton_label_home.png",
    "mission_clear_telop.png", "mission_clearwindow_top.png", "mission_plate_list_clear.png",
    "mission_plate_challenge_perioddisplay.png", "mission_plate_challenge_upper_limit.png",
)
VORTEX_TABS = ("event", "training", "special", "enemy")
CRAFT_TYPES = ("equip", "item", "ability")
CRAFT_TABS = (
    "weapon", "armor", "accessory",
    "recovery", "strecovery", "support", "attack", "other",
    "magic_white", "magic_black", "magic_green", "magic_blue", "special",
)
AWARD_TABS = ("achieve", "quest", "colosseum", "arena", "enemy", "total")
TOWN_MAP_ICONS = ("townmenu", "minimap", "menu", "worldmap", "hint")
TOWN_SHOP_LABELS = ("buy", "detail", "trade")
TOWN_SELL_CATEGORIES = ("item", "material", "equip", "ability")
PLAYER_INFO_BUTTONS = ("commentedit", "changename", "setemblem")
LIBRARY_LABELS = (
    "item", "material", "equip", "ability", "recipe", "unit", "monster", "summon", "gallery",
)
PROMPT_LABELS = (
    "middlebutton_label_option.png", "middlebutton_label_yes.png", "middlebutton_label_no.png",
    "middlebutton_label_return.png", "middlebutton_label_next.png", "middlebutton_label_ok.png",
    "middlebutton_label_close.png", "minibutton_label_close.png", "middlebutton_label_decide.png",
    "middlebutton_label_receive.png",
)


def read_atlas(pack: Path, name: str) -> tuple[dict, Image.Image]:
    files = extract_files_from_cpk(pack, {f"{name}.plist", f"{name}.png"})
    frames = plistlib.loads(files[f"{name}.plist"])["frames"]
    with Image.open(io.BytesIO(files[f"{name}.png"])) as image:
        return frames, image.convert("RGBA")


def whole_frame(frame: dict) -> tuple[int, int, int, int] | None:
    if "textureRect" in frame:
        rect = parse_plist_frame_rect({"frame": frame["textureRect"]})
        size = f"{{{rect[2]},{rect[3]}}}"
        if (not frame["textureRotated"] and frame["spriteOffset"] == "{0,0}"
                and frame["spriteSize"] == frame["spriteSourceSize"] == size):
            return rect
        return None
    rect = parse_plist_frame_rect(frame)
    width, height = rect[2:]
    if (frame["rotated"] or frame["offset"] != "{0,0}"
            or parse_plist_frame_rect({"frame": frame["sourceColorRect"]}) != (0, 0, width, height)
            or frame["sourceSize"] != f"{{{width},{height}}}"):
        return None
    return rect


def premultiplied_rgba(image: Image.Image) -> bytes:
    # Match cocos2d's PNG loader byte for byte when restoring English pixels.
    pixels = bytearray(image.tobytes())
    for offset in range(0, len(pixels), 4):
        alpha = pixels[offset + 3] + 1
        for channel in range(offset, offset + 3):
            pixels[channel] = (pixels[channel] * alpha) >> 8
    return bytes(pixels)


def sprite_studio_atlas(pack, name, cell_names, *, texture=None, texture_reference=None):
    texture = texture or f"{name}.png"
    texture_reference = (texture_reference or texture).encode("ascii") + b"\0"
    project_name = f"{name}.ssbp"
    files = extract_files_from_cpk(pack, {project_name, texture})
    if len(files) != 2:
        return None
    project = files[project_name]
    if project[:8] != b"SSPB\x01\0\0\0" or len(project) < 26:
        return None
    offset, count = struct.unpack_from("<I4xH", project, 16)
    if offset + count * 20 > len(project):
        return None
    names = {key.encode("ascii") + b"\0": key for key in cell_names}
    rects = {}
    for index in range(count):
        name_offset, cell_map, _, x, y, width, height = struct.unpack_from("<IIhhhHH", project, offset + 20 * index)
        end = project.find(b"\0", name_offset)
        key = names.get(project[name_offset:end + 1])
        if key is None:
            continue
        if key in rects or cell_map + 8 > len(project):
            return None
        atlas, = struct.unpack_from("<I", project, cell_map + 4)
        if not project.startswith(texture_reference, atlas):
            return None
        rects[key] = (x, y, width, height)
    if set(rects) != set(cell_names):
        return None
    with Image.open(io.BytesIO(files[texture])) as image:
        if any(x < 0 or y < 0 or not w or not h or x + w > image.width or y + h > image.height
               for x, y, w, h in rects.values()):
            return None
        return image.convert("RGBA"), rects


def vortex_title(pack: Path) -> tuple[Image.Image, tuple[int, int, int, int]] | None:
    atlas = sprite_studio_atlas(pack, "home_animation", ("res_spd_title",))
    if atlas is None:
        return None
    image, rects = atlas
    rect = rects["res_spd_title"]
    if image.size == (810, 640) and rect == (2, 2, 240, 56):
        return image, rect
    return None


def write_vortex_title(bundle, metadata, english_pack, chinese_pack):
    english = vortex_title(english_pack)
    chinese = vortex_title(chinese_pack)
    if english is None or chinese is None:
        return
    key = "res_spd_title.png"
    metadata[key] = {"rect": english[1], "atlas": english[0].size}
    for language, (image, rect) in (("en", english), ("cn", chinese)):
        bundle.writestr(f"{language}/{key}.rgba", premultiplied_rgba(crop_frame(image, rect)))


def write_animation_patch(bundle, metadata, english_pack, chinese_pack, name, cells, atlas_sizes, rect, *,
                          texture=None, texture_reference=None):
    key = texture or f"{name}.png"
    english = sprite_studio_atlas(english_pack, name, cells, texture=key, texture_reference=texture_reference)
    chinese = sprite_studio_atlas(chinese_pack, name, cells, texture=key, texture_reference=texture_reference)
    if english is None or chinese is None:
        return
    en_image, en_rects = english
    cn_image, cn_rects = chinese
    if (en_image.size, cn_image.size) != atlas_sizes:
        return
    # Keep all other animation cells at their original pixels and coordinates.
    strip = crop_frame(en_image, rect)
    localized = strip.copy()
    for cell in cells:
        x, y, width, height = en_rects[cell]
        if x < rect[0] or y < rect[1] or x + width > rect[0] + rect[2] or y + height > rect[1] + rect[3]:
            return
        tile = crop_frame(cn_image, cn_rects[cell])
        tile.thumbnail((width, height), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (width, height))
        canvas.paste(tile, ((width - tile.width) // 2, (height - tile.height) // 2))
        localized.paste(canvas, (x - rect[0], y - rect[1]))
    metadata[key] = {"rect": rect, "atlas": en_image.size}
    for language, image in (("en", strip), ("cn", localized)):
        bundle.writestr(f"{language}/{key}.rgba", premultiplied_rgba(image))


def write_summon_buttons(bundle, metadata, english_pack, chinese_pack):
    pairs = [tuple(f"gacha_btn_{stem}_{state}.png" for state in (1, 2)) for stem in SUMMON_BUTTONS]
    targets = {key for pair in pairs for key in pair}
    packs = {locale: extract_files_from_cpk(pack, targets)
             for locale, pack in (("en", english_pack), ("cn", chinese_pack))}
    for pair in pairs:
        tiles = {}
        for locale, files in packs.items():
            for key in pair:
                if key not in files:
                    continue
                with Image.open(io.BytesIO(files[key])) as image:
                    if image.size == (304, 136):
                        tiles[locale, key] = premultiplied_rgba(image.convert("RGBA"))
        if len(tiles) != 4:
            continue
        for (locale, key), tile in tiles.items():
            metadata[key] = {"rect": (0, 0, 304, 136), "atlas": (304, 136)}
            bundle.writestr(f"{locale}/{key}.rgba", tile)


def crop_frame(image: Image.Image, rect: tuple[int, int, int, int]) -> Image.Image:
    x, y, width, height = rect
    return image.crop((x, y, x + width, y + height))


def write_tutorial_pages(bundle, metadata, english_pack, chinese_pack, lessons):
    targets = {page for lesson in lessons for page in lesson}
    images = {locale: extract_files_from_cpk(pack, targets)
              for locale, pack in (("en", english_pack), ("cn", chinese_pack))}
    for lesson in lessons:
        tiles = {}
        for locale, files in images.items():
            for page in lesson:
                if page not in files:
                    continue
                with Image.open(io.BytesIO(files[page])) as image:
                    if image.size == TUTORIAL_PAGE_SIZE:
                        tiles[locale, page] = premultiplied_rgba(image.convert("RGBA"))
        if len(tiles) != 2 * len(lesson):
            continue
        for (locale, page), pixels in tiles.items():
            metadata[page] = {"rect": (0, 0, *TUTORIAL_PAGE_SIZE), "atlas": TUTORIAL_PAGE_SIZE}
            bundle.writestr(f"{locale}/{page}.rgba", pixels)


def fit_frame(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if tile.size == size:
        return tile
    width, height = size
    if tile.width == width + 1 and tile.height == height:
        alpha = tile.getchannel("A")
        if not alpha.crop((width, 0, width + 1, height)).getbbox():
            return tile.crop((0, 0, width, height))
        if not alpha.crop((0, 0, 1, height)).getbbox():
            return tile.crop((1, 0, width + 1, height))
    if tile.width == width and tile.height == height + 1:
        alpha = tile.getchannel("A")
        if not alpha.crop((0, height, width, height + 1)).getbbox():
            return tile.crop((0, 0, width, height))
        if not alpha.crop((0, 0, width, 1)).getbbox():
            return tile.crop((0, 1, width, height + 1))
    return None


def fit_home_mode(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if tile.size != (336, 280) or size != (344, 280):
        return None
    # The carousel keeps the international button geometry and centers the official art.
    frame = Image.new("RGBA", size)
    frame.paste(tile, (4, 0))
    return frame


def restore_source_frame(image: Image.Image, frame: dict, size: tuple[int, int]) -> Image.Image | None:
    # Use the recorded source origin for atlases with cropped or rotated frames.
    width, height = size
    if frame["sourceSize"] == f"{{{width},{height + 1}}}":
        height += 1  # Some crafting tabs have one extra transparent row in the mainland source.
    left, top, trimmed_width, trimmed_height = parse_plist_frame_rect({"frame": frame["sourceColorRect"]})
    x, y, frame_width, frame_height = parse_plist_frame_rect(frame)
    if (frame["sourceSize"] != f"{{{width},{height}}}"
            or (frame_width, frame_height) != (trimmed_width, trimmed_height)
            or not (0 <= left <= width - trimmed_width and 0 <= top <= height - trimmed_height)):
        return None
    stored_width, stored_height = (frame_height, frame_width) if frame["rotated"] else (frame_width, frame_height)
    if not (0 <= x <= image.width - stored_width and 0 <= y <= image.height - stored_height):
        return None
    tile = crop_frame(image, (x, y, stored_width, stored_height))
    if frame["rotated"]:
        tile = tile.transpose(Image.Transpose.ROTATE_90)
    canvas = Image.new("RGBA", (width, height))
    canvas.paste(tile, (left, top))
    return fit_frame(canvas, size)


def fit_compact_sort_tab(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if tile.size != (264, 98) or size != (176, 88):
        return None
    # The CN release has two wide tabs. Keep its border and centered lettering
    # at full width, and compress the green space between them for the GL layout.
    canvas = Image.new("RGBA", (176, 98))
    strips = ((0, 24, 24), (24, 84, 16), (84, 180, 96), (180, 240, 16), (240, 264, 24))
    x = 0
    for left, right, width in strips:
        strip = tile.crop((left, 0, right, 98))
        if strip.width != width:
            strip = strip.resize((width, 98), Image.Resampling.LANCZOS)
        canvas.paste(strip, (x, 0))
        x += width
    return canvas.resize(size, Image.Resampling.LANCZOS)


def fit_ability_tab_label(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if tile.size not in {(104, 64), (105, 64)} or size not in {(98, 40), (98, 56)}:
        return None
    bounds = tile.getchannel("A").getbbox()
    if bounds is None:
        return None
    label = tile.crop(bounds)
    width, height = size
    label.thumbnail((width - 8, height - 4), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", size)
    canvas.paste(label, ((width - label.width) // 2, (height - label.height) // 2))
    return canvas


def fit_quest_frame(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if (tile.size, size) in {((130, 39), (102, 31)), ((130, 40), (102, 32))}:
        return tile.resize(size, Image.Resampling.LANCZOS)
    return fit_frame(tile, size)


def fit_mission_frame(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if (tile.size, size) in {((568, 96), (569, 96)), ((249, 32), (248, 32))}:
        return tile.resize(size, Image.Resampling.LANCZOS)
    return fit_frame(tile, size)


def fit_companion_tab(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if tile.size == (139, 63) and size == (139, 64):
        canvas = Image.new("RGBA", size)
        canvas.paste(tile)
        return canvas
    return fit_frame(tile, size)


def keep_home_equipment_badge(tile: Image.Image, original: Image.Image) -> Image.Image:
    # The offline client draws the changing count over this circle.
    box = (76, 18, 110, 52)
    badge = original.crop(box)
    mask = Image.new("L", badge.size)
    ImageDraw.Draw(mask).ellipse((0, 0, badge.width - 1, badge.height - 1), fill=255)
    tile.paste(badge, box[:2], mask)
    return tile


def fit_summon_balance(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if size == (212, 68) and tile.size in {(212, 69), (213, 69)}:
        return tile.resize(size, Image.Resampling.LANCZOS)
    return fit_frame(tile, size)


def fit_summon_ticket_info(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if size != (212, 42) or tile.size not in {(218, 38), (219, 38)}:
        return None
    result = Image.new("RGBA", size)
    result.paste(tile.crop((144, 0, 207, 38)), (141, 2))
    return result


def keep_summon_ticket_balance(tile: Image.Image, original: Image.Image) -> Image.Image:
    # The ticket icon differs and the counter is positioned by the GL layout.
    tile.paste(original.crop((0, 0, 141, 42)), (0, 0))
    return tile


def fit_compact_resistance_source(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    return tile if tile.size == (640, 232) and size == (640, 156) else None


def fit_limit_burst_proficiency(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if tile.size != (48, 18) or size != (100, 18):
        return None
    canvas = Image.new("RGBA", size)
    canvas.paste(tile)
    return canvas


def compact_unit_resistance(tile: Image.Image, original: Image.Image) -> Image.Image:
    # Keep the three dividers and overall height of the compact r39 frame.
    # Copy the two mainland captions at their original height.
    result = original.copy()
    for start, end, source_start in ((15, 78, 11), (79, 141, 115)):
        tile_height = end - start
        inset = 14
        top = tile.crop((0, source_start, 640, source_start + 1)).resize((640, inset), Image.Resampling.NEAREST)
        result.paste(top, (0, start))
        result.paste(tile.crop((0, source_start, 640, source_start + tile_height - inset)), (0, start + inset))
    return result


def fit_summon_box_tab(tile: Image.Image, size: tuple[int, int]) -> Image.Image | None:
    if size == (136, 64) and tile.width in (132, 133) and tile.height in (63, 64):
        return tile.resize(size, Image.Resampling.LANCZOS)
    return None


def keep_equipment_floor_rules(tile: Image.Image, original: Image.Image) -> Image.Image:
    # The lower mainland row has a breakthrough rate. Copy only the shared title and difficulty row.
    result = original.copy()
    result.paste(tile.crop((0, 0, tile.width, 145)))
    return result


def write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, atlas, frame_groups, *,
                      cn_atlas=None, aliases=None, fit=fit_frame, restore_source=False, compose=None):
    en_frames, en_image = read_atlas(en_cpk, atlas)
    cn_frames, cn_image = read_atlas(cn_cpk, cn_atlas or atlas)
    for names in frame_groups:
        pairs = []
        for key in names:
            cn_key = aliases[key] if aliases else key
            if key not in en_frames or cn_key not in cn_frames:
                break
            old = whole_frame(en_frames[key])
            if old is None:
                break
            cn_frame = cn_frames[cn_key]
            if restore_source:
                cn_tile = restore_source_frame(cn_image, cn_frame, old[2:])
            else:
                new = whole_frame(cn_frame)
                if new is None:
                    break
                cn_tile = fit(crop_frame(cn_image, new), old[2:])
            if cn_tile is None:
                break
            pairs.append((key, old, cn_tile))
        if len(pairs) != len(names):
            continue
        for key, old, cn_tile in pairs:
            original = crop_frame(en_image, old)
            if compose:
                cn_tile = compose(cn_tile, original)
            metadata[key] = {"rect": old, "atlas": en_image.size}
            bundle.writestr(f"en/{key}.rgba", premultiplied_rgba(original))
            bundle.writestr(f"cn/{key}.rgba", premultiplied_rgba(cn_tile))


def extract_tiles(cn_apk: Path, en_cpk: Path, output: Path, en_unit_cpk: Path | None = None,
                  en_prompt_cpk: Path | None = None, en_summon_cpk: Path | None = None, *,
                  en_early_tutorial_cpk: Path | None = None, en_tutorial_cpk: Path | None = None) -> None:
    with tempfile.TemporaryDirectory() as work, zipfile.ZipFile(cn_apk) as cn:
        cn_cpk = Path(work) / "resources.cpk"
        cn_cpk.write_bytes(cn.read("assets/cpk/zh/sd/resources/resources.cpk"))
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            metadata = {}
            for english, filename, lessons in (
                (en_early_tutorial_cpk, "tuto_tutorial.cpk", (EXPLORATION_TUTORIAL_PAGES,)),
                (en_tutorial_cpk, "tuto.cpk", TUTORIAL_PAGE_GROUPS),
            ):
                if english:
                    chinese = Path(work) / filename
                    chinese.write_bytes(cn.read(f"assets/cpk/zh/sd/tuto/{filename}"))
                    write_tutorial_pages(bundle, metadata, english, chinese, lessons)
            if en_summon_cpk:
                cn_summon = Path(work) / "gacha1.cpk"
                cn_summon.write_bytes(cn.read("assets/cpk/zh/sd/gacha/gacha1.cpk"))
                write_summon_buttons(bundle, metadata, en_summon_cpk, cn_summon)
            special_resource = "assets/cpk/zh/sd/resources/resources_special.cpk"
            if special_resource in cn.namelist() and "home_animation.ssbp" in list_cpk_filenames(en_cpk):
                cn_special = Path(work) / "resources_special.cpk"
                cn_special.write_bytes(cn.read(special_resource))
                write_vortex_title(bundle, metadata, en_cpk, cn_special)
            for atlas, bases in ATLAS_NAMES.items():
                frame_groups = [tuple(f"{base}{'_' if base.startswith('sort_tab_') else ''}{state}.png"
                                      for state in (1, 2)) for base in bases]
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, atlas, frame_groups)
            atlas_files = list_cpk_filenames(en_cpk)
            cn_atlas_files = list_cpk_filenames(cn_cpk)
            write_animation_patch(bundle, metadata, en_cpk, cn_cpk, "mission_animation",
                                  ("clear",), ((651, 238), (651, 238)), (1, 171, 509, 66))
            write_animation_patch(bundle, metadata, en_cpk, cn_cpk, "rankingbattle_animation",
                                  ("rb_anim_attackfirst", "rb_anim_attackpost"),
                                  ((807, 998), (1015, 703)), (493, 515, 200, 301))
            write_animation_patch(bundle, metadata, en_cpk, cn_cpk, "equipgrow_animation",
                                  ("newabilityget", "ability_rare2", "new"),
                                  ((1284, 500), (1284, 500)), (1, 1, 640, 486),
                                  texture_reference="../project/equipgrow_animation.png")
            if {"equipgrow.plist", "equipgrow.png"} <= atlas_files & cn_atlas_files:
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, "equipgrow", EQUIPMENT_ENHANCEMENT_LABELS)
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, "equipgrow",
                                  [("eg_nextfloor_frame.png",)], compose=keep_equipment_floor_rules)
            if {"shop.plist", "shop.png"} <= atlas_files & cn_atlas_files:
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, "shop",
                                  [(f"largebutton_label_inc_{label}capa.png",) for label in
                                   ("unit", "friend", "item", "material", "equip", "ability")],
                                  restore_source=True)
            if {"sort2.plist", "sort2.png"} <= atlas_files:
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, "sort2",
                                  [tuple(f"sort_tab_{tab}_s_{state}.png" for state in ("off", "on"))
                                   for tab in ("sort", "filter")], cn_atlas="sort_ext2",
                                  aliases=COMPACT_SORT_TABS, fit=fit_compact_sort_tab)
            if {"special.plist", "special.png"} <= atlas_files & cn_atlas_files:
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, "special",
                                  [*(tuple(f"spd_tab_{tab}{state}.png" for state in (1, 2))
                                     for tab in VORTEX_TABS), ("spd_new.png",)], restore_source=True)
            if {"achieve.plist", "achieve.png"} <= atlas_files & cn_atlas_files:
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, "achieve",
                                  [*(tuple(f"achieve_tab_{tab}_{state}.png" for state in (1, 2))
                                     for tab in AWARD_TABS),
                                   ("minibutton_label_achievedetail.png",),
                                   ("minibutton_label_medals.png",),
                                   ("minibutton_label_set.png",),
                                   ("minibutton_label_rewards.png",),
                                   ("middlebutton_label_getreward.png",),
                                   ("mogmeter_info.png", "mogmeter_num.png", "mogmeter_tap.png")],
                                  restore_source=True)
            if {"subquest.plist", "subquest.png"} <= atlas_files & cn_atlas_files:
                write_atlas_tiles(bundle, metadata, en_cpk, cn_cpk, "subquest",
                                  [*(tuple(f"sq_label_{name}{state}.png" for state in (1, 2))
                                     for name in ("quest", "episode")),
                                   ("sq_new.png",),
                                   ("minibutton_label_complete.png", "minibutton_label_current.png")],
                                  restore_source=True)
            if en_unit_cpk:
                cn_unit_cpk = Path(work) / "resources_tutorial.cpk"
                cn_unit_cpk.write_bytes(cn.read("assets/cpk/zh/sd/resources/resources_tutorial.cpk"))
                write_animation_patch(bundle, metadata, en_unit_cpk, cn_unit_cpk, "quest_result_animation",
                                      QUEST_RESULT_CELLS, ((1024, 512), (1022, 520)), (1, 1, 943, 510))
                write_animation_patch(bundle, metadata, en_unit_cpk, cn_unit_cpk, "battle_animation",
                                      ("boss_GRATS", "battle_com_auto_btn1", "boss_BOSSy", "boss_BATTLEy"),
                                      ((952, 765), (1024, 1024)), (1, 1, 880, 496))
                write_animation_patch(bundle, metadata, en_unit_cpk, cn_unit_cpk, "battle_animation",
                                      ("boss_BOSS", "boss_BATTLE"), ((1024, 1024), (1024, 1024)),
                                      (623, 1, 354, 377), texture="battle_animation_ext2.png")
                write_animation_patch(bundle, metadata, en_unit_cpk, cn_unit_cpk, "battle_animation",
                                      BATTLE_CHAIN_CELLS, ((470, 797), (999, 300)),
                                      (2, 2, 466, 736), texture="battle_chain_animation.png")
                write_animation_patch(bundle, metadata, en_unit_cpk, cn_unit_cpk, "quest_animation",
                                      ("quest_next", "quest_next_N", "quest_next_E", "quest_next_X", "quest_next_T"),
                                      ((410, 392), (392, 482)), (261, 249, 140, 142))
                unit_atlas_files = list_cpk_filenames(en_unit_cpk)
                if {"mypage_ext2.plist", "mypage_ext2.png"} <= unit_atlas_files & cn_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_cpk, "mypage_ext2",
                                      [tuple(f"mypage_{mode}{state}.png" for state in (1, 2, 3))
                                       for mode in ("craft", "expedition", "summon")], fit=fit_home_mode)
                if {"mypage_ext3.plist", "mypage_ext3.png"} <= unit_atlas_files & cn_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_cpk, "mypage_ext3",
                                      [("mypage_icon_dailyreward1.png", "mypage_icon_dailyreward2.png")])
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_cpk, "mypage_ext3",
                                      [tuple(f"mypage_colosseum{state}.png" for state in (1, 2, 3))],
                                      fit=fit_home_mode)
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_cpk, "mypage_ext3",
                                      [("mypage_icon_eg1.png", "mypage_icon_eg2.png")],
                                      compose=keep_home_equipment_badge)
                if {"gacha.plist", "gacha.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "gacha",
                                      [("minibutton_label_percentage.png",), *SUMMON_BALANCE_FRAMES],
                                      fit=fit_summon_balance)
                if {"gacha2.plist", "gacha2.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "gacha2",
                                      SUMMON_TICKET_INFO_FRAMES, fit=fit_summon_ticket_info,
                                      compose=keep_summon_ticket_balance)
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "gacha2",
                                      SUMMON_BOX_TABS, fit=fit_summon_box_tab)
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "unit_ext3",
                                  [*((f"unit_equip_category_{slot}.png",) for slot in EQUIPMENT_SLOTS),
                                   *UNIT_STAT_LABELS,
                                   *((label,) for label in UNIT_MENU_LABELS),
                                   *(tuple(f"unit_tab_{tab}_{state}.png" for state in (1, 2))
                                     for tab in UNIT_LIST_TABS),
                                   ("party_load_icon1.png", "party_load_icon2.png"),
                                   ("party_save_icon1.png", "party_save_icon2.png"),
                                   ("unit_partyload.png", "unit_partysave.png"),
                                   ("minibutton_label_load.png", "minibutton_label_save.png"),
                                   ("unit_chara_label_friend.png", "unit_chara_label_guest.png"),
                                   *((label,) for label in UNIT_PARTY_LABELS),
                                   ("unit_chara_label_lv.png",),
                                   *((label,) for label in UNIT_SKILL_SOURCE_LABELS),
                                   ("normal_party_icon1.png", "normal_party_icon2.png"),
                                   ("arena_party_icon1.png", "arena_party_icon2.png")])
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "unit_ext3",
                                  [("unit_skill_info.png",)], fit=fit_limit_burst_proficiency)
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "unit_ext3",
                                  [("unit_chara_label_have.png",),
                                   ("unit_multipleparty_infobutton_help1.png",
                                    "unit_multipleparty_infobutton_help2.png")],
                                  restore_source=True)
                if {"unit_ext2.plist", "unit_ext2.png"} <= unit_atlas_files and (
                    {"unit_zh.plist", "unit_zh.png"} <= cn_atlas_files
                ):
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_cpk, "unit_ext2",
                                      [("unit_chara_label_type.png",)], cn_atlas="unit_zh",
                                      restore_source=True)
                if {"unit.plist", "unit.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "unit", [("unit_resistbg.png",)])
                if {"unit3.plist", "unit3.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "unit3",
                                      [("unit_resistbg_s.png",)], cn_atlas="unit",
                                      aliases={"unit_resistbg_s.png": "unit_resistbg.png"},
                                      fit=fit_compact_resistance_source, compose=compact_unit_resistance)
                    for atlas, labels in ABILITY_TAB_LABELS.items():
                        groups = [tuple(f"unit_btn9_text_{name}_{state}.png" for state in (1, 2))
                                  for name in labels]
                        aliases = {f"unit_btn9_text_{name}_{state}.png": f"sort_label_{label}_s{state}.png"
                                   for name, label in labels.items() for state in (1, 2)}
                        write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_cpk, "unit3", groups,
                                          cn_atlas=atlas, aliases=aliases, fit=fit_ability_tab_label)
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "battle_ext2",
                                  [*BATTLE_MENU_LABELS,
                                   *((f"battle_com_{label}_btn1.png", f"battle_com_{label}_btn2.png")
                                     for label in BATTLE_LABELS)])
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "battle_wave",
                                  [(label,) for label in BATTLE_WAVE_LABELS], restore_source=True)
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "battle", BATTLE_UNIT_GAUGES)
                if {"rankingbattle.plist", "rankingbattle.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "rankingbattle", ARENA_LABELS)
                if {"summon_ext3.plist", "summon_ext3.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "summon_ext3",
                                      [(label,) for label in ESPER_CONTROLS])
                if {"quest2.plist", "quest2.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "quest2",
                                      [*(tuple(f"quest_tab_{tab}_{state}.png" for state in (1, 2))
                                         for tab in COMPANION_TABS),
                                       ("rule_icon1.png", "rule_icon2.png")], fit=fit_companion_tab)
                if {"create_ext2.plist", "create_ext2.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "create_ext2",
                                      [*((f"largebutton_label_create{kind}.png",) for kind in CRAFT_TYPES),
                                       ("middlebutton_label_create.png",),
                                       *(tuple(f"cre_label_{tab}_{state}.png" for state in (1, 2))
                                         for tab in CRAFT_TABS)], restore_source=True)
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "quest_ext3",
                                  [("escape_icon1.png", "escape_icon2.png"),
                                   ("battle_txt_turn.png",),
                                   ("battle_anitxt_damage.png",), ("battle_anitxt_chain.png",),
                                   ("battle_txt_1turndamage.png",),
                                   tuple(f"fellow_status_label_{stat}.png" for stat in COMPANION_STATS),
                                   *((label,) for label in QUEST_RESULT_LABELS),
                                   ("quest_tab_mission_1.png", "quest_tab_mission_2.png"),
                                   ("quest_mission_cleared.png", "quest_mission_achieving.png"),
                                   *(tuple(f"{name}_icon{state}.png" for state in (1, 2))
                                     for name in TOWN_MAP_ICONS),
                                   *WORLD_UI_LABELS,
                                   *RAID_UI_LABELS,
                                   *((f"quest_unavailable_{label}.png",) for label in QUEST_UNAVAILABLE_LABELS)],
                                  fit=fit_quest_frame)
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "event", EVENT_LABELS)
                if {"mission.plist", "mission.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "mission",
                                      [(key,) for key in MISSION_LABELS], fit=fit_mission_frame)
                if {"town.plist", "town.png"} <= unit_atlas_files:
                    write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "town",
                                      [*((f"middlebutton_label_{label}_town.png",) for label in TOWN_SHOP_LABELS),
                                       ("largebutton_label_buy_item.png", "largebutton_label_sell_item.png"),
                                       *((f"largebutton_label_sell_category_{name}.png",)
                                         for name in TOWN_SELL_CATEGORIES)])
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "dictionary",
                                  [(f"largebutton_label_dic_{label}.png",) for label in LIBRARY_LABELS])
                write_atlas_tiles(bundle, metadata, en_unit_cpk, cn_unit_cpk, "dictionary",
                                  [("dic_no_big.png", "dic_no_mini.png"),
                                   ("dic_totalkillnum.png",), ("middlebutton_label_sizereset.png",)],
                                  restore_source=True)
            if en_prompt_cpk:
                cn_prompt_cpk = Path(work) / "resources_pretutorial.cpk"
                cn_prompt_cpk.write_bytes(cn.read("assets/cpk/zh/sd/resources/resources_pretutorial.cpk"))
                write_animation_patch(bundle, metadata, en_prompt_cpk, cn_prompt_cpk, "title_animation",
                                      ("TOUCHSTART", "TS_white"), ((861, 1050), (861, 1050)),
                                      (51, 1, 523, 87))
                write_animation_patch(bundle, metadata, en_prompt_cpk, cn_prompt_cpk, "common_animation",
                                      ("loading", "cursor_tap", "cursor_tapb"), ((230, 262), (230, 262)),
                                      (49, 1, 162, 98))
                write_atlas_tiles(bundle, metadata, en_prompt_cpk, cn_prompt_cpk, "loading",
                                  [("loading_txt.png",)])
                write_atlas_tiles(bundle, metadata, en_prompt_cpk, cn_prompt_cpk, "common_ext2",
                                  [*((label,) for label in PROMPT_LABELS),
                                   ("rank.png",),
                                   ("minibutton_label_sortfilter.png", "minibutton_label_filtering.png"),
                                   ("minibutton_label_selectall.png", "minibutton_label_selectclear.png"),
                                   ("middlebutton_label_sell.png",), ("middlebutton_label_cancellation.png",),
                                   *(tuple(f"minibutton_label_select{mode}{suffix}.png" for mode in ("multi", "single"))
                                     for suffix in ("", "_s"))])
                if {"menu.plist", "menu.png"} <= list_cpk_filenames(en_prompt_cpk) & list_cpk_filenames(cn_prompt_cpk):
                    write_atlas_tiles(bundle, metadata, en_prompt_cpk, cn_prompt_cpk, "menu",
                                      [*((f"largebutton_label_{name}.png",) for name in PLAYER_INFO_BUTTONS),
                                       ("help_new.png",), ("minibutton_label_mail_getall.png",),
                                       ("mail_receipt.png", "mail_noreceipt.png"),
                                       ("mail_read.png", "mail_unread.png")],
                                      restore_source=True)
            if not metadata:
                raise ValueError("No compatible UI sprites")
            bundle.writestr("frames.json", json.dumps(metadata, sort_keys=True))
    print(f"Extracted {len(metadata)} matched UI sprites")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--en-cpk", type=Path, required=True)
    parser.add_argument("--en-unit-cpk", type=Path, help="r39 English Ver162_resources_tutorial.cpk for unit and battle UI")
    parser.add_argument("--en-prompt-cpk", type=Path, help="r39 English Ver112_resources_pretutorial.cpk for prompt labels")
    parser.add_argument("--en-summon-cpk", type=Path, help="r39 English Ver58_gacha1.cpk for summon buttons")
    parser.add_argument("--en-early-tutorial-cpk", type=Path, help="r39 English Ver22_tuto_tutorial.cpk")
    parser.add_argument("--en-tutorial-cpk", type=Path, help="r39 English Ver92_tuto.cpk")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    extract_tiles(args.cn_apk, args.en_cpk, args.output, args.en_unit_cpk, args.en_prompt_cpk, args.en_summon_cpk,
                  en_early_tutorial_cpk=args.en_early_tutorial_cpk, en_tutorial_cpk=args.en_tutorial_cpk)
