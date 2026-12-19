shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spec 0057 Layer 2: Mach-stem ground dust scour ring & humidity-gated Wilson condensation dome.
// Project-original shader (LICENSE-ASSETS.md).
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = mode (0 = ground-aligned Mach-stem dust scour ring, 1 = Wilson condensation dome),
//                  b = per-event seed (0..1),
//                  a = opacity scale (0..1).
// COLOR.rgb: surface dust tint (mode 0) or sky-lit vapor white (mode 1).

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

varying vec4 v_custom;
varying vec3 v_tint;
varying float v_sun_shade;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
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
	v_tint = COLOR.rgb;
	vec3 sun_n = normalize(sun_dir);

	if (v_custom.g >= 0.5) {
		// Mode 1: spherical billboard for Wilson condensation dome shell.
		float scale = length(MODEL_MATRIX[0].xyz);
		vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
		vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
		vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;
		MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
			vec4(cam_right * scale, 0.0),
			vec4(cam_up * scale, 0.0),
			vec4(cam_fwd * scale, 0.0),
			MODEL_MATRIX[3]);
		vec3 off_w = cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 2.0);
		vec3 nrm = normalize(off_w + cam_fwd * 0.6);
		v_sun_shade = clamp(dot(nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
	} else {
		// Mode 0: ground-aligned tangent quad (local XZ plane).
		v_sun_shade = clamp(sun_n.y * 0.5 + 0.5, 0.25, 1.0);
	}
}

void fragment() {
	float age = clamp(v_custom.r, 0.0, 1.0);
	float mode = v_custom.g;
	float seed = v_custom.b;
	float op = v_custom.a;
	if (op <= 0.002) {
		discard;
	}

	vec2 p = (UV - vec2(0.5)) * 2.0;
	float r = length(p);
	if (r > 1.0) {
		discard;
	}

	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, 0.28, 1.15);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.30) * 0.42;

	vec3 col;
	float alpha;

	if (mode < 0.5) {
		// Mode 0: Expanding Mach-stem ground dust scour ring.
		float ang = atan(p.y, p.x);
		vec2 nuv = vec2(ang * 2.54648 + seed * 17.3, r * 4.2 - age * 2.1 + seed * 9.7);
		float n1 = vnoise(nuv * 2.2);
		float n2 = vnoise(nuv * 5.1 + vec2(n1 * 0.8, -age * 1.4));
		float turb = n1 * 0.65 + n2 * 0.35;

		float inner_r = mix(0.46, 0.78, age) + (turb - 0.5) * 0.14;
		float outer_r = 0.96 - (1.0 - turb) * 0.08;
		float ring = smoothstep(inner_r, mix(inner_r, outer_r, 0.55), r)
			* (1.0 - smoothstep(outer_r - 0.10, outer_r, r));

		float fade = smoothstep(0.0, 0.08, age) * (1.0 - smoothstep(0.32, 1.0, age));
		col = v_tint * (sun_light * (0.55 + 0.45 * v_sun_shade) + sky_amb);
		alpha = ring * fade * op * (0.55 + 0.45 * turb);
	} else {
		// Mode 1: Ephemeral white Wilson condensation cloud dome (Fresnel rim mist shell).
		// Clip gently below equator so dome reads seated on terrain/sea.
		float hemi = smoothstep(-0.32, 0.08, p.y * -1.0);
		float n = vnoise(p * 3.8 + vec2(seed * 23.1, age * 1.2));
		float shell = smoothstep(0.45, 0.88, r) * (1.0 - smoothstep(0.88, 1.0, r));
		float cap = (1.0 - smoothstep(0.0, 0.98, r)) * 0.28;
		float env = smoothstep(0.0, 0.16, age) * (1.0 - smoothstep(0.42, 1.0, age));

		vec3 mist_col = mix(sky_horizon * 0.85, vec3(0.96, 0.98, 1.0), 0.72) * (0.55 + 0.45 * sun_light);
		mist_col = mix(mist_col * 0.72, mist_col * 1.08, v_sun_shade);
		col = mist_col;
		alpha = (shell * 0.85 + cap) * hemi * env * op * (0.78 + 0.22 * n);
	}

	// Reverse-Z safe soft intersection fade against opaque scene depth.
	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 15000.0) {
				float depth_diff = max(0.0, scene_depth + VERTEX.z);
				alpha *= smoothstep(0.0, mode < 0.5 ? 0.65 : 2.5, depth_diff);
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.82);
}
