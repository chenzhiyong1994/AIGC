"""Clip boundaries, interchangeable slot bindings and provenance. All frames are zero-based."""
from __future__ import annotations

import hashlib
import json
import os
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path: Path, data) -> None:
    body = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    with path.open('x', encoding='utf-8') as f:
        f.write(body + '\n')


def relative(path: Path, base: Path) -> str:
    try:
        return Path(os.path.relpath(path.resolve(), base.resolve())).as_posix()
    except ValueError:  # different Windows drives
        return path.resolve().as_posix()


def link(path: Path, base: Path) -> str:
    value = relative(path, base)
    return path.resolve().as_uri() if Path(value).is_absolute() else quote(value)


def validate(rows: list[dict], total: int) -> None:
    seen = set()
    cursor = 0
    for row in rows:
        key = row['id']
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError(f'镜头 ID 缺失或重复 {key!r}')
        seen.add(key)
        if (type(row['start']) is not int or type(row['end']) is not int
                or row['start'] != cursor or row['end'] <= cursor):
            raise ValueError(f'{key} 的范围无效，应从第 {cursor} 帧开始')
        cursor = row['end']
    if not rows or cursor != total:
        raise ValueError(f'剪辑表覆盖 {cursor} 帧，期望 {total} 帧')


def check_receipt(video: Path, path: Path | None, fingerprint: str) -> None:
    receipt = video.with_suffix('.render.json')
    if not receipt.is_file():
        return
    meta = read(receipt)
    if 'projectSha256' in meta:
        if meta['sha256'] != fingerprint:
            raise ValueError('影片与同名渲染记录不符，请核对版本')
        if path and digest(path) != meta['projectSha256']:
            raise ValueError('剪辑表与导出时的工程不符，请选用对应的工程快照')


def timeline(path: Path, frames: int, rate: str, root: Path | None = None,
             clip_clock: str = 'time') -> list[dict]:
    """Adapt a source edit list or an already bound project without rewriting either."""
    data = read(path)
    if Fraction(str(data.get('rate') or data['fps'])) != Fraction(rate):
        raise ValueError('剪辑表与成片帧率不同，请使用对应版本的剪辑表')
    rows = []
    if 'clips' in data:
        for c in data['clips']:
            start, end = c['timelineStartFrame'], c['timelineEndFrame']
            if end - start != c['frameCount']:
                raise ValueError(f"{c['id']} 长度与帧范围不符")
            rows.append(dict(id=c['id'], label=c.get('event', ''), start=start, end=end,
                             source=c['file'], sourceStart=c['sourceStartFrame'],
                             internal=c.get('internalShotCuts', []),
                             expected=c.get('sourceSha256'), clock=clip_clock))
            if c.get('normalization') == 'pad-to-target':
                rows[-1]['padding'] = 'even'
    else:
        rows = data['shots']
    validate(rows, frames)
    for row in rows:
        if row.get('source'):
            row['source'] = str(((root or path.parent) / row['source']).resolve())
        inner = row.get('internal', [])
        if sorted(set(inner)) != inner or any(type(i) is not int or not 0 < i < row['end'] - row['start']
                                              for i in inner):
            raise ValueError(f"{row['id']} 的段内切点无效")
    return rows


def boundaries(rows: list[dict]) -> list[int]:
    return [s['start'] + offset for s in rows for offset in [0, *s.get('internal', [])]][1:]


def cut_metrics(expected: list[int], found: list[int], tolerance: int = 2) -> dict:
    # Sorted one-to-one matches. Extra hits near one cut cannot count twice.
    missed, extra, pairs = [], [], []
    j = 0
    for f in expected:
        while j < len(found) and found[j] < f - tolerance:
            extra.append(found[j])
            j += 1
        if j < len(found) and found[j] <= f + tolerance:
            pairs.append([f, found[j]])
            j += 1
        else:
            missed.append(f)
    return dict(tolerance=tolerance, matched=pairs, missed=missed, extra=extra + found[j:],
                precision=round(len(pairs) / len(found), 4) if found else None,
                recall=round(len(pairs) / len(expected), 4) if expected else None)


