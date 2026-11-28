@echo off
setlocal
cd /d "%~dp0"
title CampusHub Launcher

rem ---------- Python / virtual environment ----------
set "PYCMD="
where py >nul 2>nul && set "PYCMD=py"
if not defined PYCMD where python >nul 2>nul && set "PYCMD=python"

if not exist ".venv\Scripts\python.exe" goto make_venv
".venv\Scripts\python.exe" -c "import sys" >nul 2>nul
if not errorlevel 1 goto have_venv
echo The existing .venv was made on another PC and cannot run here. Rebuilding it...
rmdir /s /q ".venv"

:make_venv
if not defined PYCMD goto no_python
echo Creating the project environment (first run only)...
%PYCMD% -m venv .venv
if errorlevel 1 goto error

:have_venv
echo Checking required packages...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto error

if not exist ".env" echo [WARNING] .env not found. Copy .env.example to .env to enable email OTP and admin login.

rem ---------- Start Flask server ----------
echo Starting CampusHub Flask server...
start "CampusHub Server" cmd /k ".venv\Scripts\python.exe app.py"
timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:5000"

rem ---------- Locate ngrok ----------
set "NGROK_EXE="
if exist ".env" for /f "usebackq tokens=1,* delims==" %%A in (`findstr /b /i "NGROK_PATH=" ".env"`) do set "NGROK_EXE=%%B"
if defined NGROK_EXE if not exist "%NGROK_EXE%" set "NGROK_EXE="
if defined NGROK_EXE goto start_ngrok
where ngrok >nul 2>nul && set "NGROK_EXE=ngrok"
if defined NGROK_EXE goto start_ngrok
for %%P in ("%~dp0ngrok.exe" "%LOCALAPPDATA%\ngrok\ngrok.exe" "%LOCALAPPDATA%\Microsoft\WindowsApps\ngrok.exe" "%USERPROFILE%\ngrok.exe" "%USERPROFILE%\Downloads\ngrok.exe" "%USERPROFILE%\Desktop\ngrok.exe" "C:\ngrok\ngrok.exe") do if not defined NGROK_EXE if exist %%P set "NGROK_EXE=%%~P"
if defined NGROK_EXE goto start_ngrok

echo.
echo ngrok was not found, so only the local site is running: http://127.0.0.1:5000
echo For a public link, install ngrok or set NGROK_PATH=full\path\to\ngrok.exe in the .env file.
goto done

:start_ngrok
echo Starting ngrok public connection using: %NGROK_EXE%
start "CampusHub Ngrok" cmd /k ""%NGROK_EXE%" http 5000"
echo.
echo Check the ngrok window for your public HTTPS link.
goto done

:no_python
echo Python was not found. Install Python 3 from https://www.python.org/downloads/ and tick "Add Python to PATH".
pause
exit /b 1

:error
echo.
echo Setup failed. Check the error above and make sure you are online.
pause
exit /b 1

:done
echo.
echo CampusHub is running. Close the Server and Ngrok windows to stop it.
pause
exit /b 0
