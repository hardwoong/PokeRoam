# 미니게임과 재화 수급 진행 기록

마지막 갱신: 2026-12-24

## 상태

| Phase | 내용 | 상태 |
| :--- | :--- | :--- |
| 1 | 분석, 공통 구조, 보상, 설정, 진입 메뉴 | 끝 |
| 2 | 수상한 방문객, 메타몽 | 끝 |
| 3 | 낚시, 나무열매 받기 | 끝 |
| 4 | 잠만보, 로켓단 열기구, 달리기 경주 | 끝 |
| 5 | 밸런스, 성능, 자동 시험, 문서 | 끝 (실제 화면에서 사람이 해 보는 확인은 남음) |

## 구조

- macOS 수치는 `Models/MiniGameConfig.swift`, Windows 규칙은 `windows/pokeroam/minigames.py`에 있음
- `Overlay/MiniGameManager.swift`: 게임, 연못, 이벤트의 주인. 마우스와 키 입력을 나눠 줌
- `Overlay/EventManager.swift` + `Services/EventScheduler.swift`: 언제 어떤 이벤트를 띄울지
- `Services/RewardManager.swift`: 보상 지급. `RewardTicket` 하나는 한 번만 지급됨. 실제 지급은 `GameStore.grantMiniGameReward`가 기존 `earnCoins`로 처리하고 바로 저장
- `Overlay/OverlaySession.swift`: 이벤트와 게임이 따르는 규약. 자체 타이머 없이 기존 30fps 루프가 진행시킴
- 이벤트나 게임이 쓰는 포켓몬은 `reserveActor`로 빌리고 `releaseActor`로 돌려줌 (`.scripted` 상태)
- 저장: `settings.miniGames`, `miniGameStats` 두 키 추가. 없으면 기본값

## 밸런스 근거

