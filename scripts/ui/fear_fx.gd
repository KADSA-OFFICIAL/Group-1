extends CanvasLayer
## 공포 연출 — 심장 박동과 화면 필터(비네팅·필름 그레인).
##
## **공포 정도(`fear`, 0~1)** 하나를 수위와의 거리·추격 여부로 잡고, 그 값으로
## 심장 박동 간격·음량과 비네팅 세기를 같이 움직인다. 수위가 다가올수록 화면
## 가장자리가 조여들고 심장이 빨라진다 — 소리(위치 없는 2D 소리)라 방향은 안 알려
## 주고 **얼마나 가까운지**만 알려 준다. 방향은 접근 화살표·손전등 빛줄기의 몫이다.
##
## 그레인은 공포 정도와 무관하게 늘 조금 깔린다(필름 질감). 설정에서 끌 수 있게
## 하려면 `filters_enabled`를 바꾼다.

## 이 거리 안이면 공포가 오르기 시작한다. 접근 화살표(`ALERT_RANGE` 480)보다 조금
## 멀다 — 화살표보다 심장이 먼저 안다.
const FEAR_RANGE := 620.0
## 이 안이면 최대.
const FEAR_CLOSE := 200.0
## 공포가 따라붙는 속도(초당). 튀지 않게 한다 — 수위가 벽 너머로 사라져도 천천히 가라앉는다.
const FEAR_RISE := 1.6
const FEAR_FALL := 0.45
## 이보다 낮으면 심장 소리를 안 낸다.
const BEAT_THRESHOLD := 0.12
## 박동 간격(초): 공포가 낮을 때 → 최대일 때. 1.0초 = 분당 60, 0.36초 = 분당 167.
const BEAT_SLOW := 1.0
const BEAT_FAST := 0.36
## 음량(dB): 낮을 때 → 최대일 때.
const BEAT_QUIET := -26.0
const BEAT_LOUD := -7.0
## 비네팅 세기: 평소 → 최대.
const VIGNETTE_BASE := 0.30
const VIGNETTE_PEAK := 0.85
## 비네팅이 시작되는 반지름(화면 높이 기준): 평소 → 최대. 공포가 오르면 안쪽으로 조여든다.
const VIGNETTE_INNER_CALM := 0.48
const VIGNETTE_INNER_FEAR := 0.20
## 추격 중이면 거리와 상관없이 이만큼은 된다.
const CHASE_FEAR := 0.85

@export var filters_enabled: bool = true

var fear: float = 0.0
var _beat_timer: float = 0.0
var _player: Node2D = null
var _janitor: Node2D = null

@onready var vignette: ColorRect = $Vignette
@onready var grain: ColorRect = $Grain
@onready var beat: AudioStreamPlayer = $Heartbeat


func _ready() -> void:
	_apply_filters()


func _process(delta: float) -> void:
	var want := _measure()
	var rate := FEAR_RISE if want > fear else FEAR_FALL
	fear = move_toward(fear, want, rate * delta)
	_apply_filters()
	_tick_heartbeat(delta)


## 지금 공포가 얼마여야 하는가. 수위가 이 층에 없으면 0.
func _measure() -> float:
	if _player == null or not is_instance_valid(_player):
		_player = get_tree().get_first_node_in_group("player")
	if _janitor == null or not is_instance_valid(_janitor):
		_janitor = get_tree().get_first_node_in_group("janitor")
	if _player == null or _janitor == null:
		return 0.0
	if not _janitor.is_physics_processing() or not _janitor.visible:
		return 0.0
	if _janitor.get("my_floor") != _janitor.get("player_floor"):
		return 0.0
	var d := _player.global_position.distance_to(_janitor.global_position)
	var near := clampf((FEAR_RANGE - d) / (FEAR_RANGE - FEAR_CLOSE), 0.0, 1.0)
	if float(_janitor.get("chase_hold")) > 0.0:
		near = maxf(near, CHASE_FEAR)
	return near


func _apply_filters() -> void:
	if vignette == null or grain == null:
		return
	vignette.visible = filters_enabled
	grain.visible = filters_enabled
	var mat := vignette.material as ShaderMaterial
	if mat != null:
		mat.set_shader_parameter("strength", lerpf(VIGNETTE_BASE, VIGNETTE_PEAK, fear))
		mat.set_shader_parameter("inner", lerpf(VIGNETTE_INNER_CALM, VIGNETTE_INNER_FEAR, fear))


## 한 번씩 울린다. 고정 루프가 아니라 간격을 매번 다시 재므로 공포가 오르면
## 다음 박이 곧바로 당겨진다.
func _tick_heartbeat(delta: float) -> void:
	if fear < BEAT_THRESHOLD:
		_beat_timer = 0.0
		return
	_beat_timer -= delta
	if _beat_timer > 0.0:
		return
	var t := inverse_lerp(BEAT_THRESHOLD, 1.0, fear)
	_beat_timer = lerpf(BEAT_SLOW, BEAT_FAST, t)
	beat.volume_db = lerpf(BEAT_QUIET, BEAT_LOUD, t)
	beat.play()
