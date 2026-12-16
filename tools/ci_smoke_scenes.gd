extends SceneTree

## 런타임 스모크 테스트(#240) — 씬을 **트리에 붙이고 프레임을 돌려** 본다.
##
## `ci_load_scenes.gd`는 `load()` + `instantiate()`만 한다. 트리에 안 넣으므로
## **`_ready`가 돌지 않고**, `@onready` 경로·시그널 연결·트윈이 통째로 검사에서
## 빠진다. 그 빈틈으로 버그가 `main`까지 머지된 적이 있다(#225 → #234).
##
##   1. 미닫이문 시각이 레이어 0에 있어 `WallGlow`에 가려 아예 안 보였다.
##   2. 문 존의 `collision_mask = 1`에 벽·집기·자기 문짝이 걸려 **모든 문이
##      씬을 여는 순간 영구히 열린 채**였다.
##
## 둘 다 정적 검사로는 못 잡고 프레임이 한 번만 돌면 바로 드러난다. 같은 유형을
## 임시 스크립트로 열 번 넘게 잡았으니(#225·#231·#234·#301·#343·#353·#356·
## #359·#405·#406·#409) 상설로 둔다.
##
##     godot --headless --script res://tools/ci_smoke_scenes.gd

## 미닫이문이 있는 층. 4층은 도입부라 **복도** 문이 미닫이가 아니라 고정
## 패널(`ArtDoorPanel`)이지만(#405), 미술실↔준비실 연결문은 미닫이다(#591) —
## 그래서 4층도 본다. 4층 도입부 연출 자체는 `_check_artroom_intro()`가 따로 본다.
const DOOR_FLOORS := [1, 2, 3, 4]
const MAIN := "res://scenes/main/main.tscn"
const INTRO := "res://scenes/ui/intro.tscn"
const MENU := "res://scenes/ui/main_menu.tscn"
const INK := "res://scenes/items/ink_projectile.tscn"
## 판마다 바뀌는 단서·열쇠 자리(#794).
const ClueShuffle = preload("res://scripts/game/clue_shuffle.gd")
## 문을 열고 닫는 데 주는 시간. `sliding_door.gd`의 `open_time`보다 넉넉해야 한다.
const DOOR_SETTLE := 0.6
## 프레임을 돌리는 사이 한 번에 기다릴 시간.
const TICK := 0.05
## `WallFade` 마스크가 완전히 검어지는 거리(main.tscn의 Mask, scale 2 기준 389px).
## 이 밖에 있는 수위는 숨은 이설에게 **안 보인다**(#465).
const FADE_RADIUS := 389.0

var _fail: Array[String] = []
var _checked := 0


func _initialize() -> void:
	_run()


func _fault(msg: String) -> void:
	_fail.append(msg)
	push_error("스모크: " + msg)


func _ok(_msg: String) -> void:
	_checked += 1


func _run() -> void:
	await process_frame
	for fl in DOOR_FLOORS:
		await _check_floor(fl)
	# 테마는 본편 씬보다 먼저 본다 — main.tscn을 띄우면 start_music이 테마를 걷는다.
	await _check_themes()
	_check_variants()
	await _check_player_footsteps()
	await _check_intro()
	await _check_subtitle_queue()
	await _check_subtitle_wrap()
	await _check_sentence_split()
	await _check_artroom_intro()
	await _check_ink_throw()
	await _check_catch_through_wall()
	await _check_room_light_los()
	await _check_clue_shuffle()
	await _check_pickup_janitor()
	await _check_story_v2_reveals()
	await _check_jumpscare()
	await _check_caught_during_fade()
	await _check_yard_no_checkpoint()
	await _check_external_audio()
	# 마지막에 둔다 — 씬을 실제로 갈아 끼워(change_scene_to_file) 본다.
	await _check_pause_menu()
	await _check_fullscreen()
	await _check_credits()
	await _check_updater()
	await _check_exit_choice_layer()
	await _check_audio_settings()
	await _check_journal()
	await _check_inventory()
	await _check_exit_door_reentry()
	await _check_ending_backgrounds()
	await _check_ending_result()
	await _check_cutscene_input()

	print("")
	if _fail.is_empty():
		print("스모크 테스트: 검사 %d건, 실패 0건" % _checked)
		quit(0)
		return
	print("스모크 테스트: 검사 %d건, **실패 %d건**" % [_checked, _fail.size()])
	for f in _fail:
		print("  ✗ " + f)
	quit(1)


func _wait(seconds: float) -> void:
	await create_timer(seconds).timeout


## 조건이 참이 될 때까지 기다린다. 참이 됐으면 true, 시간을 넘기면 false.
func _until(cond: Callable, seconds: float) -> bool:
	var waited := 0.0
	while waited < seconds:
		if bool(cond.call()):
			return true
		await _wait(TICK)
		waited += TICK
	return bool(cond.call())


## 플레이어를 `target` 바로 옆에 세우고 그쪽을 보게 한다. 머리 위 `[E]` 프롬프트가
## 뜨면 true. 물건이 집기·벽에 붙어 있어 어느 쪽에 설 수 있는지 모르므로 네 방향을
## 차례로 시도한다(조사 존이 닿는 거리: 앞 68px·옆 48px).
func _stand_by(player: Node, target: Node2D, prompt: CanvasItem) -> bool:
	if player == null or target == null or prompt == null:
		return false
	for off in [Vector2(0, 50), Vector2(50, 0), Vector2(-50, 0), Vector2(0, -50)]:
		player.set("global_position", target.global_position + off)
		player.set("facing_direction", -off.normalized())
		for i in 4:
			await physics_frame
		if prompt.visible:
			return true
	return false


## 층 씬을 붙이고 미닫이문 전부를 열고 닫아 본다.
func _check_floor(fl: int) -> void:
	var path := "res://scenes/background/school_floor_%d.tscn" % fl
	var packed: PackedScene = load(path)
	if packed == null:
		_fault("floor%d: 씬을 못 읽었다" % fl)
		return
	var node: Node2D = packed.instantiate()
	root.add_child(node)
	await process_frame
	await process_frame

	var doors: Array[Node] = []
	for child in node.get_children():
		if String(child.name).begins_with("SlideDoor_"):
			doors.append(child)
	if doors.is_empty():
		_fault("floor%d: 미닫이문이 하나도 없다" % fl)
		node.free()
		return

	# ── 처음 상태 ──────────────────────────────────────────
	# **저절로 열려 있으면 안 된다**(#234). 문 존이 벽·집기를 몸으로 세면
	# 씬을 여는 순간 전부 열린 채가 된다.
	var opened_by_itself := 0
	for d in doors:
		var panel := d.get_node_or_null("SDPanel") as StaticBody2D
		if panel == null:
			_fault("floor%d %s: SDPanel이 없다" % [fl, d.name])
			continue
		if not panel.position.is_equal_approx(Vector2.ZERO):
			opened_by_itself += 1
		var shape := _polygon_of(panel)
		if shape == null:
			_fault("floor%d %s: 문짝 충돌(CollisionPolygon2D)이 없다" % [fl, d.name])
		elif shape.disabled:
			_fault("floor%d %s: 처음부터 충돌이 꺼져 있다" % [fl, d.name])
		if d.get_node_or_null(d.get("leaf_visual")) == null:
			_fault("floor%d %s: 문짝 시각(leaf_visual)을 못 찾는다" % [fl, d.name])
	if opened_by_itself > 0:
		_fault("floor%d: 문 %d개가 **저절로 열렸다**(#234와 같은 함정)"
			% [fl, opened_by_itself])
	_ok("floor%d 문 %d개 초기 상태" % [fl, doors.size()])

	# ── 열고 닫기 ──────────────────────────────────────────
	var sample: Node = doors[0]
	var panel0 := sample.get_node_or_null("SDPanel") as StaticBody2D
	var leaf0 := sample.get_node_or_null(sample.get("leaf_visual")) as Node2D
	if panel0 != null and leaf0 != null:
		var want := Vector2(float(sample.get("travel")), float(sample.get("travel_y")))
		sample.call("interact", null)
		await _wait(DOOR_SETTLE)
		if not panel0.position.is_equal_approx(want):
			_fault("floor%d %s: 열었는데 문짝 몸이 안 움직였다 (%s != %s)"
				% [fl, sample.name, panel0.position, want])
		if not leaf0.position.is_equal_approx(want):
			_fault("floor%d %s: 열었는데 문짝 **시각**이 안 따라왔다 (%s != %s)"
				% [fl, sample.name, leaf0.position, want])
		var sh := _polygon_of(panel0)
		if sh != null and not sh.disabled:
			_fault("floor%d %s: 열었는데 충돌이 켜져 있다" % [fl, sample.name])

		sample.call("interact", null)
		await _wait(DOOR_SETTLE)
		if not panel0.position.is_equal_approx(Vector2.ZERO):
			_fault("floor%d %s: 닫았는데 제자리로 안 왔다" % [fl, sample.name])
		if sh != null and sh.disabled:
			_fault("floor%d %s: 닫았는데 충돌이 꺼져 있다" % [fl, sample.name])
		_ok("floor%d %s 여닫기" % [fl, sample.name])

		# 수위가 지나가면 문은 열리되 **전역 효과음은 안 난다**(#609).
		# Sfx는 위치가 없어 층 반대편에서 지나가도 바로 옆처럼 들렸다.
		await _wait(0.6)   # 위 여닫이 소리가 끝나길 기다린다
		var before := _sfx_voices_playing()
		var fake := CharacterBody2D.new()
		fake.add_to_group("janitor")
		node.add_child(fake)
		sample.call("_on_body_entered", fake)
		await process_frame
		if _sfx_voices_playing() > before:
			_fault("floor%d %s: 수위가 문에 들어오자 전역 효과음이 울렸다(#609)"
				% [fl, sample.name])
		await _wait(DOOR_SETTLE)
		if not panel0.position.is_equal_approx(want):
			_fault("floor%d %s: 수위가 들어왔는데 문이 안 열렸다" % [fl, sample.name])
		sample.call("_on_body_exited", fake)
		fake.free()
		_ok("floor%d %s 수위 통과 무음" % [fl, sample.name])

	node.free()
	await process_frame


func _sfx_voices_playing() -> int:
	var sfx: Node = root.get_node_or_null("Sfx")
	if sfx == null:
		return 0
	var count := 0
	for p in sfx.get("_players"):
		if (p as AudioStreamPlayer).playing:
			count += 1
	return count


func _polygon_of(body: Node) -> CollisionPolygon2D:
	for c in body.get_children():
		if c is CollisionPolygon2D:
			return c as CollisionPolygon2D
	return null


## 타이틀·프롤로그 테마(#606) — 화면마다 제 곡이 울리고, 바뀔 때 앞 곡이
## 사라지고, 본편(start_music)이 테마를 걷어 가는가.
func _check_themes() -> void:
	var sfx: Node = root.get_node_or_null("Sfx")
	if sfx == null:
		_fault("테마: Sfx autoload가 없다")
		return
	var fade: float = sfx.get_script().get_script_constant_map().get("THEME_FADE", 1.6)

	var menu: Node = (load(MENU) as PackedScene).instantiate()
	root.add_child(menu)
	await process_frame
	var title_player: AudioStreamPlayer = _expect_theme(sfx, &"title", "타이틀")
	menu.free()

	var intro: Node = (load(INTRO) as PackedScene).instantiate()
	root.add_child(intro)
	await process_frame
	var prologue_player: AudioStreamPlayer = _expect_theme(sfx, &"prologue", "프롤로그")
	if title_player != null and title_player == prologue_player:
		_fault("테마: 타이틀과 프롤로그가 같은 플레이어다(크로스페이드가 아니라 갈아 끼움)")
	await _wait(fade + 0.3)
	if title_player != null and title_player.playing:
		_fault("테마: 프롤로그로 넘어간 뒤에도 타이틀 곡이 멈추지 않았다")
	else:
		_ok("테마 크로스페이드 후 앞 곡 정지")
	intro.free()

	# 본편 진입 — 건너뛰기처럼 인트로가 stop_theme을 안 부른 경로도 덮는가.
	sfx.call("start_music")
	await _wait(fade + 0.3)
	if prologue_player != null and prologue_player.playing:
		_fault("테마: start_music 뒤에도 프롤로그 곡이 울린다")
	else:
		_ok("본편 진입 시 테마 정지")
	sfx.call("stop_music")
	await _wait(0.1)


## 소리 변형(#611) — 수위 발소리가 같은 파일을 연달아 쓰지 않고 넷을 고루 쓰는가.
## 이설 발소리(#621) — 걷기 그림과 같은 자로 한 걸음(WALK_STEP_PX)마다 한 번.
## `_update_sprite(moving, moved)`가 걷기 그림과 발소리를 함께 정하므로 그것을
## 직접 부른다(입력을 흉내 내면 벽·집기에 막혀 거리가 들쭉날쭉하다).
func _check_player_footsteps() -> void:
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 4:
		await process_frame
	var player: Node = main.get_node_or_null("Player")
	if player == null:
		_fault("이설 발소리: Player가 없다")
		main.free()
		return
	var consts: Dictionary = player.get_script().get_script_constant_map()
	var step_px: float = consts.get("WALK_STEP_PX", 160.0)
	var phase: float = consts.get("FOOTSTEP_PHASE_PX", 0.0)
	# **물리 처리를 끈다**(컷신이 이설을 붙잡는 방식). 켜 두면 입력이 없는
	# _physics_process가 매 tick `_update_sprite(false, …)`로 걸은 거리를 0으로
	# 되돌려서, 프레임 사이에 tick이 끼는 느린 기계(CI)에서는 "걸음 사이" 호출이
	# 다시 첫 걸음 경계를 넘었다 — 로컬은 프레임이 빨라 tick이 안 끼어 통과했다.
	player.set_physics_process(false)
	player.call("_update_sprite", false, 0.0)

	# (움직이는가, 이번에 나아간 거리, 이 호출에서 발소리가 나야 하는가)
	var plan := [
		[true, phase * 0.5, false],          # 출발 직후 — 첫 걸음 전
		[true, phase, true],                 # 첫 걸음 경계를 넘음
		[true, 0.0, false],                  # 벽 밀기 — 이동 0
		[true, step_px * 0.5, false],        # 걸음 사이
		[true, step_px * 0.5, true],         # 둘째 걸음
		[false, 0.0, false],                 # 멈춤
		[true, phase * 0.5, false],          # 다시 출발 — 다시 첫 걸음 전부터
	]
	for row in plan:
		var before := _player_step_voices()
		player.call("_update_sprite", row[0], row[1])
		# 물리 tick을 반드시 하나 끼운다 — 기계 속도와 상관없이 CI와 같은 조건.
		await physics_frame
		await process_frame
		var rang := _player_step_voices() > before
		if rang != row[2]:
			_fault("이설 발소리: moving=%s moved=%.0f에서 %s"
				% [row[0], row[1], "소리가 났다" if rang else "소리가 안 났다"])
			main.free()
			await process_frame
			return
		# 다음 줄이 새 발소리를 셀 수 있게 지금 울리는 것을 끊는다.
		_stop_player_step_voices()
	_ok("이설 발소리 박자")
	player.set_physics_process(true)
	main.free()
	await process_frame


func _player_step_voices() -> int:
	var count := 0
	for p in root.get_node("Sfx").get("_players"):
		var player := p as AudioStreamPlayer
		if player.playing and player.stream != null \
				and player.stream.resource_path.get_file().begins_with("player_step"):
			count += 1
	return count


func _stop_player_step_voices() -> void:
	for p in root.get_node("Sfx").get("_players"):
		var player := p as AudioStreamPlayer
		if player.stream != null and player.stream.resource_path.get_file().begins_with("player_step"):
			player.stop()


func _check_variants() -> void:
	var sfx: Node = root.get_node_or_null("Sfx")
	if sfx == null:
		_fault("변형: Sfx autoload가 없다")
		return
	var seen := {}
	var previous: AudioStream = null
	for i in 40:
		var stream: AudioStream = sfx.call("variant", &"janitor_step")
		if stream == null:
			_fault("변형: janitor_step 변형을 못 읽었다")
			return
		if stream == previous:
			_fault("변형: 같은 발소리가 연달아 나왔다(%s)" % stream.resource_path)
			return
		previous = stream
		seen[stream.resource_path] = true
	if seen.size() != 4:
		_fault("변형: 발소리 변형 4개 중 %d개만 나왔다" % seen.size())
		return
	var plain: AudioStream = sfx.call("variant", &"pickup")
	if plain == null or not plain.resource_path.ends_with("pickup.wav"):
		_fault("변형: 변형이 없는 소리(pickup)가 그대로 안 나온다")
		return
	_ok("발소리 변형")


## Ogg로 구운 음악(#855)을 Godot이 마스터 wav와 같은 길이로 읽는가. 인코더
## 패딩·프리스킵을 디코더가 안 잘라 내면 한 바퀴가 길어져 루프 박자가 밀린다.
## 마스터는 `.gdignore` 폴더라 리소스가 아니므로 wav 헤더를 직접 읽는다.
func _check_music_ogg_length(sfx: Node) -> void:
	var consts: Dictionary = sfx.get_script().get_script_constant_map()
	var pairs := {}
	for id in consts.get("MUSIC_OGG", []):
		pairs["res://assets/audio/%s.ogg" % id] = "res://assets/audio/masters/%s.wav" % id
	for id in consts.get("EXTERNAL", {}):
		var path: String = consts["EXTERNAL"][id]
		if path.ends_with(".ogg"):
			pairs[path] = path.replace("res://assets/audio/", "res://assets/audio/masters/").replace(".ogg", ".wav")
	if pairs.size() != 8:
		_fault("음악 ogg: 8곡이어야 하는데 %d곡이다" % pairs.size())
		return
	for ogg_path in pairs:
		var master_samples := _wav_samples(pairs[ogg_path])
		var stream := load(ogg_path) as AudioStreamOggVorbis
		if stream == null or master_samples <= 0:
			_fault("음악 ogg: %s 또는 마스터를 못 읽었다" % ogg_path)
			continue
		var got := roundi(stream.get_length() * 22050.0)
		if absi(got - master_samples) > 1:
			_fault("음악 ogg: %s 길이 %d샘플 ≠ 마스터 %d샘플" % [ogg_path, got, master_samples])
			return
	_ok("음악 ogg 길이 = 마스터 길이 (%d곡)" % pairs.size())


