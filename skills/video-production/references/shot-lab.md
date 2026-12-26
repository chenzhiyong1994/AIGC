# 本地参考片拆镜与双片对照

已有可读的视频时，按需使用 [shot_lab.py](../scripts/shot_lab.py)。只拆参考片用 `analyze`，只看两版差异用 `compare`，想换片段再用 `fill` 和 `render`。不用上传、登录或调用付费模型。没有本地原片时，只依据实际看到的材料判断。取得链接、下载素材和授权范围由当前任务决定。

## 本地环境

已验证 Windows x64、CPython 3.12、FFmpeg / ffprobe 8.1（libx264）、Edge。需要 [NumPy、OpenCV 和 Pillow](../scripts/shots/requirements.txt)。以下示例从仓库根目录运行，请准备支持 libx264 的 FFmpeg 并把 ffmpeg 和 ffprobe 加入 PATH。新建独立的 Python 环境时执行前两行和安装命令，已有相同依赖时可直接设置 `$py`。把待剪片和替换镜头放在 `output/my-film/video/` 下，示例文件名分别为 `reference.mp4`、`new.mp4`。

```powershell
py -3.12 -m venv .venv-shots
$py = '.venv-shots/Scripts/python.exe'
& $py -m pip install -r skills/video-production/scripts/shots/requirements.txt
$tool = 'skills/video-production/scripts/shot_lab.py'
$work = 'output/my-film/video'
& $py -B -c "import cv2, numpy, PIL; print(cv2.__version__, numpy.__version__, PIL.__version__)"
ffmpeg -version
ffprobe -version
& $py -B $tool --help
```

## 拆解与校准

```powershell
& $py -B $tool analyze "$work/reference.mp4" --out "$work/study"
```

打开作品目录下的 `study/index.html`，点图定位每镜首、中、末帧或变化峰值。先看 `opening.jpg` 与分镜总览，再回看重要段落。画面以首条非封面视频流为准。分析和对照使用恒定帧率，输入须由 FFmpeg 可解码。离线浏览器推荐 H.264 MP4，预览失败先检查原片相对路径、编码和时长。分析页面引用原片，打开时需保留原位置。报告只对应记录的文件哈希。

- `analysis.json` 记录全片规格、候选切点、每镜起止、变化最明显的帧、运动量、光流方向、均色和渐变或闪光候选。所有帧号从 0 起，区间右端不含。运动量是约 1/12 秒间隔的缩略灰度平均绝对差占满量程的百分比。人物、相机、亮度和转场都会影响数值。置信值只表示局部变化强度。
- 对照原片区分文字入场、闪光、真实硬切和连续运镜。一镜内也可能有多个动作。用画面确认起势、接触和结果，写清哪些要保留、哪些交给新内容自由变化。不要以镜头数量要求模型照搬动作。没有自动识别人脸、台词、字幕语义或角色关系。
- 快切漏检可试增大 `--sensitivity`，光效误检可减小。已知边界直接传 `--cuts cuts.json`，例如 `[90,180,270]`。不含首尾，递增整数。保留独立检测的 `detectedCuts`。需要整体作为一段时传空数组。
- 已有剪辑表用 `--timeline edit.json`，可加 `--root 素材相对路径基准目录`。自动识别和已知边界分开出结果。模板沿用原剪辑段，`cutMetrics` 在成片上按 ±2 帧一对一匹配，段内切点也计入。若需声称逐帧匹配，另查每对帧号完全相等。动作标记或叙事段落不一定是硬切，不用它们评估硬切召回率。
- 剪辑表可为下方的绑定工程，或含 `rate` 和连续 `shots` 的段落表，段落至少含 `id,start,end`，可选 `label`。没有源文件时，以已提供的成片为换料示例。也支持整数帧剪辑表 `{fps,clips:[{id,file,sourceStartFrame,frameCount,timelineStartFrame,timelineEndFrame,event,sourceSha256,internalShotCuts}]}`。后三项可省略，段内切点是相对帧。旧工程若先转换帧率再裁切，导入 clips 时加 `--clip-clock normalized`。明确按解码帧号逐帧读取才用 `--clip-clock frames`。带 `normalization=pad-to-target` 的旧段按 YUV420 偶数坐标补边。
- 导入仅处理上述剪辑结构。无法从压平画面恢复生成模型的分层、特效、原生工程或独立人声。不要把量化拆解当作完整创作说明。

## 从结构换料到增量导出

想在画面上拖动字幕、逐帧调整取材或试换镜头顺序时，可以把 `fill` 得到的工程交给[镜头工作台](shot-studio.md)。镜头的 `captionStyle` 可选，字幕中心位置和字号随素材表一起保存。

现成结构只含可改的时间安排和镜头作用，未附原片或声音。可从[四人转镜 12 秒](../assets/shot-templates/ensemble-12.json)或[产品演示 36 秒](../assets/shot-templates/product-36.json)起步。前者把每人的亮相、题字与交接拆开，缩短时复看交接和文字停留。后者从实物细节过渡到操作反馈与结果展示。新内容按实际动作和阅读时间调整，不强行套秒数。直接使用结构时，省略素材表，为每个 ID 传入一组 `--replace ID 文件 入点帧`。复杂转场需要提供已经拍好或渲染好的对应镜头。

