@echo off
setlocal
set "MUV_VOICE_LANG=en"
call "%~dp0start_voice_gui.cmd" %*
exit /b %errorlevel%
