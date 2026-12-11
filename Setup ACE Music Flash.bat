@echo off
setlocal
cd /d "%~dp0"
if not exist "python\venv\Scripts\python.exe" py -3.11 -m venv "python\venv"
if errorlevel 1 goto :failed
"python\venv\Scripts\python.exe" -m pip install -r "python\requirements.txt"
if errorlevel 1 goto :failed
"python\venv\Scripts\python.exe" "python\install_engine.py"
if errorlevel 1 goto :failed
"python\venv\Scripts\python.exe" "python\download_models.py"
if errorlevel 1 goto :failed
echo ACE Music v1 Flash is ready. Open ACE Studio.exe to make a song.
pause
exit /b 0

:failed
echo Setup stopped. Review the error above and run setup again to resume.
pause
exit /b 1
