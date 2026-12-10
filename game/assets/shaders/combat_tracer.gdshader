shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Fleet-wide ballistic & defensive-gunner tracer streak shader (Protected, ADR-0015).
// Single batched MultiMesh draw call for non-Spitfire aircraft, B-17G / bomber gunners,
// AI fighters, and remote multiplayer tracers.
// UV.x: 0 = luminous bullet head, 1 = trailing tail fade.
// UV.y: 0..1 across streak width (0.5 = centreline).
// INSTANCE_CUSTOM: r = per-round phase seed (0..1),
//                  g = projectile age (seconds),
//                  b = opacity multiplier (0..1).

uniform float night_boost = 1.0;

varying vec4 v_custom;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
}

void fragment() {
	float phase = v_custom.r;
	float age = v_custom.g;
	float op_mult = v_custom.b;

	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;

	// Taper width smoothly from bright incandescent bullet head to wispy tail.
	float half_w = mix(1.0, 0.20, along);
	float radial = smoothstep(half_w, 0.0, across);
	float core = smoothstep(half_w * 0.34, 0.0, across) * smoothstep(0.68, 0.0, along);

	float tail_fade = smoothstep(1.0, 0.04, along) * smoothstep(0.0, 0.015, along);
	float spark = 0.88 + 0.12 * sin(along * 26.0 + phase * 6.2831853 + age * 80.0);

	// Warm amber-gold outer halo tapering behind a white-hot incandescent core.
	vec3 halo_col = mix(vec3(1.85, 0.88, 0.14), vec3(1.52, 0.48, 0.06), along);
	vec3 core_col = vec3(2.55, 2.34, 1.58);

	float burnout = 1.0 - smoothstep(2.6, 3.8, age);
	float alpha = clamp(pow(radial, 0.72) * tail_fade * spark * burnout * op_mult, 0.0, 0.96);
	if (alpha <= 0.005) {
		discard;
	}
	vec3 col = mix(halo_col, core_col, core);
	ALBEDO = col * night_boost;
	ALPHA = alpha;
}
