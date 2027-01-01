"""Adapt reviewed Global controls to Simplified Chinese, preserving their English geometry."""
from __future__ import annotations

from PIL import Image, ImageColor, ImageDraw, ImageFilter

from build_unit_captions import draw_caption, fill_band
from build_shop_captions import plate


COLORS = {
    "white": "#ffffff", "gray": "#afbac7", "yellow": "#ffe862", "red": "#ff7188",
    "light": "#c9e2ff", "lilac": "#eaa3ff", "cyan": "#75ebff", "blue": "#88c6ff",
    "lime": "#a8ff36", "warn": "#ff4934",
}


def footer(original, reference, text, font, active):
    """The glowing overlay reuses the full 100px button, including its lettering."""
    if original.size != (100, 100) or reference.size != original.size:
        raise ValueError("Unexpected footer geometry")
    # The Global Chinese frames retain both ends of the artwork around
    # the narrower CJK glyphs, including the tip of the shop sign.
    tile = reference.copy()
    for y in range(63, 96):
        for x in range(23, 78):
            amount = min(1., (y - 61) / 4., (x - 22) / 5., (79 - x) / 5.)
            strength = max(0., 1. - ((x - 50) / 53.)**2 - ((y - 75) / 18.)**2)
            glow = (0, 116 + round(52 * strength), 255, round(238 * strength))
            color = glow if active else (0, 2, 6, round(193 * strength))
            original_color = tile.getpixel((x, y))
            pixel = tuple(round(a * (1 - amount) + b * amount) for a, b in zip(original_color, color))
            tile.putpixel((x, y), pixel)
    return draw_caption(tile, (17, 63, 83, 89), text, font, size=21, stroke=2,
                        outline="#005ab1" if active else "#000409")


