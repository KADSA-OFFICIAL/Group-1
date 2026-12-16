extends Control

## 엔딩 컷신(#139) — 기획서의 3종(#353). 현관을 열고 나오면 여기로 넘어온다.
## 장면마다 자막(caption)을 바꾸고 대사를 한 글자씩 출력한다 — 표시와 진행 방식은 프롤로그(intro.gd)와
## 같은 하단 자막(scenes/ui/subtitle_dialogue.tscn)을 쓴다.
##
## **어느 엔딩인지는 `SceneTree` 메타로 받는다.** `exit_door.gd`가 현관에서 판정해
## 넣어 준다 — `GameState`는 씬 노드라 `change_scene_to_file()` 뒤에 사라진다.
## 메타가 없으면(에디터에서 이 씬을 직접 실행) 기본 엔딩으로 떨어진다.
##
## 2026-07-28에 "방과 후" 1종으로 줄였던 것을 사용자 우선순위(2026-08-22, #297)에
## 따라 되돌렸다.

## 컷신이 끝나면 결과 화면("생존했다", #636)으로 간다 — 예전에는 곧장 타이틀이었다.
@export_file("*.tscn") var result_scene_path: String = "res://scenes/ui/ending_result.tscn"

const BG_ENTRANCE := preload("res://assets/backgrounds/ending_entrance.png")
const BG_GATE := preload("res://assets/backgrounds/ending_gate.png")
const BG_HOME := preload("res://assets/backgrounds/ending_home.png")
const BG_POLICE := preload("res://assets/backgrounds/ending_police.png")
const BG_HALLWAY := preload("res://assets/backgrounds/ending_hallway.png")
const BG_CLASSROOM := preload("res://assets/backgrounds/ending_classroom.png")

# 장면: caption과 lines([화자, 대사] 또는 [화자, 대사, 감정]). 화자가 빈 문자열이면 지문·독백으로
# 표시된다. 순서대로 재생하고 마지막에 타이틀로 돌아간다.
# background(선택, #642): 그 장면 동안 화면을 채우는 그림 — 프롤로그(intro.gd, #430)와 같은 규약이다.
# **이 키가 있으면 caption은 화면에 뜨지 않는다**(그림이 장소를 말하므로 글자는 같은 말을 두 번
# 하는 것이다). 키가 없는 장면(집·경찰서·복도·교실)은 지금처럼 검은 화면 + 캡션이다.
#
# 기본 "방과 후" — 단서를 거의 안 봤거나, 보고도 그냥 나왔을 때.
# 이설은 이번에도 아무에게도 말하지 않는다. 작년, 시우 때처럼(스토리 v2 — 이설은 방관자다).
const BASIC_SCENES: Array = [
	{
		# 엔딩은 운동장을 지나 **정문**에서 시작한다(#356) — 그림도 정문 쪽에서
		# 돌아본 현관이다. 예전 첫 줄 "현관문이 열렸다"는 이미 지나온 장면이었다(#765).
		"caption": "— 정문 —",
		"background": BG_ENTRANCE,
		"lines": [
			["", "정문을 지나자 밤공기가 차갑게 목덜미를 스쳤다."],
			["", "이설은 뒤를 돌아보지 않았다."],
			["", "등 뒤의 학교는 아무 일도 없었다는 듯 조용했다."],
		],
	},
	{
		"caption": "— 다음 날 아침, 집 —",
		"background": BG_HOME,
		"lines": [
			["", "TV가 켜져 있다."],
			# 스토리 v2: 조민혁은 어제 방과 후 사라졌다 — 앞의 둘과 달리 아침에야 신고가
			# 들어가 경찰이 온다. 예전 "여섯 번째 실종 신고… 자택에서 발견"(=이설)은
			# 늦게 귀가한 것치고 너무 무거웠다.
			["TV 아나운서", "불암고 2학년 학생이 어제 하교 후 연락이 끊겨, 경찰이 오늘 아침 학교를 수색하고 있습니다."],
			["엄마", "어제 왜 그렇게 늦었어?"],
			["이설", "…그냥 좀 늦었어."],
			["", "이설은 밥그릇만 내려다봤다."],
		],
	},
	{
		"caption": "— 등굣길, 정문 —",
		"background": BG_GATE,
		"lines": [
			["", "정문 앞에서 수위 아저씨가 낙엽을 쓸고 있었다. 경찰차 옆에서."],
			["수위", "어, 잘 가."],
			["", "이설은 고개를 숙이고 지나쳤다."],
			["", "이번에도 아무 말도 하지 않았다. 시우 때처럼."],
			["", "— 엔딩: 방과 후 —"],
		],
	},
]

