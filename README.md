<div align="center">

<img src="assets/icon.png" width="112" alt="PokeRoam icon">

# PokeRoam

**바탕화면 위를 살아 움직이는 1~9세대 도트 포켓몬 — 시간과 AI 코딩 토큰으로 함께 자라는 데스크톱 펫.**

[![Release](https://img.shields.io/github/v/release/hardwoong/PokeRoam?color=444d56&label=release)](https://github.com/hardwoong/PokeRoam/releases)
[![macOS](https://img.shields.io/badge/macOS-14%2B%20Swift%20Native-0969da?logo=apple&logoColor=white)](#macos-네이티브-swift--11mb)
[![Windows](https://img.shields.io/badge/Windows-10%2F11%20PySide6%20%2B%20Win32-0078D6?logo=windows&logoColor=white)](#windows-pyside6--win32)
[![Pokédex](https://img.shields.io/badge/Pok%C3%A9dex-Gen%201--9%20(984%20species)-ef5350)](#포케로그-공식-4단계-등급--성장-페이싱)
[![Privacy](https://img.shields.io/badge/Privacy-Local%20Read--Only-22c55e)](#프라이버시--네트워크-투명성)
[![License](https://img.shields.io/badge/license-MIT-3fb950)](LICENSE)

**한국어** · [English](README.en.md)

[화면 둘러보기](#화면-둘러보기) · [어떻게 자라나요](#어떻게-자라나요) · [본가 진화 고증](#본가-진화-고증) · [모으령 코인 & 상점](#모으령의-코인--상점) · [친구 & 클라우드 동기화](#친구-파티--놀러오기--클라우드-세이브) · [빠른 시작](#빠른-시작)

<br>

<img src="assets/demo-roam.gif" width="720" alt="PokeRoam 바탕화면 로밍 데모 — 피카츄 토큰 가속 ⚡ +12.4M 반응, 이브이 낮잠, 친구 팬텀 놀러오기">

</div>

---

**PokeRoam**은 컴퓨터를 켜두는 시간과 **Claude Code · Antigravity(`agy`) · Codex CLI · Gemini CLI · OpenCode · Cursor** 6대 AI 코딩 툴의 토큰 사용량으로 알을 부화시키고, 1~9세대 **984종**의 8방향 도트 포켓몬을 바탕화면 위에서 직접 키우는 **macOS / Windows 크로스 플랫폼 데스크톱 펫**입니다.

메뉴바 안에만 갇혀 있지 않고 실제 바탕화면 위를 아장아장 걸어다니며, **앱 창 아래(바탕화면 레이어)에만 상주**하므로 작업 창이나 아이콘 클릭을 방해하지 않습니다. 원작의 **성별·친밀도·낮/밤·산책 걸음 수·진화의 돌·연결의 끈·메가진화·거다이맥스** 고증과 **포케로그(PokéRogue) 공식 4단계 등급**을 그대로 담았습니다.

> **Claude Code · Antigravity · Codex CLI · Gemini CLI · OpenCode · Cursor** 로컬 로그 파일만 읽기 전용으로 확인하며 프롬프트나 프로젝트 경로는 외부로 전송하지 않습니다. 비공식·비상업 포켓몬 팬 프로젝트입니다 — [라이선스 & 면책](#라이선스--면책) 참고.

---

## 왜 PokeRoam인가요?

- **작업 방해 ZERO 바탕화면 레이어:** macOS `desktopIconWindow + 1` / Win32 `HWND_BOTTOM` 레이어에 고정되어 브라우저·IDE·메신저가 자연스럽게 포켓몬 위로 쌓입니다. 평소에는 클릭을 100% 통과시키고, 포켓몬 위에 커서를 올렸을 때만 집어서 드래그할 수 있습니다.
- **코딩해도, 쉬어도 함께 자라는 하이브리드 성장:** AI 코딩 토큰을 태울수록 부화와 레벨업이 빨라지고(일일 구간 점감으로 알 부화 페이싱 안정화, 레벨업·코인은 100% 유지), 코딩을 쉬는 날에도 시간 경과로 천천히 자랍니다. 기본 6마리(설정 시 최대 30마리)를 바탕화면에서 동시에 키울 수 있습니다.
- **살아있는 바탕화면 & 보유함 탐험 (`v1.9.0`):** 본가 공식 **25종 성격**(내부 8개 행동 아키타입)으로 포켓몬마다 움직임과 커서 반응이 달라지고, **같이 낮잠 자기 · 술래잡기 · 반가운 인사** 같은 포켓몬 간 상호작용과 **📖 모험 일기**가 자동으로 쌓입니다. 보유함에서 쉬는 포켓몬은 최대 3마리씩 **🎒 탐험(상록숲·달맞이산·무인발전소·블루시티 동굴·깨어진 세계)**을 보내 코인·진화 도구·이상한사탕·알 경험치를 챙겨올 수 있습니다.
- **본가 진화 고증 & 포케로그 공식 등급:** 진화해도 등급이 튀지 않는 포케로그 4단계 등급(`일반 / 레어 / 에픽 / 전설`)에 더해, 성별 분기·실제 시계 낮/밤·바탕화면 산책 1,000걸음·친밀도·26종 진화 도구·메가진화·거다이맥스까지 전부 즐길 수 있습니다.
- **맥 ↔ 윈도우 완벽 호환 & 한/영 다국어:** 회사 맥과 집 윈도우에서 클라우드 세이브를 이어할 수 있고, OS가 다른 친구끼리도 서로의 파티를 구경하고 대표 포켓몬을 바탕화면으로 초대할 수 있습니다. OS 언어에 맞춰 **한국어 / English**가 자동 적용되며 설정에서 즉시 전환할 수 있습니다.

---

## 화면 둘러보기

<div align="center">
<table>
<tr>
<td align="center" width="50%">
<img src="assets/screenshot-home.png" width="340" alt="PokeRoam 홈 탭 — 알 부화, 오늘의 토큰 가속, 바탕화면 활동 파티 및 놀러온 친구 포켓몬"><br>
<sub><b>홈 탭</b> — 알 부화 · 6대 AI 코딩 툴 토큰 가속 · 👑 대표 포켓몬 · 놀러온 친구</sub>
</td>
<td align="center" width="50%">
<img src="assets/screenshot-shop.png" width="340" alt="PokeRoam 진화 상점 탭 — 모으령의 코인, 보유 포켓몬 맞춤 추천, 메가스톤, 다이수프, 연결의 끈"><br>
<sub><b>진화 상점</b> — 보유 포켓몬 맞춤 추천 · 메가스톤 · 다이수프 · 연결의 끈</sub>
</td>
</tr>
</table>
</div>

---

## 어떻게 자라나요

1. 🥚 **평소처럼 작업하고 코딩하세요.** 시간이 흐를수록, 그리고 Claude Code · Antigravity(`agy`) · Codex CLI · Gemini CLI · OpenCode · Cursor 토큰을 사용할수록 알이 자라고 바탕화면의 포켓몬들이 함께 경험치를 쌓습니다.
2. 🐣 **부화 & 원작 성비.** 1~9세대 **522개 진화 시작 라인**에서 포케로그 공식 4단계 등급 확률로 부화합니다. 원작 성비(`gender_rate`)에 따라 `♂` / `♀` / 무성이 정해지고, `1/256` 확률로 **✨ 이로치**가 태어납니다.
3. 🐾 **바탕화면에서 교감.** 8방향 PMDCollab 도트로 걷기(`Walk`) · 대기(`Idle`) · 낮잠(`Sleep` + `zZz`) · 깡총(`Hop`)을 반복합니다. 마우스로 쓰다듬으면 `♥` 반응과 함께 친밀도가 오르고, 걸어 다닌 거리는 산책 걸음 수로 쌓입니다. 팝오버 안에서는 5세대(BW) 움직이는 전투 도트로 살아 움직입니다.
4. ✨ **본가 고증 그대로 진화.** 레벨·시간대·성별·친밀도·바탕화면 산책 1,000걸음·진화의 돌·연결의 끈·전용 진화 도구까지 원작 조건에 맞춰 진화합니다.
5. 🪙 **모으령의 코인 & 상점.** 코딩·부화·진화·Lv.100 달성으로 코인을 모아 **메가진화(93종)** · **거다이맥스(31종)** · **진화 도구 26종** · **변함없는돌** · **빛나는 부적**을 구매하세요.
6. 🤝 **친구랑 도감 채우기.** 로그인·토큰 없이 자동 발급되는 **6자리 친구 코드**만 주고받으면 친구의 **👑 대표 포켓몬**을 내 바탕화면으로 최대 3마리까지 초대할 수 있습니다(`macOS ↔ Windows` 완벽 호환). 친구 파티에서 본 미포획 포켓몬은 도감에 **흐린 픽셀 몬스터볼**로 등록됩니다.

---

## 포케로그 공식 4단계 등급 & 성장 페이싱

[PokéRogue](https://github.com/pagefaultgames/pokerogue)의 1~9세대 572개 스타터 공식 알 티어를 진화 라인 전체에 고정 적용했습니다. 진화해도 등급이 바뀌지 않으며, 등급이 높을수록 Lv.100 달성에 더 많은 시간과 토큰이 필요하고 달성 보상도 커집니다.

| 등급 | 포케로그 기준 | 대표 예시 | 일반 알 확률 | 레어 부스터 확률 | Lv.100 필요 EP | Lv.100 코인 보상 |
| :--- | :--- | :--- | :---: | :---: | ---: | ---: |
| **일반** | Common (1~3코스트) | 이상해씨 · 꼬리선 → 다꼬리 | `67.0%` | `0%` | `220,000 EP` | **+80 코인** |
| **레어** | Rare (4~5코스트) | 미뇽 → 망나뇽 · 이브이 · 셀러 | `25.0%` | `68.0%` | `380,000 EP` | **+160 코인** |
| **에픽** | Epic (6~7코스트 · 준전설/환상/패러독스/UB) | 세레비 · 위대한엄니 · 썬더 | `6.8%` | `27.0%` | `580,000 EP` | **+300 코인** |
| **전설** | Legendary (8~10코스트 · 초전설) | 뮤츠 · 레쿠쟈 · 자시안 · 미라이돈 | `1.2%` | `5.0%` | `900,000 EP` | **+500 코인** |

### 알 부화 & 경험치 페이싱 (기본 `1.0x`, 설정에서 `0.5x ~ 2.5x` 조절 가능)

| 진행 기준 (`알 1개 = 100,000 EP`) | 하루 획득 EP | 알 1개 부화 소요 |
| :--- | ---: | :---: |
| 순수 시간 경과만 (`1,200 EP/시간`, 오프라인 최대 16시간 보정) | `28,800 EP` | **약 3.5일** |
| 하루 5,000만 토큰 사용 시 (`+450 EP / 1M`) | `51,300 EP` | **약 1.9일** |
| 하루 1억 토큰 사용 시 | `73,800 EP` | **약 1.35일** |

- 바탕화면 활동 중인 포켓몬 $N$마리는 각각 `총 EP / √N`을 공유해 성장하며, 레벨 바는 다음 레벨까지의 진행도를 깔끔하게 표시합니다.

---

## 본가 진화 고증

| 진화 방식 | 적용 수 | 상세 규칙 |
| :--- | :---: | :--- |
| **레벨 진화** | **356종** | 본가 공식 레벨 그대로 적용 *(캐터피 Lv.7, 이상해씨 Lv.16, 신뇽 Lv.55 등)* + **실제 시계 낮(`06:00~18:59`)/밤(`19:00~05:59`)** 조건 *(견고라스, 아마르르가, 가로막구리 등)* + **성별 분기** *(도롱충이 ♂ 나메일 / ♀ 도롱마담, ♀ 세꿀버리, ♀ 야도뇽)* + **50:50 분기** *(데스마스 Lv.34, 토중몬 Lv.20)* |
| **도구 · 통신교환 진화** | **86종** | 진화 상점의 **진화의 돌 10종**, **연결의 끈(통신교환 24종 통합)**, **전용 진화 도구 15종**으로 원클릭 진화 *(♂ 킬리아+각성의돌→엘레이드, ♀ 눈꼬마+각성의돌→눈여아 등 성별 조건 포함)* |
| **친밀도 진화** | **19종** | 바탕화면 활동 `+2/시간` · 마우스 쓰다듬기(`♥`, 60초 쿨타임) `+2` · 이상한사탕 `+15` → 친밀도 `100%` 달성 시 진화 *(낮/밤 분기: 에브이/블래키, 루카리오, 로젤리아, 모스노우 등)* |
| **바탕화면 산책 진화** | **실시간** | 바탕화면 위를 실제로 걸어 다닌 거리(~48pt당 1걸음)를 누적해 **1,000걸음** 달성 시 진화 *(빠모트 → 빠르모트)* |

---

## 모으령의 코인 & 상점

- **코인 획득:** 토큰 `1M`당 `+0.35` · 시간당 `+0.5` · 부화 `+15` *(이로치 `+60`)* · 진화 `+25` · **Lv.100 달성** *(+80 / +160 / +300 / +500)*
- **이스터에그:** **모으령(`#0999`)** 보유 시 코인 **999개**로 본가 고증 그대로 **타부자고(`#1000`)** 진화 가능
- **소모 · 회수 규칙:** **변함없는돌**만 장착 해제 시 인벤토리로 회수되어 재활용할 수 있으며, 나머지 아이템은 1회 소모품입니다. *(메가스톤·다이수프로 해금한 폼은 해당 개체에 영구 유지되어 일반 폼 ↔ 특수 폼 자유 전환 가능)*

### 일반 상점 (육성 · 알 부스터)

| 아이템 | 가격 | 효과 |
| :--- | ---: | :--- |
| **이상한사탕** | `250 코인` | 선택한 포켓몬에게 `+5레벨` 분량 경험치 및 친밀도 `+15` 즉시 지급 |
| **변함없는돌** | `300 코인` | 장착 시 진화 잠금 · 해제 시 인벤토리로 회수(재활용 가능) |
| **레어 알 부스터** | `500 코인` | 다음 알 1개에서 **레어 이상 확정** (에픽·전설 확률 대폭 상승) |
| **빛나는 부적** | `1,200 코인` | 다음 알 1개의 이로치 확률 **16배** (`1/256 → 1/16`) |

### 진화 상점 (보유 포켓몬 맞춤 추천 지원)

상단의 **⭐ 지금 내 포켓몬에게 쓸 수 있는 아이템**에 현재 보유한 포켓몬에게 바로 쓸 수 있는 메가스톤·다이수프·진화 도구가 자동으로 추천됩니다.

| 분류 | 가격 | 품목 |
| :--- | ---: | :--- |
| **특수 진화** | `700 / 800 코인` | **메가스톤** *(93종, 실제 8방향 도트 44종, X/Y/Z 갈래 선택 + 무지개 오라)* · **다이수프** *(거다이맥스 31종, 붉은 오라 + 구름 3개)* |
| **진화의 돌 (10종)** | `300 코인` | 불꽃의돌 · 물의돌 · 천둥의돌 · 리프의돌 · 달의돌 · 태양의돌 · 빛의돌 · 어둠의돌 · 각성의돌 · 얼음의돌 |
| **통신교환 (1종)** | `400 코인` | **연결의 끈** *(고우스트→팬텀, 스라크→핫삼 등 본가 통신교환 24종 통합)* |
| **전용 진화 도구 (15종)** | `350 코인` | 고운비늘 · 예리한손톱 · 예리한이빨 · 동글동글돌 · 딸기사탕공예 · 새콤한/달콤한/꿀맛사과 · 축복받은/저주받은갑옷 · 검은휘석 · 피트블록 · 깨진포트 · 범작찻잔 · 복합금속 |

---

## 친구 파티 · 놀러오기 · 클라우드 세이브

**로그인이나 GitHub 토큰 설정 없이** 자동 발급되는 **6자리 친구 코드**만으로 **macOS ↔ Windows** 유저가 서로의 파티를 구경하고 바탕화면으로 놀러갈 수 있습니다.

### 1. 친구 파티 구경 & 바탕화면 놀러오기 (`[친구]` 탭)
- **제로 셋업 6자리 친구 코드:** 앱을 처음 켜면 나만의 6자리 코드(예: `5M3HGY`)가 자동 발급됩니다. 복사해서 친구에게 보내거나, 친구의 6자리 코드를 붙여넣기만 하면 바로 연결됩니다. *(기존 GitHub Gist 공유 주소/ID도 그대로 하위 호환 지원)*
- **가볍고 빠른 동기화:** 파티에 변동이 있을 때만 Cloudflare Workers + D1 경량 서버(`server/` 소스 전체 공개)에 프로필을 갱신하고, 등록한 친구 전체를 **단일 배치 요청**으로 불러옵니다. *(오늘·누적 토큰 사용량 공개는 선택 토글, 기본 꺼짐)*
- **👑 대표 포켓몬 & 바탕화면 방문:** 포켓몬 도트를 클릭(또는 우클릭)해 **👑 대표**를 지정할 수 있습니다. 친구가 **놀러오기**를 누르면 대표 포켓몬이 `🤝 [친구닉네임]` 태그를 달고 친구 바탕화면으로 방문합니다. *(친구당 1마리, 최대 3마리 동시 방문 · `[홈]` 탭에서 바로 돌려보내기 가능)*
- **포케로그 스타일 도감 등록:** 친구 파티에서 본 미포획 포켓몬은 도감에 **흐린 회색 픽셀 몬스터볼**로 열리며, 직접 부화·진화시켜 잡으면 **선명한 컬러 몬스터볼**로 바뀝니다.

### 2. 기기 간 클라우드 세이브 동기화 (`[설정]` 탭 · 선택)
- 전용 **GitHub 비공개(Secret) Gist(`pokeroam_save.json`)**에 포켓몬·도감·코인·알 진행도를 백업합니다.
- 다른 PC(예: 회사 맥 ↔ 집 윈도우)에서 같은 GitHub 계정의 토큰(`gist` 권한)을 넣고 **`⬇️ 클라우드에서 불러오기`**만 누르면 Gist ID를 따로 입력하지 않아도 백업을 자동으로 찾아 복원합니다.
- 복원 시 **각 기기의 로컬 토큰 기준선(`tokenBaseline`)과 화면 설정은 유지**되므로, 두 PC에서 코딩한 토큰이 겹치거나 날아가지 않고 자연스럽게 누적됩니다.

---

## 단축키 & 조작 팁

| 조작 / 기능 | macOS | Windows |
| :--- | :--- | :--- |
| **보스 키 (화면 공유 즉시 숨김/복귀)** | `⌘ + ⌥ + ⇧ + P` | `Ctrl + Alt + Shift + P` |
| **포켓몬 위치 옮기기** | 바탕화면에서 도트 클릭 후 드래그 | 바탕화면에서 도트 클릭 후 드래그 |
| **👑 대표 포켓몬 변경** | 홈/보유 탭에서 포켓몬 도트 클릭 (또는 우클릭) | 홈/보유 탭에서 포켓몬 도트 클릭 |
| **업데이트 자동 알림** | GitHub 최신 `version.json` 감지 시 헤더에 `⬆️ vX.Y.Z pull` 배지 표시 | 동일 |

---

## 빠른 시작

### macOS (네이티브 Swift · ~1.1MB)
- 요구 사항: **macOS 14 (Sonoma)+**
- **바로 실행:** [GitHub Releases](https://github.com/hardwoong/PokeRoam/releases/latest)에서 최신 `PokeRoam-v1.9.0-macOS-arm64.zip`을 받아 압축 해제 후 `PokeRoam.app` 실행
- **소스에서 직접 빌드** (Xcode Command Line Tools `swift` 필요):

```bash
git clone https://github.com/hardwoong/PokeRoam.git
cd PokeRoam
bash scripts/build_app.sh
open ./PokeRoam.app
```

- 외부 라이브러리 의존성 `0`, 약 5~7초 만에 단독 번들 `PokeRoam.app`이 생성됩니다.
- 업데이트 시에는 최신 Release zip을 덮어쓰거나 `git pull && bash scripts/build_app.sh` 후 앱을 재실행하면 세이브가 그대로 유지됩니다.

### Windows (PySide6 + Win32)
- 요구 사항: **Windows 10/11**, **Python 3.10+** *(자세한 안내는 [windows/README.md](windows/README.md) 참고)*

```powershell
git clone https://github.com/hardwoong/PokeRoam.git
cd PokeRoam\windows
.\run_win.bat        # 최초 1회 .venv & PySide6 자동 설치 후 트레이에서 실행
.\build_exe.bat      # 선택: Python 없이 실행되는 단독 windows\dist\PokeRoam.exe 빌드
```

- Windows `MAX_PATH(260자)` 제한을 우회(`\\?\` 접두사)하여 경로가 긴 Claude Code 서브에이전트 JSONL 로그도 누락 없이 집계합니다.

---

## 프라이버시 & 네트워크 투명성

- **로컬 읽기 전용 토큰 스캔 (6대 AI 코딩 툴):** 아래 로컬 경로만 읽기 전용으로 확인하며 프롬프트 내용·프로젝트 경로·대화 텍스트는 읽지 않고 절대 전송하지 않습니다.
  - **Claude Code:** `~/.claude/projects/**/*.jsonl`
  - **Antigravity (`agy`):** `~/.gemini/antigravity*/conversations/*.db`
  - **Codex CLI:** `~/.codex/sessions/**/*.jsonl`
  - **Gemini CLI:** `~/.gemini/tmp/**/chats/session-*.json`
  - **OpenCode:** `~/.local/share/opencode/storage/message/**/*.json`
  - **Cursor:** `~/Library/Application Support/Cursor/User/globalStorage/state.vscdb` *(Windows: `%APPDATA%\Cursor\User\globalStorage\state.vscdb`)*
- **외부 통신 호스트 (단 3곳):**
  1. `raw.githubusercontent.com` — 등장한 포켓몬·아이템 도트 온디맨드 캐시(`PMDCollab/SpriteCollab`, `PokeAPI/sprites`) 및 앱 업데이트 확인(`version.json`)
  2. `pokeroam-sync.swpark0430.workers.dev` — 6자리 친구 코드 파티 공유용 Cloudflare Workers + D1 경량 서버 (`server/` 소스 전체 공개). 닉네임·활동 파티·도감 수(및 선택 시 토큰 합계)만 저장하며 프롬프트·코드·경로는 절대 전송하지 않습니다.
  3. `api.github.com` — 사용자가 `[설정]` 클라우드 세이브 동기화(또는 기존 Gist 친구 호환)를 직접 켰을 때만 비공개 Gist 읽기/쓰기에 사용
- **세이브 & 토큰 분리 저장:**
  - 세이브 파일(`state.json`, macOS ↔ Windows 100% 호환):
    - macOS: `~/Library/Application Support/PokeRoam/state.json`
    - Windows: `%LOCALAPPDATA%\PokeRoam\state.json`
  - 선택적으로 사용하는 GitHub PAT는 `state.json`과 분리된 `gist_token.txt`(`0600` 권한)에만 로컬 저장됩니다.

---

<details>
<summary><b>프로젝트 구조 & 자체 테스트 명령어 보기</b></summary>

```text
PokeRoam/
├── Package.swift                                 # macOS SwiftPM 매니페스트 (외부 의존성 0)
├── assets/icon.png                               # 픽셀 몬스터볼 아이콘
├── Sources/PokeRoam/
│   ├── PokeRoamApp.swift                         # 메뉴바 앱 진입점, Edit 메뉴, 보스 키, --self-test
│   ├── Models/
│   │   ├── L10n.swift                            # 한/영 OS 자동 감지 & 실시간 언어 전환
│   │   ├── PokemonCatalog.swift                  # 984종 카탈로그, 포케로그 4단계 등급, 진화 규칙
│   │   └── GameState.swift                       # 시간/토큰/친밀도/산책 성장, 코인 경제, 친구/클라우드
│   ├── Services/
│   │   ├── TokenTracker.swift                    # 6대 AI 코딩 툴(Claude/agy/Codex/Gemini/OpenCode/Cursor) 스캐너
│   │   ├── SpriteManager.swift                   # PMDCollab 8방향 + 5세대 BW GIF + 아이템 도트 캐시
│   │   └── FriendSyncService.swift               # 6자리 친구 코드(Workers) + Gist 클라우드/업데이트 동기화
│   ├── Overlay/RoamingOverlayController.swift    # 바탕화면 레이어 오버레이, 8방향 AI, 드래그, 게스트, 오라
│   ├── UI/MenuBarPopoverView.swift               # 6탭 팝오버 (홈 / 보유 / 상점 / 친구 / 도감 / 설정)
│   └── Resources/
│       ├── pokemon_catalog.json                  # 1~9세대 메타데이터 (984종)
│       ├── gimmighoul_coin.png                   # 64×64 모으령의 코인 아이콘
│       └── version.json                          # 앱 버전 & 업데이트 알림 메타데이터
├── server/                                       # 6자리 친구 코드용 Cloudflare Workers + D1 서버
│   ├── src/index.js / schema.sql / wrangler.toml
├── scripts/
│   ├── build_app.sh                              # macOS 단독 .app 번들 패키저
│   ├── build_catalog.py                          # SpriteCollab + PokéAPI + PokéRogue 카탈로그 생성기
│   └── make_icon.py                              # 픽셀 몬스터볼 .icns 생성기
└── windows/                                      # Windows 버전 (PySide6 + Win32)
    ├── main.py / run_win.bat / build_exe.bat
    └── pokeroam/                                 # l10n, catalog, game_state, token_tracker, sprite_manager,
                                                  # friend_sync, overlay, tray_ui, win_desktop
```

```bash
python3 scripts/build_catalog.py                   # 최신 SpriteCollab + PokéAPI + PokéRogue 반영
./PokeRoam.app/Contents/MacOS/PokeRoam --self-test # macOS 로직 검증
python3 windows/main.py --self-test                # Windows 로직 검증
```

</details>

---

## 라이선스 & 면책

**MIT License** — [LICENSE](LICENSE) 참고. MIT 라이선스는 이 저장소의 오리지널 소스 코드에만 적용되며, 서드파티 상표·아트워크·데이터에 대한 권리를 부여하지 않습니다.

PokeRoam은 **비공식·비상업 개인 팬 프로젝트**이며 Nintendo, Creatures Inc., GAME FREAK inc., The Pokémon Company와 무관합니다. "Pokémon" 및 관련 명칭·캐릭터·이미지의 모든 권리는 각 권리자에게 있습니다.

- **포켓몬 8방향 도트 스프라이트:** [PMDCollab/SpriteCollab](https://github.com/PMDCollab/SpriteCollab) (CC BY-NC 4.0) — 런타임 온디맨드 캐시
- **포켓몬 메타데이터 · 진화 정보 · 5세대 움직이는 도트 · 아이템 스프라이트:** [PokéAPI](https://pokeapi.co) & [PokéAPI/sprites](https://github.com/PokeAPI/sprites)
- **4단계 등급 티어 밸런스 참고:** [PokéRogue](https://github.com/pagefaultgames/pokerogue)
- 본 프로젝트는 개인·비상업 용도로만 무료 제공되며, 권리자의 요청이 있을 경우 즉시 대응합니다.
