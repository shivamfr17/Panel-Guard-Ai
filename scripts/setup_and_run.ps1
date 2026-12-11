$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "== $Message ==" -ForegroundColor Cyan
}

function Find-Tesseract {
    $cmd = Get-Command tesseract -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        "$env:ProgramFiles\Tesseract-OCR\tesseract.exe",
        "${env:ProgramFiles(x86)}\Tesseract-OCR\tesseract.exe",
        "$env:LOCALAPPDATA\Programs\Tesseract-OCR\tesseract.exe",
        "$env:ProgramData\chocolatey\bin\tesseract.exe",
        "C:\tools\Tesseract-OCR\tesseract.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

try {
    Write-Host "PANEL GUARD AI - FIRST-TIME SETUP + LAUNCH" -ForegroundColor Green
    Write-Host "This installs the desktop app and OCR prerequisites. Large optional AI models are NOT downloaded."
    Write-Host "Project folder: $ProjectRoot"

    Write-Step "Checking Windows package manager"
    $wingetAvailable = [bool](Get-Command winget -ErrorAction SilentlyContinue)
    if ($wingetAvailable) {
        Write-Host "winget is available."
    } else {
        Write-Host "winget is unavailable. Existing Python and Tesseract installations will still be used."
    }

    Write-Step "Checking Python 3.11"
    $pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
    $python311 = $false
    if ($pythonLauncher) {
        & py -3.11 --version 2>$null
        $python311 = ($LASTEXITCODE -eq 0)
    }

    if (-not $python311) {
        if (-not $wingetAvailable) {
            throw "Python 3.11 is missing and winget is unavailable. Install Python 3.11, then rerun this launcher."
        }
        Write-Host "Python 3.11 is missing. Installing it with winget..." -ForegroundColor Yellow
        winget install --id Python.Python.3.11 -e --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { throw "Python 3.11 installation failed. Check the winget message and retry." }
    }

    $pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
    if (-not $pythonLauncher) {
        throw "Python was installed, but the 'py' launcher is not visible yet. Close VS Code, reopen it, and double-click START_PANEL_GUARD.bat again."
    }
    & py -3.11 --version
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11 is still unavailable. Restart Windows/VS Code and retry." }

    Write-Step "Checking Tesseract OCR"
    $tesseractPath = Find-Tesseract
    if (-not $tesseractPath) {
        if (-not $wingetAvailable) {
            throw "Tesseract was not found and winget is unavailable. Install Tesseract OCR, then rerun this launcher."
        }
        Write-Host "Tesseract is missing. Installing the Windows OCR engine..." -ForegroundColor Yellow
        winget install --id UB-Mannheim.TesseractOCR -e --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { throw "Tesseract installation failed. You can retry this launcher after resolving the winget error." }
        $tesseractPath = Find-Tesseract
    }
    if ($tesseractPath) {
        $tesseractDir = Split-Path -Parent $tesseractPath
        if (($env:PATH -split ';') -notcontains $tesseractDir) { $env:PATH = "$tesseractDir;$env:PATH" }
        $env:TESSERACT_CMD = $tesseractPath
        Write-Host "Tesseract found: $tesseractPath" -ForegroundColor Green
        & $tesseractPath --version | Select-Object -First 1
        & $tesseractPath --list-langs
    } else {
        Write-Host "Tesseract installation was not detected. App can open, but OCR may be unavailable until PATH is refreshed." -ForegroundColor Yellow
    }

    Write-Step "Creating or reusing the project virtual environment"
    if (-not (Test-Path (Join-Path $ProjectRoot ".venv\Scripts\python.exe"))) {
        & py -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Could not create .venv." }
    } else {
        Write-Host "Existing .venv found; reusing it."
    }

    $venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

    Write-Step "Installing/updating project dependencies"
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
    & $venvPython -m pip install -r (Join-Path $ProjectRoot "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Project dependency installation failed." }

    Write-Step "Launching Panel Guard AI"
    & $venvPython -m desktop.app
    if ($LASTEXITCODE -ne 0) {
        Write-Host "The application exited with a non-zero status. Review the error above." -ForegroundColor Yellow
    }
}
catch {
    Write-Host ""
    Write-Host "SETUP STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Fix the reported issue, then run START_PANEL_GUARD.bat again. Existing downloads and .venv will be reused."
}
finally {
    Write-Host ""
    Read-Host "Press Enter to close this window"
}
