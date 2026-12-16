@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PYTHON_CMD="
where python >nul 2>&1 && (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PYTHON_CMD=python"
)
if "%PYTHON_CMD%"=="" (
    where py >nul 2>&1 && (
        py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PYTHON_CMD=py -3"
    )
)
if "%PYTHON_CMD%"=="" (
    echo [HATA] Python 3.11+ bulunamadi. Lutfen Python 3.11 veya ustunu kurun.
    pause
    exit /b 1
)

echo Bagimliliklar kontrol ediliyor (%PYTHON_CMD%)...
%PYTHON_CMD% -m pip install -r requirements.txt
if errorlevel 1 (
    echo [HATA] Bagimlilik kurulumu basarisiz oldu.
    pause
    exit /b 1
)

echo PlanarGraf V5 sunucusu baslatiliyor...
%PYTHON_CMD% sunucu.py
pause
