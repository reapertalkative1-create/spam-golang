@echo off
setlocal
where py >nul 2>nul
if not errorlevel 1 (
    py -3 "%~dp0launcher.py" %1
) else (
    python "%~dp0launcher.py" %1
)
set "DEVYN_RESULT=%ERRORLEVEL%"
if not "%DEVYN_RESULT%"=="0" echo Loi %DEVYN_RESULT%. Can Python 3.12 64-bit va PostgreSQL da cai dat.
pause
exit /b %DEVYN_RESULT%
