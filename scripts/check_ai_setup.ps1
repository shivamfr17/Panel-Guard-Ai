$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "PANEL GUARD AI - LOCAL SETUP PREFLIGHT" -ForegroundColor Cyan
Write-Host "Read-only check. This script does NOT install or download anything."
Write-Host ""

try {
    $os = Get-CimInstance Win32_OperatingSystem
    $ramGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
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
    $env:TESSERACT_CMD = $tesseractPath
    Write-Host ("Tesseract: " + $tesseractPath) -ForegroundColor Green
    & $tesseractPath --version | Select-Object -First 1
    $languageOutput = & $tesseractPath --list-langs 2>&1
    if ($languageOutput -match "(?m)^eng$") {
        Write-Host "English OCR data (eng): FOUND" -ForegroundColor Green
    } else {
        Write-Host "English OCR data (eng): NOT FOUND — install eng.traineddata." -ForegroundColor Yellow
    }
} else {
    Write-Host "Tesseract: NOT FOUND in PATH or standard Windows install folders (OCR will not run)." -ForegroundColor Yellow
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) {
    Write-Host ("Ollama: " + $ollama.Source) -ForegroundColor Green
    try {
        $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3
        $names = @($tags.models | ForEach-Object { $_.name })
        if ($names -contains "qwen3-vl:2b") { Write-Host "Qwen3-VL 2B: FOUND locally" -ForegroundColor Green }
        else { Write-Host "Qwen3-VL 2B: not found (not downloaded by this script)." -ForegroundColor Yellow }
    } catch { Write-Host "Ollama exists, but its local service is not responding." -ForegroundColor Yellow }
} else { Write-Host "Ollama: NOT FOUND (optional VLM layer unavailable)." -ForegroundColor Yellow }

Write-Host ""
Write-Host "Expected model files (relative to the current repository folder):"
$checks = @(
    @{ Label = "Trained Panel Guard YOLO weights"; Path = "models\panel_components.pt" },
    @{ Label = "Grounding DINO config"; Path = "models\GroundingDINO_SwinT_OGC.py" },
    @{ Label = "Grounding DINO checkpoint"; Path = "models\groundingdino_swint_ogc.pth" }
)
foreach ($item in $checks) {
    if (Test-Path $item.Path) { Write-Host ("  FOUND: " + $item.Label) -ForegroundColor Green }
    else { Write-Host ("  MISSING: " + $item.Label) -ForegroundColor Yellow }
}

Write-Host ""
Write-Host "Next: open docs/AI_MODEL_SETUP.md and follow the staged setup."
Write-Host "No model was installed, downloaded, or executed."
