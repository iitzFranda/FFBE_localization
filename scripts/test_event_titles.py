import json
import unittest
from unittest.mock import patch

from PIL import Image

from ffbe_cpk import to_fullwidth_display
from render_event_titles import CATALOG, chronicle, plaque, render


class VortexTitles(unittest.TestCase):
    def test_event_mappings_are_unique_and_width_safe(self):
        data = json.loads(CATALOG.read_text("utf8"))
        existing = set()
        for file in ("official-images", "official-areas", "global-controls", "official-frames"):
            existing.update(json.loads((CATALOG.parent / (file + ".json")).read_text("utf8")))
        self.assertFalse(data.keys() & existing)
        self.assertIn("jp_event_3033_en.png", data)
        self.assertIn("spd_2024_bn_list_kyukyoku.png", data)
        for key, (pack, member, expected, kind, labels) in data.items():
            self.assertRegex(key, r"^[A-Za-z0-9_-]+\.png$")
            self.assertRegex(expected, r"^[0-9a-f]{16}$")
            if kind in ("cn", "wealth", "vengeful"):
                self.assertRegex(labels[1], r"^[0-9a-f]{16}$")
                labels = labels[2:]
            for text in labels:
                self.assertEqual(text, to_fullwidth_display(text))

    def test_chronicle_never_draws_over_the_series_logo(self):
        im = Image.linear_gradient("L").resize((640, 240)).convert("RGBA")
        before = im.copy()
        def draw(img, rect, *args, **kwargs):
            img.paste("black", rect)
        with patch("render_event_titles.draw_caption", side_effect=draw):
            chronicle(im, "编年战斗", "第２季", None)
        self.assertEqual(before.crop((0, 78, 640, 160)).tobytes(), im.crop((0, 78, 640, 160)).tobytes())
        self.assertNotEqual(before.tobytes(), im.tobytes())
        with self.assertRaises(ValueError):
            plaque(im, (505, 96, 642, 131), "azure")
        with self.assertRaises(ValueError):
            render(Image.new("RGBA", (639, 240)), "chronicle", ["标题", ""], None)
