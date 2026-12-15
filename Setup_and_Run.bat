@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "REPO_ZIP_URL=https://github.com/lakshyaV-rshney/ganitFlow/archive/refs/heads/main.zip"
set "INSTALL_DIR=%LOCALAPPDATA%\ganitFlow"

echo.
echo ====================================================
echo   ganitFlow — Auto-Setup and One-Click Launcher
echo ====================================================
echo.

if not exist "%~dp0app\main.py" (
    echo [0/5] Repository files not found locally — downloading ganitFlow to %INSTALL_DIR%...
    if not exist "%INSTALL_DIR%\app\main.py" (
        mkdir "%INSTALL_DIR%" 2>nul
        powershell -NoProfile -Command "try { Invoke-WebRequest -Uri '%REPO_ZIP_URL%' -OutFile '%TEMP%\gf_main.zip' -UseBasicParsing; Expand-Archive -Path '%TEMP%\gf_main.zip' -DestinationPath '%TEMP%\gf_extract' -Force; $src = Get-ChildItem '%TEMP%\gf_extract' -Directory | Select-Object -First 1; Copy-Item ($src.FullName + '\*') '%INSTALL_DIR%' -Recurse -Force; Remove-Item '%TEMP%\gf_main.zip','%TEMP%\gf_extract' -Recurse -Force } catch { Write-Error $_; exit 1 }"
        if errorlevel 1 (
            echo [!] Download failed. Ensure %REPO_ZIP_URL% is reachable.
            pause
            exit /b 1
        )
    )
    cd /d "%INSTALL_DIR%"
)

where uv >nul 2>nul
if errorlevel 1 (
    if exist "%USERPROFILE%\.local\bin\uv.exe" (
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    ) else (
        echo [1/5] Installing uv package manager...
        powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [2/5] Creating Python 3.13 environment and installing packages...
    uv venv --python 3.13 .venv
    uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
)

set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not exist "%OLLAMA_EXE%" for /f "delims=" %%i in ('where ollama 2^>nul') do set "OLLAMA_EXE=%%i"
if not exist "%OLLAMA_EXE%" (
    echo [3/5] Installing Ollama...
    powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://ollama.com/download/OllamaSetup.exe' -OutFile '%TEMP%\OllamaSetup.exe' -UseBasicParsing; Start-Process '%TEMP%\OllamaSetup.exe' -ArgumentList '/VERYSILENT','/NORESTART' -Wait; Remove-Item '%TEMP%\OllamaSetup.exe' -ErrorAction SilentlyContinue"
    set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
)

if exist "%OLLAMA_EXE%" (
    powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://127.0.0.1:11434/api/tags' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
    if errorlevel 1 (
        echo [4/5] Starting Ollama server...
        start "Ollama Service" /min "%OLLAMA_EXE%" serve
        timeout /t 3 /nobreak >nul
    )
    "%OLLAMA_EXE%" list | findstr /i "qwen2.5-coder:3b" >nul
    if errorlevel 1 (
        echo       Pulling qwen2.5-coder:3b (~1.9 GB)...
        "%OLLAMA_EXE%" pull qwen2.5-coder:3b
    )
)

powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    echo [5/5] Starting ganitFlow server on http://127.0.0.1:8000 ...
    start "ganitFlow Server" /min "%CD%\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000
    timeout /t 3 /nobreak >nul
)

start "" "http://127.0.0.1:8000"
echo Ready at http://127.0.0.1:8000
endlocal
