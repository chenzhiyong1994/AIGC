param(
    [Parameter(Mandatory = $true)]
    [string]$Path
)

# 这是确定性的结构门禁，不替代 Seedance 成片 A/B 测试。导演检查只在单个视频代码块内运行。
$ErrorActionPreference = 'Stop'
$resolvedPath = (Resolve-Path -LiteralPath $Path).Path
$content = Get-Content -LiteralPath $resolvedPath -Raw
$errors = [System.Collections.Generic.List[string]]::new()

function ConvertTo-NormalizedImageRef {
    param([string]$Value)

    $number = [regex]::Match($Value, '\d+').Value
    return "@图片$number"
}

function Test-ReferenceIndex {
    param([string]$Reference, [int]$Limit)

    $number = [regex]::Match($Reference, '\d+').Value
    $index = 0
    return [int]::TryParse($number, [ref]$index) -and $index -ge 1 -and $index -le $Limit
}

function Test-ImageSignature {
    param(
        [string]$ImagePath,
        [string]$Extension
    )

    $buffer = [byte[]]::new(12)
    $stream = $null
    try {
        $stream = [System.IO.File]::OpenRead($ImagePath)
        $bytesRead = $stream.Read($buffer, 0, $buffer.Length)
    }
    catch {
        return $false
    }
    finally {
        if ($null -ne $stream) {
            $stream.Dispose()
        }
    }

    $normalizedExtension = $Extension.ToLowerInvariant()
    if ($normalizedExtension -eq '.png') {
        $pngSignature = [byte[]](0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A)
        return $bytesRead -ge 8 -and -not (Compare-Object $pngSignature $buffer[0..7])
    }
    if ($normalizedExtension -in @('.jpg', '.jpeg')) {
        return $bytesRead -ge 2 -and $buffer[0] -eq 0xFF -and $buffer[1] -eq 0xD8
    }
    if ($normalizedExtension -eq '.webp') {
        $riff = [System.Text.Encoding]::ASCII.GetString($buffer, 0, 4)
        $webp = if ($bytesRead -ge 12) { [System.Text.Encoding]::ASCII.GetString($buffer, 8, 4) } else { '' }
        return $riff -eq 'RIFF' -and $webp -eq 'WEBP'
    }

    return $false
}

if ([string]::IsNullOrWhiteSpace($content)) {
    $errors.Add('Prompt file is empty')
}

if ($content -notmatch '视频提示词') {
    $errors.Add('Missing 视频提示词 heading or label')
}

$unresolvedPatterns = @(
    '\[开始秒数\s*-\s*结束秒数\]',
    '\[参考素材类型\]',
    '\[具体修改对象',
    '\[动作与变化描述\]',
    '\[生效时序\]',
    '\{[^}\r\n]+\}'
)

foreach ($pattern in $unresolvedPatterns) {
    if ($content -match $pattern) {
        $errors.Add("Unresolved template placeholder matched: $pattern")
    }
}

$timeRanges = [regex]::Matches($content, '(?<!\d)(?<start>\d+(?:\.\d+)?)\s*(?:s|秒)?\s*[-–—]\s*(?<end>\d+(?:\.\d+)?)\s*(?:s|秒)')
foreach ($range in $timeRanges) {
    $tailStart = $range.Index + $range.Length
    $tailLength = [Math]::Min(12, $content.Length - $tailStart)
    $tail = if ($tailLength -gt 0) { $content.Substring($tailStart, $tailLength) } else { '' }
    if ($tail -match '^\s*(?:的)?(?:倒计时|倒数)') {
        continue
    }

    $start = [double]$range.Groups['start'].Value
    $end = [double]$range.Groups['end'].Value
    if ($end -le $start) {
        $errors.Add("Invalid time range: $($range.Value)")
    }
}

$promptBlocks = [regex]::Matches($content, '(?s)```(?:text)?\s*(?<body>.*?)\s*```')
$directorBodies = [System.Collections.Generic.List[string]]::new()
foreach ($promptBlock in $promptBlocks) {
    $candidateBody = $promptBlock.Groups['body'].Value
    if ($candidateBody -match '(秒|向前延长|向后延长|连续镜头|视频)') {
        $directorBodies.Add($candidateBody)
    }
}
if ($directorBodies.Count -eq 0) {
    $directorBodies.Add($content)
}

