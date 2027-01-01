$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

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
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
    return $null
}

function Get-CompatiblePython {
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        # Prefer the version used by the Windows build when several are installed.
        $installed = (& $pyLauncher.Source "-0") -join " "
        if ($installed -match '3\.11(?!\d)') {
            return [pscustomobject]@{ Executable = $pyLauncher.Source; Arguments = @("-3.11") }
        }
        $versionText = (& $pyLauncher.Source -3 --version 2>$null) -join " "
        if ($LASTEXITCODE -eq 0 -and $versionText -match "Python\s+(\d+)\.(\d+)") {
            $major = [int]$Matches[1]
            $minor = [int]$Matches[2]
            if ($major -gt 3 -or ($major -eq 3 -and $minor -ge 11)) {
                return [pscustomobject]@{ Executable = $pyLauncher.Source; Arguments = @("-3") }
            }
        }
    }

    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        $versionText = (& $pythonCommand.Source --version 2>$null) -join " "
        if ($LASTEXITCODE -eq 0 -and $versionText -match "Python\s+(\d+)\.(\d+)") {
            $major = [int]$Matches[1]
            $minor = [int]$Matches[2]
            if ($major -gt 3 -or ($major -eq 3 -and $minor -ge 11)) {
                return [pscustomobject]@{ Executable = $pythonCommand.Source; Arguments = @() }
            }
        }
    }
    return $null
}

try {
    Write-Host "PANEL GUARD AI - SETUP + LAUNCH" -ForegroundColor Green
    Write-Host "First setup downloads the private AI runtime and models. Allow several GB."
    Write-Host "Project folder: $ProjectRoot"


    $wingetAvailable = [bool](Get-Command winget -ErrorAction SilentlyContinue)

    Write-Step "Checking Python 3.11 or newer"
    $venvRoot = Join-Path $ProjectRoot ".venv"
    $venvPython = $null
    foreach ($name in @(".venv311", ".venv")) {
        $candidate = Join-Path $ProjectRoot "$name\Scripts\python.exe"
        if (!(Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        & $candidate -c "import sys; sys.exit(int(sys.version_info < (3, 11)))"
        if ($LASTEXITCODE -eq 0) {
            $venvRoot = Join-Path $ProjectRoot $name
            $venvPython = $candidate
            Write-Host "Reusing $venvPython"
            break
        }
        Write-Host "Cannot use $candidate. Check its base Python installation." -ForegroundColor Yellow
    }
    if (!$venvPython) {
        if (Test-Path -LiteralPath (Join-Path $venvRoot "Scripts\python.exe")) {
            throw "Existing .venv is unusable. Repair it or create a Python 3.11 .venv311."
        }
        $pythonInfo = Get-CompatiblePython
        if (-not $pythonInfo) {
            if (-not $wingetAvailable) {
                throw "Python 3.11 or newer was not found and winget is unavailable. Install Python 3.11+ and rerun this launcher."
            }
            Write-Host "Installing Python 3.11 with winget..." -ForegroundColor Yellow
            winget install --id Python.Python.3.11 -e --accept-package-agreements --accept-source-agreements
            if ($LASTEXITCODE -ne 0) { throw "Python installation failed. Check the winget message and retry." }
            $pythonInfo = Get-CompatiblePython
        }
        if (-not $pythonInfo) {
            throw "Python 3.11+ is still unavailable. Close and reopen VS Code after installation, then rerun this launcher."
        }
        $pythonArgs = $pythonInfo.Arguments
        & $pythonInfo.Executable @pythonArgs --version
        if ($LASTEXITCODE -ne 0) { throw "Could not launch the detected Python interpreter." }

        & $pythonInfo.Executable @pythonArgs -m venv $venvRoot
        if ($LASTEXITCODE -ne 0) { throw "Could not create .venv." }
        $venvPython = Join-Path $venvRoot "Scripts\python.exe"
    }

    Write-Step "Checking Tesseract OCR"
    $tesseractPath = Find-Tesseract
    if (-not $tesseractPath -and $wingetAvailable) {
        Write-Host "Tesseract is missing. Attempting automatic installation..." -ForegroundColor Yellow
        winget install --id UB-Mannheim.TesseractOCR -e --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -eq 0) { $tesseractPath = Find-Tesseract }
        else { Write-Host "Tesseract installation did not complete. The desktop app will still launch; OCR can be fixed later." -ForegroundColor Yellow }
    }
    if ($tesseractPath) {
        $tesseractDir = Split-Path -Parent $tesseractPath
        if (($env:PATH -split ';') -notcontains $tesseractDir) { $env:PATH = "$tesseractDir;$env:PATH" }
        $env:TESSERACT_CMD = $tesseractPath
        Write-Host "Tesseract found: $tesseractPath" -ForegroundColor Green
        & $tesseractPath --version | Select-Object -First 1
        $languageOutput = & $tesseractPath --list-langs 2>&1
        if ($languageOutput -match "(?m)^eng$") {
            Write-Host "English OCR data (eng): FOUND" -ForegroundColor Green
        } else {
            Write-Host "English OCR data (eng) is missing. OCR diagnostics will explain how to fix it." -ForegroundColor Yellow
        }
    } else {
        Write-Host "Tesseract was not detected. The app will still open; install Tesseract to enable OCR." -ForegroundColor Yellow
    }

    Write-Step "Checking project dependencies"
    $stamp = Join-Path $venvRoot "panelguard-requirements.txt"
    $requirements = (Get-FileHash "requirements.txt").Hash
    if (!(Test-Path -LiteralPath $stamp) -or ([string](Get-Content -LiteralPath $stamp -Raw)).Trim() -ne $requirements) {
        & $venvPython -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw "Project dependency installation failed." }
        Set-Content -LiteralPath $stamp -Value $requirements
    }
    Write-Step "Preparing private AI libraries and models"
    & $venvPython scripts/stage_ai.py ai-runtime
    if ($LASTEXITCODE -ne 0) { throw "AI setup incomplete. Reconnect and rerun the launcher to resume." }

    Write-Step "Launching Panel Guard AI"
    & $venvPython -m desktop.app
    if ($LASTEXITCODE -ne 0) {
        Write-Host "The application exited with a non-zero status. Review the error above." -ForegroundColor Yellow
    }
}
catch {
    Write-Host ""
    Write-Host "SETUP STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Fix the reported issue, then run START_PANEL_GUARD.bat again. Existing environments and downloads are reused."
}
finally {
    Write-Host ""
    Read-Host "Press Enter to close this window"
}
