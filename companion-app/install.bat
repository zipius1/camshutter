@echo off
echo ============================================
echo   CamShutter Companion App - Installer
echo ============================================
echo.

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.10+ from python.org
    echo         Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)

echo [1/2] Installing dependencies...
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

echo.
echo [2/2] Installation complete!
echo.
echo To run the app:
echo   - Double-click "run.bat"
echo   - Or run: python camshutter.py
echo.
pause
