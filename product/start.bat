@echo off
rem ============================================================================
rem  LIVEFLOW Quant Studio - one-click launcher (Windows)
rem  Usage: double-click start.bat, or run: start.bat [--port 8787] [--no-open]
rem  What it does:
rem    1) locate Python 3.10+ (PRODUCT_PYTHON env -> py -3 -> python -> python3)
rem    2) start the local stdlib server (port auto +1 if 8787 is busy)
rem    3) open the browser automatically (--open is passed to app\server.py)
rem  Dependencies: Python standard library only.
rem    Optional: ffmpeg (video decompose), Pillow+numpy (auto frame metrics).
rem ============================================================================
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul 2>nul

set "PYCMD="
set "PYARGS="

rem 1) PRODUCT_PYTHON env has the highest priority (can point to bundled/conda python)
if defined PRODUCT_PYTHON (
    if exist "%PRODUCT_PYTHON%" (
        set "PYCMD=%PRODUCT_PYTHON%"
        goto :check
    )
    echo [LIVEFLOW] WARNING: PRODUCT_PYTHON=%PRODUCT_PYTHON% not found, auto-detect instead.
)

rem 2) Windows Python launcher (py -3 - usually the newest 3.x)
where py >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=py"
    set "PYARGS=-3"
    goto :check
)

rem 3) python / python3 from PATH
where python >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=python"
    goto :check
)
where python3 >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=python3"
    goto :check
)

echo.
echo [LIVEFLOW] Python not found. Please install Python 3.10+ and add it to PATH,
echo             or set the PRODUCT_PYTHON environment variable to python.exe.
echo.
pause
exit /b 1

:check
"%PYCMD%" %PYARGS% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
    echo.
    echo [LIVEFLOW] Python is too old. The bundled skill requires Python 3.10+.
    "%PYCMD%" %PYARGS% --version
    echo             Set PRODUCT_PYTHON to another Python 3.10+ interpreter if available.
    echo.
    pause
    exit /b 1
)

echo [LIVEFLOW] Python: %PYCMD% %PYARGS%
echo [LIVEFLOW] Starting server (port auto +1 if busy, Ctrl+C to stop) ...
echo.

"%PYCMD%" %PYARGS% app\server.py --open %*
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" (
    echo.
    echo [LIVEFLOW] Server exited with code %EXITCODE%. Please check the log above.
    pause
)
endlocal & exit /b %EXITCODE%
