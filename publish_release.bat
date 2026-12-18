@echo off
chcp 65001 >nul
setlocal EnableExtensions

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0publish_release.ps1" %*
exit /b %ERRORLEVEL%
