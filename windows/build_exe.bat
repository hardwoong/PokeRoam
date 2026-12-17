@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-build.txt
".venv\Scripts\python.exe" make_ico.py

".venv\Scripts\pyinstaller.exe" ^
    --noconfirm ^
    --onefile ^
    --windowed ^
    --name PokeRoam ^
    --icon PokeRoam.ico ^
    --add-data "..\Sources\PokeRoam\Resources\pokemon_catalog.json;." ^
    --add-data "..\Sources\PokeRoam\Resources\version.json;." ^
    --add-data "pokeroam\gimmighoul_coin.png;." ^
    main.py

echo.
echo Built standalone Windows executable: "%~dp0dist\PokeRoam.exe"
pause
