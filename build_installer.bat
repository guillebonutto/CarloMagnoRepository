@echo off
echo [1/2] Generando ejecutable CarloMagnoGerencial.exe...
call build_exe.bat

echo [2/2] Compilando instalador con Inno Setup...
set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if not exist %ISCC% (
    echo ERROR: No se encontro Inno Setup 6. Descargalo gratis desde https://jrsoftware.org/isdl.php
    pause
    exit /b 1
)

%ISCC% installer.iss
echo Listo! El instalador esta en installer_output\CarloMagnoGerencial_Setup.exe
pause
