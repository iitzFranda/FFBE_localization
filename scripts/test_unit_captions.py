import hashlib
import json
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from build_unit_captions import CAPTIONS, GUIDES, GUIDE_FILES, PACKS, checked_tile, localize_guide, render
from ffbe_cpk import to_fullwidth_display


class CaptionTests(TestCase):
    def test_guides_have_complete_unique_pages_and_are_bound_to_the_source(self):
        guides = json.loads(GUIDES.read_text(encoding="utf8"))
        names = [page for pack in GUIDE_FILES.values() for page in pack]
        self.assertEqual(sorted(guides), sorted(names))
        for spec in guides.values():
            with self.assertRaisesRegex(ValueError, "Tutorial has changed"):
                localize_guide(b"unrecognized page", spec, None)
            for text in (spec["section"], spec["title"], *(block[-1] for block in spec["blocks"])):
                self.assertEqual(text, to_fullwidth_display(text))
            for left, top, right, bottom, size, style, _ in spec["blocks"]:
                self.assertTrue(0 < left < right < 640 and 168 < top < bottom < 755)
                self.assertGreaterEqual(size, 18)
                self.assertIn(style, {"body", "legend", "label", "note", "panel", "footnote"})

    def test_catalogue_is_disjoint_and_tab_states_agree(self):
        captions = json.loads(CAPTIONS.read_text(encoding="utf8"))
        text = json.loads(CAPTIONS.with_name("unit-ui.json").read_text(encoding="utf8"))
        self.assertEqual(set(captions), {atlas for atlases in PACKS.values() for atlas in atlases})
        seen = set(text)
        for labels in captions.values():
            for key, (label, digest) in labels.items():
                self.assertNotIn(key, seen)
                seen.add(key)
                self.assertEqual(label, to_fullwidth_display(label))
                self.assertRegex(digest, "^[0-9a-f]{16}$")
                if key.startswith("unit_tab_"):
                    for state in ("1", "2"):
                        self.assertEqual(labels[key[:-5] + state + ".png"][0], label)

    def test_wrong_or_rotated_frame_is_rejected(self):
        image = Image.new("RGBA", (8, 5), "white")
        frame = dict(frame="{{1,1},{4,3}}", rotated=False, offset="{0,0}",
                     sourceColorRect="{{0,0},{4,3}}", sourceSize="{4,3}")
        digest = hashlib.sha256(image.crop((1, 1, 5, 4)).tobytes()).hexdigest()[:16]
        rect, _ = checked_tile(image, frame, digest)
        self.assertEqual(rect, (1, 1, 4, 3))
        image.putpixel((1, 1), (0, 0, 0, 0))
        with self.assertRaises(ValueError):
            checked_tile(image, frame, digest)
        with self.assertRaises(ValueError):
            checked_tile(image, dict(frame, rotated=True), digest)

    @patch("build_unit_captions.draw_caption", side_effect=lambda image, *args, **kwargs: image)
    def test_compound_control_does_not_erase_icon_or_edit_original(self, _draw):
        source = Image.new("RGBA", (296, 72))
        source.paste("blue", (0, 0, 78, 72))
        source.paste("white", (81, 10, 246, 64))
        before = source.tobytes()
        key = "largebutton_slim_label_equiplist.png"
        tile = render(key, source, "装备", None)
        self.assertEqual(tile.getbbox(), (0, 0, 78, 72))
        self.assertEqual(source.tobytes(), before)
        source.putpixel((79, 1), (1, 2, 3, 255))
        with self.assertRaises(ValueError):
            render(key, source, "装备", None)
