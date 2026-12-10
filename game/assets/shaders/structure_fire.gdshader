shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Procedural turbulent WWII fire tongues, detonation blast cores, and rising micro-ember
// sparks (Protected, ADR-0015). Uses upward-advected 2-octave domain-warped fBm silhouettes
// and a blackbody temperature ramp — never circular/radial glowing orbs.
//
// INSTANCE_CUSTOM (falls back to fallback_custom on non-MultiMesh MeshInstance3D):
//   r = burst_age (0.0 = steady burning ruin fire; 0.01..1.0 = detonation fireball progress)
//   g = aspect_stretch (1.15..1.95 vertical tongue elongation)
//   b = per-instance seed (0..1, decorrelates flicker & advection phase across nearby fires)
//   a = intensity (0..1.5 flame brightness & ember scale)
// COLOR.a = optional fade multiplier (1.0 default)

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform float fire_time = -1.0;
uniform float night_factor : hint_range(0.0, 1.0) = 0.0;
uniform vec2 wind_lean = vec2(0.0, 0.0);
uniform vec4 fallback_custom = vec4(0.0, 1.45, 0.37, 1.0);

varying vec4 v_custom;
varying vec4 v_col;
varying float v_wind_x;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm2(vec2 p) {
	return vnoise(p) * 0.65 + vnoise(p * 2.18 + vec2(17.3, -9.1)) * 0.35;
}

void vertex() {
	v_custom = (INSTANCE_CUSTOM.a > 0.001 || INSTANCE_CUSTOM.g > 0.001)
		? INSTANCE_CUSTOM
		: fallback_custom;
	v_col = (COLOR.a > 0.001) ? COLOR : vec4(1.0);

	float width = length(MODEL_MATRIX[0].xyz);
	float height = length(MODEL_MATRIX[1].xyz);
	vec3 world_up = height > 1e-4 ? (MODEL_MATRIX[1].xyz / height) : vec3(0.0, 1.0, 0.0);

	// View-plane-aligned upright billboard: flames always rise toward true world up even
	// when the aircraft banks, while staying full-profile from dive angles and smoothly
	// falling back to camera-up when viewed straight down.
	vec3 cam_u = INV_VIEW_MATRIX[1].xyz;
	vec3 cam_f = INV_VIEW_MATRIX[2].xyz;
	vec3 proj_up = world_up - cam_f * dot(world_up, cam_f);
	float proj_len = length(proj_up);
	vec3 bb_up = proj_len > 0.05
		? normalize(mix(cam_u, proj_up / proj_len, smoothstep(0.05, 0.35, proj_len)))
		: cam_u;
	vec3 bb_right = normalize(cross(bb_up, cam_f));
	bb_up = normalize(cross(cam_f, bb_right));

	// Project horizontal wind vector onto billboard X axis for realistic licking tip lean.
	vec3 wind_world = vec3(wind_lean.x, 0.0, -wind_lean.y);
	v_wind_x = clamp(dot(wind_world, bb_right) * 0.032, -0.32, 0.32);

	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(bb_right * width, 0.0),
		vec4(bb_up * height, 0.0),
		vec4(cam_f * width, 0.0),
		MODEL_MATRIX[3]);
	NORMAL = vec3(0.0, 0.0, 1.0);
}

