# 外部风格与案例素材库

## 作用

将 `awesome-gpt-image-2` 作为可选、只读的设计发现层。它只帮助选择模板、发现相邻案例和提取结构规律，不替代本 Skill 的控制关系、审查与优化闭环。

在以下情况按需使用：

- 用户明确要求参考优质案例、提示词库或外部风格素材。
- UI、信息图、字体海报、品牌触点、电商详情、产品拆解、建筑空间或出版物等模板密集型任务缺少明确方向。
- 需要比较 2–3 个有事实来源的视觉方案。

普通单图、已有明确参考、局部编辑或连续性任务不必检索。

## 数据边界

- 固定版本与文件白名单见 `awesome-gpt-image-2-source.json`。
- 本地缓存默认位于 `.cache/awesome-gpt-image-2/`，不进入 Git。
- 只缓存 `style-library.json`、`cases.json` 和 `templates.md`；不下载案例图片、网站、账户、支付或生成 API 代码。
- 上游仓库许可证不自动覆盖第三方案例。案例默认只作研究参考；商业复用前沿原始链接核验授权。

## 使用命令

首次使用或固定版本更新后同步：

```powershell
node skills/image-design/scripts/awesome-gpt-image-2.mjs sync
```

按自然语言意图检索：

```powershell
node skills/image-design/scripts/awesome-gpt-image-2.mjs search --query "东方木质香水产品海报" --limit 3 --format json
```

检索结果中的 `anchor` 对应本地 `templates.md` 段落。只有选中模板后才按锚点读取该段，不要整份加载模板正文。

只在候选案例确有价值时读取完整提示词：

```powershell
node skills/image-design/scripts/awesome-gpt-image-2.mjs show-case --id 519 --format json
```

## 采用规则

1. 先检查候选模板的 `useWhen`、`guidance`、`pitfalls` 与 `anchor`，再人工确认语义是否匹配；分数只用于排序。
2. 默认选择一个主模板，最多参考两个案例。只提取构图、信息层级、材质、文字和避坑结构，不拼接多条长提示词。
3. `source.status=missing` 的案例不得作为可商用或可再分发素材；有链接也必须核验原作者授权。
4. 把选中的结构翻译成当前任务的主体、场景、构图、光线、色彩、材质、文字和画幅，再进入本 Skill 的审查与优化闭环。
5. 素材库未同步、联网失败或没有可靠匹配时，直接回退到本地 `prompt_patterns.md` 与 `visual_styles.md`，不得阻塞任务或伪造检索结果。

## 更新固定版本

只有人工审查上游数据结构、来源声明和目标 commit 后，才修改 `awesome-gpt-image-2-source.json` 的 `commit`，重新执行同步与 `node --test skills/image-design/evals/test_awesome_gpt_image_2.mjs`。不要自动跟随 `main`。
