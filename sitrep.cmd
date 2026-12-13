@echo off
rem Start SITREP on Windows, from wherever this file is, and open it.
rem
rem Two Pythons, in the order that needs the least of the machine: the one
rem bundled in a portable SITREP (python\ beside this file: nothing to
rem install at all), then the machine's own, found by the py launcher, or
rem by "python" when there is none. SITREP needs only Python's standard
rem library, 3.11 or newer, so there is nothing else to install.
rem
rem --open puts SITREP in this machine's browser once it is serving, so a
rem double-click ends in a window and not in a console saying where to go;
rem with SITREP already running it opens that one. Anything else on the
rem command line goes through as it is.
setlocal
title SITREP
cd /d "%~dp0"
if exist "python\python.exe" (
    "python\python.exe" sitrep.py --open %*
) else (
    rem Not "py && ... || python": a SITREP that stopped with an error
    rem would then be started a second time, by the other Python.
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 sitrep.py --open %*
    ) else (
        python sitrep.py --open %*
    )
)
rem A double-clicked window closes the instant the program ends, taking the
rem error with it, so when SITREP stops with one, the window stays until a
rem key is pressed and the message above it can be read, or photographed.
if errorlevel 1 (
    echo.
    echo   SITREP stopped with an error. The message above says why.
    echo   If it says Python is not recognized, or is too old, or names a
    echo   module it cannot find, open PowerShell in this folder and run
    echo       powershell -ExecutionPolicy Bypass -File install.ps1
    echo   then double-click this again.
    echo.
    pause
)
endlocal
