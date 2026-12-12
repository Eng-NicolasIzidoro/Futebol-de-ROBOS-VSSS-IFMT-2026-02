@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Instalando as bibliotecas do programa (precisa de internet)...
where py >nul 2>nul && (py -3 -m pip install -r requirements.txt) || (python -m pip install -r requirements.txt)
echo.
echo Pronto. Agora abra o ABRIR_PROGRAMA.bat
pause
