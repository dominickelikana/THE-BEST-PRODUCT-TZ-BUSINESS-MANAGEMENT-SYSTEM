@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=python"
%PYTHON% --version
if errorlevel 1 (
  echo Python is not on PATH. Install Python 3.11 or newer with Tcl/Tk, then retry.
  exit /b 1
)
%PYTHON% -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
%PYTHON% -m PyInstaller --noconfirm --clean --distpath outputs --workpath work\pyinstaller TBP-BMS.spec
if errorlevel 1 exit /b 1
echo.
echo Build complete: %~dp0outputs\TBP-BMS.exe
endlocal
