@echo off
rem run_trace_gui.bat -- double-click to open the Run button window.
rem Uses the system Python (has a working Tcl/Tk); pythonw keeps the console hidden.
setlocal
cd /d "%~dp0"

set "PYW=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
if exist "%PYW%" goto launch
set "PYW=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PYW%" goto launch

rem fall back: whatever python is on PATH (may lack Tcl, then the CLI still works)
python run_trace_gui.py
goto end

:launch
start "" "%PYW%" run_trace_gui.py

:end
exit /b 0
