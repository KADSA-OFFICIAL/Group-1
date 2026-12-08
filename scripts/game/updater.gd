extends Node

## 데스크톱 자동 업데이트(#880). autoload 목록의 **맨 앞**에 둔다.
##
## 흐름
##   1. 시작(`_init`) — 전에 받아 둔 패치(`user://update/patch-<버전>.pck`)가 있으면
##      `ProjectSettings.load_resource_pack(…, true)`로 덮어 불러온다. 패치는 내보낸
##      게임 전체 pck라 바뀐 씬·스크립트·그림이 전부 이 파일의 것으로 바뀐다.
##   2. 트리에 붙으면(`_ready`) GitHub Releases의 최신 `manifest.json`을 읽고, 새 버전이면
##      이 플랫폼의 pck를 백그라운드로 받아 크기·SHA-256을 확인한 뒤 적용 대기로 둔다.
##   3. 플레이어가 게임을 껐다 켜면 1번이 그것을 불러온다. 타이틀 팝업(#883)이 업데이트를
##      권장하고 [게임 끄기]를 준다 — 저절로 다시 켜지는 것(`OS.set_restart_on_exit`)은
##      쓰지 않는다. 맥 .app·Windows에서 다시 띄우는 길이 플랫폼마다 달라 믿기 어렵고, 플레이어가
##      직접 껐다 켜는 쪽이 무슨 일이 일어나는지 분명하다.
##
## **왜 `_init`이고 왜 맨 앞인가.** Godot은 autoload를 목록 순서대로 하나씩 *불러오고
## 만든 뒤*(`_init`) 다음 것으로 넘어가고, 전부 만든 뒤에야 트리에 붙이고 메인 씬을
## 연다. 그래서 첫 autoload의 `_init`에서 팩을 얹으면 그 뒤의 autoload 스크립트·메인
## 씬·나머지 전부가 패치에서 읽힌다. 이미 읽힌 것 — **이 스크립트 자신과
## project.godot 설정(입력 맵·autoload 목록·창 설정)** — 만 패치로 못 바꾼다.
## 그런 변경은 `min_base`를 올려 새 zip을 받게 한다(`tools/make_update.py`).
##
## **이 파일은 패치로 고칠 수 없다** — 고치면 그 수정은 새 zip을 받은 사람에게만 간다.
## 그래서 일부러 작고 다른 스크립트에 기대지 않게 뒀다(`Sfx`도 경로로 찾는다).
##
## 에디터·헤드리스 CI(`template` 기능 없음)·웹(페이지가 늘 최신판)에서는 아무것도
## 안 한다 — 네트워크 요청도 팩 적재도 없다. 에디터에서 패치를 얹으면 고치고 있는
## 파일이 user://의 옛 파일로 가려진다.

signal changed

enum State { DISABLED, IDLE, CHECKING, UP_TO_DATE, DOWNLOADING, READY, NEED_FULL, FAILED }

## 최신 릴리스의 매니페스트. `releases/latest/download/<이름>`은 가장 최근 정식(초안·
## 프리릴리스 아닌) 릴리스에 올린 파일로 넘겨 준다 — API를 안 거쳐 호출 한도가 없다.
const MANIFEST_URL := "https://github.com/KADSA-OFFICIAL/Group-1/releases/latest/download/manifest.json"
## 시험용 — 로컬 서버를 가리키게 할 수 있다(`AFTERSCHOOL_UPDATE_URL=http://127.0.0.1:8000/manifest.json`).
const URL_ENV := "AFTERSCHOOL_UPDATE_URL"
const DIR := "user://update"
const STATE_FILE := "installed.cfg"
const PART_FILE := "download.part"
## 패치는 게임 전체 pck다(v1.0.0 7.2MB). 넉넉히 잡되 엉뚱한 파일을 끝없이 받지 않게.
const MAX_PATCH_BYTES := 128 * 1024 * 1024
const MANIFEST_TIMEOUT := 15.0
const DOWNLOAD_TIMEOUT := 600.0
## 진행률 알림 간격(초). 매 프레임 알리면 타이틀 글자가 쓸데없이 다시 그려진다.
const PROGRESS_INTERVAL := 0.25

## zip에 들어 있던 버전(project.godot의 config/version). 패치로 안 바뀐다.
var base_version := "0.0.0"
## 지금 돌고 있는 버전 — 패치를 얹었으면 패치 버전.
var version := "0.0.0"
var patch_applied := false
var state: State = State.DISABLED
## 받는 중·받아 둔·새 zip이 필요한 버전.
var target_version := ""
## 받는 중 진행률(0~1). 크기를 모르면 0.
var progress := 0.0
## 새 zip이 필요할 때 안내할 페이지(매니페스트의 `page`, 없으면 빈 문자열).
var page_url := ""
## 바뀐 점 한 줄(매니페스트의 `notes`). 팝업(#883)이 보여 준다.
var notes := ""
## 팝업에서 [나중에]를 누른 상태(`popup_key()`). 같은 상태로는 다시 안 띄우고, 받는 중에
## 닫았어도 다 받으면(상태가 바뀌면) 다시 띄운다 — 할 일이 생긴 순간이라서.
var popup_dismissed_key := ""