## 16bit 모노 wav의 샘플 수(data 청크 크기 / 2). 못 읽으면 -1.
func _wav_samples(path: String) -> int:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return -1
	f.seek(12)
	while f.get_position() + 8 <= f.get_length():
		var tag := f.get_buffer(4).get_string_from_ascii()
		var size := f.get_32()
		if tag == "data":
			return size / 2
		f.seek(f.get_position() + size + (size & 1))
	return -1


## 지금 테마가 id이고 그 곡을 실제로 틀고 있는가. 틀고 있는 플레이어를 돌려준다.
func _expect_theme(sfx: Node, id: StringName, label: String) -> AudioStreamPlayer:
	if StringName(sfx.get("_theme_id")) != id:
		_fault("테마: %s 화면인데 현재 테마가 '%s'다" % [label, sfx.get("_theme_id")])
		return null
	var players: Array = sfx.get("_theme_players")
	var player := players[int(sfx.get("_theme_index"))] as AudioStreamPlayer
	# 테마는 전부 Ogg Vorbis다(#855).
	if player.stream == null or not player.stream.resource_path.ends_with("%s.ogg" % id):
		_fault("테마: %s 플레이어에 %s.ogg가 안 물려 있다" % [label, id])
		return null
	var ogg := player.stream as AudioStreamOggVorbis
	if ogg == null or not ogg.loop:
		_fault("테마: %s 곡에 루프가 안 걸렸다" % label)
		return null
	if not player.playing:
		_fault("테마: %s 곡이 재생 중이 아니다" % label)
		return null
	_ok("테마 %s" % label)
	return player


## 프롤로그 — 건너뛰기 버튼이 살아 있는가(#231).
func _check_intro() -> void:
	var packed: PackedScene = load(INTRO)
	if packed == null:
		_fault("intro: 씬을 못 읽었다")
		return
	var node: Node = packed.instantiate()
	root.add_child(node)
	await process_frame
	await process_frame

	var skip := node.get_node_or_null("SkipButton") as Button
	if skip == null:
		_fault("intro: SkipButton이 없다")
	else:
		if skip.pressed.get_connections().is_empty():
			_fault("intro: SkipButton의 pressed가 아무 데도 연결돼 있지 않다")
		# 포커스를 받으면 스페이스·엔터가 대사 넘기기 대신 버튼을 누른다.
		if skip.focus_mode != Control.FOCUS_NONE:
			_fault("intro: SkipButton의 focus_mode가 FOCUS_NONE이 아니다")
		# 배포 빌드에서도 보여야 한다(#639) — 예전에는 OS.is_debug_build()로 숨겼다.
		if not skip.visible:
			_fault("intro: SkipButton이 숨어 있다")
		_ok("intro SkipButton")
	node.free()
	await process_frame


## 미술실 도입부(#409) — 단서 두 개를 조사하면 수위가 오는가.
##
## 조립 씬(`main.tscn`)째로 띄운다. 장면 진행자가 층 씬 안에 있고 플레이어·
## GameState·HUD를 전부 필요로 하기 때문이다.
## 같은 자막이 겹쳐 나오지 않는가(#505).
##
## `interactable.gd`는 E를 누를 때마다 `request_notice`를 부르고(되풀이 조사는
## 의도된 동작이다, #301) 대기열은 받은 것을 그대로 쌓았다 — E를 세 번 누르면
## 같은 문장이 세 번 떴다. **대기열 길이로 본다**: 첫 줄은 곧바로 꺼내 찍히므로
## 같은 줄 셋을 넣으면 대기열이 비어 있어야 하고, 다른 줄 둘을 넣으면 둘이 남는다.
## 표시 횟수를 시그널로 세면 안 된다 — `request_speech`는 방출이라 한 프레임에
## 다 잡힌다(#454).
func _check_subtitle_queue() -> void:
	var packed: PackedScene = load(MAIN)
	var main: Node = packed.instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	var gs: Node = get_first_node_in_group("game_state")
	var hud: Node = get_first_node_in_group("hud")
	if gs == null or hud == null:
		_fault("자막: game_state 또는 hud를 못 찾았다")
		main.free()
		await process_frame
		return
	if not hud.has_method("is_speaking"):
		_fault("자막: hud.is_speaking()이 없다")
	# 시작 안내(`START_HINT`)가 흐르는 중이다 — 비워진 뒤에 검사한다.
	await hud.call("await_speech_drained")
	await _wait(0.3)

	for i in 3:
		gs.call("request_notice", "스모크 중복 검사 줄.")
	await process_frame
	var queue: Array = hud.get("_speech_queue")
	if queue.size() != 0:
		_fault("자막: 같은 줄 셋을 넣었는데 대기열에 %d줄 남았다(중복)" % queue.size())
	else:
		_ok("자막 중복 억제")

	for t in ["스모크 줄 A.", "스모크 줄 B."]:
		gs.call("request_notice", t)
	await process_frame
	queue = hud.get("_speech_queue")
	if queue.size() != 2:
		_fault("자막: 서로 다른 줄 둘이 대기열에 안 들어갔다(%d줄)" % queue.size())
	else:
		_ok("자막 대기열 서로 다른 줄 유지")
	main.free()
	await process_frame


## 자막은 띄어쓰기 자리에서만 줄을 바꾼다(#770). Godot 자동 줄바꿈은 한글 음절 사이를
## 다 끊는 자리로 봐서 "애 / 들"처럼 어절이 쪼개졌다. 줄바꿈이 전부 원문의 띄어쓰기를
## 바꾼 것이고, 화면 줄 수가 그 줄바꿈 수와 같아야 한다(= 자동 줄바꿈이 끼어들지 않았다).
func _check_subtitle_wrap() -> void:
	var sub: Node = (load("res://scenes/ui/subtitle_dialogue.tscn") as PackedScene).instantiate()
	root.add_child(sub)
	await process_frame
	var text := "손때 묻은 공책. 이름과 짧은 판단이 줄줄이 적혀 있다. '강유진 — 후배 때림.' '임나연 — 애들 시켜 한 명을 따돌림.' 그리고 마지막 줄. '조민혁 — 기물 파손. 집에서 맞고 온다는 걸 안다. 다른 애한테도 그럴지는 확실하지 않다. 그래도 만약을 위해.'"
	sub.call("show_line", "", text)
	sub.call("skip_typing")
	for i in 3:
		await process_frame
	var label: Label = sub.get_node("Lines/TextLabel")
	var shown := label.text
	var breaks := shown.count("\n")
	if shown.replace("\n", " ") != text:
		_fault("자막 줄바꿈: 띄어쓰기가 아닌 자리에 줄바꿈이 들어갔다")
	elif breaks < 1:
		_fault("자막 줄바꿈: 긴 줄인데 줄바꿈을 안 넣었다(자동 줄바꿈이 어절을 끊는다)")
	elif label.get_line_count() != breaks + 1:
		_fault("자막 줄바꿈: 화면 %d줄 ≠ 넣은 줄바꿈 %d + 1 — 자동 줄바꿈이 끼어들었다" % [label.get_line_count(), breaks])
	else:
		_ok("자막 어절 단위 줄바꿈(%d줄)" % (breaks + 1))
	sub.free()
	await process_frame


## 단서 문구를 문장마다 따로 띄우는가(#841). 인용 안은 안 끊고, 짧은 문장 줄은 묶고,
## 같은 단서를 표시 중에 다시 조사해도 문장이 뒤섞이지 않아야 한다.
func _check_sentence_split() -> void:
	var notebook := "손때 묻은 공책. 이름과 짧은 판단이 줄줄이 적혀 있다. '강유진 — 후배 때림.' '임나연 — 애들 시켜 한 명을 따돌림.' 그리고 마지막 줄. '조민혁 — 기물 파손. 집에서 맞고 온다는 걸 안다. 다른 애한테도 그럴지는 확실하지 않다. 그래도 만약을 위해.'"
	var parts := SubtitleDialogue.split_sentences(notebook)
	if parts.size() != 6 or not parts[5].begins_with("'조민혁") or not parts[5].ends_with("만약을 위해.'"):
		_fault("문장 나누기: 수위 공책이 인용 단위로 안 나뉜다 %s" % [parts])
	else:
		_ok("문장 나누기: 인용 안은 안 끊는다")
	var dates := SubtitleDialogue.split_sentences("벽에 날짜가 적혀 있다. 3월 14일. 5월 22일. 8월 9일. 11월 3일. 1월 18일. 다섯 개. 뉴스에서 들은 실종 시기와 같다.")
	if dates.size() != 3 or not (dates[1].begins_with("3월 14일.") and dates[1].ends_with("다섯 개.")):
		_fault("문장 나누기: 짧은 문장 줄이 한 줄로 안 묶인다 %s" % [dates])
	else:
		_ok("문장 나누기: 짧은 문장 묶기")
	var mid := SubtitleDialogue.split_sentences("사안 파일. 표지에 '생활지도부' 도장이 찍혀 있다. '2F 계단' 고리에는 점검표가 걸려 있다.")
	var taeho := SubtitleDialogue.split_sentences("벽에 쪽지가 붙어 있다. '민혁아, 과학실 기구 부수지 마. 열쇠 여기 숨겨둘게. -태호' 쪽지 밑 못에는 아무것도 걸려 있지 않다.")
	if mid.size() != 3 or taeho.size() != 3 or not taeho[1].ends_with("-태호'"):
		_fault("문장 나누기: 문장 가운데 인용·여러 문장 인용 처리 %s / %s" % [mid, taeho])
	else:
		_ok("문장 나누기: 짧은 인용은 문장 안, 여러 문장 인용은 끊는다")

	# HUD — 첫 문장만 뜨고, 연타해도 문장이 다시 붙지 않는다.
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	var hud: Node = main.get_node_or_null("HUD")
	var gs: Node = main.get_node_or_null("GameState")
	if hud == null or gs == null:
		_fault("문장 나누기: HUD/GameState를 못 찾았다")
		await _drop_scenes(main)
		return
	await _until(func() -> bool: return not bool(hud.call("is_speaking")), 8.0)
	var msg := "구석 사물함에 체육복 상의가 개켜져 있다. 이름표는 3학년 1반 강유진. 주머니에서 나온 쪽지 — '유진아 후배 병원 갔다더라.'"
	gs.call("request_notice_sentences", msg)
	await process_frame
	await process_frame
	var label := hud.get_node("Root/Subtitle/Lines/TextLabel") as Label
	var queued := (hud.get("_speech_queue") as Array).size()
	if label.text.replace("\n", " ") != "구석 사물함에 체육복 상의가 개켜져 있다." or queued != 2:
		_fault("문장 나누기: 첫 문장만 떠야 한다 (\"%s\", 대기 %d)" % [label.text, queued])
	else:
		_ok("문장 나누기: 첫 문장만 뜨고 나머지는 대기열")
	# **둘째 문장이 떠 있을 때** 다시 조사한다 — 그때는 첫 문장이 화면에도 대기열에도
	# 없어서, 한 줄씩 거르면(#505) 첫 문장만 다시 붙어 셋째 뒤에 나온다.
	await _until(func() -> bool:
		return label.text.replace("\n", " ") == "이름표는 3학년 1반 강유진.", 8.0)
	# 대기열 크기를 고정값으로 보지 않는다 — 시작 힌트(floor_manager)가 조금 늦게 끼어든다.
	var before := (hud.get("_speech_queue") as Array).size()
	gs.call("request_notice_sentences", msg)
	await process_frame
	var q: Array = hud.get("_speech_queue")
	var readded := false
	for line: Array in q:
		if String(line[1]) == "구석 사물함에 체육복 상의가 개켜져 있다.":
			readded = true
	if readded or q.size() != before:
		_fault("문장 나누기: 둘째 문장 표시 중 다시 조사했더니 문장이 뒤섞였다 (대기 %d → %d)"
			% [before, q.size()])
	else:
		_ok("문장 나누기: 연타해도 안 섞인다")
	await _drop_scenes(main)


