shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Fleet-wide runway touchdown tire smoke, wet runway wheel spray, and unpaved/PSP/desert
// propwash & tire dust shader (Protected, ADR-0015).
// Domain-warped 2-octave billowing translucent FBM puffs with strict unwarped quad-border
// fade (no circular orbs, no hard quad edges), sun/sky/night lighting coupling, and
// reverse-Z safe opaque-depth intersection fade against runways and landing gear.
//
// INSTANCE_CUSTOM:
//   r = normalised age (0..1)
//   g = puff kind (0 = dry touchdown tire smoke, 1 = wet runway spray, 2 = earth/sand dust)
//   b = per-puff seed (0..1)
//   a = opacity scale (0..1)
// COLOR:
//   r = surface warmth tint (0..1: 0.22 grass loam, 0.48 Normandy PSP earth, 1.0 desert sand)

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);
uniform float night_factor = 0.0;

varying vec4 v_custom;
varying vec4 v_color;
varying float v_scale;
varying float v_sun_shade;
varying float v_top_shade;
varying vec2 v_sun_2d;
varying vec2 v_rot_uv;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 41.37);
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

	// Per-particle random angle and gentle turbulent curl over lifetime.
	float spin_dir = mix(-1.0, 1.0, step(0.5, seed));
	float angle = seed * 6.2831853 + age * spin_dir * 0.95;
	float ca = cos(angle);
	float sa = sin(angle);
	vec2 local = VERTEX.xy;
	VERTEX.xy = vec2(local.x * ca - local.y * sa, local.x * sa + local.y * ca);
	VERTEX.z = 0.0;

	// Random UV mirror per puff so neighboring puffs never echo identical lobes.
	float fx = mix(1.0, -1.0, step(0.5, fract(seed * 19.17)));
	float fy = mix(1.0, -1.0, step(0.5, fract(seed * 37.61)));
	v_rot_uv = (UV - vec2(0.5)) * vec2(fx, fy) + vec2(0.5);

	// Spherical billboard preserving native view-space depth fog & aerial perspective.
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(cam_right * scale, 0.0),
		vec4(cam_up * scale, 0.0),
		vec4(cam_fwd * scale, 0.0),
		MODEL_MATRIX[3]);
	NORMAL = vec3(0.0, 0.0, 1.0);

	// Macro pseudo-normal for directional sun/sky lobe shading.
	vec3 off_world = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
	vec3 pseudo_nrm = normalize(off_world * 1.10 + cam_fwd * 0.72);
	vec3 sun_n = normalize(sun_dir);
	v_sun_shade = clamp(dot(pseudo_nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	v_top_shade = clamp(pseudo_nrm.y * 0.5 + 0.5, 0.0, 1.0);

	// Project sun direction into rotated/mirrored noise UV space for crevice self-shadowing.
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

	// Strict unwarped quad-border fade guarantees alpha hits zero strictly inside the quad.
	vec2 p = (UV - vec2(0.5)) * 2.0;
	float r_unwarped = length(p);
	if (r_unwarped >= 0.99) {
		discard;
	}
	float border_fade = 1.0 - smoothstep(0.64, 0.97, r_unwarped);

	// Domain-warped 2-octave billowing FBM breaks up any circular silhouette into organic wisps.
	vec2 nuv = v_rot_uv * 3.15 + vec2(seed * 39.7, seed * 21.3 + age * 0.82);
	float w1 = vnoise(nuv);
	float w2 = vnoise(nuv * 2.35 + vec2(w1 * 0.95 - age * 0.42, -w1 * 0.62 + age * 0.52));
	float fbm = w1 * 0.60 + w2 * 0.40;

	vec2 warped_p = p + (vec2(w1, w2) - vec2(0.5)) * 0.62;
	float r_warp = length(warped_p);
	if (r_warp >= 1.08) {
		discard;
	}

	float radial = 1.0 - smoothstep(0.05, 0.98, r_warp);

	// Directional crevice self-shadowing toward the sun.
	float w_sun = vnoise(nuv + v_sun_2d * 0.34);
	float lobe_lit = clamp((w1 - w_sun) * 3.2 + 0.50, 0.0, 1.0);
	float shade_mix = clamp(v_sun_shade * 0.44 + lobe_lit * 0.42 + v_top_shade * 0.14, 0.0, 1.0);
	float sunlit = smoothstep(0.16, 0.84, shade_mix);

	// Coupled atmospheric lighting with clean night dimming so puffs never glow in darkness.
	float night = clamp(night_factor, 0.0, 1.0);
	float night_dim = mix(1.0, 0.20, night);
	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, 0.14, 1.05) * mix(1.0, 0.28, night);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.30) * mix(0.42, 0.24, night);

	vec3 base_shadow;
	vec3 base_lit;
	float fade_in;
	float fade_out;
	float erode_lo;
	float erode_span;
	float kind_alpha_gain;

	if (kind < 0.5) {
		// Kind 0: Dry touchdown burnt-rubber tire smoke (crisp white-grey billowing puff, linear RGB).
		base_shadow = vec3(0.18, 0.20, 0.23);
		base_lit = vec3(0.68, 0.70, 0.72);
		fade_in = smoothstep(0.0, 0.045, age);
		fade_out = 1.0 - smoothstep(0.26, 1.0, age);
		erode_lo = mix(0.14, 0.54, age);
		erode_span = 0.30;
		kind_alpha_gain = 0.96;
	} else if (kind < 1.5) {
		// Kind 1: Wet runway wheel spray (translucent misty silver-blue rooster-tail plume, linear RGB).
		base_shadow = vec3(0.14, 0.17, 0.21);
		base_lit = vec3(0.46, 0.52, 0.58);
		fade_in = smoothstep(0.0, 0.07, age);
		fade_out = 1.0 - smoothstep(0.20, 1.0, age);
		erode_lo = mix(0.20, 0.60, age);
		erode_span = 0.34;
		kind_alpha_gain = 0.76;
	} else {
		// Kind 2: Dry unpaved / PSP / desert propwash & tire dust (true linear warm loam -> pale sand).
		float warmth = clamp(v_color.r, 0.0, 1.0);
		vec3 loam_shadow = vec3(0.058, 0.038, 0.020);
		vec3 loam_lit = vec3(0.28, 0.18, 0.095);
		vec3 sand_shadow = vec3(0.13, 0.085, 0.038);
		vec3 sand_lit = vec3(0.50, 0.34, 0.16);
		base_shadow = mix(loam_shadow, sand_shadow, warmth);
		base_lit = mix(loam_lit, sand_lit, warmth);
		fade_in = smoothstep(0.0, 0.09, age);
		fade_out = 1.0 - smoothstep(0.22, 1.0, age);
		erode_lo = mix(0.18, 0.58, age);
		erode_span = 0.35;
		kind_alpha_gain = 0.80;
	}

	float wisp = smoothstep(erode_lo, erode_lo + erode_span, fbm * 0.70 + radial * 0.46);
	float shape = radial * wisp * border_fade;

	vec3 shadow_col = base_shadow * (0.42 * night_dim + 0.58 * sky_amb * 1.8);
	vec3 lit_col = base_lit * (sun_light * 0.88 + sky_amb * 0.42);
	// Wet spray picks up subtle cool sky-horizon mist sheen under overcast rain clouds.
	if (kind >= 0.5 && kind < 1.5) {
		vec3 spray_sheen = mix(vec3(0.32, 0.37, 0.43), sky_horizon, 0.45);
		lit_col = mix(lit_col, spray_sheen, 0.32 * night_dim);
		shadow_col = mix(shadow_col, spray_sheen * 0.58, 0.22 * night_dim);
	}
	vec3 col = mix(shadow_col, lit_col, sunlit);

	float alpha = shape * fade_in * fade_out * op_scale * kind_alpha_gain * mix(1.0, 0.55, night);

	// Reverse-Z safe soft depth fade against runway, tyres, and airframe geometry.
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-6) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		float scene_depth = -scene_view.z / scene_view.w;
		float depth_diff = max(0.0, scene_depth + VERTEX.z);
		float fade_dist = mix(0.16, 0.55, clamp(v_scale * 0.22, 0.0, 1.0));
		alpha *= smoothstep(0.0, fade_dist, depth_diff);
	}

	if (alpha <= 0.004) {
		discard;
	}

	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.88);
}
