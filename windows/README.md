# PokeRoam for Windows

macOS용 `PokeRoam`과 **100% 동일한 기능·도감(1~9세대 984종)·포케로그 4단계 등급·본가 진화 고증·친구 파티/클라우드 동기화·`state.json` 세이브 포맷**을 지원하는 **Windows 네이티브(PySide6 + Win32)** 버전입니다.

## 바로 실행하기
요구 사항: **Windows 10/11**, **Python 3.10+**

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
- **포케로그 4단계 등급 & Lv.100 보상:** 진화 라인 고정(`일반 / 레어 / 에픽 / 전설`), Lv.100 달성 시 모으령 코인 보너스(`+80 / +160 / +300 / +500`)
- **본가 진화 고증 & 상점 (`일반 상점` / `진화 상점`):** 성별(`♂`/`♀`/무성), 친밀도, 실제 낮/밤, 바탕화면 산책 1,000걸음, 메가스톤(93종)·다이수프(31종)·진화의 돌 10종·연결의 끈·전용 진화 도구 15종(보유 포켓몬 맞춤 추천)
- **6대 AI 코딩 툴 토큰 추적 (로컬 읽기 전용):** Claude Code · Antigravity(`agy`) · Codex CLI · Gemini CLI · OpenCode · Cursor 토큰 사용량을 자동 감지해 알 부화와 경험치에 반영합니다.
- **한국어 / English 다국어 지원:** OS 언어에 맞춰 자동 전환되며 `[설정]`에서 `Auto / 한국어 / English`로 즉시 변경할 수 있습니다.
- **친구 파티 · 바탕화면 놀러오기 · 클라우드 세이브 (`macOS ↔ Windows`):** 로그인·토큰 없이 자동 발급되는 **6자리 친구 코드**로 친구 파티 구경·대표 포켓몬 초대(최대 3마리)·포케로그 스타일 몬스터볼 도감을 즐길 수 있으며(기존 Gist 주소 하위 호환), 선택적으로 GitHub 비공개 Gist를 통해 기기 간 세이브 백업/복원을 지원합니다.
- **Windows 긴 경로(`MAX_PATH`) 대응:** `\\?\` 접두사 처리로 260자가 넘는 Claude Code 서브에이전트 JSONL 로그도 누락 없이 집계합니다.
- **업데이트 자동 알림:** GitHub `main`에 새 버전이 올라오면 대시보드 헤더에 `⬆️ vX.Y.Z pull` 배지가 자동 표시됩니다.
- **세이브 경로:** `%LOCALAPPDATA%\PokeRoam\state.json` *(macOS `state.json`과 그대로 호환)*
