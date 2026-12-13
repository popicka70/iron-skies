shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

// Translucent daylight/twilight pyrotechnic smoke ribbon behind burning tracers (Protected, ADR-0015).
// UV.x: 0 = head, 1 = dispersed tail; UV.y: 0..1 across ribbon width.

varying vec4 v_custom;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
}

void fragment() {
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float edge = smoothstep(1.0, 0.15, across);
	float tail_dissolve = smoothstep(1.0, 0.08, along) * smoothstep(0.0, 0.06, along);
	float puff = 0.80 + 0.20 * sin(along * 18.0 + v_custom.b * 6.2831853);
	float alpha = clamp(edge * tail_dissolve * puff * v_custom.a, 0.0, 0.35);
	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = vec3(0.76, 0.75, 0.72);
	ALPHA = alpha;
}
