$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "== $Message ==" -ForegroundColor Cyan
}

function Invoke-StartupSelfCheck([string]$ExecutablePath, [string]$Label) {
    $token = [guid]::NewGuid().ToString("N")
    $stdoutPath = Join-Path $env:TEMP "PanelGuardAI-$token.stdout.log"
    $reportPath = Join-Path $env:TEMP "PanelGuardAI-$token.json"
    $stderrPath = Join-Path $env:TEMP "PanelGuardAI-$token.stderr.log"
    $workingDirectory = Split-Path -Parent $ExecutablePath

    # A PyInstaller --windowed executable is a GUI-subsystem process. Use
    # Start-Process -Wait -PassThru so this script cannot uninstall/copy files
    # while the application is still loading, and inspect its actual output.
    $process = Start-Process -FilePath $ExecutablePath -ArgumentList @("--self-check", "--json-output", ('"' + $reportPath + '"')) -WorkingDirectory $workingDirectory -Wait -PassThru -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath

    $stdout = if (Test-Path -LiteralPath $stdoutPath) {
        Get-Content -LiteralPath $stdoutPath -Raw
    } else {
        ""
    }
    $stderr = if (Test-Path -LiteralPath $stderrPath) {
        Get-Content -LiteralPath $stderrPath -Raw
    } else {
        ""
    }

    if ($process.ExitCode -ne 0) {
        $details = $Label + " startup self-check exited with code " + $process.ExitCode + [Environment]::NewLine + "STDOUT:" + [Environment]::NewLine + $stdout + [Environment]::NewLine + "STDERR:" + [Environment]::NewLine + $stderr
        throw $details
    }
    if ($stderr -match "(?i)Traceback|ImportError|ModuleNotFoundError|DLL load failed|Exception:") {
        throw ($Label + " startup self-check wrote an error to stderr:" + [Environment]::NewLine + $stderr)
    }
    try {
        $report = Get-Content -LiteralPath $reportPath -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop
    } catch {
        $details = $Label + " startup self-check did not return valid diagnostic JSON. Exit code: " + $process.ExitCode + [Environment]::NewLine + "STDOUT:" + [Environment]::NewLine + $stdout + [Environment]::NewLine + "STDERR:" + [Environment]::NewLine + $stderr
        throw $details
    }
    if ($report.ok -ne $true) {
        throw ($Label + " startup self-check reported failure:" + [Environment]::NewLine + $stdout + [Environment]::NewLine + $stderr)
    }

    Remove-Item -LiteralPath $stdoutPath, $stderrPath, $reportPath -Force -ErrorAction SilentlyContinue
    Write-Host ($Label + " startup self-check passed.") -ForegroundColor Green
    return $report
}

