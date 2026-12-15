@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHON="
set "PYW="

rem 1. Explicit override: set MUV_VOICE_PYTHON to python.exe or pythonw.exe.
if defined MUV_VOICE_PYTHON call :try_python "%MUV_VOICE_PYTHON%"
if defined PYTHON goto :launch

rem 2. Optional portable runtime shipped beside this launcher.
call :try_python "%~dp0runtime\python\python.exe"
if defined PYTHON goto :launch

rem 3. Windows Python launcher, which does not depend on the install directory.
where py >nul 2>nul
if errorlevel 1 goto :try_path
py -3.12 -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto :launch_py312
py -3 -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto :launch_py3

:try_path
where python >nul 2>nul
if errorlevel 1 goto :try_folders
python -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 goto :try_folders
where pythonw >nul 2>nul
if errorlevel 1 goto :launch_path_console
start "" pythonw -m muv_voice.gui
exit /b 0

:launch_path_console
python -m muv_voice.gui
exit /b %errorlevel%

:launch_py312
where pyw >nul 2>nul
if errorlevel 1 goto :launch_py312_console
start "" pyw -3.12 -m muv_voice.gui
exit /b 0

:launch_py312_console
py -3.12 -m muv_voice.gui
exit /b %errorlevel%

:launch_py3
where pyw >nul 2>nul
if errorlevel 1 goto :launch_py3_console
start "" pyw -3 -m muv_voice.gui
exit /b 0

:launch_py3_console
py -3 -m muv_voice.gui
exit /b %errorlevel%

:try_folders
if not defined LOCALAPPDATA goto :try_programfiles
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if not defined PYTHON call :try_python "%%~fD\python.exe"
if defined PYTHON goto :launch

:try_programfiles
if not defined ProgramFiles goto :not_found
for /d %%D in ("%ProgramFiles%\Python3*") do if not defined PYTHON call :try_python "%%~fD\python.exe"
if defined PYTHON goto :launch

:not_found
echo Python 3.10 or newer with tkinter was not found.
echo Set MUV_VOICE_PYTHON to a python executable, or place a portable runtime at runtime\python\python.exe.
pause
exit /b 1

:try_python
set "CANDIDATE=%~1"
if not exist "%CANDIDATE%" exit /b 1
"%CANDIDATE%" -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 exit /b 1
set "PYTHON=%CANDIDATE%"
exit /b 0

:launch
for %%P in ("%PYTHON%") do set "PYW=%%~dpPpythonw.exe"
if not exist "%PYW%" goto :launch_console
start "" "%PYW%" -m muv_voice.gui
exit /b 0

:launch_console
"%PYTHON%" -m muv_voice.gui
exit /b %errorlevel%