var _http: HTTPRequest
var _file: Dictionary = {}
var _progress_clock := 0.0
## 이번 실행에서 받아 둔 버전. 다시 확인해도 같은 버전이면 또 받지 않는다.
var _downloaded_version := ""


func _init() -> void:
	base_version = str(ProjectSettings.get_setting("application/config/version", "0.0.0"))
	version = base_version
	if not is_supported():
		return
	state = State.IDLE
	_apply_installed_patch()
	_remove_stale_files()


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	set_process(false)
	if state == State.DISABLED:
		return
	check()


## 내보낸 데스크톱 빌드에서만 켠다.
static func is_supported() -> bool:
	return OS.has_feature("template") and not OS.has_feature("web") and platform_key() != ""


## 매니페스트 `files`의 열쇠. 내보내기 프리셋이 있는 두 플랫폼뿐이다.
static func platform_key() -> String:
	if OS.has_feature("windows"):
		return "windows"
	if OS.has_feature("macos"):
		return "macos"
	return ""


static func engine_key() -> String:
	var info := Engine.get_version_info()
	return "%d.%d" % [info.major, info.minor]


# ── 버전·매니페스트 (순수 함수 — 스모크가 직접 부른다) ─────────────────────────

## "1.2.3" 같은 숫자와 점만 받는다. 앞머리 v는 떼고 본다.
static func is_valid_version(v: String) -> bool:
	var s := v.trim_prefix("v")
	if s.is_empty():
		return false
	for part in s.split("."):
		if part.is_empty() or not part.is_valid_int() or int(part) < 0 or part.begins_with("+") or part.begins_with("-"):
			return false
	return true


## a < b → -1, 같으면 0, a > b → 1. 자리 수가 다르면 빈 자리를 0으로 본다(1.0 == 1.0.0).
static func compare_versions(a: String, b: String) -> int:
	var pa := a.trim_prefix("v").split(".")
	var pb := b.trim_prefix("v").split(".")
	for i in maxi(pa.size(), pb.size()):
		var x := int(pa[i]) if i < pa.size() else 0
		var y := int(pb[i]) if i < pb.size() else 0
		if x != y:
			return -1 if x < y else 1
	return 0


## 매니페스트가 쓸 만한지. 문제가 있으면 이유를, 없으면 빈 문자열을 돌려준다.
## 파일 이름은 그대로 경로에 쓰지 않지만(저장 이름은 이쪽이 정한다) URL에 붙이므로 거른다.
static func validate_manifest(m: Variant, platform: String) -> String:
	if not (m is Dictionary):
		return "매니페스트가 JSON 사전이 아니다"
	var d: Dictionary = m
	if not is_valid_version(str(d.get("version", ""))):
		return "version이 없거나 잘못됐다"
	if not is_valid_version(str(d.get("min_base", ""))):
		return "min_base가 없거나 잘못됐다"
	var files: Variant = d.get("files")
	if not (files is Dictionary) or not (files as Dictionary).has(platform):
		return "이 플랫폼(%s)의 파일이 없다" % platform
	var f: Variant = (files as Dictionary)[platform]
	if not (f is Dictionary):
		return "파일 항목이 사전이 아니다"
	var name := str(f.get("name", ""))
	var name_re := RegEx.create_from_string("^[A-Za-z0-9._-]+\\.pck$")
	if name_re.search(name) == null or name.begins_with("."):
		return "파일 이름이 잘못됐다(%s)" % name
	var sha := str(f.get("sha256", "")).to_lower()
	var hex_re := RegEx.create_from_string("^[0-9a-f]{64}$")
	if hex_re.search(sha) == null:
		return "sha256이 잘못됐다"
	var size: Variant = f.get("size")
	if not (size is float or size is int) or int(size) <= 0 or int(size) > MAX_PATCH_BYTES:
		return "size가 잘못됐다"
	return ""


