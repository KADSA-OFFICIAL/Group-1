extends Control

## 타이틀 오른쪽 아래 업데이트 팝업(#883). `Updater`(#880)가 새 버전을 찾으면 뜬다.
##
##   받는 중   — "새 버전을 받고 있어요 42%"          [나중에]
##   준비됨    — "업데이트를 권장해요 / 껐다 켜면 적용"  [게임 끄기] [나중에]
##   새 zip    — "itch.io에서 새로 받아 주세요"        [받으러 가기] [나중에]
##
## **포커스를 빼앗지 않는다.** 타이틀은 시작 버튼에 포커스가 있고 Enter가 게임 시작이다 —
## 팝업이 포커스를 가져가면 시작하려던 Enter가 게임을 다시 켠다. 마우스로 누르거나
## 방향키로 옮겨 와서 누른다.
##
## 루트는 화면 전체 Control이지만 `mouse_filter = IGNORE`라 아래 타이틀 클릭을 막지 않는다.
## 타이틀(`main_menu.tscn`)에서 설정·크레딧 창보다 **앞에** 선언해 그 창들이 열리면 덮인다.

const SLIDE_PX := 18.0
const SHOW_SECONDS := 0.35

@onready var panel: PanelContainer = $Panel
@onready var heading: Label = %Heading
@onready var versions: Label = %Versions
@onready var body: Label = %Body
@onready var notes_label: Label = %Notes
@onready var primary: Button = %PrimaryButton
@onready var later: Button = %LaterButton

var _shown := false
## 패널은 아래 끝을 고정하고 위로 자란다(`grow_vertical = BEGIN`) — 상태마다 줄 수가 달라도
## 크레딧 버튼 위 같은 자리에 붙는다. 나타날 때는 아래 끝을 살짝 올린다.
var _rest_bottom := 0.0
var _tween: Tween


func _ready() -> void:
	_rest_bottom = panel.offset_bottom
	panel.visible = false
	primary.pressed.connect(_on_primary)
	later.pressed.connect(_on_later)
	Updater.changed.connect(_refresh)
	_refresh()


## 팝업이 떠 있는지(스모크가 본다). 나타나는 트윈 중에도 참이다.
func is_shown() -> bool:
	return _shown


func buttons() -> Array[Button]:
	return [primary, later]


func _refresh() -> void:
	var want: bool = Updater.wants_popup()
	if want:
		_fill()
	if want != _shown:
		_shown = want
		_animate(want)


func _fill() -> void:
	var target := str(Updater.target_version)
	versions.text = "v%s → v%s" % [Updater.version, target]
	notes_label.text = str(Updater.notes)
	notes_label.visible = notes_label.text != ""
	match int(Updater.state):
		Updater.State.DOWNLOADING:
			heading.text = "새 버전이 나왔어요"
			body.text = "받고 있어요 %d%%" % int(round(float(Updater.progress) * 100.0))
			primary.visible = false
		Updater.State.READY:
			heading.text = "업데이트를 권장해요"
			body.text = "새 버전을 받아 뒀어요.\n게임을 껐다 켜면 적용돼요."
			primary.text = "게임 끄기"
			primary.visible = true
		Updater.State.NEED_FULL:
			heading.text = "새 버전이 나왔어요"
			body.text = "이 버전은 자동으로 못 바꿔요.\nitch.io에서 새로 받아 주세요."
			primary.text = "받으러 가기"
			# 안내할 주소가 없으면 버튼을 안 낸다 — 누를 곳이 없는 버튼보다 문구가 낫다.
			primary.visible = str(Updater.page_url) != ""


func _animate(appear: bool) -> void:
	if _tween != null:
		_tween.kill()
	_tween = create_tween().set_parallel(true).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
	if appear:
		panel.visible = true
		panel.modulate.a = 0.0
		panel.offset_bottom = _rest_bottom + SLIDE_PX
		_tween.tween_property(panel, "modulate:a", 1.0, SHOW_SECONDS)
		_tween.tween_property(panel, "offset_bottom", _rest_bottom, SHOW_SECONDS)
	else:
		# 닫는 동안 버튼이 눌리면 안 된다 — 곧바로 포커스·입력을 끊는다.
		for b in buttons():
			b.release_focus()
		_tween.tween_property(panel, "modulate:a", 0.0, SHOW_SECONDS * 0.6)
		_tween.chain().tween_callback(func() -> void: panel.visible = false)


func _on_primary() -> void:
	Sfx.play(&"ui_click")
	match int(Updater.state):
		Updater.State.READY:
			primary.disabled = true
			later.disabled = true
			Updater.quit_to_apply()
		Updater.State.NEED_FULL:
			if str(Updater.page_url) != "":
				OS.shell_open(str(Updater.page_url))


func _on_later() -> void:
	Sfx.play(&"ui_click")
	Updater.dismiss_popup()
