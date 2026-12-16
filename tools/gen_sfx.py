#!/usr/bin/env python3
"""8비트 톤의 효과음을 합성해 assets/audio/*.wav로 쓴다 (#9).

외부 에셋을 받아오지 않는다 — 표준 라이브러리(wave/math/random)만으로 만든다.
라이선스 관리가 필요 없고, 톤이 마음에 안 들면 아래 SFX 표의 숫자를 고쳐
다시 돌리면 된다(gen_floors.py가 씬을 만드는 것과 같은 방식).

PR #173이 화면을 8비트 도트로 바꾸고 있어서 파형도 거기 맞췄다 —
사인파 대신 구형파·삼각파·의사 노이즈를 쓴다.

  python tools/gen_sfx.py            # 생성
  python tools/gen_sfx.py --check    # 생성하지 않고 기존 파일 점검만

결정론적이다. 노이즈는 고정 시드 LCG로 만들어 몇 번을 돌려도 같은 바이트가
나온다 — 재생성이 diff를 만들면 안 된다(random 모듈을 쓰지 않는 이유).

한국어 Windows에서는 UTF-8 강제가 필요하다: PYTHONUTF8=1 python ...
"""

from __future__ import annotations

import math
import pathlib
import struct
import sys
import wave

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets/audio"

RATE = 22050          # 레트로 감성 + 파일 크기. 8kHz는 너무 뭉개진다.
PEAK_CEILING = 0.89   # 클리핑 여유. 1.0까지 채우면 믹스에서 지직거린다.


# ── 파형 ─────────────────────────────────────────────────────────

class Noise:
    """고정 시드 선형합동 난수. random 모듈을 쓰면 파이썬 버전에 따라
    수열이 달라져 재생성이 diff를 만들 수 있다."""

    def __init__(self, seed: int = 20260812) -> None:
        self.state = seed & 0xFFFFFFFF

    def next(self) -> float:
        self.state = (1664525 * self.state + 1013904223) & 0xFFFFFFFF
        return self.state / 2147483647.5 - 1.0


def square(phase: float, duty: float = 0.5) -> float:
    return 1.0 if (phase % 1.0) < duty else -1.0


def triangle(phase: float) -> float:
    position = phase % 1.0
    return 4.0 * abs(position - 0.5) - 1.0


def saw(phase: float) -> float:
    return 2.0 * (phase % 1.0) - 1.0


# ── 엔벨로프 ─────────────────────────────────────────────────────

def envelope(index: int, total: int, attack: float, release: float,
             curve: float = 1.0) -> float:
    """attack/release는 전체 길이에 대한 비율. curve>1이면 더 빨리 꺼진다."""
    attack_samples = max(int(total * attack), 1)
    release_samples = max(int(total * release), 1)
    if index < attack_samples:
        return index / attack_samples
    remaining = total - index
    if remaining < release_samples:
        return (remaining / release_samples) ** curve
    return 1.0


# ── 개별 소리 ────────────────────────────────────────────────────

def tone(duration: float, start_hz: float, end_hz: float, wave_fn,
         attack: float = 0.02, release: float = 0.35, curve: float = 1.0,
         duty: float = 0.5) -> list[float]:
    """start_hz에서 end_hz로 미끄러지는 음. 8비트 효과음의 기본 재료다."""
    total = int(RATE * duration)
    out: list[float] = []
    phase = 0.0
    for i in range(total):
        ratio = i / max(total - 1, 1)
        hz = start_hz * (end_hz / start_hz) ** ratio     # 지수 보간 = 음정 감각
        phase += hz / RATE
        value = wave_fn(phase, duty) if wave_fn is square else wave_fn(phase)
        out.append(value * envelope(i, total, attack, release, curve))
    return out


def noise_burst(duration: float, noise: Noise, low_pass: float = 0.35,
                attack: float = 0.01, release: float = 0.8,
                curve: float = 1.6) -> list[float]:
    """저역 통과를 건 노이즈. 발소리·철퍽·덜컹의 재료."""
    total = int(RATE * duration)
    out: list[float] = []
    filtered = 0.0
    for i in range(total):
        filtered += (noise.next() - filtered) * low_pass
        out.append(filtered * envelope(i, total, attack, release, curve))
    return out


def silence(duration: float) -> list[float]:
    return [0.0] * int(RATE * duration)


def mix(*layers: list[float]) -> list[float]:
    """길이가 다른 층을 겹친다. 가장 긴 것에 맞춘다."""
    length = max((len(layer) for layer in layers), default=0)
    out = [0.0] * length
    for layer in layers:
        for i, value in enumerate(layer):
            out[i] += value
    return out


