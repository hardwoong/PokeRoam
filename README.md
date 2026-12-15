# PokeRoam (macOS 포켓몬 데스크톱 펫)

macOS 바탕화면 레이어 위를 8방향 도트 포켓몬들이 자유롭게 돌아다니며, **시간 경과 + Claude Code / Antigravity(`agy`) 로컬 토큰 사용량**으로 알을 부화하고 본가 진화 레벨에 맞춰 진화시키며 1~9세대 도감을 채우는 네이티브 Swift 앱입니다.

## 빌드 & 실행 (macOS)
```bash
bash scripts/build_app.sh
open ./PokeRoam.app
```
- macOS 14+, Xcode Command Line Tools(`swift`)만 있으면 별도 의존성 없이 바로 빌드됩니다.
- 빌드된 `PokeRoam.app`을 `/Applications`로 복사해 두면 Spotlight에서 바로 실행할 수 있습니다.

## 빌드 & 실행 (Windows)
- `windows/` 폴더에 **PySide6 + Win32** 기반 Windows 버전이 포함되어 있습니다. ([windows/README.md](windows/README.md))
- 바로 실행: `windows\run_win.bat` 더블 클릭
- 단독 `.exe` 빌드: `windows\build_exe.bat` → `windows\dist\PokeRoam.exe`

## 주요 기능
- **PMDCollab 8방향 도트 (1~9세대 983종 / 시작 라인 522종 / 이로치 975종)**
  - 걷기(`Walk`), 대기(`Idle`), 잠자기(`Sleep` + `zZz`), 깡총 뛰기(`Hop`) 8방향 애니메이션
  - 등장한 포켓몬만 온디맨드로 받아 `~/Library/Application Support/PokeRoam/sprites/`에 로컬 캐시
- **바탕화면 레이어 로밍 & 드래그 이동**
  - 모든 앱 창 아래(바탕화면 레이어)에서만 돌아다니며 작업 방해 없음 *(설정에서 항상 위 전환 가능)*
  - 포켓몬을 직접 클릭해 드래그로 옮기기, 마우스 근접 반응(`♥` + 이름/레벨 표시)
- **시간 경과 + 토큰 가속 (묵직한 장기전 페이싱)**
  - 기본 `1.0x` 기준: 순수 시간만으로 약 **3.5일에 1알**, Claude Code / `agy` 하루 5천만~1억 토큰 사용 시 약 **1.3~2일에 1알**
  - PokéAPI 본가 레벨 진화 331종 + 특수 조건(돌·친밀도·통신교환) 130종 매핑 반영
- **보스 키 (화면 공유 즉시 숨기기)**
  - 글로벌 단축키 **`⌘ + ⌥ + ⇧ + P`** 또는 메뉴바 상단 버튼으로 즉시 숨김/복귀
- **로컬 읽기 전용 프라이버시**
  - `~/.claude/projects/**/*.jsonl`과 `~/.gemini/antigravity*/conversations/*.db`만 로컬에서 읽기 전용으로 집계하며 외부 서버로 사용량 데이터를 전송하지 않음

## 카탈로그 재생성
```bash
python3 scripts/build_catalog.py
```

## Credits & Disclaimer
- 비영리 개인 팬 프로젝트이며 Nintendo / Creatures Inc. / GAME FREAK inc.와 무관합니다.
- 스프라이트: [PMDCollab/SpriteCollab](https://github.com/PMDCollab/SpriteCollab) (CC BY-NC 4.0)
- 포켓몬 메타데이터/진화 정보: [PokéAPI](https://github.com/PokeAPI/pokeapi)
