// Haze and sky from the calculated atmosphere (spec 0075). The tables are filled by PhysicalAtmosphere.cs
// and shared by all shaders as global uniforms, so a world shader needs only this include and
//     FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
// Sizes must match AtmosphereFrame.cs. Protected project-original shader (ADR-0015).

global uniform sampler2D atmo_sky_gas : filter_linear, repeat_enable;
global uniform sampler2D atmo_sky_haze : filter_linear, repeat_enable;
global uniform sampler2D atmo_air_gas : filter_linear, repeat_disable;
global uniform sampler2D atmo_air_haze : filter_linear, repeat_disable;
global uniform vec4 atmo_sun;     // direction to the sun, w = share of gas light with a phase
global uniform vec4 atmo_range;   // x = table distance, y..z = far edge that melts into the sky, w = 0 no tables yet
global uniform vec4 atmo_ceiling; // radiance of the underside of the clouds, w = share of sky they cover

const vec2 ATMO_SKY_SIZE = vec2(64.0, 48.0);
const vec2 ATMO_AIR_SIZE = vec2(48.0, 32.0);

float atmo_row(float sine) {
	return 0.5 + 0.5 * sign(sine) * sqrt(abs(sine));
}

// Forward glow of haze droplets (g = 0.62, AtmosphereModel.MieAnisotropy), relative to equal scattering in all directions.
float atmo_haze_phase(float c) {
	float b = 1.3844 - 1.24 * c;
	return 0.387267 * (1.0 + c * c) / (b * sqrt(b));
}

// Sky above the horizon, ground and haze below it, without sun, moon and stars.
vec3 atmo_sky(vec3 dir) {
	vec2 uv = vec2(
		atan(dir.z, dir.x) * 0.15915494,
		(atmo_row(dir.y) * (ATMO_SKY_SIZE.y - 1.0) + 0.5) / ATMO_SKY_SIZE.y);
	// Level 0: the compass angle jumps from 1 to 0, which would pick a wrong mipmap or seam.
	return textureLod(atmo_sky_gas, uv, 0.0).rgb
		+ textureLod(atmo_sky_haze, uv, 0.0).rgb * atmo_haze_phase(dot(dir, atmo_sun.xyz));
}

// What a smooth surface mirrors: the sky with its cloud cover as one even layer.
vec3 atmo_mirrored(vec3 dir) {
	vec3 up = normalize(vec3(dir.x, max(dir.y, 0.004), dir.z));
	return mix(atmo_sky(up), atmo_ceiling.rgb, atmo_ceiling.a);
}

// Shadow-aware aerial perspective (Spec 0154): sun_lit is the physical direct-sun share [0..1]
// at the fragment (e.g. cloud_sun_share(world_pos), NOT camera-normalized sun_factor). When
// sun_lit < 1.0 under a cloud shadow, attenuates the direct-sun component of near-camera Mie and
// Rayleigh in-scattering while retaining ambient sky-lit airlight and smoothly recovering to full
// regional aerial perspective toward the distant horizon (12..18 km).
vec4 atmo_air_lit(vec3 to_point, float sun_lit, out vec3 tint) {
	tint = vec3(1.0);
	if (atmo_range.w <= 0.0) {
		return vec4(0.0);
	}
	float d = max(length(to_point), 0.01);
	vec3 dir = to_point / d;
	vec2 grid = vec2(sqrt(min(d / atmo_range.x, 1.0)), atmo_row(dir.y));
	vec2 uv = (grid * (ATMO_AIR_SIZE - 1.0) + 0.5) / ATMO_AIR_SIZE;
	vec4 gas = textureLod(atmo_air_gas, uv, 0.0);
	float c = dot(dir, atmo_sun.xyz);
	// The table holds the gas light for the direction to the side of the sun.
	float side = dir.y * atmo_sun.y;
	float gas_phase = mix(1.0, (1.0 + c * c) / (1.0 + side * side), atmo_sun.w);
	vec4 haze = textureLod(atmo_air_haze, uv, 0.0);
	tint = vec3(1.0 + 0.55 * (1.0 - haze.a), 1.0, haze.a);

	float lit = clamp(sun_lit, 0.0, 1.0);
	float gas_scale = 1.0;
	float haze_scale = 1.0;
	if (lit < 0.999) {
		// Local cloud shadows correlate strongly across the foreground air column (< ~2 km)
		// and average back into the regional atmospheric path by ~8 km so distant villages and
		// horizon haze stay seamless. At very low sun (< 15 deg), sunlight enters horizontally
		// underneath cloud bases (crepuscular rays), so overhead cloud shadows do not erase dusk haze.
		float near_w = 1.0 - smoothstep(1500.0, 8000.0, d);
		float sun_overhead = smoothstep(0.06, 0.26, atmo_sun.y);
		float shadow_w = near_w * sun_overhead;
		float direct_share = clamp(atmo_sun.w, 0.0, 0.85);
		// Retain ambient skylight airlight so shadowed air never turns black; only trim
		// ambient fill slightly when open-sky vs shadow contrast is strong (not solid overcast).
		float contrast_w = clamp(direct_share * 1.65, 0.0, 1.0);
		float ambient_shadow = mix(1.0, mix(0.68, 1.0, lit), contrast_w);
		float gas_shadow = (1.0 - direct_share) * ambient_shadow + direct_share * lit;
		// Direct-sun Mie forward glare drops inside a shadowed air column while preserving
		// an indirect-scatter floor so shadowed structures never turn into dark cutouts.
		float haze_shadow = mix(0.26, 1.0, lit);
		gas_scale = mix(1.0, gas_shadow, shadow_w);
		haze_scale = mix(1.0, haze_shadow, shadow_w);
	}

	vec4 air = vec4(
		gas.rgb * (gas_phase * gas_scale) + haze.rgb * (atmo_haze_phase(c) * haze_scale),
		1.0 - gas.a);
	if (d > atmo_range.y) {
		air = mix(air, vec4(atmo_sky(dir), 1.0), smoothstep(atmo_range.y, atmo_range.z, d));
	}
	return air;
}

// Light added by the air up to a point (rgb) and the share of green light that is lost (a). Red passes
// better and blue worse than green; "tint" is what that does to the colour of the point.
vec4 atmo_air(vec3 to_point, out vec3 tint) {
	return atmo_air_lit(to_point, 1.0, tint);
}

// Shadow-aware value for FOG (Spec 0154): pass physical direct-sun share sun_lit in [0..1].
vec4 atmo_fog_lit(vec3 to_point, inout vec3 albedo, float sun_lit) {
	vec3 tint;
	vec4 air = atmo_air_lit(to_point, sun_lit, tint);
	albedo *= tint;
	return vec4(air.rgb / max(air.a, 1e-4), air.a);
}

// Value for FOG: the renderer mixes the lit colour towards rgb by a.
vec4 atmo_fog(vec3 to_point, inout vec3 albedo) {
	return atmo_fog_lit(to_point, albedo, 1.0);
}

// Shadow-aware variant for shaders that write their own light.
void atmo_apply_lit(vec3 to_point, float sun_lit, inout vec3 albedo, inout vec3 emission) {
	vec3 tint;
	vec4 air = atmo_air_lit(to_point, sun_lit, tint);
	albedo *= tint * (1.0 - air.a);
	emission = emission * tint * (1.0 - air.a) + air.rgb;
}

// The same for shaders that write their own light.
void atmo_apply(vec3 to_point, inout vec3 albedo, inout vec3 emission) {
	atmo_apply_lit(to_point, 1.0, albedo, emission);
}
