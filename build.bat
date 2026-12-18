@echo off
chcp 65001 >nul
setlocal EnableExtensions

cd /d "%~dp0"

echo ============================================================
echo   GMT STUDIO - Compilation en executable autonome (.exe)
echo ============================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Python est introuvable dans le PATH Windows.
    echo Installez Python 3.11+ puis relancez ce script.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

echo [1/5] Verification et installation des dependances...
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERREUR] Echec de l'installation des dependances.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

echo.
echo [2/5] Preparation des assets et nettoyage des anciens builds...
python -c "from core.photo_frame_renderer import ensure_default_frame; ensure_default_frame()"
if errorlevel 1 (
    echo [ERREUR] Echec de la generation du cadre par defaut dans assets\cadres.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "GMT_Studio.spec" del /f /q "GMT_Studio.spec"

echo.
echo [3/5] Execution de PyInstaller (--onefile --windowed)...
python -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --noupx ^
    --onefile ^
    --windowed ^
    --name "GMT_Studio" ^
    --icon "assets\gmt_studio.ico" ^
    --add-data "assets;assets" ^
    --add-data "assets\cadres;assets\cadres" ^
    --hidden-import "PIL.WebPImagePlugin" ^
    --hidden-import "PIL._webp" ^
    --hidden-import "PIL.AvifImagePlugin" ^
    --hidden-import "cv2" ^
    --hidden-import "numpy" ^
    --hidden-import "PyQt6.QtWebEngineWidgets" ^
    --hidden-import "PyQt6.QtWebEngineCore" ^
    --hidden-import "PyQt6.QtWebChannel" ^
    --hidden-import "PyQt6.QtNetwork" ^
    --collect-submodules "ui" ^
    --collect-submodules "core" ^
    main.py

if errorlevel 1 (
    echo.
    echo [ERREUR] La compilation PyInstaller a echoue.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

echo.
echo [4/5] Verification de l'executable...
if exist "dist\GMT_Studio.exe" (
    echo ============================================================
    echo   SUCCES : dist\GMT_Studio.exe genere avec succes !
    echo ============================================================
) else (
    echo [ERREUR] dist\GMT_Studio.exe est introuvable apres compilation.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

echo.
echo [5/5] Compilation de l'installeur Windows (Inno Setup)...
call "%~dp0build_setup.bat" --no-pause
if errorlevel 1 (
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

if /I not "%~1"=="--no-pause" pause
exit /b 0