foreach ($body in $directorBodies) {
    $isDuel = $false
    $duelSignalPattern = '(对决|对峙|交锋|格斗|决斗|互相.{0,20}(?:冲|攻击|挥剑))'
    foreach ($duelMatch in [regex]::Matches($body, $duelSignalPattern)) {
        $prefixStart = [Math]::Max(0, $duelMatch.Index - 24)
        $prefix = $body.Substring($prefixStart, $duelMatch.Index - $prefixStart)
        if ($prefix -match '(?:不出现|不要|禁止|避免|无需|没有|无)[^。；;！!\r\n]{0,12}$') {
            continue
        }
        $isDuel = $true
        break
    }
    if ($isDuel) {
        $hasActionAxis = $body -match '(行动轴|轴线|不越轴|不过轴|同一轴侧|两人连线|双方连线|人物连线)'
        $hasCameraAxisSide = $body -match '(?:(?:摄影机|相机|镜头).{0,24}(?:行动轴|轴线|两人连线|双方连线|人物连线|两人中线).{0,14}(?:一侧|同侧|左侧|右侧|南侧|北侧)|(?:行动轴|轴线|两人连线|双方连线|人物连线|两人中线).{0,24}(?:摄影机|相机|镜头).{0,14}(?:一侧|同侧|左侧|右侧|南侧|北侧))'
        $hasOpposedFacing = (
            $body -match '(?:画面)?左(?:侧|方)?.{0,30}(?:身体|躯干|脚尖|面向|朝向|朝).{0,12}右' -and
            $body -match '(?:画面)?右(?:侧|方)?.{0,30}(?:身体|躯干|脚尖|面向|朝向|朝).{0,12}左'
        ) -or $body -match '(互相面对|相向而立|面对对方)'
        $hasMutualEyeline = $body -match '(目光|视线).{0,25}(互锁|相接|锁定.{0,6}彼此|对手|对方|彼此|对视)|相互注视|双方.{0,12}(?:目光|视线)'
        $positiveCameraFacing = @(
            [regex]::Matches($body, '(?:角色\s*[A-Z甲乙]|男剑客|女剑客|男主|女主|人物).{0,12}(?:面向|面对|看向|正对).{0,6}(?:镜头|摄影机|相机)') |
                Where-Object { $_.Value -notmatch '(不|不要|禁止)' }
        ).Count -gt 0
        $hasFacingConflict = (
            $positiveCameraFacing -and
            $body -match '(身后|背后)' -and
            $body -match '(互相对峙|冲向彼此|面对对方|交锋|对决)'
        )

        if ($hasFacingConflict) {
            $errors.Add('[DIRECTOR-SPATIAL] Duel blocking contradicts itself: a participant faces camera while the opponent is behind them')
        }
        if (-not $hasActionAxis) {
            $errors.Add('[DIRECTOR-SPATIAL] Duel is missing an action axis and a no-axis-crossing camera rule')
        }
        if (-not $hasCameraAxisSide) {
            $errors.Add('[DIRECTOR-SPATIAL] Duel is missing the camera side relative to the action axis')
        }
        if (-not $hasOpposedFacing) {
            $errors.Add('[DIRECTOR-SPATIAL] Duel is missing opposed body/screen directions for both participants')
        }
        if (-not $hasMutualEyeline) {
            $errors.Add('[DIRECTOR-SPATIAL] Duel is missing a closed eyeline between the participants')
        }
    }

    $positiveGapAction = @(
        [regex]::Matches(
            $body,
            '(?s).{0,6}(?:(?:跳跃|跳过|起跳|跃过|跨越|越过|纵身|飞越|腾空|一跃).{0,30}(?:悬崖|山谷|断口|沟壑|裂缝|裂口|缝隙|断桥|屋顶|桥心.{0,6}(?:缺口|裂口))|(?:悬崖|山谷|断口|沟壑|裂缝|裂口|缝隙|断桥|屋顶|桥心.{0,6}(?:缺口|裂口)).{0,30}(?:跳跃|跳过|起跳|跃过|跨越|越过|纵身|飞越|腾空|一跃))'
        ) | Where-Object { $_.Value -notmatch '(不|不要|禁止)' }
    ).Count -gt 0
    $isGapJump = $positiveGapAction
    if ($isGapJump) {
        $motionChainSignals = @(
            ($body -match '(助跑|冲刺|加速|步幅|压低重心)'),
            ($body -match '(蹬地|蹬踏|发力|起跳|离地)'),
            ($body -match '(腾空|抛物线|空中|越过断口|跨过)'),
            ($body -match '(落地|着地|脚.{0,8}(?:接触|踩|落).{0,8}(?:落点|岩台|地面))'),
            ($body -match '(缓冲|屈膝|减速|站稳|翻滚卸力|惯性|吸收.{0,8}冲击|调整.{0,8}平衡|找回.{0,8}平衡|重心.{0,8}(?:稳定|稳住)|微蹲)')
        )
        $motionChainCount = @($motionChainSignals | Where-Object { $_ }).Count
        $hasTakeoff = $motionChainSignals[1]
        $hasLanding = $motionChainSignals[3]
        $hasSettle = $motionChainSignals[4]
        $hasActiveCamera = $body -match '(跟拍|跟移|横移|摇摄|推轨|吊臂|(?:摄影机|相机).{0,24}(?:跟随|领先|滞后|移动|平移|横移))'
        $hasFixedCoverage = (
            $body -match '(固定镜头|固定机位)' -and
            $body -match '(起跳点|崖边)' -and
            $body -match '(断口|悬崖|山谷)' -and
            $body -match '(落点|着地点|对岸)'
        )
        $hasStartState = $body -match '(起始构图|首帧|开始时)'
        $hasEndState = $body -match '(结束画面|尾帧|最终.{0,12}(?:站稳|落地|停住))'

        if ($motionChainCount -lt 4 -or -not $hasTakeoff -or -not $hasLanding -or -not $hasSettle) {
            $errors.Add('[DIRECTOR-PHYSICS] Gap jump is missing a complete acceleration/takeoff/flight/landing/settle chain')
        }
        if (-not $hasActiveCamera -and -not $hasFixedCoverage) {
            $errors.Add('[DIRECTOR-CAMERA] Gap jump lacks a camera path or a fixed composition that preserves takeoff, gap, and landing')
        }
        if (-not $hasStartState -or -not $hasEndState) {
            $errors.Add('[DIRECTOR-CONTINUITY] Gap jump must declare observable start and end compositions')
        }
    }

    $hasRepeatedContact = $body -match '(?:(?:[2-9]\d*|两|二|三|四|五|六|七|八|九|十)\s*次|连续|再次|反复).{0,18}(?:对砍|碰撞|交锋|格挡|接触|挥砍)'
    $hasMotionAuthority = $false
    foreach ($motionLineMatch in [regex]::Matches($body, '(?m)^.*@视频\s*\d+.*$')) {
        $motionLine = $motionLineMatch.Value
        $declaresMotionRole = $motionLine -match '(只控制|只负责|用于|参考|控制).{0,30}(?:动作|轨迹|接触|节拍|白模)|(?:动作|轨迹|接触|节拍|白模).{0,30}(只控制|只负责|用于|参考|控制)'
        $negatesMotionRole = $motionLine -match '(不控制|不负责|不要参考|禁止参考).{0,12}(?:动作|轨迹|接触|节拍|白模)'
        $declaresBoundedDonorRole = $motionLine -match '(只控制|只负责).{0,40}(?:动作|轨迹|接触|节拍|运镜|镜头|特效)|(?:动作|轨迹|接触|节拍|运镜|镜头|特效).{0,40}(只控制|只负责)'
        $hasTransferExclusion = $motionLine -match '(不继承|不复制|不沿用|不参考|忽略|排除|不要参考).{0,30}(?:人物|身份|外观|服装|场景|背景|品牌|标识|声音|音频|音色|色彩)|(?:人物|身份|外观|服装|场景|背景|品牌|标识|声音|音频|音色|色彩).{0,30}(?:不继承|不复制|不沿用|不参考|忽略|排除|不要参考)'
        if ($declaresBoundedDonorRole -and -not $hasTransferExclusion) {
            $errors.Add('[REFERENCE-LEAKAGE] A video donor with a bounded motion/camera/effect role must name source content that must not transfer')
        }
        if ($declaresMotionRole -and -not $negatesMotionRole) {
            $hasMotionAuthority = $true
        }
    }

    foreach ($storyboardLineMatch in [regex]::Matches($body, '(?m)^.*@(?:图片|图)\s*\d+.*$')) {
        $storyboardLine = $storyboardLineMatch.Value
        $declaresStoryboardRole = (
            $storyboardLine -match '(只控制|只负责|用于|参考).{0,40}(?:故事板|分镜|预演).{0,30}(?:镜头顺序|构图|走位|运镜|机位)|(?:故事板|分镜|预演).{0,30}(?:镜头顺序|构图|走位|运镜|机位).{0,40}(只控制|只负责|用于|参考)'
        )
        $hasStoryboardMarkupExclusion = $storyboardLine -match '(不继承|不复制|不沿用|不生成|忽略|排除|去除|清理).{0,60}(?:边框|画格|编号|箭头|文字|标注|相机标记|相机图标)|(?:边框|画格|编号|箭头|文字|标注|相机标记|相机图标).{0,60}(?:不继承|不复制|不沿用|不生成|忽略|排除|去除|清理)'
        $declaresCleanStoryboard = $storyboardLine -match '(?:无任何|没有任何|已经去除|已经清理|已去除|已清理).{0,30}(?:面板标记|面板标注|辅助标记|辅助标注|边框和标注)'

        if ($declaresStoryboardRole -and -not $hasStoryboardMarkupExclusion -and -not $declaresCleanStoryboard) {
            $errors.Add('[REFERENCE-LEAKAGE] A storyboard reference must remove or exclude panel borders, numbers, arrows, text labels, and camera marks')
        }
    }

    if ($hasRepeatedContact -and -not $hasMotionAuthority) {
        $errors.Add('[DIRECTOR-PHYSICS] Multiple sequential contacts require a declared motion reference/white model or split shots')
    }

    $demandsExactPhase = $body -match '(?:(?:精确|严格|必须|完全).{0,18}(?:接触时刻|动作相位|身体相位|运动相位)|(?:接触时刻|动作相位|身体相位|运动相位).{0,18}(?:精确|严格|必须|完全))'
    $demandsExactSecondMotion = $body -match '(?:(?:精确|严格|必须|完全).{0,18}第\s*\d+(?:\.\d+)?\s*秒.{0,18}(?:接触|按下|起跳|落地|碰撞|格挡|挥砍|击中)|(?:接触|按下|起跳|落地|碰撞|格挡|挥砍|击中).{0,18}第\s*\d+(?:\.\d+)?\s*秒.{0,18}(?:精确|严格|必须|完全))'
    $demandsExactDynamicPhase = $demandsExactPhase -or $demandsExactSecondMotion
    if ($demandsExactDynamicPhase -and -not $hasMotionAuthority) {
        $errors.Add('[DIRECTOR-CONTROL] Exact dynamic timing or body phase requires a motion reference/white model instead of text-only control')
    }

    $cameraClauses = [regex]::Split($body, '(?<=[。；;！!])|\r?\n')
    foreach ($clause in $cameraClauses) {
        if ($clause -notmatch '(摄影机|相机|镜头)') {
            continue
        }

        $cameraMoveCount = @(
            [regex]::Matches($clause, '(推进|推近|推轨|拉远|拉近|环绕|绕行|升高|下降|升降|横移|跟拍|跟随|摇摄|俯仰|手持)') |
                ForEach-Object { $_.Value } |
                Sort-Object -Unique
        ).Count
        if ($cameraMoveCount -ge 3) {
            $errors.Add('[DIRECTOR-CAMERA] One clause stacks three or more concurrent camera moves')
        }
    }

    $durationMatch = [regex]::Match($body, '(?<!\d)(?<duration>\d+(?:\.\d+)?)\s*秒')

    if ($durationMatch.Success) {
        $duration = [double]$durationMatch.Groups['duration'].Value
        $abstractQualityTerms = @(
            [regex]::Matches($body, '(电影感|高级感|震撼|史诗|唯美|氛围感|大师级|大片感|自然流畅|极致质感)') |
                ForEach-Object { $_.Value } |
                Sort-Object -Unique
        )
        $hasObservableChange = $body -match '(开始|随后|然后|最后|结束|最终|从.{0,20}(?:到|变为)|走|跑|转身|转向|抬|放下|拿起|推开|拉开|看向|停住|落地|跳|挥|碰|接触|打开|关闭|形成|变化|逐渐|抵达|出现|消失|移动|旋转|崩塌|扩散|说|笑|哭|注视|点头|摇头|伸手|收回|升起|下降|固定镜头|固定机位|静态镜头|保持不动|全程静止)'
        if ($abstractQualityTerms.Count -ge 4 -and -not $hasObservableChange) {
            $errors.Add('[DIRECTOR-EXECUTION] Prompt relies on abstract quality labels without an observable event or state change')
        }

        if ($duration -le 10) {
            $precisionSignals = 0
            $numericTokenCount = [regex]::Matches($body, '\d+(?:\.\d+)?').Count
            $subsecondAnchorCount = [regex]::Matches($body, '\d+\.\d+\s*秒').Count
            $measuredActionCount = [regex]::Matches($body, '\d+(?:\.\d+)?\s*(?:米|步|度|次|厘米)').Count
            $directiveSectionCount = [regex]::Matches($body, '【[^】]+】').Count
            $negativeDirectiveCount = [regex]::Matches($body, '(?:不要|禁止)').Count

            if ($numericTokenCount -gt 20) { $precisionSignals++ }
            if ($subsecondAnchorCount -ge 4) { $precisionSignals++ }
            if ($measuredActionCount -ge 6) { $precisionSignals++ }
            if ($directiveSectionCount -gt 6) { $precisionSignals++ }
            if ($negativeDirectiveCount -gt 8) { $precisionSignals++ }

            if ($precisionSignals -ge 3) {
                $errors.Add('[DIRECTOR-LOAD] Short video block is overloaded with pseudo-precise timing, measurements, sections, or negative directives')
            }
        }

        if ($duration -ge 20) {
            $bodyRanges = [System.Collections.Generic.List[object]]::new()
            foreach ($rangeMatch in [regex]::Matches($body, '(?<!\d)(?<start>\d+(?:\.\d+)?)\s*(?:s|秒)?\s*[-–—]\s*(?<end>\d+(?:\.\d+)?)\s*(?:s|秒)')) {
                $rangeTailStart = $rangeMatch.Index + $rangeMatch.Length
                $rangeTailLength = [Math]::Min(12, $body.Length - $rangeTailStart)
                $rangeTail = if ($rangeTailLength -gt 0) { $body.Substring($rangeTailStart, $rangeTailLength) } else { '' }
                if ($rangeTail -match '^\s*(?:的)?(?:倒计时|倒数)') {
                    continue
                }

                $bodyRanges.Add([pscustomobject]@{
                    Start = [double]$rangeMatch.Groups['start'].Value
                    End = [double]$rangeMatch.Groups['end'].Value
                })
            }

            if ($bodyRanges.Count -ge 1) {
                $sortedRanges = @($bodyRanges | Sort-Object Start, End)
                if ($sortedRanges[0].Start -gt 0.25) {
                    $errors.Add("[DIRECTOR-COVERAGE] Long-video timeline starts at $($sortedRanges[0].Start)s instead of 0s")
                }

                $coveredUntil = $sortedRanges[0].End
                foreach ($bodyRange in $sortedRanges | Select-Object -Skip 1) {
                    if ($bodyRange.Start -gt ($coveredUntil + 0.25)) {
                        $errors.Add("[DIRECTOR-COVERAGE] Uncovered timeline gap from ${coveredUntil}s to $($bodyRange.Start)s")
                    }
                    $coveredUntil = [Math]::Max($coveredUntil, $bodyRange.End)
                }

                if ($coveredUntil -lt ($duration - 0.25)) {
                    $errors.Add("[DIRECTOR-COVERAGE] Long-video timeline ends at ${coveredUntil}s before declared ${duration}s")
                }
                elseif ($coveredUntil -gt ($duration + 0.25)) {
                    $errors.Add("[DIRECTOR-COVERAGE] Timeline extends to ${coveredUntil}s beyond declared ${duration}s")
                }
            }
        }
    }
}

