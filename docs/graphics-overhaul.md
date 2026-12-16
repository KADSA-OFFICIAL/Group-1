# 그래픽 전면 교체 계획 — Haunted School + Horror, TileMapLayer

> 2026-12-16 초안. 사용자 결정과 비교 캡처를 바탕으로 썼다. 합의되면 단계마다 GitHub 이슈를 만들어 진행한다(CLAUDE.md).

---

## 0. 결정한 것

| 항목 | 결정 |
|---|---|
| 그림 출처 | 외부 에셋 팩 하나의 계열로 통일 → **Haunted School Tiles(Thurraya) + Top Down Pixel Art Horror(AnisAous)**. 둘 다 48px RPG Maker MZ 형식. 같은 교실을 LimeZu와 나란히 깔아 손전등 조명에서 비교한 뒤 골랐다. |
| 맵 방식 | `gen_floors.py` 폴리곤 생성 → **Godot TileMapLayer**. |
| 범위 | 맵(바닥·벽·가구·소품), UI(HUD·메뉴·수첩), 컷신 배경·단서 그림. **캐릭터(이설·수위)는 범위 밖** — 지금 스프라이트를 쓴다. 비교 캡처에서 이설의 도트 밀도가 48px 팩과 잘 맞았다. |

비교에 쓴 캡처와 무료판 파일은 작업 폴더에만 있고 저장소에는 넣지 않았다.

---

## 1. 라이선스와 저장소 — 먼저 풀어야 하는 것

1. **완전판 구매가 필요하다.** 지금 게임에 들어간 Haunted School 그림(`hs_*`)은 **데모판**에서 잘라 온 것이고, 데모 조건은 "personal and/or non commercial projects only"다. 완전판($4.50~)은 상업 사용 가능. Horror 팩은 무료판도 개인용이고 상업이면 $4.50 이상 후원. → 배포에 후원·유료가 섞이면 지금도 걸린다. **팀이 두 팩 완전판을 사야 한다**(약 $9).
2. **이 저장소는 공개 저장소다.** 두 팩 모두 "redistribute it as it is"·"Uploading the asset pack separately"를 금지한다. 원본 시트를 그대로 커밋하면 공개 재배포가 된다.
   - 원본 팩은 저장소 **밖**(또는 `.gitignore`된 폴더)에 둔다.
   - 저장소에는 **도구가 원본에서 쓰는 타일만 골라 다시 배열한 아틀라스**만 커밋한다. 지금 `import_ext_sprites.py`가 조각을 잘라 커밋하는 것과 같은 방식이다.
   - 그래도 걱정되면 저장소를 비공개로 돌리는 방법이 있다(팀 결정).
3. AI 조항: Haunted School은 "training AI & LLMs or NFT" 금지 — **학습 금지라 우리와 무관**. Horror는 AI 조항 없음. (다운로드한 License.txt·README.txt에서 직접 확인했다.)
4. `CREDITS.md`·크레딧 창 `SECTIONS`에 두 작가를 표기한다(둘 다 선택이지만 이미 표기 중).

---

## 2. 월드 스케일

- **타일 = 월드 48px.** 이설(키 72px)이 1.5칸, 수위도 비슷 — 팩의 RMMZ 캐릭터(약 48px)보다 크지만 비교 캡처에서 책상·사물함과 어색하지 않았다.
- 모든 도면 치수가 48의 배수가 돼야 한다.

| 맵 | 지금 | 타일 격자 안(제안) |
|---|---|---|
| 2·3층 | 2280×1540 | 2304×1536 (48×32칸) |
| 1층 | 1900×1140 | 1920×1152 (40×24칸) |
| 4층 도입부 | 1800×1000 | 1824×1008 (38×21칸) |
| 운동장 | 3400×1700 | 3408×1728 (71×36칸) |
| 복도 폭 | 180 | 192 (4칸) |
| 문 폭 | 110 | 96 (2칸) |

