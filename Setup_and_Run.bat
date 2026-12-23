@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "SETUP_ONLY=0"
if /i "%~1"=="--setup-only" set "SETUP_ONLY=1"

set "REPO_API_SHA=https://api.github.com/repos/lakshyaV-rshney/ganitFlow/commits/main"
set "REPO_ZIP_URL=https://github.com/lakshyaV-rshney/ganitFlow/archive/refs/heads/main.zip"
set "INSTALL_DIR=%LOCALAPPDATA%\ganitFlow"

if "%SETUP_ONLY%"=="0" (
    echo.
    echo ====================================================
    echo   ganitFlow - Auto-Setup and Desktop Launcher
    echo ====================================================
    echo.
)

if not exist "%~dp0app\main.py" (
    if not exist "%INSTALL_DIR%\app\main.py" (
        echo [0/4] Downloading ganitFlow to %INSTALL_DIR%...
        mkdir "%INSTALL_DIR%" 2>nul
    ) else (
        echo [0/4] Checking for ganitFlow updates...
    )
    cd /d "%INSTALL_DIR%"
    call :SyncFromGitHub "%INSTALL_DIR%"
    if not exist "%INSTALL_DIR%\app\main.py" (
        echo [!] Download failed. Ensure %REPO_ZIP_URL% is reachable.
        pause
        exit /b 1
    )
) else (
    if exist ".git" (
        set "GIT_DIRTY="
        for /f "delims=" %%s in ('git status --porcelain 2^>nul') do set "GIT_DIRTY=1"
        if not defined GIT_DIRTY (
            git fetch origin main --quiet 2>nul
            for /f "delims=" %%c in ('git rev-list HEAD..origin/main --count 2^>nul') do set "BEHIND=%%c"
            if not "!BEHIND!"=="" if !BEHIND! GTR 0 (
                echo [0/4] Pulling !BEHIND! new commit^(s^) from GitHub...
                git pull --ff-only origin main
            )
        )
    )
)

if not exist ".env" if exist ".env.example" copy /y ".env.example" ".env" >nul

