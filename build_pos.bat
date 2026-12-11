@echo off
setlocal
cd /d "%~dp0"

set "GPP="
for /f "delims=" %%i in ('where /r "%LOCALAPPDATA%\Microsoft\WinGet\Packages" g++.exe 2^>nul') do (
    echo %%i | findstr /i "WinLibs.POSIX.UCRT" >nul
    if not errorlevel 1 (
        set "GPP=%%i"
        goto compilador
    )
)
if exist "C:\mingw64\bin\g++.exe" set "GPP=C:\mingw64\bin\g++.exe"
if exist "C:\msys64\mingw64\bin\g++.exe" set "GPP=C:\msys64\mingw64\bin\g++.exe"

:compilador
if "%GPP%"=="" (
    echo ERROR: no se encontro g++ de MinGW-w64 UCRT.
    echo Instalalo con: winget install BrechtSanders.WinLibs.POSIX.UCRT
    pause
    exit /b 1
)

echo Compilando POS nativo con %GPP% ...
"%GPP%" -std=c++17 -O2 -s -municode -mwindows -static -static-libgcc -static-libstdc++ ^
    native_cpp\main.cpp native_cpp\sqlite3.o -lcomctl32 -lcomdlg32 -lwinhttp -lole32 -lgdiplus ^
    -o dist\CarloMagnoPOS_Native.exe

if errorlevel 1 (
    echo Error de compilacion.
    pause
    exit /b 1
)

if not exist "dist\ui_assets" mkdir "dist\ui_assets"
xcopy /Y /I /Q "native_cpp\assets\*" "dist\ui_assets\" >nul
if errorlevel 1 (
    echo ERROR: no se pudieron copiar los recursos originales de la interfaz.
    exit /b 1
)

echo Listo: dist\CarloMagnoPOS_Native.exe
echo Verificacion: dist\CarloMagnoPOS_Native.exe --check
endlocal
