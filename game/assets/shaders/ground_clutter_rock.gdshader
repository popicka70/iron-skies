// Opaque low-altitude 3D stone & rock outcrop clutter shader (< 260 m AGL, Spec 0044).
// Early-Z opaque (zero discard): shrinks cleanly into ground past fade_end.
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"

uniform float agl_fade = 1.0;
uniform float fade_start = 175.0;
uniform float fade_end = 245.0;
uniform float night_gain = 1.0;

varying vec3 v_world_pos;
varying vec3 v_world_nrm;
varying float v_seed;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void vertex() {
	v_seed = INSTANCE_CUSTOM.x;
	vec3 wp_origin = MODEL_MATRIX[3].xyz;
	float cam_d = length(wp_origin - CAMERA_POSITION_WORLD);
	float dist_s = 1.0 - smoothstep(fade_start, fade_end, cam_d);
	float s = clamp(agl_fade * dist_s, 0.0, 1.0);
	VERTEX *= s;
	if (s <= 0.01) {
		VERTEX = vec3(0.0, -5.0, 0.0);
	}
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	float m = hash12(floor(v_world_pos.xz * 2.5 + v_seed * 31.0));
	vec3 stone_a = vec3(0.145, 0.140, 0.132);
	vec3 stone_b = vec3(0.225, 0.215, 0.195);
	vec3 col = mix(stone_a, stone_b, 0.35 + 0.65 * m) * night_gain;
	float rough = mix(0.82, 0.94, m);
	float spec = 0.18;

	vec4 on_ground = ground_weather(v_world_pos, 0.0);
	float weather_wetness = on_ground.x, weather_snow = on_ground.z;
	if (weather_wetness > 0.001) {
		col *= mix(1.0, 0.62, weather_wetness);
		rough = mix(rough, 0.28, weather_wetness * 0.72);
		spec = mix(spec, 0.38, weather_wetness * 0.60);
	}
	if (weather_snow > 0.001) {
		float top = smoothstep(0.35, 0.85, v_world_nrm.y);
		float sn = clamp(weather_snow * top, 0.0, 0.92);
		col = mix(col, vec3(0.74, 0.78, 0.85), sn);
		rough = mix(rough, 0.68, sn);
	}


	ALBEDO = col;
	ROUGHNESS = rough;
	SPECULAR = spec;
	FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
	direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
