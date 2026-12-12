@echo off
chcp 65001 >nul
cd /d "%~dp0"
git add -A
git commit -m "Salvo em %date% %time%"
git pull --rebase
git push
echo.
echo Salvo no GitHub.
pause
