"""Compare pictures at corresponding points. No models, uploads, audio or similarity verdicts."""
from __future__ import annotations

import json
import subprocess
from collections import defaultdict
from pathlib import Path

import numpy as np

from .detect import analyze
from .project import check_receipt, cut_metrics, digest, link, read, timeline, validate, write


def segments(rows, anchors, frames, ref_frames):
    """Split an edit only where an extra time anchor changes the slope."""
    validate(rows, frames)
    points = [[0, 0], *anchors, [frames, ref_frames]]
    for a, b in zip(points, points[1:]):
        if (len(b) != 2 or any(type(x) is not int for x in b)
                or not (a[0] < b[0] and a[1] < b[1])):
            raise ValueError('锚点应为严格递增的 [成片帧,参考帧]，不含首尾')
    result = []
    i = 0
    for row in rows:
        start = row['start']
        part = 0
        while start < row['end']:
            while start >= points[i + 1][0]:
                i += 1
            (x, y), (u, v) = points[i:i+2]
            end = min(row['end'], u)
            first, last = [y + round((f - x) * (v - y) / (u - x)) for f in (start, end)]
            if first == last:
                raise ValueError('映射后镜头不足一帧，请合并相邻短镜头或调整锚点')
            part += 1
            key = row['id'] if part == 1 else f"{row['id']}.{part}"
            result.append(dict(id=key, label=row.get('label') or row.get('transition') or key,
                               start=start, end=end, refStart=first, refEnd=last,
                               parent=row['id'], source=row.get('source', ''),
                               sourceStart=row.get('sourceStart'), clock=row.get('clock', 'time')))
            start = end
    validate(result, frames)
    return result


def media(path, dest, frames, rate):
    return dict(url=link(path, dest), name=path.name, frames=frames, fps=float(rate),
                rate=str(rate), sha256=digest(path))


def pixels(path, count):
    # One small RGB image per decoded frame. Never compare keyframe seeks or file size.
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-protocol_whitelist', 'file',
           '-i', str(path.resolve()), '-map', '0:V:0',
           '-vf', 'scale=64:36:flags=area', '-fps_mode', 'passthrough', '-pix_fmt', 'rgb24',
           '-f', 'rawvideo', '-']
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode or len(proc.stdout) != count * 64 * 36 * 3:
        raise ValueError(f'缩略帧解码失败 {path.name} {proc.stderr.decode("utf-8", "replace")}')
    return np.frombuffer(proc.stdout, np.uint8).reshape(count, 36, 64, 3)


def delta(a, b):
    return float(np.abs(a - b).mean()) * 100 / 255


def measure(row, a, b, fps):
    # Sample both segments at the same phase, using all target frames for the spatial residual.
    left = a[row['refStart']:row['refEnd']]
    right = b[row['start']:row['end']]
    n = len(right)
    pos = np.minimum(((np.arange(n) + .5) * len(left) / n).astype(int), len(left) - 1)
    x, y = left[pos].astype(np.float32), right.astype(np.float32)
    diff = np.abs(x - y).mean(axis=(1, 2, 3)) * (100 / 255)
    visual = float(diff.mean())
    color = delta(x.mean(axis=(0, 1, 2)), y.mean(axis=(0, 1, 2)))
    lag = min(n-1, max(1, round(fps/12)))
    def motion(t):
        if not lag:
            return 0.
        gray = t @ np.array([.299, .587, .114], dtype=np.float32)
        return delta(gray[lag:], gray[:-lag])
    mx, my = motion(x), motion(y)
    # The number ranks regions to inspect. A deliberate design change can produce a high value.
    score = .65 * visual + .15 * color + .2 * abs(mx - my)
    peak = row['start'] + int(np.argmax(diff))
    message = f'画面均差 {visual:.2f}% · 色差 {color:.2f}% · 最大偏差在第 {peak} 帧'
    if visual == 0:
        message, peak = '本段缩略画面一致。', None
    if not lag:
        message = '只有一帧，无法判断运动。' + message
    return dict(score=round(score, 3), reason=message, peak=peak,
                visual=round(visual, 3), color=round(color, 3),
                motion=round(my, 3), refMotion=round(mx, 3))


def publish(data, dest):
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
    html = Path(__file__).with_name('viewer.html').read_text(encoding='utf-8')
    if html.count('__REVIEW_JSON__') != 1:
        raise ValueError('审阅页面数据入口缺失或重复')
    write(dest/'comparison.json', data)
    (dest/'index.html').write_text(html.replace('__REVIEW_JSON__', encoded), encoding='utf-8')


def compare(ref, target, dest, title, edits=None, pairs=None, root=None):
    before = [digest(p) for p in (ref, target)]
    check_receipt(ref, None, before[0])
    check_receipt(target, edits, before[1])
    first, second = analyze(ref), analyze(target)
    rr, rn = first['fps'], first['frames']
    tr, tn = second['fps'], second['frames']
    base = timeline(edits, tn, second['rate'], root) if edits else second['shots']
    anchors = read(pairs) if pairs else []
    rows = segments(base, anchors, tn, rn)
    points = np.array([[0, 0], *anchors, [tn, rn]])
    projected = np.interp(first['detectedCuts'], points[:,1], points[:,0])
    cuts = cut_metrics(np.rint(projected).astype(int).tolist(), second['detectedCuts'])
    receipt = target.with_suffix('.render.json')
    overlaps = read(receipt).get('overlaps', []) if edits and receipt.is_file() else []
    by_source = defaultdict(list)
    for row in rows:
        if row['source']:
            by_source[row['source']].append(row['id'])
    a = pixels(ref, rn)
    b = pixels(target, tn)
    for row in rows:
        row.update(measure(row, a, b, float(tr)))
        row['extra'] = [f for f in cuts['extra'] if row['start'] <= f < row['end']]
        row['missed'] = [f for f in cuts['missed'] if row['start'] <= f < row['end']]
        row['overlaps'] = [o for o in overlaps if row['parent'] in o['shots']]
        row['related'] = [i for i in by_source[row['source']] if i != row['id']]
        row['source'] = Path(row['source']).name
    mode = '按动作锚点分段对齐' if anchors else ('同一时间轴' if abs(tn/float(tr)-rn/float(rr)) < .0001
                                              else '全片按时长比例对齐')
    data = dict(title=title, reference=media(ref, dest, rn, rr), target=media(target, dest, tn, tr),
                mode=mode, anchors=anchors, rows=rows, cuts=cuts,
                notes=['差异只用于定位，包含主动改动。动作、接缝和声音需回看原片。',
                       '切点按成片帧号对齐，允许前后两帧。闪光、题字也可能触发画面突变。',
                       '按两片对应区间采样。分数综合缩略画面、均色和运动量差，不含音频。'])
    if before != [data['reference']['sha256'], data['target']['sha256']]:
        raise ValueError('对照期间输入有变化，请重新生成')
    dest.mkdir(parents=True, exist_ok=False)
    publish(data, dest)
    return dict(directory=str(dest), mode=mode, rows=len(rows),
                extraCuts=cuts['extra'], missingCuts=cuts['missed'],
                inspect=[r['id'] for r in sorted(rows, key=lambda r:-r['score']) if r['score']][:5])