- 2026-12-22 저장 데이터 기준 평균 수입이 시간당 약 14.2코인이라 이것을 기준으로 정함
- 돌발 이벤트(2026-12-24): 방문객 10/25/50/150, 메타몽 15/21/30, 잠만보 20, 로켓단 25코인. 빈도를 1시간에 한 번으로 줄일 때 보상(3~5코인)을 그대로 둬서 너무 적다는 의견으로 올림. 성공하면 한 번에 평균 약 20코인
- 낚시: 한 번에 평균 2.1코인. 입질 2~5분 간격, 전부 잡으면 시간당 최대 약 35코인
- 입질 알림(2026-12-24): 메뉴바에 🎣(Windows는 트레이에 하늘색 느낌표), 누르면 바로 낚이고 결과가 앱 창 위에 보임. 알아채고 누를 수 있게 입질 시간을 5초에서 15초로 늘림
- 나무열매와 경주: 일일 기본 보상 60까지 100%, 120까지 50%, 그 뒤 10%. 누적 지급액의 차이로 정산하며 자정에 초기화
- 경주는 화면 가장자리에서 1대1로 진행하며 기본 보상은 10 / 6코인. 점프 2회 이상과 완주가 필요함
- 레벨업(2026-12-22): 토큰 경험치에 하루 구간 100/70/50/30% 적용(`EggTokenDiminishing.levelBrackets`, Windows는 `LEVEL_TOKEN_BRACKETS`). 하루 평균 3.4억 토큰, 9마리 기준으로 마리당 하루 6만 EP에서 3.9만 EP로 줄어듦. 시간 경과 경험치와 코인은 그대로
- 탐험 보상 낮춤(2026-12-22): 기본 코인과 진화 도구, 사탕 확률은 예전의 약 74%(6시간 최대 270에서 200, 처음에 40%로 낮췄다가 사용자가 너무 많이 깎았다고 해서 올림). 마릿수, 등급, 레벨, 타입 보너스는 곱하지 않고 더해서 최대 2.1배(`coinMultiplier`, Windows는 `expedition_coin_multiplier`). 마릿수는 아이템 확률에 영향 없음. 알 경험치는 그대로
- 탐험 타입 보너스(2026-12-22): 탐험지 8곳(`ExpeditionDestination.all`, Windows는 `EXPEDITION_DESTINATIONS`), 타입이 맞는 포켓몬 1마리당 코인 +10%, 진화 도구 확률 +5%p. 984종 모두 맞는 곳이 하나 이상 있음. 포켓몬 타입은 `pokemon_catalog.json`의 `types`이고 `scripts/build_catalog.py`가 PokéAPI 표에서 채움
- 포켓몬 상세페이지(2026-12-22): `UI/PokemonDetailView.swift`, 자료는 `Resources/pokedex_text.json`(`Models/PokedexText.swift`가 처음 열 때 읽음). 페이지 이동은 `PopoverUIState.detailStack`. Windows는 `windows/pokeroam/detail_view.py`, 설명 자료는 같은 JSON을 실행 파일에 함께 담음(`build_exe.bat`, `windows.yml`)
- 연못 그림(2026-12-22): EpicDay의 HGSS 풍 공개 타일을 조립한 `Resources/pond.png`(104x68 4장), Windows는 `windows/pokeroam/pond.png`에 같은 파일
- 거다이맥스 31종 도트(2026-12-22): `Services/FrontArt.swift`(Windows는 `windows/pokeroam/front_art.py`)가 PokéAPI 그림 1장으로 대기, 걷기, 깡총, 잠 동작을 만들고 붉은 테두리를 두름. 그림 번호는 `pokemon_catalog.json`의 `frontSpriteId`, 못 받으면 예전처럼 원래 도트로 보임
- 메가진화 49종 도트(2026-12-23): 전투 그림이 보통 도트보다 촘촘해 이질적이라 `Resources/forms`의 도트로 바꿈. `{도감 번호}_{폼}_walk.png` 30종은 걸음 4칸 x 방향 4줄(아래, 왼쪽, 오른쪽, 위), `_still.png` 19종은 왼쪽을 보는 작은 그림 1장, 이로치는 `_shiny`. 앱에 들어 있어 인터넷이 없어도 나옴. 나머지 메가 44종은 8방향 도트에 무지개 테두리만. 장크로다일, 한카리아스 Z, 히드런 이로치는 PokéAPI 그림의 색 차이를 옮겨 만든 것
- 상세페이지 그림 뒤집기(2026-12-24): 앞면은 도트, 누르면 공식 일러스트. Mac은 `PokemonFlipCard`(`UI/PokemonDetailView.swift`), Windows는 `FlipCard`(`detail_view.py`). 그림은 페이지를 열 때 PokéAPI에서 받아 저장 폴더의 `artwork`에 둠. 폼의 그림 번호는 `pokemon_catalog.json`의 `artworkId`이고 `scripts/build_catalog.py`가 채움. 한카리아스 Z와 메가싸리용의 이로치 일러스트는 PokéAPI에 없음
- 친구와 포켓몬 교환(2026-12-28): 서버에 `trades` 표와 `/api/trade` 주소가 새로 생겨 서버를 먼저 올려야 함(`schema.sql` 적용 뒤 배포, 예전 앱에는 영향 없음). 서버는 신청 하나를 수락, 거절, 취소, 만료 중 하나로 딱 한 번만 바꾸고, 답이 사라져 같은 요청이 다시 와도 같은 답을 줌. 앱은 요청을 보내기 전에 교환을 `state.json`의 `trades`에 먼저 적고(`PokemonTrade.swift`, `trades.py`), 끝날 때까지 내 포켓몬을 잠금. 포켓몬이 바뀌는 곳은 `finish`와 `_finish_trade` 한 곳. 교환만으로 진화하는 8종은 `evolvesWhenTraded`, 연결의 끈은 그대로. 시험은 `scripts/test_trade_server.mjs`, `MINIGAME_TEST_PART=trade`, `windows/tests/test_trades.py`(끊김과 재시작을 섞은 시험 포함)
- 닫힌 창의 그림(2026-12-28): SwiftUI는 닫힌 팝오버도 계속 그림. 창 안에서 움직이는 것은 `TimelineView` 대신 `OpenTimeline`을 써야 창을 닫을 때 멈춤. Windows는 `PokemonThumbLabel`의 `showEvent`와 `hideEvent`가 맡음. 시험은 `MINIGAME_TEST_PART=popover`
- 내 프로필 자동 갱신(2026-12-28): 예전에는 한 번 올린 뒤 3분 안의 변경을 버려서, 파티를 연달아 바꾸면 첫 변경만 친구에게 보였음. 지금은 포켓몬 목록(종, 폼, 이로치, 활동 여부, 순서)이 달라지면 2초 뒤 한 번에 올림(Mac `partyWatch`, Windows `_watch_party`). 올리는 중에 바뀌면 끝난 뒤 다시, 실패하면 60초 뒤 다시. 레벨은 10분마다 도는 확인 때 올라감. 친구 탭을 열면 친구 프로필을 새로 받음(30초에 한 번까지). 시험은 `MINIGAME_TEST_PART=upload`
- 친구 보유 포켓몬 모두 보기(2026-12-28): 활동 파티 말고 나머지를 프로필의 `box`에 짧은 글자로 담음(`25m12,6fs50~mega_0001`, Mac `FriendBoxCode`, Windows `encode_box`). 서버는 모르는 항목을 그대로 두고 6KB까지 받으므로 서버 코드는 그대로. 4,000자를 넘으면 레벨이 낮은 쪽이 빠짐. 화면은 `UI/FriendBoxView.swift`, `windows/pokeroam/friend_box.py`. `shareBox`가 비어 있거나 꺼져 있으면 활동 파티만 보냄. 처음에는 꺼짐(2026-12-29부터, 2.2.0에서 2.3.1까지는 새로 공유하면 켜졌음)
- 업데이트 버튼(2026-12-27): Mac은 `Services/AppUpdater.swift`, Windows는 `windows/pokeroam/updater.py`. GitHub 릴리스 `v버전`의 `-macOS-arm64.zip`, `-Windows-x64.exe` 파일을 받아 체크섬(릴리스 정보의 `digest`)을 확인하고 앱과 자리를 바꾼 뒤 다시 켬. 그래서 릴리스 파일 이름의 끝부분은 바꾸면 안 되고, `version.json`은 릴리스를 연 뒤에 main에 올려야 함. 시험은 `bash scripts/test_update.sh`(Mac), `windows/tests/test_updater.py`, `windows/tests/update_exe.py`(빌드한 exe)
- 자동 업데이트(2026-12-28): 설정의 체크박스(`autoUpdate`, 처음에는 꺼짐). 새 버전을 미리 받아 두고, 창이 닫혀 있고 게임, 낚시, 이벤트, 교환이 없는 상태가 5초 간격으로 두 번 이어지면 바꾸고 다시 켬. 새 앱이 켜지지 않아 옛 앱이 돌아와도 되풀이하지 않게 버전마다 한 번만 다시 켬(`autoUpdatedTo`). 받기에 실패하면 1시간 뒤 다시. Mac은 `AppUpdater.updateIfAutomatic`, Windows는 `tray_ui.py`의 `_update_if_automatic`
- 보유 탭(2026-12-28): 도감처럼 4칸 격자. 줄마다 있던 버튼은 상세페이지 맨 위로 옮김. Mac은 `UI/OwnedPetViews.swift`, Windows는 `owned_view.py`
- 보유 탭 정렬(2026-12-30): 세대별(처음 값, 세대마다 끊고 도감번호순), 레벨순, 최근순. 설정 `ownedSort`에 저장. 화면에서만 정렬하고 `owned` 순서는 그대로 둠(활동 중인 첫 포켓몬이 대표라서). Mac은 `Models/OwnedSort.swift`, Windows는 `owned_view.py`의 `owned_groups`
- 합체(2026-12-28): 큐레무, 네크로즈마, 버드렉스. 규칙은 Mac `Models/Fusion.swift`, Windows `fusion.py`. 합체한 상대는 `owned`에 그대로 있고, 모습이 바뀐 쪽만 `fusedPartnerId`로 상대를 기억함. 그래서 이 항목을 모르는 예전 버전으로 저장해도 둘 다 남고, 다시 읽을 때 `repairFusions`가 짝이 맞지 않는 합체를 풂. 도구는 `inventory.evoItems`에 1개로 두고 줄이지 않음(진화 도구 26종과 목록은 따로). 모습 정보는 `scripts/build_catalog.py`의 `FUSIONS`. SpriteCollab에 없는 4종(네크로즈마 둘, 버드렉스 둘)은 `Resources/forms`의 `_walk` 그림(12/31에 작은 그림 1장에서 걷는 도트로 바꿈). 시험은 `MINIGAME_TEST_PART=fusion`과 `tests/test_fusion.py`
- 기타 상점과 테오키스 운석(2026-12-30): 상점에 세 번째 탭을 만들고 진화용이 아닌 영구 도구(`keyItems`, Windows `KEY_ITEMS`)를 모음. 폼 이름은 원작 그대로이고, 운석 4종으로 나눠 파는 것과 값 500코인은 이 앱에서 정한 것. 규칙은 Mac `Models/FormChange.swift`, Windows `form_change.py`, 모습 정보는 `scripts/build_catalog.py`의 `FORM_CHANGES`. 바뀐 폼을 `unlockedFormIds`에도 적는 것은 교환할 때 서버가 그 목록으로 원하는 폼인지 확인하기 때문. 이 폼을 모르는 예전 버전에서는 보통 테오키스로 보임. 시험은 `MINIGAME_TEST_PART=fusion`과 `tests/test_form_change.py`
- 오리진폼과 후파(2026-12-31): 큰백금옥(기라티나), 큰금강옥(디아루가), 큰백옥(펄기아), 굴레의항아리(후파). 도구 하나로 바꾸고 되돌림(테오키스와 다른 점). 도구와 폼 이름은 원작 그대로이고 값 1,000코인은 이 앱에서 정한 것. 코드는 테오키스와 같은 파일의 `formItems`, Windows `FORM_ITEMS`. 비추는거울(토네로스, 볼트로스, 랜드로스, 러브로스의 화신폼과 영물폼)도 같은 방식. 녹슨검(자시안 검왕)과 녹슨방패(자마젠타 방패왕)도 같음. 토네로스와 볼트로스 영물폼은 SpriteCollab에 없어 `Resources/forms`의 `_walk` 그림(Pokémon Essentials용 Generation 9 Resource Pack의 오버월드 도트를 반으로 줄인 것)
- 알부화캡슐토이(2026-12-31): 일반 상점에서 사면 바로 알 경험치 10%(12,000 EP). 파티 경험치에는 더하지 않음(`addProgressEP`의 `eggOnly`, Windows `egg_only`). 하루 3개는 `rotoHatchDay`와 `rotoHatchCount`로 셈. 이름과 그림은 원작 그대로이고, 값 100코인과 하루 3개는 이 앱에서 정한 것. 알 하나를 통째로 사는 값(1,000코인)이 부화, 중복, 박사님 코인을 더한 것보다 비싸야 함
- 탐험세트(2026-12-31): 탐험을 동시에 최대 3팀. 첫 팀은 예전 그대로 `activeExpedition`에, 나머지는 `moreExpeditions`에 저장하고 코드에서는 둘을 합친 `expeditions`를 씀. 그래서 예전 버전으로 열어도 첫 팀은 남음. 산 개수는 `inventory.evoItems["explorer-kit"]`(예전 버전이 지우지 않는 자리). 코인이 너무 벌리지 않게 한 탐험지에는 한 팀만 감. 이름과 그림은 원작(다이아몬드, 펄) 그대로이고 값 3,000코인과 8,000코인은 이 앱에서 정한 것
- 컴퓨터를 켜면 자동으로 실행(2026-12-30): 처음에는 꺼짐. 체크 표시는 저장값이 아니라 OS에 등록된 상태를 보여 줌. Mac은 `Services/LoginItem.swift`(SMAppService), 업데이트로 앱 코드가 바뀌어 등록이 풀렸을 때만 다시 등록함. Windows는 `autostart.py`(레지스트리 Run)
- 상세페이지 뒤로가기(2026-12-24): 진화체를 오가도 페이지가 쌓이지 않아 한 번에 돌아감. 내 포켓몬 페이지만 밑에 남음

