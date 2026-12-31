@echo off
title FST AUTO TOOL
echo Starten van FST AUTO TOOL...
python main.py
if errorlevel 1 (
    echo.
    echo Fout bij starten. Controleer of Python is geinstalleerd en of je in de juiste map bent.
    echo Installeer eerst: pip install -r requirements.txt
    pause
)