## 매니페스트를 보고 할 일을 정한다. 돌려주는 값의 `action`:
##   "none"     — 이미 최신(또는 더 새것을 돌리고 있다)
##   "ready"    — 이미 받아 뒀다(다음 실행에 적용)
##   "full"     — 이 설치본에는 패치를 못 얹는다 → 새 zip
##   "download" — 받는다
static func decide(m: Dictionary, running: String, base: String, pending: String, engine: String) -> String:
	var latest := str(m["version"])
	if compare_versions(latest, running) <= 0:
		return "none"
	if compare_versions(base, str(m["min_base"])) < 0:
		return "full"
	# 엔진 major.minor가 다르면 pck를 못 연다(Godot이 거절한다) — 새 zip이 필요하다.
	var godot := str(m.get("godot", ""))
	if godot != "" and godot != engine:
		return "full"
	if pending != "" and compare_versions(pending, latest) == 0:
		return "ready"
	return "download"


# ── 시작할 때: 받아 둔 패치 얹기 ────────────────────────────────────────────

func _apply_installed_patch() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(DIR.path_join(STATE_FILE)) != OK:
		return
	var v := str(cfg.get_value("patch", "version", ""))
	var file := str(cfg.get_value("patch", "file", ""))
	var sha := str(cfg.get_value("patch", "sha256", ""))
	var path := DIR.path_join(file)
	# 새 zip을 받아 기반이 패치보다 새로워졌으면 옛 패치는 버린다 — 얹으면 되돌아간다.
	if not is_valid_version(v) or compare_versions(v, base_version) <= 0 or file.is_empty() \
			or not FileAccess.file_exists(path):
		_forget_patch()
		return
	# 받을 때 확인했지만 그 뒤 디스크에서 깨졌을 수 있다. 깨진 팩을 얹으면 게임이 못 뜬다.
	if FileAccess.get_sha256(path) != sha:
		push_warning("[Updater] 패치 해시가 맞지 않아 버린다: %s" % file)
		_forget_patch()
		return
	if not ProjectSettings.load_resource_pack(path, true):
		push_warning("[Updater] 패치를 불러오지 못했다: %s" % file)
		_forget_patch()
		return
	version = v
	patch_applied = true
	print("[Updater] v%s 패치 적용 (기반 v%s)" % [v, base_version])


func _forget_patch() -> void:
	DirAccess.remove_absolute(DIR.path_join(STATE_FILE))


## 지금 쓰는 패치·상태 파일 말고는 지운다(옛 패치, 받다 만 파일).
func _remove_stale_files() -> void:
	var keep := ""
	var cfg := ConfigFile.new()
	if cfg.load(DIR.path_join(STATE_FILE)) == OK:
		keep = str(cfg.get_value("patch", "file", ""))
	var dir := DirAccess.open(DIR)
	if dir == null:
		return
	for f in dir.get_files():
		if f != STATE_FILE and f != keep:
			dir.remove(f)


# ── 실행 중: 확인·받기 ─────────────────────────────────────────────────────

func check() -> void:
	if state == State.DISABLED or state == State.CHECKING or state == State.DOWNLOADING:
		return
	_set_state(State.CHECKING)
	_http = _new_request(MANIFEST_TIMEOUT)
	_http.request_completed.connect(_on_manifest, CONNECT_ONE_SHOT)
	if _http.request(_manifest_url()) != OK:
		_fail("매니페스트 요청을 못 보냈다")


func _manifest_url() -> String:
	var override := OS.get_environment(URL_ENV)
	return override if override != "" else MANIFEST_URL


func _new_request(timeout: float) -> HTTPRequest:
	if is_instance_valid(_http):
		_http.queue_free()
	var http := HTTPRequest.new()
	http.timeout = timeout
	http.use_threads = true
	http.max_redirects = 8
	http.body_size_limit = MAX_PATCH_BYTES
	add_child(http)
	return http


