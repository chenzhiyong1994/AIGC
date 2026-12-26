"""Exercise caption geometry and cache invalidation on the actual encoded frames."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from shots.render import _caption, get_caption_layout, render
finally:
    sys.path.pop(0)


def system_font():
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    for name in ("arial.ttf", "DejaVuSans.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"):
        try:
            path = Path(ImageFont.truetype(name, 24).path)
        except OSError:
            continue
        if path.is_file():
            return path.resolve()


FONT = system_font()


@unittest.skipUnless(FONT, "requires Pillow and a local TrueType font")
class StudioCaptions(unittest.TestCase):
    def test_first_generation_caption_matches_legacy_raster(self):
        from PIL import Image, ImageDraw, ImageFont

        width, height = 640, 360
        text = "Caption A\nB"
        size = max(12, round(height / 21))
        previous = Image.new("RGBA", (width, height))
        draw = ImageDraw.Draw(previous)
        style = dict(font=ImageFont.truetype(str(FONT), size), align="center", stroke_width=max(1, size // 16))
        left, _, right, bottom = draw.multiline_textbbox((0, 0), text, **style)
        draw.multiline_text(((width-right-left)//2, round(height*.91)-bottom), text, **style,
                            fill="white", stroke_fill="black")
        layout = get_caption_layout(text, FONT, width, height)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "legacy.png"
            _caption(text, FONT, width, height, target, layout)
            with Image.open(target) as current:
                self.assertEqual(current.tobytes(), previous.tobytes())

    def test_default_explicit_position_and_multiline(self):
        default = get_caption_layout("Test", FONT, 1280, 720, {})
        self.assertEqual(default, get_caption_layout("Test", FONT, 1280, 720, dict(x=50, y=87, size=4.8)))
        self.assertEqual(default["size"], 35)
        layout = get_caption_layout("One\nTwo", FONT, 1280, 720, dict(x=30.5, y=24, size=6))
        left, top, right, bottom = layout["box"]
        self.assertAlmostEqual((left + right) / 2, 1280 * .305, delta=1)
        self.assertAlmostEqual((top + bottom) / 2, 720 * .24, delta=1)
        self.assertEqual(layout["size"], 43)
        self.assertGreater(bottom - top, layout["size"])

    def test_invalid_position_size_and_multiline_overflow(self):
        for style in ([], {"left": 3}, {"size": False}, {"x": 0}, {"y": 99}, {"y": None}, {"size": 0},
                      {"x": float("inf")}, {"size": float("nan")}, {"x": "23"}, {"size": 16}):
            with self.subTest(style=style), self.assertRaises(ValueError):
                get_caption_layout("Test", FONT, 640, 360, style)
        for text in ("\t", "A\0B", "A"*200, "A\n"*10 + "B"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                get_caption_layout(text, FONT, 640, 360, {})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires ffmpeg/ffprobe")
    def test_drag_reuse_resize_and_revert_on_encoded_frames(self):
        from PIL import Image

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        source = root / "base.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i",
                        "color=black:s=640x360:r=24", "-frames:v", "12", "-c:v", "libx264", source], check=True)
        shots = [dict(id=f"S{i}", start=4*i, end=4*i+4, source=source.name, sourceStart=4*i) for i in range(3)]
        data = dict(version=1, width=640, height=360, rate="24/1", font=str(FONT), shots=shots)
        shots[1].update(caption="Studio", captionStyle=dict(x=25, y=20, size=7))

        def export(name):
            project = root / "project.json"
            project.write_text(json.dumps(data), encoding="utf-8")
            report = render(project, root / (name + ".mp4"), root / "cache")
            frame = subprocess.check_output(["ffmpeg", "-v", "error", "-i", report["output"],
                                             "-vf", "select=eq(n\\,5)", "-frames:v", "1", "-pix_fmt", "gray",
                                             "-f", "rawvideo", "pipe:1"])
            mask = Image.frombytes("L", (640, 360), frame).point(lambda pixel: 255 if pixel > 150 else 0)
            return report, mask.getbbox()

        first, box = export("first")
        self.assertLess(box[2], 320)
        self.assertLess(box[3], 180)
        shots[0].update(caption="", captionStyle=dict(x=70))
        shots[1]["captionStyle"].update(x=75, y=80)
        moved, box = export("moved")
        self.assertEqual(moved["rendered"], ["S1"])
        self.assertEqual(moved["reused"], ["S0", "S2"])
        self.assertEqual(moved["review"], ["S0", "S1", "S2"])
        self.assertGreater(box[0], 320)
        self.assertGreater(box[1], 180)
        shots[1]["captionStyle"]["size"] = 10
        larger, expanded = export("large")
        self.assertEqual(larger["rendered"], ["S1"])
        self.assertGreater(expanded[2] - expanded[0], box[2] - box[0])
        shots[1]["captionStyle"] = dict(size=7, y=20, x=25)
        reverted, _ = export("reverted")
        self.assertEqual(reverted["rendered"], [])
        self.assertEqual(first["sha256"], reverted["sha256"])
        shots[1]["captionStyle"] = None
        with self.assertRaisesRegex(ValueError, "captionStyle"):
            export("invalid")
        self.assertFalse((root / "invalid.mp4").exists())