func _check_artroom_intro() -> void:
	var packed: PackedScene = load(MAIN)
	if packed == null:
		_fault("main: 씬을 못 읽었다")
		return
	var main: Node = packed.instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	await _wait(0.4)

	var bg: Node = main.get_node_or_null("Background")
	var intro: Node = bg.get_node_or_null("ArtRoomIntro") if bg != null else null
	if intro == null:
		_fault("main: 4층 ArtRoomIntro를 못 찾았다")
		main.free()
		return

	# 창문·문·단서가 다 붙어 있는가
	for want in ["PrepWindowEscape", "ArtRoomDoor", "KoreanBook", "SiwooPainting",
			"Belongings", "DateWall", "HideArtCabinet"]:
		if bg.get_node_or_null(want) == null:
			_fault("main: 4층에 %s가 없다" % want)
	_ok("4층 도입부 노드")

	# 4층 은신처는 미술실 캐비닛 하나뿐이다(#838). 2막의 수위는 늘 그 앞에서 자백하므로
	# 다른 데 숨을 수 있으면 수위가 시야 마스크 밖에 서서 자막만 흘러간다.
	var hides: Array[String] = []
	for c in bg.get_children():
		if String(c.name).begins_with("Hide") and c.has_method("interact"):
			hides.append(String(c.name))
	if hides != ["HideArtCabinet"]:
		_fault("main: 4층 은신처가 미술실 캐비닛 하나가 아니다 %s(#838)" % [hides])
	else:
		_ok("4층 은신처 하나")

	# 창문 컷신(#468) — 생성기가 대사를 안 실으면 계단처럼 지나가 버린다.
	var win: Node = bg.get_node_or_null("PrepWindowEscape")
	if win != null:
		var cl: PackedStringArray = win.get("cutscene_lines")
		if cl.is_empty():
			_fault("창문: 내려가는 컷신 대사가 비어 있다")
		elif not String(win.get("cutscene_speaker")) == "이설":
			_fault("창문: 컷신 화자가 이설이 아니다 (%s)" % win.get("cutscene_speaker"))
		else:
			_ok("창문 컷신 대사 %d줄" % cl.size())

	# 단서 하나로는 안 오고
	bg.get_node("SiwooPainting").call("interact", null)
	await _wait(0.2)
	if bool(intro.get("_fired")):
		_fault("도입부: 단서 하나만 조사했는데 수위가 왔다")
	var player: Node = main.get_node_or_null("Player")
	var cam := player.get_node_or_null("Camera2D") as Camera2D if player != null else null
	var prompt: CanvasItem = player.get_node_or_null("Visuals/Anchor/InteractPrompt") \
			if player != null else null

	# 둘이면 온다. **단서 옆에 서서** 부른다 — 실제 플레이에서는 늘 그렇고, 그래야
	# 머리 위 `[E] 조사하기`가 떠 있는 채로 장면에 들어간다(#892).
	var stood := await _stand_by(player, bg.get_node("Belongings") as Node2D, prompt)
	bg.get_node("Belongings").call("interact", null)
	await _wait(0.2)
	if not bool(intro.get("_fired")):
		_fault("도입부: 단서 둘을 조사했는데 수위가 오지 않는다")
	else:
		_ok("도입부 발동 조건")

	# 장면 동안 머리 위 프롬프트가 붙박이면 안 된다(#892) — `_freeze`가 물리 처리를
	# 끊으면 프롬프트 갱신도 멈춰 마지막 상태로 굳는다.
	if not stood:
		_fault("도입부 1막: 소지품 봉투 옆에 서도 [E] 프롬프트가 안 떠서 검사 전제가 안 선다")
	elif not await _until(func() -> bool:
			return player != null and not player.is_physics_processing(), 5.0):
		_fault("도입부 1막: 장면이 시작됐는데 조작이 안 끊긴다")
	elif prompt != null and prompt.visible:
		_fault("도입부 1막: 문 클로즈업 동안 머리 위 [E] 프롬프트가 남았다 (%s)" % prompt.get("text"))
	else:
		_ok("도입부 1막 프롬프트 감춤")

	# ── 1막: 조작이 돌아오고 숨을 유예가 돈다(#465) ─────────────────
	if not await _until(func() -> bool:
			return player != null and player.is_physics_processing(), 20.0):
		_fault("도입부 1막: 장면이 끝났는데 조작이 안 돌아온다(20초 대기)")
	elif cam != null:
		if not cam.offset.is_equal_approx(Vector2.ZERO):
			_fault("도입부 1막: 클로즈업 뒤 카메라 offset이 안 돌아왔다 (%s)" % cam.offset)
		if not cam.zoom.is_equal_approx(Vector2(1.25, 1.25)):
			_fault("도입부 1막: 클로즈업 뒤 카메라 zoom이 안 돌아왔다 (%s)" % cam.zoom)
		_ok("도입부 1막 카메라 복귀")
	if not await _until(func() -> bool:
			return float(intro.get("_hide_left")) > 0.0, 10.0):
		_fault("도입부 1막: 숨을 유예가 안 돈다(10초 대기)")
	else:
		_ok("도입부 1막 숨을 유예")

	# 숨을 곳을 화면에 가리키는가(#478) — 월드 표시만으로는 어둠에 묻힌다.
	var wp: Control = main.get_node_or_null("HUD/Root/Waypoint")
	if wp == null:
		_fault("도입부 1막: HUD에 Waypoint가 없다")
	elif not await _until(func() -> bool: return wp.visible, 10.0):
		_fault("도입부 1막: 숨을 곳 화면 표시가 안 뜬다(10초 대기)")
	else:
		_ok("도입부 1막 숨을 곳 화면 표시")

	# ── 2막: 숨으면 수위가 실제로 들어온다 ────────────────────────
	var jan := bg.get_node_or_null("IntroJanitor") as Node2D
	if jan == null:
		_fault("도입부: IntroJanitor가 없다")
	elif jan.visible:
		_fault("도입부: 숨기 전인데 수위가 벌써 보인다")
	# 캐비닛 앞에 서서 숨는다 — 머리 위에 `[E] 숨기`가 뜬 채로 2막에 들어간다(#892).
	var stood_hide := await _stand_by(player, bg.get_node("HideArtCabinet") as Node2D, prompt)
	bg.get_node("HideArtCabinet").call("interact", player)
	if player.get("is_hiding") != true:
		_fault("도입부 2막: 캐비넷에 숨지 못했다")
	if not await _until(func() -> bool: return bool(intro.get("_scene_locked")), 5.0):
		_fault("도입부 2막: 숨었는데 자백 장면이 시작되지 않는다")
	else:
		_ok("도입부 2막 시작")
	if wp != null and not await _until(func() -> bool: return not wp.visible, 5.0):
		_fault("도입부 2막: 숨었는데 숨을 곳 표시가 안 사라진다")
	elif wp != null:
		_ok("도입부 2막 표시 사라짐")
	if jan != null and not await _until(func() -> bool: return jan.visible, 20.0):
		_fault("도입부 2막: 수위가 안 보인다(20초 대기)")
	# 장면 도중에는 캐비넷에서 못 나온다
	if player.is_processing_unhandled_input():
		_fault("도입부 2막: 장면 도중인데 입력이 살아 있다(캐비넷에서 나갈 수 있다)")
	else:
		_ok("도입부 2막 입력 잠금")
	# 입력이 잠겼는데 `[E] 나오기`가 떠 있으면 눌러도 안 되는 안내다(#892).
	if not stood_hide:
		_fault("도입부 2막: 캐비닛 옆에 서도 [E] 프롬프트가 안 떠서 검사 전제가 안 선다")
	elif prompt != null and prompt.visible:
		_fault("도입부 2막: 자백 동안 머리 위 [E] 프롬프트가 남았다 (%s)" % prompt.get("text"))
	else:
		_ok("도입부 2막 프롬프트 감춤")
	# 캐비넷 앞까지 오는가 — WallFade 마스크가 389px 밖을 검게 칠한다
	var cabinet := bg.get_node("HideArtCabinet") as Node2D
	if jan != null and not await _until(func() -> bool:
			return jan.position.distance_to(cabinet.position) <= FADE_RADIUS, 30.0):
		_fault("도입부 2막: 수위가 캐비넷 %dpx 안까지 안 온다 (가장 가까웠던 곳 %.0fpx)"
			% [FADE_RADIUS, jan.position.distance_to(cabinet.position)])
	else:
		_ok("도입부 2막 수위가 캐비넷 앞까지")

	# ── 3막: 수위가 나가고 유예가 돈다 ────────────────────────────
	if not await _until(func() -> bool: return float(intro.get("_grace")) > 0.0, 60.0):
		_fault("도입부 3막: 자백이 끝났는데 유예 타이머가 안 돈다(60초 대기)")
	else:
		_ok("도입부 3막 유예 시작")
		# 조작이 돌아오면 프롬프트도 돌아와야 한다 — 아직 캐비닛 안이라 `[E] 나오기`(#892).
		if prompt != null and not await _until(func() -> bool: return prompt.visible, 2.0):
			_fault("도입부 3막: 조작이 돌아왔는데 캐비닛 안 [E] 프롬프트가 안 돌아온다")
		else:
			_ok("도입부 3막 프롬프트 복귀")
	# **여기서 붙잡아 둔다** — 유예는 매 프레임 줄어들어 아래 검사까지 가면 값이 달라진다.
	var grace_at_start := float(intro.get("_grace"))
	if jan != null and jan.visible:
		_fault("도입부 3막: 수위가 나갔는데 아직 보인다")
	if not player.is_processing_unhandled_input():
		_fault("도입부 3막: 장면이 끝났는데 입력이 안 돌아왔다")
	else:
		_ok("도입부 3막 조작 복귀")

	# ── 책 없이 3막에 들어온 런(#477) ─────────────────────────────
	# **이 스모크가 곧 그 런이다** — 국어책을 안 챙기고 단서 둘로 수위를 불렀다.
	# 정상 경로인데(방아쇠 둘 중 하나가 책과 무관하다) 전에는 창문이 거절하고
	# 유예가 다 돌아 그대로 죽었다. 안내도 창문 앞 말고는 없었다.
	var gs: Node = get_first_node_in_group("game_state")
	var need := String(win.get("required_item_id")) if win != null else ""
	var consts: Dictionary = intro.get_script().get_script_constant_map()
	var grace_base: float = float(consts.get("GRACE_SECONDS", 44.0))
	if gs == null or need.is_empty():
		_fault("도입부 3막: game_state(%s) 또는 창문 요구 아이템(%s)을 못 찾았다"
			% [gs, need])
	elif bool(gs.call("has_item", need)):
		_fault("도입부 3막: 스모크가 %s를 이미 들고 있어 책 없는 경로를 못 본다" % need)
	else:
		# **유예는 책 유무로 가르지 않는다**(#506) — 읽는 시간이 걷는 시간보다 크고,
		# 그 방향이 걷는 거리와 반대다(근거는 `GRACE_SECONDS` 주석). 상수와 같은지만 본다.
		if absf(grace_at_start - grace_base) > 1.0:
			_fault("도입부 3막: 유예가 상수와 다르다 (%.1f초, 상수 %.1f초)"
				% [grace_at_start, grace_base])
		else:
			_ok("도입부 3막 유예 %.1f초" % grace_at_start)
		# 국어책을 화면에서 가리킨다 — 2막에서 한 번 걷힌 표시가 다시 뜬다.
		if wp == null:
			_fault("도입부 3막: HUD에 Waypoint가 없다")
		elif not await _until(func() -> bool: return wp.visible, 5.0):
			_fault("도입부 3막: 책이 없는데 국어책 표시가 안 뜬다(5초 대기)")
		else:
			_ok("도입부 3막 국어책 화면 표시")
		# 챙기면 표시가 **창문으로 옮겨 간다**(#700). 가방에 있는 것을 계속 가리키면
		# 안 되고(#477), 걷기만 하면 다음 목표를 화면에서 못 찾는다 — 예전에는 3막이
		# 창문을 한 번도 가리키지 않았다.
		bg.get_node("KoreanBook").call("interact", player)
		await process_frame
		var win_pos: Vector2 = win.global_position if win != null else Vector2.INF
		if not bool(gs.call("has_item", need)):
			_fault("도입부 3막: 국어책을 조사했는데 가방에 안 들어왔다")
		elif wp == null:
			_fault("도입부 3막: HUD에 Waypoint가 없다")
		elif not await _until(func() -> bool:
				return wp.visible and Vector2(wp.get("_target")).distance_to(win_pos) < 4.0, 5.0):
			_fault("도입부 3막: 국어책을 챙겼는데 표시가 창문으로 안 옮겨 간다 (보임 %s, 목표 %s, 창문 %s)"
				% [wp.visible, wp.get("_target"), win_pos])
		else:
			_ok("도입부 3막 국어책 챙긴 뒤 표시가 창문으로")
			# 다시 조사해도 "챙겼어" 대사는 한 번뿐이다(#811).
			var said := [0]
			var counter := func(_sp: String, msg: String, _em: String = "") -> void:
				if msg.contains("챙겼어"):
					said[0] += 1
			gs.connect("speech_requested", counter)
			bg.get_node("KoreanBook").call("interact", player)
			bg.get_node("KoreanBook").call("interact", player)
			await process_frame
			gs.disconnect("speech_requested", counter)
			if said[0] != 0:
				_fault("도입부 3막: 국어책 재조사마다 '챙겼어' 대사가 되풀이된다 (%d회)" % said[0])
			else:
				_ok("도입부 3막 국어책 재조사 시 '챙겼어' 반복 없음")

	# ── 창문으로 내려가기 시작하면 유예가 끊긴다(#472) ─────────────
	# 컷신(#468)이 도는 18초 동안에도 4층 씬은 살아 있어 유예(20초)가 계속 돌았고,
	# 창문에 제때 닿아도 컷신 도중에 게임 오버가 났다.
	if win != null and not win.has_signal("travel_started"):
		_fault("창문: 하강 시작을 알리는 travel_started 신호가 없다")
	elif win != null:
		win.emit_signal("travel_started")
		await process_frame
		if float(intro.get("_grace")) > 0.0:
			_fault("도입부: 창문으로 내려가기 시작했는데 유예가 계속 돈다 (%.1f초)"
				% intro.get("_grace"))
		elif intro.is_processing():
			_fault("도입부: 창문으로 내려가기 시작했는데 타이머가 안 꺼졌다")
		else:
			_ok("창문 하강 시 유예 정지")

	# ── 창문 컷신에서 걷기 그림이 굴러가는지(#594) ────────────────
	# 컷신은 조작을 끊으려고 `set_physics_process(false)`를 거는데, 걷기 프레임을
	# 정하는 `_update_sprite()`가 그 안에서만 불린다 — 그래서 위치만 옮기던
	# 시절에는 이설이 **대기 포즈로 미끄러졌다**. 연출용 이동 API를 직접 굴려
	# 프레임이 실제로 넘어가는지 본다(컷신 전체를 돌리면 20초가 넘는다).
	var spr: Sprite2D = null
	if player != null:
		spr = player.get_node_or_null("Visuals/Anchor/Body") as Sprite2D
	if player == null or spr == null or not player.has_method("scripted_step"):
		_fault("컷신 걷기: 연출용 이동 API(scripted_step)나 스프라이트가 없다")
	else:
		var pmap: Dictionary = player.get_script().get_script_constant_map()
		var backs: Array = pmap.get("BACK_TEXTURES", [])
		player.call("begin_scripted_motion")
		await process_frame
		if player.is_physics_processing():
			_fault("컷신 걷기: 연출 이동에 들어갔는데 조작이 살아 있다")
		if prompt != null and prompt.visible:
			_fault("컷신 걷기: 컷신 동안 머리 위 [E] 프롬프트가 남았다")
		# 창문은 위쪽 외벽이다 — 위로 걸으면 뒷모습 네 장이 돌아야 한다.
		var from: Vector2 = player.get("global_position")
		var seen := {}
		var wrong := 0
		for i in 40:
			player.call("scripted_step", from + Vector2(0.0, -float(i) * 5.3),
				Vector2.UP, 320.0 / 60.0)
			seen[spr.texture] = true
			if not backs.has(spr.texture):
				wrong += 1
		if seen.size() < 2:
			_fault("컷신 걷기: 연출 이동인데 그림이 %d장뿐이다 — 대기 포즈로 미끄러진다"
				% seen.size())
		elif wrong > 0:
			_fault("컷신 걷기: 위로 걷는데 뒷모습이 아닌 프레임이 %d번 나왔다" % wrong)
		else:
			_ok("컷신 걷기 프레임 %d장 순환" % seen.size())
		player.call("end_scripted_motion")
		await process_frame
		if spr.texture != pmap.get("IDLE_TEXTURE"):
			_fault("컷신 걷기: 끝났는데 대기 포즈로 안 돌아왔다")
		elif not player.is_physics_processing():
			_fault("컷신 걷기: 끝났는데 조작이 안 돌아왔다")
		else:
			_ok("컷신 걷기 뒤 대기 포즈·조작 복귀")

	# ── 창문 컷신이 대사 끝에 맞춰 넘어가는지(#618) ───────────────
	# 예전에는 줄당 2.6초를 **고정으로** 기다려, 자막이 빨라진 뒤(#514·#563·#569)
	# 마지막 줄이 사라지고도 6초를 빈 화면으로 기다렸다. 반대로 짧으면 대사를
	# 자르고 페이드한다. 자막 대기열이 빈 순간과 층 전환이 시작된 순간을 잰다.
	var hud: Node = get_first_node_in_group("hud")
	if win == null or hud == null or player == null:
		_fault("창문 컷신: 창문(%s)·HUD(%s)·플레이어(%s)를 못 찾았다" % [win, hud, player])
	else:
		# 앞 단계의 자막(국어책 등)이 다 빠진 뒤에 시작해야 창문 대사만 잰다.
		await _until(func() -> bool: return not bool(hud.get("_draining")), 20.0)
		win.call("interact", player)
		var t0 := Time.get_ticks_msec()
		var drained_at := -1
		var travel_at := -1
		var draining_at_travel := false
		var stairs_voices := 0
		# 대사는 카메라 이동·창틀까지 걷기가 끝난 뒤에 나온다 — 그 전의 "빈 대기열"을
		# 끝으로 세면 안 되므로 한 번 배출이 시작된 뒤부터 본다.
		var saw_draining := false
		while Time.get_ticks_msec() - t0 < 40000:
			await process_frame
			var now := Time.get_ticks_msec()
			var draining := bool(hud.get("_draining"))
			if draining:
				saw_draining = true
			elif saw_draining and drained_at < 0:
				drained_at = now
			if bool(main.get("changing_floor")):
				travel_at = now
				draining_at_travel = bool(hud.get("_draining"))
				# 계단 소리가 한 번만 나는가(#810) — 창문 노드와 층 관리자가 둘 다 냈었다.
				var sfx: Node = root.get_node_or_null("Sfx")
				if sfx != null:
					var st: AudioStream = sfx.call("variant", &"stairs")
					for pl in sfx.get("_players"):
						if pl.playing and pl.stream == st:
							stairs_voices += 1
				break
		if travel_at < 0:
			_fault("창문 컷신: 40초가 지나도 층 전환이 시작되지 않는다")
		elif stairs_voices != 1:
			_fault("창문 컷신: 층 전환 때 계단 소리가 %d번 겹쳐 난다 (1번이어야 한다)" % stairs_voices)
		elif draining_at_travel or drained_at < 0:
			_fault("창문 컷신: 대사가 다 나오기 전에 층을 넘긴다 (%.1f초)"
				% ((travel_at - t0) / 1000.0))
		elif travel_at - drained_at > 1000:
			_fault("창문 컷신: 대사가 끝나고 %.1f초를 빈 화면으로 기다린다"
				% ((travel_at - drained_at) / 1000.0))
		else:
			_ok("창문 컷신: 대사 끝 %.2f초 뒤 전환 (전체 %.1f초)"
				% [(travel_at - drained_at) / 1000.0, (travel_at - t0) / 1000.0])

		# ── 3층에 내려선 뒤 위층에서 수위가 돌아온다(#700) ──────────
		# 원문(story.md 3-5)의 마지막 대사. **페이드 중에 나오면 안 보인다** —
		# `UI`(FadeRect)가 `HUD`와 같은 layer 3인데 뒤에 선언돼 위로 온다.
		# 그래서 대사가 나온 순간 층 전환이 끝나 있었는지(`changing_floor`)를 본다.
		var gs2: Node = get_first_node_in_group("game_state")
		if travel_at >= 0 and gs2 != null:
			var heard := {"at_changing": true, "seen": false}
			var on_speech := func(speaker: String, text: String, _e: String = "") -> void:
				if speaker == "수위" and text.contains("없구만") and not heard["seen"]:
					heard["seen"] = true
					heard["at_changing"] = bool(main.get("changing_floor"))
			gs2.connect("speech_requested", on_speech)
			await _until(func() -> bool: return bool(heard["seen"]), 10.0)
			gs2.disconnect("speech_requested", on_speech)
			if not bool(heard["seen"]):
				_fault("창문 하강: 3층에 내려선 뒤 수위의 '없구만'이 안 나온다(10초 대기)")
			elif bool(heard["at_changing"]):
				_fault("창문 하강: 도착 대사가 페이드가 걷히기 전에 나왔다 — 까만 화면 아래 깔린다")
			elif int(main.get("current_floor")) != 3:
				_fault("창문 하강: 도착 대사가 3층이 아닌 곳에서 나왔다 (%s층)" % main.get("current_floor"))
			else:
				_ok("창문 하강: 3층 도착 뒤 위층의 수위 대사")

	main.free()
	await process_frame


## 잉크통(#169)이 실제로 수위를 맞히는가(#600).
##
## **정적 검사로는 절대 못 잡는 유형이다.** 물리 레이의 의미(`hit_from_inside`가
## 기본 false라 출발점을 품은 충돌체는 보고되지 않는다)와 던지는 방향이 얽힌
## 문제라, 프레임을 돌려 실제로 던져 봐야 드러난다. 실제로 이 셋 다 게임에
## 들어간 채로 남아 있었다(#600) — 던지면 거의 늘 "빗나갔다"였다.
##
## 수위를 미리 **잉크에 멀게 해 세워 둔다**(`blind_timer = 3.0`). 그러면
## `_physics_process`가 곧바로 돌아 나가 추격·접촉 판정이 아예 안 돌므로,
## 검사 도중에 이설을 붙잡아 게임 오버 씬으로 넘어가는 일이 없다. 맞으면
## `blind()`가 `maxf`로 5초를 새로 얹으므로 4.5초를 넘는지로 가른다.
## 세로 벽 너머에서는 붙잡지 않는다(#807). 두께 16px 벽을 사이에 두면 두 중심이
## 33px까지 가까워져 거리(CONTACT_DISTANCE 36)만으로는 붙잡혔다. 같은 거리라도
## 벽이 없으면 붙잡아야 한다(양성 대조).
func _check_catch_through_wall() -> void:
	var packed: PackedScene = load(MAIN)
	var main: Node = packed.instantiate()
	root.add_child(main)
	for _i in 8:
		await process_frame
	main.call("travel_to", 3)
	if not await _until(func() -> bool:
			return not bool(main.get("changing_floor")), 6.0):
		_fault("벽 너머 접촉: 3층 전환이 끝나지 않는다")
		main.free()
		return
	var player := main.get_node_or_null("Player") as Node2D
	var janitor := main.get_node_or_null("Janitor") as Node2D
	var walls := main.get_node_or_null("Background").find_children("RoomWalls", "StaticBody2D", true, false)
	if player == null or janitor == null or walls.is_empty():
		_fault("벽 너머 접촉: Player·Janitor·RoomWalls를 못 찾았다")
		main.free()
		return
	# 세로로 길고 얇은(16px) **내벽** 하나를 고른다. 첫 벽이 외벽이면 플레이어가 맵 밖에
	# 서서 검사가 의미를 잃는다(#847) — 양쪽 자리가 다른 몸과 안 겹치는 벽만 쓴다.
	var space := (player as Node2D).get_world_2d().direct_space_state
	var fm_consts: Dictionary = (main.get_script() as Script).get_script_constant_map()
	var bounds: Rect2 = (fm_consts["FLOOR_BOUNDS"] as Dictionary).get(3, fm_consts["DEFAULT_BOUNDS"])
	var p_pos := Vector2.ZERO
	var j_pos := Vector2.ZERO
	var found := false
	for shape in (walls[0] as Node).get_children():
		if not (shape is CollisionPolygon2D) or (shape as CollisionPolygon2D).polygon.size() == 0:
			continue
		var poly := (shape as CollisionPolygon2D).polygon
		var lo := poly[0]
		var hi := poly[0]
		for pt in poly:
			lo = lo.min(pt)
			hi = hi.max(pt)
		if absf((hi.x - lo.x) - 16.0) >= 0.5 or hi.y - lo.y <= 200.0:
			continue
		if lo.x - 60.0 < bounds.position.x or hi.x + 60.0 > bounds.end.x:
			continue
		# 벽을 따라 몇 자리를 훑어 양쪽이 비어 있는 곳을 찾는다.
		for k in range(1, 8):
			var y := lo.y + (hi.y - lo.y) * k / 8.0
			var pp := Vector2(lo.x - 8.0 - 0.5, y)
			var jp := Vector2(hi.x + 9.0, y)   # 중심 간격 약 33px
			# 벽 자체(RoomWalls)는 빼고 본다 — 두 자리 다 벽에 붙어 있다. 반지름은 캡슐 반폭.
			var ignore := [player, janitor, walls[0]]
			if _free_spot(space, pp, 8.0, ignore) \
					and _free_spot(space, jp, 9.0, ignore) \
					and _free_spot(space, pp + Vector2(0.0, -33.0), 9.0, ignore):
				p_pos = pp
				j_pos = jp
				found = true
				break
		if found:
			break
	if not found:
		_fault("벽 너머 접촉: 양쪽이 빈 세로 내벽을 못 찾았다")
		main.free()
		return
	player.global_position = p_pos
	janitor.global_position = j_pos
	await physics_frame
	await physics_frame
	if not bounds.has_point(player.global_position) or not bounds.has_point(janitor.global_position):
		_fault("벽 너머 접촉: 검사 자리가 맵 밖이다 (%s / %s)" % [player.global_position, janitor.global_position])
	elif bool(janitor.call("_can_catch")):
		_fault("벽 너머 접촉: 세로 벽 33px 너머에서 붙잡을 수 있다")
	else:
		_ok("벽 너머 접촉 차단")
	# 양성 대조: 벽이 없는 같은 거리는 붙잡는다.
	janitor.global_position = player.global_position + Vector2(0.0, -33.0)
	await physics_frame
	await physics_frame
	if janitor.global_position.distance_to(player.global_position) > 36.0 \
			or bool(janitor.call("_can_catch")) == false:
		_fault("벽 너머 접촉: 벽 없는 33px에서 붙잡지 못한다(양성 대조)")
	else:
		_ok("벽 없는 접촉 유지")
	main.free()



