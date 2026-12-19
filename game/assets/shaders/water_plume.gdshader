shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

// Spec 0057 Layer 5: Cole/Glasstone hydrodynamic water detonation plume.
// Project-original shader (LICENSE-ASSETS.md).
// INSTANCE_CUSTOM: r = normAge (0..1),
//                  g = mode (0 = base spray dome billboard,
//                            1 = vertical aerated water spire / falling rain-down sheet,
//                            2 = brief dark aerated crown gas vent,
//                            3 = ground/water-aligned concentric foam ring),
//                  b = seed (0..1),
//                  a = opacity (0..1).

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform float sun_energy = 1.4;
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);

varying vec4 v_custom;
varying float v_sun_shade;
varying float v_top_shade;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
		f.y);
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	float mode = v_custom.g;
	vec3 sun_n = normalize(sun_dir);

	if (mode < 2.5) {
		// Modes 0/1/2: spherical or vertical-axis camera-facing billboard.
		vec3 center = MODEL_MATRIX[3].xyz;
		float sx = length(MODEL_MATRIX[0].xyz);
		float sy = length(MODEL_MATRIX[1].xyz);
		vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
		vec3 cam_up = mode > 0.5 && mode < 1.5 ? normalize(MODEL_MATRIX[1].xyz) : INV_VIEW_MATRIX[1].xyz;
		vec3 to_cam = normalize(INV_VIEW_MATRIX[3].xyz - center);
		if (mode > 0.5 && mode < 1.5) {
			vec3 side = cross(to_cam, cam_up);
			float sl = length(side);
			cam_right = sl > 1e-4 ? side / sl : INV_VIEW_MATRIX[0].xyz;
		}
		vec3 fwd = normalize(cross(cam_right, cam_up));
		MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
			vec4(cam_right * sx, 0.0),
			vec4(cam_up * sy, 0.0),
			vec4(fwd, 0.0),
			vec4(center, 1.0));
		vec3 nrm = normalize(cam_right * (VERTEX.x * 2.0) + cam_up * (VERTEX.y * 0.6) + fwd * 0.7);
		v_sun_shade = clamp(dot(nrm, sun_n) * 0.5 + 0.5, 0.0, 1.0);
		v_top_shade = clamp(nrm.y * 0.5 + 0.5, 0.0, 1.0);
	} else {
		// Mode 3: water-surface aligned foam ring.
		v_sun_shade = clamp(sun_n.y * 0.5 + 0.5, 0.35, 1.0);
		v_top_shade = 1.0;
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

	vec3 sun_light = sun_color * clamp(sun_energy / 1.4, 0.03, 1.15);
	vec3 sky_amb = mix(sky_horizon, sky_top, 0.25) * 0.48 * mix(0.12, 1.0, smoothstep(0.0, 0.28, sun_energy));
	vec3 spray_lit = vec3(0.92, 0.96, 1.0) * (sun_light * 0.78 + sky_amb * 0.55);
	vec3 spray_shadow = vec3(0.40, 0.48, 0.53) * (0.45 + 0.55 * sky_amb * 1.9);

	vec3 col;
	float alpha;

	if (mode < 0.5) {
		// 0: Base spray dome.
		vec2 p = (UV - 0.5) * 2.0;
		float r = length(p);
		if (r >= 1.0) discard;
		float n = vnoise(p * 3.5 + vec2(seed * 19.3, -age * 1.4));
		float n2 = vnoise(p * 7.2 + vec2(-seed * 9.7, n * 0.8));
		float hemi = smoothstep(-0.22, 0.14, -p.y);
		float edge = 1.0 - smoothstep(0.30, 0.98, r + (n - 0.5) * 0.18);
		float env = smoothstep(0.0, 0.06, age) * (1.0 - smoothstep(0.35, 1.0, age));
		col = mix(spray_shadow, spray_lit, clamp(v_sun_shade * 0.65 + n2 * 0.35, 0.0, 1.0));
		alpha = edge * hemi * env * op * (0.58 + 0.42 * n2);
	} else if (mode < 1.5) {
		// 1: Hollow aerated white water spire with vertical striated streaks.
		float along = clamp(1.0 - UV.y, 0.0, 1.0); // 0 base, 1 crown
		float across = abs(UV.x - 0.5) * 2.0;
		float streak1 = vnoise(vec2(UV.x * 11.0 + seed * 29.1, along * 3.5 - age * 2.8));
		float streak2 = vnoise(vec2(UV.x * 23.0 - seed * 13.7, along * 7.5 + streak1 * 0.7));
		float streaks = streak1 * 0.58 + streak2 * 0.42;

		// Taper slightly from base flare to feathery crown.
		float width = mix(0.95, 0.46, pow(along, 0.72)) * (0.85 + 0.30 * streak1);
		float body = 1.0 - smoothstep(width * 0.45, width, across);
		float top_feather = 1.0 - smoothstep(0.66, 0.99, along + (1.0 - streaks) * 0.22);
		float bot_fade = smoothstep(0.0, 0.08, along);
		float env = smoothstep(0.0, 0.04, age) * (1.0 - smoothstep(0.55, 1.0, age));

		// Brighter aerated foam at outer rim and crown; cooler cyan-slate core.
		float shade = clamp(v_sun_shade * 0.55 + streaks * 0.35 + v_top_shade * 0.15, 0.0, 1.0);
		col = mix(spray_shadow * vec3(0.86, 0.94, 1.0), spray_lit, shade);
		alpha = body * top_feather * bot_fade * env * op * (0.62 + 0.42 * streaks);
	} else if (mode < 2.5) {
		// 2: Brief dark aerated gas/spray vent at the crown (never black smoke).
		vec2 p = (UV - 0.5) * 2.0;
		float r = length(p);
		if (r >= 1.0) discard;
		float n = vnoise(p * 3.2 + vec2(seed * 41.7, age * 1.1));
		float mask = 1.0 - smoothstep(0.18, 0.96, r + (n - 0.5) * 0.24);
		float env = smoothstep(0.0, 0.12, age) * (1.0 - smoothstep(0.32, 1.0, age));
		vec3 vent_col = mix(vec3(0.18, 0.22, 0.25), vec3(0.42, 0.46, 0.49), v_sun_shade * 0.7 + n * 0.3)
			* (sun_light * 0.65 + sky_amb * 0.5);
		col = vent_col;
		alpha = mask * env * op * 0.58;
	} else {
		// 3: Persistent concentric white surface foam ring (Cartesian FBM — zero atan pinch/seam).
		vec2 p = (UV - 0.5) * 2.0;
		float r = length(p);
		if (r >= 1.0) discard;
		vec2 wp = p * 3.8 + vec2(seed * 15.1, -seed * 9.3);
		float n1 = vnoise(wp);
		float n2 = vnoise(wp * 2.35 + vec2(n1 * 1.15 - 0.5, -age * 1.4));
		float n3 = vnoise(wp * 5.2 + vec2(-n2 * 0.85, n1 * 0.90 + age * 0.8));
		float foam_noise = n1 * 0.46 + n2 * 0.34 + n3 * 0.20;

		float rw = r + (n1 - 0.5) * 0.14 + (n2 - 0.5) * 0.08;
		float outer_ring = smoothstep(mix(0.42, 0.66, age), mix(0.68, 0.84, age), rw)
			* (1.0 - smoothstep(0.76, 0.98, rw));
		float froth = smoothstep(0.24, 0.80, foam_noise);
		float inner_slick = (1.0 - smoothstep(0.04, 0.78, rw)) * (1.0 - age * 0.72) * 0.44 * froth;
		float env = smoothstep(0.0, 0.03, age) * (1.0 - smoothstep(0.38, 1.0, age));
		col = mix(spray_shadow, spray_lit, 0.72 + 0.28 * foam_noise);
		alpha = (outer_ring * froth * 0.86 + inner_slick) * env * op;
	}

	float scene_raw = texture(depth_texture, SCREEN_UV).r;
	if (scene_raw > 1e-4) {
		vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, scene_raw);
		vec4 scene_view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
		if (abs(scene_view.w) > 1e-6) {
			float scene_depth = -scene_view.z / scene_view.w;
			if (scene_depth > 0.0 && scene_depth < 15000.0) {
				float depth_diff = max(0.0, scene_depth + VERTEX.z);
				alpha *= smoothstep(0.0, mode > 2.5 ? 0.25 : 1.5, depth_diff);
			}
		}
	}

	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.92);
}
