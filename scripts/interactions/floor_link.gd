extends Area2D

## 계단이 아닌 곳에서 다른 층으로 넘어간다(#406) — 지금은 미술실 준비실 창문뿐이다.
##
## **`exit_door.gd`를 쓰지 않는 이유**: 저쪽은 탈출구라 엔딩 판정을 하고
## (`ending_kind`·`clue_score`를 `SceneTree` 메타에 싣고) 음악을 끄고 탈출음을
## 낸다. 도입부에서 3층으로 내려가는 것은 탈출이 아니라 **진행**이다.
##
## 층 전환은 `floor_manager.travel_to()`(#356)가 한다. 계단 트리거와 같은
## 페이드를 타므로 화면 전환이 계단과 똑같이 보인다.

## 이 아이템이 있어야 넘어갈 수 있다. 비우면 조건 없이 열린다.
@export var required_item_id: String = ""
@export_multiline var locked_message: String = "아직 갈 수 없다."
## 이 플래그가 서야 넘어갈 수 있다(스토리 v2). 아이템보다 **먼저** 본다.
##
## 4층 창문은 수위의 혼잣말(2막, `heard_confession`)이 끝나야 열린다. 예전에는
## 국어책으로 1막을 부른 뒤 숨지 않고 창문으로 나갈 수 있어 혼잣말을 통째로
## 건너뛰었다 — v2에서는 그 장면이 이설이 단서를 뒤지는 이유("니 반 애들")라
## 건너뛰면 이야기가 끊긴다. 이설도 수위가 "잠가야겠다"고 하기 전에는 창밖으로
## 나갈 이유가 없다.
@export var required_flag: String = ""
@export_multiline var flag_locked_message: String = "아직 갈 수 없다."
@export var prompt_text: String = "내려가기"
## 넘어가기 직전에 한 줄 띄운다. 층이 바뀌어도 HUD는 그대로라 알림이 살아남는다.
@export_multiline var message: String = ""
## 도착할 층. 음수면 아무것도 하지 않는다.
@export var target_floor: int = -1
## 도착 지점. `Vector2.INF`면 그 층의 기본 자리로 간다.
@export var arrive_at: Vector2 = Vector2.INF
## 겹쳤을 때 누가 이기는가(#301). 진행에 필요한 것이라 잠긴 문과 같은 20이다.
@export var interact_priority: int = 20

## ── 내려가는 컷신(#468) ────────────────────────────────────────────
## 비우면 컷신 없이 바로 넘어간다(계단과 같다).
##
## **왜 여기서, 페이드 전에 하는가.** 층 전환 페이드의 까만 화면 위에 대사를
## 흘릴 수 없다 — `main.tscn`에서 `HUD`와 `UI`가 둘 다 CanvasLayer **layer 3**인데
## `UI`가 뒤에 선언돼 위로 오므로, `FadeRect`가 알파 1이 되면 자막이 그 아래로
## 들어간다. 컷신 전용 씬도 못 쓴다 — `GameState`가 `main.tscn` 안에 있어서
## 씬을 떠났다 돌아오면 진행 상태가 초기화된다.
##
## 그래서 `art_room_intro.gd`의 문 클로즈업과 같은 방식을 쓴다.
@export var cutscene_speaker: String = ""
@export var cutscene_lines: PackedStringArray = PackedStringArray()
@export var cutscene_emotions: PackedStringArray = PackedStringArray()
## 컷신 동안 카메라가 바라볼 곳. `Vector2.INF`면 이 노드 자리를 본다.
@export var cutscene_look_at: Vector2 = Vector2.INF
@export var cutscene_zoom: float = 1.9
## 이설이 창틀 앞까지 걸어가는 데 걸리는 시간(초).
@export var cutscene_step_seconds: float = 0.9
## 창밖으로 사라지는 데 걸리는 시간(초).
@export var cutscene_vanish_seconds: float = 0.8
## 걷기 그림을 굴릴 속도(px/초, #594). **시간으로 굴리는 이유**: 창틀까지는 한
## 걸음(`WALK_STEP_PX` 160px)도 안 되므로 평소처럼 실제 이동 거리로 프레임을
## 넘기면 그림이 한 장도 안 바뀐다. 평소 걷는 속도를 넣어 걸음 박자(2.0걸음/초)를
## 맞춘다.
@export var cutscene_walk_anim_speed: float = 320.0
## 사라지면서 창틀 위로 더 올라가는 거리(px, #594). 제자리에서 흐려지면 창밖으로
## 넘어가는 것이 아니라 그 자리에서 지워지는 것으로 보인다.
@export var cutscene_vanish_rise: float = 26.0

