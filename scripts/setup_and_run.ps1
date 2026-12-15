$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

function Update-SourceIfGitCheckout {
    $gitDirectory = Join-Path $ProjectRoot ".git"
    if (-not (Test-Path -LiteralPath $gitDirectory)) {
        Write-Host "Git checkout not detected. Source auto-update skipped; use the latest Windows installer for installed-app updates." -ForegroundColor Yellow
        return
    }
    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not $git) {
        throw "This folder is a Git checkout, but Git is not available in PATH. Install Git for Windows or use the latest Windows installer."
    }

    $branch = (& $git.Source -C $ProjectRoot branch --show-current 2>$null) -join ""
    if ($LASTEXITCODE -ne 0 -or $branch -ne "main") {
        throw "This folder is not on the main branch. Switch to main before updating; no files were changed."
    }
    $changes = (& $git.Source -C $ProjectRoot status --porcelain 2>$null) -join "`n"
    if ($LASTEXITCODE -ne 0) { throw "Could not check local Git changes." }
    if ($changes.Trim()) {
        throw "Local files have uncommitted changes. Update stopped safely so your work is not overwritten. Commit or back up your changes, then run the launcher again."
    }

    Write-Step "Updating Panel Guard AI from GitHub"
    & $git.Source -C $ProjectRoot fetch origin main
    if ($LASTEXITCODE -ne 0) { throw "Could not reach GitHub to check for updates. Check your internet connection and retry." }
    & $git.Source -C $ProjectRoot pull --ff-only origin main
    if ($LASTEXITCODE -ne 0) { throw "Could not fast-forward to the latest main branch. No local changes were discarded." }
    $latestCommit = (& $git.Source -C $ProjectRoot log -1 --format=%h 2>$null) -join ""
    Write-Host "Source is up to date (commit $latestCommit)." -ForegroundColor Green
}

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
    Write-Host "Core desktop mode works without Tesseract or optional AI model weights."
    Write-Host "Project folder: $ProjectRoot"

    Update-SourceIfGitCheckout
    $wingetAvailable = [bool](Get-Command winget -ErrorAction SilentlyContinue)

    Write-Step "Checking Python 3.11 or newer"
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

    Write-Step "Checking Tesseract OCR"
    $tesseractPath = Find-Tesseract
    if (-not $tesseractPath -and $wingetAvailable) {
        Write-Host "Tesseract is missing. Attempting optional installation..." -ForegroundColor Yellow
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

    Write-Step "Creating or reusing the project virtual environment"
    if (-not (Test-Path (Join-Path $ProjectRoot ".venv\Scripts\python.exe"))) {
        & $pythonInfo.Executable @pythonArgs -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Could not create .venv." }
    } else {
        Write-Host "Existing .venv found; reusing it."
    }

    $venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

    Write-Step "Installing/updating project dependencies"
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
    & $venvPython -m pip install --upgrade -r (Join-Path $ProjectRoot "requirements.txt")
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
    Write-Host "Fix the reported issue, then run START_PANEL_GUARD.bat again. Existing .venv and downloads are reused."
}
finally {
    Write-Host ""
    Read-Host "Press Enter to close this window"
}
