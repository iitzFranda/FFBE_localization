"""Render Chinese text for verified r54 unit and inventory labels, retaining the English frames."""
from __future__ import annotations

import argparse
from functools import lru_cache
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import zipfile

from PIL import Image, ImageDraw, ImageFont

from extract_sort_ui_zh_cn import crop_frame, premultiplied_rgba, read_atlas, whole_frame
from ffbe_cpk import extract_files_from_cpk, to_fullwidth_display


CAPTIONS = Path(__file__).resolve().parents[1] / "locales/zh-CN/unit-captions.json"
GUIDES = CAPTIONS.with_name("unit-guides.json")
GUIDE_FILES = {
    "Ver22_tuto_tutorial.cpk": tuple(f"tuto4000_{i}.png" for i in range(1, 6)),
    "Ver92_tuto.cpk": (
        "global_unittypes_tuto1000_1.png", "tuto4000_6.png", "tuto4000_7.png", "tuto37200_1.png",
        *(f"tuto35000_{i}.png" for i in range(1, 7)),
        "tuto37300_1.png", *(f"tuto5000_{i}.png" for i in range(1, 4)),
        *(f"tuto37400_{i}.png" for i in range(1, 4)),
        *(f"tuto{lesson}_{i}.png" for lesson, count in ((7000, 6), (32000, 3), (34000, 2), (36000, 3))
          for i in range(1, count + 1)),
    ),
    "Ver5_tuto2.cpk": (
        *(f"tuto35000_{i}.png" for i in range(7, 12)),
        *(f"tuto6600_{i}.png" for i in range(1, 5)), *(f"tuto37300_{i}.png" for i in range(2, 5)),
    ),
}
PACKS = {
    "Ver112_resources_pretutorial.cpk": ("common", "common3", "common_ext2"),
    "Ver162_resources_tutorial.cpk": ("create_ext2", "dictionary", "gacha2", "item", "unit2", "unit3", "unit_ext3"),
    "Ver202_resources.cpk": ("sort2", "sort_ext2", "sort_ext3", "sort_ext4"),
}


@lru_cache(maxsize=64)
def typeface(path: Path, size: int):
    font = ImageFont.truetype(str(path), size)
    try:
        axes = font.get_variation_axes()
    except OSError:  # Static CJK fonts already have a weight.
        axes = []
    if len(axes) == 1 and axes[0]["name"] == b"Weight":
        font.set_variation_by_axes([max(axes[0]["minimum"], min(650, axes[0]["maximum"]))])
    return font


