# Group-1 Claude Harness

이 저장소는 issue-first workflow를 사용합니다. Claude Code는 새 기능, 버그 수정, 개선, 리팩터링, 동작 변경을 시작하기 전에 이 하네스를 따라야 합니다.

## 게임 정보 (방과 후)

2D 탑다운 공포 방탈출, Godot 4.6. 주인공 이설이 국어책을 가지러 밤의 학교에 들어가 실종 사건의 진실과 마주친다.
적대자는 괴물이 아니라 **수위 박종태**다. **작년** 딸 박시우(이설과 같은 반)가 학교폭력 끝에 교내에서 추락했고 학교가 '사고'로 덮자, 올봄부터 스스로 '심판'을 집행한다. 실종은 **셋**(강유진 3월·임나연 6월·조민혁 오늘 방과 후)이고 학교는 가출·무단결석으로 덮었다. 이설은 시우의 괴롭힘을 보고도 말하지 않은 **방관자**이고, 수위의 명단 넷째 자리에 있다. 주제는 **침묵과 말하기**(스토리 v2, `docs/story-v2.md`). "다섯"·"여섯 번째"·"10년"은 v2 전 설정이다 — 새 문구에 쓰지 말 것.

- **현재 스토리는 `docs/story-v2.md`**(단일 시간선·방관자, 2026-12-16 확정)가 기준이다. 구현 기준 정리는 `docs/story-current.md`.
- 기획서 원문: `docs/story.md`(구글 문서 사본 — 대사·지문 원문 + 구현이 기획서와 갈라진 지점). 원본 https://docs.google.com/document/d/1c8rXO7bLU_HvOPKYClmRSG2P97Vloo7maXblYMaQ70E — 원본이 바뀌면 사본도 갱신할 것.
- 전체 스펙과 4단계 작업 계획은 이슈 #137(epic). 스토리 작업 전에 먼저 읽을 것. 1~4단계는 끝났고 옥상 씬은 계획 없음.

### 이 문서와 `docs/dev-notes.md`

