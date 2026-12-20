shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, fog_disabled;

// Extended low-altitude cruciform aircraft ground shadow (Protected, ADR-0015 / ADR-0024).
// Projected onto terrain beneath airborne aircraft in [4 m .. 480 m] AGL with altitude penumbra.
//
// INSTANCE_CUSTOM: r = opacity, g = softness (0..1), b = aspect_ratio, a = 1.0.

uniform vec3 sky_horizon_color = vec3(0.68, 0.76, 0.84);
uniform vec3 fog_color = vec3(0.65, 0.72, 0.80);

#include "volumetric_cloud_overlay.gdshaderinc"

varying vec4 v_custom;
varying vec4 v_color;

float sd_box(vec2 p, vec2 b) {
	vec2 d = abs(p) - b;
	return length(max(d, vec2(0.0))) + min(max(d.x, d.y), 0.0);
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_color = COLOR;
}

void fragment() {
	float opacity = clamp(v_custom.r, 0.0, 0.85);
	if (opacity <= 0.005) {
		discard;
	}

	// Quad covers [-0.65, +0.65] locally -> UV * 2.6 - 1.3 places wingtips/nose/tail at +/- 0.5.
	vec2 p = (UV - vec2(0.5)) * 2.6;

	// Tapered wing centered slightly forward of midpoint.
	float span_t = clamp(abs(p.x) * 2.0, 0.0, 1.0);
	float wing_half_chord = mix(0.115, 0.048, span_t);
	float d_wing = sd_box(p - vec2(0.0, -0.07), vec2(0.50, wing_half_chord));

	// Slender fuselage from nose (-0.50) to tail (+0.48).
	float fuse_half_w = mix(0.056, 0.024, smoothstep(-0.1, 0.48, p.y));
	float d_fuse = sd_box(p - vec2(0.0, -0.01), vec2(fuse_half_w, 0.49));

	// Horizontal tailplane near aft end (+0.39).
	float tail_t = clamp(abs(p.x) / 0.19, 0.0, 1.0);
	float d_tail = sd_box(p - vec2(0.0, 0.39), vec2(0.19, mix(0.055, 0.028, tail_t)));

	float d = min(min(d_wing, d_fuse), d_tail);
	float softness = clamp(v_custom.g, 0.1, 0.9);
	float blur = mix(0.035, 0.23, softness);
	float mask = 1.0 - smoothstep(-blur * 0.25, blur, d);

	float alpha = mask * opacity;
	if (alpha <= 0.004) {
		discard;
	}

	// Cool ambient-lit ground shadow tinted subtly toward sky bounce and distance haze.
	vec3 shadow_col = vec3(0.045, 0.055, 0.070) + sky_horizon_color * 0.04;
	ALBEDO = mix(shadow_col, fog_color * 0.35, clamp(v_color.a, 0.0, 0.6));
	apply_volumetric_cloud_overlay_unshaded(SCREEN_UV, ALBEDO);
	ALPHA = alpha;
}
