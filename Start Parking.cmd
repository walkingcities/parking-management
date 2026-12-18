@echo off
setlocal
cd /d "%~dp0"
echo Walking Cities Parking
echo Start Docker Desktop and keep this window private.
docker compose version >nul 2>&1 || goto :nodocker
docker info >nul 2>&1 || goto :nodocker
echo The first launch downloads the application's components.
docker compose up --build -d --wait || goto :failed
docker compose exec -T --user 10001 parking python manage.py show_setup || goto :failed
powershell.exe -NoProfile -Command "$address = docker compose port parking 8000; if ($address -match '^127[.]0[.]0[.]1:([0-9]+)$') { Start-Process ('http://localhost:' + $Matches[1] + '/') } else { exit 1 }" || goto :failed
echo The app keeps running in Docker when you close this window.
pause
exit /b 0
:nodocker
echo Open Docker Desktop and wait until its engine is running. Try again.
pause
exit /b 1
:failed
echo Could not finish setup. Read the error above and see docs\hosting.md.
pause
exit /b 1
