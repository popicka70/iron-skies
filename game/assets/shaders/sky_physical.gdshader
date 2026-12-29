// Sky from the calculated atmosphere (spec 0075): sky table, sun disc, moon, stars and aurora.
// The background pass reads the tables every frame. The light that the scene receives from the sky is a
// cube map that the renderer refreshes only when a parameter here changes; SkyAtmosphereApplier changes
// "refresh" when the sky has moved on enough. Protected project-original shader (ADR-0015).
shader_type sky;

#include "atmosphere.gdshaderinc"
#include "cloud_shadow_map.gdshaderinc"
#include "sky_celestial.gdshaderinc"

global uniform float atmo_time;
global uniform float atmo_ice_haze;         // 1 in haze of ice crystals in hard frost

uniform vec3 sun_disc_light = vec3(1.4);   // linear, direct light of the sun
uniform float lightning_flash : hint_range(0.0, 1.0) = 0.0;
uniform float refresh = 0.0;

const float SUN_RADIUS = 0.0055;           // 0.0047 is exact; the rest is glare that a lens always adds
const float SUN_DISC_GAIN = 36.0;          // far below the true 46,000; enough to clip and to bloom

// Flat ice crystals float level and mirror a low sun into a pillar as wide as the sun, above and below it
// (spec 0086). Length and strength are estimates from photographs; the same formula stands in
// volumetric_clouds_raymarch.glsl for ice cloud.
float sun_pillar(vec3 dir, vec3 sun) {
    float low = smoothstep(0.14, 0.05, sun.y);
    vec2 side = vec2(length(dir.xz), length(sun.xz));
    if (low <= 0.0 || dot(dir.xz, sun.xz) <= 0.0) {
        return 0.0;
    }
    float across = (dir.x * sun.z - dir.z * sun.x) / (side.x * side.y) * 57.3 / 0.55;
    float along = abs(asin(dir.y) - asin(sun.y)) * 57.3;
    return low * exp(-across * across - along / 3.5);
}

void sky() {
    vec3 sky = atmo_sky(EYEDIR);

    if (AT_CUBEMAP_PASS) {
        // Reflect and light aircraft/world with the actual 3D overhead cloudscape when active
        // (spec 0084 step 11 / spec 0155); fall back to mean ceiling when clear or at night.
        float up = smoothstep(-0.02, 0.10, EYEDIR.y);
        if (cloud_sun_slope.w != 0.0) {
            vec4 dome = cloud_reflection_dome(EYEDIR);
            sky = sky * dome.a + dome.rgb;
        } else {
            sky = mix(sky, atmo_ceiling.rgb, atmo_ceiling.a * up);
        }
        sky += vec3(0.68, 0.80, 1.00) * lightning_flash * 0.35 * up;
        COLOR = sky + refresh * 0.0;
    } else {
        vec3 s_dir = atmo_sun.xyz;
        vec3 m_dir = normalize(moon_dir);
        float moon_dot = clamp(dot(m_dir, EYEDIR), -1.0, 1.0);
        float above = smoothstep(-0.03, 0.02, EYEDIR.y);

        if (night_weight > 0.01 && EYEDIR.y > 0.01) {
            float star_vis = smoothstep(0.18, 0.95, night_weight) * smoothstep(0.015, 0.28, EYEDIR.y);
            sky += (sample_star_layer(EYEDIR, 155.0, 0.940, moon_dot, atmo_time) * 0.70
                + sample_star_layer(EYEDIR, 72.0, 0.965, moon_dot, atmo_time) * 1.10) * star_vis;
        }
        if (aurora_strength > 0.001) {
            sky += sample_aurora_curtains(EYEDIR, moon_dot);
        }

        float sun_angle = acos(clamp(dot(s_dir, EYEDIR), -1.0, 1.0));
        if (sun_angle < SUN_RADIUS * 1.2) {
            // Limb darkening after Hestroffer and Magnan, one exponent for all colours.
            float rim = clamp(sun_angle / SUN_RADIUS, 0.0, 1.0);
            float limb = pow(max(1.0 - rim * rim, 1e-4), 0.25);
            float edge = 1.0 - smoothstep(0.92, 1.12, sun_angle / SUN_RADIUS);
            sky += sun_disc_light * (SUN_DISC_GAIN * limb * edge * above);
        }

        if (atmo_ice_haze > 0.0) {
            sky += sun_disc_light * (7.0 * atmo_ice_haze * above * sun_pillar(EYEDIR, s_dir));
        }

        float moon_angle = acos(moon_dot);
        float moon_vis = smoothstep(-0.04, 0.01, m_dir.y) * above;
        if (moon_angle < moon_angular_radius * 1.12 && moon_vis > 0.001) {
            float edge = (1.0 - smoothstep(moon_angular_radius * 0.84, moon_angular_radius * 1.06, moon_angle))
                * moon_vis;
            vec3 disc = moon_surface(EYEDIR, m_dir, s_dir) * mix(0.35, 1.0, night_weight);
            // By day the lit part adds to the blue air in front of it; the dark part shows only that air.
            sky += disc * edge;
        }

        if (lightning_flash > 0.001) {
            sky += vec3(0.68, 0.80, 1.00) * lightning_flash * (0.20 + 0.35 * clamp(EYEDIR.y, 0.0, 1.0));
        }
        COLOR = sky;
    }
}
