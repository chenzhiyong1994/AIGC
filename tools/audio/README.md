# 音频参考分析工具

本目录提供项目内音频参考分析的最小工具链，用于把用户提供的音频文件转成音乐创作可用的客观特征。

## 环境

项目本地虚拟环境：

```powershell
.venv-audio\Scripts\python.exe
```

依赖声明见 `requirements-audio.txt`，不代表当前机器已经安装。建环境与安装命令见 [项目 README](../../README.zh-CN.md#本地音频分析可选)。

音频解码需要本机可用的 ffmpeg。Windows 可以通过 winget 安装：

```powershell
winget install Gyan.FFmpeg
```

安装后运行 `ffmpeg -version` 验证；如果新安装的命令尚未进入当前终端的 `PATH`，请重启终端。

## 使用

```powershell
.venv-audio\Scripts\python.exe tools\audio\analyze_reference.py path\to\reference.mp3 --out output\<project-slug>\music\reference-analysis.json
```

输出字段包括：

- 文件元数据
- 时长、采样率
- 估算 BPM、节拍数量、onset 密度
- 调性候选
- 能量曲线
- 频谱、MFCC、zero-crossing 等音色指标

## 注意

- 该脚本输出客观特征，不直接生成“相似歌曲”。
- 后续音乐材料包应把分析结果转译为原创风格提示词、编曲方向和平台参数建议。
- 不应复制参考音频的受保护旋律、歌词、歌手声音或完整编曲。
