# Script reproducible de compilación para AgentKitLauncher.exe (Windows 11 / Python 3.12)
$ErrorActionPreference = "Stop"

$LauncherDir = Split-Path -Parent $MyInvocation.MyCommand.Path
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

Write-Host "==> Limpiando artefactos previos de build/ y dist/..." -ForegroundColor Cyan
if (Test-Path (Join-Path $LauncherDir "build")) { Remove-Item -Recurse -Force (Join-Path $LauncherDir "build") }
if (Test-Path (Join-Path $LauncherDir "dist")) { Remove-Item -Recurse -Force (Join-Path $LauncherDir "dist") }

Write-Host "==> Compilando dist\AgentKitLauncher.exe con PyInstaller..." -ForegroundColor Cyan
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

$FileInfo = Get-Item $ExePath
$SizeMB = [Math]::Round($FileInfo.Length / 1MB, 2)
Write-Host ""
Write-Host "Compilación completada exitosamente:" -ForegroundColor Green
Write-Host "  Archivo : $ExePath"
Write-Host "  Tamaño  : $SizeMB MB ($($FileInfo.Length) bytes)"
