@echo off
cd /d "%~dp0backend"
where python >nul 2>nul && (python app.py & goto :end)
where py >nul 2>nul && (py app.py & goto :end)
echo Python was not found. Please install Python and try again.
:end
pause