## 반지름 r 원이 `exclude` 밖의 어떤 몸과도 안 겹치면 참.
func _free_spot(space: PhysicsDirectSpaceState2D, at: Vector2, r: float, exclude: Array) -> bool:
	var circle := CircleShape2D.new()
	circle.radius = r
	var q := PhysicsShapeQueryParameters2D.new()
	q.shape = circle
	q.transform = Transform2D(0.0, at)
	q.collision_mask = 1
	var ex: Array[RID] = []
	for n in exclude:
		if n is CollisionObject2D:
			ex.append((n as CollisionObject2D).get_rid())
	q.exclude = ex
	return space.intersect_shape(q, 1).is_empty()


## 열린 문 방의 달빛(#849) — 옆 방에서는 벽 너머로 안 보이고, 복도에서 문을 보면·방 안에
## 들어가면 켜지고, 문을 닫으면 꺼진다. 2층 4반(North5)과 왼쪽 1학년부(North4)로 본다.
func _check_room_light_los() -> void:
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for _i in 8:
		await process_frame
	main.call("travel_to", 2)
	if not await _until(func() -> bool:
			return not bool(main.get("changing_floor")), 6.0):
		_fault("달빛 시야: 2층 전환이 끝나지 않는다")
		main.free()
		return
	var player := main.get_node_or_null("Player") as Node2D
	var janitor := main.get_node_or_null("Janitor") as Node2D
	var door := main.get_node_or_null("Background/SlideDoor_North5")
	var lights := main.get_node_or_null("Background/Lights/Room_North5") as CanvasItem
	if player == null or janitor == null or door == null or lights == null:
		_fault("달빛 시야: Player·Janitor·4반 문·달빛 묶음을 못 찾았다")
		main.free()
		return
	janitor.set_physics_process(false)
	janitor.global_position = Vector2(100, 1400)
	var cases := [
		["복도 문 앞(문 열기)", Vector2(1700, 620), true, "open"],
		["옆 방 1학년부 벽 앞", Vector2(1488, 380), false, ""],
		["옆 방 1학년부 가운데", Vector2(1330, 380), false, ""],
		["4반 안", Vector2(1700, 300), true, ""],
		["복도 멀리(문이 보인다)", Vector2(1100, 620), true, ""],
		["복도 문 앞(문 닫기)", Vector2(1700, 620), false, "close"],
	]
	var bad := 0
	for c in cases:
		player.global_position = c[1]
		await _wait(0.3)
		if c[3] != "":
			door.call("interact", player)
			await _wait(0.4)
		if lights.visible != bool(c[2]):
			bad += 1
			_fault("달빛 시야: %s에서 4반 달빛이 %s" % [c[0], "꺼져 있다" if c[2] else "켜져 있다(벽 너머로 보인다)"])
	if bad == 0:
		_ok("달빛 시야(열린 문은 보일 때만)")
	main.free()


func _check_ink_throw() -> void:
	var packed: PackedScene = load(MAIN)
	if packed == null:
		_fault("잉크: main 씬을 못 읽었다")
		return
	var main: Node = packed.instantiate()
	root.add_child(main)
	for _i in 8:
		await process_frame

	# 수위는 4층(도입부)에서 활동하지 않는다(JANITOR_FREE_FLOOR) — 3층으로 내린다.
	main.call("travel_to", 3)
	if not await _until(func() -> bool:
			return not bool(main.get("changing_floor")), 6.0):
		_fault("잉크: 3층 전환이 끝나지 않는다")
		main.free()
		return

	var player := main.get_node_or_null("Player") as Node2D
	var janitor := main.get_node_or_null("Janitor") as Node2D
	if player == null or janitor == null:
		_fault("잉크: Player 또는 Janitor가 없다")
		main.free()
		return
	if not janitor.is_physics_processing():
		_fault("잉크: 3층인데 수위가 활동 상태가 아니다")
		main.free()
		return

	# ① 수위를 **등지고** 던져도 맞는다(자동 조준). 예전에는 바라보는 방향으로만
	#    날아가서, 도망치면서 던지면 캔이 수위 반대편으로 갔다.
	if await _throw_ink(main, player, janitor, 200.0, Vector2.LEFT):
		_ok("잉크 자동 조준(등지고 200px)")
	else:
		_fault("잉크: 수위를 등지고 던졌는데 안 맞았다(자동 조준)")

	# ② 코앞에서도 통과하지 않는다. 캔이 수위 충돌체 **안에서** 출발하는 거리다.
	if await _throw_ink(main, player, janitor, 28.0, Vector2.RIGHT):
		_ok("잉크 근접 피격(28px)")
	else:
		_fault("잉크: 코앞(28px)에서 던졌는데 몸을 통과했다")

	# ③ 맞으면 수색·방 진입도 끊긴다(#804). 스턴이 풀려도 수색을 재개하지 않는다.
	janitor.set("blind_timer", 0.0)
	janitor.set("search_timer", 8.0)
	janitor.set("search_point", player.global_position)
	janitor.set("announced_search", true)
	janitor.set("sweep_phase", 1)
	janitor.call("blind", 0.2)
	if float(janitor.get("search_timer")) != 0.0 or int(janitor.get("sweep_phase")) != 0 \
			or bool(janitor.get("announced_search")):
		_fault("잉크: 맞았는데 수색·방 진입 상태가 남았다(#804)")
	else:
		await _until(func() -> bool:
			return float(janitor.get("blind_timer")) <= 0.0, 2.0)
		for _i in 10:
			await process_frame
		if float(janitor.get("search_timer")) > 0.0:
			_fault("잉크: 스턴이 풀린 뒤 수색을 재개했다(#804)")
		else:
			_ok("잉크 피격이 수색·방 진입을 끊는다")

	main.free()
	await process_frame


## 수위가 접촉 획득 존에 들어서도 줍지 않는다(#805). 수위도 CharacterBody2D(layer 1)라
## 거르지 않으면 열쇠가 원격으로 인벤토리에 들어가고 플래그가 선다.
func _check_pickup_janitor() -> void:
	var stub_script := GDScript.new()
	stub_script.source_code = "extends Node\nvar items: Array = []\nvar flags: Array = []\nvar notices: int = 0\nfunc add_item(i) -> bool:\n\titems.append(i)\n\treturn true\nfunc set_flag(f) -> void:\n\tflags.append(f)\nfunc request_notice(_m) -> void:\n\tnotices += 1\nfunc request_notice_sentences(_m) -> void:\n\tnotices += 1\nfunc has_flag(_f) -> bool:\n\treturn false\n"
	stub_script.reload()
	var gs := Node.new()
	gs.set_script(stub_script)
	gs.add_to_group("game_state")
	root.add_child(gs)

	var pick := Area2D.new()
	pick.set_script(load("res://scripts/interactions/pickup_item.gd"))
	pick.set("item_id", "stair_key_2")
	pick.set("pickup_id", "t805_pick")
	pick.set("keep_after_pickup", true)
	root.add_child(pick)

	var jan := CharacterBody2D.new()
	jan.add_to_group("janitor")
	root.add_child(jan)
	pick.call("_on_body_entered", jan)
	if gs.items.is_empty() and gs.flags.is_empty() and gs.notices == 0:
		_ok("수위는 접촉 획득 아이템을 줍지 않는다")
	else:
		_fault("수위가 아이템을 주웠다: items=%s flags=%s" % [gs.items, gs.flags])

	var pl := CharacterBody2D.new()
	pl.add_to_group("player")
	root.add_child(pl)
	pick.call("_on_body_entered", pl)
	if gs.items == ["stair_key_2"] and gs.flags.has("t805_pick"):
		_ok("플레이어는 접촉 획득 아이템을 줍는다")
	else:
		_fault("플레이어가 아이템을 못 주웠다: items=%s flags=%s" % [gs.items, gs.flags])
	for n in [pick, jan, pl, gs]:
		n.free()
	await process_frame


## 스토리 v2 구조(`docs/story-v2.md` 9절). 놓치면 이야기가 끊기는 장면을 강제한다.
##   1. 4층 창문은 수위 혼잣말(`heard_confession`) 전에는 안 열린다 — 국어책을 들고 있어도.
##   2. 시우 그림·1층 사진 벽은 다가서기만 해도 대사가 나오고 플래그가 선다(줄마다 화자).
func _check_story_v2_reveals() -> void:
	var stub_script := GDScript.new()
	stub_script.source_code = "extends Node\nvar flags: Array = []\nvar notices: Array = []\nvar speech: Array = []\nfunc has_item(_i) -> bool:\n\treturn true\nfunc has_flag(f) -> bool:\n\treturn f in flags\nfunc set_flag(f) -> void:\n\tif not f in flags:\n\t\tflags.append(f)\nfunc request_notice(m) -> void:\n\tnotices.append(m)\nfunc request_notice_sentences(m) -> void:\n\tnotices.append(m)\nfunc request_speech(s, m, _e = \"\") -> void:\n\tspeech.append([s, m])\n"
	stub_script.reload()
	var gs := Node.new()
	gs.set_script(stub_script)
	gs.add_to_group("game_state")
	root.add_child(gs)
	var pl := CharacterBody2D.new()
	root.add_child(pl)

	# 1. 창문 잠금
	var f4: Node = (load("res://scenes/background/school_floor_4.tscn") as PackedScene).instantiate()
	var win: Node = f4.get_node_or_null("PrepWindowEscape")
	if win == null or String(win.get("required_flag")) != "heard_confession":
		_fault("스토리 v2: 4층 창문에 required_flag(heard_confession)가 없다")
	else:
		root.add_child(f4)
		win.call("interact", pl)
		if bool(win.get("_played")) or gs.notices.is_empty():
			_fault("스토리 v2: 혼잣말 전인데 창문이 열린다(2막 건너뛰기)")
		else:
			_ok("스토리 v2: 창문은 혼잣말 뒤에만")
		# 2. 시우 그림 근접 공개
		var near: Node = f4.get_node_or_null("SiwooPainting/SiwooPaintingNear")
		if near == null:
			_fault("스토리 v2: 시우 그림 근접 공개(SiwooPaintingNear)가 없다")
		else:
			near.call("_on_entered", pl)
			if not gs.flags.has("read_siwoo_painting") or gs.speech.is_empty():
				_fault("스토리 v2: 시우 그림에 다가가도 플래그·대사가 없다 (flags %s)" % [gs.flags])
			else:
				_ok("스토리 v2: 시우 그림 근접 공개")
		root.remove_child(f4)
	f4.free()

	# 3. 사진 벽 — 지문과 이설 말이 섞인다
	gs.speech.clear()
	gs.notices.clear()
	var f1: Node = (load("res://scenes/background/school_floor_1.tscn") as PackedScene).instantiate()
	var pw: Node = f1.get_node_or_null("PhotoWall/PhotoWallNear")
	if pw == null:
		_fault("스토리 v2: 사진 벽 근접 공개(PhotoWallNear)가 없다")
	else:
		root.add_child(f1)
		pw.call("_on_entered", pl)
		var lines: PackedStringArray = pw.get("lines")
		if not gs.flags.has("saw_photo_wall") or gs.notices.is_empty() or gs.speech.is_empty() \
				or gs.notices.size() + gs.speech.size() != lines.size() or String(gs.speech[0][0]) != "이설":
			_fault("스토리 v2: 사진 벽 공개가 어긋난다 (flags %s, 지문 %d, 대사 %s)"
				% [gs.flags, gs.notices.size(), gs.speech])
		else:
			_ok("스토리 v2: 사진 벽 근접 공개(지문 %d + 이설 %d)" % [gs.notices.size(), gs.speech.size()])
		root.remove_child(f1)
	f1.free()
	pl.free()
	gs.free()
	await process_frame


## 판마다 바뀌는 단서·열쇠 자리(#794). 세 가지를 본다.
##   1. 시드마다 배치가 달라지는가 — 고르기가 늘 첫 후보로 떨어지면 무작위가 아니다.
##   2. `apply()`가 노드와 상호작용 표시(`Mark_*`)를 고른 자리로 옮기고, 3층 열쇠
##      보관함 점검표가 그 판의 2층 열쇠 방을 가리키는가.
##   3. 본편에서 층을 바꾸면 실제로 적용되는가(`floor_manager._swap_floor`), 체크포인트
##      재시도에서 배치가 유지되고 새 판에서 다시 고르는가(`GameState._ready`).
## 어느 후보든 걸어서 닿는지는 정적 검사 `tools/verify_clue_sites.py`가 본다.
func _check_clue_shuffle() -> void:
	var sites: Dictionary = ClueShuffle.ClueSites.SITES
	var layouts := {}
	for s in 16:
		ClueShuffle.new_run(s)
		layouts[_clue_layout(sites)] = true
	if layouts.size() < 2:
		_fault("단서 배치: 시드 16개가 전부 같은 배치다")
	else:
		_ok("단서 배치가 시드마다 달라진다")

	var bad := PackedStringArray()
	for s in [3, 11]:
		ClueShuffle.new_run(s)
		for fl in sites:
			var floor_root: Node = (load("res://scenes/background/school_floor_%d.tscn" % fl)
				as PackedScene).instantiate()
			ClueShuffle.apply(floor_root, fl)
			for group in sites[fl]:
				var nodes: Array = group["nodes"]
				var chosen: Dictionary = ClueShuffle.site(fl, str(nodes[0]))
				for i in nodes.size():
					var node := floor_root.get_node_or_null(NodePath(str(nodes[i]))) as Node2D
					var mark := floor_root.get_node_or_null(
						NodePath("WallGlow/Marks/Mark_" + str(nodes[i]))) as Node2D
					if node == null or mark == null:
						bad.append("%d층 %s(또는 표시)가 없다" % [fl, nodes[i]])
					elif node.position != chosen["pos"][i] or mark.position != chosen["mark"][i]:
						bad.append("%d층 %s가 %s로 안 옮겨졌다(%s)"
							% [fl, nodes[i], chosen["room"], node.position])
			if fl == 3:
				var cabinet: Node = floor_root.get_node_or_null("KeyCabinet")
				var hint: String = ClueShuffle.site(2, "HeadKey")["hint"]
				if cabinet == null or not str(cabinet.get("message")).contains(hint):
					bad.append("3층 열쇠 보관함 점검표가 2층 열쇠 방('%s')을 안 가리킨다" % hint)
			floor_root.free()
	if bad.is_empty():
		_ok("단서 배치 적용(노드·표시·점검표)")
	else:
		_fault("단서 배치: " + ", ".join(bad))

	# 본편 — 새 판에서 고르고, 층을 바꾸면 적용된다.
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for _i in 8:
		await process_frame
	var layout := _clue_layout(sites)
	main.call("travel_to", 3)
	if not await _until(func() -> bool:
			return not bool(main.get("changing_floor")), 6.0):
		_fault("단서 배치: 3층 전환이 끝나지 않는다")
		await _drop_scenes(main)
		return
	var hook := main.get_node_or_null("Background/SpareKeyHook") as Node2D
	var want: Vector2 = ClueShuffle.site(3, "KeyCabinet")["pos"][1]
	if hook == null or hook.position != want:
		_fault("단서 배치: 본편 3층의 3층 열쇠가 고른 자리(%s)에 없다 (%s)"
			% [want, str(hook.position) if hook != null else "없음"])
	else:
		_ok("본편 층 전환에서 단서 배치 적용")
	await _drop_scenes(main)

	# 체크포인트 재시도는 같은 배치, 새 판은 다시 고른다. 새 판이 우연히 같은
	# 배치를 고를 수 있으므로 몇 번 띄워 한 번이라도 달라지면 된다.
	var gs_script: GDScript = load("res://scripts/game/game_state.gd")
	var no_items: Array[String] = []
	gs_script.call("save_checkpoint", 3, Vector2(1700, 100), no_items, no_items)
	gs_script.call("set_pending_restore", true)
	main = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for _i in 8:
		await process_frame
	if _clue_layout(sites) != layout:
		_fault("단서 배치: 체크포인트 재시도에서 배치가 바뀌었다")
	else:
		_ok("체크포인트 재시도에서 단서 배치 유지")
	await _drop_scenes(main)
	gs_script.call("clear_checkpoint")
	var changed := false
	for _n in 6:
		main = (load(MAIN) as PackedScene).instantiate()
		root.add_child(main)
		await process_frame
		changed = _clue_layout(sites) != layout
		await _drop_scenes(main)
		if changed:
			break
	if not changed:
		_fault("단서 배치: 새 판을 여섯 번 띄워도 배치가 그대로다")
	else:
		_ok("새 판에서 단서 배치를 다시 고른다")