def render_control(key, original, reference, role, text, font):
    """All labels and hand-selected regions are bound to both source pixel hashes."""
    w, h = original.size
    whole = (0, 0, w, h)
    if role == "keep":
        if original.size != reference.size:
            raise ValueError("Global control size changed: " + key)
        return reference
    if not text:
        raise ValueError("Missing control caption: " + key)
    if role == "footer":
        if not key.startswith("footer_btn_") or not key.endswith(("_off.png", "_on.png")):
            raise ValueError("Invalid footer key: " + key)
        return footer(original, reference, text, font, key.endswith("_on.png"))
    if role in COLORS:
        dest = Image.new("RGBA", original.size)
        lines = text.split("｜")
        margin = 1
        for i, line in enumerate(lines):
            rect = (margin, i*h//len(lines), w-margin, (i+1)*h//len(lines))
            draw_caption(dest, rect, line, font, size=min(34, h-2), stroke=1 if h <= 40 else 2,
                         color=COLORS[role], outline="#090e19")
        return dest
    dest = original.copy()
    area, size = whole, 26
    color, outline = "#ffffff", "#06132a"
    if role == "slb":
        dest = reference.copy()
        dest.paste((0, 0, 0, 0), (82, 0, 238, 24))
        area, size = (82, 0, 241, 25), 18
    elif role == "chain":
        # Retain the space the engine uses to animate the live multiplier.
        area, size = (7, 5, 143, 37), 20
        fill_band(dest, area, vertical=True)
    elif role == "inv":
        dest = reference.copy()
        area, size = (0, 12, 31, 32), 14
        plate(dest, area, (172, 103, 7), (87, 43, 1))
    elif role in ("tab", "area"):
        edge = 11 if role == "tab" else 32
        if key.startswith(("inform_category5", "battle_buff_list_headline_9")):
            area = (9 if w < 150 else 18, 4, w-(9 if w < 150 else 18), h-4)
            plate(dest, area, (127, 52, 18), (73, 20, 6), 5)
        else:
            area = (edge, 4, w-edge, h-4)
            fill_band(dest, area)
        size = 16 if role == "tab" else 20
    elif role == "charge":
        area, size, color = (12, 4, w-12, h-12), 16, "#99ff52"
        dest.paste((0, 0, 0, 255), area)
    elif role == "search":
        dest.paste((0, 0, 0, 0), (25, 0, w, h))
        area, size, color = (25, 0, w, h), 20, "#b3b9c5"
    elif role == "coin":
        area, size, color = (0, 0, 168, 30), 22, "#aff6fb"
        dest.paste((0, 0, 0, 0), area)
    elif role == "focus":
        area, size, color = (140, 2, w-140, 34), 23, "#ffe48a"
        dest.paste((0, 0, 0, 0), area)
    elif role == "band":
        area, size = (173, 3, w-50, h-3), 20
        fill_band(dest, area)
    elif role == "unlock":
        area, size = (10, 4, 140, 40), 20
        dest.paste("#040507", area)
    elif role in ("icon", "topicon"):
        top = int(h*.60)
        if key.startswith(("footer_btn_", "quest_iconButton", "raid_exchange_", "raidbox_", "unit_btn_")):
            top = int(h*.49)
        if key.startswith(("tfa_bonus_btn", "tfa_best_reward")):
            top = int(h*.42)
        if key.startswith(("mypage_icon_mail", "mypage_icon_menu")):
            top = int(h*.46)
        if key.startswith(("mypage_icon_newsanniv", "mypage_icon_unitvote")):
            top = int(h*.30)
        if role == "topicon":
            area = (0, 0, w, 29)
        else:
            area = (0, top, w, h)
        # Preserve the icon and give its caption a restrained dark outline.
        dest.paste((0, 0, 0, 0), area)
        shown = (3, top, w-3, min(h, top+33)) if role == "icon" else area
        if key.startswith(("mypage_icon_unitvote", "mypage_icon_newsanniv", "home_icon_voting")):
            dest = original.copy()
            shown = (8, h//2-15, w-8, h//2+16)
            plate(dest, shown, (70, 42, 14), (22, 11, 5), 4)
        if key.startswith("quest_iconButton_treasurebox_comp"):
            shown = (2, 41, w-2, 78)
            plate(dest, shown, (77, 43, 2), (29, 13, 0), 5)
        return draw_caption(dest, shown, text, font, size=min(23, (w-8)//max(1, len(text))),
                            color="#fff0c7", stroke=2, outline="#000309")
    elif role == "wide":
        area = (89, 0, w, h)
        dest.paste((0, 0, 0, 0), area)
        size = 29
    elif role in ("green", "small", "tabred"):
        if role == "green":
            area = (28, 15, w-28, h-7)
        elif role == "tabred":
            area = (32, 11, w-32, h-8)
        else:
            area = (31, 18, w-31, h-6)
        if role == "small":
            x0, y0, x1, y1 = dest.getchannel("A").getbbox()
            area = (x0+11, y0+9, x1-11, y1-5)
        if key.startswith("spd_tab_trial"):
            area = (32, 19, w-32, 58)
            plate(dest, area, *((183, 103, 48), (110, 44, 16)) if "2.png" in key
                  else ((85, 50, 8), (43, 16, 2)), 4)
        elif key.startswith("sort_tab_categoryfilter"):
            plate(dest, area, (25, 49, 44), (10, 20, 27), 5)
        else:
            fill_band(dest, area)
        size = 24 if w >= 200 else 20
    elif role == "finished":
        area = (40, 22, w-40, h-20)
        fill_band(dest, area)
        color, size = "#ffe9ac", 48
    elif role == "big":
        area = (19, h//2-2, w-19, h-5)
        if "halloffame" in key:
            area = (29, 27, w-29, 78)
        plate(dest, area, (67, 41, 20), (20, 6, 2), 7)
        size, color = 30, "#fff1ba"
    elif role == "withicon":
        area, size = (13, 13, 92, 38), 16
        plate(dest, area, (22, 53, 92), (5, 25, 53), 4)
    elif role == "world":
        area = (65, 14, w-65, h-14)
        plate(dest, area, (10, 40, 82), (3, 10, 22), 7)
        size = 30
    elif role in ("questcup", "double"):
        area = (16, 8, w-16, h-8) if role == "double" else (15, 18, w-15, h-18)
        plate(dest, area, (124, 18, 36), (56, 7, 12), 5)
        size, color = 20, "#fff4db"
    elif role == "left":
        area, size = (12, 4, 131, h-4), 21
        fill_band(dest, area)
        color = "#abedff"
    elif role == "selector":
        area, size = (95, 21, w-95, h-22), 33
        fill_band(dest, area)
    elif role == "detail":
        area, size = (25, 6, w-8, h-6), 17
        fill_band(dest, area)
    elif role == "depart":
        area, size = (48, 27, w-48, 70), 26
        fill_band(dest, area)
    elif role == "badge":
        area, size = (3, 2, w-3, h-2), 15
        plate(dest, area, (69, 52, 102), (22, 15, 44))
    elif role == "deck":
        area, size = (4, 2, w-4, h-2), 15
        plate(dest, area, (4, 127, 161), (6, 113, 158))
    elif role == "tier":
        area, size = (18, 20, w-18, 44), 17
        plate(dest, area, (75, 30, 12), (49, 20, 7), 3)
    elif role == "job":
        area, size, color = (6, 0, w//2, h), 19, "#ffd343"
        dest.paste((0, 0, 0, 255), area)
    elif role == "stripe":
        area, size = (16, 3, w-16, h-3), 21
        fill_band(dest, area)
    else:
        raise ValueError("Unsupported control style: " + role)
    return draw_caption(dest, area, text, font, size=size, stroke=1, color=color, outline=outline)


def ribbon(tile, box, text, font, size, color="#ffedba"):
    left, top, right, bottom = box
    plate(tile, box, (27, 37, 63), (6, 11, 26), 6)
    for y in (top+1, bottom-2):
        plate(tile, (left+8, y, right-8, y+1), (164, 135, 77), (164, 135, 77))
    draw_caption(tile, box, text, font, size=size, color=color, stroke=2, outline="#231509")


def title_band(tile, box, text, font, size, color="#ffdf82"):
    """Blend a soft shadow into the landscape and outline the gradient lettering."""
    left, top, right, bottom = box
    ink = Image.new("L", tile.size)
    ImageDraw.Draw(ink).rounded_rectangle((left, top, right-1, bottom-1), radius=6, fill=255)
    shadow = ink.filter(ImageFilter.GaussianBlur(8)).point(lambda a: min(255, a*2))
    backing = tile.filter(ImageFilter.GaussianBlur(20))
    backing = Image.blend(backing, Image.new("RGBA", tile.size, (7, 9, 22, 255)), .57)
    tile.paste(backing, (0, 0), shadow)
    label = Image.new("RGBA", tile.size)
    draw_caption(label, box, text, font, size=size, stroke=0)
    mask = label.getchannel("A")
    for diameter, stroke in ((11, "#07050d"), (7, "#eac289"), (5, "#351707")):
        tile.paste(stroke, (0, 0, *tile.size), mask.filter(ImageFilter.MaxFilter(diameter)))
    rgb = ImageColor.getrgb(color)
    grad = Image.new("RGB", (1, tile.height))
    for y in range(top, bottom):
        point = (y-top)/(bottom-top)
        light = (1-point*1.5) if point < .49 else (.12 + (point-.65)*1.25)
        grad.putpixel((0, y), tuple(min(255, int(c+(255-c)*light)) for c in rgb))
    tile.paste(grad.resize(tile.size), (0, 0), mask)


def mainland_label(original, spec, font, english=None):
    """Reletter the few Traditional captions present in the Mainland SD packs."""
    tile = original.copy()
    role, title, *args = spec
    if role == "ticket":
        # The Mainland client predates NV. Keep r54's ticket graphics, count
        # panel and availability of each rarity rather than using its old odds.
        if english is None or english.size != (560, 248):
            raise ValueError("Unexpected ticket panel")
        tile = english.copy()
        left, right = args
        ribbon(tile, (left, 16, right, 66), title, font, 25)
        return tile
    if role == "poster":
        if tile.size not in ((640, 240), (640, 117)):
            raise ValueError("Unexpected event poster")
        for x, y, end, bottom, kind, size, line in title:
            box = x, y, end, bottom
            if kind == "title":
                title_band(tile, box, line, font, size)
            elif kind == "caption":
                plate(tile, box, (20, 26, 41), (9, 9, 18), 4)
                draw_caption(tile, box, line, font, size=size, color="#fff1c4", stroke=1)
            elif kind == "heading":
                ribbon(tile, box, line, font, size)
            else:
                raise ValueError("Unknown poster caption style")
        return tile
    if role == "story" and tile.size == (128, 128):
        box = (11, 49, 117, 79)
        tile.paste(original.crop((11, 49, 117, 51)).resize((106, 30)), box)
        return draw_caption(tile, box, title, font, size=15, stroke=0, color="#202020")
    if role == "name" and tile.size == (248, 64):
        box = (134, 9, 248, 57)
        tile.paste((0, 0, 0, 0), box)
        return draw_caption(tile, box, title, font, size=23, stroke=2, color="#111826", outline="#edfaff")
    if role == "event" and tile.size == (640, 96):
        tile.paste((0, 0, 0, 0), (0, 0, *tile.size))
        return draw_caption(tile, (168, 12, 472, 84), title, font, size=48, stroke=3,
                            color="#ffe683", outline="#351a06")
    if tile.size != (640, 240):
        raise ValueError("Unexpected Mainland label geometry")
    if role == "chapter":
        title_band(tile, (178, 111, 462, 189), "－ " + title + " －", font, 50)
    elif role == "episode":
        head, band, note, color = args
        title_band(tile, band, title, font, 48, color)
        ribbon(tile, head, "剧情活动", font, 24)
        plate(tile, note, (23, 15, 32), (9, 8, 16), 3)
        draw_caption(tile, note, "活动限定装备与能力觉醒素材登场！", font, size=21, stroke=1)
    elif role == "chamber":
        ribbon(tile, (151, 37, 489, 82), "挑战接连出现的强敌！", font, 26)
        title_band(tile, (172, 84, 468, 160), title, font, 53, "#ff8156")
    elif role == "vortex":
        hint, y = args
        title_band(tile, (167, 57, 473, 128), title, font, 50)
        box = (179, y, 530, y+34)
        tile.paste(original.crop((520, y, 525, y+34)).resize((351, 34)), box)
        draw_caption(tile, box, hint, font, size=25, color="#36260a", stroke=0)
    else:
        raise ValueError("Unknown Mainland lettering: " + role)
    return tile


def area_banner(original, title, hint, box, lower, font):
    if original.size != (640, 240):
        raise ValueError("Unexpected category banner size")
    tile = original.copy()
    left, top, right, bottom = box
    plate(tile, box, (19, 32, 61), (7, 12, 29), 16)
    for y in (top + 2, bottom - 3):
        plate(tile, (left+16, y, right-16, y+1), (209, 171, 101), (209, 171, 101))
    draw_caption(tile, box, title, font, size=52, color="#ffedba", stroke=2, outline="#351a06")
    if hint:
        plate(tile, lower, (11, 20, 39), (4, 11, 29), 7)
        draw_caption(tile, lower, hint, font, size=22, color="#fff4df", stroke=1)
    return tile
