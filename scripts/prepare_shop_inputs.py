"""Extract the additional r54 summon controls and bilingual reference tables locally."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import tempfile
from zipfile import ZipFile

from ffbe_utils import load_manifest_cache_from_paths
from prepare_unit_inputs import read_reference


REFERENCE = re.compile(
    r"F_TEXT_(?:BUNDLE|EXCHANGE_SHOP_ITEM|GACHA|SHOP|GACHA_BOX_DETAIL_NAME|"
    r"NV_SHOP_PRODUCT_(?:NAME|SHORT_DES|LONG_DES)|TOWN_STORE(?:_COMMENT|_OWNER_NAME)?|TICKER|DIAMOND_NAME)"
)
BUTTONS = {
    "Ver58_gacha1.cpk": "2e3bc30cb753973909d6ca82945952072f7694e6d2e6e5897902223f88a80156",
    "Ver18_gacha2.cpk": "01be9e52850e97b0d85814e93ec09ead688ff1560008956626bb67310a3dc096",
    "Ver15_gacha3.cpk": "50c703a80736a567a72c3cb4357a0f31214bc711375ef860eb0697eb0ce8c52e",
}
HOME = "native/common_lang/sd/home/"
SHOP = "static/cpk_extract/en/banner/Ver328_banner1/"
STANDALONE = {
    "r54/data-001.zip": tuple(SHOP + name + ".png" for name in (
        "gil_shop", "excoinexchange", "summoncoin_top_DailyCoinShop", "vip_top",
        "ticketexchange_top_ffbeNVselect", "ticketexchange_top_ffbeVCSelect",
        "summoncoin_top_ffbeVCexchange", "ticketexchange_top_ffbeVCselect07",
        "ticketexchange_top_ffbeVCselect2", "tixexchange_top_silver",
        "tixexchange_top_ffbeNVfragselectrookiepanel", "tixexchange_top_ffbeNVunitelectrookiepanel")),
    "r54/phone-tested-data-r25.zip": tuple(SHOP + "material_shop_" + name + ".png" for name in (
        "boosts", "fragments", "nv", "tickets")),
    "r54/data-010.zip": ("native/en/sd/static_banner/bundle/details_banner_earlybird.png",),
    "r54/content-r44.zip": tuple(HOME + name + ".png" for name in (
        "arena-base", "craft-forge", "espers-base", "expedition-base", "world-base")),
    "r54/content-r47.zip": tuple(HOME + "december-" + name + ".png" for name in (
        "arena", "craft", "equipment", "espers", "expedition", "vortex", "world")),
}


def unpack_buttons(bundle, dest):
    with ZipFile(bundle) as outer:
        for archive, files in STANDALONE.items():
            with outer.open(archive) as pack, ZipFile(pack) as source:
                if archive == "r54/data-010.zip":
                    for name, digest in BUTTONS.items():
                        contents = source.read("native/en/sd/gacha/" + name)
                        if hashlib.sha256(contents).hexdigest() != digest:
                            raise ValueError("Unexpected r54 button resources: " + name)
                        (dest / name).write_bytes(contents)
                for member in files:
                    (dest / Path(member).name).write_bytes(source.read(member))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "archive", "manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--unrar", default="unrar")
    args = parser.parse_args()
    unrar = shutil.which(args.unrar)
    if not unrar or args.output.exists():
        parser.error("Provide UnRAR and a new destination directory")
    manifest = load_manifest_cache_from_paths(args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        dest = Path(tmp) / "inputs"
        dest.mkdir()
        unpack_buttons(args.bundle, dest)
        count = read_reference(args.archive, manifest, unrar, dest / "zh", REFERENCE)
        dest.rename(args.output)
    print(f"Verified {len(BUTTONS)} button packs and {count} reference tables.")


if __name__ == "__main__":
    main()
