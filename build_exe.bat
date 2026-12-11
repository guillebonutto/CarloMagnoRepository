@echo off
setlocal
cd /d "%~dp0"

echo Compilando la aplicacion de escritorio desde native_cpp\main.cpp...
call build_pos.bat
if errorlevel 1 exit /b 1

copy /Y "dist\CarloMagnoPOS_Native.exe" "dist\CarloMagnoGerencial.exe" >nul
if errorlevel 1 (
    echo ERROR: no se pudo generar dist\CarloMagnoGerencial.exe.
    exit /b 1
)

echo Listo: dist\CarloMagnoGerencial.exe
endlocal
