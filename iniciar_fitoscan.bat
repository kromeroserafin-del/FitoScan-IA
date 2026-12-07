@echo off
setlocal
chcp 65001 >nul
title FitoScan - Servidor (NO CERRAR ESTA VENTANA)
set "ROOT=%~dp0"
set "FRONTEND=%ROOT%frontend"
set "BACKEND=%ROOT%backend"
set "FRONTEND_PORT="

echo ============================================================
echo   FitoScan - iniciando servidor
echo ============================================================
echo.

rem --- 0. Comprobar las rutas reales del proyecto ---
if not exist "%FRONTEND%\" (
    echo [ERROR] No se encontro la carpeta frontend: "%FRONTEND%"
    pause
    exit /b 1
)
if not exist "%FRONTEND%\index.html" (
    echo [ERROR] No se encontro "%FRONTEND%\index.html"
    pause
    exit /b 1
)
if not exist "%FRONTEND%\server.py" (
    echo [ERROR] No se encontro "%FRONTEND%\server.py"
    pause
    exit /b 1
)
if not exist "%BACKEND%\" (
    echo [ERROR] No se encontro la carpeta backend: "%BACKEND%"
    pause
    exit /b 1
)
cd /d "%BACKEND%" || (
    echo [ERROR] No se pudo acceder a "%BACKEND%"
    pause
    exit /b 1
)

rem --- 1. Entorno virtual de Python ---
if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual de Python...
    py -m venv .venv 2>nul || python -m venv .venv
)
set "PY=%BACKEND%\.venv\Scripts\python.exe"
if defined FITOSCAN_PYTHON set "PY=%FITOSCAN_PYTHON%"
if not defined FITOSCAN_PYTHON if exist "%BACKEND%\.venv-unet\Scripts\python.exe" if exist "%BACKEND%\app\services\models\segmentation_metadata.json" if exist "%BACKEND%\app\services\models\disease_segmentation.keras" (
    "%BACKEND%\.venv-unet\Scripts\python.exe" -c "import importlib.util; assert importlib.util.find_spec('tensorflow')" >nul 2>nul
    if not errorlevel 1 set "PY=%BACKEND%\.venv-unet\Scripts\python.exe"
)
if not exist "%PY%" (
    echo [ERROR] No se encontro Python. Instala Python desde https://www.python.org/downloads/
    pause
    exit /b 1
)

rem --- 2. Dependencias (solo se instalan si faltan) ---
"%PY%" -c "import fastapi, uvicorn, sqlalchemy, httpx, pydantic_settings, jose, passlib, multipart, cv2, PIL, email_validator" 2>nul
if errorlevel 1 (
    echo Instalando dependencias, espera unos minutos...
    "%PY%" -m pip install --upgrade pip
    if errorlevel 1 (
        echo [ERROR] No se pudo actualizar pip en el entorno virtual.
        pause
        exit /b 1
    )
    "%PY%" -m pip install fastapi "uvicorn[standard]" sqlalchemy pydantic pydantic-settings "python-jose[cryptography]" passlib "bcrypt==4.0.1" python-multipart opencv-python-headless numpy Pillow httpx python-dotenv email-validator
    if errorlevel 1 (
        echo [ERROR] No se pudieron instalar las dependencias del backend.
        pause
        exit /b 1
    )
    "%PY%" -c "import fastapi, uvicorn, sqlalchemy, httpx, pydantic_settings, jose, passlib, multipart, cv2, PIL, email_validator" >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Faltan dependencias incluso despues de instalarlas.
        pause
        exit /b 1
    )
)

if exist "%BACKEND%\app\services\models\disease_segmentation.onnx" (
    "%PY%" -c "import onnxruntime" >nul 2>nul
    if errorlevel 1 (
        "%PY%" -c "import sys; sys.exit(sys.version_info[:2] not in ((3, 11), (3, 12)))"
        if not errorlevel 1 (
            "%PY%" -m pip --version >nul 2>nul
            if errorlevel 1 "%PY%" -m ensurepip
            "%PY%" -m pip install onnxruntime==1.20.1
        )
        "%PY%" -c "import onnxruntime" >nul 2>nul
        if errorlevel 1 echo [AVISO] U-Net necesita ONNX Runtime. Usa Python 3.11 o 3.12 y backend\requirements.txt.
    )
)

rem --- 3. Aviso si falta la clave de la IA ---
if not exist ".env" (
    if not exist ".env.example" (
        echo [ERROR] No se encontro backend\.env.example para configurar el backend.
        pause
        exit /b 1
    )
    copy ".env.example" ".env" >nul
    if errorlevel 1 (
        echo [ERROR] No se pudo crear backend\.env desde .env.example.
        pause
        exit /b 1
    )
)
findstr /R /C:"^AI_API_KEY=..*" ".env" >nul
if errorlevel 1 (
    echo.
    echo  [AVISO] El chatbot aun NO tiene clave de IA.
    echo          1. Entra a https://aistudio.google.com/apikey y crea una clave gratis
    echo          2. Abre backend\.env y pegala en la linea AI_API_KEY=
    echo          3. Cierra esta ventana y vuelve a ejecutar iniciar_fitoscan.bat
    echo.
)

rem --- 4. Reutilizar el frontend de esta instalacion antes de buscar un puerto libre ---
for /f "delims=" %%P in ('call "%PY%" "%FRONTEND%\server.py" --find-running') do set "FRONTEND_PORT=%%P"
for /L %%P in (5501,1,5599) do (
    if not defined FRONTEND_PORT (
        "%PY%" -c "import socket; s6=socket.socket(socket.AF_INET6,socket.SOCK_STREAM); s6.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1); s6.bind(('::1', %%P)); s4=socket.socket(socket.AF_INET,socket.SOCK_STREAM); s4.bind(('127.0.0.1', %%P)); s6.close(); s4.close()" >nul 2>nul
        if not errorlevel 1 (
            start "FitoScan - Frontend" /min "%PY%" "%FRONTEND%\server.py" --port %%P
            for /L %%R in (1,1,5) do (
                timeout /t 1 /nobreak >nul
                "%PY%" -c "from urllib.request import urlopen; r=urlopen('http://localhost:%%P/index.html', timeout=2); assert r.status == 200 and b'FitoScan' in r.read(4096)" >nul 2>nul
                if not errorlevel 1 set "FRONTEND_PORT=%%P"
            )
        )
    )
)
if not defined FRONTEND_PORT (
    echo [ERROR] No se pudo iniciar el frontend en los puertos 5501 a 5599.
    echo No se detuvo ningun proceso existente.
    pause
    exit /b 1
)
start "" "http://localhost:%FRONTEND_PORT%/index.html"

echo.
echo  Pagina web:  http://localhost:%FRONTEND_PORT%/index.html
echo  Registrate desde la pagina o usa tu cuenta existente.
echo  API:         http://localhost:8000/docs
echo.
echo  Deja abierta esta ventana si aqui se inicia el backend.
echo ============================================================
"%PY%" -c "from urllib.request import urlopen; import json; d=json.load(urlopen('http://127.0.0.1:8000/openapi.json', timeout=2)); assert d.get('info', {}).get('title') == 'FitoScan API'" >nul 2>nul
if not errorlevel 1 (
    echo Backend FitoScan ya activo en el puerto 8000; se reutilizara.
    exit /b 0
)
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
pause
