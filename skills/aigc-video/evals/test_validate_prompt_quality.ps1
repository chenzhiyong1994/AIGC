param()

$ErrorActionPreference = 'Stop'
$skillRoot = Split-Path -Parent $PSScriptRoot
$validator = Join-Path $skillRoot 'scripts\validate_prompt_refs.ps1'
$fixtureRoot = Join-Path $PSScriptRoot 'fixtures'
$hostExecutable = (Get-Process -Id $PID).Path

$cases = @(
    @{ Name = 'rejects contradictory duel blocking'; File = 'bad-duel.md'; ExpectedValid = $false },
    @{ Name = 'rejects duel without declared camera axis side'; File = 'bad-duel-no-camera-side.md'; ExpectedValid = $false },
    @{ Name = 'rejects cliff jump without physical or camera chain'; File = 'bad-cliff-jump.md'; ExpectedValid = $false },
    @{ Name = 'rejects pseudo-precise short action overload'; File = 'bad-overloaded-duel.md'; ExpectedValid = $false },
    @{ Name = 'accepts executable duel blocking'; File = 'good-duel.md'; ExpectedValid = $true },
    @{ Name = 'accepts executable cliff jump'; File = 'good-cliff-jump.md'; ExpectedValid = $true },
    @{ Name = 'accepts natural-language landing recovery'; File = 'good-cliff-natural-settle.md'; ExpectedValid = $true },
    @{ Name = 'accepts motivated fixed wide shot for a gap jump'; File = 'good-cliff-fixed-wide.md'; ExpectedValid = $true },
    @{ Name = 'accepts descending countdown notation'; File = 'good-countdown.md'; ExpectedValid = $true },
    @{ Name = 'rejects generated image mapping when the file does not exist'; File = 'bad-reference-pack-missing-file.md'; ExpectedValid = $false },
    @{ Name = 'rejects more than 30 image references'; File = 'bad-reference-pack-31-images.md'; ExpectedValid = $false },
    @{ Name = 'rejects pending images used as final platform references'; File = 'bad-reference-pack-pending.md'; ExpectedValid = $false },
    @{ Name = 'rejects multi-image packs without conflict priority'; File = 'bad-reference-pack-no-priority.md'; ExpectedValid = $false },
    @{ Name = 'rejects duplicate image responsibilities'; File = 'bad-reference-pack-duplicate-role.md'; ExpectedValid = $false },
    @{ Name = 'accepts a minimal externally provided reference pack'; File = 'good-reference-pack.md'; ExpectedValid = $true },
    @{ Name = 'rejects gap jumps expressed with natural synonyms'; File = 'bad-gap-synonyms.md'; ExpectedValid = $false },
    @{ Name = 'rejects repeated contacts without motion authority'; File = 'bad-multiple-contacts-no-motion-ref.md'; ExpectedValid = $false },
    @{ Name = 'accepts repeated contacts with a motion reference'; File = 'good-multiple-contacts-with-motion-ref.md'; ExpectedValid = $true },
    @{ Name = 'rejects three concurrent camera moves'; File = 'bad-camera-stack.md'; ExpectedValid = $false },
    @{ Name = 'rejects uncovered gaps in long-video timelines'; File = 'bad-long-coverage.md'; ExpectedValid = $false },
    @{ Name = 'rejects a long-video timeline with only one partial segment'; File = 'bad-long-single-range.md'; ExpectedValid = $false },
    @{ Name = 'rejects fake motion authority expressed as a negative reference'; File = 'bad-fake-motion-authority.md'; ExpectedValid = $false },
    @{ Name = 'rejects non-image bytes hidden behind a png extension'; File = 'bad-reference-pack-invalid-image.md'; ExpectedValid = $false },
    @{ Name = 'accepts chase prompts that mention combat only as a prohibition'; File = 'good-chase-negative-duel.md'; ExpectedValid = $true },
    @{ Name = 'rejects audio references that contradict the sound policy'; File = 'bad-audio-conflict.md'; ExpectedValid = $false },
    @{ Name = 'rejects motion donors without transfer exclusions'; File = 'bad-donor-leakage.md'; ExpectedValid = $false },
    @{ Name = 'rejects text-only exact dynamic phase claims'; File = 'bad-exact-phase-without-motion-ref.md'; ExpectedValid = $false },
    @{ Name = 'rejects abstract quality labels without a visible event'; File = 'bad-style-only.md'; ExpectedValid = $false },
    @{ Name = 'accepts style language when it supports a visible result'; File = 'good-visible-result-with-style.md'; ExpectedValid = $true },
    @{ Name = 'rejects more than 10 video references'; File = 'bad-video-ref-limit.md'; ExpectedValid = $false },
    @{ Name = 'rejects more than 10 audio references'; File = 'bad-audio-ref-limit.md'; ExpectedValid = $false },
    @{ Name = 'accepts exact dynamic phases when a bounded motion donor controls them'; File = 'good-exact-phase-with-motion-ref.md'; ExpectedValid = $true },
    @{ Name = 'accepts source-video extensions without donor exclusions'; File = 'good-video-extension-source.md'; ExpectedValid = $true },
    @{ Name = 'accepts exact seconds used to locate a video edit'; File = 'good-exact-edit-time.md'; ExpectedValid = $true },
    @{ Name = 'rejects storyboard donors without markup leakage handling'; File = 'bad-storyboard-leakage.md'; ExpectedValid = $false },
    @{ Name = 'accepts storyboard donors with bounded roles and markup exclusions'; File = 'good-storyboard-bounded.md'; ExpectedValid = $true },
    @{ Name = 'rejects image indices outside the platform range'; File = 'bad-image-ref-index.md'; ExpectedValid = $false; ExpectedError = '[REFERENCE-INDEX]' },
    @{ Name = 'rejects zero oversized and overflowing media indices'; File = 'bad-media-ref-index.md'; ExpectedValid = $false; ExpectedError = '[REFERENCE-INDEX]' },
    @{ Name = 'accepts the highest valid image video and audio indices'; File = 'good-reference-index-boundary.md'; ExpectedValid = $true }
)

$failures = [System.Collections.Generic.List[string]]::new()

foreach ($case in $cases) {
    $fixture = Join-Path $fixtureRoot $case.File
    $output = & $hostExecutable -NoProfile -File $validator -Path $fixture 2>&1
    $actualValid = $LASTEXITCODE -eq 0

    if ($actualValid -ne $case.ExpectedValid) {
        $failures.Add("$($case.Name): expected valid=$($case.ExpectedValid), got valid=$actualValid. Output: $($output -join ' | ')")
    }
    if ($case.ExpectedError -and -not ($output -join [Environment]::NewLine).Contains($case.ExpectedError)) {
        $failures.Add("$($case.Name): missing expected diagnostic $($case.ExpectedError). Output: $($output -join ' | ')")
    }
}

if ($failures.Count -gt 0) {
    $failures | ForEach-Object { Write-Output "FAIL: $_" }
    exit 1
}

Write-Output "Director prompt quality regression tests passed: $($cases.Count) cases"
