#!/usr/bin/env python3
"""本地镜头拆解、模板换料、按镜头渲染和双片对照。只写入新版本。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from shots.project import (bind, blueprint, boundaries, check_receipt, cut_metrics,
                           digest, read, relative, timeline, write)


def inspect(a):
    from shots.board import board
    from shots.detect import analyze

    source = a.video.resolve(strict=True)
    fingerprint = digest(source)
    check_receipt(source, a.timeline, fingerprint)
    cuts = read(a.cuts) if a.cuts else None
    if a.cuts and not isinstance(cuts, list):
        raise ValueError('切点文件应为帧号数组')
    info = analyze(source, sensitivity=a.sensitivity, cuts=cuts)
    info.update(sha256=fingerprint, source=source.name, sensitivity=a.sensitivity)
    edits = None
    summary = dict(directory=str(a.out), shots=len(info['shots']), detected=len(info['detectedCuts']))
    if a.timeline:
        edits = timeline(a.timeline, info['frames'], info['rate'], a.root, a.clip_clock)
        info['cutMetrics'] = metrics = cut_metrics(boundaries(edits), info['detectedCuts'])
        info['notes'].insert(0, '测量页展示自动拆镜，模板沿用输入剪辑表。检测对照含段内切点。')
        summary.update(matched=len(metrics['matched']), missed=metrics['missed'],
                       extra=metrics['extra'], slots=len(edits))
    pattern, bindings = blueprint(source, info, a.out, edits)
    if a.timeline:
        original = read(a.timeline)
        if 'shots' in original:
            for key in ('font', 'audio'):
                if original.get(key):
                    bindings[key] = relative((a.root or a.timeline.parent) / original[key], a.out)
    a.out.mkdir(parents=True, exist_ok=False)
    board(source, info, a.out)
    if digest(source) != fingerprint:
        raise ValueError('分析期间文件有变化，当前结果不完整')
    write(a.out/'template.json', pattern)
    write(a.out/'bindings.json', bindings)
    write(a.out/'analysis.json', info)
    return summary


def run(a):
    if a.command in ('studio', 'apply', 'serve'):
        from shots.studio import command
        return command(a)
    if a.out.exists():
        raise FileExistsError(f'目标已存在，请另选新路径 {a.out}')
    if a.command == 'analyze':
        return inspect(a)
    if a.command == 'compare':
        from shots.review import compare
        return compare(a.reference, a.target, a.out, a.title or a.target.stem, a.timeline, a.anchors, a.root)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.command == 'fill':
        project = bind(a.template, a.bindings, a.out, a.replace)
        write(a.out, project)
        return dict(project=str(a.out), shots=len(project['shots']))
    from shots.render import render
    report = a.out.with_suffix('.render.json')
    if report.exists():
        raise FileExistsError(f'已有导出记录 {report}')
    result = render(a.project, a.out, a.cache or a.out.parent/'.shot-cache')
    write(report, result)
    return dict(output=str(a.out), report=str(report), **{k:result[k] for k in
                ('rendered', 'reused', 'review', 'changedSinceBinding', 'audioChanged',
                 'reclocked', 'normalized', 'resampled', 'overlaps')})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest='command', required=True)
    scan = cmd.add_parser('analyze', help='拆解参考片，导出分镜图、模板和素材表')
    scan.add_argument('video', type=Path)
    scan.add_argument('--sensitivity', type=float, default=1.0, help='切点灵敏度，默认 1.0')
    scan.add_argument('--cuts', type=Path, help='用 JSON 数组指定镜头分界帧，不含首尾')
    scan.add_argument('--clip-clock', choices=['time', 'normalized', 'frames'], default='time',
                      help='导入 clips 时按原时间、先归一到成片帧率或直接按解码帧取材')
    rev = cmd.add_parser('compare', help='双画面同步回看与差异定位')
    rev.add_argument('reference', type=Path)
    rev.add_argument('target', type=Path)
    rev.add_argument('--anchors', type=Path, help='JSON 数组，每项为 [成片帧,参考帧]，不含首尾')
    rev.add_argument('--title')
    for parser in (scan, rev):
        parser.add_argument('--timeline', type=Path, help='既有剪辑表或绑定工程，按成片帧号')
        parser.add_argument('--root', type=Path, help='剪辑表中的素材相对路径基准，默认剪辑表所在目录')
        parser.add_argument('--out', type=Path, required=True, help='新目录')
    fill = cmd.add_parser('fill', help='用素材表绑定模板，可替换指定镜头')
    fill.add_argument('template', type=Path)
    fill.add_argument('bindings', type=Path, nargs='?', help='可省略，改用 --replace 逐个指定全部位置')
    fill.add_argument('--replace', nargs=3, action='append', default=[], metavar=('ID','FILE','START'))
    fill.add_argument('--out', type=Path, required=True, help='新工程 JSON')
    make = cmd.add_parser('render', help='增量渲染并复核解码，默认静音')
    make.add_argument('project', type=Path)
    make.add_argument('--cache', type=Path, help='同一组版本共用，默认输出目录下 .shot-cache')
    make.add_argument('--out', type=Path, required=True, help='新 MP4 文件')
    studio = cmd.add_parser('studio', help='从绑定工程生成可离线打开的镜头编辑器')
    studio.add_argument('project', type=Path)
    studio.add_argument('--out', type=Path, required=True)
    studio.add_argument('--font', type=Path, help='给无字体的工程指定本地字幕字体')
    studio.add_argument('--title')
    apply = cmd.add_parser('apply', help='把可视化修改单应用到新工程目录')
    apply.add_argument('directory', type=Path)
    apply.add_argument('draft', type=Path)
    apply.add_argument('--out', type=Path, required=True)
    apply.add_argument('--render', action='store_true', help='同时导出并校验 MP4')
    apply.add_argument('--cache', type=Path)
    serve = cmd.add_parser('serve', help='在本机启用编辑器的渲染按钮，Ctrl+C 停止')
    serve.add_argument('directory', type=Path)
    serve.add_argument('--draft', type=Path, help='载入指定修改单')
    serve.add_argument('--open', action='store_true', help='打开浏览器')
    a = cli.parse_args()
    if getattr(a, 'root', None) and not a.timeline:
        cli.error('--root 与 --timeline 配合使用')
    if getattr(a, 'cuts', None) and a.timeline:
        cli.error('请选择 --cuts 或 --timeline 作为唯一分镜来源')
    try:
        result = run(a)
        print(json.dumps(result, ensure_ascii=False))
    except ImportError as e:
        cli.exit(2, f'{e}，请参照 references/shot-lab.md 使用已锁定的 Python 环境。\n')
    except (OSError, ValueError, KeyError, TypeError, OverflowError, ZeroDivisionError, subprocess.SubprocessError) as e:
        cli.exit(1, f'{a.command} 失败，{e}\n')


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')
    main()