## ── 도착한 뒤의 대사(#700) ──────────────────────────────────────────
## 새 층에 내려서서 **페이드가 다 걷힌 뒤** 나온다. 화자는 줄마다 다르다(빈 문자열은
## 지문). 원문(`docs/story.md` 3-5)의 마지막 — 위층에서 수위가 돌아와 빈 방을
## 확인하는 소리 — 가 여기 온다. 간발의 차였다는 확인이 없으면 위험이 실제였는지
## 알 수 없다.
##
## **이 노드가 직접 내보낼 수 없다.** 층을 넘기면 이 씬이 통째로 해제되므로
## 기다리던 코루틴도 같이 죽는다. 넘기기 직전에 `floor_manager`에 맡긴다.
@export var arrival_speakers: PackedStringArray = PackedStringArray()
@export var arrival_lines: PackedStringArray = PackedStringArray()
@export var arrival_emotions: PackedStringArray = PackedStringArray()

## 되돌릴 수 없는 하강이 시작됐다. **컷신(#468)이 붙은 뒤로는 씬이 곧바로
## 해제되지 않는다** — `interact()`가 `travel_to()` 전에 컷신을 끝까지 기다리므로
## 그동안 이 층의 `_process`가 계속 돈다. 층에서 도는 유예·연출은 이 신호를 받아
## 스스로 멈춰야 한다(#472 — 미술실 3막 유예가 컷신 도중에 다 돌아 게임 오버가 났다).
signal travel_started

## 되돌릴 수 없는 행동이라 두 번 돌지 않게 한다.
var _played: bool = false


func interact(_player: Node) -> void:
	var game_state = get_tree().get_first_node_in_group("game_state")

	if game_state != null and not required_flag.is_empty() \
			and not game_state.call("has_flag", required_flag):
		game_state.call("request_notice_sentences", flag_locked_message)
		Sfx.play(&"door_locked")
		return

	if game_state != null and not required_item_id.is_empty() \
			and not game_state.call("has_item", required_item_id):
		game_state.call("request_notice_sentences", locked_message)   # 문장마다(#841)
		Sfx.play(&"door_locked")
		return

	if target_floor < 0:
		return

	# 층 관리자는 조립 씬 루트에 있고 이 노드는 층 씬 안에 있다 — 경로를 알 수
	# 없으므로 그룹으로 찾는다(`exit_door.gd`와 같은 방식).
	var manager := get_tree().get_first_node_in_group("floor_manager")
	if manager == null or not manager.has_method("travel_to"):
		return

	var with_cutscene := not cutscene_lines.is_empty()
	if with_cutscene and _played:
		return
	_played = true

	# 여기서부터는 되돌릴 수 없다. 컷신을 기다리는 동안에도 이 층은 살아 있으므로
	# **컷신을 시작하기 전에** 알린다.
	travel_started.emit()

	if with_cutscene:
		await _play_cutscene(game_state)

	if game_state != null and not message.is_empty():
		game_state.call("request_notice_sentences", message)
	# 도착 대사는 층 관리자에 맡긴다(#700) — 이 씬은 곧 해제된다.
	if not arrival_lines.is_empty() and manager.has_method("queue_arrival_speech"):
		var lines: Array = []
		for i in arrival_lines.size():
			lines.append([
				arrival_speakers[i] if i < arrival_speakers.size() else "",
				arrival_lines[i],
				arrival_emotions[i] if i < arrival_emotions.size() else ""])
		manager.call("queue_arrival_speech", lines)
	# 계단 소리는 `travel_to()` → `_change_floor()`가 낸다(#810) — 여기서 또 내면 겹친다.
	manager.call("travel_to", target_floor, arrive_at)


