from io import BytesIO
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from build_official_frames import LOCALE, check_unit_guides
from build_unit_captions import GUIDE_FILES
from extract_sort_ui_zh_cn import premultiplied_rgba
from guide_insets import apply_insets, load_insets, validate
from render_global_controls import footer


class GuideInsets(unittest.TestCase):
    def test_match_both_footer_states_without_replacing_the_original_icon(self):
        controls = json.loads((LOCALE / "global-controls.json").read_text(encoding="utf8"))
        menu = json.loads((LOCALE / "navigation.json").read_text(encoding="utf8"))
        for name in ("home", "unit", "item", "shop", "gacha", "friend"):
            for state in ("on", "off"):
                key = f"footer_btn_{name}_{state}.png"
                self.assertEqual(controls[key][-2:], ["footer", menu[key]])
        original = Image.new("RGBA", (100, 100), "red")
        reference = Image.new("RGBA", (100, 100), "blue")
        with patch("render_global_controls.draw_caption", side_effect=lambda tile, *a, **kw: tile):
            for active in (True, False):
                result = footer(original, reference, "召唤", None, active)
                self.assertEqual(result.crop((0, 0, 100, 63)).tobytes(), reference.crop((0, 0, 100, 63)).tobytes())
                self.assertNotEqual(result.getpixel((50, 75)), reference.getpixel((50, 75)))
        self.assertEqual(original.getpixel((50, 75)), (255, 0, 0, 255))

    def test_every_caption_is_owned_by_one_source(self):
        def keys(name):
            return set(json.loads((LOCALE / (name + ".json")).read_text(encoding="utf8")))
        unit = {name for names in GUIDE_FILES.values() for name in names}
        sources = [unit, keys("adapted-guides"), keys("official-images")]
        captions = load_insets()
        for name, spec in captions.items():
            self.assertEqual(sum(name in items for items in sources), 1, name)
            self.assertTrue(spec["protect"])
        self.assertTrue({"global_unittypes_tuto1000_1.png", *(f"tuto4000_{j}.png" for j in range(1, 8))}
                        <= unit & captions.keys())
        self.assertIn("tuto33000_2.png", captions)
        self.assertIn("global_rewardsummon_tuto1000_1.png", captions)

    def test_changed_regions_and_protected_arrows(self):
        raw = Image.new("RGBA", (640, 755), (21, 23, 50, 255))
        spec = {"labels": [[120, 240, 186, 268, 16, "确认", "x", "white", "center"]],
                "protect": [[100, 242, 120, 255]],
                "preserve": [[[162, 245], [185, 245], [185, 264]]]}
        validate("title", spec)
        with patch("guide_insets.lettering", return_value=Image.new("RGBA", (66, 28), "yellow")):
            result = apply_insets(raw, spec, None)
            self.assertNotEqual(result.getpixel((143, 244)), raw.getpixel((143, 244)))
            self.assertEqual(result.getpixel((180, 250)), raw.getpixel((180, 250)))
            result.paste(raw.crop((120, 240, 186, 268)), (120, 240))
            self.assertEqual(result.tobytes(), raw.tobytes())
            raw.putpixel((122, 242), (0, 0, 0, 0))
            with self.assertRaisesRegex(ValueError, "transparent"):
                apply_insets(raw, spec, None)

    def test_overlaps_invalid_samples_and_narrow_text_fail(self):
        label = [22, 345, 88, 372, 12, "确认", "x", "white", "center"]
        good = {"labels": [label], "protect": [[16, 372, 74, 389]]}
        validate("page", good)
        for edits in ({"labels": [label, label]}, {"trim": [[82, 355, 100, 367, "x"]]},
                      {"protect": [[16, 365, 74, 389]]}, {"labels": [[-1] + label[1:]]},
                      {"labels": [label[:5] + ["能力1"] + label[6:]]},
                      {"labels": [label[:6] + [-900] + label[7:]]},
                      {"labels": [label[:6] + [[2, 357, 109, 390]] + label[7:]]}):
            with self.assertRaises(ValueError):
                validate("page", good | edits)

    def test_stale_or_missing_intermediate_is_not_an_accepted_build(self):
        name = "tuto4000_1.png"
        before = Image.new("RGBA", (5, 7), "blue")
        after = Image.new("RGBA", (5, 7), "cyan")
        for packaged in (None, before, after):
            with self.subTest(packaged=packaged), ZipFile(BytesIO(), "w") as archive:
                archive.writestr("en/" + name + ".rgba", premultiplied_rgba(before))
                if packaged is not None:
                    archive.writestr("cn/" + name + ".rgba", premultiplied_rgba(packaged))
                if packaged is after:
                    check_unit_guides(archive, [(name, before, after)])
                else:
                    with self.assertRaisesRegex(ValueError, "Rebuild unit-captions"):
                        check_unit_guides(archive, [(name, before, after)])
