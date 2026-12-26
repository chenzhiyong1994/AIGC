# AIGC Creative Skills

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

> 把模糊创意编译成可执行、可审查、可复用的生成契约。

**[访问项目主页 ↗](https://chenzhiyong1994.github.io/AIGC/)** · 浏览创作能力、工作方式和可复制的任务示例。

[![License](https://img.shields.io/github/license/chenzhiyong1994/AIGC?style=flat-square)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/chenzhiyong1994/AIGC?style=flat-square)](https://github.com/chenzhiyong1994/AIGC/commits/main)
[![English docs](https://img.shields.io/badge/docs-English-1677ff?style=flat-square)](README.md)
[![中文文档](https://img.shields.io/badge/docs-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-f97316?style=flat-square)](README.zh-CN.md)

![AIGC Creative Skills 项目封面](docs/assets/aigc-creative-skills-cover.png)

AIGC Creative Skills 是一套面向创作型 AI Agent 的中文能力库，覆盖图片设计、视频分镜与提示词、真实产物反馈、音乐创作，以及少量本地分析工具。

它不是提示词收藏夹，也不靠堆叠“电影感”“高级感”解决问题。这里更关心创作任务里真正难复用的部分：怎样拆清控制职责，怎样让多人动作和摄影机有因果关系，怎样避免参考图互相污染，怎样从真实失败里沉淀下一次能用的规则，以及怎样在没有生成能力时诚实地停在设计边界。

## 为什么做这个项目

生成模型越来越强，但稳定产出仍常常卡在模型之外：需求没有被翻译成可见结果、参考素材职责重叠、动作缺少起因和结束状态、提示词越改越长、失败经验只留在一次聊天里。

这个仓库尝试给出一套轻量而务实的解法：

- **先定义可验收结果**：从用途、主体、空间、动作、镜头、声音和结束状态入手，而不是先堆风格词。
- **控制预算可解释**：每张参考图、每段白模、每条文字约束都只有明确职责，避免多份素材争夺同一个控制权。
- **内置质量闭环**：初稿之后执行一次有证据的审查、最小修正和聚焦复查，只向使用者交付唯一最终版本。
- **真人反馈能复用**：把反馈整理为有范围、有状态、有证据的规则，避免单次偏好污染所有任务。
- **不伪造执行结果**：只有真实文件存在时才记录生成路径；外部平台未调用时，明确交付的是设计或素材包。
- **按需加载上下文**：长平台指南和专项规则放在 references 中，由任务路由读取，减少无关上下文。

## 能力一览

| 入口 | 适合做什么 | 默认交付 |
| --- | --- | --- |
| [`image-design`](skills/image-design/SKILL.md) | 角色设定板、封面、产品图、UI、信息图、品牌/出版视觉、分镜静帧与首尾帧 | 视觉设定、参考职责、审查摘要、唯一优化后提示词 |
| [`video-production`](skills/video-production/SKILL.md) | 本地拆镜、双片对照、模板换料与可视化试剪 | 浏览器时间线、修改单、增量导出的 MP4 |
| [`aigc-video`](skills/aigc-video/SKILL.md) | Seedance 分镜、文生视频/图生视频、延长、编辑、白模与复杂动作 | 导演契约、最小充分参考集、最终视频提示词 |
| [`aigc-feedback`](skills/aigc-feedback/SKILL.md) | 审看图片、提示词或外部成片，定位失败并修正 | 失败层判断与修正版；有复用价值或明确要求时才记录本地学习 |
| [`music`](skills/music/SKILL.md) | 单曲、EP/专辑、歌词、曲风、Suno/Udio 字段、音频参考分析 | 只交付当前请求需要的歌词、曲风、结构或平台字段 |
| [`netease-music-*`](skills/netease-music-assistant/SKILL.md) | 网易云 CLI 安装、实际可用的搜索/播放命令与偏好推荐 | 安装指引或可执行的音乐助手流程 |

图片与视频能力共享一套[审查与优化闭环](references/quality-guides/%E5%AE%A1%E6%9F%A5%E4%B8%8E%E4%BC%98%E5%8C%96%E9%97%AD%E7%8E%AF.md)。视频能力目前对 Seedance 的素材引用、动作导演、首尾帧连续性和信息经济做了较细的约束；音乐能力则把歌词、风格、编曲和平台字段分开，便于继续迭代。

图片任务在用户要求案例启发，或遇到 UI、信息图、字体海报、品牌触点、产品拆解等模板密集场景时，可以按需检索固定版本的 [`awesome-gpt-image-2` 文本素材库](skills/image-design/references/external-style-library.md)。该外挂只缓存模板与案例索引、不下载图片；第三方案例默认用于研究参考，最终提示词仍经过本项目的控制与质量闭环。

## 用自己的视频试剪

可以先在[项目主页](https://chenzhiyong1994.github.io/AIGC/#sample)拖动字幕。要剪自己的视频，先用[镜头工具](skills/video-production/references/shot-lab.md)拆镜并绑定素材，再打开[镜头工作台](skills/video-production/references/shot-studio.md)离线试剪，保存修改单，在本机用原素材导出 MP4。生成文件放在 `output/` 下。

## 快速开始

```bash
git clone https://github.com/chenzhiyong1994/AIGC.git
cd AIGC
```

### 在支持项目指令的 Agent 中使用

直接把仓库作为工作区打开。项目根目录的 [`AGENTS.md`](AGENTS.md) 会根据任务把 Agent 路由到对应 `SKILL.md`；复杂任务再按 Skill 中的“按需读取”加载专项 reference。

你可以从自然语言开始：

```text
为一款东方木质香水设计 3:4 产品海报。先做提示词，不实际生图。
```

```text
把这段 15 秒双人对决改成可投喂 Seedance 的图生视频方案，重点保证攻防连续和行动轴稳定。
```

```text
根据我给的音频参考，提取可描述的速度、配器和制作质感，做一首原创歌曲方案，不模仿原曲旋律。
```

### 在其他 Agent 或工作流中使用

显式指定入口即可，例如：

```text
请完整读取 skills/aigc-video/SKILL.md，并只加载当前任务要求的 references，然后完成下面的需求：……
```

这些文件是可阅读、可改造的工作流规范，不依赖私有编排服务。真实图片生成、视频平台提交和音乐平台生成仍取决于你的外部工具：Codex 可使用运行时 `imagegen`，其他 Agent 可以接入等价适配器；没有适配器时只交付提示词或设计。仓库不会内置或收集相应凭证。

## 工作方式

![从创意到可复用能力的八阶段工作流程](docs/assets/aigc-workflow.png)

这条链路有意保持短小。简单任务可以只交付一条提示词；只有参考依赖、跨镜连续性或平台约束确实需要时，才升级为素材包。

## 仓库结构

```text
.
├── AGENTS.md               # 项目边界与任务路由
├── skills/                 # 可直接读取的领域能力
│   ├── image-design/
│   ├── aigc-video/
│   ├── video-production/
│   ├── aigc-feedback/
│   ├── music/
│   └── netease-music-*/
├── references/             # 跨 Skill 的风格与质量参考
├── site/                   # GitHub Pages 项目主页（纯静态，无构建依赖）
├── docs/standards/         # Skill 结构和任务归档标准
└── tools/audio/            # 音频参考的客观特征分析工具
```

版本控制只维护可复用能力、标准与紧凑 eval。`output/` 是本地任务目录，不进入 Git 或开源发布；即使强制暂存，仓库校验也会报错。取消追踪不删除本地文件，也不抹除旧提交中的产物；发布前仍须检查历史边界。保存与清理规则见 [输出归档标准](docs/standards/output-archive.md)。

反馈学习分成两层：仓库内只有经过匿名化和复用审查的 `confirmed` 公共基线；你自己的偏好、客户反馈、单次项目证据和所有 `candidate` 写入 Git 忽略的 `.aigc-local/`。这样可以在本机持续学习，又不会让某个使用者的审美和项目语境改变其他人的默认行为。规则提升与发布检查见[隐私与公开发布标准](docs/standards/privacy-and-publication.md)。

## 设计原则

1. **事实优先于想象**：看不到真实产物时，不声称完成视觉或听觉验证。
2. **最小充分控制**：素材数量服从职责，而不是服从平台上限。
3. **先闭合因果，再追求气氛**：复杂动作先解决空间、动力、接触、受力与结束状态。
4. **规则必须有范围**：一次主观反馈不会自动升级成全局真理。
5. **创作与执行分层**：设计能力可以独立复用，外部生成器可以按需替换。
6. **中文优先、字段兼容**：项目指令和交付以中文为主，平台字段和必要提示词保留通用格式。

## 本地音频分析（可选）

[`tools/audio`](tools/audio/README.md) 可以从本地音频提取时长、BPM 候选、节拍、能量、频谱和音色特征，再由音乐 Skill 转译成原创创作方向。

```powershell
python -m venv .venv-audio
.venv-audio\Scripts\pip install -r tools\audio\requirements-audio.txt
.venv-audio\Scripts\python tools\audio\analyze_reference.py path\to\reference.mp3 --out analysis.json
```

音频解码能力依赖本机可用的 FFmpeg。参考音频只用于抽取可描述特征，不应复制受保护的旋律、歌词、歌手声音或完整编曲。

## 安全与隐私

- 不要提交 `.env`、Cookie、Token、API Key、私钥、登录二维码、客户素材或包含个人路径的运行日志。
- 不要提交 `.aigc-local/` 或 `output/`；其中可能包含个人偏好、客户语境、素材映射和运行证据。
- 网易云相关 Skill 只提供配置占位符；真实 `appId` 和 `privateKey` 必须保留在本地配置中。
- 向公共规则贡献经验前，先移除身份、精确日期、本机路径、私有素材名和可识别剧情，并把证据抽象为非识别性的证据类型。
- 如果发现仓库中可能存在敏感信息，请按照 [`SECURITY.md`](SECURITY.md) 私下报告，不要在公开 Issue 中粘贴凭证。

## 参与共建

本地维护可运行 `pwsh -NoProfile -File tools/check.ps1`；环境要求、聚焦命令及自动检查的覆盖边界见 [仓库验证](docs/standards/validation.md)。

项目主页通过 GitHub Pages 自动发布；页面文件、本地预览和部署方式见 [主页维护说明](docs/standards/project-homepage.md)。

如果你也在和生成模型打交道，欢迎贡献能够被验证的失败案例、平台规则更新、紧凑 eval，或一个更清楚的控制方式。提交前请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

比起再收集一百条“万能提示词”，我们更期待一条能解释“为什么会失败、怎样最小修好、什么场景才能复用”的规则。如果这个项目恰好帮你少走了一次弯路，也欢迎把你的使用结果带回来。

## 许可证

本项目采用 [Apache License 2.0](LICENSE)。引用的第三方产品名称和平台文档归各自权利人所有。