# 신고 "어른들의 일" — 교장 편지·수위 공책·대응 매뉴얼 중 하나라도 보고,
# 현관에서 "신고한다"를 고른 경우. 어른들이 덮은 일을 아이가 꺼낸다.
# 후련한 결말이 아니다 — 절차는 굴러가는데 그게 누구를 위한 절차인지는 끝내 흐리다.
const REPORT_SCENES: Array = [
	{
		"caption": "— 정문 —",
		"background": BG_ENTRANCE,
		"lines": [
			["", "정문 앞에서 이설은 걸음을 멈췄다."],
			# 이설은 단서를 챙기지 않고 찍기만 했다 — 경찰도 "찍은 거"라고 묻는다(#765).
			["", "휴대폰 사진첩에 찍어 둔 것들이 손안에서 무거웠다."],
			["이설", "…내가 말 안 하면, 그냥 아무 일도 없던 걸로 끝나잖아."],
			["이설", "(작년에도 그랬어.)"],
			["", "통화 버튼 위에서 엄지가 잠깐 멈췄다. 화면 빛이 손을 하얗게 만들었다."],
		],
	},
	{
		"caption": "— 경찰서, 새벽 —",
		"background": BG_POLICE,
		"lines": [
			["", "형광등이 지나치게 밝았다."],
			["경찰", "학생, 이거 전부 학교 안에서 찍은 거 맞아요?"],
			["이설", "네."],
			["경찰", "…작년 사건이랑 같이 봐야겠는데."],
			["", "옆자리에서 누군가 수화기를 들었다. 교육청, 이라는 말이 들렸다."],
			["", "이설은 그 말이 어디까지 갈지 짐작할 수 없었다."],
		],
	},
	{
		"caption": "— 사흘 뒤, 교문 앞 —",
		"background": BG_GATE,
		"lines": [
			["", "교문에 카메라가 늘어섰다. 학교 이름이 자막으로 지나갔다."],
			["TV 아나운서", "불암고등학교 실종 사건과 관련해 학교 측의 은폐 정황이—"],
			["", "정문 앞은 비어 있었다. 낙엽을 쓰는 사람은 없었다."],
			["", "누군가 물었다. 진작 말하지 그랬냐고."],
			["이설", "…어디다 말해야 할지 몰랐어요."],
			["", "그 말은 기사에 실리지 않았다."],
			["", "— 엔딩: 어른들의 일 —"],
		],
	},
]

# 히든 "쉬는 시간" — 실종 학생 셋을 전부 찾고 시우가 어떤 아이였는지까지 본 경우.
# 가해자로 지목된 아이들도 누군가에게는 맞고 있었다는 것을 알게 된 플레이어에게만 온다.
# 심판도 폭로도 아니고, 그냥 한 사람의 이름을 불러 주는 결말이다.
const HIDDEN_SCENES: Array = [
	{
		"caption": "— 정문 —",
		"background": BG_ENTRANCE,
		"lines": [
			["", "정문 앞에서, 이설은 뒤를 돌아봤다."],
			["", "열린 현관문 안쪽에 불빛 하나가 서 있었다. 손전등. 움직이지 않았다."],
			["", "이설은 현관 계단을 다시 올라갔다."],
			# "…박시우."는 수위를 딸 이름으로 부르는 것으로 읽혔다(스토리 v2 구멍 4).
			["이설", "…시우 아버지시죠."],
			["", "불빛이 흔들렸다."],
			["이설", "시우가 그린 그림 봤어요. 상담 기록도요."],
			["이설", "쉬는 시간에 혼자 있는 게 제일 무서웠다고 적혀 있었어요."],
			["수위", "……"],
			["이설", "저 시우랑 같은 반이었어요. 다 봤어요. 아무 말도 안 했어요."],
			["수위", "(낮게) 알아. 그래서 니 사진도 거기 있는 거다."],
			["이설", "없어진 애들 셋 흔적도 봤어요. 나연이는 시우를 알지도 못했어요."],
			["수위", "(낮게) 그만해."],
			["이설", "아저씨가 제일 잘 알잖아요. 아무도 안 물어봐 주는 게 어떤 건지."],
		],
	},
	{
		"caption": "— 복도 —",
		"background": BG_HALLWAY,
		"lines": [
			["", "손전등이 바닥으로 내려갔다. 빛이 타일 위에 동그랗게 고였다."],
			["수위", "…시우가 그 말을 나한테는 안 했어."],
			["수위", "학교에서도 안 했고. 집에서도 안 했고."],
			# 32년은 근무 연수다. 시우가 죽은 것은 작년이고 '심판'은 올봄부터다(스토리 v2).
			["수위", "그래서 내가 대신 물어보고 다녔어. 일 년 동안."],
			["이설", "그건 물어본 게 아니잖아요."],
			["", "긴 침묵이 복도를 채웠다."],
			["이설", "저한테 물어보세요. 왜 아무 말도 안 했는지. 그럼 대답할게요."],
			["수위", "…그래."],
			["", "열쇠 꾸러미가 바닥에 놓이는 소리가 났다."],
			# 히든 엔딩이 사건까지 닫는다(스토리 v2 구멍 3) — 가장 많이 안 플레이어가
			# 가장 덜 행동하는 결말이었다.
			["수위", "…전화해라. 이번엔 니가 말해."],
			["", "이설은 휴대폰을 꺼냈다. 손이 떨렸지만, 번호는 세 자리뿐이었다."],
		],
	},
	{
		"caption": "— 며칠 뒤, 쉬는 시간 —",
		"background": BG_CLASSROOM,
		"lines": [
			["", "종이 울렸다. 복도가 시끄러워졌다."],
			["", "이설은 교실 뒤쪽, 늘 비어 있던 자리를 봤다."],
			["", "거기 앉은 아이에게 다가가 물었다. 별것 아닌 걸."],
			["이설", "…같이 갈래?"],
			["", "아이가 고개를 들었다. 대답까지는 오래 걸렸다."],
			["", "그래도 이설은 기다렸다."],
			["", "— 엔딩: 쉬는 시간 —"],
		],
	},
]

