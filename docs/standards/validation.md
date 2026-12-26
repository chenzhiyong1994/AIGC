# 仓库验证

## 最小入口

完整离线检查需要 Python 3.10+、Node.js 18+、PowerShell 7 和 Git，无需登录音乐平台、生成图片或访问外部素材库：

```powershell
pwsh -NoProfile -File tools/check.ps1
```

脚本从自身位置定位仓库，任一步失败立即返回非零退出码；图片素材库测试使用临时本地 HTTP 服务。

只改 Skill 或文档时先运行最窄的结构检查；修改对应脚本时再运行其回归：

| 范围 | 命令 |
|---|---|
| 现役 Skill、文档链接、eval 数据 | `python tools/validate_repository.py` |
| 仓库检查器自身 | `python -m unittest discover -s tools/evals -p 'test_*.py'` |
| 图片素材库脚本 | `node --test skills/image-design/evals/test_awesome_gpt_image_2.mjs` |
| 视频引用与已编码质量门禁 | `pwsh -NoProfile -File skills/aigc-video/evals/test_validate_prompt_quality.ps1` |
| 本地拆镜、试剪与媒体检查 | `python -B -m unittest discover -s skills/video-production/evals -p 'test_*.py'` |

视频检查缺少 FFmpeg、字体或图像库时可能跳过对应测试。完整回归请使用[镜头工具环境](../../skills/video-production/references/shot-lab.md#本地环境)，另做[浏览器交互检查](../../skills/video-production/references/shot-studio.md#编辑器交互回归)。

## 结构检查范围

- Git 索引：存在 `.git` 时检查 `output/` 必须为零追踪文件，包括被强制暂存的文件。仅检查路径，不读取或删除产出正文；Git 读取失败会报错。无 `.git` 的源码导出只运行结构检查，此检查不代替公开发布前的历史审计。
- `skills/*/SKILL.md`：每个含文件的 Skill 目录存在入口，完整 frontmatter 分隔、非空 `name` / `description`、名称格式和唯一性。Git 不记录的空目录不视为 Skill，也不会被检查器删除。保留现有 `aigc-image-design`、`aigc-music` 别名，不为目录同名机械重命名。
- 根目录 Markdown，以及 `skills/`、`references/`、`docs/standards/`、`tools/` 的现役 Markdown：检查内联 Markdown 文件链接，解码中文 URL，忽略代码围栏内示例，不访问远程链接。
- `skills/*/evals/evals.json`：检查 JSON、Skill 身份、非空用例、正整数且不重复的 ID、非空 prompt 和 expected_output。
- 不读取 `output/`、`docs/plans/`、本机缓存或账户配置；`evals/fixtures/` 的故意损坏样本由各自回归执行，不作为现役文档链接检查。

这是必要字段检查，不是完整 YAML 解析器；复杂 YAML、锚点、Markdown 引用式链接和章节锚点仍需人工核对。使用 `skill-creator` 时还应执行其 `quick_validate.py`。新增路由优先用 Markdown 文件链接，不仅放在反引号中。

## 行为证据

`evals.json` 是供人工或 Agent 执行的行为场景及验收标准。JSON 结构通过不代表这些场景已经运行，更不代表生成质量通过。

修改触发范围、读取路由或输出边界时，按相关场景核对：实际读取了什么、执行了什么、交付了什么、是否保留用户意图。记录未执行的部分，不把预期输出当成观察结果。

图片/视频测试只覆盖脚本中的机械门禁；素材库测试不证明上游在线可用；音乐登录、播放、调度和平台参数需在对应任务中用实际工具验证。无可见生成结果时不能标为视觉或听觉通过。
