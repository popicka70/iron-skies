// Shadow of the clouds, spatial skylight map (spec 0084 step 6), and full-sphere cloud reflection
// dome (spec 0084 step 11 / spec 0155) packed into one double-buffered atlas for every shader.
// volumetric_clouds_shadow.glsl writes the atlas:
//   rows [0, dim)       : near (left) + far (right) layered sun shadow maps
//   rows [dim, dim+128) : x in [0, 128) spatial skylight map, x in [128, 256) octahedral cloud dome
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
const float CLOUD_SKYLIGHT_EXTENT_M = 128000.0;

vec4 cloud_sun_texel(vec2 uv) {
	return cloud_sun_slope.w > 0.0 ? textureLod(cloud_sun_map_a, uv, 0.0) : textureLod(cloud_sun_map_b, uv, 0.0);
}

ivec2 cloud_sun_atlas_size() {
	return cloud_sun_slope.w > 0.0 ? textureSize(cloud_sun_map_a, 0) : textureSize(cloud_sun_map_b, 0);
}

// Spatial skylight sample at world_pos (spec 0084 step 6):
//   r: sky_open (0..1), g: cloud_sun_base (0..1), b: storm_cover (0..1), a: below_deck_mask (0..1).
vec4 cloud_skylight_at(vec3 world_pos) {
	if (cloud_sun_slope.w == 0.0) {
		return vec4(1.0, 0.0, 0.0, 0.0);
	}
	ivec2 sz = cloud_sun_atlas_size();
	int dim = sz.x / 2;
	if (sz.y <= dim) {
		return vec4(mix(0.35, 1.0, cloud_sun_light.y), 0.18 * cloud_sun_light.y, 0.0, 1.0);
	}
	vec2 en = vec2(world_pos.x, -world_pos.z);
	float height = world_pos.y + dot(en, en) * cloud_sun_light.w;
	vec2 rel = (en - cloud_sun_area.xy) / CLOUD_SKYLIGHT_EXTENT_M;
	float inside = 1.0 - smoothstep(0.42, 0.49, max(abs(rel.x), abs(rel.y)));
	vec2 tc = clamp(rel + 0.5, vec2(0.0), vec2(1.0));
	vec2 uv = vec2(
		(tc.x * 127.0 + 0.5) / float(sz.x),
		(float(dim) + tc.y * 127.0 + 0.5) / float(sz.y));
	vec4 raw = cloud_sun_texel(uv);
	float below = 1.0 - smoothstep(raw.a - 60.0, raw.a + 180.0, height);
	float w = inside * abs(cloud_sun_slope.w) * below;
	return vec4(
		mix(1.0, clamp(raw.r, 0.04, 1.0), w),
		mix(0.0, clamp(raw.g, 0.0, 1.0), w),
		mix(0.0, clamp(raw.b, 0.0, 1.0), w),
		w);
}

// Scalar spatial skylight factor (dark beneath thick storm cores, bright near cloud gaps, 1.0 above deck).
float cloud_skylight_factor(vec3 world_pos) {
	vec4 sl = cloud_skylight_at(world_pos);
	return clamp(mix(0.45, 1.08, sl.r) * (1.0 - 0.22 * sl.b) + 0.08 * sl.g, 0.35, 1.12);
}

// Full-sphere cloud reflection radiance (rgb) and transmittance (a) around the camera (spec 0084 step 11).
// Returns vec4(0, 0, 0, 1) when no cloud atlas is active.
vec4 cloud_reflection_dome(vec3 dir) {
	if (cloud_sun_slope.w == 0.0) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	ivec2 sz = cloud_sun_atlas_size();
	int dim = sz.x / 2;
	if (sz.y < dim + 128 || sz.x < 256) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	vec3 n = dir / max(abs(dir.x) + abs(dir.y) + abs(dir.z), 1e-6);
	vec2 e = n.xz;
	if (n.y < 0.0) {
		e = (1.0 - abs(e.yx)) * vec2(e.x >= 0.0 ? 1.0 : -1.0, e.y >= 0.0 ? 1.0 : -1.0);
	}
	vec2 tc = (e * 0.5 + 0.5) * 126.0 + 1.0;
	vec2 uv = vec2((128.0 + tc.x) / float(sz.x), (float(dim) + tc.y) / float(sz.y));
	vec4 dome = cloud_sun_texel(uv);
	float str = abs(cloud_sun_slope.w);
	return vec4(dome.rgb * str, mix(1.0, clamp(dome.a, 0.0, 1.0), str));
}

