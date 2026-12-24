// Wet and white ground at a place (spec 0086, step 8), one map for every world shader. GroundWeather.cs
// fills it from the past rain of the shared clouds: 128 km around the camera, 1 km per texel.
// Protected project-original shader include (ADR-0015).
#ifndef GROUND_WEATHER
#define GROUND_WEATHER
#include "cloud_shadow_map.gdshaderinc"

// r: wetness, g: puddles, b: cover with snow where it is cold enough, a: rain that falls now.
global uniform sampler2D ground_weather_map : filter_linear, repeat_disable;
// xy: centre in render space (east, north), z: 1 / size, w: 0 when all ground is dry.
global uniform vec4 ground_weather_area;
// x: height where snow begins to lie, y: height above which old snow lies, z: seconds for moving water.
global uniform vec4 ground_weather_levels;

const float GROUND_COLD_M = 300.0;

float ground_height(vec3 world_pos) {
	return world_pos.y + dot(world_pos.xz, world_pos.xz) * cloud_sun_light.w;
}

// Share of the ground under old snow. ragged_m moves the lower edge up and down.
float old_snow(float height, float ragged_m) {
	return 0.95 * smoothstep(-100.0, 400.0, height + ragged_m - ground_weather_levels.y);
}

// x: wetness, y: puddles, z: snow, w: rain now; all 0 to 1.
vec4 ground_weather(vec3 world_pos, float ragged_m) {
	float height = ground_height(world_pos);
	vec4 here = vec4(0.0);
	if (ground_weather_area.w > 0.0) {
		vec2 uv = (vec2(world_pos.x, -world_pos.z) - ground_weather_area.xy) * ground_weather_area.z + 0.5;
		here = textureLod(ground_weather_map, uv, 0.0);
		float cold = clamp((height - ground_weather_levels.x) / GROUND_COLD_M, 0.0, 1.0);
		here = vec4(here.xy * (1.0 - cold), here.z * cold, here.w * (1.0 - cold));
	}
	here.z = max(here.z, old_snow(height, ragged_m));
	return here;
}
#endif
