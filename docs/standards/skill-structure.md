# AIGC Skill 结构标准

## 目标

让每个 skill 容易触发、容易执行、容易维护。

本项目把单轮“审查 → 优化 → 聚焦验收”作为图片和视频交付前的默认质量闭环；真人反馈仍是最终裁决，并通过反馈 Skill 作用于后续任务。

## 推荐结构

```text
skills/<domain>/
  SKILL.md
  references/
    <authoritative-guide>.md
  evals/
    evals.json
```

不是每个 skill 都需要完整结构。只保留当前真正会用到的文件。
`workflow.md` 只在确实需要单独的流程说明时保留。

## SKILL.md

必须包含：

- frontmatter：`name` 和 `description`
- 触发范围
- 核心步骤
- 需要读取哪些 reference
- 输出边界

已有 `image-design` / `music` 目录分别使用 `aigc-image-design` / `aigc-music` 作为 frontmatter 名称，保留这些既有标识符；eval 的 `skill_name` 与 frontmatter 一致。新增 Skill 默认目录与名称一致。验证方法见 [仓库验证](validation.md)。

不要在 `SKILL.md` 里塞长案例、长平台说明或完整审稿清单。图片与视频 Skill 只保留节点和读取路由，共享细节以 `references/quality-guides/审查与优化闭环.md` 为单一事实来源；Seedance 特有的主结果、控制预算、时空因果与参考污染门禁放在 `skills/aigc-video/references/prompt-quality-gates.md`。

长 reference 必须按任务条件路由：平台参数、复杂动作导演层和多图控制层只在相关任务中完整读取；简单 prompt-only 不得为了“全面”加载全部参考。按领域拆分的真人反馈规则也只加载当前领域。

## References

`workflow.md`：任务步骤和分支，按需保留。

`<authoritative-guide>.md`：任务确实需要反复读取的权威指南或其执行摘要。文件名按内容命名，不要求固定模板库。

`platforms/<platform>.md`：平台适配说明。

不为每个领域重复创建 `quality_check.md`。共享审查与优化规则统一维护在 `references/quality-guides/审查与优化闭环.md`；平台或领域特有的高风险项仍放在最近的 reference。

## 知识分层与单一事实来源

同一条知识只在最接近事实的位置维护正文，其他层只做路由，不复制展开：

| 层级 | 负责什么 | 不负责什么 |
|---|---|---|
| `SKILL.md` | 触发范围、核心流程、读取路由、输出边界 | 长案例、完整检查表、单次项目结论 |
| 领域 `references/` | 平台事实、稳定机制、质量门禁、可复用操作方法 | 当前任务版本、逐字用户反馈 |
| `aigc-feedback/references/` | 经匿名化审查的 `confirmed` 公共反馈基线 | 重复通用门禁、把单次题材扩成全局偏好 |
| `references/*-samples/` | 用户确认的静态视觉证据、样本职责和选择索引 | 视频时间轴、动作轨迹、运镜保证、默认上传清单 |
| `.aigc-local/` | 个人偏好、所有 `candidate` 与本地证据；Git 忽略 | 自动改变公共默认规则 |
| `output/<project-slug>/` | 当前任务资产、唯一活跃提示词、状态和最新反馈 | 跨项目规范、默认模板、长期素材库 |

写回时按事实类型选择唯一落点：平台事实进入权威指南；跨任务稳定机制进入最近的领域 reference；真人反馈优先留在已有的当前 `runtime_state.md`，没有状态文件时留在当前交付或会话；可复用时先进入已忽略的 `.aigc-local/`；公开贡献遵循 [隐私与公开发布标准](privacy-and-publication.md)；只有用户明确确认的静态图片才能进入样本库。任务实例不得反向成为全局默认，样本图也不得因为“已确认优质”自动成为视频控制素材。

## Eval

eval 只验证容易回归的边界行为：

- 是否触发正确 skill。
- 是否误报已生成文件。
- 是否错误询问图片渠道。
- 是否把 prompt-only 写成已生成。
- 是否把视频/音乐素材包误写成已生成成品。
- 是否跳过审查直接交付初稿。
- 是否让单次、范围有限的真人反馈污染所有后续任务。

不要用 eval 推动模型做长篇自我审稿；只验证高影响边界、自动优化结果和反馈作用范围。

## Specialist 入口

按任务实际范围进入对应 specialist：

- 图片：`skills/image-design`
- 视频：`skills/aigc-video`
- 图片、提示词与外部成片的真人反馈：`skills/aigc-feedback`
- 音乐：`skills/music`

视频任务可以包含参考图、关键帧、首尾帧和图生视频提示词。当前以即梦 Seedance 2.5 官方指南为核心：按任务模式使用“素材描述、一句话概述、具体情节、全局补充”等官方结构，长视频、延长、编辑和白模使用各自公式。完整方案只补充视频实际需要的文生图提示词，不重复输出内部分析或同义提示词。只有用户明确要求实际生图时，才按 `image-design -> imagegen` 执行。

不设置额外总控入口，不强行升级为重型交付包。

“审查”和“优化”是图片/视频 specialist 的内部节点，不拆成独立 Skill；“反馈”需要跨任务触发、修正和知识沉淀，因此单独维护为 `skills/aigc-feedback`。

## 图片生成边界

`skills/image-design` 只做图片设计和提示词。

真实位图生成交给运行环境提供的 `imagegen` 或等价适配器；适配器不可用时只交付提示词或设计。

本项目不维护图片执行通道、token probe、模型路由或备用通道。

## 输出边界

prompt-only 不创建 `assets/` 或 `logs/`。

只有真实文件存在时才列路径。

视频和音乐默认是外部手动生成，不声称本 workflow 已生成成品。
