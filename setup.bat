@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    py -3.13 -m venv .venv || goto failed
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed

".venv\Scripts\python.exe" -m pip check || goto failed

echo Python dependencies are ready.
pause
exit /b 0

:failed
echo Setup failed. Check the error above.
pause
exit /b 1
