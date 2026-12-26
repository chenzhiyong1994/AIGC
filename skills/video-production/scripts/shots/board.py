"""Generate a local, seekable shot list and real frame samples of the reference."""
from html import escape
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw

from .project import link


def frames(video, info, wanted):
    scale = 288 / max(info['width'], info['height'])
    w, h = [max(1, round(info[k] * scale)) for k in ('width', 'height')]
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-protocol_whitelist', 'file',
           '-i', str(video.resolve()), '-map', '0:V:0',
           '-vf', f'scale={w}:{h}:flags=area', '-fps_mode', 'passthrough', '-pix_fmt', 'rgb24',
           '-f', 'rawvideo', '-']
    result = {}
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        for f in range(info['frames']):
            buf = proc.stdout.read(w*h*3)
            if len(buf) != w*h*3:
                raise ValueError('镜头缩略图解码中断')
            if f in wanted:
                result[f] = Image.frombytes('RGB', (w,h), buf)
        if proc.stdout.read(1) or proc.wait():
            raise ValueError('生成缩略图时源片帧数发生变化')
    return result


def sheet(tiles, numbers, cols, dest):
    w, h = next(iter(tiles.values())).size
    canvas = Image.new('RGB', ((w+4)*cols, (h+24)*((len(numbers)+cols-1)//cols)), '#10131a')
    draw = ImageDraw.Draw(canvas)
    for i, n in enumerate(numbers):
        x, y = (i % cols)*(w+4), (i//cols)*(h+24)
        canvas.paste(tiles[n], (x,y))
        draw.text((x+4,y+h+3), f'F {n:05d}', fill='#e4e9ef')
    canvas.save(dest, quality=90)


def board(video: Path, info: dict, out: Path):
    fps = info['fps']
    opening = sorted(set(round(t) for t in np.arange(0, min(info['frames'], fps*3), fps/6)
                         if round(t) < info['frames']))
    shots = info['shots']
    for s in shots:
        s['samples'] = [s['start'], (s['start']+s['end']-1)//2, s['end']-1]
    wanted = set(opening) | {n for s in shots for n in s['samples']}
    tiles = frames(video, info, wanted)
    sheet(tiles, opening, min(6, len(opening)), out/'opening.jpg')
    chunks = []
    for i in range(0, len(shots), 12):
        name = f'board-{i//12+1:02}.jpg'
        sheet(tiles, [n for s in shots[i:i+12] for n in s['samples']], 3, out/name)
        chunks.append(f'<a href="{name}">分镜 {i+1}–{min(i+12,len(shots))}</a>')
    thumbs = out/'frames'
    thumbs.mkdir()
    for n in wanted:
        tiles[n].save(thumbs/f'{n}.jpg', quality=88)
    cards = []
    for s in shots:
        a, b = s['start'], s['end']
        color = '#%02x%02x%02x' % tuple(s['color'])
        pictures = ''.join(f'<button data-f="{n}" title="定位到第 {n} 帧"><img loading="lazy" '
                           f'src="frames/{n}.jpg" alt="第 {n} 帧"><span>{n}</span></button>'
                           for n in s['samples'])
        cards.append(f'''<article data-first="{a}" data-until="{b}">
          <div><b>{escape(s['id'])}</b>　{a/fps:.2f} – {b/fps:.2f} 秒　
          <small>{escape(s.get('label') or s['transition'])}</small></div>
          <section>{pictures}</section><small><i style="background:{color}"></i>
          {b-a} 帧　·　运动量 {s['motion']:.1f}%　·　{escape(s['direction'])}
          <button data-f="{s['peak']}">变化峰值　{int(s['peak'])} 帧 ↗</button></small></article>''')
    notes = ''.join('<p>'+escape(s)+'</p>' for s in info['notes'])
    events = ''.join(f'<button data-f="{e["start"]}">{escape(e["kind"])} · {e["start"]} 帧</button>'
                     for e in info['events'])
    body = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>镜头拆解 · {escape(video.stem)}</title><style>
*{{box-sizing:border-box}} body{{margin:0;background:#101317;color:#f5f6f7;font:15px/1.65 system-ui}}
main{{max-width:1600px;margin:auto;padding:3vw;display:grid;grid-template-columns:40% 1fr;gap:3vw}}
aside{{position:sticky;top:3vh;align-self:start;max-height:94vh;overflow:auto}}
video{{width:100%;max-height:47vh;background:black;display:block}} b,a,button:hover,em{{color:#84edd2}}
a,em{{font-size:14px;font-style:normal;margin-right:12px}}p,small{{color:#adb7c2;font-size:14px}}h1{{font-size:clamp(20px,2vw,32px);overflow-wrap:anywhere;margin:10px 0}}
section{{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:12px 0}}
button{{position:relative;cursor:pointer;border:none;background:#232b34;border-radius:5px;color:#ebf2f5;padding:5px 10px;font:inherit}}
button:focus-visible,button:hover{{outline:2px solid #84edd2}}section button{{padding:0;overflow:hidden}}
img{{display:block;width:100%}}span{{position:absolute;bottom:0;left:0;background:#000b;padding:0 6px}}
article{{border-top:1px solid #343b44;padding:18px 0}}article.active{{border-top-color:#84edd2}}
i{{display:inline-block;width:16px;height:16px;vertical-align:middle;border-radius:4px;margin-right:7px}}
@media(max-width:840px){{main{{display:block}}aside{{position:static;max-height:none}}}}
</style><main><aside><em>参考片拆解　 /　 {len(shots)} 镜　·　{info['frames']} 帧　·　{fps:.3f} fps</em>
<h1>{escape(video.stem)}</h1><video controls playsinline preload="auto" src="{link(video,out)}"></video>
<p id="clock">选择起始、中间或末帧定位，点击播放器继续播放。</p>
<a href="opening.jpg">开头三秒 ↗</a>{' '.join(chunks)}<p><a href="analysis.json">测量数据</a>
<a href="template.json">结构模板</a><a href="bindings.json">素材表</a></p>{notes}{events}</aside>
<div>{''.join(cards)}</div></main><script>
const v=document.querySelector('video'),fps={fps};
function tick(){{
const f=Math.max(0,Math.min({info['frames']-1}, Math.floor(v.currentTime*fps+.0001)));
document.querySelector('#clock').textContent='第 '+f+' 帧　/　'+v.currentTime.toFixed(3)+' 秒';
document.querySelectorAll('article').forEach(a=>a.classList.toggle('active',f>=+a.dataset.first&&f<+a.dataset.until));
}}
v.ontimeupdate=tick;v.onseeked=tick;
v.onerror=()=>document.querySelector('#clock').textContent='请检查原片路径和浏览器解码支持';
document.querySelectorAll('button').forEach(b=>b.onclick=()=>{{v.pause();v.currentTime=(+b.dataset.f+.25)/fps;
if(innerWidth<=840)v.scrollIntoView({{block:'center'}})}});
</script></html>'''
    (out/'index.html').write_text(body, encoding='utf-8')
