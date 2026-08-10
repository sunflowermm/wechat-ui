@echo off
REM 从 wechat-ui 插件目录启动可见子服窗口
REM 双击本文件，或: scripts\start-visible.bat
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-visible.ps1"
if errorlevel 1 pause
endlocal
