@echo off
chcp 65001 >nul
echo ========================================
echo   SuperVideo - Build Script
echo ========================================
echo.

echo [0/5] Verifying build environment...
.venv\Scripts\python.exe scripts\verify_build.py
if %errorlevel% neq 0 (
    echo ERROR: Build environment verification failed
    pause
    exit /b 1
)
echo.

echo [1/5] Generating icons...
.venv\Scripts\python.exe scripts\make_icons.py
if %errorlevel% neq 0 (
    echo ERROR: Icon generation failed
    pause
    exit /b 1
)
echo.

echo [2/5] Generating wizard bitmaps...
.venv\Scripts\python.exe scripts\make_wizard_bitmaps.py
if %errorlevel% neq 0 (
    echo ERROR: Wizard bitmap generation failed
    pause
    exit /b 1
)
echo.

echo [3/5] Building lightweight shell with PyInstaller...
echo This may take 5-10 minutes...
.venv\Scripts\pyinstaller SuperVideo.spec --noconfirm --clean
if %errorlevel% neq 0 (
    echo ERROR: PyInstaller build failed
    pause
    exit /b 1
)
echo.

echo [4/5] Verifying lightweight package...
.venv\Scripts\python.exe scripts\verify_package.py dist\SuperVideo
if %errorlevel% neq 0 (
    echo ERROR: Packaged application verification failed
    pause
    exit /b 1
)
echo.

echo [5/5] Creating lightweight installer with Inno Setup...
set "ISCC="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
)
if not defined ISCC (
    echo ERROR: Inno Setup 6 compiler ISCC.exe not found
    echo Install it from https://jrsoftware.org/isdl.php and run build.bat again.
    pause
    exit /b 1
)
echo Using: %ISCC%
"%ISCC%" installer.iss
if %errorlevel% neq 0 (
    echo ERROR: Inno Setup compilation failed
    pause
    exit /b 1
)
echo.

echo Installer build complete.
echo.

echo Build complete!
echo.
echo Installer created: dist\SuperVideo_Setup_v1.0.2.exe
echo.
pause