def chain(*parts: list[float]) -> list[float]:
    out: list[float] = []
    for part in parts:
        out.extend(part)
    return out


def gain(samples: list[float], amount: float) -> list[float]:
    return [value * amount for value in samples]


def dc_block(samples: list[float], pole: float = 0.995) -> list[float]:
    """평균을 0으로 되돌리는 1차 고역 통과.

    duty가 0.5가 아닌 구형파는 평균이 0이 아니다(duty 0.28이면 -0.44). 그대로
    두면 소리가 시작·끝나는 순간 스피커가 튀어 "툭" 소리가 난다. 자체 점검이
    keys·ui_click에서 이걸 잡아냈다.
    """
    out: list[float] = []
    previous_in = 0.0
    previous_out = 0.0
    for value in samples:
        previous_out = value - previous_in + pole * previous_out
        previous_in = value
        out.append(previous_out)
    return out


# ── 소리 정의 ────────────────────────────────────────────────────
#
# 톤을 바꾸고 싶으면 여기 숫자만 고치고 다시 돌린다.

# ── 필터·발소리 (#611) ───────────────────────────────────────────

def biquad(samples: list[float], kind: str, freq: float, q: float) -> list[float]:
    """2차 필터(RBJ 쿡북). 1차 저역 통과(noise_burst의 low_pass)로는 '어느 대역이
    울리는가'를 못 고른다 — 구두 뒤꿈치의 딱 소리와 바닥의 둔탁함은 대역이 다르다.

    kind: "low" / "high" / "band"(정점 이득 0dB).
    """
    w0 = math.tau * freq / RATE
    cos_w, alpha = math.cos(w0), math.sin(w0) / (2.0 * q)
    if kind == "low":
        b0, b1, b2 = (1 - cos_w) / 2, 1 - cos_w, (1 - cos_w) / 2
    elif kind == "high":
        b0, b1, b2 = (1 + cos_w) / 2, -(1 + cos_w), (1 + cos_w) / 2
    else:
        b0, b1, b2 = alpha, 0.0, -alpha
    a0, a1, a2 = 1 + alpha, -2 * cos_w, 1 - alpha
    b0, b1, b2, a1, a2 = b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0

    out: list[float] = []
    x1 = x2 = y1 = y2 = 0.0
    for x in samples:
        y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, x, y1, y
        out.append(y)
    return out


def hit(noise: Noise, seconds: float, attack: float, decay: float,
        kind: str, freq: float, q: float) -> list[float]:
    """필터 건 노이즈 한 번의 타격. 지수 감쇠라 꼬리가 자연스럽게 사라진다.

    **발진기(삼각파·구형파)를 쓰지 않는다.** 예전 발소리는 삼각파가 90→55Hz로
    떨어지는 성분이 있어서 음정이 들렸고 그게 "뽁"이었다(#611). 신발과 바닥은
    음정 없이 대역만 있다.
    """
    total = int(RATE * seconds)
    attack_samples = max(int(RATE * attack), 1)
    raw = []
    for i in range(total):
        env = min(1.0, i / attack_samples) * math.exp(-i / (RATE * decay))
        raw.append(noise.next() * env)
    return biquad(raw, kind, freq, q)


def offset(samples: list[float], seconds: float) -> list[float]:
    return chain(silence(seconds), samples)


def lower_pitch(samples: list[float], ratio: float) -> list[float]:
    """재생 속도를 `ratio`배로 늦춰 음높이를 내린다(테이프식 — 길이도 1/ratio배).

    입력이 이미 저역 통과된 발소리라 선형 보간으로 충분하다.
    """
    length = int(len(samples) / ratio)
    out: list[float] = []
    for i in range(length):
        position = i * ratio
        index = int(position)
        frac = position - index
        nxt = samples[index + 1] if index + 1 < len(samples) else 0.0
        out.append(samples[index] * (1.0 - frac) + nxt * frac)
    return out


