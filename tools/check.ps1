param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot

foreach ($command in @('python', 'node', 'pwsh', 'git')) {
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
        throw "缺少 $command；环境要求见 docs/standards/validation.md"
    }
}

Push-Location -LiteralPath $projectRoot
try {
    python tools/validate_repository.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    python -m unittest discover -s tools/evals -p 'test_*.py'
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    python -B -m unittest discover -s skills/video-production/evals -p 'test_*.py'
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    node --test skills/image-design/evals/test_awesome_gpt_image_2.mjs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    pwsh -NoProfile -File skills/aigc-video/evals/test_validate_prompt_quality.ps1
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}
