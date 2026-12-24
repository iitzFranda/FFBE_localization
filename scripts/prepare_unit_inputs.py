"""Read the required r54 files from local archives without unpacking the full game."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

from extend_unit_catalog import REFERENCE_SCOPE, UI_TABLE
from ffbe_utils import load_manifest_cache_from_paths


# These are the last overrides of each input in the comprehensive r54 import.
# Pin the actual member digests, independent of the ZIP containers' timestamps.
ASSETS = {
    "data-010": {
        "native/en/sd/tuto/Ver22_tuto_tutorial.cpk":
            "cd34d2f77e740aa266d13ed41372fc105aed4487a523fc1769b303ef312829bd",
        "native/en/sd/tuto/Ver5_tuto2.cpk":
            "168d715ca595c0eaccc5ed0f163ae704f3765fa1f0d61bc273b93778cc126bd5",
        "native/en/sd/tuto/Ver92_tuto.cpk":
            "105cb2b88fcab2aaeff9e51e3a5202dc0aeba794924cc938cb83559673c19db7",
        "native/en/sd/resources/Ver112_resources_pretutorial.cpk":
            "95e8088b9803e95b035b4f12b87ab7ae76e277a706c570850d8ce30885def38a",
        "native/en/sd/resources/Ver202_resources.cpk":
            "d979f9360ee1b8fae755ec48e2c47d369a40973cc41bd74494dfbcd3cd0af43f",
    },
    "phone-tested-data-r24": {
        "native/en/sd/resources/Ver162_resources_tutorial.cpk":
            "51df79aaf52530211e8aeb1fcd087ac63db651da669f1fcabdf9bb5ce1dcf6c6",
    },
    "quest-raid-event-data-r36": {
        "native/localized_texts/en/Ver265_0ThfQQWd.dat":
            "e45cbd1c93d3203c707f84f854ad3444d44d8bffc26226f283d3192c1c834909",
    },
    "content-r44": {
        "static/mst_decoded/F_UNIT_CLASS_UP_MST.ndjson":
            "cb3d7b176c421f731cd109d601a44d7d63534ab439ced24688c7f9c71e7079b3",
    },
    "content-r49": {
        "static/mst_decoded/F_ITEM_MST.ndjson":
            "bd62fd2d0ee54e818fde6f40d4e46041a2a953a69b408bbad88982a64cad262b",
        "static/mst_decoded/F_EQUIP_ITEM_MST.ndjson":
            "ed182fce60be06cdce63bcaa8ded628f578eb367099f8c8adde8f12452c1cc83",
        "static/mst_decoded/F_MATERIA_MST.ndjson":
            "0d0ba310de1c313e54723f49398446aef3154131e578fa6ef5a6deae6a67dce5",
        "static/mst_decoded/F_NV_EX_CLASS_UP_MST.ndjson":
            "dc2b5cfe58e0145719fceb3db8082e73a7fa5f6fcecf87c9704ca0cfceff0ea8",
    },
    "content-r53": {
        "static/mst_decoded/F_ABILITY_MST.ndjson":
            "80b12616b02eb76026b5955e910a3590d492ebd7c47cad3363765f35082de437",
        "static/mst_decoded/F_ABILITY_EXPLAIN_MST.ndjson":
            "46f6af16376f21f188f56652dc8b941565e33258a4bbf8677bde73152962ec80",
        "static/mst_decoded/F_UNIT_MST.ndjson":
            "f20d9c29c3484b6f0143e8cf25ea689197d494a0adf5f18aae3248417bfec027",
    },
    "content-r54": {
        "native/localized_texts/en/mst_text.bin":
            "1fe6a2cad0113528bd8f1dd8522baa09004ac703c303b70cb744ce87f6df2e95",
        "static/mst_decoded/F_RECIPE_BOOK_MST.ndjson":
            "60dd314e8ac415553f8d552ccc7c04fa009ccad2a6c83d2c3f2b5681bc9c1f44",
        "static/mst_decoded/F_RECIPE_MST.ndjson":
            "c2a320f352d0daf4c4cdbe7f370e9f1c0c536c993d87132457fede85b2ebc5e5",
    },
}


def read_bundle(bundle, output):
    with zipfile.ZipFile(bundle) as archives:
        for pack, members in ASSETS.items():
            name = f"r54/{pack}.zip"
            with archives.open(name) as stream, zipfile.ZipFile(stream) as inner:
                for member, expected in members.items():
                    digest = hashlib.sha256()
                    with inner.open(member) as source, (output / Path(member).name).open("xb") as target:
                        while chunk := source.read(1024 * 1024):
                            digest.update(chunk)
                            target.write(chunk)
                    if digest.hexdigest() != expected:
                        raise ValueError(f"Unexpected r54 contents in {name}: {member}")


def reference_members(lines, manifest, scope=REFERENCE_SCOPE):
    wanted = {token for token, entry in manifest.items()
              if entry["table"] == UI_TABLE or scope.fullmatch(entry["table"])}
    if not wanted or not any(entry["table"] == UI_TABLE for entry in manifest.values()):
        raise ValueError("Missing UI table in reference manifest")
    files = {}
    pattern = re.compile(r"(?:[A-Za-z0-9_.-]+/)*localized_texts/zh/Ver(\d+)_([A-Za-z0-9]{8})\.dat")
    for raw in lines:
        path = raw.replace("\\", "/")
        match = pattern.fullmatch(path)
        if not match or match[2] not in wanted or any(part in {".", ".."} for part in path.split("/")):
            continue
        token, version = match[2], int(match[1])
        if token not in files or files[token][0] < version:
            files[token] = version, raw
        elif files[token][0] == version and files[token][1] != raw:
            raise ValueError(f"Ambiguous reference file for {token}")
    if missing := wanted - files.keys():
        raise ValueError(f"Missing reference tables: {sorted(missing)}")
    return [files[k][1] for k in sorted(files)]


def read_reference(archive, manifest, unrar, output, scope=REFERENCE_SCOPE):
    raw = subprocess.check_output([unrar, "lb", "-p-", "-c-", archive.resolve(), "*.dat"])
    members = reference_members(raw.decode("ascii", errors="replace").splitlines(), manifest, scope)
    output.mkdir()
    subprocess.run([unrar, "e", "-o-", "-idq", "-p-", archive.resolve(), *members], cwd=output, check=True)
    expected = {path.replace("\\", "/").split("/")[-1] for path in members}
    if {p.name for p in output.iterdir()} != expected:
        raise ValueError("Reference archive did not supply the selected tables")
    return len(members)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "archive", "manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--unrar", default="unrar")
    args = parser.parse_args()
    unrar = shutil.which(args.unrar)
    if not unrar:
        parser.error("Provide the path to UnRAR via --unrar")
    if args.output.exists():
        parser.error("Use a new output directory to avoid mixing resource versions")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        folder = Path(tmp) / "inputs"
        folder.mkdir()
        read_bundle(args.bundle, folder)
        count = read_reference(args.archive, load_manifest_cache_from_paths(args.manifest), unrar, folder / "zh")
        folder.rename(args.output)
    print(f"Verified {sum(map(len, ASSETS.values()))} r54 assets and extracted {count} Chinese tables")


if __name__ == "__main__":
    main()