## 시험 방법

- `bash scripts/run_dev.sh`: 저장을 `.build/dev-home`에 분리한 개발 빌드. 설정(오른쪽 위 톱니바퀴)에 강제 실행 패널. 친구 서버에는 연결하지 않음
- `bash scripts/run_dev.sh --minigame-test [그림 폴더]`: 창 없이 자동 시험
- `MINIGAME_TEST_PART=events|games|forms|fusion|soak`로 나눠 돌릴 수 있음

- `MINIGAME_TEST_PART=offline bash scripts/run_dev.sh --minigame-test`는 캐시에서 가능한 방문객을 확인함. 엄격한 전체 검사는 희귀도별 이미지가 필요함
- Windows의 `tests/test_minigames.py`는 Qt 없이 규칙과 저장을 검증함. `tests/test_desktop.py`는 PySide6가 필요함
- Windows 자동 검사 `.github/workflows/windows.yml`은 Qt 화면, 입력 및 실행 파일 빌드를 검사함

## 남은 일

1. 실제 화면에서 확인: 키보드 초점, 모니터 두 대, 전체 화면, 잠자기 뒤 복귀
2. 방문객 성공률: 설정의 통계를 보고 50%에서 많이 벗어나면 `visitorTiers`의 시간 조정
3. Windows용 7종을 구현함. 실제 Windows Qt 입력, 창 배치 및 패키징은 Windows 환경에서 확인 필요
4. 직접 그린 임시 도트 교체: `Overlay/PixelArt.swift`의 찌, 장화, 상자, 열기구, 집게, 트랙, 허들