func _clue_layout(sites: Dictionary) -> String:
	var sig := PackedStringArray()
	for fl in sites:
		for group in sites[fl]:
			sig.append(str(ClueShuffle.choice(fl, str(group["nodes"][0]))))
	return ",".join(sig)

## 수위를 이설 오른쪽 `gap`px에 세우고 `facing` 방향으로 잉크통을 던진다.
## 캔은 플레이어가 던질 때와 같은 부모(조립 씬)에, 같은 스폰 거리(24px)로 낸다.
func _throw_ink(main: Node, player: Node2D, janitor: Node2D,
		gap: float, facing: Vector2) -> bool:
	janitor.set("blind_timer", 3.0)
	janitor.global_position = player.global_position + Vector2(gap, 0.0)
	await process_frame

	var packed: PackedScene = load(INK)
	if packed == null:
		_fault("잉크: 잉크통 씬을 못 읽었다")
		return false
	var can: Node2D = packed.instantiate()
	main.add_child(can)
	can.call("launch", player.global_position + facing * 24.0, facing)

	var hit := await _until(func() -> bool:
		return float(janitor.get("blind_timer")) > 4.5, 2.0)
	if is_instance_valid(can):
		can.free()
	janitor.set("blind_timer", 0.0)
	return hit


## 일시정지 메뉴(#624) — Esc로 열고 닫히는가, 멈춤 중에 연출이 흘러가지 않는가,
## 다시하기·메인 화면으로가 멈춤을 풀고 씬을 바꾸는가.
##
## **멈춤 중에도 흐르는 것이 있다** — `create_timer()`의 기본값(`process_always`
## = true)과 `process_frame` 루프. 장면 대기(`art_room_intro._wait`)와 자막 머무는
## 시간(`hud._hold_line`)이 그걸 써서 메뉴를 보는 사이 연출이 건너뛰어졌다.
func _check_pause_menu() -> void:
	# 앞 검사가 씬을 갈아 끼웠다면(게임 오버 등) 그게 남아 아래 "씬이 바뀌었나"
	# 판정을 처음부터 참으로 만든다.
	if current_scene != null:
		current_scene.free()
		await process_frame
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	await _wait(0.4)

	var menu: Node = main.get_node_or_null("PauseMenu")
	var hud: Node = main.get_node_or_null("HUD")
	var gs: Node = main.get_node_or_null("GameState")
	var fm: Node = main
	var intro = main.get_node_or_null("Background/ArtRoomIntro")
	if menu == null or hud == null or gs == null or intro == null:
		_fault("일시정지: PauseMenu/HUD/GameState/ArtRoomIntro를 못 찾았다")
		main.free()
		await process_frame
		return

	# ── 열 수 없는 때 ─────────────────────────────────────────────
	# 현관 선택지가 이미 멈춰 둔 상태 — 열었다 닫으면 선택지의 멈춤을 풀어 버린다.
	paused = true
	_press_cancel()
	if bool(menu.get("is_open")):
		_fault("일시정지: 이미 멈춘 트리(현관 선택지)에서 메뉴가 열렸다")
	paused = false
	fm.set("game_over_active", true)
	_press_cancel()
	if bool(menu.get("is_open")):
		_fault("일시정지: 게임 오버 연출 중에 메뉴가 열렸다")
	if paused:
		_fault("일시정지: 열리지 않았는데 트리가 멈췄다")
	fm.set("game_over_active", false)
	_ok("일시정지 열 수 없는 때")

	# ── 열고 닫기, 멈춤 중 연출 ───────────────────────────────────
	gs.call("request_notice", "일시정지 검사 줄")
	if not await _until(func() -> bool:
			return not (hud.get("_current") as Array).is_empty(), 2.0):
		_fault("일시정지: 검사용 자막이 안 떴다")
	var line_before: Array = (hud.get("_current") as Array).duplicate()

	_press_cancel()
	var box: Control = menu.get_node("Root")
	if not paused or not bool(menu.get("is_open")) or not box.visible:
		_fault("일시정지: Esc로 메뉴가 안 열린다 (paused=%s, open=%s, visible=%s)"
			% [paused, menu.get("is_open"), box.visible])
	else:
		_ok("일시정지 Esc로 열림")

	var done := [false]
	var waiter := func() -> void:
		await intro._wait(0.3)
		done[0] = true
	waiter.call()
	# 자막 한 줄이 머무는 시간(타이핑 + notice_seconds 2.4)을 넉넉히 넘긴다.
	# 이 스크립트의 `_wait`는 process_always 기본값이라 멈춤 중에도 흐른다.
	await _wait(4.0)
	if done[0]:
		_fault("일시정지: 멈춤 중에 장면 대기(art_room_intro._wait)가 끝났다")
	if (hud.get("_current") as Array) != line_before:
		_fault("일시정지: 멈춤 중에 자막이 넘어갔다 (%s → %s)"
			% [line_before, hud.get("_current")])
	if not done[0] and (hud.get("_current") as Array) == line_before:
		_ok("일시정지 중 연출 정지")

	_press_cancel()
	if paused or bool(menu.get("is_open")) or box.visible:
		_fault("일시정지: Esc로 메뉴가 안 닫힌다")
	elif not await _until(func() -> bool: return done[0], 2.0):
		_fault("일시정지: 닫았는데 장면 대기가 다시 안 흐른다")
	else:
		_ok("일시정지 Esc로 닫힘")

	# ── 메인 화면으로 ──────────────────────────────────────────────
	_press_cancel()
	(menu.get_node("Root/Box/Buttons/TitleButton") as Button).pressed.emit()
	if not await _until(func() -> bool:
			return current_scene != null and current_scene.scene_file_path == MENU, 4.0):
		_fault("일시정지: 메인 화면으로 — 타이틀 씬으로 안 넘어간다")
	else:
		if paused:
			_fault("일시정지: 메인 화면으로 넘어갔는데 트리가 멈춰 있다")
		if bool(root.get_node("Sfx").get("_music_on")):
			_fault("일시정지: 메인 화면으로 넘어갔는데 본편 음악이 켜져 있다")
		_ok("일시정지 메인 화면으로")
	await _drop_scenes(main)

	# ── 처음부터 다시하기 ──────────────────────────────────────────
	main = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	menu = main.get_node("PauseMenu")
	var gs_script: GDScript = load("res://scripts/game/game_state.gd")
	var none: Array[String] = []
	gs_script.call("save_checkpoint", 2, Vector2(579, 692), none, none)
	_press_cancel()
	(menu.get_node("Root/Box/Buttons/RestartButton") as Button).pressed.emit()
	if not await _until(func() -> bool:
			return current_scene != null and current_scene.scene_file_path == MAIN, 4.0):
		_fault("일시정지: 처음부터 다시하기 — 본편 씬을 다시 안 연다")
	else:
		if paused:
			_fault("일시정지: 다시 시작했는데 트리가 멈춰 있다")
		if bool(gs_script.call("has_checkpoint")):
			_fault("일시정지: 처음부터 다시 시작했는데 체크포인트가 남아 있다")
		if int(current_scene.get("current_floor")) != 4:
			_fault("일시정지: 다시 시작했는데 4층이 아니다 (%s)" % current_scene.get("current_floor"))
		_ok("일시정지 처음부터 다시하기")
	await _drop_scenes(main)
	root.get_node("Sfx").call("stop_music")


## 수첩(#705)이 받는 J.
func _press_journal() -> void:
	var ev := InputEventAction.new()
	ev.action = &"journal"
	ev.pressed = true
	root.push_input(ev)


## 수첩(#705) — J로 열고 게임을 멈추는가, 플래그가 칸을 채우고 정리 줄을 푸는가,
## 새 내용을 알리는가, J·Esc로 닫고 멈춤을 푸는가, 열 수 없는 때는 안 열리는가.
##
## 화면과 입력 배선(`project.godot`의 `journal`, 일시정지 메뉴와 Esc를 나눠 받는 것)은
## 정적 검사로 못 본다.
func _check_journal() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	await _wait(0.4)

	var jp: Node = main.get_node_or_null("JournalPanel")
	var gs: Node = main.get_node_or_null("GameState")
	if jp == null or gs == null:
		_fault("수첩: JournalPanel/GameState를 못 찾았다")
		await _drop_scenes(main)
		return
	if not InputMap.has_action(&"journal"):
		_fault("수첩: 입력 `journal`이 project.godot에 없다")
		await _drop_scenes(main)
		return
	var box: Control = jp.get_node("Root")
	var text: RichTextLabel = jp.get_node("Root/Paper/Margin/Rows/Scroll/Text")
	var toast: Label = jp.get_node("Toast")

	# ── 여는 키 안내(#742) — 늘 보이고, 길어진 상자가 알림·화살표를 안 덮는다 ──
	var top_right: Control = main.get_node_or_null("HUD/Root/TopRight")
	var key_hint: Label = main.get_node_or_null("HUD/Root/TopRight/Margin/TextRows/KeyHintLabel")
	if top_right == null or key_hint == null:
		_fault("수첩: HUD 키 안내(TopRight/.../KeyHintLabel)를 못 찾았다")
	elif not key_hint.is_visible_in_tree() \
			or not key_hint.text.contains("[J]") or not key_hint.text.contains("[R]"):
		_fault("수첩: HUD 키 안내가 안 보이거나 J·R을 안 적는다 (%s)" % key_hint.text)
	else:
		var box_bottom := top_right.get_global_rect().end.y
		var alert: Node = main.get_node_or_null("HUD/Root/JanitorAlert")
		var arrow_top := 0.0
		if alert != null:
			var consts: Dictionary = alert.get_script().get_script_constant_map()
			arrow_top = float(consts["TOP_MARGIN"]) \
				- (consts["ARROW"] as Texture2D).get_height() * float(consts["PIXEL_SCALE"]) * 0.5
		if toast.get_global_rect().position.y < box_bottom:
			_fault("수첩: '수첩에 적었다' 알림(y %.0f)이 오른쪽 위 상자(끝 y %.0f)에 겹친다"
				% [toast.get_global_rect().position.y, box_bottom])
		elif alert != null and arrow_top < box_bottom:
			_fault("수첩: 수위 화살표 위쪽 끝(y %.0f)이 오른쪽 위 상자(끝 y %.0f)에 겹친다"
				% [arrow_top, box_bottom])
		else:
			_ok("수첩 키 안내 (상자 끝 y %.0f)" % box_bottom)

	# ── 열 수 없는 때(일시정지 메뉴와 같은 규칙) ───────────────────
	paused = true
	_press_journal()
	if bool(jp.get("is_open")):
		_fault("수첩: 이미 멈춘 트리(현관 선택지)에서 열렸다")
	paused = false
	main.set("game_over_active", true)
	_press_journal()
	if bool(jp.get("is_open")) or paused:
		_fault("수첩: 게임 오버 연출 중에 열렸다")
	main.set("game_over_active", false)

	# ── 새 내용 알림 — 단서 하나를 조사한 것처럼 플래그를 세운다 ─────
	toast.modulate.a = 0.0
	gs.call("set_flag", "read_siwoo_painting")
	await process_frame
	if toast.modulate.a < 0.5:
		_fault("수첩: 새 칸이 풀렸는데 '수첩에 적었다' 알림이 안 뜬다")
	else:
		_ok("수첩 새 내용 알림")

	# ── 열기 — 멈추고, 풀린 칸은 메모, 못 찾은 칸은 ???? ──────────
	_press_journal()
	await process_frame
	if not bool(jp.get("is_open")) or not box.visible or not paused:
		_fault("수첩: J로 안 열린다 (open=%s, visible=%s, paused=%s)"
			% [jp.get("is_open"), box.visible, paused])
		await _drop_scenes(main)
		return
	var shown := text.get_parsed_text()
	if not shown.contains("도와줘"):
		_fault("수첩: 조사한 단서(시우 그림)의 메모가 안 적혔다")
	elif not shown.contains("????"):
		_fault("수첩: 못 찾은 칸이 ????로 안 남는다")
	else:
		_ok("수첩 J로 열림·멈춤·칸 표시")

	# ── 정리 줄 — `needs`가 전부 서야 풀린다 ─────────────────────
	var link := "학교가 하지 않은 '심판'"
	if shown.contains(link):
		_fault("수첩: 조건이 안 찼는데 정리 줄이 보인다")
	gs.call("set_flag", "heard_confession")
	await process_frame
	if text.get_parsed_text().contains(link):
		_fault("수첩: 조건의 일부(자백)만으로 정리 줄이 풀렸다")
	gs.call("set_flag", "read_siwoo_counseling")
	await process_frame
	if not text.get_parsed_text().contains(link):
		_fault("수첩: 조건(자백 + 상담기록부)이 다 찼는데 정리 줄이 안 풀린다 — 열린 채로 갱신되나?")
	else:
		_ok("수첩 정리 줄 해제")

	# ── 닫기 — J와 Esc 둘 다. Esc는 일시정지 메뉴가 먼저 먹으면 안 된다 ──
	_press_journal()
	await process_frame
	if bool(jp.get("is_open")) or box.visible or paused:
		_fault("수첩: J로 안 닫히거나 멈춤이 안 풀린다 (open=%s, paused=%s)"
			% [jp.get("is_open"), paused])
	_press_journal()
	await process_frame
	_press_cancel()
	await process_frame
	var pm: Node = main.get_node_or_null("PauseMenu")
	if bool(jp.get("is_open")) or paused:
		_fault("수첩: Esc로 안 닫힌다 (open=%s, paused=%s)" % [jp.get("is_open"), paused])
	elif pm != null and bool(pm.get("is_open")):
		_fault("수첩: Esc로 닫으려는데 일시정지 메뉴가 열렸다 — 멈춘 트리에서 열리면 안 된다")
	else:
		_ok("수첩 J·Esc로 닫힘")

	await _drop_scenes(main)


## 소지품 창(#745) — R로 열리고, 든 칸에는 그림·이름·조작 키, 빈 칸은 비고 테두리가
## 어둡다. 노드 구조(Box/Icon·Name·Key)와 `hud.gd`의 그림 표가 어긋나면 칸이 통째로
## 비어도 정적 검사는 통과한다.
func _check_inventory() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	var gs: Node = main.get_node_or_null("GameState")
	var hud: Node = main.get_node_or_null("HUD")
	var panel: Control = main.get_node_or_null("HUD/Root/InventoryPanel")
	if gs == null or hud == null or panel == null:
		_fault("소지품: GameState/HUD/InventoryPanel을 못 찾았다")
		await _drop_scenes(main)
		return
	for id in ["korean_book", "stair_key_3", "ink_can"]:
		gs.call("add_item", id)
	await process_frame

	var ev := InputEventAction.new()
	ev.action = &"inventory"
	ev.pressed = true
	root.push_input(ev)
	await process_frame
	if not panel.visible:
		_fault("소지품: R로 안 열린다")
		await _drop_scenes(main)
		return

	var slots: Array[Node] = panel.get_node("Margin/Rows/Slots").get_children()
	var filled: StyleBox = hud.get("slot_style_filled")
	var empty: StyleBox = hud.get("slot_style_empty")
	var bad := PackedStringArray()
	for i in slots.size():
		var slot: Node = slots[i]
		var icon: TextureRect = slot.get_node("Box/Icon")
		var nm: Label = slot.get_node("Name")
		var style: StyleBox = (slot.get_node("Box") as PanelContainer).get_theme_stylebox("panel")
		var has := i < 3
		if has and (icon.texture == null or icon.size.x < 1.0 or nm.text == "" or style != filled):
			bad.append("칸%d(그림=%s, 크기=%s, 이름='%s', 든 칸 테두리=%s)"
				% [i + 1, icon.texture != null, icon.size, nm.text, style == filled])
		elif not has and (icon.texture != null or nm.text != "" or style != empty):
			bad.append("빈 칸%d이 비어 있지 않다" % [i + 1])
	var ink_key: String = (slots[2].get_node("Key") as Label).text
	if filled == null or empty == null:
		_fault("소지품: HUD에 칸 테두리(slot_style_filled/empty)가 안 물려 있다")
	elif not bad.is_empty():
		_fault("소지품: " + ", ".join(bad))
	elif not ink_key.contains("[Q]"):
		_fault("소지품: 잉크통 칸에 조작 키가 없다 ('%s')" % ink_key)
	else:
		_ok("소지품 칸 그림·이름·빈 칸")
	await _drop_scenes(main)


## 일시정지 메뉴가 받는 Esc. 버튼 포커스와 상관없이 `_unhandled_input`까지 간다.
func _press_cancel() -> void:
	var ev := InputEventAction.new()
	ev.action = &"ui_cancel"
	ev.pressed = true
	root.push_input(ev)

func _press_fullscreen_key() -> void:
	var ev := InputEventAction.new()
	ev.action = &"fullscreen"
	ev.pressed = true
	root.push_input(ev)


## 현관 신고 선택지가 화면 공간 CanvasLayer(3 이상)에 뜨고 뷰포트 안에 드는가(#802).
## Node2D 아래에 붙이면 월드 공간에 그려져 어둠 속 화면 밖에 떨어졌다.
func _check_exit_choice_layer() -> void:
	var main := Node2D.new()
	root.add_child(main)
	var prev: Node = current_scene
	current_scene = main
	var door: Area2D = Area2D.new()
	door.set_script(load("res://scripts/interactions/exit_door.gd"))
	main.add_child(door)
	door.call("_ask", null)
	await process_frame
	await process_frame
	var panel: Control = null
	for n in main.find_children("*", "Control", true, false):
		if n.has_signal("chosen"):
			panel = n
	if panel == null:
		_fault("현관 선택지: 패널이 안 뜬다")
	else:
		var layer := panel.get_parent() as CanvasLayer
		if layer == null or layer.layer < 3:
			_fault("현관 선택지: 패널이 화면 공간 CanvasLayer(3 이상)에 있지 않다")
		else:
			var view := Rect2(Vector2.ZERO, root.get_visible_rect().size)
			if not view.encloses(panel.get_global_rect()):
				_fault("현관 선택지: 패널 영역 %s이 뷰포트 %s 밖이다" % [panel.get_global_rect(), view])
	paused = false
	main.queue_free()
	current_scene = prev
	await process_frame


