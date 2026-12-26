"""A browser can submit edit decisions, never a local filesystem path."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import os
import secrets
import sys
from fractions import Fraction
from pathlib import Path

from .project import digest, link, read, relative, validate, write

HERE = Path(__file__).resolve().parent


def signature(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def default_draft(model):
    return dict(version=1, base=model['base'], shots=deepcopy(model['shots']))


def page(model, draft=None, media='media/', live=False):
    public = {**model, 'initial': draft or default_draft(model), 'media': media, 'live': live}
    data = json.dumps(public, ensure_ascii=False, allow_nan=False).replace('<', r'\u003c')
    template = (HERE/'studio.html').read_text(encoding='utf-8')
    script = (HERE/'studio.js').read_text(encoding='utf-8')
    return (template.replace('@@NONCE@@', secrets.token_hex(20)).replace('/*@@EDITOR@@*/', script)
            .replace('/*@@MODEL@@*/', data))


def launcher(folder: Path, out: Path, resume=False):
    """Generate a local convenience shortcut without putting shell commands in user-supplied edits."""
    if os.name != 'nt':
        return
    def arg(path):
        return '"' + str(path.resolve()).replace('%', '%%') + '"'
    script = HERE.parent/'shot_lab.py'
    command = f'{arg(Path(sys.executable))} -X utf8 -B {arg(script)} serve {arg(folder)} --open'
    if resume:
        command += ' --draft "%~dp0draft.json"'
    with (out/'启动渲染.cmd').open('x', encoding='utf-8', newline='\r\n') as f:
        f.write('@echo off\nsetlocal DisableDelayedExpansion\nchcp 65001 >nul\n'+command+'\nif errorlevel 1 pause\n')


def prepare(project: Path, out: Path, title=None, font=None):
    from .proxies import prepare_sources

    project = project.resolve(strict=True)
    fingerprint = digest(project)
    data = read(project)
    shots = data.get('shots')
    if type(data.get('version')) is not int or data['version'] != 1 or not isinstance(shots, list) or not shots:
        raise ValueError('需要版本 1 的绑定工程，请先用 fill 生成工程')
    validate(shots, shots[-1]['end'])
    if any(type(data[k]) is not int or data[k] < 2 or data[k] % 2 for k in ('width', 'height')):
        raise ValueError('画幅需要正偶数')
    if Fraction(str(data['rate'])) <= 0:
        raise ValueError('请检查工程帧率')
    if data.get('font'):
        declared = (project.parent/data['font']).resolve()
        if font and font.resolve() != declared:
            raise ValueError('已有工程沿用原字幕字体')
        font = declared
    if any(s.get('caption') for s in shots) and not font:
        raise ValueError('有字幕时请显式指定 --font')
    if font:
        from PIL import ImageFont
        font = font.resolve(strict=True)
        ImageFont.truetype(str(font), 18)
    audio = (project.parent/data['audio']).resolve(strict=True) if data.get('audio') else None
    out.mkdir(parents=True, exist_ok=False)
    info = prepare_sources(project, out/'media')
    if digest(project) != fingerprint:
        raise ValueError('制作预览时工程发生变化，请重新生成')
    model = dict(title=title or project.stem, width=data['width'], height=data['height'],
                 rate=str(data['rate']), assets=info['assets'], shots=[], meta={},
                 font=font.name if font else None, audio=bool(audio))
    for old, proxy in zip(shots, info['shots'], strict=True):
        if old['id'] != proxy['id']:
            raise ValueError('镜头与预览顺序不符')
        row = dict(id=old['id'], asset=proxy['asset'], sourceStart=old['sourceStart'],
                   length=old['end']-old['start'], caption=old.get('caption', ''))
        if 'captionStyle' in old:
            row['captionStyle'] = old['captionStyle']
        model['shots'].append(row)
        model['meta'][old['id']] = dict(thumb=proxy['thumb'], label=old.get('label') or old['id'])
    manifest = dict(project=relative(project, out), projectHash=fingerprint, model=model,
                    font=relative(font, out) if font else None, fontHash=digest(font) if font else None,
                    audioHash=digest(audio) if audio else None)
    model['base'] = signature(manifest)
    build_project(out, manifest, default_draft(model), out)
    write(out/'studio.json', manifest)
    (out/'index.html').write_text(page(model), encoding='utf-8')
    launcher(out, out)
    return dict(editor=str(out/'index.html'), shots=len(shots), assets=len(info['assets']))


def load_studio(folder):
    manifest = read(folder/'studio.json')
    model = manifest['model']
    key = model.pop('base')
    if not key or signature(manifest) != key:
        raise ValueError('编辑器记录已变化，请从工程重新生成')
    model['base'] = key
    return manifest


def check_draft(model, draft):
    if (not isinstance(draft, dict) or set(draft) != {'base','shots','version'}
            or draft['base'] != model['base'] or type(draft['version']) is not int or draft['version'] != 1):
        raise ValueError('修改单版本不符，请选择同一工程')
    rows = draft['shots']
    remaining = {s['id'] for s in model['shots']}
    if not isinstance(rows, list) or len(rows) != len(remaining):
        raise ValueError('修改单必须保留每个镜头一次')
    assets = {s['id']:s for s in model['assets']}
    for row in rows:
        if not isinstance(row, dict) or set(row) - {'id','asset','sourceStart','length','caption','captionStyle'}:
            raise ValueError('只接受镜头编辑字段')
        key = row.get('id')
        if (not isinstance(key, str) or not isinstance(row.get('asset'), str)
                or key not in remaining or row['asset'] not in assets):
            raise ValueError('镜头缺失、重复或素材不属于本工程')
        remaining.remove(key)
        asset = assets[row['asset']]
        offset, count = row.get('sourceStart'), row.get('length')
        if type(offset) is not int or type(count) is not int or offset < 0 or count < 1:
            raise ValueError(f'{key} 需要非负整帧入点与正整帧时长')
        if offset + math.ceil(count * Fraction(asset['rate']) / Fraction(model['rate'])) > asset['frames']:
            raise ValueError(f'{key} 超出素材范围，请调整时长或入点')
        text = row.get('caption')
        if (not isinstance(text, str) or len(text) > 512 or text.count('\n') > 5
                or (text and (not text.strip() or not model['font']))):
            raise ValueError(f'{key} 字幕需要本地字体与有效文字，最多 6 行 512 字')
        if 'captionStyle' in row and not isinstance(row['captionStyle'], dict):
            raise ValueError('字幕样式必须为对象')


def build_project(folder, manifest, draft, destination):
    from .render import get_caption_layout

    model = manifest['model']
    check_draft(model, draft)
    path = (folder/manifest['project']).resolve()
    project = read(path)
    if digest(path) != manifest['projectHash']:
        raise ValueError('原工程有变化，请重新生成编辑器')
    font = (folder/manifest['font']).resolve() if manifest['font'] else None
    if font:
        if digest(font) != manifest['fontHash']:
            raise ValueError('字体已变化')
        project['font'] = relative(font, destination)
    if 'audio' in project:
        audio = (path.parent/project['audio']).resolve()
        if digest(audio) != manifest['audioHash']:
            raise ValueError('音轨已变化')
        project['audio'] = relative(audio, destination)
    rows = {s['id']:s for s in project['shots']}
    assets = {a['id']:a for a in model['assets']}
    originals = {s['id']:s for s in model['shots']}
    bindings = {s['asset']:rows[s['id']] for s in model['shots']}
    checked, cursor, result = {}, 0, []
    for edit in draft['shots']:
        name = edit['id']
        asset = assets[edit['asset']]
        bound = bindings[edit['asset']]
        source = (path.parent/bound['source']).resolve()
        if source not in checked:
            checked[source] = digest(source)
        if checked[source] != asset['sha256']:
            raise ValueError(f'{name} 的源素材已变化，请重新建立预览')
        shot = {**rows[name], 'start':cursor, 'end':cursor+edit['length'],
                'source':relative(source, destination), 'sourceStart':edit['sourceStart'],
                'boundSha256':checked[source]}
        if any(edit[k] != originals[name][k] for k in ('length','sourceStart','asset')):
            shot.pop('internal', None)
        for k in ('clock', 'padding'):
            shot.pop(k, None)
            if k in bound:
                shot[k] = bound[k]
        shot.pop('caption', None)
        shot.pop('captionStyle', None)
        if edit['caption']:
            get_caption_layout(edit['caption'], font, project['width'], project['height'], edit.get('captionStyle'))
            shot['caption'] = edit['caption']
            if 'captionStyle' in edit:
                shot['captionStyle'] = edit['captionStyle']
        cursor = shot['end']
        result.append(shot)
    project['shots'] = result
    if 'frames' in project:
        project['frames'] = cursor
    return project


def publish(folder, manifest, draft, out, make_video=False, cache=None):
    """Always publish into a new revision, including the applied edit and a reopenable view."""
    project = build_project(folder, manifest, draft, out)
    out.mkdir(parents=True, exist_ok=False)
    write(out/'project.json', project)
    write(out/'draft.json', draft)
    (out/'index.html').write_text(page(manifest['model'], draft, link(folder/'media', out)+'/'), encoding='utf-8')
    launcher(folder, out, resume=True)
    result = dict(directory=str(out), frames=project['shots'][-1]['end'])
    if make_video:
        from .render import render
        report = render(out/'project.json', out/'video.mp4', cache or folder/'.studio-cache')
        write(out/'video.render.json', report)
        result.update({k:report[k] for k in ('sha256','rendered','reused','review','overlaps')})
    return result


def command(a):
    if a.command == 'studio':
        return prepare(a.project, a.out, a.title, a.font)
    manifest = load_studio(a.directory)
    if a.command == 'apply':
        return publish(a.directory, manifest, read(a.draft), a.out, a.render, a.cache)
    from .studio_server import serve
    draft = read(a.draft) if a.draft else default_draft(manifest['model'])
    build_project(a.directory, manifest, draft, a.directory)
    return serve(a.directory, manifest, draft, a.open)
