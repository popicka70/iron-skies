// Low-altitude 3D ground clutter grass & shrub ring shader (< 260 m AGL, Spec 0044).
// INSTANCE_CUSTOM: x = random phase [0..1], y = normalized atlas cell (0..3)/4, z = hue shift, w = unused.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 wind_dir = vec2(1.0, 0.0);
uniform float wind_strength = 0.085;
uniform float wind_time = 0.0;
uniform float agl_fade = 1.0;
uniform float fade_start = 165.0;
uniform float fade_end = 240.0;
uniform float alpha_scissor = 0.40;
uniform float night_gain = 1.0;
uniform float sun_sss_strength = 0.30;

varying vec3 v_world_pos;
varying float v_cam_dist;
varying float v_phase;
varying float v_tip;
varying float v_hue_shift;
varying vec2 v_atlas_uv;

float bayer4(vec2 p) {
	ivec2 c = ivec2(mod(floor(p), 4.0));
	int idx = c.y * 4 + c.x;
	const float m[16] = float[16](
		0.5/16.0,  8.5/16.0,  2.5/16.0, 10.5/16.0,
	   12.5/16.0,  4.5/16.0, 14.5/16.0,  6.5/16.0,
		3.5/16.0, 11.5/16.0,  1.5/16.0,  9.5/16.0,
	   15.5/16.0,  7.5/16.0, 13.5/16.0,  5.5/16.0
	);
	return m[idx];
}

void vertex() {
	v_phase = INSTANCE_CUSTOM.x;
	float cell_idx = floor(INSTANCE_CUSTOM.y * 4.0 + 0.5);
	float col_i = mod(cell_idx, 2.0);
	float row_i = floor(cell_idx * 0.5);
	const float pad = 0.012;
	v_atlas_uv = vec2(
		(col_i + mix(pad, 1.0 - pad, UV.x)) * 0.5,
		(row_i + mix(pad, 1.0 - pad, UV.y)) * 0.5
	);
	v_hue_shift = INSTANCE_CUSTOM.z;
	v_tip = clamp(1.0 - UV.y, 0.0, 1.0);

	float t = wind_time > 0.0 ? wind_time : TIME;
	float phase = v_phase * 6.2831853;
	float bend = v_tip * v_tip;
	float sway = (sin(t * 2.1 + phase) + 0.35 * sin(t * 4.3 + phase * 1.7)) * bend * wind_strength * 1.65;
	float cross_s = cos(t * 1.7 + phase) * bend * wind_strength * 0.85;
	vec3 world_origin = MODEL_MATRIX[3].xyz;
	vec2 w_dir = dot(wind_dir, wind_dir) > 0.0001 ? normalize(wind_dir) : vec2(1.0, 0.0);
	vec3 ax = MODEL_MATRIX[0].xyz;
	vec3 az = MODEL_MATRIX[2].xyz;
	vec2 local_dir = vec2(
		dot(vec3(w_dir.x, 0.0, w_dir.y), ax / max(length(ax), 0.001)),
		dot(vec3(w_dir.x, 0.0, w_dir.y), az / max(length(az), 0.001))
	);
	vec2 local_perp = vec2(-local_dir.y, local_dir.x);
	VERTEX.x += local_dir.x * sway + local_perp.x * cross_s;
	VERTEX.z += local_dir.y * sway + local_perp.y * cross_s;
	VERTEX.y -= abs(sway) * 0.14 * v_tip;

	// Grounded spherical-like upward tuft normal avoids dark back-face card seams.
	vec3 n_ws = normalize(vec3(VERTEX.x * 0.45, 0.85 + 0.35 * v_tip, VERTEX.z * 0.45));
	NORMAL = n_ws;

	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_pos = wp;
	v_cam_dist = length(wp - CAMERA_POSITION_WORLD);
	// Snow buries the tufts, one after the other.
	float buried = 1.05 * ground_weather(world_origin, 0.0).z;
	if (buried > 0.1 + 0.9 * fract(v_phase * 7.31) || agl_fade <= 0.005 || v_cam_dist > fade_end + 8.0 || length(world_origin - CAMERA_POSITION_WORLD) > fade_end + 12.0) {
		VERTEX = vec3(0.0);
	}
}

void fragment() {
	float vis = agl_fade;
	if (v_cam_dist > fade_start) {
		vis *= 1.0 - clamp((v_cam_dist - fade_start) / max(1.0, fade_end - fade_start), 0.0, 1.0);
	}
	if (vis <= 0.005 || (vis < 0.995 && bayer4(FRAGCOORD.xy) >= vis)) {
		discard;
	}

	vec4 texel = texture(albedo_tex, v_atlas_uv);
	ALPHA = texel.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor;

	// Blend normal upward cleanly to blend naturally into terrain surface lighting.
	vec3 up_view = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	NORMAL = normalize(mix(NORMAL, up_view, 0.42));

	vec3 col = texel.rgb;
	col *= vec3(1.0 + v_hue_shift * 0.08, 1.0 + v_hue_shift * 0.03, 1.0 - v_hue_shift * 0.06);
	vec2 cp = fract(v_world_pos.xz * 0.022) * 6.2831853;
	float patch_n = clamp(0.5 + 0.35 * sin(cp.x + cos(cp.y * 1.3)) * cos(cp.y - sin(cp.x * 0.9)) + v_hue_shift * 0.25, 0.0, 1.0);
	col *= mix(vec3(0.92, 1.04, 0.90), vec3(1.16, 1.02, 0.68), smoothstep(0.42, 0.88, patch_n) * (0.28 + 0.42 * v_tip));
	col *= mix(0.62, 1.08, smoothstep(0.0, 0.85, v_tip));
	col *= night_gain;


	float rough = 0.78;
	float spec = 0.16;
	float sss = sun_sss_strength * v_tip * night_gain;

	vec4 on_ground = ground_weather(v_world_pos, 0.0);
	float weather_wetness = on_ground.x, weather_snow = on_ground.z;
	if (weather_wetness > 0.001) {
		col *= mix(1.0, 0.80, weather_wetness);
		rough = mix(rough, 0.68, weather_wetness * 0.55);
		spec = mix(spec, 0.20, weather_wetness * 0.40);
	}
	if (weather_snow > 0.001) {
		float sn = clamp(weather_snow * smoothstep(0.20, 0.85, v_tip), 0.0, 0.92);
		col = mix(col, vec3(0.74, 0.78, 0.85), sn);
		rough = mix(rough, 0.68, sn);
		sss *= 1.0 - sn * 0.85;
	}

	ALBEDO = col;
	ROUGHNESS = rough;
	SPECULAR = spec;
	BACKLIGHT = col * vec3(1.28, 1.42, 0.48) * sss;
	FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
	direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