이 파일에는 **규칙·함정·같이 고쳐야 하는 곳**만 적는다. 결정마다의 배경 — 실측 수치, 시도했다가 실패한 방법, 사용자가 거절한 시안 — 은 `docs/dev-notes.md`에 이슈 번호와 함께 있다(#902 전의 CLAUDE.md 전문을 그대로 옮긴 기록).

- **어떤 시스템을 고치기 전에, 그 파일 이름·상수·이슈 번호로 `docs/dev-notes.md`를 grep해 해당 항목을 읽을 것.** 특히 여러 번 실패한 기록이 있는 것: 복도 바닥 장식(다섯 번), 플레이어 걷기 애니메이션(#365~#387), 수위 발소리(네 갈래), 점프스케어 소리(다섯 번), 수위 접근 화살표(#739), 바닥 텍스처(#725~#733), 소지품 창·메뉴 시안.
- 새 결정을 하면 배경은 dev-notes 해당 항목에 덧붙이고, 여기에는 규칙 한 줄만 더한다. 이 파일을 다시 역사로 채우지 말 것.
- `AGENTS.md`(Codex 하네스)는 게임 정보를 이 파일로 넘기고 하네스 절(Issue-First Rule부터 끝까지)만 같은 글자로 갖는다(#907). **하네스 절을 고치면 `AGENTS.md`도 같이** 고친다. 게임 정보는 여기만 고치면 된다.

### 씬 흐름

main_menu → intro(프롤로그, `scripts/ui/intro.gd`의 `SCRIPT_NODES`: `street`→`back_gate`) → main(본편: **4층 미술실** → 3층 → 2층 → 1층 현관 → **운동장(0층)**) → ending → ending_result(#636) → main_menu

- **4층 미술실은 조작 구간이다**(#405). 수위가 문 밖에서 말하는 것도, 숨는 것도, 단서를 찾는 것도 플레이어가 한다. 5층은 없다(#405).
- 현관을 열면 엔딩이 아니라 운동장으로 나간다(#356). 정문(`FrontGate`, `front_gate.gd`, 닿으면 자동)이 엔딩 컷신으로 넘긴다. **엔딩 판정은 현관에서 메타에 실어 둔다** — 정문은 다시 묻지 않는다. 층 관리자를 못 찾으면 곧바로 엔딩으로 간다.
- **컷신 장면 배경**(#430 프롤로그, #642 엔딩): `SCRIPT_NODES`의 선택적 `background` 키를 `_apply_scene()`이 `SceneBackground`(TextureRect)에 끼운다. 지금은 프롤로그 두 장면·엔딩 모든 장면에 그림이 있다.
  - 배경이 있으면 장소 캡션(`SceneCaption`)을 감춘다. 교체는 `FadeRect`가 화면을 다 덮은 뒤에 일어난다(`_go_to()`의 순서 — 바꾸면 그림이 눈앞에서 튄다).
  - `SceneBackground`는 `Background`(검은 ColorRect) **뒤**, `SceneCaption` **앞**에 선언한다. 먼저 선언된 형제가 먼저 그려진다 — 선언 순서가 곧 레이어다.
  - `stretch_mode = 6`(cover)라 비율이 다르면 잘린다. **새 배경은 16:9로** 뽑고 중요한 것은 세로 가운데에 둔다 — 엔딩 자막이 아래 380~798px에 깔리고 `Shade`가 아래 509px을 덮는다(프롤로그 두 장은 4:3이라 위아래 150px씩 잘린다).
  - 프롤로그 배경 두 장은 손실 WebP로 임포트한다(#854, `.import`의 `compress/mode=1`). **엔딩 배경에는 걸지 않는다**(도트 경계가 뭉개진다).
  - 엔딩 배경은 `tools/gen_ending_backgrounds.py`가 원본(`assets/backgrounds/source/*_design.png`)을 400x225(뷰포트 1600x900의 정수 약수)·40색 팔레트(**빈도의 제곱근** 가중 — 빈도 그대로면 유일한 광원 색이 사라진다)로 줄여 정수 4배로 굽는다. 새 그림은 `JOBS`에 한 줄 + `.import` 커밋.
  - 엔딩 장소 여섯: 현관·정문·집·경찰서·복도·교실(#647~#658). 교실만 밝은 그림이다(의도). 어른들의 일 3번은 취재진 없는 정문 그림을 쓴다(사용자 결정).

### 구조와 생성물

- `scenes/main/main.tscn` = 조립 씬: Darkness(CanvasModulate), Background(층 씬 인스턴스), Player, GameState, HUD, UI(FloorLabel·FadeRect), PauseMenu, WallFade. 루트 스크립트 `scripts/game/floor_manager.gd`가 층 전환·시작 힌트·페이드·체크포인트를 맡는다.
- **층 씬은 전부 생성물이다** — `scenes/background/school_floor_1~4.tscn`·`school_yard.tscn`은 `tools/gen_floors.py`가 만든다. **손으로 고치지 말고 표(LAYOUT·PLACEMENT·CLUE_SITES·POS_OVERRIDE 등)를 고친 뒤 재생성한다.** `scripts/game/clue_sites.gd`도 생성물이다.
- 상태: `scripts/game/game_state.gd` — 인벤토리(최대 5개), 플래그(`set_flag`/`has_flag`), 체크포인트(static). 층 씬이 다시 로드돼도 유지된다. `GameState`는 `main.tscn` 안의 노드라 **씬을 떠나면 사라진다** — 컷신 전용 씬을 따로 만들 수 없는 이유이고, 엔딩으로는 `SceneTree` 메타로 넘긴다.
- 층 씬 안의 노드는 조립 씬을 경로로 모른다 — `hud`·`game_state`·`player`·`floor_manager` **그룹으로 찾는다**.

### 층 도면 (`gen_floors.py`)

- **2·3층 2280×1540**: 북쪽 교실 6칸 → 북쪽 복도 → 중간 띠(좌: 계단실·화장실 / 우: 창고, 사이 남북 통로) → 남쪽 복도(180px) → 남쪽 특별실동(깊이 340). 그 아래는 없다(#702·#710). 북쪽 교실 x는 9칸 기준 상수(`NORTH_FULL_W`/`NORTH_COLS`)에 고정이다.
- **1층 1900×1140**(`build_floor1()`, 자기 상수 `F1W`·`F1H`·`F1_TOP_*`·`F1_COR_*`·`F1_BOT_*`): 상단 보건실·교무실·교장실 → 복도 180 → 하단 계단실·남녀화장실·현관 로비·수위실. **계단은 하단 띠 왼쪽 끝 하나뿐**이다. `_arrive_on`이 계단실 **위쪽**에 도착 지점을 잡으므로 계단 위가 복도여야 한다. 현관 로비는 방이다(키 `Entrance` — `PLACEMENT`·`prop_kind`가 그 키를 쓴다). 1층 복도는 `x1_of`로 1층 폭에서 끊는다.
- **4층 도입부 1800×1000**(`build_intro()`): 미술실 + 미술 준비실뿐. 아래 "4층 도입부" 참조.
- **운동장 3400×1700**(`build_yard()`, 0층): 아래 "운동장" 참조.
- `build_floor1`·`build_intro`·`build_yard`는 `build_common`을 안 쓰지만 **노드 규약과 그리기 순서는 그대로 지킨다** — 검사 스크립트들이 그 이름으로 읽는다.
- **같이 고쳐야 하는 곳**
  - 2·3층 크기: `player.tscn`의 카메라 `limit_*` + `floor_manager.DEFAULT_BOUNDS` + `FLOOR_BOUNDS[2]`(`verify_floor_reach.check_camera`가 대조).
  - 층마다 다른 크기: `floor_manager.FLOOR_BOUNDS[층]`이 덮어쓴다. 운동장 `YW/YH`·`YARD_ARRIVE`는 `verify_stairs`가 대조.
  - 1층 좌표: `floor_manager`의 `STAIRS[1]`·`FLOOR_BOUNDS[1]`, `verify_floor_reach`의 시드, `verify_progression`·`verify_hiding_spots`의 계단 도착 지점(넷).
  - 계단 상수는 `gen_floors.py`와 `floor_manager.gd` 두 곳에 있다(`STAIRS`·`NO_STAIRWELL`·`STAIR_B`·`MAX_FLOOR`). `verify_stairs`가 대조한다.
  - 띠 높이: `gen_floors`의 띠 상수·`STAIR_B`, `floor_manager`의 `STAIR_B`·`DEFAULT_BOUNDS`, `player.tscn`의 `limit_bottom`.
- **`POS_OVERRIDE`는 손으로 적는 절대 좌표라 방을 따라 움직이지 않는다**(#691). 방을 옮기면 같이 옮길 것 — 옆방에 떨어져도 도달성 검사는 통과한다. `verify_progression.check_placement_rooms()`가 `PLACEMENT`의 방 안에 있는지 본다.
- **계단**: 2·3층은 좌측 `(300,720)~(740,1000)` 하나(`NO_STAIRWELL = {2: {1}, 3: {1}}`), 1층은 `(20,720)~(460,1120)`. 가운데 난간으로 반 분할(왼쪽 = 위층▲, 오른쪽 = 아래층▼). 트리거·도착점은 층별 `STAIRS` 사각형에서 계산한다. `STAIRS[2]`의 계단 B 사각형은 인덱스 때문에 남긴다(빼면 도착 지점이 밀린다). **`MAX_FLOOR`는 3**(4면 빈 `STAIRS[4]`를 인덱싱해 죽는다). `floor_manager.ARRIVE_OVERRIDE`(지금 비어 있음)는 `verify_stairs._check_arrive_override()`가 본다.
- **계단 자물쇠**: 층별 열쇠 `stair_key_N`(소모형, 그 층 계단 전부 개방). **1층에는 자물쇠·열쇠가 없다**(#396) — 열쇠만 지우고 자물쇠를 남기면 열 수 없는 문이 되고 2층으로 되돌아갈 길이 막혀 히든 엔딩이 닫힌다. 4층에는 계단이 없다.
- **모든 방은 축정렬이다**(#265). 사선 방을 되살리려면 벽 장식·환풍기·줄눈 등의 "사선 건너뛰기" 특례를 되살려야 한다.
- **방 사이 틈을 남기지 않는다** — `NORTH_GAP=0`, `close_gaps()`(1층 `_close_floor1()`). 200px 넘는 간격은 통로일 수 있어 둔다. 1층 하단 띠는 깊이를 통일한다.
- **걸을 수 없는 빈 공간은 실체로 메운다** — 벽으로 막기만 하면 안쪽 칸이 수위 스폰 후보가 된다. 건물 밖은 `fill_void()`, 방도 복도도 아닌 띠 구간은 `add_infill()`(통로로 이어지는 구간은 `ground_band_gap()` 마루, 나머지는 `fill_band_gap()`).
- **아무 데로도 안 이어지는 복도를 만들지 않는다**(#702) — `has_bottom_band()`가 하단 띠에 방이 없으면 하단 복도·띠를 안 만들고, 복도 끝은 마지막 방에서 끊는다(`bottom_corridor_end()`, `x1_of`). 방이 양쪽에 붙는 복도는 180px이어야 한다(사물함이 양쪽에 붙는다).
- **기능에 비해 큰 방은 줄인다**(#761) — 북쪽 띠 부서실은 `NORTH_DEPTH`로 얕게(외벽 쪽을 깎고 메움, 외벽에 안 닿는 방은 `Scene.inner_rooms`라 창이 없다).
- **벽 규약**: 두께 16px, 방 문 폭 110px(방 중심 y<900이면 아래변, 아니면 위변). 벽은 충돌(`WC_`) + 시각(`WV_`) + 광원 차단(`Occ_`/`LO_`) 3종 세트 — 고치면 셋 다(`verify_scenes`가 벽↔차단체 1:1을 본다).
  - 가로 벽에만 3단(윗변 하이라이트 `WH_` / 앞면 `WF_` / 그림자 `WS_`)과 **앞면 충돌 `WB_`**(`WallBases`, 광원 차단 없음)을 낸다. `WallBases`는 `interact_marks`의 `RAY_PASS`에 들어가고 `verify_props`는 벽으로 안 센다.
  - **`WALL_FACE`(34)는 플레이어 스프라이트에서 나온 값이다**(#544) — 스프라이트가 캡슐 위로 49px 뻗으므로 벽이 보이는 높이(16 + 34)가 그 이상이어야 벽에 붙었을 때 머리가 뒷방으로 안 넘어간다. 스프라이트·캡슐을 바꾸면 다시 잴 것. 바꾸면 도달 격자·수위 격자·통로가 같이 움직이므로 검사 7종을 다시 돌린다. 방 안 벽면 띠(창문·커튼·게시판)와 복도 사물함 `base = cy0 + WALL_FACE`도 이 값을 쓴다.
  - 벽 앞면은 Haunted School 크림색 벽 아랫부분 그림(`hs_wall_face`, #727) — UV는 가로만 월드 좌표.
  - 벽 톤은 어둡게(`C_WALL`). 기둥은 벽보다 어둡게.
- **노드 예산은 층당 4500개 안쪽**(#301 실측 근거는 dev-notes). 또 올릴 일이 있으면 다시 재서 표를 갱신할 것.

### 그리기 순서·레이어·조명

- 층 씬: `Floor` → `Ground`(복도 마루) → `Rooms`(방 바닥) → `RoomMarks` → `Props` → `Stairwells` → `Structures`(벽·계단 시각) → `TallProps` — **전부 레이어 0**(#307). 그 위에 `WallGlow`(CanvasLayer 1: 방 이름·상호작용 표시·문), `WallFade`(1, 시야 마스크), 플레이어 시각(2), HUD(3)·UI(3, UI가 뒤라 위), PauseMenu·ChoiceLayer(4), Jumpscare(5).
  - **선언 순서가 곧 레이어다.** `Structures`는 `Stairwells` 뒤에 선언한다(앞이면 벽이 집기 밑에 깔린다).
  - **CanvasLayer 안의 것은 어둠(`CanvasModulate`)도 손전등도 안 받는다.** 그래서 벽은 레이어 0이고(시야 밖에서 안 보이게), 문(`Door_`·`SDVis_`)과 계단 자물쇠 배리어만 `WallGlow/Doors`에 있다(#318·#359 — 복도에서 문 위치는 보여야 한다). 문짝의 광원 차단체는 층 씬 루트에 남는다.
  - `Structures` 경로를 아는 곳이 셋이다: `sliding_door.gd`의 `leaf_visual`, `janitor.gd`의 문 시각 조회, `verify_janitor_route.py`.
  - CanvasLayer 안의 폴리곤은 텍스처 설정을 물려받지 못한다 — `CANVAS_ITEM_ROOTS`(`WallGlow/Doors` 등)에서 `poly2d()`가 직접 적는다.
- **바닥에 그리는 것(`FM_`, `sc.floor_mark`)과 벽·가구에 붙는 것(`PD_`, `sc.decor`)은 레이어가 다르다.** 가로 벽에 걸리는 장식(창문·커튼·게시판·스피커·환풍기)은 앞면 위에 오도록 `WD_`(`sc.wall_decor`)로 낸다.
- **높이 단서가 없으면 물건으로 안 읽힌다**(#289). **복도 바닥에는 아무것도 놓지 않는다**(#271·#274·#277 — 다섯 번 넣었다 다섯 번 걷었다. 되살리고 싶으면 dev-notes를 먼저 읽을 것). 복도를 채우는 것은 벽에 붙는 것(사물함·게시판·소화전)뿐이다. 바닥 디테일은 폴리곤이 아니라 타일 **무늬**로 낸다. 자리마다 다른 흔적은 낼 수 없다(무늬는 반복된다).
- **조명**: `CanvasModulate`는 **완전한 검정**(#307), 광원은 플레이어 손전등(`PointLight2D`, 그림자 켬, energy 1.3). 1층·운동장만 예외(아래).
  - **시야 마스크**(`WallFade`, `wall_fade_mask.gd`): scale 2 → 195px까지 투명, **389px에서 완전히 검다**. 스프라이트가 화면 대각선(734px)보다 커야 하므로 scale을 1024px 밑으로 내리지 않는다. 연출·배치가 이 389px에 묶여 있다(도입부 수위 동선 등).
  - **창문 달빛은 진짜 광원**(`sc.window_light()` → `Lights`, #274) — 폴리곤으로 흉내 내지 않는다. `WallGlow`에 두면 아래 레이어를 못 비춘다. 그림자를 켠다. `MOON_ENERGY`(1.25)가 손전등을 넘지 않게. **복도에는 광원을 두지 않는다**(#74).
  - **달빛은 볼 수 있을 때만 켠다**(#292, #849) — `room_lights.gd`의 방마다 Area2D 묶음. 플레이어가 방 안이거나, 문이 열렸고 **문 틈이 플레이어에게서 광선으로 보일 때**만 켠다. 광선은 집기·`WallBases`·플레이어·수위를 뚫는다.
  - **접촉 Area2D의 `collision_mask = 1`은 벽·집기·문짝 StaticBody2D까지 잡는다** — 반드시 `CharacterBody2D`만 세고 `janitor` 그룹을 거른다(`room_lights`·`sliding_door`·`proximity_reveal`·`pickup_item` 모두 이 함정을 겪었다). 방 감지에 `CollisionPolygon2D`를 쓰지 말 것(검사기가 벽으로 센다) — `CollisionShape2D` + `RectangleShape2D`.
  - **1층은 조금 밝다**(#498) — `FLOOR_DARKNESS`·`FLOOR_FADE_SCALE`(1층 어둠 (0.16,0.16,0.20)·마스크 2.6). 밝음의 출처는 현관 빛 `EntranceLight`(로비 광원 묶음 `always_on`)이고 손전등을 크게 넘기지 않는다.
- **상호작용 표시**(#301, `WallGlow/Marks`, `interact_marks.gd`): 가까이 가야 보인다(210px부터). **시야 광선으로 가린다**(#343, `require_line_of_sight`) — 벽·닫힌 문짝이 막고 집기는 뚫는다. 은신처 표시만 면제(`LOS_EXEMPT`). 방 이름(`Labels`)·문(`Doors`)은 거리만 본다(300/420px).
  - 색이 종류다: 호박색 진행 필수 / 청록 은신처 / 흐린 회청 그 밖. 미닫이문엔 표시가 없다.
  - **표시를 몸(StaticBody2D) 안에 두지 말 것**(#359) — 자기 몸에 광선이 막혀 영영 안 켜진다.
  - 표시는 CanvasLayer 안이라 임자의 자식이 될 수 없다 — 이름 `Mark_<임자>`로 임자를 찾는다. **폴리곤은 원점 기준, 자리는 `position`**(절대 좌표면 거리 계산이 다 빗나간다).

### 방 집기 (`add_props()` 등)

- 노드 갈래: 충돌 `PC_`(StaticBody2D `PropBodies`) + 시각 `PV_` 한 쌍 / 충돌 없는 벽 장식 `PD_`(집기와 겹치면 안 됨) / 집기 위 소품 `PT_`(어느 집기 안에 온전히 들어가야 함) / 키 큰 그림 `PW_`(`tall_prop`, 지금 안 씀). 집기에는 광원 차단체를 달지 않는다. `verify_props`가 전부 본다.
- 교실 `_classroom()`: **가로 배치**(칠판 왼쪽 벽, 학생은 왼쪽을 본다). **통로 세 갈래를 먼저 잡고**(방 중심 가로 통로, 창가 통로 `CLASS_WIN_LANE`, 문→창 세로 통로) 남는 자리에 책상. 벽에서 `CLASS_EDGE` 안쪽이 집기 자리, 그 바깥 띠는 장식 전용. 장식 앵커는 벽면 방향을 따른다.
- 교무실·부서실 `_office()`: 마주 붙인 책상 섬(열은 짝수), 옆벽 `OFFICE_SIDE`(150)를 남긴다. 단서 여유 `OFFICE_CLUE_CLEAR`(62)는 통로 폭(46)보다 넉넉해야 한다. 부장 책상은 섬과 사이에 `OFFICE_WALK`가 안 남으면 비킨다. 은신처를 두지 않는다(옆벽이 찬다).
- 그 밖의 방은 `prop_kind()` + `PROP_SPECS`(좁으면 `PROP_MIN_W/H`까지 줄어든다), 부속은 `add_room_fixtures()`. 휑한 방은 `LINING` + `_line_walls()`로 벽 줄을 세운다(#755). 화장실은 칸이 오른쪽 벽을 먼저 잡는다 — **놓는 순서가 우선순위다**. 대변기 칸 크기는 충돌 캡슐 기준이고 깊이 상한은 `CUB_MAX_DEPTH_RATIO`.
- 집기 위 소품은 `add_clutter()`가, 집기 조사(`Exam_*`, 진행 무관)는 `add_examine()`이 **이미 놓인 집기를 훑어** 붙인다. 이름 해시로 골라 재생성해도 같다. 조사는 방마다 `EXAMINE_PER_ROOM`(2)개, 같은 문구 중복 없음. 문구는 `EXAMINE_LINES[(집기 색, 방 종류)]`. 바닥에 흩뿌리지 않는다.
- 창가 조사(`Window_*`)는 **방마다 하나**, 대사는 `WINDOW_LINES`. 창가·집기 조사는 `verify_props`의 `CLUE_CLEAR` 검사에서 뺀다.
- **미닫이문**(`add_sliding_doors()` + `sliding_door.gd`): 플레이어는 E로 여닫고 수위는 그냥 지나간다. 루트가 Area2D(layer 2 + mask 1, 수위는 그룹으로 거름). 패널 폴리곤은 절대 좌표. 문짝에 광원 차단체가 붙는다(이름 `<방키>DoorCollision`으로 1:1 검사 편입, 두께는 벽 전체, 스크립트는 타입으로 찾는다).
  - **`SDPanel*`은 막힌 것으로 세지 않는다** — 이 예외가 `janitor.gd::_collect_blockers`, `verify_floor_reach.py`, `verify_janitor_route.py`, `verify_hiding_spots.py` **네 곳**에 같은 이름 규칙으로 있다.
  - 수위가 문을 지날 때 `Sfx`를 울리지 않는다(#609, 위치 없는 소리라 맵 반대편에서도 들린다) — `janitor.tscn`의 `DoorSound`가 맡는다.
- **은신처**는 전부 `EXTRA_HIDING`(층별 손배치)에 있다. 종류마다 색·크기(`HIDE_KINDS`). **벽에 붙이고**(#342) 노드 중심은 `HIDE_STANDOFF`(22) 띄운다. 방 안 자리는 그 방에 몇 개인지로 정한다(층 순번으로 나누면 다른 것까지 밀린다). 깊은 방은 `HIDE_POS`로 통로 높이에. 은신처를 늘리면 집기가 준다(`clue_pts`). 고치면 `verify_hiding_spots.py`.

### 그림·텍스처

- **도트 에셋은 재질과 오브젝트 두 갈래**(`tools/gen_tiles.py`). 재질(`PATTERNS`, 바닥·벽)은 월드 좌표 UV로 이어붙고, 오브젝트(`OBJECTS`)는 물건마다 로컬 UV로 늘린다. 대응표 `TEX`(재질)·`SPRITE`(오브젝트, 우선). `SPRITE_SIZE`(32) = `gen_tiles.OBJ`.
  - 규약: 무늬 최소 단위 월드 2px(`DOT`), 평균 휘도 `MEAN`(0.78)과 `gen_floors`의 `1/TEX_MEAN` 게인은 같이 고친다(조명 튜닝 #74 보호), 바닥 타일 256(`FLOOR`, 칸 32px)·벽/얇은 장식 16(`SMALL`), **면 두께보다 큰 타일을 쓰지 말 것**, 무늬 칸 크기는 `SUB` 기준, 칸 크기는 16의 약수. `TEX`에 없는 타일은 굽지 않는다.
  - `solid_obj()`가 오브젝트에 높이 단서(윗변·앞면·접지 그늘·옆면)를 준다. `shade_jitter()`는 **텍스처를 고른 뒤에** 건다(색 문자열이 표 열쇠다). 벽·바닥엔 안 건다.
  - **색 문자열이 `SPRITE`·`TEX`의 열쇠다** — 같은 이름을 아래에서 다시 정의하면 나중 값이 이겨 조회가 빗나간다(미술실 색은 `SPRITE` 표보다 앞에서 정의). 전용 색(`C_X_*`·운동장 색 등)은 실내 색과 값이 달라야 한다.
  - 새 타일·그림을 구우면 **Godot `--import`** — `.import`가 없으면 씬이 통째로 로드에 실패하는데 정적 검사 7종은 통과한다.
- **외부 그림**(출처·조건은 `CREDITS.md`, 가공은 `tools/import_ext_sprites.py --haunted … --horror …`):
  - 책상·의자(Haunted School `hs_*`, 1배), 벽 앞면(`hs_wall_face`), 일부 방 바닥(`EXT_FLOOR`, `TEX`보다 우선, `EXT_FLOOR_TINT`로 어둡게 누름), 사물함·신발장(Top Down Pixel Art Horror `hr_*`, `WALL_ART_TINT`로 누름).
  - **복도·교실·미술실 바닥은 절차 무늬다**(#733, 사용자가 캡처 비교로 골랐다). 바닥을 또 바꾸면 캡처를 나란히 보여 주고 고르게 할 것.
  - **새 외부 팩은 "AI" 조항부터 읽을 것**(#791 — Darklight 팩을 그래서 걷어냈다).
- **자체 가구 그림**(`tools/gen_furniture_sprites.py` → `assets/sprites/furniture/`, #791): 크기는 `SIZES`가 쥐고 배치가 그림 크기로 집기 상자를 잡으므로(`ext_size()`) 크기를 바꾸면 검사 7종. 정수 2배(`EXT_SCALE`). `ext:`·`wall:` 접두 규약(`_wall_art()` — 세로로 긴 상자는 옆모습, 그림은 늘리지 않고 되풀이). `ext/`와 `furniture/`에 같은 이름이 있으면 생성기가 멈춘다.
- **단서 그림은 단서마다 다르다**(`CLUE_ART`, #723, 2배 `CLUE_ART_SCALE`). story_objects의 `<이름>Visual`을 갈아 끼운다. 종이류 Visual은 아직 지운 `10_note`를 적고 있어 `CLUE_ART`에서 빼면 `gen_floors`가 멈춘다(#900).
- **도트 스프라이트 생성기**(전부 표준 라이브러리·결정론적, 원본은 `assets/sprites/source/`(`.gdignore`)): 열쇠 `gen_key_sprite.py`(공용 `read_png`/`write_png`/`bake_cell`), 잉크통·비커 `gen_item_sprites.py`, 2층 머리 `gen_eye_key_sprite.py`(맵 그림 `head_top` + 클로즈업 `eye_key`), 수위 `gen_janitor_sprites.py`, 점프스케어 얼굴 `gen_jumpscare_sprite.py`, 플레이어 `gen_player_sprites.py`. 그림을 바꾸면 해당 생성기 → `gen_floors.py` → (새 PNG면) `--import`. 그림 한 장 스프라이트의 ext_resource는 `SPRITE_TEXTURES`가 선언한다.
- 컷신 스탠딩(#280): `subtitle_dialogue.gd`의 `PORTRAITS`, `assets/portraits/`. **컷신 인스턴스에서만** `portraits_enabled`. 오른쪽에 서고 자막 오른쪽 여백(`PORTRAIT_TEXT_MARGIN`)은 화자와 무관하게 늘 비운다. 말하지 않을 땐 끄지 말고 어둡게. 원본은 알파 경계상자로 잘라 넣고 Nearest로 두지 않는다.

### 플레이어

- 스프라이트(`tools/gen_player_sprites.py`, #585): 원본 네 장(`player_idle_breath`·`player_run`·`player_run_front`·`player_run_back`) → 74×76 스물한 장. **사람 그림이라 이동 각도로 회전시키지 않는다** — `player_controller.gd`의 `_update_sprite()`가 포즈·좌우 반전을 고른다.
  - 시트 좌표를 손으로 적지 않는다 — 행 밴드 + 8-이웃 연결 요소(`frames_of`). 배율은 세트마다 가장 큰 프레임의 **키**를 `FIGURE_H`(72)에 맞춘다(머리로 맞추지 않는다). 정면·뒷모습은 뒤 절반을 좌우 반전으로 합성한다(`_bake_mirrored()`, 3·4번은 이미 뒤집혀 있다 — 컨트롤러에서 `flip_h` 걸지 말 것). 배경 마스크는 알파/체크무늬 원본을 스스로 가린다(`background_mask`). 캔버스 높이는 짝수, `SPRITE_OFFSET_Y`(-24)와 `player.tscn`의 `Body.offset`을 같이 맞춘다.
  - 프레임은 시간이 아니라 **실제 이동 거리**로 굴린다(`move_and_slide` 전후). `WALK_STEP_PX`(160) = 걸음 박자(2.0걸음/초), 좌우는 `SIDE_FRAME_STEP`(2)로 한 장 걸러. 대기 호흡은 시간으로 `1→2→3→2`.
  - 위로 걸으면 뒷모습, 아래로 걸으면 정면 네 장(대기 그림을 쓰지 않는다). `|y| > |x|`일 때만 상하, 정확한 대각선은 측면.
- 조사 존은 48x48, 바라보는 쪽으로 22px(닿는 거리 앞 68·옆 48px). `[E]` 표시도 같은 판정이다.
- 상호작용 우선순위(`_find_interactable()`): 잠긴 문 20 / 단서 15 / 은신처 12 / 미닫이문 4 / 집기 조사 3 → 거리.
- **연출용 이동 API**(#594): `begin_scripted_motion()`(조작·입력 끊고 `[E]` 감춤) / `scripted_step(to, facing, anim_px)` / `end_scripted_motion()`. **조작을 끊는 연출은 이 API를 쓴다**(#892 — `set_physics_process(false)`만 걸면 `[E]`가 붙박인다). 애니메이션 거리는 인자로 받아 시간으로 굴린다.
- 발소리(#621): 운동화 `sneaker_step()`, 걷기 그림과 같은 자(`FOOTSTEP_PHASE_PX + n x WALK_STEP_PX`)로 낸다 — 컷신 걷기도 같은 함수를 지난다.
- 잉크통(#169): **Q**로 던지는 1회용(`ink_projectile.tscn`), 반경 120px 수위를 5초 멈춘다(`janitor.blind()` — 추적·수색·방 진입·접촉 전부). 쓸 수 있는 아이템의 키는 `hud.gd`의 `USABLE_ITEM_KEYS`.

### 수위 (`scripts/game/janitor.gd`, `janitor.tscn`)

- 3·2·1층에서 활동한다. 4층(`JANITOR_FREE_FLOOR`)·운동장은 없다(`_janitor_active`). 같은 노드를 층마다 재사용한다 — 층을 옮기면 상태(수색·방 진입)를 초기화한다.
- 스프라이트 시트(`gen_janitor_sprites.py`): 행 = 방향(`ROW_DOWN/LEFT/RIGHT/UP`과 맞출 것), 열 = 걸음, 이동 거리로 굴린다. `Body`는 레이어 0(어둠을 받아야 시야 밖에서 안 보인다). 잉크는 `modulate`로 죽인다.
- 순찰: 문 앞 대기 지점을 이은 고정 루트 왕복(복도 전용 `patrol_grid`), 문마다 멈추고 `SWEEP_CHANCE`(32%)로 방에 들어가 둘러본다(#321 — 방이 완전 안전지대가 되지 않게). 진입·복귀는 전체 `astar_grid`. 막히면 포기(`STUCK_SECONDS`).
- **추격 속도(240)는 플레이어(320)보다 눈에 띄게 느려야 한다**(#341).
- **붙잡기 규칙**(#799·#807): 플레이어가 설 수 있는 자리는 전부 붙잡을 수 있어야 한다. A* 칸 12.5px, 큰 연결 성분 밖 칸은 막고, 목표 칸은 목표가 보이는 칸, 경로 끝에 목표를 덧붙여 밀고 들어간다. `CONTACT_DISTANCE` 36 + **중심선 광선이 벽에 안 막혔을 때만**(`_can_catch`, `PropBodies`는 뚫음). `verify_janitor_route`의 `check_catch`가 같은 조건 — 집기 배치를 바꾸면 돌릴 것.
- **은신은 못 봤을 때만 통한다**(#298) — 숨는 그 프레임에 추격 중이거나 보였으면 그 자리를 수색해 은신처를 연다(안에 있으면 끌어낸 뒤 붙잡는다). 직접 보이면 추격이 수색보다 우선.
- 소리·대사: 위치가 정보인 소리(발소리·열쇠·문)는 `AudioStreamPlayer2D`. 상황마다 대사 풀을 두고 `_pick()`이 바로 앞 문장만 피한다. 소리 단서는 지문 톤(화자 없음), 수위 대사는 담담한 말투(화자 '수위'). 하단 알림 텍스트를 소리와 병행한다.
- 붙잡히면 **사망** 게임 오버(#412) + 점프스케어(#662, `jumpscare.tscn`, CanvasLayer 5): `hud.cut_to_last_line()`으로 자막 대기열을 끊고(#835) `await_last_line_typed()`(#806)를 기다린 뒤 `GAME_OVER_LINE_HOLD`. 끝나면 얼굴만 치우고 검은 바탕을 남긴 채 게임 오버 씬으로 컷.
- **층 전환 중 붙잡히면 전환을 끊는다**(#803, `_floor_tween` kill, `game_over_active` 확인).
- 접근 화살표(#327·#739·#775, `HUD/Root/JanitorAlert`, `janitor_alert.gd`): 480px 안(`ALERT_RANGE`), 화면 안에 보이면 끈다. **도트 그림**(`gen_alert_arrow.py`, 회색조 + `modulate`, 8방향 두 장을 90도 배수로만 회전, 정수 4배 Nearest). 기준점은 화면 위 플레이어 자리. **HUD 표시는 매끈한 벡터 도형이 전부 거절됐다 — 도트로 굽는 것부터 생각할 것.**

### 4층 도입부 (`build_intro()`, `scripts/game/art_room_intro.gd`)

- 미술실 + 준비실 두 방, **복도 없음**. 수위는 문 밖에서 말한다. 미술실 문에는 실체(`ArtRoomDoorCollision`)가 있어 못 나가고 **준비실 창문이 유일한 출구**다(`floor_link.gd`, `korean_book` 필요, 3층 `(1700, 100)` 도착, 되돌아올 수 없다).
- 단서 넷(국어책·시우 그림·비닐봉투·날짜 벽)은 물건·벽에 붙는 게 정상 → `verify_props`의 `INTRO_ON_PROP`, 자리는 `POS_OVERRIDE`. 집기 위 소품은 `PT_`. 미술실 전용 도트 오브젝트(`obj_easel`·`obj_bust`·`obj_canvas`) — 이젤은 정물대를 둘러싸게(격자로 놓으면 교실로 읽힌다).
- **은신처는 미술실 캐비닛 하나뿐이다**(#838) — 2막 수위는 캐비닛 앞에서 자백하므로 다른 데 숨으면 시야 마스크 밖이다. 더하려면 2막 동선도 바꿀 것.
- **수위는 타이머가 아니라 조사가 부른다**(#409) — 벽 단서 셋(`CLUE_NODES`) 중 둘, 또는 국어책 집기(백스톱).
- **3막**(#465): ① 발소리·문 클로즈업(1막엔 수위 대사 없음, #478) → 숨을 곳을 HUD에 가리킴, `HIDE_SECONDS`(14) 안에 못 숨으면 죽음 ② 숨으면 수위가 들어와 캐비닛 앞에서 혼잣말 네 줄(입력 잠금 — 스토리 v2에서 "아빠"·"심판"을 빼 덜 드러낸다) ③ 수위가 나가면 `GRACE_SECONDS` 유예 — 창문을 가리키고(책이 없으면 국어책 먼저, #700), 원문 3-5 순서로 이유를 말한다.
  - **`GRACE_SECONDS`(54)는 최악의 런(국어책으로 부른 뒤 벽 단서 셋을 다 읽고 창문까지)의 읽기 + 걷기 시간 × 1.3이다**(#506·#841·스토리 v2). 대사·단서 문구 길이나 자막 속도를 바꾸면 다시 잴 것. 책 유무로 가르지 않는다.
  - **장면 대사에 고정 대기(`await _wait(2.5)`)를 쓰지 말 것**(#471) — 줄은 한꺼번에 넘기고 막 경계에서만 `hud.await_speech_drained()`.
  - 수위 동선이 캐비닛 앞(실측 최근접 134px)에서 끝나는 것은 시야 마스크(389px) 제약이다. `IntroJanitor`는 순찰체가 아니라 트윈으로 걷는 Sprite2D다.
  - 클로즈업은 플레이어 카메라의 `offset`·`zoom`을 트윈한다(`LOOK_ABOVE`). **`get_tree().paused`로 멈추면 카메라 트윈도 멈춘다** — 플레이어만 세운다. 문틈 빛은 폴리곤 알파(광원은 문짝 차단체에 막힌다).
  - HUD 웨이포인트(`hud_waypoint.gd`, #478·#688): 화면 밖이면 가장자리에 **목표를 향해 회전한 `_draw()` 삼각형**, 위치는 **플레이어→목표 선과 안쪽 사각형의 교점**(X·Y 따로 clamp 금지).
  - 창문으로 내려가기 시작하면 `travel_started`로 유예를 끊는다(#472). **층 통로를 새로 놓으면 그 층의 유예·연출도 이 신호를 받을 것.**
- **창문 하강 컷신**(`floor_link.gd`의 `cutscene_*`, #468): 조작 정지 → 카메라를 창문에 → 창틀까지 걷기 → 창밖으로 흐림(`Visuals/Anchor`를 흐린다 — `Visuals`가 CanvasLayer라 부모를 흐려도 안 따라온다). **층 씬 안에서, 페이드 전에** 한다(페이드가 자막을 덮는다, 컷신 전용 씬은 `GameState`가 사라진다). 대사 끝은 `await_speech_drained()`(#618). `exit_door.gd`를 쓰지 않는다(탈출이 아니라 진행). 3층 도착 대사는 `floor_manager.queue_arrival_speech()`에 맡겨 페이드가 걷힌 뒤 낸다(4층 씬이 해제되면 코루틴도 죽는다).

### 운동장 (0층, `build_yard()`)

- 수위 없음(엔딩 판정이 끝난 뒤라). 체크포인트도 안 찍는다(#893).
- **밖은 안보다 밝다** — 0층만 어둠 `(0.30,0.31,0.36)`·마스크 배율 크게(`_apply_environment`). 가로등은 진짜 광원이고 끄지 않는다.
- 소품끼리 겹침을 자동으로 안 피한다 — `verify_props.check_yard()`가 `PC_` 경계상자를 대조한다. 조회대는 흙보다 밝게(`C_PODIUM`).
- 트랙은 폴리곤 한 장, 레인 선은 띠 폴리곤(고리 하나를 위·아래 반쪽으로 — 구멍 난 폴리곤은 삼각분할 실패), 흙길보다 먼저 깐다. 흙 얼룩에 문턱을 걸지 않는다(격자 표식이 생긴다). 벤치·자전거·기둥은 전용 그림·전용 색, 자전거는 기울이고 색을 다르게, 나무·기둥은 팔각형.
- 정문은 현관 바로 아래가 아니다(약 6초 걷기). 운동장 바람은 테마로 튼다(`yard_wind`, `stop_theme_if`).

### 진행 요소·단서·엔딩

- 강제 동선: 4층 창문 → 3층(2학년부 고리 `stair_key_3`) → 2층(창고 `StorageR`의 머리 `HeadKey`, `stair_key_2`) → 1층(수위실 금고 → `front_gate_key`) → 현관. **열쇠는 접촉 획득**, 조사 물건만 E. 열쇠 하나당 획득처 하나.
- 단서 본문(메시지·플래그·스크립트)은 `tools/story_objects.json`, 자리는 `gen_floors.py`의 `PLACEMENT`(고정물)·`CLUE_SITES`(판마다 바뀜). **story_objects.json에는 실제로 놓는 노드만 둔다**(#900). 곁들이는 플래그는 `PICKUP_EXTRA`(`to_pickup()`이 `grants_flag`를 덮어쓰므로).
- **1~3층 단서·열쇠는 판마다 방이 바뀐다**(#794): `CLUE_SITES` 묶음마다 같은 층 후보 2~3개, 새 판에 `clue_shuffle.gd`의 `new_run()`이 고르고 `_swap_floor()`가 붙이기 전에 `apply()`. 첫 후보 = 씬에 굽는 기본 자리(`CLUE_SITE` 0). 체크포인트 재시도는 같은 배치.
  - 집기는 모든 후보 자리를 피한다(`SITE_CLEAR` 30) — 그래서 후보는 이미 비어 있는 통로에 둔다.
  - 성격이 맞는 방끼리만 묶고 **새 단서 문구에 방 이름을 박지 않는다**. 벽에 걸리는 물건은 벽 앞에. 3층 열쇠 보관함 점검표는 그 판의 2층 열쇠 방을 가리킨다(`HINT_TARGETS`).
  - 후보를 고치면 `verify_clue_sites.py`.
- 방 선택 기준은 강제 동선에서의 우회 거리(#350, 진행 필수 +1500px·단서 +1800px 이하, 도달 격자 BFS로 잰다).
- **스토리 단서끼리 상호작용 존이 겹치면 안 된다**(`CLUE_GAP` 56, `verify_props`) — 겹치면 하나를 영영 못 집는다.
- 2층 머리(#438·#451·#459): `keep_after_pickup`(주워도 노드를 남기고 판정만 `set_deferred`로 끈다), 근접 클로즈업 `proximity_reveal.gd`(E 없이, `lines`를 한꺼번에 `request_speech`, `skip_if_flag`, `_exit_tree`에서 클로즈업을 내린다).
- **놓치면 이야기가 끊기는 장면은 근접 공개로 강제한다**(스토리 v2): 4층 시우 그림(`SiwooPaintingNear`)·1층 사진 벽(`PhotoWallNear`, 존 = 수위실 전체 — 방을 옮기면 같이). `proximity_reveal`의 `grants_flag`가 플래그를 세우고 `line_speakers`로 지문·이설을 섞는다. 4층 창문은 `required_flag = heard_confession`(2막 건너뛰기 방지). 스모크 `_check_story_v2_reveals`.
- **엔딩 3종**(#353, 현관에서 `game_state.ending_kind(reported)`): 히든 **쉬는 시간**(실종 셋 `found_*` + 시우 셋 `read_*`) > 신고 **어른들의 일**(은폐 증거 하나 이상 + 현관 선택지 "신고한다") > 기본 **방과 후**. **단서를 지우면 조건 플래그도 같이 줄일 것**(얻을 수 없는 플래그가 남으면 히든이 닫힌다).
  - 결과는 `SceneTree` 메타(`ending_kind`·`clue_score`)로 넘기고 `ending.gd`가 읽고 **바로 지운다**. 결과 화면(`ending_result`)은 static `pending_kind`/`pending_score`를 읽고 비운다.
  - **층별 진행도 표**(`game_state.gd`의 `TRUE_ENDING_BY_FLOOR`·`REPORT_ENDING_BY_FLOOR`)는 단서가 실제로 놓인 층에 적는다(#665) — 단서를 다른 층으로 옮기면 같이 고친다. `verify_progression`이 본다.
  - `const`가 담은 Array는 참조다 — 런타임에 고치려면 `duplicate(true)`.
- 현관 문(`exit_door.gd`)은 탈출 흐름을 한 번만 시작한다(`_leaving`, #808). 선택지(`choice_prompt`)는 `ChoiceLayer`(CanvasLayer 4)에 건다(#802), 트리를 멈추고 고른 즉시 푼다, 자식 참조를 `@onready`로 잡지 않는다.
- **이설의 수첩**(J, #705, `journal_panel` + `scripts/game/journal.gd`): 칸은 플래그 하나에 한 줄, 정리 줄은 `needs` 전부일 때만. 열면 게임을 멈춘다. 새 줄 알림 기준은 한 프레임 뒤에 잡는다(체크포인트 복원 때문). **플래그 이름을 고치면 수첩도** — `verify_progression.check_journal_flags()`.
- 체크포인트(#564): 수위가 활동하는 층(3·2·1)에 들어선 순간을 찍는다(그 층에서 모은 것은 재시도하면 사라진다 — 의도). 타이틀·처음부터 다시하기는 지운다.

### HUD·자막·UI

- **자막 대기열**(#454, `hud.gd`): 온 순서대로 한 줄씩. 배출은 한 프레임 미루고 시작(#569), 읽는 시간은 두 토막(`_hold_line`). `request_speech`는 표시가 아니라 방출이다(검증은 `Subtitle/Lines/TextLabel` 표본으로). 같은 줄이 겹치면 버린다(#505, 묶음째, `show_notice_sentences`).
  - 표시 시간 = 타이핑(글자당 0.05초 × 배속 — 평소 1.5배, 밀려 있으면 2배, #563) + `notice_seconds` 2.4 / `queued_notice_seconds` 1.0.
  - 단서 문구는 문장마다 따로 띄운다(#841, `request_notice_sentences()` → `split_sentences()`): 작은따옴표 안은 안 끊고, 8자 이하 문장이 이어지면 묶는다. 가짜 GameState 스모크는 이 메서드도 둘 것.
  - **줄바꿈은 띄어쓰기 자리에서만**(#770, `wrap_words`, 폭은 방금 바꾼 여백으로 계산).
  - 감정 키는 `EMOTIONS`에 있는 것만(`suspicion`·`fear`) — 없는 키는 조용히 무시된다.
- 화면 배치: 좌상단 엔딩 진행도(#540), 우상단 목표·소지품·키 안내(`[J] 수첩 [R] 소지품`, #742), 층 표시(y 114), 클로즈업(y 175), 하단 알림. **오른쪽 위 상자에 줄을 더하면 알림(Toast)·수위 화살표 `TOP_MARGIN`도 내릴 것**(스모크가 겹침을 본다).
- 소지품 창(R, #745): 수첩 톤, 칸에 맵의 그림(`ITEM_ICONS`·`KEY_ICON`). **새 아이템은 `ITEM_ICONS`에도.**
- 메뉴: 버튼은 상자 없는 글자(`assets/ui/menu_button_theme.tres` + `menu_button.gd`). 제목 동해독도, 핏자국(`gen_blood_splatter.py`)은 `show_behind_parent`로 글자 뒤, 핏자국 위 제목은 미색. 타이틀 "방과 후"에는 핏자국 없음.
  - 일시정지(Esc, #624, `PauseMenu` CanvasLayer 4): 선택지가 멈춘 트리·게임 오버 중엔 안 연다. **멈춰도 흐르는 것** — `create_timer()` 기본값과 `process_frame` 루프. 본편 대기는 `create_timer(t, false)`·`can_process()`로 거를 것. 씬을 바꾸기 전 `paused = false`·`Sfx.stop_music()`.
  - 설정창(`settings_panel`, 타이틀 오른쪽 위 톱니 `gen_settings_icon.py`(54x54, 정수 3배) / 일시정지 "설정")·크레딧창(`credits_panel`, 타이틀 오른쪽 아래): **열린 동안 아래 메뉴 버튼은 `FOCUS_NONE`**(Enter가 게임 시작·처음부터를 누르지 않게), 닫히면 되돌리고 연 버튼에 포커스. 일시정지에서 Esc는 두 단계.
  - 크레딧 내용은 `credits_panel.gd`의 `SECTIONS` — 외부 에셋을 바꾸면 `CREDITS.md`와 같이. 엔진 고지는 `Engine.get_*_info()`에서 읽는다(의무). ↑/↓ 스크롤은 `_input`에서.
  - 전체화면(F11, #778): `DisplayMode` autoload, `WindowFit` **뒤에** 선언. 일시정지 메뉴 버튼 순서와 `_buttons()`가 같아야 한다.
  - 엔딩·프롤로그 건너뛰기(#231·#639): 배포 빌드에서도 보이고 `FOCUS_NONE`, 키보드는 Esc.
- **게임 문구에 이모지를 쓰지 않는다**(#671 — OS 이모지 폰트 183MB를 불러온다). 기호도 폰트에 있는지 볼 것.
- **폰트는 서브셋이다**(#853): 새 글자를 쓰는 문구를 넣으면 `python3 tools/gen_font_subsets.py`(fonttools 필요)를 다시 돌려 ttf를 커밋한다. 원본은 `assets/fonts/original/`. 문구를 읽는 경로를 새로 만들면 `TEXT_GLOBS`에. CI가 `--check`한다.
- **이설 대사는 실제 고등학생 말투**(#843): 속마음은 괄호, 소리 내는 말은 괄호 없이, 화자 '이설' 줄에 3인칭 지문을 섞지 않는다(지문은 화자 없는 줄).

### 사운드

- 효과음·테마는 합성(`tools/gen_sfx.py`·`tools/gen_music.py`, 표준 라이브러리, 고정 시드) — 톤은 숫자를 고쳐 재생성. 외부 음원 넷(앰비언트·추격·문·바람, #713)은 `sound_manager.gd`의 `EXTERNAL` 표, 가공 `import_ext_audio.py`, 출처 `CREDITS.md`. 원본 팩은 커밋하지 않는다.
- **긴 음악 8곡은 Ogg Vorbis**(#855): PCM 마스터 `assets/audio/masters/`(`.gdignore`) → `tools/encode_music.py`(soundfile·numpy, 결정론적, `--check`). 루프는 런타임 `_loop_stream`. 효과음은 wav(PCM).
- **새 wav는 `.import`의 `compress/mode=0`을 확인한다** — `--import`가 QOA(2)로 만들면 손으로 0으로 고치고 한 번 더 임포트(#185·#676).
- **합성 원본 셋(ambience·chase·door_open)은 내보내기에서 뺐다**(`exclude_filter`, #856) — `EXTERNAL`에서 줄을 빼 되돌릴 때 `exclude_filter`에서도 뺄 것(아니면 배포본에서만 무음).
- 오디오 버스 `Music`·`SFX`(#783)는 `AudioSettings`가 코드로 만든다 — **`AudioServer.bus_count += 1`로 만들 것**(#877, `add_bus()`는 웹에서 Master를 끊는다). `Sfx`보다 앞에 선언. **소리를 새로 만들 때 `bus`를 꼭 적는다**(기본 Master면 음량 설정에서 빠진다).
- 균형은 `VOLUMES`·`THEME_DB`. 테마 템포는 한 박이 정수 샘플인 값만, 선율 꼬리는 처음으로 감아 넣는다(`place()`).
- 사용자가 청음해 고른 소리는 되돌리지 말 것: 발소리·점프스케어·타이틀/엔딩 테마, 그리고 **수위 발소리 = 이설 운동화를 `JANITOR_PITCH`(0.80)로 늦춘 것**(확정, 구두 합성 네 갈래 실패 — 이설 발소리와 닮았다는 위험은 dev-notes). 엔딩 테마는 엔딩마다 한 곡, 결과 화면은 다시 틀지 않는다.
- 게임을 끄는 길은 `Sfx.quit_cleanly()` 하나다(#615). `get_tree().quit()` 직접 호출 금지.

### 빌드·출시·업데이트

- 배포는 **Windows와 웹뿐**(맥 미지원, #889 — 맥 코드는 되살릴 때를 위해 남겨 뒀다). itch.io https://louizxt.itch.io/after-school, 채널 `windows`·`html5`.
- 버전을 올리면 **네 곳**: `project.godot`의 `config/version`, Windows 프리셋 `file_version`/`product_version`, 맥 프리셋 `short_version`/`version`. `config/name`(After School)을 바꾸면 `user://`가 바뀌어 설정이 초기화된다.
- 로컬 Godot은 Mono판(`~/Downloads/Godot_mono.app/Contents/MacOS/Godot`, 4.6.2) — 헤드리스·`--export-pack`은 되지만 **zip 내보내기(`--export-release`)는 일반판 4.6.2로** 해야 한다.
- 업로드는 butler(`~/.local/share/butler/butler push … louizxt/after-school:windows|html5 --userversion <버전>`). 로그인은 사용자가 직접. Windows는 exe 한 개로 받아진다.
- **웹**(#871): Compatibility 렌더러, 스레드 없는 빌드. **OS 글꼴이 없다** — `gui/theme/custom_font.web`이 기본 글꼴을 준다(새 Label의 한글은 서브셋에 있어야 웹에서 보인다). **글자 키 조작은 `physical_keycode`로 묶는다**(#874, 한글 입력기). `WindowFit`·시작 시 전체화면 복원은 웹에서 건너뛴다.
- **자동 업데이트**(#880·#883, `Updater` autoload): GitHub Releases `latest`의 `manifest.json` → `patch-windows.pck`를 받아 다음 실행에 `_init`에서 얹는다. 저절로 다시 켜지 않는다(팝업이 권장만).
  - **`Updater`는 autoload 맨 앞**이어야 한다(스모크가 본다). 팝업은 포커스를 빼앗지 않고 타이틀에서만 뜬다.
  - **패치로 못 바꾸는 것**: `updater.gd`, `project.godot`(입력 맵·autoload·창 설정), 엔진 버전 → 새 zip + `--min-base` 올리기.
  - 출시: `config/version` 올려 커밋 → `python3 tools/make_update.py --min-base <가장 오래된 호환 zip> --notes "…" --page https://louizxt.itch.io/after-school` → `--publish`. 맥 pck는 `--macos`일 때만(#898). **zip을 낼 때 그 커밋에 `v<버전>` 태그**. 지금 기준 `--min-base 1.0.1`.
- 맥(#679, 배포 안 함): universal 프리셋, `import_etc2_astc=true` 필요, `WindowFit`이 Retina 배율을 맞춘다.

### 개발 시 주의

- 푸시 전에 CI와 같은 헤드리스 검증을 직접 돌린다: `--headless --path . --import`, `--script res://tools/ci_load_scenes.gd`, `--script res://tools/ci_smoke_scenes.gd`. 로그에서 `SCRIPT ERROR|Parse Error|Cannot get node|Invalid call|스모크: `를 찾는다(파싱 오류에도 종료 코드가 0일 수 있다). macOS엔 `timeout`이 없어 `perl -e 'alarm N; exec @ARGV'`. **손맛·화면·소리(F5)는 사용자 몫** — 헤드리스 확인과 F5 확인을 PR에 나눠 적는다.
- `ci_load_scenes.gd`는 씬을 트리에 안 붙인다(`_ready`가 안 돈다) — 그 빈틈은 `ci_smoke_scenes.gd`(#240)가 메운다. **새 런타임 동작을 넣으면 스모크에 검사를 더하고, 일부러 깨뜨려 잡히는지 확인할 것.** 미닫이문 검사는 1~3층만. `ci_load_scenes.gd`는 `_init()`이 아니라 `_initialize()`에서 돈다(#183, autoload 순서).
- `.tscn`을 고치면 `load_steps` = ext_resource 수 + sub_resource 수 + 1.
- project.godot에 사용자의 미커밋 변경이 있을 수 있다 — 내 커밋에 섞지 말 것. 새 `.gd`의 `.uid`는 그 이슈 브랜치에 커밋.
- 프레임 시간은 `Time.get_ticks_usec()` 차이로 잰다(`Performance.TIME_PROCESS`는 갱신이 드물다, #671). 누수는 `OBJECT_*` 추이와 `--verbose` 종료 목록. 멈춘 코루틴 1~2개가 종료·씬 해제 때 남는 것은 알려진 엔진 동작이다.
- 디버그 빌드에서 숫자키 `0~4`로 층 이동(#507).

## Issue-First Rule

- 기능, 버그 수정, 개선, 리팩터링 작업은 GitHub 이슈 없이 구현을 시작하지 않습니다.
- 사용자가 이슈 없이 작업을 요청하면 GitHub 접근 권한이 있을 때 먼저 이슈를 만듭니다.
- GitHub 접근 권한이 없으면 사용자에게 이슈 없이 진행해도 되는지 확인하고, 최종 응답에 이슈 생성이 막혔다는 점을 남깁니다.
- 이슈 번호는 브랜치 이름, 커밋 메시지, PR 본문에 포함합니다.
- 관련 없는 정리 작업은 별도 이슈와 별도 브랜치로 분리합니다.

## Required Issue Detail

모든 기능, 개선, 버그 이슈에는 아래 항목이 있어야 합니다.

- Summary: 무엇이 바뀌어야 하는지.
- Motivation or Problem: 왜 필요한지.
- Current Behavior: 현재 어떻게 동작하는지.
- Expected Behavior: 완료 후 어떻게 동작해야 하는지.
- Scope: 영향을 받을 게임 시스템, 씬, 스크립트, 에셋, 문서.
- Acceptance Criteria: 완료를 증명할 구체적인 기준.
- Verification Plan: 실행할 명령이나 수동 확인 방법.

버그 수정 이슈에는 추가로 아래 항목이 필요합니다.

- Reproduction Steps.
- Actual Result.
- Expected Result.
- Environment, when relevant.

새 기능 이슈에는 추가로 아래 항목이 필요합니다.

- Player Flow.
- Non-goals.
- UX, input, balance, or settings expectations, when relevant.

## Branching

- 이슈 하나당 브랜치 하나를 만듭니다.
- 브랜치 이름은 짧고 이슈 번호를 포함합니다.
- 권장 형식:
  - `issue-<number>-short-topic`
  - `fix-<number>-short-topic`
  - `feat-<number>-short-topic`

## Implementation

- 파일을 수정하기 전에 이슈를 읽고 의도한 동작을 확인합니다.
- 변경 범위는 이슈에 적힌 내용으로 제한합니다.
- 기존 프로젝트 패턴을 우선합니다.
- 큰 구조 변경이나 폴더 정리는 해당 이슈가 직접 요구할 때만 합니다.

## Verification

변경한 파일과 게임 엔진 상태에 맞춰 가장 작은 의미 있는 검증부터 실행합니다. 각 검사기가 무엇을 보는지·왜 생겼는지는 `docs/dev-notes.md`의 Verification 절에 있습니다.

- **맵 관련 변경**은 `python3 tools/gen_floors.py` 재생성 후 `verify_scenes.py` / `verify_floor_reach.py` / `verify_stairs.py` / `verify_progression.py` / `verify_props.py`를 모두 돌립니다.
  - 은신처를 건드렸으면 `verify_hiding_spots.py`.
  - 단서·열쇠 자리(`CLUE_SITES`)나 방 배치를 건드렸으면 `verify_clue_sites.py`(후보 번호마다 다시 구워 검사).
  - 수위 순찰·문 배치·추격 격자, **방 집기 배치**를 바꿨으면 `verify_janitor_route.py`.
- 씬이나 스크립트를 고쳤으면 **푸시 전에 `python3 tools/verify_scenes.py`**(load_steps·리소스 참조·노드 경로·형제 이름·`$NodePath`·벽↔차단체 1:1).
- **생성기를 고쳤으면 그 생성기를 돌리고, 맵에 쓰이는 그림이면 `gen_floors.py`까지**. 생성기는 전부 결정론적이라 안 바꿨으면 diff가 없고, 스스로 검사한다:
  `gen_tiles.py`(타일) · `gen_key_sprite.py` · `gen_item_sprites.py` · `gen_eye_key_sprite.py` · `gen_player_sprites.py` · `gen_janitor_sprites.py` · `gen_jumpscare_sprite.py` · `gen_furniture_sprites.py` · `import_ext_sprites.py`(외부 그림) · `gen_blood_splatter.py` · `gen_alert_arrow.py` · `gen_settings_icon.py` · `gen_ending_backgrounds.py` · `gen_sfx.py` · `gen_music.py` → `encode_music.py` · `import_ext_audio.py` · `gen_font_subsets.py`.
  새 PNG·wav·ogg면 Godot `--import`로 `.import`를 만들어 같이 커밋합니다.
- 배치를 눈으로 보려면 `python3 tools/preview_scene.py <씬이름>`(폴리곤 배치만 — 게임 화면과 같지 않음).
- 기하·좌표를 바꿨으면 해당 이슈에 맞는 임시 검증 스크립트로 대조합니다.
- **새 검사 도구를 만들면 CI나 이 목록에 반드시 걸 것**(#441 — 아무 데도 안 걸린 검사기가 6일간 0개를 잡으며 통과했다).
- 플레이어 입력, UI, 충돌, 게임 흐름 확인은 사용자의 수동 F5에 의존합니다.
- 푸시하면 GitHub Actions(`.github/workflows/ci.yml`)가 정적 검사와 Godot 4.6 헤드리스 임포트·씬 로드·스모크를 실행합니다. 결과는 `gh pr checks <번호>`.

PR 본문에는 실제로 확인한 내용을 기록합니다.

## Pull Requests

- PR 제목은 이슈에서 해결한 결과를 요약합니다.
- PR 본문에는 `Closes #<issue-number>`를 포함합니다.
- PR 본문에는 summary, verification, residual risks를 포함합니다.
- 검증 내용이 기록되기 전에는 머지하지 않습니다.

## Merge Flow

- 이슈를 해결하고 검증을 마친 뒤 이슈 브랜치에 커밋하고 원격 저장소에 푸시합니다.
- 이슈 브랜치에서 `dev`로 첫 번째 PR을 엽니다.
- PR이 mergeable/CLEAN이고 CI 체크가 통과했고 변경 파일이 이슈 범위와 일치하면 자동으로 머지합니다.
- CI가 실행 중이면(mergeStateStatus가 UNSTABLE 등) 완료를 기다린 뒤 판단합니다. 실패하면 머지하지 않고 원인을 고칩니다.
- 같은 원격 이슈 브랜치에서 `main`으로 두 번째 PR을 열고, 같은 기준을 확인한 뒤 자동으로 머지합니다.
- `main`은 브랜치 보호(리뷰 승인 1개 필수)가 있으므로, 기준을 충족한 PR은 admin 권한(`gh pr merge --admin`)으로 머지합니다. (사용자 승인: 2026-07-05)
- `main` 머지가 끝나면 원격 이슈 브랜치를 삭제합니다.
- 정리 후 로컬 저장소는 삭제된 이슈 브랜치가 아니라 `main` 또는 `dev`에 둡니다.

자동 머지를 멈추고 사용자에게 보고하는 예외:

- 코드 충돌이 있거나 mergeable/CLEAN이 아닌 경우
- 이슈 범위 밖의 파일 변경이 섞인 경우
- 검증이 누락되었거나 미완인 경우(예: 자격증명·바이너리 부족으로 실행 확인 불가)
- 사용자가 "머지하지 말라"고 지시한 경우
- 되돌리기 어려운 부수효과가 있는 경우(데이터 마이그레이션, 배포 트리거 등)
