#!/usr/bin/env python3
"""Validate real MP4 structure with ffprobe/ffmpeg; never certify sensory quality."""

from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from typing import Any


MP4_BRANDS = {"isom", "mp41", "mp42", "avc1", "dash", "M4V ", "M4VH", "M4VP", "MSNV", "F4V "}


def rational(value: Any) -> Fraction | None:
    """Only finite, strictly positive numbers represent rates or durations."""
    try:
        result = Fraction(str(value))
        converted = float(result)
        return result if result > 0 and converted > 0 and math.isfinite(converted) else None
    except (ValueError, ZeroDivisionError, OverflowError, TypeError):
        return None


def number(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def positive_int(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if result <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return result


def positive_rational(value: str) -> Fraction:
    result = rational(value)
    if result is None:
        raise argparse.ArgumentTypeError("must be a finite positive number or rational (e.g. 30000/1001)")
    return result


def check(name: str, passed: bool, **details: Any) -> dict[str, Any]:
    return {"name": name, "passed": bool(passed), "details": details}


def mp4_brand(brand: str) -> bool:
    return brand in MP4_BRANDS or (len(brand) == 4 and brand.startswith("iso") and brand[3].isdigit())


def read_ftyp(path: Path) -> dict[str, Any]:
    """Read top-level ISO BMFF headers, seeking over payloads instead of loading them."""
    size = path.stat().st_size
    ftyp = None
    with path.open("rb") as source:
        while source.tell() < size:
            offset = source.tell()
            prefix = source.read(8)
            if len(prefix) != 8:
                raise ValueError("truncated top-level MP4 box header")
            box_size, kind = struct.unpack(">I4s", prefix)
            header_size = 8
            if box_size == 1:
                extended = source.read(8)
                if len(extended) != 8:
                    raise ValueError("truncated extended MP4 box header")
                box_size = struct.unpack(">Q", extended)[0]
                header_size = 16
            elif box_size == 0:
                box_size = size - offset
            if box_size < header_size or offset + box_size > size:
                raise ValueError("invalid or truncated top-level MP4 box")
            if kind == b"ftyp":
                if ftyp is not None:
                    raise ValueError("duplicate MP4 ftyp box")
                payload_size = box_size - header_size
                if payload_size < 8 or payload_size > 65536 or payload_size % 4:
                    raise ValueError("invalid MP4 ftyp payload")
                payload = source.read(payload_size)
                major = payload[:4].decode("ascii", errors="replace")
                compatible = [payload[index:index + 4].decode("ascii", errors="replace")
                              for index in range(8, len(payload), 4)]
                # QuickTime, 3GPP, HEIF and AVIF are not certified as an MP4 export.
                supported = mp4_brand(major)
                ftyp = {"major_brand": major, "compatible_brands": compatible, "recognized_mp4": supported}
            source.seek(offset + box_size)
    if ftyp is not None:
        return ftyp
    raise ValueError("no ISO BMFF ftyp box found")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def timeline(packets: list[dict[str, Any]], stream_index: int) -> dict[str, Any]:
    intervals: list[tuple[float, float]] = []
    missing_timing = 0
    dts_fallbacks = 0
    for packet in packets:
        if packet.get("stream_index") != stream_index:
            continue
        start = number(packet.get("pts_time"))
        if start is None:
            start = number(packet.get("dts_time"))
            dts_fallbacks += start is not None
        duration = number(packet.get("duration_time"))
        if start is None or duration is None or duration <= 0 or not math.isfinite(start + duration):
            missing_timing += 1
            continue
        intervals.append((start, start + duration))
    intervals.sort()
    if not intervals:
        return {"available": False, "packet_count": 0, "missing_timing": missing_timing,
                "dts_fallbacks": dts_fallbacks}
    end = intervals[0][1]
    gaps: list[tuple[float, float]] = []
    for start, finish in intervals[1:]:
        if start > end + 0.000002:
            gaps.append((end, start))
        end = max(end, finish)
    span = end - intervals[0][0]
    return {"available": missing_timing == 0 and math.isfinite(span), "packet_count": len(intervals),
            "missing_timing": missing_timing, "dts_fallbacks": dts_fallbacks,
            "start": intervals[0][0], "end": end, "duration": span if math.isfinite(span) else None,
            "gaps": gaps}


def stream_duration(stream: dict[str, Any], timing: dict[str, Any]) -> tuple[float | None, str | None]:
    duration = number(stream.get("duration"))
    if duration is not None and duration > 0:
        return duration, "stream.duration"
    ticks, time_base = number(stream.get("duration_ts")), rational(stream.get("time_base"))
    if ticks is not None and ticks > 0 and time_base is not None:
        derived = ticks * float(time_base)
        if math.isfinite(derived) and derived > 0:
            return derived, "stream.duration_ts * time_base"
    if timing.get("available"):
        return timing["duration"], "observed packet timeline"
    return None, None


def evaluate(probe: dict[str, Any], expected: dict[str, Any], ftyp: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    streams = probe.get("streams", [])
    if not isinstance(streams, list) or not all(isinstance(stream, dict) for stream in streams):
        raise ValueError("ffprobe streams must be an array of objects")
    packets = probe.get("packets", [])
    if not isinstance(packets, list) or not all(isinstance(packet, dict) for packet in packets):
        raise ValueError("ffprobe packets must be an array of objects")
    videos = [stream for stream in streams if stream.get("codec_type") == "video"
              and not stream.get("disposition", {}).get("attached_pic")]
    audios = [stream for stream in streams if stream.get("codec_type") == "audio"]
    container = probe.get("format", {})
    if not isinstance(container, dict):
        raise ValueError("ffprobe format must be an object")
    formats = str(container.get("format_name", "")).split(",")
    checks = [check("mp4_container", "mp4" in formats and bool(ftyp.get("recognized_mp4")),
                    format_name=container.get("format_name"), **ftyp),
              check("single_video_stream", len(videos) == 1, count=len(videos))]
    actual: dict[str, Any] = {"container": container.get("format_name"), "ftyp": ftyp,
                              "video_stream_count": len(videos), "audio_stream_count": len(audios)}
    if not videos:
        checks.append(check("audio_policy", expected["audio"] != "required" and
                            (expected["audio"] != "forbidden" or not audios), policy=expected["audio"]))
        return actual, checks

    video = videos[0]
    timing = timeline(packets, video.get("index", -1))
    rate = rational(video.get("avg_frame_rate"))
    rate_source = "avg_frame_rate"
    if rate is None:
        rate = rational(video.get("r_frame_rate"))
        rate_source = "r_frame_rate"
    duration, duration_source = stream_duration(video, timing)
    frames = number(video.get("nb_read_frames"))
    frame_count = int(frames) if frames is not None and frames > 0 and frames.is_integer() else None
    target_rate = Fraction(expected["fps"])
    target_duration = Fraction(expected["duration"])
    frame_seconds = 1 / float(target_rate)
    if not math.isfinite(frame_seconds):
        raise ValueError("FPS is too small to represent a finite frame duration")
    # At most one frame of endpoint rounding, plus timestamp text precision.
    tolerance = frame_seconds + 0.000002
    wanted_frames = math.floor(target_rate * target_duration + Fraction(1, 2))
    start = timing.get("start") if timing.get("available") else number(video.get("start_time"))
    end = start + duration if start is not None and duration is not None else None
    if end is not None and not math.isfinite(end):
        end = None
    actual["video"] = {"index": video.get("index"), "codec": video.get("codec_name"),
                       "width": video.get("width"), "height": video.get("height"),
                       "fps": str(rate) if rate is not None else None, "fps_source": rate_source,
                       "decoded_frame_count": frame_count, "duration": duration,
                       "duration_source": duration_source, "start": start, "end": end,
                       "packet_timeline": timing}
    checks.extend([
        check("dimensions", video.get("width") == expected["width"] and video.get("height") == expected["height"],
              expected=[expected["width"], expected["height"]], actual=[video.get("width"), video.get("height")]),
        check("fps", rate is not None and abs(float(rate - target_rate)) <= max(0.000001, float(target_rate) * 0.00001),
              expected=str(target_rate), actual=str(rate) if rate is not None else None, source=rate_source),
        check("decoded_frame_count", frame_count is not None and abs(frame_count - wanted_frames) <= 1,
              expected=wanted_frames, actual=frame_count, tolerance_frames=1),
        check("video_duration", duration is not None and abs(duration - float(target_duration)) <= tolerance,
              expected=float(target_duration), actual=duration, source=duration_source, tolerance_seconds=tolerance),
        check("frame_duration_consistency", frame_count is not None and duration is not None and rate is not None
              and abs(frame_count / float(rate) - duration) <= tolerance,
              frame_count=frame_count, duration=duration, tolerance_seconds=tolerance),
        check("video_packet_timing", timing.get("available", False) and timing.get("dts_fallbacks", 0) == 0
              and duration is not None and abs(timing.get("duration", 0) - duration) <= tolerance,
              available=timing.get("available", False), packet_duration=timing.get("duration"),
              video_duration=duration, missing_timing=timing.get("missing_timing"),
              dts_fallbacks=timing.get("dts_fallbacks"), tolerance_seconds=tolerance),
    ])
    audio_results = []
    for stream in audios:
        audio_timing = timeline(packets, stream.get("index", -1))
        gaps = audio_timing.get("gaps", [])
        # Only gaps intersecting the picture interval affect coverage.
        relevant_gaps = [max(0.0, min(gap_end, end) - max(gap_start, start))
                         for gap_start, gap_end in gaps] if start is not None and end is not None else []
        largest_gap = max(relevant_gaps, default=0)
        covers = (start is not None and end is not None and audio_timing.get("available", False)
                  and audio_timing["start"] <= start + tolerance
                  and audio_timing["end"] >= end - tolerance and largest_gap <= tolerance)
        audio_results.append({"index": stream.get("index"), "codec": stream.get("codec_name"),
                              "packet_timeline": audio_timing, "covers_video": bool(covers),
                              "largest_gap_within_video": largest_gap})
    policy = expected["audio"]
    audio_ok = policy == "optional" or (policy == "forbidden" and not audios) or (
        policy == "required" and any(item["covers_video"] for item in audio_results))
    actual["audio"] = audio_results
    checks.append(check("audio_policy", audio_ok, policy=policy,
                        audio_stream_count=len(audios), fully_covering_streams=[item["index"] for item in audio_results if item["covers_video"]],
                        tolerance_seconds=tolerance))
    return actual, checks


def run_tool(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite value in ffprobe JSON: {value}")


def decoded_frames(progress: str) -> int | None:
    """Trust only the final complete progress block from the passthrough null output."""
    block: dict[str, str] = {}
    for line in progress.splitlines():
        key, sep, value = line.partition("=")
        if not sep:
            continue
        if key == "progress":
            if value == "end":
                frames = block.get("frame", "").strip()
                if (frames.isascii() and frames.isdigit() and
                        block.get("dup_frames") == "0" and block.get("drop_frames") == "0"):
                    return int(frames)
                return None
            block.clear()
        else:
            block[key] = value
    return None


def verify(path: Path, expected: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {"schema_version": 1, "status": "fail", "source": str(path),
                              "review_scope": "structural-only", "review_notice": "not visually or audibly reviewed",
                              "visual_review": "not performed", "auditory_review": "not performed",
                              "expected": expected, "actual": {}, "checks": [], "errors": []}
    try:
        if not path.is_file():
            raise ValueError("input is not a readable file")
        before = path.stat()
        result["sha256"] = sha256_file(path)
        result["size_bytes"] = before.st_size
        ftyp = read_ftyp(path)
        probe_exe, decode_exe = shutil.which("ffprobe"), shutil.which("ffmpeg")
        if not probe_exe or not decode_exe:
            raise ValueError("ffprobe and ffmpeg must both be available on PATH")
        probe = run_tool([probe_exe, "-v", "error", "-show_packets",
                          "-show_entries", "packet=stream_index,pts_time,dts_time,duration_time",
                          "-show_streams", "-show_format", "-of", "json", str(path)])
        result["checks"].append(check("ffprobe", probe.returncode == 0 and not probe.stderr.strip(), exit_code=probe.returncode,
                                        diagnostic=probe.stderr.strip()[:2000]))
        if probe.returncode or probe.stderr.strip():
            raise ValueError("ffprobe failed; metadata is not accepted")
        try:
            metadata = json.loads(probe.stdout, parse_constant=reject_json_constant)
        except (ValueError, TypeError) as exc:
            raise ValueError("ffprobe returned invalid JSON") from exc
        if not isinstance(metadata, dict):
            raise ValueError("ffprobe JSON root must be an object")
        # FFmpeg reports the first output video's frame count. Keep every video,
        # including cover art, but map the presentation stream first.
        streams = metadata.get("streams")
        if not isinstance(streams, list) or not all(isinstance(s, dict) for s in streams):
            raise ValueError("ffprobe streams must be an array of objects")
        videos = sorted((s for s in streams if s.get("codec_type") == "video"),
                        key=lambda s: bool(s.get("disposition", {}).get("attached_pic")))
        maps = []
        for video in videos:
            index = video.get("index")
            if type(index) is not int or index < 0:
                raise ValueError("ffprobe video stream lacks a valid index")
            maps.extend(["-map", f"0:{index}"])
        decode = run_tool([decode_exe, "-nostdin", "-hide_banner", "-v", "error", "-xerror",
                           "-err_detect", "explode", "-i", str(path), *maps, "-map", "0:a?",
                           "-fps_mode:v", "passthrough", "-nostats", "-progress", "pipe:1",
                           "-f", "null", "-"])
        decoded_ok = decode.returncode == 0 and not decode.stderr.strip()
        if videos:
            videos[0]["nb_read_frames"] = decoded_frames(decode.stdout) if decoded_ok else None
        actual, checks = evaluate(metadata, expected, ftyp)
        result["actual"] = actual
        result["checks"].extend(checks)
        result["checks"].append(check("full_decode", decoded_ok, exit_code=decode.returncode,
                                        diagnostic=decode.stderr.strip()[:2000]))
        after = path.stat()
        result["checks"].append(check("source_unchanged", before.st_size == after.st_size and
                                        before.st_mtime_ns == after.st_mtime_ns,
                                        method="size and mtime before/after validation"))
    except (OSError, ValueError, OverflowError, ZeroDivisionError, TypeError, KeyError) as exc:
        result["errors"].append(str(exc))
    result["status"] = "pass" if not result["errors"] and result["checks"] and all(
        item["passed"] for item in result["checks"]) else "fail"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--width", type=positive_int, required=True)
    parser.add_argument("--height", type=positive_int, required=True)
    parser.add_argument("--fps", type=positive_rational, required=True)
    parser.add_argument("--duration", type=positive_rational, required=True)
    parser.add_argument("--audio", choices=("required", "forbidden", "optional"), required=True)
    parser.add_argument("--report", type=Path, help="new JSON path; existing paths are never overwritten")
    args = parser.parse_args(argv)
    if args.report and (args.report.exists() or args.report.is_symlink()):
        print(json.dumps({"status": "fail", "error": "refusing to overwrite existing report",
                          "report": str(args.report)}, ensure_ascii=False), file=sys.stderr)
        return 2
    expected = {"width": args.width, "height": args.height, "fps": str(args.fps),
                "duration": str(args.duration), "audio": args.audio}
    result = verify(args.video.resolve(), expected)
    encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.report:
        try:
            with args.report.open("x", encoding="utf-8", newline="\n") as target:
                target.write(encoded)
        except OSError as exc:
            result["errors"].append(f"cannot create report: {exc}")
            result["status"] = "fail"
            encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    print(encoded, end="")
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
