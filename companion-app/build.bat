@echo off
echo ============================================
echo  CamShutter - Building .exe
echo ============================================
echo.

:: Check if PyInstaller is installed
pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller
)

echo Building CamShutter.exe...
pyinstaller --onefile --windowed --name CamShutter --icon=NUL --add-data "camshutter_cli.py;." camshutter.py

echo.
if exist "dist\CamShutter.exe" (
    echo Build successful!
    echo Output: dist\CamShutter.exe
    echo.
    echo You can now copy CamShutter.exe anywhere and run it.
) else (
    echo Build failed. Check the output above for errors.
)
pause
