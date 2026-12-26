"""Reuse independently verified Chinese UI frames without changing r54 layout or button states."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import io
from itertools import chain
import json
from pathlib import Path
import re
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw

from extract_sort_ui_zh_cn import fit_frame, premultiplied_rgba, read_atlas, whole_frame
from ffbe_cpk import extract_files_from_cpk, list_cpk_filenames, parse_plist_frame_rect


LOCALE = Path(__file__).resolve().parents[1] / "locales/zh-CN"
EN_PACKS = ("Ver112_resources_pretutorial.cpk", "Ver162_resources_tutorial.cpk", "Ver202_resources.cpk")


def digest(img):
    return hashlib.sha256(img.tobytes()).hexdigest()[:16]


def chinese_frame(atlas, frame):
    """Restore TexturePacker's clockwise rotation and transparent padding."""
    if "textureRect" in frame:
        rect = whole_frame(frame)
        if not rect:
            return None
        x, y, w, h = rect
        return atlas.crop((x, y, x+w, y+h))
    x, y, w, h = parse_plist_frame_rect(frame)
    rotated = frame["rotated"]
    left, top, cw, ch = parse_plist_frame_rect({"frame": frame["sourceColorRect"]})
    width, height = (int(v) for v in re.findall(r"-?\d+", frame["sourceSize"]))
    rw, rh = (h, w) if rotated else (w, h)
    if (cw, ch) != (w, h) or not (0 <= x < x+rw <= atlas.width and 0 <= y < y+rh <= atlas.height
                                   and 0 <= left < left+w <= width <= 4096 and 0 <= top < top+h <= height <= 4096):
        return None
    tile = atlas.crop((x, y, x+rw, y+rh))
    if rotated:
        tile = tile.transpose(Image.Transpose.ROTATE_90)
    if tile.size == (width, height):
        return tile
    full = Image.new("RGBA", (width, height))
    full.paste(tile, (left, top))
    return full

