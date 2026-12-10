shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spitfire LF Mk IX 1944 RAF tracer streak shader (Protected, ADR-0015).
// Single batched MultiMesh draw call for Spitfire ballistic rounds (render-only).
// UV.x: 0 = luminous bullet head, 1 = trailing tail fade.
// UV.y: 0..1 across streak width (0.5 = centreline).
// INSTANCE_CUSTOM: r = kind (0 = 20mm Hispano warm yellow-white, 1 = Browning crimson-orange),
//                  g = projectile age (seconds),
//                  b = optional per-round phase offset (0..1),
//                  a = opacity multiplier (0..1, 1.0 for active ballistic rounds).

uniform float night_boost = 1.0;

varying vec4 v_custom;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
}

void fragment() {
	float is_mg = v_custom.r;
	float age = v_custom.g;
	float phase = v_custom.b;
	float op_mult = v_custom.a;

	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;

	// Taper width smoothly from bright head to wispy incandescent tail.
	float half_w = mix(1.0, 0.22, along);
	float radial = smoothstep(half_w, 0.0, across);
	float core = smoothstep(half_w * 0.45, 0.0, across) * smoothstep(0.75, 0.0, along);

	float tail_fade = smoothstep(1.0, 0.03, along) * smoothstep(0.0, 0.02, along);
	float spark = 0.88 + 0.12 * sin(along * 28.0 + phase * 6.2831853 + age * 85.0);

	// 20 mm Hispano HEI-T / AP-T: incandescent white-yellow-gold.
	// .303/.50 Browning 4:1 tracer (G-type / M20 API-T): vivid crimson-orange.
	vec3 halo_col = mix(vec3(1.55, 0.96, 0.22), vec3(1.50, 0.30, 0.06), is_mg);
	vec3 core_col = mix(vec3(2.45, 2.35, 1.75), vec3(2.40, 1.45, 0.55), is_mg);

	float burnout = 1.0 - smoothstep(2.6, 3.8, age);
	float alpha = clamp(pow(radial, 0.75) * tail_fade * spark * burnout * op_mult, 0.0, 0.96);
	if (alpha <= 0.005) {
		discard;
	}
	vec3 col = mix(halo_col, core_col, core);
	ALBEDO = col * night_boost;
	ALPHA = alpha;
}
