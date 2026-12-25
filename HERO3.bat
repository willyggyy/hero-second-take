@echo off
title HERO3
cd /d "%~dp0"
chcp 65001 >nul
where python >nul 2>nul || (echo Python is missing. Get it from https://www.python.org/downloads/ & pause & exit /b 1)
where ffmpeg >nul 2>nul || (echo ffmpeg is missing. Install it with:  winget install Gyan.FFmpeg & pause & exit /b 1)
python -c "import aiohttp, cv2, numpy, scipy" 2>nul || (echo Some parts are missing. Install them with:  python -m pip install aiohttp opencv-python numpy scipy & pause & exit /b 1)
python pc\bridge.py
if errorlevel 1 pause
