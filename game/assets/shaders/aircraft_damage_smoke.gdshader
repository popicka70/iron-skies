shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Fleet-wide volumetric aircraft battle-damage smoke & fire plume shader (Protected, ADR-0015).
// Domain-warped 3-octave billowing FBM lobes, sunward directional lighting & lobe
// self-shadowing, per-particle rotation + UV mirror diversity, smooth depth-fade against
// airframe/ground geometry, and native view-space depth fog integration.
//
// INSTANCE_CUSTOM: r = normalised age (0..1),
//                  g = kind/severity (< 1.5: smoke severity 0=coolant mist .. 1=heavy oil soot;
//                                     >= 1.5: engine/fuel fire, fire_intensity = g - 2.0),
//                  b = per-puff seed (0..1),
//                  a = opacity scale (0..1).
// COLOR.r:         cowling fire glow spill onto adjacent fresh smoke puffs (0..1).

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

varying vec4 v_custom;
varying vec4 v_color;
varying float v_scale;
varying float v_sun_shade;
varying float v_top_shade;
varying vec2 v_sun_2d;
varying vec2 v_rot_uv;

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

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_color = COLOR;
	float age = clamp(v_custom.r, 0.0, 1.0);
	float seed = v_custom.b;

	float scale = length(MODEL_MATRIX[0].xyz);
	v_scale = scale;
	vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
	vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
	vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;

	// Per-particle initial angle + gentle swirl rotation over lifetime.
	float spin_dir = mix(-1.0, 1.0, step(0.5, seed));
	float angle = seed * 6.2831853 + age * spin_dir * 1.15;
	float ca = cos(angle);
	float sa = sin(angle);
	vec2 local = VERTEX.xy;
	VERTEX.xy = vec2(local.x * ca - local.y * sa, local.x * sa + local.y * ca);
	VERTEX.z = 0.0;

	// Random UV mirror per puff so neighbouring puffs never share identical lobes.
	float fx = mix(1.0, -1.0, step(0.5, fract(seed * 17.31)));
	float fy = mix(1.0, -1.0, step(0.5, fract(seed * 31.73)));
	v_rot_uv = (UV - 0.5) * vec2(fx, fy) + 0.5;

	// Spherical billboard preserving Godot's native view-space depth fog & aerial perspective.
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(cam_right * scale, 0.0),
		vec4(cam_up * scale, 0.0),
		vec4(cam_fwd * scale, 0.0),
		MODEL_MATRIX[3]);
	NORMAL = vec3(0.0, 0.0, 1.0);

	// Macro spherical pseudo-normal for top/sunward directional shading.
	vec3 off_world = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
	vec3 pseudo_nrm = normalize(off_world * 1.15 + cam_fwd * 0.70);
	vec3 sun_n = normalize(sun_dir);
	v_sun_shade = clamp(dot(pseudo_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	v_top_shade = clamp(pseudo_nrm.y * 0.5 + 0.5, 0.0, 1.0);

	// Project sun vector into un-rotated/un-mirrored noise UV space for lobe self-shadowing.
	vec2 sun_cam = vec2(dot(sun_n, cam_right), dot(sun_n, cam_up));
	vec2 sun_rot = vec2(sun_cam.x * ca + sun_cam.y * sa, -sun_cam.x * sa + sun_cam.y * ca);
	v_sun_2d = sun_rot * vec2(fx, fy);
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float kind = v_custom.g;
	float seed = v_custom.b;
	float op_scale = v_custom.a;

	if (op_scale <= 0.002) {
		discard;
	}

	// 2-octave domain warp first so we can early-discard outside the warped silhouette.
	vec2 nuv = v_rot_uv * 3.45 + vec2(seed * 37.3, seed * 19.7 + age * 0.70);
	float w1 = vnoise(nuv);
	float w2 = vnoise(nuv * 2.25 + vec2(w1 * 0.90, -age * 0.50));

	vec2 p = (UV - vec2(0.5)) * 2.0;
	vec2 warped_p = p + (vec2(w1, w2) - 0.5) * 0.48;
	float r = length(warped_p);
	if (r >= 1.04) {
		discard;
	}

	float w3 = vnoise(nuv * 4.65 + vec2(-w2 * 0.60, w1 * 0.70));
	float fbm = w1 * 0.50 + w2 * 0.32 + w3 * 0.18;
	float radial = 1.0 - smoothstep(0.06, 1.02, r);

	// Directional lobe relief: 1 noise tap offset toward sun gives self-shadowed cloud crevices.
	float w_sun = vnoise(nuv + v_sun_2d * 0.36);
	float lobe_lit = clamp((w1 - w_sun) * 3.4 + 0.50, 0.0, 1.0);
	float shade_mix = clamp(v_sun_shade * 0.45 + lobe_lit * 0.43 + v_top_shade * 0.12, 0.0, 1.0);
	float sunlit = smoothstep(0.16, 0.84, shade_mix);

	// Calibrated lighting for noon and dawn/dusk.
	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, 0.32, 1.0);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.28) * 0.32;

	vec3 col;
	float alpha;

	if (kind < 1.5) {
		// Smoke plume: severity smoothly blends light-grey coolant mist (0.0) -> oily dark soot (1.0).
		float severity = clamp(kind, 0.0, 1.0);
		float fade_in = smoothstep(0.0, 0.045, age);
		float fade_out = 1.0 - smoothstep(0.28, 1.0, age);
		float erode_lo = mix(0.12, 0.52, age);
		float wisp = smoothstep(erode_lo, erode_lo + 0.30, fbm * 0.68 + radial * 0.52);
		float shape = radial * wisp;

		float age_shift = smoothstep(0.18, 0.92, age);
		// Coolant/glycol mist palette (moderate damage)
		vec3 mist_shadow = vec3(0.32, 0.36, 0.42);
		vec3 mist_lit = vec3(0.76, 0.79, 0.83);
		// Dense dark oily soot palette (heavy engine/fuel damage)
		vec3 soot_shadow = mix(vec3(0.015, 0.015, 0.018), vec3(0.065, 0.068, 0.075), age_shift);
		vec3 soot_lit = mix(vec3(0.145, 0.140, 0.135), vec3(0.255, 0.260, 0.270), age_shift);

		float soot_mix = smoothstep(0.08, 0.88, severity);
		vec3 base_shadow = mix(mist_shadow, soot_shadow, soot_mix);
		vec3 base_lit = mix(mist_lit, soot_lit, soot_mix);

		vec3 shadow_col = base_shadow * (0.45 + 0.55 * sky_amb * 2.2);
		vec3 lit_col = base_lit * sun_light + base_lit * sky_amb * 0.48;
		col = mix(shadow_col, lit_col, sunlit);

		// Subtle internal fire illumination inside freshly spawned soot when burning.
		float fire_spill = clamp(v_color.r, 0.0, 1.0)
			* (1.0 - smoothstep(0.0, 0.24, age))
			* (1.0 - smoothstep(0.15, 0.85, r))
			* smoothstep(0.30, 0.78, fbm);
		col += vec3(1.15, 0.34, 0.04) * fire_spill * 0.75;

		alpha = shape * fade_in * fade_out * op_scale * mix(0.78, 1.05, soot_mix);
	} else {
		// Engine / fuel fire plume: white-yellow incandescent core -> fiery orange -> crimson soot tip.
		float fire_int = clamp(kind - 2.0, 0.0, 1.0);
		float cool = smoothstep(0.22, 0.92, age);
		float hot = smoothstep(0.78, 0.08, r + (0.5 - fbm) * 0.42) * (1.0 - cool * 0.88);

		vec3 soot_edge = vec3(0.14, 0.08, 0.07);
		vec3 outer_fire = vec3(1.25, 0.24, 0.03);
		vec3 mid_fire = vec3(1.95, 0.84, 0.14);
		vec3 core_fire = vec3(2.45, 1.98, 0.95);

		col = mix(soot_edge, outer_fire, smoothstep(0.04, 0.26, hot));
		col = mix(col, mid_fire, smoothstep(0.22, 0.62, hot));
		col = mix(col, core_fire, smoothstep(0.65, 0.94, hot));
		col *= mix(0.75, 1.08, fire_int);

		float erode_lo = mix(0.04, 0.40, age);
		float wisp = smoothstep(erode_lo, erode_lo + 0.34, fbm * 0.60 + radial * 0.58);
		alpha = radial * wisp * smoothstep(0.0, 0.04, age) * (1.0 - smoothstep(0.45, 1.0, age)) * op_scale;
	}

	// Soft intersection fade against airframe, wings, and ground using opaque depth buffer.
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-6) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		float scene_depth = -scene_view.z / scene_view.w;
		float depth_diff = max(0.0, scene_depth + VERTEX.z);
		float fade_dist = mix(0.32, 1.05, clamp(v_scale * 0.22, 0.0, 1.0));
		alpha *= smoothstep(0.0, fade_dist, depth_diff);
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.94);
}