```powershell
& $py -B $tool fill "$work/study/template.json" "$work/study/bindings.json" --out "$work/v1.json"
& $py -B $tool render "$work/v1.json" --out "$work/v1.mp4" --cache "$work/.shot-cache"
# 用自己的镜头 ID、素材、入点帧替换。--replace 可重复
& $py -B $tool fill "$work/study/template.json" "$work/study/bindings.json" --replace S002 "$work/new.mp4" 12 --out "$work/v2.json"
& $py -B $tool render "$work/v2.json" --out "$work/v2.mp4" --cache "$work/.shot-cache"
```

`template.json` 仅保存画幅、帧率、镜头顺序、时长与相关参考描述。优先把 label 改成可迁移的叙事作用，保留需要的节奏，主动调整与新动作不合的时长。修改槽位时保持整帧连续、ID 唯一和总帧数一致。`bindings.json` 把每镜关联到可替换素材和入点。复用时可另存一份素材表，按 ID 指向新素材及其实际哈希。换一处用 `--replace`；换一个共享素材的全部引用可在副本中替换对应的 assets 项。新路径相对所属 JSON，命令行替换路径相对工作目录。输入工程有外部音轨和字体时保留关联，不从参考片自动提取声音。

绑定后按本次任务选择工程 JSON 作为该剪辑版本的时间线。每镜可使用以下参数。

| 参数 | 行为 |
| --- | --- |
| `source`、`sourceStart` | 本地视频及非负入点帧。按槽位长度取用，素材不足报错。等比缩放，空余位置补黑 |
| `clock` | 默认 `time` 按恒定源帧率正常速度取样。`normalized` 先用 FFmpeg fps 转到工程时钟再按帧裁切。`frames` 按解码序号逐帧取用，可能改变节奏。换成不同文件的命令行替换默认回到 time，特殊时钟请在绑定表内明确指定 |
| `caption` | 可选固定字幕。工程顶层指定 `font` 字体文件，检查字形、遮挡与断行 |
| `audio` | 工程顶层可选本地独立音轨，按成片长度截取。省略时静音。不会复刻原工程混音或自动补片尾 |

适用于硬切拼接、替换视频段与简单字幕。需精确还原复杂转场、合成或三维镜头时，先从原工程导出对应片段，再接回主时间线。仅换音乐且锁画时，优先沿用已确认的画面流，复核视频帧数和逐帧画面是否一致。

输出使用新路径，选择支持同卷硬链接的文件系统。同一版本组串行共享一个缓存目录，避免混入其他项目的变更记录。根据源内容、帧范围、时钟、字号所依赖的画幅、字体、文字和渲染环境复用片段，损坏条目重建。每次仍会封装并完整解码校验。查看同名 `.render.json` 的 `rendered/reused`、`review`、`overlaps`、`changedSinceBinding` 与 `audioChanged`。从上一次成功导出找到变更段和相邻接缝，检查共用素材是否重复露出、是否为刻意回闪。换音时即使画面全部命中仍须试听。复用比例不等于节省的时间或外部积分。

## 双片对照

```powershell
& $py -B $tool compare "$work/reference.mp4" "$work/v2.mp4" --timeline "$work/v2.json" --out "$work/compare-v2"
# 两版时长不同，有实测动作对位时加 --anchors pairs.json
```

在 `compare-v2/index.html` 用成片控制两侧时间，按差异排序，点击段落、峰值帧、切点或同源片段。可在网址末尾加 `#frame=123` 定位。空格播放，方向键逐帧，L 循环。播放时可能短暂漂移，精查用暂停逐帧和从实际编码成片中抽帧复查。

无剪辑表时按成片检测的镜头划分。有对应工程时传 `--timeline`，优先保留素材关联。工具自身导出的成片会核对同名回执中的工程和影片指纹。两片等长默认按时间，异长默认按比例。动作落点不同可提供 `[[成片帧,参考帧], ...]`，例如 `[[50,50],[95,65],[120,90]]`。两列严格递增，不含首尾，区间内分段线性对齐。在原镜头中间新增的锚点会分段显示。只比较相应段落，不强行对应无关镜头。

`comparison.json` 按成片帧中点取对应参考帧，缩略至 64×36，以画面绝对差、均色差、对应阶段的运动量差按 65%、15%、20% 排序。另列自动检出的新增和未匹配切点。缩略画面一致不能证明文件一致，差异大小不判断好坏。刻意改色、题字和人物替换也可能排在前面。大幅动作变化务必复看连续片段和接缝，不借差异分决定风格。

## 回归

```powershell
& $py -B -m unittest discover -s skills/video-production/evals -p 'test_*.py'
```

覆盖短插镜、闪光、渐变、非恒定输入、源片指纹、换料、区间重叠、错版、热缓存与冷构建一致性。另在真实浏览器中检查双片同步、峰值定位、循环和听音选择。技术回归与创作评价分开。
