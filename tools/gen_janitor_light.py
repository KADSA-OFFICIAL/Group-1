#!/usr/bin/env python3
"""수위 손전등 빛 텍스처 — `assets/sprites/janitor_light.png`.

`PointLight2D`는 텍스처 가운데를 광원 자리로 쓴다. 이 그림은 가운데에서 **오른쪽(+x)**
으로 퍼지는 부채꼴이고, `janitor.gd`가 바라보는 쪽으로 돌린다.

왜 빛을 먼저 보여 주는가: 화면은 완전한 검정(`CanvasModulate`, #307)이고 시야
마스크는 389px에서 닫힌다. 수위는 그 밖에서 소리로만 존재했는데, 소리는 위아래를
구분하지 못한다(#327). 손전등 빛이 벽 모서리를 먼저 훑으면 **어디서 오는지**가
보이고, 그 자체로 공포 연출이 된다.

표준 라이브러리만 쓰고 결정론적이다(다시 돌려도 diff가 없다). `--check`는 파일이
이 스크립트가 만드는 것과 같은지만 본다.
"""
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gen_key_sprite import write_png  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "sprites" / "janitor_light.png"
# 시야 마스크 위에 그리는 빛줄기(`Beam`)용 — 좁다. 넓으면 복도(180px) 벽 너머 어둠으로
# 번지고, 가장자리 광선으로 자르면 토막이 된다.
BEAM_OUT = ROOT / "assets" / "sprites" / "janitor_beam.png"

SIZE = 256              # 텍스처 한 변. 가운데가 광원.
HALF_ANGLE = math.radians(26)   # 부채꼴 반각
EDGE = math.radians(9)          # 부채꼴 가장자리가 흐려지는 폭
NEAR = 14               # 광원 바로 앞은 비운다 — 수위 몸을 비추면 위치가 그대로 드러난다
FAR = SIZE / 2 - 2      # 빛이 닿는 끝(텍스처 반지름)


def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def bake(half_angle: float = HALF_ANGLE, edge: float = EDGE) -> bytes:
    c = SIZE / 2
    px = bytearray(SIZE * SIZE * 4)
    for y in range(SIZE):
        for x in range(SIZE):
            dx, dy = x + 0.5 - c, y + 0.5 - c
            r = math.hypot(dx, dy)
            a = 0.0
            if NEAR < r < FAR and dx > 0:
                ang = abs(math.atan2(dy, dx))
                cone = 1.0 - smooth((ang - (half_angle - edge)) / edge)
                near = smooth((r - NEAR) / 24.0)
                far = (1.0 - r / FAR) ** 1.4
                a = cone * near * far
            v = int(round(255 * a))
            i = (y * SIZE + x) * 4
            px[i:i + 4] = bytes((255, 255, 255, v))
    return bytes(px)


JOBS = ((OUT, HALF_ANGLE, EDGE), (BEAM_OUT, math.radians(11), math.radians(5)))


def main() -> int:
    bad = 0
    for out, half, edge in JOBS:
        data = bake(half, edge)
        if "--check" in sys.argv:
            tmp = out.with_suffix(".check.png")
            write_png(tmp, SIZE, SIZE, data)
            same = tmp.read_bytes() == out.read_bytes() if out.exists() else False
            tmp.unlink()
            print("[통과]" if same else "[다름]", out.name)
            bad += 0 if same else 1
        else:
            write_png(out, SIZE, SIZE, data)
            print("OK", out.relative_to(ROOT))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
