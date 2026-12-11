@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Mengecek Python...
where python >nul 2>nul
if %errorlevel%==0 (
    set PY_CMD=python
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        set PY_CMD=py
    ) else (
        echo Python tidak ditemukan di PATH. Install Python 3.10+ terlebih dahulu.
        pause
        exit /b 1
    )
)

echo [2/3] Menjalankan pipeline akuisisi & analisis sentimen (1 batch)...
%PY_CMD% src\pipeline\run_pipeline.py --mode once
if %errorlevel% neq 0 (
    echo Pipeline gagal. Pastikan library sudah terpasang: %PY_CMD% -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo [3/3] Membuka Dashboard Streamlit...
%PY_CMD% -m streamlit run dashboard\app.py
pause
