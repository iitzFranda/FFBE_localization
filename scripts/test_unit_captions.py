import hashlib
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from build_unit_captions import CAPTIONS, GUIDES, GUIDE_FILES, PACKS, checked_tile, cover_label, localize_guide, paint_diagrams, render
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
            for item in spec.get("diagrams", ()):
                left, top, right, bottom, size, text = item[:6]
                self.assertTrue(0 <= left < right <= 640 and 168 < top < bottom < 755)
                self.assertGreaterEqual(size, 10)
                self.assertEqual(text, to_fullwidth_display(text))
                self.assertNotIn("觉醒雷因", text)
        names = [item[5] for item in guides["tuto4000_6.png"]["diagrams"]]
        self.assertEqual(names.count("雷因（觉醒）"), 3)
        self.assertIn("猎豹", names)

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

    def test_diagram_labels_require_fullwidth_and_stay_inside_the_page(self):
        image = Image.new("RGBA", (640, 755), "#04102d")
        paint_diagrams(image, {"diagrams": [[80, 340, 140, 364, 12, "首页"]]},
                       Path(r"C:/Windows/Fonts/NotoSansSC-VF.ttf"))
        with self.assertRaisesRegex(ValueError, "Invalid diagram text"):
            paint_diagrams(image, {"diagrams": [[80, 340, 140, 364, 12, "Home"]]}, None)
        with self.assertRaisesRegex(ValueError, "outside page"):
            paint_diagrams(image, {"diagrams": [[80, 20, 140, 40, 12, "首页"]]}, None)

    def test_cover_label_erases_bright_lettering_without_flattening_the_tile(self):
        image = Image.new("RGBA", (40, 24), (12, 28, 64, 255))
        image.paste((18, 40, 88, 255), (0, 0, 40, 8))
        for x in range(8, 32):
            image.putpixel((x, 12), (240, 240, 240, 255))
            image.putpixel((x, 13), (230, 230, 230, 255))
        cover_label(image, (6, 10, 34, 16))
        leftover = [image.getpixel((x, 12))[:3] for x in range(8, 32)]
        self.assertTrue(all(max(pixel) < 120 for pixel in leftover))
        self.assertEqual(image.getpixel((2, 2))[:3], (18, 40, 88))

    def test_cover_label_erases_gold_lettering_on_mixed_art(self):
        image = Image.new("RGBA", (48, 28), (18, 18, 22, 255))
        image.paste((236, 236, 236, 255), (0, 0, 24, 28))
        for x in range(8, 40):
            image.putpixel((x, 12), (214, 168, 42, 255))
            image.putpixel((x, 13), (36, 28, 12, 255))
        cover_label(image, (4, 8, 44, 18))
        leftover = [image.getpixel((x, 12))[:3] for x in range(8, 40)]
        self.assertTrue(all(pixel[0] < 180 or pixel[2] > 80 for pixel in leftover))
        self.assertEqual(image.getpixel((2, 2))[:3], (236, 236, 236))

    def test_cover_label_erases_thick_white_strokes(self):
        image = Image.new("RGBA", (36, 22), (16, 28, 58, 255))
        for y in range(8, 14):
            for x in range(8, 28):
                image.putpixel((x, y), (255, 255, 255, 255))
        cover_label(image, (6, 6, 30, 16))
        leftover = [image.getpixel((x, y))[:3] for y in range(8, 14) for x in range(8, 28)]
        self.assertTrue(all(max(pixel) < 120 for pixel in leftover))
        self.assertEqual(image.getpixel((2, 2))[:3], (16, 28, 58))

    def test_cover_label_erases_outlined_white_lettering_on_pale_cloth(self):
        image = Image.new("RGBA", (52, 28), (214, 216, 220, 255))
        image.paste((236, 238, 242, 255), (0, 0, 52, 10))
        for y in range(12, 20):
            for x in range(10, 42):
                image.putpixel((x, y), (18, 18, 20, 255))
        for y in range(13, 19):
            for x in range(12, 40):
                image.putpixel((x, y), (246, 246, 248, 255))
        cover_label(image, (8, 10, 44, 22))
        leftover = [image.getpixel((x, y))[:3] for y in range(12, 20) for x in range(10, 42)]
        self.assertTrue(all(max(pixel) > 160 and min(pixel) < 230 for pixel in leftover))
        self.assertEqual(image.getpixel((2, 2))[:3], (236, 238, 242))

    def test_cover_label_keeps_pale_highlights_beside_outlined_letters(self):
        image = Image.new("RGBA", (56, 30), (238, 237, 237, 255))
        image.paste((23, 23, 23, 255), (0, 0, 18, 30))
        for y in range(12, 20):
            for x in range(24, 48):
                image.putpixel((x, y), (18, 18, 20, 255))
        for y in range(13, 19):
            for x in range(26, 46):
                image.putpixel((x, y), (246, 246, 248, 255))
        cover_label(image, (20, 8, 52, 24))
        restored = [image.getpixel((x, y))[:3] for y in range(12, 20) for x in range(24, 48)]
        self.assertTrue(all(min(pixel) > 180 for pixel in restored))
        self.assertEqual(image.getpixel((4, 4))[:3], (23, 23, 23))
        self.assertEqual(image.getpixel((50, 4))[:3], (238, 237, 237))

    def test_cover_label_keeps_button_fill_around_white_lettering(self):
        image = Image.new("RGBA", (48, 28), (8, 16, 36, 255))
        image.paste((28, 92, 188, 255), (6, 4, 42, 24))
        image.paste((210, 214, 230, 255), (6, 4, 42, 6))
        image.paste((210, 214, 230, 255), (6, 22, 42, 24))
        for x in range(14, 34):
            image.putpixel((x, 13), (246, 246, 248, 255))
            image.putpixel((x, 14), (236, 236, 240, 255))
        cover_label(image, (6, 4, 42, 24))
        leftover = [image.getpixel((x, 13))[:3] for x in range(14, 34)]
        self.assertTrue(all(max(pixel) < 210 for pixel in leftover))
        self.assertEqual(image.getpixel((10, 10))[:3], (28, 92, 188))
        self.assertEqual(image.getpixel((10, 4))[:3], (210, 214, 230))
        self.assertEqual(image.getpixel((2, 2))[:3], (8, 16, 36))

    def test_cover_label_keeps_gold_chrome_beside_white_lettering(self):
        image = Image.new("RGBA", (56, 28), (10, 18, 40, 255))
        image.paste((196, 148, 42, 255), (4, 22, 52, 26))
        for x in range(16, 40):
            image.putpixel((x, 12), (242, 242, 244, 255))
            image.putpixel((x, 13), (230, 230, 234, 255))
        cover_label(image, (6, 8, 50, 26))
        leftover = [image.getpixel((x, 12))[:3] for x in range(16, 40)]
        self.assertTrue(all(max(pixel) < 140 for pixel in leftover))
        self.assertEqual(image.getpixel((10, 23))[:3], (196, 148, 42))
        self.assertEqual(image.getpixel((2, 2))[:3], (10, 18, 40))

    def test_cover_label_erases_white_lettering_beside_pale_cloth(self):
        image = Image.new("RGBA", (64, 32), (12, 24, 56, 255))
        image.paste((232, 234, 238, 255), (40, 0, 64, 32))
        for x in range(8, 32):
            image.putpixel((x, 14), (244, 244, 246, 255))
            image.putpixel((x, 15), (228, 228, 232, 255))
        cover_label(image, (4, 8, 38, 22))
        leftover = [image.getpixel((x, 14))[:3] for x in range(8, 32)]
        self.assertTrue(all(max(pixel) < 140 for pixel in leftover))
        self.assertEqual(image.getpixel((50, 16))[:3], (232, 234, 238))
        self.assertEqual(image.getpixel((2, 2))[:3], (12, 24, 56))

    def test_cover_label_erases_green_bonus_numbers(self):
        image = Image.new("RGBA", (48, 22), (8, 20, 52, 255))
        for x in range(10, 36):
            image.putpixel((x, 10), (46, 196, 72, 255))
            image.putpixel((x, 11), (38, 168, 64, 255))
        cover_label(image, (6, 6, 40, 16))
        leftover = [image.getpixel((x, 10))[:3] for x in range(10, 36)]
        self.assertTrue(all(pixel[1] < 120 for pixel in leftover))
        self.assertEqual(image.getpixel((2, 2))[:3], (8, 20, 52))

    def test_cover_label_erases_gray_tab_lettering(self):
        image = Image.new("RGBA", (56, 24), (10, 18, 40, 255))
        image.paste((18, 42, 78, 255), (4, 4, 52, 20))
        for x in range(14, 42):
            image.putpixel((x, 11), (168, 172, 176, 255))
            image.putpixel((x, 12), (154, 158, 162, 255))
        cover_label(image, (6, 6, 50, 18))
        leftover = [image.getpixel((x, 11))[:3] for x in range(14, 42)]
        self.assertTrue(all(max(pixel) < 140 for pixel in leftover))
        self.assertEqual(image.getpixel((8, 8))[:3], (18, 42, 78))
        self.assertEqual(image.getpixel((2, 2))[:3], (10, 18, 40))

    def test_cover_label_erases_tall_outlined_title_lettering(self):
        image = Image.new("RGBA", (120, 48), (18, 42, 96, 255))
        for y in range(10, 38):
            for x in range(18, 102):
                image.putpixel((x, y), (16, 28, 64, 255))
        for y in range(12, 36):
            for x in range(22, 98):
                image.putpixel((x, y), (246, 246, 248, 255))
        cover_label(image, (8, 6, 112, 42))
        leftover = [image.getpixel((x, y))[:3] for y in range(12, 36) for x in range(22, 98)]
        self.assertTrue(all(max(pixel) < 160 for pixel in leftover))
        self.assertEqual(image.getpixel((4, 4))[:3], (18, 42, 96))

    def test_cover_label_erases_square_gold_banner_letters(self):
        image = Image.new("RGBA", (96, 48), (8, 10, 16, 255))
        for y in range(10, 38):
            for x in range(16, 44):
                image.putpixel((x, y), (18, 16, 12, 255))
            for x in range(52, 80):
                image.putpixel((x, y), (18, 16, 12, 255))
        for y in range(12, 36):
            for x in range(18, 42):
                image.putpixel((x, y), (214, 168, 42, 255))
            for x in range(54, 78):
                image.putpixel((x, y), (214, 168, 42, 255))
        cover_label(image, (8, 6, 88, 42))
        leftover = [image.getpixel((x, 24))[:3] for x in list(range(18, 42)) + list(range(54, 78))]
        self.assertTrue(all(pixel[0] < 160 or pixel[2] > 80 for pixel in leftover))
        self.assertEqual(image.getpixel((2, 2))[:3], (8, 10, 16))

    def test_cover_label_keeps_map_icon_while_erasing_outlined_letters(self):
        image = Image.new("RGBA", (96, 64), (36, 92, 118, 255))
        image.paste((48, 128, 168, 255), (0, 0, 96, 28))
        image.paste((210, 214, 220, 255), (8, 8, 36, 36))
        image.paste((18, 22, 28, 255), (10, 10, 34, 34))
        for y in range(40, 54):
            for x in range(40, 84):
                image.putpixel((x, y), (16, 20, 28, 255))
        for y in range(42, 52):
            for x in range(42, 82):
                image.putpixel((x, y), (246, 246, 248, 255))
        cover_label(image, (4, 4, 92, 60))
        leftover = [image.getpixel((x, y))[:3] for y in range(42, 52) for x in range(42, 82)]
        self.assertTrue(all(max(pixel) < 170 for pixel in leftover))
        self.assertEqual(image.getpixel((20, 20))[:3], (18, 22, 28))
        self.assertEqual(image.getpixel((8, 8))[:3], (210, 214, 220))
        self.assertEqual(image.getpixel((70, 12))[:3], (48, 128, 168))

    def test_cover_label_restores_photo_cloth_after_outlined_letters(self):
        image = Image.new("RGBA", (120, 56), (214, 216, 220, 255))
        image.paste((92, 118, 156, 255), (0, 28, 120, 56))
        image.paste((18, 18, 20, 255), (16, 12, 104, 40))
        for y in range(16, 36):
            for x in range(20, 100):
                image.putpixel((x, y), (246, 246, 248, 255))
        cover_label(image, (8, 8, 112, 44))
        shirt = [image.getpixel((x, 18))[:3] for x in range(24, 96)]
        denim = [image.getpixel((x, 34))[:3] for x in range(24, 96)]
        self.assertTrue(all(min(pixel) > 170 for pixel in shirt))
        self.assertTrue(all(pixel[2] > pixel[0] + 8 for pixel in denim))
        self.assertEqual(image.getpixel((4, 4))[:3], (214, 216, 220))
