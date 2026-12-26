"""Measure a local, constant-rate reference. Frame ranges are zero-based [start, end)."""
from __future__ import annotations

from collections import deque
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np


def _probe(path: Path) -> tuple[int, int, Fraction, int]:
    """Verify actual presentation times, not just the nominal rate in the container."""
    fields = ("stream=width,height,avg_frame_rate,time_base,nb_frames:"
              "stream_side_data=rotation:frame=best_effort_timestamp")
    probe = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "V:0",
                            "-show_entries", fields, "-of", "json", str(path)], capture_output=True)
    if probe.returncode or probe.stderr.strip():
        raise ValueError(f"视频探测失败，{probe.stderr.decode('utf-8', 'replace').strip()}")
    info = json.loads(probe.stdout)
    if not info.get("streams") or not info.get("frames"):
        raise ValueError("找不到可解码的视频帧")
    stream = info["streams"][0]
    width, height = stream["width"], stream["height"]
    for side in stream.get("side_data_list", []):
        angle = side.get("rotation", 0)
        if angle % 90:
            raise ValueError("请先烘焙非直角旋转，再分析视频")
        if angle % 180:
            width, height = height, width

    stamps = [frame.get("best_effort_timestamp") for frame in info["frames"]]
    if None in stamps:
        raise ValueError("展示时间戳缺失，无法可靠定位帧")
    count = len(stamps)
    if stream.get("nb_frames") and int(stream["nb_frames"]) != count:
        raise ValueError("视频帧数与容器声明不一致，请检查文件是否完整")
    ticks = np.array(stamps, dtype=np.int64) - stamps[0]
    if np.any(np.diff(ticks) <= 0):
        raise ValueError("视频展示时间戳重复或倒退")
    # Tolerate less than one tick of container quantization (millisecond clocks).
    try:
        rate = Fraction(stream["avg_frame_rate"])
        step = 1 / (rate * Fraction(stream["time_base"]))
    except (KeyError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("视频帧率或时间基准不可用") from exc
    if rate <= 0 or np.max(np.abs(ticks - np.arange(count) * float(step))) >= 1.:
        raise ValueError("可变帧率或不连续时间戳，请先将视频转换为恒定帧率")
    return width, height, rate, count


def _flow(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """Estimate broad image translation and radial flow, never camera/actor identity."""
    p = cv2.goodFeaturesToTrack(a, 64, 0.025, 4)
    if p is None or len(p) < 6:
        return 0., 0., 0.
    q, valid, err = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(13, 13), maxLevel=2)
    keep = (valid[:, 0] > 0) & (err[:, 0] < 20)
    if keep.sum() < max(5, len(p) // 3):
        return 0., 0., 0.
    base = p[keep, 0] - np.array([a.shape[1], a.shape[0]]) / 2
    delta = q[keep, 0] - p[keep, 0]
    shift = np.median(delta, axis=0)
    radius = np.sum(base * base, axis=1)
    spread = np.median(np.sum((delta - shift) * base, axis=1) / np.maximum(radius, 25))
    return float(shift[0]), float(shift[1]), float(spread)


def _direction(flow: np.ndarray, motion: float) -> str:
    if motion < 0.3:
        return "变化轻微"
    dx, dy, growth = np.median(flow, axis=0)
    if abs(growth) > 0.018 and math.hypot(dx, dy) < abs(growth) * 50:
        return "向外扩张" if growth > 0 else "向内收缩"
    if math.hypot(dx, dy) < 0.45:
        return "方向不明或局部变化"
    return ("向右", "右下", "向下", "左下", "向左", "左上", "向上", "右上")[
        round(math.atan2(dy, dx) * 4 / math.pi) % 8]


def _measure(path: Path, w: int, h: int, count: int, lag: int) -> tuple:
    """Keep only a short frame buffer. Use lower resolution tiles to study dissolves."""
    scale = 128 / max(w, h)
    w, h = max(8, round(w * scale)), max(8, round(h * scale))
    command = ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "file",
               "-i", str(path), "-map", "0:V:0",
               "-vf", f"scale={w}:{h}:flags=area", "-fps_mode", "passthrough",
               "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"]
    rgb = np.empty((count, 3))
    tiles = np.empty((count, 8, 8, 3), np.float32)
    flow = np.zeros((count, 3))
    changes, adjacent, motion = np.zeros((3, count))
    history = deque(maxlen=lag)
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        try:
            for i in range(count):
                data = proc.stdout.read(w * h * 3)
                if len(data) != w * h * 3:
                    raise ValueError(f"解码不完整，第 {i} 帧不可用")
                frame = np.frombuffer(data, np.uint8).reshape(h, w, 3)
                rgb[i] = cv2.mean(frame)[:3]
                tiles[i] = cv2.resize(frame, (8, 8), interpolation=cv2.INTER_AREA)
                gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
                if i:
                    changes[i] = sum(cv2.mean(cv2.absdiff(previous, frame))) / 3
                    adjacent[i] = cv2.mean(cv2.absdiff(history[-1], gray))[0]
                if i >= lag:
                    motion[i] = cv2.mean(cv2.absdiff(history[0], gray))[0]
                    if motion[i] >= 0.5:
                        flow[i] = _flow(history[0], gray)
                history.append(gray)
                previous = frame
            if proc.stdout.read(1) or proc.wait():
                raise ValueError("视频解码失败或展示帧数发生变化")
        finally:
            if proc.poll() is None:
                proc.kill()
    return rgb, tiles.reshape(count, -1), changes, adjacent, motion, flow


def _boundaries(changes: np.ndarray, tiles: np.ndarray, fps: float, sensitivity: float) -> tuple:
    # An isolated peak relative to its neighbourhood beats an absolute cutoff:
    # a long pan can have a higher average difference than a cut in a dark scene.
    n = len(changes)
    radius = max(3, round(fps / 5))
    strength = {}
    for i in np.flatnonzero(changes >= 14 / sensitivity):
        around = np.r_[changes[max(1, i - radius):i], changes[i + 1:i + radius + 1]]
        baseline = float(np.median(around)) if around.size else 0.
        score = sensitivity * changes[i] / max(14., 2.6 * (baseline + 3))
        if score >= 1.:
            strength[int(i)] = float(score)
    events, cuts = [], {}
    # Suppress brief flashes returning to nearly the same image, not arbitrary
    # short shots. One isolated frame between cuts may be a genuine insert.
    brightness = tiles.mean(axis=1)
    blocked = set()
    for i in strength:
        if i in blocked:
            continue
        for j in range(i + 1, min(n, i + max(2, round(fps * 0.12)) + 1)):
            if j not in strength:
                continue
            excursion = brightness[i:j].mean() - (brightness[i - 1] + brightness[j]) / 2
            returned = np.mean(np.abs(tiles[i - 1] - tiles[j]))
            flash = tiles[i:j].mean()
            if (flash < 30 or flash > 225) and abs(excursion) >= 60 and returned < 0.25 * min(changes[i], changes[j]):
                blocked.update(range(i, j + 1))
                events.append({"kind": "疑似闪亮" if excursion > 0 else "疑似闪暗",
                               "start": i, "end": j, "confidence": 0.8})
                break
    for i, score in strength.items():
        if i in blocked:
            continue
        if i - 1 in cuts:
            if strength[i - 1] >= score:
                continue
            cuts.pop(i - 1)
        cuts[i] = round(1. - 0.45 / score, 3)
    return cuts, events


def _gradual(tiles: np.ndarray, fps: float) -> list:
    """Consecutive, similarly directed tile changes suggest a fade/blend; no exact cut implied."""
    delta = np.diff(tiles, axis=0)
    size = np.linalg.norm(delta, axis=1)
    similarity = np.sum(delta[1:] * delta[:-1], axis=1) / np.maximum(size[1:] * size[:-1], 1.)
    aligned = (similarity > .89) & (size[:-1] > 10) & (size[1:] > 10)
    edges = np.flatnonzero(np.diff(np.r_[False, aligned, False]))
    events = []
    for begin, last in edges.reshape(-1, 2):
        start, end = int(begin), int(last + 2)
        if end - start < max(5, round(fps * .15)):
            continue
        distance = np.abs(tiles[end - 1] - tiles[start]).mean()
        if distance < 22:
            continue
        # A sustained pan can have correlated steps. Require its middle to
        # resemble a blend of both endpoints, not just continuous movement.
        middle = tiles[(start + end) // 2]
        residual = np.abs(middle - (tiles[start] + tiles[end - 1]) / 2).mean()
        if residual > 0.18 * distance:
            continue
        events.append({"kind": "疑似渐变或叠化", "start": start, "end": end,
                       "confidence": round(float(similarity[begin:last].mean()), 3)})
    return events


def analyze(path: Path, *, sensitivity: float = 1.0, cuts: list[int] | None = None) -> dict:
    """Split on measured cuts or explicit interior frame numbers. Never modifies the source."""
    if not math.isfinite(sensitivity) or sensitivity <= 0:
        raise ValueError("灵敏度必须为有限正数")
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("视频必须是本地文件")
    before = path.stat()
    width, height, rate, count = _probe(path)
    if cuts is not None and (any(type(c) is not int or not 0 < c < count for c in cuts)
                             or cuts != sorted(set(cuts))):
        raise ValueError(f"切点须为递增且不重复的整数，保持在第 0 帧与第 {count} 帧之间，不含首尾")
    fps = float(rate)
    lag = max(1, round(fps / 12))
    rgb, tiles, changes, adjacent, motion, flow = _measure(path, width, height, count, lag)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError("分析期间视频已变化")
    detected, events = _boundaries(changes, tiles, fps, sensitivity)
    events.extend(_gradual(tiles, fps))
    points = [0, *(detected if cuts is None else cuts), count]
    shots = []
    for index, (start, end) in enumerate(zip(points, points[1:]), 1):
        span = end - start
        # Exclude the incoming cut from motion estimates, even with custom cuts.
        sample = motion[start + lag:end] if span > lag else adjacent[start + 1:end]
        amount = float(sample.mean()) * 100 / 255 if sample.size else 0.
        direction = _direction(flow[start + lag:end], amount) if span > lag else "帧数不足"
        peak = start + 1 + int(np.argmax(changes[start + 1:end])) if span > 1 else start
        shots.append({
            "id": f"S{index:03d}", "start": start, "end": end,
            "motion": round(amount, 3), "direction": direction, "peak": peak,
            "color": np.rint(rgb[start:end].mean(axis=0)).astype(int).tolist(),
            "transition": "开场" if start == 0 else "指定边界" if cuts is not None else "疑似硬切",
            "confidence": 1. if start == 0 else detected.get(start, 0.),
        })
    return {
        "fps": fps, "rate": f"{rate.numerator}/{rate.denominator}",
        "frames": count, "width": width, "height": height, "shots": shots,
        "detectedCuts": list(detected), "events": sorted(events, key=lambda e: e["start"]),
        "motionLagFrames": lag,
        "notes": [
            "帧号从 0 起，区间右端不含。confidence 是切点证据强度，不是统计概率。",
            "运动量按缩略灰度平均绝对差占满量程的百分比计，间隔约 1/12 秒，过短镜头用相邻帧。",
            "方向为画面纹理估计，不区分主体、运镜或光照。闪光和渐变候选需结合原片复看，未自动分镜。",
        ],
    }