def match_pixels(key, en, cn, expected):
    if [digest(en), digest(cn)] != expected:
        raise ValueError("Unreviewed original art: " + key)
    if cn.size == en.size:
        return cn
    if key.startswith("battle_buff_") and en.size == (176, 64) and cn.size == (212, 64):
        # Preserve both end caps and the label at native resolution.
        dest = Image.new("RGBA", en.size)
        dest.paste(cn.crop((0, 0, 24, 64)))
        dest.paste(cn.crop((42, 0, 170, 64)), (24, 0))
        dest.paste(cn.crop((188, 0, 212, 64)), (152, 0))
        return dest
    fitted = fit_frame(cn, en.size)
    if fitted is not None:
        return fitted
    # Only reviewed differences reach this point. Keep the target canvas
    # and align the translated artwork to its centre rather than stretching.
    dest = Image.new("RGBA", en.size)
    cn = cn.copy()
    cn.thumbnail(en.size, Image.Resampling.LANCZOS)
    dest.paste(cn, ((en.width - cn.width)//2, (en.height - cn.height)//2))
    return dest


def atlas_sources(directory, names):
    result = {}
    for file in names:
        pack = directory / file
        for name in list_cpk_filenames(pack):
            if name.endswith(".plist"):
                stem = name[:-6]
                if stem in result:
                    raise ValueError("Ambiguous original atlas: " + stem)
                result[stem] = pack
    return result


def guide_overlay(original, translated, spec, font):
    """Keep r54's page number, localize the instructional text around the diagrams."""
    from build_unit_captions import guide_block, paint_diagrams
    if original.size != (640, 755) or translated.size != original.size:
        raise ValueError("Unexpected help page geometry")
    tile = translated.copy()
    if spec:
        guide_block(tile, font, 205, 5, 435, 40, 27, "heading", spec["section"])
        guide_block(tile, font, 111, 86, 620, 166, 39, "heading", spec["title"])
        for x, y, end, bottom, size, role, text in spec["blocks"]:
            if role == "prose":
                # A single clean strip avoids bleeding neighbouring arrows,
                # button text or page numbers into the replacement paragraph.
                if not (0 < x < end < 640 and 168 < y < bottom <= 696):
                    raise ValueError("Invalid paragraph rectangle")
                from build_unit_captions import draw_caption
                strip = original.crop((0, 175, 640, 176))
                strip.paste(strip.crop((546, 0, 640, 1)).transpose(Image.Transpose.FLIP_LEFT_RIGHT), (0, 0))
                tile.paste(strip.crop((x, 0, end, 1)).resize((end-x, bottom-y)), (x, y))
                lines = text.split("\n")
                for index, line in enumerate(lines):
                    y0 = y + (bottom-y)*index//len(lines)
                    y1 = y + (bottom-y)*(index+1)//len(lines)
                    draw_caption(tile, (x, y0, end, y1), line, font, size=size)
            else:
                guide_block(tile, font, x, y, end, bottom, size, role, text)
        paint_diagrams(tile, spec, font)
    tile.paste(original.crop((210, 693, 430, 732)), (210, 693))
    return tile


def official_art(packs, inputs, frames, standalone, font):
    from prepare_official_inputs import ENGLISH_PACKS, RESOURCE_PACKS
    from render_global_controls import mainland_label

    english = atlas_sources(packs, EN_PACKS)
    chinese = atlas_sources(inputs / "cn", RESOURCE_PACKS)
    groups = defaultdict(list)
    for key, (atlas, en_hash, cn_hash) in frames.items():
        groups[atlas].append((key, [en_hash, cn_hash]))
    for atlas, selected in sorted(groups.items()):
        first, before = read_atlas(english[atlas], atlas)
        second, after = read_atlas(chinese[atlas], atlas)
        for key, expected in sorted(selected):
            rect = whole_frame(first[key])
            target = chinese_frame(after, second[key])
            if not rect or target is None:
                raise ValueError("Unsupported UI geometry: " + key)
            x, y, w, h = rect
            original = before.crop((x, y, x+w, y+h))
            yield key, before.size, rect, original, match_pixels(key, original, target, expected)
    groups.clear()
    guides = json.loads((LOCALE / "official-guides.json").read_text("utf8"))
    labels = json.loads((LOCALE / "official-labels.json").read_text("utf8"))
    for key, (pack, en_hash, cn_hash) in standalone.items():
        groups[pack].append((key, [en_hash, cn_hash]))
    allowed = {Path(name).name for name in ENGLISH_PACKS} | {"Ver22_tuto_tutorial.cpk", "Ver92_tuto.cpk"}
    for pack, selected in sorted(groups.items()):
        if pack not in allowed:
            raise ValueError("Unknown r54 image pack: " + pack)
        source = packs / pack if "_tuto" in pack and pack.startswith(("Ver22_", "Ver92_")) else inputs / "en" / pack
        targets = {k for k, _ in selected}
        left = extract_files_from_cpk(source, targets)
        right = extract_files_from_cpk(inputs / "cn" / pack.split("_", 1)[1], targets)
        for key, expected in sorted(selected):
            original = Image.open(io.BytesIO(left[key])).convert("RGBA")
            replacement = Image.open(io.BytesIO(right[key])).convert("RGBA")
            after = match_pixels(key, original, replacement, expected)
            if ("tuto" in key and original.size == (640, 755)
                    and key not in {"tuto_clear_1st.png", "tuto_episode_01.png"}):
                after = guide_overlay(original, after, guides.pop(key, None), font)
            elif key in labels:
                after = mainland_label(after, labels.pop(key), font, original)
            yield key, original.size, (0, 0, *original.size), original, after
    if guides or labels:
        raise ValueError("Missing official images: " + ", ".join(guides.keys() | labels.keys()))


def global_art(packs, inputs, controls, areas, font):
    from prepare_official_inputs import GL_RESOURCES
    from render_global_controls import area_banner, render_control

    english = atlas_sources(packs, EN_PACKS)
    reference = atlas_sources(inputs / "zh-art", GL_RESOURCES)
    groups = defaultdict(list)
    for key, (atlas, en_hash, zh_hash, role, text) in controls.items():
        groups[atlas].append((key, en_hash, zh_hash, role, text))
    for atlas, selected in sorted(groups.items()):
        left, original = read_atlas(english[atlas], atlas)
        right, chinese = read_atlas(reference[atlas], atlas)
        for key, en_hash, zh_hash, role, text in sorted(selected):
            rect = whole_frame(left[key])
            ref = chinese_frame(chinese, right[key])
            if not rect or ref is None:
                raise ValueError("Unsupported Global atlas geometry: " + key)
            x, y, w, h = rect
            before = original.crop((x, y, x+w, y+h))
            if digest(before) != en_hash or digest(ref) != zh_hash:
                raise ValueError("Review changed Global label: " + key)
            after = render_control(key, before, ref, role, text, font)
            yield key, original.size, rect, before, after
    for key, (en_hash, title, hint, band, lower) in sorted(areas.items()):
        if not re.fullmatch(r"[a-z0-9_-]+\.png", key):
            raise ValueError("Invalid area filename")
        with Image.open(inputs / "en" / key) as img:
            before = img.convert("RGBA")
        if digest(before) != en_hash:
            raise ValueError("Review changed category artwork: " + key)
        after = area_banner(before, title, hint, band, lower, font)
        if key == "jp_event_777_en.png":
            from render_global_controls import ribbon
            ribbon(after, (43, 28, 608, 63), "国际版一周年纪念共斗", font, 23)
        yield key, before.size, (0, 0, *before.size), before, after


def adapted_help(packs, specs, font):
    """Adapt lessons that have different page counts, diagrams or rewards in r54."""
    grouped = defaultdict(list)
    for name, spec in specs.items():
        grouped[spec["pack"]].append(name)
    for pack, names in sorted(grouped.items()):
        if pack not in ("Ver22_tuto_tutorial.cpk", "Ver92_tuto.cpk", "Ver5_tuto2.cpk"):
            raise ValueError("Invalid help pack: " + pack)
        data = extract_files_from_cpk(packs / pack, set(names))
        for name in sorted(names):
            spec = specs[name]
            if hashlib.sha256(data[name]).hexdigest()[:16] != spec["digest"]:
                raise ValueError("Review changed r54 tutorial layout: " + name)
            with Image.open(io.BytesIO(data[name])) as img:
                if img.size != (640, 755):
                    raise ValueError("Unsupported help page geometry: " + name)
                original = img.convert("RGBA")
            before = original.copy()
            for x, y, x1, y1, row in spec.get("clean", ()):
                if not (0 <= x < x1 <= 640 and 0 <= y < y1 <= 695 and 0 <= row < 755):
                    raise ValueError("Invalid help band: " + name)
                band = original.crop((x, row, x1, row+1))
                before.paste(band.resize((x1-x, y1-y)), (x, y))
            after = guide_overlay(original, before, spec, font)
            yield name, original.size, (0, 0, *original.size), original, after


POPUP_BANNER = {
    "pack": "Ver92_tuto.cpk",
    "digest": "aa463cd939edadfc",
    "diagrams": [
        [68, 600, 562, 650, 28, "联动活动", "#ffe27a"],
        [168, 664, 476, 730, 24, "即将推出……"],
    ],
}


def localize_popup(packs, font):
    """Keep the celebrity portrait and signature, translate the event lines."""
    raw = extract_files_from_cpk(packs / POPUP_BANNER["pack"], {"popup_banner.png"})["popup_banner.png"]
    if hashlib.sha256(raw).hexdigest()[:16] != POPUP_BANNER["digest"]:
        raise ValueError("Review changed collaboration banner")
    with Image.open(io.BytesIO(raw)) as image:
        if image.size != (640, 755):
            raise ValueError("Unexpected collaboration banner geometry")
        original = image.convert("RGBA")
    after = paint_popup_banner(original, font)
    yield "popup_banner.png", original.size, (0, 0, *original.size), original, after


def paint_popup_banner(original, font):
    """Translate the collaboration lines and hide leftover Coming Soon silhouettes."""
    from build_unit_captions import draw_caption, paint_diagrams

    after = paint_diagrams(original.copy(), POPUP_BANNER, font)
    # Photo inpaint leaves Coming Soon silhouettes; a dark plate matches the original shadow.
    plate = Image.new("RGBA", after.size, (0, 0, 0, 0))
    ImageDraw.Draw(plate).rounded_rectangle((176, 668, 468, 712), radius=10, fill=(8, 8, 10, 220))
    after = Image.alpha_composite(after, plate)
    left, top, right, bottom, size, text = POPUP_BANNER["diagrams"][1][:6]
    return draw_caption(after, (left, top, right, bottom), text, font, size=size, color="#ffffff", stroke=1)


def reflow_exploration(raw, font):
    """Keep the original blue emphasis without orphaning a closing quote on line two."""
    from build_unit_captions import draw_caption

    if hashlib.sha256(raw).hexdigest() != "540026c2088ac9a80a6b65efc7b93df28cb5b0bcd8207b71bc39d200013254b0":
        raise ValueError("Review the exploration help image")
    tile = Image.frombytes("RGBA", (640, 755), raw)
    # Only the opaque caption band can be drawn on the already premultiplied pixels.
    tile.paste(tile.crop((52, 204, 590, 205)).resize((538, 34)), (52, 207))
    left = tile.crop((57, 241, 58, 269))
    right = tile.crop((99, 241, 100, 269))
    for x in range(58, 99):
        tile.paste(Image.blend(left, right, (x-57)/42), (x, 241))
    draw_caption(tile, (69, 203, 443, 262), "通关野外副本后，就会解锁对应的", font, size=26)
    draw_caption(tile, (439, 203, 590, 262), "「探索地图」", font, size=25, color="#0edaff")
    return tile.tobytes()


def extend(base, packs, inputs, output, font):
    if base.resolve() == output.resolve():
        raise ValueError("Keep the previous artwork bundle intact")
    frames = json.loads((LOCALE / "official-frames.json").read_text("utf8"))
    singles = json.loads((LOCALE / "official-images.json").read_text("utf8"))
    controls = json.loads((LOCALE / "global-controls.json").read_text("utf8"))
    areas = json.loads((LOCALE / "official-areas.json").read_text("utf8"))
    extra = json.loads((LOCALE / "adapted-guides.json").read_text("utf8"))
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        pending = Path(temp) / "all.zip"
        with ZipFile(base) as src, ZipFile(pending, "w", ZIP_DEFLATED, compresslevel=3) as dst:
            metadata = json.loads(src.read("frames.json"))
            for name in src.namelist():
                if name != "frames.json":
                    raw = src.read(name)
                    if name == "cn/tuto9000_1.png.rgba":
                        raw = reflow_exploration(raw, font)
                    dst.writestr(name, raw)
            for name, size, rect, original, translated in chain(
                    official_art(packs, inputs, frames, singles, font), global_art(packs, inputs, controls, areas, font),
                    adapted_help(packs, extra, font), localize_popup(packs, font)):
                if name in metadata or not re.fullmatch(r"[A-Za-z0-9_.+-]+\.png", name):
                    raise ValueError("Duplicate or invalid UI control: " + name)
                if original.size != translated.size or original.tobytes() == translated.tobytes():
                    raise ValueError("Invalid Chinese replacement: " + name)
                metadata[name] = {"scope": "official", "atlas": size, "rect": rect}
                for lang, tile in (("en", original), ("cn", translated)):
                    dst.writestr(f"{lang}/{name}.rgba", premultiplied_rgba(tile))
            dst.writestr("frames.json", json.dumps(metadata, sort_keys=True))
        pending.replace(output)
    verified = {name: row for name, row in metadata.items() if row.get("scope") == "official"}
    signature = hashlib.sha256(json.dumps(verified, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"atlas_frames": len(frames), "standalone": len(singles), "global_controls": len(controls),
            "area_banners": len(areas), "adapted_guides": len(extra), "popup_banner": 1,
            "total": len(metadata), "layout": signature}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("base", "packs", "inputs", "output", "font"):
        parser.add_argument("--" + flag, type=Path, required=True)
    print(json.dumps(extend(**vars(parser.parse_args()))))
