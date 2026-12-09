@echo off
setlocal
cd /d "%~dp0"
if not defined APP_VERSION for /f "usebackq delims=" %%V in ("VERSION") do set "APP_VERSION=%%V"
if not exist dist\EnvelopeStudio\EnvelopeStudio.exe (
    echo Run build.bat first.
    if not defined CI pause
    exit /b 1
)
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    where ISCC.exe >nul 2>nul
    if errorlevel 1 (
        echo Install Inno Setup 6 or add ISCC.exe to PATH.
        if not defined CI pause
        exit /b 1
    )
    set "ISCC=ISCC.exe"
)
"%ISCC%" installer.iss
if errorlevel 1 (
    echo Installer build failed.
    if not defined CI pause
    exit /b 1
)
echo Built dist\EnvelopeStudio-%APP_VERSION%-Setup.exe
if not defined CI pause
