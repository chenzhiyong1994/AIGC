# 已学习反馈规则索引

## 两层规则

- **公共基线**：仓库内受 Git 跟踪的规则，只包含经过匿名化和复用审查的 `confirmed` 机械约束。
- **本地学习**：Git 忽略的 `.aigc-local/aigc-feedback/`，保存单次反馈、个人偏好、客户项目证据和所有 `candidate`。

优先级为：当前用户要求与可见产物 → 当前项目 `runtime_state.md` → 匹配的本地学习规则 → 匹配的公共基线。较低层不得覆盖较高层。

## 路由

- 图片提示词、真实图片、角色设定或图片参考素材：读取 [图片反馈公共基线](image-rules.md)；若 `.aigc-local/aigc-feedback/image-rules.md` 存在，再按需读取。
- 视频反馈先选择最相关的一组公共基线；若 `.aigc-local/aigc-feedback/video-rules.md` 存在，再读取其中范围匹配的本地条目：

| 当前视频范围 | 公共基线 |
|---|---|
| 大环境、远距人物、环境事件或环境主导运镜 | [环境尺度与远距场面](video-rules/environment-scale.md) |
| 短时长片段、复杂节拍或剧情压缩 | [视觉短片与时间预算](video-rules/visual-shortfilm.md) |
| 动作参考、多参考素材、占位道具、关键接触或 `@素材` 职责 | [动作参考与素材契约](video-rules/motion-reference.md) |

完整公共 ID 与维护入口见 [视频反馈规则索引](video-rules.md)。其他任务不要加载无关领域。

## 状态

- `candidate`：单次主观反馈或根因尚未验证，只能保存在本地学习层。
- `confirmed`：长期偏好、已验证硬约束，或同类失败在独立任务中重复出现。本地 `confirmed` 仍默认留在本地。
- `retired`：已撤销、被否定或被新规则替代，不再应用；保留在产生它的本地事实源。

## 公开维护

把规则贡献到公共基线前，必须满足 [隐私与公开发布标准](../../../docs/standards/privacy-and-publication.md)：用户明确要求公开、规则已达到 `confirmed`、原始项目证据已抽象为证据类型，并完成身份、路径、日期与题材叙事清理。普通反馈处理不得自动修改公共基线。
