"""Offline unit tests and a real ffmpeg integration check when tools are on PATH."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_media.py"
SPEC = importlib.util.spec_from_file_location("check_media", SCRIPT)
media = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(media)


def fixture():
    return {"format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2"},
            "streams": [{"index": 0, "codec_type": "video", "width": 1280, "height": 720,
                         "avg_frame_rate": "30/1", "r_frame_rate": "30/1", "duration": "5.0",
                         "nb_read_frames": "150", "start_time": "0.0"},
                        {"index": 1, "codec_type": "audio", "duration": "5.0"}],
            "packets": [{"stream_index": 0, "pts_time": str(index / 30), "duration_time": str(1 / 30)}
                        for index in range(150)] +
                       [{"stream_index": 1, "pts_time": "0", "duration_time": "5"}]}


EXPECTED = {"width": 1280, "height": 720, "fps": "30", "duration": "5", "audio": "required"}
FTYP = {"major_brand": "isom", "compatible_brands": ["mp42"], "recognized_mp4": True}


class StructureTests(unittest.TestCase):
    def evaluate(self, data=None, **changes):
        actual, checks = media.evaluate(data or fixture(), dict(EXPECTED, **changes), FTYP)
        return actual, {item["name"]: item for item in checks}

    def test_valid_specs_and_audio(self):
        actual, checks = self.evaluate()
        self.assertTrue(all(item["passed"] for item in checks.values()))
        self.assertEqual(actual["video"]["decoded_frame_count"], 150)

    def test_invalid_numbers_are_rejected(self):
        for value in ("nan", "NaN", "inf", "Infinity", "-1", "0", "1/0", "0/0", "1e1000", "1e-1000"):
            with self.subTest(value=value):
                self.assertIsNone(media.rational(value))
        self.assertEqual(str(media.rational("30000/1001")), "30000/1001")

    def test_missing_duration_uses_observed_packets(self):
        data = fixture()
        del data["streams"][0]["duration"]
        actual, checks = self.evaluate(data)
        self.assertTrue(checks["video_duration"]["passed"])
        self.assertEqual(actual["video"]["duration_source"], "observed packet timeline")

    def test_missing_duration_without_timing_fails(self):
        data = fixture()
        del data["streams"][0]["duration"]
        data["packets"] = []
        _, checks = self.evaluate(data)
        self.assertFalse(checks["video_duration"]["passed"])
        self.assertFalse(checks["audio_policy"]["passed"])

    def test_rational_rate_and_frame_rounding(self):
        data = fixture()
        video = data["streams"][0]
        video["avg_frame_rate"] = "30000/1001"
        video["duration"] = "5.005"
        for packet in data["packets"][:-1]:
            packet["pts_time"] = str(float(packet["pts_time"]) * 1.001)
            packet["duration_time"] = str(1001 / 30000)
        _, checks = self.evaluate(data, fps="30000/1001")
        self.assertTrue(all(item["passed"] for item in checks.values()))

    def test_incorrect_dimensions_rate_count_and_duration_fail(self):
        for field, value, check_name in (("width", 640, "dimensions"),
                                        ("avg_frame_rate", "24/1", "fps"),
                                        ("nb_read_frames", "148", "decoded_frame_count"),
                                        ("nb_read_frames", "N/A", "decoded_frame_count"),
                                        ("duration", "4.5", "video_duration")):
            with self.subTest(field=field, value=value):
                data = fixture()
                data["streams"][0][field] = value
                _, checks = self.evaluate(data)
                self.assertFalse(checks[check_name]["passed"])

    def test_short_audio_fails_even_when_metadata_claims_full_duration(self):
        data = fixture()
        data["packets"][-1]["duration_time"] = "0.2"
        _, checks = self.evaluate(data)
        self.assertFalse(checks["audio_policy"]["passed"])

    def test_delayed_audio_and_audio_gap_fail(self):
        data = fixture()
        data["packets"][-1]["pts_time"] = "1"
        _, checks = self.evaluate(data)
        self.assertFalse(checks["audio_policy"]["passed"])
        data["packets"][-1] = {"stream_index": 1, "pts_time": "0", "duration_time": "2"}
        data["packets"].append({"stream_index": 1, "pts_time": "3", "duration_time": "2"})
        _, checks = self.evaluate(data)
        self.assertFalse(checks["audio_policy"]["passed"])

    def test_missing_audio_packet_duration_fails(self):
        data = fixture()
        del data["packets"][-1]["duration_time"]
        _, checks = self.evaluate(data)
        self.assertFalse(checks["audio_policy"]["passed"])

    def test_missing_presentation_timing_is_not_certified(self):
        data = fixture()
        data["packets"][0]["dts_time"] = data["packets"][0].pop("pts_time")
        _, checks = self.evaluate(data)
        self.assertFalse(checks["video_packet_timing"]["passed"])

    def test_overflowing_packet_timestamps_do_not_emit_nonfinite_json(self):
        data = fixture()
        data["packets"][-1].update(pts_time="1e308", duration_time="1e308")
        actual, checks = self.evaluate(data)
        self.assertFalse(checks["audio_policy"]["passed"])
        json.dumps(actual, allow_nan=False)

    def test_audio_policies(self):
        _, checks = self.evaluate(audio="forbidden")
        self.assertFalse(checks["audio_policy"]["passed"])
        data = fixture()
        data["streams"] = data["streams"][:1]
        self.assertTrue(self.evaluate(data, audio="forbidden")[1]["audio_policy"]["passed"])
        self.assertTrue(self.evaluate(data, audio="optional")[1]["audio_policy"]["passed"])
        self.assertFalse(self.evaluate(data)[1]["audio_policy"]["passed"])

    def test_ftyp_distinguishes_mp4_and_quicktime(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "misleading.mp4"
            for brand, accepted in ((b"isom", True), (b"qt  ", False), (b"avif", False)):
                path.write_bytes(struct.pack(">I4s4sI4s", 20, b"ftyp", brand, 0, b"mp42"))
                self.assertEqual(media.read_ftyp(path)["recognized_mp4"], accepted)
            path.write_bytes(b"this is not a media file")
            with self.assertRaises(ValueError):
                media.read_ftyp(path)

    def test_truncated_boxes_after_valid_ftyp_are_rejected(self):
        ftyp = struct.pack(">I4s4sI4s", 20, b"ftyp", b"isom", 0, b"mp42")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clip.mp4"
            for tail in (b"junk", struct.pack(">I4s", 40, b"free") + b"x",
                         struct.pack(">I4s", 1, b"free") + b"x"):
                with self.subTest(tail=tail):
                    path.write_bytes(ftyp + tail)
                    with self.assertRaises(ValueError):
                        media.read_ftyp(path)

    def test_missing_final_progress_or_adjusted_frames_cannot_pass(self):
        valid = "frame=150\ndup_frames=0\ndrop_frames=0\nprogress=end\n"
        self.assertEqual(media.decoded_frames(valid), 150)
        for incomplete in ("", valid.replace("=end", "=continue"),
                           valid.replace("frame=150", "frame=N/A"),
                           valid.replace("dup_frames=0", "dup_frames=1"),
                           valid.replace("drop_frames=0", "drop_frames=1"),
                           valid.replace("drop_frames=0\n", "")):
            self.assertIsNone(media.decoded_frames(incomplete))

    def test_packet_probe_and_one_strict_decode_map_all_av_and_measure_frames(self):
        data = fixture()
        data["streams"].insert(0, {"index": 3, "codec_type": "video",
                                   "disposition": {"attached_pic": 1}, "nb_read_frames": "1"})
        data["streams"][1]["nb_read_frames"] = "9999"
        progress = "frame=150\ndup_frames=0\ndrop_frames=0\nprogress=end\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "video.mp4"
            path.write_bytes(b"fixture")
            with patch.object(media, "read_ftyp", return_value=FTYP), patch.object(media.shutil, "which", return_value="tool"):
                for diagnostic in ("", "decoder reported an error"):
                    with patch.object(media, "run_tool", side_effect=[
                        subprocess.CompletedProcess([], 0, json.dumps(data), ""),
                        subprocess.CompletedProcess([], 0, progress, diagnostic),
                    ]) as run:
                        result = media.verify(path, EXPECTED)
                        self.assertEqual(result["status"], "fail" if diagnostic else "pass")
                        if not diagnostic:
                            self.assertEqual(result["actual"]["video"]["decoded_frame_count"], 150)
                        probe, decode = [call.args[0] for call in run.call_args_list]
                        self.assertNotIn("-count_frames", probe)
                        self.assertEqual([decode[i+1] for i, arg in enumerate(decode) if arg == "-map"],
                                         ["0:0", "0:3", "0:a?"])
                        self.assertIn("-xerror", decode)

    def test_ffprobe_failure_and_decode_failure_are_not_passes(self):
        good_probe = subprocess.CompletedProcess([], 0, json.dumps(fixture()), "")
        bad_probe = subprocess.CompletedProcess([], 1, "", "broken input")
        bad_decode = subprocess.CompletedProcess([], 1, "", "invalid frame")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "video.mp4"
            path.write_bytes(b"test bytes")
            with patch.object(media, "read_ftyp", return_value=FTYP), patch.object(media.shutil, "which", return_value="tool"):
                with patch.object(media, "run_tool", return_value=bad_probe):
                    result = media.verify(path, EXPECTED)
                    self.assertEqual(result["status"], "fail")
                    self.assertIn("ffprobe failed", result["errors"][0])
                with patch.object(media, "run_tool", side_effect=[good_probe, bad_decode]):
                    result = media.verify(path, EXPECTED)
                    self.assertEqual(result["status"], "fail")
                    self.assertFalse(next(item for item in result["checks"] if item["name"] == "full_decode")["passed"])
                    self.assertEqual(result["review_scope"], "structural-only")
                    self.assertEqual(len(result["sha256"]), 64)

    def test_existing_report_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text("keep this", encoding="utf-8")
            with redirect_stderr(io.StringIO()), patch.object(media, "verify") as verify:
                code = media.main(["missing.mp4", "--width", "1280", "--height", "720", "--fps", "30",
                                   "--duration", "5", "--audio", "optional", "--report", str(path)])
            self.assertEqual(code, 2)
            self.assertEqual(path.read_text(encoding="utf-8"), "keep this")
            verify.assert_not_called()

    def test_cli_rejects_invalid_specs_before_processing(self):
        for flag, invalid in (("--width", "-1"), ("--height", "0"), ("--fps", "NaN"),
                              ("--fps", "1/0"), ("--duration", "Infinity")):
            args = ["missing.mp4", "--width", "1280", "--height", "720", "--fps", "30",
                    "--duration", "5", "--audio", "optional"]
            args[args.index(flag) + 1] = invalid
            with self.subTest(flag=flag, invalid=invalid), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    media.main(args)
                self.assertEqual(raised.exception.code, 2)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not available")
class ActualMediaTests(unittest.TestCase):
    def test_real_short_video_and_audio_policies(self):
        with tempfile.TemporaryDirectory(prefix="video-production-media-test-") as directory:
            clip = Path(directory) / "clip.mp4"
            report = Path(directory) / "report.json"
            command = [shutil.which("ffmpeg"), "-nostdin", "-hide_banner", "-v", "error",
                       "-f", "lavfi", "-i", "color=c=black:s=160x90:r=30:d=1",
                       "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)]
            generated = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(generated.returncode, 0, generated.stderr)
            expected = dict(EXPECTED, width=160, height=90, duration="1")
            result = media.verify(clip, expected)
            self.assertEqual(result["status"], "pass", json.dumps(result, indent=2))
            result = media.verify(clip, dict(expected, audio="forbidden"))
            self.assertEqual(result["status"], "fail")
            with redirect_stdout(io.StringIO()):
                code = media.main([str(clip), "--width", "160", "--height", "90", "--fps", "30",
                                   "--duration", "1", "--audio", "required", "--report", str(report)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["status"], "pass")

    def test_real_truncated_audio_is_detected(self):
        with tempfile.TemporaryDirectory(prefix="video-production-short-audio-test-") as directory:
            clip = Path(directory) / "clip.mp4"
            command = [shutil.which("ffmpeg"), "-nostdin", "-hide_banner", "-v", "error",
                       "-f", "lavfi", "-i", "color=c=black:s=160x90:r=30:d=1",
                       "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.2",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)]
            generated = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(generated.returncode, 0, generated.stderr)
            result = media.verify(clip, dict(EXPECTED, width=160, height=90, duration="1"))
            self.assertEqual(result["status"], "fail")
            policy = next(item for item in result["checks"] if item["name"] == "audio_policy")
            self.assertFalse(policy["passed"])


if __name__ == "__main__":
    unittest.main()