void fragment() {
	float burst_age = clamp(v_custom.r, 0.0, 1.0);
	float stretch = clamp(v_custom.g, 1.0, 2.2);
	float seed = v_custom.b;
	float intensity = v_custom.a * v_col.a;

	if (intensity <= 0.004) {
		discard;
	}

	float t = fire_time >= 0.0 ? fire_time : TIME;

	// QuadMesh UV.y = 1 at bottom (rubble base), 0 at top (licking flame tips).
	float h = clamp(1.0 - UV.y, 0.0, 1.0);
	float x = (UV.x - 0.5) * 2.0;

	// Wind bends the upper flame tips gently downwind while keeping the base grounded.
	float x_bent = x - v_wind_x * h * h;

	float seed_x = seed * 37.13 + 4.7;
	float seed_y = seed * 19.79 + 2.3;
	float rise_speed = 2.5 + fract(seed * 7.31) * 1.35;
	float t_rise = t * rise_speed;
	float stretch_norm = clamp(stretch / 1.45, 0.75, 1.45);

	// 2-octave domain-warped fBm advected upward (subtracting t_rise from h moves licks up).
	vec2 q_uv = vec2(x_bent * 1.95 + seed_x, h * (1.85 * stretch_norm) - t_rise * 0.85 + seed_y);
	float wx = fbm2(q_uv) - 0.5;
	float wy = fbm2(q_uv + vec2(5.2, 1.3)) - 0.5;

	float warp_amp = mix(0.24, 0.86, h);
	vec2 r_uv = vec2(
		x_bent * 2.95 + wx * 1.75 + seed_x * 1.31,
		h * (2.95 * stretch_norm) - t_rise * 1.38 + wy * 1.18 + seed_y * 0.73);
	float n_tongue = fbm2(r_uv);
	float n_detail = vnoise(r_uv * 2.35 + vec2(wx * 2.2, -t_rise * 0.85));
	float turb = n_tongue * 0.66 + n_detail * 0.34;

	// Detonation fireball early flare widens the lower core briefly before collapsing into
	// jagged licking tongues. Steady fires have burst_age == 0.0 -> blast_flare == 0.0.
	float is_burst = step(0.005, burst_age);
	float blast_flare = is_burst * (1.0 - smoothstep(0.0, 0.52, burst_age));

	// Tapered base-heavy envelope split into multiple dancing tongues (never circular!).
	float x_warped = x_bent + wx * warp_amp * 0.92 + (n_detail - 0.5) * 0.34 * h;
	float base_w = mix(0.84, 0.96, blast_flare);
	float tip_w = mix(0.14, 0.38, blast_flare);
	float half_w = mix(base_w, tip_w, smoothstep(0.05, 0.92, h));

	float horiz_dist = abs(x_warped) / max(half_w, 0.08);
	float horiz_mask = 1.0 - smoothstep(0.30, 1.04, horiz_dist);

	// Multi-tongue crest modulation creates 2-3 asymmetric upward-darting peaks.
	float crest_freq = 3.8 + fract(seed * 11.7) * 2.2;
	float multi_crest = 0.5 + 0.5 * sin(x_bent * crest_freq + wx * 3.4 + seed * 6.2831853);
	float tip_reach = clamp(0.24 + turb * 0.62 + multi_crest * 0.22 + blast_flare * 0.14, 0.22, 0.98);
	float base_soft = smoothstep(0.0, 0.13, h + (n_tongue - 0.5) * 0.10);
	float vertical_flame = (1.0 - smoothstep(max(0.05, tip_reach - 0.36), tip_reach, h)) * base_soft;

	float raw_flame = horiz_mask * vertical_flame * (0.46 + 1.02 * turb);

	// Strict quad-border guard guarantees zero rectangular billboard edges.
	float quad_guard = (1.0 - smoothstep(0.74, 0.98, abs(x)))
		* (1.0 - smoothstep(0.82, 0.99, h))
		* smoothstep(0.0, 0.06, h);

	float flame_mask = smoothstep(0.19, 0.50, raw_flame) * quad_guard;

	// Blackbody temperature ramp: deep crimson outer wisps -> vivid orange-amber mid-flame
	// -> bright yellow-gold hot heart anchored near the rubble base.
	float core_zone = (1.0 - smoothstep(0.06, 0.58, h)) * (1.0 - smoothstep(0.0, 0.66, horiz_dist));
	float temp = clamp(
		raw_flame * 0.58 + core_zone * 0.56 + (n_detail - 0.45) * 0.30 + blast_flare * 0.30 * (1.0 - smoothstep(0.08, 0.72, h)),
		0.0,
		1.0);

	vec3 c_crimson = vec3(0.78, 0.06, 0.005);
	vec3 c_red     = vec3(1.58, 0.22, 0.015);
	vec3 c_amber   = vec3(2.38, 0.80, 0.065);
	vec3 c_gold    = vec3(3.15, 1.88, 0.36);
	vec3 c_white   = vec3(3.65, 2.80, 1.25);

	vec3 flame_col = mix(c_crimson, c_red, smoothstep(0.0, 0.30, temp));
	flame_col = mix(flame_col, c_amber, smoothstep(0.26, 0.62, temp));
	flame_col = mix(flame_col, c_gold, smoothstep(0.58, 0.88, temp));
	flame_col = mix(flame_col, c_white, smoothstep(0.86, 1.0, temp));

	// Crisp rising micro-ember sparks drifting upward with gentle lateral wind turbulence.
	float ember_vis = 0.0;
	{
		float sway1 = sin(h * 5.2 - t * 2.5 + seed_x) * 0.48;
		vec2 e1_uv = vec2(
			x_bent * 3.9 + sway1 + seed_x * 0.73,
			h * 5.8 - t * (1.95 + fract(seed * 13.7) * 0.85) + seed_y * 1.13);
		vec2 c1 = floor(e1_uv);
		vec2 f1 = fract(e1_uv);
		float rnd1 = hash21(c1 + vec2(floor(seed * 97.0), 11.3));
		if (rnd1 > 0.75) {
			vec2 j1 = vec2(hash21(c1 + 3.1), hash21(c1 + 7.7)) * 0.62 + 0.19;
			vec2 d1 = (f1 - j1) * vec2(1.0, 0.58);
			float s1 = 1.0 - smoothstep(0.04, 0.14, length(d1));
			float p1 = 0.55 + 0.45 * sin(t * 14.5 + rnd1 * 62.83);
			ember_vis += s1 * p1;
		}

		float sway2 = cos(h * 7.4 - t * 3.2 + seed_y) * 0.58;
		vec2 e2_uv = vec2(
			x_bent * 6.4 + sway2 + seed_y * 1.37,
			h * 8.6 - t * (2.65 + fract(seed * 23.1) * 0.95) + seed_x * 0.51);
		vec2 c2 = floor(e2_uv);
		vec2 f2 = fract(e2_uv);
		float rnd2 = hash21(c2 + vec2(29.7, floor(seed * 131.0)));
		if (rnd2 > 0.79) {
			vec2 j2 = vec2(hash21(c2 + 5.3), hash21(c2 + 9.9)) * 0.62 + 0.19;
			vec2 d2 = (f2 - j2) * vec2(1.0, 0.55);
			float s2 = 1.0 - smoothstep(0.03, 0.12, length(d2));
			ember_vis += s2 * 0.85;
		}
	}

	float ember_env = smoothstep(0.10, 0.28, h)
		* (1.0 - smoothstep(0.84, 0.98, h))
		* (1.0 - smoothstep(0.56, 0.94, abs(x)));
	ember_vis = clamp(ember_vis * ember_env * (0.65 + 0.55 * night_factor), 0.0, 1.0);

	float rad_gain = mix(0.84, 1.14, night_factor) * clamp(intensity, 0.0, 1.45);
	vec3 ember_col = vec3(3.45, 1.72, 0.28) * mix(0.95, 1.25, night_factor);

	float flame_alpha = clamp(flame_mask * clamp(intensity, 0.0, 1.15), 0.0, 0.96);
	float alpha = clamp(max(flame_alpha, ember_vis * 0.95 * clamp(intensity, 0.0, 1.0)), 0.0, 0.96);
	vec3 col = mix(flame_col * rad_gain, ember_col, clamp(ember_vis * (1.0 - flame_mask * 0.55), 0.0, 1.0)) * v_col.rgb;

	// Clean ground & masonry depth fade eliminates hard billboard intersections (reverse-Z safe).
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 15000.0) {
				float depth_diff = max(0.0, scene_depth + VERTEX.z);
				alpha *= smoothstep(0.0, 1.25, depth_diff);
			}
		}
	}

	if (alpha <= 0.005) {
		discard;
	}

	ALBEDO = col;
	ALPHA = alpha;
}