func _on_manifest(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	if result != HTTPRequest.RESULT_SUCCESS or code != 200:
		_fail("매니페스트를 못 받았다(result %d, HTTP %d)" % [result, code])
		return
	var m: Variant = JSON.parse_string(body.get_string_from_utf8())
	var err := validate_manifest(m, platform_key())
	if err != "":
		_fail(err)
		return
	var d: Dictionary = m
	page_url = str(d.get("page", ""))
	notes = _one_line(str(d.get("notes", "")))
	target_version = str(d["version"]).trim_prefix("v")
	match decide(d, version, base_version, _downloaded_version, engine_key()):
		"none":
			target_version = ""
			_set_state(State.UP_TO_DATE)
		"ready":
			_set_state(State.READY)
		"full":
			_set_state(State.NEED_FULL)
		"download":
			_download(d["files"][platform_key()])


func _download(file: Dictionary) -> void:
	_file = file
	progress = 0.0
	_set_state(State.DOWNLOADING)
	DirAccess.make_dir_recursive_absolute(DIR)
	_http = _new_request(DOWNLOAD_TIMEOUT)
	_http.download_file = DIR.path_join(PART_FILE)
	_http.request_completed.connect(_on_downloaded, CONNECT_ONE_SHOT)
	# 매니페스트와 같은 폴더(`…/releases/latest/download/`)에 올린 파일이다.
	var url := _manifest_url().get_base_dir().path_join(str(file["name"]).uri_encode())
	if _http.request(url) != OK:
		_fail("패치 요청을 못 보냈다")
		return
	_progress_clock = 0.0
	set_process(true)


func _process(delta: float) -> void:
	if state != State.DOWNLOADING or not is_instance_valid(_http):
		set_process(false)
		return
	_progress_clock += delta
	if _progress_clock < PROGRESS_INTERVAL:
		return
	_progress_clock = 0.0
	var total := int(_file.get("size", 0))
	if total > 0:
		progress = clampf(float(_http.get_downloaded_bytes()) / total, 0.0, 1.0)
		changed.emit()


func _on_downloaded(result: int, code: int, _headers: PackedStringArray, _body: PackedByteArray) -> void:
	set_process(false)
	var part := DIR.path_join(PART_FILE)
	if result != HTTPRequest.RESULT_SUCCESS or code != 200:
		DirAccess.remove_absolute(part)
		_fail("패치를 못 받았다(result %d, HTTP %d)" % [result, code])
		return
	var f := FileAccess.open(part, FileAccess.READ)
	var size := f.get_length() if f != null else -1
	f = null
	if size != int(_file["size"]) or FileAccess.get_sha256(part) != str(_file["sha256"]).to_lower():
		DirAccess.remove_absolute(part)
		_fail("받은 패치의 크기·해시가 매니페스트와 다르다")
		return
	var final_name := "patch-%s.pck" % target_version
	var dir := DirAccess.open(DIR)
	if dir.file_exists(final_name):
		dir.remove(final_name)
	if dir.rename(PART_FILE, final_name) != OK:
		dir.remove(PART_FILE)
		_fail("받은 패치를 저장하지 못했다")
		return
	var cfg := ConfigFile.new()
	cfg.set_value("patch", "version", target_version)
	cfg.set_value("patch", "file", final_name)
	cfg.set_value("patch", "sha256", str(_file["sha256"]).to_lower())
	if cfg.save(DIR.path_join(STATE_FILE)) != OK:
		_fail("업데이트 상태를 저장하지 못했다")
		return
	progress = 1.0
	_downloaded_version = target_version
	print("[Updater] v%s 받음 — 다음 실행부터 적용" % target_version)
	_set_state(State.READY)


func _fail(why: String) -> void:
	# 오프라인·서버 오류는 흔한 일이다 — 게임은 그대로 돌고 화면에는 버전만 남긴다.
	push_warning("[Updater] " + why)
	target_version = ""
	_set_state(State.FAILED)


func _set_state(s: State) -> void:
	state = s
	changed.emit()


# ── 화면용 ──────────────────────────────────────────────────────────────────

## 타이틀 왼쪽 아래 한 줄.
func status_text() -> String:
	var head := "v" + version
	match state:
		State.CHECKING:
			return head + " · 업데이트 확인 중"
		State.DOWNLOADING:
			return head + " · v%s 받는 중 %d%%" % [target_version, int(round(progress * 100.0))]
		State.READY:
			return head + " · v%s 준비됨 — 껐다 켜면 적용됩니다" % target_version
		State.NEED_FULL:
			return head + " · 새 버전 v%s — itch.io에서 새로 받아 주세요" % target_version
	return head


## 팝업을 띄울 상태인지 — 받는 중·준비됨·새 zip 필요.
func wants_popup() -> bool:
	if state != State.DOWNLOADING and state != State.READY and state != State.NEED_FULL:
		return false
	return popup_key() != popup_dismissed_key


func popup_key() -> String:
	return "%d:%s" % [state, target_version]


func dismiss_popup() -> void:
	popup_dismissed_key = popup_key()
	changed.emit()


## 노트는 팝업 한 줄 자리다 — 첫 줄만, 길면 자른다.
static func _one_line(text: String) -> String:
	var line := text.strip_edges().get_slice("\n", 0).strip_edges()
	return line if line.length() <= 60 else line.substr(0, 59) + "…"


func can_quit_to_apply() -> bool:
	return state == State.READY


## 받아 둔 패치를 적용하려고 게임을 끈다 — 다음에 켜면 `_init`이 얹는다.
func quit_to_apply() -> void:
	if not can_quit_to_apply():
		return
	var sfx := get_node_or_null("/root/Sfx")
	if sfx != null and sfx.has_method("quit_cleanly"):
		sfx.call("quit_cleanly")
	else:
		get_tree().quit()
