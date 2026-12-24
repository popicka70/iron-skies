// Shadow of the clouds on the world (specs 0028 and 0076), one map for every shader. Clouds block only
// the sun; light from the sky stays.
// Protected project-original shader include (ADR-0015).
#ifndef CLOUD_SHADOW_MAP
#define CLOUD_SHADOW_MAP

global uniform sampler2D cloud_sun_map : filter_linear, repeat_disable;
// Centre (east, north) in render space, width in metres, and strength; strength 0 means no map.
global uniform vec4 cloud_sun_area;
// x: 1 / share of the sun in the light node, y: mean share of the sun below the clouds,
// z: 1 / share of the sun in the energy that effects get from the weather code.
global uniform vec4 cloud_sun_light;

// Share of the sun, 0 to 1, that passes the clouds above a point (X = east, -Z = north).
float cloud_sun_share(vec3 world_pos) {
	if (cloud_sun_area.w <= 0.0) {
		return cloud_sun_light.y;
	}
	vec2 rel = (vec2(world_pos.x, -world_pos.z) - cloud_sun_area.xy) / cloud_sun_area.z;
	float inside = (1.0 - smoothstep(0.40, 0.485, length(rel))) * cloud_sun_area.w;
	float share = textureLod(cloud_sun_map, clamp(rel + 0.5, vec2(0.002), vec2(0.998)), 0.0).r;
	return mix(cloud_sun_light.y, share, inside);
}

// 0 = at least as sunny as the average that effects get from the weather code, 1 = full shadow.
float sample_volumetric_cloud_shadow(vec3 world_pos) {
	return clamp(1.0 - cloud_sun_share(world_pos) * cloud_sun_light.z, 0.0, 1.0);
}
#endif
