@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    py -3 -m venv .venv
    if errorlevel 1 goto failed
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Setup complete. Run run.bat to launch Envelope Studio.
pause
exit /b 0
:failed
echo Setup failed. Check that Python 3.10+ and internet access are available.
pause
exit /b 1
