# 视频提示词社区实践台账

## 用途与证据边界

本文件收纳 GitHub、Reddit 与创作者社区中不与官方事实冲突、且能解释明确失败机制的实践。它不是“热门 Prompt 合集”，也不把单次成功经验升级成模型保证。

使用顺序：

1. 官方能力、参数与平台语法优先。
2. 当前任务的真实素材和成片反馈优先于外部经验。
3. 社区规则只有在适用条件命中时启用。
4. 规则仍失败时，以成片证据降级、修改或移除，不为维护旧结论而解释失败。

### 证据等级

| 等级 | 含义 | 可以怎样使用 |
|---|---|---|
| `C2` | 多个独立来源重复出现，且与官方/跨模型原则一致 | 可作为有条件默认值 |
| `C1` | 单个创作者给出可复现流程或成片案例，机制合理 | 作为候选策略或 A/B 变量 |
| `C0` | 只有主观结论、营销表述或缺少输入/输出证据 | 只记录，不进入提示词流程 |

### 采纳状态

- `adopted-default`：范围命中时默认执行；仍不写成成功保证。
- `conditional`：只有特定瓶颈、素材或后期流程成立时执行。
- `candidate`：值得 A/B，但证据不足以进入默认流程。
- `excluded`：与官方冲突、不可验证、过度外推或对质量没有明确帮助。

每条实践必须能回答：解决什么失败、依赖什么输入、会牺牲什么、怎样验收。回答不了就不采纳。

## 已采纳与条件性实践

### CP-001｜简单镜头只保留一条运动主线