## 메타 값 -> 장면 묶음. `game_state.gd`의 ENDING_* 상수와 같은 문자열이다.
const ENDINGS: Dictionary = {
	&"after_school": BASIC_SCENES,
	&"adults_work": REPORT_SCENES,
	&"break_time": HIDDEN_SCENES,
}
## 메타가 없을 때 떨어질 곳(에디터에서 이 씬만 실행할 때).
const DEFAULT_KIND := &"after_school"
## 엔딩마다 한 곡(#676, `tools/gen_music.py`). 결과 화면(#636)은 테마를 다시 부르지
## 않으므로 같은 곡이 끊기지 않고 이어진다 — 타이틀로 가면 `main_menu`가 타이틀
## 테마로 크로스페이드하고, 처음부터 다시하면 본편 `start_music()`이 걷어 간다.
const THEMES: Dictionary = {
	&"after_school": &"ending_after_school",
	&"adults_work": &"ending_adults_work",
	&"break_time": &"ending_break_time",
}

const SCENE_FADE_SECONDS := 0.6
const SCENE_FADE_IN_SECONDS := 1.4

@onready var scene_background: TextureRect = $SceneBackground
@onready var scene_caption: Label = $SceneCaption
@onready var dialogue: SubtitleDialogue = $Dialogue
@onready var fade_rect: ColorRect = $FadeRect
@onready var skip_button: Button = $SkipButton

## 이번 판에 재생할 장면 묶음. _ready에서 메타를 보고 고른다.
var scenes: Array = BASIC_SCENES
## 결과 화면에 넘길 엔딩 종류와 [알아낸 수, 전체 수](#636).
var kind: StringName = DEFAULT_KIND
var score: Array = []
var scene_index: int = 0
var line_index: int = -1
var transitioning: bool = false
var finished: bool = false
## 시작 페이드·장면 전환에 쓰는 트윈(#809). 건너뛰기가 도중에 끼어들 때 죽여야
## 페이드가 서로 싸우지 않는다(intro.gd와 같다).
var scene_tween: Tween = null


