extends Control

## 게임 시작 전 프롤로그 컷신 (street → back_gate). 뒷문을 열면 곧바로 본편(@game)이다.
##
## **미술실 장면은 자막이 아니라 조작 구간이다**(#405). 예전에는 art_room →
## cabinet → next_room 세 장면이 자막으로 흘러갔다 — 수위가 문 밖에서 말하고,
## 캐비넷에 숨고, 학생증을 발견하고, 창문으로 내려가는 것을 **읽기만** 했다.
## 게임에서 가장 무서워야 할 순간이 읽는 글이었다. 지금은 4층 미술실에서
## 조작이 시작되고 그 전부를 플레이어가 직접 한다.
## 대사는 하단 자막(scenes/ui/subtitle_dialogue.tscn)에 한 글자씩 출력, E/Enter로 진행.
## 장면 배경은 노드의 선택적 background 키다(#430) — 없는 장면은 검은 화면 그대로다.
## 장면 노드는 choice(분기)도 지원한다 — 신고 선택지 등 후속 이슈에서 사용.

@export_file("*.tscn") var game_scene_path: String = "res://scenes/main/main.tscn"
@export_file("*.tscn") var title_scene_path: String = "res://scenes/ui/main_menu.tscn"

# 장면 노드: caption, lines([화자, 대사] 또는 [화자, 대사, 감정]), 그리고 next(다음 장면 키) 또는
# choice({prompt, options: [[라벨, 다음 키]]}). 특수 키: @game(게임 시작), @title(타이틀 복귀)
# background(선택): 그 장면 동안 화면을 채우는 그림. **이 키가 있으면 caption은 화면에
# 뜨지 않는다** — 그림이 장소를 말하므로 글자는 같은 말을 두 번 하는 것이 된다.
# 화자가 빈 문자열이면 지문·독백으로 표시된다. 감정 태그는 subtitle_dialogue.gd의 EMOTIONS 참고.
const SCRIPT_NODES: Dictionary = {
	"street": {
		"caption": "— 밤 10시 20분, 학원에서 집으로 —",
		"background": preload("res://assets/backgrounds/intro_street.png"),
		"lines": [
			["", "가방이 가볍다. 이설은 걸음을 멈췄다."],
			["이설", "…국어책."],
			["이설", "아, 미술실에 두고 왔네. 내일 수행평가인데."],
			["이설", "(미술실… 요즘 잘 안 가는 데.)"],
			["", "학교까지는 10분. 뒷문은 늦게까지 열려 있다고 들었다."],
			["이설", "책만 챙겨서 바로 나오면 되지."],
		],
		"next": "back_gate",
	},
	"back_gate": {
		"caption": "— 학교 뒷문 —",
		"background": preload("res://assets/backgrounds/intro_back_gate.png"),
		"lines": [
			["", "뒷문을 밀어 본다. 끼익 — 열렸다."],
			["이설", "역시 안 잠겨 있네."],
			["", "복도 전등은 모두 꺼져 있다. 이설은 핸드폰 손전등을 켰다."],
			["", "빛이 닿는 곳만 세상이고, 그 밖은 아무것도 없다."],
			["이설", "미술실만 금방 갔다 오자."],
		],
		"next": "@game",
	},
}
const START_NODE := "street"
const SCENE_FADE_SECONDS := 0.5
const SCENE_FADE_IN_SECONDS := 1.7  # 장면 전환 시 새 장면이 드러나는 페이드인
const CHOICE_FADE_SECONDS := 0.4    # 선택창 등장 페이드인

@onready var scene_background: TextureRect = $SceneBackground
@onready var scene_caption: Label = $SceneCaption
@onready var dialogue: SubtitleDialogue = $Dialogue
@onready var fade_rect: ColorRect = $FadeRect
@onready var choice_panel: PanelContainer = $ChoicePanel
@onready var choice_box: VBoxContainer = $ChoicePanel/Margin/ChoiceBox
@onready var choice_prompt: Label = $ChoicePanel/Margin/ChoiceBox/ChoicePrompt
@onready var skip_button: Button = $SkipButton

var current_node: String = START_NODE
var line_index: int = -1
var transitioning: bool = false
var finished: bool = false
var choosing: bool = false
## 장면 전환·시작 페이드에 쓰는 트윈. 건너뛰기가 도중에 끼어들 때 죽여야
## 페이드가 서로 싸우지 않는다.
var scene_tween: Tween = null


func _ready() -> void:
	fade_rect.color.a = 1.0
	choice_panel.visible = false
	# 장소 문구 글꼴은 씬에서 연성으로 준다(#639) — 예전에는 자막과 같은 Noto Sans KR이었다.
	_apply_scene()
	# 타이틀 테마에서 크로스페이드(#606). 두 장면 내내 한 곡이다 — 장면마다
	# 바꾸면 페이드 0.5초 사이에 음악이 끊겨 장면 전환보다 그게 더 들린다.
	Sfx.play_theme(&"prologue")

	# 건너뛰기(#231). 처음에는 테스트용이라 릴리스 빌드에서 숨겼는데 #639에서 늘 보이게
	# 했다 — 두 번째 플레이부터 프롤로그를 다시 볼 이유가 없다.
	# focus_mode는 씬에서 FOCUS_NONE이다. 포커스를 받으면 대사를 넘기려고
	# 누른 Enter/Space가 버튼을 눌러 프롤로그가 통째로 날아간다. 그래서 키보드는 Esc다.
	skip_button.pressed.connect(_on_skip_pressed)

	# 시작 페이드가 끝날 때까지 입력을 막는다(#809) — 안 막으면 그 사이 E가 0번 줄을
	# 띄우고, 이어서 콜백의 _next_line()이 그것을 1번 줄로 덮어 첫 대사가 사라진다.
	transitioning = true
	scene_tween = create_tween()
	scene_tween.tween_property(fade_rect, "color:a", 0.0, SCENE_FADE_SECONDS)
	scene_tween.tween_callback(func() -> void:
		transitioning = false
		_next_line())