def footstep(seed: int, heel: float, toe_delay: float, body_hz: float,
             toe_weight: float) -> list[float]:
    """수위 발소리 — 이설의 운동화 걸음(`sneaker_step`)을 `JANITOR_PITCH`로 내린 것.

    합성한 구두 세 갈래(좁은 대역 노이즈·공진기·넓은 대역 딱)가 전부 사용자에게
    "구리다/찢어진다"였고, 이설 발소리는 괜찮게 들렸다. 그래서 그 소리를 뼈대로
    음높이만 내린다(사용자: "주인공 발소리를 기반으로 피치를 살짝 낮춰봐").

    **이설과 같은 뼈대라 갈라 듣는 근거는 음높이·간격·크기뿐이다.** 수위 발소리는
    위치를 알려 주는 단서(#9)라 이설 것과 헷갈리면 안 된다 — 그래서 시드가 다르고
    (`61101~`), 음높이가 낮고, 걸음 간격이 느리고(0.52초 대 이설 0.5초 박자 위에
    ±6% 지터), 더 크다(`FOOTSTEP_PEAK` 0.62 대 0.55, 재생 -4dB 대 -15dB).
    """
    dry = sneaker_step(seed, heel, toe_delay, body_hz, toe_weight)
    out = lower_pitch(dry, JANITOR_PITCH)
    peak = max(abs(value) for value in out)
    return gain(out, FOOTSTEP_PEAK * heel / peak)


def hallway(dry: list[float], low_pass: float, amount: float = 1.0) -> list[float]:
    """빈 복도의 짧은 반사. 수위와 이설이 같은 복도를 걸으므로 같은 공간을 쓴다.

    간격을 고르게 두면 금속성 울림(콤 필터)이 되므로 서로소에 가깝게 흩는다.
    반사는 벽이 고역을 먹으므로 저역 통과를 건다.
    """
    reflections = [0.0] * (len(dry) + int(RATE * 0.22))
    for delay, level in ((0.023, 0.32), (0.041, 0.25), (0.067, 0.19),
                         (0.097, 0.14), (0.131, 0.09), (0.173, 0.05),
                         (0.211, 0.03)):
        start = int(RATE * delay)
        for i, value in enumerate(dry):
            reflections[start + i] += value * level * amount
    return biquad(reflections, "low", low_pass, 0.7)


def saturate(samples: list[float], amount: float) -> list[float]:
    """tanh 포화 — 파형 꼭대기를 눌러 소리를 찢어지게 만든다(#662).
    1.0에서 1.0이 나오도록 정규화한다."""
    norm = math.tanh(amount)
    return [math.tanh(value * amount) / norm for value in samples]


def gauss3(noise: Noise) -> float:
    """균등 난수 셋의 합 — 종 모양에 가까운 흔들림(#668). 지터·시머·음정 표류에 쓴다."""
    return (noise.next() + noise.next() + noise.next()) / 1.7


def breakpoint(points: list[tuple[float, float]], t: float) -> float:
    """[(시각, 값), ...]을 선형으로 잇는다 — 음정·포먼트·세기가 시간에 따라 움직인다."""
    if t <= points[0][0]:
        return points[0][1]
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return points[-1][1]


def glottal(duration: float, seed: int, f0_pts: list[tuple[float, float]],
            chaos_pts: list[tuple[float, float]], jitter: float, shimmer: float,
            open_q: float, breath_pts: list[tuple[float, float]]) -> list[float]:
    """성대 펄스열 + 주기 동기 숨(#668). 비명의 음원이다.

    한 주기씩 로젠버그 펄스(열림 70% / 닫힘 30%)를 찍고, 주기마다 길이(지터)·세기
    (시머)를 흔든다. 톱니파(#662의 첫 비명)는 주기가 완벽히 같아 카주처럼 들렸다.
    거기에 **로지스틱 맵(r=3.9)** 수열로 길이·세기를 혼돈으로 흔든다 — 실제 비명에서
    성대는 규칙적으로 떨지 않고 혼돈(deterministic chaos)으로 떤다.

    숨은 성대가 열린 동안 더 세게 샌다(주기 동기 기식음). 출력은 입술 방사(1차 미분)를
    거친 값이라 고역이 살아 있다.
    """
    noise = Noise(seed=seed)
    total = int(RATE * duration)
    voice = [0.0] * total
    breath = [0.0] * total
    n = 0
    x = 0.37
    drift = 0.0
    while n < total:
        t = n / RATE
        drift += gauss3(noise) * 0.006 - drift * 0.1
        f0 = breakpoint(f0_pts, t) * (1.0 + drift)
        chaos = breakpoint(chaos_pts, t)
        x = 3.9 * x * (1.0 - x)
        c = (x - 0.5) * 2.0
        period = (1.0 / f0) * (1.0 + jitter * gauss3(noise) + chaos * 0.45 * c)
        amp = max(0.05, 1.0 + shimmer * gauss3(noise) + chaos * 0.8 * c)
        length = max(int(period * RATE), 6)
        tp = max(int(length * open_q * 0.7), 1)
        tn = max(int(length * open_q * 0.3), 1)
        level = breakpoint(breath_pts, t)
        for k in range(length):
            if n + k >= total:
                break
            if k < tp:
                flow = 0.5 * (1.0 - math.cos(math.pi * k / tp))
            elif k < tp + tn:
                flow = math.cos(0.5 * math.pi * (k - tp) / tn)
            else:
                flow = 0.0
            voice[n + k] = flow * amp
            breath[n + k] = noise.next() * (0.3 + 0.7 * flow) * level
        n += length
    radiated = [0.0] * total
    prev = 0.0
    for i, v in enumerate(voice):
        radiated[i] = (v - prev) * 6.0
        prev = v
    breath = biquad(breath, "high", 700.0, 0.7)
    return [r + b for r, b in zip(radiated, breath)]