func _ready() -> void:
	if get_tree().has_meta("ending_kind"):
		kind = StringName(get_tree().get_meta("ending_kind"))
		get_tree().remove_meta("ending_kind")   # 타이틀로 돌아간 뒤 남지 않게
	scenes = ENDINGS.get(kind, BASIC_SCENES)
	Sfx.play_theme(THEMES.get(kind, THEMES[DEFAULT_KIND]))
	_take_score()

	fade_rect.color.a = 1.0
	# 장소 문구 글꼴은 씬에서 연성으로 준다(#639).
	# 건너뛰기(#639) — 프롤로그와 같은 규약: 포커스를 안 받고 키보드는 Esc.
	skip_button.pressed.connect(_on_skip_pressed)
	_apply_scene()

	# 시작 페이드가 끝날 때까지 입력을 막는다(#809) — 안 막으면 그 사이 E가 0번 줄을
	# 띄우고, 이어서 콜백의 _next_line()이 그것을 1번 줄로 덮어 첫 대사가 사라진다.
	transitioning = true
	scene_tween = create_tween()
	scene_tween.tween_property(fade_rect, "color:a", 0.0, SCENE_FADE_SECONDS)
	scene_tween.tween_callback(func() -> void:
		transitioning = false
		_next_line())


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("ui_cancel"):
		_on_skip_pressed()
		get_viewport().set_input_as_handled()
		return
	if transitioning or finished:
		return
	if not (event.is_action_pressed("interact") or event.is_action_pressed("ui_accept")):
		return

	# 타이핑 중이면 먼저 남은 글자를 즉시 전부 표시하고, 아니면 다음 줄로
	if not dialogue.skip_typing():
		_next_line()

	get_viewport().set_input_as_handled()


## "알아낸 것 N / M"을 받아 둔다(#353) — 결과 화면(#636)이 보여 준다.
##
## 엔딩이 셋뿐이라 그 사이가 안 보인다 — 열 개를 본 플레이어와 두 개를 본
## 플레이어가 같은 "방과 후"를 받으면 단서를 읽은 값이 어디에도 안 남는다.
## 예전에는 컷신 마지막 자막 줄로 붙였는데, 결과 화면이 생기면서 그리로 옮겼다
## (두 군데 나오면 중복이다).
func _take_score() -> void:
	if not get_tree().has_meta("clue_score"):
		return
	score = get_tree().get_meta("clue_score")
	get_tree().remove_meta("clue_score")


## 장면이 바뀔 때 캡션·배경·자막을 한꺼번에 갈아 끼운다(#642).
## `_next_scene()`이 FadeRect를 1.0까지 올린 **뒤에** 부르므로 교체 순간은 화면에 보이지
## 않는다 — 그 순서를 바꾸면 배경이 눈앞에서 튀어 바뀐다.
func _apply_scene() -> void:
	var scene: Dictionary = scenes[scene_index]
	var background: Texture2D = scene.get("background", null)
	scene_background.texture = background
	scene_caption.text = scene["caption"]
	# 배경이 있으면 캡션을 감춘다 — 그림이 이미 장소를 말하고 있다(프롤로그와 같다).
	scene_caption.visible = background == null
	dialogue.clear()


func _next_line() -> void:
	line_index += 1
	var lines: Array = scenes[scene_index]["lines"]

	if line_index >= lines.size():
		_next_scene()
		return

	var line: Array = lines[line_index]
	var emotion: String = line[2] if line.size() > 2 else ""
	dialogue.show_line(line[0], line[1], emotion)


func _next_scene() -> void:
	if scene_index + 1 >= scenes.size():
		_finish()
		return

	transitioning = true

	var tween := create_tween()
	scene_tween = tween
	tween.tween_property(fade_rect, "color:a", 1.0, SCENE_FADE_SECONDS)
	tween.tween_callback(func() -> void:
		scene_index += 1
		line_index = -1
		_apply_scene())
	tween.tween_property(fade_rect, "color:a", 0.0, SCENE_FADE_IN_SECONDS)
	tween.tween_callback(func() -> void:
		transitioning = false
		_next_line())


## 남은 장면을 건너뛰고 결과 화면으로 간다(#639). 엔딩 종류·점수는 `_finish()`가
## 그대로 넘기므로 끝까지 본 것과 결과 화면이 같다.
func _on_skip_pressed() -> void:
	if finished:
		return
	Sfx.play(&"ui_click")
	skip_button.disabled = true
	_finish()


func _finish() -> void:
	if finished:
		return
	finished = true
	# 시작 페이드·장면 전환 도중에 건너뛰면 그 트윈이 계속 돌아 페이드를 도로 걷어낸다(#809).
	if scene_tween != null and scene_tween.is_valid():
		scene_tween.kill()

	var tween := create_tween()
	tween.tween_property(fade_rect, "color:a", 1.0, SCENE_FADE_SECONDS)
	tween.tween_callback(func() -> void:
		EndingResultScreen.pending_kind = kind
		EndingResultScreen.pending_score = score
		get_tree().change_scene_to_file(result_scene_path))
