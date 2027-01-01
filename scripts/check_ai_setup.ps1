$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

Write-Host ""
Write-Host "PANEL GUARD AI - LOCAL SETUP PREFLIGHT" -ForegroundColor Cyan
Write-Host "Read-only check. This script does NOT install or download anything."
Write-Host ""

try {
    $os = Get-CimInstance Win32_OperatingSystem
    $ramGB = [math]::Round($os.TotalVisibleMemorySize / 1048576, 1)
    Write-Host ("RAM: {0} GB" -f $ramGB)
    Write-Host "RAM is informational; there is no fixed RAM gate. Optional model suitability depends on available memory." -ForegroundColor Green
} catch { Write-Host "RAM: unable to read system information." }

try {
    $gpuNames = Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name
    Write-Host "Graphics:"
    if ($gpuNames) { $gpuNames | ForEach-Object { Write-Host ("  - " + $_) } }
    else { Write-Host "  No adapter information returned." }
} catch { Write-Host "Graphics: unable to read adapter information." }

$python = Get-Command py -ErrorAction SilentlyContinue
if ($python) { Write-Host ("Python launcher: " + $python.Source) -ForegroundColor Green; py --version }
else { Write-Host "Python launcher (py): NOT FOUND" -ForegroundColor Yellow }

$tesseractPath = $null
$tesseractCommand = Get-Command tesseract -ErrorAction SilentlyContinue
if ($tesseractCommand) { $tesseractPath = $tesseractCommand.Source }
if (-not $tesseractPath) {
    $tesseractCandidates = @(
        "$env:ProgramFiles\Tesseract-OCR\tesseract.exe",
        "${env:ProgramFiles(x86)}\Tesseract-OCR\tesseract.exe",
        "$env:LOCALAPPDATA\Programs\Tesseract-OCR\tesseract.exe",
        "$env:ProgramData\chocolatey\bin\tesseract.exe",
        "C:\tools\Tesseract-OCR\tesseract.exe"
    )
    foreach ($candidate in $tesseractCandidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { $tesseractPath = $candidate; break }
    }
}
if ($tesseractPath) {
    Write-Host ("Tesseract: " + $tesseractPath) -ForegroundColor Green
    & $tesseractPath --version | Select-Object -First 1
    $languageOutput = & $tesseractPath --list-langs 2>&1
    if ($languageOutput -match "(?m)^eng$") {
        Write-Host "English OCR data (eng): FOUND" -ForegroundColor Green
    } else {
        Write-Host "English OCR data (eng): NOT FOUND - install eng.traineddata." -ForegroundColor Yellow
    }
} else {
    Write-Host "Tesseract: NOT FOUND in PATH or standard Windows install folders (OCR will not run)." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Project folder: $ProjectRoot"
Write-Host "Local files only. Use Settings in the app to test actual inference."

function Show-LocalFile($Label, $RelativePath, $Override) {
    $path = $RelativePath
    if ($Override) { $path = $Override }
    if (-not [IO.Path]::IsPathRooted($path)) { $path = Join-Path $ProjectRoot $path }
    $file = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
    if ($file -and !$file.PSIsContainer -and $file.Length -gt 0) {
        Write-Host "  FOUND: $Label ($path)" -ForegroundColor Green
    } else {
        Write-Host "  MISSING OR EMPTY: $Label ($path)" -ForegroundColor Yellow
    }
}

Show-LocalFile "Private Python" "ai-runtime\python.exe"
Show-LocalFile "AI worker" "ai-runtime\ai_worker.py"
Show-LocalFile "Component YOLO" "models\panel_components.pt" $env:PANEL_GUARD_YOLO_MODEL
Show-LocalFile "Cable YOLO" "models\cable_defects.pt" $env:PANEL_GUARD_DEFECT_MODEL

foreach ($name in @("grounding", "qwen")) {
    $folder = Join-Path $ProjectRoot "ai-runtime\$name"
    $weights = @(Get-ChildItem -LiteralPath $folder -Filter "*.safetensors" -File -ErrorAction SilentlyContinue)
    $empty = @($weights | Where-Object { $_.Length -eq 0 })
    $stamp = Get-Item -LiteralPath (Join-Path $folder ".complete") -Force -ErrorAction SilentlyContinue
    $config = Get-Item -LiteralPath (Join-Path $folder "config.json") -ErrorAction SilentlyContinue
    if ($weights.Count -and !$empty.Count -and $stamp.Length -gt 0 -and $config.Length -gt 0) {
        Write-Host "  FILES FOUND: $name ($folder)" -ForegroundColor Green
    } else {
        Write-Host "  INCOMPLETE: $name ($folder)" -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "See docs/AI_MODEL_SETUP.md. Private models do not require an Ollama service."
Write-Host "No model was installed, downloaded, or executed."