function Find-Iscc {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidates = @(
        (Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
    return $null
}

Write-Host "PANEL GUARD AI - WINDOWS RELEASE BUILDER" -ForegroundColor Green
Write-Host "This script builds on Windows. It does not modify source files."

Write-Step "Checking build prerequisites"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.11+ is required on the build computer. Install it before running this script."
}
$pythonVersion = (& python --version 2>&1) -join " "
if ($pythonVersion -notmatch "Python 3\.(11|12|13|14)") {
    throw "Use a supported 64-bit Python 3.11-3.14 build environment. Detected: $pythonVersion"
}
$architecture = (& python -c "import struct; print(struct.calcsize('P') * 8)").Trim()
if ($architecture -ne "64") { throw "Build must use 64-bit Python." }

$iscc = Find-Iscc
if (-not $iscc) {
    throw "Inno Setup 6 compiler (ISCC.exe) is required. Install the free Inno Setup 6 application and rerun."
}

Write-Step "Installing application and build dependencies"
& python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& python -m pip install -r requirements.txt -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

Write-Step "Building standalone application folder"
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
if (Test-Path "dist\PanelGuardAI") { Remove-Item "dist\PanelGuardAI" -Recurse -Force }

$pyInstallerArgs = @(
    "--noconfirm", "--clean", "--windowed", "--onedir",
    "--name", "PanelGuardAI",
    "--collect-all", "PySide6",
    "--collect-all", "PIL",
    "--collect-all", "openpyxl",
    "--collect-all", "qrcode",
    "--add-data", "desktop\resources\icons;desktop\resources\icons",
    "--hidden-import", "pytesseract",
    "--hidden-import", "et_xmlfile",
    "desktop\app\__main__.py"
)
& python -m PyInstaller @pyInstallerArgs

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed. Review the build output above." }
if (-not (Test-Path "dist\PanelGuardAI\PanelGuardAI.exe")) {
    throw "Expected application executable was not produced."
}

Write-Step "Staging required Tesseract OCR runtime"
$tesseractSource = $env:PANEL_GUARD_TESSERACT_DIR
if ($tesseractSource) {
    $tesseractExe = Join-Path $tesseractSource "tesseract.exe"
    $tessdata = Join-Path $tesseractSource "tessdata\eng.traineddata"
    if (-not (Test-Path $tesseractExe) -or -not (Test-Path $tessdata)) {
        throw "PANEL_GUARD_TESSERACT_DIR must contain tesseract.exe and tessdata\eng.traineddata."
    }
    $target = "dist\PanelGuardAI\tesseract"
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Copy-Item -Path (Join-Path $tesseractSource "*") -Destination $target -Recurse -Force
    Write-Host "Bundled Tesseract from: $tesseractSource" -ForegroundColor Green
} else {
    throw "Set PANEL_GUARD_TESSERACT_DIR to bundle Tesseract and English data."
}

Write-Step "Staging private AI runtime and model weights"
& python scripts/stage_ai.py dist/PanelGuardAI/ai-runtime
if ($LASTEXITCODE -ne 0) { throw "Private AI staging failed." }
$modelSource = $env:PANEL_GUARD_YOLO_MODEL
if (-not $modelSource) {
    $modelSource = Join-Path $ProjectRoot "models\panel_components.pt"
}
if (Test-Path -LiteralPath $modelSource -PathType Leaf) {
    $modelTarget = "dist\PanelGuardAI\models"
    New-Item -ItemType Directory -Force -Path $modelTarget | Out-Null
    Copy-Item -LiteralPath $modelSource -Destination (Join-Path $modelTarget "panel_components.pt") -Force
    $provenance = Join-Path (Split-Path -Parent $modelSource) "panel_components.provenance.json"
    if (Test-Path -LiteralPath $provenance -PathType Leaf) {
        $metadata = Get-Content -LiteralPath $provenance -Raw | ConvertFrom-Json
        $actualHash = (Get-FileHash -LiteralPath $modelSource -Algorithm SHA256).Hash.ToLowerInvariant()
        if (-not $metadata.sha256 -or $metadata.sha256.ToLowerInvariant() -ne $actualHash) {
            throw "Component checkpoint does not match its provenance SHA-256."
        }
        Copy-Item -LiteralPath $provenance -Destination (Join-Path $modelTarget "panel_components.provenance.json") -Force
    } else {
        throw "A trained component checkpoint requires its matching provenance JSON, including trained classes and SHA-256."
    }
    Write-Host "Bundled component checkpoint (see provenance for supported classes): $modelSource" -ForegroundColor Green
} else {
    Write-Warning "No trusted component YOLO checkpoint supplied. YOLO component detection is unavailable."
}
# Only include explicitly supplied, independently validated, redistributable defect weights.
$defectSource = $env:PANEL_GUARD_DEFECT_MODEL
if ($defectSource) {
    if (-not (Test-Path -LiteralPath $defectSource -PathType Leaf)) {
        throw "PANEL_GUARD_DEFECT_MODEL does not point to an existing checkpoint."
    }
    $modelTarget = "dist\PanelGuardAI\models"
    New-Item -ItemType Directory -Force -Path $modelTarget | Out-Null
    Copy-Item -LiteralPath $defectSource -Destination (Join-Path $modelTarget "cable_defects.pt") -Force
} else {
    Write-Warning "No validated cable-defect checkpoint supplied; defect scanning remains unavailable."
}
Write-Step "Recording the desktop update channel"
& python -m scripts.write_update_build
if ($LASTEXITCODE -ne 0) { throw "Update metadata creation failed." }

$packagedExe = (Resolve-Path "dist\PanelGuardAI\PanelGuardAI.exe").Path
$null = Invoke-StartupSelfCheck -ExecutablePath $packagedExe -Label "Packaged application"

Write-Step "Creating the offline Windows installer"
New-Item -ItemType Directory -Force -Path "release" | Out-Null
& $iscc "/DAppVersion=0.1.1" "packaging\PanelGuardAI.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }

Write-Step "Testing silent install, installed startup and uninstall"
$installerPath = (Resolve-Path "release\PanelGuardAI-Setup-0.1.1.exe").Path
# Exercise a non-default destination to verify that users can choose another
# drive/folder in the setup wizard. Inno Setup exposes the same choice via /DIR.
$testInstallRoot = Join-Path $env:TEMP ("PanelGuardAI-CustomInstall-" + [guid]::NewGuid().ToString("N"))
if (Test-Path -LiteralPath $testInstallRoot) {
    throw "Refusing to overwrite an existing Panel Guard AI installation at '$testInstallRoot'. Run the release smoke test on a clean Windows account."
}
$installLog = Join-Path $env:TEMP ("PanelGuardAI-Install-Test-" + [guid]::NewGuid().ToString("N") + ".log")
$installLogArgument = '/LOG="' + $installLog + '"'
$installDirArgument = '/DIR="' + $testInstallRoot + '"'
$installerArguments = @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    $installDirArgument,
    $installLogArgument
)
Write-Host "Installing to a custom destination (same path users can choose in the wizard): $testInstallRoot"
$installProcess = Start-Process -FilePath $installerPath -ArgumentList $installerArguments -Wait -PassThru
if ($installProcess.ExitCode -ne 0) {
    if (Test-Path -LiteralPath $installLog) {
        Get-Content -LiteralPath $installLog -Tail 120
    }
    throw "Silent installer test failed with exit code $($installProcess.ExitCode). Installer log: $installLog"
}
$installedExe = Join-Path $testInstallRoot "PanelGuardAI.exe"
if (-not (Test-Path -LiteralPath $installedExe -PathType Leaf)) {
    Write-Host "Expected executable was not found at: $installedExe" -ForegroundColor Red
    if (Test-Path -LiteralPath $installLog) {
        Write-Host "Installer log tail:" -ForegroundColor Yellow
        Get-Content -LiteralPath $installLog -Tail 120
    } else {
        Write-Host "Installer log was not created: $installLog" -ForegroundColor Yellow
    }
    $uninstallKeys = @(
        "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall",
        "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall",
        "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    )
    foreach ($key in $uninstallKeys) {
        if (Test-Path $key) {
            Get-ChildItem $key -ErrorAction SilentlyContinue |
                ForEach-Object { Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue } |
                Where-Object { $_.DisplayName -like "*Panel Guard AI*" } |
                Format-List DisplayName, InstallLocation, UninstallString
        }
    }
    throw "Installer returned success but PanelGuardAI.exe is missing from the documented default install location."
}
$manifest = "dist\PanelGuardAI\panel-build.json"
if (Test-Path -LiteralPath $manifest) {
    $installedManifest = Join-Path $testInstallRoot "panel-build.json"
    if ((Get-FileHash $installedManifest).Hash -ne (Get-FileHash $manifest).Hash) {
        throw "Installed desktop update metadata differs from the packaged build."
    }
}
$null = Invoke-StartupSelfCheck -ExecutablePath $installedExe -Label "Installed application"
$uninstaller = Join-Path $testInstallRoot "unins000.exe"
if (-not (Test-Path -LiteralPath $uninstaller -PathType Leaf)) {
    throw "Inno Setup uninstaller was not created."
}
$uninstallProcess = Start-Process -FilePath $uninstaller -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") -Wait -PassThru
if ($uninstallProcess.ExitCode -ne 0) {
    throw "Silent uninstall test failed with exit code $($uninstallProcess.ExitCode)."
}
if (Test-Path -LiteralPath $installedExe) {
    throw "Silent uninstall returned success but the application executable still exists: $installedExe"
}
$userDatabase = Join-Path $env:LOCALAPPDATA "Panel Guard AI\panel_guard.sqlite3"
if (-not (Test-Path -LiteralPath $userDatabase -PathType Leaf)) {
    throw "User inspection database was not preserved after uninstall."
}
if (Test-Path -LiteralPath $testInstallRoot) {
    Remove-Item -LiteralPath $testInstallRoot -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Host "Packaged startup, silent install, installed startup, data preservation and uninstall checks passed." -ForegroundColor Green

$installer = Get-Item "release\PanelGuardAI-Setup-0.1.1.exe"
$hash = (Get-FileHash -LiteralPath $installer.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
$checksumPath = "$($installer.FullName).sha256"
"$hash  $($installer.Name)" | Set-Content -LiteralPath $checksumPath -Encoding ascii
Write-Host ""
Write-Host "BUILD COMPLETE" -ForegroundColor Green
Write-Host "Installer: $($installer.FullName)"
Write-Host ("Size: {0:N1} MB" -f ($installer.Length / 1MB))
Write-Host "SHA-256: $hash"
Write-Host "Checksum file: $checksumPath"
