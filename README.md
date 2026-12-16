# PokeRoam

> **바탕화면 위를 돌아다니는 1~9세대 도트 포켓몬 데스크톱 펫** — 시간 경과와 AI 코딩 토큰 사용량(Claude Code · Antigravity)으로 알을 부화시키고, 진화·메가진화·거다이맥스·도감을 채우는 **macOS / Windows 로컬 전용** 앱입니다.

![macOS](https://img.shields.io/badge/macOS-14%2B%20Swift%20Native-black?logo=apple)
![Windows](https://img.shields.io/badge/Windows-10%2F11%20PySide6%20%2B%20Win32-0078D6?logo=windows)
![Pokémon](https://img.shields.io/badge/Pok%C3%A9dex-Gen%201--9%20(984%20species)-ef5350)
![Privacy](https://img.shields.io/badge/Privacy-100%25%20Local%20Read--Only-22c55e)

---

## 주요 특징

### 1. 바탕화면 레이어 8방향 도트 로밍
- **PMDCollab 8방향 스프라이트:** 1~9세대 **984종**(부화 시작 라인 522종, 이로치 975종)의 걷기(`Walk`), 대기(`Idle`), 잠자기(`Sleep` + `zZz`), 깡총 뛰기(`Hop`) 8방향 애니메이션을 지원합니다.
- **앱 창 방해 제로:** 기본적으로 **바탕화면 레이어**(`desktopIconWindow + 1` / Win32 `HWND_BOTTOM`)에만 상주하므로 브라우저, IDE, 메신저 등 모든 앱 창이 자연스럽게 포켓몬 위로 쌓입니다. *(설정에서 '항상 위' 전환 가능)*
- **동적 클릭 통과 + 드래그 이동:** 평소에는 바탕화면 아이콘 클릭·우클릭을 100% 통과시키며, 포켓몬 바로 위에 커서를 올렸을 때만 집어서 원하는 위치로 옮길 수 있습니다.
- **상호작용:** 마우스가 가까이 가면 `♥` 반응과 함께 이름·레벨이 표시되고, 새 토큰이 감지되면 `⚡`를 띄우며 기뻐합니다.

### 2. 시간 경과 + 토큰 가속 (묵직한 장기전 페이싱)
- 시간만 흘러도 천천히 알이 부화하고, **Claude Code**와 **Antigravity(`agy`)**를 사용할수록 진행이 가속됩니다.
- 바탕화면에 나와 있는 여러 마리가 동시에 경험치를 쌓아 **PokéAPI 본가 진화 레벨**에 맞춰 진화합니다.
  - 레벨 진화 **332종**: 본가 공식 진화 레벨 그대로 적용 *(캐터피 Lv.7→단데기 Lv.10, 이상해씨 Lv.16, 미뇽 Lv.30→신뇽 Lv.55 등)*
  - 특수 조건 진화 **130종** *(돌·아이템·친밀도·통신교환)*: 단계와 조건에 맞춰 자연스러운 레벨로 매핑
  - 분기 진화 *(이브이 8종 등)*: 개체별 균등 확률로 분기 결정

| 진행 기준 (기본 `1.0x`) | 알 1개 부화 소요 (`100,000 EP`) |
| --- | --- |
| 순수 시간 경과만 (`1,200 EP/시간`) | 약 **3.5일** |
| 하루 5,000만 토큰 사용 시 (`+450 EP/1M`) | 약 **1.9일** |
| 하루 1억 토큰 사용 시 | 약 **1.35일** |

### 3. 모으령의 코인 & 상점 (메가진화 · 거다이맥스 · 변함없는돌)
코딩과 육성을 통해 **모으령의 코인**을 모아 상점에서 다양한 아이템을 구매할 수 있습니다.

- **코인 획득:** 토큰 `1M`당 `+0.35` · 시간당 `+0.5` · 부화 `+15` *(이로치 `+60`)* · 진화 `+25`
- **이스터에그:** 모으령(`#0999`) 보유 시 코인 **999개**로 본가 고증 그대로 **타부자고** 진화 가능

| 아이템 | 가격 | 효과 |
| --- | ---: | --- |
| **이상한사탕** | 250 코인 | 선택한 포켓몬에게 `+5레벨` 경험치 즉시 지급 |
| **변함없는돌** | 300 코인 | 장착 시 진화 잠금 · 해제 시 인벤토리 회수(레벨 충족 시 즉시 진화) |
| **레어 알 부스터** | 500 코인 | 다음 알 1개에서 레어 이상 확정 (전설/환상 확률 4배) |
| **메가스톤** | 700 코인 | 메가진화 가능 포켓몬 **93종**(실제 8방향 도트 44종, X/Y/Z 갈래별 선택) 영구 해금 + 무지개 오라 |
| **다이수프** | 800 코인 | 거다이맥스 가능 포켓몬 **31종**(실도트 2종 + 거대화·붉은 오라·구름 3개) 영구 해금 |
| **빛나는 부적** | 1,200 코인 | 다음 알 1개의 이로치 확률 **16배** (`1/256 → 1/16`) |

### 4. 보스 키 (화면 공유 즉시 숨기기)
- **macOS:** `⌘ + ⌥ + ⇧ + P` (또는 메뉴바 상단 **보스 키** 버튼)
- **Windows:** `Ctrl + Alt + Shift + P` (또는 트레이 메뉴)

---

## 빠른 시작

### macOS (네이티브 Swift · ~1.1MB)
요구 사항: macOS 14+, Xcode Command Line Tools (`swift`)

```bash
git clone https://github.com/hardwoong/PokeRoam.git
cd PokeRoam
bash scripts/build_app.sh
open ./PokeRoam.app
```
- 별도 외부 라이브러리 없이 3~5초 만에 단독 번들 `PokeRoam.app`이 빌드됩니다.
- `/Applications` 폴더로 복사해 두면 Spotlight에서 바로 실행할 수 있습니다.

### Windows (PySide6 + Win32)
요구 사항: Windows 10/11, Python 3.10+ (자세한 안내는 [windows/README.md](windows/README.md) 참고)

```powershell
cd windows
.\run_win.bat        # 최초 1회 .venv & PySide6 자동 설치 후 바로 실행
.\build_exe.bat      # 선택: 단독 실행 파일 windows\dist\PokeRoam.exe 빌드
```

---

## 프라이버시 & 로컬 데이터

- **외부 사용량 전송 0:** 아래 로컬 로그 파일만 읽기 전용(`read-only`)으로 스캔하며, 대화 내용이나 토큰 통계를 외부로 전송하지 않습니다.
  - Claude Code: `~/.claude/projects/**/*.jsonl`
  - Antigravity (`agy`): `~/.gemini/antigravity*/conversations/*.db`
- **온디맨드 스프라이트 캐시:** 등장한 포켓몬·아이템 스프라이트만 GitHub(`PMDCollab/SpriteCollab`, `PokeAPI/sprites`)에서 받아 로컬에 캐시합니다.
- **macOS ↔ Windows 세이브 호환:** 두 OS가 동일한 `state.json` 스키마를 사용하므로 세이브 파일을 그대로 복사해 이어할 수 있습니다.
  - macOS: `~/Library/Application Support/PokeRoam/state.json`
  - Windows: `%LOCALAPPDATA%\PokeRoam\state.json`

---

## 프로젝트 구조

```text
PokeRoam/
├── Package.swift                                 # macOS SwiftPM 매니페스트 (외부 의존성 0)
├── Sources/PokeRoam/
│   ├── PokeRoamApp.swift                         # 메뉴바 앱 진입점, 글로벌 보스 키, --self-test
│   ├── Models/
│   │   ├── PokemonCatalog.swift                  # 984종 카탈로그, 가중치 부화, 본가 진화 레벨
│   │   └── GameState.swift                       # 시간/토큰 성장, 모으령 코인 경제, 상점, 저장
│   ├── Services/
│   │   ├── TokenTracker.swift                    # Claude Code JSONL + Antigravity SQLite 스캐너
│   │   └── SpriteManager.swift                   # PMDCollab 8방향 스프라이트 & 아이템 아이콘 캐시
│   ├── Overlay/RoamingOverlayController.swift    # 바탕화면 레이어 오버레이, 8방향 AI, 드래그, 오라
│   ├── UI/MenuBarPopoverView.swift               # 5탭 팝오버 (홈 / 보유 / 상점 / 도감 / 설정)
│   └── Resources/
│       ├── pokemon_catalog.json                  # 1~9세대 메타데이터 (984종)
│       └── gimmighoul_coin.png                   # 64×64 모으령의 코인 아이콘
├── scripts/
│   ├── build_app.sh                              # macOS 단독 .app 번들 패키저
│   ├── build_catalog.py                          # SpriteCollab + PokéAPI 카탈로그 생성기
│   └── make_icon.py                              # 픽셀 몬스터볼 .icns 생성기
└── windows/                                      # Windows 버전 (PySide6 + Win32)
    ├── main.py / run_win.bat / build_exe.bat
    └── pokeroam/                                 # catalog, game_state, token_tracker, sprite_manager, overlay, tray_ui, win_desktop
```

### 카탈로그 재생성 & 자체 테스트
```bash
python3 scripts/build_catalog.py                   # 최신 SpriteCollab + PokéAPI 반영
./PokeRoam.app/Contents/MacOS/PokeRoam --self-test # macOS 검증
python3 windows/main.py --self-test                # Windows 로직 검증
```

---

## Credits & License
- 소스 코드 라이선스: [MIT License](LICENSE)
- 본 프로젝트는 비상업 개인 팬 프로젝트이며 Nintendo / Creatures Inc. / GAME FREAK inc.와 무관합니다.
- 포켓몬 8방향 스프라이트: [PMDCollab/SpriteCollab](https://github.com/PMDCollab/SpriteCollab) (CC BY-NC 4.0)
- 포켓몬 메타데이터·진화 정보·아이템 도트: [PokéAPI](https://github.com/PokeAPI/pokeapi) & [PokeAPI/sprites](https://github.com/PokeAPI/sprites)
