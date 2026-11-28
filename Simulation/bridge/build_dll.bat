@echo off
rem build_dll.bat -- build sim_trace.dll with MinGW gcc.
rem Compiles the Simulation layer (Sim_Entry.c, Trace.c) together with the
rem original Math.c / Physics.c from the Engine folder. No generated copies.
setlocal
cd /d "%~dp0"

where gcc >nul 2>nul
if errorlevel 1 goto nogcc

gcc -O2 -std=gnu17 -fno-builtin -Wno-implicit-function-declaration -shared ^
    -o sim_trace.dll ^
    Sim_Entry.c Trace.c ..\..\Math.c ..\..\Physics.c ^
    -I..\..

if errorlevel 1 goto failed

echo [build] sim_trace.dll ok
exit /b 0

:nogcc
echo [build] gcc not found in PATH
exit /b 1

:failed
echo [build] FAILED
exit /b 1
