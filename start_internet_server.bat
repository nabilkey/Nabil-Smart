@echo off
title Neba Remote Control - Internet Server (Cloudflare Tunnel)
cd /d "%~dp0"

if not exist "cloudflared.exe" (
    echo Downloading cloudflared.exe from Cloudflare (free, official)...
    powershell -Command "Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'cloudflared.exe'"
    if errorlevel 1 (
        echo ERROR: Could not download cloudflared.exe. Check your internet connection.
        pause
        exit /b 1
    )
)

echo.
echo [1/2] Starting NebaRemoteServer_branded.exe on port 8000...
start "Neba Remote Server" "%~dp0dist\NebaRemoteServer_branded.exe"
timeout /t 3 /nobreak >nul

echo [2/2] Opening FREE public HTTPS / WSS tunnel...
echo ---------------------------------------------------------------
echo  Look for the URL ending in .trycloudflare.com below!
echo  - Support Dashboard (Browser/Phone): https://XXXX.trycloudflare.com
echo  - Customer Agent (Settings -> URL):  wss://XXXX.trycloudflare.com
echo ---------------------------------------------------------------
echo.
cloudflared.exe tunnel --url http://127.0.0.1:8000
pause
