shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spitfire LF Mk IX Merlin 66 exhaust plume shader (opt-in, single batched draw call
// for all 12 ejector stubs).
//   1. Subtle refractive heat shimmer distorting background/airframe behind the stubs.
//   2. Faint blue-violet combustion flame tongues visible at dusk/dawn/night.
// Driven by cached StringName uniforms from AircraftVisual (zero per-frame allocation).

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float power_norm : hint_range(0.0, 1.0) = 0.4;
uniform float dusk_factor : hint_range(0.0, 1.0) = 0.0;
uniform float exhaust_time = 0.0;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void fragment() {
	// UV.x: 0 = stub mouth, 1 = downstream tail (0.55 m aft)
	// UV.y: 0..1 across plume width (0.5 = centreline)
	// COLOR.r: per-stub phase seed (0..1)
	float along = UV.x;
	float across = abs(UV.y - 0.5) * 2.0;
	float seed = COLOR.r * 19.37;

	// Fast high-velocity turbulent exhaust stream scrolling aft
	float flow_speed = mix(10.0, 26.0, power_norm);
	vec2 flow_uv = vec2(along * 7.5 - exhaust_time * flow_speed + seed, (UV.y - 0.5) * 3.8 + seed * 0.7);
	float n1 = vnoise2(flow_uv);
	float n2 = vnoise2(flow_uv * 2.3 + vec2(-exhaust_time * flow_speed * 0.6, 1.7));
	float turb = n1 * 0.65 + n2 * 0.35;

	// Smooth plume envelope (soft tapered mouth -> widening downstream shimmer -> clean fade)
	float radial_mask = smoothstep(1.0, 0.12, across);
	float axial_shimmer = smoothstep(0.0, 0.08, along) * smoothstep(1.0, 0.18, along);
	float shimmer_mask = radial_mask * axial_shimmer * (0.35 + 0.65 * power_norm);

	// 1. Subtle refractive heat distortion of the background behind the exhaust stream
	vec2 refract_dir = vec2(n1 - 0.5, n2 - 0.5);
	float refract_amp = 0.0028 * shimmer_mask * (0.45 + 0.55 * power_norm);
	vec2 sample_uv = clamp(SCREEN_UV + refract_dir * refract_amp, vec2(0.001), vec2(0.999));
	vec3 refracted = texture(screen_tex, sample_uv).rgb;

	// Very faint translucent warm-grey exhaust haze tint on shimmer
	vec3 haze_col = mix(refracted, refracted * vec3(1.02, 1.01, 0.99) + vec3(0.015, 0.014, 0.012), 0.16 * shimmer_mask);

	// 2. Faint blue-violet Merlin 66 flame tongue near the stub mouth at dusk/dawn/night
	float flame_len = mix(0.22, 0.52, power_norm) * (0.82 + 0.34 * turb);
	float flame_axial = smoothstep(0.0, 0.035, along) * smoothstep(flame_len, 0.04, along);
	float flame_rad = smoothstep(0.68, 0.06, across * (0.85 + along * 0.9));
	// Per-stub combustion pulse flicker (V-12 firing strokes)
	float flicker = 0.72 + 0.28 * sin(exhaust_time * 52.0 + seed * 6.283 + n1 * 4.0);
	float flame_vis = flame_axial * flame_rad * dusk_factor * (0.28 + 0.72 * power_norm) * flicker;

	// Authentic Merlin 66 stoichiometric/slightly rich flame: blue-violet inner core, lavender-violet outer tongue
	vec3 core_col = vec3(0.48, 0.58, 1.45);
	vec3 tip_col = vec3(0.76, 0.38, 1.05);
	vec3 flame_col = mix(core_col, tip_col, smoothstep(0.05, flame_len * 0.85, along));

	// Composite faint blue-violet flame onto refracted shimmer background (single draw call)
	vec3 final_col = haze_col + flame_col * (flame_vis * 0.88);
	float alpha = clamp(max(shimmer_mask * 0.72, flame_vis * 0.85), 0.0, 0.92);

	ALBEDO = final_col;
	ALPHA = alpha;
}
