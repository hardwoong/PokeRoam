@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto failed
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-build.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" make_ico.py
if errorlevel 1 goto failed

".venv\Scripts\pyinstaller.exe" ^
    --noconfirm ^
    --onefile ^
    --windowed ^
    --name PokeRoam ^
    --icon PokeRoam.ico ^
    --add-data "..\Sources\PokeRoam\Resources\pokemon_catalog.json;." ^
    --add-data "..\Sources\PokeRoam\Resources\version.json;." ^
    --add-data "..\Sources\PokeRoam\Resources\pokedex_text.json;." ^
    --add-data "pokeroam\gimmighoul_coin.png;." ^
    --add-data "pokeroam\pond.png;." ^
    --add-data "..\Sources\PokeRoam\Resources\guide;guide" ^
    --add-data "..\Sources\PokeRoam\Resources\forms;forms" ^
    main.py
if errorlevel 1 goto failed
if not exist "dist\PokeRoam.exe" goto failed

echo.
echo Built standalone Windows executable: "%~dp0dist\PokeRoam.exe"
pause
exit /b 0

:failed
echo [ERROR] Windows build failed. See the message above.
pause
exit /b 1
