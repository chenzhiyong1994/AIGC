"""Incremental, frame-indexed hard-cut assembly. No external model calls."""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from check_media import rational, sha256_file, verify


def _run(*args, cwd=None):
    task = subprocess.run(list(map(str, args)), cwd=cwd, capture_output=True)
    if task.returncode or task.stderr.strip():
        raise ValueError(f"{args[0]} 执行失败：{task.stderr.decode('utf-8', 'replace')[:1200]}")
    return task.stdout


def _clock(source, reclock):
    if reclock:
        # The editor explicitly trusts decoded frame indices over source timestamps.
        raw = _run("ffprobe", "-v", "error", "-protocol_whitelist", "file", "-count_frames",
                   "-select_streams", "V:0", "-show_entries", "stream=nb_read_frames",
                   "-of", "csv=p=0", source)
        return None, int(raw.strip())
    # Inspect the presentation clock once per asset. B-frames arrive in decode order.
    data = json.loads(_run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                           "-select_streams", "V:0", "-show_entries",
                           "stream=avg_frame_rate,time_base:packet=pts", "-of", "json", source))
    try:
        stream = data["streams"][0]
        rate = rational(stream["avg_frame_rate"])
        tick = rational(stream["time_base"])
        pts = sorted(p["pts"] for p in data["packets"])
    except (IndexError, KeyError, TypeError) as e:
        raise ValueError(f"缺少可用视频时间戳：{source}") from e
    if not rate or not tick or not pts:
        raise ValueError(f"无有效视频帧率：{source}")
    step = 1 / rate / tick
    if any((i and t <= pts[i-1]) or abs(t - pts[0] - i * step) >= 1 for i, t in enumerate(pts)):
        raise ValueError(f"只支持恒定帧率，请先转换可变帧率素材：{source}")
    return rate, len(pts)


