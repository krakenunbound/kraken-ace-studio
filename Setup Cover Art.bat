@echo off
setlocal
cd /d "%~dp0"
if not exist "python\runtime\Scripts\python.exe" py -3.11 -m venv "python\runtime"
if errorlevel 1 goto :failed
set "PYTHON=python\runtime\Scripts\python.exe"
"%PYTHON%" -c "import torch; assert torch.version.cuda" >nul 2>&1
if errorlevel 1 (
    "%PYTHON%" -m pip install torch==2.8.0+cu128 --index-url https://download.pytorch.org/whl/cu128
    if errorlevel 1 goto :failed
)
"%PYTHON%" -m pip install diffusers==0.37.0 transformers==4.57.6 accelerate pillow safetensors scipy
if errorlevel 1 goto :failed
"%PYTHON%" -c "from huggingface_hub import snapshot_download; snapshot_download('stable-diffusion-v1-5/stable-diffusion-v1-5', revision='451f4fe16113bff5a5d2269ed5ad43b0592e9a14', local_dir='models/cover_art/sd15-config', allow_patterns=['model_index.json','feature_extractor/*.json','scheduler/*.json','text_encoder/config.json','tokenizer/*','unet/config.json','vae/config.json'])"
if errorlevel 1 goto :failed
echo Cover renderer installed. Download Juggernaut Aftermath from
echo https://civitai.com/models/46422/juggernaut?modelVersionId=127207
echo and save the checkpoint as models\cover_art\juggernaut_aftermath.safetensors.
pause
exit /b 0

:failed
echo Cover setup failed. Review the error above and run setup again to resume.
pause
exit /b 1