where uv >nul 2>nul
if errorlevel 1 (
    if exist "%USERPROFILE%\.local\bin\uv.exe" (
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    ) else (
        echo [1/4] Installing uv package manager...
        powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [2/4] Creating Python 3.13 environment and installing packages...
    uv venv --python 3.13 .venv
    uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
    powershell -NoProfile -Command "if (Test-Path 'requirements.txt') { (Get-FileHash 'requirements.txt' -Algorithm SHA256).Hash | Set-Content '.ganitflow_req_hash' -NoNewline }"
) else (
    powershell -NoProfile -Command "$cur=(Get-FileHash 'requirements.txt' -Algorithm SHA256).Hash; $old=if(Test-Path '.ganitflow_req_hash'){Get-Content '.ganitflow_req_hash' -Raw}else{''}; if($cur -ne $old){ exit 2 }else{ exit 0 }"
    if errorlevel 2 (
        echo [2/4] Syncing updated Python dependencies...
        uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
        powershell -NoProfile -Command "(Get-FileHash 'requirements.txt' -Algorithm SHA256).Hash | Set-Content '.ganitflow_req_hash' -NoNewline"
    )
)

if exist ".env" (
    findstr /r /i "^GANITFLOW_SKIP_OLLAMA=1" ".env" >nul && set "GANITFLOW_SKIP_OLLAMA=1"
    findstr /r /i "^AI_BACKEND=hf" ".env" >nul && set "GANITFLOW_SKIP_OLLAMA=1"
)
if "%GANITFLOW_SKIP_OLLAMA%"=="1" (
    echo [3/4] Cloud-Only mode active - skipping local Ollama installation.
    goto :after_ollama
)

set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not exist "%OLLAMA_EXE%" for /f "delims=" %%i in ('where ollama 2^>nul') do set "OLLAMA_EXE=%%i"
if not exist "%OLLAMA_EXE%" (
    echo [3/4] Installing Ollama...
    powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://ollama.com/download/OllamaSetup.exe' -OutFile '%TEMP%\OllamaSetup.exe' -UseBasicParsing; Start-Process '%TEMP%\OllamaSetup.exe' -ArgumentList '/VERYSILENT','/NORESTART' -Wait; Remove-Item '%TEMP%\OllamaSetup.exe' -ErrorAction SilentlyContinue"
    set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
)

if exist "%OLLAMA_EXE%" (
    powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://127.0.0.1:11434/api/tags' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
    if errorlevel 1 (
        echo [4/4] Starting Ollama service...
        start "Ollama Service" /min "%OLLAMA_EXE%" serve
        powershell -NoProfile -Command "for($i=0;$i -lt 15;$i++){ try{ Invoke-WebRequest 'http://127.0.0.1:11434/api/tags' -UseBasicParsing -TimeoutSec 1 | Out-Null; exit 0 }catch{ Start-Sleep -Seconds 1 } }"
    )
    "%OLLAMA_EXE%" list | findstr /i "qwen2.5-coder:3b" >nul
    if errorlevel 1 (
        echo       Pulling qwen2.5-coder:3b (~1.9 GB^)...
        "%OLLAMA_EXE%" pull qwen2.5-coder:3b
    )
)
:after_ollama

if "%SETUP_ONLY%"=="1" exit /b 0

echo Launching ganitFlow Desktop Studio...
if exist "%CD%\.venv\Scripts\pythonw.exe" (
    start "" "%CD%\.venv\Scripts\pythonw.exe" -m app.desktop
) else (
    start "" "%CD%\.venv\Scripts\python.exe" -m app.desktop
)
exit /b 0

:SyncFromGitHub
set "TARGET=%~1"
powershell -NoProfile -Command ^
  "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12;" ^
  "$dest='%TARGET%'; $verFile=Join-Path $dest '.ganitflow_version';" ^
  "$localSha=if(Test-Path $verFile){(Get-Content $verFile -Raw).Trim()}else{''};" ^
  "$remoteSha='';" ^
  "try { $r=Invoke-WebRequest -Uri '%REPO_API_SHA%' -Headers @{'User-Agent'='ganitFlow-Launcher';'Accept'='application/vnd.github.sha'} -UseBasicParsing -TimeoutSec 3;" ^
  "  $remoteSha=if($r.Content -is [byte[]]){[Text.Encoding]::UTF8.GetString($r.Content).Trim()}else{($r.Content+'').Trim()} } catch {};" ^
  "$needs=!(Test-Path (Join-Path $dest 'app\main.py')) -or ($remoteSha -and $remoteSha -ne $localSha);" ^
  "if(-not $needs){ exit 0 };" ^
  "Write-Host ('      Updating ganitFlow -> ' + ($remoteSha.Substring(0,[Math]::Min(7,$remoteSha.Length))));" ^
  "$zip='%TEMP%\gf_main.zip'; $ext='%TEMP%\gf_extract';" ^
  "Invoke-WebRequest -Uri '%REPO_ZIP_URL%' -OutFile $zip -UseBasicParsing -TimeoutSec 30;" ^
  "Remove-Item $ext -Recurse -Force -ErrorAction SilentlyContinue;" ^
  "Expand-Archive -Path $zip -DestinationPath $ext -Force;" ^
  "$src=(Get-ChildItem $ext -Directory | Select-Object -First 1).FullName;" ^
  "Get-ChildItem $src -Recurse -File | ForEach-Object {" ^
  "  $rel=$_.FullName.Substring($src.Length+1);" ^
  "  if($rel -notmatch '^(app[\\/]|pyproject\.toml$|requirements\.txt$|Setup_and_Run\.bat$|\.env\.example$|README\.md$|LICENSE$)'){ return };" ^
  "  if($rel -match '^(\.env|\.venv|lessons|temp|app_profile|webview_profile)([\\\/]|$)'){ return };" ^
  "  $out=Join-Path $dest $rel;" ^
  "  $dir=Split-Path $out -Parent; if(!(Test-Path $dir)){ New-Item -ItemType Directory -Path $dir -Force | Out-Null };" ^
  "  try { Copy-Item $_.FullName $out -Force } catch {}" ^
  "};" ^
  "if($remoteSha){ Set-Content -Path $verFile -Value $remoteSha -NoNewline };" ^
  "Remove-Item $zip,$ext -Recurse -Force -ErrorAction SilentlyContinue"
exit /b %errorlevel%
