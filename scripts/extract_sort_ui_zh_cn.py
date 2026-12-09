"""Extract matching official sorter sprites for the offline preview."""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import plistlib
import tempfile
import zipfile

from PIL import Image

from ffbe_cpk import extract_files_from_cpk, parse_plist_frame_rect


ATLAS_NAMES = {
    "sort_ext2": (
        "sort_tab_sort", "sort_tab_filter", "sort_label_recovery_l",
        "sort_label_strecovery_l", "sort_label_support_l",
        "sort_label_other_l", "sort_label_special_s",
    ),
    "sort_ext3": (
        "sort_label_asc_l", "sort_label_desc_l", "sort_label_material_l",
        "sort_label_evomaterial_l", "sort_label_hp_l", "sort_label_mp_l",
        "sort_label_attack_l", "sort_label_defense_l", "sort_label_mind_l",
    ),
    "sort_ext4": (
        "sort_label_all_s", "sort_label_combat_auxiliary_s",
        "sort_label_status_auxiliary_s", "sort_label_magic_s",
        "sort_label_item_l", "sort_label_name_ability_l", "sort_label_type_l",
    ),
}


def read_atlas(pack: Path, name: str) -> tuple[dict, Image.Image]:
    files = extract_files_from_cpk(pack, {f"{name}.plist", f"{name}.png"})
    frames = plistlib.loads(files[f"{name}.plist"])["frames"]
    with Image.open(io.BytesIO(files[f"{name}.png"])) as image:
        return frames, image.convert("RGBA")


def whole_frame(frame: dict) -> tuple[int, int, int, int] | None:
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


def crop_frame(image: Image.Image, rect: tuple[int, int, int, int]) -> Image.Image:
    x, y, width, height = rect
    return image.crop((x, y, x + width, y + height))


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
    return None


def extract_tiles(cn_apk: Path, en_cpk: Path, output: Path) -> None:
    with tempfile.TemporaryDirectory() as work, zipfile.ZipFile(cn_apk) as cn:
        cn_cpk = Path(work) / "resources.cpk"
        cn_cpk.write_bytes(cn.read("assets/cpk/zh/sd/resources/resources.cpk"))
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            metadata = {}
            for atlas, bases in ATLAS_NAMES.items():
                en_frames, en_image = read_atlas(en_cpk, atlas)
                cn_frames, cn_image = read_atlas(cn_cpk, atlas)
                for base in bases:
                    names = [f"{base}{'_' if base.startswith('sort_tab_') else ''}{state}.png"
                             for state in (1, 2)]
                    if not all(key in en_frames and key in cn_frames for key in names):
                        continue
                    pairs = []
                    for key in names:
                        old, new = whole_frame(en_frames[key]), whole_frame(cn_frames[key])
                        if old is None or new is None:
                            break
                        cn_tile = fit_frame(crop_frame(cn_image, new), old[2:])
                        if cn_tile is None:
                            break
                        pairs.append((key, old, cn_tile))
                    if len(pairs) != len(names):
                        continue
                    for key, old, cn_tile in pairs:
                        metadata[key] = {"rect": old, "atlas": en_image.size}
                        bundle.writestr(f"en/{key}.rgba", premultiplied_rgba(crop_frame(en_image, old)))
                        bundle.writestr(f"cn/{key}.rgba", premultiplied_rgba(cn_tile))
            if not metadata:
                raise ValueError("No compatible sorter sprites")
            bundle.writestr("frames.json", json.dumps(metadata, sort_keys=True))
    print(f"Extracted {len(metadata)} matched sorter sprites")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn-apk", type=Path, required=True)
    parser.add_argument("--en-cpk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    extract_tiles(args.cn_apk, args.en_cpk, args.output)
