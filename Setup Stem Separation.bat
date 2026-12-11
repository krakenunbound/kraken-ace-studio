@echo off
setlocal
cd /d "%~dp0"
if not exist "python\runtime\Scripts\python.exe" py -3.11 -m venv "python\runtime"
if errorlevel 1 goto :failed
"python\runtime\Scripts\python.exe" -c "import torch; assert torch.version.cuda" >nul 2>&1
if errorlevel 1 (
    "python\runtime\Scripts\python.exe" -m pip install torch==2.8.0+cu128 --index-url https://download.pytorch.org/whl/cu128
    if errorlevel 1 goto :failed
)
"python\runtime\Scripts\python.exe" -m pip install demucs==4.1.0
if errorlevel 1 goto :failed
"python\runtime\Scripts\python.exe" "python\stem_models.py"
if errorlevel 1 goto :failed
echo Demucs is ready for 2, 4 and 6 stem separation.
pause
exit /b 0

:failed
echo Stem setup failed. Review the error above and run setup again to resume.
pause
exit /b 1
