# Group-1 Codex Harness

이 저장소는 issue-first workflow를 사용합니다. Codex는 새 기능, 버그 수정, 개선, 리팩터링, 동작 변경을 시작하기 전에 이 하네스를 따라야 합니다.

## 게임 정보 (방과 후)

2D 탑다운 공포 방탈출, Godot 4.6. 주인공 이설이 국어책을 가지러 밤의 학교에 들어가 실종 사건의 진실과 마주친다.

게임 구조·시스템별 규칙·함정·같이 고쳐야 하는 곳은 이 파일에 두 벌로 적지 않는다(#907 — 복사본이 #159 이전 상태로 낡아 있었다).

- **작업 전에 [`CLAUDE.md`](CLAUDE.md)의 "게임 정보 (방과 후)" 절을 읽을 것.** 씬 흐름, 층 도면, 생성물(`tools/gen_floors.py`가 만드는 층 씬은 손으로 고치지 않는다), 조명·레이어, 수위, 진행 요소, HUD, 사운드, 빌드·출시 규칙이 거기 있다.
- 어떤 시스템을 고치기 전에 그 파일 이름·상수·이슈 번호로 [`docs/dev-notes.md`](docs/dev-notes.md)를 grep해 배경(실측 수치, 실패한 시도, 사용자가 거절한 시안)을 읽을 것.
- 시나리오 전문은 `docs/story.md`, 전체 스펙은 이슈 #137(epic).
- 아래 하네스 절(Issue-First Rule부터 끝까지)은 `CLAUDE.md`와 글자 그대로 같다. 한쪽을 고치면 다른 쪽도 같이 고친다.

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
