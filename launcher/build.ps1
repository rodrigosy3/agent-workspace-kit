# Script reproducible de compilación para AgentKitLauncher.exe y AgentKitLauncher-Setup.exe
$ErrorActionPreference = "Stop"

$LauncherDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $LauncherDir
Set-Location $LauncherDir

Write-Host "==> Verificando entorno virtual en $LauncherDir\.venv" -ForegroundColor Cyan

$VenvDir = Join-Path $LauncherDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "==> Creando entorno virtual con Python 3.12..." -ForegroundColor Cyan
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.12 -m venv $VenvDir
    } else {
        & python -m venv $VenvDir
    }
    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo crear el entorno virtual en $VenvDir."
    }
}

Write-Host "==> Instalando dependencias del launcher y herramientas de compilación..." -ForegroundColor Cyan
& $VenvPython -m pip install --upgrade pip --quiet
if ($LASTEXITCODE -ne 0) { throw "Error al actualizar pip." }

& $VenvPython -m pip install -e ".[dev]" --quiet
if ($LASTEXITCODE -ne 0) { throw "Error al instalar dependencias de pyproject.toml." }

Write-Host "==> Ejecutando pruebas unitarias (pytest)..." -ForegroundColor Cyan
& $VenvPython -m pytest
if ($LASTEXITCODE -ne 0) { throw "Las pruebas unitarias fallaron. Compilación cancelada." }

Write-Host "==> Paso A: Limpiando artefactos previos y compilando dist\AgentKitLauncher.exe..." -ForegroundColor Cyan
if (Test-Path (Join-Path $LauncherDir "build")) { Remove-Item -Recurse -Force (Join-Path $LauncherDir "build") }
if (Test-Path (Join-Path $LauncherDir "dist")) { Remove-Item -Recurse -Force (Join-Path $LauncherDir "dist") }

& $VenvPython -m PyInstaller `
    --onefile `
    --noconsole `
    --clean `
    --noconfirm `
    --name AgentKitLauncher `
    --paths src `
    --add-data "src/ui;ui" `
    --hidden-import clr `
    src/main.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller finalizó con código de error $LASTEXITCODE."
}

$ExePath = Join-Path $LauncherDir "dist\AgentKitLauncher.exe"
if (-not (Test-Path $ExePath)) {
    throw "No se generó el ejecutable esperado en $ExePath."
}

$ExeInfo = Get-Item $ExePath
$ExeSizeMB = [Math]::Round($ExeInfo.Length / 1MB, 2)
Write-Host "    Ejecutable generado: $ExePath ($ExeSizeMB MB)" -ForegroundColor Green

Write-Host "==> Paso B: Localizando Inno Setup 6 (ISCC.exe)..." -ForegroundColor Cyan
$IsccPath = $null
$IsccCmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($IsccCmd) {
    $IsccPath = $IsccCmd.Source
} else {
    $CandidatePaths = @(
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe",
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )
    foreach ($Candidate in $CandidatePaths) {
        if ($Candidate -and (Test-Path $Candidate)) {
            $IsccPath = $Candidate
            break
        }
    }
}

if (-not $IsccPath) {
    throw "No se encontró ISCC.exe (Inno Setup 6). Instálalo con: winget install --id JRSoftware.InnoSetup -e"
}

$IssPath = Join-Path $LauncherDir "installer.iss"
if (-not (Test-Path $IssPath)) {
    throw "No se encontró el script de Inno Setup en $IssPath."
}

Write-Host "==> Compilando instalador con $IsccPath..." -ForegroundColor Cyan
& $IsccPath $IssPath
if ($LASTEXITCODE -ne 0) {
    throw "ISCC.exe finalizó con código de error $LASTEXITCODE."
}

$SetupPath = Join-Path $RepoRoot "AgentKitLauncher-Setup.exe"
if (-not (Test-Path $SetupPath)) {
    throw "No se generó el instalador esperado en $SetupPath."
}

$SetupInfo = Get-Item $SetupPath
$SetupSizeMB = [Math]::Round($SetupInfo.Length / 1MB, 2)
Write-Host ""
Write-Host "Compilación completada exitosamente:" -ForegroundColor Green
Write-Host "  Ejecutable : $ExePath ($ExeSizeMB MB)"
Write-Host "  Instalador : $SetupPath ($SetupSizeMB MB / $($SetupInfo.Length) bytes)"
