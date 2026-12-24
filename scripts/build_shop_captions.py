"""Add bilingual shop and summon UI controls to a verified unit caption bundle."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image, ImageDraw

from build_unit_captions import checked_tile, draw_caption, fill_band
from extract_sort_ui_zh_cn import premultiplied_rgba, read_atlas
from ffbe_cpk import extract_files_from_cpk
from prepare_shop_inputs import BUTTONS, STANDALONE


LABELS = Path(__file__).resolve().parents[1] / "locales/zh-CN/shop-captions.json"
ATLASES = {
    "Ver112_resources_pretutorial.cpk": ("common", "common2", "common3", "common_ext2"),
    "Ver162_resources_tutorial.cpk": ("gacha", "gacha2", "gacha3", "mypage_ext3"),
    "Ver202_resources.cpk": ("home", "shop", "bundle", "bundle_ext2"),
}


def plate(im, rect, fg, bg, bevel=0):
    """Draw the interior of a caption bar, leaving the tap target and currency strip intact."""
    x, y, right, bottom = rect
    if not (0 <= x < right <= im.width and 0 <= y < bottom <= im.height):
        raise ValueError("Invalid caption band")
    draw = ImageDraw.Draw(im)
    for i in range(bottom-y):
        t = i / max(1, bottom-y-1)
        color = tuple(round(c1 * (1-t) + c2 * t) for c1, c2 in zip(fg, bg))
        cut = max(0, bevel - min(i, bottom-y-1-i))
        draw.line((x + cut, y+i, right-1-cut, y+i), fill=color)


def exchange_title(im, text, style, font):
    """Only replace the two lettering bands. Keep the card and ticket artwork."""
    title, hint = text.split("｜")
    primary, lower = {
        "selectnv": ((188, 28, 473, 113), (20, 116, 535, 141)),
        "cardcoin": ((37, 32, 289, 114), (20, 114, 504, 140)),
        "cardpick": ((36, 33, 299, 113), (20, 115, 523, 141)),
        "rookie": ((77, 35, 561, 110), (83, 114, 556, 140)),
        "silver": ((160, 50, 487, 105), (154, 113, 498, 140)),
    }[style]
    x, y, right, bottom = primary
    plate(im, primary, (18, 43, 78), (6, 10, 35), 11)
    rim = [(x+12, y+1), (right-13, y+1), (right-2, y+12), (right-2, bottom-13),
           (right-13, bottom-2), (x+12, bottom-2), (x+1, bottom-13), (x+1, y+12)]
    ImageDraw.Draw(im).line(rim + rim[:1], fill="#e4bd73", width=2)
    draw_caption(im, (x+12, y+5, right-12, bottom-5), title, font, size=38, color="#ffe6a0", stroke=2)
    plate(im, (*lower[:3], 142), (9, 19, 44), (2, 10, 24), 2)
    ImageDraw.Draw(im).line((lower[0], 141, lower[2] - 1, 141), fill="#ba944f")
    return draw_caption(im, lower, hint, font, size=19, color="#fff3d9", stroke=1)


def price_button(im, key, text, style, font):
    """Keep the original frame and unmodified lower cost/icon area in both press states."""
    h = im.height
    w = im.width
    down = key.endswith("_2.png")
    if style == "held":
        plate(im, (32, 56, 88, 75), (0, 0, 0), (0, 0, 0))
        return draw_caption(im, (32, 55, 89, 75), text, font, size=16, stroke=0)
    if w == 204 and h == 96:
        rect = (16, 18, 188, 78 if style == "full" else 53)
        colors = ((210, 135, 13), (88, 41, 0))
        size, bevel = 28, 4
    elif w == 198 and h == 88:
        rect = (14, 15, 184, 49)
        colors = ((198, 133, 20), (83, 40, 0))
        size, bevel = 26, 4
    elif w == 304 and h in (136, 137):
        rect = (51, 37, 253, 99 if style == "full" else 76)
        size, bevel = 33, 6
        if "global_gacha_btn_exp" in key or "exchangeshop" in key or any(
                key.startswith(f"gacha_btn_r_ticket{i}_") for i in (10001, 10006, 10007)):
            colors = ((154, 49, 174), (71, 11, 96))
        elif "ticket100" in key:
            colors = ((218, 88, 28), (128, 12, 0))
        elif ("ex_ticket" in key or "ticket1" in key or "multi_ticket" in key) and "2nd" not in key:
            colors = ((15, 135, 201), (3, 38, 109))
        else:
            colors = ((202, 130, 18), (97, 46, 1))
    else:
        raise ValueError("Unsupported summon button size")
    if down:
        colors = tuple(tuple(v + (255-v)//4 for v in row) for row in colors)
    plate(im, rect, *colors, bevel)
    draw_caption(im, rect, text, font, size=size, stroke=2, outline="#241609")
    if style == "free":
        plate(im, (83, 55, 148, 76), (0, 0, 0), (0, 0, 0))
        draw_caption(im, (83, 54, 148, 76), "免费", font, size=18, stroke=0)
    return im


def render(key, original, text, style, font):
    w, h = original.size
    img = original.copy()
    whole = (0, 0, w, h)
    if style in ("top", "full", "free", "held"):
        return price_button(img, key, text, style, font)
    if style in ("selectnv", "cardcoin", "cardpick", "rookie", "silver"):
        return exchange_title(img, text, style, font)
    if style in ("plain", "red", "gold", "cyan", "visit", "early"):
        img = Image.new("RGBA", (w, h))
        if style == "visit":
            draw_caption(img, (0, 0, w, 40), text[:4], font, size=31, color="#e6ccfc", stroke=3)
            return draw_caption(img, (0, 40, w, h), text[4:], font, size=30, color="#e6ccfc", stroke=3)
        if style == "early":
            return draw_caption(img, whole, text, font, size=53, stroke=4, color="#ffe570", outline="#a34500")
        if style == "plain":
            return draw_caption(img, whole, text, font, size=23 if w < 160 else 29, stroke=0)
        color, outline = {"red": ("#ffffff", "#941420"), "gold": ("#fff29b", "#674100"),
                          "cyan": ("#e5f8ff", "#113661")}[style]
        return draw_caption(img, whole, text, font, size=26, stroke=2, color=color, outline=outline)
    if style in ("wide", "round"):
        if style == "wide":
            left = 98 if "unit_conversion" not in key else 100
            img.paste((0, 0, 0, 0), (left, 0, w, h))
            if "unit_conversion" in key:
                img.paste((0, 0, 0, 0), (91, 79, w, h))
            return draw_caption(img, (left, 6, w, h - 5), text, font, size=32, stroke=3, outline="#092d72")
        img.paste((0, 0, 0, 0), (0, 99, w, h))
        return draw_caption(img, (0, 100, w, h), text, font, size=24, stroke=2, outline="#092d72")
    if style == "info":
        plate(img, (8, 6, w-8, 34), (4, 15, 20), (6, 53, 64))
        if "info_" in key:
            plate(img, (151, 37, w-12, h-9), (2, 87, 124), (1, 42, 75), 2)
            draw_caption(img, (150, 34, w-11, h-6), "详情", font, size=17, stroke=1)
        return draw_caption(img, (7, 4, w-7, 34), text, font, size=21)
    if style == "exheading":
        fill_band(img, (171, 24, 470, 75))
        return draw_caption(img, (169, 23, 471, 76), text, font, size=44, outline="#664000", stroke=3)
    if style == "sold":
        plate(img, (143, 30, 481, 109), (12, 10, 10), (9, 6, 6))
        return draw_caption(img, (145, 22, 479, 116), text, font, size=56, color="#f18563", stroke=3)
    if style == "bundle":
        rect = (135, 83, 477, 110) if "30days" in key else (147, 82, 460, 111)
        plate(img, rect, (5, 14, 38), (2, 9, 28))
        return draw_caption(img, rect, text, font, size=25, color="#ffe373")
    if style == "claimed":
        plate(img, (15, 16, w-15, 44), (0, 13, 19), (0, 13, 19), 2)
        return draw_caption(img, (15, 14, w-15, 46), text, font, size=22)
    if style == "tab":
        pressed = key.endswith(("_on.png", "_1.png", "btn2.png"))
        if "unit_tab" in key:
            pressed = key.endswith("_2.png")
        if h == 64:
            inset = 13 if "unit_tab" not in key else 15
            rect = (inset, 14, w-inset, 56)
        elif h == 62:
            rect = (93, 13, w-93, h-13)
        else:
            rect = (7, 5, w-7, h-5)
        if h == 64:
            red = "unitprism" in key
            colors = ((145, 29, 36), (58, 4, 8)) if red else ((24, 132, 97), (0, 55, 43))
            if not pressed:
                colors = tuple(tuple(n//3 for n in v) for v in colors)
            plate(img, rect, *colors, 3)
        else:
            fill_band(img, rect)
        return draw_caption(img, rect, text, font, size=28 if h > 39 else 20, stroke=2 if h > 39 else 1)
    if style in ("commonIcon", "diamond", "homeIcon"):
        return icon(img, key, text, style, font)
    if style == "choose":
        fill_band(img, (137, 8, 486, 60))
        return draw_caption(img, (128, 5, w-128, h-4), text, font, size=37, stroke=3, outline="#003986")
    if style == "box":
        fill_band(img, (30, 14, 360, 41))
        fill_band(img, (50, 43, 133, 72))
        draw_caption(img, (50, 43, 133, 72), "奖池", font, size=22)
        return draw_caption(img, (23, 13, 344, 41), text, font, size=23)
    if style == "stamp":
        img.paste((0, 0, 0, 0), (9, 44, w-9, 78))
        return draw_caption(img, (11, 40, w-11, 81), text, font, size=24, color="#d03914")
    if style == "plate":
        left = 29 if w > 90 else 5
        plate(img, (left, 4, w-6, h-5), (2, 2, 4), (2, 2, 4))
        return draw_caption(img, (left, 4, w-5, h-4), text, font, size=16, stroke=0)
    if style == "ticketbg":
        plate(img, (16, 3, w-16, h-30), (4, 8, 18), (2, 6, 13))
        return draw_caption(img, (13, 0, w-13, 33), text, font, size=18, color="#ffe592")
    if style == "skip":
        fill_band(img, (127, 10, 269, 61))
        return draw_caption(img, (127, 8, 269, 64), text, font, size=30, stroke=0)
    if style == "world":
        plate(img, (98, 207, 243, 249), (15, 12, 13), (3, 4, 6), 4)
        return draw_caption(img, (91, 205, 251, 251), text, font, size=34, stroke=2)
    if style in ("winter", "classic"):
        winter = style == "winter"
        color = (6, 17, 33) if winter else (5, 4, 5)
        band = (85, 213, 259, 249) if winter else (64, 205, 280, 248)
        plate(img, band, color, color, 3)
        return draw_caption(img, band, text, font, size=29 if winter else 32, stroke=1)
    if style == "earlybanner":
        band = (163, 85, 437, 109)
        plate(img, band, (7, 20, 71), (2, 9, 37))
        return draw_caption(img, (163, 82, 437, 112), text, font, size=25, stroke=2, color="#ffe570")
    if style == "materials":
        band = {
            "material_shop_boosts.png": (51, 47, 304, 113),
            "material_shop_tickets.png": (44, 42, 308, 112),
            "material_shop_fragments.png": (34, 49, 306, 109),
            "material_shop_nv.png": (31, 53, 357, 100),
            "gil_shop.png": (226, 53, 478, 114),
        }[key]
        fill_band(img, band, vertical=True)
        x, y, right, bottom = band
        return draw_caption(img, (x, y-12, right, bottom+12), text, font, size=51, stroke=2,
                            color="#fff1ca", outline="#120d17")
    if style == "coinshop":
        if key == "excoinexchange.png":
            plate(img, (90, 43, 551, 110), (21, 56, 101), (1, 26, 49), 15)
            return draw_caption(img, (92, 43, 548, 111), text, font, size=45, stroke=3,
                                color="#ffde77", outline="#100b1f")
        daily = key.startswith("summoncoin")
        title, tagline = text.split("｜")
        title_band = (30, 45, 392, 112) if daily else (141, 32, 499, 101)
        lower_band = (20, 116, 394, 140) if daily else (132, 100, 508, 130)
        plate(img, title_band, (32, 42, 94), (10, 12, 35), 16)
        plate(img, lower_band, (10, 12, 35), (4, 6, 20), 4)
        draw_caption(img, title_band, title, font, size=43, color="#ffde77", stroke=2)
        return draw_caption(img, lower_band, tagline, font, size=19, stroke=1)
    if style == "homeSmall":
        plate(img, (0, 83, w, h), (11, 33, 70), (2, 13, 33))
        return draw_caption(img, (0, 82, w, h), text, font, size=23)
    if style == "homeLabel":
        top, bottom = text.split("｜")
        img = Image.new("RGBA", img.size)
        ImageDraw.Draw(img).rounded_rectangle((6, 5, w-7, h-10), 7, fill=(2, 10, 23, 116))
        draw_caption(img, (0, 4, w, 39), top, font, size=20, stroke=2, color="#82faff")
        return draw_caption(img, (0, h-53, w, h-4), bottom, font, size=25, stroke=2)
    if style == "tap":
        fill_band(img, (54, 91, 112, 112))
        return draw_caption(img, (47, 90, 117, 114), text, font, size=18)
    raise ValueError("Unsupported label style: " + style)


def icon(img, key, text, style, font):
    w, h = img.size
    pressed = key.endswith(("_on.png", "2.png", "4.png", "6.png"))
    if style == "homeIcon":
        # Different home icon families have the text across the middle, below
        # the image or in a second line. Keep an explicit band for each family.
        bands = (
            ("darkvisionsabyss", 47, 69), ("darkvisions", 40, 72),
            ("home_icon_limitedshop", 39, 70), ("home_icon_news", 46, 67),
            ("mail_gold", 86, 111), ("mail_off", 64, 88), ("mission_off", 65, 87),
            ("craft4", 58, 82), ("craft5", 55, 80), ("emblempass", 50, 86),
            ("expedition", 58, 84), ("explore", 54, 90),
            ("limitedshop1", 62, 89), ("limitedshop2", 62, 89), ("limitedshop", 41, 72),
            ("_menu", 31, 61), ("mission1", 30, 58), ("mission2", 30, 58),
            ("mission", 56, 79), ("_news", 53, 76), ("_pq", 38, 74),
            ("_raidorb", 28, 72), ("sino_eg", 46, 81), ("_tfa", 34, 81),
        )
        y1, y2 = next((top, bottom) for token, top, bottom in bands if token in key)
        margin = 16 if "mail_gold" in key else 3 if w < 107 else 12
        rect = (margin, y1, w-margin, y2)
        size = 18 if h > 82 else 15
    elif style == "diamond":
        rect = (3, 42 if "ratio" not in key else 40, w-3, h-11 if h > 75 else h-6)
        size = 16
    else:
        rect = (21, 52, 92, 79) if "_back-" in key else (26, 53, 86, 75)
        if "howtoplay" in key:
            rect = (23, 53, 91, 84)
        size = 21 if "_back-" in key else 16
    plate(img, rect, (34, 51, 78), (3, 8, 21), 4)
    rim = (106, 152, 195) if style != "homeIcon" else (162, 137, 95)
    for y in (rect[1], rect[3]-1):
        ImageDraw.Draw(img).line((rect[0]+4, y, rect[2]-5, y), fill=rim)
    color = "#fef2d4" if style != "homeIcon" else "#ffffff"
    if pressed and style == "diamond":
        color = "#baaa84"
    return draw_caption(img, rect, text, font, size=size, color=color, stroke=1, outline="#030614")


def originals(packs, inputs, labels):
    pending = set(labels)
    for pack, names in ATLASES.items():
        for atlas in names:
            if atlas not in labels:
                continue
            frames, image = read_atlas(packs / pack, atlas)
            pending.remove(atlas)
            for key, (text, style, expected) in labels[atlas].items():
                rect, tile = checked_tile(image, frames[key], expected)
                yield key, text, style, rect, image.size, tile
    for pack in BUTTONS:
        if pack not in labels:
            continue
        pending.remove(pack)
        files = extract_files_from_cpk(inputs / pack, set(labels[pack]))
        for key, (text, style, expected) in labels[pack].items():
            with Image.open(BytesIO(files[key])) as im:
                tile = im.convert("RGBA")
            if hashlib.sha256(tile.tobytes()).hexdigest()[:16] != expected:
                raise ValueError("Unexpected original control: " + key)
            yield key, text, style, (0, 0, *tile.size), tile.size, tile
    if "standalone" in labels:
        pending.remove("standalone")
        expected_names = {Path(item).name for group in STANDALONE.values() for item in group}
        if labels["standalone"].keys() != expected_names:
            raise ValueError("Unexpected standalone button set")
        for key, (text, style, expected) in labels["standalone"].items():
            with Image.open(inputs / key) as im:
                tile = im.convert("RGBA")
            if hashlib.sha256(tile.tobytes()).hexdigest()[:16] != expected:
                raise ValueError("Unexpected original UI image: " + key)
            yield key, text, style, (0, 0, *tile.size), tile.size, tile
    if pending:
        raise ValueError(f"Unknown shop atlas: {pending}")


def extend(base, packs, inputs, output, font):
    if base.resolve() == output.resolve():
        raise ValueError("Keep the input bundle intact")
    output.parent.mkdir(parents=True, exist_ok=True)
    labels = json.loads(LABELS.read_text("utf-8"))
    counts = Counter()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp) / "ui.zip"
        with ZipFile(base) as src, ZipFile(target, "w", ZIP_DEFLATED, compresslevel=3) as dst:
            meta = json.loads(src.read("frames.json"))
            for name in src.namelist():
                if name != "frames.json":
                    dst.writestr(name, src.read(name))
            for key, text, style, rect, size, original in originals(packs, inputs, labels):
                if key in meta:
                    raise ValueError("Duplicate frame: " + key)
                try:
                    cn = render(key, original, text, style, font)
                except ValueError as error:
                    raise ValueError(f"{key}: {error}") from error
                if cn.size != original.size or cn.tobytes() == original.tobytes():
                    raise ValueError("Invalid localization: " + key)
                meta[key] = {"atlas": size, "rect": rect, "scope": "shop"}
                counts[style] += 1
                for locale, tile in (("en", original), ("cn", cn)):
                    dst.writestr(f"{locale}/{key}.rgba", premultiplied_rgba(tile))
            dst.writestr("frames.json", json.dumps(meta, sort_keys=True))
        target.replace(output)
    return {"added": sum(counts.values()), "total": len(meta)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("base", "packs", "inputs", "output", "font"):
        parser.add_argument("--" + flag, type=Path, required=True)
    print(json.dumps(extend(**vars(parser.parse_args()))))
