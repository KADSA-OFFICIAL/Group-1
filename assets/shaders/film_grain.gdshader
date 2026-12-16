shader_type canvas_item;
// 필름 그레인. 화면이 도트 그림이라 화면 화소마다 흔들면 매끈한 잡음으로 겉돈다 —
// `cell`(화면 px) 칸 단위로 끊고, 초당 `fps`번만 바꾼다(종이에 찍힌 입자처럼).
uniform float amount : hint_range(0.0, 0.5) = 0.16;
uniform float cell = 4.0;
uniform float fps = 12.0;

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

void fragment() {
	vec2 c = floor(FRAGCOORD.xy / cell);
	float n = hash(c + floor(TIME * fps) * 17.31);
	// **어두운 입자만** 찍는다. 밝은 입자를 섞으면 완전한 검정(#307)이 회색으로 들려
	// 손전등 밖이 보이기 시작한다 — 검정 위에 검정은 아무 일도 안 한다.
	COLOR = vec4(0.0, 0.0, 0.0, amount * n);
}
