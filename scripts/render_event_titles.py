"""Localize specific r54 Vortex titles while keeping the original frame and illustrations."""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image, ImageColor, ImageDraw, ImageFilter

from build_unit_captions import draw_caption, fill_band
from ffbe_cpk import _TocParser, decomp_crilayla


CATALOG = Path(__file__).resolve().parents[1] / "locales/zh-CN/r54-banners.json"
STYLES = {
    "velvet": ("#421d19", "#140d11", "#ecb252", "#ffd35f"),
    "azure": ("#173569", "#060d2d", "#8bd6ff", "#cee5ff"),
    "violet": ("#392452", "#0a1024", "#d094e2", "#fa9dfa"),
    "bronze": ("#54351a", "#150c07", "#ffd87c", "#ffdc8f"),
}


def ink(original, box, words, font, size, color, outline):
    left, top, right, bottom = box
    label = Image.new("RGBA", (right - left, bottom - top))
    draw_caption(label, (5, 3, label.width-5, label.height-3), words, font, size=size, stroke=0)
    mask = label.getchannel("A")
    layer = Image.new("RGBA", label.size)
    for diameter, edge in ((9, "#04010e"), (7, outline), (5, "#130c1d")):
        layer.paste(edge, (0, 0, *layer.size), mask.filter(ImageFilter.MaxFilter(diameter)))
    grad = Image.new("RGB", (1, label.height))
    cream = ImageColor.getrgb(color)
    for i in range(label.height):
        y = i/label.height
        white = max(.02, .96 - y*1.7) if y < .54 else min(.65, .02 + (y-.54)*1.4)
        grad.putpixel((0, i), tuple(round(c + white*(255-c)) for c in cream))
    layer.paste(grad.resize(layer.size), (0, 0), mask)
    original.alpha_composite(layer, (left, top))


