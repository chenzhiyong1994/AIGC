# Suno 适配

当用户指定 Suno，或者需要 Suno 风格的音乐生成材料时，读这个文件。

完整包的字段与控制卡按下文组织；仅歌词、仅风格或纯器乐请求只取所需部分，不附加声乐或无关控制字段。以下滑杆数值是项目起始建议，需结合当前平台实际能力与试听结果调整，不是保证产出的官方推荐区间。

## 字段拆分

Suno 自定义模式里，建议分开写：

- `Title`
- `Lyrics`
- `Style of Music`
- 必要时再加备注

不要把长篇制作说明混进歌词里。

## 控制卡

当用户会手动在 Suno 里生成时，可以在核心字段后附上控制卡。

```markdown
### Suno 控制卡
- Mode: Custom
- Model:
- Lyrics source: manual / ReMi / Suno generated
- Style source: authored / Magic Wand / Reuse Prompt / Persona / Voice / Inspire / My Taste
- Weirdness:
- Style Influence:
- Audio Influence: 只有在用了上传音频、Voice 或参考音频时才写
- Voice / Persona / Inspire / Uploaded audio:
- Iteration rule:
```

本地记录涉及 `Weirdness`、`Style Influence` 和 `Audio Influence`；使用时核对当前界面可用项，未提供可复现证据时不要承诺随机种子复现。

## 歌词

歌词尽量保留段落标签：

```text
[Intro]
[Verse 1]
[Pre-Chorus]
[Chorus]
[Verse 2]
[Bridge]
[Final Chorus]
[Outro]
```

行长要能唱，不要写成说明文。

标题和 hook 要先于整首词。标题最好能自然进入副歌。

## 风格提示词

写清：

- 风格 / 子风格。
- 速度或 BPM。
- 配器。
- 人声方向。
- 情绪。
- 编曲弧线。
- 制作质感。

## Creative Sliders

把滑杆当作生成策略，不是装饰。

### Weirdness

控制结果是保守还是意外。

建议范围：

- `15-25`：保守、商用、严格 brief。
- `25-35`：主版本的稳定探索。
- `45-60`：旋律或编曲探索。
- `55-70`：实验版。

歌词、风格或人声必须稳定时，不要把 Weirdness 拉太高。

### Style Influence

控制 Suno 跟随风格提示词的强度。

建议范围：

- `85-95`：严格风格、广告、品牌。
- `75-85`：主版本且风格已很清楚。
- `55-70`：探索版，允许混搭。
- 低于 `50`：只适合粗探索。

如果结果偏离目标风格，先提高 Style Influence，再重写整首歌。

### Audio Influence

只有在用了上传音频、Voice、Persona 或其他音频参考时才用。

建议范围：

- `70-90`：强保留参考音频的人声或 demo 感。
- `45-65`：保留部分参考味道，同时允许新编曲。
- `25-45`：只做灵感参考。

如果结果太像粗 demo，就降低 Audio Influence，增加 Style Influence。

## 模板

```markdown
### Title
[标题]

### Lyrics
[带段落标签的歌词]

### Style of Music
[风格]，[BPM]，[人声]，[乐器]，[编曲]，[制作质感]，[情绪]。

### Notes
[第一次结果之后要怎么调]

### Suno 控制卡
- Mode: Custom
- Model:
- Lyrics source:
- Style source:
- Weirdness:
- Style Influence:
- Audio Influence:
- Voice / Persona / Inspire / Uploaded audio:
- Iteration rule:
```

## 边界检查

- 标题是否和副歌 hook 对得上。
- 歌词和风格是否分开。
- 控制值是否符合创作目标。
- 如果用了参考音频或 Voice，Audio Influence 是否写了。
- 如果没用音频参考，Audio Influence 是否标成 N/A。
- 没有要求精确模仿在世艺人的声音。
