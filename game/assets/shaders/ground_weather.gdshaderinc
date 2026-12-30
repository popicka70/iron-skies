// Wet and white ground at a place (spec 0086, step 8; seasonal snowline Spec 0165),
// one map for every world shader. GroundWeather.cs fills it from the past rain of the
// shared clouds: 128 km around the camera, 1 km per texel.
// Protected project-original shader include (ADR-0015).
#ifndef GROUND_WEATHER
#define GROUND_WEATHER
#include "cloud_shadow_map.gdshaderinc"

// r: wetness, g: puddles, b: cover with snow where it is cold enough, a: rain that falls now.
global uniform sampler2D ground_weather_map : filter_linear, repeat_disable;
// xy: centre in render space (east, north), z: 1 / size, w: 0 when all ground is dry.
global uniform vec4 ground_weather_area;
// x: height where fresh falling snow begins to lie, y: seasonal climatic snowline (old snow),
// z: seconds for moving water, w: winter tree-canopy old-snow factor (0 in summer, 1 in winter).
global uniform vec4 ground_weather_levels;

const float GROUND_COLD_M = 300.0;

float ground_height(vec3 world_pos) {
	return world_pos.y + dot(world_pos.xz, world_pos.xz) * cloud_sun_light.w;
}

// Share of the ground under seasonal/permanent old snow. ragged_m moves the lower edge up and down.
float old_snow(float height, float ragged_m) {
	return 0.95 * smoothstep(-100.0, 400.0, height + ragged_m - ground_weather_levels.y);
}

// Dynamic precipitation surface state only (wetness, puddles, fresh falling snow, active rain),
// strictly gated by the instantaneous freezing level without adding permanent old snowpack.
vec4 ground_weather_fresh(vec3 world_pos) {
	float height = ground_height(world_pos);
	vec4 here = vec4(0.0);
	if (ground_weather_area.w > 0.0) {
		vec2 uv = (vec2(world_pos.x, -world_pos.z) - ground_weather_area.xy) * ground_weather_area.z + 0.5;
		here = textureLod(ground_weather_map, uv, 0.0);
		float cold = clamp((height - ground_weather_levels.x) / GROUND_COLD_M, 0.0, 1.0);
		here = vec4(here.xy * (1.0 - cold), here.z * cold, here.w * (1.0 - cold));
	}
	return here;
}

// x: wetness, y: puddles, z: snow (fresh or seasonal old snow), w: rain now; all 0 to 1.
vec4 ground_weather(vec3 world_pos, float ragged_m) {
	vec4 here = ground_weather_fresh(world_pos);
	here.z = max(here.z, old_snow(ground_height(world_pos), ragged_m));
	return here;
}

// Canopy-safe weather query for trees: always applies fresh falling snow (here.z), and gates
// seasonal old_snow strictly on winter (ground_weather_levels.w or shader winter_amount) so
// live summer spruce canopies never frost with permanent high-altitude snowpack.
vec4 ground_weather_canopy(vec3 world_pos, float ragged_m, float extra_winter) {
	vec4 here = ground_weather_fresh(world_pos);
	float winter_gate = clamp(max(ground_weather_levels.w, extra_winter), 0.0, 1.0);
	if (winter_gate > 0.001) {
		here.z = max(here.z, old_snow(ground_height(world_pos), ragged_m) * winter_gate);
	}
	return here;
}
#endif