- **벽이 높아진다.** RMMZ 벽은 윗면(천장) 1칸 + 앞면 2칸(96px)이다. 지금은 16 + `WALL_FACE` 34 = 50px. 방 안쪽 깊이가 칸 하나만큼 준다 → 북쪽 교실·부서실 깊이를 다시 잡는다. 이설 머리가 뒷방으로 넘어가는 문제(#544)는 벽이 높아져 저절로 풀린다.
- 손으로 적은 좌표(`STAIRS`, `FLOOR_BOUNDS`, `DEFAULT_BOUNDS`, `player.tscn` 카메라 `limit_*`, `POS_OVERRIDE`, `CLUE_SITES`, `EXTRA_HIDING`, `YARD_ARRIVE`, 4층 창문 도착점, 검사기 시드)는 **전부 격자에 맞춰 다시** 적는다.

---

## 3. 씬 구조 (층 씬 하나)

```
SchoolFloorN (Node2D)
├─ Floor      TileMapLayer  바닥 (A2 지형)
├─ WallTop    TileMapLayer  벽 윗면 — TileSet 물리 + 광원 차단(occlusion) 레이어
├─ WallFace   TileMapLayer  벽 앞면 2칸 — 아랫줄만 물리(지금 WB_의 역할)
├─ Decor      TileMapLayer  벽걸이·바닥 그림(충돌 없음)
├─ Props      Node2D        가구 = 씬 인스턴스(Sprite2D + StaticBody2D) — 지금처럼 노드
├─ Rooms      Node2D        방 감지 Area2D(달빛 `room_lights`) — 지금처럼 노드
├─ Doors / Stairs / 단서 / 은신처 / 열쇠 — 지금처럼 노드
├─ Lights     달빛 PointLight2D
└─ WallGlow   CanvasLayer(방 이름·상호작용 표시·문)
```

- **타일로 바꾸는 것은 바닥·벽·벽 장식뿐**이다. 가구·단서·은신처·문·계단은 계속 노드다 — 단서 섞기(`clue_shuffle`), 상호작용, 수위의 문 통과, 검사기가 노드 이름으로 일하기 때문이다.
- 가구를 타일로 칠하면 에디터에서 편하지만 충돌·상호작용 표시·`EXAMINE` 붙이기를 전부 다시 만들어야 한다. **가구는 노드 유지를 권장**한다.

---

## 4. 도구

| 도구 | 하는 일 |
|---|---|
| `tools/build_tileset.py` (새) | 원본 팩 폴더(인자)에서 쓰는 타일만 뽑아 `assets/tiles/school_atlas.png`로 다시 배열. **RMMZ A2(바닥)·A4(벽) 오토타일을 사분면(24px) 조합으로 Godot 지형용 47칸 블롭으로 펼친다.** 결정론적, `--check`. |
| `school_tileset.tres` | 아틀라스 + 물리 레이어(벽) + 광원 차단 레이어 + 지형 세트(바닥 종류마다, 벽 종류마다). 생성기가 만들고 손으로 고치지 않는다. |
| `tools/gen_floors.py` → `tools/convert_floors.py` (1회용) | 지금 도면 표(LAYOUT·방 사각형·문)를 격자에 맞춰 TileMapLayer 셀로 **한 번** 옮긴다. 가구·단서 노드는 그대로 옮긴다. 이후 층 씬은 **에디터에서 고치는 원본**이 된다. |
| `tools/tilemap_read.py` (새, 공용) | `.tscn`의 `tile_map_data`(PackedByteArray: 셀마다 x·y·소스·아틀라스 x·y·대체)를 읽어 "막힌 칸" 격자를 돌려준다. 검사기들이 이것을 쓴다. |

### 검사기
`verify_floor_reach`·`verify_janitor_route`·`verify_hiding_spots`·`verify_progression`·`verify_props`·`verify_stairs`·`verify_clue_sites`는 지금 **폴리곤 노드 이름**(`WC_`, `PC_`, `SDPanel*` 등)에서 막힌 곳을 모은다. 벽은 `tilemap_read.py`로, 가구는 지금처럼 노드에서 모으게 바꾼다. 검사 **내용**(닿는가, 붙잡히는가, 단서가 겹치는가)은 그대로다.
`verify_scenes`의 "벽↔광원 차단체 1:1" 검사는 TileSet이 한 타일에 둘 다 들고 있으므로 "벽 타일에 물리·차단 레이어가 둘 다 있는가"로 바뀐다.

### 런타임 코드
| 파일 | 바꿀 것 |
|---|---|
| `janitor.gd` `_collect_blockers` | StaticBody 모양에 더해 `WallTop`/`WallFace`의 `get_used_cells()`를 막힌 칸으로 |
| `interact_marks.gd`, `room_lights.gd` | 광선은 물리 질의라 타일 충돌을 그대로 맞는다. 제외 목록(`PropBodies` 뚫기)만 확인 |
| `sliding_door.gd`, `janitor.gd`의 문 시각 조회 | `Structures` 경로 → 새 문 노드 위치 |
| `wall_fade_mask.gd`, `ink_projectile.gd` | 벽 판정 경로 확인 |
| `floor_manager.gd` | `FLOOR_BOUNDS`·`STAIRS`·`DEFAULT_BOUNDS` 새 좌표 |
| 스모크 `ci_smoke_scenes.gd` | 층별 검사 기대값 갱신 |

---

## 5. 단계 (단계마다 이슈 하나)

| 단계 | 내용 | 끝났다는 기준 |
|---|---|---|
| **G0** | 팀이 두 팩 완전판 구매, 원본 보관 위치 정함. 공개 저장소 방침 결정. | 원본이 로컬에 있고 커밋 방침이 문서에 있다 |
| **G1** | `build_tileset.py` + TileSet. 오토타일 변환. | 아틀라스·TileSet이 결정론적으로 구워지고, 시험 씬에서 바닥·벽 지형이 이어 칠해진다 |
| **G2** | **4층 도입부**를 TileMap으로(가장 작고 수위 없음). 3막 연출·시야 마스크(389px)·캐비닛 동선 재측정. | 4층 스모크 통과, 캡처 비교 승인 |
| **G3** | `tilemap_read.py` + 검사기 전환. | 검사기 7종이 4층 새 씬에서 통과, 일부러 벽을 뚫으면 잡는다 |
| **G4** | 3·2·1층 변환 + 좌표 재작성 + 수위 격자. | 검사기 전부·스모크 통과, 수위 붙잡기 검사(`check_catch`) 통과 |
| **G5** | 운동장. (Horror 팩 Outside 한 장뿐 — 트랙·정문 그림이 모자라면 직접 그린다) | 스모크·`verify_props.check_yard` |
| **G6** | UI: HUD 상자·소지품 칸·수첩·메뉴 버튼을 팩 화풍(어두운 나무·종이)으로. 팩에 UI가 없으므로 팩 색에서 도트로 굽는 생성기. | 캡처 비교 승인 |
| **G7** | 컷신 배경(프롤로그 2·엔딩 6)·단서 클로즈업 그림을 팩 화풍으로. 엔딩 배경 생성기(`gen_ending_backgrounds.py`)의 원본만 교체. | 캡처 비교 승인 |
| **G8** | 옛 생성물 정리: `gen_tiles.py` 무늬, `gen_furniture_sprites.py`, 쓰지 않게 된 `hs_*`·`hr_*`, CLAUDE.md·dev-notes 갱신. | 안 쓰는 리소스 0 |

- G2~G4는 손맛(F5) 확인이 꼭 필요하다(벽 높이·충돌·문 폭이 다 바뀐다).
- **스토리 v2와의 순서**: 스토리 구조 변경(시우 그림·사진 벽 자동 공개, 창문 잠금)은 노드 쪽 일이라 타일 전환과 겹치지 않는다. 다만 사진 벽 클로즈업 그림은 G7과 같은 화풍으로 그려야 하니, **스토리 문구 → G0·G1 → 스토리 구조 → G2~**를 권장한다.

---

## 6. 위험

1. **오토타일 변환**이 가장 큰 기술 위험이다. RMMZ A2/A4는 사분면 조합식이고 Godot 지형은 칸 단위다. G1에서 먼저 검증한다.
2. **벽 높이 96px** — 방이 좁아지고 집기 배치·은신처·`GRACE_SECONDS`(걷는 시간) 같은 실측 값이 다 움직인다.
3. **팩에 없는 것** — 과학실 기구, 보건실 침대(Horror에 침대는 있음), 신발장, 수위실 금고, 한국식 교실 표지. 데모에 없던 것은 완전판 목록을 보고 판단하고, 없으면 지금처럼 직접 그린다(`gen_furniture_sprites.py` 방식을 팩 팔레트로).
4. **두 작가 화풍 차이** — Horror 팩이 조금 더 붉고 채도가 낮다. 아틀라스를 구울 때 팔레트를 맞추는 단계(색 보정)를 둔다.
5. **Horror 팩은 아직 개발 중** — 갱신되면 아틀라스를 다시 굽는다(도구가 결정론적이라 diff로 보인다).
6. **노드 예산(층당 4500)** — 타일맵은 노드 하나라 오히려 크게 준다(지금 벽 하나 = 노드 6~7개).

---

## 7. 사용자가 정할 것

1. **G0** 구매와 공개 저장소 방침(아틀라스만 커밋 / 비공개 전환).
2. 진행 순서: 위 권장(스토리 문구 먼저)대로 갈지, 그래픽 G0~G2를 먼저 할지.
