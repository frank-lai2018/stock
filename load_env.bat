@echo off
rem Load .env (next to this file) into environment variables for the BAT files that call this one.
rem Variables that already exist win, same as stock_paths.py.
rem findstr drops the comment lines first: when cmd reads the file directly, a Chinese comment
rem can swallow the setting on the next line. chcp 65001 keeps Chinese folder names intact.
rem Keep every BAT that calls this ASCII only: after chcp 65001 cmd breaks lines with Chinese.
chcp 65001 >nul
for /f "usebackq tokens=1,* delims== " %%A in (`findstr /r /b /c:"[A-Z][A-Z0-9_]* *=" "%~dp0.env" 2^>nul`) do if not defined %%A set "%%A=%%~B"
if defined STOCK_PYTHON exit /b 0
rem "python" can be the Microsoft Store shortcut, which exists but does not run.
set "STOCK_PYTHON=python"
python -c "" >nul 2>nul || set "STOCK_PYTHON=py"
exit /b 0
