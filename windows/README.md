# PokeRoam for Windows

macOS용 `PokeRoam`과 동일한 기능·도감(1~9세대 984종·본가 진화 레벨)·모으령의 코인 상점·`state.json` 세이브 포맷을 지원하는 **Windows 네이티브(PySide6 + Win32)** 버전입니다.

## 바로 실행하기
요구 사항: Windows 10/11, Python 3.10+

`run_win.bat`을 더블 클릭하면 최초 1회 `.venv` 생성 + `PySide6` 설치 후 콘솔 창 없이 시스템 트레이에서 바로 실행됩니다.

터미널(PowerShell)에서 직접 실행하려면:
```powershell
cd windows
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## 단독 실행 파일(`PokeRoam.exe`) 빌드하기
```powershell
cd windows
.\build_exe.bat
```
빌드가 끝나면 `windows\dist\PokeRoam.exe` 하나만 원하는 폴더에 두고 Python 없이 실행할 수 있습니다.

## 주요 기능
- **바탕화면 레이어 전용 (`HWND_BOTTOM`):** 브라우저·클로드·VS Code 등 모든 앱 창 아래, 배경화면 위에서만 돌아다닙니다. *(설정에서 '항상 위' 전환 가능)*
- **동적 클릭 통과 + 드래그 이동:** 포켓몬 위에 마우스를 올렸을 때만 집어서 옮길 수 있으며, 나머지 바탕화면 클릭/우클릭은 그대로 통과합니다.
- **글로벌 보스 키:** **`Ctrl + Alt + Shift + P`**로 화면 공유 시 즉시 전체 숨김/복귀
- **모으령의 코인 & 상점 (`일반 상점` / `진화 상점`):** 이상한사탕, 변함없는돌(진화 잠금/회수), 레어 알 부스터, 메가스톤(93종·갈래별 선택), 다이수프(거다이맥스 31종), 빛나는 부적 + 진화의 돌 10종 · 연결의 끈 · 전용 진화 도구 15종(총 26종)
- **본가 진화 고증:** 원작 성별(`♂`/`♀`/무성), 친밀도(바탕화면 활동·마우스 쓰다듬기·이상한사탕), 실제 낮/밤 시간대, 바탕화면 산책 걸음 수(1,000걸음) 지원
- **친구 파티 & 바탕화면 놀러오기 (macOS ↔ Windows):** GitHub 비공개 Gist로 파티를 공유하고, 친구 대표 포켓몬(최대 3마리)을 내 바탕화면으로 초대해 함께 돌아다니게 할 수 있습니다.
- **로컬 읽기 전용 토큰 가속:** `%USERPROFILE%\.claude\projects\**\*.jsonl` 및 `%USERPROFILE%\.gemini\antigravity*\conversations\*.db` 스캔
- **macOS ↔ Windows 세이브 호환:** `%LOCALAPPDATA%\PokeRoam\state.json`을 macOS(`~/Library/Application Support/PokeRoam/state.json`)와 그대로 주고받아 이어할 수 있습니다.
