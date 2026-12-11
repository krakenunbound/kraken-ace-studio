@echo off
setlocal
cd /d "%~dp0"

echo Installing ACE Studio lyric synchronization...
if not exist "python\lyrics_runtime\Scripts\python.exe" py -3.11 -m venv "python\lyrics_runtime"
if errorlevel 1 goto :failed

"python\lyrics_runtime\Scripts\python.exe" -m ensurepip --upgrade
if errorlevel 1 goto :failed
"python\lyrics_runtime\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed
"python\lyrics_runtime\Scripts\python.exe" -m pip install torch==2.8.0+cu128 torchaudio==2.8.0+cu128 torchvision==0.23.0+cu128 --index-url https://download.pytorch.org/whl/cu128
if errorlevel 1 goto :failed
"python\lyrics_runtime\Scripts\python.exe" -m pip install whisperx==3.8.6
if errorlevel 1 goto :failed

if not exist "models\lyrics" mkdir "models\lyrics"
"python\lyrics_runtime\Scripts\python.exe" -c "from huggingface_hub import snapshot_download; snapshot_download('mobiuslabsgmbh/faster-whisper-large-v3-turbo', revision='0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf', local_dir='models/lyrics/large-v3-turbo', allow_patterns=['config.json','model.bin','preprocessor_config.json','tokenizer.json','vocabulary.json'])"
if errorlevel 1 goto :failed
echo.
echo WhisperX 3.8.6 and Whisper large-v3-turbo are ready for local lyric extraction.
echo Language alignment models are kept under models\lyrics and download on first use.
pause
exit /b 0

:failed
echo.
echo Lyric synchronization setup failed. Review the error above.
pause
exit /b 1