$directorText = $directorBodies -join "`n"
$promptImageRefs = @(
    [regex]::Matches($directorText, '@(?:图片|图)\s*\d+') |
        ForEach-Object { ConvertTo-NormalizedImageRef $_.Value } |
        Sort-Object -Unique
)
$promptVideoRefs = @(
    [regex]::Matches($directorText, '@视频\s*\d+') |
        ForEach-Object { $_.Value -replace '\s+', '' } |
        Sort-Object -Unique
)
$promptAudioRefs = @(
    [regex]::Matches($directorText, '@音频\s*\d+') |
        ForEach-Object { $_.Value -replace '\s+', '' } |
        Sort-Object -Unique
)

foreach ($referenceSet in @(
    @{ Refs = $promptImageRefs; Limit = 30 },
    @{ Refs = $promptVideoRefs; Limit = 10 },
    @{ Refs = $promptAudioRefs; Limit = 10 }
)) {
    foreach ($ref in $referenceSet.Refs) {
        if (-not (Test-ReferenceIndex -Reference $ref -Limit $referenceSet.Limit)) {
            $errors.Add("[REFERENCE-INDEX] $ref must use an index from 1 to $($referenceSet.Limit)")
        }
    }
}

if ($promptImageRefs.Count -gt 30) {
    $errors.Add("[REFERENCE-LIMIT] Final video prompt uses $($promptImageRefs.Count) image references; Seedance allows at most 30")
}
if ($promptVideoRefs.Count -gt 10) {
    $errors.Add("[REFERENCE-LIMIT] Final video prompt uses $($promptVideoRefs.Count) video references; Seedance allows at most 10")
}
if ($promptAudioRefs.Count -gt 10) {
    $errors.Add("[REFERENCE-LIMIT] Final video prompt uses $($promptAudioRefs.Count) audio references; Seedance allows at most 10")
}

