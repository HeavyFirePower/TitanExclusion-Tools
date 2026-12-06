@echo off
setlocal
where pyw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pyw.exe -3 "%~dp0texture_auditor.pyw"
    exit /b
)
where pythonw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pythonw.exe "%~dp0texture_auditor.pyw"
    exit /b
)
echo Install Python 3.10+ with Tcl/Tk and the Windows launcher, then run this file again.
pause
exit /b 1
