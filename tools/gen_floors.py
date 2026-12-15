#!/usr/bin/env python3
"""손도면(#159) 기반으로 층 씬 전체를 생성한다.

기존 gen_walls.py / gen_occluders.py는 "이미 있는 씬에 벽을 끼워넣는" 도구지만,
이 도구는 아래 LAYOUT 테이블 하나로 층 씬(.tscn) 전체를 새로 만든다.

생성물: Floor, Rooms, WallGlow(Rail_*/RoomWallVisuals), Stairwells, StairWalls,
        Occluders, Labels, RoomWalls, Walls(외벽)

규약(#159):
- 벽 두께 16, 문 폭 110
- 벽은 충돌(WC_/RC_) + 시각(WV_, WallGlow 레이어) + 광원차단(LO_+Occ_) 3종 세트
- 사선 구역은 축정렬 근사가 아니라 실제 대각 폴리곤(y가 x에 따라 기울어짐)
- 막힌 공간(도면 X 표시)은 사방이 벽이고 문·라벨이 없다

P1 범위: 지오메트리만. 계단 자물쇠·열쇠·단서 오브젝트는 P3에서 얹는다.
"""
import math
import os
import pathlib
import re
import sys
import json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_tiles  # noqa: E402  (절차 집기 그림 굽기, #910)

NL = chr(10)   # 노드 블록을 줄 단위로 조립할 때 쓴다

T = 16          # 벽 두께
DOOR = 110      # 문 틈 폭
W, H = 2280, 2160   # 캔버스 — 폭은 오른쪽 교실을 걷어내며 3400에서(#692),
                    # 높이는 중앙다리 띠를 줄이고(#691) 없애며(#710) 2500에서 줄였다.
                    # **H는 하단 띠가 있는 층의 높이다** — 지금은 그런 층이 없다
                    # (2층 #702, 3층 #710). 실제 높이는 `floor_height()`가 정한다.

C_FLOOR = "Color(0.14, 0.14, 0.16, 1)"
C_ROOM = "Color(0.1, 0.11, 0.12, 1)"
# 벽은 텍스처 게인(1/TEX_MEAN)이 붙어 실제로는 이 값의 1.28배로 칠해진다.
# 0.45,0.48,0.55였을 때 화면에서 **가장 밝은 것이 벽**이라 시선을 다 가져갔다(#265).
C_WALL = "Color(0.285, 0.300, 0.335, 1)"
C_DOOR = "Color(0.45, 0.32, 0.2, 1)"
C_SLAB = "Color(0.1, 0.12, 0.13, 1)"
C_STEP = "Color(0.22, 0.24, 0.28, 1)"
C_LOCK = "Color(0.55, 0.26, 0.22, 1)"   # 잠긴 계단 배리어
C_KEY = "Color(0.85, 0.74, 0.32, 1)"    # 열쇠

# 방 안 집기 — 어둠(CanvasModulate)을 받는 Props 레이어라 손전등에 들어와야 보인다.
C_DESK = "Color(0.29, 0.23, 0.17, 1)"    # 나무 책상·탁자
C_METAL = "Color(0.25, 0.27, 0.31, 1)"   # 사물함·컴퓨터 책상
C_SHELF = "Color(0.23, 0.20, 0.16, 1)"   # 창고 선반
C_STALL = "Color(0.33, 0.36, 0.38, 1)"   # 화장실 칸막이 — 어두우면 바닥에 묻혀
                                         # 칸이 있는지 안 보인다(0.21이었다)
C_BENCH = "Color(0.27, 0.25, 0.21, 1)"   # 벤치·의자
C_LOCKER = "Color(0.30, 0.32, 0.37, 1)"  # 사물함
C_CHAIR = "Color(0.22, 0.18, 0.14, 1)"   # 의자
C_BOARD = "Color(0.13, 0.19, 0.16, 1)"   # 칠판(장식)
C_NOTICE = "Color(0.34, 0.29, 0.21, 1)"  # 게시판(장식)
C_CLEAN = "Color(0.19, 0.26, 0.24, 1)"   # 청소도구함
C_BIN = "Color(0.17, 0.19, 0.21, 1)"     # 쓰레기통
C_WINDOW = "Color(0.17, 0.23, 0.36, 1)"  # 창문 — 짙은 밤하늘이 비친 유리(#268)
C_MOON_LIGHT = "Color(0.54, 0.65, 0.95, 1)"  # 달빛 — 폴리곤이 아니라 광원(#274)
C_FIRE = "Color(0.44, 0.17, 0.15, 1)"    # 소화기(장식)
C_LINE = "Color(0.17, 0.19, 0.23, 1)"    # 복도 바닥 유도선(장식)
C_TRAY = "Color(0.33, 0.34, 0.36, 1)"    # 분필받이
C_FLAG = "Color(0.62, 0.60, 0.57, 1)"    # 태극기
C_TV = "Color(0.10, 0.11, 0.13, 1)"      # 벽걸이 TV
C_CLOCK = "Color(0.58, 0.57, 0.54, 1)"   # 시계
C_SPEAKER = "Color(0.20, 0.21, 0.23, 1)" # 스피커
C_CURTAIN = "Color(0.36, 0.33, 0.31, 1)" # 커튼
C_BOOK = "Color(0.45, 0.34, 0.24, 1)"    # 책·교과서(집기 위 소품)
C_PAPER = "Color(0.55, 0.54, 0.50, 1)"   # 서류
C_LEAF = "Color(0.66, 0.58, 0.44, 1)"    # 미닫이 문짝 — 문 표식(C_DOOR)보다 밝게
DOOR_LEAF_T = 10                          # 문짝 두께(벽 16 안쪽에 낀다)
# 가로 벽 아래 앞면 높이. 14 → 20(#268·#271, 낮으면 높이가 안 느껴진다) →
# **34**(#544).
#
# 34는 **플레이어 스프라이트에서 나온 값이다.** 스프라이트는 74x76에 offset y −24라
# 충돌 캡슐(반경 8·높이 26, −13~+13) 위로 **49px** 뻗는다(머리끝 −62). 위로 걸어
# 벽에 붙었을 때 캡슐 위끝이 **앞면 아랫변**에 닿아야 벽이 보이는 높이(16+34=50)가
# 머리(49)를 덮는다 — 20일 때 16+20=36으로 13px가 넘쳤다.
#
# **#544는 앞면이 시각 전용이라 그 가정이 틀렸다.** 캡슐이 앞면을 지나 16px 벽 띠의
# 남쪽 면까지 올라가서 머리가 벽 윗변보다 33px 위(창밖·뒷방)로 나갔고, 창가 조사
# 존(앞면 아래)에서도 벗어나 창가에 붙으면 `[E]`가 안 떴다. 그래서 앞면에 **충돌만**
# 준다(`WB_`, `WallBases`) — 광원 차단체는 없다(앞면은 빛을 막는 면이 아니다).
#
# 다른 해결책은 전에 정한 것을 뒤집는다: 벽을 플레이어 위에 그리면 #250(몸이 잘려
# 보인다)을 되돌리고, 캡슐을 상반신까지 키우면 46px 통로(`OFFICE_WALK`)를 못
# 지나간다. 앞면 충돌은 가로 벽 남쪽에만 붙으므로 그 통로들과 무관하다.
#
# 같은 상수가 **방 안 벽면 띠**로도 쓰인다 — 창문·커튼·게시판이 `(wt, wt+WALL_FACE)`에
# 걸리고 복도 사물함이 `base = cy0 + WALL_FACE`에 선다. 앞면 위에 얹히는 것들이라
# 함께 움직이는 것이 맞다(같이 안 움직이면 벽면에서 떠 보인다).
WALL_FACE = 34
# ── 창문 달빛(#274) ─────────────────────────────────────────────
# 세 번 다르게 그려 봤다 — 불투명한 바닥 표시(#268), 사다리꼴, 반투명
# 사다리꼴(#271). 매번 다른 이유로 빛이 아니라 바닥에 깔린 천으로 보였다.
# **그리는 방법이 아니라 도구가 틀렸다.** 폴리곤에는 빛의 성질이 없다 —
# 가장자리가 안 번지고, 아래를 덮을 뿐 밝히지 못하고, 벽에 안 막힌다.
MOON_ENERGY = 1.25   # 창 하나가 내는 밝기. 어둠은 (0.1, 0.1, 0.13)이다
## 1층 현관 빛(#498). 정문 유리로 가로등 빛이 들어오는 것으로 읽히게 따뜻한
## 색(`C_LAMP`)을 쓴다. 달빛(1.25)보다 밝지만 **손전등(1.3)을 크게 넘기지 않는다** —
## 압도하면 "손전등으로 길을 찾는다"는 규칙(#74)이 로비에서 깨진다.
ENTRANCE_ENERGY = 1.35
## 512px 그라디언트에 곱한다 → 반경 약 460px. 로비(970x680)의 아래 절반을 덮는다.
ENTRANCE_LIGHT_SCALE = 1.8
MOON_SCALE = 0.72    # 512px 그라디언트에 곱한다 → 반경 약 185px
MOON_INSET = 24      # 광원을 창에서 방 안으로 들여놓는 거리
WINDOW_ZONE = (170, 52)   # 창가 조사(E) 범위

# 바닥 구역 — Floor(맵 바탕) 위, Rooms(방 바닥) 아래에 깔린다.
C_CORRIDOR = "Color(0.196, 0.160, 0.120, 1)"  # 복도 마루 — 학교 목재 바닥
C_SEAM = "Color(0.168, 0.134, 0.098, 1)"      # 마루 널 이음매
C_WAINSCOT = "Color(0.34, 0.29, 0.22, 1)"     # 걸레받이(벽 아래 나무 띠)
C_WALL_TOP = "Color(0.375, 0.392, 0.430, 1)"  # 벽 윗변 하이라이트(#271)
C_WALL_SHADOW = "Color(0.118, 0.124, 0.140, 1)"  # 앞면이 바닥에 닿는 그림자
C_FACE = "Color(0.205, 0.216, 0.242, 1)"      # 벽 앞면 — 윗면보다 어둡게 해
                                              # 세워진 면으로 읽히게 한다(#268)
C_PILASTER = "Color(0.235, 0.248, 0.278, 1)"  # 복도 기둥 — 벽보다 **어둡게**.
                                              # 밝으면 흰 기둥처럼 튄다(#265)
C_URINAL = "Color(0.32, 0.35, 0.37, 1)"       # 소변기
C_STALLDOOR = "Color(0.26, 0.29, 0.31, 1)"    # 칸막이 문(장식)
C_DRAIN = "Color(0.10, 0.11, 0.12, 1)"        # 배수구(장식)
C_DRYER = "Color(0.40, 0.42, 0.44, 1)"        # 손건조기(장식)
C_TISSUE = "Color(0.58, 0.56, 0.52, 1)"       # 휴지걸이(장식)
C_FAN = "Color(0.28, 0.30, 0.32, 1)"          # 환풍기(장식)
C_MOP = "Color(0.36, 0.30, 0.20, 1)"          # 대걸레
C_BUCKET = "Color(0.22, 0.32, 0.30, 1)"       # 양동이
C_STAIN = "Color(0.118, 0.130, 0.136, 1)"     # 바닥 물때(바닥 표시)
C_TOILET = "Color(0.60, 0.63, 0.65, 1)"       # 대변기

# 미술실 팔레트(#405). **색이 곧 그림이다** — `SPRITE`가 색을 키로 도트 오브젝트를
# 고르므로, 이젤·석고상·캔버스는 자기 색을 가져야 자기 그림이 붙는다. 책상 색으로
# 대신하면 미술실이 그냥 교실이 된다.
C_EASEL = "Color(0.38, 0.30, 0.21, 1)"        # 이젤 — 밝은 나무
C_BUST = "Color(0.66, 0.64, 0.60, 1)"         # 석고상 — 흰 석고
C_CANVASES = "Color(0.58, 0.55, 0.49, 1)"     # 세워 둔 캔버스 묶음
C_PAINTBOX = "Color(0.34, 0.28, 0.38, 1)"     # 물감장 — 색이 섞인 자줏빛
C_WORKTOP = "Color(0.33, 0.28, 0.22, 1)"      # 작업대 — 교실 책상보다 크고 밝다
C_STILL = "Color(0.30, 0.24, 0.26, 1)"        # 정물대 — 천을 덮어 둔 받침
C_PALETTE = "Color(0.52, 0.42, 0.30, 1)"      # 팔레트(집기 위 소품)
C_BRUSHJAR = "Color(0.44, 0.46, 0.50, 1)"     # 붓통
C_TUBE = "Color(0.60, 0.30, 0.28, 1)"         # 물감 튜브
C_PAINT_BLUE = "Color(0.20, 0.28, 0.38, 1)"   # 바닥 파란 물감 얼룩(#532)
C_PAINT_RED = "Color(0.38, 0.18, 0.18, 1)"    # 바닥 붉은 물감 얼룩(#532)
C_PAINT_YELLOW = "Color(0.36, 0.32, 0.16, 1)" # 바닥 노란 물감 얼룩(#532)
C_PAINT_DARK = "Color(0.11, 0.10, 0.09, 1)"   # 마른 먹/물감 때(#532)
C_VASE = "Color(0.48, 0.50, 0.54, 1)"         # 정물대 화병/도자기(#532)
C_PIPE = "Color(0.225, 0.235, 0.255, 1)"      # 천장 배관(장식) — 바닥보다
                                              # 살짝만 밝게. 진하면 바닥 선이 된다

# 방 종류별 바닥. 들어간 방이 무슨 방인지 바닥만 보고도 갈리게 한다.
C_BLOCKED_FLOOR = "Color(0.072, 0.072, 0.078, 1)"   # 막힌 공간
ROOM_FLOOR = {
    "classroom": "Color(0.152, 0.124, 0.092, 1)",   # 마루
    "office":    "Color(0.140, 0.118, 0.094, 1)",   # 마루(교실보다 어둡게)
    "toilet":    "Color(0.128, 0.142, 0.148, 1)",   # 타일
    "storage":   "Color(0.092, 0.088, 0.082, 1)",   # 시멘트
    "lab":       "Color(0.100, 0.120, 0.122, 1)",
    "computer":  "Color(0.100, 0.108, 0.128, 1)",
    "entrance":  "Color(0.148, 0.126, 0.100, 1)",
    "janitor":   "Color(0.134, 0.112, 0.090, 1)",
    # #708 — 보건실은 밝은 비닐 바닥, 교장실은 붉은 기 도는 카펫.
    "nurse":     "Color(0.124, 0.136, 0.140, 1)",
    "principal": "Color(0.132, 0.092, 0.086, 1)",
}

# 방 종류별 부속 — 규격 사각형만으로는 실험대와 선반이 크기만 다른 상자였다.
C_SINK = "Color(0.30, 0.33, 0.35, 1)"        # 세면대·개수대
C_MIRROR = "Color(0.34, 0.40, 0.45, 1)"      # 거울(장식)
C_CABINET = "Color(0.24, 0.22, 0.19, 1)"     # 캐비닛·약품장
C_WBOARD = "Color(0.50, 0.52, 0.51, 1)"      # 화이트보드(장식)
C_MONITOR = "Color(0.09, 0.10, 0.12, 1)"     # 모니터(소품)
C_RACK = "Color(0.19, 0.20, 0.23, 1)"        # 서버랙
C_BED = "Color(0.30, 0.26, 0.24, 1)"         # 간이침상
C_MAT = "Color(0.19, 0.17, 0.15, 1)"         # 매트(소품)
C_PLANT = "Color(0.16, 0.26, 0.18, 1)"       # 화분
C_HYDRANT = "Color(0.38, 0.16, 0.15, 1)"     # 소화전 함(장식)
C_WATER = "Color(0.24, 0.30, 0.34, 1)"       # 정수기
C_KEYBOARD_WALL = "Color(0.42, 0.36, 0.22, 1)"  # 수위실 열쇠판(장식)
C_SIGN = "Color(0.30, 0.34, 0.38, 1)"
C_SOFA = "Color(0.28, 0.24, 0.26, 1)"        # 접견 소파(교무실)
C_COPIER = "Color(0.30, 0.31, 0.33, 1)"      # 복사기
C_FRIDGE = "Color(0.38, 0.39, 0.41, 1)"      # 냉장고
C_PARTITION = "Color(0.31, 0.29, 0.26, 1)"   # 마주 본 책상 사이 칸막이
C_BAG = "Color(0.30, 0.26, 0.32, 1)"         # 책가방(#289)
C_CUP = "Color(0.66, 0.65, 0.60, 1)"         # 컵·비누
C_CASE = "Color(0.44, 0.32, 0.22, 1)"        # 필통·도구함
C_CLOTHES = "Color(0.35, 0.38, 0.42, 1)"     # 체육복·담요·쿠션
# 상호작용 표시(#301). 어둠을 안 받는 WallGlow에 있어 색이 그대로 나온다.
C_MARK_KEY = "Color(1.00, 0.78, 0.32, 1)"    # 진행에 필요한 것 — 단서·열쇠·잠긴 문
C_MARK_HIDE = "Color(0.42, 0.86, 0.82, 1)"   # 은신처
C_MARK_FLAVOR = "Color(0.60, 0.68, 0.78, 1)" # 그 밖의 조사(창밖·집기)        # 안내판(장식)

# ── 도트 타일 텍스처 (#246, 원안 #243) ───────────────────────
# 바닥·벽·집기는 단색 면이었다. `tools/gen_tiles.py`가 구운 회색조 도트 무늬를
# 같은 폴리곤에 물려 2D 쯔꾸르류 느낌을 낸다. **지오메트리는 건드리지 않는다.**
#
# 왜 색이 아니라 무늬만 텍스처인가: 방 종류별 바닥색(#237)과 #242의 마루 톤을
# 팔레트가 계속 쥐어야 새 방에 타일을 붙일 때 색을 다시 고민하지 않는다.
# 텍스처는 color와 곱해진다.
#
# UV: Polygon2D의 uv를 비워 두면 정점 좌표가 곧 UV다. 이 폴리곤들은 전부 절대
# 좌표 + position 0이므로 **맵 전체가 하나의 타일 격자에 정렬된다**.
#
# #241/#242가 이미 격자를 그리는 면에는 **선 없는 무늬**를 준다 — 복도 마루널
# (64px)·화장실 줄눈(60px)과 타일 주기(48px)가 어긋나 격자가 겹쳐 보이기 때문이다.
# gen_tiles.py의 `LINELESS`가 그 무늬에 선이 없는지 검사한다.
TEX_DIR = "res://assets/tiles"
TEX_MEAN = 0.78     # gen_tiles.py의 MEAN과 반드시 같아야 한다

# ── 운동장 색(#356, #487) ─────────────────────────────────────
# **`TEX`·`SPRITE`보다 앞에 둔다.** 두 표가 색 문자열을 키로 쓰기 때문이다.
C_YARD = "Color(0.196, 0.150, 0.106, 1)"          # 기본 다져진 흙
C_YARD_PATH_OUTER = "Color(0.222, 0.170, 0.120, 1)" # 흙길 외곽 은은한 번짐(#526)
C_YARD_PATH = "Color(0.248, 0.192, 0.138, 1)"      # 닳은 흙길 본체(#520, #526)
C_YARD_PATH_CORE = "Color(0.272, 0.214, 0.155, 1)" # 중앙 닳은 발자국 코어(#526)
C_YARD_PATH_DARK = "Color(0.174, 0.132, 0.092, 1)" # 흙 눌림 음영 반점(#526)
C_YARD_PEBBLE = "Color(0.320, 0.310, 0.290, 1)"   # 흙길 주변 잔자갈(#526)
C_YARD_TRACK = "Color(0.232, 0.166, 0.112, 1)"    # 트랙 — 흙보다 살짝 붉다
C_WALK = "Color(0.150, 0.152, 0.156, 1)"          # 정문 밖 인도
C_FENCE = "Color(0.225, 0.235, 0.260, 1)"         # 담장 살
C_GOAL = "Color(0.52, 0.54, 0.58, 1)"             # 축구 골대 — 밤에도 흰 철제
C_TREE = "Color(0.13, 0.21, 0.15, 1)"             # 나무 수관
C_LAMP = "Color(0.86, 0.78, 0.52, 1)"             # 가로등 불빛(광원 색)
C_LAMPPOST = "Color(0.22, 0.23, 0.25, 1)"         # 가로등 기둥
# 조회대. **흙보다 밝아야 한다**(#361) — 실내 팔레트의 C_SLAB(0.10,0.12,0.13)을
# 그대로 썼더니 갈색 흙보다 어둡고 푸르러서 단상이 아니라 웅덩이로 읽혔다.
C_PODIUM = "Color(0.30, 0.30, 0.31, 1)"
# 관람석. 실내 계단 디딤판(C_STEP)을 빌려 쓰던 것을 갈랐다(#487) —
# 같은 색이면 SPRITE 조회가 계단까지 관람석 그림으로 바꿔 버린다.
C_YARD_STAND = "Color(0.27, 0.28, 0.30, 1)"
# 운동장 벤치·자전거(#736). 실내 벤치(C_BENCH → 선반 그림)·사물함(C_METAL)을
# 빌려 쓰던 것을 갈랐다 — 색이 곧 SPRITE 열쇠라 **값이 달라야 한다**.
C_YARD_BENCH = "Color(0.28, 0.25, 0.2, 1)"
# 자전거는 한 대마다 색이 다르다 — 같은 남색 다섯 대는 어둠 속에서 쇠막대 줄이었다.
C_BIKE_RED = "Color(0.36, 0.16, 0.15, 1)"
C_BIKE_BLUE = "Color(0.18, 0.24, 0.38, 1)"
C_BIKE_SILVER = "Color(0.4, 0.41, 0.43, 1)"
C_BIKE_GREEN = "Color(0.2, 0.3, 0.22, 1)"
C_BIKE_BLACK = "Color(0.17, 0.17, 0.19, 1)"
C_BIKES = (C_BIKE_SILVER, C_BIKE_RED, C_BIKE_BLACK, C_BIKE_BLUE, C_BIKE_GREEN)
# 트랙 석회 선(#736). 흙보다 확연히 밝아야 선으로 읽힌다 — 무늬(`yard_chalk`)가
# 닳은 자리를 내므로 색은 깨끗한 석회 쪽으로 둔다.
C_YARD_LINE = "Color(0.44, 0.42, 0.38, 1)"

# 색 상수 -> 타일 이름. 여기 없는 색은 단색으로 남는다 — 열쇠·화살표·천장등처럼
# 표식이거나, 마루 널 이음매(C_SEAM 2px)·칸막이 문
# (C_STALLDOOR 5px)처럼 무늬가 들어갈 수 없을 만큼 얇은 것들이다.
TEX = {
    # 바닥 — #242가 격자를 그리는 면(복도·화장실)은 선 없는 무늬
    C_CORRIDOR: "floor_board",
    ROOM_FLOOR["toilet"]: "floor_matte",
    C_FLOOR: "floor_cement",
    C_ROOM: "floor_matte",
    C_BLOCKED_FLOOR: "floor_cement",
    ROOM_FLOOR["classroom"]: "floor_wood",
    ROOM_FLOOR["office"]: "floor_wood",
    ROOM_FLOOR["entrance"]: "floor_wood",
    ROOM_FLOOR["janitor"]: "floor_wood",
    ROOM_FLOOR["nurse"]: "floor_vinyl",
    ROOM_FLOOR["principal"]: "floor_matte",
    ROOM_FLOOR["storage"]: "floor_cement",
    ROOM_FLOOR["lab"]: "floor_vinyl",
    ROOM_FLOOR["computer"]: "floor_panel",
    # 벽·문·계단
    # 운동장(#487) — 실외 바닥은 이어붙는 판이 아니라 흩어진 알갱이다.
    C_YARD: "yard_dirt",
    C_YARD_PATH_OUTER: "yard_dirt",
    C_YARD_PATH: "yard_dirt",
    C_YARD_PATH_CORE: "yard_dirt",
    C_YARD_PATH_DARK: "yard_dirt",
    C_YARD_PEBBLE: "yard_paving",
    C_YARD_TRACK: "yard_track",
    C_YARD_LINE: "yard_chalk",
    C_WALK: "yard_paving",
    C_PAINT_BLUE: "floor_matte",
    C_PAINT_RED: "floor_matte",
    C_PAINT_YELLOW: "floor_matte",
    C_PAINT_DARK: "floor_matte",
    C_VASE: "prop_metal",
    C_WALL: "wall_brick",
    C_PILASTER: "wall_brick",
    C_STEP: "wall_brick",
    C_SLAB: "floor_cement",
    C_DOOR: "prop_grain",
    C_LEAF: "prop_grain",
    C_LOCK: "prop_metal",
    C_WAINSCOT: "prop_grain",
    # 나무 집기
    C_DESK: "prop_grain",
    C_SHELF: "prop_grain",
    C_BENCH: "prop_grain",
    C_CHAIR: "prop_grain",
    C_CABINET: "prop_grain",
    C_BED: "prop_grain",
    C_BOOK: "prop_grain",
    C_KEYBOARD_WALL: "prop_grain",
    # 금속 집기·설비
    C_METAL: "prop_metal",
    C_LOCKER: "prop_metal",
    C_STALL: "prop_metal",
    C_BIN: "prop_metal",
    C_RACK: "prop_metal",
    C_SINK: "prop_metal",
    C_URINAL: "prop_metal",
    C_DRAIN: "prop_metal",
    C_WATER: "prop_metal",
    C_TRAY: "prop_metal",
    C_HYDRANT: "prop_metal",
    C_FIRE: "prop_metal",
    C_CLOCK: "prop_metal",
    C_SPEAKER: "prop_metal",
    # 유리·화면 (칠판은 단색 — 반사 무늬가 얹히면 분필판이 아니라 창처럼 보였다)
    C_WINDOW: "prop_glass",
    C_MIRROR: "prop_glass",
    C_TV: "prop_glass",
    C_MONITOR: "prop_glass",
    C_WBOARD: "prop_glass",
    C_SIGN: "prop_glass",
    # 천·코르크 (화분은 단색 — 잎에 짜임이 얹히면 식물로 안 읽힌다)
    C_NOTICE: "prop_cloth",
    C_CURTAIN: "prop_cloth",
    C_FLAG: "prop_cloth",
    C_PAPER: "prop_cloth",
    C_CLEAN: "prop_cloth",
    C_MAT: "prop_cloth",
}

# 색 -> 오브젝트 그림(#259). TEX가 "이어붙는 재질"이라면 이쪽은 "경계가 있는
# 물건"이다. 여기 있는 색은 TEX보다 우선하고, 물건마다 로컬 UV가 들어가 그림
# 한 장이 그 물건에 맞춰 늘어난다 — 44x26 책상에도 상판·모서리·서랍선이 제자리에
# 온다. 재질만 쓰던 때는 월드 격자의 아무 조각이나 잘려 들어갔다.
# ── 완성 그림 가구(#716, #791) ────────────────────────────────
# 두 갈래다. ① `assets/sprites/furniture/` — `tools/gen_furniture_sprites.py`가 직접
# 굽는 그림(교장실 가구·보건실 침대·선반·캐비닛·상자·단서 셋). 처음에는 Darklight
# Academia Furniture Pack(#716)이었는데 그 팩의 "AI 관련 프로젝트 사용 금지" 조항
# 때문에 같은 크기로 다시 그렸다(#791). ② `assets/sprites/ext/` — 외부 팩(`hs_`
# Haunted School, `hr_` Horror)에서 `tools/import_ext_sprites.py`가 잘라 낸 그림.
# 둘 다 같은 `ext:<이름>` 규약을 쓴다. ①은 **정수 2배로 놓는다**(`EXT_SCALE`) —
# 월드 도트 한 칸이 2px라 그래야 도트 폭이 고르다. `obj_*`처럼 상자에 맞춰
# 늘리면 같은 그림이 방마다 다른 비율로 찌그러진다.
#
# `SPRITE`의 값이 `ext:<이름>`이면 이 그림을 쓴다. **색은 흰색으로 덮어쓴다** —
# 완성된 그림이라 팔레트 색을 곱하면 안 된다(어둠·손전등은 그대로 받는다).
# 아래 색들은 그래서 화면에 안 나오고, 표를 찾는 열쇠로만 쓴다 — **서로 달라야
# 한다**(같은 문자열이면 나중 것이 이겨 조회가 빗나간다).
EXT_DIR = "res://assets/sprites/ext"
FURN_DIR = "res://assets/sprites/furniture"
EXT_SCALE = 2
C_X_DESK = "Color(0.301, 0.201, 0.141, 1)"      # 교장 책상
C_X_SOFA = "Color(0.402, 0.142, 0.122, 1)"      # 붉은 소파
C_X_ARMCHAIR = "Color(0.403, 0.143, 0.123, 1)"  # 붉은 안락의자
C_X_BOOKCASE = "Color(0.281, 0.191, 0.131, 1)"  # 키 큰 책장
C_X_CLOCK = "Color(0.282, 0.192, 0.132, 1)"     # 괘종시계
C_X_GLOBE = "Color(0.311, 0.271, 0.181, 1)"     # 지구본
C_X_LAMP = "Color(0.331, 0.281, 0.191, 1)"      # 스탠드
C_X_VASE = "Color(0.301, 0.381, 0.441, 1)"      # 화병
C_X_BED = "Color(0.341, 0.421, 0.281, 1)"       # 보건실 침대
C_X_RUG = "Color(0.351, 0.171, 0.121, 1)"       # 긴 러그
# Haunted School Tiles(Thurraya, #717) — 가장 많이 나오는 책상·의자.
C_X_SDESK = "Color(0.421, 0.331, 0.211, 1)"     # 학생 자리(책상+의자)
C_X_TDESK = "Color(0.261, 0.181, 0.121, 1)"     # 교탁(책상+의자)
C_X_ODESK_DOWN = "Color(0.262, 0.182, 0.122, 1)"  # 교무실 섬 위 자리
C_X_ODESK_UP = "Color(0.263, 0.183, 0.123, 1)"    # 교무실 섬 아래 자리
C_CRATE = "Color(0.301, 0.221, 0.141, 1)"         # 나무 상자(#758) — 창고 벽 줄
C_SHOES = "Color(0.302, 0.181, 0.151, 1)"         # 현관 신발장(#763)


def _png_size(path):
    data = path.read_bytes()[16:24]
    return int.from_bytes(data[:4], "big"), int.from_bytes(data[4:], "big")


_ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT_PATHS = {}      # 이름 -> res:// 경로. 두 폴더에 같은 이름이 있으면 멈춘다.
EXT_SIZES = {}
for _dir, _res in ((_ROOT / "assets/sprites/ext", EXT_DIR),
                   (_ROOT / "assets/sprites/furniture", FURN_DIR)):
    for _p in sorted(_dir.glob("*.png")):
        if _p.stem in EXT_PATHS:
            raise SystemExit(f"그림 이름 {_p.stem}이 ext/와 furniture/에 둘 다 있다")
        EXT_PATHS[_p.stem] = f"{_res}/{_p.name}"
        EXT_SIZES[_p.stem] = _png_size(_p)


def ext_scale(name):
    """그림마다 배율. **팩이 정한다**(#717).

    자체 그림(`furniture/`, 32px 칸 기준)·Horror(`hr_`)는 2배, Haunted School(`hs_`, 48px
    칸 RPG Maker MZ)은 1배다 — 1배면 학생 자리(44x52)가 예전 책상+의자(43x44)와
    거의 같고, 이설 스프라이트(74x76)도 그림 1칸 = 월드 1px라 질감이 맞는다.
    """
    return 1 if name.startswith("hs_") else EXT_SCALE


def ext_size(name):
    """그 그림을 놓을 월드 크기(정수 배율)."""
    if name not in EXT_SIZES:
        raise SystemExit(f"외부 그림 {name}.png가 없다 — tools/gen_furniture_sprites.py·import_ext_sprites.py를 돌렸는가")
    w, h = EXT_SIZES[name]
    k = ext_scale(name)
    return w * k, h * k


SPRITE = {
    C_X_DESK: "ext:desk_exec",
    C_X_SOFA: "ext:sofa_red",
    C_X_ARMCHAIR: "ext:armchair_red",
    C_X_BOOKCASE: "ext:bookcase_tall",
    C_X_CLOCK: "ext:grandfather_clock",
    C_X_GLOBE: "ext:globe",
    C_X_LAMP: "ext:floor_lamp",
    C_X_VASE: "ext:vase_blue",
    C_X_BED: "ext:bed_green",
    C_X_RUG: "ext:rug_long",
    C_X_SDESK: "ext:hs_student_desk",
    C_X_TDESK: "ext:hs_teacher_desk",
    C_X_ODESK_DOWN: "ext:hs_office_desk_down",
    C_X_ODESK_UP: "ext:hs_office_desk_up",
    # 선반·캐비닛·상자(#758) — **놓인 방향**으로 그림을 고른다(`WALL_ART`).
    C_SHELF: "wall:shelf",
    C_CABINET: "wall:cabinet",
    C_CRATE: "wall:crate",
    # 사물함·신발장(#763, Top Down Pixel Art Horror) — 칠이 벗겨진 어두운 사물함.
    C_LOCKER: "wall:locker",
    C_SHOES: "wall:shoes",
    C_DESK: "obj_desk",
    C_CHAIR: "obj_chair",
    C_SINK: "obj_sink",
    C_URINAL: "obj_sink",
    # 미술실 전용 그림(#405)
    C_EASEL: "obj_easel",
    C_BUST: "obj_bust",
    C_CANVASES: "obj_canvas",
    C_WORKTOP: "obj_desk",
    C_STILL: "obj_desk",
    C_PAINTBOX: "obj_shelf",
    C_MONITOR: "obj_screen",
    C_STALL: "obj_panel",
    C_STALLDOOR: "obj_panel",
    C_LEAF: "obj_panel",
    C_CLEAN: "obj_cabinet",
    C_METAL: "obj_locker",
    C_BIN: "obj_bin",
    C_BUCKET: "obj_bin",
    C_BED: "obj_bed",
    C_PLANT: "obj_plant",
    C_RACK: "obj_rack",
    C_TOILET: "obj_toilet",
    C_BENCH: "obj_shelf",
    C_SOFA: "obj_bed",
    C_COPIER: "obj_cabinet",
    C_FRIDGE: "obj_locker",
    C_PARTITION: "obj_panel",
    # 운동장(#487) — 실내 집기 그림으로 대신하면 나무가 선반, 골대가 사물함이 된다.
    C_TREE: "obj_tree",
    C_GOAL: "obj_goal",
    C_YARD_STAND: "obj_stand",
    C_PODIUM: "obj_podium",
    C_YARD_BENCH: "obj_bench",   # #736
    C_BIKE_RED: "obj_bike",
    C_BIKE_BLUE: "obj_bike",
    C_BIKE_SILVER: "obj_bike",
    C_BIKE_GREEN: "obj_bike",
    C_BIKE_BLACK: "obj_bike",
    C_LAMPPOST: "obj_pole",      # 가로등·게양대 기둥
}

# 절차 집기 그림(`obj_*`)은 집기 크기마다 따로 굽는다(#910) — `poly2d()`가 쓸 때마다
# 여기에 (그림, 가로, 세로)를 모으고, 마지막에 `bake_object_textures()`가 PNG를 쓴다.
# 그림 한 장을 경계상자에 늘려 쓰던 때는 도트가 17x4px로 찌그러졌다.
OBJ_TEX_DIR = "res://assets/tiles/obj"
OBJ_TEXTURES = {}    # ext id -> (stem, 가로 px, 세로 px)


def obj_texture_id(stem, w, h):
    """집기 크기(짝수 px)에 맞춘 그림의 ext id를 등록한다. 가로·세로는 가까운 짝수로 맞춘다."""
    # 가장 가까운 짝수로 — 홀수 정수 크기는 올린다(1px 차이, 반 도트).
    tw = max(2 * gen_tiles.DOT, 2 * math.floor(round(w, 3) / 2 + 0.5))
    th = max(2 * gen_tiles.DOT, 2 * math.floor(round(h, 3) / 2 + 0.5))
    rid = f"tex_{stem}_{tw}x{th}"
    OBJ_TEXTURES[rid] = (stem, tw, th)
    return rid, tw, th


def obj_texture_paths():
    return {rid: f"{OBJ_TEX_DIR}/{stem}_{tw}x{th}.png"
            for rid, (stem, tw, th) in sorted(OBJ_TEXTURES.items())}


def bake_object_textures():
    """모은 (그림, 크기)를 `assets/tiles/obj/`에 굽고 안 쓰는 그림은 지운다(#910)."""
    out = ROOT / "assets" / "tiles" / "obj"
    out.mkdir(parents=True, exist_ok=True)
    want = set()
    for _rid, (stem, tw, th) in sorted(OBJ_TEXTURES.items()):
        name = f"{stem}_{tw}x{th}.png"
        want.add(name)
        data = gen_tiles.bake_object(stem, tw, th)
        f = out / name
        if not f.exists() or f.read_bytes() != data:
            f.write_bytes(data)
    for f in sorted(out.glob("*.png")):
        if f.name not in want:
            f.unlink()
            imp = f.with_name(f.name + ".import")
            if imp.exists():
                imp.unlink()
    for f in sorted(out.glob("*.png.import")):
        if f.name[:-len(".import")] not in want:
            f.unlink()
    return len(want)

# 방향을 타는 그림(#758, 자체 그림 #791) — 이름 -> (앞모습, 옆모습).
# 집기는 배치 코드가 정한 상자 그대로다(충돌·통로 불변). 그림을 **상자의 짧은 변에
# 맞춰 줄이고 긴 변으로 되풀이한다** — 늘려 맞추면 66x40 선반과 26x64 벽 줄이
# 같은 그림을 다른 비율로 찌그러뜨린다. 세로로 긴 상자는 옆벽에 붙은 것이라
# 옆모습을 쓰고, 방 가운데보다 왼쪽이면 좌우를 뒤집어 앞면이 방 안을 보게 한다.
WALL_ART = {
    "shelf": ("bookshelf", "bookshelf_side"),
    "cabinet": ("cabinet", "cabinet_side"),
    "crate": ("crate", "crate"),
    "locker": ("hr_locker_bank", "hr_locker_side"),
    "shoes": ("hr_shoe_cubby", "bookshelf_side"),
}
# 그림 옆모습의 앞면이 어느 쪽을 보나 — "left"면 방 오른쪽 벽에 그대로 맞는다.
WALL_ART_SIDE_FACES = {"bookshelf_side": "left", "cabinet_side": "left",
                       "crate": "left", "hr_locker_side": "right"}
# 그림별 밝기(#763). Horror 팩은 다른 가구 그림보다 색이 연하고 밝아(파스텔 분홍 신발장,
# 밝은 회색 사물함) 손전등 아래 어두운 바닥에서 혼자 떠 보였다.
WALL_ART_TINT = {
    "hr_locker_bank": "Color(0.58, 0.56, 0.6, 1)",
    "hr_locker_side": "Color(0.58, 0.56, 0.6, 1)",
    "hr_shoe_cubby": "Color(0.55, 0.5, 0.5, 1)",
}

# 바닥 → 외부 그림(#725, Haunted School `Inside_A2.png`). 방 종류별 바닥색(`ROOM_FLOOR`)과
# 복도 마루(`C_CORRIDOR`)를 열쇠로 찾는다 — `TEX`보다 우선한다. 막힌 공간·맵 바탕은
# 그대로(절차 무늬로 어둡게) 둔다. 그림은 월드 좌표로 1배 되풀이된다(96px 칸).
#
# **복도·교실·미술실은 절차 바닥이다**(#733). 외부 마루를 세 번 갈아 끼웠다 —
# 청록 리놀륨(#725, "어색하다") → 어두운 가로 판자(#730, "마루도 별로") → 사용자가
# 실제 게임 화면 네 조합(예전 바닥 / 석재+세로 마루 / 타일+헤링본 / 낡은 마루)을
# 비교해 **예전 바닥**을 골랐다. 이 둘은 `TEX`의 `floor_board`·`floor_wood` 무늬다.
EXT_FLOOR = {
    ROOM_FLOOR["office"]: "hs_floor_herringbone",    # 헤링본 — 교무실·부서실
    ROOM_FLOOR["principal"]: "hs_floor_herringbone",
    ROOM_FLOOR["computer"]: "hs_floor_planks_v",
    ROOM_FLOOR["janitor"]: "hs_floor_worn",          # 낡은 마루 — 수위실
    ROOM_FLOOR["toilet"]: "hs_floor_tile_white",     # 흰 타일 — 화장실
    ROOM_FLOOR["nurse"]: "hs_floor_tile_white",
    ROOM_FLOOR["storage"]: "hs_floor_stone",         # 회색 석재 — 창고
    ROOM_FLOOR["lab"]: "hs_floor_stone",
    ROOM_FLOOR["entrance"]: "hs_floor_stone",
}
# 바닥 밝기. 원본은 낮 장면용으로 밝아서(마루 평균 휘도가 예전 절차 바닥의 약 3배)
# 그대로면 손전등 아래가 대낮처럼 하얗게 뜬다. #725에서 0.45~0.55로 눌렀는데도
# "바닥이 너무 밝다"(사용자, #730) — 예전 절차 바닥의 실효 밝기(약 0.15)에 맞춰
# 0.3 안팎으로 더 눌렀다. 흰 타일·석재는 원본이 더 밝아 더 누른다.
EXT_FLOOR_TINT_DEFAULT = "Color(0.33, 0.31, 0.3, 1)"
EXT_FLOOR_TINT = {
    "hs_floor_tile_white": "Color(0.26, 0.27, 0.28, 1)",
    "hs_floor_stone": "Color(0.28, 0.28, 0.29, 1)",
}
# 벽 앞면(#727) — 크림색 벽 + 초록 징두리. 바닥과 함께 낮췄다(#730).
WALL_FACE_ART = "hs_wall_face"
WALL_FACE_TINT = "Color(0.34, 0.34, 0.36, 1)"


def uv_for(polygon, tw, th):
    """폴리곤 경계상자를 오브젝트 그림 한 장에 대응시키는 UV.

    UV는 텍스처 픽셀 좌표다 — 정점마다 (0,0)~(tw,th) 안의 자리를 준다. 절차
    집기 그림은 집기 크기에 맞춰 구우므로(#910) 거의 1:1이고(홀수 크기만 짝수로
    올린 만큼 늘어난다), 외부 그림은 그 그림 크기로 늘어난다.
    """
    nums = [float(v) for v in polygon[polygon.index("(") + 1:polygon.rindex(")")].split(",")]
    xs, ys = nums[0::2], nums[1::2]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w = (x1 - x0) or 1.0
    h = (y1 - y0) or 1.0
    pts = [((x - x0) / w * tw, (y - y0) / h * th)
           for x, y in zip(xs, ys)]
    return poly(*pts)


TEXTURES = {f"tex_{stem}": f"{TEX_DIR}/{stem}.png"
            for stem in sorted(set(TEX.values()) | set(SPRITE.values()))
            if not stem.startswith(("ext:", "wall:", "obj_"))}
TEXTURES.update({f"ext_{name}": path for name, path in EXT_PATHS.items()})

# 단서·열쇠 도트 스프라이트(#333, #390). 타일 무늬가 아니라 그림 한 장이라
# TEX/SPRITE 표와 따로 둔다 — 경로도 assets/tiles가 아니라 assets/sprites다.
# 굽는 곳은 tools/gen_key_sprite.py 등(각 그림의 생성기), 쓰는 곳은
# story_objects.json의 열쇠·단서 시각 노드다. 공책 그림 `10_note`(#390)는 #723 뒤로
# 안 쓰여 #900에서 걷어냈다.
SPRITE_TEXTURES = {"9_key": "res://assets/sprites/key.png",
                   "13_inkcan": "res://assets/sprites/ink_can.png",
                   "14_beaker": "res://assets/sprites/beaker.png",
                   "15_eyekey": "res://assets/sprites/eye_key.png",
                   # 맵 위 머리는 위에서 본 그림, 왼쪽 위 클로즈업은 정면(#451).
                   "16_headtop": "res://assets/sprites/head_top.png",
                   # 도입부 연출용 수위(#465). 순찰체(janitor.tscn)와 같은 시트를 쓴다.
                   "18_janitor": "res://assets/sprites/janitor_sheet.png"}

# 텍스처 설정을 물려받을 부모가 없는 CanvasLayer 직속 노드. #307에서 벽·문·계단
# 시각이 전부 레이어 0(`Structures`)으로 내려가면서 비었다가, #318에서 문
# (Door_/SDVis_)만 다시 WallGlow 아래로 올라와 여기 하나가 남았다 — CanvasLayer는
# CanvasItem이 아니라 부모의 texture_filter/repeat를 물려받지 못한다.
CANVAS_ITEM_ROOTS = ("WallGlow/Doors",)

# texture_filter = 1(Nearest): 도트가 보간돼 뭉개지지 않게. 프로젝트 기본값은 Linear다.
# texture_repeat = 2(Enabled): UV가 폴리곤 좌표라 1을 넘어간다 — 감싸지 않으면 한 장만
#   늘어나 붙는다. 둘 다 CanvasItem 속성이라 자식이 부모에게서 물려받으므로(기본값 0 =
#   Parent) 층 씬 루트와 RoomWallVisuals에만 걸면 그 아래 폴리곤 전부에 적용된다.
TEX_FLAGS = "texture_filter = 1\ntexture_repeat = 2\n"


def shade_jitter(color, name, amount=0.06):
    """같은 종류 집기라도 조금씩 다른 색으로 칠한다(#289).

    교실 책상 스무 개가 완전히 같은 색이라 복사·붙여넣기로 보였다. 노드
    이름으로 결정론적으로 흔들어, 재생성해도 같은 물건에 같은 색이 붙는다.

    **텍스처를 고른 뒤에** 걸어야 한다 — `SPRITE`·`TEX`가 색 문자열을 키로
    쓰므로 먼저 흔들면 그림을 못 찾는다. 벽·바닥에는 걸지 않는다 — 이어붙는
    면이라 조각마다 색이 다르면 누더기가 된다.
    """
    h = 2166136261
    for ch in name:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    k = 1.0 + ((h % 2001) / 1000.0 - 1.0) * amount
    nums = [float(v) for v in color[color.index("(") + 1:color.rindex(")")].split(",")]
    out = [min(1.0, max(0.0, round(v * k, 4))) for v in nums[:3]] + nums[3:]
    return "Color(" + ", ".join(f"{v:g}" for v in out) + ")"


def tex_color(color):
    """텍스처와 곱해질 색: 원래 색 / TEX_MEAN (1.0에서 잘린다).

    텍스처를 곱하면 평균이 TEX_MEAN배 어두워진다. 어둠 + 손전등 밝기를 아슬아슬하게
    맞춰 놨으므로(#74) 그만큼 색에 게인을 줘서 평균 밝기를 텍스처 도입 전과 같게 둔다.
    """
    nums = [float(v) for v in color[color.index("(") + 1:color.rindex(")")].split(",")]
    out = [min(1.0, round(v / TEX_MEAN, 4)) for v in nums[:3]] + nums[3:]
    return "Color(" + ", ".join(f"{v:g}" for v in out) + ")"


# ── 세로 밴드 ────────────────────────────────────────────────
# 외벽은 두께 40이 경계선 위에 걸쳐 있으므로 안쪽 면이 EDGE. 방을 여기 딱 붙인다(#159 피드백).
EDGE = 20
NORTH_Y0, NORTH_Y1 = EDGE, 540       # 북쪽 교실동 — 위쪽 외벽에 밀착
MID_Y0, MID_Y1 = 720, 1000           # 중간 띠(화장실·막힌공간)
STAIR_A = (300, 720, 740, 1000)      # 좌측 계단실 — 중간 띠와 같은 높이(공백 봉인 벽과 겹치지 않게)
BRIDGE_X0, BRIDGE_X1 = 1670, 1890    # 중간 띠 오른쪽 남북 통로의 x(옛 중앙다리)
# **중앙다리 띠는 140px이다**(#691에서 400에서 줄였다). 400일 때 이 띠에는 방이
# 하나도 없고 걸을 수 있는 칸이 17.6%뿐이라, 캔버스 높이의 16%가 다리 하나를
# 건너려고만 있었다(실측: 방 없는 구간 y 1000~1520, 520px). 남쪽 복도와 같은
# 폭으로 줄이면 "건물 밖 공백"이라는 성격은 남고 빈 칸만 사라진다.
# 아래 띠는 전부 260px 올라갔다.
#
# **#710에서 그 140px도 없앴다** — 폭 2280 중 다리 220px만 걸을 수 있고 나머지는
# 봉인된 빈 칸이었다(층마다 약 0.29M px²). 중간 띠 바로 아래에서 남쪽 복도가
# 시작하고, 남북 통로는 중간 띠 오른쪽 접근로(x 1640~1920)가 곧장 잇는다.
# **남쪽 복도는 120 → 180px**(북쪽 복도와 같다). 위쪽이 공백 벽에서 방 벽으로
# 바뀌어 복도 양쪽에 사물함이 붙고 위쪽 벽 앞면(`WALL_FACE`)까지 들어오자 120px
# 복도가 막혀 과학실1·교육실이 도달 불가가 됐다(`verify_floor_reach`가 잡았다).
# 그래서 아래 띠는 80px만 올라갔다. 높이가 0이면 공백 벽·다리 벽·메움을 안 낸다
# (`has_void_band()`) — 되살리려면 값만 돌려놓으면 된다.
BRIDGE_Y0, BRIDGE_Y1 = 1000, 1000    # 위=중간 띠 아래, 아래=남쪽 복도(높이 0 = 없음)
VOID_Y1 = BRIDGE_Y1                  # 공백 구역(건물 밖) 하단 = 남쪽 복도 시작
# 남쪽 특별실동(위 복도 1000~1180). **깊이 420 → 340**(#755) — 부서실이 905x420,
# 6반·체육창고가 715x420으로 넓기만 했다. 캔버스 높이가 1620 → 1540으로 준다
# (`floor_manager.DEFAULT_BOUNDS`·`player.tscn`의 `limit_bottom`과 같이 고친다).
SOUTH_Y0, SOUTH_Y1 = 1180, 1520
BOT_Y0, BOT_Y1 = 1780, 2140          # 하단 띠 — 지금은 이 띠를 쓰는 층이 없다
STAIR_B = (1450, 1780, 1890, 2100)   # 중앙 하단 계단실 — 2층(#398)·3층(#710) 다 없다

# 북쪽 교실: 칸 수에 맞춰 폭을 자동 계산해 EDGE~W-EDGE를 꽉 채운다.
# pitch = (span+gap)/count 로 두면 마지막 칸 오른쪽 끝이 정확히 W-EDGE에 떨어진다.
# 간격은 0 — 반과 반이 벽을 맞대게 한다. 예전 32px 간격은 교실 사이에 복도로
# 열린 막다른 골목을 만들어, 실내인데 바깥처럼 보이고 수위 스폰 후보에도 들었다.
NORTH_GAP = 0

# 교실 폭은 예전 9칸 기준 값에 **고정**한다. 오른쪽 교실을 걷어내 칸 수가 줄어도
# 남은 반의 x가 그대로여야 PLACEMENT·POS_OVERRIDE(2학년부 보관함 등)가 안 어긋난다.
NORTH_COLS = 9
NORTH_FULL_W = 3400


# **기능에 비해 큰 방은 얕게 한다**(#761). 부서실(생활지도부·2학년부·1학년부)이
# 교실과 같은 373x520이라 책상 몇 개가 떠 있는 빈 방이었다(사용자: "어울리지 않게
# 큰 방"). 북쪽 띠의 방은 **복도 쪽(아래 끝)을 그대로 두고 위를 깎는다** — 문이
# 복도에 그대로 붙고, 깎인 자리(외벽과 방 사이)는 실체로 메운다(`fill_band_gap`).
# 깎인 방은 외벽에 안 닿으므로 창을 안 낸다(`Scene.inner_rooms`).
NORTH_DEPTH = {
    (3, "North4"): 340,    # 생활지도부
    (3, "North5"): 340,    # 2학년부
    (2, "North4"): 340,    # 1학년부
}


def north_x(i, count):
    span = NORTH_FULL_W - 2 * EDGE
    pitch = (span + NORTH_GAP) / NORTH_COLS
    x0 = EDGE + i * pitch
    return x0, x0 + pitch - NORTH_GAP

# 오른쪽 중간 띠는 예전에 x가 늘수록 y가 내려가는 평행사변형이었다(#159 도면).
# #265에서 일자로 폈다 — 사선 때문에 벽 장식·환풍기·줄눈·복도 사물함·유도선이
# 전부 "사선 방은 건너뛴다" 특례를 달고 있었고, 유지 비용이 모양값보다 컸다.
RIGHT_X0 = 1920


# ── 층별 방 구성 (도면 그대로) ───────────────────────────────
# north: 교실 8칸 이름 / mid_left·mid_right·south·bottom: (키, 라벨, x0, x1)
# 라벨이 None이면 막힌 공간(문 없음·라벨 없음)
LAYOUT = {
    3: {
        "north": ["1반", "2반", "3반", "생활지도부", "2학년부", "4반"],
        # 진로진학부 905 → 620(#761). 오른쪽 자투리는 `add_infill`이 메운다.
        "south_left": [("Class6", "6반", 20, 720), ("CareerDept", "진로진학부", 750, 1370)],
        "south_right": [("ScienceLab1", "과학실1", 1920, 2260)],
        # 하단 띠(진로실·하단 계단 B)는 #710에서 걷어냈다 — 진로실은 단서 0개에
        # 은신처 하나뿐이었고, 계단 B는 계단 A와 같은 2층으로 가는 두 번째 길이었다.
        "bottom_left": [],
    },
    2: {
        "north": ["1반", "2반", "3반", "1학년부", "4반", "5반"],
        # 체육창고 715 → 500, 체육건강부 905 → 620(#761).
        "south_left": [("PEStorage", "체육창고", 220, 720), ("PEDept", "체육건강부", 750, 1370)],
        "south_right": [("EduRoom", "교육실", 1920, 2260)],
        "bottom_left": [],
    },
}

# 중간 띠 공통(좌): 남/여 화장실 + 막힌 공간
MID_LEFT = [("MensRoomL", "남자 화장실", 800, 1060),
            ("WomensRoomL", "여자 화장실", 1090, 1350),
            ("BlockedL", None, 1380, 1640)]
# 중간 띠 공통(우, 사선): 창고 + 막힌 공간 + 남/여 화장실
MID_RIGHT = [("StorageR", "창고", 1920, 2260)]
# 하단 띠 공통: 남/여 화장실
BOTTOM_RIGHT = []

def close_gaps(seq, limit=200, i0=2, i1=3):
    """같은 띠에서 이웃한 방 사이의 틈을 없앤다 — 경계를 틈 한가운데로 옮긴다.

    30px 안팎의 틈은 도면상 아무것도 아닌데 복도로 열린 막다른 골목을 만들었다
    (반 사이 틈과 같은 문제). limit보다 넓은 간격은 계단 접근로처럼 통로일 수
    있으므로 그대로 둔다. 띠가 다른 방끼리는 애초에 같은 리스트에 없다.
    """
    out = [list(r) for r in seq]
    for a, b in zip(out, out[1:]):
        gap = b[i0] - a[i1]
        if 0 < gap <= limit:
            mid = round((a[i1] + b[i0]) / 2, 1)
            a[i1] = mid
            b[i0] = mid
    return [tuple(r) for r in out]


MID_LEFT = close_gaps(MID_LEFT)
MID_RIGHT = close_gaps(MID_RIGHT)
BOTTOM_RIGHT = close_gaps(BOTTOM_RIGHT)
for _spec in LAYOUT.values():
    for _band in ("south_left", "south_right", "bottom_left"):
        _spec[_band] = close_gaps(_spec[_band])


# ── 1층: 현관 로비 층 (#498, 전면 개편 #708) ─────────────────────
# 1층은 다른 층의 축소판이 아니라 **탈출하는 층**이다. 교실을 늘리는 대신
# 현관이 층에 들어선 순간 보이게 하고, 그 빛으로 층을 밝힌다.
#
# **#708에서 도면을 통째로 다시 짰다.** 예전 하단 띠는 680px라 화장실 둘이
# 280x680짜리 복도 같은 방이었고, 계단실 왼쪽·아래가 봉인된 빈 칸이었고,
# 교실1·창고는 1층에서 아무 역할이 없는 큰 방이었다(단서 0개). 교장 편지는
# "교장 책상 위"인데 교장실이 없어 교무실 한쪽에 집무 구역을 흉내 냈다.
#   상단(520): 보건실 · 교무실 · 교장실
#   복도(180)
#   하단(400): 계단 · 남 · 여 화장실 · 현관 로비 · 수위실 · 창고
# 수위실은 현관 바로 옆이다 — 실제 학교에서도 그렇고, 열쇠를 꺼내 바로 옆
# 문으로 나가는 마지막 몇 걸음이 이 층의 긴장이다.
# `floor_manager.FLOOR_BOUNDS[1]`이 카메라 한계를 맞춘다(`verify_floor_reach.check_camera`가 대조한다).
# **폭 2280 → 1900**(#755). 교무실이 1020px인데 단서가 하나도 없었고, 하단 끝
# 창고(260px)도 단서 0개·집기 5%뿐인 빈 방이라 지웠다. 계단·화장실은 x가 그대로라
# `floor_manager.STAIRS[1]`·도착 지점은 안 바뀐다.
F1W, F1H = 1900, 1140

# 띠 셋. **계단실은 하단 띠 안에 있고 그 위가 복도여야 한다** —
# `floor_manager._arrive_on`이 계단실 사각형 **위쪽에서** 도착 지점을 잡으므로
# (`r.position.y - ARRIVE_DY`) 그 자리가 복도가 아니면 벽이나 방 안에 떨어진다.
F1_TOP_Y0, F1_TOP_Y1 = 20, 540        # 상단 방 띠 — 다른 층 북쪽 교실과 같은 깊이
F1_COR_Y0, F1_COR_Y1 = 540, 720       # 복도 180px. 다른 층(160px)보다 조금 넓다
F1_BOT_Y0, F1_BOT_Y1 = 720, 1120      # 하단 방 띠 — 680에서 400으로(#708)
# 계단실이 하단 띠를 **꽉 채운다**(#708). 예전에는 320이라 그 아래 자투리를
# 실체로 메웠고, 계단 왼쪽(x 20~220)도 봉인 칸이었다.
F1_STAIR_H = F1_BOT_Y1 - F1_BOT_Y0

FLOOR1 = {
    "rooms": [   # (키, 라벨, x0, y0, x1, y1, 문 위치)
        # 보건실 — 침상 줄과 약품장. 은신처(침대 커튼·약품장)가 여기 있다.
        # 보건실은 #761에서 500x520 → 360x340으로 줄였다 — 침대 다섯 개가 떠 있는
        # 빈 방이었다. 복도 쪽(아래 끝)은 그대로라 문 자리가 안 바뀐다.
        ("NurseRoom", "보건실", 160, F1_TOP_Y1 - 340, 520, F1_TOP_Y1, "bottom"),
        # 교장실 — 교장 편지가 "교장 책상 위"라 방이 곧 의미다(#708).
        # 620x520 → 620x400(#761).
        ("PrincipalRoom", "교장실", 1260, F1_TOP_Y1 - 400, 1880, F1_TOP_Y1, "bottom"),
        ("MensRoom1", "남자 화장실", 460, F1_BOT_Y0, 720, F1_BOT_Y1, "top"),
        ("WomensRoom1", "여자 화장실", 720, F1_BOT_Y0, 980, F1_BOT_Y1, "top"),
        # 현관 로비 — 하단 띠 가운데. 정문은 로비 아래 외벽이다.
        ("Entrance", "현관", 980, F1_BOT_Y0, 1460, F1_BOT_Y1, "top"),
        ("JanitorRoom", "수위실", 1460, F1_BOT_Y0, 1880, F1_BOT_Y1, "top"),
        # 창고(2000~2260)는 #755에서 지웠다 — 단서 0개, 선반 둘뿐이었다.
    ],
    # 교무실은 상단 띠 가운데다 — 계단에서 복도를 따라가면 처음 지나는 큰 방.
    # 1020 → 740(#755). 책상 섬은 `_office`가 폭에 맞춰 깐다.
    "staff": (520, F1_TOP_Y0, 1260, F1_TOP_Y1),
    # 1층 계단은 한 곳뿐이고 하단 띠 왼쪽 끝이다. **`floor_manager.STAIRS[1]`과
    # 같은 자리여야 한다**(`verify_stairs`가 대조한다).
    "stair": (20, F1_BOT_Y0, 460, F1_BOT_Y0 + F1_STAIR_H),
}


def _close_floor1():
    """1층은 방 목록이 한 줄로 섞여 있어 같은 y 띠끼리 묶어서 붙인다.

    교무실은 사선이라 따로 들어간다(FLOOR1["staff"]). 그 왼쪽 방을 교무실
    시작 x까지 늘려 틈을 없앤다 — 사선 방의 x0를 옮기면 slope_y 기준점이
    흔들리므로 옆방을 늘리는 쪽이 안전하다.
    """
    rows = {}
    for r in FLOOR1["rooms"]:
        rows.setdefault((r[3], r[5]), []).append(list(r))
    out = []
    for band in rows.values():
        band.sort(key=lambda r: r[2])
        for a, b in zip(band, band[1:]):
            gap = b[2] - a[4]
            if 0 < gap <= 200:
                mid = round((a[4] + b[2]) / 2, 1)
                a[4] = mid
                b[2] = mid
        out.extend(band)
    sx0, sy0, _, sy1 = FLOOR1["staff"]
    for r in out:
        if (r[3], r[5]) == (sy0, sy1) and 0 < sx0 - r[4] <= 200:
            r[4] = sx0
    FLOOR1["rooms"] = [tuple(r) for r in out]


_close_floor1()


def f1_room(key):
    """1층 방 하나를 키로 찾는다. **순서에 기대지 않는다** — `_close_floor1()`이
    표를 다시 쓰고, 방을 더하거나 지우면 인덱스가 밀린다."""
    for r in FLOOR1["rooms"]:
        if r[0] == key:
            return r
    raise SystemExit(f"1층 방 {key}가 표에 없다")


# ── 유틸 ────────────────────────────────────────────────────
def n(v):
    return int(v) if float(v) == int(float(v)) else round(float(v), 1)


def poly(*pts):
    return "PackedVector2Array(" + ", ".join(str(n(p)) for xy in pts for p in xy) + ")"


def rect(x0, y0, x1, y1):
    return poly((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def _poly_box(polygon):
    """폴리곤 문자열에서 경계상자를 되읽는다 — 집기 목록을 남기는 데 쓴다(#289)."""
    vals = [float(v) for v in
            polygon[polygon.index("(") + 1:polygon.rindex(")")].split(",")]
    xs, ys = vals[0::2], vals[1::2]
    return (min(xs), min(ys), max(xs), max(ys))


class Scene:
    """노드/서브리소스를 모아 .tscn 텍스트로 직렬화."""

    def __init__(self):
        self.subs = []      # (id, polygon)
        self.nodes = []     # 텍스트 블록
        self.rect_shapes = []
        self.rooms = {}
        self.room_meta = {}   # key -> 집기 배치에 필요한 방 형상(add_props가 읽는다)
        self.clue_pts = []    # 단서·은신처 좌표 — 집기가 덮으면 조사할 수 없다
        self.clue_clear = {}  # 좌표 -> 집기를 비울 반경(기본보다 좁힐 때만, #794)
        self.furniture = []   # add_furniture가 손으로 놓은 가구 — 절차적 집기가 피한다
        self.corridor_props = []  # 복도에 선 집기 — 복도 장식이 피한다
        self.prop_rects = []      # (이름, 경계상자, 색) — add_clutter가 훑는다(#289)
        self.overlay_rects = []   # 이미 놓인 소품 — 겹쳐 놓지 않으려고
        self.decor_rects = []     # 벽 장식(PD_) — 벽 줄 집기가 피한다(#755)
        self.inner_rooms = set()  # 외벽에 안 닿는 방 — 창을 안 낸다(#761)
        self.raw_subs = []    # 손으로 쓴 sub_resource 블록(달빛 그라디언트)
        self.floor_no = 0     # 창밖 묘사가 층마다 다르다

    def occ(self, oid, polygon):
        self.subs.append((oid, polygon))

    def node(self, text):
        self.nodes.append(text)

    def poly2d(self, name, parent, color, polygon, z=None, uv=None, size=None):
        z_line = f"z_index = {z}\n" if z is not None else ""
        tex_line = ""
        # 외부 바닥(#725) — 재질처럼 UV를 비워 월드 격자로 되풀이한다(1배).
        # 색은 팔레트가 아니라 `EXT_FLOOR_TINT`로 누른다(완성된 그림이다).
        floor = EXT_FLOOR.get(color)
        if floor is not None:
            tex_line = f'texture = ExtResource("ext_{floor}")\n'
            if parent in CANVAS_ITEM_ROOTS:
                tex_line = TEX_FLAGS + tex_line
            self.node(f'[node name="{name}" type="Polygon2D" parent="{parent}"]\n'
                      f'{z_line}{tex_line}color = {EXT_FLOOR_TINT.get(floor, EXT_FLOOR_TINT_DEFAULT)}\n'
                      f'polygon = {polygon}\n')
            return
        # 오브젝트 그림이 재질보다 우선한다(#259). 물건 하나에 한 장을 맞춰 늘리려고
        # 로컬 UV를 넣는다 — 재질은 UV를 비워 월드 격자에 정렬시키는 것과 반대다.
        obj = SPRITE.get(color)
        if obj is not None and obj.startswith("wall:"):
            self._wall_art(name, parent, polygon, obj[5:], z_line)
            return
        if obj is not None and obj.startswith("ext:"):
            ext = obj[4:]
            tw, th = EXT_SIZES[ext]
            tex_line = (f'texture = ExtResource("ext_{ext}")\n'
                        f"uv = {uv_for(polygon, tw, th)}\n")
            if parent in CANVAS_ITEM_ROOTS:
                tex_line = TEX_FLAGS + tex_line
            self.node(f'[node name="{name}" type="Polygon2D" parent="{parent}"]\n'
                      f'{z_line}{tex_line}color = Color(1, 1, 1, 1)\npolygon = {polygon}\n')
            return
        stem = obj or TEX.get(color)
        if stem:
            if obj:
                # 집기 크기에 맞춰 구운 그림을 1:1로 문다(#910). `uv`를 주면 그대로
                # 쓴다 — 돌려 놓은 물건(운동장 자전거, #736)은 경계상자로 UV를 잡으면
                # 그림이 안 따라 돈다. 그때는 `size`가 그림의 (가로, 세로)다.
                if size is None:
                    nums = [float(v) for v in polygon[polygon.index("(") + 1:polygon.rindex(")")].split(",")]
                    size = (max(nums[0::2]) - min(nums[0::2]),
                            max(nums[1::2]) - min(nums[1::2]))
                rid, tw, th = obj_texture_id(stem, *size)
                tex_line = f'texture = ExtResource("{rid}")\n'
                tex_line += f"uv = {uv or uv_for(polygon, tw, th)}\n"
            else:
                tex_line = f'texture = ExtResource("tex_{stem}")\n'
            color = tex_color(color)
            if obj:
                color = shade_jitter(color, name)
            # 층 씬 루트와 RoomWallVisuals에 걸어 둔 Nearest·Repeat를 물려받는다.
            # CanvasLayer 직속 노드(계단 난간)는 물려받을 부모가 없어 직접 적는다.
            if parent in CANVAS_ITEM_ROOTS:
                tex_line = TEX_FLAGS + tex_line
        self.node(f'[node name="{name}" type="Polygon2D" parent="{parent}"]\n'
                  f'{z_line}{tex_line}color = {color}\npolygon = {polygon}\n')

    def _wall_art(self, name, parent, polygon, kind, z_line):
        """방향을 타는 외부 그림을 상자에 맞춰 깐다(#758, `WALL_ART`).

        세로로 긴 상자 → 옆모습, 아니면 앞모습. 짧은 변에 맞춰 줄인 그림을 긴
        변으로 정수 번 되풀이한다(UV가 그림 크기를 넘으면 루트의 `texture_repeat`가
        이어 붙인다). 옆모습은 방 가운데보다 왼쪽이면 뒤집어 앞면이 방 안을 보게 한다.
        """
        front, side = WALL_ART[kind]
        nums = [float(v) for v in polygon[polygon.index("(") + 1:polygon.rindex(")")].split(",")]
        xs, ys = nums[0::2], nums[1::2]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        w, h = (x1 - x0) or 1.0, (y1 - y0) or 1.0
        vertical = h > w * 1.15
        art = side if vertical else front
        tw, th = EXT_SIZES[art]
        flip = False
        if vertical:
            k = w / tw                                   # 폭에 맞춘 배율
            reps = max(1, round(h / (th * k)))
            uw, vh = tw, th * reps
            room = self.room_at((x0 + x1) / 2, (y0 + y1) / 2)
            if room is not None:
                faces_left = WALL_ART_SIDE_FACES.get(art) == "left"
                on_left = (x0 + x1) / 2 < (room[0] + room[1]) / 2
                flip = faces_left == on_left
        else:
            k = h / th                                   # 높이에 맞춘 배율
            reps = max(1, round(w / (tw * k)))
            uw, vh = tw * reps, th
        pts = []
        for x, y in zip(xs, ys):
            u = (x - x0) / w * uw
            pts.append((uw - u if flip else u, (y - y0) / h * vh))
        uv = "PackedVector2Array(" + ", ".join(f"{n(a)}, {n(b)}" for a, b in pts) + ")"
        tex_line = f'texture = ExtResource("ext_{art}")\nuv = {uv}\n'
        if parent in CANVAS_ITEM_ROOTS:
            tex_line = TEX_FLAGS + tex_line
        self.node(f'[node name="{name}" type="Polygon2D" parent="{parent}"]\n'
                  f'{z_line}{tex_line}color = {WALL_ART_TINT.get(art, "Color(1, 1, 1, 1)")}\n'
                  f'polygon = {polygon}\n')

    def room_at(self, x, y):
        """그 점이 든 방의 (x0, x1)을 돌려준다. 복도·바깥이면 None."""
        for _label, _door, rx0, rx1, topf, botf in self.room_meta.values():
            if rx0 <= x <= rx1 and topf(x) <= y <= botf(x):
                return rx0, rx1
        return None

    def solid(self, key, parent_body, polygon):
        """충돌 + 광원차단 한 쌍 (시각은 별도로 추가)."""
        self.node(f'[node name="{key}" type="CollisionPolygon2D" parent="{parent_body}"]\n'
                  f'polygon = {polygon}\n')
        oid = f"Occ_{key}"
        self.occ(oid, polygon)
        self.node(f'[node name="LO_{key}" type="LightOccluder2D" parent="{parent_body}"]\n'
                  f'occluder = SubResource("{oid}")\n')

    def wall(self, key, polygon, body="RoomWalls"):
        """벽 3종 세트: 충돌 WC_ + 시각 WV_(WallGlow) + 광원차단 LO_WC_.

        가로 벽에는 **앞면**(WF_)을 하나 더 낸다(#268). 위에서 내려다본 16px 띠
        하나만 그리면 두께만 있고 높이가 없어 건축 도면처럼 보인다. 아래쪽에
        면을 덧그리면 벽이 서 있는 것으로 읽힌다.

        앞면에는 **충돌만** 붙는다(`WB_`, `WallBases`) — 없으면 캡슐이 앞면을 지나
        벽 띠까지 올라가 머리가 벽 윗변 위로 나간다(`WALL_FACE` 주석). 광원
        차단체는 16px 띠에만 있어서 시야 판정은 그대로다. 세로 벽에는 그리지
        않는다(탑다운에서 앞면이 보이는 것은 시선과 마주 보는 가로 벽뿐이다).
        """
        self.solid(f"WC_{key}", body, polygon)
        self.poly2d(f"WV_{key}", "Structures", C_WALL, polygon)
        nums = [float(v) for v in
                polygon[polygon.index("(") + 1:polygon.rindex(")")].split(",")]
        xs, ys = nums[0::2], nums[1::2]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if w > h * 1.5:                       # 가로 벽만
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            # 3단으로 나눈다 — 윗변 하이라이트 / 앞면 / 바닥에 닿는 그림자.
            # 면 하나만 두면 밝기가 같은 띠 두 개라 여전히 납작해 보인다(#271).
            self.poly2d(f"WH_{key}", "Structures", C_WALL_TOP,
                        rect(x0, y0, x1, y0 + 3))
            self.wall_face(f"WF_{key}", x0, x1, y1, y1 + WALL_FACE - 4)
            self.poly2d(f"WS_{key}", "Structures", C_WALL_SHADOW,
                        rect(x0, y1 + WALL_FACE - 4, x1, y1 + WALL_FACE))
            # 앞면 충돌. `RoomWalls`가 아니라 따로 둔 몸이라 상호작용 표시의
            # 시야 광선(interact_marks.gd의 RAY_PASS)이 뚫고 지나간다.
            self.node(f'[node name="WB_{key}" type="CollisionPolygon2D" parent="WallBases"]\n'
                      f'polygon = {rect(x0, y1, x1, y1 + WALL_FACE)}\n')

    def wall_face(self, name, x0, x1, y0, y1):
        """가로 벽 앞면(#727) — 외부 그림(크림색 벽 + 초록 징두리)을 붙인다.

        바닥과 달리 UV를 **가로만 월드 좌표**로 두고 세로는 앞면 높이에 맞춘다
        (`0 ~ 그림 높이`). 세로까지 월드 좌표면 벽마다 y가 달라 징두리가 위아래로
        어긋나 잘려 들어간다. 그림이 없으면 예전 단색 앞면으로 돌아간다.
        """
        if WALL_FACE_ART not in EXT_SIZES:
            self.poly2d(name, "Structures", C_FACE, rect(x0, y0, x1, y1))
            return
        _, th = EXT_SIZES[WALL_FACE_ART]
        self.node(f'[node name="{name}" type="Polygon2D" parent="Structures"]\n'
                  f'texture = ExtResource("ext_{WALL_FACE_ART}")\n'
                  f"uv = {poly((x0, 0), (x1, 0), (x1, th), (x0, th))}\n"
                  f"color = {WALL_FACE_TINT}\n"
                  f"polygon = {rect(x0, y0, x1, y1)}\n")

    def prop(self, key, polygon, color):
        """방 안 집기: 충돌 PC_ + 시각 PV_ 한 쌍.

        벽(WC_/LO_)과 달리 광원 차단체를 달지 않는다. 책상·선반은 사람 키보다
        낮다는 설정이고, 차단체를 달면 방마다 그림자가 갈라져 조명 튜닝(#74)이
        전부 흔들린다. verify_scenes의 벽↔차단체 1:1 검사도 접두사로 구분한다.
        """
        self.node(f'[node name="PC_{key}" type="CollisionPolygon2D" parent="PropBodies"]\n'
                  f'polygon = {polygon}\n')
        self.poly2d(f"PV_{key}", "Props", color, polygon)
        self.prop_rects.append((key, _poly_box(polygon), color))

    def tall_prop(self, key, visual, foot, color):
        """키 큰 집기(#721): 그림 `PW_`(벽 앞면 위로 겹친다) + 바닥 부분 충돌 `PC_`.

        3/4 시점 그림의 사물함·책장은 키가 커서 그림 전체를 충돌로 잡으면 복도가
        막힌다. RPG Maker처럼 **윗부분은 벽 앞면 위에 겹쳐 그리고** 바닥에 닿는
        부분만 막는다. 그림은 벽(`Structures`)보다 **뒤에** 선언된 `TallProps`에
        넣어야 앞면 위에 그려진다. `verify_props`는 PW_↔PC_ 짝을 가로 범위와 아래
        끝으로 맞춰 본다(폴리곤이 같을 필요는 없다).
        """
        self.node(f'[node name="PC_{key}" type="CollisionPolygon2D" parent="PropBodies"]\n'
                  f'polygon = {rect(*foot)}\n')
        self.poly2d(f"PW_{key}", "TallProps", color, rect(*visual))
        self.prop_rects.append((key, tuple(foot), color))

    def window_light(self, key, x, y, room):
        """창으로 드는 달빛 — 진짜 광원(#274).

        `Lights`(Node2D, 씬 루트)에 둔다. **WallGlow에 두면 안 된다** —
        CanvasLayer는 별도 캔버스라 그 안의 광원은 아래 레이어의 바닥·집기를
        못 비춘다.

        그림자를 켜야 벽(LO_)에 막혀 옆 방·복도로 새지 않는다. 광원은 화면
        밖이면 컬링되므로 층당 서른 개를 달아도 카메라(1600x900)에 드는 것은
        대여섯 개뿐이다.
        """
        self.node(NL.join([
            f'[node name="WinLight_{key}" type="PointLight2D" parent="Lights/Room_{room}"]',
            f"position = Vector2({x:.1f}, {y:.1f})",
            f"color = {C_MOON_LIGHT}",
            f"energy = {MOON_ENERGY}",
            "shadow_enabled = true",
            "shadow_filter = 1",
            "shadow_filter_smooth = 4.0",
            'texture = SubResource("GradientTexture2D_moon")',
            f"texture_scale = {MOON_SCALE}",
            ""]))
    def room_lights(self, key, x0, y0, x1, y1, always_on=False):
        """방 창문 달빛을 묶는 Area2D(#292). 평소에는 꺼져 있다.

        광원을 늘 켜 두면 **닫힌 문 너머 방 안이 다 보인다** — Godot 2D에는
        시야 판정이 없어서, 켜진 자리는 플레이어가 어디 있든 화면에 그려진다.
        벽·문짝 차단체는 빛이 방 밖으로 새는 것만 막는다.

        방 감지에 `CollisionPolygon2D`를 쓰면 안 된다 — `verify_props`가
        `PropBodies` 밖의 모든 폴리곤 충돌을 **벽**으로 세고
        `verify_floor_reach`가 그것을 막힌 것으로 봐서 방이 통행 불가가 된다.
        """
        sid = f"RectangleShape2D_room_{key}"
        self.rect_shapes.append((sid, f"Vector2({n(x1 - x0)}, {n(y1 - y0)})"))
        self.node(NL.join([
            f'[node name="Room_{key}" type="Area2D" parent="Lights"]',
            "collision_layer = 0",
            "collision_mask = 1",
            'script = ExtResource("7_roomlights")',
            # 늘 켜 두는 방(#498) — 1층 현관 로비뿐이다.
            *(["always_on = true"] if always_on else []),
            "",
            f'[node name="Zone" type="CollisionShape2D" parent="Lights/Room_{key}"]',
            f"position = Vector2({n((x0 + x1) / 2)}, {n((y0 + y1) / 2)})",
            f'shape = SubResource("{sid}")',
            ""]))
    def mark(self, owner, x, y, color, size=7.0):
        """상호작용 표시(#301). 임자 이름을 붙여 `WallGlow/Marks`에 낸다.

        **어둠을 받으면 안 되므로 CanvasLayer 안에 둔다** — 레이어 0에 두면
        손전등이 정확히 그 위를 비출 때만 보인다. 대신 늘 보이게 되므로
        `interact_marks.gd`가 거리로 껐다 켠다(#292와 같은 이유).

        이름이 `Mark_<임자>`인 것은 규약이다 — 주웠거나 열려서 임자가 사라지면
        표시도 같이 꺼져야 하는데, 그쪽 스크립트를 건드리지 않으려고 이름으로
        찾는다.
        """
        # 폴리곤을 **원점 기준**으로 내고 자리는 position에 준다. 다른 노드처럼
        # 절대 좌표로 내면 노드의 global_position이 (0,0)이라 거리 계산이 전부
        # 빗나가 표시가 하나도 안 켜진다.
        self.node(NL.join([
            f'[node name="Mark_{owner}" type="Polygon2D" parent="WallGlow/Marks"]',
            f"position = Vector2({n(x)}, {n(y)})",
            "z_index = 5",
            f"color = {color}",
            f"polygon = {poly((0, -size), (size, 0), (0, size), (-size, 0))}",
            ""]))

    def examine(self, key, x, y, prompt, message):
        """집기 조사 대상(#301) — 진행에 영향 없는 분위기용."""
        self.node(NL.join([
            f'[node name="{key}" type="Area2D" parent="."]',
            f"position = Vector2({n(x)}, {n(y)})",
            "collision_layer = 2",
            "collision_mask = 0",
            'script = ExtResource("3_interactable")',
            f"interact_priority = {EXAMINE_PRIORITY}",
            f'message = "{message}"',
            f'prompt_text = "{prompt}"',
            "",
            f'[node name="Zone" type="CollisionShape2D" parent="{key}"]',
            'shape = SubResource("RectangleShape2D_exam_zone")',
            ""]))
        self.mark(key, x, y, C_MARK_FLAVOR, 5.0)

    def window_probe(self, key, x, y, message):
        """창가 조사(E) — 방마다 하나.

        창마다 달면 층당 서른 개가 되는데, `_find_interactable`는 겹친 것 중
        **아무거나** 돌려주므로 창문이 단서를 가로챌 수 있다.
        """
        name = f"Window_{key}"
        self.node(NL.join([
            f'[node name="{name}" type="Area2D" parent="."]',
            f"position = Vector2({x:.1f}, {y:.1f})",
            "collision_layer = 2",
            "collision_mask = 0",
            'script = ExtResource("3_interactable")',
            f'message = "{message}"',
            'prompt_text = "창밖 보기"',
            "",
            f'[node name="{name}Zone" type="CollisionShape2D" parent="{name}"]',
            'shape = SubResource("RectangleShape2D_window_zone")',
            ""]))

    def wall_decor(self, key, polygon, color):
        """벽면에 붙는 장식 — WallGlow 안이라 어둠을 받지 않고 벽 위에 그려진다.

        Props(레이어 0)에 두면 CanvasLayer인 WallGlow의 벽 시각이 덮어
        아예 안 보인다(#234와 같은 함정).
        """
        self.poly2d(f"WD_{key}", "Structures", color, polygon, z=1)

    def floor_mark(self, key, polygon, color):
        """방 바닥 표시 — 방 바닥 위, 집기 아래. 가구 밑에 깔리는 것이 정상이라

        장식(PD_)으로 내면 verify_props가 집기와 겹쳤다고 잡는다. 바닥에
        그리는 것과 벽·가구에 붙는 것은 레이어가 달라야 한다.
        """
        self.poly2d(f"FM_{key}", "RoomMarks", color, polygon)

    def ground(self, key, polygon, color):
        """바닥 구역 — Rooms보다 먼저 선언되는 Ground 아래. 충돌 없음."""
        self.poly2d(f"G_{key}", "Ground", color, polygon)

    def decor(self, key, polygon, color):
        """벽에 붙는 장식 — 충돌체가 없다(칠판·게시판).

        통행에 전혀 영향을 주지 않으므로 도달성·순찰 검사가 흔들릴 걱정 없이
        복도와 교실에 정보를 더할 수 있다. PC_/PV_와 접두사를 나눠서
        verify_props가 짝 검사에서 제외한다.
        """
        self.poly2d(f"PD_{key}", "Props", color, polygon)
        self.decor_rects.append(_poly_box(polygon))

    def overlay(self, key, polygon, color):
        """집기 위에 놓이는 소품 — 충돌 없음(책상 위 교과서, 선반의 책).

        장식(PD_)과 접두사를 나눈다. PD_는 집기와 겹치면 안 되지만 PT_는
        겹치는 게 정상이고, 대신 어느 집기 안에 온전히 들어가야 한다.
        """
        self.poly2d(f"PT_{key}", "Props", color, polygon)
        self.overlay_rects.append(_poly_box(polygon))

    def label(self, name, text, cx, cy):
        # 주의: offset은 실수 하나여야 한다. 예전엔 f"{n(v)}.0" 이라 폭이 소수인 층에서
        # "92.4.0" 같은 깨진 값이 나왔다(#159 라벨 미표시 원인).
        # 부모는 WallGlow — 어둠(CanvasModulate) 곱연산을 받지 않아야 읽힌다(#117·#130과 동일).
        self.node(f'[node name="L_{name}" type="Label" parent="WallGlow/Labels"]\n'
                  f'offset_left = {cx - 110:.1f}\noffset_top = {cy - 16:.1f}\n'
                  f'offset_right = {cx + 110:.1f}\noffset_bottom = {cy + 16:.1f}\n'
                  f'theme_override_colors/font_color = Color(0.78, 0.81, 0.88, 1)\n'
                  f'theme_override_colors/font_outline_color = Color(0, 0, 0, 1)\n'
                  f'theme_override_constants/outline_size = 4\n'
                  f'theme_override_font_sizes/font_size = 22\n'
                  f'text = "{text}"\nhorizontal_alignment = 1\n')

    def render(self, ext):
        steps = (len(ext) + len(self.subs) + len(self.rect_shapes)
                 + len(self.raw_subs) + 1)
        out = [f"[gd_scene load_steps={steps} format=3]\n"]
        for e in ext:
            out.append(e)
        out.append("")
        for sid, size in self.rect_shapes:
            out.append(f'[sub_resource type="RectangleShape2D" id="{sid}"]\nsize = {size}\n')
        for oid, p in self.subs:
            out.append(f'[sub_resource type="OccluderPolygon2D" id="{oid}"]\npolygon = {p}\n')
        out.extend(self.raw_subs)
        out.append("")
        out.extend(self.nodes)
        return "\n".join(out)


# 창밖 묘사(#274) — 층마다 셋을 돌려 쓴다. 방 이름으로 고르므로 재생성해도
# 같은 방에 같은 대사가 붙는다.
WINDOW_LINES = {
    1: [
        '운동장이 내려다보인다. 가로등 하나만 켜져 있고 그 아래엔 아무도 없다.',
        '정문 쪽 유리다. 철문이 반쯤 열린 채 바람에 삐걱인다. 그 너머 도로는 텅 비었다.',
        '화단 흙이 한 군데만 파였다가 다시 덮여 있다. 옆에 삽이 기대 서 있다.',
    ],
    2: [
        '창틀에 먼지가 두껍게 앉았다. 손자국 하나가 안쪽에서 찍혀 있다.',
        '유리에 복도가 비친다. 뒤를 돌아봤지만 아무도 없다.',
        '빗물 자국 사이로 운동장 트랙이 보인다. 흰 선이 반쯤 지워져 있다.',
    ],
    3: [
        '운동장 구석, 가로등 하나가 꺼졌다 켜지기를 되풀이한다.',
        '창문이 3cm쯤 열려 있다. 바람이 들어오는데 커튼은 흔들리지 않는다.',
        '유리에 금이 가 있다. 밖에서 뭔가 부딪친 자국이다. 여기는 3층인데.',
    ],
    4: [
        '여기서는 담장 너머 도로까지 보인다. 차가 한 대도 지나가지 않는다.',
        '창문이 못으로 박혀 있다. 새 못이다. 머리에 아직 광이 남아 있다.',
        '옥상 물탱크 그림자가 운동장에 길게 누워 있다. 그 끝이 조금씩 움직인다.',
    ],
    5: [
        '옥상으로 이어지는 계단참 창이다. 유리에 손자국이 안쪽에서 찍혀 있다.',
        '학교에서 제일 높은 창이다. 운동장 조명이 전부 꺼져 있다.',
        '창밖으로 비상계단이 보인다. 난간에 교복 재킷 하나가 걸려 있다.',
    ],
}


def window_text(floor_no, key):
    lines = WINDOW_LINES.get(floor_no) or WINDOW_LINES[2]
    return lines[sum(ord(c) for c in key) % len(lines)]


def add_lights_root(sc):
    """창문 광원이 들어갈 `Lights`와 달빛 그라디언트를 낸다(#274).

    씬 골격에서 부른다. 광원은 그려지는 것이 아니라 다른 것을 밝히므로
    선언 순서(레이어)와 무관하다 — 다만 자식보다 먼저 있어야 한다.
    """
    sc.node(NL.join(['[node name="Lights" type="Node2D" parent="."]', '']))
    sc.raw_subs.append(NL.join([
        '[sub_resource type="Gradient" id="Gradient_moon"]',
        'offsets = PackedFloat32Array(0, 0.5, 1)',
        'colors = PackedColorArray(1, 1, 1, 1, 1, 1, 1, 0.35, 1, 1, 1, 0)',
        '']))
    sc.raw_subs.append(NL.join([
        '[sub_resource type="GradientTexture2D" id="GradientTexture2D_moon"]',
        'gradient = SubResource("Gradient_moon")',
        'width = 512',
        'height = 512',
        'fill = 1',
        'fill_from = Vector2(0.5, 0.5)',
        'fill_to = Vector2(0.5, 0)',
        '']))


# 방 이름 라벨은 **문 쪽에 붙인다**(#490). 방 한가운데 두면 문 앞에서 라벨까지
# 거리가 방 깊이의 절반 + 복도에서 떨어진 만큼이라, 거리로 밝기를 매기는
# `interact_marks`(420px에서 뜨고 300px에서 최대, #307)에 걸려 어느 방인지 못
# 읽는다. 1층 교실은 깊이가 780이 된 뒤로(#479) 문 바로 앞에서도 안 보였다.
LABEL_DOOR_INSET = 120


def label_pos(x0, y0, x1, y1, door):
    """라벨 자리 — 문에서 안쪽으로 LABEL_DOOR_INSET.

    방이 얕아 그 자리가 중심보다 문 반대쪽이 되면 중심에 둔다(라벨이 벽에
    붙지 않게). 문이 없는 방(막힌 공간·도입부)은 중심 그대로다.
    """
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if door == "bottom":
        cy = max(cy, y1 - LABEL_DOOR_INSET)
    elif door == "top":
        cy = min(cy, y0 + LABEL_DOOR_INSET)
    elif door == "left":
        cx = min(cx, x0 + LABEL_DOOR_INSET)
    elif door == "right":
        cx = max(cx, x1 - LABEL_DOOR_INSET)
    return cx, cy


def add_room(sc, key, label, x0, y0, x1, y1, door):
    """축정렬 방: 바닥 + 사방 벽(+문 틈). door in {top,bottom,left,right,None}."""
    sc.rooms[key] = (x0, y0, x1, y1)
    sc.room_meta[key] = (label, door, x0, x1,
                         lambda x, v=y0: v, lambda x, v=y1: v)
    sc.poly2d(key, "Rooms", room_floor(key, label), rect(x0, y0, x1, y1))
    if label:
        sc.label(key, label, *label_pos(x0, y0, x1, y1, door))

    cx = (x0 + x1) / 2
    dl, dr = cx - DOOR / 2, cx + DOOR / 2
    cy = (y0 + y1) / 2
    dt, db = cy - DOOR / 2, cy + DOOR / 2

    if door == "top":
        sc.wall(f"{key}_topL", rect(x0, y0, dl, y0 + T))
        sc.wall(f"{key}_topR", rect(dr, y0, x1, y0 + T))
        sc.poly2d(f"Door_{key}", "WallGlow/Doors", C_DOOR, rect(dl, y0, dr, y0 + T), z=1)
        sc.wall(f"{key}_bot", rect(x0, y1 - T, x1, y1))
    elif door == "bottom":
        sc.wall(f"{key}_top", rect(x0, y0, x1, y0 + T))
        sc.wall(f"{key}_botL", rect(x0, y1 - T, dl, y1))
        sc.wall(f"{key}_botR", rect(dr, y1 - T, x1, y1))
        sc.poly2d(f"Door_{key}", "WallGlow/Doors", C_DOOR, rect(dl, y1 - T, dr, y1), z=1)
    else:   # 막힌 공간: 사방 폐쇄
        sc.wall(f"{key}_top", rect(x0, y0, x1, y0 + T))
        sc.wall(f"{key}_bot", rect(x0, y1 - T, x1, y1))

    if door == "left":
        sc.wall(f"{key}_leftT", rect(x0, y0, x0 + T, dt))
        sc.wall(f"{key}_leftB", rect(x0, db, x0 + T, y1))
        sc.poly2d(f"Door_{key}", "WallGlow/Doors", C_DOOR, rect(x0, dt, x0 + T, db), z=1)
    else:
        sc.wall(f"{key}_left", rect(x0, y0, x0 + T, y1))

    if door == "right":
        sc.wall(f"{key}_rightT", rect(x1 - T, y0, x1, dt))
        sc.wall(f"{key}_rightB", rect(x1 - T, db, x1, y1))
        sc.poly2d(f"Door_{key}", "WallGlow/Doors", C_DOOR, rect(x1 - T, dt, x1, db), z=1)
    else:
        sc.wall(f"{key}_right", rect(x1 - T, y0, x1, y1))


# 계단으로 오갈 수 있는 층 범위 — floor_manager.gd의 MIN_FLOOR/MAX_FLOOR와 맞춘다.
# 위 경계가 3인 것은 4층에 계단이 없기 때문이다(#406) — 3층 계단에 '위층 ▲'
# 표지를 내면 갈 수 없는 곳을 가리킨다.
MIN_FLOOR, MAX_FLOOR = 1, 3
C_ARROW = "Color(0.55, 0.8, 0.85, 1)"


def add_stair_markers(sc, name, x0, y0, x1, y1, floor):
    """계단실 반쪽마다 방향 표시: 왼쪽=위층 ▲ / 오른쪽=아래층 ▼ (기존 규약).
    본편에서 갈 수 없는 방향(4층에서 위, 1층에서 아래)은 표시하지 않는다."""
    mid = (x0 + x1) / 2
    cy = y0 + 104
    s = 26
    for cx, target, up in (((x0 + mid) / 2, floor + 1, True),
                           ((mid + x1) / 2, floor - 1, False)):
        if not (MIN_FLOOR <= target <= MAX_FLOOR):
            continue
        tag = "Up" if up else "Dn"
        if up:
            tri = poly((cx, cy - s), (cx + s * 0.9, cy + s * 0.6), (cx - s * 0.9, cy + s * 0.6))
        else:
            tri = poly((cx, cy + s), (cx + s * 0.9, cy - s * 0.6), (cx - s * 0.9, cy - s * 0.6))
        sc.poly2d(f"Arrow_{name}_{tag}", "Structures", C_ARROW, tri, z=2)
        sc.label(f"{name}_{tag}", f"{target}층", cx, cy + 58)


SCRIPTS = {
    "1_locked_door": "res://scripts/interactions/locked_door.gd",
    "2_pickup": "res://scripts/interactions/pickup_item.gd",
    "3_interactable": "res://scripts/interactions/interactable.gd",
    "4_exit": "res://scripts/interactions/exit_door.gd",
    "4_front_gate": "res://scripts/interactions/front_gate.gd",  # #513 자동 트리거
    "5_hiding": "res://scripts/interactions/hiding_spot.gd",
    "6_sliding": "res://scripts/interactions/sliding_door.gd",
    "7_roomlights": "res://scripts/game/room_lights.gd",
    "8_marks": "res://scripts/game/interact_marks.gd",
    # 9_key는 SPRITE_TEXTURES가 쓴다(단서 스프라이트) — 겹치면 안 된다. 10은 비어 있다(#900).
    "11_floorlink": "res://scripts/interactions/floor_link.gd",
    "12_artintro": "res://scripts/game/art_room_intro.gd",
    "17_proximity": "res://scripts/interactions/proximity_reveal.gd",
    # 13_inkcan·14_beaker도 SPRITE_TEXTURES 쪽이다(#427). 15_eyekey도 그렇다(#438).
}


def text_of(sc):
    return "".join(sc.nodes)


def ext_for(body):
    """실제로 참조된 스크립트·타일만 ext_resource로 선언한다(미사용 선언 방지).

    verify_scenes가 load_steps = ext + sub + 1과 파일 존재를 검사하므로, 참조하지 않는
    타일을 선언해 두면 바로 걸린다.
    """
    out = [f'[ext_resource type="Script" path="{path}" id="{rid}"]'
           for rid, path in SCRIPTS.items() if f'ExtResource("{rid}")' in body]
    out += [f'[ext_resource type="Texture2D" path="{path}" id="{rid}"]'
            for rid, path in {**TEXTURES, **SPRITE_TEXTURES, **obj_texture_paths()}.items()
            if f'ExtResource("{rid}")' in body]
    return out


EXT_LOCKED_DOOR = ('[ext_resource type="Script" '
                   'path="res://scripts/interactions/locked_door.gd" id="1_locked_door"]')
EXT_PICKUP = ('[ext_resource type="Script" '
              'path="res://scripts/interactions/pickup_item.gd" id="2_pickup"]')

# ── 진행 요소 배치 (#159 P3 / #161 선택지 3: 기획서를 새 맵에 맞게 개정) ──
# 단서 노드의 본문(플래그·메시지·스크립트)은 tools/story_objects.json에 main에서
# 추출해 두고 위치만 새 방으로 옮긴다. 플래그 ID를 유지해야 엔딩 판정이 깨지지 않는다.
# 기획서의 방이 새 도면에 없어 대체한 곳은 주석에 원래 방을 적는다.
PLACEMENT = {
    # 방 선택은 강제 동선(도착 계단 → 그 층 열쇠 → 다음 계단/현관)에서 얼마나
    # 우회해야 하는지로 정한다(#350). 진행에 필요한 것은 +1500px, 스토리 단서는
    # +1700px 이하. **성격이 같은 방으로만 옮긴다** — 문구가 방을 가리키기 때문이다.
    #
    # **1~3층의 단서·열쇠는 여기 없다**(#794) — 판마다 방을 고르므로 아래
    # `CLUE_SITES`가 쥔다. 여기 남은 것은 자리가 곧 연출인 고정물뿐이다.
    # 도입부 4층(#405) — 미술실·준비실. 학생증은 #407에서 송하람 단서를
    # 전부 없애며 빠졌다 — 실종 학생의 훅은 준비실의 소지품 봉투·날짜 벽이 맡는다.
    4: [("ArtRoom", ["KoreanBook", "SiwooPainting"]),
        ("ArtPrep", ["Belongings", "DateWall"])],
    # 수위실 사진 벽(벽에 붙는다)·금고(현관 열쇠)와 현관 문은 고정이다(#794 사용자 결정).
    1: [("JanitorRoom", ["PhotoWall", "JanitorSafe"]),
        # 1층 계단 열쇠는 없앴다(#396) — 자물쇠도 같이 없어서 열 것이 없다.
        # story_objects.json의 StairKey 항목도 #900에서 걷어냈다(git 이력에 있다).
        ("Entrance", ["ExitDoor"]),
        # YardExit + YardGateDoor 폐지(#513)
        ],
}

# ── 판마다 바뀌는 단서·열쇠 자리(#794) ─────────────────────────────
# 층 → [(묶음, [(방, 자리들, 가리키는 말), ...]), ...]. 묶음은 **같이 움직이는
# 노드들**이고(열쇠 보관함과 그 옆 고리의 3층 열쇠), 자리들은 묶음 순서대로다.
# 게임을 새로 시작할 때 `scripts/game/clue_shuffle.gd`가 묶음마다 후보 하나를
# 고르고, 층 씬을 붙이기 전에 노드와 상호작용 표시(`Mark_*`)를 옮긴다.
#
# - **첫 후보가 씬에 굽히는 기본 자리다**(`CLUE_SITE` 환경 변수가 0일 때) —
#   예전 `PLACEMENT`·`POS_OVERRIDE` 자리 그대로라 기본 씬은 예전과 같은 판이다.
# - **집기는 모든 후보 자리를 피한다**(`sc.clue_pts`). 고른 자리만 피하면 다른
#   판에서 단서가 책상 속에 떨어진다. 그래서 후보를 늘리면 그 방 집기가 준다 —
#   벽·구석에 둘 것.
# - 방은 **성격이 맞는 방으로만** 묶는다(끌린 자국은 타일 바닥 화장실, 졸업앨범은
#   창고·교육실·학년부). 방을 가리키던 문구는 장소 중립으로 고쳤다.
# - 가리키는 말(셋째 값)은 다른 단서가 이 자리를 말할 때 쓴다 — 3층 열쇠 보관함
#   점검표가 그 판의 2층 열쇠 방을 가리킨다(`HINT_TARGETS`).
# - 모든 후보를 검사하려면 `python3 tools/verify_clue_sites.py` — 후보 번호마다
#   씬을 다시 굽고 검사 7종을 돌린 뒤 기본 씬으로 되돌린다.
CLUE_SITES = {
    3: [
        # 3층 열쇠(진행 필수) — 2학년부·생활지도부(교무 성격)·3반. 보관함은 벽에 걸리는
        # 물건이라 통로 한가운데가 아니라 벽 앞에 둔다(#814): 3반은 문 쪽 벽 아래,
        # 생활지도부는 왼쪽 벽 앞. 4반 후보는 +3960px라 생활지도부로 바꿨다.
        (["KeyCabinet", "SpareKeyHook"], [
            ("North5", [(1558, 420), (1558, 480)], ""),
            ("North3", [(1100, 505), (1040, 505)], ""),
            ("North4", [(1170, 400), (1170, 460)], ""),
        ]),
        (["NayeonClue"], [
            ("North4", [(1200, 268)], ""),
            ("CareerDept", [(1140, 1252)], ""),
            ("North2", [(640, 280)], ""),
        ]),
        (["CounselRecord"], [
            ("North4", [(1455, 268)], ""),
            ("North1", [(300, 280)], ""),
            ("Class6", [(600, 1350)], ""),
        ]),
        (["JanitorWarning"], [
            ("North5", [(1800, 290)], ""),
            ("CareerDept", [(795, 1460)], ""),
            ("North6", [(2180, 280)], ""),
        ]),
        (["ReportFlyer"], [
            ("CareerDept", [(860, 1250)], ""),
            ("Class6", [(300, 1350)], ""),
            ("North2", [(603, 160)], ""),
        ]),
        # 잉크통(유일한 방어 수단). 진행 필수 후보의 우회 거리는 `verify_clue_sites`가
        # 보고한다 — 기본 자리보다 크게 멀어지지 않게 고른다.
        (["InkCan"], [
            ("StorageR", [(2090, 893.6)], ""),
            ("CareerDept", [(1310, 1460)], ""),
            ("North3", [(978, 160)], ""),
        ]),
        (["ScienceClue"], [
            ("ScienceLab1", [(1990, 1280)], ""),
            ("StorageR", [(2040, 790)], ""),
        ]),
        (["TaehoNote"], [
            ("ScienceLab1", [(2190, 1280)], ""),
            ("North1", [(232, 160)], ""),
            ("StorageR", [(2110, 790)], ""),
        ]),
    ],
    2: [
        # 2층 열쇠(진행 필수). 3층 열쇠 보관함 점검표가 셋째 값을 읽는다. 체육창고도
        # 후보였는데 기본 자리보다 +2500px 돌아가서 2반으로 바꿨다.
        (["HeadKey"], [
            ("StorageR", [(2215, 950)], "2층 창고 적재함"),
            ("North2", [(640, 280)], "2층 2반 교실"),
            ("WomensRoomL", [(1215, 850)], "2층 여자 화장실"),
        ]),
        (["YujinClue"], [
            ("PEDept", [(946.7, 1390.8)], ""),
            ("PEStorage", [(680, 1250)], ""),
            ("North1", [(300, 280)], ""),
        ]),
        (["CrisisManual"], [
            ("PEDept", [(1158, 1391)], ""),
            ("North4", [(1200, 268)], ""),
            ("EduRoom", [(2060, 1290)], ""),
        ]),
        (["HistoryClue"], [
            ("StorageR", [(2000, 950)], ""),
            ("EduRoom", [(2110, 1350)], ""),
            ("North4", [(1455, 268)], ""),
        ]),
        # 끌린 자국은 타일 바닥이라 화장실끼리만.
        (["ShowerMarks"], [
            ("MensRoomL", [(880, 935)], ""),
            ("WomensRoomL", [(1155, 935)], ""),
        ]),
    ],
    1: [
        (["PrincipalLetter"], [
            ("PrincipalRoom", [(1570, 290)], ""),
            ("StaffRoom", [(1200, 480)], ""),
            ("NurseRoom", [(270, 440)], ""),
        ]),
        (["StudentCards"], [
            ("JanitorRoom", [(1520, 800)], ""),
            ("StaffRoom", [(1110, 330)], ""),
            ("PrincipalRoom", [(1460, 470)], ""),
        ]),
        (["JanitorNotebook"], [
            ("JanitorRoom", [(1810, 800)], ""),
            ("Entrance", [(1400, 800)], ""),
            ("NurseRoom", [(410, 440)], ""),
        ]),
    ],
}

# 다른 묶음의 자리를 말하는 단서(#794): (층, 노드) → (층, 묶음 첫 노드).
# 문구 속 **기본 자리(첫 후보)의 가리키는 말**을 그 판에 고른 자리의 말로 바꾼다.
HINT_TARGETS = {(3, "KeyCabinet"): (2, "HeadKey")}

# 후보 자리 둘레에서 집기를 비울 반경(#794). 공용 값(`PROP_CLUE_CLEAR` 76)을 그대로
# 쓰면 후보가 셋인 묶음마다 152px 네모가 방마다 생겨 교실 책상이 20 → 7로 줄었다.
# 단서는 충돌이 없어 그 위로 걸어 지나가므로, 비울 것은 **옆에 서서 E를 누를 자리**뿐이다
# — `verify_props.CLUE_CLEAR`(30)와 같게 둔다. 닿는지는 `verify_clue_sites`가 본다.
SITE_CLEAR = 30

# 씬에 구울 후보 번호. 기본 0(첫 후보). `verify_clue_sites.py`가 바꿔 가며 굽는다.
CLUE_SITE = int(os.environ.get("CLUE_SITE", "0"))


# 영구 봉인 계단(열쇠로도 열리지 않음). 2층 하단 중앙 계단은 그 아래가 1층
# 현관·중앙 구역이라 계단이 내려갈 자리가 없다 — 도면 구조를 지키려고 막는다.
NO_STAIRWELL = {2: {1}, 3: {1}}

# 각 층 계단은 그 층 열쇠로 연다. 열쇠 획득처는 PLACEMENT 참조(한 층 위에서도 얻는다).
#
# **1층은 자물쇠가 없다**(#396). 1층 계단이 여는 것은 1층에서 2층으로 **되돌아
# 올라가는** 길뿐이다 — 2→1층 하강은 2층 열쇠(하단 남자화장실 배수구)로 이미
# 열리고, 1층 도착 지점은 계단실 밖 복도라 갇히지도 않는다. 그래서 `stair_key_1`은
# 강제 동선 어디에도 쓰이지 않으면서 인벤토리 5칸 중 하나를 먹었다
# (#219·#222·#207에서 걷어낸 중복 열쇠와 같은 부류).
# 열쇠만 지우고 자물쇠를 남기면 **열 수 없는 문**이 되어 "이 층 어딘가에 열쇠가
# 있을 것이다" 안내가 거짓말이 되고, 2층에서 놓친 단서를 주우러 되돌아갈 길이
# 막혀 히든 엔딩(#353)이 그 판에서 영구히 닫힌다. 그래서 둘을 함께 없앤다.
# 4층은 계단이 없다 — 도입부라 창문으로 3층에 내려간다(#405).
# 5층은 삭제됐다(프롤로그 자막 전용이라 본편에서 못 갔다).
LOCKED = {2: "stair_key_2", 3: "stair_key_3"}


# 특정 단서의 위치를 방 안 자동 배치 대신 직접 지정한다.
# 현관(ExitDoor)은 바깥으로 나가는 아래쪽 정문 앞에 둬야 안내와 실제 위치가 맞는다.
POS_OVERRIDE = {
    # 1~3층 단서·열쇠의 자리는 `CLUE_SITES`가 쥔다(#794). 예전 자리별 사연
    # (#227·#698·#755·#761·#768·#772)은 그 표의 첫 후보로 옮겨 갔다 — git 이력 참조.
    # 현관 로비 남쪽 외벽 앞(#498, #708). 정문 그림(`Door_FrontGate`) 48px 안쪽.
    (1, "ExitDoor"): (1220, F1_BOT_Y1 - 48),
    # 수위실(1460~1880, 720~1120, 문은 위 x 1615~1725). 사진 벽은 아래쪽(안쪽)
    # 벽에 붙고, 금고는 문에서 가장 먼 구석이다.
    (1, "PhotoWall"): (1560, 1094),
    (1, "JanitorSafe"): (1830, 1070),
    # 4층 창의체험부(750,1520)~(1640,1940) — 자동 배치는 방 한가운데라 대사와 어긋났다(#215).
    # 액자는 "벽에 걸린" 것이므로 아래쪽 벽 안쪽에 붙이고,
    # 상담기록부는 아래에 깐 책상 위(FURNITURE의 DeskCreativeDept)에 올린다.
    (4, "SiwooPainting"): (1350, 1906),
    (4, "CounselRecord"): (1045, 1752),
    # 도입부 4층(#405) — 자동 배치는 방을 균등 분할해서 작업대 위에 떨어진다.
    # 다섯 개 모두 놓일 물건이 정해져 있으므로 자리를 직접 적는다.
    (4, "KoreanBook"): (675, 720),      # 국어책 책상 위
    # 시우 그림은 **학생 그림들과 같은 벽**에 건다 — 혼자 다른 벽에 있으면
    # 단서 표시가 붙은 그것만 액자로 떠 보인다.
    (4, "SiwooPainting"): (800, 846),   # 아래쪽 벽, 학생 그림 사이
    (4, "Belongings"): (1310, 646),     # 준비실 작업대 위
    (4, "DateWall"): (1465, 848),       # 준비실 아래쪽 벽에 적힌 날짜
}

# 방 안 가구(시각 전용). 충돌은 넣지 않는다 — 통행·수위 경로탐색·도달성 검사에
# 영향을 주기 때문. 단서보다 먼저 그려서 아래에 깔린다.
FURNITURE = {
    1: [
        # 교장 책상(#708) — 편지가 그 위에 놓인다. 외부 그림(#716)은 56x25라
        # 2배로 112x50이다.
        ("DeskPrincipal", 1514, 260, 1626, 310, C_X_DESK),
        # 수위실 책상 둘 — 학생증 서랍과 공책이 놓인 자리.
        ("DeskJanitorL", 1490, 776, 1560, 830),
        ("DeskJanitorR", 1770, 776, 1850, 830),
    ],
    # 체육건강부 복사기(#768) — 대응 매뉴얼("인쇄기 옆에 시험 인쇄물") 오른쪽.
    2: [("CopierPE", 1192, 1362, 1244, 1404, C_COPIER)],
    4: [("DeskCreativeDept", 960, 1720, 1130, 1800)],
}
# C_DESK는 위쪽 집기 색 블록에 이미 있다. #215가 여기서 다시 정의하고 있었는데
# 나중 정의가 이겨서 절차적 집기 색이 전부 그 값으로 덮였다.


def add_furniture(sc, floor):
    """단서를 받치는 손배치 가구(시각 전용). add_props의 절차적 집기와 별개다.

    add_props보다 먼저 돌고, 놓은 사각형을 sc.furniture에 남긴다 —
    절차적 집기가 그 위에 겹쳐 깔리지 않게 하려는 것이다.
    """
    items = FURNITURE.get(floor, [])
    if not items:
        return
    sc.node('[node name="Furniture" type="Node2D" parent="."]\n')
    for name, x0, y0, x1, y1, *rest in items:
        sc.poly2d(name, "Furniture", rest[0] if rest else C_DESK, rect(x0, y0, x1, y1))
        sc.furniture.append((x0, y0, x1, y1))

# 열쇠를 주는 오브젝트는 층에 상관없이 "다가가면 획득"으로 통일한다(사용자 요청).
# 원래는 4층 열쇠 2개만 pickup_item(접촉)이고 나머지는 interactable(E 필요)이라
# 층마다 조작이 달랐다. 메시지와 플래그는 그대로 옮긴다.
# KeyCabinet은 #207에서 열쇠 지급을 뗐으므로 여기 들어가지 않는다(E 조사 단서).
# TaehoNote는 #222에서 열쇠 지급을 뗐으므로 여기 들어가지 않는다(E 조사 단서).
# 상호작용 표시(#301)를 물건 자리에서 비켜 내는 예외.
#
# 표시는 기본적으로 물건 위에 얹힌다 — 마름모가 작고(반 7px) 물건이 그보다 커서
# 대개는 가리지 않는다. **그림 자체가 정보인 물건만** 예외다.
#
# 2층 머리(#438·#451): `head_top.png`(52x50)의 눈구멍에 박힌 열쇠가 "이것이 계단
# 열쇠"라는 것을 말하는 유일한 그림인데, 표시가 `WallGlow`(어둠을 안 받는다) +
# `z_index 5`라 그 위에서 가장 밝은 것이 마름모였다. 왼쪽(방 안쪽)으로 비킨다 —
# 머리가 창고 오른쪽 아래 구석(2215, 950)에 있어 오른쪽으로 내면 벽에 가까워지고,
# **표시가 벽·몸 안에 들어가면 시야 광선이 자기 표시를 가려 영영 안 켜진다**(#359).
# 42px은 스프라이트 반폭(26)에 마름모 반폭(7)을 더한 33보다 크다.
# 판마다 자리가 바뀌어도(#794) 오프셋은 같이 따라간다 — 다른 후보(2반 통로·여자
# 화장실 가운데)는 왼쪽이 트여 있다.
MARK_OFFSET = {
    (2, "HeadKey"): (-42, 0),
}

AUTO_PICKUP = {"SpareKeyHook", "HeadKey", "JanitorSafe"}

# 접촉 획득물에 덧붙이는 설정(#459). **`to_pickup`이 `grants_flag`를 `pickup_id`로
# 바꿔 쓰므로**, 곁들여 세우는 플래그는 story_objects.json이 아니라 여기에 적는다.
PICKUP_EXTRA = {
    # 2층 머리: 계단 열쇠를 주면서 조민혁을 찾은 것으로도 쳐 주고(#459), 열쇠를
    # 뽑은 뒤에도 시신은 그 자리에 남긴다 — 문구가 "열쇠를 뽑아 냈다"인데 머리까지
    # 사라지면 말과 화면이 어긋난다.
    "HeadKey": 'grants_flag = "found_jominhyuk"\nkeep_after_pickup = true',
}


def to_pickup(body):
    """interactable(E 조사) 노드를 pickup_item(접촉 획득)으로 바꾼다."""
    if "required_item_id" in body:
        raise SystemExit("조건부 조사 오브젝트는 접촉 획득으로 바꿀 수 없다")
    body = body.replace('script = ExtResource("3_interactable")',
                        'script = ExtResource("2_pickup")')
    body = body.replace("\ngrants_item_id = ", "\nitem_id = ")
    body = body.replace("\ngrants_flag = ", "\npickup_id = ")
    # 접촉 감지: 플레이어 몸(레이어 1)을 이 Area2D가 감지해야 한다
    body = body.replace("collision_layer = 2\ncollision_mask = 0",
                        "collision_layer = 0\ncollision_mask = 1")
    body = re.sub(r"^prompt_text = .*\n", "", body, flags=re.M)
    node = re.search(r'\[node name="(\w+)"', body).group(1)
    # 접촉 획득은 다시 지나가기 쉬우므로 획득 기록이 없으면 층 재방문 때 중복된다.
    if "pickup_id = " not in body:
        body = body.rstrip("\n") + f'\npickup_id = "{node.lower()}_taken"\n'
    extra = PICKUP_EXTRA.get(node)
    if extra:
        body = body.rstrip('\n') + '\n' + extra + '\n'
    return body


# 추가 은신처(#172 후속): 층마다 두 곳씩 더 둔다. 기존 은신처는
# story_objects.json에서 오고, 여기 있는 것은 새로 만드는 것이다.
# 방 안 위쪽(0.3 지점)에 놓아 단서 오브젝트(0.62 지점)와 겹치지 않게 한다.
# 은신처 종류(#324) — 이름 -> (색, 반폭, 반높이). 종류마다 다르게 보여야 한다.
# 예전에는 전부 C_LOCKER 36x52 상자였다: 약품장도 장비함도 화장실 칸도 같은
# 회색 사물함으로 그려졌다.
HIDE_KINDS = {
    "locker":  (C_LOCKER, 18, 26),    # 사물함
    "clean":   (C_CLEAN, 15, 24),     # 청소함
    "chem":    (C_CABINET, 20, 22),   # 약품장
    "files":   (C_SHELF, 22, 20),     # 서류함·적재함
    "gear":    (C_METAL, 24, 24),     # 장비함
    "stall":   (C_STALLDOOR, 20, 28), # 화장실 칸
    "curtain": (C_CURTAIN, 12, 30),   # 커튼 뒤
    "desk":    (C_DESK, 26, 18),      # 교탁·큰 책상 밑
}

# 층 -> [(노드 이름, 방, 종류, 안내, 묘사)]. `story_objects.json`이 층당 3곳을
# 따로 두므로 여기 것을 더하면 층당 8곳쯤 된다(#324).
# 자리를 손으로 잡아야 하는 은신처 — (층, 이름) -> (벽, 세로 비율).
# 벽은 "L"(왼쪽) 또는 "R"(오른쪽). 자동 배치가 집기에 막히는 방만 적는다
# (`verify_hiding_spots`가 계단에서 걸어 닿는지 본다).
# 자리를 손으로 잡아야 하는 은신처 — (층, 이름) -> (벽, 세로 비율).
# **교무실·부서실에는 은신처를 두지 않는다**(#342). `_office`가 양쪽 옆벽을
# 서류 캐비닛 줄로 채우므로 벽에 붙일 자리가 없고, 가운데는 책상 섬이다.
# 억지로 넣으면 `verify_hiding_spots`가 '걸어서 닿을 수 없다'로 잡는다.
HIDE_POS = {
    # 1층(#708). 교장실 오른쪽 벽 위쪽은 책장 자리라 아래로 내린다.
    (1, "HidePrincipal"): ("R", 0.78),
    # 수위실은 단서 넷이 네 구석이라 옆벽 한가운데만 빈다.
    (1, "HideJanitorTools"): ("R", 0.5),
    # 보건실 — 커튼은 왼쪽 벽, 약품장은 오른쪽 벽.
    (1, "HideNurseBed"): ("L", 0.5),
    (1, "HideNurseCabinet"): ("R", 0.5),
}
# 노드 중심을 벽면에서 이만큼 띄운다(#342). **시각은 벽에 붙이고 중심만 띄운다** —
# 도달성 격자가 벽을 플레이어 반경(10)만큼 부풀리므로 중심이 벽에 딱 붙으면
# 부풀린 벽 안에 들어가 `verify_hiding_spots`가 '걸어서 닿을 수 없다'로 잡는다.
HIDE_STANDOFF = 22

EXTRA_HIDING = {
    # 도입부 4층(#405) — 미술실 캐비넷 하나뿐이다. 수위가 문 밖에 섰을 때
    # 숨을 곳이 여기밖에 없어야 프롤로그의 그 장면이 그대로 재현된다.
    # 준비실 적재함(`HidePrepShelf`)은 #838에서 걷어냈다 — 2막의 수위는 늘 이
    # 캐비닛 앞에서 자백하는데 적재함은 1650px 떨어져 있어, 거기 숨으면 수위가
    # 시야 마스크(389px) 밖이라 자막만 흘러갔다.
    4: [("HideArtCabinet", "ArtRoom", "locker", "캐비닛에 숨기",
         "미술실 캐비닛 안. 숨을 참는다. 문틈으로 빛이 지나간다.")],
    3: [("HideClass2", "North2", "locker", "사물함에 숨기",
         "2반 뒤 사물함. 문틈으로 복도가 가늘게 보인다."),
        ("HideClass4", "North6", "clean", "청소함에 숨기",
         "4반 청소함. 대걸레 자루가 어깨를 누른다."),
        ("HideScienceLab1", "ScienceLab1", "chem", "약품장에 숨기",
         "약품장 아래 칸. 시큼한 냄새에 숨이 막힌다."),
        # 진로실이 없어지며(#710) 남쪽 동 6반으로 옮겼다.
        ("HideClass6", "Class6", "locker", "사물함에 숨기",
         "6반 뒤 사물함. 철판 너머로 내 숨소리가 울린다."),
        ("HideNorth3", "North3", "curtain", "커튼 뒤에 숨기",
         "창가 커튼 뒤. 유리에 닿은 등이 서늘하다."),
        ("HideStorageR", "StorageR", "files", "적재함에 숨기",
         "쌓인 상자 사이. 무릎을 끌어안고 앉았다."),
        ("HideMensRoomL", "MensRoomL", "stall", "칸에 숨기",
         "맨 끝 칸. 발을 변기 위로 올렸다."),
        ("HideWomensRoomL", "WomensRoomL", "stall", "칸에 숨기",
         "가운데 칸. 문틈으로 세면대가 보인다.")],
    2: [("HideClass1", "North1", "locker", "사물함에 숨기",
         "1반 뒤 사물함. 안쪽에서 문을 붙잡았다."),
        ("HideClass4", "North5", "clean", "청소함에 숨기",
         "4반 청소함. 세제 냄새가 코를 찌른다."),
        ("HideMensRoomL", "MensRoomL", "stall", "칸에 숨기",
         "맨 안쪽 칸. 타일에 등을 붙이자 서늘하다."),
        ("HideEduRoom", "EduRoom", "locker", "사물함에 숨기",
         "교육실 사물함. 녹슨 경첩 냄새가 난다."),
        ("HideNorth6", "North6", "curtain", "커튼 뒤에 숨기",
         "커튼과 창 사이. 숨을 죽이자 유리가 김으로 흐려진다."),
        ("HidePEStorage", "PEStorage", "gear", "매트 뒤에 숨기",
         "세워 둔 매트 뒤. 곰팡내가 코를 막는다."),
        ("HideWomensRoomL", "WomensRoomL", "stall", "칸에 숨기",
         "가운데 칸. 문틈으로 세면대가 보인다.")],
    # 1층(#708) — 방마다 하나씩(창고는 #755에서 방째 지웠다). 교무실은 `_office`가
    # 옆벽을 캐비닛으로 채우지만 한 자리는 남는다(예전에도 있었다).
    1: [("HideNurseBed", "NurseRoom", "curtain", "침대 커튼 뒤에 숨기",
         "보건실 침대 커튼 뒤. 소독약 냄새가 목에 걸린다."),
        ("HideNurseCabinet", "NurseRoom", "chem", "약품장에 숨기",
         "약품장 아래 칸. 붕대 상자에 무릎이 닿는다."),
        ("HideStaffRoom", "StaffRoom", "files", "서류 캐비닛에 숨기",
         "교무실 캐비닛 사이. 묵은 종이 냄새가 난다."),
        ("HidePrincipal", "PrincipalRoom", "curtain", "커튼 뒤에 숨기",
         "교장실 커튼 뒤. 두꺼운 천이 숨소리를 먹는다."),
        ("HideMensRoom1", "MensRoom1", "stall", "칸에 숨기",
         "남자 화장실 끝 칸. 물 떨어지는 소리만 들린다."),
        ("HideWomensRoom1", "WomensRoom1", "stall", "칸에 숨기",
         "화장실 칸 안. 문고리를 안에서 붙잡았다."),
        ("HideLobbyLocker", "Entrance", "locker", "신발장 뒤에 숨기",
         "현관 신발장 뒤. 유리문으로 든 빛이 발끝에 닿는다."),
        ("HideJanitorTools", "JanitorRoom", "gear", "도구함에 숨기",
         "수위실 도구함 뒤. 기름 냄새가 난다.")],
}


def add_hiding(sc, floor):
    """은신처 Area2D + 종류별 시각 + 상호작용 존을 방 안에 만든다.

    **종류마다 색과 크기가 다르다**(#324). 예전에는 전부 `C_LOCKER` 36x52라
    약품장도 장비함도 화장실 칸도 같은 회색 사물함으로 보였다.
    """
    spots = EXTRA_HIDING.get(floor, [])
    # **방 안에서의 자리는 그 방에 몇 개가 들어가는지로 정한다**(#324). 예전에는
    # 층 전체 목록의 순번으로 나눠서, 층에 은신처를 더하면 **이미 있던 것까지
    # 자리가 밀렸다** — 교무실처럼 집기가 빽빽한 방에서 새 자리가 막혀
    # verify_hiding_spots에 걸렸다.
    per_room = {}
    for spot in spots:
        per_room.setdefault(spot[1], []).append(spot[0])
    for name, room_key, kind, prompt, message in spots:
        if room_key not in sc.rooms:
            raise SystemExit(f"floor{floor}: 은신처 대상 방 {room_key}가 없다")
        x0, y0, x1, y1 = sc.rooms[room_key]
        mates = per_room[room_key]
        j = mates.index(name)
        color, hw, hh = HIDE_KINDS[kind]
        # **벽면에 등을 붙인다**(#342). 예전에는 방 안쪽 30% 높이 허공에 놓여
        # 사물함·청소함·약품장이 놓다 만 상자처럼 보였다 — 전부 벽에 붙는
        # 물건이다. 왼쪽·오른쪽 벽을 번갈아 쓰고 세로 위치만 나눈다.
        side, fy = HIDE_POS.get((floor, name), (None, None))
        if side is None:
            side = "L" if j % 2 == 0 else "R"
        if fy is None:
            # 방 위아래 끝을 피해 가운데 절반에 나눠 세운다 — 모서리에 붙이면
            # 옆벽 집기와 겹치고 도달성도 아슬아슬해진다.
            fy = 0.3 + 0.4 * (j / max(1.0, len(mates) - 1.0)) if len(mates) > 1 else 0.5
        lean = -1 if side == "L" else 1     # 시각이 기울어 붙을 방향
        cx = ((x0 + T + hw + HIDE_STANDOFF) if side == "L"
              else (x1 - T - hw - HIDE_STANDOFF))
        cy = y0 + (y1 - y0) * fy
        sc.clue_pts.append((cx, cy))
        sc.node(f'[node name="{name}" type="Area2D" parent="."]\n'
                f'position = Vector2({n(cx)}, {n(cy)})\n'
                f'collision_layer = 2\ncollision_mask = 0\n'
                f'script = ExtResource("5_hiding")\n'
                f'prompt_text = "{prompt}"\nmessage = "{message}"\n')
        # 시각만 벽 쪽으로 밀어 벽면에 딱 붙인다 — 노드 중심은 통행 가능한
        # 자리에 남는다.
        vx = lean * HIDE_STANDOFF
        sc.poly2d(f"{name}Visual", name, color,
                  rect(vx - hw, -hh, vx + hw, hh), z=1)
        sc.node(f'[node name="{name}Zone" type="CollisionShape2D" parent="{name}"]\n'
                f'shape = SubResource("RectangleShape2D_key_zone")\n')
        # 은신처는 청록 — 쫓길 때 눈으로 바로 찾아야 한다(#301).
        sc.mark(name, cx, cy, C_MARK_HIDE)


# 단서 그림(#723) — 단서 이름 → 외부 그림. `story_objects.json`의 `<이름>Visual`
# 노드를 이 그림의 Sprite2D로 갈아 끼운다(본문·플래그는 그대로). 예전에는 종이류
# 단서 11개가 전부 같은 공책 그림(`note.png`, #900에서 삭제)이라 그림으로는 무슨 단서인지 안
# 갈렸고, 국어책·시우 그림·소지품 봉투·날짜 벽·사진 벽은 단색 도형이었다.
# 여기 없는 단서(열쇠·잉크통·비커·머리·열쇠 보관함·끌린 자국)는 그대로다.
CLUE_ART = {
    "KoreanBook": "hs_book_purple",
    "SiwooPainting": "painting_dark",
    "Belongings": "hs_bag_spilled",
    "DateWall": "hs_calendar",
    "NayeonClue": "hs_papers_pile",
    "CounselRecord": "hs_books_green",
    "JanitorWarning": "book_closed",
    "ReportFlyer": "hs_memo_grey",
    "TaehoNote": "hs_note_small",
    "YujinClue": "hs_paper_crumpled",
    "CrisisManual": "books_pile",
    "HistoryClue": "hs_book_open",
    "PrincipalLetter": "hs_papers_two",
    "PhotoWall": "hs_frame_map",
    "StudentCards": "hs_id_card",
    "JanitorNotebook": "hs_notebook",
}
# 단서는 **2배**로 놓는다 — 찾을 것이라 눈에 띄어야 한다. 1배면 책(13x17)이
# 책상 그림 위의 점 하나라, "3층 열쇠가 안 보인다"(#698)가 단서마다 되풀이된다.
# 자체 가구 그림(`furniture/`)은 원래 2배라 그대로 맞는다.
CLUE_ART_SCALE = 2


def _clue_visual(name):
    """단서 시각 노드 — 외부 그림 Sprite2D. 부모(단서 Area2D) 자리 한가운데에 선다."""
    art = CLUE_ART[name]
    if art not in EXT_SIZES:
        raise SystemExit(f"단서 그림 {art}.png가 없다 — tools/gen_furniture_sprites.py·import_ext_sprites.py를 돌렸는가")
    return (f'[node name="{name}Visual" type="Sprite2D" parent="{name}"]\n'
            "z_index = 1\n"
            "texture_filter = 1\n"
            f'texture = ExtResource("ext_{art}")\n'
            f"scale = Vector2({CLUE_ART_SCALE}, {CLUE_ART_SCALE})\n")


def add_story(sc, floor):
    """추출해 둔 단서 노드를 방 안에 배치. 본문은 그대로, position만 새 좌표."""
    data = json.loads((pathlib.Path(__file__).parent / "story_objects.json").read_text())
    nodes = data[str(floor)]
    for room_key, names in PLACEMENT.get(floor, []):
        if room_key not in sc.rooms:
            raise SystemExit(f"floor{floor}: 배치 대상 방 {room_key}가 없다")
        x0, y0, x1, y1 = sc.rooms[room_key]
        for i, name in enumerate(names):
            if (floor, name) in POS_OVERRIDE:
                cx, cy = POS_OVERRIDE[(floor, name)]
            else:
                cx = x0 + (i + 1) * (x1 - x0) / (len(names) + 1)
                cy = y0 + (y1 - y0) * 0.62  # 라벨(중앙)과 겹치지 않게 아래쪽
            _emit_story(sc, floor, nodes, name, cx, cy)
    # 판마다 바뀌는 자리(#794). 씬에는 `CLUE_SITE`번 후보를 굽고, **집기는 모든
    # 후보를 피하게** 전부 `clue_pts`에 넣는다 — 런타임이 다른 후보로 옮겨도
    # 단서가 책상 속에 떨어지지 않게.
    for names, sites in CLUE_SITES.get(floor, []):
        for room_key, pts, _hint in sites:
            if room_key not in sc.rooms:
                raise SystemExit(f"floor{floor}: {names[0]} 후보 방 {room_key}가 없다")
            if len(pts) != len(names):
                raise SystemExit(f"floor{floor}: {names[0]} 후보 {room_key}의 자리 수가 묶음과 다르다")
            x0, y0, x1, y1 = sc.rooms[room_key]
            for (px, py) in pts:
                if not (x0 < px < x1 and y0 < py < y1):
                    raise SystemExit(f"floor{floor}: {names[0]} 후보 ({px}, {py})가 {room_key} 밖이다")
                sc.clue_pts.append((px, py))
                sc.clue_clear[(px, py)] = SITE_CLEAR
        _room, pts, _hint = sites[CLUE_SITE % len(sites)]
        for name, (cx, cy) in zip(names, pts):
            _emit_story(sc, floor, nodes, name, cx, cy, clear=False)


def _emit_story(sc, floor, nodes, name, cx, cy, clear=True):
    if name not in nodes:
        raise SystemExit(f"floor{floor}: 단서 노드 {name}를 찾을 수 없다")
    body = re.sub(r"^position = Vector2\([^)]*\)$",
                  f"position = Vector2({n(cx)}, {n(cy)})",
                  nodes[name]["body"], count=1, flags=re.M)
    if clear:
        sc.clue_pts.append((cx, cy))
    # 진행에 필요한 것은 호박색으로 눈에 띄게(#301).
    # 그림이 곧 정보인 물건은 표시를 옆으로 비킨다(#501) — 자리만 옮기고
    # 크기·색·거리 규칙은 그대로다. `clue_pts`에는 **물건 자리**를 넣는다:
    # 집기가 피해야 하는 것은 물건이고 표시는 충돌체가 없다.
    mdx, mdy = MARK_OFFSET.get((floor, name), (0, 0))
    sc.mark(name, cx + mdx, cy + mdy, C_MARK_KEY)
    if name in AUTO_PICKUP:
        body = to_pickup(body)
    sc.node(body if body.endswith("\n") else body + "\n")
    for kid in nodes[name]["kids"]:
        if name in CLUE_ART and kid.startswith(f'[node name="{name}Visual"'):
            kid = _clue_visual(name)
        # 공책 그림(`10_note`)은 #900에서 지웠다 — story_objects.json의 종이류 단서
        # `Visual`이 아직 그것을 가리키므로 `CLUE_ART`가 갈아 끼우지 않으면 멈춘다.
        if 'ExtResource("10_note")' in kid:
            raise SystemExit(f"floor{floor}: {name}Visual이 지운 공책 그림(10_note)을 "
                             "가리킨다 — CLUE_ART에 그림을 줄 것(#900)")
        sc.node(kid if kid.endswith("\n") else kid + "\n")


def clue_sites_gd():
    """런타임 후보 표 `scripts/game/clue_sites.gd`(#794). 생성물이다."""
    out = ["## 생성물 — tools/gen_floors.py가 `CLUE_SITES`에서 쓴다. 손으로 고치지 말 것(#794).",
           "##",
           "## 층 → 묶음 목록. 묶음마다 함께 움직이는 노드(`nodes`)와 후보 자리(`sites`)가",
           "## 있고, 자리마다 방 키·노드 자리(`pos`)·상호작용 표시 자리(`mark`)·가리키는 말(`hint`).",
           "## 첫 후보가 씬에 구워진 기본 자리다. 고르기·적용은 `clue_shuffle.gd`.",
           "extends RefCounted", "", "const SITES := {"]
    for fl in sorted(CLUE_SITES, reverse=True):
        out.append(f"\t{fl}: [")
        for names, sites in CLUE_SITES[fl]:
            out.append("\t\t{")
            out.append("\t\t\t\"nodes\": [%s]," % ", ".join(f'"{x}"' for x in names))
            out.append("\t\t\t\"sites\": [")
            for room, pts, hint in sites:
                pos = ", ".join(f"Vector2({n(x)}, {n(y)})" for x, y in pts)
                marks = []
                for name, (x, y) in zip(names, pts):
                    dx, dy = MARK_OFFSET.get((fl, name), (0, 0))
                    marks.append(f"Vector2({n(x + dx)}, {n(y + dy)})")
                out.append(f'\t\t\t\t{{"room": "{room}", "hint": "{hint}", '
                           f'"pos": [{pos}], "mark": [{", ".join(marks)}]}},')
            out.append("\t\t\t],")
            out.append("\t\t},")
        out.append("\t],")
    out.append("}")
    hints = ", ".join(f'"{tn}": [{tf}, "{gf}", "{gn}"]'
                      for (tf, tn), (gf, gn) in sorted(HINT_TARGETS.items()))
    out += ["", "## 다른 묶음의 자리를 말하는 단서: 노드 → [그 노드의 층, 대상 층, 대상 묶음 첫 노드].",
            "## 문구 속 대상의 **첫 후보 hint**를 그 판에 고른 후보의 hint로 바꾼다.",
            "const HINT_TARGETS := {" + hints + "}", ""]
    return "\n".join(out)


def add_stair_locks(sc, floor, key_id, stairwells):
    """계단 입구 자물쇠. 한 층의 계단 전부를 열쇠 하나로 연다(기존 규약).

    **`NO_STAIRWELL`에 든 자리는 아무 노드도 내지 않는다**(#400 → #398). 예전에는
    콘크리트 배리어 + "계단 살펴보기" 조사 + 흐린 표시를 냈는데, 배리어 시각이
    `WallGlow/Doors`에 있어(#359) 어둠·손전등을 받지 않아서 **캄캄한 복도에
    회색 문 한 짝만 떠 있었다.** #400에서 입구를 벽으로 이었고, #398에서 계단실
    자체를 없앴으므로 이제 막을 것이 없다.

    **배리어 시각은 `WallGlow/Doors`에 낸다**(#359). #307에서 벽·계단 시각을
    레이어 0으로 내렸고 #318에서 **문만** 되돌렸는데, 계단 자물쇠가 그 되돌림에서
    빠져 있었다 — 손전등이 정확히 비출 때만 보여서 복도에서 계단을 찾을 수 없었다.
    게임에서 가장 중요한 문이 유일하게 안 보이는 문이었다."""
    sealed = NO_STAIRWELL.get(floor, set())
    tags = ["SU", "SD"][:len(stairwells)]
    sc.node('[node name="StairLocks" type="Node2D" parent="."]\n')

    visual_paths = []
    for i, (tag, (x0, y0, x1, y1)) in enumerate(zip(tags, stairwells)):
        if i in sealed:
            continue
        mid = (x0 + x1) / 2
        bar = rect(mid - DOOR, y0, mid + DOOR, y0 + T)
        sc.node(f'[node name="{tag}Barrier" type="StaticBody2D" parent="StairLocks"]\n')
        sc.solid(f"{tag}BarrierCollision", f"StairLocks/{tag}Barrier", bar)
        sc.poly2d(f"{tag}BarrierVisual", "WallGlow/Doors", C_LOCK, bar, z=2)
        # #318로 `WallGlow/<이름>`이 `WallGlow/Doors/<이름>`이 됐는데 이 경로가
        # 따라가지 않아, 자물쇠를 열어도 **반대쪽 배리어 그림이 남았다**(#359).
        # get_node_or_null이라 조용히 실패해서 CI가 못 잡는다.
        visual_paths.append(f'NodePath("../WallGlow/Doors/{tag}BarrierVisual")')

    open_tags = [tg for i, tg in enumerate(tags) if i not in sealed]
    for i, (tag, (x0, y0, x1, y1)) in enumerate(zip(tags, stairwells)):
        mid = (x0 + x1) / 2
        if i in sealed:
            continue
        removes = [f'NodePath("../{o}Lock")' for o in open_tags if o != tag] + visual_paths
        sc.node(
            f'[node name="{tag}Lock" type="Area2D" parent="."]\n'
            f'position = Vector2({n(mid)}, {n(y0 + T / 2)})\n'
            f'collision_layer = 2\ncollision_mask = 0\n'
            f'script = ExtResource("1_locked_door")\n'
            f'required_item_id = "{key_id}"\n'
            f'locked_message = "계단 입구가 잠겨 있다. 이 층 어딘가에 열쇠가 있을 것이다."\n'
            f'open_message = "계단 자물쇠를 열었다."\n'
            f'barrier_path = NodePath("../StairLocks")\n'
            f'prompt_text = "계단 열기"\n'
            f'door_id = "stairs_f{floor}_unlocked"\n'
            f'consume_key = true\n'
            f'also_remove_paths = Array[NodePath]([{", ".join(removes)}])\n')
        sc.node(f'[node name="{tag}LockZone" type="CollisionShape2D" parent="{tag}Lock"]\n'
                f'shape = SubResource("RectangleShape2D_stair_zone")\n')
        # 잠긴 문이므로 호박색이다(#301의 색 규약). 계단만 표시가 없었다.
        #
        # **배리어 안이 아니라 복도 쪽에 둔다.** 표시는 시야를 요구하는데(#343)
        # 광선이 배리어 몸(StairLocks의 StaticBody2D)에 막혀 자기 표시를 가린다 —
        # 자물쇠 Area2D와 같은 자리(y0 + T/2)에 두면 영영 안 켜진다.
        sc.mark(f"{tag}Lock", mid, y0 - 24, C_MARK_KEY, 9.0)


def add_stairwell(sc, name, x0, y0, x1, y1, sealed=False):
    """계단실: 바닥 + 계단 단 + 난간(좌·우·앞) + 가운데 분할 난간.

    `sealed`면 입구 문 틈을 내지 않고 **한 장의 벽으로 잇는다**(#400). 예전에는
    문 틈을 낸 뒤 `add_stair_locks()`가 콘크리트 배리어로 막았는데, 그 배리어
    시각이 `WallGlow/Doors`에 있어(#359) 어둠·손전등을 받지 않았다 — 주변 벽은
    캄캄한데 봉인 조각만 저절로 밝아져서, 갈 수 없는 곳이 복도에서 가장 눈에
    띄는 문으로 읽혔다. 갈 수 없으면 문이 아니라 벽이어야 한다.
    """
    sc.poly2d(f"Slab_{name}", "Stairwells", C_SLAB, rect(x0, y0, x1, y1))
    for i in range(4):
        yy = y1 - 42 - i * 26
        sc.poly2d(f"Step_{name}_{i+1}", "Stairwells", C_STEP, rect(x0 + 26, yy, x1 - 26, yy + 14))
    mid = (x0 + x1) / 2
    entrance = ([(f"RC_{name}_E", rect(x0, y0, x1, y0 + T))] if sealed else
                [(f"RC_{name}_EL", rect(x0, y0, mid - DOOR, y0 + T)),
                 (f"RC_{name}_ER", rect(mid + DOOR, y0, x1, y0 + T))])
    for key, p in [
        (f"RC_{name}_L", rect(x0, y0, x0 + T, y1)),
        (f"RC_{name}_R", rect(x1 - T, y0, x1, y1)),
        (f"RC_{name}_F", rect(x0, y1 - T, x1, y1)),
    ] + entrance + [
        (f"RC_{name}_M", rect(mid - T / 2, y0 + T, mid + T / 2, y1 - T)),
    ]:
        sc.solid(key, "StairWalls", p)
        sc.poly2d(f"Rail_{name}_{key.split('_')[-1]}", "Structures", C_WALL, p)


# ── 방 내부 집기 · 복도 ──────────────────────────────────────
# 방이 색칠된 빈 사각형이라 문을 열고 들어가도 볼 것이 없었다. 방 종류마다 다른
# 집기를 절차적으로 깐다. 좌표를 손으로 박지 않는 이유는 벽과 같다 — LAYOUT을
# 고치면 방 크기가 바뀌고, 박아 둔 좌표는 그때마다 어긋난다.
#
# 배치가 지켜야 하는 것:
#   1. 방 중심을 비운다 — verify_floor_reach가 방 폴리곤 중심으로 도달성을 본다.
#      교실은 문과 같은 x에 중앙 통로를 내서 이 조건을 자연히 만족시킨다.
#   2. 문 틈 앞을 비운다 — 복도 사물함은 문 양옆으로 CORR_DOOR_PAD를 남긴다.
#      수위 순찰의 문 앞 대기 지점이 여기 잡힌다(verify_janitor_route).
#   3. 단서·은신처 좌표(sc.clue_pts) 주변을 비운다 — 덮으면 조사할 수 없다.
#   4. 벽 안쪽 면에서 띄운다 — 붙이면 플레이어 반경(10)이 끼어 통로가 사라진다.
PROP_EDGE = 32        # 벽 안쪽 면에서 띄우는 거리(일반 방)
PROP_DOOR_PAD = 26    # 문 틈 좌우 여유
PROP_CLUE_CLEAR = 76  # 단서 오브젝트 중심에서 비워 둘 반경
PROP_AISLE_MIN = 34   # 방 중앙 가로 통로 반폭 하한(플레이어 반경 10 + 여유)
PROP_AISLE_MAX = 62
PROP_MIN_W = 34       # 이보다 좁은 자리에는 아무것도 두지 않는다
PROP_MIN_H = 24

# 교실 전용 치수. 학생 자리·교탁 크기는 외부 그림이 정한다(#717 — `hs_student_desk`
# 44x52, `hs_teacher_desk` 47x47). 예전 `CLASS_DESK`·`CLASS_CHAIR`·`CLASS_TEACHER`는
# 상자를 늘리던 값이라 걷어냈다.
CLASS_EDGE = 24       # 교실은 벽 여유를 줄여 책상 열을 하나라도 더 넣는다
CLASS_COL_GAP = 20
# 행 사이 틈. 22였는데 외부 그림 학생 자리(#717)가 예전보다 8px 높아(52) 반쪽마다
# 3행이 2행으로 줄어 교실 책상이 12 → 6이 됐다. 행 사이는 원래 사람이 못 지나는
# 틈이라(통로는 가운데 가로 통로·문 앞 세로 통로·열 사이 한 자리) 좁혀도 된다.
CLASS_ROW_GAP = 10
CLASS_AISLE = 68      # 문과 같은 x에 내는 중앙 통로 폭
CLASS_BOARD_H = 14    # 칠판 두께(장식, 충돌 없음)
CLASS_LOCKER_D = 30   # 뒷벽 사물함 깊이
CLASS_CLEAN_W = 38    # 청소도구함 폭(뒷벽 한쪽 구석)
CLASS_BIN = 24        # 쓰레기통 한 변
CLASS_WALL_DECOR_D = 8   # 옆벽에 붙는 창문·게시판 두께
CLASS_LOCKER_W = 40      # 교실 뒷벽 사물함 폭 — 복도용(58)보다 좁다
CLASS_BACK_PAD = 12      # 뒷벽에서 문 틈 좌우로 남기는 폭
CLASS_DOOR_LANE = 72     # 문에서 가로 통로까지 이어지는 세로 통로 폭
CLASS_WIN_LANE = 20      # 창 쪽 벽과 첫 책상 열 사이 통로(#274)
CLASS_WALK = 46          # 플레이어가 지나갈 수 있는 최소 틈(격자 20px + 여유)
#   문 틈(110)만큼 통째로 비우면 북쪽 교실에서 책상 열 3개 중 3개가 다 걸려
#   문 쪽 절반이 통째로 빈다. 플레이어 반경이 10이라 72면 충분히 지난다.
#   교실은 방 안쪽이라 문 앞 여유가 복도만큼 필요하지 않다. 복도 규격을
#   그대로 쓰면 북쪽 교실(폭 373)에서 양옆 자투리가 24px만 남아 사물함이
#   한 칸도 안 들어갔다.

# 복도 비품
CORR_LOCKER_D = 32
CORR_LOCKER_W = 58
CORR_LOCKER_GAP = 8
CORR_DOOR_PAD = 46    # 문 틈 양옆으로 남기는 폭(수위 대기 지점 확보)
CORR_NOTICE_W = 120   # 사물함이 안 들어간 자리에 붙이는 게시판(장식)
CORR_NOTICE_D = 10
CORR_FIRE = (14, 22)   # 소화기(장식)
CORR_HYDRANT = (44, 16)  # 소화전 함(장식) — 넓은 벽면에만
CORR_WATER = (40, 26)    # 정수기(집기) — 몇 칸에 하나
CORR_MAT = (150, 22)     # 문 앞 발판(장식)
WAINSCOT = 5             # 걸레받이 두께(벽 16 안쪽)
PILASTER = (16, 0)       # 기둥 폭 — 높이는 벽 두께 전체
PILASTER_GAP = 340       # 기둥 간격
CORR_LINE_H = 6       # 바닥 유도선(장식)

# 방 종류 -> (단위 최대 크기, 단위 간격, 색).
# 크기는 최대치다 — 남은 자리가 좁으면 PROP_MIN_* 까지 줄여서 넣는다. 규격을
# 고집하면 화장실·현관처럼 짧은 방이 통째로 비어 버린다.
PROP_SPECS = {
    "office":    ((96, 40), (28, 24), C_DESK),     # 교사 책상
    "computer":  ((54, 36), (22, 22), C_METAL),    # 컴퓨터 책상
    "lab":       ((140, 38), (30, 26), C_DESK),    # 실험대
    # 창고는 나무 상자 더미다(#758). 책장 그림을 깔았더니 체육창고가 도서실로
    # 읽혔다 — 창고에 서는 것은 책이 아니라 짐이다.
    "storage":   ((68, 40), (20, 18), C_CRATE),
    "toilet":    ((58, 44), (20, 16), C_STALL),    # 칸막이
    "entrance":  ((110, 36), (36, 28), C_SHOES),   # 신발장(#763)
    "janitor":   ((96, 40), (28, 24), C_DESK),
    # 보건실 침상(#708) — 세로로 긴 침대를 줄지어 놓는다. 외부 그림(#716)
    # 20x32의 정수 2배 — 자리가 좁으면 `PROP_MIN_*`까지 줄어 찌그러질 수 있다.
    "nurse":     ((40, 64), (34, 30), C_X_BED),
    "hall":      ((84, 40), (30, 26), C_BENCH),    # 탁자
}

# 도달 불가로 남겨야 하는 방에는 집기를 두지 않는다(verify_floor_reach가 확인).
# 집기를 넣지 않는 방. 지금은 없다.
PROP_SKIP = set()


def prop_kind(key, label):
    """방 키·라벨로 집기 종류를 정한다. 라벨 없는 방(막힌 공간)은 제외."""
    if key in PROP_SKIP or not label:
        return None
    if key.startswith(("MensRoom", "WomensRoom")):
        return "toilet"
    if key.startswith("Storage") or key in ("PEStorage", "ArtStorage", "MusicPrep"):
        return "storage"
    if key == "Entrance":
        return "entrance"
    if key == "JanitorRoom":
        return "janitor"
    if key == "NurseRoom":
        return "nurse"
    if key == "PrincipalRoom":
        return "principal"
    if key.startswith("ComputerRoom"):
        return "computer"
    if key.startswith("ScienceLab") or key == "InfoDept":
        return "lab"
    if key == "StaffRoom" or label.endswith("부"):
        return "office"
    if label.endswith("반") or key.startswith(("Class", "Dasan", "North", "EmptyClass")):
        return "classroom"
    return "hall"


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _free_spans(bx0, bx1, by0, by1, keepout, floor_w=PROP_MIN_W):
    """띠와 세로로 겹치는 keepout을 x축에 투영해 남는 가로 구간을 낸다.

    걸리는 칸을 그냥 버리면 문 통로와 단서가 방 가운데를 지나는 방(현관 등)에서
    양쪽 자투리가 규격보다 좁아 통째로 비어 버린다. 먼저 구간을 나눈 뒤 각
    구간에 맞춰 단위를 줄이면 자투리도 쓴다.
    """
    spans = [(bx0, bx1)]
    for kx0, ky0, kx1, ky1 in keepout:
        if ky1 <= by0 or ky0 >= by1:
            continue
        nxt = []
        for sx0, sx1 in spans:
            if kx1 <= sx0 or kx0 >= sx1:
                nxt.append((sx0, sx1))
                continue
            if kx0 > sx0:
                nxt.append((sx0, min(kx0, sx1)))
            if kx1 < sx1:
                nxt.append((max(kx1, sx0), sx1))
        spans = nxt
    return [sp for sp in spans if sp[1] - sp[0] >= floor_w]


def _fill(topf, botf, bx0, bx1, unit, gap, keepout):
    """띠를 단위 크기로 채운다.

    위·아래 경계가 사선일 수 있어(MID_RIGHT·교무실) 열마다 높이를 다시 잰다.
    """
    uw, uh = unit
    gx, gy = gap
    by0 = min(topf(bx0), topf(bx1))
    by1 = max(botf(bx0), botf(bx1))
    if by1 - by0 < PROP_MIN_H:
        return []
    out = []
    for sx0, sx1 in _free_spans(bx0, bx1, by0, by1, keepout):
        avail = sx1 - sx0
        uw_eff = min(uw, avail)
        cols = max(1, int((avail + gx) // (uw_eff + gx)))
        span = cols * uw_eff + (cols - 1) * gx
        ox = sx0 + (avail - span) / 2
        for c in range(cols):
            x = ox + c * (uw_eff + gx)
            top = max(topf(x), topf(x + uw_eff))
            bot = min(botf(x), botf(x + uw_eff))
            if bot - top < PROP_MIN_H:
                continue
            uh_eff = min(uh, bot - top)
            rows = max(1, int((bot - top + gy) // (uh_eff + gy)))
            hgt = rows * uh_eff + (rows - 1) * gy
            oy = top + (bot - top - hgt) / 2
            for r in range(rows):
                y = oy + r * (uh_eff + gy)
                cell = (x, y, x + uw_eff, y + uh_eff)
                if not any(_overlap(cell, k) for k in keepout):
                    out.append(cell)
    return out


def _row(sx0, sx1, y0, y1, uw, gap, keepout):
    """[sx0,sx1]에 폭 uw 단위를 한 줄로 채운다(사물함처럼 벽에 붙는 것)."""
    out = []
    for ax0, ax1 in _free_spans(sx0, sx1, y0, y1, keepout, floor_w=uw * 0.6):
        avail = ax1 - ax0
        uw_eff = min(uw, avail)
        cols = max(1, int((avail + gap) // (uw_eff + gap)))
        span = cols * uw_eff + (cols - 1) * gap
        ox = ax0 + (avail - span) / 2
        for c in range(cols):
            x = ox + c * (uw_eff + gap)
            out.append((x, y0, x + uw_eff, y1))
    return out


def _free_spans_v(by0, by1, bx0, bx1, keepout, floor_h=PROP_MIN_H):
    """_free_spans의 세로판 — keepout을 y축에 투영해 남는 세로 구간을 낸다."""
    spans = [(by0, by1)]
    for kx0, ky0, kx1, ky1 in keepout:
        if kx1 <= bx0 or kx0 >= bx1:
            continue
        nxt = []
        for sy0, sy1 in spans:
            if ky1 <= sy0 or ky0 >= sy1:
                nxt.append((sy0, sy1))
                continue
            if ky0 > sy0:
                nxt.append((sy0, min(ky0, sy1)))
            if ky1 < sy1:
                nxt.append((max(ky1, sy0), sy1))
        spans = nxt
    return [sp for sp in spans if sp[1] - sp[0] >= floor_h]


def _col(x0, x1, sy0, sy1, uh, gap, keepout):
    """[sy0,sy1]에 높이 uh 단위를 한 줄로 세운다(옆벽에 붙는 사물함)."""
    out = []
    for ay0, ay1 in _free_spans_v(sy0, sy1, x0, x1, keepout, floor_h=uh * 0.6):
        avail = ay1 - ay0
        uh_eff = min(uh, avail)
        rows = max(1, int((avail + gap) // (uh_eff + gap)))
        span = rows * uh_eff + (rows - 1) * gap
        oy = ay0 + (avail - span) / 2
        for r in range(rows):
            y = oy + r * (uh_eff + gap)
            out.append((x0, y, x1, y + uh_eff))
    return out


def _spread(a0, a1, size, count, fixed0, fixed1, horizontal=True):
    """[a0,a1]에 최대 count개를 균등 배치한다(창문·게시판 같은 벽 장식).

    규격을 고집하면 좁은 방에서 한 장도 안 걸린다 — 들어가는 만큼으로 개수를
    줄이고, 그래도 안 되면 폭을 줄여 한 장이라도 건다.
    """
    avail = a1 - a0
    n = min(count, int((avail + 20) // (size + 20)))
    if n < 1:
        if avail < 60:
            return []
        n, size = 1, avail - 30
    gap = (avail - n * size) / (n + 1)
    out = []
    for i in range(n):
        v = a0 + gap * (i + 1) + size * i
        out.append((v, fixed0, v + size, fixed1) if horizontal
                   else (fixed0, v, fixed1, v + size))
    return out


def _windows(sc, key, room, ix0, ix1, cy, win_y, count=3):
    """창문 + 커튼 + 달빛 광원 + 창가 조사(#274). 교실과 교무실이 함께 쓴다.

    `win_y`는 창이 붙을 벽면 띠 (y0, y1)다. 문 반대쪽 벽 — 그쪽이 건물
    외벽이다. 돌려주는 것은 창 칸 목록이라, 부르는 쪽이 그 앞을 비워
    창가 통로를 낼 수 있다.
    """
    if key in sc.inner_rooms:        # 외벽에 안 닿는 방(#761) — 창이 없다
        return []
    cells = list(_spread(ix0, ix1, 72, count, *win_y))
    if not cells:
        return cells
    # 광원 묶음을 먼저 낸다 — 자식보다 앞에 선언돼야 한다.
    sc.room_lights(key, *room)
    for i, (px0, py0, px1, py1) in enumerate(cells):
        sc.wall_decor(f"{key}_win{i}", rect(px0, py0, px1, py1), C_WINDOW)
        sc.wall_decor(f"{key}_curtainL{i}", rect(px0 - 8, py0, px0, py1), C_CURTAIN)
        sc.wall_decor(f"{key}_curtainR{i}", rect(px1, py0, px1 + 8, py1), C_CURTAIN)
        # 달빛 — 창마다 광원 하나(#274). 폴리곤으로 세 번 실패한 뒤 진짜
        # 광원으로 바꿨다. 벽(LO_)에 막히므로 방 밖으로 새지 않는다.
        down = py0 < cy
        ly = (py1 + MOON_INSET) if down else (py0 - MOON_INSET)
        sc.window_light(f"{key}_{i}", (px0 + px1) / 2, ly, key)
    # 창가 조사(E) — 방마다 하나. 창마다 달면 층당 서른 개가 되는데,
    # _find_interactable는 겹친 것 중 아무거나 돌려주므로 단서를 가로챈다.
    if cells:
        wy0 = min(c[1] for c in cells)
        wy1 = max(c[3] for c in cells)
        zw, zh = WINDOW_ZONE
        pcx = (min(c[0] for c in cells) + max(c[2] for c in cells)) / 2
        pcy = (wy1 + zh / 2) if wy0 < cy else (wy0 - zh / 2)
        # 그래도 단서·은신처와 겹치면 그 방은 건너뛴다 — 창밖 묘사보다
        # 진행 요소가 먼저다.
        if not any(abs(px - pcx) <= zw / 2 and abs(py - pcy) <= zh / 2
                   for px, py in sc.clue_pts):
            sc.window_probe(key, pcx, pcy, window_text(sc.floor_no, key))
            sc.mark(f"Window_{key}", pcx, pcy, C_MARK_FLAVOR, 5.0)
    return cells


def _classroom(sc, key, x0, y0, x1, y1, door, keepout):
    """교실 — 가로 배치. 칠판은 왼쪽 옆벽, 학생은 왼쪽을 보고 앉는다.

    세로 배치(칠판을 문 반대쪽 벽에)에서 90도 돌린 것이다. 북쪽 교실은 위쪽이
    건물 외벽이라 창문이 거기 있어야 맞고, 복도와 맞닿은 아래쪽 벽에는 칠판을
    걸 수 없다. 돌리면 칠판은 옆벽, 창문은 외벽(문 반대쪽)으로 제자리를 찾는다.

    통로는 두 갈래다. **가로 통로**는 방 중심을 지나간다 — verify_floor_reach가
    방 폴리곤 중심으로 도달성을 보므로 여기가 막히면 안 된다. **세로 통로**는
    문에서 가로 통로까지 이어져, 들어오자마자 책상에 막히지 않게 한다.

    벽에서 CLASS_EDGE만큼 안쪽까지가 집기 자리고, 그 바깥 띠(벽면)는 장식
    전용이다. 시계·태극기·TV·스피커를 여기 걸면 통행에 전혀 영향이 없다.
    """
    ix0, ix1 = x0 + T + CLASS_EDGE, x1 - T - CLASS_EDGE
    iy0, iy1 = y0 + T + CLASS_EDGE, y1 - T - CLASS_EDGE
    if ix1 - ix0 < 150 or iy1 - iy0 < 130:
        return
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    wl, wr = x0 + T, x1 - T          # 좌·우 벽 안쪽 면
    wt, wb = y0 + T, y1 - T          # 위·아래 벽 안쪽 면

    # ── 앞(왼쪽 벽): 칠판 · 분필받이 · 태극기 · TV ──────────────
    bh = min((iy1 - iy0) * 0.6, 240)
    sc.decor(f"{key}_board", rect(wl, cy - bh / 2, wl + CLASS_BOARD_H,
                                  cy + bh / 2), C_BOARD)
    sc.decor(f"{key}_tray", rect(wl + CLASS_BOARD_H, cy - bh / 2,
                                 wl + CLASS_BOARD_H + 4, cy + bh / 2), C_TRAY)
    if cy - bh / 2 - 40 > wt:
        sc.decor(f"{key}_flag", rect(wl, cy - bh / 2 - 36, wl + 14,
                                     cy - bh / 2 - 8), C_FLAG)
    # 시계는 앞쪽 벽(칠판 위)에 건다(#277). 예전에는 오른쪽 벽면에 걸었는데,
    # 사물함을 벽에 붙이면서 그 자리가 없어졌다. 실제 교실에서도 시계는
    # 칠판 쪽에 있다.
    if cy - bh / 2 - 78 > wt:
        sc.decor(f"{key}_clock", rect(wl, cy - bh / 2 - 74, wl + 14,
                                      cy - bh / 2 - 46), C_CLOCK)
    if cy + bh / 2 + 48 < wb:
        sc.decor(f"{key}_tv", rect(wl, cy + bh / 2 + 10, wl + 16,
                                   cy + bh / 2 + 46), C_TV)

    # ── 교탁 · 교사 의자 · 학급문고 ────────────────────────────
    # 외부 그림(#717)은 **책상과 의자가 한 장**이다 — 의자가 칠판 쪽(왼쪽)에
    # 붙어 학생을 본다. 크기를 그림이 정한다(`ext_size`).
    tw, th = ext_size("hs_teacher_desk")
    teach = (ix0, cy - th / 2, ix0 + tw, cy + th / 2)
    if not any(_overlap(teach, k) for k in keepout):
        sc.prop(f"{key}_teacher", rect(*teach), C_X_TDESK)
    # 학급문고 — 교탁 위아래 빈 구석. 책상 격자가 교탁 오른쪽부터라 여기가 남는다.
    for i, shelf in enumerate(((ix0, iy0, ix0 + tw, iy0 + 68),
                               (ix0, iy1 - 68, ix0 + tw, iy1))):
        if shelf[3] - shelf[1] > 40 and not any(_overlap(shelf, k) for k in keepout):
            sc.prop(f"{key}_shelf{i}", rect(*shelf), C_SHELF)
            sc.overlay(f"{key}_books{i}", rect(shelf[0] + 5, shelf[1] + 6,
                                               shelf[2] - 5, shelf[1] + 18), C_BOOK)

    # ── 뒤(오른쪽 벽): 청소도구함 · 사물함 · 쓰레기통 · 시계 ────
    # 벽면(wr)에 **붙인다**(#277). 예전에는 ix1(벽에서 CLASS_EDGE만큼 안쪽)에
    # 세워 사물함이 벽에서 24px 떠 있었다. 그 띠는 장식 전용이었지만 실제로
    # 거기 걸린 것은 시계뿐이었고, 시계는 앞쪽 벽으로 옮겼다.
    lx0, lx1 = wr - CLASS_LOCKER_D, wr
    clean = (lx0, iy0, lx1, iy0 + CLASS_CLEAN_W)
    bin_ = (lx1 - CLASS_BIN, iy1 - CLASS_BIN, lx1, iy1)
    if not any(_overlap(clean, k) for k in keepout):
        sc.prop(f"{key}_clean", rect(*clean), C_CLEAN)
    if not any(_overlap(bin_, k) for k in keepout):
        sc.prop(f"{key}_bin", rect(*bin_), C_BIN)
    for i, r4 in enumerate(_col(lx0, lx1, iy0 + CLASS_CLEAN_W + 8,
                                iy1 - CLASS_BIN - 8, CLASS_LOCKER_W, 6,
                                keepout + [clean, bin_])):
        sc.prop(f"{key}_back{i}", rect(*r4), C_LOCKER)

    # ── 외벽: 창문 + 커튼 / 문 쪽 벽: 스피커 + 게시판 ───────────
    door_gap = (cx - DOOR / 2 - CLASS_BACK_PAD, cx + DOOR / 2 + CLASS_BACK_PAD)
    # 가로 벽 장식은 벽 **앞면 위**에 그린다(#268). 위쪽 벽은 앞면이 방 안으로
    # 내려오므로 그 자리에, 아래쪽 벽은 앞면이 방 밖(복도)으로 가므로 벽 띠에.
    # 레이어도 Props(PD_)가 아니라 WallGlow(WD_)여야 앞면에 안 가린다.
    top_band = (wt, wt + WALL_FACE)
    bot_band = (wb - CLASS_WALL_DECOR_D, wb)
    if door == "top":
        win_y, note_y = bot_band, top_band
    else:
        win_y, note_y = top_band, bot_band
    win_cells = _windows(sc, key, (x0, y0, x1, y1), ix0, ix1, cy, win_y)
    # 스피커도 게시판과 같은 벽면에 붙는다. note_y[0]에서 아래로 재면 문 쪽
    # 벽이 아래일 때 벽을 파고든다 — 벽면 방향에 맞춰 앵커를 잡는다.
    spk_y = (wt, wt + 14) if door == "top" else (wb - 14, wb)
    speakers = [(ix0, spk_y[0], ix0 + 18, spk_y[1]),
                (ix1 - 18, spk_y[0], ix1, spk_y[1])]
    for i, r4 in enumerate(speakers):
        sc.wall_decor(f"{key}_spk{i}", rect(*r4), C_SPEAKER)
    # 게시판은 문 틈과 스피커를 피해, 남는 벽면 구간마다 한 장씩. 대칭으로 두
    # 장을 깔면 문이 가운데라 두 장 다 문에 걸려 한 장도 안 남는다.
    lanes = _free_spans(ix0, ix1, note_y[0], note_y[1],
                        [(door_gap[0], note_y[0] - 1, door_gap[1], note_y[1] + 1)]
                        + [(a, note_y[0] - 1, b + 6, note_y[1] + 1)
                           for a, _, b, _ in speakers],
                        floor_w=60)
    for i, (sx0, sx1) in enumerate(lanes):
        w = min(78, sx1 - sx0 - 16)
        mx = (sx0 + sx1) / 2
        sc.wall_decor(f"{key}_notice{i}", rect(mx - w / 2, note_y[0], mx + w / 2,
                                               note_y[1]), C_NOTICE)

    # ── 학생 책상 — 교탁과 사물함 사이. 책상 오른쪽에 의자(왼쪽을 본다) ──
    # 외부 그림(#717): 세로 책상 + 오른쪽 의자가 **한 장**(44x52)이라 단위가
    # 곧 그림이다. 예전 책상(26x44) + 틈(5) + 의자(12x26) = 43x44와 거의 같아
    # 열·행 계산과 통로 규칙(#274·#277)이 그대로 맞는다.
    dw, dh = ext_size("hs_student_desk")
    unit_w = dw
    gx0, gx1 = ix0 + tw + 26, lx0 - 18
    if gx1 - gx0 < unit_w:
        return
    cols = max(1, int((gx1 - gx0 + CLASS_COL_GAP) // (unit_w + CLASS_COL_GAP)))
    total = cols * unit_w + (cols - 1) * CLASS_COL_GAP
    slack = gx1 - gx0 - total
    ox = gx0 + (gx1 - gx0 - total) / 2

    aisle = CLASS_AISLE / 2
    door_lane = (cx - CLASS_DOOR_LANE / 2, y0, cx + CLASS_DOOR_LANE / 2, y1)
    idx = 0
    # 창가에 다가갈 길을 낸다(#274). 창 쪽 절반은 원래 책상이 빈틈없이 들어차
    # 있어 플레이어가 아예 못 들어가는 죽은 공간이었다 — 열 사이 20px, 행 사이
    # 22px은 플레이어(반경 8, 도달 격자에서 10으로 부풀림)가 지날 수 없다.
    # 둘 중 하나로 길을 낸다.
    #  ① 여유가 있으면 열 사이 한 자리를 넓힌다. 책상은 그대로 두는 대신
    #     창 쪽 벽과 첫 행 사이도 CLASS_WIN_LANE만큼 비워야 통로가 창에 닿는다.
    #  ② 여유가 없으면 가운데 열 하나를 뺀다. 그 자리가 그대로 창까지 이어지므로
    #     창가 통로는 따로 필요 없다 — 행을 하나 더 살린다.
    wide = cols >= 2 and CLASS_COL_GAP + slack >= CLASS_WALK
    win_lane = CLASS_WIN_LANE if (cols < 2 or wide) else 0
    dy0 = iy0 + (win_lane if door == "bottom" else 0)
    dy1 = iy1 - (win_lane if door == "top" else 0)
    for by0, by1, near in ((dy0, cy - aisle, door == "top"),
                           (cy + aisle, dy1, door != "top")):
        rows = max(1, int((by1 - by0 + CLASS_ROW_GAP) // (dh + CLASS_ROW_GAP)))
        span = rows * dh + (rows - 1) * CLASS_ROW_GAP
        oy = by0 + (by1 - by0 - span) / 2
        # 창 쪽 절반에는 통로를 **비우지 않고 열 사이 한 자리를 넓힌다**(#274).
        # 처음엔 문 쪽처럼 가운데를 통째로 비웠는데, 교실은 열이 둘뿐이라
        # 책상이 사분의 일 넘게 사라졌다 — 예전에 지적받은 '교실이 비어보인다'로
        # 되돌아가는 셈이다. 남는 폭을 한 자리에 몰아주면 책상을 그대로 두고
        # 통로가 난다. 그래도 좁으면(교실이 빠듯하면) 그 자리 열 하나를 뺀다.
        # 문 쪽 절반은 **열 하나를 문 앞에 맞춰 통째로 뺀다**(#277). 예전에는
        # door_lane(72px)에 걸리는 열을 지웠는데, 통로 폭이 열 간격(63px)보다
        # 넓어 늘 **두 열**이 걸렸다. 빠질 열을 cx에 맞춰 옮기고 그 하나만
        # 빼면 통로가 83px 나면서 책상은 하나만 잃는다.
        block = keepout
        pitch = unit_w + CLASS_COL_GAP
        even = [ox + c * pitch for c in range(cols)]
        if near and cols >= 2:
            k = max(0, min(cols - 1, round((cx - unit_w / 2 - gx0) / pitch)))
            base = cx - unit_w / 2 - k * pitch
            if base >= gx0 - 2 and base + (cols - 1) * pitch + unit_w <= gx1 + 2:
                col_xs = [base + c * pitch for c in range(cols) if c != k]
            else:   # 자리를 못 맞추면 예전처럼 통로에 걸리는 열을 지운다
                col_xs = even
                block = keepout + [door_lane]
        elif near or cols < 2:
            col_xs = even
        elif wide:
            col_xs, x = [], gx0
            for c in range(cols):
                col_xs.append(x)
                x += unit_w + CLASS_COL_GAP + (slack if c == (cols - 1) // 2 else 0)
        else:
            col_xs = [v for c, v in enumerate(even) if c != (cols - 1) // 2]
        for x in col_xs:
            for r in range(rows):
                y = oy + r * (dh + CLASS_ROW_GAP)
                desk = (x, y, x + dw, y + dh)
                if any(_overlap(desk, k) for k in block):
                    continue
                sc.prop(f"{key}_d{idx}", rect(*desk), C_X_SDESK)
                idx += 1


OFFICE_EDGE = 18          # 벽면 장식 전용 띠
# 교사 책상 — 외부 그림(#717)의 폭(44)이다. 높이 36은 그림 속 책상 부분이라
# 섬 높이(책상 둘 + 칸막이 + 의자 칸) 계산에 쓴다. 예전 84는 상자를 늘리던 값.
OFFICE_DESK = (44, 36)
OFFICE_PART = 6           # 마주 본 책상 사이 칸막이 두께
OFFICE_CHAIR = 22         # 의자 한 변
OFFICE_WALK = 46          # 사람이 지나갈 통로(도달 격자 20px + 플레이어 여유)
OFFICE_WIN_LANE = 46      # 창가 통로 — 창가 조사(#274)에 다가갈 수 있어야 한다
OFFICE_GAP = 16           # 벽면 집기끼리의 간격
OFFICE_SIDE = 150         # 옆벽에 남기고 싶은 폭 — 회의 탁자(132)가 들어갈 만큼
OFFICE_MAX_COLS = 6       # 섬 열 상한. 넓다고 책상만 늘리면 다시 창고가 된다
OFFICE_HEAD = (104, 44)   # 부장 책상
OFFICE_CLUE_CLEAR = 62    # 단서·은신처 여유. verify_props는 30이면 되지만,
                          # 은신처는 **걸어가 닿아야** 하므로(verify_hiding_spots)
                          # 통로 폭(46)보다 넉넉해야 한다. 40으로 줄였더니
                          # 체육건강부·진로진학부 은신처가 집기에 막혔다.


def _stack(sc, key, x0, x1, y0, y1, items, taken, keepout, outer, skip=False):
    """[x0,x1] 띠에 물건을 위에서 아래로 쌓는다. 목록을 되풀이해 띠를 채운다.

    옆벽 자투리를 채우는 데 쓴다 — 방마다 남는 폭이 45px에서 330px까지
    제각각이라, 넓으면 회의 탁자까지 들어가고 좁으면 캐비닛만 들어간다.
    한 바퀴 돌아 아무것도 못 놓으면 멈춘다(무한 반복 방지).

    항목의 `wall`이 참이면 바깥 벽(`outer` 쪽)에 붙이고, 거짓이면 띠 가운데
    놓는다 — 캐비닛은 벽에 붙어야 하고 회의 탁자는 떠 있어야 자연스럽다.
    """
    y = y0
    n = 0
    while y < y1:
        placed = False
        for name, w, h, color, wall in items:
            if w > x1 - x0 or y + h > y1:
                continue
            px = (x0 if outer == "left" else x1 - w) if wall else (x0 + x1 - w) / 2
            cell = (px, y, px + w, y + h)
            if any(_overlap(cell, k) for k in taken + keepout):
                continue
            sc.prop(f"{key}_{name}{n}", rect(*cell), color)
            taken.append(cell)
            y += h + OFFICE_GAP
            placed = True
        if not placed:
            # `skip`이면 이 높이를 건너뛰고 **조금 내려가 다시 본다**(#772). 띠 맨 위가
            # 단서 여유에 걸리면 그 아래가 통째로 비었다(생활지도부 옆벽). 은신처가
            # 있는 방에는 안 쓴다 — 은신처 위아래로 집기가 차서 다가갈 길이 막혔다
            # (1층 교무실, `verify_hiding_spots`가 잡았다).
            if not skip:
                return
            y += 8
            continue
        n += 1


def _principal(sc, key, x0, y0, x1, y1, door, keepout):
    """교장실(#708, 외부 그림 #716) — 창가 큰 책상 + 책장 + 괘종시계 + 접견 세트.

    교장 편지가 "교장 책상 위"라 책상은 `FURNITURE`의 `DeskPrincipal`(시각만)이
    맡고, 여기서는 그 둘레를 채운다. 문(아래 가운데) 앞과 책상 앞을 비운다 —
    문에서 책상까지 똑바로 걸어갈 수 있어야 편지를 집는다.

    **집기 크기는 그림이 정한다**(`ext_size`, 정수 2배). 자리만 여기서 잡는다.
    키 큰 것(책장·시계)은 **위쪽 벽에 등을 댄다** — 정면 3/4 그림이라 위쪽 벽 앞에
    서야 벽에 붙은 것으로 읽힌다. 그래서 창은 책상 위 가운데에만 낸다.
    """
    wl, wr = x0 + T, x1 - T
    wt, wb = y0 + T + WALL_FACE, y1 - T
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    _windows(sc, key, (x0, y0, x1, y1), cx - 150, cx + 150, cy,
             (y0 + T, y0 + T + WALL_FACE), 2)
    lane = (cx - DOOR / 2 - PROP_DOOR_PAD, wt, cx + DOOR / 2 + PROP_DOOR_PAD, wb)
    taken = [lane]

    def at(name, color, px, py):
        w, h = ext_size(name)
        return (name, (px, py, px + w, py + h), color)

    case_w, _ = ext_size("bookcase_tall")
    clock_w, _ = ext_size("grandfather_clock")
    sofa_w, sofa_h = ext_size("sofa_red")
    items = [
        # 책장 둘 — 위쪽 벽 왼쪽 구석부터.
        at("bookcase_tall", C_X_BOOKCASE, wl + 8, wt + 2),
        at("bookcase_tall", C_X_BOOKCASE, wl + 8 + case_w + 4, wt + 2),
        # 괘종시계 — 위쪽 벽 오른쪽 구석.
        at("grandfather_clock", C_X_CLOCK, wr - 8 - clock_w, wt + 2),
        # 접견 세트 — 왼쪽 가운데. 소파 + 안락의자, 옆에 스탠드.
        at("floor_lamp", C_X_LAMP, wl + 8, cy + 10),
        at("sofa_red", C_X_SOFA, wl + 44, cy + 20),
        at("armchair_red", C_X_ARMCHAIR, wl + 44 + sofa_w + 6, cy + 20),
        # 지구본 — 오른쪽 벽 위쪽(시계 아래).
        at("globe", C_X_GLOBE, wr - 8 - ext_size("globe")[0], wt + 110),
        # 화병 — 문 왼쪽 구석.
        at("vase_blue", C_X_VASE, wl + 8, wb - 8 - ext_size("vase_blue")[1]),
        # 소파 앞 낮은 탁자(#755) — 접견 세트가 마주 볼 자리가 있어야 세트로 읽힌다.
        ("lowtable", (wl + 60, cy + 20 + sofa_h + 8, wl + 60 + 90, cy + 20 + sofa_h + 40),
         C_BENCH),
        # 오른쪽 벽 진열장 줄(#755) — 지구본 아래부터 문 쪽까지. 상패·기념품장.
        ("trophy", (wr - 30, wt + 190, wr - 2, wt + 250), C_CABINET),
        ("trophy", (wr - 30, wt + 256, wr - 2, wt + 316), C_CABINET),
        ("trophy", (wr - 28, wt + 322, wr - 2, wt + 386), C_SHELF),
    ]
    for i, (name, cell, color) in enumerate(items):
        if any(_overlap(cell, k) for k in keepout + taken):
            continue
        sc.prop(f"{key}_{name}{i}", rect(*cell), color)
        taken.append(cell)
    # 러그 — 접견 세트 아래 바닥(집기 밑에 깔린다).
    rw, rh = ext_size("rug_long")
    sc.floor_mark(f"{key}_rug", rect(wl + 24, cy + 20 + sofa_h - 10,
                                     wl + 24 + rw, cy + 20 + sofa_h - 10 + rh), C_X_RUG)


def _office(sc, key, x0, y0, x1, y1, door, keepout):
    """교무실·부서실 — 칸막이 책상 섬 + 부장 자리 + 캐비닛 + 회의·접견(#277).

    예전에는 일반 방과 같은 격자(`PROP_SPECS["office"]`)를 썼다. 96x40 책상을
    위아래 두 덩어리로 늘어놓을 뿐이라 373x520 방에 책상 여덟 개가 떠 있고
    가운데가 통째로 비었다. 실제 부서실은 책상을 마주 붙이고 사이에 칸막이를
    세운 섬을 놓고, 벽을 따라 서류 캐비닛을 세우고, 남는 자리에 회의 탁자와
    접견 소파를 둔다.

    **통로를 먼저 잡고 남는 자리에 집기를 넣는다.** 세로 통로는 문 바로
    앞(cx)에 두고 열을 **짝수**로 맞춰 그 자리가 늘 비게 한다 — 홀수면 가운데
    열이 문을 막는다. 가로 통로는 섬 줄 사이에 OFFICE_WALK씩 남는다.

    창문·달빛·창가 조사는 교실과 같은 `_windows()`를 쓴다(#274). 부서실도
    북쪽 외벽에 붙어 있어 창이 있어야 맞는데 예전에는 없었다.
    """
    wl, wr = x0 + T, x1 - T
    wt, wb = y0 + T, y1 - T
    ix0, ix1 = wl + OFFICE_EDGE, wr - OFFICE_EDGE
    iy0, iy1 = wt + OFFICE_EDGE, wb - OFFICE_EDGE
    if ix1 - ix0 < 200 or iy1 - iy0 < 200:
        return
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    win_top = door != "top"          # 문 반대쪽이 외벽이다
    # 단서 여유를 방마다 좁게 다시 잡는다. 공용 값(PROP_CLUE_CLEAR=76)은 폭
    # 84 x 높이 130짜리 섬에는 너무 넓어, 단서가 둘 있는 방은 섬이 전부 밀려
    # 방이 도로 텅 빈다. verify_props가 실제로 요구하는 것은 집기 가장자리가
    # 단서에서 CLUE_CLEAR(30)만큼 떨어지는 것이므로 40이면 증명적으로 충분하다.
    keepout = _keepout_for(sc, x0, x1, OFFICE_CLUE_CLEAR)

    # ── 창문 + 달빛 + 창가 조사 ────────────────────────────────
    win_y = (wt, wt + WALL_FACE) if win_top else (wb - CLASS_WALL_DECOR_D, wb)
    _windows(sc, key, (x0, y0, x1, y1), ix0, ix1, cy, win_y,
             max(3, int((ix1 - ix0) // 210)))

    # ── 작업 구역: 창가 통로를 뺀 나머지 ───────────────────────
    ay0 = iy0 + (OFFICE_WIN_LANE if win_top else 0)
    ay1 = iy1 - (0 if win_top else OFFICE_WIN_LANE)

    dw, dh = OFFICE_DESK
    isle_h = dh * 2 + OFFICE_PART                      # 마주 본 책상 + 칸막이
    unit_h = isle_h + 2 * (4 + OFFICE_CHAIR)           # 의자까지 낀 한 줄
    rows = max(1, int((ay1 - ay0 + OFFICE_WALK) // (unit_h + OFFICE_WALK)))
    # 열 수는 **옆벽에 OFFICE_SIDE를 남기고** 정한다. 폭을 전부 책상으로
    # 채우면 회의 탁자·캐비닛 자리가 없어 다시 책상만 늘어선 방이 된다.
    usable = (ix1 - ix0) - 2 * OFFICE_SIDE
    cols = int((usable + OFFICE_WALK) // (dw + OFFICE_WALK)) if usable > 0 else 0
    if cols < 2:                                       # 좁은 방은 폭을 다 쓴다
        cols = int((ix1 - ix0 + OFFICE_WALK) // (dw + OFFICE_WALK))
    cols = min(cols - (cols % 2), OFFICE_MAX_COLS)     # 짝수 — 문 앞이 비어야 한다
    if cols < 2:
        return

    grid_w = cols * dw + (cols - 1) * OFFICE_WALK
    grid_h = rows * unit_h + (rows - 1) * OFFICE_WALK
    gx0 = cx - grid_w / 2
    # 섬을 문 쪽으로 붙이고 남는 세로 여유는 창가에 몰아준다 — 그 자리에
    # 부장 책상이 들어간다. 가운데 정렬하면 위아래로 나뉘어 둘 다 못 쓴다.
    gy0 = (ay1 - grid_h - OFFICE_GAP) if win_top else (ay0 + OFFICE_GAP)
    taken = []

    # ── 책상 섬 ────────────────────────────────────────────────
    def seat(nm, lx, dy, chair_below):
        """책상 한 자리 — 외부 그림(#717)은 책상과 의자가 한 장이다.

        위 자리는 "의자 위·책상 아래", 아래 자리는 "책상 위·의자 아래"로 둘 다
        **칸막이를 향해 앉는다.** 그림의 책상 쪽 끝을 칸막이에 맞춘다 — 위
        자리는 아래 끝을 `dy + dh`에, 아래 자리는 위 끝을 `dy`에. 그림 높이는
        자리 칸(책상 + 틈 + 의자)보다 작아 섬 밖으로 안 나간다.
        """
        if chair_below:
            w, h = ext_size("hs_office_desk_up")
            sc.prop(f"{key}_desk{nm}", rect(lx, dy, lx + w, dy + h), C_X_ODESK_UP)
        else:
            w, h = ext_size("hs_office_desk_down")
            sc.prop(f"{key}_desk{nm}", rect(lx, dy + dh - h, lx + w, dy + dh),
                    C_X_ODESK_DOWN)

    n = 0
    for r in range(rows):
        top = gy0 + r * (unit_h + OFFICE_WALK) + 4 + OFFICE_CHAIR
        for c in range(cols):
            lx = gx0 + c * (dw + OFFICE_WALK)
            isle = (lx, top - 4 - OFFICE_CHAIR, lx + dw,
                    top + isle_h + 4 + OFFICE_CHAIR)
            if not any(_overlap(isle, k) for k in keepout):
                # 마주 본 책상 둘 + 사이 칸막이. 칸막이가 있어야 섬으로 읽힌다.
                seat(f"{n}_0", lx, top, False)
                seat(f"{n}_1", lx, top + dh + OFFICE_PART, True)
                sc.prop(f"{key}_part{n}",
                        rect(lx, top + dh, lx + dw, top + dh + OFFICE_PART),
                        C_PARTITION)
                taken.append(isle)
                n += 1
                continue
            # 섬이 안 들어가면 **반쪽이라도** 넣는다. 단서 여유에 몇 px
            # 걸렸다고 통째로 비우면 방이 도로 휑해진다 — 큰 방일수록
            # 섬 하나가 빠진 자리가 크게 보인다.
            for half, dy in ((0, top), (1, top + dh + OFFICE_PART)):
                cell = ((lx, dy - 4 - OFFICE_CHAIR, lx + dw, dy + dh) if half == 0
                        else (lx, dy, lx + dw, dy + dh + 4 + OFFICE_CHAIR))
                if any(_overlap(cell, k) for k in keepout + taken):
                    continue
                seat(f"{n}_{half}", lx, dy, half == 1)
                taken.append(cell)
            n += 1

    # ── 부장 책상 — 창가 쪽 남는 띠에서 방을 마주 본다 ─────────
    hw, hh = OFFICE_HEAD
    band = (ay0, gy0) if win_top else (gy0 + grid_h, ay1)
    if band[1] - band[0] >= hh + OFFICE_CHAIR + 12:
        hy = band[0] + 6 if win_top else band[1] - hh - 6
        # 섬과 부장 자리 사이에 **통로 한 칸(OFFICE_WALK)**이 안 남으면 문 앞
        # 세로 통로(cx) 옆으로 비켜 놓는다(#755). 남쪽 띠를 340으로 줄이자 섬이
        # 한 줄이 되고 가운데 부장 의자가 그 통로의 출구를 막아 단서·창가가
        # 도달 불가가 됐다.
        hcx = cx
        if band[1] - band[0] < hh + OFFICE_CHAIR + 10 + OFFICE_WALK:
            hcx = cx + OFFICE_WALK / 2 + 6 + hw / 2
        head = (hcx - hw / 2, hy, hcx + hw / 2, hy + hh)
        if not any(_overlap(head, k) for k in taken + keepout):
            sc.prop(f"{key}_head", rect(*head), C_DESK)
            sc.overlay(f"{key}_headdoc",
                       rect(head[0] + 10, hy + 10, head[2] - 10, hy + hh - 10), C_PAPER)
            chy = hy + hh + 4 if win_top else hy - 4 - OFFICE_CHAIR
            sc.prop(f"{key}_headch",
                    rect(hcx - OFFICE_CHAIR / 2, chy,
                         hcx + OFFICE_CHAIR / 2, chy + OFFICE_CHAIR), C_CHAIR)
            taken.append((head[0], min(hy, chy), head[2],
                          max(hy + hh, chy + OFFICE_CHAIR)))

    # ── 옆벽 자투리 — 넓으면 회의·접견까지, 좁으면 캐비닛만 ────
    for sx0, sx1, tag in ((ix0, gx0, "L"), (gx0 + grid_w, ix1, "R")):
        if sx1 - sx0 < 34:
            continue
        wide = sx1 - sx0 >= 150
        items = [(f"cab{tag}", min(46, sx1 - sx0), 34, C_CABINET, True),
                 (f"shelf{tag}", min(40, sx1 - sx0), 58, C_SHELF, True)]
        if wide:
            # 부서 회의 탁자와 접견 소파 — 넓은 방에만. 벽에 안 붙이고
            # 띠 가운데 둔다.
            items = [(f"table{tag}", 132, 76, C_DESK, False),
                     (f"sofa{tag}", 104, 38, C_SOFA, False),
                     (f"lowtbl{tag}", 66, 34, C_BENCH, False)] + items
        items += [(f"copier{tag}", min(52, sx1 - sx0), 42, C_COPIER, True),
                  (f"fridge{tag}", min(40, sx1 - sx0), 40, C_FRIDGE, True),
                  (f"water{tag}", min(30, sx1 - sx0), 30, C_WATER, True),
                  (f"plant{tag}", min(28, sx1 - sx0), 28, C_PLANT, True)]
        _stack(sc, key, sx0, sx1, ay0, ay1, items, taken, keepout,
               "left" if tag == "L" else "right",
               skip=not any(h[1] == key for h in EXTRA_HIDING.get(sc.floor_no, [])))

    # ── 벽 장식 ────────────────────────────────────────────────
    # 화이트보드는 옆벽에. 가로 벽은 창(외벽)과 문(복도)이 이미 쓴다.
    bh = min((iy1 - iy0) * 0.45, 200)
    sc.decor(f"{key}_wboard", rect(wl, cy - bh / 2, wl + 8, cy + bh / 2), C_WBOARD)
    sc.decor(f"{key}_clock", rect(wr - 8, cy - 14, wr, cy + 14), C_CLOCK)
    # 게시판 — 문 쪽 벽면, 문 틈을 피해서.
    note_y = (wb - CLASS_WALL_DECOR_D, wb) if win_top else (wt, wt + WALL_FACE)
    gap = (cx - DOOR / 2 - 14, y0, cx + DOOR / 2 + 14, y1)
    for i, (bx0, bx1) in enumerate(_free_spans(ix0, ix1, note_y[0], note_y[1],
                                               [gap], 90)):
        w = min(150, bx1 - bx0 - 12)
        if w < 60:
            continue
        mx = (bx0 + bx1) / 2
        sc.wall_decor(f"{key}_notice{i}",
                      rect(mx - w / 2, note_y[0], mx + w / 2, note_y[1]), C_NOTICE)



# ── 집기 위 작은 소품(#289) ──────────────────────────────────────
# 방마다 손으로 놓지 않고 **이미 놓인 집기를 훑어** 얹는다. 종류·자리·있고 없고를
# 집기 이름 해시로 정하므로 재생성해도 같은 자리에 같은 것이 온다.
#
# 전부 `PT_`(충돌 없음)이고 집기 경계 안에 들어간다 — 통행·수위 경로·도달성에
# 영향이 없고 `verify_props`의 "소품은 집기 안" 규칙을 자동으로 지킨다.
#
# **바닥에 흩뿌리지 않는다.** 유도선·배관·형광등·닳은 자국·스프링클러로 다섯 번
# 실패한 길이다(#271·#274·#277). 물건은 물건 위에 놓는다.
#
# 집기 색 -> [(이름, 폭 비율, 높이 비율, 소품 색), ...]
CLUTTER = {
    C_DESK:    [("book", 0.40, 0.34, C_BOOK), ("cup", 0.15, 0.20, C_CUP),
                ("case", 0.34, 0.18, C_CASE), ("note", 0.36, 0.26, C_PAPER),
                ("bottle", 0.13, 0.26, C_WATER)],
    C_CHAIR:   [("bag", 0.66, 0.40, C_BAG), ("gym", 0.60, 0.34, C_CLOTHES)],
    C_METAL:   [("tag", 0.70, 0.09, C_PAPER), ("box", 0.44, 0.24, C_BOOK)],
    # 선반·캐비닛은 그림에 이미 책·유리문이 있어 소품을 얹지 않는다(#758).
    C_CLEAN:   [("tag", 0.56, 0.10, C_PAPER)],
    C_SINK:    [("soap", 0.20, 0.15, C_CUP)],
    C_BENCH:   [("bag", 0.34, 0.28, C_BAG), ("cup", 0.14, 0.18, C_CUP)],
    C_BED:     [("fold", 0.68, 0.22, C_CLOTHES)],
    C_RACK:    [("tag", 0.52, 0.10, C_PAPER)],
    C_SOFA:    [("cushion", 0.30, 0.44, C_CLOTHES)],
    C_COPIER:  [("stack", 0.50, 0.16, C_PAPER)],
}

# 집기 색 -> 소품이 붙을 확률(%). 노드 예산(3300) 안에서 방이 채워 보이게 맞춘 값.
# 책상은 사람이 쓰던 자리라 높이고, 벽에 붙는 수납장은 낮춘다.
CLUTTER_CHANCE = {
    C_DESK: 88, C_CHAIR: 44, C_METAL: 55, C_CLEAN: 70, C_SINK: 60, C_BENCH: 55, C_BED: 60,
    C_RACK: 60, C_SOFA: 70, C_COPIER: 60,
}
CLUTTER_PAD = 3        # 집기 가장자리에서 띄우는 여백
CLUTTER_TOP = 0.62     # 소품은 집기 위쪽 이만큼 안에만 — 아래쪽은 앞면이다(#289)


def _name_hash(name):
    h = 2166136261
    for ch in name:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def add_clutter(sc):
    """집기를 훑어 위에 작은 소품을 얹는다(#289). 놓은 개수를 돌려준다.

    자리는 집기 위쪽 `CLUTTER_TOP` 안에서 고른다 — 아래쪽 띠는 오브젝트 그림의
    **앞면**이라(#289) 거기 물건을 얹으면 공중에 뜬 것으로 보인다.
    """
    placed = 0
    for key, box, color in list(sc.prop_rects):
        table = CLUTTER.get(color)
        if not table:
            continue
        x0, y0, x1, y1 = box
        w, h = x1 - x0, y1 - y0
        if w < 18 or h < 14:
            continue
        seed = _name_hash(key)
        if seed % 100 >= CLUTTER_CHANCE.get(color, 50):
            continue
        # 넓은 집기에는 둘까지 — 좁은 책상에 둘을 얹으면 서로 밀려 하나도 못 놓는다.
        want = 2 if (w >= 56 or h >= 38) else 1
        for i in range(want):
            name, fw, fh, col = table[(seed // (7 + i * 11)) % len(table)]
            # 비율이 작으면 몇 px밖에 안 나와 걸러졌다(사물함 이름표가 3.6px였다).
            # 최소 크기로 바닥을 받쳐 준다.
            iw = min(w - 2 * CLUTTER_PAD, max(6.0, w * fw))
            ih = min((h - 2 * CLUTTER_PAD) * CLUTTER_TOP, max(4.0, h * fh))
            if iw < 5 or ih < 3.5:
                break
            # 위쪽 세 자리 중 하나 — 왼쪽·오른쪽·가운데
            slot = (seed // (13 + i * 17)) % 3
            if slot == 0:
                px = x0 + CLUTTER_PAD
            elif slot == 1:
                px = x1 - CLUTTER_PAD - iw
            else:
                px = (x0 + x1 - iw) / 2
            py = y0 + CLUTTER_PAD + ((seed // (29 + i * 7)) % 3) * 1.5
            cell = (px, py, px + iw, py + ih)
            if any(_overlap(cell, r) for r in sc.overlay_rects):
                continue
            sc.overlay(f"{key}_{name}{i}", rect(*cell), col)
            placed += 1
    return placed


# ── 집기 조사(#301, 문구는 #304에서 다시 씀) ─────────────────────
# `add_clutter()`와 같은 방식으로 **이미 놓인 집기를 훑어** 조사 대상을 붙인다.
# 진행에는 영향이 없다 — 플래그도 아이템도 주지 않는다.
#
# 우선순위를 낮게(`EXAMINE_PRIORITY`) 준다. 안 그러면 단서 옆 책상이 E를
# 가로챈다 — `_find_interactable`는 우선순위가 같으면 가까운 쪽을 고른다(#301).
EXAMINE_PRIORITY = 3
EXAMINE_ZONE = (58, 50)      # 조사 범위
EXAMINE_MIN = 26             # 이보다 작은 집기에는 안 붙인다
# **한 방에 이만큼까지만.** #301에서 확률로만 걸렀더니 층당 71개가 되고 한 교실
# 안에서 같은 문구가 두세 번 나왔다. 방마다 몇 개인지를 직접 세는 편이 낫다.
EXAMINE_PER_ROOM = 2

# 집기 색 -> 안내 문구
EXAMINE_PROMPT = {
    C_DESK: "책상 살펴보기",
    C_LOCKER: "사물함 살펴보기",
    C_SHELF: "선반 살펴보기",
    C_CABINET: "캐비닛 살펴보기",
    C_CLEAN: "청소도구함 살펴보기",
    C_BIN: "쓰레기통 살펴보기",
    C_SINK: "세면대 살펴보기",
    C_BED: "침상 살펴보기",
    C_RACK: "서버랙 살펴보기",
    C_SOFA: "소파 살펴보기",
    C_COPIER: "복사기 살펴보기",
    C_STALL: "칸막이 살펴보기",
    C_EASEL: "이젤 살펴보기",
    C_BUST: "석고상 살펴보기",
    C_STILL: "정물대 살펴보기",
    C_CANVASES: "캔버스 살펴보기",
    C_PAINTBOX: "물감장 살펴보기",
}

# (집기 색, 방 종류) -> [묘사, ...]. 방 종류가 없는 항목이 기본값이다.
# **방 종류를 본다**(#304) — 교무실 책상이 교실 책상과 같은 말을 하면 방이
# 어디든 똑같아 보인다. 종류는 `prop_kind()`가 내는 값이고 복도는 "corridor"다.
EXAMINE_LINES = {
    (C_EASEL, None): [
        "이젤에 미완성된 스케치가 걸려 있다. 목탄 가루가 날린다.",
        "수채화 물감이 마른 채 굳어 있다. 붓 자국이 거칠다.",
    ],
    (C_BUST, None): [
        "석고상의 코와 귀가 닳아 있다. 소묘 수업 때 수없이 만진 흔적이다.",
        "흰 석고 표면에 연필로 그려진 낙서가 희미하게 남아 있다.",
    ],
    (C_STILL, None): [
        "천이 덮인 정물대 위에 석고상과 화병이 놓여 있다. 미술 수업 때 소묘하던 대상들이다.",
    ],
    (C_CANVASES, None): [
        "캔버스들이 빼곡히 꽂혀 있다. 젯소와 유화 냄새가 난다.",
    ],
    (C_PAINTBOX, None): [
        "물감장 서랍이 반쯤 열려 있다. 유채 물감 튜브가 색깔별로 꽂혀 있다.",
    ],
    (C_DESK, "classroom"): [
        "서랍이 반쯤 열려 있다. 지우개 가루뿐이다.",
        "상판에 커터칼로 판 이름이 있다. 절반쯤 지워졌다.",
        "교과서가 펼쳐진 채다. 어제 날짜 진도까지 나갔다.",
        "의자가 비스듬히 밀려 있다. 급하게 일어난 자리다.",
        "낙서가 빼곡하다. '3월 14일'에만 동그라미가 쳐져 있다.",
        "책상 고리에 체육복 가방이 걸려 있다. 이름표가 뜯겨 있다.",
        "책상 밑에 껌이 붙어 있다. 아직 말랑하다.",
    ],
    (C_DESK, "office"): [
        "결재판이 쌓여 있다. 맨 위 서류가 반려 도장을 받았다.",
        "책상 유리 밑에 시간표가 끼워져 있다. 야간 순찰 칸이 비어 있다.",
        "머그컵에 커피가 반쯤 남았다. 표면에 막이 앉았다.",
        "달력에 이번 주가 통째로 X로 그어져 있다.",
        "명패가 엎어져 있다. 뒤집어 보니 이름이 긁혀 지워졌다.",
    ],
    (C_DESK, "lab"): [
        "실험대에 약품 자국이 남아 있다. 최근 것은 아니다.",
        "기록지가 놓여 있다. 마지막 줄만 다른 필체다.",
        "가스 밸브가 잠겨 있다. 손잡이에 청테이프가 감겨 있다.",
    ],
    (C_DESK, "janitor"): [
        "작업 일지다. 날짜마다 '이상 없음'이 같은 글씨로 적혀 있다.",
        "열쇠 몇 개가 흩어져 있다. 어느 문 것인지 표시가 없다.",
    ],
    (C_DESK, None): [
        "쓴 지 오래된 책상이다. 먼지가 고르게 앉았다.",
        "상판이 한쪽으로 기울어 있다. 다리 하나가 짧다.",
    ],
    (C_LOCKER, "classroom"): [
        "문이 잠겨 있다. 이름표는 떼어졌다.",
        "문틈으로 체육복 소매가 삐져나와 있다.",
        "번호만 남고 이름이 없는 칸이 하나 있다.",
        "안에서 뭔가 굴러떨어지는 소리가 났다. 열어 볼 수는 없다.",
        "자물쇠가 끊겨 있다. 끊은 자국이 새것이다.",
    ],
    (C_LOCKER, "corridor"): [
        "복도 사물함이다. 몇 칸은 문이 아예 없다.",
        "칸마다 붙은 이름표 중 다섯 장이 검은 테이프로 덮여 있다.",
        "누가 발로 찬 자국이 있다. 안쪽까지 우그러졌다.",
    ],
    (C_LOCKER, None): [
        "철제 사물함이다. 손잡이가 차갑다.",
        "문을 당겨 봤지만 잠겨 있다.",
    ],
    # 현관 신발장(#763).
    (C_SHOES, None): [
        "실내화가 칸마다 꽂혀 있다. 한 칸만 비어 있다.",
        "운동화 한 짝이 뒤집힌 채 칸에 걸쳐 있다. 이름이 지워져 있다.",
    ],
    (C_SHELF, "classroom"): [
        "학급문고. 표지가 다 해졌는데 대출 카드는 비어 있다.",
        "책이 한 칸만 비어 있다. 먼지 자국으로 크기를 알 수 있다.",
        "학급 문집이 꽂혀 있다. 한 해치만 없다.",
        "맨 윗칸에 손이 닿은 자국이 있다. 최근이다.",
    ],
    (C_SHELF, "storage"): [
        "상자가 연도별로 쌓여 있다. 올해 것만 없다.",
        "맨 아래 칸이 젖어 있다. 종이가 부풀어 있다.",
        "상자 하나가 밖으로 끌려 나온 자국이 있다.",
        "라벨이 매직으로 지워져 있다. 밑에 다른 글씨가 비친다.",
    ],
    (C_SHELF, None): [
        "먼지가 고르게 앉았다. 한참 아무도 안 건드렸다.",
    ],
    (C_CABINET, "office"): [
        "서류철이 연도별로 꽂혀 있다. 올해 것만 비어 있다.",
        "'학교폭력 대책' 파일이 있다. 속은 비었다.",
        "잠금장치가 뜯긴 자국이 있다. 오래된 자국은 아니다.",
    ],
    (C_CABINET, None): [
        "캐비닛 문이 어긋나 닫히지 않는다.",
        "안쪽에서 종이 냄새가 난다.",
    ],
    (C_CLEAN, "classroom"): [
        "빗자루와 쓰레받기. 대걸레 자리만 비어 있다.",
        "안쪽 벽에 청소 당번표가 붙어 있다. 이름 하나가 지워졌다.",
    ],
    (C_CLEAN, None): [
        "세제 냄새가 훅 끼친다. 최근에 쓴 것이다.",
    ],
    (C_BIN, "classroom"): [
        "찢은 종이가 가득하다. 맞춰 볼 만한 조각은 없다.",
        "비운 지 오래됐다. 바닥에 뭔가 눌어붙어 있다.",
    ],
    (C_BIN, None): [
        "안이 비어 있다. 봉투도 새것이다.",
    ],
    (C_SINK, "toilet"): [
        "수도꼭지에서 물이 한 방울씩 떨어진다.",
        "거울에 금이 가 있다. 얼굴이 두 조각으로 나뉜다.",
        "배수구에 머리카락이 엉켜 있다.",
        "거울에 김이 서린 자국이 남아 있다. 오늘 누가 썼다는 뜻이다.",
        "비누가 반쯤 녹아 있다. 물에 오래 잠겨 있었다.",
        "수도가 잠기지 않는다. 손잡이가 헛돈다.",
        "타일 사이로 물이 스며 나온다. 어디서 오는지는 모르겠다.",
        "세면대 밑에 젖은 발자국이 있다. 크기가 어른 것이다.",
    ],
    (C_SINK, None): [
        "물때가 껴 있다. 오래 쓴 세면대다.",
    ],
    (C_BED, None): [
        "이불이 개켜져 있다. 누군가 최근까지 쓴 자리다.",
        "베개가 눌린 자국이 선명하다.",
    ],
    (C_RACK, None): [
        "표시등이 하나만 깜빡인다. 나머지는 꺼져 있다.",
        "팬이 돌지 않는다. 그런데 본체는 따뜻하다.",
    ],
    (C_SOFA, "office"): [
        "가죽이 한쪽만 눌려 있다. 늘 같은 자리에 앉는 사람이 있다.",
    ],
    (C_COPIER, "office"): [
        "용지함이 비었다. 마지막 출력 매수가 화면에 남아 있다.",
    ],
    (C_STALL, "toilet"): [
        "칸막이 안쪽에 볼펜 낙서가 있다. 이름 다섯 개가 나란히 적혀 있다.",
        "문고리가 안에서 부서져 있다.",
        "칸 안쪽 벽에 손톱으로 긁은 자국이 있다.",
        "문 아래 틈으로 먼지가 쓸려 들어가 있다. 오래 닫혀 있었다.",
    ],
}


def _name_hash(name):
    h = 2166136261
    for ch in name:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def _room_kind(sc, room_key):
    """집기 이름 앞머리로 방 종류를 찾는다. 복도 집기(`Corr_*`)는 "corridor"."""
    if room_key == "Corr":
        return "corridor"
    meta = sc.room_meta.get(room_key)
    if meta is None:
        return None
    return prop_kind(room_key, meta[0])


# 외부 그림 집기는 조사 문구를 예전 집기에서 빌린다(#717) — 표가 색으로 찾으므로
# 새 색(`C_X_*`)을 넣으면 교실 책상 서랍 문구가 통째로 사라진다. 소품(`CLUTTER`)은
# 빌리지 않는다: 그림에 이미 결이 있어 위에 상자를 얹으면 덧칠로 보인다.
EXAMINE_ALIAS = {
    C_X_SDESK: C_DESK, C_X_TDESK: C_DESK, C_X_ODESK_DOWN: C_DESK, C_X_ODESK_UP: C_DESK,
    C_CRATE: C_SHELF,   # 창고 상자(#758)는 예전 창고 선반 문구를 쓴다
}


def add_examine(sc):
    """집기를 훑어 조사 대상을 붙인다(#301). 놓은 개수를 돌려준다.

    **방마다 `EXAMINE_PER_ROOM`개까지**, 그리고 **한 방에서 같은 문구를 두 번
    쓰지 않는다**(#304). 확률로만 거르던 때는 층당 71개가 되고 한 교실 안에서
    같은 말이 두세 번 나왔다.

    표시(`sc.mark`)를 함께 낸다 — 표시가 없으면 늘어난 조사 대상을 찾을
    방법이 없어 오히려 방만 어지러워진다.
    """
    by_room = {}
    for key, box, color in sc.prop_rects:
        by_room.setdefault(key.split("_")[0], []).append((key, box, color))

    placed = 0
    for room_key in sorted(by_room):
        kind = _room_kind(sc, room_key)
        used = set()
        count = 0
        # 이름 해시로 정렬해 같은 방에서도 늘 같은 집기가 뽑히게 한다
        # (재생성해도 결과가 같아야 한다).
        for key, box, color in sorted(by_room[room_key],
                                      key=lambda it: _name_hash(it[0])):
            if count >= EXAMINE_PER_ROOM:
                break
            color = EXAMINE_ALIAS.get(color, color)
            lines = EXAMINE_LINES.get((color, kind)) or EXAMINE_LINES.get((color, None))
            if not lines:
                continue
            x0, y0, x1, y1 = box
            if x1 - x0 < EXAMINE_MIN or y1 - y0 < EXAMINE_MIN:
                continue
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            # 단서 근처는 피한다 — 우선순위로 이기더라도 표시가 겹쳐 어지럽다.
            if any(abs(px - cx) < 70 and abs(py - cy) < 70 for px, py in sc.clue_pts):
                continue
            seed = _name_hash(key) ^ 0x5EED
            pick = next((lines[(seed // 11 + k) % len(lines)]
                         for k in range(len(lines))
                         if lines[(seed // 11 + k) % len(lines)] not in used), None)
            if pick is None:
                continue
            used.add(pick)
            sc.examine(f"Exam_{key}", cx, cy,
                       EXAMINE_PROMPT.get(color, "살펴보기"), pick)
            count += 1
            placed += 1
    return placed



def add_sliding_doors(sc):
    """방 문을 한 짝짜리 미닫이문으로 만든다(라벨 있는 방 전부, #252).

    루트가 Area2D다 — 플레이어의 InteractionArea가 겹치는 Area2D 중
    interact()를 가진 것을 찾아 E로 부르기 때문에, 스크립트가 Area2D 본체에
    붙어야 한다. collision_layer 2는 플레이어가 찾는 층이고, mask 1은 수위
    몸을 감지하는 쪽이다(수위는 E 없이 지나간다).

    패널 폴리곤은 절대 좌표로 낸다(부모 노드는 원점에 둔다). 검사 스크립트들이
    노드 position을 반영하지 않고 폴리곤을 그대로 읽기 때문이다.

    `SDPanel*` StaticBody2D는 경로탐색·도달성에서 제외된다 — 수위가 열고
    지나가므로 막힌 것으로 보면 안 된다. 제외는 janitor.gd·verify_floor_reach·
    verify_janitor_route·verify_hiding_spots 네 곳에 같은 이름 규칙으로 있다.
    """
    # 문 틈 목록을 먼저 모은다 — 열린 문짝이 옆 방의 문 자리를 덮지 않는 방향을
    # 고르는 데 쓴다(사선 띠의 좁은 화장실은 제 벽 안에 문짝이 다 들어가지 않는다).
    gaps = []
    for key, (label, door, x0, x1, topf, botf) in sc.room_meta.items():
        if prop_kind(key, label) is None or door not in ("top", "bottom"):
            continue
        cx = (x0 + x1) / 2
        wy = topf(cx) if door == "top" else botf(cx) - T
        gaps.append((key, cx - DOOR / 2, cx + DOOR / 2, wy + T / 2))

    def covers_gap(key, lo, hi, y):
        for okey, ox0, ox1, oy in gaps:
            if okey != key and lo < ox1 and hi > ox0 and abs(oy - y) < T:
                return True
        return False

    for key, (label, door, x0, x1, topf, botf) in sc.room_meta.items():
        # 라벨 없는 막힌 공간만 뺀다. #252 전에는 교실에만 문이 있어서 화장실·
        # 창고·부서실은 문 표식만 있고 그냥 통과됐다.
        if prop_kind(key, label) is None or door not in ("top", "bottom"):
            continue
        cx = (x0 + x1) / 2
        # 사선 띠(오른쪽 중간)의 벽은 110px 문 폭에서 28px 내려간다 — 문짝과
        # 충돌판을 축정렬 사각형으로 내면 벽을 벗어난다. 벽 윗변 함수로 낸다.
        wall_top = (lambda x: topf(x)) if door == "top" else (lambda x: botf(x) - T)
        wy0, wy1 = wall_top(cx), wall_top(cx) + T
        my = (wy0 + wy1) / 2
        dl, dr = cx - DOOR / 2, cx + DOOR / 2
        yl, yr = wall_top(dl), wall_top(dr)
        slope = (yr - yl) / DOOR
        # 미는 방향 — 맵 밖으로 나가지 않고, 옆 방 문 자리를 덮지 않는 쪽.
        # 방끼리 벽을 맞대고 있어 어느 쪽이든 벽 위를 지나간다(벽 속으로 들어가는
        # 것처럼 보인다). 사선 벽에서는 기울기만큼 같이 내려가야 벽에 붙어 있다.
        cands = [d for d in (DOOR, -DOOR)
                 if EDGE <= dl + d and dr + d <= W - EDGE]
        if not cands:
            cands = [DOOR if dr + DOOR <= W - EDGE else -DOOR]
        travel = next((d for d in cands
                       if not covers_gap(key, dl + d, dr + d, my + d * slope)),
                      cands[0])
        ty = n(travel * slope)
        root = f"SlideDoor_{key}"
        sc.node(f'[node name="{root}" type="Area2D" parent="."]\n'
                f'collision_layer = 2\ncollision_mask = 1\n'
                f'script = ExtResource("6_sliding")\n'
                f'travel = {n(travel)}\n'
                + (f'travel_y = {ty}\n' if float(ty) != 0.0 else "")
                + f'leaf_visual = NodePath("../WallGlow/Doors/SDVis_{key}")\n'
                # 방 창문 달빛은 이 문이 켠다(#292). 창 없는 방은 묶음이 없다.
                + (f'room_lights = NodePath("../Lights/Room_{key}")\n'
                   if f'name="Room_{key}"' in text_of(sc) else ''))
        sc.node(f'[node name="Zone" type="CollisionShape2D" parent="{root}"]\n'
                f'position = Vector2({n(cx)}, {n(my)})\n'
                f'shape = SubResource("RectangleShape2D_door_zone")\n')
        sc.node(f'[node name="SDPanel" type="StaticBody2D" parent="{root}"]\n')
        # 충돌 + 광원 차단체를 짝으로 낸다(#256). 닫힌 문이 빛을 막아야 문 너머
        # 방 안이 안 보인다 — 없으면 문 틈이 벽 없는 구간이라 손전등이 그대로
        # 통과해 문이 있으나 마나였다.
        #
        # 차단체는 문짝 몸체의 자식이라 문과 함께 움직인다. 열리면 벽 쪽으로
        # 비켜나 그 자리 벽 차단체와 겹치고 문 틈이 비므로, 여닫이에 맞춰
        # 켜고 끄는 코드가 필요 없다.
        #
        # 이름을 …DoorCollision으로 두면 verify_scenes의 벽↔차단체 1:1 검사에
        # 자동으로 편입되어 누락·폴리곤 불일치를 검사기가 잡아 준다.
        #
        # 두께는 벽 전체다. 예전처럼 DOOR_LEAF_T(10)로 끼워 두면 위아래 3px씩
        # 틈이 남아 그리로 빛이 샌다.
        sc.solid(f"{key}DoorCollision", f"{root}/SDPanel",
                 poly((dl, yl), (dr, yr), (dr, yr + T), (dl, yl + T)))
        # 시각은 WallGlow/Doors 안에(#318) — 벽은 손전등이 있어야 보이지만 문은
        # 복도에서 위치를 알 수 있어야 한다(#292로 방 내부를 숨기는 것과는
        # 다른 문제). 광원 차단체는 위 SDPanel(층 씬 루트)에 그대로 남아 방
        # 내부가 계속 안 보인다. 같은 문의 Door_ 마커보다 z가 높아 그 위에
        # 그려지고, 열려서 밀리면 벽 시각 뒤로 숨는다.
        sc.poly2d(f"SDVis_{key}", "WallGlow/Doors",
                  C_LEAF, poly((dl, yl), (dr, yr), (dr, yr + T), (dl, yl + T)), z=2)


def _keepout_for(sc, x0, x1, clear=PROP_CLUE_CLEAR):
    out = []
    for px, py in sc.clue_pts:
        if not x0 - 40 <= px <= x1 + 40:
            continue
        r = min(clear, sc.clue_clear.get((px, py), clear))
        out.append((px - r, py - r, px + r, py + r))
    # 손배치 가구(#215) 위에도 깔지 않는다. 단서 여유(76px)로는 가구 가장자리가
    # 삐져나온다 — 창의체험부 책상은 단서보다 넓다.
    out += [(fx0 - 8, fy0 - 8, fx1 + 8, fy1 + 8)
            for fx0, fy0, fx1, fy1 in sc.furniture if x0 - 40 <= fx0 <= x1 + 40]
    return out


# ── 방 종류별 부속 ───────────────────────────────────────────
# 규격 사각형만 깔면 실험대와 선반이 크기만 다른 상자로 보인다. 단위 위에
# 올리는 소품(PT_), 단위 옆에 붙는 동반 집기(PC_), 벽에 거는 장식(PD_),
# 문에서 먼 구석에 두는 집기(PC_)를 종류마다 다르게 붙인다.

# 종류 -> (이름, 폭 비율, 높이 비율, 색). 단위 안쪽에 들어가는 소품.
PROP_OVERLAY = {
    "office":   ("papers", 0.55, 0.42, C_PAPER),
    "computer": ("monitor", 0.72, 0.52, C_MONITOR),
    "lab":      ("sink", 0.20, 0.60, C_SINK),
    # 창고 선반 위 상자는 걷었다(#758) — 선반이 책 꽂힌 그림이 됐다.
    # 현관 신발장 위 매트는 걷었다(#763) — 신발 든 신발장 그림이다.
    "janitor":  ("papers", 0.55, 0.42, C_PAPER),
    "hall":     ("cup", 0.40, 0.36, C_PAPER),
}

# 종류 -> (이름, 폭, 높이, 색). 단위 아래에 붙는 의자.
PROP_COMPANION = {
    "office":   ("chair", 26, 15, C_CHAIR),
    "computer": ("chair", 22, 14, C_CHAIR),
    "janitor":  ("chair", 26, 15, C_CHAIR),
    "hall":     ("chair", 24, 14, C_CHAIR),
}

# 종류 -> (이름, 폭, 두께, 색). 문 반대쪽 벽 가운데에 거는 장식.
WALL_DECOR = {
    "office":   ("wboard", 200, 10, C_WBOARD),
    "lab":      ("wboard", 170, 10, C_WBOARD),
    "computer": ("wboard", 150, 10, C_WBOARD),
    "janitor":  ("keys", 90, 10, C_KEYBOARD_WALL),
    "nurse":    ("sign", 120, 8, C_SIGN),
    "entrance": ("sign", 160, 10, C_SIGN),
    "storage":  ("sign", 90, 8, C_SIGN),
    "hall":     ("sign", 110, 8, C_SIGN),
}

# 종류 -> (이름, 폭, 높이, 색). 문에서 먼 구석, 벽 여유 띠 안에 세우는 집기.
# 폭은 PROP_EDGE(32)보다 좁아야 단위 격자와 겹치지 않는다.
CORNER_PROP = {
    "computer": ("rack", 28, 46, C_RACK),
    "lab":      ("chem", 28, 60, C_CABINET),
    "office":   ("cabinet", 28, 56, C_CABINET),
    "janitor":  ("bed", 28, 64, C_BED),
    "nurse":    ("chem", 28, 60, C_CABINET),
    "hall":     ("plant", 26, 26, C_PLANT),
    "entrance": ("plant", 26, 26, C_PLANT),
    "toilet":   ("bin", 22, 24, C_BIN),
}

TOILET_SINK = (26, 30)     # 세면대 — 왼쪽 벽 여유 띠에 세로로 세운다
TOILET_URINAL = (22, 26)   # 소변기 — 오른쪽 벽 여유 띠(남자 화장실만)


# 대변기 칸(#262, #265에서 오른쪽 벽으로). 예전에는 막힌 사각형이라 들어갈 수
# 없고 변기도 없었다. 칸막이 세 면 + 열린 앞면으로 만들어 실제로 걸어 들어갈 수
# 있게 한다.
#
# **오른쪽 벽에 등을 대고 세로로 쌓이며 왼쪽으로 열린다**(#265 사용자 결정).
# 세면대는 왼쪽 벽, 소변기는 문 반대쪽 벽으로 간다 — 실제 학교 화장실 배치다.
#
# 크기 기준은 플레이어 **충돌**(캡슐 반경 8·높이 26)이지 스프라이트(60x72)가
# 아니다. 스프라이트가 칸보다 커서 칸막이 위로 삐져나오는 것은 탑다운에서
# 흔한 일이고, 플레이어는 집기 위에 그려진다(#250).
CUB_DEPTH = 96      # 오른쪽 벽에서 왼쪽으로 나오는 깊이(칸막이 포함)
CUB_H = 84          # 칸 하나의 세로 크기(목표) — 남는 높이는 나눠 넓힌다
CUB_PART = 8        # 칸막이 두께
CUB_MIN_H = 52      # 이보다 낮으면 칸을 만들지 않는다
CUB_MAX_DEPTH_RATIO = 0.46   # 방 안쪽 폭 대비 깊이 상한
#   방 중심은 비어 있어야 한다(verify_floor_reach가 방 폴리곤 중심으로 도달성을
#   본다). 깊이를 방 폭의 절반 넘게 잡으면 칸 앞면이 방 중심을 덮는다.


def _toilet_cubicles(sc, key, wr, by0, by1, door, keepout, taken, room_w):
    """오른쪽 벽 [by0,by1] 구간에 대변기 칸을 세로로 쌓는다. 앞(왼쪽)이 열린다."""
    avail = by1 - by0
    if avail < CUB_MIN_H + 2 * CUB_PART:
        return
    depth = min(CUB_DEPTH, room_w * CUB_MAX_DEPTH_RATIO)
    if depth < CUB_PART + 44:
        return
    cx1 = wr                                  # 오른쪽 벽 안쪽 면 = 칸 뒷면
    cx0 = cx1 - depth                         # 칸 앞면(열린 쪽)

    n = max(1, int((avail - CUB_PART) // (CUB_H + CUB_PART)))
    inner_h = (avail - CUB_PART * (n + 1)) / n
    if inner_h < CUB_MIN_H:
        n = max(1, n - 1)
        inner_h = (avail - CUB_PART * (n + 1)) / n
    if inner_h < CUB_MIN_H:
        return
    if any(_overlap((cx0, by0, cx1, by1), k) for k in keepout + taken):
        return

    # 뒷벽 칸막이 한 줄(오른쪽 벽에 붙는다)
    back = (cx1 - CUB_PART, by0, cx1, by1)
    sc.prop(f"{key}_cubback", rect(*back), C_STALL)
    taken.append(back)

    for i in range(n + 1):
        py = by0 + i * (inner_h + CUB_PART)
        # 칸 사이 칸막이는 뒷벽 안쪽 면까지만 온다. 모서리에서 겹치면
        # verify_props가 집기끼리 겹쳤다고 잡는다.
        div = (cx0, py, cx1 - CUB_PART, py + CUB_PART)
        sc.prop(f"{key}_cubdiv{i}", rect(*div), C_STALL)
        taken.append(div)

    for i in range(n):
        iy0 = by0 + CUB_PART + i * (inner_h + CUB_PART)
        iy1 = iy0 + inner_h
        # 변기 — 뒷벽(오른쪽)에 붙인다. 칸을 다 채우면 안 된다: 도달성 격자가
        # 장애물을 플레이어 반경(10)만큼 부풀리므로 변기 앞에 40px은 남아야 한다.
        bw = min(36.0, (cx1 - CUB_PART - cx0) * 0.40)
        bh = min(38.0, inner_h - 16)
        my = (iy0 + iy1) / 2
        bx1 = cx1 - CUB_PART - 6
        sc.prop(f"{key}_bowl{i}", rect(bx1 - bw, my - bh / 2, bx1, my + bh / 2),
                C_TOILET)
        # 열린 문 — 앞쪽 한 귀퉁이에만 짧게. 앞을 가로지르면 못 들어가는 칸으로
        # 보인다.
        sc.decor(f"{key}_cubdoor{i}",
                 rect(cx0, iy0, cx0 + CUB_PART, iy0 + inner_h * 0.42), C_STALLDOOR)
        # 휴지걸이 — 칸막이 위에 얹는다(PT_는 집기 안에 온전히 들어가야 한다).
        sc.overlay(f"{key}_tissue{i}",
                   rect(cx1 - CUB_PART - 13, iy0 - CUB_PART + 1,
                        cx1 - CUB_PART - 1, iy0 - 1), C_TISSUE)


def add_room_fixtures(sc, key, kind, x0, x1, topf, botf, door, keepout, units):
    """방 종류에 맞는 부속을 붙인다. units는 이미 놓인 단위 사각형들이다."""
    wl, wr = x0 + T, x1 - T
    cx = (x0 + x1) / 2
    wt, wb = topf(cx) + T, botf(cx) - T
    iy0, iy1 = wt + PROP_EDGE, wb - PROP_EDGE
    taken = list(units)
    def strip_bounds(sx0, sx1):
        """[sx0,sx1] 구간에서 집기를 놓을 수 있는 세로 범위(벽 안쪽 + 2px).

        #265에서 사선 방을 없앤 뒤로는 어느 x에서 재도 같다. 구간을 받는 꼴은
        남겨 둔다 — 호출부가 이미 그렇게 쓰고 있고, 방 모양이 다시 바뀌어도
        여기만 고치면 된다.
        """
        return topf(sx0) + T + 2, botf(sx1) - T - 2

    # 단위 위 소품 + 단위 아래 의자
    over = PROP_OVERLAY.get(kind)
    comp = PROP_COMPANION.get(kind)
    for i, (ux0, uy0, ux1, uy1) in enumerate(units):
        if over is not None:
            name, fw, fh, color = over
            w = (ux1 - ux0) * fw
            h = (uy1 - uy0) * fh
            mx, my = (ux0 + ux1) / 2, (uy0 + uy1) / 2
            sc.overlay(f"{key}_{name}{i}",
                       rect(mx - w / 2, my - h / 2, mx + w / 2, my + h / 2), color)
        if comp is None:
            continue
        name, cw, ch, color = comp
        mx = (ux0 + ux1) / 2
        cell = (mx - cw / 2, uy1 + 4, mx + cw / 2, uy1 + 4 + ch)
        if cell[3] > iy1 or any(_overlap(cell, k) for k in keepout + taken):
            continue
        sc.prop(f"{key}_{name}{i}", rect(*cell), color)
        taken.append(cell)

    # 문 반대쪽 벽 장식
    deco = WALL_DECOR.get(kind)
    if deco is not None:
        name, dw, dt, color = deco
        dw = min(dw, (wr - wl) * 0.7)
        dy = (wb - dt, wb) if door == "top" else (wt, wt + dt)
        sc.decor(f"{key}_{name}", rect(cx - dw / 2, dy[0], cx + dw / 2, dy[1]), color)

    # 문에서 먼 구석의 집기
    corner = CORNER_PROP.get(kind)
    if corner is not None:
        name, cw, ch, color = corner
        # 좌·우 벽 구석을 문에서 먼 쪽부터 네 자리 시도한다. 수위실은 단서
        # 4개가 방 가운데 띠를 차지해 한 자리만 보면 늘 막혔다.
        # 화장실만 예외로 왼쪽 벽만 쓴다 — 오른쪽 벽은 대변기 칸 자리다.
        # (휴지통이 오른쪽 구석을 차지한 방은 칸이 통째로 취소됐다: 25곳 중 13곳)
        sides = (wl + 2,) if kind == "toilet" else (wl + 2, wr - 2 - cw)
        for sx in sides:
            stop, sbot = strip_bounds(sx, sx + cw)
            order = (sbot - ch, stop) if door == "top" else (stop, sbot - ch)
            spot = None
            for cy0 in order:
                cell = (sx, cy0, sx + cw, cy0 + ch)
                if cell[1] < stop or cell[3] > sbot:
                    continue
                if any(_overlap(cell, k) for k in keepout + taken):
                    continue
                spot = cell
                break
            if spot is not None:
                sc.prop(f"{key}_{name}", rect(*spot), color)
                taken.append(spot)
                break

    # 화장실: 왼쪽 벽 여유 띠에 세면대를 세우고 그 위 벽에 거울을 건다.
    # 칸막이는 반대쪽에 이미 깔려 있어 이 띠가 비어 있다.
    if kind == "toilet":
        # 바닥 줄눈은 `floor_matte` **무늬**가 낸다(#277). 예전에는 여기서
        # 60px마다 폴리곤을 그었는데, 층당 46개의 2x328 막대가 바닥에 누워
        # 있었고 32px 타일 격자와도 어긋났다.
        # 배수구 — 방 가운데 아래쪽. 바닥 표시라 통행에 영향 없다.
        dx, dy = cx, (wt + wb) / 2 + (wb - wt) * 0.18
        sc.floor_mark(f"{key}_drain",
                      rect(dx - 11, dy - 11, dx + 11, dy + 11), C_DRAIN)
        # 바닥 물때 — 배수구 쪽으로 번진 자국 몇 군데.
        for i in range(3):
            sx0 = wl + (wr - wl) * (0.22 + 0.28 * i)
            sy0 = dy - 26 + 18 * (i % 2)
            sc.floor_mark(f"{key}_stain{i}",
                          rect(sx0, sy0, sx0 + 30 + 8 * i, sy0 + 14), C_STAIN)

        # 대변기 칸이 오른쪽 벽을 먼저 차지한다(#265). 나중에 놓으면 청소도구·
        # 휴지통이 이미 그 자리에 서 있어 칸이 안 들어간다.
        ctop, cbot = strip_bounds(wr - CUB_DEPTH, wr)
        _toilet_cubicles(sc, key, wr, ctop, cbot, door, keepout, taken, wr - wl)

        # 소변기 — 남자 화장실만. 오른쪽 벽은 대변기 칸이 쓰므로 문 반대쪽 벽에
        # 가로로 건다.
        if key.startswith("MensRoom"):
            uh, uw = TOILET_URINAL          # 가로로 걸어 폭·높이가 뒤바뀐다
            uy = (wb - 2 - uw) if door == "top" else (wt + 2)
            for i, cell in enumerate(_row(wl + 42, wr - CUB_DEPTH - 10, uy,
                                          uy + uw, uh, 16, keepout + taken)):
                sc.prop(f"{key}_urinal{i}", rect(*cell), C_URINAL)
                taken.append(cell)
                # 소변기 사이 칸막이 — 왼쪽 소변기의 왼 끝에 얇게 걸친다.
                if i > 0:
                    sc.decor(f"{key}_udiv{i}",
                             rect(cell[0] - 9, uy - 6, cell[0] - 3, uy + uw),
                             C_STALLDOOR)

        sw, sh = TOILET_SINK
        # 손건조기는 세면대보다 먼저 자리를 잡는다. 세면대가 왼쪽 띠를 세로로
        # 꽉 채워서 나중에 놓으면 남는 자리가 없다(처음에 0개였다).
        dtop0, dbot0 = strip_bounds(wl, wl + 9)
        # 구석 집기(휴지통)가 문에서 먼 끝을 먼저 차지한다 — 손건조기는
        # 반대쪽 끝에 붙인다. 같은 끝을 노리면 늘 밀려서 0개가 된다.
        dry_y = dtop0 + 4 if door == "top" else dbot0 - 34
        dry = (wl, dry_y, wl + 9, dry_y + 30)
        if not any(_overlap(dry, k) for k in keepout + taken):
            sc.decor(f"{key}_dryer", rect(*dry), C_DRYER)
            taken.append((wl, dry_y - 4, wl + 36, dry_y + 34))
        # 거울은 벽면 wl~wl+6, 세면대는 그 앞 wl+8부터 — 붙여 놓으면 거울이
        # 세면대에 파묻힌다(verify_props가 장식↔집기 겹침을 오류로 잡는다).
        sx = wl + 8
        stop, sbot = strip_bounds(sx, sx + sw)
        placed = _col(sx, sx + sw, stop, sbot, sh, 14, keepout + taken)
        for i, cell in enumerate(placed):
            sc.prop(f"{key}_sink{i}", rect(*cell), C_SINK)
            taken.append(cell)
        if placed:
            top = min(c[1] for c in placed)
            bot = max(c[3] for c in placed)
            sc.decor(f"{key}_mirror", rect(wl, top, wl + 6, bot), C_MIRROR)

        # 환풍기 — 문 쪽 벽, 문 틈 **왼쪽**에. 오른쪽은 대변기 칸이 벽까지 차지해
        # 자리가 없다(오른쪽에 뒀더니 25곳 전부 안 들어갔다).
        fan_y = (wt, wt + WALL_FACE) if door == "top" else (wb - 9, wb)
        fx1 = cx - DOOR / 2 - 20
        fan = (fx1 - 28, fan_y[0], fx1, fan_y[1])
        if fan[0] > wl + 40:
            sc.wall_decor(f"{key}_fan", rect(*fan), C_FAN)

        # 청소도구 — 문 반대쪽 벽 왼쪽 끝. 왼쪽 벽은 세면대가, 오른쪽 벽은 칸이
        # 다 쓴다(둘 다 시도했다가 0개가 나왔다).
        my0 = (wb - 2 - 30) if door == "top" else (wt + 2)
        cursor = wl + 44
        for name, w, h, color in (("mop", 30, 12, C_MOP),
                                  ("bucket", 18, 20, C_BUCKET)):
            cell = (cursor, my0, cursor + w, my0 + h)
            if cell[2] < wr - CUB_DEPTH - 10                     and not any(_overlap(cell, k) for k in keepout + taken):
                sc.prop(f"{key}_{name}", rect(*cell), color)
                taken.append(cell)
                cursor += w + 8


# 휑한 방의 벽 줄(#755) — 종류 -> (옆벽 목록, 안쪽 벽 목록). 항목은
# (이름, 벽에서 나오는 깊이, 벽을 따라 차지하는 길이, 색)이고 목록을 되풀이한다.
# 실측(방 넓이 대비 충돌 집기)으로 보건실 6%·수위실 2.5%·창고 4~6%·과학실 3%·
# 교육실 6%였다 — 격자 집기가 단서·은신처 여유(76px)에 밀려 가운데가 통째로
# 비고 벽도 맨벽이었다. 실제 그런 방은 벽을 따라 장·선반이 선다.
# 깊이는 `PROP_EDGE`(32)보다 얕다 — 벽과 격자 집기 사이 띠 안에 들어간다.
# **안쪽 벽**은 문 반대쪽 벽이다. 창이 있는 벽(보건실 위쪽)은 비운다 — 창가
# 조사(`Window_*`)에 다가갈 수 있어야 한다(`verify_floor_reach`).
LINING = {
    "nurse": ([("chem", 28, 60, C_CABINET), ("shelf", 26, 64, C_SHELF),
               ("sink", 26, 30, C_SINK)], None),
    "janitor": ([("tools", 28, 52, C_METAL), ("shelf", 26, 64, C_SHELF)],
                [("shelf", 26, 64, C_SHELF), ("box", 26, 40, C_CRATE)]),
    "storage": ([("box", 28, 40, C_CRATE), ("box", 28, 34, C_CRATE)],
                [("box", 28, 40, C_CRATE), ("box", 28, 34, C_CRATE)]),
    "lab": ([("chem", 28, 60, C_CABINET), ("shelf", 26, 64, C_SHELF)],
            [("chem", 28, 60, C_CABINET), ("sink", 26, 30, C_SINK)]),
    "hall": ([("shelf", 26, 64, C_SHELF), ("cab", 28, 52, C_CABINET)],
             [("shelf", 26, 64, C_SHELF), ("plant", 26, 26, C_PLANT)]),
    # 현관 — 옆벽에 신발장. 안쪽(아래) 벽은 정문이라 비운다.
    "entrance": ([("shoes", 26, 70, C_SHOES), ("plant", 26, 26, C_PLANT)], None),
}
LINING_GAP = 6


def _line_walls(sc, key, kind, x0, x1, topf, botf, door, keepout):
    """옆벽 둘과 안쪽 벽을 따라 장·선반을 세운다(#755).

    이미 놓인 집기·벽 장식·단서와 은신처 여유(`keepout`)·문 앞을 피한다.
    목록을 되풀이하며 벽을 따라 나아가고, 막히면 조금씩 밀어 다시 본다.
    """
    sides, back = LINING[kind]
    wl, wr = x0 + T, x1 - T
    cx = (x0 + x1) / 2
    wt, wb = topf(cx) + T + WALL_FACE, botf(cx) - T

    def inside(b):
        return b[0] < x1 and b[2] > x0 and b[1] < wb + T and b[3] > topf(cx)

    block = list(keepout)
    block += [b for _, b, _ in sc.prop_rects if inside(b)]
    block += [b for b in sc.decor_rects if inside(b)]
    lane = (cx - DOOR / 2 - PROP_DOOR_PAD, cx + DOOR / 2 + PROP_DOOR_PAD)
    if door == "top":
        block.append((lane[0], wt - WALL_FACE, lane[1], wt + 70))
    elif door == "bottom":
        block.append((lane[0], wb - 70, lane[1], wb))
    n = 0

    def run(a0, a1, cell_of, items):
        """[a0,a1]을 따라 items를 되풀이해 세운다. cell_of(위치, 깊이, 길이)."""
        nonlocal n
        a, i = a0, 0
        while a < a1:
            name, d, ln, color = items[i % len(items)]
            if a + ln > a1:
                # 차례인 것이 안 들어가면 들어가는 짧은 것으로 끝을 채운다(#799).
                # 그냥 멈추면 벽 끝에 장 하나 길이만큼 빈칸이 남는데, 그 칸이
                # 격자 집기 줄과 벽 사이 틈(34px)으로만 이어지면 플레이어(26)는
                # 들어가고 수위(30)는 못 비집는 구석이 된다 — 1층 현관 오른쪽
                # 아래가 추격 중에도 안 잡히는 자리였다.
                short = [it for it in items if a + it[2] <= a1]
                if not short:
                    break
                name, d, ln, color = short[0]
            cell = cell_of(a, d, ln)
            if any(_overlap(cell, k) for k in block):
                a += 8
                continue
            sc.prop(f"{key}_line{n}_{name}", rect(*cell), color)
            block.append(cell)
            n += 1
            i += 1
            a += ln + LINING_GAP

    # 옆벽 — 위에서 아래로.
    run(wt + 2, wb - 2, lambda a, d, ln: (wl + 2, a, wl + 2 + d, a + ln), sides)
    run(wt + 2, wb - 2, lambda a, d, ln: (wr - 2 - d, a, wr - 2, a + ln), sides)
    if back is None or door not in ("top", "bottom"):
        return
    # 안쪽 벽 — 왼쪽에서 오른쪽으로. 옆벽 줄과 모서리에서 겹치지 않게 비켜 선다.
    edge = max(it[1] for it in sides) + 2 + LINING_GAP
    if door == "top":
        run(wl + edge, wr - edge, lambda a, d, ln: (a, wb - 2 - d, a + ln, wb - 2), back)
    else:
        run(wl + edge, wr - edge, lambda a, d, ln: (a, wt + 2, a + ln, wt + 2 + d), back)


def add_props(sc, corridors=(), x1_of=None):
    """방마다 종류에 맞는 집기를 깔고, 복도 벽에 비품을 붙인다.

    add_story·add_hiding 뒤에 불러야 한다 — 단서·은신처 좌표(sc.clue_pts)가
    채워진 뒤라야 그 자리를 피할 수 있다.
    """
    for key, (label, door, x0, x1, topf, botf) in sc.room_meta.items():
        kind = prop_kind(key, label)
        if kind is None:
            continue
        keepout = _keepout_for(sc, x0, x1)
        if kind == "classroom":
            _classroom(sc, key, x0, topf(x0), x1, botf(x1), door, keepout)
            continue
        if kind == "office":
            _office(sc, key, x0, topf(x0), x1, botf(x1), door, keepout)
            continue
        if kind == "principal":
            _principal(sc, key, x0, topf(x0), x1, botf(x1), door, keepout)
            continue
        unit, gap, color = PROP_SPECS[kind]

        def inner_top(x, f=topf):
            return f(x) + T + PROP_EDGE

        def inner_bot(x, f=botf):
            return f(x) - T - PROP_EDGE

        ix0, ix1 = x0 + T + PROP_EDGE, x1 - T - PROP_EDGE
        cx = (x0 + x1) / 2
        height = inner_bot(cx) - inner_top(cx)
        aisle = min(PROP_AISLE_MAX, max(PROP_AISLE_MIN, height * 0.16))

        def mid(x):
            return (inner_top(x) + inner_bot(x)) / 2

        door_gap = (cx - DOOR / 2 - PROP_DOOR_PAD, cx + DOOR / 2 + PROP_DOOR_PAD)
        near = []
        if door == "top":
            near = [(door_gap[0], topf(cx), door_gap[1], mid(cx))]
        elif door == "bottom":
            near = [(door_gap[0], mid(cx), door_gap[1], botf(cx))]

        if kind == "toilet":
            # 화장실은 규격 사각형 대신 대변기 칸을 놓는다(#262).
            # 칸은 add_room_fixtures가 세면대·소변기 자리를 잡은 뒤에 만든다.
            rects = []
        else:
            rects = _fill(inner_top, lambda x: mid(x) - aisle, ix0, ix1, unit, gap,
                          keepout + (near if door == "top" else []))
            rects += _fill(lambda x: mid(x) + aisle, inner_bot, ix0, ix1, unit, gap,
                           keepout + (near if door == "bottom" else []))
        for i, (rx0, ry0, rx1, ry1) in enumerate(rects):
            sc.prop(f"{key}_{i}", rect(rx0, ry0, rx1, ry1), color)
        add_room_fixtures(sc, key, kind, x0, x1, topf, botf, door, keepout, rects)
        if kind in LINING:
            # 벽 줄은 단서 여유를 부서실과 같게 좁힌다(`OFFICE_CLUE_CLEAR`). 공용
            # 76px은 340px 방에서 단서 둘 + 은신처 하나만으로 벽을 거의 다 덮었다.
            _line_walls(sc, key, kind, x0, x1, topf, botf, door,
                        _keepout_for(sc, x0, x1, OFFICE_CLUE_CLEAR))
        if kind == "nurse":
            # 보건실도 북쪽 외벽이라 창이 있다(#708) — 교실과 같은 `_windows()`.
            wt = topf(cx) + T
            _windows(sc, key, (x0, topf(x0), x1, botf(x1)), ix0, ix1,
                     (topf(cx) + botf(cx)) / 2, (wt, wt + WALL_FACE))

    add_corridor_props(sc, corridors, x1_of)


def add_corridor_props(sc, corridors, x1_of=None):
    """복도 벽마다 사물함·게시판·소화기를 붙인다.

    복도가 맨바닥이라 층을 내려가도 같은 회색 통로만 보였다. 사물함은 실체가
    있어 시야도 조금 가리고, 게시판·소화기는 충돌이 없어 통행에 영향이 없다.

    `x1_of`는 `add_ground`와 같은 **복도 오른쪽 끝**이다(#702). 그 너머 방 벽은
    잘린 복도(실체)에 맞닿으므로 아무것도 붙이지 않는다 — 안 그러면 사물함이
    벽 속에 선다(`verify_props`가 잡았다).
    """
    x1_of = x1_of or {}
    for cy0, cy1 in corridors:
        seat = 0          # 벽면 순번 — 몇 칸에 하나씩 정수기를 둔다
        cx_end = x1_of.get(cy0, W - EDGE)
        for key, (label, door, x0, x1, topf, botf) in sc.room_meta.items():
            if not label or x0 >= cx_end:
                continue
            cx = (x0 + x1) / 2
            door_gap = (cx - DOOR / 2 - CORR_DOOR_PAD, cx + DOOR / 2 + CORR_DOOR_PAD)
            keepout = _keepout_for(sc, x0, x1)
            keepout.append((door_gap[0], cy0 - 1, door_gap[1], cy1 + 1))
            # 벽면이 복도의 위쪽인지 아래쪽인지에 따라 장식을 붙이는 방향이
            # 뒤집힌다. 두께가 서로 다르므로(게시판 10, 소화기 22) 각각 벽면에
            # 맞춰 앵커를 잡아야 벽을 파고들지 않는다.
            top_wall = abs(botf(x1) - cy0) < 1
            if top_wall:                         # 방이 복도 위쪽에 접한다
                # 이 방의 아래 벽은 앞면이 복도로 WALL_FACE만큼 내려온다(#268).
                # 사물함·비품을 그만큼 비켜 놓지 않으면 앞면에 가린다.
                base = cy0 + WALL_FACE
                ly0, ly1 = base, base + CORR_LOCKER_D
                wain = (base - WAINSCOT, base)   # 걸레받이는 앞면 **아래 끝**에
                pil = (cy0, base)                # 기둥은 앞면 전체를 덮는다

                def face(depth, base=base):
                    return base, base + depth
            elif abs(topf(x0) - cy1) < 1:        # 방이 복도 아래쪽에 접한다
                # 이쪽 벽의 앞면은 방 안으로 내려가므로 복도 쪽은 그대로 쓴다.
                ly0, ly1 = cy1 - CORR_LOCKER_D, cy1
                wain = (cy1, cy1 + WAINSCOT)
                pil = (cy1, cy1 + T)

                def face(depth, base=cy1):
                    return base - depth, base
            else:
                continue
            # 걸레받이와 기둥 — 벽 띠 안에 그린다. 사물함은 벽 바깥(복도 쪽)에
            # 서므로 가리지 않는다. WallGlow 안이라 벽 위에 그려지고 어둠을
            # 받지 않는다 — 벽과 같은 취급이다.
            gap0, gap1 = cx - DOOR / 2, cx + DOOR / 2
            # 외부 벽 앞면(#727)에는 징두리·밑선이 이미 그려져 있어 걸레받이를
            # 덧대면 두 겹이 된다 — 그림이 있으면 건너뛴다.
            wain_segs = () if WALL_FACE_ART in EXT_SIZES else ((x0 + T, gap0), (gap1, x1 - T))
            for seg0, seg1 in wain_segs:
                if seg1 - seg0 > 20:
                    sc.wall_decor(f"Wain_{key}_{int(cy0)}_{int(seg0)}",
                                  rect(seg0, wain[0], seg1, wain[1]), C_WAINSCOT)
            px = x0 + T + PILASTER_GAP
            pi = 0
            while px < x1 - T - PILASTER[0]:
                if not (gap0 - 24 < px < gap1 + 24):
                    sc.wall_decor(f"Pil_{key}_{int(cy0)}_{pi}",
                                  rect(px, pil[0], px + PILASTER[0], pil[1]),
                                  C_PILASTER)
                    pi += 1
                px += PILASTER_GAP

            # 문 앞 발판 — 복도 바닥에 리듬을 준다. 장식이라 통행에 영향 없음.
            if door in ("top", "bottom"):
                mw, mh = CORR_MAT
                my0, my1 = face(mh + 6)
                sc.decor(f"Mat_{key}_{int(cy0)}",
                         rect(cx - mw / 2, min(my0, my1) + 4,
                              cx + mw / 2, min(my0, my1) + 4 + mh), C_MAT)
            # 정수기 — 벽면 네 곳마다 하나. 사물함보다 먼저 자리를 잡고,
            # 그 자리를 keepout에 넣어 사물함이 겹치지 않게 한다.
            seat += 1
            # 소화전 함은 사물함보다 먼저 자리를 잡는다. 자투리 벽면을
            # 기다리면 사물함이 벽을 다 먹어서 한 개도 안 걸린다.
            if seat % 3 == 0:
                hw, hh = CORR_HYDRANT
                top_side = abs(botf(x1) - cy0) < 1
                hy0, hy1 = (cy0, cy0 + hh) if top_side else (cy1 - hh, cy1)
                cell = (x1 - T - 8 - hw, hy0, x1 - T - 8, hy1)
                if not any(_overlap(cell, k) for k in keepout):
                    sc.decor(f"Hydrant_{key}_{int(cy0)}", rect(*cell), C_HYDRANT)
                    keepout.append((cell[0] - 8, ly0 - 1, cell[2] + 8, ly1 + 1))
            if seat % 4 == 0:
                ww, wh = CORR_WATER
                wy0, wy1 = (cy0, cy0 + wh) if abs(botf(x1) - cy0) < 1 else (cy1 - wh, cy1)
                cell = (x0 + T + 6, wy0, x0 + T + 6 + ww, wy1)
                if not any(_overlap(cell, k) for k in keepout):
                    sc.prop(f"Corr_{key}_{int(cy0)}_water", rect(*cell), C_WATER)
                    sc.corridor_props.append(cell)
                    keepout.append((cell[0] - 8, ly0 - 1, cell[2] + 8, ly1 + 1))
            # 복도 사물함은 **절차 그림의 낮은 상자**다. #721에서 철제 사물함(키 큰
            # 3/4 그림)으로 바꿨다가 "분위기에 안 맞는다"(사용자, #730)로 되돌렸다 —
            # 깨끗한 미국식 철제 사물함이 낡은 밤 학교와 어긋났다. 키 큰 집기 방식
            # (`Scene.tall_prop`·`verify_props`의 PW_ 검사)은 다른 물건에 쓸 수 있게 남겼다.
            placed = _row(x0 + T, x1 - T, ly0, ly1, CORR_LOCKER_W,
                          CORR_LOCKER_GAP, keepout)
            for i, r4 in enumerate(placed):
                sc.prop(f"Corr_{key}_{int(cy0)}_{i}", rect(*r4), C_LOCKER)
                sc.corridor_props.append(r4)
            # 사물함이 못 들어간 벽면(문 옆 자투리)에 소화기와 게시판을 건다
            taken = [(a, ly0, b, ly1) for a, _, b, _ in placed]
            spans = _free_spans(x0 + T, x1 - T, ly0, ly1, keepout + taken,
                                floor_w=CORR_FIRE[0] + 8)
            for j, (sx0, sx1) in enumerate(spans):
                # 자투리 폭에 맞춰 가려 건다. 무조건 소화기부터 걸면 좁은
                # 자투리마다 소화기만 늘어서고 게시판이 한 장도 안 남는다.
                fw, fh = CORR_FIRE
                width = sx1 - sx0
                nx0 = sx0
                if width >= 90 or width < 44:
                    fy0, fy1 = face(fh)
                    sc.decor(f"Fire_{key}_{int(cy0)}_{j}",
                             rect(sx0 + 4, fy0, sx0 + 4 + fw, fy1), C_FIRE)
                    nx0 = sx0 + fw + 12
                if sx1 - nx0 >= 40:
                    w = min(CORR_NOTICE_W, sx1 - nx0 - 8)
                    mx = (nx0 + sx1) / 2
                    ny0, ny1 = face(CORR_NOTICE_D)
                    sc.decor(f"Notice_{key}_{int(cy0)}_{j}",
                             rect(mx - w / 2, ny0, mx + w / 2, ny1), C_NOTICE)


def room_floor(key, label):
    """방 바닥색. 막힌 공간은 더 어둡게 해 들어갈 수 없는 곳임을 드러낸다."""
    kind = prop_kind(key, label)
    if kind is None:
        return C_BLOCKED_FLOOR if not label else C_ROOM
    return ROOM_FLOOR.get(kind, C_ROOM)


# ── 바닥 구역 · 복도 분위기 ──────────────────────────────────
# 맵 전체가 C_FLOOR 한 색이고 방만 조금 어두워서, 복도인지 방인지 화장실인지
# 창고인지가 바닥으로 전혀 읽히지 않았다. 구역마다 바닥을 따로 칠한다.
#
# 레이어 순서가 곧 그리기 순서다(먼저 선언된 형제가 먼저 그려진다):
#   Floor(맵 전체 바탕) → Ground(복도 바닥·타일 이음매) → Rooms(방 바닥)
#   → Props(집기) → Stairwells → WallGlow(벽·문·라벨, CanvasLayer)
# Ground는 충돌이 없는 순수 시각 레이어다.
PLANK = 64            # 마루 널 폭
PLANK_SEAM = 2        # 널 이음매 두께
PLANK_JOINT = 560     # 널 이음매 간격(줄마다 엇갈림)


def add_ground(sc, corridors, x1_of=None):
    """복도 바닥을 깐다.

    Rooms보다 먼저 선언된 Ground 아래에 들어가므로 방 바닥이 이 위에 덮인다 —
    복도 띠가 방과 겹쳐도 결과가 어긋나지 않는다.

    널 선은 **폴리곤이 아니라 `floor_board` 무늬가 낸다**(#268). #242는 64px마다
    Polygon2D로 그렸는데, 널을 직각으로 돌리자 층당 150개가 넘게 생겨 노드
    예산을 넘겼다. 무늬로 옮기니 노드 0개에 타일 격자(32px)와도 정확히 맞는다.

    `x1_of`는 **복도 위쪽 y → 오른쪽 끝**이다(#702). 앞에 아무것도 없는 막다른
    꼬리를 자를 때 쓴다 — 잘린 자리는 `add_infill`이 실체로 메운다.
    """
    x1_of = x1_of or {}
    for cy0, cy1 in corridors:
        cx1 = x1_of.get(cy0, W - EDGE)
        sc.ground(f"Corridor_{int(cy0)}", rect(EDGE, cy0, cx1, cy1),
                  C_CORRIDOR)


# ── 빈 구역 메우기 (#295) ──────────────────────────────────────────
# 방도 복도도 아닌 빈 구역이 층마다 수십만 px² 남는다. 복도 마루는 가로
# 직사각형 띠로만 깔리는데, 방은 그 띠 안에서 x 구간 일부만 차지해서
# (1) 중간·남쪽·하단 띠에서 방이 없는 x 구간과 (2) 중앙다리 본체가
# 바닥칠도 실체도 없이 남는다. #265로 모든 방이 축정렬이 된 뒤로는 사선
# 경계도 사다리꼴도 필요 없다 — 직사각형 하나로 끝난다.
def gaps_in(spans, lo, hi, min_w=8):
    """[lo,hi]에서 spans(x0,x1 목록)가 덮지 않은 구간. 붙어 있는 방은 걸러진다."""
    out, x = [], lo
    for a, b in sorted(spans):
        if a - x >= min_w:
            out.append((x, a))
        x = max(x, b)
    if hi - x >= min_w:
        out.append((x, hi))
    return out


def fill_band_gap(sc, key, x0, x1, y0, y1):
    """막다른 구역을 실체(충돌+광원차단)로 메운다 — 수위 스폰 후보에서 뺀다(#159)."""
    sc.solid(f"WC_{key}", "RoomWalls", rect(x0, y0, x1, y1))


def ground_band_gap(sc, key, x0, x1, y0, y1):
    """남북으로 이어지는 통로 구간에 복도와 같은 마루를 깐다.

    널 이음매는 `floor_board` 무늬가 32px 주기로 낸다(#268) — 복도 바닥과
    똑같이 `sc.ground()`를 쓰면 이어붙는 선까지 저절로 맞는다.
    """
    sc.ground(key, rect(x0, y0, x1, y1), C_CORRIDOR)


def add_infill(sc, fl, spec):
    """층마다 남은 빈 구역을 마루(통로) 또는 실체(막다른 곳)로 메운다.

    중앙다리는 공백 구역을 가로지르는 유일한 남북 통로다(중간 띠 접근로 →
    다리 본체 → 남쪽 띠 접근로). 그 x 구간에 걸리는 틈은 마루를 깔고,
    나머지는 다시 걸어 들어갈 수 없게 막는다.
    """
    if fl == 1:
        stx0, _sty0, stx1, sty1 = FLOOR1["stair"]
        bottom = [(stx0, stx1)] + [(x0, x1) for _, _, x0, y0, x1, _y1, _d
                                    in FLOOR1["rooms"] if y0 == F1_BOT_Y0]
        for i, (gx0, gx1) in enumerate(gaps_in(bottom, EDGE, F1W - EDGE)):
            fill_band_gap(sc, f"GapBot{i}", gx0, gx1, F1_BOT_Y0, F1_BOT_Y1)
        # 계단실이 하단 띠보다 얕으면 그 아래 자투리를 메운다(#708부터는
        # 띠를 꽉 채워 낼 것이 없다).
        if sty1 < F1_BOT_Y1:
            fill_band_gap(sc, "GapStair", stx0, stx1, sty1, F1_BOT_Y1)
        # 상단 띠에도 틈이 생기면(방 표를 고칠 때) 같이 메운다. 교무실은
        # `rooms`가 아니라 `staff`에 있어 따로 넣어야 한다.
        top = [(x0, x1) for _, _, x0, _y0, x1, y1, _d in FLOOR1["rooms"]
               if y1 == F1_TOP_Y1]
        top.append((FLOOR1["staff"][0], FLOOR1["staff"][2]))
        for i, (gx0, gx1) in enumerate(gaps_in(top, EDGE, F1W - EDGE)):
            fill_band_gap(sc, f"GapTop{i}", gx0, gx1, F1_TOP_Y0, F1_TOP_Y1)
        # 얕게 깎은 방(#761) — 외벽과 방 사이를 메운다.
        for key, _lb, x0, y0, x1, y1, _d in FLOOR1["rooms"]:
            if y1 == F1_TOP_Y1 and y0 > F1_TOP_Y0:
                fill_band_gap(sc, f"GapAbove{key}", x0, x1, F1_TOP_Y0, y0)
        return

    def bridge_lane(gx0, gx1):
        """중앙다리 x 구간을 품은 틈만 남북 통로다 — 나머지는 막다른 곳."""
        return gx0 < BRIDGE_X1 and gx1 > BRIDGE_X0

    # 중간 띠 — 계단실 A + 화장실·막힌공간 사이의 틈.
    mid = [(STAIR_A[0], STAIR_A[2])] + [(x0, x1) for _, _, x0, x1 in MID_LEFT + MID_RIGHT]
    for i, (gx0, gx1) in enumerate(gaps_in(mid, EDGE, W - EDGE)):
        if bridge_lane(gx0, gx1):
            ground_band_gap(sc, f"MidLane{i}", gx0, gx1, MID_Y0, MID_Y1)
        else:
            fill_band_gap(sc, f"GapMid{i}", gx0, gx1, MID_Y0, MID_Y1)

    # 중앙다리 본체 — BridgeL/R 벽으로 이미 둘러싸여 있으니 마루만 깐다.
    # 공백 띠가 없으면(#710) 접근로가 곧장 남쪽 복도에 닿아 낼 것이 없다.
    if has_void_band():
        ground_band_gap(sc, "Bridge", BRIDGE_X0, BRIDGE_X1, BRIDGE_Y0, BRIDGE_Y1)

    # 남쪽 특별실동 — 다리에서 아래 복도로 이어지는 구간만 통로다.
    # **하단 띠가 없는 층은 그 구간도 막는다**(#702) — 이어질 하단 복도가 없어
    # 420px짜리 막다른 길이 된다(2층 미리보기에서 보였다).
    bottom = has_bottom_band(fl, spec)
    south = [(x0, x1) for _, _, x0, x1 in spec["south_left"] + spec["south_right"]]
    for i, (gx0, gx1) in enumerate(gaps_in(south, EDGE, W - EDGE)):
        if bottom and bridge_lane(gx0, gx1):
            ground_band_gap(sc, f"SouthLane{i}", gx0, gx1, SOUTH_Y0, SOUTH_Y1)
        else:
            fill_band_gap(sc, f"GapSouth{i}", gx0, gx1, SOUTH_Y0, SOUTH_Y1)

    # 하단 띠가 없는 층(#702)은 캔버스가 남쪽 특별실동 바로 아래에서 끝난다 —
    # 메울 띠도, 하단 복도도 없다.
    if not has_bottom_band(fl, spec):
        return

    # 하단 복도의 잘린 꼬리(#702) — 앞에 아무것도 없는 막다른 복도였던 자리.
    bot_end = bottom_corridor_end(fl, spec)
    if bot_end < W - EDGE:
        fill_band_gap(sc, "GapBotCorridor", bot_end, W - EDGE, SOUTH_Y1, BOT_Y0)

    # 하단 띠 — 방과 계단실 B 사이의 빈 구간(전부 막다른 곳).
    # 계단실을 없앤 층(#398)은 그 x 구간도 빈 것으로 넘겨 실체로 메운다.
    gone = NO_STAIRWELL.get(fl, set())
    bot = ([] if 1 in gone else [(STAIR_B[0], STAIR_B[2])]) \
        + [(x0, x1) for _, _, x0, x1 in spec["bottom_left"] + BOTTOM_RIGHT]
    for i, (gx0, gx1) in enumerate(gaps_in(bot, EDGE, W - EDGE)):
        fill_band_gap(sc, f"GapBot{i}", gx0, gx1, BOT_Y0, BOT_Y1)
    # 계단실 B 아래 남는 띠(계단실 2440 < 하단 띠 2480).
    # 계단실을 없앤 층은 위에서 띠 전체를 메웠으므로 여기서 또 낼 것이 없다.
    if 1 not in gone:
        fill_band_gap(sc, "GapStairB", STAIR_B[0], STAIR_B[2], STAIR_B[3], BOT_Y1)


def has_void_band():
    """중간 띠와 남쪽 복도 사이에 공백 띠(건물 밖)가 있는가(#710에서 없앴다)."""
    return BRIDGE_Y1 > BRIDGE_Y0


def has_bottom_band(fl, spec):
    """하단 띠에 쓸모가 있는가 — 방이나 계단실 B가 하나라도 있어야 한다(#702).

    2층은 하단 왼쪽 방이 원래 없고, 하단 계단실은 #398에서, 하단 오른쪽
    화장실은 #692에서 없어져 **하단 복도(2240px)와 하단 띠가 아무것도 안 잇는
    채로** 남았다. 그 복도의 유일한 쓰임은 3층 하단 계단의 착지점이었는데,
    그것은 `floor_manager.ARRIVE_OVERRIDE`가 남쪽 복도로 옮긴다.
    """
    return bool(spec["bottom_left"] or BOTTOM_RIGHT) \
        or 1 not in NO_STAIRWELL.get(fl, set())


def floor_height(fl, spec):
    """층 캔버스 높이. 하단 띠가 없으면 남쪽 특별실동 바로 아래에서 끝난다(#702).

    `floor_manager.FLOOR_BOUNDS`가 같은 값을 쥐어야 한다 — 어긋나면
    `verify_floor_reach.check_camera`가 잡는다.
    """
    return H if has_bottom_band(fl, spec) else SOUTH_Y1 + EDGE


def bottom_corridor_end(fl, spec):
    """하단 복도의 오른쪽 끝(#702). 그 너머 앞에 아무것도 없으면 자른다.

    3층은 하단 오른쪽 방이 없어(#692) 계단실 B(x ~1890) 너머 370px이 문 하나
    없는 막다른 복도였다. 하단 방과 계단실 B 중 가장 오른쪽 것까지만 깐다.
    """
    ends = [x1 for _, _, _x0, x1 in spec["bottom_left"] + BOTTOM_RIGHT]
    if 1 not in NO_STAIRWELL.get(fl, set()):
        ends.append(STAIR_B[2])
    return max(ends) if ends else W - EDGE


def build_common(fl, spec):
    sc = Scene()
    sc.floor_no = fl
    hf = floor_height(fl, spec)
    bottom = has_bottom_band(fl, spec)
    sc.rect_shapes = [("RectangleShape2D_wall_h", f"Vector2({W}, 40)"),
                      ("RectangleShape2D_wall_v", f"Vector2(40, {hf})")]
    sc.rect_shapes += [("RectangleShape2D_stair_zone", "Vector2(240, 56)"),
                       ("RectangleShape2D_key_zone", "Vector2(48, 48)"),
                       # 근접 클로즈업(#451) — 조사 존(48)보다 훨씬 넓다.
                       ("RectangleShape2D_near_zone", "Vector2(240, 240)"),
                       ("RectangleShape2D_door_zone", "Vector2(140, 60)"),
                      ("RectangleShape2D_window_zone", "Vector2(170, 52)"),
                      ("RectangleShape2D_exam_zone",
                       f"Vector2({EXAMINE_ZONE[0]}, {EXAMINE_ZONE[1]})")]

    sc.node('[node name="SchoolFloor" type="Node2D"]\n' + TEX_FLAGS)
    sc.poly2d("Floor", ".", C_FLOOR, rect(0, 0, W, hf))
    sc.node('[node name="Ground" type="Node2D" parent="."]\n')
    sc.node('[node name="WallGlow" type="CanvasLayer" parent="."]\n'
            'layer = 1\nfollow_viewport_enabled = true\n')
    sc.node('[node name="Rooms" type="Node2D" parent="."]\n')
    sc.node('[node name="RoomMarks" type="Node2D" parent="."]\n')
    sc.node('[node name="Props" type="Node2D" parent="."]\n')
    add_lights_root(sc)
    sc.node('[node name="Stairwells" type="Node2D" parent="."]\n')
    # 벽·문·계단 시각은 **레이어 0**이다(#307). CanvasLayer(WallGlow)에
    # 두면 어둠도 손전등도 안 받아 시야 밖에서도 100% 밝기로 보였다.
    # Stairwells **뒤**라야 집기 위에 그려진다 — 선언 순서가 곧 레이어다.
    sc.node('[node name="Structures" type="Node2D" parent="."]\n')
    # 키 큰 집기 그림(#721) — 벽 **뒤**에 선언해야 앞면 위에 그려진다.
    sc.node('[node name="TallProps" type="Node2D" parent="."]\n')
    # 표시는 CanvasLayer에 있어 어둠·시야 마스크를 안 받는다 — 거리만 맞으면
    # 벽 뒤·닫힌 문 너머 단서까지 떴다(#343). 광선으로 시야를 확인한다.
    # **은신처 표시(`Mark_Hide*`)만 면제**다(스크립트의 `LOS_EXEMPT`).
    sc.node('[node name="Marks" type="Node2D" parent="WallGlow"]\n'
            + 'script = ExtResource("8_marks")\n'
            + 'require_line_of_sight = true\n')
    # 방 이름도 거리로 껐다 켠다(#307). 벽이 레이어 0으로 내려가 캄캄해졌는데
    # 라벨만 허공에 떠 있으면 더 이상하다. 표시(Marks)보다 멀리서 보여야
    # 어느 방인지 알고 다가갈 수 있으므로 반경을 키운다.
    sc.node('[node name="Labels" type="Node2D" parent="WallGlow"]\n'
            + 'script = ExtResource("8_marks")\n'
            + 'reveal_distance = 420.0\n'
            + 'full_distance = 300.0\n')
    # 문(#318)은 벽과 달리 손전등 없이도 보여야 한다 — 안 그러면 복도에서 문의
    # 위치를 알 수 없다. 방 내부를 숨기는 것(#292)과는 다른 문제라 라벨과 같은
    # 반경으로 WallGlow에 둔다. 광원 차단체(방 내부를 가리는 쪽)는 그대로
    # 층 씬 루트(SlideDoor_<key>/SDPanel)에 남아 어둠 규칙에 영향을 주지 않는다.
    sc.node('[node name="Doors" type="Node2D" parent="WallGlow"]\n'
            + 'script = ExtResource("8_marks")\n'
            + 'reveal_distance = 420.0\n'
            + 'full_distance = 300.0\n')
    sc.node('[node name="RoomWalls" type="StaticBody2D" parent="."]\n')
    sc.node('[node name="WallBases" type="StaticBody2D" parent="."]\n')
    sc.node('[node name="PropBodies" type="StaticBody2D" parent="."]\n')
    sc.node('[node name="StairWalls" type="StaticBody2D" parent="."]\n')

    # 북쪽 교실 8칸 (문은 아래변)
    for i, nm in enumerate(spec["north"]):
        x0, x1 = north_x(i, len(spec["north"]))
        key = f"North{i+1}"
        y0 = NORTH_Y1 - NORTH_DEPTH.get((fl, key), NORTH_Y1 - NORTH_Y0)
        add_room(sc, key, nm, x0, y0, x1, NORTH_Y1, "bottom")
        if y0 > NORTH_Y0:
            fill_band_gap(sc, f"GapAbove{key}", x0, x1, NORTH_Y0, y0)
            sc.inner_rooms.add(key)

    # 중간 띠 좌 — 문은 북쪽 복도(위)로 낸다
    for key, lb, x0, x1 in MID_LEFT:
        add_room(sc, key, lb, x0, MID_Y0, x1, MID_Y1, "top" if lb else None)
    # 중간 띠 우(사선) — 문은 위쪽 복도
    for key, lb, x0, x1 in MID_RIGHT:
        add_room(sc, key, lb, x0, MID_Y0, x1, MID_Y1, "top" if lb else None)

    # 계단실. `NO_STAIRWELL`에 든 자리는 **계단실 자체를 안 낸다**(#398).
    # #400에서 입구만 벽으로 막았더니 들어갈 수 없는 계단실이 도면에 그대로
    # 남아, 슬래브·디딤판·난간이 보이는데 문이 없는 방이 됐다 — 게임이 "층별
    # 열쇠로 계단을 연다"는 규칙 위에 있으니 있지도 않은 열쇠를 찾게 만든다.
    # 그 자리는 `add_infill()`이 하단 띠의 빈 구간으로 보고 실체로 메운다.
    gone = NO_STAIRWELL.get(fl, set())
    if 0 not in gone:
        add_stairwell(sc, "StairA", *STAIR_A)
        add_stair_markers(sc, "StairA", *STAIR_A, floor=fl)
    if 1 not in gone:
        add_stairwell(sc, "StairB", *STAIR_B)
        add_stair_markers(sc, "StairB", *STAIR_B, floor=fl)
    if fl in LOCKED:
        add_stair_locks(sc, fl, LOCKED[fl], [STAIR_A, STAIR_B])

    # 공백 구역(건물 밖) 봉인 — 중앙다리 폭만 열어 둔다. #710에서 공백 띠를
    # 없앴으므로 지금은 아무것도 안 낸다(`has_void_band()`).
    if has_void_band():
        sc.wall("VoidTopL", rect(0, MID_Y1, BRIDGE_X0, MID_Y1 + T))
        sc.wall("VoidTopR", rect(BRIDGE_X1, MID_Y1, W - EDGE, MID_Y1 + T))
        # 아래 경계: 남쪽 복도와 맞닿는 수평선
        sc.wall("VoidBotL", rect(0, VOID_Y1 - T, BRIDGE_X0, VOID_Y1))
        sc.wall("VoidBotR", rect(BRIDGE_X1, VOID_Y1 - T, W - EDGE, VOID_Y1))
        # 공백 구역 내부를 메워 통행 후보에서 뺀다(수위 스폰 방지)
        fill_void(sc, "VoidFillL", 0, BRIDGE_X0 - T, lambda x: MID_Y1 + T, VOID_Y1 - T)
        fill_void(sc, "VoidFillR", BRIDGE_X1 + T, W - EDGE,
                  lambda x: MID_Y1 + T, VOID_Y1 - T)

    # 복도 오른쪽 끝 마개 — 오른쪽 교실을 걷어내고 폭을 줄이면서 복도가 마루만
    # 깔린 채 열려 끝났다. 방 동쪽 벽(W-EDGE-T ~ W-EDGE)과 같은 선에 벽을 세운다.
    # 하단 복도는 **그 너머 앞에 아무것도 없으면 일찍 끝난다**(#702).
    bot_end = bottom_corridor_end(fl, spec)
    ends = [(NORTH_Y1, MID_Y0, W - EDGE), (VOID_Y1, SOUTH_Y0, W - EDGE)]
    if bottom:
        ends.append((SOUTH_Y1, BOT_Y0, bot_end))
    for cy0, cy1, cx1 in ends:
        sc.wall(f"CorridorEnd_{int(cy0)}", rect(cx1 - T, cy0, cx1, cy1))

    # 중앙다리 — 좌·우 벽(공백 띠가 있을 때만)
    if has_void_band():
        sc.wall("BridgeL", rect(BRIDGE_X0 - T, BRIDGE_Y0, BRIDGE_X0, BRIDGE_Y1))
        sc.wall("BridgeR", rect(BRIDGE_X1, BRIDGE_Y0, BRIDGE_X1 + T, BRIDGE_Y1))

    # 남쪽 동
    for key, lb, x0, x1 in spec["south_left"] + spec["south_right"]:
        add_room(sc, key, lb, x0, SOUTH_Y0, x1, SOUTH_Y1, "top")
    # 하단 띠
    for key, lb, x0, x1 in spec["bottom_left"] + BOTTOM_RIGHT:
        add_room(sc, key, lb, x0, BOT_Y0, x1, BOT_Y1, "top")

    add_furniture(sc, fl)
    add_story(sc, fl)
    add_hiding(sc, fl)
    corridors = [(NORTH_Y1, MID_Y0), (VOID_Y1, SOUTH_Y0)]
    if bottom:
        corridors.append((SOUTH_Y1, BOT_Y0))
    # 하단 복도만 일찍 끝날 수 있다(#702) — 나머지는 캔버스 폭 그대로.
    add_ground(sc, corridors, x1_of={SOUTH_Y1: bot_end})
    add_infill(sc, fl, spec)
    add_props(sc, corridors, x1_of={SOUTH_Y1: bot_end})
    add_clutter(sc)
    add_examine(sc)
    add_sliding_doors(sc)
    add_outer(sc, W, hf)
    return sc


def build_floor1():
    sc = Scene()
    sc.floor_no = 1
    sc.rect_shapes = [("RectangleShape2D_wall_h", f"Vector2({F1W}, 40)"),
                      ("RectangleShape2D_wall_v", f"Vector2(40, {F1H})"),
                      ("RectangleShape2D_stair_zone", "Vector2(240, 56)"),
                      ("RectangleShape2D_key_zone", "Vector2(48, 48)"),
                      ("RectangleShape2D_near_zone", "Vector2(240, 240)"),
                      ("RectangleShape2D_door_zone", "Vector2(140, 60)"),
                      ("RectangleShape2D_window_zone", "Vector2(170, 52)"),
                      ("RectangleShape2D_exam_zone",
                       f"Vector2({EXAMINE_ZONE[0]}, {EXAMINE_ZONE[1]})")]
    sc.node('[node name="SchoolFloor" type="Node2D"]\n' + TEX_FLAGS)
    sc.poly2d("Floor", ".", C_FLOOR, rect(0, 0, F1W, F1H))
    sc.node('[node name="Ground" type="Node2D" parent="."]\n')
    sc.node('[node name="WallGlow" type="CanvasLayer" parent="."]\n'
            'layer = 1\nfollow_viewport_enabled = true\n')
    sc.node('[node name="Rooms" type="Node2D" parent="."]\n')
    sc.node('[node name="RoomMarks" type="Node2D" parent="."]\n')
    sc.node('[node name="Props" type="Node2D" parent="."]\n')
    add_lights_root(sc)
    sc.node('[node name="Stairwells" type="Node2D" parent="."]\n')
    # 벽·문·계단 시각은 **레이어 0**이다(#307). CanvasLayer(WallGlow)에
    # 두면 어둠도 손전등도 안 받아 시야 밖에서도 100% 밝기로 보였다.
    # Stairwells **뒤**라야 집기 위에 그려진다 — 선언 순서가 곧 레이어다.
    sc.node('[node name="Structures" type="Node2D" parent="."]\n')
    # 키 큰 집기 그림(#721) — 벽 **뒤**에 선언해야 앞면 위에 그려진다.
    sc.node('[node name="TallProps" type="Node2D" parent="."]\n')
    # 표시는 CanvasLayer에 있어 어둠·시야 마스크를 안 받는다 — 거리만 맞으면
    # 벽 뒤·닫힌 문 너머 단서까지 떴다(#343). 광선으로 시야를 확인한다.
    # **은신처 표시(`Mark_Hide*`)만 면제**다(스크립트의 `LOS_EXEMPT`).
    sc.node('[node name="Marks" type="Node2D" parent="WallGlow"]\n'
            + 'script = ExtResource("8_marks")\n'
            + 'require_line_of_sight = true\n')
    # 방 이름도 거리로 껐다 켠다(#307). 벽이 레이어 0으로 내려가 캄캄해졌는데
    # 라벨만 허공에 떠 있으면 더 이상하다. 표시(Marks)보다 멀리서 보여야
    # 어느 방인지 알고 다가갈 수 있으므로 반경을 키운다.
    sc.node('[node name="Labels" type="Node2D" parent="WallGlow"]\n'
            + 'script = ExtResource("8_marks")\n'
            + 'reveal_distance = 420.0\n'
            + 'full_distance = 300.0\n')
    # 문(#318)은 벽과 달리 손전등 없이도 보여야 한다 — 안 그러면 복도에서 문의
    # 위치를 알 수 없다. 방 내부를 숨기는 것(#292)과는 다른 문제라 라벨과 같은
    # 반경으로 WallGlow에 둔다. 광원 차단체(방 내부를 가리는 쪽)는 그대로
    # 층 씬 루트(SlideDoor_<key>/SDPanel)에 남아 어둠 규칙에 영향을 주지 않는다.
    sc.node('[node name="Doors" type="Node2D" parent="WallGlow"]\n'
            + 'script = ExtResource("8_marks")\n'
            + 'reveal_distance = 420.0\n'
            + 'full_distance = 300.0\n')
    sc.node('[node name="RoomWalls" type="StaticBody2D" parent="."]\n')
    sc.node('[node name="WallBases" type="StaticBody2D" parent="."]\n')
    sc.node('[node name="PropBodies" type="StaticBody2D" parent="."]\n')
    sc.node('[node name="StairWalls" type="StaticBody2D" parent="."]\n')

    for key, lb, x0, y0, x1, y1, door in FLOOR1["rooms"]:
        add_room(sc, key, lb, x0, y0, x1, y1, door)
    # 교무실(사선)
    sx0, sy0, sx1, sy1 = FLOOR1["staff"]
    add_room(sc, "StaffRoom", "교무실", sx0, sy0, sx1, sy1, "bottom")
    add_stairwell(sc, "StairA", *FLOOR1["stair"])
    add_stair_markers(sc, "StairA", *FLOOR1["stair"], floor=1)
    # 1층 계단에는 자물쇠가 없다(#396) — LOCKED 주석 참조.
    # **북쪽 봉인 공백이 없어졌다**(#498). 예전에는 도면상 건물이 아래쪽 절반뿐이라
    # y 0~1020(맵의 40%)에 경계벽을 세우고 안을 메웠다 — 걸어 들어갈 수도 채울
    # 수도 없는 구역이었다. 캔버스를 1500으로 줄여 그 절반을 통째로 없앴다.

    # 현관 정문 — 방 아래변(건물 바깥쪽)에 보이는 문. ExitDoor 상호작용도 이 앞이다.
    _lobby = f1_room("Entrance")
    ex0, ey1, ex1 = _lobby[2], F1_BOT_Y1, _lobby[4]
    sc.poly2d("Door_FrontGate", "WallGlow/Doors", C_DOOR,
              rect((ex0 + ex1) / 2 - DOOR / 2, ey1 - T, (ex0 + ex1) / 2 + DOOR / 2, ey1), z=1)

    # ── 현관 빛(#498) ────────────────────────────────────────
    # **이 층이 밝은 이유다.** 층 어둠을 올린 것(`floor_manager`의 층별 표)만으로는
    # "왜 밝은지"가 화면에 없다 — 밝음의 출처가 정문이어야 계단에서 내려온
    # 플레이어가 그쪽으로 걷는다.
    #
    # 광원 묶음을 **항상 켜 둔다**(`always_on`). 다른 방 달빛은 문이 열렸거나
    # 안에 있을 때만 켜지지만(#292 — 닫힌 문 너머가 보이면 안 된다), 여기서는
    # 문 틈으로 새는 그 빛이 곧 연출이다. 그림자를 켜므로 빛은 로비 벽에 막히고
    # **문 틈으로만** 복도로 나간다.
    sc.room_lights("Entrance", ex0, F1_BOT_Y0, ex1, F1_BOT_Y1, always_on=True)
    sc.node(NL.join([
        '[node name="EntranceLight" type="PointLight2D" parent="Lights/Room_Entrance"]',
        f"position = Vector2({n((ex0 + ex1) / 2)}, {n(F1_BOT_Y1 - 110)})",
        f"color = {C_LAMP}",
        f"energy = {ENTRANCE_ENERGY}",
        "shadow_enabled = true",
        "shadow_filter = 1",
        "shadow_filter_smooth = 4.0",
        'texture = SubResource("GradientTexture2D_moon")',
        f"texture_scale = {ENTRANCE_LIGHT_SCALE}",
        ""]))

    # Door_YardGate 폐지(#513) — 탈출 루트를 현관 하나로 통일
    add_furniture(sc, 1)
    add_story(sc, 1)
    add_hiding(sc, 1)
    _add_floor1_details(sc)
    # 복도는 상단 방 띠와 하단 방 띠 사이 하나다(180px, #495·#498).
    corridors = [(F1_COR_Y0, F1_COR_Y1)]
    # 복도 끝은 1층 폭이다(#755) — 기본값(`W - EDGE`)은 2·3층 폭이라 1층을
    # 1900으로 줄이자 마루가 외벽 너머 2260까지 깔렸다.
    f1_end = {F1_COR_Y0: F1W - EDGE}
    add_ground(sc, corridors, x1_of=f1_end)
    add_infill(sc, 1, None)
    add_props(sc, corridors, x1_of=f1_end)
    add_clutter(sc)
    add_examine(sc)
    add_sliding_doors(sc)

    add_outer(sc, F1W, F1H)
    return sc


def _add_floor1_details(sc):
    """1층 손배치 장식(#708). **바닥에 까는 것만** 여기서 낸다.

    예전(#554) 것은 신발장·침상·소파까지 전부 `Ground`에 냈는데, `Ground`는 방
    바닥(`Rooms`)보다 **먼저** 그려져 게임에서는 방 바닥에 가려 하나도 안
    보였다(미리보기 도구는 선언 순서대로 칠해서 보였다). 집기는 `add_props`가
    방 종류별로 깔고, 여기서는 바닥 표시(`FM_`, 방 바닥 위)만 더한다.
    교장실 카펫은 바닥색(`ROOM_FLOOR["principal"]`)이 맡는다 — 큰 매트를
    깔았더니 미리보기에서 회색 판으로 읽혔다.
    """
    lobby = f1_room("Entrance")
    lx0, lx1 = lobby[2], lobby[4]
    mx = (lx0 + lx1) / 2
    # 정문 앞 매트 — 현관 빛이 떨어지는 자리.
    sc.floor_mark("LobbyMat", rect(mx - 90, F1_BOT_Y1 - 120, mx + 90, F1_BOT_Y1 - 76), C_MAT)


def fill_void(sc, key, x0, x1, top_fn, y_bottom, step=100):
    """건물 밖 구역을 실체(충돌+광원차단)로 메운다.

    벽으로 둘러싸기만 하면 그 안쪽 칸이 여전히 "통행 가능"으로 잡혀서,
    수위 스폰 후보(corridor_cells)에 들어간다 → 플레이어가 닿을 수 없는
    빈 구역에 수위가 나타나 영영 안 보인다(#159 F5: 1층에 수위 미등장).
    사선 경계는 좁은 세로 띠로 나눠 채운다."""
    x = x0
    i = 0
    while x < x1:
        right = min(x + step, x1)
        top = max(top_fn(x), top_fn(right))
        if y_bottom - top > 1.0:
            sc.solid(f"WC_{key}{i}", "RoomWalls", rect(x, top, right, y_bottom))
            i += 1
        x = right


def add_outer(sc, w=W, h=H):
    """맵 테두리 외벽. **캔버스가 층마다 다르므로 크기를 받는다**(#498) —
    1층은 3400x1500이라 전역 W/H로 세우면 아래쪽 외벽이 맵 밖에 선다."""
    sc.node('[node name="Walls" type="StaticBody2D" parent="."]\n')
    for nm, pos, shape in [
        ("TopWall", f"Vector2({w/2}, 0)", "RectangleShape2D_wall_h"),
        ("BottomWall", f"Vector2({w/2}, {h})", "RectangleShape2D_wall_h"),
        ("LeftWall", f"Vector2(0, {h/2})", "RectangleShape2D_wall_v"),
        ("RightWall", f"Vector2({w}, {h/2})", "RectangleShape2D_wall_v"),
    ]:
        sc.node(f'[node name="{nm}" type="CollisionShape2D" parent="Walls"]\n'
                f'position = {pos}\nshape = SubResource("{shape}")\n')


# ── 운동장(0층, #356) ────────────────────────────────────────────
# 게임 전체가 실내라 네 개 층을 기어 내려온 보상이 컷신 페이드 하나였다.
# 현관과 엔딩 사이에 **걸어 다니는 구간**을 하나 둔다.
#
# 다른 층과 달리 방·복도·계단이 없다. 그래서 `build_common`을 쓰지 않고
# 골격만 같은 모양으로 직접 짠다 — 대신 노드 규약(PC_/PV_/WD_/WC_/WV_/LO_)과
# 그리기 순서는 똑같이 지킨다. 검사 스크립트들이 그 이름 규칙으로 읽는다.
YW, YH = 3400, 1700          # 운동장 캔버스. 층(3400x2500)보다 낮다.
YARD_FACADE = 300            # 위쪽 학교 정면 띠의 깊이
YARD_FENCE = 1600            # 담장 y (그 아래는 인도)
# 정문은 현관에서 **비스듬히** 떨어져 있다. 바로 아래 두면 3초 만에 끝나서
# 마지막 구간이라는 느낌이 없고, 운동장을 만들어 놓고 보여 주지도 못한다.
# 그래도 트여 있어서 처음부터 보인다 — 헤맬 일은 없다(0층은 시야가 넓다).
YARD_GATE_X0, YARD_GATE_X1 = 2260, 2540   # 정문 틈
YARD_PORCH = (1560, 1840)    # 현관 틈
# YARD_SIDE 폐지(#513) — 운동장 정면 틈은 현관 앞 하나만 남는다.
YARD_ARRIVE = (1700.0, 380.0)             # 현관 앞 등장 지점

# 운동장 색은 `TEX`·`SPRITE` 표보다 앞(파일 위쪽)에 있다 — 표가 색 문자열을
# 키로 쓰므로 여기서 다시 정의하면 조회가 빗나가 그림이 안 붙는다(#405와 같은 함정).


def _yard_light(sc, key, x, y):
    """가로등 — 진짜 광원(#274와 같은 이유로 폴리곤을 쓰지 않는다).

    실내 달빛과 달리 **껐다 켜지 않는다.** 밖에는 가릴 벽도, 숨길 방 안도 없다.
    """
    sc.node(NL.join([
        '[node name="Lamp_' + key + '" type="PointLight2D" parent="Lights"]',
        "position = Vector2(%s, %s)" % (n(x), n(y)),
        "color = " + C_LAMP,
        "energy = 1.05",
        "shadow_enabled = true",
        "shadow_filter = 1",
        "shadow_filter_smooth = 4.0",
        'texture = SubResource("GradientTexture2D_moon")',
        "texture_scale = 1.35",
        ""]))


def _yard_prop(sc, key, x0, y0, x1, y1, color, solid=True, shape=None, uv=None, size=None):
    """운동장 집기. 층과 같은 PC_/PV_ 한 쌍이다.

    `shape`는 경계상자 안의 다른 모양(#736) — 나무·기둥은 팔각형, 자전거는
    십자다. 그림(UV)은 여전히 경계상자에 맞춰 늘어나고(`uv_for`), 겹침 검사는
    경계상자(`prop_rects`)로 본다.
    """
    box = shape or poly((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if solid:
        sc.node('[node name="PC_' + key + '" type="CollisionPolygon2D" '
                'parent="PropBodies"]' + NL + "polygon = " + box + NL)
    sc.poly2d("PV_" + key, "Props", color, box, uv=uv, size=size)
    sc.prop_rects.append((key, (x0, y0, x1, y1), color))


def _octagon(x0, y0, x1, y1):
    """경계상자에 꼭 맞는 팔각형(귀퉁이를 29%씩 깎는다 — 정팔각형 비율)."""
    cx, cy = (x1 - x0) * 0.29, (y1 - y0) * 0.29
    return poly((x0 + cx, y0), (x1 - cx, y0), (x1, y0 + cy), (x1, y1 - cy),
                (x1 - cx, y1), (x0 + cx, y1), (x0, y1 - cy), (x0, y0 + cy))


BIKE_LEAN = 16.0      # 자전거가 받침대에 기댄 각도(도). 0이면 묘비 십자로 읽힌다.


def _bike_shape(x0, y0, x1, y1):
    """위에서 본 자전거 윤곽 — 받침대에 기대 기울었다(#736).

    네모로 내면 사물함이고, 똑바로 세우면 몸통 + 가로대가 **묘비 십자가**다
    (공포 게임이라 그렇게 읽힌다). 다섯 대가 같은 쪽으로 기울면 세워 둔 자전거
    줄이 된다. 돌린 모양이라 UV를 정점마다 직접 준다 — 경계상자 UV(`uv_for`)는
    그림이 안 따라 돈다. 돌아간 경계상자를 함께 돌려준다(겹침 검사가 쓴다).
    """
    import math
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    # 줄 경계(16칸 중) — o_bike와 맞춘다: 앞바퀴 0~2 / 핸들 2~4 / 프레임 4~8 /
    # 안장 8~10 / 프레임 10~12 / 뒷바퀴 12~16. 폭(반)은 바퀴 2.5·프레임 3·
    # 안장 5·핸들 11px — 폭이 줄마다 달라야 칼·십자가가 아니라 자전거로 읽힌다.
    rows = gen_tiles.BIKE_ROWS
    right, left = [], []
    for r0, r1, hw in rows:
        ya, yb = y0 + h * r0 / 16, y0 + h * r1 / 16
        right += [(cx + hw, ya), (cx + hw, yb)]
        left += [(cx - hw, ya), (cx - hw, yb)]
    local = right + left[::-1]
    a = math.radians(BIKE_LEAN)
    ca, sa = math.cos(a), math.sin(a)
    pts = [(round(cx + (x - cx) * ca - (y - cy) * sa, 1),
            round(cy + (x - cx) * sa + (y - cy) * ca, 1)) for x, y in local]
    # 그림은 돌리기 전 상자(w x h)에 맞춰 굽는다 — 돌린 윤곽과 UV는 정점마다 짝이다.
    _rid, tw, th = obj_texture_id("obj_bike", w, h)
    uvs = [(round((x - x0) / w * tw, 2), round((y - y0) / h * th, 2))
           for x, y in local]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    uv = "PackedVector2Array(" + ", ".join(f"{u}, {v}" for u, v in uvs) + ")"
    return poly(*pts), uv, (min(xs), min(ys), max(xs), max(ys)), (w, h)


def _yard_lanes(sc):
    """트랙 석회 선 셋(#736).

    트랙(사각형 한 장)과 안쪽 흙 사이 띠에 모서리가 둥근 고리를 셋 깐다.
    무늬로 내던 레인 선은 좌우 다리에서도 가로로 지났고, 흙빛 줄무늬 이상으로
    밝힐 수 없었다(`gen_tiles.p_track`). 복도 바닥의 얇은 막대(#271~#277)와
    달리 운동장을 한 바퀴 도는 **닫힌 고리**라 떨어진 물건으로 안 읽힌다.

    고리 하나를 위·아래 반쪽 둘로 낸다 — 구멍 난 폴리곤 한 장은 Polygon2D가
    삼각분할에 실패할 수 있다. 흙길(`_add_yard_paths`)보다 **먼저** 깔아야
    사람이 다닌 자리에서 선이 지워진다.
    """
    import math
    ox0, oy0, ox1, oy1 = 240, YARD_FACADE + 120, YW - 240, YARD_FENCE - 150
    ix0, iy0, ix1, iy1 = 430, YARD_FACADE + 250, YW - 430, YARD_FENCE - 280
    half_w = 2.0                                      # 선 폭 4px(도트 둘)
    for li, f in enumerate((0.12, 0.5, 0.88)):
        x0 = ox0 + (ix0 - ox0) * f
        x1 = ox1 + (ix1 - ox1) * f
        y0 = oy0 + (iy0 - oy0) * f
        y1 = oy1 + (iy1 - oy1) * f
        r = 70 + (0.88 - f) * 160                     # 바깥 선일수록 크게 돈다
        corners = ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                   (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180))

        def arc(cx, cy, a0, rr):
            return [(cx + rr * math.cos(math.radians(a0 + 90 * k / 8)),
                     cy + rr * math.sin(math.radians(a0 + 90 * k / 8)))
                    for k in range(9)]

        # 위 반쪽: 왼쪽 중간 → 왼위 모서리 → 오위 모서리 → 오른쪽 중간
        # 아래 반쪽: 오른쪽 중간 → 오아래 → 왼아래 → 왼쪽 중간
        ym = (y0 + y1) / 2
        for half, cs in (("T", (corners[3], corners[0])), ("B", (corners[1], corners[2]))):
            out, inn = [], []
            for rr, dst in ((r + half_w, out), (r - half_w, inn)):
                xs = x0 if half == "T" else x1
                xe = x1 if half == "T" else x0
                d = -half_w if rr > r else half_w
                sx = xs + (d if half == "T" else -d)
                ex = xe - (d if half == "T" else -d)
                dst.append((sx, ym))
                for cx, cy, a0 in cs:
                    dst.extend(arc(cx, cy, a0, rr))
                dst.append((ex, ym))
            pts = [(round(x, 1), round(y, 1)) for x, y in out + inn[::-1]]
            sc.poly2d("YardLane%d%s" % (li, half), "Ground", C_YARD_LINE, poly(*pts))


def _add_yard_paths(sc):
    """현관에서 정문으로 이어지는 자연스러운 닳은 흙길과 발자국/자갈 패치(#526)."""
    import math

    def catmull_rom(p0, p1, p2, p3, t):
        t2 = t * t
        t3 = t2 * t
        return (
            0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3),
            0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3),
        )

    def sample_spline(ctrl, samples_per_seg=4):
        pts = []
        num_segments = len(ctrl) - 3
        for i in range(num_segments):
            p0, p1, p2, p3 = ctrl[i], ctrl[i + 1], ctrl[i + 2], ctrl[i + 3]
            for s in range(samples_per_seg if i < num_segments - 1 else samples_per_seg + 1):
                t = s / float(samples_per_seg)
                pts.append(catmull_rom(p0, p1, p2, p3, t))
        return pts

    def make_band_poly(pts, width_fn):
        lefts, rights = [], []
        n_pts = len(pts)
        for i in range(n_pts):
            p = pts[i]
            if i == 0:
                tx = pts[1][0] - pts[0][0]
                ty = pts[1][1] - pts[0][1]
            elif i == n_pts - 1:
                tx = pts[-1][0] - pts[-2][0]
                ty = pts[-1][1] - pts[-2][1]
            else:
                tx = pts[i + 1][0] - pts[i - 1][0]
                ty = pts[i + 1][1] - pts[i - 1][1]
            length = math.hypot(tx, ty) or 1.0
            nx, ny = -ty / length, tx / length
            w = width_fn(p[0], p[1], i / float(n_pts - 1))
            lefts.append((round(p[0] - nx * w, 1), round(p[1] - ny * w, 1)))
            rights.append((round(p[0] + nx * w, 1), round(p[1] + ny * w, 1)))
        poly = lefts + rights[::-1]
        return "PackedVector2Array(" + ", ".join(f"{x}, {y}" for x, y in poly) + ")"

    # 1. 주 통행로 스플라인 제어점 (현관 1700, 300 -> 정문 2400, 1600)
    ctrl = [(1700, 300), (1700, 300), (1705, 380), (1720, 480), (1750, 600),
            (1795, 730), (1855, 860), (1930, 990), (2020, 1120), (2120, 1250),
            (2225, 1370), (2320, 1480), (2385, 1550), (2400, 1600), (2400, 1600)]
    pts = sample_spline(ctrl, 4)

    # 3단계 다층 밴드 폭 함수 (외곽 완충 -> 본체 -> 중심 닳은 발자국 코어)
    def w_outer(x, y, t):
        if t < 0.12:
            return 85.0 + 35.0 * (1.0 - t / 0.12)
        elif t > 0.88:
            return 60.0 + 55.0 * ((t - 0.88) / 0.12)
        return 60.0 + 9.0 * math.sin(t * 19.0) + 5.0 * math.cos(t * 31.0)

    def w_main(x, y, t):
        if t < 0.12:
            return 55.0 + 25.0 * (1.0 - t / 0.12)
        elif t > 0.88:
            return 38.0 + 38.0 * ((t - 0.88) / 0.12)
        return 38.0 + 6.0 * math.sin(t * 19.0) + 3.5 * math.cos(t * 31.0)

    def w_core(x, y, t):
        if t < 0.12:
            return 25.0 + 12.0 * (1.0 - t / 0.12)
        elif t > 0.88:
            return 18.0 + 16.0 * ((t - 0.88) / 0.12)
        return 18.0 + 3.5 * math.sin(t * 19.0) + 2.0 * math.cos(t * 31.0)

    sc.poly2d("YardPathOuter", "Ground", C_YARD_PATH_OUTER, make_band_poly(pts, w_outer))
    sc.poly2d("YardPathMain", "Ground", C_YARD_PATH, make_band_poly(pts, w_main))
    sc.poly2d("YardPathCore", "Ground", C_YARD_PATH_CORE, make_band_poly(pts, w_core))

    # 2. 조회대/게양대 방면 은은한 샛길 흔적 (현관 앞 복도에서 갈라져 나간 발자국)
    ctrl_branch = [(1750, 600), (1750, 600), (1650, 560), (1500, 520), (1350, 480), (1200, 460), (1200, 460)]
    pts_branch = sample_spline(ctrl_branch, 3)
    def w_branch(x, y, t):
        return 22.0 * (1.0 - t * 0.4)
    sc.poly2d("YardPathBranch", "Ground", C_YARD_PATH_OUTER, make_band_poly(pts_branch, w_branch))

    # 3. 고정 시드 결정론적 흙 반점 / 발자국 / 잔자갈 디테일 패치
    patches = [
        ("Spot_Outer01", C_YARD_PATH_OUTER, 1710, 420, 32, 22, 0.3),
        ("Spot_Outer02", C_YARD_PATH_OUTER, 1760, 670, 36, 24, -0.4),
        ("Spot_Outer03", C_YARD_PATH_OUTER, 1890, 930, 40, 26, 0.5),
        ("Spot_Outer04", C_YARD_PATH_OUTER, 2060, 1180, 38, 25, -0.3),
        ("Spot_Outer05", C_YARD_PATH_OUTER, 2260, 1420, 42, 28, 0.4),
        ("Spot_Outer06", C_YARD_PATH_OUTER, 2370, 1540, 35, 22, -0.2),
        ("Spot_Main01", C_YARD_PATH, 1695, 360, 24, 16, 0.1),
        ("Spot_Main02", C_YARD_PATH, 1735, 530, 26, 18, -0.3),
        ("Spot_Main03", C_YARD_PATH, 1820, 790, 28, 20, 0.4),
        ("Spot_Main04", C_YARD_PATH, 1960, 1050, 30, 20, -0.2),
        ("Spot_Main05", C_YARD_PATH, 2160, 1310, 28, 19, 0.3),
        ("Spot_Main06", C_YARD_PATH, 2340, 1500, 32, 22, -0.4),
        ("Spot_Core01", C_YARD_PATH_CORE, 1715, 460, 16, 11, 0.2),
        ("Spot_Core02", C_YARD_PATH_CORE, 1780, 700, 18, 12, -0.3),
        ("Spot_Core03", C_YARD_PATH_CORE, 1880, 910, 20, 14, 0.4),
        ("Spot_Core04", C_YARD_PATH_CORE, 2040, 1150, 19, 13, -0.2),
        ("Spot_Core05", C_YARD_PATH_CORE, 2200, 1350, 21, 14, 0.3),
        ("Spot_Dark01", C_YARD_PATH_DARK, 1660, 340, 18, 12, 0.5),
        ("Spot_Dark02", C_YARD_PATH_DARK, 1770, 610, 20, 14, -0.4),
        ("Spot_Dark03", C_YARD_PATH_DARK, 1910, 880, 22, 15, 0.3),
        ("Spot_Dark04", C_YARD_PATH_DARK, 2100, 1220, 20, 13, -0.5),
        ("Spot_Dark05", C_YARD_PATH_DARK, 2300, 1460, 24, 16, 0.4),
    ]

    for idx, (pname, pcolor, cx, cy, rx, ry, angle) in enumerate(patches):
        pts_patch = []
        for k in range(8):
            theta = k * math.pi / 4.0
            r_mod = 1.0 + 0.14 * math.sin(k * 2.3 + idx)
            ex = rx * math.cos(theta) * r_mod
            ey = ry * math.sin(theta) * r_mod
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            pts_patch.append((round(ex * cos_a - ey * sin_a + cx, 1),
                              round(ex * sin_a + ey * cos_a + cy, 1)))
        poly_str = "PackedVector2Array(" + ", ".join(f"{x}, {y}" for x, y in pts_patch) + ")"
        sc.poly2d(pname, "Ground", pcolor, poly_str)

    # 4. 잔자갈/돌 알갱이 스펙클 (Pebbles)
    pebbles = [
        (1670, 380, 4, 3), (1740, 410, 3, 3), (1690, 520, 4, 4), (1780, 580, 3, 3),
        (1740, 710, 4, 3), (1840, 750, 3, 4), (1820, 880, 4, 4), (1910, 960, 3, 3),
        (1970, 1080, 4, 3), (2080, 1140, 3, 3), (2090, 1260, 4, 4), (2190, 1300, 3, 3),
        (2240, 1410, 4, 3), (2350, 1450, 3, 4), (2320, 1530, 4, 3), (2420, 1570, 3, 3),
    ]
    for pidx, (px, py, pw, ph) in enumerate(pebbles):
        sc.poly2d(f"Pebble_{pidx:02d}", "Ground", C_YARD_PEBBLE, rect(px, py, px + pw, py + ph))


def build_yard():
    """탈출 뒤 걸어 나가는 운동장(#356)."""
    sc = Scene()
    sc.floor_no = 0
    sc.rect_shapes = [
        ("RectangleShape2D_wall_h", "Vector2(" + str(YW) + ", 40)"),
        ("RectangleShape2D_wall_v", "Vector2(40, " + str(YH) + ")"),
        ("RectangleShape2D_door_zone", "Vector2(260, 80)"),
        ("RectangleShape2D_exam_zone",
         "Vector2(" + str(EXAMINE_ZONE[0]) + ", " + str(EXAMINE_ZONE[1]) + ")"),
    ]

    sc.node('[node name="SchoolYard" type="Node2D"]' + NL + TEX_FLAGS)
    sc.poly2d("Floor", ".", C_YARD, rect(0, 0, YW, YH))
    sc.node('[node name="Ground" type="Node2D" parent="."]' + NL)
    sc.node('[node name="WallGlow" type="CanvasLayer" parent="."]' + NL
            + "layer = 1" + NL + "follow_viewport_enabled = true" + NL)
    sc.node('[node name="Rooms" type="Node2D" parent="."]' + NL)
    sc.node('[node name="RoomMarks" type="Node2D" parent="."]' + NL)
    sc.node('[node name="Props" type="Node2D" parent="."]' + NL)
    add_lights_root(sc)
    sc.node('[node name="Structures" type="Node2D" parent="."]' + NL)
    sc.node('[node name="Marks" type="Node2D" parent="WallGlow"]' + NL
            + 'script = ExtResource("8_marks")' + NL
            + "require_line_of_sight = true" + NL)
    sc.node('[node name="Labels" type="Node2D" parent="WallGlow"]' + NL
            + 'script = ExtResource("8_marks")' + NL
            + "reveal_distance = 420.0" + NL + "full_distance = 300.0" + NL)
    sc.node('[node name="RoomWalls" type="StaticBody2D" parent="."]' + NL)
    sc.node('[node name="WallBases" type="StaticBody2D" parent="."]' + NL)
    sc.node('[node name="PropBodies" type="StaticBody2D" parent="."]' + NL)

    # ── 바닥 ────────────────────────────────────────────────
    # 트랙은 **면**이라 복도에서 다섯 번 실패한 "바닥에 얇고 긴 막대"와 다르다
    # (#268~#277). 밖은 원래 흙 색이 구역마다 다르므로 떨어진 물건으로 안 보인다.
    sc.poly2d("Track", "Ground", C_YARD_TRACK,
              rect(240, YARD_FACADE + 120, YW - 240, YARD_FENCE - 150))
    sc.poly2d("Infield", "Ground", C_YARD,
              rect(430, YARD_FACADE + 250, YW - 430, YARD_FENCE - 280))
    _yard_lanes(sc)
    # 현관에서 정문으로 이어지는 유기적인 닳은 흙길과 디테일 패치(#520, #526)
    _add_yard_paths(sc)
    sc.poly2d("Walk", "Ground", C_WALK, rect(0, YARD_FENCE + T, YW, YH))


    # ── 학교 정면 ────────────────────────────────────────────
    # 현관 앞 틈 하나만 남긴다(#513) — 운동장 출입구 옆문 폐지.
    sc.poly2d("Facade", "Structures", C_WALL, rect(0, 0, YW, YARD_FACADE))
    px0, px1 = float(YARD_PORCH[0]), float(YARD_PORCH[1])
    sc.wall("FacadeL", rect(0.0, YARD_FACADE - T, px0, YARD_FACADE))
    sc.wall("FacadeR", rect(px1, YARD_FACADE - T, float(YW), YARD_FACADE))
    sc.wall("PorchSeal", rect(px0, YARD_FACADE - T, px1, YARD_FACADE))
    sc.poly2d("PorchDoor", "Structures", C_LEAF,
              rect(px0 + 8, YARD_FACADE - T - 26, px1 - 8, YARD_FACADE - T))
    # 정면 창문 — 위층에서 내려다보던 그 창들이다. 불은 하나도 안 켜져 있다.
    # 현관 틈(YARD_PORCH) 위치의 창문은 건너뛴다.
    for i in range(14):
        wx = 140 + i * 230
        dx0, dx1 = float(YARD_PORCH[0]), float(YARD_PORCH[1])
        if dx0 - 90 < wx < dx1 + 20:
            continue
        sc.poly2d("WD_Win" + str(i), "Structures", C_WINDOW,
                  rect(wx, YARD_FACADE - T - 34, wx + 130, YARD_FACADE - T - 8))

    # ── 담장과 정문 ──────────────────────────────────────────
    gx0, gx1 = YARD_GATE_X0, YARD_GATE_X1
    sc.wall("FenceL", rect(0, YARD_FENCE, gx0, YARD_FENCE + T))
    sc.wall("FenceR", rect(gx1, YARD_FENCE, YW, YARD_FENCE + T))
    for i in range(44):
        bx = 40 + i * 76
        if gx0 - 40 < bx < gx1:
            continue
        sc.poly2d("WD_Bar" + str(i), "Structures", C_FENCE,
                  rect(bx, YARD_FENCE - 22, bx + 10, YARD_FENCE))
    sc.wall("GatePostL", rect(gx0 - T, YARD_FENCE - 48, gx0, YARD_FENCE + T))
    sc.wall("GatePostR", rect(gx1, YARD_FENCE - 48, gx1 + T, YARD_FENCE + T))

    # ── 집기 ────────────────────────────────────────────────
    # 길을 막지 않는다 — 현관(x 1560~1840)에서 정문(같은 x)까지는 통째로 비운다.
    my = (YARD_FACADE + YARD_FENCE) / 2
    _yard_prop(sc, "GoalL", 250, my - 130, 300, my + 130, C_GOAL)
    _yard_prop(sc, "GoalR", YW - 300, my - 130, YW - 250, my + 130, C_GOAL)
    # 스탠드 — 담장 앞 계단식 관람석. 나무 줄(YARD_FENCE - 130 아래)에 닿지 않게
    # 위로 올린다(#361).
    for i in range(3):
        _yard_prop(sc, "Stand" + str(i), YW - 520, YARD_FENCE - 300 + i * 44,
                   YW - 120, YARD_FENCE - 268 + i * 44, C_YARD_STAND)
    _yard_prop(sc, "Podium", 980, YARD_FACADE + 90, 1300, YARD_FACADE + 190, C_PODIUM)
    _yard_prop(sc, "FlagPole", 1330, YARD_FACADE + 96, 1352, YARD_FACADE + 118,
               C_LAMPPOST, shape=_octagon(1330, YARD_FACADE + 96, 1352, YARD_FACADE + 118))
    for i in range(9):
        tx = 180 + i * 350
        if gx0 - 130 < tx < gx1 + 40:
            continue
        _yard_prop(sc, "Tree" + str(i), tx, YARD_FENCE - 130, tx + 96,
                   YARD_FENCE - 34, C_TREE,
                   shape=_octagon(tx, YARD_FENCE - 130, tx + 96, YARD_FENCE - 34))
    for i in range(4):
        bx = 320 + i * 300
        if gx0 - 160 < bx < gx1 + 40:
            continue
        # YARD_SIDE 폐지(#513) — 옆문 앞 벤치 회피 코드 제거
        _yard_prop(sc, "Bench" + str(i), bx, YARD_FACADE + 40, bx + 130,
                   YARD_FACADE + 74, C_YARD_BENCH)
    for i in range(5):
        bx0, by0 = 2500 + i * 60, YARD_FACADE + 40
        shape, uv, bb, size = _bike_shape(bx0, by0, bx0 + 30, by0 + 88)
        _yard_prop(sc, "Bike" + str(i), *bb, C_BIKES[i], shape=shape, uv=uv, size=size)

    # ── 가로등 ──────────────────────────────────────────────
    # 정문 앞 등은 마지막에 둔다 — 나가는 곳이 어디인지 불빛으로 먼저 보인다.
    # 자리는 벤치 줄(x 320·620·920·1220)과 나무 줄(x 180·530·880·1230…)을 피해
    # 그 사이에 둔다(#361) — 기둥이 22px이라 겹치면 통행이 좁아진다.
    lamps = [(480, YARD_FACADE + 60), (2900, YARD_FACADE + 60),
             (420, YARD_FENCE - 90), (1120, YARD_FENCE - 90),
             ((YARD_GATE_X0 + YARD_GATE_X1) / 2, YARD_FENCE - 250)]
    for i, (lx, ly) in enumerate(lamps):
        _yard_prop(sc, "LampPost" + str(i), lx - 11, ly - 11, lx + 11, ly + 11,
                   C_LAMPPOST, shape=_octagon(lx - 11, ly - 11, lx + 11, ly + 11))
        _yard_light(sc, str(i), lx, ly)

    # ── 정문(탈출) ──────────────────────────────────────────
    gcx = (gx0 + gx1) / 2
    # FrontGate: 자동 트리거(#513, #520) — E키 없이 접촉하면 엔딩 시작.
    sc.node(NL.join([
        '[node name="FrontGate" type="Area2D" parent="."]',
        "position = Vector2(%s, %s)" % (n(gcx), n(YARD_FENCE + 8)),
        "collision_layer = 2",
        "collision_mask = 3",
        'script = ExtResource("4_front_gate")',
        "",
        '[node name="Zone" type="CollisionShape2D" parent="FrontGate"]',
        'shape = SubResource("RectangleShape2D_door_zone")',
        ""]))

    # ── 뒤를 돌아보면 ────────────────────────────────────────
    # 수위는 나오지 않지만 **거기 있다**는 것만 남긴다. 정문 앞에서만 닿는다.
    sc.examine("Exam_LookBack", gcx - 170, YARD_FENCE - 70, "뒤를 돌아보기",
               "학교가 서 있다. 3층 어디쯤 창가에 불빛 하나가 멈춰 있다. "
               "손전등이다. 이쪽을 보고 있는지는 알 수 없다.")

    # ── 둘러보기(#487) ──────────────────────────────────────
    # 실내는 방마다 조사 대상이 둘씩 있는데(add_examine) 여기는 정문 앞 하나뿐이라
    # 마지막 구간이 그냥 지나가는 길이었다. 집기 옆에 손으로 놓는다 — 운동장은
    # 방이 없어 `add_examine`의 방 단위 배분을 쓸 수 없다.
    for key, ex, ey, prompt, line in (
        ("Exam_Goal", 350, my, "골대 살펴보기",
         "골대 그물이 반쯤 뜯겨 나갔다. 바람이 지날 때마다 남은 그물코가 서로 부딪는다."),
        ("Exam_Stand", YW - 580, YARD_FENCE - 240, "관람석 살펴보기",
         "관람석 계단. 체육대회 때 여기 앉아 있었다. 그때는 운동장이 이렇게 넓은 줄 몰랐다."),
        ("Exam_Podium", 1140, YARD_FACADE + 240, "조회대 살펴보기",
         "조회대. 교장이 올라서서 말하던 자리다. '학교를 믿고 기다려 주세요.' "
         "실종된 애들 얘기가 나올 때마다 그 말이었다."),
        ("Exam_Flag", 1400, YARD_FACADE + 130, "게양대 살펴보기",
         "게양대 줄이 풀려 쇠고리가 기둥을 때린다. 규칙적으로, 계속. "
         "안에서 들었던 발소리와 박자가 비슷하다."),
        ("Exam_Bikes", 2640, YARD_FACADE + 180, "자전거 살펴보기",
         "자전거 몇 대가 그대로 서 있다. 안장에 먼지가 두껍다 — 하루 이틀 세워 둔 것이 아니다."),
        # 가로등 기둥(x 409~431)과 나무 줄(180~276 / 530~626) 사이에 둔다 —
        # 조사 범위 58x50이 기둥에 걸리면 집기와 겹친다.
        ("Exam_Flowerbed", 330, YARD_FENCE - 82, "화단 살펴보기",
         "화단 흙이 한 자리만 파였다가 다시 덮여 있다. 삽 자국이 아직 남아 있다."),
    ):
        sc.examine(key, ex, ey, prompt, line)

    sc.node('[node name="Walls" type="StaticBody2D" parent="."]' + NL)
    for nm, pos, shape in [
        ("TopWall", "Vector2(" + str(YW / 2) + ", 0)", "RectangleShape2D_wall_h"),
        ("BottomWall", "Vector2(" + str(YW / 2) + ", " + str(YH) + ")",
         "RectangleShape2D_wall_h"),
        ("LeftWall", "Vector2(0, " + str(YH / 2) + ")", "RectangleShape2D_wall_v"),
        ("RightWall", "Vector2(" + str(YW) + ", " + str(YH / 2) + ")",
         "RectangleShape2D_wall_v"),
    ]:
        sc.node('[node name="' + nm + '" type="CollisionShape2D" parent="Walls"]'
                + NL + "position = " + pos + NL
                + 'shape = SubResource("' + shape + '")' + NL)
    return sc


# ── 도입부 4층 — 미술실 + 준비실 (#405) ─────────────────────────
# 스토리가 여기서 시작한다. 수위가 문 밖에서 말하고 문을 잠그고 내려간 사이,
# 준비실 창문으로 3층에 내려가야 한다(#404).
#
# **큰 층 도면(3400x2500)을 쓰지 않는다.** 창문이 3층으로 직행하므로 나머지
# 방은 도달 불가가 된다 — 미술실 한 칸을 위해 3275노드를 로드하던 것을
# 두 방 300노드 남짓으로 줄인다. `build_yard()`(#356)와 같은 방식이다.
#
# **복도를 만들지 않는다.** 수위는 미술실에 들어오지 않는다 — 문 밖에서
# 말하고 잠그고 간다(프롤로그 자막 그대로). 클로즈업(#404 4번)은 문과
# 문틈 불빛만 보여 주면 되므로 복도가 필요 없다.
IW, IH = 1800, 1000          # 도입부 캔버스. 층(3400x2500)보다 훨씬 작다.
IX0, IY0 = 20, 20            # 건물 바깥 경계
IX1, IY1 = 1780, 880
IXM = 1120                   # 미술실 | 준비실 경계 벽의 왼쪽 면
INTRO_ARRIVE = (300.0, 700.0)   # 조작이 시작되는 자리 — 미술실 문 안쪽

# 미술실 색은 `SPRITE`보다 **앞에서** 정의한다(파일 위쪽) — 여기서 다시 정의하면
# 나중 값이 이겨서 `SPRITE` 조회가 빗나가고 도트 그림이 하나도 안 붙는다(#405).


def _intro_prop(sc, key, x0, y0, x1, y1, color, solid=True):
    """도입부 집기. 층과 같은 PC_/PV_ 한 쌍이다."""
    box = poly((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if solid:
        sc.node('[node name="PC_' + key + '" type="CollisionPolygon2D" '
                'parent="PropBodies"]' + NL + "polygon = " + box + NL)
    sc.poly2d("PV_" + key, "Props", color, box)
    sc.prop_rects.append((key, (x0, y0, x1, y1), color))


def _intro_room(sc, key, label, x0, y0, x1, y1):
    """방 바닥 + 라벨 + 검사 스크립트가 읽는 메타. 벽은 따로 낸다."""
    sc.rooms[key] = (x0, y0, x1, y1)
    sc.room_meta[key] = (label, None, x0, x1,
                         lambda x, v=y0: v, lambda x, v=y1: v)
    sc.poly2d(key, "Rooms", ROOM_FLOOR["classroom"], rect(x0, y0, x1, y1))
    sc.label(key, label, (x0 + x1) / 2, (y0 + y1) / 2)


def build_intro():
    """도입부 4층 — 미술실과 준비실(#405)."""
    sc = Scene()
    sc.floor_no = 4
    sc.rect_shapes = [
        ("RectangleShape2D_wall_h", "Vector2(" + str(IW) + ", 40)"),
        ("RectangleShape2D_wall_v", "Vector2(40, " + str(IH) + ")"),
        ("RectangleShape2D_door_zone", "Vector2(140, 60)"),
        # 준비실 연결문은 **세로 벽**에 있다 — 문 존도 세워야 한다(#591).
        ("RectangleShape2D_door_zone_v", "Vector2(60, 140)"),
        ("RectangleShape2D_key_zone", "Vector2(48, 48)"),
        ("RectangleShape2D_window_zone",
         "Vector2(" + str(WINDOW_ZONE[0]) + ", " + str(WINDOW_ZONE[1]) + ")"),
        ("RectangleShape2D_exam_zone",
         "Vector2(" + str(EXAMINE_ZONE[0]) + ", " + str(EXAMINE_ZONE[1]) + ")"),
    ]

    sc.node('[node name="SchoolFloor" type="Node2D"]' + NL + TEX_FLAGS)
    sc.poly2d("Floor", ".", C_FLOOR, rect(0, 0, IW, IH))
    sc.node('[node name="Ground" type="Node2D" parent="."]' + NL)
    sc.node('[node name="WallGlow" type="CanvasLayer" parent="."]' + NL
            + "layer = 1" + NL + "follow_viewport_enabled = true" + NL)
    sc.node('[node name="Rooms" type="Node2D" parent="."]' + NL)
    sc.node('[node name="RoomMarks" type="Node2D" parent="."]' + NL)
    sc.node('[node name="Props" type="Node2D" parent="."]' + NL)
    add_lights_root(sc)
    sc.node('[node name="Structures" type="Node2D" parent="."]' + NL)
    sc.node('[node name="Marks" type="Node2D" parent="WallGlow"]' + NL
            + 'script = ExtResource("8_marks")' + NL
            + "require_line_of_sight = true" + NL)
    sc.node('[node name="Labels" type="Node2D" parent="WallGlow"]' + NL
            + 'script = ExtResource("8_marks")' + NL
            + "reveal_distance = 420.0" + NL + "full_distance = 300.0" + NL)
    sc.node('[node name="Doors" type="Node2D" parent="WallGlow"]' + NL
            + 'script = ExtResource("8_marks")' + NL
            + "reveal_distance = 420.0" + NL + "full_distance = 300.0" + NL)
    sc.node('[node name="RoomWalls" type="StaticBody2D" parent="."]' + NL)
    sc.node('[node name="WallBases" type="StaticBody2D" parent="."]' + NL)
    sc.node('[node name="PropBodies" type="StaticBody2D" parent="."]' + NL)

    # ── 방 둘 ────────────────────────────────────────────────
    _intro_room(sc, "ArtRoom", "미술실", IX0, IY0, IXM + T, IY1)
    _intro_room(sc, "ArtPrep", "미술 준비실", IXM, IY0, IX1, IY1)

    # ── 벽 ──────────────────────────────────────────────────
    # 복도 문은 미술실 아래변 가운데. 수위가 이 문을 잠근다(#404 4번).
    dcx = (IX0 + IXM) / 2
    dl, dr = dcx - DOOR / 2, dcx + DOOR / 2
    sc.wall("IntroTop", rect(IX0, IY0, IX1, IY0 + T))
    sc.wall("IntroLeft", rect(IX0, IY0, IX0 + T, IY1))
    sc.wall("IntroRight", rect(IX1 - T, IY0, IX1, IY1))
    sc.wall("IntroBotL", rect(IX0, IY1 - T, dl, IY1))
    sc.wall("IntroBotR", rect(dr, IY1 - T, IX1, IY1))
    # **문 틈에 실체를 둔다**(#405). 안 두면 문 그림만 있고 그대로 걸어 나가진다.
    # 도입부는 미술실에서 나갈 수 없어야 한다 — 창문이 유일한 출구이고,
    # 이야기에서도 수위가 이 문을 잠근다. 이름을 `...DoorCollision`으로 두어
    # `verify_scenes`의 벽↔광원 차단체 1:1 검사에 편입시킨다.
    sc.node('[node name="ArtDoorPanel" type="StaticBody2D" parent="."]' + NL)
    sc.solid("ArtRoomDoorCollision", "ArtDoorPanel", rect(dl, IY1 - T, dr, IY1))
    sc.poly2d("Door_ArtRoom", "WallGlow/Doors", C_DOOR,
              rect(dl, IY1 - T, dr, IY1), z=1)
    # 나가려 하면 이유를 말해 준다. 잠긴 문이 아니라 "지금 나갈 이유가 없다"다.
    sc.node(NL.join([
        '[node name="ArtRoomDoor" type="Area2D" parent="."]',
        "position = Vector2(%s, %s)" % (n(dcx), n(IY1 - T - 28)),
        "collision_layer = 2",
        "collision_mask = 0",
        'script = ExtResource("3_interactable")',
        'message = "복도로 나가는 문. 밖은 캄캄하고 아무 소리도 없다. 국어책부터 챙기자."',
        'prompt_text = "문 살펴보기"',
        "",
        '[node name="ArtRoomDoorZone" type="CollisionShape2D" parent="ArtRoomDoor"]',
        'shape = SubResource("RectangleShape2D_door_zone")',
        ""]))

    # 미술실 | 준비실 사이 벽 — 가운데에 연결문 틈.
    mcy = (IY0 + IY1) / 2
    mt, mb = mcy - DOOR / 2, mcy + DOOR / 2
    sc.wall("IntroMidT", rect(IXM, IY0, IXM + T, mt))
    sc.wall("IntroMidB", rect(IXM, mb, IXM + T, IY1))
    sc.poly2d("Door_ArtPrep", "WallGlow/Doors", C_DOOR,
              rect(IXM, mt, IXM + T, mb), z=1)
    # 연결문은 다른 층 방문과 같은 한 짝짜리 미닫이문이다(#591). 문 그림만
    # 내던 때는 그대로 걸어 통과됐고(투명문), 닫힌 문이 방 안을 가려야 한다는
    # 규약(#256·#292)도 이 문만 빠져 있어 미술실에서 준비실이 훤히 보였다.
    #
    # **세로 벽이므로 세로로 민다** — `travel = 0` / `travel_y = DOOR`. 밀린
    # 자리(y mb ~ mb+DOOR)는 `IntroMidB` 벽 위라 문짝이 벽 뒤로 숨는다.
    # `travel`은 0이어도 적어야 한다(sliding_door의 기본값이 110이고,
    # verify_props가 씬에서 그 값을 읽어 열린 자리를 검사한다).
    slide = "SlideDoor_ArtPrep"
    sc.node('[node name="%s" type="Area2D" parent="."]' % slide + NL
            + "collision_layer = 2" + NL + "collision_mask = 1" + NL
            + 'script = ExtResource("6_sliding")' + NL
            + "travel = 0" + NL + "travel_y = %s" % n(DOOR) + NL
            + 'leaf_visual = NodePath("../WallGlow/Doors/SDVis_ArtPrep")' + NL
            # 준비실 달빛은 이 문이 켠다(#292) — 닫혀 있으면 창문 빛도 안 보인다.
            + 'room_lights = NodePath("../Lights/Room_ArtPrep")' + NL)
    sc.node('[node name="Zone" type="CollisionShape2D" parent="%s"]' % slide
            + NL + "position = Vector2(%s, %s)" % (n(IXM + T / 2), n(mcy)) + NL
            + 'shape = SubResource("RectangleShape2D_door_zone_v")' + NL)
    sc.node('[node name="SDPanel" type="StaticBody2D" parent="%s"]' % slide + NL)
    # 충돌 + 광원 차단체 한 쌍. 이름을 `...DoorCollision`으로 두어
    # verify_scenes의 벽↔차단체 1:1 검사에 편입시킨다(#256).
    sc.solid("ArtPrepDoorCollision", slide + "/SDPanel",
             rect(IXM, mt, IXM + T, mb))
    # 문짝 시각은 WallGlow/Doors 안에(#318). 같은 문의 Door_ 마커보다 z가 높다.
    sc.poly2d("SDVis_ArtPrep", "WallGlow/Doors", C_LEAF,
              rect(IXM, mt, IXM + T, mb), z=2)

    # ── 창문과 달빛 ──────────────────────────────────────────
    # 위쪽이 외벽이다. 준비실 창문이 탈출구가 된다(#404 2번에서 배선).
    sc.room_lights("ArtRoom", IX0, IY0, IXM + T, IY1)
    sc.room_lights("ArtPrep", IXM, IY0, IX1, IY1)
    for i, wx in enumerate((220, 520, 820)):
        sc.wall_decor("ArtWin" + str(i),
                      rect(wx, IY0 + T, wx + 170, IY0 + T + 12), C_WINDOW)
        sc.window_light("ArtWin" + str(i), wx + 85, IY0 + T + 46, "ArtRoom")
    sc.wall_decor("PrepWin", rect(1380, IY0 + T, 1550, IY0 + T + 12), C_WINDOW)
    sc.window_light("PrepWin", 1465, IY0 + T + 46, "ArtPrep")

    # 준비실 창문이 **유일한 출구**다(#406). 국어책을 챙겨야 나간다 — 그걸
    # 가지러 온 것이고, 수위 등장의 백스톱(#404 4번)도 여기에 걸린다.
    sc.node(NL.join([
        '[node name="PrepWindowEscape" type="Area2D" parent="."]',
        "position = Vector2(1465, %s)" % n(IY0 + T + 44),
        "collision_layer = 2",
        "collision_mask = 0",
        'script = ExtResource("11_floorlink")',
        'required_item_id = "korean_book"',
        # 거절 문구는 **지금 뭘 해야 하는지**를 말한다 (#477). 전에는 "이러려고 온
        # 게 아니다"까지만 말해서, 책이 어디 있는지도 그것 말고 다른 길이 없다는 것도
        # 알려 주지 않았다 — 그동안 3막 유예는 계속 돌았다.
        # **바깥 난간을 여기서 먼저 보여 준다**(#700). 원문(story.md 3-5)은 이설이
        # 창문을 **보고** 난간을 발견한 다음에 나가는데, 예전에는 난간이 창밖으로
        # 나간 뒤 컷신에서 처음 나왔다 — 선택하기 전에 근거를 본 적이 없었다.
        'locked_message = "창문은 열린다. 바깥에 외벽 난간, 그 끝에 배수관이 아래층까지 내려가 있다. …그래도 국어책부터. 미술실 책상 위."',
        'prompt_text = "창문으로 내려가기"',
        # `message`는 비운다 — 컷신이 창틀·난간·배수관을 이미 다 말한다(#468).
        # 내려가는 컷신(#468). 본편에서 계단이 아닌 유일한 하강이고, 수위가
        # 자백하고 내려간 직후라 긴장이 가장 높은 자리다 — 계단처럼 지나가면 안 된다.
        #
        # **원문의 "외벽 난간 → 아래층 창문"을 따른다**(#700). 예전 "3층 창문. 두
        # 걸음."은 한 층을 내려가는 수직 수단이 없어 말이 안 됐다 — 난간 끝의
        # 배수관을 넣었다(학교 외벽에 흔하다). 줄 수는 6줄 그대로라 #618의 시간
        # 맞춤(대사 끝에 맞춰 넘긴다)이 그대로 맞는다.
        'cutscene_speaker = "이설"',
        'cutscene_lines = PackedStringArray(\"바람 진짜 세다…\", \"여기 4층이잖아… 아래는 보지 말자.\", \"난간 엄청 좁네… 그래도 발은 올라가.\", \"저 끝에 배수관 있다. 아래층 창문까지 이어져 있어.\", \"꽉 잡고 천천히… 아, 손바닥 다 쓸리겠다.\", \"3층 창문 열려 있다. 다행이다.\")',
        'cutscene_emotions = PackedStringArray(\"\", \"fear\", \"fear\", \"\", \"fear\", \"\")',
        # 3층에 내려선 **뒤**의 대사(#700) — 원문 3-5의 마지막. 위층에서 수위가 돌아와
        # 빈 방을 확인한다. 간발의 차였다는 확인이 없으면 위험이 실제였는지 모른다.
        # 페이드가 다 걷힌 뒤에 나온다(`floor_manager._flush_arrival_speech`).
        'arrival_speakers = PackedStringArray(\"\", \"수위\", \"이설\")',
        'arrival_lines = PackedStringArray(\"머리 위, 미술실 쪽에서 문 여는 소리. 열쇠 꾸러미가 짤랑인다.\", \"…없구만. 당분간은 다시 안 오겠지.\", \"(조금만 늦었으면 진짜 큰일 날 뻔했다.)\")',
        'arrival_emotions = PackedStringArray(\"\", \"\", \"fear\")',
        "cutscene_look_at = Vector2(1465, %s)" % n(IY0 + T + 10),
        "target_floor = 3",
        # 3층 도착지는 **교실1 창가**다. 가운데(2학년부, 1700)에 떨어뜨리면
        # 계단 열쇠가 있는 방에 착지해 3층 강제 동선이 1720px로 줄었다 —
        # 끝에서 시작해야 층을 가로지른다(4360px, 2층과 비슷해진다).
        "arrive_at = Vector2(150, 100)",
        "",
        '[node name="PrepWindowEscapeZone" type="CollisionShape2D" '
        'parent="PrepWindowEscape"]',
        'shape = SubResource("RectangleShape2D_window_zone")',
        ""]))
    sc.mark("PrepWindowEscape", 1465, IY0 + T + 44, C_MARK_KEY, 9.0)

    sc.window_probe("ArtRoom", 605, IY0 + T + 40,
                    "운동장이 내려다보인다. 4층이라 뛰어내릴 높이는 아니다. "
                    "창틀 바깥으로 좁은 난간이 옆 창문까지 이어져 있다.")

    # ── 바닥 물감 얼룩 및 마루 자국 (#532) ───────────────────
    # 작업대·이젤·개수대 주변에 마른 물감 자국과 얼룩을 깔아 화실 느낌을 살린다.
    sc.decor("FloorSplat_Work0", rect(190, 674, 250, 698), C_PAINT_BLUE)
    sc.decor("FloorSplat_Work1", rect(280, 784, 330, 808), C_PAINT_RED)
    sc.decor("FloorSplat_Sink", rect(830, 768, 880, 792), C_PAINT_YELLOW)
    sc.decor("FloorSplat_Easel0", rect(360, 280, 405, 304), C_PAINT_RED)
    sc.decor("FloorSplat_Easel1", rect(660, 280, 705, 304), C_PAINT_BLUE)
    sc.decor("FloorStain_Still", rect(510, 346, 600, 368), C_PAINT_DARK)

    # ── 미술실 집기 ──────────────────────────────────────────
    # **이젤이 정물대를 둘러싼다.** 미술실은 책상이 줄지어 선 교실이 아니라
    # 가운데를 보고 둘러앉는 방이다 — 격자로 늘어놓으면 다시 교실이 된다.
    #
    # 통로를 먼저 잡는다: 가로 y 470~560과 세로 x 660~880이 비어야
    # `verify_floor_reach`가 방 중심(578,450)에 닿고 준비실 연결문(y 395~505)
    # 까지 이어진다.
    _intro_prop(sc, "StillTable", 470, 250, 660, 340, C_STILL)
    sc.poly2d("PT_StillCloth", "Props", C_CLOTHES,
              rect(486, 262, 644, 326), z=1)
    sc.overlay_rects.append((486, 262, 644, 326))
    sc.poly2d("PT_StillBust", "Props", C_BUST, rect(536, 268, 594, 318), z=1)
    sc.overlay_rects.append((536, 268, 594, 318))
    sc.poly2d("PT_StillVase", "Props", C_VASE, rect(604, 274, 634, 314), z=1)
    sc.overlay_rects.append((604, 274, 634, 314))
    sc.poly2d("PT_StillFruit", "Props", C_TUBE, rect(496, 280, 526, 310), z=1)
    sc.overlay_rects.append((496, 280, 526, 310))

    for i, (ex, ey) in enumerate(((300, 210), (300, 360), (720, 210),
                                  (720, 360), (520, 120))):
        _intro_prop(sc, "Easel" + str(i), ex, ey, ex + 54, ey + 66, C_EASEL)

    # 화실 목재 원형/사각 스툴 의자(#532)
    _intro_prop(sc, "ArtStool0", 250, 370, 282, 402, C_CHAIR)
    _intro_prop(sc, "ArtStool1", 784, 220, 816, 252, C_CHAIR)
    _intro_prop(sc, "ArtStool2", 784, 370, 816, 402, C_CHAIR)
    _intro_prop(sc, "ArtStool3", 390, 615, 422, 647, C_CHAIR)
    _intro_prop(sc, "ArtStool4", 390, 725, 422, 757, C_CHAIR)

    # 벽을 따라 — 석고상 선반, 캔버스 랙, 물감장, 개수대.
    for i in range(3):
        bx = 110 + i * 96
        _intro_prop(sc, "BustShelf" + str(i), bx, IY0 + T + 6, bx + 60,
                    IY0 + T + 54, C_BUST)
    _intro_prop(sc, "ClayStand", 110, 150, 160, 200, C_STILL)
    sc.poly2d("PT_ClayBust", "Props", C_BUST, rect(120, 158, 150, 192), z=1)
    sc.overlay_rects.append((120, 158, 150, 192))

    _intro_prop(sc, "CanvasRack0", 900, 150, 1096, 206, C_CANVASES)
    _intro_prop(sc, "CanvasRack1", 900, 220, 1096, 276, C_CANVASES)
    _intro_prop(sc, "DryingRack", 900, 310, 960, 380, C_RACK)
    _intro_prop(sc, "PaintBox", 1036, 300, 1096, 440, C_PAINTBOX)

    # 붓 씻는 개수대 + 세척용 물통(#532)
    _intro_prop(sc, "ArtSink", 900, 700, 1096, 764, C_SINK)
    _intro_prop(sc, "ArtBucket", 850, 715, 882, 747, C_BUCKET)
    sc.poly2d("PT_SinkSoap", "Props", C_CLOTHES, rect(920, 706, 950, 726), z=1)
    sc.overlay_rects.append((920, 706, 950, 726))
    sc.poly2d("PT_SinkBasin", "Props", C_WATER, rect(970, 712, 1070, 752), z=1)
    sc.overlay_rects.append((970, 712, 1070, 752))

    # 작업대 — 물감을 짜고 붓을 씻는 큰 대. 교실 책상보다 넓고 밝다.
    for i in range(2):
        wy = 600 + i * 110
        _intro_prop(sc, "WorkTop" + str(i), 110, wy, 380, wy + 70, C_WORKTOP)
    # 국어책이 놓인 책상 — 목표. 들어오는 문 쪽에 두어 바로 눈에 든다.
    _intro_prop(sc, "BookDesk", 600, 690, 750, 754, C_DESK)

    # 집기 위 소품 — 팔레트·붓통·물감 튜브. 전부 `PT_`라 충돌이 없고 집기
    # 경계 안에 온전히 들어간다(`verify_props`가 확인한다).
    for i in range(2):
        wy = 600 + i * 110
        sc.poly2d("PT_Palette" + str(i), "Props", C_PALETTE,
                  rect(126, wy + 14, 190, wy + 52), z=1)
        sc.overlay_rects.append((126, wy + 14, 190, wy + 52))
        sc.poly2d("PT_BrushJar" + str(i), "Props", C_BRUSHJAR,
                  rect(214, wy + 16, 244, wy + 50), z=1)
        sc.overlay_rects.append((214, wy + 16, 244, wy + 50))
        for k in range(3):
            tx = 270 + k * 32
            sc.poly2d("PT_Tube%d_%d" % (i, k), "Props", C_TUBE,
                      rect(tx, wy + 24, tx + 22, wy + 40), z=1)
            sc.overlay_rects.append((tx, wy + 24, tx + 22, wy + 40))

    # 벽에 걸린 학생 그림 — 시우 그림(단서)과 같은 벽에 여럿 걸려 있어야
    # 그 하나만 액자로 떠 보이지 않는다.
    for i, wx in enumerate((150, 300, 940, 1030)):
        sc.wall_decor("StudentArt" + str(i),
                      rect(wx, IY1 - T - 12, wx + 84, IY1 - T), C_CANVASES)
    # 벽면 미술 전시판 및 조색 차트(#532)
    sc.wall_decor("ExhibitionNotice", rect(420, IY0 + T, 490, IY0 + T + 10), C_WBOARD)
    sc.decor("ColorMixingChart", rect(IX0 + T, 720, IX0 + T + 8, 780), C_PAPER)
    # 칠판은 왼쪽 벽. 은신처 캐비넷(y 424~476)을 피해 아래에 건다.
    sc.decor("ArtBoard", rect(IX0 + T, 530, IX0 + T + 10, 700), C_BOARD)

    # ── 준비실 집기 ──────────────────────────────────────────
    for i in range(3):
        sy = 120 + i * 150
        _intro_prop(sc, "PrepShelf" + str(i), IX1 - T - 44, sy,
                    IX1 - T, sy + 120, C_SHELF)
    _intro_prop(sc, "PrepTable", 1200, 620, 1420, 672, C_DESK)
    sc.poly2d("PT_PrepTools", "Props", C_PALETTE, rect(1220, 630, 1260, 660), z=1)
    sc.overlay_rects.append((1220, 630, 1260, 660))
    sc.poly2d("PT_PrepNotes", "Props", C_PAPER, rect(1360, 630, 1400, 662), z=1)
    sc.overlay_rects.append((1360, 630, 1400, 662))

    # 준비실은 **미술실의 창고**다 — 석고상 여분, 캔버스 두루마리, 물감 상자.
    _intro_prop(sc, "PrepBust", 1200, 190, 1272, 250, C_BUST)
    _intro_prop(sc, "PrepCanvas", 1200, 270, 1290, 330, C_CANVASES)
    _intro_prop(sc, "PrepPaint", 1200, 350, 1290, 410, C_PAINTBOX)
    _intro_prop(sc, "SupplyBox0", 1320, 190, 1370, 240, C_SHELF)
    _intro_prop(sc, "SupplyBox1", 1320, 250, 1370, 300, C_SHELF)
    _intro_prop(sc, "PaperBin", 1200, 430, 1240, 470, C_BIN)
    sc.poly2d("PT_RollPaper", "Props", C_PAPER, rect(1208, 436, 1232, 464), z=1)
    sc.overlay_rects.append((1208, 436, 1232, 464))

    # 날짜가 적힌 벽 — 조사 대상은 아래 PLACEMENT에서 붙는다.
    sc.decor("DateWallMark", rect(1330, IY1 - T - 10, 1600, IY1 - T), C_PAPER)
    sc.wall_decor("ApronHanger", rect(1500, IY1 - T - 8, 1580, IY1 - T), C_CLOTHES)

    add_hiding(sc, 4)
    add_story(sc, 4)

    # ── 수위가 찾아오는 장면(#409) ──────────────────────────
    # 문틈으로 새는 빛. **문 바깥에 광원을 두면 안 된다** — 문짝 차단체
    # (`LO_ArtRoomDoorCollision`)에 막혀 아무것도 안 보인다. 폴리곤 하나를
    # `WallGlow`에 두고 알파로 켰다 끈다(어둠도 안 받는다).
    sc.node(NL.join([
        '[node name="ArtDoorGlow" type="Polygon2D" parent="WallGlow/Doors"]',
        'modulate = Color(1, 1, 1, 0)',
        'z_index = 2',
        'color = %s' % C_MOON_LIGHT,
        'polygon = %s' % rect(dl + 6, IY1 - T - 7, dr - 6, IY1 - T),
        '']))
    # ── 도입부 수위(#465) ────────────────────────────────────────────
    # **순찰체(`janitor.tscn`)가 아니다.** 저쪽은 A* 격자를 까는 추격 AI라
    # 한 장면 연출에 끌어오면 4층에 순찰 격자를 깔아야 한다. 여기 필요한 것은
    # 정해진 길을 따라 걷는 그림 하나뿐이다.
    #
    # **손전등을 들려 준다.** `WallFade` 마스크가 플레이어에게서 389px 밖을
    # 완전히 검게 칠하므로, 어두운 방에서 수위가 어디 있는지 보이는 단서가
    # 이 빛뿐이다. 밤 수위가 등을 든 모습이 자연스럽기도 하다.
    sc.node(NL.join([
        '[node name="IntroJanitor" type="Node2D" parent="."]',
        'visible = false',
        'position = Vector2(%s, %s)' % (n(dcx), n(IY1 + 40)),
        '']))
    sc.node(NL.join([
        '[node name="IntroJanitorBody" type="Sprite2D" parent="IntroJanitor"]',
        'z_index = 2',
        'texture_filter = 1',
        'offset = Vector2(0, -24)',
        'texture = ExtResource("18_janitor")',
        'hframes = 3',
        'vframes = 4',
        '']))
    sc.node(NL.join([
        '[node name="IntroJanitorLight" type="PointLight2D" parent="IntroJanitor"]',
        'position = Vector2(0, -8)',
        'color = Color(0.98, 0.92, 0.72, 1)',
        'energy = 1.1',
        'texture = SubResource("GradientTexture2D_moon")',
        'texture_scale = 0.34',
        '']))

    # 장면 진행자. 단서 노드의 `interacted`를 이름으로 찾아 잇는다.
    #
    # 동선은 **집기를 피해** 손으로 고른 좌표다(집기 배치는 위 add_art_room 참고).
    # 마지막 지점이 캐비넷(IX0+56, 450)에서 389px 안이어야 한다 — 그래야 숨은
    # 이설에게 수위가 보인다.
    walk = [(dcx, IY1 + 40),      # 문 밖(출발)
            (dcx, 800),           # 문을 열고 들어선 자리
            (430, 700),           # 작업대와 책상 사이 통로
            (200, 500)]           # 캐비넷 코앞 — 여기서 말한다
    sc.node(NL.join([
        '[node name="ArtRoomIntro" type="Node" parent="."]',
        'script = ExtResource("12_artintro")',
        'door_position = Vector2(%s, %s)' % (n(dcx), n(IY1 - T)),
        'door_glow_path = NodePath("../WallGlow/Doors/ArtDoorGlow")',
        'door_path = NodePath("../ArtRoomDoor")',
        'door_after_message = "복도로 나가는 문. 수위가 저쪽에 있다. 지금 나가면 마주친다."',
        'janitor_path = NodePath("../IntroJanitor")',
        'cabinet_path = NodePath("../HideArtCabinet")',
        'cabinet_mark_path = NodePath("../WallGlow/Marks/Mark_HideArtCabinet")',
        # 국어책(#477). 아직 안 챙긴 런에서 1막·3막에 가리킨다 — 창문이 요구하는
        # 물건이 이것이고, 단서 둘로 수위를 부른 플레이어는 책 없이 3막에 들어간다.
        'book_path = NodePath("../KoreanBook")',
        'book_mark_path = NodePath("../WallGlow/Marks/Mark_KoreanBook")',
        # 창문으로 내려가기 시작하면 유예를 끊는다(#472) — 컷신(#468)이 도는
        # 동안에도 이 층은 살아 있어 타이머가 계속 돌기 때문이다.
        'escape_path = NodePath("../PrepWindowEscape")',
        'janitor_walk = PackedVector2Array(%s)'
        % ", ".join("%s, %s" % (n(x), n(y)) for x, y in walk),
        '']))
    add_clutter(sc)

    sc.node('[node name="Walls" type="StaticBody2D" parent="."]' + NL)
    for nm, pos, shape in [
        ("TopWall", "Vector2(" + str(IW / 2) + ", 0)", "RectangleShape2D_wall_h"),
        ("BottomWall", "Vector2(" + str(IW / 2) + ", " + str(IH) + ")",
         "RectangleShape2D_wall_h"),
        ("LeftWall", "Vector2(0, " + str(IH / 2) + ")", "RectangleShape2D_wall_v"),
        ("RightWall", "Vector2(" + str(IW) + ", " + str(IH / 2) + ")",
         "RectangleShape2D_wall_v"),
    ]:
        sc.node('[node name="' + nm + '" type="CollisionShape2D" parent="Walls"]'
                + NL + "position = " + pos + NL
                + 'shape = SubResource("' + shape + '")' + NL)
    return sc


ROOT = pathlib.Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    # 0 = 운동장(#356). 층이 아니라 탈출 뒤 걸어 나가는 바깥 구간이다.
    for fl in (0, 1, 2, 3, 4):
        sc = (build_yard() if fl == 0 else
              build_floor1() if fl == 1 else
              build_intro() if fl == 4 else build_common(fl, LAYOUT[fl]))
        text = sc.render(ext_for(text_of(sc)))
        name = "school_yard" if fl == 0 else f"school_floor_{fl}"
        path = ROOT / f"scenes/background/{name}.tscn"
        # write_text 기본값은 플랫폼 로케일·줄바꿈을 따른다. Windows에서 돌리면
        # cp949로 쓰려다 한글에서 죽고, 살아남아도 전 파일이 CRLF가 되어
        # 한 줄만 고쳐도 5개 층이 통째로 바뀐 것처럼 보인다(#169).
        with open(path, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        print(f"OK {name}: 노드 {len(sc.nodes)}개, 차단체 {len(sc.subs)}개")
    print(f"OK 집기 그림 {bake_object_textures()}장 -> assets/tiles/obj")
    with open(ROOT / "scripts/game/clue_sites.gd", "w", encoding="utf-8", newline="\n") as out:
        out.write(clue_sites_gd())
    print(f"OK clue_sites.gd (후보 번호 {CLUE_SITE})")