- **状态/证据**：`adopted-default` / `C2`
- **适用**：4–15 秒、一个主体或一个主要交互、无需密集切镜。
- **规则**：主体稳定信息只定义一次；围绕一个连续动作和一个主运镜写清触发、运动、物理响应与末态。不要把五个独立动作并列成愿望清单。
- **失败机制**：多个动作、主体重描和复合运镜争夺有限时长，模型容易漏掉后段、重置主体或自行切镜。
- **不适用**：30 秒完整场景、多主体对话或明确的蒙太奇；这些任务应按阶段或 `Shot N` 编译。
- **来源**：[一主体、一运镜、一连续动作的社区复盘](https://www.reddit.com/r/Seedance_AI/comments/1ux2i1q/the_one_rule_behind_every_seedance_20_prompt_that/)、[Runway Gen-4 官方提示指南](https://help.runwayml.com/hc/en-us/articles/39789879462419-Gen-4-Video-Prompting-Guide)。

### CP-002｜稳定事实只定义一次，镜头条目只写变化

- **状态/证据**：`adopted-default` / `C2`
- **适用**：多镜头、图生视频、已有角色/场景参考。
- **规则**：人物身份、环境和全局风格放在镜头列表之前定义一次；每个镜头只写当前动作、因果、摄影机、可见结果和必要声音。素材已明确的静态信息不逐镜重复。
- **失败机制**：逐镜重新描述同一人物或场景，会制造措辞差异和新的视觉解释机会。
- **来源**：[结构化 Shot List 讨论](https://www.reddit.com/r/Seedance_AI/comments/1toxy1r/stopped_writing_blob_prompts_for_seedance_20/)、[Seedance 长提示词复盘](https://www.reddit.com/r/seedance/comments/1uw7wbd/after_generating_hundreds_of_seedance_videos/)、[Runway 官方指南](https://help.runwayml.com/hc/en-us/articles/39789879462419-Gen-4-Video-Prompting-Guide)。

### CP-003｜先审查首帧中的运动暗示

- **状态/证据**：`adopted-default` / `C2`
- **适用**：图生视频、首帧控制、参考图控制构图。
- **规则**：检查姿势重心、朝向、衣发飘动、运动模糊、尘土、水花和物体形变是否支持目标运动。若首帧暗示冲刺而目标是静止，先修图或换图，不靠文本反向抵消。
- **失败机制**：图像和文本共同构成条件；互相矛盾时，模型必须在起始视觉证据与文字之间猜测。
- **来源**：[Runway Gen-4 官方提示指南](https://help.runwayml.com/hc/en-us/articles/39789879462419-Gen-4-Video-Prompting-Guide)；这是跨模型原则，不外推为 Seedance 专属语法。

### CP-004｜故事板使用“最小充分控制”而非站队

- **状态/证据**：`conditional` / `C1`
- **适用**：切镜顺序、动作走位、构图或摄影机路径是主要瓶颈，且平台支持参考视频或白模。
- **规则**：
  - 若干净场景参考加简短 `Shot N` 已足够，不增加故事板。
  - 若文字持续漏镜、顺序错误或复杂动作走位不可执行，升级为故事板、动作预演或白模。
  - 故事板只负责镜头顺序、构图或走位；身份与成片材质交给独立素材。
  - 面板边框、编号、箭头、文字和相机标记若不应出现在成片，需在素材中清理或明确排除继承。
- **失败机制**：故事板可能提供稀缺的时间/空间结构，也可能引入多格画面和标注污染。收益取决于它是否恰好控制最大瓶颈。
- **来源**：[简洁参考优于复杂故事板的复盘](https://www.reddit.com/r/seedance/comments/1uw7wbd/after_generating_hundreds_of_seedance_videos/)、[故事板提高切镜密度的相反案例](https://www.reddit.com/r/Seedance_AI/comments/1ta09t1/stopped_letting_referencetovideo_freestyle_my/)、[Seedance 2.5 官方白模能力](https://seed.bytedance.com/en/seedance2_5)。

### CP-005｜精确机械轨迹交给动态控制素材

- **状态/证据**：`conditional` / `C1`
- **适用**：钟表指针、仪表、光束、产品部件或物体必须沿指定路径和节拍运动。
- **规则**：用短视频、线/点轨迹、粗白模或预演控制路径；静帧控制外观。若轨迹不准，优先修动态控制素材，而不是继续扩写同义动作词。
- **失败机制**：文字适合表达语义动作，不擅长充当连续坐标和相位曲线。
- **限制**：社区帖子声称“精确到秒”不视为保证；仍须实测，动态素材也要排除身份、背景、色彩和声音污染。
- **来源**：[运动控制轨迹工作流](https://www.reddit.com/r/Seedance_AI/comments/1uoomtk/prompts_are_bad_at_precise_motion_so_draw_the/)、[Seedance 2.5 官方白模与参考能力](https://seed.bytedance.com/en/seedance2_5)。

### CP-006｜多镜头条目使用因果字段，不使用散文段落

- **状态/证据**：`adopted-default` / `C2`
- **适用**：一个生成内有两次以上明确切镜。
- **规则**：全局定义主体/环境/风格；每个 `Shot N` 只保留“触发或承接 → 主动作 → 一个主运镜/景别 → 可见结果 → 必要同步声”。切镜必须承接目光、动作、声音或新信息。
- **失败机制**：结构化条目让每个镜头拥有单一结果，也便于删除不承担叙事功能的切镜。
- **限制**：不采纳“6–8 镜永远最好”“超过 10 镜必坏”等固定数字；镜头数必须服从时长和复杂度。
- **来源**：[结构化 Shot List 讨论](https://www.reddit.com/r/Seedance_AI/comments/1toxy1r/stopped_writing_blob_prompts_for_seedance_20/)、[长提示词复盘](https://www.reddit.com/r/seedance/comments/1uw7wbd/after_generating_hundreds_of_seedance_videos/)。

### CP-007｜真实感来自可观察的不完美

- **状态/证据**：`conditional` / `C1`
- **适用**：真人、UGC、纪录片、家庭录像、旧摄像机或“不要 AI 味”的目标。
- **规则**：根据目标选择少量可见的不完美：皮肤色差/瑕疵、衣料磨损与褶皱、轻微不对称、呼吸和重心微调、犹豫或不规则停顿、手持漂移、自动对焦寻找、曝光恢复或真实运动模糊。每项必须符合拍摄媒介和场景。
- **失败机制**：`photorealistic / cinematic / 8K` 只声明抽象质量，不提供真实摄影、表演和材质证据。
- **限制**：产品洁净广告、图形动画或刻意完美的棚拍不默认加瑕疵；不把所有缺陷一次堆入。
- **来源**：[Seedance 长提示词讨论中的真实感建议](https://www.reddit.com/r/seedance/comments/1uw7wbd/after_generating_hundreds_of_seedance_videos/)、[Google 视频提示指南的手持与光学语言](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/video/video-gen-prompt-guide)。

### CP-008｜风格拆成可见组件，不依赖人名或质量咒语

- **状态/证据**：`adopted-default` / `C2`
- **适用**：所有风格化任务。
- **规则**：用拍摄/动画媒介、调色、对比度、光线、材质纹理、运动特征和镜头行为描述风格。创作者或影片名最多作为沟通速记，最终提示词应保留真正影响画面的组件。
- **失败机制**：人名和“masterpiece”无法说明要迁移什么，也可能带来版权、语义漂移或无效占位。
- **来源**：[结构化 Shot List 讨论](https://www.reddit.com/r/Seedance_AI/comments/1toxy1r/stopped_writing_blob_prompts_for_seedance_20/)、[Google 视频提示指南](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/video/video-gen-prompt-guide)。

### CP-009｜声音先服从后期交付路径

- **状态/证据**：`conditional` / `C1`
- **适用**：后期会替换音乐、需要干净剪辑底或要让动作有同步依据。
- **规则**：若后期另配音乐，生成阶段只写环境底和与画面同步的拟音，并明确无 BGM；若音乐本身控制节拍、情绪或剪辑，则明确保留音乐。声音使用独立句，避免 BGM、环境声和“无音乐”互相冲突。
- **失败机制**：自动生成 BGM 会降低后期替换自由；反过来，音乐驱动内容若删掉音乐会失去节拍控制。
- **来源**：[Seedance 长提示词复盘](https://www.reddit.com/r/seedance/comments/1uw7wbd/after_generating_hundreds_of_seedance_videos/)、[Google 视频提示指南的声音分层](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/video/video-gen-prompt-guide)。

### CP-010｜时间戳是阶段窗口，不是帧锁

- **状态/证据**：`adopted-default` / `C2`
- **适用**：16–30 秒覆盖、对白/音乐同步、编辑定位或顺序复杂的连续镜头。
- **规则**：简单镜头优先“开始—随后—最后”或 `Shot N`；只有完整覆盖、同步和定位需要时才加时间段。时间段表达阶段的进入/退出，不声称某个身体相位会在某帧精确发生。
- **失败机制**：时间戳能组织意图，但文字不是确定性时间轴。社区既有“时间戳帮助长镜顺序”的案例，也有“时间戳影响很小”的相反观察。
- **来源**：[30 秒单镜时间段案例](https://www.reddit.com/r/Seedance_AI/comments/1vg13x1/seedance_25_handled_this_30s_singletake/)、[时间戳作用有限的复盘](https://www.reddit.com/r/seedance/comments/1uw7wbd/after_generating_hundreds_of_seedance_videos/)。

### CP-011｜跨片连续性回到原始身份锚点

- **状态/证据**：`conditional` / `C1`
- **适用**：多段生成拼接、角色跨镜延续。
- **规则**：每段继续引用同一原始身份锚点；上一段尾帧只控制接续构图或状态，不自动成为新的身份标准。若上一段已经漂移，不把漂移帧继续传给下一段。
- **失败机制**：把每轮输出当下一轮唯一真相会累积年龄、体型、服装和场景误差。
- **来源**：[多段角色连续性失败报告](https://www.reddit.com/r/Seedance_AI/comments/1ve80wt/consistency_problem/)、[社区 Seedance Skill 的参考权威规则](https://github.com/Emily2040/seedance-2.0)。

### CP-012｜返修先区分抽样失败与系统失败

- **状态/证据**：`adopted-default` / `C2`
- **适用**：生成结果不稳定或同一错误重复出现。
- **规则**：第一次偶发失败可以原提示重抽；同一失败重复出现时，保留已通过内容，只修改一个相关控制变量。再失败则升级素材、编辑或拆镜。
- **失败机制**：同时改 Prompt、参考图、模式和时长，会失去因果归因，无法知道哪项真正改善结果。
- **来源**：[Runway 官方单变量迭代建议](https://help.runwayml.com/hc/en-us/articles/39789879462419-Gen-4-Video-Prompting-Guide)、[mqrox 社区 Prompt Skill](https://github.com/mqrox/seedance-2.0-prompt-skill)、[Emily2040 社区 Skill](https://github.com/Emily2040/seedance-2.0)。

## 仅作候选，不进入默认流程

| 经验 | 状态 | 原因与处理 |
|---|---|---|
| 明确焦段数值如 `24mm / 35mm / 50mm` 比功能性镜头语言更稳定 | `candidate` / `C1` | 可在平台 A/B；默认先写广角/长焦、透视、景深和叙事目的，精确毫米数不作保证。 |
| 重复一次连续性要求能提高 30 秒稳定性 | `candidate` / `C1` | 可能增加权重，也可能只是冗余。只有真实 A/B 证明有效时保留一次短收束。 |
| 故事板越写实越容易污染身份、草图更稳 | `candidate` / `C0` | 机制合理但公开证据不足；默认使用职责拆分与污染排除，不建立固定画风规则。 |
| 特定标点、emoji 或英文比中文更有效 | `candidate` / `C0` | 缺少机制和受控对比；不作为优化动作。 |

## 明确排除的社区传言

- 固定最佳字数、镜头数、持续时长或所谓“15 秒甜点位”。
- `720p` 一定比 `1080p` 更听话，或任意分辨率天然提高 Prompt 遵循度。
- `4K / 8K / masterpiece / cinematic` 可以替代可见的光线、材质、动作和摄影机设计。
- 参考素材越多越稳定，或单个素材可以同时无冲突地控制身份、动作、场景、风格和声音。
- 时间戳能锁帧，首尾帧能控制中间轨迹，静态图能精确控制接触相位。
- 故事板一定更好或一定更差；长提示词一定更好或一定更差。
- 精确焦段、某个艺术家名、负面词数量或固定 Prompt 模板能普遍提升所有模型。
- 未经官方核实的原生分辨率、参考数量、成功率、模型版本和供应商能力宣称。

## 维护规则

新增社区实践时必须同时记录来源、证据等级、适用范围、失败机制和限制。若它影响核心流程，再把压缩后的动作写入 `prompt-quality-gates.md`；不要让主 Skill 变成链接或技巧堆栈。

若出现相反案例，先缩小适用范围或降级为 `candidate`，不要只选择支持既有观点的帖子。只有官方事实或可重复的本地 A/B 才能推翻现行平台事实与已验证规则。
