"""Exercise the actual probe + decoder on disposable videos; no previous works required."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "shots" / "detect.py"
READY = all(shutil.which(name) for name in ("ffmpeg", "ffprobe")) and all(
    importlib.util.find_spec(name) for name in ("numpy", "cv2"))
if READY:
    import numpy as np

    spec = importlib.util.spec_from_file_location("shot_detect", SCRIPT)
    detect = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(detect)


@unittest.skipUnless(READY, "needs ffmpeg, ffprobe and the video analysis environment (numpy + cv2)")
class DetectTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.video = Path(folder.name) / "镜头 测试.mp4"

    def encode(self, frames, *extra):
        stream = b"".join(rgb if isinstance(rgb, bytes) else bytes(rgb) * (96 * 54) for rgb in frames)
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo",
            "-pix_fmt", "rgb24", "-s", "96x54", "-r", "24000/1001", "-i", "pipe:0",
            *extra, "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", self.video,
        ], input=stream, check=True)

    def test_short_insert_flash_and_manual_boundaries(self):
        a, b, c = (180, 0, 0), (0, 180, 0), (0, 0, 180)
        self.encode([a]*9 + [(255, 255, 255)] + [a]*8 + [b]*2 + [c]*9)
        data = detect.analyze(self.video)
        json.dumps(data, allow_nan=False)
        self.assertEqual((data["frames"], data["width"], data["height"]), (29, 96, 54))
        self.assertEqual(data["rate"], "24000/1001")
        self.assertEqual(data["detectedCuts"], [18, 20])
        self.assertEqual([(s["start"], s["end"]) for s in data["shots"]], [(0, 18), (18, 20), (20, 29)])
        self.assertLess(data["shots"][-1]["motion"], .1)
        self.assertGreater(data["shots"][-1]["color"][2], 170)
        self.assertTrue(any((e["start"], e["end"]) == (9, 10) for e in data["events"]))
        override = detect.analyze(self.video, cuts=[18])
        self.assertEqual(override["detectedCuts"], [18, 20])
        self.assertEqual([s["start"] for s in override["shots"]], [0, 18])
        self.assertEqual(len(detect.analyze(self.video, cuts=[])["shots"]), 1)

    def test_smooth_ramp_is_not_split(self):
        self.encode([(n, n, n) for n in range(0, 250, 10)])
        data = detect.analyze(self.video)
        self.assertEqual(len(data["shots"]), 1)
        self.assertGreater(data["shots"][0]["motion"], 5)
        self.assertTrue(any(event["end"] - event["start"] >= 15 for event in data["events"]))

    def test_sustained_pan_is_motion_not_cuts(self):
        texture = np.random.default_rng(42).integers(0, 256, (54, 96, 3), np.uint8)
        self.encode(np.roll(texture, i, axis=1).tobytes() for i in range(30))
        shot, = detect.analyze(self.video)["shots"]
        self.assertEqual(shot["direction"], "向右")
        self.assertGreater(shot["motion"], 5)

    def test_one_frame_and_bad_options(self):
        self.encode([(0, 0, 0)])
        shot, = detect.analyze(self.video)["shots"]
        self.assertEqual((shot["start"], shot["end"], shot["motion"], shot["peak"]), (0, 1, 0., 0))
        for bad in ([0], [1], [-1], [False], [0.4]):
            with self.assertRaises(ValueError):
                detect.analyze(self.video, cuts=bad)
        for bad in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                detect.analyze(self.video, sensitivity=bad)

    def test_vfr_rejected_instead_of_false_alignment(self):
        self.encode([(20, 20, 20)] * 24, "-vf", "select='not(eq(n,7))'", "-fps_mode", "passthrough")
        with self.assertRaisesRegex(ValueError, "帧率"):
            detect.analyze(self.video)


if __name__ == "__main__":
    unittest.main()
