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
- **상호작용:** 마우스가 가까이 가면 `♥` 반응(쓰다듬기 친밀도 상승)과 함께 성별·이름·레벨이 표시되고, 새 토큰이 감지되면 `⚡`를 띄우며 기뻐합니다.

### 2. 시간 경과 + 토큰 가속 & 본가 진화 고증
- 시간만 흘러도 천천히 알이 부화하고, **Claude Code**와 **Antigravity(`agy`)**를 사용할수록 진행이 가속됩니다.
- 부화 시 원작 성비(`gender_rate`)에 따라 **성별(`♂` / `♀` / 무성)**이 부여되며, 바탕화면에서 활동 중인 포켓몬들이 본가 조건에 맞춰 진화합니다.
  - **레벨 진화 (356종):** 본가 공식 진화 레벨 적용 *(캐터피 Lv.7, 이상해씨 Lv.16, 신뇽 Lv.55 등)* + **실제 시간대(낮 06~18시 / 밤 19~05시)** 조건 *(견고라스, 아마르르가, 가로막구리 등)*
  - **아이템·통신교환 진화 (86종):** 진화 상점의 **진화의 돌 10종**, **연결의 끈(통신교환 24종 통합)**, **전용 진화 도구 15종**으로 원클릭 진화 *(킬리아 `♂`+각성의돌→엘레이드, 눈꼬마 `♀`+각성의돌→눈여아 등 성별 조건 포함)*
  - **친밀도 진화 (19종):** 바탕화면 활동(`+2/시간`), 마우스 쓰다듬기(`+2`, 60초 쿨타임), 이상한사탕(`+15`)으로 친밀도 `100%` 달성 시 진화 *(낮/밤 시간대 분기: 에브이/블래키, 루카리오 등)*
  - **바탕화면 산책 진화:** 실제 바탕화면 위를 걸어 다닌 걸음 수(`1,000걸음`) 누적 시 진화 *(빠모트 → 빠르모트)*

| 진행 기준 (기본 `1.0x`) | 알 1개 부화 소요 (`100,000 EP`) |
| --- | --- |
| 순수 시간 경과만 (`1,200 EP/시간`) | 약 **3.5일** |
| 하루 5,000만 토큰 사용 시 (`+450 EP/1M`) | 약 **1.9일** |
| 하루 1억 토큰 사용 시 | 약 **1.35일** |

### 3. 모으령의 코인 & 상점 (`일반 상점` · `진화 상점`)
코딩과 육성을 통해 **모으령의 코인**을 모아 상점에서 일반 아이템과 26종의 진화 도구를 구매할 수 있습니다.

- **코인 획득:** 토큰 `1M`당 `+0.35` · 시간당 `+0.5` · 부화 `+15` *(이로치 `+60`)* · 진화 `+25` · **Lv.100 달성 보너스** *(포케로그 등급별: 일반 `+80` · 레어 `+160` · 에픽 `+300` · 전설 `+500`)*
- **포케로그 공식 4단계 등급:** 진화 라인 전체에 고정 적용되며(`일반 220K` · `레어 380K` · `에픽 580K` · `전설 900K EP`), 등급이 높을수록 Lv.100까지 더 많은 성장 EP가 필요합니다.
- **이스터에그:** 모으령(`#0999`) 보유 시 코인 **999개**로 본가 고증 그대로 **타부자고** 진화 가능

#### 일반 상점
| 아이템 | 가격 | 효과 |
| --- | ---: | --- |
| **이상한사탕** | 250 코인 | 선택한 포켓몬에게 `+5레벨` 경험치 및 친밀도 `+15` 즉시 지급 |
| **변함없는돌** | 300 코인 | 장착 시 진화 잠금 · 해제 시 인벤토리 회수(재활용 가능) |
| **레어 알 부스터** | 500 코인 | 다음 알 1개에서 레어 이상 확정 (전설/환상 확률 4배) |
| **메가스톤** | 700 코인 | 메가진화 가능 포켓몬 **93종**(실제 8방향 도트 44종, X/Y/Z 갈래별 선택) 영구 해금 + 무지개 오라 |
| **다이수프** | 800 코인 | 거다이맥스 가능 포켓몬 **31종**(실도트 2종 + 거대화·붉은 오라·구름 3개) 영구 해금 |
| **빛나는 부적** | 1,200 코인 | 다음 알 1개의 이로치 확률 **16배** (`1/256 → 1/16`) |

#### 진화 상점 (26종 · 보유 포켓몬 맞춤 추천 지원)
| 분류 | 가격 | 품목 |
| --- | ---: | --- |
| **진화의 돌 (10종)** | 300 코인 | 불꽃의돌 · 물의돌 · 천둥의돌 · 리프의돌 · 달의돌 · 태양의돌 · 빛의돌 · 어둠의돌 · 각성의돌 · 얼음의돌 |
| **통신교환 (1종)** | 400 코인 | **연결의 끈** *(고우스트→팬텀, 스라크→핫삼 등 통신교환 24종 통합)* |
| **전용 진화 도구 (15종)** | 350 코인 | 고운비늘 · 예리한손톱 · 예리한이빨 · 동글동글돌 · 딸기사탕공예 · 새콤한/달콤한/꿀맛사과 · 축복받은/저주받은갑옷 · 검은휘석 · 피트블록 · 깨진포트 · 범작찻잔 · 복합금속 |

### 4. 친구 파티 구경 · 바탕화면 놀러오기 · 클라우드 세이브 동기화 (macOS ↔ Windows)
- **GitHub 비공개 Gist 친구 공유:** `[친구]` 탭에서 닉네임과 `gist` 권한 토큰만 1회 등록하면 비공개 Gist(`pokeroam_profile.json`)가 자동 생성되며, 부화·진화 시 자동 갱신됩니다. *(오늘·누적 토큰 사용량 공유는 선택 토글, 기본 꺼짐)*
- **친구 추가 (토큰 불필요):** 친구의 공유 주소(Gist URL 또는 ID)만 붙여넣으면 10분마다 자동으로 최신 파티·도감 진행도를 불러옵니다.
- **바탕화면 놀러오기:** 친구 카드에서 **놀러오기**를 누르면 친구의 대표 포켓몬이 `🤝 [친구닉네임]` 태그를 달고 내 바탕화면으로 놀러옵니다. *(친구당 1마리, 최대 3마리 동시 방문)*
- **기기 간 클라우드 세이브 동기화:** `[설정]` 탭에서 친구 Gist와 완전히 분리된 전용 비공개 Gist(`pokeroam_save.json`)로 **백업 / 불러오기**를 지원합니다. 새 PC에서 같은 GitHub 토큰으로 불러오면 로컬 토큰 기준선과 화면 설정은 유지한 채 그대로 이어할 수 있습니다.

### 5. 보스 키 (화면 공유 즉시 숨기기)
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
