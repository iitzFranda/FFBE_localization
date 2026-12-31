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
from guide_insets import apply_insets, load_insets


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
    return original, tile


def unit_guides(packs, font, insets, *, inset_only=False):
    guides = json.loads(GUIDES.read_text(encoding="utf8"))
    for pack, pages in GUIDE_FILES.items():
        selected = [name for name in pages if not inset_only or name in insets]
        if not selected:
            continue
        files = extract_files_from_cpk(packs / pack, set(selected))
        for name in selected:
            if name not in guides or name not in files:
                raise ValueError(f"Duplicate or missing tutorial: {name}")
            try:
                original, tile = localize_guide(files[name], guides.pop(name), font)
                if name in insets:
                    tile = apply_insets(tile, insets.pop(name), font)
            except (KeyError, ValueError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
            yield name, original, tile
    if guides and not inset_only:
        raise ValueError(f"Unreferenced tutorials: {sorted(guides)}")


def write_guides(dst, metadata, packs, font):
    for name, original, tile in unit_guides(packs, font, load_insets()):
        if name in metadata:
            raise ValueError(f"Duplicate tutorial: {name}")
        metadata[name] = {"rect": (0, 0, *original.size), "atlas": original.size}
        for locale, image in (("en", original), ("cn", tile)):
            dst.writestr(f"{locale}/{name}.rgba", premultiplied_rgba(image))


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