def _resonate(samples: list[float], points: list[tuple[float, float]], bw: float) -> list[float]:
    """Klatt 공명기 하나 — 중심 주파수가 시간에 따라 움직인다. DC 이득 1."""
    y1 = y2 = 0.0
    c = -math.exp(-2 * math.pi * bw / RATE)
    out = []
    for i, x in enumerate(samples):
        f = breakpoint(points, i / RATE)
        b = 2 * math.exp(-math.pi * bw / RATE) * math.cos(2 * math.pi * f / RATE)
        y = (1 - b - c) * x + b * y1 + c * y2
        y2, y1 = y1, y
        out.append(y)
    return out


def formant_cascade(samples: list[float], tracks, bandwidths) -> list[float]:
    """직렬 포먼트(F1~F5) — 성대음에 쓴다. 직렬이라 포먼트끼리의 세기 비가 저절로 맞는다."""
    out = samples
    for points, bw in zip(tracks, bandwidths):
        out = _resonate(out, points, bw)
    return out


def formant_parallel(samples: list[float], tracks, bandwidths, gains) -> list[float]:
    """병렬 포먼트 — 숨(넓은 대역 노이즈)을 모음 모양으로 깎는 데 쓴다."""
    return mix(*[gain(_resonate(samples, points, bw), g)
                 for points, bw, g in zip(tracks, bandwidths, gains)])


def peak_envelope(samples: list[float], attack: float, release_frac: float,
                  curve: float = 1.8) -> list[float]:
    """올림·내림 엔벨로프를 씌우고 피크를 1로 맞춘다 — 층을 섞기 전에 세기를 고르게."""
    total = len(samples)
    a = int(attack * RATE)
    r = int(total * release_frac)
    out = []
    for i, value in enumerate(samples):
        env = 1.0
        if i < a:
            env = (i / a) ** 0.6
        if total - i < r:
            env *= ((total - i) / r) ** curve
        out.append(value * env)
    peak = max(abs(v) for v in out) or 1.0
    return [v / peak for v in out]


def slam(seed: int) -> list[float]:
    """덮치는 쾅(#662) — 78→34Hz로 떨어지는 서브 사인 + 저역·고역 노이즈 타격."""
    noise = Noise(seed=seed)
    total = int(RATE * 0.55)
    sub: list[float] = []
    phase = 0.0
    for i in range(total):
        t = i / RATE
        phase += 78.0 * (34.0 / 78.0) ** min(t / 0.45, 1.0) / RATE
        sub.append(math.sin(math.tau * phase) * math.exp(-t / 0.18))
    return saturate(mix(
        sub,
        gain(hit(noise, 0.25, 0.001, 0.05, "low", 140.0, 0.8), 2.0),
        gain(hit(noise, 0.10, 0.0005, 0.02, "high", 2500.0, 0.7), 0.6),
    ), 2.0)


# 쉰 절규의 "아" 포먼트(#668) — 입이 더 벌어지며 F1·F2가 오르고 끝에서 다문다.
SCREAM_SECONDS = 1.15
SCREAM_FORMANTS = (
    [(0.0, 780), (0.3, 900), (1.15, 760)],
    [(0.0, 1250), (0.3, 1350), (1.15, 1200)],
    [(0.0, 2550), (1.15, 2600)],
    [(0.0, 3400), (1.15, 3400)],
    [(0.0, 4200), (1.15, 4200)],
)


