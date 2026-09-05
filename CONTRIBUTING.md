# 参与贡献

感谢你愿意帮助这套 AIGC 创作能力变得更可靠。本项目尤其欢迎能够减少真实失败的改进，而不只是增加更多形容词或更长的提示词。

## 适合贡献的内容

- 新的、边界清楚的创作 Skill。
- 对现有图片、视频、反馈或音乐流程的聚焦改进。
- 有真实失败信号和适用范围的反馈规则。
- 能防止高影响回归的紧凑 eval。
- 平台官方规则更新及其可执行摘要。
- 文档、示例、无障碍和工具兼容性改进。

一次性作品、大型生成媒体、客户素材、聊天全文、个人偏好、`candidate` 规则和未经验证的“万能提示词”不适合直接提交到仓库。它们应留在 Git 忽略的 `.aigc-local/` 或 `output/`。

## 提交前

1. 阅读根目录 [`AGENTS.md`](AGENTS.md)、[`docs/standards/skill-structure.md`](docs/standards/skill-structure.md) 和 [`docs/standards/privacy-and-publication.md`](docs/standards/privacy-and-publication.md)。
2. 把实现细节放在最近的 Skill、reference、eval 或工具文档中，不要扩写项目路由文件。
3. 公共新规则只接受经过匿名化的 `confirmed`：写清范围、失败信号、改进方式、作用节点和证据类型，并移除身份、精确日期、本机绝对路径、私有素材名与可识别项目叙事。
4. 修改 Skill 或文档时运行 `python tools/validate_repository.py`，检查必要字段、文件链接和 eval 数据。
5. 按 [仓库验证](docs/standards/validation.md) 运行与改动最接近的回归；完整离线检查使用 `pwsh -NoProfile -File tools/check.ps1`。人工行为用例与自动测试分别报告，无法运行时说明原因。

## Pull Request 建议

请尽量保持一次 PR 只解决一个问题，并说明：

- 观察到的失败或缺口。
- 为什么现有规则不能覆盖。
- 这次修改的适用范围与不适用范围。
- 使用了什么验证证据。
- 是否改变了外部平台假设、输出边界或隐私风险。

提交贡献即表示你同意按本项目的 [Apache License 2.0](LICENSE) 提供该贡献。