## 전체화면(#778, #781, #788) — F11·타이틀 설정창 옵션·일시정지 설정창 옵션이 같은 전환을 타는가, 버튼 글자가
## 상태를 따라가는가, 트리가 멈춘 중에도 F11이 먹는가.
##
## 헤드리스에는 창이 없어 `DisplayMode`가 상태 변수만 바꾼다(파일도 안 쓴다) —
## 창 모드가 실제로 바뀌는지는 사용자의 수동 F5 몫이다.
## 타이틀 크레딧(#865) — 오른쪽 아래 버튼 → 창 → 내용·스크롤 → Esc로 닫고 포커스 복귀.
func _check_credits() -> void:
	var menu: Node = (load(MENU) as PackedScene).instantiate()
	root.add_child(menu)
	await process_frame
	var btn := menu.get_node_or_null("CreditsButton") as Button
	var panel := menu.get_node_or_null("CreditsPanel") as Control
	var start_btn := menu.get_node_or_null("Layout/StartButton") as Button
	var view := root.get_visible_rect().size
	if btn == null or panel == null or start_btn == null:
		_fault("크레딧: 타이틀에 CreditsButton/CreditsPanel이 없다")
	elif panel.visible:
		_fault("크레딧: 크레딧 창이 처음부터 열려 있다")
	elif btn.get_global_rect().end.x < view.x - 80.0 or btn.get_global_rect().end.y < view.y - 80.0 \
			or btn.get_global_rect().end.x > view.x or btn.get_global_rect().end.y > view.y:
		_fault("크레딧: 크레딧 버튼이 오른쪽 아래 화면 안에 없다(%s)" % btn.get_global_rect())
	else:
		btn.pressed.emit()
		await process_frame
		await process_frame
		var text: String = panel.call("body_text")
		var scroll := panel.get_node_or_null("%Scroll") as ScrollContainer
		var close_btn := panel.get_node_or_null("%CloseButton") as Button
		var missing: Array[String] = []
		for want in ["김근형", "윤준서", "이원재", "고범서", "정해원", "Thurraya", "AnisAous",
				"Phlegmlee", "Liminal Games", "SIL Open Font License", "Godot Engine", "MIT", "FreeType", "ENet", "Mbed TLS"]:
			if not text.contains(want):
				missing.append(want)
		if not panel.visible or not bool(panel.get("is_open")):
			_fault("크레딧: 버튼을 눌러도 창이 안 열린다")
		elif start_btn.focus_mode != Control.FOCUS_NONE or btn.focus_mode != Control.FOCUS_NONE:
			_fault("크레딧: 창이 열린 동안 타이틀 버튼이 포커스를 받는다")
		elif not missing.is_empty():
			_fault("크레딧: 내용에 빠진 것이 있다 %s" % [missing])
		elif scroll == null or close_btn == null or not close_btn.has_focus():
			_fault("크레딧: 스크롤/닫기 버튼이 없거나 닫기에 포커스가 없다")
		elif not Rect2(Vector2.ZERO, view).encloses((panel.get_node("Panel") as Control).get_global_rect()):
			_fault("크레딧: 창이 화면 밖으로 나간다(%s)" % (panel.get_node("Panel") as Control).get_global_rect())
		else:
			# ↓가 본문을 굴린다(본문이 창보다 길다 — 엔진 라이선스 전문).
			var down := InputEventAction.new()
			down.action = &"ui_down"
			down.pressed = true
			root.push_input(down)
			await process_frame
			if scroll.scroll_vertical <= 0:
				_fault("크레딧: ↓를 눌러도 본문이 안 굴러간다")
			elif not close_btn.has_focus():
				_fault("크레딧: ↓가 포커스를 닫기 버튼 밖으로 옮겼다")
			else:
				_ok("크레딧 창 열기·내용·스크롤")
			_press_cancel()
			await process_frame
			if panel.visible:
				_fault("크레딧: Esc로 창이 안 닫힌다")
			elif start_btn.focus_mode != Control.FOCUS_ALL or not btn.has_focus():
				_fault("크레딧: 창을 닫고 포커스가 크레딧 버튼으로 안 돌아온다")
			else:
				_ok("크레딧 창 닫기")
	menu.free()
	await process_frame


## 자동 업데이트(#880). 실제 받기·적용은 내보낸 빌드에서만 돌아 여기서는 못 본다(PR에
## 맥 내보내기 실측을 적었다). 여기서는 ① 에디터 빌드에서 꺼져 있는지(네트워크·팩 적재
## 없음) ② autoload 맨 앞인지 ③ 판단 함수, 그리고 타이틀 표시·업데이트 팝업(#883)을 본다.
func _check_updater() -> void:
	var up: Node = root.get_node_or_null("Updater")
	if up == null:
		_fault("업데이트: Updater autoload가 없다")
		return
	# 맨 앞이어야 다른 autoload·메인 씬이 패치에서 읽힌다.
	if root.get_child(0) != up:
		_fault("업데이트: Updater가 autoload 맨 앞이 아니다(첫 자식 %s)" % root.get_child(0).name)
	elif bool(up.call("is_supported")) or int(up.get("state")) != 0 or bool(up.get("patch_applied")) \
			or not up.find_children("*", "HTTPRequest", true, false).is_empty():
		_fault("업데이트: 에디터 빌드에서 켜져 있다(상태 %d)" % int(up.get("state")))
	else:
		_ok("업데이트: 에디터 빌드에서 꺼짐")

	var cmp_cases := [["1.0.0", "1.0.1", -1], ["1.0.10", "1.0.9", 1], ["1.0", "1.0.0", 0],
			["v2.0.0", "1.9.9", 1], ["1.1.0", "1.1.0", 0]]
	for c in cmp_cases:
		var got := int(up.call("compare_versions", c[0], c[1]))
		if got != c[2]:
			_fault("업데이트: compare_versions(%s, %s) = %d, 기대 %d" % [c[0], c[1], got, c[2]])
	for bad in ["", "1..0", "1.0.a", "-1.0", "1.0 "]:
		if bool(up.call("is_valid_version", bad)):
			_fault("업데이트: 잘못된 버전 %s을 받아들인다" % [bad])

	var sha := "ab".repeat(32)
	var good := {"version": "1.2.0", "min_base": "1.1.0", "godot": "4.6",
			"files": {"macos": {"name": "patch-macos.pck", "size": 1000, "sha256": sha}}}
	if str(up.call("validate_manifest", good, "macos")) != "":
		_fault("업데이트: 올바른 매니페스트를 거절한다(%s)" % up.call("validate_manifest", good, "macos"))
	var bads := {
		"플랫폼 없음": [good, "windows"],
		"경로 이름": [_with_file(good, {"name": "../evil.pck", "size": 1000, "sha256": sha}), "macos"],
		"해시": [_with_file(good, {"name": "p.pck", "size": 1000, "sha256": "xyz"}), "macos"],
		"크기": [_with_file(good, {"name": "p.pck", "size": 999999999999, "sha256": sha}), "macos"],
		"배열": [[1, 2], "macos"],
	}
	for k in bads:
		if str(up.call("validate_manifest", bads[k][0], bads[k][1])) == "":
			_fault("업데이트: 잘못된 매니페스트(%s)를 받아들인다" % k)
	var decide_cases := [
		["1.1.0", "1.1.0", "", "4.6", "download"],
		["1.2.0", "1.1.0", "", "4.6", "none"],    # 이미 그 버전(패치 적용됨)
		["1.0.0", "1.0.0", "", "4.6", "full"],    # 기반이 min_base보다 낮다
		["1.1.0", "1.1.0", "", "4.7", "full"],    # 엔진이 다르다
		["1.1.0", "1.1.0", "1.2.0", "4.6", "ready"],
	]
	for c in decide_cases:
		var got := str(up.call("decide", good, c[0], c[1], c[2], c[3]))
		if got != c[4]:
			_fault("업데이트: decide(돌림 %s, 기반 %s, 받음 %s, 엔진 %s) = %s, 기대 %s" % [c[0], c[1], c[2], c[3], got, c[4]])
	_ok("업데이트: 버전·매니페스트 판단")

	# 타이틀 표시 — 상태를 잠깐 바꿔 보고 되돌린다. 버전 줄(#880)과 오른쪽 아래 팝업(#883).
	var menu: Node = (load(MENU) as PackedScene).instantiate()
	root.add_child(menu)
	await process_frame
	var label := menu.get_node_or_null("VersionLabel") as Label
	var popup := menu.get_node_or_null("UpdatePopup") as Control
	var start_btn := menu.get_node_or_null("Layout/StartButton") as Button
	var credits_btn := menu.get_node_or_null("CreditsButton") as Button
	var base := str(up.get("base_version"))
	var view := Rect2(Vector2.ZERO, root.get_visible_rect().size)
	if label == null or popup == null:
		_fault("업데이트: 타이틀에 VersionLabel/UpdatePopup이 없다")
	elif label.text != "v" + base or bool(popup.call("is_shown")):
		_fault("업데이트: 타이틀 처음 표시가 이상하다(%s, 팝업 %s)" % [label.text, popup.call("is_shown")])
	elif menu.get_node("SettingsPanel").get_index() < popup.get_index() or menu.get_node("CreditsPanel").get_index() < popup.get_index():
		_fault("업데이트: 팝업이 설정·크레딧 창보다 뒤에 선언돼 그 창 위에 그려진다")
	else:
		var panel := popup.get_node("Panel") as Control
		var body := popup.get_node("%Body") as Label
		var primary := popup.get_node("%PrimaryButton") as Button
		var later := popup.get_node("%LaterButton") as Button
		# (1) 받는 중 — 진행률, 주 버튼 없음
		_set_update_state(up, 4, "9.9.9", 0.42, "", "")
		await _wait(0.5)
		var dl_ok := bool(popup.call("is_shown")) and panel.visible and body.text.contains("42%") \
				and not primary.visible and later.visible and label.text.contains("42%")
		var rect := panel.get_global_rect()
		var place_ok := view.encloses(rect) and not rect.intersects(credits_btn.get_global_rect()) \
				and rect.end.x > view.size.x - 80.0 and rect.end.y > view.size.y - 160.0
		var focus_ok := start_btn.has_focus()
		# (2) [나중에] → 닫힘, 같은 상태로 다시 알려도 안 뜸
		later.pressed.emit()
		await _wait(0.5)
		up.emit_signal("changed")
		await process_frame
		var dismiss_ok := not bool(popup.call("is_shown")) and not panel.visible
		# (3) 다 받음 — 닫았어도 상태가 바뀌었으니 다시 뜬다, 업데이트 권장 + [게임 끄기]
		_set_update_state(up, 5, "9.9.9", 1.0, "", "")
		await _wait(0.5)
		var ready_ok := bool(popup.call("is_shown")) and primary.visible and primary.text == "게임 끄기" \
				and (popup.get_node("%Heading") as Label).text.contains("권장") and body.text.contains("껐다 켜면")
		# (4) 새 zip 필요 — 주소가 있을 때만 [받으러 가기], 노트 한 줄
		_set_update_state(up, 6, "10.0.0", 0.0, "", "버그를 고쳤어요")
		await process_frame
		var nopage_ok := not primary.visible and body.text.contains("itch.io") \
				and (popup.get_node("%Notes") as Label).text == "버그를 고쳤어요"
		_set_update_state(up, 6, "10.0.0", 0.0, "https://example.invalid/", "")
		await process_frame
		var page_ok := primary.visible and primary.text == "받으러 가기" and not (popup.get_node("%Notes") as Label).visible
		# (5) 설정창이 열리면 팝업 버튼이 포커스를 못 받는다
		(menu.get_node("SettingsButton") as Button).pressed.emit()
		await process_frame
		var cover_ok := primary.focus_mode == Control.FOCUS_NONE and later.focus_mode == Control.FOCUS_NONE
		_press_cancel()
		await process_frame
		var uncover_ok := later.focus_mode == Control.FOCUS_ALL
		_set_update_state(up, 0, "", 0.0, "", "")
		up.set("popup_dismissed_key", "")
		await _wait(0.5)
		if not dl_ok:
			_fault("업데이트: 받는 중 팝업이 이상하다(%s / 주 버튼 %s)" % [body.text, primary.visible])
		elif not place_ok:
			_fault("업데이트: 팝업 자리가 오른쪽 아래가 아니거나 크레딧 버튼과 겹친다(%s)" % rect)
		elif not focus_ok:
			_fault("업데이트: 팝업이 시작 버튼의 포커스를 빼앗았다")
		elif not dismiss_ok:
			_fault("업데이트: [나중에] 뒤에도 같은 상태로 팝업이 남거나 다시 뜬다")
		elif not ready_ok:
			_fault("업데이트: 받기가 끝나도 업데이트 권장 팝업·[게임 끄기]가 안 뜬다")
		elif not nopage_ok or not page_ok:
			_fault("업데이트: 새 zip 팝업의 [받으러 가기]·노트가 이상하다")
		elif not cover_ok or not uncover_ok:
			_fault("업데이트: 설정창이 열린 동안 팝업 버튼 포커스 처리가 이상하다")
		elif label.text != "v" + base or bool(popup.call("is_shown")) or panel.visible:
			_fault("업데이트: 상태를 되돌려도 타이틀이 안 돌아온다(%s)" % label.text)
		elif not view.encloses(label.get_global_rect()):
			_fault("업데이트: 버전 표시가 화면 밖이다(%s)" % label.get_global_rect())
		else:
			_ok("업데이트: 타이틀 버전 줄·오른쪽 아래 팝업")
	menu.free()
	await process_frame


func _set_update_state(up: Node, state: int, target: String, progress: float, page: String, notes: String) -> void:
	up.set("state", state)
	up.set("target_version", target)
	up.set("progress", progress)
	up.set("page_url", page)
	up.set("notes", notes)
	up.emit_signal("changed")


func _with_file(m: Dictionary, f: Dictionary) -> Dictionary:
	var d := m.duplicate(true)
	d["files"] = {"macos": f}
	return d


