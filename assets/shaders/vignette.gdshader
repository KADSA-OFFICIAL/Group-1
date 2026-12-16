shader_type canvas_item;
// 화면 가장자리를 어둡게 한다(공포 연출). `fear_fx.gd`가 `strength`를 수위 거리로 올린다.
// 가운데는 늘 투명하다 — 손전등 안(시야 마스크 195px)을 가리지 않게 반지름을 크게 잡는다.
uniform float strength : hint_range(0.0, 1.0) = 0.35;
uniform float inner : hint_range(0.0, 1.0) = 0.42;
uniform float outer : hint_range(0.0, 1.5) = 0.95;

void fragment() {
	vec2 p = (SCREEN_UV - 0.5) * vec2(SCREEN_PIXEL_SIZE.y / SCREEN_PIXEL_SIZE.x, 1.0);
	float d = length(p) * 1.25;
	float v = smoothstep(inner, outer, d) * strength;
	COLOR = vec4(0.0, 0.0, 0.0, v);
}
