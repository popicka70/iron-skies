shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Calibrated multi-caliber tracer streak shader with screen-space floor (Protected, ADR-0015).
// UV.x: 0 = head, 1 = tail; UV.y: 0..1 across width.
// COLOR: rgb = halo chromaticity, a = intensity scalar (after ignition/burnout/Glimmspur).

uniform float night_boost = 1.0;

varying vec4 v_color;
varying vec4 v_custom;

void vertex() {
	v_color = COLOR;
	v_custom = INSTANCE_CUSTOM;
	// Subtle camera-distance thickness floor so streaks stay >= ~1.5 px at 200-1000 m.
	vec4 mv_pos = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	float dist = max(1.0, -mv_pos.z);
	float px_expand = clamp(dist * 0.0014, 0.0, 0.28);
	VERTEX += NORMAL * (UV.y - 0.5) * px_expand;
}

void fragment() {
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;

	float half_w = mix(1.0, 0.24, along);
	float radial = smoothstep(half_w, 0.0, across);
	float core = smoothstep(half_w * 0.42, 0.0, across) * smoothstep(0.75, 0.0, along);

	float tail_fade = smoothstep(1.0, 0.03, along) * smoothstep(0.0, 0.02, along);
	float spark = 0.90 + 0.10 * sin(along * 24.0 + v_custom.b * 6.2831853 + v_custom.g * 70.0);

	float alpha = clamp(pow(radial, 0.78) * tail_fade * spark * v_color.a, 0.0, 0.95);
	if (alpha <= 0.004) {
		discard;
	}

	vec3 halo_col = v_color.rgb;
	vec3 core_col = halo_col * 1.45 + vec3(0.85, 0.80, 0.72);
	ALBEDO = mix(halo_col, core_col, core) * night_boost;
	ALPHA = alpha;
}
