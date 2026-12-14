shader_type spatial;
render_mode blend_add, depth_draw_never, cull_disabled, unshaded, shadows_disabled, fog_disabled, skip_vertex_transform;

// Analytical canopy/wing/fuselage sun glint flash shader (Protected, ADR-0015 / ADR-0024).
// Renders brief HDR specular flashes when sunlight aligns with canopy or metallic airframes.
//
// INSTANCE_CUSTOM: r = radius_m, g = intensity, b = warmth (0..1), a = 1.0.

varying vec4 v_custom;

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	float radius = INSTANCE_CUSTOM.r;
	float intensity = INSTANCE_CUSTOM.g;

	if (intensity <= 0.005 || radius <= 0.001) {
		VERTEX = vec3(0.0);
	} else {
		vec4 mv_center = MODELVIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0);
		mv_center.xy += (UV - vec2(0.5)) * 2.0 * radius;
		VERTEX = mv_center.xyz;
	}
}

void fragment() {
	float intensity = v_custom.g;
	if (intensity <= 0.005) {
		discard;
	}

	vec2 p = (UV - vec2(0.5)) * 2.0;
	float r2 = dot(p, p);
	if (r2 >= 1.0) {
		discard;
	}

	float core = exp(-r2 * 18.0);
	float halo = exp(-r2 * 5.0) * 0.24;
	float cross_h = exp(-abs(p.y) * 16.0) * exp(-abs(p.x) * 3.0);
	float cross_v = exp(-abs(p.x) * 16.0) * exp(-abs(p.y) * 3.0);
	float shape = core + halo + (cross_h + cross_v) * 0.28;

	vec3 cool_sun = vec3(1.00, 0.98, 0.94);
	vec3 warm_sun = vec3(1.00, 0.80, 0.48);
	vec3 tint = mix(cool_sun, warm_sun, clamp(v_custom.b, 0.0, 1.0));

	float energy = shape * intensity;
	if (energy <= 0.004) {
		discard;
	}

	ALBEDO = tint * (energy * 2.2);
	ALPHA = clamp(energy, 0.0, 1.0);
}
