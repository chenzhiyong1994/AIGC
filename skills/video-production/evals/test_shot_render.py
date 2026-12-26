"""Check incremental exports against real frame identities, without using private footage."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from shots.render import render
finally:
    sys.path.pop(0)


def ffmpeg(*args, data=None):
    task = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", *map(str, args)],
                          input=data, capture_output=True)
    if task.returncode:
        raise RuntimeError(task.stderr.decode("utf8", "replace"))
    return task.stdout


def footage(path, *, rate=24, reverse=False, variable=False):
    # Frame i has a unique luminance. Time-shifts, repetition and silent padding
    # fail the decoded pixel checks even if the container advertises enough frames.
    levels = [16 + 9*i for i in range(24)]
    if reverse:
        levels.reverse()
    filters = "format=yuv420p"
    if variable:
        filters += ",setpts='PTS+gte(N,12)*2'"
    data = b"".join(bytes([value])*64*48 for value in levels)
    ffmpeg("-f", "rawvideo", "-pix_fmt", "gray", "-s", "64x48", "-r", rate, "-i", "pipe:0",
           "-vf", filters, "-fps_mode", "passthrough", "-c:v", "libx264", "-qp", "0", path, data=data)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires ffmpeg/ffprobe")
class ShotRenderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "缓存 新"
        self.project = self.root / "工程.json"
        self.source = self.root / "源片 1.mp4"
        self.data = dict(version=1, width=64, height=48, rate="24/1", shots=[
            dict(id=f"S{i}", start=i*4, end=(i+1)*4, source=self.source.name, sourceStart=i*4)
            for i in range(5)
        ])

    def export(self, name):
        self.project.write_text(json.dumps(self.data), encoding="utf-8")
        return render(self.project, self.root / f"{name}.mp4", self.cache)

    def assert_frames(self, result, indices):
        data = ffmpeg("-i", result["output"], "-fps_mode", "passthrough",
                      "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1")
        actual = data[24*64+32::64*48]
        self.assertEqual(len(actual), len(indices))
        for value, i in zip(actual, indices):
            self.assertAlmostEqual(value, 16+i*9, delta=3)

    def test_cut_shift_revert_corruption_and_cold_equivalence(self):
        footage(self.source)
        first = self.export("first")
        self.assertEqual(len(first["rendered"]), 5)
        self.assert_frames(first, range(20))
        self.data["shots"][2]["sourceStart"] += 1
        changed = self.export("changed")
        self.assertEqual(changed["rendered"], ["S2"])
        self.assertEqual(changed["review"], ["S1", "S2", "S3"])
        self.assertEqual(changed["overlaps"], [dict(shots=["S2", "S3"], first=12, end=13)])
        self.assert_frames(changed, [*range(8), *range(9, 13), *range(12, 20)])
        cold = render(self.project, self.root/"cold.mp4", self.root/"cold-cache")
        self.assertEqual(cold["sha256"], changed["sha256"])
        self.data["shots"][2]["sourceStart"] -= 1
        reverted = self.export("reverted")
        self.assertEqual(reverted["rendered"], [])
        self.assertEqual(reverted["review"], changed["review"])
        self.assertEqual(reverted["sha256"], first["sha256"])
        for chunk in self.cache.rglob("*.mp4"):
            chunk.write_bytes(b"broken")
        repaired = self.export("repaired")
        self.assertEqual(len(repaired["rendered"]), 5)
        self.assertEqual(repaired["sha256"], first["sha256"])
        with self.assertRaises(FileExistsError):
            self.export("first")
        self.assertEqual(first["sha256"], hashlib.sha256(Path(first["output"]).read_bytes()).hexdigest())

    def test_shared_source_changes_and_audio_only_reuse(self):
        footage(self.source)
        other = self.root / "other.mp4"
        footage(other, reverse=True)
        for index in [0, 4]:
            self.data["shots"][index].update(source=other.name, boundSha256=hashlib.sha256(other.read_bytes()).hexdigest())
        first = self.export("first")
        self.assertEqual(first["changedSinceBinding"], [])
        self.assertEqual(first["dependencies"][str(other.resolve())], ["S0", "S4"])
        fresh = self.root / "fresh.mp4"
        footage(fresh, rate=30)
        fresh.replace(other)
        result = self.export("changed")
        self.assertEqual(result["changedSinceBinding"], ["S0", "S4"])
        self.assertEqual(result["rendered"], ["S0", "S4"])
        self.assertEqual(result["resampled"], ["S0", "S4"])
        self.assertEqual(result["review"], ["S0", "S1", "S3", "S4"])
        ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000", "-t", "1", self.root/"silent.wav")
        self.data["audio"] = "silent.wav"
        with_audio = self.export("audio")
        self.assertTrue(with_audio["audioChanged"])
        self.assertEqual(with_audio["rendered"], [])
        self.assertEqual(with_audio["review"], [])
        self.assertEqual(with_audio["validation"]["actual"]["audio_stream_count"], 1)

    def test_explicit_decoded_frame_clock_and_errors(self):
        footage(self.source, variable=True)
        with self.assertRaisesRegex(ValueError, "恒定帧率"):
            self.export("vfr")
        for shot in self.data["shots"]:
            shot["clock"] = "frames"
        result = self.export("reclocked")
        self.assertEqual(len(result["reclocked"]), 5)
        self.assert_frames(result, range(20))
        last = self.data["shots"][-1]
        for key, value in (("id", "S0"), ("start", 17), ("sourceStart", -1), ("sourceStart", 21),
                           ("caption", "No font"), ("clock", "unknown")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                old = last.get(key)
                last[key] = value
                self.export("invalid")
            if old is None:
                del last[key]
            else:
                last[key] = old
        self.assertFalse((self.root/"invalid.mp4").exists())

    def test_normalize_before_trim_honors_vfr_gap(self):
        footage(self.source, variable=True)
        for shot in self.data["shots"]:
            shot["clock"] = "normalized"
        result = self.export("normalized")
        self.assertEqual(result["normalized"], [f"S{i}" for i in range(5)])
        self.assert_frames(result, [*range(12), 11, 11, *range(12, 18)])
        self.data["shots"][-1]["sourceStart"] = 24
        with self.assertRaises(ValueError):
            self.export("overrun")
        self.assertFalse((self.root/"overrun.mp4").exists())

    def test_fractional_rate_and_real_time_sampling(self):
        footage(self.source, rate="24000/1001")
        self.data["rate"] = "30000/1001"
        self.data["shots"] = [dict(id="a", start=0, end=10, source=self.source.name, sourceStart=2),
                              dict(id="b", start=10, end=20, source=self.source.name, sourceStart=12)]
        result = self.export("ntsc")
        self.assertEqual(result["resampled"], ["a", "b"])
        self.assert_frames(result, [start+i*4//5 for start in (2, 12) for i in range(10)])

    def test_mid_render_edit_cannot_publish_cache_or_output(self):
        from shots.render import _draw

        footage(self.source)
        self.data["shots"] = self.data["shots"][:1]

        def change_source(*args):
            _draw(*args)
            self.source.write_bytes(b"new user edit")

        with patch("shots.render._draw", change_source), self.assertRaisesRegex(ValueError, "发生变化"):
            self.export("bad")
        self.assertEqual(self.source.read_bytes(), b"new user edit")
        self.assertFalse((self.root/"bad.mp4").exists())
        self.assertEqual(list(self.cache.rglob("*.mp4")), [])
