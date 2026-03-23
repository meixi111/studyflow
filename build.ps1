Set-Location $PSScriptRoot
Write-Host "=== StudyFlow Build ==="

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "ERROR: .venv not found"
    Read-Host "Press Enter"
    exit 1
}

Write-Host "[1/3] Installing PyInstaller..."
.venv\Scripts\pip.exe install --quiet --upgrade pyinstaller
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED"; Read-Host; exit 1 }
Write-Host "Done"

if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }

Write-Host "[2/3] Building exe..."
.venv\Scripts\pyinstaller.exe studytime.spec
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED"; Read-Host; exit 1 }
Write-Host "Done"

Write-Host "[3/3] Checking Inno Setup..."
$iscc1 = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
$iscc2 = "C:\Program Files\Inno Setup 6\ISCC.exe"
$iscc = $null
if (Test-Path $iscc1) { $iscc = $iscc1 }
elseif (Test-Path $iscc2) { $iscc = $iscc2 }

if ($iscc -eq $null) {
    Write-Host "Inno Setup not found. Skipping installer."
    Write-Host "EXE is at: dist\StudyFlow\StudyFlow.exe"
    Read-Host "Press Enter"
    exit 0
}

if (-not (Test-Path "dist_installer")) { New-Item -ItemType Directory "dist_installer" | Out-Null }
& $iscc installer.iss
if ($LASTEXITCODE -ne 0) { Write-Host "Installer build FAILED"; Read-Host; exit 1 }

Write-Host "=== SUCCESS: dist_installer\StudyFlow_Setup.exe ==="
Read-Host "Press Enter"
