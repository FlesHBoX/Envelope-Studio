@echo off
cd /d "%~dp0"
if not exist dist\EnvelopeStudio\EnvelopeStudio.exe (
    echo Run build.bat first.
    pause
    exit /b 1
)
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    where ISCC.exe >nul 2>nul
    if errorlevel 1 (
        echo Install Inno Setup 6 or add ISCC.exe to PATH.
        pause
        exit /b 1
    )
    set "ISCC=ISCC.exe"
)
"%ISCC%" installer.iss
if errorlevel 1 (
    echo Installer build failed.
    pause
    exit /b 1
)
echo Built dist\EnvelopeStudio-0.7.2-Setup.exe
pause
