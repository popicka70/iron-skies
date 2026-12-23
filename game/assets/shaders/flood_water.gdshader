shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

#include "volumetric_cloud_overlay.gdshaderinc"

uniform float time_sec = 0.0;
uniform float waterfall_mode = 0.0;
uniform float turbulence = 0.8;
uniform vec3 sun_dir = vec3(0.4, 0.7, -0.5);
uniform vec3 sun_color = vec3(1.0, 0.96, 0.88);
instance uniform float level_offset = 0.0;

varying vec3 v_world;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm(vec2 p) {
	float s = 0.0;
	float a = 0.5;
	for (int i = 0; i < 3; i++) {
		s += a * value_noise(p);
		p *= 2.07;
		a *= 0.5;
	}
	return s;
}

void vertex() {
	VERTEX.y -= level_offset;
	if (turbulence > 0.05) {
		float wave = sin(UV.y * 0.45 - time_sec * 4.5 + UV.x * 0.25) * 0.14 * turbulence;
		VERTEX.y += wave * (1.0 - waterfall_mode);
	}
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 flow_uv = UV * 0.065;
	if (waterfall_mode > 0.5) {
		float cascade = fbm(vec2(UV.x * 0.32, UV.y * 0.18 - time_sec * 3.8));
		float streaks = value_noise(vec2(UV.x * 0.85, UV.y * 0.09 - time_sec * 5.2));
		float foam = smoothstep(0.32, 0.78, cascade * 0.65 + streaks * 0.55);
		vec3 water_tint = vec3(0.24, 0.34, 0.36);
		vec3 foam_tint = vec3(0.86, 0.90, 0.92);
		ALBEDO = mix(water_tint, foam_tint, foam);
		ROUGHNESS = mix(0.25, 0.65, foam);
		ALPHA = clamp(0.68 + foam * 0.28, 0.0, 0.96);
	} else if (turbulence <= 0.15) {
		// Calm restored reservoir water matching rivers/lakes.
		float ripple = fbm(flow_uv + vec2(time_sec * 0.03, -time_sec * 0.02));
		vec3 deep = vec3(0.055, 0.125, 0.140);
		vec3 shallow = vec3(0.085, 0.185, 0.175);
		ALBEDO = mix(deep, shallow, ripple);
		ROUGHNESS = 0.09 + ripple * 0.06;
		METALLIC = 0.05;
		SPECULAR = 0.75;
		ALPHA = 0.94;
	} else {
		// Violent muddy downstream dam-breach flood surge with whitewater crests.
		float n1 = fbm(vec2(flow_uv.x * 1.4, flow_uv.y - time_sec * 1.85));
		float n2 = fbm(vec2(flow_uv.x * 2.7 + 3.1, flow_uv.y * 1.8 - time_sec * 2.6));
		float surge = smoothstep(0.45, 0.84, n1 * 0.6 + n2 * 0.55);
		vec3 silt = mix(vec3(0.20, 0.17, 0.12), vec3(0.32, 0.27, 0.20), n1);
		vec3 crest = vec3(0.82, 0.85, 0.86);
		ALBEDO = mix(silt, crest, surge * turbulence);
		ROUGHNESS = mix(0.22, 0.55, surge);
		SPECULAR = 0.45;
		ALPHA = clamp(0.84 + surge * 0.14, 0.0, 0.97);
	}
	vec3 cloud_em = vec3(0.0);
	float cloud_t = apply_volumetric_cloud_overlay(SCREEN_UV, ALBEDO, cloud_em);
	SPECULAR *= cloud_t;
	EMISSION = cloud_em;
	FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
	direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