func _check_fullscreen() -> void:
	var dm: Node = root.get_node_or_null("DisplayMode")
	if dm == null:
		_fault("전체화면: DisplayMode autoload가 없다")
		return
	if not InputMap.has_action(&"fullscreen"):
		_fault("전체화면: 입력 `fullscreen`이 project.godot에 없다")
		return
	var start: bool = dm.call("is_fullscreen")

	# ── 타이틀 설정창(#781) — 가운데 버튼은 없고, 오른쪽 위 설정 → 창 → 옵션 ──
	var menu: Node = (load(MENU) as PackedScene).instantiate()
	root.add_child(menu)
	await process_frame
	var settings_btn := menu.get_node_or_null("SettingsButton") as Button
	var panel := menu.get_node_or_null("SettingsPanel") as Control
	var start_btn := menu.get_node_or_null("Layout/StartButton") as Button
	if menu.get_node_or_null("Layout/FullscreenButton") != null:
		_fault("전체화면: 타이틀 가운데에 FullscreenButton이 남아 있다(설정창으로 옮겼다)")
	if settings_btn == null or panel == null or start_btn == null:
		_fault("전체화면: 타이틀에 SettingsButton/SettingsPanel/StartButton이 없다")
	else:
		var toggle := panel.get_node_or_null("%FullscreenToggle") as Button
		if panel.visible:
			_fault("전체화면: 설정창이 처음부터 열려 있다")
		elif toggle == null:
			_fault("전체화면: 설정창에 FullscreenToggle이 없다")
		elif settings_btn.icon == null or settings_btn.text != "":
			_fault("전체화면: 설정 버튼이 글자가 아니라 톱니바퀴 아이콘이어야 한다")
		elif settings_btn.custom_minimum_size != Vector2(54, 54) or not settings_btn.expand_icon:
			# 18x18 그림이 정수 3배로 놓이려면 버튼이 정확히 54x54이고 아이콘이 꽉 차야 한다.
			_fault("전체화면: 설정 버튼 크기(%s)가 도트 3배(54x54)가 아니다" % settings_btn.custom_minimum_size)
		elif settings_btn.get_global_rect().position.y > 80.0 \
				or settings_btn.get_global_rect().end.x < root.get_visible_rect().size.x - 80.0:
			_fault("전체화면: 설정 버튼이 오른쪽 위에 없다(%s)" % settings_btn.get_global_rect())
		else:
			settings_btn.pressed.emit()
			await process_frame
			if not panel.visible or not bool(panel.get("is_open")):
				_fault("전체화면: 설정 버튼을 눌러도 설정창이 안 열린다")
			elif start_btn.focus_mode != Control.FOCUS_NONE:
				_fault("전체화면: 설정창이 열린 동안 시작 버튼이 포커스를 받는다")
			elif toggle.text != dm.call("state_text"):
				_fault("전체화면: 설정창 글자(%s)가 상태와 다르다" % toggle.text)
			else:
				toggle.pressed.emit()
				if bool(dm.call("is_fullscreen")) == start:
					_fault("전체화면: 설정창 옵션을 눌러도 안 바뀐다")
				elif toggle.text != dm.call("state_text"):
					_fault("전체화면: 설정창 글자(%s)가 바뀐 상태를 안 따라온다" % toggle.text)
				else:
					_ok("전체화면 설정창 옵션")
				dm.call("set_fullscreen", start, false)
				# F11 등 밖에서 바꿔도 글자가 따라온다.
				dm.call("set_fullscreen", not start, false)
				if toggle.text != dm.call("state_text"):
					_fault("전체화면: 밖에서 바꿨는데 설정창 글자(%s)가 안 따라온다" % toggle.text)
				dm.call("set_fullscreen", start, false)
				# Esc로 닫으면 포커스가 설정 버튼으로 돌아온다.
				_press_cancel()
				await process_frame
				if panel.visible:
					_fault("전체화면: Esc로 설정창이 안 닫힌다")
				elif start_btn.focus_mode != Control.FOCUS_ALL \
						or not settings_btn.has_focus():
					_fault("전체화면: 설정창을 닫고 포커스가 설정 버튼으로 안 돌아온다")
				else:
					_ok("전체화면 설정창 열기·닫기")
	menu.free()
	await process_frame

	# ── 일시정지 설정창(#788) — 전체화면 버튼은 설정창 안으로 옮겼다 ─────────
	var pause: Node = (load("res://scenes/ui/pause_menu.tscn") as PackedScene).instantiate()
	root.add_child(pause)
	await process_frame
	var pause_btn := pause.get_node_or_null("Root/Box/Buttons/SettingsButton") as Button
	var pause_panel := pause.get_node_or_null("Root/SettingsPanel") as Control
	if pause.get_node_or_null("Root/Box/Buttons/FullscreenButton") != null:
		_fault("전체화면: 일시정지 메뉴에 FullscreenButton이 남아 있다(설정창으로 옮겼다)")
	if pause_btn == null or pause_panel == null:
		_fault("전체화면: 일시정지 메뉴에 SettingsButton/SettingsPanel이 없다")
	elif not (pause.call("_buttons") as Array).has(pause_btn):
		_fault("전체화면: 일시정지 설정 버튼이 키보드 이동 목록에 없다")
	else:
		var pause_toggle := pause_panel.get_node_or_null("%FullscreenToggle") as Button
		var pause_mbar := pause_panel.get_node_or_null("%MusicBar") as Control
		var aset: Node = root.get_node("AudioSettings")
		if pause_toggle == null or pause_mbar == null:
			_fault("전체화면: 일시정지 설정창에 옵션이 없다")
		else:
			pause.call("open")   # 트리를 멈춘다 — 실제 사용과 같은 조건
			await process_frame
			pause_btn.pressed.emit()
			await process_frame
			if not bool(pause_panel.get("is_open")) or not paused:
				_fault("일시정지 설정: 설정 버튼을 눌러도 설정창이 안 열리거나 트리 멈춤이 풀렸다")
			elif (pause.call("_buttons") as Array).any(func(b: Button) -> bool: return b.focus_mode != Control.FOCUS_NONE):
				_fault("일시정지 설정: 설정창이 열린 동안 메뉴 버튼이 포커스를 받는다")
			else:
				_ok("일시정지 설정창 열림")
				# 전체화면 옵션
				pause_toggle.pressed.emit()
				if bool(dm.call("is_fullscreen")) == start:
					_fault("일시정지 설정: 전체화면 옵션을 눌러도 안 바뀐다")
				elif pause_toggle.text != dm.call("state_text"):
					_fault("일시정지 설정: 전체화면 글자(%s)가 바뀐 상태를 안 따라온다" % pause_toggle.text)
				else:
					_ok("일시정지 설정 전체화면 옵션")
				dm.call("set_fullscreen", start, false)
				# F11 — 멈춘 트리에서도 먹고, 멈춤은 그대로 둔다
				_press_fullscreen_key()
				if bool(dm.call("is_fullscreen")) == start:
					_fault("전체화면: 트리가 멈춘 중에 F11이 안 먹는다")
				elif not paused:
					_fault("전체화면: F11이 트리 멈춤을 풀었다")
				elif pause_toggle.text != dm.call("state_text"):
					_fault("전체화면: F11로 바꿨는데 설정창 글자(%s)가 안 따라온다" % pause_toggle.text)
				else:
					_ok("전체화면 F11 (멈춘 트리)")
				dm.call("set_fullscreen", start, false)
				# 음량 — 타이틀과 같은 저장소를 쓴다
				pause_mbar.call("set_value", 4)
				if int(aset.call("level", &"music")) != 4:
					_fault("일시정지 설정: 막대를 바꿨는데 배경음악 단계가 %d다" % int(aset.call("level", &"music")))
				else:
					_ok("일시정지 설정 음량 막대")
				aset.call("set_level", &"music", 10, false)
				# Esc — 설정창만 닫히고 게임은 멈춘 채 메뉴가 남는다
				_press_cancel()
				await process_frame
				if pause_panel.visible:
					_fault("일시정지 설정: Esc로 설정창이 안 닫힌다")
				elif not bool(pause.get("is_open")) or not paused:
					_fault("일시정지 설정: Esc가 설정창만 닫지 않고 게임까지 재개했다")
				elif not pause_btn.has_focus() \
						or (pause.call("_buttons") as Array).any(func(b: Button) -> bool: return b.focus_mode != Control.FOCUS_ALL):
					_fault("일시정지 설정: 설정창을 닫고 포커스가 설정 버튼으로 안 돌아온다")
				else:
					_ok("일시정지 설정 Esc는 설정창만 닫음")
				# 한 번 더 Esc — 이제 게임이 재개된다
				_press_cancel()
				await process_frame
				if bool(pause.get("is_open")) or paused:
					_fault("일시정지 설정: 설정창이 닫힌 뒤 Esc로 게임이 재개되지 않는다")
				else:
					_ok("일시정지 설정 닫은 뒤 Esc는 재개")
	paused = false
	pause.free()
	await process_frame


## 음량 설정(#783) — 버스가 있고 소리가 맞는 버스로 나가는가, 설정창 막대가 버스
## 음량을 바꾸는가(키보드 ←/→ 포함), 0이면 음소거되는가.
##
## 헤드리스에는 소리 장치가 없어 실제로 들리는지는 못 본다 — 버스 설정이 맞는지만
## 본다. 청음은 사용자의 수동 F5 몫이다. 값은 파일에 안 쓰고(`persist` 거짓), 끝에서
## 기본값으로 되돌린다.
func _check_audio_settings() -> void:
	var aset: Node = root.get_node_or_null("AudioSettings")
	var sfx: Node = root.get_node_or_null("Sfx")
	if aset == null or sfx == null:
		_fault("음량: AudioSettings/Sfx autoload가 없다")
		return

	# ── 버스 ───────────────────────────────────────────────────────
	for bus_name in ["Music", "SFX"]:
		var idx := AudioServer.get_bus_index(bus_name)
		if idx < 0:
			_fault("음량: 오디오 버스 %s가 없다" % bus_name)
			return
		if AudioServer.get_bus_send(idx) != &"Master":
			_fault("음량: 버스 %s가 Master로 안 이어진다" % bus_name)
	_ok("음량 버스")

	# ── 플레이어 배정 — 루프·테마는 Music, 효과음 보이스는 SFX ──────────
	var wrong: Array[String] = []
	for p: AudioStreamPlayer in sfx.get("_players"):
		if p.bus != &"SFX":
			wrong.append("보이스(%s)" % p.bus)
	var loops: Array = [sfx.get("_ambience"), sfx.get("_chase")]
	loops.append_array(sfx.get("_theme_players"))
	for p: AudioStreamPlayer in loops:
		if p.bus != &"Music":
			wrong.append("루프(%s)" % p.bus)
	var janitor: Node = (load("res://scenes/npc/janitor.tscn") as PackedScene).instantiate()
	for n in ["StepSound", "KeySound", "DoorSound"]:
		var p2 := janitor.get_node_or_null(n) as AudioStreamPlayer2D
		if p2 == null:
			wrong.append("수위 %s 없음" % n)
		elif p2.bus != &"SFX":
			wrong.append("수위 %s(%s)" % [n, p2.bus])
	janitor.free()
	if not wrong.is_empty():
		_fault("음량: 버스가 잘못 배정된 소리 — %s" % ", ".join(wrong))
	else:
		_ok("음량 플레이어 배정")

	# ── 설정창 막대 ────────────────────────────────────────────────
	var menu: Node = (load(MENU) as PackedScene).instantiate()
	root.add_child(menu)
	await process_frame
	var panel := menu.get_node_or_null("SettingsPanel") as Control
	var mbar := panel.get_node_or_null("%MusicBar") as Control if panel != null else null
	var sbar := panel.get_node_or_null("%SfxBar") as Control if panel != null else null
	if mbar == null or sbar == null:
		_fault("음량: 설정창에 MusicBar/SfxBar가 없다")
		menu.free()
		return
	panel.call("open")
	await process_frame
	var music_idx := AudioServer.get_bus_index("Music")
	var sfx_idx := AudioServer.get_bus_index("SFX")

	mbar.call("set_value", 4)
	if int(aset.call("level", &"music")) != 4:
		_fault("음량: 막대를 4로 바꿨는데 배경음악 단계가 %d다" % int(aset.call("level", &"music")))
	elif absf(AudioServer.get_bus_volume_db(music_idx) - linear_to_db(0.4)) > 0.01:
		_fault("음량: 배경음악 4단계의 버스 음량(%.2f dB)이 0.4배가 아니다" % AudioServer.get_bus_volume_db(music_idx))
	elif AudioServer.get_bus_volume_db(sfx_idx) != 0.0:
		_fault("음량: 배경음악을 바꿨는데 효과음 버스가 따라 움직였다")
	elif (panel.get_node("%MusicPercent") as Label).text != "40%":
		_fault("음량: 퍼센트 글자(%s)가 40%%가 아니다" % (panel.get_node("%MusicPercent") as Label).text)
	else:
		_ok("음량 배경음악 막대")

	# 키보드 → 한 칸 올림. 막대가 그 입력을 먹어야 포커스가 안 옮겨 간다.
	var key := InputEventAction.new()
	key.action = &"ui_right"
	key.pressed = true
	mbar.call("_gui_input", key)
	if int(aset.call("level", &"music")) != 5:
		_fault("음량: →를 눌렀는데 단계가 %d다(5여야 한다)" % int(aset.call("level", &"music")))
	else:
		_ok("음량 키보드 조작")

	sbar.call("set_value", 7)
	if int(aset.call("level", &"sfx")) != 7 \
			or absf(AudioServer.get_bus_volume_db(sfx_idx) - linear_to_db(0.7)) > 0.01:
		_fault("음량: 효과음 막대 7이 버스에 안 반영된다")
	else:
		_ok("음량 효과음 막대")

	# 0은 음량이 아니라 음소거다.
	mbar.call("set_value", 0)
	if not AudioServer.is_bus_mute(music_idx):
		_fault("음량: 0단계인데 배경음악 버스가 음소거되지 않았다")
	else:
		mbar.call("set_value", 3)
		if AudioServer.is_bus_mute(music_idx):
			_fault("음량: 0에서 올렸는데 음소거가 안 풀렸다")
		else:
			_ok("음량 0 음소거")

	# 밖에서 바꿔도(저장값 복원 등) 막대가 따라온다.
	aset.call("set_level", &"sfx", 2, false)
	if int(sbar.get("value")) != 2:
		_fault("음량: 밖에서 바꾼 값이 막대에 안 따라온다")
	else:
		_ok("음량 막대 동기화")

	# 기본값으로 되돌린다.
	aset.call("set_level", &"music", 10, false)
	aset.call("set_level", &"sfx", 10, false)
	menu.free()
	await process_frame


## 외부 음원(#713) — 바꾼 소리가 실제로 그 파일을 쓰고, 지속음은 루프가 걸리고,
## 운동장에 나가면 바람이 깔렸다가 실내로 돌아오면 걷히는가.
##
## `EXTERNAL` 표의 경로가 틀리면 `_stream_for`는 경고만 내고 null을 캐시해
## 소리가 **조용히** 사라진다 — 씬 로드 검사로는 안 보인다.
func _check_external_audio() -> void:
	var sfx: Node = root.get_node_or_null("Sfx")
	if sfx == null:
		_fault("외부 음원: Sfx autoload가 없다")
		return
	var table: Dictionary = sfx.get_script().get_script_constant_map().get("EXTERNAL", {})
	if table.is_empty():
		_fault("외부 음원: Sfx.EXTERNAL이 비어 있다")
		return
	for id in table:
		var s: AudioStream = sfx.call("_stream_for", StringName(id))
		if s == null or s.resource_path != table[id]:
			_fault("외부 음원: %s가 %s를 안 쓴다" % [id, table[id]])
	for id in ["ambience", "chase"]:
		var p: AudioStreamPlayer = sfx.get("_" + id)
		var ogg := p.stream as AudioStreamOggVorbis if p != null else null
		if ogg == null or not ogg.loop or ogg.loop_offset != 0.0:
			_fault("외부 음원: %s 루프가 안 걸렸다" % id)
	_ok("외부 음원 경로·루프")
	_check_music_ogg_length(sfx)

	if current_scene != null:
		current_scene.free()
		await process_frame
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	main.call("travel_to", 0)
	await _until(func() -> bool: return not bool(main.get("changing_floor")), 6.0)
	_expect_theme(sfx, &"yard_wind", "운동장 바람")
	main.call("travel_to", 1)
	await _until(func() -> bool: return not bool(main.get("changing_floor")), 6.0)
	if StringName(sfx.get("_theme_id")) == &"yard_wind":
		_fault("외부 음원: 실내로 돌아왔는데 바람 테마가 남아 있다")
	else:
		_ok("실내 복귀 시 바람 정지")
	sfx.call("stop_theme")
	sfx.call("stop_music")
	await _drop_scenes(main)



## 점프스케어(#662) — 붙잡히면 대사 뒤에 얼굴 오버레이가 뜨고, 비명이 울리고,
## 얼굴이 화면을 넘칠 만큼 커졌다가, 검은 바탕만 남긴 채 게임 오버 씬으로 넘어가는가.
##
## 오버레이는 `_on_game_over()`의 await 사슬 끝에 붙어 있어 정적 검사로는 배선이
## 끊겨도(노드 이름이 틀려 null이면 옛 페이드 경로로 빠진다) 모른다.
func _check_jumpscare() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	await _wait(0.4)

	var js: Node = main.get_node_or_null("Jumpscare")
	var gs: Node = main.get_node_or_null("GameState")
	if js == null or gs == null:
		_fault("점프스케어: Jumpscare/GameState를 못 찾았다")
		await _drop_scenes(main)
		return
	if main.get("jumpscare") != js:
		_fault("점프스케어: floor_manager.jumpscare가 Jumpscare 노드를 안 가리킨다")
	var js_root := js.get_node("Root") as Control
	var face := js.get_node("Root/Face") as TextureRect
	if js_root.visible:
		_fault("점프스케어: 붙잡히기 전부터 오버레이가 보인다")

	var finished_black := [false]
	js.connect("finished", func() -> void:
		finished_black[0] = js_root.visible and not face.visible)

	# 체포 대사는 요청과 게임 오버가 **같은 프레임**이다(#806) — 앞 줄이 떠 있는 채로
	# 대기열 뒤에 붙는다. 점프스케어는 그 마지막 줄이 다 찍힌 뒤에야 떠야 한다.
	var hud_node: Node = main.get_node_or_null("HUD")
	var sub: SubtitleDialogue = null
	if hud_node != null:
		sub = hud_node.get_node_or_null("Root/Subtitle") as SubtitleDialogue
	var catch_text := "…잡았다. 이제 아무 데도 못 가."
	# 시작 힌트(페이드 뒤에 뜬다)가 떠 있는 동안에 요청해야 "다른 줄이 떠 있는" 경우가 된다.
	if hud_node != null:
		await _until(func() -> bool: return bool(hud_node.call("is_speaking")), 4.0)
	gs.call("request_speech", "수위", "거기 있었구나.", "")
	await process_frame
	await process_frame
	gs.call("request_speech", "수위", catch_text, "")
	gs.call("trigger_game_over", "caught")
	# 앞에 밀린 줄은 버리고 체포 대사만 남는다(#835) — 게임 오버 뒤로 앞 줄이 다시
	# 보이면 안 되고, 점프스케어까지가 체포 대사 타이핑 남짓이어야 한다.
	var t_caught := Time.get_ticks_msec()
	var stale_shown := false
	var stale_label := sub.get_node_or_null("Lines/TextLabel") as Label if sub != null else null
	while not js_root.visible and Time.get_ticks_msec() - t_caught < 6000:
		if stale_label != null and stale_label.text == "거기 있었구나.":
			stale_shown = true
		await process_frame
	if not js_root.visible:
		_fault("점프스케어: 붙잡혔는데 오버레이가 안 뜬다")
		await _drop_scenes(main)
		return
	var catch_ms := Time.get_ticks_msec() - t_caught
	if stale_shown:
		_fault("점프스케어: 게임 오버 뒤에 앞 줄이 떴다 — 대기열이 안 끊겼다(#835)")
	elif catch_ms > 1500:
		_fault("점프스케어: 붙잡힌 뒤 얼굴까지 %dms — 앞 줄을 기다린 것 같다(#835)" % catch_ms)
	else:
		_ok("점프스케어는 앞 줄을 끊고 체포 대사만 (%dms)" % catch_ms)
	if sub == null:
		_fault("점프스케어: 자막 노드를 못 찾았다")
	else:
		var label := sub.get_node_or_null("Lines/TextLabel") as Label
		var shown := label.text if label != null else ""
		var full: bool = label != null and label.visible_characters == -1 \
			or (label != null and label.visible_characters >= label.get_total_character_count())
		if sub.typing or shown != catch_text or not full:
			_fault("점프스케어: 체포 대사가 다 찍히기 전에 얼굴이 덮쳤다 (typing=%s, 대사=\"%s\", 글자 %s/%s)"
				% [sub.typing, shown, label.visible_characters if label else -2,
					label.get_total_character_count() if label else -2])
		else:
			_ok("점프스케어는 체포 대사가 다 찍힌 뒤")
	var screamed := false
	var sfx: Node = root.get_node_or_null("Sfx")
	if sfx != null:
		for pl in sfx.get("_players"):
			var ap := pl as AudioStreamPlayer
			if ap.playing and ap.stream != null and ap.stream.resource_path.ends_with("jumpscare.wav"):
				screamed = true
	if not screamed:
		_fault("점프스케어: 오버레이가 떴는데 jumpscare 효과음이 안 난다")
	await _wait(0.3)
	if not face.visible or face.scale.x < 1.0:
		_fault("점프스케어: 0.3초 뒤에도 얼굴이 화면을 덮지 않았다 (visible=%s, scale=%.2f)"
			% [face.visible, face.scale.x])
	else:
		_ok("점프스케어 얼굴 덮침")

	if not await _until(func() -> bool:
			return current_scene != null \
				and current_scene.scene_file_path == "res://scenes/ui/game_over.tscn", 4.0):
		_fault("점프스케어: 연출 뒤 게임 오버 화면으로 안 넘어간다")
	elif not finished_black[0]:
		_fault("점프스케어: 끝날 때 검은 바탕이 안 남았다(게임 화면이 한 번 비친다)")
	else:
		_ok("점프스케어 → 게임 오버")
	await _drop_scenes(main)


