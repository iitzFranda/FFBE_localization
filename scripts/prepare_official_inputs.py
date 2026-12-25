"""Collect the local Mainland client and the matching Global Chinese reference tables."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

from ffbe_utils import load_manifest_cache_from_paths
from prepare_unit_inputs import read_reference


MAINLAND_SHA256 = "c82136f415b62b3a7f30fb28a99c769008838a6e2c4308275afa845a9e3b8bfa"
MAINLAND_TABLE = "assets/cpk/Localized_Texts/text_Text_En.csv"
TABLE_SCOPE = re.compile(r"F_TEXT_.+")
RESOURCE_PACKS = ("resources.cpk", "resources_pretutorial.cpk", "resources_tutorial.cpk")
AREAS = {
    "r54/content-003.zip": ("challenges", "explorations", "farming-events", "raids", "story-events"),
    "r54/content-r45.zip": ("event_awakening_quest",),
    "r54/content-r53.zip": ("jp_event_777_en",),
}
ENGLISH_PACKS = {
    "native/en/sd/area/Ver1_area1.cpk":
        "0733805d478f29738d2c25412b2845a5bc82378685b33fb3c05425a9127325cd",
    "native/en/sd/area/Ver21_spdreward1.cpk":
        "465e4b51d635baac485cd5a1e27303dac5dd2a0dc951eebc063cacab0ee76d72",
    "native/en/sd/area/Ver26_spdungeon2.cpk":
        "0c4a2bbf3f5084ffa5aafc3cceccb3814bd0f172bb196fa78c7edd6d00f594b7",
    "native/en/sd/area/Ver461_spdungeon1.cpk":
        "60252b728e0ba9ac078a1f8b8ec67c2046422541ab5979d7d1c9d9d91395ea57",
    "native/en/sd/banner/Ver17_banner_home1.cpk":
        "cf5482412ffbab97f46faf09ea21fcec9137943e16441b1aecd3df75a2b77579",
    "native/en/sd/banner/Ver328_banner1.cpk":
        "f50e01ab2aa4739185ed9f1b4fe48aaac3d76631489bd102b375d56b56c1e65a",
    "native/en/sd/colosseum/Ver2_colosseum1.cpk":
        "381bffd574bcbcf8568c7f5584e77c4906b52e939618bfd4128782edc0fce6af",
    "native/en/sd/effectResource/Ver3_effectResource1.cpk":
        "661d47749a2c51cf2bc4516f192338b3e4ab6dc6e028d424fac3933b4aa0790c",
    "native/en/sd/effectResource/Ver5_effectResource2.cpk":
        "706cbd833ca26619c019d4e42d10d1eb08d10c7389d8a7cc94968917ed4fd7ee",
    "native/en/sd/gacha/Ver15_gacha3.cpk":
        "50c703a80736a567a72c3cb4357a0f31214bc711375ef860eb0697eb0ce8c52e",
    "native/en/sd/gacha/Ver18_gacha2.cpk":
        "01be9e52850e97b0d85814e93ec09ead688ff1560008956626bb67310a3dc096",
    "native/en/sd/gacha/Ver58_gacha1.cpk":
        "2e3bc30cb753973909d6ca82945952072f7694e6d2e6e5897902223f88a80156",
    "native/en/sd/gacha/Ver9_gachaeffect1_tutorial.cpk":
        "97d7fa4b80cfca5ca8cb466439669e7a735e965dcd1f6a2499e822a1dff33e9b",
    "native/en/sd/item/Ver13_item1.cpk":
        "75a312b70c7e6d5ba51561adf6c9a666897687a5f10543f065b3c5e8303cf539",
    "native/en/sd/item/Ver3_item1_tutorial.cpk":
        "7526af5d120e2697314819ea218c46b00c47e9e90651dd6f630c69b404e45116",
    "native/en/sd/series/Ver59_series1.cpk":
        "59a4b173c169b53dbff8fe4db12570985cd7990f2e2b280d25451d66551f1e5a",
    "native/en/sd/town/Ver97_town1.cpk":
        "2516bc5c738bf9ce8e643c7a49ea7dd8183218c8865f065ede0a737fc1535f1a",
}


GL_RESOURCES = {
    "Ver104_resources_pretutorial.cpk": "7683166455be16ce9cfc7bb5c91b9a2eb6e01f1cf2f7280174fef47c9d02b858",
    "Ver154_resources_tutorial.cpk": "b1705d351af97f956af212f837b0c2a2092df41ef0ee67c428dadd54111c7072",
    "Ver193_resources.cpk": "5151a2f31cc4843cde131a69d7af8ba52454eb89789102b7d8eab267b7eb0a61",
}


def collect_global_art(archive, unrar, dest):
    paths = subprocess.check_output([unrar, "lb", "-p-", "-c-", archive.resolve(), "*.cpk"])
    members = []
    for original in paths.decode("ascii", errors="replace").splitlines():
        path = original.replace("\\", "/")
        if re.fullmatch(r"(?:[a-zA-Z0-9_.-]+/)*zh/sd/resources/[a-zA-Z0-9_.-]+\.cpk", path) and not (
                {"..", "."} & set(path.split("/"))) and Path(path).name in GL_RESOURCES:
            members.append(original)
    if len(members) != len(GL_RESOURCES) or {Path(v.replace("\\", "/")).name for v in members} != GL_RESOURCES.keys():
        raise ValueError("Missing or duplicate Global UI reference pack")
    dest.mkdir()
    subprocess.run([unrar, "e", "-o-", "-idq", "-p-", archive.resolve(), *members], cwd=dest, check=True)
    for name, sha in GL_RESOURCES.items():
        if hashlib.sha256((dest / name).read_bytes()).hexdigest() != sha:
            raise ValueError("Unexpected Global UI resource: " + name)


def collect_mainland(apk, dest):
    sha = hashlib.sha256()
    with apk.open("rb") as source:
        for block in iter(lambda: source.read(4 << 20), b""):
            sha.update(block)
    if sha.hexdigest() != MAINLAND_SHA256:
        raise ValueError("Review the changed Mainland APK before using its UI controls")
    dest.mkdir()
    with ZipFile(apk) as source:
        table = source.read(MAINLAND_TABLE)
        if source.read("assets/0ThfQQWd.csv") != table:
            raise ValueError("Conflicting Mainland UI tables")
        (dest / "main.csv").write_bytes(table)
        (dest / "mstdata.zip").write_bytes(source.read("assets/adx/mstdata.zip"))
        for name in source.namelist():
            if name.startswith("assets/cpk/zh/sd/") and name.endswith(".cpk"):
                file = dest / Path(name).name
                if file.exists():
                    raise ValueError("Ambiguous resource pack: " + name)
                file.write_bytes(source.read(name))


def collect_english(bundle, dest):
    dest.mkdir()
    with ZipFile(bundle) as outer, outer.open("r54/data-010.zip") as pack, ZipFile(pack) as source:
        for name, digest in ENGLISH_PACKS.items():
            content = source.read(name)
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError("Unexpected r54 resource: " + name)
            (dest / Path(name).name).write_bytes(content)
        for pack_name, names in AREAS.items():
            with outer.open(pack_name) as nested, ZipFile(nested) as source_pack:
                for stem in names:
                    (dest / (stem + ".png")).write_bytes(source_pack.read("native/en/sd/area/" + stem + ".png"))


def prepare(apk, bundle, manifest, archive, output, unrar):
    if output.exists():
        raise ValueError("Use a new output directory, or reuse previously verified inputs")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp) / "inputs"
        dest.mkdir()
        collect_mainland(apk, dest / "cn")
        collect_english(bundle, dest / "en")
        collect_global_art(archive, unrar, dest / "zh-art")
        count = read_reference(archive, load_manifest_cache_from_paths(manifest), unrar, dest / "zh", TABLE_SCOPE)
        dest.rename(output)
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("apk", "bundle", "manifest", "archive", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--unrar", default="unrar")
    args = parser.parse_args()
    args.unrar = shutil.which(args.unrar)
    if not args.unrar:
        parser.error("Specify an UnRAR executable")
    print(f"Prepared Mainland resources and {prepare(**vars(args))} Global Chinese reference tables.")
