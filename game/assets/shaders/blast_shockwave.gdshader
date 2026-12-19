shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spec 0057 Layer 1/2: Expanding Mach-stem ground dust scour ring, humidity-gated Wilson
// condensation dome, and spherical actinic detonation flash/core fireball.
// Project-original shader (LICENSE-ASSETS.md).
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = mode (0 = ground-aligned Mach-stem dust scour ring,
//                            1 = Wilson condensation dome,
//                            2 = spherical actinic flash + turbulent HE fireball core),
//                  b = per-event seed (0..1),
//                  a = opacity/intensity scale.
// COLOR.rgb: surface dust tint (mode 0), sky-lit vapor white (mode 1), or flash tint (mode 2).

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
		// Modes 1 & 2: spherical camera-facing billboard (Wilson dome or actinic flash core).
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

	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, 0.02, 1.15);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.30) * 0.42 * mix(0.10, 1.0, smoothstep(0.0, 0.28, sun_energy));

	vec3 col;
	float alpha;

	if (mode < 0.5) {
		// Mode 0: Expanding Mach-stem ground dust scour ring (Cartesian FBM — zero atan seam).
		vec2 wp = p * 3.1 + vec2(seed * 17.3, -seed * 9.7);
		float n1 = vnoise(wp);
		float n2 = vnoise(wp * 2.35 + vec2(n1 * 1.1 - 0.5, -age * 1.6));
		float n3 = vnoise(wp * 5.2 + vec2(-n2 * 0.8, n1 * 0.7 + age * 1.1));
		float turb = n1 * 0.48 + n2 * 0.34 + n3 * 0.18;

		float rw = r + (n1 - 0.5) * 0.16 + (n2 - 0.5) * 0.09;
		float inner_r = mix(0.28, 0.62, age);
		float outer_r = 0.94;
		float ring = smoothstep(inner_r, mix(inner_r, outer_r, 0.52), rw)
			* (1.0 - smoothstep(0.72, outer_r, rw));

		float fade = smoothstep(0.0, 0.08, age) * (1.0 - smoothstep(0.26, 1.0, age));
		col = v_tint * (sun_light * (0.55 + 0.45 * v_sun_shade) + sky_amb);
		alpha = ring * fade * op * smoothstep(0.22, 0.84, turb);
	} else if (mode < 1.5) {
		// Mode 1: Ephemeral ragged Wilson adiabatic condensation mist dome/cone.
		vec2 wp = p * 3.4 + vec2(seed * 23.1, -seed * 14.3);
		float n1 = vnoise(wp);
		float n2 = vnoise(wp * 2.25 + vec2(n1 * 1.2 - 0.5, age * 1.1));
		float n3 = vnoise(wp * 4.9 + vec2(-n2 * 0.9, n1 * 0.8));
		float mist = n1 * 0.46 + n2 * 0.34 + n3 * 0.20;

		// Soft ragged skirt fade so dome never looks sliced flat horizontally.
		float skirt_warp = (n1 - 0.5) * 0.36 + (n2 - 0.5) * 0.18;
		float hemi = smoothstep(-0.22, 0.42, -p.y + skirt_warp);
		vec2 q = p + vec2(n1 - 0.5, n2 - 0.5) * 0.16;
		float rw = length(q);
		float shell = smoothstep(0.28, 0.74, rw) * (1.0 - smoothstep(0.72, 0.98, rw));
		float cap = (1.0 - smoothstep(0.0, 0.92, rw)) * 0.22;
		float env = smoothstep(0.0, 0.14, age) * (1.0 - smoothstep(0.38, 1.0, age));

		vec3 mist_col = mix(sky_horizon * 0.88, vec3(0.95, 0.97, 1.0), 0.70) * (0.58 + 0.42 * sun_light);
		mist_col = mix(mist_col * 0.72, mist_col * 1.06, v_sun_shade * 0.75 + mist * 0.25);
		col = mist_col;
		alpha = (shell * 0.92 + cap) * hemi * env * op * smoothstep(0.18, 0.86, mist);
	} else {
		// Mode 2: Spherical actinic detonation flash + turbulent incandescent HE fireball core.
		// Zero vertical flame tongues and smooth radial falloff well inside the quad boundary.
		vec2 wp = p * 2.85 + vec2(seed * 31.7 + age * 0.5, -seed * 19.3 - age * 0.8);
		float n1 = vnoise(wp);
		float n2 = vnoise(wp * 2.25 + vec2(n1 * 1.15 - 0.5, -age * 1.4));
		float n3 = vnoise(wp * 4.8 + vec2(-n2 * 0.85, n1 * 0.85));
		float turb = n1 * 0.46 + n2 * 0.34 + n3 * 0.20;

		vec2 q = p + vec2(n1 - 0.5, n2 - 0.5) * 0.22;
		float rq = length(q);
		// Strict unwarped quad guard + soft bottom skirt keep terrain/edge contacts seamless.
		float guard = (1.0 - smoothstep(0.68, 0.97, r)) * (1.0 - smoothstep(0.36, 0.86, p.y));
		float outer = (1.0 - smoothstep(0.16, 0.94, rq)) * guard;
		float core = (1.0 - smoothstep(0.0, 0.58, rq)) * guard;
		float env = smoothstep(0.0, 0.04, age) * pow(max(0.0, 1.0 - age), 1.35);

		// Early blinding white-yellow flash transitions into incandescent amber veined with dark soot.
		float soot_veins = smoothstep(0.26, 0.78, turb);
		float hot_core = clamp(core * mix(1.35, 0.55, age) + soot_veins * 0.32 * (1.0 - age), 0.0, 1.0);
		vec3 soot_rim = vec3(0.07, 0.055, 0.048) * (sun_light * 0.65 + sky_amb);
		vec3 orange_shell = v_tint * vec3(1.18, 0.56, 0.14) * op;
		vec3 white_core = mix(v_tint, vec3(1.0, 0.97, 0.88), 0.78) * (op * 1.55 + 0.55);

		col = mix(soot_rim, orange_shell, smoothstep(0.12, 0.72, outer * (0.65 + 0.65 * soot_veins) * (1.0 - age * 0.42)));
		col = mix(col, white_core, hot_core * smoothstep(0.0, 0.85, 1.0 - age * 0.72));
		alpha = outer * env * (0.58 + 0.42 * soot_veins) * clamp(op * 0.85, 0.0, 1.0);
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
				float soft_m = mode < 0.5 ? 0.65 : (mode < 1.5 ? 8.5 : 10.0);
				alpha *= smoothstep(0.0, soft_m, depth_diff);
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	float max_a = mode < 0.5 ? 0.74 : (mode < 1.5 ? 0.62 : 0.94);
	ALPHA = clamp(alpha, 0.0, max_a);
}