def hoarse_scream(seed: int, voiced_gain: float, air_gain: float, breath: float,
                  chaos_scale: float, jitter: float, voiced_bw, presence: float,
                  f0_pts) -> list[float]:
    """쉰 절규(#668) — 성대음(직렬 포먼트) + 숨(병렬 포먼트 노이즈) + 존재감 부스트 + 복도.

    처음 고른 S2는 숨이 성대음보다 커서 음정이 묻혔다(주기성 0.38). "더 분명하게"
    (사용자)에 따라 성대음 1.0 / 숨 0.35, 혼돈 절반, 포먼트 대역폭을 좁혀 모음을
    또렷하게 하고 3kHz를 올려 비명을 앞으로 뺐다(주기성 0.70~0.82).
    """
    v = glottal(SCREAM_SECONDS, seed,
                f0_pts=list(f0_pts),
                chaos_pts=[(0.0, 0.3 * chaos_scale), (0.2, 0.2 * chaos_scale),
                           (1.15, 0.35 * chaos_scale)],
                jitter=jitter, shimmer=0.2 * chaos_scale + 0.05, open_q=0.5,
                breath_pts=[(0.0, 1.6 * breath), (1.15, 2.0 * breath)])
    voiced = formant_cascade(v, SCREAM_FORMANTS, voiced_bw)
    air_noise = Noise(seed=seed + 1)
    air = [air_noise.next() for _ in range(int(RATE * SCREAM_SECONDS))]
    air = formant_parallel(air, SCREAM_FORMANTS, (200, 260, 320, 400, 500),
                           (1.0, 0.8, 0.6, 0.4, 0.3))
    s = mix(gain(peak_envelope(voiced, 0.02, 0.35), voiced_gain),
            gain(peak_envelope(air, 0.01, 0.4), air_gain))
    if presence > 0:
        s = mix(s, gain(biquad(s, "band", 3000.0, 1.0), presence))
    s = saturate(peak_envelope(s, 0.012, 0.3), 1.8)
    return mix(s, hallway(s, 3800.0, 0.8))


def jumpscare() -> list[float]:
    """점프스케어(#662, #668) — 쾅 + 쉰 남자 절규.

    거쳐 온 것(전부 사용자 청음):
      1. 8비트 톱니파 불협화음 — "더 무섭게": 기계음이라 사람이 덮치는 느낌이 없었다.
      2. 톱니파 + 병렬 포먼트 남자 비명 두 겹(#662) — "더 현실적으로".
      3. 성대 펄스 + 지터·시머 + 직렬 포먼트(깨끗한 / 갈라지는 / 높은) — "구리다".
         500Hz에서 배음이 듬성듬성해 포먼트가 카주처럼 찍혔고 주기가 너무 고왔다.
      4. 포효(낮은 고함) / **쉰 절규**(숨이 주) / 혼돈 비명 — 쉰 절규가 골라졌다.
      5. 쉰 절규를 또렷하게 한 셋 중 **음정을 510Hz까지 치켜올린 것**(T3).

    고정 시드라 다른 소리를 더하거나 빼도 이 소리가 바뀌지 않는다.
    """
    return mix(
        gain(slam(70101), 0.8),
        hoarse_scream(69201, 1.0, 0.35, 0.4, 0.5, 0.025, (90, 110, 170, 260, 340), 0.7,
                      f0_pts=((0.0, 300), (0.06, 480), (0.15, 510), (0.65, 500), (1.15, 360))),
    )


def sneaker_step(seed: int, heel: float, toe_delay: float, body_hz: float,
                 toe_weight: float) -> list[float]:
    """이설의 운동화 한 걸음(#621). 수위(footstep)와 **귀로 갈려야** 한다.

    수위 발소리는 위치를 알려 주는 단서라(#9) 주인공 발소리가 그것을 덮거나
    닮으면 안 된다. 그래서 축마다 반대로 간다:

    - 굽 딸깍이 거의 없다 — 고무 밑창. 아주 작은 밑창 가장자리 소리만 남긴다.
    - 몸통이 높다(300~380Hz, 수위 160Hz). 몸무게(저역)는 짧고 작다.
    - 뒤꿈치 → 앞꿈치가 짧다(42~54ms, 수위 94~110ms). 가볍고 빠른 걸음.
    - 같은 복도라 반사는 같은 공간(hallway)이되 조금 약하고 덜 어둡게.

    음정 있는 발진기는 쓰지 않는다(#611 — "뽁"의 원인).
    """
    noise = Noise(seed=seed)
    dry = mix(
        # 밑창 가장자리가 바닥에 닿는 아주 작은 소리.
        gain(hit(noise, 0.03, 0.0015, 0.004, "band", 1900.0, 1.0), 0.10 * heel),
        # 뒤꿈치: 고무가 받는 둔탁함 — 이 소리의 몸통.
        gain(hit(noise, 0.09, 0.002, 0.018, "band", body_hz, 1.0), 1.00 * heel),
        # 몸무게 — 수위보다 훨씬 짧고 작다.
        gain(hit(noise, 0.08, 0.004, 0.020, "low", 150.0, 0.7), 0.45 * heel),
        # 앞꿈치: 밑창이 내려앉으며 살짝 눌리는 소리.
        offset(gain(hit(noise, 0.07, 0.004, 0.016, "band", body_hz * 1.3, 1.0),
                    0.55 * toe_weight), toe_delay),
        offset(gain(hit(noise, 0.05, 0.003, 0.012, "band", 950.0, 1.0),
                    0.16 * toe_weight), toe_delay),
        # 밑창이 바닥을 스치는 소리 — 아주 작게.
        gain(hit(noise, toe_delay + 0.04, 0.02, 0.025, "high", 3000.0, 0.7), 0.03),
    )
    out = mix(dry, hallway(dry, 1800.0, 0.7))
    peak = max(abs(value) for value in out)
    return gain(out, PLAYER_STEP_PEAK * heel / peak)


