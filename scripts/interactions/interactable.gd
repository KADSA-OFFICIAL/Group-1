extends Area2D

## 조사 오브젝트. E로 message를 띄우고, 필요하면 아이템·플래그를 준다.
## 플래그는 조사 기록용 — 층 씬이 재로드돼도 무엇을 봤는지 남는다.

signal interacted(player: Node)

@export_multiline var message: String = ""
@export var grants_item_id: String = ""
@export var grants_flag: String = ""
@export var required_item_id: String = ""
@export_multiline var locked_message: String = "아직 열 수 없다."
@export var prompt_text: String = "조사"
## 겹쳤을 때 누가 이기는가(#301). 단서는 기본값 그대로 두고, 분위기용 조사
## 대상은 씬에서 낮춰 준다 — 안 그러면 책상이 단서를 가로챈다.
@export var interact_priority: int = 15
## 한 번 가져가면 없어지는가. 켜면 `grants_flag`를 가져간 기록으로 쓴다 — 층 씬이
## 다시 로드돼도 되살아나지 않는다. 잉크통이 그렇다: 던져서 인벤토리에서 빠진 뒤
## 다시 E를 누르면 또 생겼다(무한 획득).
@export var take_once: bool = false

## 한 번이라도 조사했는가. 상호작용 표시(#301)가 읽은 것을 흐리게 하는 데 쓴다.
var investigated: bool = false


func _ready() -> void:
	if not take_once or grants_flag.is_empty():
		return
	var game_state = get_tree().get_first_node_in_group("game_state")
	if game_state != null and game_state.call("has_flag", grants_flag):
		queue_free()   # 이미 가져갔다


func interact(player: Node) -> void:
	var game_state = get_tree().get_first_node_in_group("game_state")

	if game_state != null and not required_item_id.is_empty() and not game_state.call("has_item", required_item_id):
		game_state.call("request_notice_sentences", locked_message)
		Sfx.play(&"door_locked")
		return

	if game_state != null and not grants_item_id.is_empty():
		if not game_state.call("add_item", grants_item_id):
			game_state.call("request_notice", "가방이 가득 차서 가져갈 수 없다.")
			Sfx.play(&"door_locked")
			return

	if game_state != null:
		game_state.call("set_flag", grants_flag)
		# 문장마다 따로 띄운다(#841) — 긴 단서가 서너 줄로 한꺼번에 뜨면 읽기 어렵다.
		game_state.call("request_notice_sentences", message)

	# 아이템을 준 조사는 획득음, 읽기만 하는 조사는 조사음.
	Sfx.play(&"pickup" if not grants_item_id.is_empty() else &"investigate")

	investigated = true
	interacted.emit(player)
	if take_once and not grants_item_id.is_empty():
		queue_free()