$mappingSection = [regex]::Match(
    $content,
    '(?ms)^##\s+Seedance 上传映射\s*$\s*(?<body>.*?)(?=^##\s+|\z)'
)

if ($mappingSection.Success) {
    $mappingRows = [regex]::Matches(
        $mappingSection.Groups['body'].Value,
        '(?m)^\|\s*(?<ref>@(?:图片|图)\s*\d+)\s*\|\s*(?<asset>[^|]+?)\s*\|\s*(?<status>[^|]+?)\s*\|\s*(?<role>[^|]+?)\s*\|\s*$'
    )
    $mappingByRef = @{}
    $roleOwnerByText = @{}

    if ($mappingRows.Count -eq 0) {
        $errors.Add('[REFERENCE-MAP] Seedance 上传映射 must use columns: 平台引用 | 本地资产 | 状态 | 唯一职责')
    }

    foreach ($row in $mappingRows) {
        $ref = ConvertTo-NormalizedImageRef $row.Groups['ref'].Value
        if (-not (Test-ReferenceIndex -Reference $ref -Limit 30)) {
            $errors.Add("[REFERENCE-INDEX] Upload mapping $ref must use an index from 1 to 30")
        }
        $asset = $row.Groups['asset'].Value.Trim().Trim('`')
        $status = $row.Groups['status'].Value.Trim().Trim('`')
        $role = $row.Groups['role'].Value.Trim()

        if ($mappingByRef.ContainsKey($ref)) {
            $errors.Add("[REFERENCE-MAP] Duplicate upload mapping: $ref")
            continue
        }

        $mappingByRef[$ref] = @{
            Asset = $asset
            Status = $status
            Role = $role
        }

        if ($role -notmatch '(只控制|只负责)') {
            $errors.Add("[REFERENCE-ROLE] $ref must declare one bounded responsibility with 只控制 or 只负责")
        }

        $normalizedRole = $role -replace '[\s，、。；;]', ''
        if ($roleOwnerByText.ContainsKey($normalizedRole)) {
            $errors.Add("[REFERENCE-ROLE] $ref duplicates the responsibility of $($roleOwnerByText[$normalizedRole])")
        }
        else {
            $roleOwnerByText[$normalizedRole] = $ref
        }

        if ($status -eq 'generated') {
            if ([string]::IsNullOrWhiteSpace($asset) -or $asset -eq '—' -or $asset -eq '-') {
                $errors.Add("[REFERENCE-ASSET] $ref is generated but has no local asset path")
            }
            else {
                $candidatePath = if ([System.IO.Path]::IsPathRooted($asset)) {
                    $asset
                }
                else {
                    Join-Path (Split-Path -Parent $resolvedPath) $asset
                }
                $assetExtension = [System.IO.Path]::GetExtension($candidatePath)

                if ($assetExtension -notmatch '^\.(png|jpe?g|webp)$') {
                    $errors.Add("[REFERENCE-ASSET] $ref points to an unsupported image file: $asset")
                }
                elseif (-not (Test-Path -LiteralPath $candidatePath -PathType Leaf)) {
                    $errors.Add("[REFERENCE-ASSET] $ref is marked generated but the file does not exist: $asset")
                }
                elseif (-not (Test-ImageSignature -ImagePath $candidatePath -Extension $assetExtension)) {
                    $errors.Add("[REFERENCE-ASSET] $ref has an image extension but invalid file bytes: $asset")
                }
            }
        }
        elseif ($status -notin @('external_user_provided', 'pending', 'prompt-only', 'blocked')) {
            $errors.Add("[REFERENCE-STATUS] $ref has unsupported status: $status")
        }

        if ($status -in @('pending', 'prompt-only', 'blocked') -and $promptImageRefs -contains $ref) {
            $errors.Add("[REFERENCE-STATUS] $ref is $status and cannot appear in a final platform prompt")
        }
    }

    if ($mappingByRef.Count -gt 30) {
        $errors.Add("[REFERENCE-LIMIT] Upload mapping contains $($mappingByRef.Count) images; Seedance allows at most 30")
    }

    foreach ($ref in $promptImageRefs) {
        if (-not $mappingByRef.ContainsKey($ref)) {
            $errors.Add("[REFERENCE-MAP] Final prompt references $ref but the upload mapping has no row for it")
        }
    }

    foreach ($ref in $mappingByRef.Keys) {
        if ($promptImageRefs -notcontains $ref) {
            $errors.Add("[REFERENCE-MAP] $ref is mapped for upload but is not used in the final video prompt")
        }
    }

    if ($mappingByRef.Count -gt 1 -and $directorText -notmatch '(发生冲突时|冲突优先级|若.{0,20}冲突.{0,20}以.{0,20}为准)') {
        $errors.Add('[REFERENCE-CONFLICT] Multi-image prompts must declare which reference wins when visible attributes conflict')
    }

    $generatedFrameCount = @(
        $mappingByRef.Values | Where-Object {
            $_.Status -eq 'generated' -and $_.Asset -match '(?i)(FRAME-[AB]|START|END|首帧|尾帧)'
        }
    ).Count
    if ($generatedFrameCount -gt 1 -and $directorText -notmatch '(共同可见属性|场景拓扑.{0,24}(?:保持|以)|(?:光线|色温|天气|雨量|材质).{0,24}(?:保持|以))') {
        Write-Output 'WARN: Multiple generated frames may share scene and lighting; declare which frame controls topology, light, weather, and material continuity'
    }
}
elseif ($promptImageRefs.Count -gt 0 -and $content -match '(?i)\bgenerated\b') {
    $errors.Add('[REFERENCE-MAP] Generated images used by the final prompt require a Seedance 上传映射 section')
}