# 수위(0.62)보다 낮다. 크기의 최종 조정은 sound_manager의 VOLUMES에서 한다 —
# 여기서는 변형끼리 고르게만 맞춘다.
PLAYER_STEP_PEAK = 0.55

# 이설 발소리 변형(#621). 왼발(1·3)·오른발(2·4) 차이는 수위보다 더 작게 —
# 가벼운 걸음은 좌우가 거의 같다.
PLAYER_STEPS = {
    "player_step":   dict(seed=62101, heel=1.00, toe_delay=0.050, body_hz=340.0, toe_weight=1.00),
    "player_step_2": dict(seed=62102, heel=0.94, toe_delay=0.044, body_hz=380.0, toe_weight=0.92),
    "player_step_3": dict(seed=62103, heel=1.00, toe_delay=0.054, body_hz=310.0, toe_weight=0.96),
    "player_step_4": dict(seed=62104, heel=0.95, toe_delay=0.047, body_hz=360.0, toe_weight=0.90),
}


FOOTSTEP_PEAK = 0.62

# 발소리 변형(#611). 같은 파일을 0.52초마다 되풀이하면 메트로놈이다 —
# 왼발(1·3)은 무겁고 앞꿈치가 늦게, 오른발(2·4)은 조금 가볍게 둔다. 차이는
# 작게 — 크게 벌리면 절뚝이는 걸음이 된다.
# 재생 쪽(sound_manager.VARIANTS)이 번갈아 고르고 음높이도 흔든다.
# 이설 발소리를 이 비율로 늦춰 재생한다(0.80 = 약 -3.9반음). 1이면 이설과 같다.
JANITOR_PITCH = 0.80

JANITOR_STEPS = {
    "janitor_step":   dict(seed=61101, heel=1.00, toe_delay=0.052, body_hz=340.0, toe_weight=1.00),
    "janitor_step_2": dict(seed=61102, heel=0.93, toe_delay=0.046, body_hz=380.0, toe_weight=0.92),
    "janitor_step_3": dict(seed=61103, heel=1.00, toe_delay=0.056, body_hz=310.0, toe_weight=0.96),
    "janitor_step_4": dict(seed=61104, heel=0.91, toe_delay=0.049, body_hz=360.0, toe_weight=0.90),
}


def heartbeat() -> list[float]:
    """쿵-쿵 한 번. 사인파 저음(첫 박 58Hz, 둘째 박 50Hz)에 빠른 감쇠, 음높이를 살짝
    떨어뜨려 '눌리는' 느낌을 준다. 노이즈 없음 — 결정론적이고 다른 소리와 무관하다."""
    def thump(seconds: float, hz0: float, hz1: float, amp: float) -> list[float]:
        n = int(RATE * seconds)
        out, phase = [], 0.0
        for i in range(n):
            t = i / n
            hz = hz0 + (hz1 - hz0) * t
            phase += hz / RATE
            env = min(1.0, i / (RATE * 0.006)) * (1.0 - t) ** 3.2
            out.append(math.sin(phase * math.tau) * env * amp)
        return out
    return mix(thump(0.22, 62.0, 44.0, 0.95),
               chain(silence(0.17), thump(0.20, 54.0, 40.0, 0.62)))


