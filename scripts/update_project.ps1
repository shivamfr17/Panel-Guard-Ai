$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$BaseUrl = "https://raw.githubusercontent.com/shivamfr17/Panel-Guard-Ai/main"
$Files = @(
    "desktop/app/main_window.py"
    "desktop/services/ai_device.py"
    "desktop/services/batch_processing.py"
    "desktop/services/component_detector.py"
    "desktop/services/hardware_info.py"
    "desktop/services/image_store.py"
    "desktop/services/inspection_reports.py"
    "desktop/services/ocr_service.py"
    "desktop/services/open_vocabulary_detector.py"
    "desktop/services/qc_review.py"
    "desktop/services/reference_compare.py"
    "desktop/services/result_presentation.py"
    "desktop/services/runtime_check.py"
    "desktop/services/sqlite_store.py"
    "desktop/services/vision_review.py"
    "tests/test_ai_device.py"
    "tests/test_batch_processing.py"
    "tests/test_hardware_info.py"
    "tests/test_image_store.py"
    "tests/test_inspection_reports.py"
    "tests/test_ocr_service.py"
    "tests/test_open_vocabulary_detector.py"
    "tests/test_qc_review.py"
    "tests/test_reference_compare.py"
    "tests/test_result_presentation.py"
    "tests/test_runtime_check.py"
    "tests/test_sqlite_store.py"
    "tests/test_ui_smoke.py"
    "tests/test_vision_review.py"
    "scripts/check_ai_setup.ps1"
    "scripts/setup_and_run.ps1"
    "docs/AI_MODEL_SETUP.md"
    "docs/UI_GUIDE.md"
    "docs/IMPLEMENTATION_STATUS.md"
    "docs/SYSTEM_REQUIREMENTS.md"
    "docs/TESSERACT_TROUBLESHOOTING.md"
    "README.md"
    "preview/index.html"
    ".github/workflows/quality-checks.yml"
)

[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$BackupRoot = Join-Path $ProjectRoot (".panel_guard_backup\" + (Get-Date -Format "yyyyMMdd_HHmmss"))
$Updated = 0

Write-Host "PANEL GUARD AI - SAFE PROJECT UPDATE" -ForegroundColor Cyan
Write-Host "Project: $ProjectRoot"
Write-Host "Existing copies of changed files will be backed up to: $BackupRoot"

foreach ($File in $Files) {
    $Destination = Join-Path $ProjectRoot $File
    $Directory = Split-Path -Parent $Destination
    New-Item -ItemType Directory -Force -Path $Directory | Out-Null
    $Temporary = "$Destination.download"
    try {
        Invoke-WebRequest -Uri "$BaseUrl/$File" -OutFile $Temporary -UseBasicParsing
        if (-not (Test-Path -LiteralPath $Temporary -PathType Leaf)) { throw "Download did not create a file." }
        if ((Get-Item -LiteralPath $Temporary).Length -eq 0) { throw "Downloaded file is empty." }
        if (Test-Path -LiteralPath $Destination -PathType Leaf) {
            $BackupPath = Join-Path $BackupRoot $File
            $BackupDirectory = Split-Path -Parent $BackupPath
            New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null
            Copy-Item -LiteralPath $Destination -Destination $BackupPath -Force
        }
        Move-Item -LiteralPath $Temporary -Destination $Destination -Force
        Write-Host "Updated: $File" -ForegroundColor Green
        $Updated++
    } catch {
        if (Test-Path -LiteralPath $Temporary) { Remove-Item -LiteralPath $Temporary -Force -ErrorAction SilentlyContinue }
        Write-Host "FAILED: $File - $($_.Exception.Message)" -ForegroundColor Red
        throw
    }
}

Write-Host ""
Write-Host "Updated $Updated project files successfully." -ForegroundColor Green
Write-Host "Backups are stored in: $BackupRoot"
Write-Host "Next: run python -m pytest tests -v, then python -m desktop.app."
