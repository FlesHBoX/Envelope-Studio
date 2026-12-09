@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Run setup.bat first.
    if not defined CI pause
    exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe build_version_info.py version_info.generated.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe collect_third_party_licenses.py
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean EnvelopeStudio.spec
if errorlevel 1 goto failed
del /q version_info.generated.txt
del /q THIRD_PARTY_LICENSES.txt
echo Built dist\EnvelopeStudio\EnvelopeStudio.exe. Keep the whole folder together.
if not defined CI pause
exit /b 0
:failed
if exist version_info.generated.txt del /q version_info.generated.txt
if exist THIRD_PARTY_LICENSES.txt del /q THIRD_PARTY_LICENSES.txt
echo Build failed.
if not defined CI pause
exit /b 1