def build_all() -> dict[str, list[float]]:
    noise = Noise()
    sounds: dict[str, list[float]] = {}

    # 수위 발소리 — 구두 한 걸음(뒤꿈치 → 앞꿈치 + 복도 반사), 변형 넷(#611).
    # 각자 고정 시드를 쓴다 — 공용 noise를 쓰면 다른 소리를 하나 더할 때마다
    # 발소리가 바뀐다.
    for name, params in JANITOR_STEPS.items():
        sounds[name] = footstep(**params)
    # 예전 발소리가 공용 noise에서 꺼내 쓰던 만큼(0.16초) 넘긴다. 안 넘기면
    # 뒤에 오는 문·은신·잉크·스팅어가 전부 다른 노이즈를 받아 바이트가 바뀐다.
    noise_burst(0.16, noise)
    # 이설 발소리(#621)도 각자 고정 시드 — 공용 noise를 건드리지 않는다.
    for name, params in PLAYER_STEPS.items():
        sounds[name] = sneaker_step(**params)

    # 열쇠꾸러미 — 짧은 고음 클릭 여러 개를 어긋나게 겹친다.
    keys_layers = []
    for offset, hz in ((0.00, 2600), (0.045, 3300), (0.085, 2100), (0.13, 2950)):
        keys_layers.append(chain(
            silence(offset),
            gain(tone(0.05, hz, hz * 0.82, square, attack=0.005,
                      release=0.9, curve=2.2, duty=0.28), 0.3),
        ))
    sounds["keys"] = mix(*keys_layers)

    # 문 열림 — 삐걱(느린 상승) + 걸쇠 딸깍
    sounds["door_open"] = mix(
        gain(tone(0.42, 210, 320, saw, attack=0.25, release=0.5), 0.16),
        gain(noise_burst(0.42, noise, low_pass=0.08, release=0.6), 0.3),
        chain(silence(0.34), gain(noise_burst(0.07, noise, low_pass=0.5), 0.45)),
    )

    # 잠긴 문 — 덜컹, 안 열림
    sounds["door_locked"] = mix(
        gain(noise_burst(0.18, noise, low_pass=0.22, release=0.9, curve=2.0), 0.75),
        gain(tone(0.12, 150, 96, square, release=0.8, duty=0.35), 0.3),
    )

    # 조사(E) — 짧고 건조한 블립
    sounds["investigate"] = gain(
        tone(0.09, 880, 1180, square, attack=0.02, release=0.6, duty=0.5), 0.34)

    # 아이템 획득 — 상승 아르페지오 3음
    sounds["pickup"] = chain(
        gain(tone(0.07, 660, 660, square, release=0.5, duty=0.5), 0.32),
        gain(tone(0.07, 880, 880, square, release=0.5, duty=0.5), 0.32),
        gain(tone(0.16, 1320, 1320, square, release=0.75, duty=0.5), 0.34),
    )

    # 은신 진입/퇴장 — 사물함 문 여닫힘(방향만 반대)
    sounds["hide_in"] = mix(
        gain(noise_burst(0.22, noise, low_pass=0.12, release=0.75), 0.5),
        gain(tone(0.20, 300, 150, triangle, release=0.7), 0.22),
    )
    sounds["hide_out"] = mix(
        gain(noise_burst(0.22, noise, low_pass=0.12, release=0.75), 0.5),
        gain(tone(0.20, 150, 300, triangle, release=0.7), 0.22),
    )

    # 계단 층 전환 — 내려가는 느낌의 하강 4음
    sounds["stairs"] = chain(
        gain(tone(0.08, 520, 520, triangle, release=0.5), 0.26),
        gain(tone(0.08, 440, 440, triangle, release=0.5), 0.26),
        gain(tone(0.08, 350, 350, triangle, release=0.5), 0.26),
        gain(tone(0.22, 262, 262, triangle, release=0.8), 0.28),
    )

    # 잉크통 던지기 — 공기 가르는 소리(고역 노이즈 하강)
    sounds["ink_throw"] = mix(
        gain(noise_burst(0.20, noise, low_pass=0.7, attack=0.15, release=0.6), 0.34),
        gain(tone(0.20, 700, 240, saw, attack=0.1, release=0.7), 0.12),
    )
    # 터짐 — 철퍽
    sounds["ink_splash"] = mix(
        gain(noise_burst(0.34, noise, low_pass=0.2, release=0.85, curve=1.8), 0.8),
        gain(tone(0.14, 260, 70, triangle, release=0.8), 0.3),
    )

    # 발각 스팅어 — 불협 2음이 위로 치솟는다
    sounds["spotted"] = mix(
        gain(tone(0.55, 300, 900, square, attack=0.01, release=0.45, duty=0.5), 0.3),
        gain(tone(0.55, 318, 954, square, attack=0.01, release=0.45, duty=0.5), 0.24),
    )

    # 체포 스팅어 — 무겁게 내려앉는다
    sounds["caught"] = mix(
        gain(tone(0.95, 420, 62, square, attack=0.01, release=0.55, duty=0.5), 0.32),
        gain(tone(0.95, 210, 31, triangle, attack=0.01, release=0.55), 0.26),
        gain(noise_burst(0.5, noise, low_pass=0.1, release=0.9), 0.22),
    )

    # 탈출 — 문 열림 + 해방되는 상승 화음
    sounds["escape"] = mix(
        gain(tone(0.9, 392, 784, triangle, attack=0.05, release=0.5), 0.26),
        chain(silence(0.12), gain(tone(0.78, 523, 1046, triangle,
                                       attack=0.05, release=0.5), 0.2)),
        gain(noise_burst(0.3, noise, low_pass=0.09, release=0.7), 0.2),
    )

    # UI 클릭
    sounds["ui_click"] = gain(
        tone(0.06, 1050, 700, square, attack=0.01, release=0.7, duty=0.3), 0.3)

    # 점프스케어(#662) — 고정 시드라 공용 noise를 건드리지 않는다.
    sounds["jumpscare"] = jumpscare()

    # 심장 박동 — 낮은 두 박(쿵-쿵). 노이즈를 안 쓰므로 공용 noise를 건드리지 않는다.
    # `fear_fx.gd`가 수위와의 거리로 간격·음량을 바꿔 한 번씩 울린다.
    sounds["heartbeat"] = heartbeat()

    return sounds


