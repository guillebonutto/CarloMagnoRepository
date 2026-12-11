@echo off
setlocal
cd /d "%~dp0"

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

if "%POS_URL%"=="" (
    set "URL=http://127.0.0.1:8000/pos/"
    echo Iniciando servidor del POS en http://127.0.0.1:8000/ ...
    start "CarloMagnoPOS-Server" /MIN "%PY%" manage.py runserver 127.0.0.1:8000 --noreload
    timeout /t 4 >nul
) else (
    set "URL=%POS_URL%"
)

where msedge >nul 2>&1
if not errorlevel 1 goto usar_edge
where chrome >nul 2>&1
if not errorlevel 1 goto usar_chrome

start "" "%URL%"
goto fin

:usar_edge
start "" msedge --app="%URL%"
goto fin

:usar_chrome
start "" chrome --app="%URL%"

:fin
echo POS abierto en %URL%
endlocal
