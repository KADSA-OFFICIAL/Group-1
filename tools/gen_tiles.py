#!/usr/bin/env python3
"""맵 도트(픽셀아트) 타일 텍스처 생성기 (#246).

`assets/tiles/*.png`에 이어붙는(tileable) 회색조 무늬를 굽는다. `gen_floors.py`가
이 텍스처를 기존 `Polygon2D`(바닥·벽·집기)에 물려 2D 쯔꾸르류 타일 그리드 느낌을 낸다.
gen_sfx.py / gen_music.py / gen_player_sprites.py와 같은 규약 — **표준 라이브러리만 쓰고
결정론적**이라, 무늬를 안 바꾸고 다시 돌리면 바이트가 같다(diff가 나오지 않는다).

## 왜 회색조인가
색은 `gen_floors.py`의 팔레트가 계속 쥔다. 텍스처는 무늬(휘도)만 담고 `Polygon2D.color`와
곱해진다 — 그래서 방 종류별 바닥색(#237)이 그대로 살아 있고, 타일을 새 방에 붙일 때
색을 다시 고민할 필요가 없다.

## 왜 평균 휘도를 고정하는가
텍스처를 곱하면 화면이 평균적으로 어두워진다. 이 게임은 CanvasModulate 어둠 + 손전등으로
밝기를 아슬아슬하게 맞춰 놨으므로(#74) 그 균형을 흔들면 안 된다. 그래서 **모든 타일을
평균 휘도 MEAN으로 정규화**하고, gen_floors가 텍스처를 붙인 노드의 색에만 1/MEAN 게인을
곱한다. 결과의 평균 밝기는 텍스처 도입 전과 같고, 밝은 도트는 1/MEAN배, 어두운 도트는
그만큼 아래로 갈린다.

## 왜 DOT=2인가
카메라 zoom이 1.25라 월드 1px 무늬는 화면에서 1px과 2px로 들쭉날쭉하게 확대된다.
무늬의 최소 단위를 월드 2px로 잡으면 화면 2.5px가 되어 어느 쪽으로 떨어져도 도트로 읽힌다.
모든 무늬는 DOT×DOT 블록 단위로만 칠하며, `_check_dot_grid`가 이를 검사한다.

## #241/#242가 그린 격자와 겹치지 않기
#242가 복도 마루널(폭 64px)과 화장실 줄눈(60px)을 이미 폴리곤으로 그린다. 그 면에
선이 있는 무늬를 깔면 타일 반복 주기(48px)와 어긋난 격자가 겹쳐 보인다. 그래서
`floor_board`(복도)·`floor_matte`(화장실)는 **선을 내지 않고** 흩뿌린 조각·반점만
쓰며, `LINELESS` 목록에 넣어 `_check_lineless`가 행·열 평균으로 검사한다.
#242가 아무것도 그리지 않는 면(교실·창고·실험실·컴퓨터실)에는 선이 있는 무늬를 쓴다.

## 무늬를 고칠 때
아래 무늬 함수의 반환값은 **최종 곱셈 계수(0..1)를 그대로 적은 절대값**이다. 대략
줄눈·이음매 0.56~0.62 / 바탕 0.82~0.86 / 하이라이트 0.92~0.96을 쓴다. `bake()`가
평균만 MEAN으로 옮기므로 여기 적은 명암 관계가 화면에 그대로 나온다.
새 타일을 추가하면 gen_floors.py의 `TEX`(색 -> 재질) 표에도 넣어야 실제로 쓰인다.
반대로 `TEX`에서 빠진 타일은 굽지 않는다 — 쓰지 않는 에셋을 남기지 않는다.

## 재질과 오브젝트
이 파일은 두 갈래를 굽는다(#259). `PATTERNS`는 **이어붙는 재질**(바닥·벽)이고
`OBJECTS`는 **경계가 있는 물건**(책상·사물함·세면대…)이다. 재질은 월드 좌표를
UV로 써서 맵 전체가 한 격자에 정렬되고, 오브젝트는 gen_floors가 물건마다
로컬 UV를 넣어 그림 한 장을 그 물건에 맞춰 늘린다. 오브젝트 대응표는
gen_floors.py의 `SPRITE`다.
"""
from __future__ import annotations

import math
import pathlib
import struct
import sys
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "tiles"

DOT = 2             # 무늬 최소 단위(월드 px)
FLOOR_CELL = 32     # 바닥 격자 한 칸(#259) — 쯔꾸르식 32칸. 널 폭·줄눈 간격·장
                    # 크기가 이 값이다. 화면에서 보이는 격자는 여전히 이것이다.
FLOOR = 256         # 바닥 타일 한 변(#283) — 한 장에 32px 칸이 8x8 들어간다.
                    # 32이던 것을 키웠다. 타일 한 장이 곧 한 칸이면 그 안에
                    # 담을 수 있는 것이 잔 결뿐이라, 얼룩을 넣는 순간 32px마다
                    # 되풀이되는 벽지 무늬가 된다. 칸을 묶으니 닳은 자리·번진
                    # 때처럼 **칸보다 큰 것**이 들어갈 자리가 생겼다.
                    # 128도 해 봤는데 화면 폭(월드 1280px)에 열 번 반복돼 되풀이가
                    # 눈에 띄었다. 256이면 다섯 번이라 안 보인다. 여섯 장 합쳐
                    # 108KB, 굽는 데 8초 — 더 키울 여지는 있다.
SUB = FLOOR_CELL // DOT   # 한 칸의 도트 수(16). 무늬 함수는 gw가 아니라 이걸 쓴다 —
                          # gw를 칸 크기로 쓰면 타일을 키울 때 널이 같이 넓어진다.
SMALL = 16          # 벽·얇은 장식 타일 한 변 — 벽 두께 T=16과 같아 두께 방향으로
                    # 딱 한 장 들어간다. **면 두께보다 큰 타일을 쓰면 안 된다** —
                    # UV가 월드 좌표라 얇은 면에는 타일의 일부만, 그것도 면의 y에
                    # 따라 다른 조각이 잘려 들어간다. #259에서 32로 올렸다가
                    # 벽돌 줄눈이 벽 가장자리에 안 맞아 되돌렸다(#262).
                    # 두께 8~10px인 게시판·창문·걸레받이도 같은 이유로 이 타일을 쓴다.

MEAN = 0.78         # 목표 평균 휘도 — gen_floors.py의 TEX_MEAN과 반드시 같아야 한다
MEAN_TOL = 0.004    # 8비트 한 계단(1/255)만큼 허용
MIN_CONTRAST = 0.25  # 이보다 평평하면 텍스처를 붙인 의미가 없다



# --------------------------------------------------------------------------- 잡음

def rnd(*key: int) -> float:
    """정수 키에 대한 결정론적 0..1 난수. random 모듈을 안 써서 어느 파이썬에서도 같다."""
    v = 0x9E3779B1
    for k in key:
        v = ((v ^ (int(k) & 0xFFFFFFFF)) * 0x85EBCA6B) & 0xFFFFFFFF
        v ^= v >> 13
        v = (v * 0xC2B2AE35) & 0xFFFFFFFF
        v ^= v >> 16
    return v / 0xFFFFFFFF


def jit(amp: float, *key: int) -> float:
    """-amp/2 ~ +amp/2 흔들림."""
    return amp * (rnd(*key) - 0.5)


# --------------------------------------------------------------------------- 무늬
# 무늬 함수는 도트 격자 좌표(dx, dy)와 격자 크기(gw, gh)를 받아 곱셈 계수를 낸다.
# 첫 줄에서 좌표를 격자 크기로 감싼다 — 이래야 타일이 이어붙는다.

