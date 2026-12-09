@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Run setup.bat first.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m pip install pyinstaller
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name EnvelopeStudio --icon resources\app.ico --add-data "resources;resources" main.py
if errorlevel 1 goto failed
echo Built dist\EnvelopeStudio\EnvelopeStudio.exe. Keep the whole folder together.
pause
exit /b 0
:failed
echo Build failed.
pause
exit /b 1
