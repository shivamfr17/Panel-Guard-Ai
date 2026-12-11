$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "PANEL GUARD AI - LOCAL SETUP PREFLIGHT" -ForegroundColor Cyan
Write-Host "Read-only check. This script does NOT install or download anything."
Write-Host ""

try {
    $os = Get-CimInstance Win32_OperatingSystem
    $ramGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
    Write-Host ("RAM: {0} GB" -f $ramGB)
    if ($ramGB -lt 8) { Write-Host "WARNING: Below the 8 GB project target." -ForegroundColor Yellow }
    else { Write-Host "RAM target met (not a performance guarantee)." -ForegroundColor Green }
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

$tesseract = Get-Command tesseract -ErrorAction SilentlyContinue
if ($tesseract) { Write-Host ("Tesseract: " + $tesseract.Source) -ForegroundColor Green; tesseract --version | Select-Object -First 1 }
else { Write-Host "Tesseract: NOT FOUND on PATH (OCR will not run)." -ForegroundColor Yellow }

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