## 층 전환 페이드 중에 붙잡히면 전환이 끊기는가(#803) — 층이 안 바뀌고, 다음 층
## 체크포인트가 안 저장되고, 수위가 다시 깨어나지 않아야 한다.
func _check_caught_during_fade() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	await _wait(0.4)
	var gs: Node = main.get_node_or_null("GameState")
	var janitor: Node = main.get("janitor")
	if gs == null or janitor == null:
		_fault("페이드 중 붙잡힘: GameState/수위를 못 찾았다")
		await _drop_scenes(main)
		return
	# 4층은 수위가 원래 꺼져 있어(JANITOR_FREE_FLOOR) "전환 중 멈춘다"가 늘 참이다(#847).
	# 수위가 활동하는 3층에서 출발해 2층으로 내려가며 본다.
	gs.get_script().call("clear_checkpoint")
	main.call("travel_to", 3)
	if not await _until(func() -> bool:
			return not bool(main.get("changing_floor")), 6.0):
		_fault("페이드 중 붙잡힘: 3층 전환이 끝나지 않는다")
		await _drop_scenes(main)
		return
	await _wait(0.2)
	if not janitor.is_physics_processing():
		_fault("페이드 중 붙잡힘: 3층인데 수위가 활동 상태가 아니다(출발 조건)")
		await _drop_scenes(main)
		return
	var before: int = main.get("current_floor")
	var cp_before: int = int(gs.get_script().call("get_checkpoint").get("floor", -1))
	main.call("travel_to", 2)
	await _wait(0.1)   # 페이드 아웃(0.25초) 도중
	if janitor.is_physics_processing():
		_fault("페이드 중 붙잡힘: 층 전환이 시작됐는데 수위가 안 멈춘다")
	gs.call("trigger_game_over", "caught")
	await _wait(0.6)
	var cp_after: int = int(gs.get_script().call("get_checkpoint").get("floor", -1))
	if main.get("current_floor") != before:
		_fault("페이드 중 붙잡힘: 붙잡혔는데 층이 %d → %d로 바뀌었다" % [before, main.get("current_floor")])
	elif cp_after != cp_before:
		_fault("페이드 중 붙잡힘: 붙잡혔는데 체크포인트가 %d층 → %d층으로 바뀌었다" % [cp_before, cp_after])
	elif janitor.is_physics_processing():
		_fault("페이드 중 붙잡힘: 붙잡힌 뒤 수위가 다시 깨어났다")
	else:
		_ok("페이드 중 붙잡힘 → 층 전환 중단")
	await _drop_scenes(main)


## 운동장(0층)에서는 체크포인트를 찍지 않는가(#893) — 수위가 없어 쓰이지 않는
## 기록이 1층 체크포인트를 덮어쓰고, 탈출 직후 저장 알림이 끼어들었다.
func _check_yard_no_checkpoint() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	var main: Node = (load(MAIN) as PackedScene).instantiate()
	root.add_child(main)
	for i in 8:
		await process_frame
	await _wait(0.4)
	var gs: Node = main.get_node_or_null("GameState")
	if gs == null:
		_fault("운동장 체크포인트: GameState를 못 찾았다")
		await _drop_scenes(main)
		return
	var gs_script: GDScript = gs.get_script()
	gs_script.call("clear_checkpoint")
	for fl in [1, 0]:
		main.call("travel_to", fl)
		if not await _until(func() -> bool:
				return not bool(main.get("changing_floor")) and int(main.get("current_floor")) == fl, 6.0):
			_fault("운동장 체크포인트: %d층 전환이 끝나지 않는다" % fl)
			await _drop_scenes(main)
			return
		await _wait(0.2)
	var cp: Dictionary = gs_script.call("get_checkpoint")
	if int(cp.get("floor", -1)) != 1:
		_fault("운동장 체크포인트: 1층 → 운동장 뒤 체크포인트가 %s층이다(1층이어야 한다)" % cp.get("floor", "없음"))
	else:
		_ok("운동장 체크포인트 안 찍음")
	await _drop_scenes(main)
	root.get_node("Sfx").call("stop_music")


## `change_scene_to_file`이 붙인 현재 씬과, 손으로 붙였던 씬을 함께 내린다.
func _drop_scenes(manual: Node) -> void:
	paused = false
	if current_scene != null and current_scene != manual:
		current_scene.free()
	if is_instance_valid(manual):
		manual.free()
	await process_frame


## 엔딩 컷신 배경(#642) — 장면의 `background`가 실제로 `SceneBackground`에 끼워지고, 그림이
## 있는 장면에서는 장소 캡션이 숨는가, 그림이 없는 장면은 검은 화면 + 캡션 그대로인가.
##
## `_apply_scene()`은 `_ready`와 장면 전환 때만 불리므로 `ci_load_scenes`(트리에 안 붙임)로는
## 안 본다.
func _check_ending_backgrounds() -> void:
	var ending_script: GDScript = load("res://scripts/ui/ending.gd")
	var consts: Dictionary = ending_script.get_script_constant_map()
	for key: String in ["BG_ENTRANCE", "BG_GATE", "BG_HOME", "BG_POLICE", "BG_HALLWAY", "BG_CLASSROOM"]:
		var tex := consts.get(key) as Texture2D
		if tex == null:
			_fault("엔딩 배경: %s를 못 읽었다" % key)
		elif tex.get_width() != 1600 or tex.get_height() != 900:
			_fault("엔딩 배경: %s가 뷰포트(1600x900)와 크기가 다르다 (%dx%d)"
				% [key, tex.get_width(), tex.get_height()])
	var kinds := {
		&"after_school": "BASIC_SCENES",
		&"adults_work": "REPORT_SCENES",
		&"break_time": "HIDDEN_SCENES",
	}
	for kind: StringName in kinds:
		set_meta("ending_kind", kind)
		var ending: Node = (load("res://scenes/ui/ending.tscn") as PackedScene).instantiate()
		root.add_child(ending)
		await process_frame
		# 엔딩마다 제 곡(#676).
		_expect_theme(root.get_node("Sfx"), StringName("ending_%s" % kind), "엔딩 %s" % kind)
		var bg := ending.get_node_or_null("SceneBackground") as TextureRect
		var cap := ending.get_node_or_null("SceneCaption") as Label
		if bg == null or cap == null:
			_fault("엔딩 배경 %s: SceneBackground/SceneCaption이 없다" % kind)
			ending.free()
			continue
		var scenes: Array = ending.get("scenes")
		var drawn := 0
		for i in scenes.size():
			ending.set("scene_index", i)
			ending.call("_apply_scene")
			var want := scenes[i].get("background", null) as Texture2D
			if bg.texture != want:
				_fault("엔딩 배경 %s %d번 장면: 그림이 장면의 background와 다르다" % [kind, i + 1])
			elif cap.visible != (want == null):
				_fault("엔딩 배경 %s %d번 장면: 캡션 표시가 그림 유무와 어긋난다(그림=%s, 캡션=%s)"
					% [kind, i + 1, want != null, cap.visible])
			elif want != null:
				drawn += 1
		if drawn == 0:
			_fault("엔딩 배경 %s: 그림이 붙은 장면이 하나도 없다" % kind)
		_ok("엔딩 배경 %s" % kind)
		ending.free()
		await process_frame
		if has_meta("ending_kind"):
			remove_meta("ending_kind")
	root.get_node("Sfx").call("stop_theme")


## 엔딩 결과 화면(#636) — 컷신이 끝나면 "생존했다"로 넘어가 엔딩 이름·점수를 싣는가,
## 점수 줄이 컷신 자막에서 빠졌는가, "타이틀로"가 타이틀로 가는가.
##
## 엔딩 종류·점수는 static으로 넘어가므로(`EndingResultScreen.pending_*`) 정적
## 검사로는 배선이 끊겨도 모른다 — 실제 `_finish()`를 지나 씬을 갈아 끼워 본다.
## 현관 문 재진입(#808) — 탈출 흐름이 시작된 뒤 E를 다시 눌러도 한 번만 돈다.
func _check_exit_door_reentry() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	var host := Node2D.new()
	root.add_child(host)
	current_scene = host
	var gs := Node.new()
	var gs_script := GDScript.new()
	gs_script.source_code = "extends Node\nvar coverup := true\nfunc has_item(_i):\n\treturn true\nfunc has_full_truth():\n\treturn false\nfunc saw_coverup():\n\treturn coverup\nfunc ending_kind(_r):\n\tget_tree().set_meta(\"kind_calls\", int(get_tree().get_meta(\"kind_calls\", 0)) + 1)\n\treturn &\"after_school\"\nfunc clue_score():\n\treturn [0, 18]\nfunc request_notice(_t):\n\tpass\nfunc request_notice_sentences(_t):\n\tpass\n"
	gs_script.reload()
	gs.set_script(gs_script)
	gs.add_to_group("game_state")
	var fm := Node.new()
	var fm_script := GDScript.new()
	fm_script.source_code = "extends Node\nvar calls := 0\nfunc travel_to(_f, _a):\n\tcalls += 1\n"
	fm_script.reload()
	fm.set_script(fm_script)
	fm.add_to_group("floor_manager")
	host.add_child(gs)
	host.add_child(fm)
	var door := Area2D.new()
	door.set_script(load("res://scripts/interactions/exit_door.gd"))
	door.set("next_floor", 0)
	host.add_child(door)
	set_meta("kind_calls", 0)

	# 선택지 경로 — 신고 선택지가 열려 있는 동안 E를 다시 눌러도 하나뿐이다.
	door.call("interact", null)
	door.call("interact", null)
	await process_frame
	# 패널은 화면 공간 레이어(ChoiceLayer, #802) 아래에 붙으므로 자손까지 찾는다.
	var panels: Array[Node] = []
	for c in host.find_children("*", "", true, false):
		if c.has_signal("chosen"):
			panels.append(c)
	if panels.size() != 1:
		_fault("현관 재진입: 선택지가 %d개 떴다(1개여야 한다)" % panels.size())
	else:
		_ok("현관 재진입 선택지 1개")
	for p in panels:
		p.emit_signal("chosen", 1)
	paused = false
	await process_frame
	door.call("interact", null)
	if int(fm.get("calls")) != 1 or int(get_meta("kind_calls", 0)) != 1:
		_fault("현관 재진입: 선택 뒤 E가 또 먹었다(travel_to %d회, 판정 %d회)" % [
			int(fm.get("calls")), int(get_meta("kind_calls", 0))])
	else:
		_ok("현관 재진입 선택 뒤 무시")

	# 선택지 없는 경로 — E 두 번이 판정·이동을 한 번만 낸다.
	gs.set("coverup", false)
	var door2 := Area2D.new()
	door2.set_script(load("res://scripts/interactions/exit_door.gd"))
	door2.set("next_floor", 0)
	host.add_child(door2)
	set_meta("kind_calls", 0)
	fm.set("calls", 0)
	door2.call("interact", null)
	door2.call("interact", null)
	if int(fm.get("calls")) != 1 or int(get_meta("kind_calls", 0)) != 1:
		_fault("현관 재진입: E 두 번에 travel_to %d회, 판정 %d회(각 1회여야 한다)" % [
			int(fm.get("calls")), int(get_meta("kind_calls", 0))])
	else:
		_ok("현관 재진입 선택지 없는 경로 1회")
	remove_meta("kind_calls")
	remove_meta("ending_kind")
	remove_meta("clue_score")
	host.free()
	current_scene = null
	await process_frame


func _check_ending_result() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	set_meta("ending_kind", &"adults_work")
	set_meta("clue_score", [7, 18])
	var ending: Node = (load("res://scenes/ui/ending.tscn") as PackedScene).instantiate()
	root.add_child(ending)
	await process_frame
	var sfx: Node = root.get_node("Sfx")
	var ending_player: AudioStreamPlayer = _expect_theme(sfx, &"ending_adults_work", "엔딩 어른들의 일")
	for sc: Dictionary in ending.get("scenes"):
		for line: Array in sc["lines"]:
			if String(line[1]).begins_with("알아낸 것"):
				_fault("엔딩 결과: 점수 줄이 아직 컷신 자막에 붙어 있다(결과 화면과 중복)")
	# 건너뛰기(#639) — 버튼이 살아 있고(포커스는 안 받음), Esc로 결과 화면에 간다.
	# 끝까지 본 경우도 같은 `_finish()`를 지나므로 이것으로 둘 다 본다.
	var eskip := ending.get_node_or_null("SkipButton") as Button
	if eskip == null:
		_fault("엔딩: SkipButton이 없다")
	else:
		if eskip.pressed.get_connections().is_empty():
			_fault("엔딩: SkipButton의 pressed가 아무 데도 연결돼 있지 않다")
		if eskip.focus_mode != Control.FOCUS_NONE:
			_fault("엔딩: SkipButton의 focus_mode가 FOCUS_NONE이 아니다")
		if not eskip.visible:
			_fault("엔딩: SkipButton이 숨어 있다")
		_ok("엔딩 SkipButton")
	_press_cancel()
	if not await _until(func() -> bool:
			return current_scene != null \
				and current_scene.scene_file_path == "res://scenes/ui/ending_result.tscn", 4.0):
		_fault("엔딩 결과: Esc로 건너뛰었는데 결과 화면으로 안 넘어간다")
		await _drop_scenes(ending)
		return
	var result: Node = current_scene
	var name_text := String((result.get_node("Layout/EndingLabel") as Label).text)
	var score_label := result.get_node("Layout/ScoreLabel") as Label
	if not name_text.contains("어른들의 일"):
		_fault("엔딩 결과: 엔딩 이름이 틀리다 (%s)" % name_text)
	elif not score_label.visible or score_label.text != "알아낸 것 7 / 18":
		_fault("엔딩 결과: 점수 줄이 틀리다 (visible=%s, %s)" % [score_label.visible, score_label.text])
	else:
		_ok("엔딩 결과 화면 이름·점수")
	# 엔딩 곡이 결과 화면으로 끊기지 않고 이어지는가(#676) — 다시 틀면 처음부터 난다.
	# 다시 틀면 다른 플레이어로 크로스페이드하므로(앞 곡은 사라지는 중에도 playing이다)
	# 같은 플레이어가 지금 테마인지를 본다.
	if ending_player != null:
		var now_player: AudioStreamPlayer = (sfx.get("_theme_players") as Array)[int(sfx.get("_theme_index"))]
		if StringName(sfx.get("_theme_id")) != &"ending_adults_work" or not ending_player.playing:
			_fault("엔딩 결과: 컷신 곡이 결과 화면에서 이어지지 않는다 (테마 '%s')" % sfx.get("_theme_id"))
		elif now_player != ending_player or ending_player.get_playback_position() < 0.3:
			_fault("엔딩 결과: 결과 화면에서 엔딩 곡이 처음부터 다시 났다")
		else:
			_ok("엔딩 곡이 결과 화면까지 이어짐")
	var rs: GDScript = load("res://scripts/ui/ending_result.gd")
	if StringName(rs.get("pending_kind")) != &"" or not (rs.get("pending_score") as Array).is_empty():
		_fault("엔딩 결과: 읽은 뒤 pending 값을 안 비웠다(다음 판이 지난 판 점수를 보인다)")

	await _wait(1.2)   # 페이드 인이 끝나야 버튼이 포커스를 받는다
	(result.get_node("Layout/Buttons/TitleButton") as Button).pressed.emit()
	if not await _until(func() -> bool:
			return current_scene != null and current_scene.scene_file_path == MENU, 4.0):
		_fault("엔딩 결과: 타이틀로 — 타이틀 씬으로 안 넘어간다")
	else:
		_ok("엔딩 결과 타이틀로")
		await process_frame
		_expect_theme(sfx, &"title", "엔딩 뒤 타이틀")
		var fade: float = sfx.get_script().get_script_constant_map().get("THEME_FADE", 1.6)
		await _wait(fade + 0.3)
		if ending_player != null and ending_player.playing:
			_fault("엔딩 결과: 타이틀로 간 뒤에도 엔딩 곡이 멈추지 않았다")
		else:
			_ok("타이틀로 간 뒤 엔딩 곡 정지")
	sfx.call("stop_theme")
	await _drop_scenes(ending)


## 컷신 입력·트윈(#809) — 시작 페이드 중 E가 첫 대사를 건너뛰게 하지 않는가, 엔딩 건너뛰기가
## 장면 전환 트윈을 죽이는가.
##
## 시작 페이드(0.5~0.6초) 동안 `transitioning`이 false이던 때는 E가 0번 줄을 띄우고 이어서
## 페이드 콜백의 `_next_line()`이 그것을 1번 줄로 덮었다 — 끝난 뒤 `line_index`가 1이었다.
func _check_cutscene_input() -> void:
	if current_scene != null:
		current_scene.free()
		await process_frame
	set_meta("ending_kind", &"after_school")
	var cuts: Array = [
		["엔딩", "res://scenes/ui/ending.tscn"],
		["프롤로그", INTRO],
	]
	for cut: Array in cuts:
		var label: String = cut[0]
		var node: Node = (load(cut[1]) as PackedScene).instantiate()
		root.add_child(node)
		await process_frame
		var ev := InputEventAction.new()
		ev.action = &"interact"
		ev.pressed = true
		root.push_input(ev)
		if not await _until(func() -> bool: return int(node.get("line_index")) >= 0, 3.0):
			_fault("%s 첫 대사: 시작 페이드가 끝나도 첫 줄이 안 나온다" % label)
		else:
			await _wait(1.0)   # 시작 페이드(0.6초)의 콜백까지 지나야 덮어쓰기가 드러난다
			if int(node.get("line_index")) != 0:
				_fault("%s 첫 대사: 시작 페이드 중 E로 첫 줄이 건너뛰어졌다 (line_index=%d)"
						% [label, int(node.get("line_index"))])
			else:
				_ok("%s 시작 페이드 중 입력이 첫 대사를 안 건너뜀" % label)
		if label == "엔딩":
			# 장면 전환 도중 건너뛰기 — 전환 트윈이 살아 있다가 죽어야 한다.
			node.call("_next_scene")
			var st: Tween = node.get("scene_tween")
			if st == null or not st.is_valid():
				_fault("엔딩 건너뛰기: 장면 전환 트윈을 scene_tween에 안 담았다")
			else:
				node.call("_finish")
				if st.is_valid():
					_fault("엔딩 건너뛰기: 장면 전환 중 건너뛰었는데 그 트윈이 계속 돈다")
				else:
					_ok("엔딩 건너뛰기가 장면 전환 트윈을 죽임")
		node.free()
		await process_frame
	if has_meta("ending_kind"):
		remove_meta("ending_kind")