def blot(dx: int, dy: int, gw: int, gh: int, cell: int, seed: int) -> float:
    """타일을 감싸는 부드러운 값 잡음 0..1 (#283).

    `cell` 도트마다 격자점을 두고 이중선형으로 섞는다. `rnd`는 점 단위라
    아무리 뿌려도 32px보다 큰 얼룩이 안 생긴다 — 넓게 번진 때·닳은 자리를
    내려면 격자점 사이를 이어야 한다.

    격자점 좌표를 `% n`으로 감싸야 타일이 이어붙는다(`_check_periodic`이 잡는다).
    """
    nx, ny = max(1, gw // cell), max(1, gh // cell)
    gx, gy = dx // cell, dy // cell
    fx = (dx % cell) / cell
    fy = (dy % cell) / cell
    fx = fx * fx * (3.0 - 2.0 * fx)                   # smoothstep — 격자점이 안 보이게
    fy = fy * fy * (3.0 - 2.0 * fy)
    a = (rnd(gx % nx, gy % ny, seed) * (1.0 - fx)
         + rnd((gx + 1) % nx, gy % ny, seed) * fx)
    b = (rnd(gx % nx, (gy + 1) % ny, seed) * (1.0 - fx)
         + rnd((gx + 1) % nx, (gy + 1) % ny, seed) * fx)
    return a * (1.0 - fy) + b * fy


def wear(dx: int, dy: int, gw: int, gh: int, seed: int,
         broad: float, fine: float) -> float:
    """바닥이 닳고 때가 탄 정도를 밝기 보정값으로 낸다(#283).

    두 배율을 겹친다 — 타일 절반쯤 되는 넓은 얼룩과 그 안의 잔 얼룩. 한 배율만
    쓰면 구름처럼 뭉개지거나 자글거리기만 한다.
    """
    v = blot(dx, dy, gw, gh, gw // 2, seed) - 0.5
    v = v * broad + (blot(dx, dy, gw, gh, max(2, gw // 8), seed + 1) - 0.5) * fine
    return v


def p_wood(dx: int, dy: int, gw: int, gh: int) -> float:
    """교실·교무실·수위실 마루널. 널 높이 6도트(12px), 널 끝이 칸마다 어긋난다.

    타일에 칸이 여럿(#283)이라 칸마다 색이 달라진다 — 한 칸짜리였을 때는 같은
    마루가 32px마다 그대로 되풀이됐다.
    """
    dx, dy = dx % gw, dy % gh
    ph = 8                                            # 널 높이(도트) — SUB=16을 나눠야 한다
    plank = dy // ph
    cx, cy = dx // SUB, dy // SUB                     # 칸 좌표
    v = 0.86 + jit(0.07, plank, cx, 11)               # 널마다·칸마다 색이 다르다
    v += jit(0.04, dx, dy, 12)                        # 잔 나뭇결
    if rnd(dx // 3, plank, 13) > 0.82:
        v -= 0.08                                     # 결 줄무늬(널 방향으로 길게)
    v += wear(dx, dy, gw, gh, 14, 0.16, 0.06)         # 닳은 자리·때
    if rnd(dx // 2, dy // 2, 15) > 0.988:
        v -= 0.13                                     # 긁힌 자국
    if dx % SUB == (0 if (plank + cy) % 2 == 0 else SUB // 2):
        v = 0.64                                      # 널 끝 맞댄 자리
    if dy % ph == ph - 1:
        v = 0.57                                      # 널 사이 이음매
    return v


def p_board(dx: int, dy: int, gw: int, gh: int) -> float:
    """복도 마루. **널을 세로로 세운다**(#268) — 복도가 가로로 길어서 널까지
    가로로 누우면 마루가 아니라 줄 친 종이로 보인다.

    널 선을 폴리곤이 아니라 **여기 무늬에 넣는다**. #242는 복도 널을 64px마다
    Polygon2D로 그렸는데, 직각으로 돌리자 층당 150개가 넘게 생겼다(노드 예산
    초과). 타일이 32px 칸으로 이어붙으니 널 폭 32px은 공짜로 나온다.

    닳은 자국도 여기 있다(#283). #242가 바닥에 깔던 279x26 폴리곤은 사람이
    다닌 흔적이 아니라 떨어진 판자로 보여서 #277에서 걷어냈다 — 바닥에 놓는
    대신 **바닥 자체**로 만들면 그 문제가 없다.
    """
    dx, dy = dx % gw, dy % gh
    cx = dx // SUB                                    # 널 번호
    v = 0.87 + jit(0.06, cx, 141)                     # 널마다 색이 조금 다르다
    v += jit(0.04, dx, dy, 142)                       # 잔 결
    if rnd(dx, dy // 3, 143) > 0.86:
        v -= 0.06                                     # 결 줄무늬(널 방향=세로)
    if rnd(dx, dy, 144) > 0.985:
        v -= 0.20                                     # 옹이
    v += wear(dx, dy, gw, gh, 145, 0.20, 0.07)        # 닳은 자리·때
    if rnd(dx // 2, dy // 3, 146) > 0.99:
        v -= 0.15                                     # 끌린 자국
    if dx % SUB == 0:
        v = 0.60                                      # 널 사이 이음매(세로)
    # 널 끝 맞댄 자리 — 널마다 다른 높이에 둬서 엇갈리게 보인다.
    if dy % gh == (gh // 3 + cx * 5) % gh:
        v = 0.66
    return v


def p_matte(dx: int, dy: int, gw: int, gh: int) -> float:
    """화장실 바닥 타일. 줄눈을 **여기 무늬에 넣는다**(#277).

    예전에는 `FM_` 폴리곤으로 60px마다 그었다(#242). 타일이 32px 칸으로
    이어붙는데 줄눈만 60px이라 두 격자가 어긋났고, 무엇보다 층당 46개의
    2x328 막대가 바닥에 누워 있었다.

    물때는 칸 단위로 번진다(#283) — 한 칸만 유난히 더러운 타일이 섞여야
    화장실로 보인다.
    """
    dx, dy = dx % gw, dy % gh
    cx, cy = dx // SUB, dy // SUB
    v = 0.88 + jit(0.04, cx, cy, 150)                 # 타일마다 미세하게 다른 색
    v += jit(0.05, dx, dy, 151)
    r = rnd(dx, dy, 152)
    if r > 0.93:
        v -= 0.22                                     # 물때 얼룩
    elif r < 0.05:
        v += 0.07                                     # 광택 점
    v += wear(dx, dy, gw, gh, 153, 0.18, 0.05)        # 번진 물때
    if dx % SUB == 0 or dy % SUB == 0:
        v = 0.62                                      # 줄눈
    return v


def p_cement(dx: int, dy: int, gw: int, gh: int) -> float:
    """창고·막힌 공간 시멘트. 거친 두 배율 잡음 + 드러난 골재 + 얼룩(#283)."""
    dx, dy = dx % gw, dy % gh
    v = 0.82 + jit(0.13, dx // 3, dy // 3, 41)        # 넓은 반죽 자국
    v += jit(0.07, dx, dy, 42)
    r = rnd(dx, dy, 43)
    if r > 0.94:
        v += 0.10                                     # 드러난 골재
    elif r < 0.07:
        v -= 0.16                                     # 파인 자리
    v += wear(dx, dy, gw, gh, 44, 0.22, 0.08)         # 습기 자국
    return v


def p_vinyl(dx: int, dy: int, gw: int, gh: int) -> float:
    """실험실 데코타일. 16px 장에 대리석 흉내 얼룩, 장마다 색이 조금 다르다."""
    dx, dy = dx % gw, dy % gh
    s = 8                                             # 장 크기(도트) — SUB=16을 나눠야 한다
    v = 0.86 + jit(0.05, dx // s, dy // s, 61)
    v += jit(0.09, dx // 2, dy // 2, 62)
    v += wear(dx, dy, gw, gh, 63, 0.12, 0.05)         # 광택이 죽은 자리
    if dx % s == 0 or dy % s == 0:
        v = 0.62                                      # 장 이음매
    return v


def p_panel(dx: int, dy: int, gw: int, gh: int) -> float:
    """컴퓨터실 액세스플로어. 16px 패널 + 네 귀퉁이 나사."""
    dx, dy = dx % gw, dy % gh
    s = 8                                             # 패널 크기(도트) — SUB=16을 나눠야 한다
    ix, iy = dx % s, dy % s
    v = 0.85 + jit(0.04, dx // s, dy // s, 71)
    v += jit(0.03, dx, dy, 72)
    v += wear(dx, dy, gw, gh, 73, 0.10, 0.04)         # 밟혀 닳은 자리
    if ix == 1 or iy == 1:
        v += 0.08                                     # 경계 옆 하이라이트
    if ix in (2, s - 3) and iy in (2, s - 3):
        v = 0.60                                      # 나사
    if ix == 0 or iy == 0:
        v = 0.66                                      # 패널 경계
    return v


def p_brick(dx: int, dy: int, gw: int, gh: int) -> float:
    """벽면 미장. **대비를 낮게** 가져간다(#265).

    예전엔 8px 콘크리트 블록에 줄눈을 진하게 그었는데, 벽 두께가 16px이라 두
    단밖에 안 들어가서 무늬가 아니라 지퍼처럼 보였다. 얇은 띠에는 결이 아니라
    **고른 질감**이 맞다 — 벽은 배경으로 물러나야 하고, 벽면임을 알려주는 건
    무늬가 아니라 색과 연속성이다.

    두께 8~10px인 게시판·창문·걸레받이도 이 무늬를 쓰므로 더더욱 잔잔해야 한다.
    """
    dx, dy = dx % gw, dy % gh
    # 얼룩을 넓게(6px 덩어리) 가져가면 대비가 있어도 격자로 읽히지 않는다.
    # 아주 평평하게 만들었더니 _check_contrast(0.25)에 걸렸다 — 텍스처를 붙인
    # 의미가 없다는 뜻이라, 결 대신 얼룩으로 대비를 낸다.
    v = 0.85 + jit(0.14, dx // 3, dy // 3, 91)        # 넓은 미장 얼룩
    v += jit(0.05, dx, dy, 92)                        # 잔 결
    r = rnd(dx, dy, 93)
    if r > 0.94:
        v -= 0.16                                     # 파인 자리
    elif r < 0.05:
        v += 0.09                                     # 튀어나온 자리
    return v


def p_grain(dx: int, dy: int, gw: int, gh: int) -> float:
    """집기 나무결(책상·선반·문짝). 8px 폭 세로 널."""
    dx, dy = dx % gw, dy % gh
    pw = 4
    col = dx // pw
    v = 0.86 + jit(0.07, col, 101)
    v += jit(0.05, col, dy, 102)                      # 결이 널 방향(세로)으로 흐른다
    if dx % pw == 0:
        v = 0.60                                      # 널 사이 홈
    return v


def p_metal(dx: int, dy: int, gw: int, gh: int) -> float:
    """금속판(사물함·칸막이·서버랙). 세로 골 + 리벳."""
    dx, dy = dx % gw, dy % gh
    ix = dx % 4
    v = 0.84 + jit(0.03, dx, dy, 111)
    if ix == 0:
        v += 0.10                                     # 골의 능선
    elif ix == 2:
        v -= 0.14                                     # 골의 바닥
    if (dx % 8, dy % 8) in ((1, 1), (5, 5)):
        v = 0.95                                      # 리벳
    return v


def p_cloth(dx: int, dy: int, gw: int, gh: int) -> float:
    """천·코르크(게시판·커튼·매트). 격자 짜임이 촘촘하다."""
    dx, dy = dx % gw, dy % gh
    v = 0.86 - 0.07 * ((dx % 2) ^ (dy % 2))
    v += jit(0.08, dx, dy, 121)
    if dx % 4 == 0 and dy % 4 == 0:
        v = 0.59                                      # 굵은 씨실 교차점
    return v


def p_glass(dx: int, dy: int, gw: int, gh: int) -> float:
    """유리·화면(창문·거울·모니터). 대각선 반사 띠."""
    dx, dy = dx % gw, dy % gh
    d = (dx + dy) % 8
    v = 0.78 + jit(0.03, dx, dy, 131)
    if d == 0:
        v = 0.96                                      # 반사 띠(밝은 쪽)
    elif d == 1:
        v = 0.88
    elif d == 4:
        v = 0.62                                      # 반사 사이 어두운 골
    return v


# --------------------------------------------------------------------------- 오브젝트 그림
# 위 무늬가 "이어붙는 재질"이라면 아래는 "경계가 있는 물건"이다(#259).
#
# 재질 무늬는 `Polygon2D.uv`를 비워 정점 좌표를 UV로 쓴다 — 맵 전체가 하나의
# 격자에 정렬된다(#246 규약 ③). 집기는 gen_floors가 **오브젝트 로컬 UV**를 넣는다.
#
# #910 전에는 32x32(16x16도트) 한 장을 집기 경계상자에 늘려 썼다. 그래서 도트가
# 물건마다 달랐고(270x70 작업대는 17x4px, 96x96 나무는 6x6px) 16도트 안에는 테두리
# 말고 담을 것이 없었다. 지금은 **gen_floors가 집기 크기마다 따로 굽는다**
# (`bake_object`, `assets/tiles/obj/<이름>_<가로>x<세로>.png`) — 모든 집기의 도트가
# 월드 2px로 같고 UV는 1:1이다.
#
# 그래서 무늬 함수는 **도트 단위(절대 크기)**로 적는다. `(dx, dy, gw, gh)`의 gw·gh는
# 이 집기의 도트 수다. 테두리 1도트, 손잡이 3x1도트, 서랍 칸 14도트, 널 4도트처럼
# 고정 크기 요소를 두고, 물건이 커지면 요소가 커지는 게 아니라 **개수가 는다**
# (서랍 칸 수 = gw / 14, 선반 단 수 = gh / 8). `gw / 3` 같은 비율은 쓰지 않는다 —
# 그러면 큰 물건에서 요소가 같이 늘어나 도트가 도로 뭉개진다.
# 같은 그림이 가로·세로로 다 쓰이는 것(칸막이·선반·캔버스)은 **긴 축**을 보고 방향을
# 정한다. 빛은 왼쪽 위에서 온다.
# 이어붙지 않아도 되므로 `_check_periodic`은 안 돌린다. 평균 휘도·명암·도트 격자
# 규약은 재질과 똑같이 지킨다.

BG = 0.88           # 물건 바깥(둥근 물건이 놓인 네모 칸) — 바닥이 비쳐 보이게


def _r(dx: int, dy: int, cx: float, cy: float, rx: float, ry: float) -> float:
    """도트 중심 기준 타원 반경(1.0이 둘레)."""
    return (((dx + 0.5 - cx) / rx) ** 2 + ((dy + 0.5 - cy) / ry) ** 2) ** 0.5


def _streak(u: int, v: int, seed: int, length: int = 8, chance: float = 0.30,
            dim: float = 0.07) -> float:
    """결 — 줄(v)마다 어긋난 토막(길이 `length`도트)이 가끔 어둡다. 점 잡음이 아니라 줄이다."""
    shift = int(rnd(v, seed) * length)
    return -dim if rnd((u + shift) // length, v, seed + 1) < chance else 0.0


def _cells(pos: int, total: int, n: int) -> tuple[int, int, int]:
    """`total`도트를 `n`칸으로 나눈 칸 번호, 칸 안 위치, 칸 폭."""
    c = min(n - 1, pos * n // total)
    x0, x1 = c * total // n, (c + 1) * total // n
    return c, pos - x0, x1 - x0


def _face_h(gh: int) -> int:
    """앞면 높이(도트) — 크기에 따라 1~4."""
    return max(1, min(4, gh // 6))


def o_desk(dx: int, dy: int, gw: int, gh: int) -> float:
    """책상·작업대·정물대. 위: 나무 상판(긴 축 방향 널 + 결) / 아래: 서랍 앞면 + 손잡이."""
    fh = _face_h(gh)
    ftop = gh - 1 - fh                                # 앞면 첫 줄(마지막 줄은 윤곽)
    if dy >= ftop:
        n = max(1, gw // 14)                          # 서랍 칸 폭 14도트
        c, lx, cw = _cells(dx, gw, n)
        v = 0.80 + jit(0.03, c, 301)
        if dy == ftop:
            return 0.66                               # 상판 밑 그늘
        if lx == 0 and c > 0:
            return 0.56                               # 서랍 사이
        if dy == ftop + 1 + (fh - 2) // 2 and abs(lx - cw // 2) <= 1 and fh >= 2:
            return 0.46                               # 손잡이 3x1
        return v
    u, w = (dx, dy) if gw >= gh else (dy, dx)         # 널은 긴 축 방향
    p = (w - 1) // 4                                  # 널 폭 4도트
    if (w - 1) % 4 == 3:
        return 0.70                                   # 널 사이 틈
    v = 0.90 + jit(0.04, p, 302) + _streak(u, w, 303)
    if gw > 40 and (u + p * 13) % 38 == 0:
        v = 0.74                                      # 긴 상판의 이음매
    return v


def o_chair(dx: int, dy: int, gw: int, gh: int) -> float:
    """의자. 위쪽 등받이 띠(살 무늬) + 아래 방석. 놓이는 방향이 다양해 좌우 대칭이다."""
    back = 2 if gh < 10 else 3
    if dy <= back:
        v = 0.64
        if dy == 1:
            v = 0.74
        if gw >= 8 and dx % 3 == 2:
            v -= 0.08                                 # 등받이 살
        return v
    v = 0.93 + jit(0.02, dx, dy, 311)
    if dy == back + 1:
        return 0.74                                   # 등받이 밑 그늘
    if gh >= 9 and gw >= 9:
        if dy >= gh - 4 and (2 <= dx <= 3 or gw - 4 <= dx <= gw - 3):
            return 0.50                               # 앞다리 두 개(방석 앞으로 삐져나온다)
        if dy == gh - 4:
            return 0.78                               # 방석 앞 모서리 그늘
        if dy == gh - 5 and 2 <= dx < gw - 2:
            v += 0.05                                 # 방석 앞 둥근 면
    return v


def o_sink(dx: int, dy: int, gw: int, gh: int) -> float:
    """세면대·소변기. 테두리 안 오목한 대야 + 배수구, 위 테두리에 수도꼭지.
    긴 세면대(196x64)는 대야 26도트마다 하나씩 — 대야가 늘어난다."""
    n = max(1, round(gw / 26)) if gw >= gh * 2 else 1
    c, lx, cw = _cells(dx, gw, n)
    ucx = c * gw / n + cw / 2.0
    band = 3 if gh >= 12 else 2                       # 위 테두리(수도꼭지 띠)
    by0, by1 = band + 1, gh - 3                       # 대야 세로 범위
    bcy, bhy = (by0 + by1) / 2.0, (by1 - by0) / 2.0
    bhx = cw / 2.0 - 2.0
    r = (abs((dx + 0.5 - ucx) / bhx) ** 3 + abs((dy + 0.5 - bcy) / bhy) ** 3) ** (1 / 3.0)
    if dy <= band:
        if abs(dx + 0.5 - ucx) < 1.6 and dy >= 1:
            return 0.98 if dx + 0.5 - ucx < -0.5 else 0.60   # 수도꼭지(왼쪽 하이라이트)
        if cw >= 18 and abs(abs(dx + 0.5 - ucx) - 4.0) < 1.0 and dy <= 2:
            return 0.66                               # 수도꼭지 양옆 손잡이
        return 0.95 + jit(0.03, dx, dy, 341)
    if r < 1.0:
        if r > 0.84:
            return 0.60                               # 대야 안쪽 가장자리
        t = ((dx + 0.5 - ucx) / bhx + (dy + 0.5 - bcy) / bhy) / 2.0
        v = 0.76 + 0.10 * t                           # 왼쪽 위가 어둡고(벽) 오른쪽 아래가 밝다
        if abs(dx + 0.5 - ucx) < 1.2 and abs(dy + 0.5 - bcy - bhy * 0.25) < 1.2:
            v = 0.44                                  # 배수구
        return v
    return 0.95 + jit(0.03, dx, dy, 342)


def o_toilet(dx: int, dy: int, gw: int, gh: int) -> float:
    """대변기를 위에서 본 것. 위쪽 물탱크(+ 물내림 단추) + 변기 시트 고리 + 물이 담긴 안쪽."""
    tank = max(3, gh // 4)
    if dy <= tank:
        if dy >= tank - 1 and abs(dx + 0.5 - gw / 2.0) < 4 and dy == tank:
            return 0.60                               # 탱크 앞 그늘
        if abs(dx + 0.5 - gw / 2.0) < 1.5 and dy == 2:
            return 0.50                               # 물내림 단추
        if dx in (0, gw - 1) or dy == 0:
            return 0.52
        return 0.96 + jit(0.02, dx, dy, 421) - (0.08 if dy == tank - 1 else 0.0)
    cx, cy = gw / 2.0, tank + (gh - tank) / 2.0
    rx, ry = gw * 0.40, (gh - tank) * 0.46
    r = _r(dx, dy, cx, cy, rx, ry)
    if r > 1.0:
        # 변기 바깥 — 오른쪽 아래로 접지 그림자
        if _r(dx - 1, dy - 1, cx, cy, rx, ry) <= 1.0:
            return 0.62
        return BG
    if r > 0.90:
        return 0.50                                   # 윤곽
    if r > 0.62:
        return 0.99 - 0.08 * (dx + dy) / (gw + gh)    # 시트 고리
    v = 0.58 + 0.14 * r                               # 안쪽 물 — 가운데가 깊다
    if _r(dx, dy, cx - rx * 0.25, cy - ry * 0.25, 1.4, 1.0) < 1.0:
        v = 0.80                                      # 물 위 반사
    return v


def o_panel(dx: int, dy: int, gw: int, gh: int) -> float:
    """칸막이·칸 문·문짝. 얇은 금속판 — 긴 축 방향으로 14도트마다 판 이음매 + 못.
    가로면 위가, 세로면 왼쪽이 빛을 받는다. 두께 7도트 이상이면 판마다 움푹한 면."""
    horiz = gw >= gh
    u, v = (dx, dy) if horiz else (dy, dx)            # u: 긴 축, v: 두께 방향
    ul, vl = (gw, gh) if horiz else (gh, gw)
    seg = 14
    nseg = max(1, ul // seg)
    c, lu, sw = _cells(u, ul, nseg)
    out = 0.88 + jit(0.03, c, 361)
    if lu == 0 and c > 0:
        return 0.64                                   # 판 이음매
    if vl >= 5:
        if v == 1:
            out += 0.08                               # 빛받는 가장자리
        elif v == vl - 2:
            out -= 0.10
        if vl >= 7 and 2 <= v <= vl - 3 and 2 <= lu <= sw - 3:
            out -= 0.07                               # 움푹한 면
            if v == 2 or lu == 2:
                out -= 0.05
        if vl >= 5 and v in (1, vl - 2) and lu in (1, sw - 2) and sw >= 6:
            out = 0.56                                # 못
    return out


def o_cabinet(dx: int, dy: int, gw: int, gh: int) -> float:
    """캐비닛·복사기·청소도구함. 위 상판 + 문 짝(10도트마다) + 가운데 손잡이."""
    top = max(2, gh // 6)
    if dy <= top:
        return 0.97 - (0.05 if dy == top else 0.0)    # 상판(위에서 본 면)
    n = max(1, round(gw / 10))
    c, lx, cw = _cells(dx, gw, n)
    v = 0.86 + jit(0.03, c, 371)
    if lx == 0 and c > 0:
        return 0.50                                   # 문 사이 틈
    bh = gh - top - 2
    if cw >= 7 and bh >= 8 and 2 <= lx <= cw - 2 and top + 3 <= dy <= gh - 4:
        # 문 안쪽 판 — 왼쪽·위가 밝고 오른쪽·아래가 어둡다
        if lx == 2 or dy == top + 3:
            v += 0.07
        elif lx == cw - 2 or dy == gh - 4:
            v -= 0.12
    mid = top + (gh - top) // 2
    if abs(dy - mid) <= 1 and (lx in (cw - 3,) if c % 2 == 0 and n > 1 else lx == 2 if n > 1 else lx == cw - 3):
        return 0.42                                   # 손잡이 1x3(마주 보는 문 쪽)
    return v


def o_locker(dx: int, dy: int, gw: int, gh: int) -> float:
    """사물함·금속장·냉장고. 문 짝 폭 6도트 고정 + 환기 슬릿 + 손잡이 — 폭이 늘면 짝이 는다."""
    top = 2
    if dy <= top:
        return 0.96                                   # 위 모서리(윗면)
    n = max(1, gw // 6)
    c, lx, cw = _cells(dx, gw, n)
    v = 0.86 + jit(0.04, c, 321)
    if lx == 0 and c > 0:
        return 0.52                                   # 문 사이
    if 1 <= lx <= cw - 2:
        # 환기 슬릿 — 위쪽 세 줄, 아래쪽 두 줄(2도트 간격)
        if cw >= 4 and lx != 1 and ((top + 2 <= dy <= top + 6 and (dy - top) % 2 == 0)
                                   or (gh - 8 <= dy <= gh - 4 and (dy - gh) % 2 == 0)):
            return 0.58
    if abs(dy - (gh * 11) // 20) <= 1 and lx == cw - 2 and cw >= 4:
        return 0.42                                   # 손잡이 1x3
    if lx == 1:
        v += 0.05                                     # 문 왼쪽 빛
    return v


def o_shelf(dx: int, dy: int, gw: int, gh: int) -> float:
    """선반. 단 높이 8도트 고정 — 단마다 판 + 위에 통·상자 실루엣. 높이가 늘면 단이 는다."""
    if dx in (1, gw - 2):
        return 0.70 + (0.08 if dx == 1 else 0.0)      # 옆 기둥
    tier = 8
    n = max(1, gh // tier)
    t, ly, th = _cells(dy, gh, n)                     # 단 번호, 단 안 줄, 단 높이
    if ly >= th - 2:
        return 0.98 if ly == th - 2 else 0.60         # 선반 판(윗면 / 앞 그늘)
    v = 0.78 + jit(0.02, dx, t, 331)                  # 안쪽 벽
    # 물건 — 왼쪽부터 폭 2~5도트, 높이 3~5도트, 사이 0~2도트
    x, k = 2, 0
    while x < gw - 2:
        w = 2 + int(rnd(t, k, 332) * 4)
        h = 3 + int(rnd(t, k, 333) * 3)
        gap = int(rnd(t, k, 334) * 3)
        if rnd(t, k, 335) < 0.75 and x <= dx < x + w and ly >= th - 2 - h:
            lit = 0.30 + 0.45 * rnd(t, k, 336)
            if dx == x or ly == th - 2 - h:
                lit += 0.18                           # 왼쪽·윗변 빛
            elif dx == x + w - 1:
                lit -= 0.10
            return min(0.98, lit + 0.2)
        x += w + gap
        k += 1
    return v


def o_screen(dx: int, dy: int, gw: int, gh: int) -> float:
    """모니터. 굵은 베젤 + 대각 반사가 있는 유리 + 아래 베젤 전원등."""
    e = min(dx, dy, gw - 1 - dx, gh - 1 - dy)
    if e == 0:
        return 0.40
    if e <= 1 or dy >= gh - 3:
        if dy == gh - 2 and abs(dx - gw + 4) < 1:
            return 0.98                               # 전원등
        return 0.52
    v = 0.70 + jit(0.02, dx, dy, 351)
    if 0 <= (dx + dy) % 11 <= 1:
        v = 0.94                                      # 반사 띠(2도트)
    return v


def o_bin(dx: int, dy: int, gw: int, gh: int) -> float:
    """쓰레기통·양동이를 위에서 본 것. 윤곽 1도트 + 테 2도트(왼쪽 위가 밝다) + 어두운 안쪽 + 구겨진 종이."""
    cx, cy = gw / 2.0, gh / 2.0
    rx, ry = gw / 2.0 - 0.3, gh / 2.0 - 0.3
    r = _r(dx, dy, cx, cy, rx, ry)
    if r > 1.0:
        if _r(dx - 1, dy - 1, cx, cy, rx, ry) <= 1.0:
            return 0.62                               # 바닥에 닿는 그림자(오른쪽 아래)
        return BG
    edge = (1.0 - r) * min(rx, ry)                    # 둘레에서 안쪽으로 몇 도트
    if edge < 1.0:
        return 0.50                                   # 윤곽
    lit = (cx - dx) / gw + (cy - dy) / gh             # 왼쪽 위로 갈수록 +
    if edge < 3.0:
        return 0.88 + 0.22 * lit                      # 테
    if edge < 4.0 and gw >= 14:
        return 0.62                                   # 테 안쪽 턱
    v = 0.40 + jit(0.04, dx, dy, 381)                 # 통 안
    if gw >= 14 and rnd(dx // 2, dy // 2, 382) > 0.82:
        v = 0.66                                      # 구겨진 종이
    return v


def o_bed(dx: int, dy: int, gw: int, gh: int) -> float:
    """침대·소파. 왼쪽 머리맡: 틀 + 베개. 오른쪽: 이불(접힌 줄 + 주름). 긴 축이 가로다."""
    if dx < 3:
        return 0.58 + (0.10 if dx == 1 else 0.0)      # 머리판
    if dy in (1, gh - 2):
        return 0.66                                   # 옆 틀
    pw = max(8, min(14, gw // 4))                     # 베개 폭
    if dx < 3 + pw:
        if dx == 3 + pw - 1:
            return 0.62                               # 베개 그늘
        edge = dy in (2, gh - 3) or dx == 3
        v = 0.99 - 0.07 * edge
        if abs(dy - gh / 2.0) < 1 and 5 <= dx < 3 + pw - 3:
            v -= 0.06                                 # 베개 가운데 눌림
        return v
    fold = 3 + pw + 3
    if dx == fold:
        return 0.98                                   # 이불 접힌 위쪽
    if dx == fold + 1:
        return 0.62                                   # 접힘 그늘
    if dx < fold:
        return 0.86                                   # 시트
    v = 0.80 + jit(0.02, dx, dy, 391)
    if (dx + dy // 2) % 9 == 0 and 3 < dy < gh - 4:
        v -= 0.10                                     # 주름
    if dy in (2, gh - 3):
        v -= 0.07                                     # 이불 가장자리
    return v


def o_plant(dx: int, dy: int, gw: int, gh: int) -> float:
    """화분을 위에서 본 것. 가운데 화분 입구(흙) + 사방으로 뻗은 잎 여덟 장(잎맥이 밝다)."""
    cx, cy = gw / 2.0, gh / 2.0
    big = min(gw, gh) / 2.0 - 0.5
    px, py = dx + 0.5 - cx, dy + 0.5 - cy
    rr = (px * px + py * py) ** 0.5
    if rr < 1.7:
        return 0.40 if rr > 0.9 else 0.36             # 흙
    best = None
    for k in range(7):
        ang = (k + 0.5) * 3.14159265 * 2 / 7 + 0.2 * (rnd(k, 401) - 0.5)
        ux, uy = math.cos(ang), math.sin(ang)
        a = px * ux + py * uy                         # 잎을 따라
        p = -px * uy + py * ux                        # 잎에 수직
        ln = big * (0.78 + 0.22 * rnd(k, 402))
        if a < 1.2 or a > ln:
            continue
        t = (a - 1.2) / (ln - 1.2)
        hw = 0.6 + 2.4 * math.sin(3.14159265 * min(1.0, t * 1.15)) * (big / 5.5)
        if abs(p) <= hw:
            lit = 0.5 * (-ux - uy)                    # 왼쪽 위를 향한 잎이 밝다
            v = 0.50 + 0.16 * lit + 0.04 * t
            if abs(p) < 0.6:
                v += 0.20                             # 잎맥
            if abs(p) > hw - 0.7:
                v -= 0.10
            if best is None or a > best[0]:
                best = (a, v)
    if best is not None:
        return best[1]
    return 0.94 if rr > big * 0.85 else 0.62


def o_rack(dx: int, dy: int, gw: int, gh: int) -> float:
    """서버랙. 옆 레일 + 유닛(높이 4도트)이 층층이 — 통풍 슬릿·드라이브 칸·표시등."""
    if dx in (1, gw - 2):
        return 0.58                                   # 레일
    u = (dy - 1) // 4
    ly = (dy - 1) % 4
    if ly == 3:
        return 0.50                                   # 유닛 사이
    kind = int(rnd(u, 421) * 3)
    v = 0.86 + jit(0.03, u, 422)
    if ly == 0:
        v += 0.06
    if kind == 0:                                     # 통풍 슬릿
        if 3 <= dx <= gw - 9 and dx % 2 == 0 and ly in (1, 2):
            v = 0.60
    elif kind == 1:                                   # 드라이브 칸
        if 3 <= dx <= gw - 9 and (dx - 3) % 4 != 3 and ly in (1, 2) and dx % 4 != 2:
            v = 0.66
    if dx in (gw - 5, gw - 4, gw - 7) and ly == 1:
        if rnd(u, dx, 423) > 0.35:
            return 0.99                               # 표시등
    if dx == 3 and ly == 1:
        return 0.50                                   # 손잡이
    return v


def o_easel(dx: int, dy: int, gw: int, gh: int) -> float:
    """이젤(#405). 비스듬히 세운 화판(나무 테 + 밝은 캔버스 + 붓 자국) + 벌어진 다리 셋.
    책상으로 대신하면 미술실이 그냥 교실로 읽힌다 — 실루엣이 달라야 한다."""
    cx = gw / 2.0
    bw = max(8, (gw * 7) // 10)
    bx0, bx1 = int(cx - bw / 2.0), int(cx + bw / 2.0)
    bh = max(8, (gh * 11) // 20)
    if bx0 <= dx < bx1 and 1 <= dy <= bh:
        if dx in (bx0, bx1 - 1) or dy in (1, bh):
            return 0.62 if dx != bx0 and dy != 1 else 0.78   # 나무 테(왼쪽·위가 밝다)
        v = 0.97
        if dy == bh - 1 or dx == bx1 - 2:
            v = 0.84                                  # 화판 안쪽 그늘
        # 붓 자국 — 가로로 긴 토막 몇 개
        if rnd(dx // 4, dy // 3, 523) > 0.80 and 2 < dy < bh - 2:
            v = 0.62 + 0.2 * rnd(dx // 4, dy // 3, 524)
        return v
    if dy == bh + 1 and bx0 + 1 <= dx < bx1 - 1:
        return 0.50                                   # 화판 아래 받침대 그늘
    # 다리 셋 — 양옆 둘은 아래로 벌어지고 가운데 하나는 뒤쪽에서 곧게
    t = (dy - bh) / max(1.0, gh - 2 - bh)
    if dy > bh and dy < gh - 1:
        spread = cx * (0.35 + 0.55 * t) - 1
        for off in (-spread, spread):
            if abs(dx + 0.5 - cx - off) < 1.1:
                return 0.50 if dx + 0.5 - cx - off > 0 else 0.76
        if abs(dx + 0.5 - cx) < 1.0 and dy < gh - 5:
            return 0.58
    if dy >= gh - 2:
        for off in (-cx * 0.9 + 1, cx * 0.9 - 1):
            if abs(dx + 0.5 - cx - off) < 2.0:
                return 0.46                           # 발끝
    return BG


def o_bust(dx: int, dy: int, gw: int, gh: int) -> float:
    """석고상(#405). 받침 위에 어깨 + 둥근 머리. 왼쪽 위에서 빛을 받는 흰 석고.
    폭 20도트마다 하나씩 — 큰 정물대에는 여러 점이 선다."""
    n = max(1, gw // 20)
    c, lx, cw = _cells(dx, gw, n)
    ucx = c * gw / n + cw / 2.0
    ph = max(3, min(6, gh // 4))                      # 받침 높이
    if dy >= gh - 1 - ph:
        if abs(dx + 0.5 - ucx) > min(cw / 2.0 - 1, 9):
            return BG
        top = dy == gh - 1 - ph
        return 0.90 if top else 0.60 + 0.08 * (dy == gh - 2 - ph) * 0 - 0.02 * (dy - gh + ph)
    ground = gh - 1 - ph
    hr = min(cw * 0.30, ground * 0.30, 6.5)           # 머리 반지름
    hcy = ground * 0.40
    shy = hcy + hr * 1.0                              # 어깨 중심
    r_head = _r(dx, dy, ucx, hcy, hr, hr * 1.15)
    r_sh = _r(dx, dy, ucx, shy + hr * 0.9, min(cw * 0.36, hr * 2.0), hr * 1.05)
    if r_head < 1.0:
        lit = (ucx - dx) / (hr * 2) + (hcy - dy) / (hr * 2)
        v = 0.92 - 0.30 * r_head ** 2 + 0.16 * lit
        if hr >= 4:
            if abs(abs(dx + 0.5 - ucx) - hr * 0.42) < 0.8 and abs(dy + 0.5 - hcy - hr * 0.1) < 0.8:
                v -= 0.38                             # 눈 구멍
            if abs(dx + 0.5 - ucx) < 0.6 and abs(dy + 0.5 - hcy - hr * 0.5) < 1.0:
                v += 0.10                             # 코
        return v
    if r_head < 1.15:
        return 0.50                                   # 머리 윤곽
    if r_sh < 1.0 and dy > hcy + hr * 0.7:
        lit = (ucx - dx) / (hr * 3) + (hcy - dy) / (hr * 4)
        return 0.84 - 0.24 * r_sh ** 2 + 0.12 * lit
    if r_sh < 1.12 and dy > hcy + hr * 0.7:
        return 0.50
    return BG


def o_canvas(dx: int, dy: int, gw: int, gh: int) -> float:
    """세워 둔 캔버스 묶음(#405). 벽에 기댄 그림들 — 폭이 제각각(5~9도트), 위는 나무 틀,
    톤이 다르고 몇 장엔 그림(수평선·덩어리). 깊이가 깊으면 줄이 는다(줄 높이 12도트)."""
    rowh = 12 if gh > 14 else gh
    nr = max(1, gh // rowh)
    r, ly, rh = _cells(dy, gh, nr)
    # 이 줄에서 dx가 속한 캔버스를 찾는다
    x, k = 0, 0
    while True:
        w = 5 + int(rnd(r, k, 541) * 5)
        if x + w > gw - 3:
            w = gw - x                                # 마지막 캔버스가 남은 폭을 먹는다
        if dx < x + w:
            break
        x += w
        k += 1
    lx = dx - x
    if lx == 0 and k > 0:
        return 0.50                                   # 캔버스 사이 틈
    if ly == 0 and r > 0:
        return 0.55                                   # 줄 사이 그늘
    if ly <= 1:
        return 0.62 + 0.10 * (ly == 1)                # 위쪽 나무 틀
    if ly >= rh - 1 and rh > 4:
        return 0.54                                   # 바닥 그늘
    v = 0.92 + jit(0.08, r, k, 542)                   # 캔버스 천 — 장마다 다른 흰색
    if rh >= 8 and w >= 6:
        kind = int(rnd(r, k, 543) * 4)
        hy = 2 + int(rnd(r, k, 544) * (rh - 6))
        if kind == 0 and ly == hy + 2 and 1 <= lx < w - 1:
            v -= 0.34                                 # 수평선
        elif kind == 1 and ((lx - w / 2.0) ** 2 + (ly - rh / 2.0) ** 2) < (w / 3.0) ** 2:
            v -= 0.30                                 # 덩어리 그림
        elif kind == 2 and ly > rh // 2 and 1 <= lx < w - 1:
            v -= 0.18                                 # 아래 절반 칠
    if lx == 1:
        v += 0.05
    return v


# ── 운동장 오브젝트(#487) ────────────────────────────────────────
# 실내 집기 그림으로 대신하면 나무가 선반이 되고 골대가 사물함이 된다.

def o_tree(dx: int, dy: int, gw: int, gh: int) -> float:
    """화단 나무. 위에서 본 둥근 수관 — 7도트쯤 되는 잎 덩어리가 뭉쳤고, 덩어리마다
    왼쪽 위가 밝고 덩어리 사이 틈이 어둡다. 수관 전체는 왼쪽 위가 밝고 가장자리가 어둡다.

    폴리곤이 팔각형이라(#736) 원 밖은 팔각형 귀퉁이 작은 조각만 남는다 — 그 조각도
    가장자리 잎과 같은 톤으로 칠한다(바깥이 밝으면 잔디밭에 검은 원이 박힌 것 같다)."""
    cell = 7
    best = (9.0, 9.0, 0.0, 0.0)
    gx, gy = dx // cell, dy // cell
    cand = []
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            kx, ky = gx + ox, gy + oy
            px = (kx + 0.15 + 0.7 * rnd(kx, ky, 431)) * cell
            py = (ky + 0.15 + 0.7 * rnd(kx, ky, 432)) * cell
            cand.append((((dx + 0.5 - px) ** 2 + (dy + 0.5 - py) ** 2) ** 0.5, px, py, kx, ky))
    cand.sort()
    d1, px, py, kx, ky = cand[0]
    d2 = cand[1][0]
    cx0, cy0 = gw / 2.0, gh / 2.0
    r = _r(dx, dy, cx0, cy0, gw * 0.5, gh * 0.5)
    tone = 0.80 + jit(0.16, kx, ky, 433)              # 덩어리마다 다른 초록
    lit = ((px - dx) + (py - dy)) / 9.0               # 덩어리 안에서 왼쪽 위가 밝다
    v = tone + 0.16 * lit - 0.10 * (d1 / 4.5)
    if d2 - d1 < 1.1:
        v -= 0.20                                     # 덩어리 사이 틈
    v += 0.14 * ((cx0 - dx) / gw + (cy0 - dy) / gh)   # 수관 전체 빛
    v -= 0.30 * max(0.0, min(1.0, (r - 0.62) / 0.4))  # 가장자리 그늘
    return v


def o_goal(dx: int, dy: int, gw: int, gh: int) -> float:
    """축구 골대를 위에서 본 것. 흰 철제 틀(2도트 굵기, 왼쪽 위가 밝다) + 그물(3도트 마름모 코)
    + 네 귀퉁이 기둥 머리. 그물 사이로 뒤가 비친다."""
    e = min(dx, dy, gw - 1 - dx, gh - 1 - dy)
    if e <= 1:
        if (dx < 4 or dx >= gw - 4) and (dy < 4 or dy >= gh - 4):
            return 0.99 if (dx + dy) % 2 == 0 else 0.90   # 기둥 머리
        return 0.99 if (dx == e or dy == e) else 0.78
    if e == 2:
        return 0.46                                   # 틀 안쪽 그늘
    if (dx + dy) % 3 == 0 or (dx - dy) % 3 == 0:
        return 0.86 - (0.10 if dx > gw // 2 else 0.0) # 그물코
    return 0.50 + jit(0.04, dx, dy, 441)              # 그물 사이


def o_stand(dx: int, dy: int, gw: int, gh: int) -> float:
    """관람석. 콘크리트 단 — 단 높이 4도트: 윗면 2줄(밝음) + 앞면 2줄(어둠). 앞면에 받침 기둥,
    윗면에 널 이음매·볼트."""
    tier = 4
    ly = dy % tier
    if ly <= 1:
        v = 0.94 if ly == 0 else 0.88
        if dx % 12 == 5:
            v -= 0.14                                 # 널 이음매
        if dx % 12 == 6 and ly == 1:
            v -= 0.10
        if dx % 24 in (2, 3) and ly == 0:
            v -= 0.0
        return v + jit(0.03, dx, dy, 451)
    v = 0.58 + jit(0.03, dx // 3, dy, 452)            # 앞면
    if dx % 30 < 2:
        v = 0.40                                      # 받침 기둥
    if ly == 3:
        v -= 0.06
    return v


def o_podium(dx: int, dy: int, gw: int, gh: int) -> float:
    """조회대. 뒤: 난간(기둥 + 가로대) / 가운데: 콘크리트 단 상판(20도트 판 이음매) /
    앞: 가운데 계단 + 양옆 앞면(벽돌 줄눈)."""
    rail = 6
    front = max(8, gh // 5)
    if dy < rail:
        if dy == 1:
            return 0.98                               # 난간 윗대
        if dx % 8 in (0, 1):
            return 0.52                               # 난간 기둥
        if dy == 3:
            return 0.86                               # 가로대
        return 0.50 + jit(0.04, dx, dy, 461)          # 난간 뒤 그늘
    if dy >= gh - front:
        ly = dy - (gh - front)
        sx0, sx1 = int(gw * 0.34), int(gw * 0.66)
        if sx0 <= dx < sx1:                           # 계단
            st = ly // 3
            return (0.96 if ly % 3 == 0 else 0.90 if ly % 3 == 1 else 0.56) - 0.0 * st
        if dx in (sx0 - 1, sx1):
            return 0.50                               # 계단 옆 테두리
        v = 0.60 + jit(0.03, dx, dy, 462)             # 앞면
        if (dy % 4 == 0) or ((dx + (dy // 4) * 5) % 10 == 0):
            v -= 0.12                                 # 줄눈
        return v
    v = 0.88 + jit(0.03, dx, dy, 463) + 0.04 * ((gw - dx) / gw) * 0
    if dx % 20 == 0 or (dy - rail) % 20 == 0:
        v -= 0.16                                     # 판 이음매
    if rnd(dx, dy, 464) > 0.985:
        v -= 0.18                                     # 얼룩·균열 점
    if dy == rail:
        v = 0.64                                      # 난간 밑 그늘
    return v


def o_bench(dx: int, dy: int, gw: int, gh: int) -> float:
    """운동장 벤치(#736). 길이 방향 나무 살(폭 5도트 안팎, 결이 길다) + 살 사이 틈(아래 흙 그늘)
    + 양 끝 가까이 철제 받침(틈에 비친다)과 볼트."""
    n = max(1, (gh + 1) // 6)
    s, ly, sh = _cells(dy, gh, n)
    if ly == 0 and s > 0:
        return 0.34                                   # 살 사이 틈
    if dx in (7, 8, gw - 9, gw - 8) and (ly == 0 or ly == sh - 1):
        return 0.60                                   # 틈으로 보이는 받침
    v = 0.86 + jit(0.04, s, 471) + _streak(dx, dy, 472, length=14, chance=0.35, dim=0.08)
    if dx in (7, 8, gw - 9, gw - 8):
        v = 0.62 + (0.06 if dx in (7, gw - 9) else 0.0)  # 받침이 살 위로 비친다
        if ly == sh // 2 and dx in (7, gw - 9):
            v = 0.40                                  # 볼트
        return v
    if dx <= 1 or dx >= gw - 2:
        v -= 0.10                                     # 살 끝(마구리)
    if ly == 1 or (s == 0 and ly == 0):
        v += 0.08                                     # 살 윗모서리
    return v


# 자전거 줄(#736): (앞 줄, 끝 줄, 반폭 px) — 16분율. 폭이 줄마다 달라야 칼·십자가가
# 아니라 자전거로 읽힌다. `gen_floors._bike_shape`가 이 표로 윤곽을 낸다.
BIKE_ROWS = ((0, 2, 2.5), (2, 4, 11), (4, 8, 3), (8, 10, 5), (10, 12, 3), (12, 16, 2.5))


def o_bike(dx: int, dy: int, gw: int, gh: int) -> float:
    """세워 둔 자전거를 위에서 본 것(#736). 앞이 위. 폴리곤이 윤곽(`BIKE_ROWS`)이라 그 밖의
    칸은 안 보인다 — 밝게 둔다(그림 평균을 MEAN에 맞추므로 안 보이는 칸이 어두우면 타이어가
    회색으로 뜬다). 줄마다 부품: 앞바퀴(타이어 + 살) / 핸들(손잡이 + 쇠 + 스템) / 프레임 /
    안장 / 프레임 / 뒷바퀴."""
    cx = gw / 2.0
    off = abs(dx + 0.5 - cx)
    row = dy * 16.0 / gh
    hw = 0.0
    for r0, r1, w in BIKE_ROWS:
        if r0 <= row < r1:
            hw = w / DOT
            break
    if off > hw + 0.6:
        return 0.96                                   # 폴리곤 밖(안 보인다)
    left = dx + 0.5 < cx
    if row < 2 or row >= 12:                          # 바퀴
        if row < 0.35 or row >= 15.65:
            return 0.22                               # 타이어 끝
        if off < 0.5 and 2 * (dy % 3) < 4:
            return 0.80                               # 바퀴 살·림
        if off > hw - 0.7:
            return 0.36 if left else 0.26             # 타이어 옆
        return 0.50 + 0.1 * ((dy // 2) % 2)           # 림 위 타이어 홈
    if row < 4:                                       # 핸들
        if off > hw - 2.0:
            return 0.30                               # 손잡이 고무
        if dy % 2 == 0 and off < 1.0:
            return 0.60                               # 스템
        return 0.94 if not left else 0.99             # 핸들 바
    if row < 8 or (10 <= row < 12):                   # 프레임
        if off < 0.7:
            return 0.99 if left else 0.80             # 도장된 프레임 — 왼쪽이 밝다
        return 0.96 if left else 0.70
    # 안장
    if off < 1.0 and dy % 3 == 1 and row > 8.7:
        return 0.55
    return 0.62 if not left else 0.46 + 0.14 * (off < 1.4)


def o_pole(dx: int, dy: int, gw: int, gh: int) -> float:
    """가로등·게양대 기둥을 위에서 본 것(#736). 둥근 쇠기둥 머리: 바깥 받침 고리 + 안쪽
    기둥(왼쪽 위가 밝다) + 반사광. 폴리곤이 팔각형이라 원 밖 조각은 작다."""
    cx, cy = gw / 2.0, gh / 2.0
    r = _r(dx, dy, cx, cy, gw / 2.0, gh / 2.0)
    if r > 1.0:
        return 0.80                                   # 팔각형 귀퉁이 조각
    if r > 0.86:
        return 0.42                                   # 윤곽
    lit = (cx - dx) / gw + (cy - dy) / gh
    if r > 0.62:
        return 0.70 + 0.30 * lit                      # 받침 고리
    v = 0.84 + 0.50 * lit - 0.18 * r
    if _r(dx, dy, cx - gw * 0.14, cy - gh * 0.14, 1.2, 1.2) < 1.0:
        v += 0.30                                     # 반사광
    return v


def solid_obj(fn):
    """오브젝트 그림에 **높이**를 준다(#289, 도트 단위 #910).

    윤곽 1도트(어둡다) / 윗변 안쪽 하이라이트 1도트 / 왼쪽 안쪽 빛 / 오른쪽 안쪽과 아랫변
    안쪽 그늘 1도트 — 빛이 왼쪽 위에서 온다. 앞면(서랍·문)은 각 무늬 함수가 그린다.
    폴리곤을 안 늘리므로 노드는 하나도 안 는다. 그림자가 물건 **바깥**으로 못 나가므로
    드리운 그림자가 아니라 앞면과 접지 그늘이 된다.

    두께가 4도트 이하인 얇은 물건(칸막이)은 윤곽을 따로 두지 않고 긴 변만 어둡게 한다.
    """
    def wrapped(dx: int, dy: int, gw: int, gh: int) -> float:
        v = fn(dx, dy, gw, gh)
        thin = min(gw, gh) <= 4
        on_edge = dx == 0 or dy == 0 or dx == gw - 1 or dy == gh - 1
        if thin:
            if (gw >= gh and (dy == 0 or dy == gh - 1)) or (gw < gh and (dx == 0 or dx == gw - 1)):
                return v * 0.72
            return v
        if on_edge:
            return v * 0.50
        if dy == 1:
            v *= 1.14
        elif dx == 1:
            v *= 1.06
        if dx == gw - 2:
            v *= 0.88
        if dy == gh - 2:
            v *= 0.86
        return v
    wrapped.__name__ = fn.__name__
    wrapped.__doc__ = fn.__doc__
    return wrapped


OBJECTS = {
    "obj_desk": solid_obj(o_desk),
    "obj_chair": solid_obj(o_chair),
    "obj_locker": solid_obj(o_locker),
    "obj_shelf": solid_obj(o_shelf),
    "obj_sink": solid_obj(o_sink),
    "obj_screen": o_screen,
    "obj_panel": solid_obj(o_panel),
    "obj_cabinet": solid_obj(o_cabinet),
    "obj_bin": o_bin,            # 둥근 통 — 네모 윤곽을 두르면 상자가 된다
    "obj_bed": solid_obj(o_bed),
    "obj_plant": o_plant,
    "obj_rack": solid_obj(o_rack),
    "obj_toilet": o_toilet,
    # 미술실 전용(#405) — 책상·선반으로 대신하면 미술실이 그냥 교실이 된다.
    "obj_easel": o_easel,
    "obj_bust": o_bust,
    "obj_canvas": solid_obj(o_canvas),
    # 운동장 전용(#487)
    "obj_tree": o_tree,          # 팔각형 수관
    "obj_goal": o_goal,
    "obj_stand": solid_obj(o_stand),
    "obj_podium": solid_obj(o_podium),
    # 운동장 전용(#736) — 벤치가 선반, 자전거가 사물함 그림을 빌려 썼다.
    "obj_bench": solid_obj(o_bench),
    "obj_bike": o_bike,          # 위에서 본 얇은 물건이라 앞면·옆면이 없다
    "obj_pole": o_pole,          # 둥근 머리 — 네모 앞면을 얹으면 상자가 된다
}

# 자체 검사에 쓰는 대표 크기(px) — 지금 층 씬에서 실제로 쓰이는 크기 + 작은 것/긴 것.
# 파일은 안 쓴다(진짜 크기는 gen_floors가 정한다). 새 크기가 생겨 규약(평균 휘도·명암)을
# 못 지키면 gen_floors가 굽다가 멈춘다.
CHECK_SIZES = {
    "obj_desk": [(16, 16), (50, 50), (140, 38), (270, 70)],
    "obj_chair": [(22, 22), (24, 14), (32, 32)],
    "obj_sink": [(22, 26), (28, 24), (196, 64)],
    "obj_toilet": [(36, 38)],
    "obj_panel": [(6, 32), (8, 48), (44, 6), (110, 16), (264, 26), (8, 364)],
    "obj_cabinet": [(30, 38), (52, 42)],
    "obj_locker": [(28, 52), (48, 48)],
    "obj_shelf": [(42, 40), (60, 140), (90, 32), (90, 60)],
    "obj_bin": [(18, 20), (40, 40)],
    "obj_bed": [(104, 38)],
    "obj_plant": [(26, 26)],
    "obj_screen": [(24, 20), (40, 30)],
    "obj_rack": [(60, 70)],
    "obj_easel": [(54, 66)],
    "obj_bust": [(30, 34), (72, 60)],
    "obj_canvas": [(84, 12), (90, 60), (196, 56)],
    "obj_tree": [(96, 96)],
    "obj_bench": [(130, 34)],
    "obj_bike": [(30, 88)],
    "obj_goal": [(50, 260)],
    "obj_stand": [(400, 32)],
    "obj_podium": [(320, 100)],
    "obj_pole": [(22, 22)],
}


def bake_object(stem: str, w: int, h: int) -> bytes:
    """집기 그림 하나를 w x h px(짝수)로 구워 PNG 바이트로 준다. 규약 검사를 겸한다(#910)."""
    if w % DOT or h % DOT:
        raise SystemExit(f"{stem}: {w}x{h}는 DOT {DOT}로 나뉘지 않는다")
    px = bake(OBJECTS[stem], w, h)
    name = f"{stem}_{w}x{h}"
    _check_mean(name, px)
    _check_contrast(name, px)
    rgba = upscale(px, w, h)
    _check_dot_grid(name, rgba, w, h)
    return png_bytes(w, h, rgba)


def check_objects() -> None:
    """모든 집기 그림을 대표 크기로 구워 규약을 본다(파일은 안 쓴다)."""
    for stem in sorted(OBJECTS):
        if stem not in CHECK_SIZES:
            raise SystemExit(f"{stem}: CHECK_SIZES에 대표 크기가 없다")
        for w, h in CHECK_SIZES[stem]:
            bake_object(stem, w, h)




# ── 운동장 재질(#487) ────────────────────────────────────────────
# 실외 바닥은 실내 마루와 성격이 다르다 — 이어붙는 판이 아니라 흩어진 알갱이다.
# 그래서 널·장 같은 큰 단위가 없고 잔 잡음 위에 넓은 얼룩만 얹는다.

def p_dirt(dx: int, dy: int, gw: int, gh: int) -> float:
    """운동장 다져진 흙(마사토). 부드러운 얼룩 + 자갈 알 + 물 자국(#736).

    #487의 흙은 2px 알갱이가 ±2.5% 흔들릴 뿐이라 게임 배율에서 운동장
    대부분이 평평한 갈색 한 장이었다. 운동장은 어둠이 옅고 시야 마스크가
    거의 없어(25배) **실내보다 바닥이 훨씬 넓게 보이는** 구간이라, 흙에도
    칸(32px)보다 큰 결이 있어야 한다.

    **얼룩에 문턱을 걸지 않는다.** `blot`은 격자점 사이를 잇는 값이라 문턱으로
    자르면 격자점마다 십자 모양이 생기고, 그것이 타일(256px)마다 되풀이되어
    바닥에 같은 표식이 줄지어 찍힌다(실제로 그랬다 — 파인 자리를 그렇게 냈다).
    얼룩은 크기를 섞어 밝기로만 더하고, 날카로운 것은 점 단위 자갈뿐이다.
    """
    dx, dy = dx % gw, dy % gh
    patch = blot(dx, dy, gw, gh, 16, 185) * 0.6 + blot(dx, dy, gw, gh, 8, 186) * 0.4
    v = 0.84 + (patch - 0.5) * 0.30                  # 다져진/부슬한 자리
    v += jit(0.08, dx // 2, dy // 2, 181)            # 굵은 알갱이(4px)
    v += jit(0.05, dx, dy, 182)                      # 잔 알갱이
    # 자갈 — 부슬한 자리(밝은 쪽)에 더 많다. 한 알 위가 밝고 바로 아래가 그늘.
    odds = 0.990 - 0.030 * max(0.0, patch - 0.45)
    if rnd(dx, dy, 183) > odds:
        v += 0.20
    elif rnd(dx, (dy - 1) % gh, 183) > odds:
        v -= 0.14
    v += wear(dx, dy, gw, gh, 184, 0.14, 0.05)        # 물 지나간 자국
    return v


def p_track(dx: int, dy: int, gw: int, gh: int) -> float:
    """트랙 흙. 안쪽 흙보다 곱고 고르다(#736).

    레인 선은 여기서 내지 않는다 — 트랙이 사각형 한 장이라 무늬로 선을 내면
    좌우 다리에서도 선이 가로로 지났다. 게다가 무늬의 가장 밝은 도트는 평균의
    1/MEAN(1.28)배를 못 넘어서(`bake`) 석회 선이 흙빛 줄무늬에 그쳤다. 선은
    `gen_floors._yard_lanes()`가 석회색 띠로 깐다.
    """
    dx, dy = dx % gw, dy % gh
    v = 0.86 + jit(0.06, dx, dy, 191)                 # 고운 알갱이
    v += jit(0.05, dx // 2, dy // 2, 192)
    v += (blot(dx, dy, gw, gh, 16, 195) - 0.5) * 0.12  # 스파이크에 갈린 자리
    if rnd(dx, dy, 194) > 0.985:
        v -= 0.14                                     # 패인 발자국
    v += wear(dx, dy, gw, gh, 193, 0.16, 0.06)
    return v


def p_chalk(dx: int, dy: int, gw: int, gh: int) -> float:
    """트랙 석회 선(#736). 닳아서 군데군데 흙이 비친다.

    선 띠(폭 4px)에 월드 좌표로 깔리므로 선을 따라 얼룩이 지나간다 — 끊긴
    자리가 일정한 간격으로 반복되면 점선이 되므로 넓은 얼룩(`blot`)으로 낸다.
    """
    dx, dy = dx % gw, dy % gh
    v = 0.90 + jit(0.10, dx, dy, 211)                 # 가루가 고르지 않다
    b = blot(dx, dy, gw, gh, 16, 212)
    if b < 0.30:
        v -= 0.42                                     # 닳아 흙이 드러난 자리
    elif b < 0.42:
        v -= 0.20
    return v


def p_paving(dx: int, dy: int, gw: int, gh: int) -> float:
    """정문 밖 인도. 32px 보도블록 — 줄눈이 칸 경계와 정확히 맞는다."""
    dx, dy = dx % gw, dy % gh
    v = 0.90 + jit(0.08, dx // SUB, dy // SUB, 201)   # 장마다 톤
    v += jit(0.03, dx, dy, 202)
    if dx % SUB == 0 or dy % SUB == 0:
        v -= 0.22                                     # 줄눈 — 장 경계가 또렷해야
        if dx % SUB == 0 and dy % SUB == 0:
            v -= 0.06                                 # 모서리는 더 깊다
    v += wear(dx, dy, gw, gh, 203, 0.10, 0.05)
    return v


PATTERNS = {
    "floor_wood": (p_wood, FLOOR),
    "floor_board": (p_board, FLOOR),
    "floor_matte": (p_matte, FLOOR),
    "floor_cement": (p_cement, FLOOR),
    "floor_vinyl": (p_vinyl, FLOOR),
    "floor_panel": (p_panel, FLOOR),
    "wall_brick": (p_brick, SMALL),
    "prop_grain": (p_grain, SMALL),
    "prop_metal": (p_metal, SMALL),
    "prop_cloth": (p_cloth, SMALL),
    "prop_glass": (p_glass, SMALL),
    # 운동장(#487)
    "yard_dirt": (p_dirt, FLOOR),
    "yard_track": (p_track, FLOOR),
    "yard_paving": (p_paving, FLOOR),
    "yard_chalk": (p_chalk, FLOOR),  # 트랙 석회 선(#736)
}

# #242가 이미 격자를 그리는 면. 여기에는 선이 있는 무늬를 쓸 수 없다 —
# 타일 반복 주기(48px)와 #242의 간격(복도 널 64px, 화장실 줄눈 60px)이 어긋나
# 두 격자가 겹쳐 보인다. `_check_lineless`가 행·열 평균으로 검사한다.
# 화장실 줄눈은 아직 폴리곤(FM_)이 60px 간격으로 그리므로 타일에 선이 있으면
# 두 격자가 어긋나 겹친다. 복도는 #268에서 폴리곤 널을 걷어내고 무늬로
# 옮겼으므로 선이 있어도 된다.
# 선을 내면 안 되는 무늬. `floor_board`(#268)와 `floor_matte`(#277)는 이제
# 줄눈을 무늬로 내므로 여기서 빠졌다 — 남은 것은 없지만, 새 바닥 무늬를 더할
# 때 이 검사를 되살릴 수 있게 목록은 남긴다.
LINELESS: tuple[str, ...] = ()
LINE_TOL = 14       # 행·열 평균이 전체 평균에서 벗어날 수 있는 폭(8비트 계단)


# --------------------------------------------------------------------------- 굽기

def bake(fn, w: int, h: int | None = None) -> list[int]:
    """무늬 함수를 도트 격자 8비트 회색조로 굽는다. 평균 휘도를 MEAN에 맞춘다.

    `w`·`h`는 픽셀 크기다(재질은 정사각형, 집기는 #910부터 직사각형).

    평균만 곱셈으로 옮기므로(v * MEAN/mean) 무늬 함수에 적은 명암 *비율*이 살아남는다.
    그 결과 가장 밝은 도트가 1.0을 넘을 때만, 평균을 축으로 명암을 좁혀 1.0에 맞춘다.
    """
    h = w if h is None else h
    gw, gh = w // DOT, h // DOT
    vals = [max(0.0, min(1.0, fn(dx, dy, gw, gh)))
            for dy in range(gh) for dx in range(gw)]
    mp = sum(vals) / len(vals)
    if mp <= 0:
        raise SystemExit("무늬가 전부 검다")

    hi = max(vals)
    if hi * MEAN / mp > 1.0:
        # 평균을 MEAN으로 올리면 밝은 쪽이 흰색을 넘는다 → 명암을 그만큼 좁힌다.
        k = mp * (1.0 / MEAN - 1.0) / (hi - mp)
        vals = [mp + k * (v - mp) for v in vals]
    scale = MEAN / mp
    vals = [max(0.0, min(1.0, v * scale)) for v in vals]

    # 8비트로 내리면서 생긴 평균 오차를 정수 한 계단으로 메운다. 넓게 흩뿌려야
    # ±1/255가 얼룩으로 보이지 않는다(같은 자리에 몰면 옅은 무늬가 생긴다).
    px = [int(v * 255 + 0.5) for v in vals]
    delta = int(round(MEAN * 255 * len(px) - sum(px)))
    step = 1 if delta > 0 else -1
    i, guard = 0, 0
    while delta != 0 and guard < len(px) * 8:
        j = (i * 7919) % len(px)
        if 0 <= px[j] + step <= 255:
            px[j] += step
            delta -= step
        i += 1
        guard += 1
    if delta != 0:
        raise SystemExit("평균 보정 실패")
    return px


def upscale(px: list[int], w: int, h: int | None = None) -> bytes:
    """도트 격자를 DOT배로 늘려 실제 픽셀로 만든다(RGBA)."""
    h = w if h is None else h
    gw = w // DOT
    out = bytearray()
    for y in range(h):
        for x in range(w):
            v = px[(y // DOT) * gw + (x // DOT)]
            out += bytes((v, v, v, 255))
    return bytes(out)


def png_bytes(w: int, h: int, rgba: bytes) -> bytes:
    """8비트 RGBA PNG. 회색조(L8)로 쓰지 않는 이유는 백엔드에 따라 샘플링이 갈리기 때문."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)                                  # 필터 없음
        raw += rgba[y * w * 4:(y + 1) * w * 4]

    def chunk(tag: bytes, body: bytes) -> bytes:
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))

    out = b"\x89PNG\r\n\x1a\n"
    out += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    out += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    out += chunk(b"IEND", b"")
    return out


def write_png(path: pathlib.Path, size: int, rgba: bytes) -> None:
    path.write_bytes(png_bytes(size, size, rgba))


# --------------------------------------------------------------------------- 자체 검사

def _check_mean(name: str, px: list[int]) -> None:
    mean = sum(px) / len(px) / 255.0
    if abs(mean - MEAN) > MEAN_TOL:
        raise SystemExit(f"{name}: 평균 휘도 {mean:.4f} != {MEAN} (허용 {MEAN_TOL})")


def _check_contrast(name: str, px: list[int]) -> None:
    span = (max(px) - min(px)) / 255.0
    if span < MIN_CONTRAST:
        raise SystemExit(f"{name}: 명암차 {span:.3f} < {MIN_CONTRAST} — 무늬가 안 보인다")


def _check_dot_grid(name: str, rgba: bytes, w: int, h: int | None = None) -> None:
    """DOT x DOT 블록 안이 한 색인지. 무늬가 1px로 새면 zoom 1.25에서 들쭉날쭉해진다."""
    h = w if h is None else h
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 4
            j = ((y - y % DOT) * w + (x - x % DOT)) * 4
            if rgba[i] != rgba[j]:
                raise SystemExit(f"{name}: ({x},{y})가 DOT 격자를 벗어난다")


def _check_periodic(name: str, fn, g: int) -> None:
    """무늬가 격자 크기로 주기적인지 = 타일이 이어붙는지.

    무늬 함수가 첫 줄의 `dx % gw` 를 빠뜨리면(손으로 여러 장을 쓰다 보면 나온다)
    타일 경계에 없던 줄이 생긴다. 격자 밖 좌표로 불러 안쪽 값과 대조해 잡는다.
    """
    for dy in range(g):
        for dx in range(g):
            base = fn(dx, dy, g, g)
            for ox, oy in ((g, 0), (0, g), (-g, -g)):
                if fn(dx + ox, dy + oy, g, g) != base:
                    raise SystemExit(
                        f"{name}: ({dx},{dy})가 주기적이지 않다 — 좌표를 감싸지 않았다")


def _check_lineless(name: str, px: list[int], g: int) -> None:
    """행·열 평균이 고른지 = 반복해 깔았을 때 줄이 보이지 않는지.

    #242가 폴리곤으로 격자를 그리는 면(복도 마루·화장실 바닥)에 쓰는 무늬는
    선이 있어서는 안 된다. 한 줄이 통째로 어두우면 타일 주기(48px)마다 그 줄이
    반복되어, #242의 간격(64px·60px)과 어긋난 격자가 겹쳐 보인다.
    """
    overall = sum(px) / len(px)
    rows = [sum(px[y * g:(y + 1) * g]) / g for y in range(g)]
    cols = [sum(px[y * g + x] for y in range(g)) / g for x in range(g)]
    worst = max(abs(v - overall) for v in rows + cols)
    if worst > LINE_TOL:
        raise SystemExit(f"{name}: 행/열 평균이 전체에서 {worst:.1f} 벗어난다 "
                         f"(허용 {LINE_TOL}) — 반복하면 줄무늬가 보인다")


# --------------------------------------------------------------------------- 진입점

def build_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, (fn, size) in sorted(PATTERNS.items()):
        if size % DOT:
            raise SystemExit(f"{name}: 타일 {size}가 DOT {DOT}로 나뉘지 않는다")
        px = bake(fn, size)
        _check_mean(name, px)
        _check_contrast(name, px)
        _check_periodic(name, fn, size // DOT)
        if name in LINELESS:
            _check_lineless(name, px, size // DOT)
        rgba = upscale(px, size)
        _check_dot_grid(name, rgba, size)
        write_png(OUT_DIR / f"{name}.png", size, rgba)
        print(f"{name}.png  {size}x{size}  평균 {sum(px)/len(px)/255:.3f}  "
              f"명암 {min(px)}~{max(px)}")
    check_objects()
    print(f"재질 {len(PATTERNS)}장 -> {OUT_DIR.relative_to(ROOT)} "
          f"(집기 {len(OBJECTS)}종은 gen_floors.py가 크기별로 굽는다 — 자체 검사만 했다)")


if __name__ == "__main__":
    try:
        build_all()
    except SystemExit as exc:
        if exc.code:
            print(f"실패: {exc.code}", file=sys.stderr)
        raise