func _unhandled_input(event: InputEvent) -> void:
	# Esc는 건너뛰기(#639) — 버튼이 포커스를 안 받으므로 키보드로 누를 길이 이것뿐이다.
	if event.is_action_pressed("ui_cancel"):
		_on_skip_pressed()
		get_viewport().set_input_as_handled()
		return
	if transitioning or finished or choosing:
		return
	if not (event.is_action_pressed("interact") or event.is_action_pressed("ui_accept")):
		return

	# 타이핑 중이면 먼저 남은 글자를 즉시 전부 표시하고, 아니면 다음 줄로
	if not dialogue.skip_typing():
		_next_line()

	get_viewport().set_input_as_handled()


## 장면이 바뀔 때 캡션·배경·자막을 한꺼번에 갈아 끼운다.
## _go_to()가 FadeRect를 1.0까지 올린 **뒤에** 부르므로 교체 순간은 화면에 보이지
## 않는다 — 그 순서를 바꾸면 배경이 눈앞에서 튀어 바뀐다.
func _apply_scene() -> void:
	var node: Dictionary = SCRIPT_NODES[current_node]
	var background: Texture2D = node.get("background", null)
	scene_background.texture = background
	# **배경이 있으면 캡션을 감춘다.** 그림이 이미 "밤의 학교 앞"이라고 말하고
	# 있는데 그 위에 "— 학교 뒷문 —"을 얹으면 같은 말을 두 번 하는 것이고,
	# 글자가 그림을 가린다. 캡션은 그림이 없는 장면(street)의 장소 표시다.
	scene_caption.text = node["caption"]
	scene_caption.visible = background == null
	dialogue.clear()


func _next_line() -> void:
	line_index += 1
	var node: Dictionary = SCRIPT_NODES[current_node]
	var lines: Array = node["lines"]

	if line_index >= lines.size():
		_end_of_node(node)
		return

	var line: Array = lines[line_index]
	var emotion: String = line[2] if line.size() > 2 else ""
	dialogue.show_line(line[0], line[1], emotion)


func _end_of_node(node: Dictionary) -> void:
	if node.has("choice"):
		_show_choice(node["choice"])
	else:
		_go_to(node["next"])


func _show_choice(choice: Dictionary) -> void:
	choosing = true
	choice_prompt.text = choice["prompt"]

	# 이전 선택 버튼 정리 후 새로 생성
	for child in choice_box.get_children():
		if child is Button:
			child.queue_free()

	var first_button: Button = null
	for option in choice["options"]:
		var button := Button.new()
		button.text = option[0]
		button.custom_minimum_size = Vector2(420, 44)
		button.pressed.connect(_on_choice_selected.bind(option[1]))
		choice_box.add_child(button)
		if first_button == null:
			first_button = button

	choice_panel.modulate.a = 0.0
	choice_panel.visible = true
	var tween := create_tween()
	tween.tween_property(choice_panel, "modulate:a", 1.0, CHOICE_FADE_SECONDS)

	if first_button != null:
		first_button.grab_focus()


func _on_choice_selected(target: String) -> void:
	choice_panel.visible = false
	choosing = false
	_go_to(target)


func _go_to(target: String) -> void:
	if target == "@game":
		_finish(game_scene_path)
		return
	if target == "@title":
		_finish(title_scene_path)
		return

	transitioning = true
	# start_delay: 새 장면이 드러난 뒤 첫 대사까지 두는 시간차
	var start_delay: float = SCRIPT_NODES[target].get("start_delay", 0.0)

	var tween := create_tween()
	scene_tween = tween
	tween.tween_property(fade_rect, "color:a", 1.0, SCENE_FADE_SECONDS)
	tween.tween_callback(func() -> void:
		current_node = target
		line_index = -1
		_apply_scene())
	tween.tween_property(fade_rect, "color:a", 0.0, SCENE_FADE_IN_SECONDS)
	if start_delay > 0.0:
		tween.tween_interval(start_delay)
	tween.tween_callback(func() -> void:
		transitioning = false
		_next_line())


func _finish(scene_path: String) -> void:
	if finished:
		return
	finished = true
	# 본편으로 가면 앰비언트가 이어받는다(floor_manager → start_music). 페이드를
	# 화면 페이드와 함께 시작해야 검은 화면 뒤에서 음악만 뚝 끊기지 않는다.
	if scene_path == game_scene_path:
		Sfx.stop_theme()
	# 장면 전환 도중에 건너뛰면 그 트윈이 계속 돌아 페이드를 도로 걷어낸다.
	if scene_tween != null and scene_tween.is_valid():
		scene_tween.kill()

	var tween := create_tween()
	tween.tween_property(fade_rect, "color:a", 1.0, SCENE_FADE_SECONDS)
	tween.tween_callback(func() -> void:
		get_tree().change_scene_to_file(scene_path))


## 프롤로그를 통째로 건너뛰고 본편으로 간다(#231).
## 마지막 장면의 @game과 같은 경로라 시작 지점·상태가 동일하다.
func _on_skip_pressed() -> void:
	if finished:
		return
	Sfx.play(&"ui_click")
	skip_button.disabled = true
	_finish(game_scene_path)
