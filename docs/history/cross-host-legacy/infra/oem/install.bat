@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File C:\OEM\provision.ps1
exit /b %ERRORLEVEL%
