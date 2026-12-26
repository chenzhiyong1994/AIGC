# 项目主页

访问 [AIGC Creative Skills 项目主页](https://chenzhiyong1994.github.io/AIGC/)。主页以中文介绍创作能力、工作方式和入门示例，完整能力规范继续在 GitHub 仓库中维护。

## 文件与本地预览

- [`site/index.html`](../../site/index.html)：页面内容、能力入口、静图字幕试排和默认图片任务示例。
- [`site/styles.css`](../../site/styles.css)：响应式布局、视觉风格和减少动态效果的适配。
- [`site/script.js`](../../site/script.js) 负责静图试排、任务示例切换与复制。默认图片示例与 HTML 保持一致。
- [`site/assets/`](../../site/assets/)：随站点发布的自托管素材。`cloud-bridge.webp` 是项目已确认的「断桥同行」静态样本的 WebP 压缩版本；不代表视频生成结果。

无需安装依赖或执行构建，在仓库根目录运行：

```powershell
python -m http.server 4173 --bind 127.0.0.1 --directory site
```

访问 `http://127.0.0.1:4173`。发布前检查桌面与手机布局、导航、图片、试剪、分镜、音乐四类任务示例和复制状态。禁用 JavaScript 时仍可阅读主页、打开能力入口并手动复制默认示例。剪贴板不可用时页面会选中文字，提示手动复制。

首屏 [《断桥同行》](../../site/index.html#sample) 演示从画面要求到原图再到局部改字。检查拖动、键盘微调、字号、越界保护、原图切换、复位与复制要求。这里只试排单行静图字幕，复制的中心坐标和字号可交给 Agent 在[镜头工作台](../../skills/video-production/references/shot-studio.md)复用。实际画幅、字体和人物运动须在本地工程复查。不要把本地作品、工作台副本、修改记录或渲染服务放进站点。

## GitHub Pages 发布

[`pages.yml`](../../.github/workflows/pages.yml) 使用 GitHub 官方 Pages Actions，并固定 Action 提交版本。仓库 Settings → Pages → Build and deployment 的 Source 设为 **GitHub Actions**。

推送到 `main` 且改动 `site/**` 或工作流本身时自动部署，也可在 Actions 中手动运行 **Deploy project homepage**。发布仅上传 `site/`；不上传整个仓库。工作流使用 `github-pages` environment 与 `pages: write`、`id-token: write` 权限。

部署成功后检查 [Actions](https://github.com/chenzhiyong1994/AIGC/actions/workflows/pages.yml) 和线上主页。只修改 README 不会触发页面重部署。

迁移仓库时同时更新 HTML 元数据、站内 GitHub 链接、JavaScript 示例入口与 README 中的主页地址。主页资源使用相对路径，支持 `/AIGC/` 项目子路径。

官方配置说明见 [Using custom workflows with GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)。