# ── 쓰기·점검 ────────────────────────────────────────────────────

def normalize(samples: list[float]) -> tuple[list[float], float]:
    """피크가 천장을 넘으면만 줄인다. 소리마다 의도한 크기 차이를 지우지 않으려고
    항상 최대로 올리지는 않는다."""
    peak = max((abs(value) for value in samples), default=0.0)
    if peak > PEAK_CEILING:
        scale = PEAK_CEILING / peak
        return [value * scale for value in samples], peak
    return samples, peak


def write_wav(path: pathlib.Path, samples: list[float]) -> None:
    frames = b"".join(
        struct.pack("<h", max(-32768, min(32767, int(value * 32767))))
        for value in samples)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(frames)


def check(name: str, samples: list[float], peak: float) -> list[str]:
    problems = []
    if not samples:
        problems.append(f"{name}: 비어 있다")
        return problems
    if len(samples) < RATE * 0.03:
        problems.append(f"{name}: 너무 짧다 ({len(samples) / RATE * 1000:.0f}ms)")
    if len(samples) > RATE * 3.0:
        problems.append(f"{name}: 너무 길다 ({len(samples) / RATE:.2f}s) — 효과음 범위를 넘는다")
    final_peak = max(abs(value) for value in samples)
    if final_peak > 0.999:
        problems.append(f"{name}: 클리핑 (피크 {final_peak:.3f})")
    if final_peak < 0.02:
        problems.append(f"{name}: 사실상 무음 (피크 {final_peak:.3f})")
    offset = sum(samples) / len(samples)
    if abs(offset) > 0.05:
        problems.append(f"{name}: DC 오프셋 {offset:+.3f} — 재생 시 툭 소리가 난다")
    return problems


def main() -> int:
    check_only = "--check" in sys.argv
    if not check_only:
        OUT_DIR.mkdir(parents=True, exist_ok=True)

    sounds = build_all()
    problems: list[str] = []
    total_bytes = 0
    for name, raw in sorted(sounds.items()):
        samples, raw_peak = normalize(dc_block(raw))
        problems.extend(check(name, samples, raw_peak))

        path = OUT_DIR / f"{name}.wav"
        if not check_only:
            write_wav(path, samples)
        size = path.stat().st_size if path.exists() else 0
        total_bytes += size
        print(f"  {name:16s} {len(samples) / RATE:5.2f}s  "
              f"피크 {max(abs(v) for v in samples):.2f}  {size / 1024:6.1f}KB"
              + ("  (천장 초과분 감쇠)" if raw_peak > PEAK_CEILING else ""))

    print(f"효과음 {len(sounds)}개, 합계 {total_bytes / 1024:.0f}KB")

    if problems:
        print(f"\n문제 {len(problems)}건:")
        for message in problems:
            print(f"  - {message}")
        return 1

    print("문제 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