$audioControlsMusic = $directorText -match '@音频\s*\d+.{0,40}(?:背景音乐|BGM|配乐|音乐)|(?:背景音乐|BGM|配乐|音乐).{0,40}@音频\s*\d+'
$forbidsMusic = $directorText -match '(全程)?无背景音乐|无\s*BGM|无配乐|不要背景音乐|禁止背景音乐'
if ($audioControlsMusic -and $forbidsMusic) {
    $errors.Add('[REFERENCE-CONFLICT] An audio reference controls music while the prompt also forbids background music')
}

$platformRefs = [regex]::Matches($content, '@(?:图片|图|视频|音频)\s*\d+')
$normalizedRefs = @($platformRefs | ForEach-Object { $_.Value -replace '\s+', '' } | Sort-Object -Unique)
foreach ($ref in $normalizedRefs) {
    if ($content -notmatch "(?m)^.*$([regex]::Escape($ref)).*(用于|参考|控制|保持|作为|只负责|素材|场景|人物|动作|运镜|音色|音乐|BGM)") {
        Write-Output "WARN: $ref is referenced but its purpose may be unclear"
    }
}

if ($content -match '(?i)(已生成|generated).*(不存在|待生成|待上传)') {
    $errors.Add('Conflicting asset status: generated and pending/nonexistent')
}

if ($errors.Count -gt 0) {
    $errors | Sort-Object -Unique | ForEach-Object { Write-Output "ERROR: $_" }
    exit 1
}

Write-Output "Prompt validation passed: $resolvedPath"