def plaque(tile, box, kind, cut=9, trim=True):
    """An inset with a double hairline and bevels, clipped to one title region."""
    left, top, right, bottom = box
    width, height = right - left, bottom - top
    if min(left, top) < 0 or right > tile.width or bottom > tile.height or min(height, width) <= 2 * cut:
        raise ValueError("Vortex title plaque outside artwork")
    light, dark, rim, _ = [ImageColor.getrgb(s) for s in STYLES[kind]]
    backdrop = tile.crop(box).filter(ImageFilter.GaussianBlur(17)).convert("RGB")
    field = Image.new("RGB", (1, height))
    for y in range(height):
        t = y/height
        fraction = (.45 + t) if t < .5 else .15 + .28*(t-.5)
        field.putpixel((0, y), tuple(round(b+(a-b)*fraction) for a,b in zip(light, dark)))
    field = Image.blend(field.resize((width, height)), backdrop, .18)
    draw = ImageDraw.Draw(field)
    def edge(d):
        a, b, s = width - 1 - d, height - 1 - d, max(1, cut - int(.4*d))
        return [(d+s,d), (a-s,d), (a,d+s), (a,b-s), (a-s,b), (d+s,b), (d,b-s), (d,d+s)]
    mask = Image.new("L", (width, height))
    ImageDraw.Draw(mask).polygon(edge(0), 255)
    draw.polygon(edge(0), outline=(14, 10, 16))
    draw.polygon(edge(1), outline=tuple(round(.68*c) for c in rim))
    if trim:
        draw.polygon(edge(4), outline=tuple(round(.44*c) for c in rim))
        for y in (3, height-4):
            x = width//2
            draw.line((x-width//4,y,x+width//4,y), fill=rim)
            draw.polygon([(x-7,y),(x, y-3),(x+7,y),(x,y+3)],fill=rim)
            for d in (-14,14):
                draw.polygon([(x+d-2,y),(x+d,y-1),(x+d+2,y),(x+d,y+1)],fill=rim)
    tile.paste(field, (left, top), mask)


def title(tile, box, text, font, size, kind, *, cut=10):
    plaque(tile, box, kind, cut)
    left, top, right, bottom = box
    ink(tile, (left+8, top+5, right-8, bottom-5), text, font, size, STYLES[kind][3], STYLES[kind][2])


def badge(tile, box, text, font):
    # Interpolate between the two text-free strips in the original red tab.
    fill_band(tile, box)
    draw_caption(tile, box, text, font, size=26, stroke=2, outline="#3b0506", color="#fff6ed")


def subtitle(tile, box, text, font, size, kind="azure", color="#fff4d8"):
    plaque(tile, box, kind, 6, False)
    x, y, r, b = box
    draw_caption(tile, (x+8, y+2, r-8, b-2), text, font, size=size, color=color, stroke=1)


# Reviewed rectangles in the 640 px source art. Leave the brand marks,
# character illustrations, item icons and the edges of each red tab intact.
STANDARD = {
    "cryst": ((83, 70, 555, 144), (72, 165, 568, 207), "violet"),
    "forticite": ((162, 29, 478, 141), (53, 164, 591, 208), "azure"),
    "blue": ((156, 29, 486, 148), (108, 166, 534, 205), "azure"),
    "purge": ((346, 48, 599, 153), (224, 151, 601, 185), "azure"),
    "rush": ((254, 59, 607, 165), (154, 177, 548, 206), "violet"),
    "types": ((256, 48, 601, 147), (114, 148, 600, 190), "violet"),
    "trueboss": ((56, 45, 586, 124), (39, 172, 598, 202), "velvet"),
    "short": ((62, 59, 577, 142), (50, 154, 591, 199), "violet"),
}
CHRONICLES = {
    "boss7040": ((132, 72, 509, 162), (143, 178, 508, 209), (213, 33, 420, 69)),
    "boss7120": ((169, 73, 481, 170), (136, 172, 524, 209), (214, 31, 429, 67)),
    "boss7190": ((158, 66, 485, 169), (128, 171, 520, 207), (153, 28, 491, 65)),
    "boss7191": ((114, 77, 521, 163), (144, 177, 503, 208), (156, 35, 484, 73)),
    "boss7200": ((193, 71, 432, 178), (126, 178, 503, 211), (217, 32, 420, 70)),
    "boss7003": ((183, 60, 457, 162), (104, 162, 535, 212), (221, 30, 419, 61)),
    "rush7170": ((33, 82, 606, 146), (113, 144, 530, 204), (144, 34, 527, 80)),
    "rush7180": ((29, 79, 609, 154), (57, 165, 583, 207), (150, 34, 532, 79)),
}
WEAPONS = {
    "arms6511": ((177, 47, 485, 136), (157, 153, 495, 181), (146, 181, 515, 204)),
    "arms4653": ((132, 59, 507, 131), (170, 153, 482, 180), (99, 181, 537, 207)),
    "arms4662": ((142, 48, 497, 140), (150, 153, 497, 178), (156, 178, 493, 205)),
    "arms4672": ((147, 58, 507, 132), (120, 160, 513, 188), (57, 188, 573, 213)),
    "arms6532": ((146, 44, 504, 136), (111, 152, 532, 179), (120, 179, 526, 207)),
    "arms4671": ((126, 65, 524, 123), (149, 157, 498, 186), (144, 186, 539, 211)),
    "arms6542": ((138, 46, 532, 139), (149, 156, 506, 181), (120, 182, 537, 210)),
    "arms4682": ((160, 55, 506, 128), (105, 156, 535, 184), (154, 184, 499, 210)),
}


def bubble(tile, label, font):
    rect = (153, 154, 564, 185)
    fill_band(tile, rect, vertical=True)
    draw_caption(tile, rect, label, font, size=23, color="#382510", stroke=0)


def chronicle(tile, top, lower, font):
    # Only the captions above and below the original series logo are words.
    box = (222, 41, 418, 78)
    fill_band(tile, box, vertical=True)
    draw_caption(tile, box, top, font, size=27, color="#171724", stroke=0)
    for x in (231, 384):
        ImageDraw.Draw(tile).line((x, 59, x+24, 59), "#877861")
    if lower:
        slot = (250, 160, 390, 193)
        fill_band(tile, slot, vertical=True)
        draw_caption(tile, slot, lower, font, size=24, color="#171724", stroke=0)


def adapt_official(tile, kind, labels, font):
    if kind == "cn":
        return tile
    if kind == "wealth":
        title(tile, (175, 85, 465, 166), labels[0], font, 55, "bronze")
    elif kind == "vengeful":
        title(tile, (177, 54, 465, 142), labels[0], font, 51, "violet")
        box = (178, 157, 531, 189)
        fill_band(tile, box, vertical=True)
        draw_caption(tile, box, labels[1], font, size=22, color="#392308", stroke=0)
    else:
        raise ValueError("Unknown Mainland adaptation")
    return tile


def render(before, kind, labels, font):
    if before.mode != "RGBA" or before.width != 640 or before.height not in (232, 234, 235, 240):
        raise ValueError("Unexpected r54 event panel dimensions")
    tile = before.copy()
    if kind == "doll":
        group, heading, caption = labels
        badge(tile, (186, 8, 456, 38), group, font)
        title(tile, (37, 56, 362, 174), heading, font, 54, "velvet")
        subtitle(tile, (39, 181, 589, 216), caption, font, 24, "velvet")
    elif kind == "spider":
        group, heading, weak, reward, note = labels
        badge(tile, (176, 6, 463, 35), group, font)
        title(tile, (116, 64, 523, 139), heading, font, 48, "bronze")
        subtitle(tile, (23, 166, 122, 191), weak, font, 16, "azure", "#96ffea")
        plaque(tile, (134, 151, 503, 204), "velvet", 8, False)
        draw_caption(tile, (144, 153, 495, 177), reward, font, size=21, color="#fff1be")
        draw_caption(tile, (144, 177, 495, 201), note, font, size=21, color="#ffe591")
    elif kind == "summon":
        heading, first, second = labels
        title(tile, (154, 121, 486, 165), heading, font, 32, "bronze", cut=6)
        plaque(tile, (72, 171, 568, 212), "azure", 7, False)
        draw_caption(tile, (80, 173, 560, 192), first, font, size=17, color="#fff8dc")
        draw_caption(tile, (80, 192, 560, 210), second, font, size=16, color="#fff8dc")
    elif kind == "inherit":
        chapter, heading = labels
        plaque(tile, (49, 36, 410, 162), "azure", 13)
        draw_caption(tile, (70, 44, 388, 74), chapter, font, size=22, color="#bbedff")
        ink(tile, (62, 72, 397, 151), heading, font, 61, "#dbfaff", "#667fd2")
        for x in (112, 271):
            ImageDraw.Draw(tile).line((x, 58, x+75, 58), fill="#8ab2db")
    elif kind in STANDARD:
        main, note, theme = STANDARD[kind]
        title(tile, main, labels[0], font, 52, theme)
        subtitle(tile, note, labels[1], font, 21 if kind == "rush" else 24, theme)
    elif kind in CHRONICLES:
        head, note, upper = CHRONICLES[kind]
        subtitle(tile, upper, labels[0], font, 22, "azure", "#ffe092")
        title(tile, head, labels[1], font, 47, "violet" if kind in ("boss7003", "boss7040") else "bronze")
        subtitle(tile, note, labels[2], font, 21, "azure")
    elif kind in WEAPONS:
        head, notice, bonus = WEAPONS[kind]
        badge(tile, (175, 6, 464, 35), labels[0], font)
        title(tile, head, labels[1], font, 42, "bronze")
        subtitle(tile, notice, labels[2], font, 20, "bronze", "#ffe790")
        subtitle(tile, bonus, labels[3], font, 18, "azure")
    elif kind == "chapter":
        top = 64 if "后篇" in labels[0] else 80
        title(tile, (164, top, 486 if labels[0] != "第４章" else 465, 169), labels[0], font, 45, "azure")
        subtitle(tile, (222, 163 if top == 64 else 171, 419, 201), labels[1], font, 23, "azure")
    elif kind == "trial":
        title(tile, (109, 62, 530, 133), labels[0], font, 46, "violet" if "头目" in labels[0] else "bronze")
        bubble(tile, labels[1], font)
    elif kind == "vision":
        plaque(tile, (118, 76, 519, 183), "velvet", 10)
        ink(tile, (134, 80, 502, 143), labels[0], font, 55, "#eee2cf", "#d69a8d")
        draw_caption(tile, (136, 141, 501, 177), labels[1], font, size=23, color="#ffd8e6")
    elif kind == "vault":
        title(tile, (105, 77, 536, 179), labels[1], font, 53, "bronze")
        subtitle(tile, (161, 22, 475, 71), labels[0], font, 25, "velvet")
    elif kind == "chronicle":
        chronicle(tile, *labels, font)
    else:
        raise ValueError("Unknown event design: " + kind)
    return tile


def original_tile(source, member, key):
    prefix = "native/en/sd/area/"
    if not member:
        return source.read(prefix + key)
    if not re.fullmatch(r"Ver\d+_spdungeon\d+\.cpk", member):
        raise ValueError("Unsupported r54 area source")
    raw = source.read(prefix + member)
    toc = _TocParser(raw)
    rows = [v for v in toc.iter_rows() if v["FileName"][0] == key]
    if len(rows) != 1:
        raise ValueError("Missing or duplicate banner in " + member)
    start = toc.toc_idx + rows[0]["FileOffset"][0]
    return decomp_crilayla(raw[start:start + rows[0]["FileSize"][0]])


def event_tiles(bundle, inputs, font):
    specs = json.loads(CATALOG.read_text("utf8"))
    cn_data = (inputs / "cn/spdungeon1.cpk").read_bytes()
    cn = _TocParser(cn_data)
    names = {row["FileName"][0]: row for row in cn.iter_rows()}
    with ZipFile(bundle) as archive:
        for name, (pack, member, expected, kind, labels) in sorted(specs.items()):
            if (not re.fullmatch(r"[a-zA-Z0-9_-]+\.png", name)
                    or not re.fullmatch(r"r54/[a-zA-Z0-9_.-]+\.zip", pack)):
                raise ValueError("Invalid path in event specification")
            with archive.open(pack) as stream, ZipFile(stream) as source:
                raw = original_tile(source, member, name)
            with Image.open(BytesIO(raw)) as im:
                before = im.convert("RGBA")
            if hashlib.sha256(before.tobytes()).hexdigest()[:16] != expected:
                raise ValueError("Unexpected artwork for " + name)
            if kind in ("cn", "wealth", "vengeful"):
                key, expected_cn, *words = labels
                row = names[key]
                start = cn.toc_idx + row["FileOffset"][0]
                decoded = decomp_crilayla(cn_data[start:start + row["FileSize"][0]])
                with Image.open(BytesIO(decoded)) as img:
                    tile = img.convert("RGBA")
                if tile.size != before.size or hashlib.sha256(tile.tobytes()).hexdigest()[:16] != expected_cn:
                    raise ValueError("Unexpected Mainland artwork for " + name)
                after = adapt_official(tile, kind, words, font)
            else:
                after = render(before, kind, labels, font)
            yield name, before.size, (0, 0, *before.size), before, after
