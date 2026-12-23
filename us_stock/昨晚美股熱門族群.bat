@echo off
rem Double-click to show last night's US hot themes and the related Taiwan stocks.
rem Runs morning_us_hot.py: Python standard library only, prices from Yahoo Finance, no database needed.
rem Which Python to use: STOCK_PYTHON in .env, otherwise python or py from PATH.
setlocal
cd /d "%~dp0"
call "%~dp0..\load_env.bat"
"%STOCK_PYTHON%" morning_us_hot.py %*
echo.
pause