## 창틀을 넘는 장면. 조작을 멈추고, 카메라를 창문에 붙이고, 이설을 창틀까지
## 걸린 뒤 창밖으로 사라지게 한다. 끝나면 부른 쪽이 층을 넘긴다.
func _play_cutscene(game_state) -> void:
	var player := get_tree().get_first_node_in_group("player") as Node2D
	var look: Vector2 = global_position if cutscene_look_at == Vector2.INF else cutscene_look_at

	# **플레이어 노드만 세운다.** `get_tree().paused`를 쓰면 아래 트윈도 같이 멈춘다
	# (`art_room_intro.gd`와 같은 이유).
	var cam: Camera2D = null
	if player != null:
		if player.has_method("begin_scripted_motion"):
			player.call("begin_scripted_motion")
		else:
			player.set("velocity", Vector2.ZERO)
			player.set_physics_process(false)
			player.set_process_unhandled_input(false)
		cam = player.get_node_or_null("Camera2D") as Camera2D

	if cam != null:
		var into := create_tween().set_parallel(true)
		into.tween_property(cam, "offset", look - player.global_position, 0.6) 			.set_trans(Tween.TRANS_SINE)
		into.tween_property(cam, "zoom", Vector2(cutscene_zoom, cutscene_zoom), 0.6) 			.set_trans(Tween.TRANS_SINE)
		await into.finished

	# 창틀 앞까지 **걸어간다**(#594). 트윈으로 위치만 옮기면 `_update_sprite()`가
	# `_physics_process` 안에서만 돌기 때문에 대기 포즈 그대로 미끄러졌다.
	# 창문이 위쪽 외벽이라 뒷모습 네 장이 돌아 등을 보이고 걸어가는 그림이 된다.
	if player != null:
		await _walk_player(player, look, cutscene_step_seconds, null)

	# 대사. 순서와 간격은 HUD 자막 대기열이 맡는다(#454).
	if game_state != null:
		for i in cutscene_lines.size():
			var emotion := cutscene_emotions[i] if i < cutscene_emotions.size() else ""
			if cutscene_speaker.is_empty():
				game_state.call("request_notice", cutscene_lines[i])
			else:
				game_state.call("request_speech", cutscene_speaker,
					cutscene_lines[i], emotion)

	# 창밖으로 사라진다. 그림은 `Visuals`(CanvasLayer 2)에 있어 부모를 흐려도
	# 안 따라오므로 그쪽을 직접 흐린다. **흐리는 동안에도 걸음이 굴러가며 창틀
	# 위로 올라간다**(#594) — 제자리에서 지워지면 넘어가는 것으로 안 읽힌다.
	var visuals := player.get_node_or_null("Visuals") as CanvasLayer if player != null else null
	var body: CanvasItem = null
	if visuals != null:
		body = visuals.get_node_or_null("Anchor") as CanvasItem
	if player != null:
		await _walk_player(player, look + Vector2(0.0, -cutscene_vanish_rise),
			cutscene_vanish_seconds, body)
	elif body != null:
		await create_tween().tween_property(body, "modulate:a", 0.0,
			cutscene_vanish_seconds).finished

	# 대사가 다 흐를 때까지 기다린 뒤 넘긴다. **고정 시간으로 잡지 않는다**(#471, #618) —
	# 줄당 2.6초로 잡았더니 자막이 빨라진 뒤(#514·#563·#569) 마지막 줄이 사라지고도
	# 6초를 빈 화면으로 기다렸다. 짧게 잡으면 반대로 대사를 자르고 페이드한다.
	var hud := get_tree().get_first_node_in_group("hud")
	if hud != null and hud.has_method("await_speech_drained"):
		await hud.call("await_speech_drained")

	# 카메라와 그림을 되돌려 둔다 — 다음 층에 그대로 들고 간다.
	if cam != null:
		cam.offset = Vector2.ZERO
		cam.zoom = Vector2(1.25, 1.25)
	if body != null:
		body.modulate.a = 1.0
	if player != null:
		if player.has_method("end_scripted_motion"):
			player.call("end_scripted_motion")
		else:
			player.set_physics_process(true)
			player.set_process_unhandled_input(true)


## 이설을 `to`까지 걸린다(#594). 트윈이 아니라 프레임마다 손으로 옮기는 이유는
## **걷기 그림을 같이 굴려야** 하기 때문이다 — `player_controller.scripted_step()`이
## 위치와 프레임을 함께 받는다. `fade`가 있으면 걷는 동안 함께 흐려진다.
##
## 가감속은 트윈의 `TRANS_SINE`(EASE_IN_OUT)과 같은 곡선이다.
func _walk_player(player: Node2D, to: Vector2, seconds: float,
		fade: CanvasItem) -> void:
	var from := player.global_position
	var facing := to - from
	if facing == Vector2.ZERO:
		# 이미 창틀에 서 있으면 방향이 안 나온다 — 창문은 위쪽 외벽이다.
		facing = Vector2.UP
	if seconds <= 0.0 or not player.has_method("scripted_step"):
		player.global_position = to
		if fade != null:
			fade.modulate.a = 0.0
		return

	var elapsed := 0.0
	while elapsed < seconds:
		await get_tree().process_frame
		# `process_frame`은 트리가 멈춰도 온다(#624) — 일시정지 중에 걸어가면 안 된다.
		if not can_process():
			continue
		elapsed = minf(elapsed + get_process_delta_time(), seconds)
		var u := elapsed / seconds
		# sine ease-in-out — 트윈이 쓰던 곡선과 같다.
		var eased := 0.5 - 0.5 * cos(PI * u)
		var spot := from.lerp(to, eased)
		player.call("scripted_step", spot, facing,
			cutscene_walk_anim_speed * get_process_delta_time())
		if fade != null:
			fade.modulate.a = 1.0 - u
