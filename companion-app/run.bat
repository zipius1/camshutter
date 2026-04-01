@echo off
title CamShutter Controller
python camshutter.py
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] CamShutter failed to start.
    echo Make sure you ran install.bat first.
    pause
)