def blueprint(video: Path, info: dict, base: Path, edits: list[dict] | None) -> tuple[dict, dict]:
    """Export a source-free pattern and a detachable example binding."""
    structure = {k: info[k] for k in ('width', 'height', 'rate', 'frames')}
    structure.update(version=1, slots=[])
    bindings = dict(version=1, assets={}, shots={})
    assets = {}
    rows = edits or info['shots']
    validate(rows, info['frames'])
    for s in rows:
        name = s['id']
        source = Path(s['source']) if s.get('source') else video
        if source not in assets:
            key = f'A{len(assets)+1:02d}'
            assets[source] = key
            bindings['assets'][key] = dict(file=relative(source, base),
                                           sha256=info['sha256'] if source == video else digest(source))
        key = assets[source]
        expected = s.get('expected') or s.get('boundSha256')
        if expected and bindings['assets'][key]['sha256'] != expected:
            raise ValueError(f'{name} 与登记的素材不符，请核对源文件')
        label = s.get('label') or s.get('transition', '')
        slot = dict(id=name, start=s['start'], end=s['end'], label=label)
        if s.get('internal'):
            slot['internal'] = s['internal']
        if 'motion' in s:
            slot['reference'] = {k: s[k] for k in ('transition', 'motion', 'direction', 'color') if k in s}
        structure['slots'].append(slot)
        item = dict(asset=key, sourceStart=s['sourceStart'] if s.get('source') else s['start'])
        item.update({k: s[k] for k in ('clock', 'caption', 'captionStyle', 'padding') if k in s})
        bindings['shots'][name] = item
    return structure, bindings


def bind(template: Path, bindings: Path | None, out: Path, replacements=()) -> dict:
    spec = read(template)
    content = read(bindings) if bindings else dict(version=1, assets={}, shots={})
    if spec['version'] != 1 or content['version'] != 1:
        raise ValueError('未知模板或素材表版本')
    slots = spec['slots']
    validate(slots, spec['frames'])
    ids = {s['id'] for s in slots}
    items = content['shots']
    if bindings and ids != set(items):
        raise ValueError('镜头清单不匹配 ' + ', '.join(sorted(ids ^ set(items))))
    project = dict(version=1, **{k: spec[k] for k in ('width', 'height', 'rate')},
                   templateHash=digest(template), shots=[])
    for name in ('font', 'audio'):
        if content.get(name):
            project[name] = relative(bindings.parent / content[name], out.parent)
    # A replacement is explicit; never weaken an existing asset's digest for other users of it.
    overrides = {}
    for key, file, first in replacements:
        if key not in ids or key in overrides:
            raise ValueError(f'替换目标不存在或重复 {key}')
        overrides[key] = (Path(file).resolve(), int(first))
    if not bindings and ids != set(overrides):
        raise ValueError('还缺少素材 ' + ', '.join(sorted(ids - set(overrides))))
    hashes = {}
    for slot in slots:
        key = slot['id']
        item = items[key] if bindings else {}
        if key in overrides:
            source, first = overrides[key]
            expected = None
        else:
            asset = content['assets'][item['asset']]
            source = (bindings.parent / asset['file']).resolve()
            first, expected = item['sourceStart'], asset.get('sha256')
        if type(first) is not int or first < 0:
            raise ValueError(f'{key} 需要非负整数入点')
        if source not in hashes:
            hashes[source] = digest(source)
        if expected and expected != hashes[source]:
            raise ValueError(f'{key} 素材身份已改变，请显式重新绑定')
        row = {k: slot[k] for k in ('id', 'start', 'end', 'label', 'internal') if k in slot}
        row.update(source=relative(source, out.parent), sourceStart=first, boundSha256=hashes[source])
        row.update({k: item[k] for k in ('clock', 'caption', 'captionStyle', 'padding') if k in item})
        if key in overrides:
            row.pop('internal', None)
            old = content['assets'][item['asset']] if bindings else {}
            if old.get('sha256') != hashes[source]:
                row.pop('clock', None)  # different source: real-time unless explicitly bound by frame
                row.pop('padding', None)
        project['shots'].append(row)
    return project
