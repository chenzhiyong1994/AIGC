"""Silent, local H.264 preview media indexed by the same source clock as render.py."""
from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import tempfile

from check_media import rational, sha256_file
from .project import validate
from .render import _asset, _clock, _FFMPEG, _run


def _encode(source, target, width, height, mode, padding, rate):
    # Match the render's first-frame choice and pad before reducing the whole
    # project canvas. A different pad order can shift small details by a pixel.
    if mode == 'normalized':
        clock, count = rate, None
    else:
        clock, count = _clock(source, mode == 'frames')
        if mode == 'frames':
            clock = rate
    scale = min(Fraction(960, max(width, height)), 1)
    w, h = (max(2, 2 * round(n * scale / 2)) for n in (width, height))
    pixel_format = 'yuv420p' if padding == 'even' else 'yuv444p'
    prefix = f'fps={rate},' if mode == 'normalized' else ''
    filters = (f'{prefix}settb=1/{clock.numerator},setpts=N*{clock.denominator},'
               'scale=trunc(iw*sar/2)*2:ih,setsar=1,'
               f'scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
               f'format={pixel_format},pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,'
               f'scale={w}:{h},setsar=1')
    _run(*_FFMPEG, '-protocol_whitelist', 'file', '-i', source, '-map', '0:V:0',
         '-an', '-map_chapters', '-1', '-map_metadata', '-1', '-filter_threads', '1',
         '-vf', filters, '-fps_mode', 'passthrough', '-enc_time_base', 1 / clock,
         '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '19', '-preset', 'veryfast',
         '-threads', '4', '-bf', '0', '-g', '12', '-video_track_timescale', clock.numerator,
         '-movflags', '+faststart', target)
    actual, available = _clock(target, False)
    if actual != clock or (count is not None and count != available):
        raise ValueError(f'代理与源时钟或帧数不符：{source.name}')
    return clock, available, w


def _thumbnails(source, width, positions):
    # A single decode pass per asset, even when the sequence revisits it.
    # Match source positions in ascending order, then restore shot order.
    frames = sorted(positions)
    expr = '+'.join(f'eq(n,{n})' for n in frames)
    _run(*_FFMPEG, '-i', source.name, '-vf', f"select='{expr}',scale={min(224, width)}:-2",
         '-fps_mode', 'passthrough', '-frames:v', len(frames), '-q:v', '2', '-threads', '1',
         'sample%d.jpg', cwd=source.parent)
    for i, frame in enumerate(frames, 1):
        jpeg = source.parent / f'sample{i}.jpg'
        pixels = jpeg.read_bytes()
        for target in positions[frame]:
            with target.open('xb') as stream:
                stream.write(pixels)
        jpeg.unlink()


def prepare_sources(project: Path, out: Path) -> dict:
    """Create a new media directory. All returned paths are relative to it."""
    if out.exists() or out.is_symlink():
        raise FileExistsError(f'请使用新的预览目录：{out}')
    project = project.resolve(strict=True)
    raw = project.read_bytes()
    data = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(data, dict) or type(data.get('version')) is not int or data['version'] != 1:
        raise ValueError('不支持的工程版本')
    width, height = data.get('width'), data.get('height')
    rate = rational(data.get('rate'))
    if not rate or any(type(n) is not int or n < 2 or n % 2 for n in (width, height)):
        raise ValueError('需要正帧率和正偶数画幅')
    shots = data.get('shots')
    if not isinstance(shots, list) or not shots or not all(isinstance(s, dict) for s in shots):
        raise ValueError('需要至少一条镜头记录')
    validate(shots, shots[-1].get('end'))
    groups = defaultdict(list)
    hashes, rows, assets = {}, [], []
    for i, shot in enumerate(shots, 1):
        mode, padding = shot.get('clock', 'time'), shot.get('padding', 'center')
        if mode not in ('normalized', 'frames', 'time') or padding not in ('center', 'even'):
            raise ValueError(f"{shot['id']} 的 clock 或 padding 无效")
        if type(shot.get('sourceStart')) is not int or shot['sourceStart'] < 0:
            raise ValueError(f"{shot['id']} 需要非负源帧")
        src = _asset(project.parent, shot.get('source'))
        if src not in hashes:
            hashes[src] = sha256_file(src)
        if 'boundSha256' in shot and hashes[src] != shot['boundSha256']:
            raise ValueError(f"{shot['id']} 的原片已变化，请重新绑定")
        groups[src, mode, padding].append(i - 1)
        rows.append(dict(id=shot['id'], thumb=f's{i}.jpg'))

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        staging = Path(tmp).resolve()
        for i, ((src, mode, padding), indices) in enumerate(groups.items(), 1):
            key = f'a{i}'
            video = staging / f'{key}.mp4'
            clock, available, w = _encode(src, video, width, height, mode, padding, rate)
            assets.append(dict(id=key, name=src.name, src=video.name, frames=available,
                               rate=f'{clock.numerator}/{clock.denominator}', sha256=hashes[src]))
            positions = defaultdict(list)
            for j in indices:
                shot = shots[j]
                count = shot['end'] - shot['start']
                origin = shot['sourceStart']
                if origin + math.ceil(count * clock / rate) > available:
                    raise ValueError(f"{shot['id']} 超出可用源帧数 {available}：{src.name}")
                middle = origin + math.floor((count // 2) * clock / rate)
                positions[middle].append(staging / rows[j]['thumb'])
                rows[j]['asset'] = key
            _thumbnails(video, w, positions)
        if raw != project.read_bytes() or any(sha256_file(p) != h for p, h in hashes.items()):
            raise ValueError('预览生成期间工程或素材发生变化')
        out.mkdir()
        for path in staging.iterdir():
            os.link(path, out / path.name)
    return dict(assets=assets, shots=rows)
