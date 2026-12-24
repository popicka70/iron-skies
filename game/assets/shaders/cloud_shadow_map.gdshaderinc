// Shadow of the clouds on the world (specs 0076 and 0084), two maps for every shader. Clouds block only
// the sun; light from the sky stays. volumetric_clouds_shadow.glsl draws the maps and explains them.
// Protected project-original shader include (ADR-0015).
#ifndef CLOUD_SHADOW_MAP
#define CLOUD_SHADOW_MAP

// One of the two pictures is finished while the other is being drawn.
global uniform sampler2D cloud_sun_map_a : filter_linear, repeat_disable;
global uniform sampler2D cloud_sun_map_b : filter_linear, repeat_disable;
// Centres in render space (east, north): near map xy, far map zw.
global uniform vec4 cloud_sun_area;
// xy: metres the ray to the sun goes east and north per metre up, z: height without any cloud above,
// w: strength, below zero for picture b; 0 means no map.
global uniform vec4 cloud_sun_slope;
// x: 1 / share of the sun in the light node, y: mean share of the sun below the clouds,
// z: 1 / share of the sun in the energy that effects get from the weather code,
// w: how fast the ground of the round world drops away, 1 / m.
global uniform vec4 cloud_sun_light;

const float CLOUD_SHADOW_NEAR_M = 24576.0;
const float CLOUD_SHADOW_FAR_M = 163840.0;

vec4 cloud_sun_texel(vec2 uv) {
	return cloud_sun_slope.w > 0.0 ? textureLod(cloud_sun_map_a, uv, 0.0) : textureLod(cloud_sun_map_b, uv, 0.0);
}

// Share of the sun, 0 to 1, that passes the clouds above a point (X = east, -Z = north).
float cloud_sun_share(vec3 world_pos) {
	if (cloud_sun_slope.w == 0.0) {
		return cloud_sun_light.y;
	}
	vec2 en = vec2(world_pos.x, -world_pos.z);
	float height = world_pos.y + dot(en, en) * cloud_sun_light.w;
	vec2 foot = en - cloud_sun_slope.xy * height;
	vec2 near_uv = (foot - cloud_sun_area.xy) / CLOUD_SHADOW_NEAR_M;
	vec2 far_uv = (foot - cloud_sun_area.zw) / CLOUD_SHADOW_FAR_M;
	float near_w = 1.0 - smoothstep(0.42, 0.49, max(abs(near_uv.x), abs(near_uv.y)));
	float inside = 1.0 - smoothstep(0.42, 0.49, length(far_uv));
	vec4 deck = vec4(1.0, 1.0, 0.0, 0.0);
	if (near_w < 1.0) {
		vec2 uv = clamp(far_uv + 0.5, vec2(0.002), vec2(0.998));
		deck = cloud_sun_texel(vec2(0.5 + 0.5 * uv.x, uv.y));
	}
	if (near_w > 0.0) {
		vec2 uv = clamp(near_uv + 0.5, vec2(0.002), vec2(0.998));
		deck = mix(deck, cloud_sun_texel(vec2(0.5 * uv.x, uv.y)), near_w);
		inside = max(inside, near_w);
	}
	// A point inside a deck has only a part of it above.
	float low = clamp((deck.b - height) / max(deck.b - deck.a, 20.0), 0.0, 1.0);
	float high = clamp((cloud_sun_slope.z - height) / max(cloud_sun_slope.z - deck.b, 20.0), 0.0, 1.0);
	float share = pow(max(deck.r, 1e-4), low) * pow(max(deck.g, 1e-4), high);
	// Clouds around and above scatter some sun into their shadows: under single cumulus about
	// 18 % of it arrives that way. Below a closed deck the light of the sky already contains it (spec 0075).
	share += 0.18 * cloud_sun_light.y * (1.0 - share);
	return mix(cloud_sun_light.y, share, inside * abs(cloud_sun_slope.w));
}

// 0 = at least as sunny as the average that effects get from the weather code, 1 = full shadow.
float sample_volumetric_cloud_shadow(vec3 world_pos) {
	return clamp(1.0 - cloud_sun_share(world_pos) * cloud_sun_light.z, 0.0, 1.0);
}
#endif
