"""Localize lettering inside the small screenshots on selected r54 help pages."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from ffbe_cpk import to_fullwidth_display

INSETS = Path(__file__).resolve().parents[1] / "locales/zh-CN/guide-insets.json"
TONES = {
    "white": "#ffffff", "silver": "#c3c4c7", "blue": "#cee6ff", "green": "#85ff28",
    "dim": "#8a99ae", "gold": "#ffd357", "cyan": "#86f3ff", "ice": "#e9f6ff", "red": "#ff7868", "navy": "#092240",
}


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def validate(name, spec):
    def valid(box):
        return (len(box) == 4 and all(type(point) is int for point in box)
                and 0 <= box[0] < box[2] <= 640 and 168 <= box[1] < box[3] <= 695)

    forbidden = list(spec["protect"])
    if not spec["labels"] or not all(map(valid, forbidden)):
        raise ValueError(f"Invalid tutorial protection: {name}")
    for points in spec.get("preserve", ()):
        if len(points) < 3 or any(not (0 <= x < 640 and 168 <= y < 695) for x, y in points):
            raise ValueError(f"Invalid tutorial outline: {name}")
    for line in spec.get("trim", []) + spec["labels"]:
        region = line[:4]
        if not valid(region) or any(overlaps(region, other) for other in forbidden):
            raise ValueError(f"Invalid or overlapping tutorial caption: {name} {line}")
        forbidden.append(region)
        if line in spec["labels"]:
            size, text, fill, tone, align = line[4:]
            if (type(size) is not int or not 7 <= size <= 36 or not text.strip()
                    or text != to_fullwidth_display(text) or tone not in TONES or align not in ("left", "center")):
                raise ValueError(f"Invalid tutorial label: {name} {line}")
        else:
            fill, = line[4:]
        if isinstance(fill, list) and valid(fill) and not overlaps(fill, region):
            continue
        if (fill == "x" and 0 < region[0] and region[2] < 640) or fill in ("y", "badge", "dark"):
            continue
        if fill == "mirror" and region[1] - (region[3]-region[1]) >= 168 and region[3]*2 - region[1] <= 695:
            continue
        # A positive number copies a vertical background strip. A negative number
        # selects a horizontal strip. Always sample the unmodified screenshot.
        if type(fill) is int and (0 <= fill < 640 or -695 <= fill <= -168):
            continue
        raise ValueError(f"Invalid tutorial background: {name} {line}")


def load_insets():
    groups = json.loads(INSETS.read_text(encoding="utf8"))
    for name, page in groups.items():
        validate(name, page)
    return groups


def background(source, region, fill):
    x, y, right, bottom = region
    w, h = right - x, bottom - y
    if isinstance(fill, list):
        return source.crop(fill).resize((w, h), Image.Resampling.BICUBIC)
    if fill == "dark":
        return Image.new("RGBA", (w, h), "#03040a")
    if fill == "mirror":
        # Only use the near third of each edge. The far ends of a title
        # banner contain its decorative frame and must not be reflected.
        band = max(1, h // 3)
        def reflect(start):
            stripe = source.crop((x, start, right, start + band))
            return stripe.transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize((w, h), Image.Resampling.BICUBIC)
        top = reflect(y - band)
        low = reflect(bottom)
        mask = Image.linear_gradient("L").resize((w, h))
        result = Image.composite(low, top, mask)
        # The end margins of this band have no lettering. Preserve the
        # transition to the light rays at the banner's left and right.
        edge = Image.new("L", (w, 1))
        edge.putdata([min(255, min(i, w - 1 - i) * 18) for i in range(w)])
        return Image.composite(result, source.crop(region), edge.resize((w, h)))
    if fill == "badge":
        # The game draws these captions over moving map scenery. Keep the
        # sampled area within the lettering and add a thin, dark nameplate.
        plate = Image.new("RGBA", (w, h), "#08102a")
        draw = ImageDraw.Draw(plate)
        for i in range(1, h - 1):
            draw.line((1, i, w - 2, i), (6, 23 + (h - i) * 23 // h, 44 + (h - i) * 37 // h, 255))
        draw.line((1, 0, w - 2, 0), "#537a9a")
        return plate
    if fill in ("x", "y"):
        if fill == "x":
            first = source.crop((x - 1, y, x, bottom))
            last = source.crop((right, y, right + 1, bottom))
        else:
            first = source.crop((x, y - 1, right, y))
            last = source.crop((x, bottom, right, bottom + 1))
        # Interpolate only between the two manually chosen clean margins.
        result = Image.new("RGBA", (w, h))
        steps = w if fill == "x" else h
        for i in range(steps):
            result.paste(Image.blend(first, last, (i + 1) / (steps + 1)), (i, 0) if fill == "x" else (0, i))
        return result
    sample = (fill, y, fill + 1, bottom) if fill >= 0 else (x, -fill, right, 1 - fill)
    return source.crop(sample).resize((w, h), Image.Resampling.NEAREST)


def lettering(width, height, path, size, text, tone, align):
    from build_unit_captions import typeface

    # At the smallest inset sizes a whole pixel of stroke hides strokes inside
    # the glyph. Supersample and measure the actual ink, including the outline.
    scale = 3
    width *= scale
    height *= scale
    ink = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(ink)
    for px in range(size, max(size - 4, 6), -1):
        font = typeface(path, px * scale)
        stroke = 1 if px < 12 else 2 if px < 18 else 3
        metrics = [draw.textbbox((0, 0), line, font=font, stroke_width=stroke) for line in text.split("\n")]
        advance = max(b - t for _, t, _, b in metrics)
        needed = advance * len(metrics) + scale * (len(metrics) - 1)
        if needed > height or any(r - l > width for l, _, r, _ in metrics):
            continue
        y = (height - needed) // 2
        for line, (l, t, r, b) in zip(text.split("\n"), metrics):
            x = (width - r + l) // 2 if align == "center" else min(2 * scale, width - r + l)
            draw.text((x - l, y - t + (advance - b + t) // 2), line, font=font,
                      fill=TONES[tone], stroke_width=stroke, stroke_fill="#020d23")
            y += advance + scale
        return ink.resize((width // scale, height // scale), Image.Resampling.LANCZOS)
    raise ValueError("Tutorial caption does not fit: " + text)


def apply_insets(image, spec, font):
    """Only write declared text rectangles. Do not retouch surrounding pixels or alpha."""
    if image.size != (640, 755) or image.mode != "RGBA":
        raise ValueError("Unexpected tutorial geometry")
    tile = image.copy()
    for row in spec.get("trim", []) + spec["labels"]:
        region = row[:4]
        if len(row) == 5:
            fill, = row[4:]
        else:
            size, text, fill, tone, align = row[4:]
        cleaned = background(image, region, fill)
        alpha = image.crop(region).getchannel("A")
        if alpha.getextrema()[0] < 240 or cleaned.getextrema()[3][0] < 240:
            raise ValueError(f"Tutorial caption touches a transparent edge: {row}")
        if len(row) != 5:
            cleaned.alpha_composite(lettering(*cleaned.size, font, size, text, tone, align))
        cleaned.putalpha(alpha)
        tile.paste(cleaned, region)
    # Arrowheads and pointing hands can extend into the original lettering.
    for outline in spec.get("preserve", ()):
        mask = Image.new("L", tile.size)
        ImageDraw.Draw(mask).polygon([tuple(p) for p in outline], fill=255)
        tile.paste(image, mask=mask)
    return tile
