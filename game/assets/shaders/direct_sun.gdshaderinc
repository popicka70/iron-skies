// Sun on world surfaces with cloud shadows that block only the sun (spec 0076).
//
// Include after render_mode and end fragment() with
//     direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
//
// The energy of the light node already contains the clouds above the camera, which is right for the
// aircraft and everything else with an ordinary material. World shaders replace that share by their own.
// light() is Godot's own shading (Burley or Lambert, Schlick-GGX) with that one factor added.
// Define DIRECT_SUN_WRAP for wrapped diffuse light.
// Protected project-original shader include (ADR-0015).
#ifndef DIRECT_SUN
#define DIRECT_SUN
#include "cloud_shadow_map.gdshaderinc"

varying vec2 direct_sun;

float sun_factor(vec3 world_pos) {
	return cloud_sun_share(world_pos) * cloud_sun_light.x;
}

void light() {
	vec3 light = LIGHT_COLOR * ATTENUATION;
	if (LIGHT_IS_DIRECTIONAL) {
		light *= direct_sun.x;
	}
	float ndl_signed = dot(NORMAL, LIGHT);
	float ndl = clamp(ndl_signed, 0.0, 1.0);
	float ndv = max(dot(NORMAL, VIEW), 1e-4);
	vec3 h = normalize(VIEW + LIGHT);
	float ndh = clamp(dot(NORMAL, h), 0.0, 1.0);
	float ldh = clamp(dot(LIGHT, h), 0.0, 1.0);
	const float INV_PI = 0.318309886;
#ifdef DIRECT_SUN_WRAP
	float diffuse = max(0.0, (ndl_signed + ROUGHNESS) / ((1.0 + ROUGHNESS) * (1.0 + ROUGHNESS))) * INV_PI;
#else
	float fd90 = 2.0 * ldh * ldh * ROUGHNESS - 0.5;
	float v5 = 1.0 - ndv;
	float l5 = 1.0 - ndl;
	float v2 = v5 * v5;
	float l2 = l5 * l5;
	float diffuse = INV_PI * (1.0 + fd90 * v2 * v2 * v5) * (1.0 + fd90 * l2 * l2 * l5) * ndl;
#endif
	DIFFUSE_LIGHT += light * (diffuse + (INV_PI - min(diffuse, INV_PI)) * BACKLIGHT);

	float alpha = max(ROUGHNESS * ROUGHNESS, 1e-3);
	float a = ndh * alpha;
	float k = alpha / (1.0 - ndh * ndh + a * a);
	float d = k * k * INV_PI;
	float g = 0.5 / mix(2.0 * ndl * ndv, ndl + ndv, alpha);
	vec3 f0 = mix(vec3(0.16 * direct_sun.y * direct_sun.y), ALBEDO, METALLIC);
	float f90 = clamp(dot(f0, vec3(16.5)), METALLIC, 1.0);
	float f = 1.0 - ldh;
	float f2 = f * f;
	SPECULAR_LIGHT += light * SPECULAR_AMOUNT * (ndl * d * g) * (f0 + (f90 - f0) * f2 * f2 * f);
}
#endif