def _text_style(font, size):
    from PIL import ImageFont

    face = ImageFont.truetype(str(font), size)
    return dict(font=face, align="center", stroke_width=max(1, size // 16))


def get_caption_layout(text, font, width, height, style=None):
    """Measure in output pixels. Styled captions use a percentage centre and percentage of frame height."""
    from PIL import Image, ImageDraw

    if not isinstance(text, str) or not text:
        raise ValueError("请提供非空字幕")
    if style is None:
        size = max(12, round(height / 21))
    else:
        if not isinstance(style, dict) or set(style) - {"x", "y", "size"}:
            raise ValueError("captionStyle 只支持 x、y、size")
        x, y, percent = style.get("x", 50), style.get("y", 87), style.get("size", 4.8)
        if (any(type(n) not in (float, int) for n in (x, y, percent))
                or not (0 <= x <= 100 and 0 <= y <= 100 and 1 <= percent <= 15)):
            raise ValueError("字幕坐标须在 0 至 100 之间，字号须为画高的 1% 至 15%")
        if not text.strip() or any(ord(c) < 32 and c != "\n" for c in text):
            raise ValueError("请使用可见字幕文字，换行使用 LF")
        size = max(1, round(height * percent / 100))
    measure = ImageDraw.Draw(Image.new("L", (1, 1)))
    left, top, right, bottom = measure.multiline_textbbox((0, 0), text, **_text_style(font, size))
    if right-left > width * .92 or bottom-top > height * .30:
        raise ValueError("字幕超出画面安全区，请缩短或分行")
    if style is None:
        # Keep the previous bottom-aligned layout for existing projects.
        dx, dy = (width-right-left)//2, round(height*.91)-bottom
    else:
        dx = round(width * x / 100 - (left + right) / 2)
        dy = round(height * y / 100 - (top + bottom) / 2)
        if (left+dx < width*.04 or top+dy < height*.04
                or right+dx > width*.96 or bottom+dy > height*.96):
            raise ValueError("字幕超出画面安全区，请移动到四边各留 4% 的区域内")
    return dict(size=size, origin=[int(dx), int(dy)],
                box=[math.floor(left+dx), math.floor(top+dy), math.ceil(right+dx), math.ceil(bottom+dy)])


def _caption(text, font, width, height, output, layout):
    from PIL import Image, ImageDraw

    layer = Image.new("RGBA", (width, height))
    ImageDraw.Draw(layer).multiline_text(tuple(layout["origin"]), text, fill="white", stroke_fill="black",
                                         **_text_style(font, layout["size"]))
    layer.save(output)


_FFMPEG = ("ffmpeg", "-v", "error", "-xerror", "-nostdin", "-n")


def _draw(target, source, offset, count, clock, size, rate, caption, font, mode, padding, layout):
    width, height = size
    needed = math.ceil(count * clock / rate)
    # Some existing edit lists index frames *after* conversion to project fps.
    # For them, seeking in native frames before the fps filter changes the edit.
    prefix = f"fps={rate}," if mode == "normalized" else ""
    pixel_format = "yuv420p" if padding == "even" else "yuv444p"
    graph = (f"[0:V:0]{prefix}trim=start_frame={offset}:end_frame={offset+needed},"
             f"settb=1/{clock.numerator},setpts=N*{clock.denominator},"
             f"scale=trunc(iw*sar/2)*2:ih,setsar=1,"
             f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
             f"format={pixel_format},pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    if clock != rate:
        # Hold each source frame until its successor starts. Never change playback speed.
        graph += f",fps={rate}:round=up"
    args = ["-protocol_whitelist", "file", "-i", source]
    if caption:
        png = target.with_suffix(".png")
        _caption(caption, font, width, height, png, layout)
        args += ["-i", png]
        graph += "[base];[base][1:v]overlay"
    _run(*_FFMPEG, *args, "-filter_complex_threads", "1", "-filter_complex", graph + "[out]",
         "-map", "[out]", "-map_metadata", "-1", "-map_chapters", "-1", "-an",
         "-fps_mode", "passthrough", "-enc_time_base", f"1/{rate.numerator}",
         "-frames:v", count, "-pix_fmt", "yuv420p",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-bf", "0", "-threads", "4",
         "-video_track_timescale", rate.numerator, target)
    frames = _run("ffprobe", "-v", "error", "-select_streams", "v:0",
                  "-show_entries", "stream=nb_frames", "-of", "csv=p=0", target)
    if frames.strip() != str(count).encode():
        raise ValueError(f"{source.name} 区间应输出 {count} 帧，实际 {frames.strip()!r}")


def _assemble(sequence, staging, target, rate, duration, audio):
    # The generated relative names consist only of hex digits and a fixed suffix.
    names = [f"{k}.mp4" if (staging / f"{k}.mp4").exists() else f"../{k}.mp4" for k in sequence]
    (staging / "cuts.txt").write_text("".join(f"file '{name}'\n" for name in names), encoding="ascii")
    args = ["-f", "concat", "-safe", "0", "-i", "cuts.txt"]
    if audio:
        args += ["-protocol_whitelist", "file", "-i", audio, "-map", "1:a:0", "-c:a", "aac",
                 "-b:a", "192k", "-af", f"asetpts=PTS-STARTPTS,atrim=duration={float(duration):.9f}"]
    # Each clip starts with an IDR and uses zero B-frames. Replace independently
    # rounded segment timestamps with a single exact rational frame clock.
    den = rate.denominator
    _run(*_FFMPEG, *args, "-map", "0:v:0", "-c:v", "copy", "-map_metadata", "-1",
         "-map_chapters", "-1", "-bsf:v", f"setts=ts=N*{den}:duration={den}",
         "-video_track_timescale", rate.numerator, "-movflags", "+faststart", target, cwd=staging)


def _asset(base, name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("缺少本地素材路径")
    path = (base / name).resolve()
    if not path.is_file():
        raise ValueError(f"找不到素材：{path}")
    return path


def _json(path):
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            return obj
    except (FileNotFoundError, ValueError):
        pass
    return {}


def _review(previous, current):
    """A cache hit is not proof that the two neighbouring cuts were reviewed."""
    old = previous.get("shots")
    if not isinstance(old, list):
        old = []
    changed = {i for i, item in enumerate(current) if i >= len(old) or item != old[i]}
    if len(old) > len(current):
        changed.add(len(current))
    return [item[0] for i, item in enumerate(current) if changed.intersection((i-1, i, i+1))]


def render(project: Path, out: Path, cache: Path) -> dict:
    """Render a version-1 assembly to a new MP4. Use one cache per edit family."""
    project, out = project.resolve(), out.absolute()
    if out.exists() or out.is_symlink():
        raise FileExistsError(f"输出已存在：{out}")
    if out.suffix.lower() != ".mp4":
        raise ValueError("请提供新的 .mp4 输出路径")
    raw = project.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("不支持的工程版本")
    shots = data.get("shots")
    size = (data.get("width"), data.get("height"))
    rate = rational(data.get("rate"))
    if not rate or any(type(n) is not int or n < 2 or n % 2 for n in size):
        raise ValueError("rate 应为正帧率，width、height 应为正偶数")
    if not isinstance(shots, list) or not shots:
        raise ValueError("shots 至少包含一镜")
    folder = cache.resolve() / "shots-v1"
    if folder.is_symlink() or out.resolve().is_relative_to(folder.resolve()):
        raise ValueError("请使用独立的镜头缓存目录")
    audio = _asset(project.parent, data["audio"]) if "audio" in data else None
    hashes = {audio: sha256_file(audio)} if audio else {}
    clocks, dependencies = {}, {}
    settings = [sha256_file(Path(__file__)), _run("ffmpeg", "-version").decode(), size, str(rate)]
    timeline, jobs, resampled, reclocked, normalized = [], [], [], [], []
    uses, overlaps = {}, []
    cursor, ids = 0, set()
    changed = []
    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError("镜头必须为对象")
        name = shot.get("id")
        if not isinstance(name, str) or not name.strip() or name in ids:
            raise ValueError("镜头 ID 不能为空或重复")
        ids.add(name)
        start, end, offset = (shot.get(k) for k in ("start", "end", "sourceStart"))
        if (any(type(n) is not int for n in (start, end, offset))
                or start != cursor or end <= cursor or offset < 0):
            raise ValueError(f"{name} 需要连续的整帧区间和非负源帧")
        cursor = end
        src = _asset(project.parent, shot.get("source"))
        mode = shot.get("clock", "time")
        padding = shot.get("padding", "center")
        if mode not in ("frames", "time", "normalized") or padding not in ("even", "center"):
            raise ValueError(f"{name} 的 clock 或 padding 无效")
        if src not in hashes:
            hashes[src] = sha256_file(src)
        if "boundSha256" in shot and shot["boundSha256"] != hashes[src]:
            changed.append(name)
        if mode == "normalized":
            normalized.append(name)
            # _draw verifies the post-conversion frame count before caching.
            clock, available = rate, None
        else:
            if (src, mode) not in clocks:
                clocks[src, mode] = _clock(src, mode == "frames")
            clock, available = clocks[src, mode]
            if mode == "frames":
                reclocked.append(name)
                clock = rate
        count = end - start
        if available is not None and offset + math.ceil(count * clock / rate) > available:
            raise ValueError(f"{name} 超出源片可用帧数 {available}：{src.name}")
        if rate != clock:
            resampled.append(name)
        dependencies.setdefault(str(src), []).append(name)
        # Compare true source ranges, including deliberate repetition. An overlap is
        # a cue for review, not a ban on flashbacks or re-use across shots.
        stop = offset + math.ceil(count * clock / rate)
        prior = uses.setdefault((hashes[src], mode == "normalized"), [])
        for other, lo, hi in prior:
            if max(offset, lo) < min(stop, hi):
                overlaps.append(dict(shots=[other, name], first=max(offset, lo), end=min(stop, hi)))
        prior.append((name, offset, stop))
        caption = shot.get("caption", "")
        if not isinstance(caption, str):
            raise ValueError(f"{name} 的 caption 必须为字符串")
        font, style, layout = None, None, None
        if caption:
            import PIL
            font = _asset(project.parent, data.get("font"))
            if font not in hashes:
                hashes[font] = sha256_file(font)
            if "captionStyle" in shot and not isinstance(shot["captionStyle"], dict):
                raise ValueError(f"{name} 的 captionStyle 必须为对象")
            try:
                layout = get_caption_layout(caption, font, *size, shot.get("captionStyle"))
            except ValueError as exc:
                raise ValueError(f"{name} 的{exc}") from exc
            # Style keys in a different JSON order but with the same output pixels can share a cut.
            style = [caption, hashes[font], PIL.__version__, layout]
        key = hashlib.sha256(json.dumps([settings, hashes[src], mode, padding, offset, count, style]).encode()).hexdigest()
        timeline.append([name, key])
        jobs.append((src, offset, count, clock, size, rate, caption, font, mode, padding, layout))

    if any(p.is_relative_to(folder.resolve()) for p in (project, *hashes)):
        raise ValueError("工程和素材不能放在内部镜头缓存中")
    folder.mkdir(exist_ok=True, parents=True)
    out.parent.mkdir(exist_ok=True, parents=True)
    state = folder / "last.json"
    previous = _json(state)
    rendered, reused = [], []
    with tempfile.TemporaryDirectory(dir=folder) as work, tempfile.TemporaryDirectory(dir=out.parent) as export:
        staging = Path(work)
        pending = {}
        for (name, key), job in zip(timeline, jobs):
            clip, receipt = folder / f"{key}.mp4", folder / f"{key}.json"
            if key in pending or (clip.is_file() and _json(receipt).get("sha256") == sha256_file(clip)):
                reused.append(name)
                continue
            candidate = staging / clip.name
            _draw(candidate, *job)
            pending[key] = candidate
            rendered.append(name)
        target = Path(export) / "export.mp4"
        _assemble([key for _, key in timeline], staging, target, rate, cursor / rate, audio)
        validation = verify(target, dict(width=size[0], height=size[1], fps=str(rate),
                                         duration=str(cursor / rate), audio="required" if audio else "forbidden"))
        actual = validation["actual"].get("video", {})
        if validation["status"] != "pass" or actual.get("decoded_frame_count") != cursor:
            failures = [c["name"] for c in validation["checks"] if not c["passed"]]
            raise ValueError(f"合成校验失败：{failures} {validation['errors']}，预期 {cursor} 帧")
        if project.read_bytes() != raw or any(sha256_file(p) != digest for p, digest in hashes.items()):
            raise ValueError("渲染期间工程或素材发生变化，请重新导出")
        # A source may have changed during its decode. Publish no new cache
        # entries until both the assembly and the original inputs were verified.
        for candidate in pending.values():
            note = candidate.with_suffix(".json")
            note.write_text(json.dumps({"sha256": sha256_file(candidate)}), encoding="utf-8")
            candidate.replace(folder / candidate.name)
            note.replace(folder / note.name)
        current = {"shots": timeline, "audio": hashes.get(audio)}
        update = staging / state.name
        update.write_text(json.dumps(current), encoding="utf-8")
        os.link(target, out)  # Atomic no-clobber, even if the destination appeared mid-render.
        update.replace(state)
    validation["source"] = str(out)
    return dict(output=str(out), frames=cursor, sha256=validation["sha256"], validation=validation,
                projectSha256=hashlib.sha256(raw).hexdigest(), overlaps=overlaps, normalized=normalized,
                sourceSha256={str(p): value for p, value in hashes.items()}, changedSinceBinding=changed,
                dependencies=dependencies, reused=reused, rendered=rendered, resampled=resampled, reclocked=reclocked,
                audioChanged=previous.get("audio") != current["audio"], review=_review(previous, timeline))
