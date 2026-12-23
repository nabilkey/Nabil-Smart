@echo off
title Neba Remote Control Server
cd /d "%~dp0"
echo Starting Neba Remote Control Server...
echo Open http://127.0.0.1:8000 in your browser.
python server.py
pause