// Share of the sun, 0 to 1, that passes the clouds above a point (X = east, -Z = north).
float cloud_sun_share(vec3 world_pos) {
	if (cloud_sun_slope.w == 0.0) {
		return cloud_sun_light.y;
	}
	ivec2 sz = cloud_sun_atlas_size();
	float dim_f = float(sz.x / 2);
	float inv_w = 1.0 / float(sz.x);
	float inv_h = 1.0 / float(sz.y);
	vec2 en = vec2(world_pos.x, -world_pos.z);
	float height = world_pos.y + dot(en, en) * cloud_sun_light.w;
	vec2 foot = en - cloud_sun_slope.xy * height;
	vec2 near_uv = (foot - cloud_sun_area.xy) / CLOUD_SHADOW_NEAR_M;
	vec2 far_uv = (foot - cloud_sun_area.zw) / CLOUD_SHADOW_FAR_M;
	float near_w = 1.0 - smoothstep(0.42, 0.49, max(abs(near_uv.x), abs(near_uv.y)));
	float inside = 1.0 - smoothstep(0.42, 0.49, length(far_uv));
	vec4 deck = vec4(1.0, 1.0, 0.0, 0.0);
	if (near_w < 1.0) {
		vec2 tc = clamp(far_uv + 0.5, vec2(0.0), vec2(1.0));
		deck = cloud_sun_texel(vec2((dim_f + tc.x * (dim_f - 1.0) + 0.5) * inv_w, (tc.y * (dim_f - 1.0) + 0.5) * inv_h));
	}
	if (near_w > 0.0) {
		vec2 tc = clamp(near_uv + 0.5, vec2(0.0), vec2(1.0));
		vec4 near_deck = cloud_sun_texel(vec2((tc.x * (dim_f - 1.0) + 0.5) * inv_w, (tc.y * (dim_f - 1.0) + 0.5) * inv_h));
		deck = mix(deck, near_deck, near_w);
		inside = max(inside, near_w);
	}
	// A point inside a deck has only a part of it above.
	float low = clamp((deck.b - height) / max(deck.b - deck.a, 20.0), 0.0, 1.0);
	float high = clamp((cloud_sun_slope.z - height) / max(cloud_sun_slope.z - deck.b, 20.0), 0.0, 1.0);
	float share = pow(max(deck.r, 1e-4), low) * pow(max(deck.g, 1e-4), high);
	// Spatial skylight map replaces the flat 18 % placeholder (spec 0084 step 6):
	// single cumulus shadows surrounded by bright sky receive ~20 % edge scatter while thick storm cores stay dark.
	vec4 sl = cloud_skylight_at(world_pos);
	float edge_bounce = mix(0.18 * cloud_sun_light.y, clamp(0.04 + 0.24 * sl.r * (1.0 - 0.65 * sl.b) + 0.14 * sl.g, 0.02, 0.26) * max(cloud_sun_light.y, 0.25), sl.a);
	share += edge_bounce * (1.0 - share);
	return mix(cloud_sun_light.y, share, inside * abs(cloud_sun_slope.w));
}

// 0 = at least as sunny as the average that effects get from the weather code, 1 = full shadow.
float sample_volumetric_cloud_shadow(vec3 world_pos) {
	return clamp(1.0 - cloud_sun_share(world_pos) * cloud_sun_light.z, 0.0, 1.0);
}
#endif