def draw_caption(image, box, text, path, *, size=26, color="#ffffff", outline="#07162d", stroke=1):
    left, top, right, bottom = box
    if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
        raise ValueError(f"Caption outside tile: {text}")
    if not text or text != to_fullwidth_display(text):
        raise ValueError(f"Invalid display text: {text}")
    layer = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(layer)
    for pixels in range(min(size, bottom - top), 8, -1):
        font = typeface(path, pixels)
        x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
        if x1 - x0 <= right - left and y1 - y0 <= bottom - top:
            pos = ((left + right - x1 - x0) // 2, (top + bottom - y1 - y0) // 2)
            draw.text(pos, text, font=font, fill=color, stroke_width=stroke, stroke_fill=outline)
            image.alpha_composite(layer)
            return image
    raise ValueError(f"Caption does not fit: {text}")


def fill_band(image, box, *, vertical=False):
    """Fill only the original lettering between two clean edges of a gradient."""
    left, top, right, bottom = box
    if vertical:
        band = image.crop((left, top - 1, right, top))
        end = image.crop((left, bottom, right, bottom + 1))
        for y in range(top, bottom):
            image.paste(Image.blend(band, end, (y - top + 1) / (bottom - top + 1)), (left, y))
    else:
        band = image.crop((left - 1, top, left, bottom))
        end = image.crop((right, top, right + 1, bottom))
        for x in range(left, right):
            image.paste(Image.blend(band, end, (x - left + 1) / (right - left + 1)), (x, top))


def render(key, original, text, font):
    """Dimensions, content and layout of these controls are pinned to the local reference."""
    width, height = original.size
    box = (0, 0, width, height)
    layer = Image.new("RGBA", original.size)
    style = {}
    if key == "search_bar.png":
        layer = original.copy()
        box = (184, 1, 456, 26)
        fill_band(layer, box)
        style = dict(size=22)
    elif key.startswith("commonR_btnDiamondM_"):
        # The diamond and its caption are a single sprite, rendered at half size.
        layer = original.copy()
        shift = key.endswith("braveShift-off.png")
        box = (28, 49, 83, 77) if shift else (14, 57, 95, 76)
        fill_band(layer, box, vertical=not shift)
        style = dict(size=19, color="#fff4bf", outline="#191000", stroke=2)
        if shift:
            draw_caption(layer, (16, 44, 96, 64), text[:2], font, **style)
            box = (16, 64, 96, 84)
            text = text[2:]
    elif key == "unit_magic_lv.png":
        style = dict(size=14, color="#dae5fa", stroke=0)
    elif key.startswith(("gacha_btn_bs_", "gacha_btn_raritymax_info_")):
        # Unit details use the small summon previews, not the 112 px diamonds.
        pressed = key.endswith("_on.png")
        layer = original.copy()
        style = dict(size=15, color="#a7915d" if pressed else "#fff4bf", outline="#130b04", stroke=1)
        if key.startswith("gacha_btn_bs_"):
            fill_band(layer, (20, 35, 65, 63))
            draw_caption(layer, (20, 33, 65, 49), text[:2], font, **style)
            box, text = (20, 49, 65, 65), text[2:]
        else:
            box = (3, 42, 70, 58)
            fill_band(layer, box, vertical=True)
    elif key.startswith("unit_bs_button"):
        layer = original.copy()
        fill_band(layer, (32, 32, 79, 56))
        style = dict(size=13, stroke=1, outline="#231139")
        draw_caption(layer, (31, 30, 81, 44), text[:2], font, **style)
        box, text = (31, 44, 81, 58), text[2:]
    elif key.startswith("unit_raritystar_nv"):
        # Preserve the two render states, including their different baselines.
        dim = key.endswith("2.png")
        plus = "plus" in key
        box = (0, height - 26, width, height - 2)
        style = dict(size=26, stroke=1, color="#b5acbc" if dim else "#d7bbff" if plus else "#ffdb71",
                     outline="#221622" if dim else "#451e72" if plus else "#8d2137")
    elif key == "unit_leaderskillbg.png":
        layer = original.copy()
        box = (6, 14, 143, 40)
        fill_band(layer, box)
        style = dict(size=23, stroke=0)
    elif key.startswith("remove_"):
        layer = original.copy()
        box = (26, 48, 113, 80) if "mini" in key else (79, 48, 175, 80)
        fill_band(layer, box, vertical=True)
        if "mini" in key:
            fill_band(layer, (26, 48, 46, 80))
        style = dict(size=25, stroke=2, outline="#8294aa" if key.endswith("2.png") else "#112749")
    elif key.startswith("unit_tab_"):
        # Both states keep their glow, border and active area.
        layer = original.copy()
        selected = key.endswith("_2.png")
        box = (11, 13 if selected else 20, width - 11, 57 if selected else 60)
        fill_band(layer, box)
        style = dict(size=23, stroke=2, outline="#411325" if "latent" in key else "#042520")
    elif key.startswith("largebutton_slim_label_") or (key.startswith("largebutton_") and height == 104):
        # The icon and caption share one frame. The gutter is empty in both layouts.
        start = 80 if height == 72 else 100
        if original.crop((start - 1, 0, start, height)).getbbox():
            raise ValueError(f"Missing icon gutter: {key}")
        layer.paste(original.crop((0, 0, start, height)))
        box = (start, 0, width, height)
        style = dict(size=32, stroke=2, outline="#0a265a")
    elif key.startswith("sort_label_"):
        size = 33 if width >= 150 else 25
        style = (dict(size=size, outline="#0046e6", stroke=3 if width >= 150 else 2)
                 if key.endswith("2.png") else dict(size=size, color="#bdb9b9", stroke=0))
    elif key.startswith("largebutton_label_dic_"):
        style = dict(size=33, stroke=2, outline="#0a265a")
    elif key.startswith("unit_status_label_") or key.startswith("unit_rating_"):
        style = dict(size=21, color="#ff3761" if "_red" in key else "#dfebff", stroke=0)
    elif key.startswith(("unit_label_", "unit_chara_")):
        color = "#76eaff" if key.endswith("2.png") and "lv" not in key else "#fff361"
        if "_red" in key:
            color = "#ff3761"
        if key.endswith("_bonus.png"):
            # Keep the original indication of an increase without overlaying the old lettering.
            text += "↑"
        style = dict(size=22, color=color, outline="#000000")
    elif key.startswith(("minibutton", "miniButton")):
        style = dict(size=21, stroke=0)
    elif key.startswith("middlebutton"):
        style = dict(size=25, stroke=0)
    return draw_caption(layer, box, text, font, **style)


def checked_tile(image, frame, expected):
    rect = whole_frame(frame)
    if rect is None:
        raise ValueError("Rotated or trimmed caption")
    tile = crop_frame(image, rect)
    if hashlib.sha256(tile.tobytes()).hexdigest()[:16] != expected:
        raise ValueError("Original label has changed")
    return rect, tile


def guide_block(image, font, left, top, right, bottom, size, style, text):
    """Keep screenshots and diagram arrows outside each verified rectangle intact."""
    if not (0 < left < right < image.width and 0 < top < bottom < image.height):
        raise ValueError(f"Guide text outside page: {text}")
    box = left, top, right, bottom
    if style in {"heading", "footnote"}:
        y = (7 if top < 50 else 88) if style == "heading" else top - 1
        image.paste(image.crop((left, y, right, y + 1)).resize((right - left, bottom - top)), box)
        if style == "heading":
            right = image.width - left
    elif style in {"body", "label", "legend"}:
        fill_band(image, box, vertical=True)
    elif style in {"panel", "note"}:
        image.paste("#041d46" if style == "panel" else "#04102d", box)
    else:
        raise ValueError(f"Unknown guide style: {style}")
    color = "#45e3ff" if style == "label" else "#ffffff"
    lines = text.split("\n")
    row = (bottom - top) / len(lines)
    for i, line in enumerate(lines):
        area = (left, round(top + row * i), right, round(top + row * (i + 1)))
        if style == "legend":
            face = typeface(font, size)
            x, y, x1, y1 = ImageDraw.Draw(image).textbbox((0, 0), line, font=face)
            if x1 - x > right - left or y1 - y > row or to_fullwidth_display(line) != line:
                raise ValueError(f"Guide legend overflow: {line}")
            ImageDraw.Draw(image).text((left - x, (area[1] + area[3] - y - y1) // 2), line,
                                       fill=color, font=face)
        else:
            draw_caption(image, area, line, font, size=size, color=color, stroke=1)


def _luma(pixel):
    return 0.2126 * pixel[0] + 0.7152 * pixel[1] + 0.0722 * pixel[2]


def _dist(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def _median_color(samples):
    ordered = sorted(samples, key=lambda pixel: pixel[0] + pixel[1] + pixel[2])
    return ordered[len(ordered) // 2]


def _average_color(samples):
    count = len(samples)
    return tuple(sum(sample[i] for sample in samples) // count for i in range(4))


def sat(pixel):
    return max(pixel[:3]) - min(pixel[:3])


def is_gold(pixel):
    return (pixel[0] > 128 and pixel[1] > 78 and pixel[2] < 168
            and pixel[0] > pixel[2] + 32 and pixel[1] > pixel[2] + 4)


def is_gold_aa(pixel):
    return (pixel[0] > 72 and pixel[1] > 42 and pixel[2] < 176
            and pixel[0] > pixel[2] + 12 and pixel[1] + 8 >= pixel[2]
            and pixel[0] + 20 >= pixel[1] and sat(pixel) > 24)


def is_gold_remnant(pixel):
    return (pixel[0] > 48 and pixel[0] > pixel[2] + 14 and pixel[1] + 8 >= pixel[2]
            and pixel[0] + 12 >= pixel[1] and sat(pixel) > 16)


def is_cyan_glow(pixel):
    return pixel[1] > 210 and pixel[2] > 210 and pixel[1] > pixel[0] + 24 and pixel[2] > pixel[0] + 20


def is_blue_gloss(pixel):
    return pixel[2] > 150 and pixel[2] > pixel[0] + 40 and sat(pixel) > 80


def is_pale(pixel):
    return _luma(pixel) > 176 or min(pixel[:3]) > 168


def is_bonus_ink(pixel, far):
    """Green or cyan bonus numbers such as ATK+51 sit on dark equipment tiles."""
    if _luma(far) > 96:
        return False
    return (pixel[1] >= 90 and pixel[1] > pixel[0] + 26 and pixel[1] > pixel[2] + 6
            and sat(pixel) > 34)


def is_dark(pixel):
    return _luma(pixel) < 58 or max(pixel[:3]) < 72


def cover_label(image, box):
    """Erase diagram lettering while keeping icons, cards, frames and photo fill."""
    left, top, right, bottom = box
    left, top = max(0, left), max(0, top)
    right, bottom = min(image.width, right), min(image.height, bottom)
    if right - left < 2 or bottom - top < 2:
        return
    width, height = image.size
    source = image.copy()
    src = source.load()
    pixels = image.load()
    box_w, box_h = right - left, bottom - top

    def in_box(x, y):
        return left <= x < right and top <= y < bottom

    def in_image(x, y):
        return 0 <= x < width and 0 <= y < height

    def is_red_letter(pixel):
        return (pixel[0] >= 160 and pixel[1] <= 96 and pixel[2] <= 96
                and pixel[0] > pixel[1] + 70 and sat(pixel) > 70)

    def is_bright_gold(pixel):
        return is_gold(pixel) and _luma(pixel) >= 150 and sat(pixel) >= 100

    def is_green_ink(pixel):
        return (pixel[1] >= 90 and pixel[1] > pixel[0] + 26 and pixel[1] > pixel[2] + 6
                and sat(pixel) > 34)

    def touches_set(x, y, pool, radius=2):
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if (dx or dy) and (x + dx, y + dy) in pool:
                    return True
        return False

    def components(pool):
        seen = set()
        found = []
        for start in pool:
            if start in seen:
                continue
            stack = [start]
            seen.add(start)
            component = []
            while stack:
                cx, cy = stack.pop()
                component.append((cx, cy))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        xx, yy = cx + dx, cy + dy
                        if (xx, yy) in pool and (xx, yy) not in seen:
                            seen.add((xx, yy))
                            stack.append((xx, yy))
            found.append(component)
        return found

    def bounds(component):
        xs = [point[0] for point in component]
        ys = [point[1] for point in component]
        return min(xs), min(ys), max(xs), max(ys)

    pale = {(x, y) for y in range(top, bottom) for x in range(left, right)
            if is_pale(src[x, y]) and not is_cyan_glow(src[x, y])}
    dark = {(x, y) for y in range(top, bottom) for x in range(left, right) if is_dark(src[x, y])}
    gold = {(x, y) for y in range(top, bottom) for x in range(left, right)
            if is_bright_gold(src[x, y]) or (is_gold_aa(src[x, y]) and _luma(src[x, y]) >= 120)}
    red = {(x, y) for y in range(top, bottom) for x in range(left, right) if is_red_letter(src[x, y])}
    green = {(x, y) for y in range(top, bottom) for x in range(left, right) if is_green_ink(src[x, y])}
    glow = {(x, y) for y in range(top, bottom) for x in range(left, right) if is_cyan_glow(src[x, y])}

    letter_pale = {point for point in pale if touches_set(*point, dark, 2) and min(src[point[0], point[1]][:3]) >= 220}
    ground = [src[x, y] for y in range(top, bottom) for x in range(left, right)
              if (x, y) not in letter_pale and (x, y) not in gold and (x, y) not in red
              and (x, y) not in green and (x, y) not in glow]
    box_bg = _median_color(ground or [src[left, top]])
    pale_field = is_pale(box_bg) or _luma(box_bg) >= 150

    chrome = set(glow)
    marked = set()

    dark_icons = set()
    for component in components(dark):
        min_x, min_y, max_x, max_y = bounds(component)
        width_c = max_x - min_x + 1
        height_c = max_y - min_y + 1
        fill_ratio = len(component) / max(1, width_c * height_c)
        if (len(component) >= 80 and min(width_c, height_c) >= 16
                and width_c / max(1, height_c) < 2.4
                and fill_ratio >= 0.32
                and len(component) < (right - left) * (bottom - top) * 0.42
                and not (height_c >= box_h * 0.90 and width_c >= box_w * 0.15)):
            dark_icons.update(component)
    chrome.update(dark_icons)

    for component in components(pale):
        min_x, min_y, max_x, max_y = bounds(component)
        width_c = max_x - min_x + 1
        height_c = max_y - min_y + 1
        fill = _median_color([src[x, y] for x, y in component])
        members = set(component)
        neighbours = [src[x + dx, y + dy]
                      for x, y in component
                      for dy in range(-2, 3) for dx in range(-2, 3)
                      if in_box(x + dx, y + dy) and (x + dx, y + dy) not in members]
        near = _median_color(neighbours) if neighbours else fill
        contrast = _luma(fill) - _luma(near)
        outlined = sum(1 for point in component if touches_set(*point, dark, 2))
        outline_frac = outlined / max(1, len(component))
        fill_ratio = len(component) / max(1, width_c * height_c)
        inner_icon = sum(1 for y in range(min_y, max_y + 1) for x in range(min_x, max_x + 1)
                         if (x, y) in dark_icons)
        touches_border = (min_x <= left + 1 or max_x >= right - 2
                          or min_y <= top + 1 or max_y >= bottom - 2)
        bevel = height_c <= 3 and width_c >= max(12, int(box_w * 0.5)) and touches_border
        field = ((width_c >= box_w * 0.78 or height_c >= box_h * 0.82)
                 and outline_frac < 0.30 and contrast < 22)
        icon_rim = (fill_ratio < 0.48 and inner_icon >= max(40, len(component) // 2)
                    and min(width_c, height_c) >= 12)
        if is_bright_gold(fill) or is_gold(fill):
            continue
        if bevel or field or icon_rim or height_c > 56 or len(component) > 2400:
            chrome.update(component)
            continue
        pale_icon = (min(width_c, height_c) >= 16 and fill_ratio >= 0.42
                     and min(fill[:3]) < 220 and len(component) >= 120
                     and outline_frac < 0.35 and not is_gold(fill) and not is_bright_gold(fill))
        letter = (
            1 <= height_c <= 56
            and 6 <= len(component) <= 2400
            and width_c <= max(120, int(box_w * 0.98))
            and not pale_icon
            and (
                (outline_frac >= 0.22 and _luma(fill) >= _luma(box_bg) + 16
                    and (contrast >= 12 or _luma(fill) >= _luma(box_bg) + 28))
                or (_luma(fill) >= _luma(box_bg) + 36 and fill_ratio >= 0.35
                    and (pale_field or outline_frac >= 0.12 or len(component) <= 480 or height_c <= 10))
                or (contrast >= 36 and fill_ratio >= 0.45 and (pale_field or outline_frac >= 0.18))
            )
        )
        if letter:
            marked.update(component)
        elif pale_icon or len(component) >= 80 or (height_c >= 18 and width_c >= 16):
            chrome.update(component)

    for component in components(gold):
        min_x, min_y, max_x, max_y = bounds(component)
        width_c = max_x - min_x + 1
        height_c = max_y - min_y + 1
        fill = _median_color([src[x, y] for x, y in component])
        outlined = sum(1 for point in component if touches_set(*point, dark, 2))
        outline_frac = outlined / max(1, len(component))
        touches_border = (min_x <= left + 1 or max_x >= right - 2
                          or min_y <= top + 1 or max_y >= bottom - 2)
        chrome_bar = touches_border and height_c <= 7 and width_c >= max(12, int(box_w * 0.45))
        compact_icon = (min(width_c, height_c) >= 14 and width_c / max(1, height_c) < 1.7
                        and len(component) > 90 and outline_frac < 0.34
                        and _luma(fill) < 145 and not is_bright_gold(fill))
        if chrome_bar or compact_icon:
            chrome.update(component)
            continue
        if 1 <= height_c <= 56 and 6 <= len(component) <= 2200:
            marked.update(component)

    for component in components(red):
        min_x, min_y, max_x, max_y = bounds(component)
        width_c = max_x - min_x + 1
        height_c = max_y - min_y + 1
        fill_ratio = len(component) / max(1, width_c * height_c)
        badge = (min(width_c, height_c) >= 12 and fill_ratio >= 0.55
                 and width_c / max(1, height_c) < 1.45 and len(component) >= 80)
        if badge:
            chrome.update(component)
            continue
        if 1 <= height_c <= 40 and 4 <= len(component) <= 900:
            marked.update(component)

    gray = set()
    for y in range(top, bottom):
        for x in range(left, right):
            pixel = src[x, y]
            if (x, y) in chrome or (x, y) in marked or (x, y) in pale:
                continue
            if is_green_ink(pixel) and _luma(box_bg) <= 110:
                gray.add((x, y))
            elif (sat(pixel) <= 40 and 118 <= _luma(pixel) <= 210
                  and _luma(pixel) >= _luma(box_bg) + 22):
                gray.add((x, y))
    for component in components(gray):
        min_x, min_y, max_x, max_y = bounds(component)
        height_c = max_y - min_y + 1
        width_c = max_x - min_x + 1
        if 1 <= height_c <= 40 and 4 <= len(component) <= 1200 and width_c <= max(140, box_w):
            marked.update(component)

    marked -= chrome
    outline = set()
    for x, y in list(marked):
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                xx, yy = x + dx, y + dy
                if not in_box(xx, yy) or (xx, yy) in marked or (xx, yy) in chrome:
                    continue
                pixel = src[xx, yy]
                if ((xx, yy) in dark or is_bright_gold(pixel) or is_gold_aa(pixel)
                        or is_red_letter(pixel) or is_green_ink(pixel)):
                    outline.add((xx, yy))
                elif (is_pale(pixel) or (sat(pixel) <= 48 and _luma(pixel) >= _luma(box_bg) + 16)):
                    outline.add((xx, yy))
    marked |= outline
    marked -= chrome
    if pale_field:
        for component in components(dark):
            if not any(touches_set(*point, marked, 2) for point in component):
                continue
            if any(point in dark_icons or point in chrome for point in component):
                continue
            min_x, min_y, max_x, max_y = bounds(component)
            fill_ratio = len(component) / max(1, (max_x - min_x + 1) * (max_y - min_y + 1))
            if fill_ratio < 0.55 and len(component) < (right - left) * (bottom - top) * 0.38:
                marked.update(component)
        marked -= chrome

    def inpaint(points):
        blocked = set(points)
        filled = {}
        for x, y in points:
            chosen = None
            for radius in range(1, 24):
                samples = []
                for dy in range(-radius, radius + 1):
                    for dx in range(-radius, radius + 1):
                        if max(abs(dx), abs(dy)) != radius:
                            continue
                        xx, yy = x + dx, y + dy
                        if not in_box(xx, yy) or (xx, yy) in blocked or (xx, yy) in glow:
                            continue
                        sample = src[xx, yy]
                        if not pale_field and (
                                is_bright_gold(sample) or is_gold_aa(sample) or is_red_letter(sample)
                                or (is_pale(sample) and _luma(sample) >= _luma(box_bg) + 24)):
                            continue
                        samples.append(sample)
                if len(samples) >= 3:
                    mid = _median_color(samples)
                    close = [sample for sample in samples if _dist(sample, mid) <= 56]
                    chosen = _average_color(close or samples)
                    break
            if chosen is None:
                chosen = box_bg
            filled[x, y] = chosen if chosen[3] >= 200 else (*chosen[:3], 255)
        for (x, y), color in filled.items():
            pixels[x, y] = color

    inpaint(marked)

    leftover = set()
    after = image.load()
    for y in range(top, bottom):
        for x in range(left, right):
            if (x, y) in chrome or (x, y) in marked:
                continue
            pixel = after[x, y]
            near_mark = any((x + dx, y + dy) in marked
                            for dy in range(-2, 3) for dx in range(-2, 3))
            if not near_mark:
                continue
            if ((is_pale(pixel) and _luma(pixel) >= _luma(box_bg) + 20)
                    or is_bright_gold(pixel) or is_gold_aa(pixel) or is_red_letter(pixel)):
                leftover.add((x, y))
            elif (x, y) in dark and any((x + dx, y + dy) in marked
                                        for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                leftover.add((x, y))
    leftover -= chrome
    if leftover:
        inpaint(leftover)


def paint_diagrams(image, spec, font):
    """Cover leftover English labels that sit inside tutorial screenshots."""
    items = list((spec or {}).get("diagrams", ()))
    for item in items:
        if len(item) not in {6, 7}:
            raise ValueError("Invalid diagram label")
        left, top, right, bottom, size, text = item[:6]
        if not text or text != to_fullwidth_display(text):
            raise ValueError(f"Invalid diagram text: {text}")
        if not (0 <= left < right <= image.width and 168 < top < bottom < image.height):
            raise ValueError(f"Diagram label outside page: {text}")
        cover_label(image, (left, top, right, bottom))
    for item in items:
        left, top, right, bottom, size, text = item[:6]
        color = item[6] if len(item) == 7 else "#ffffff"
        lines = text.split("\n")
        row = (bottom - top) / len(lines)
        for index, line in enumerate(lines):
            area = (left, round(top + row * index), right, round(top + row * (index + 1)))
            draw_caption(image, area, line, font, size=size, color=color, stroke=1)
    return image


def localize_guide(source, spec, font):
    if hashlib.sha256(source).hexdigest()[:16] != spec["digest"]:
        raise ValueError("Tutorial has changed")
    with Image.open(BytesIO(source)) as image:
        if image.size != (640, 755):
            raise ValueError("Unexpected tutorial dimensions")
        original = image.convert("RGBA")
    tile = original.copy()
    # Some paragraphs wrap around the next diagram or page number.
    for left, top, right, bottom in spec.get("extra_clear", ()):
        if not (0 < left < right < tile.width and 168 < top < bottom < tile.height):
            raise ValueError("Invalid guide margin")
        strip = original.crop((left, top - 1, right, top))
        tile.paste(strip.resize((right - left, bottom - top)), (left, top))
    guide_block(tile, font, 205, 5, 435, 40, 27, "heading", spec["section"])
    guide_block(tile, font, 129, 86, 620, 166, 40, "heading", spec["title"])
    for block in spec["blocks"]:
        guide_block(tile, font, *block)
    paint_diagrams(tile, spec, font)
    tile.paste(original.crop((210, 693, 430, 732)), (210, 693))
    return original, tile


def write_guides(dst, metadata, packs, font):
    guides = json.loads(GUIDES.read_text(encoding="utf8"))
    for pack, pages in GUIDE_FILES.items():
        files = extract_files_from_cpk(packs / pack, set(pages))
        for name in pages:
            if name in metadata or name not in files:
                raise ValueError(f"Duplicate or missing tutorial: {name}")
            try:
                original, tile = localize_guide(files[name], guides.pop(name), font)
            except (KeyError, ValueError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
            metadata[name] = {"rect": (0, 0, *original.size), "atlas": original.size}
            for locale, image in (("en", original), ("cn", tile)):
                dst.writestr(f"{locale}/{name}.rgba", premultiplied_rgba(image))
    if guides:
        raise ValueError(f"Unreferenced tutorials: {sorted(guides)}")


def extend_bundle(base, packs, output, font):
    """Publish a complete local bundle only if all English captions match."""
    labels = json.loads(CAPTIONS.read_text(encoding="utf8"))
    if output.resolve() == base.resolve():
        raise ValueError("Keep the input sprite bundle intact")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp) / "captions.zip"
        with zipfile.ZipFile(base) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
            metadata = json.loads(src.read("frames.json"))
            initial = len(metadata)
            for member in src.namelist():
                if member != "frames.json":
                    dst.writestr(member, src.read(member))
            for pack, atlases in PACKS.items():
                for atlas in atlases:
                    frames, image = read_atlas(packs / pack, atlas)
                    for key, (text, expected) in labels.pop(atlas).items():
                        if key in metadata:
                            raise ValueError(f"Duplicate frame: {key}")
                        try:
                            rect, original = checked_tile(image, frames[key], expected)
                            localized = render(key, original, text, font)
                        except (ValueError, KeyError) as exc:
                            raise ValueError(f"{atlas}/{key}: {exc}") from exc
                        metadata[key] = {"rect": rect, "atlas": image.size}
                        for locale, tile in (("en", original), ("cn", localized)):
                            dst.writestr(f"{locale}/{key}.rgba", premultiplied_rgba(tile))
            if labels:
                raise ValueError(f"Unhandled atlases: {sorted(labels)}")
            write_guides(dst, metadata, packs, font)
            dst.writestr("frames.json", json.dumps(metadata, sort_keys=True))
        target.replace(output)
    return {"prior": initial, "added": len(metadata) - initial, "total": len(metadata)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("base", "packs", "output", "font"):
        parser.add_argument("--" + flag, type=Path, required=True)
    print(json.dumps(extend_bundle(**vars(parser.parse_args()))))
