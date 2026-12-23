@echo off
title Neba Remote Control - Build Windows EXE
cd /d "%~dp0"

echo [1/4] Creating virtual environment (if missing)...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)

echo [2/4] Installing required packages + PyInstaller...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo ERROR: Failed to install dependencies. Make sure you have internet access.
    pause
    exit /b 1
)

echo [3/4] Building NebaRemoteAgent.exe...
python -m PyInstaller --noconfirm --onefile --clean --name NebaRemoteAgent --icon "assets\neba.ico" agent.py
if errorlevel 1 (
    echo ERROR: Failed to build NebaRemoteAgent.exe.
    pause
    exit /b 1
)

echo [4/4] Building NebaRemoteServer_v2.exe...
python -m PyInstaller --noconfirm --onefile --clean --name NebaRemoteServer_v2 --icon "assets\neba.ico" --add-data "templates;templates" --add-data "assets;assets" --hidden-import uvicorn.logging --hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols.http.auto --hidden-import uvicorn.protocols.websockets.auto --hidden-import uvicorn.lifespan.on server.py
if errorlevel 1 (
    echo ERROR: Failed to build NebaRemoteServer.exe.
    pause
    exit /b 1
)

echo.
echo ====================================================
echo   BUILD COMPLETE!
echo   - dist\NebaRemoteAgent.exe  (Customer PC)
echo   - dist\NebaRemoteServer.exe (Support PC / Server)
echo ====================================================
pause
