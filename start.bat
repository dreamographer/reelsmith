@echo off
rem Windows: double-click to start Reelsmith.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 start.py %*) || (python start.py %*)
pause
