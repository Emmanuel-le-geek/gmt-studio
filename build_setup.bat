@echo off
chcp 65001 >nul
setlocal EnableExtensions

cd /d "%~dp0"

echo ============================================================
echo   GMT STUDIO - Creation de l'installeur Windows (Inno Setup)
echo ============================================================
echo.

if not exist "dist\GMT_Studio.exe" (
    echo [ERREUR] dist\GMT_Studio.exe est introuvable.
    echo Executez d'abord build.bat pour generer dist\GMT_Studio.exe.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

if not exist "installer.iss" (
    echo [ERREUR] installer.iss est introuvable dans %cd%.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

set "ISCC_EXE="
call :find_iscc
if defined ISCC_EXE goto :compile_setup

echo [INFO] Inno Setup (ISCC.exe) introuvable sur ce PC.
where winget >nul 2>&1
if errorlevel 1 goto :missing_inno

echo [INFO] Tentative d'installation automatique via winget (JRSoftware.InnoSetup)...
winget install --id JRSoftware.InnoSetup -e --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto :missing_inno

call :find_iscc
if defined ISCC_EXE goto :compile_setup

:missing_inno
echo.
echo [ERREUR] Impossible de localiser ou d'installer Inno Setup 6.
echo Installez-le manuellement avec : winget install JRSoftware.InnoSetup
echo Ou telechargez-le directement : https://jrsoftware.org/isdl.php
if /I not "%~1"=="--no-pause" pause
exit /b 1

:compile_setup
echo [INFO] Compilateur Inno Setup detecte : "%ISCC_EXE%"
if not exist "output" mkdir "output"

echo [INFO] Compilation de installer.iss...
"%ISCC_EXE%" "installer.iss"
if errorlevel 1 (
    echo.
    echo [ERREUR] La compilation Inno Setup a echoue.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

if not exist "output\Setup_GMT_Studio.exe" (
    echo [ERREUR] output\Setup_GMT_Studio.exe est introuvable apres compilation.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

echo.
echo ============================================================
echo   SUCCES : output\Setup_GMT_Studio.exe genere avec succes !
echo ============================================================
if /I not "%~1"=="--no-pause" pause
exit /b 0

:find_iscc
for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC_EXE set "ISCC_EXE=%%I"
if defined ISCC_EXE goto :eof
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC_EXE goto :eof
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if defined ISCC_EXE goto :eof
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%ProgramFiles%\Inno Setup 6\ISCC.exe"
goto :eof
