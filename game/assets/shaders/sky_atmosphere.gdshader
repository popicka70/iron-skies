// Physical low-sun / Rayleigh-Mie sky shader for Iron Skies.
// Protected project-original shader (ADR-0015).
//
// At midday (low_sun_weight == 0.0), reproduces Godot's ProceduralSkyMaterial gradient
// and sun disc closely so high-sun captures remain visually invariant. Below ~24 deg
// solar elevation, introduces a physically layered Rayleigh twilight-blue upper sky
// over a tight warm golden-apricot Mie horizon belt, with an incandescent warm-gold
// solar core and soft aureole. Godot uses this shader directly to build the IBL
// Radiance Cubemap for ambient light and PBR reflections.
shader_type sky;
render_mode use_half_res_pass;

uniform vec3 sky_top_color : source_color = vec3(0.15, 0.32, 0.62);
uniform vec3 sky_horizon_color : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_solar_horizon_color : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_antisolar_horizon_color : source_color = vec3(0.68, 0.76, 0.84);
uniform float sky_curve : hint_range(0.01, 2.0) = 0.15;

uniform vec3 ground_bottom_color : source_color = vec3(0.34, 0.34, 0.33);
uniform vec3 ground_horizon_color : source_color = vec3(0.50, 0.53, 0.56);
uniform float ground_curve : hint_range(0.01, 2.0) = 0.02;

uniform vec3 sun_disc_color : source_color = vec3(1.0, 0.94, 0.82);
uniform float sun_angle_max = 0.5235988; // 30 deg in radians
uniform float sun_curve = 0.12;
uniform float low_sun_weight : hint_range(0.0, 1.0) = 0.0;
uniform float night_weight : hint_range(0.0, 1.0) = 0.0;
uniform float overcast_weight : hint_range(0.0, 1.0) = 0.0;
uniform float lightning_flash : hint_range(0.0, 1.0) = 0.0;

void sky() {
    float v_angle = acos(clamp(EYEDIR.y, -1.0, 1.0));
    float c = 1.0 - v_angle / (PI * 0.5);
    float twilight_fade = 1.0 - night_weight;
    float solar_glow = low_sun_weight * twilight_fade * (1.0 - overcast_weight * 0.85);

    // Azimuthal horizon colour: warm golden-amber toward the sun, peach-gold across the
    // flanks, and cool dusty twilight slate-blue opposite the sun.
    vec3 horizon_col = sky_horizon_color;
    float solar_w = 0.5;
    if (low_sun_weight > 0.001 && LIGHT0_ENABLED) {
        vec2 eye_h = EYEDIR.xz;
        vec2 sun_h = LIGHT0_DIRECTION.xz;
        float eye_len = length(eye_h);
        float sun_len = length(sun_h);
        float cos_az = (eye_len > 1e-4 && sun_len > 1e-4)
            ? dot(eye_h / eye_len, sun_h / sun_len)
            : 0.0;
        solar_w = smoothstep(-0.35, 0.92, cos_az);
        float anti_w = smoothstep(0.10, -0.85, cos_az);
        horizon_col = mix(sky_horizon_color, sky_solar_horizon_color, solar_w * 0.85);
        horizon_col = mix(horizon_col, sky_antisolar_horizon_color, anti_w * 0.80);
    }

    // Keep the vertical Rayleigh transition tight so the upper sky stays crisp cobalt/twilight
    // blue while warm golden-apricot light hugs the lower 0..16 deg horizon band.
    float eff_curve = mix(sky_curve, 0.135, low_sun_weight);
    float zenith_t = clamp(1.0 - pow(1.0 - clamp(c, 0.0, 1.0), 1.0 / eff_curve), 0.0, 1.0);
    // Clean pale-blue mid-sky bridge avoids muddy brown between orange horizon and blue zenith.
    vec3 mid_sky = mix(sky_top_color * vec3(1.35, 1.45, 1.38) + vec3(0.08, 0.09, 0.10) * twilight_fade, horizon_col, 0.35);
    float mid_band = sin(zenith_t * PI) * solar_glow * 0.42;
    vec3 sky = mix(horizon_col, sky_top_color, zenith_t);
    sky = mix(sky, mid_sky, mid_band);

    // Solar Mie forward-scattering glow and luminous sun/moon disc.
    vec3 horizon_sky = horizon_col;
    if (LIGHT0_ENABLED) {
        float sun_dot = clamp(dot(LIGHT0_DIRECTION, EYEDIR), -1.0, 1.0);
        float sun_angle = acos(sun_dot);

        if (solar_glow > 0.001) {
            float elev_band = exp(-pow(max(EYEDIR.y, 0.0) / 0.16, 1.5));
            float mie_broad = pow(max(sun_dot, 0.0), 3.0) * 0.38 + pow(max(sun_dot, 0.0), 14.0) * 0.60;
            float mie_corona = pow(max(sun_dot, 0.0), 110.0) * 1.45;
            sky += sky_solar_horizon_color * elev_band * mie_broad * solar_glow * 0.80;
            sky += sun_disc_color * mie_corona * solar_glow * 1.10;

            // Exact horizon-level Mie glow for seamless continuity across the curved-horizon dip.
            float h_len = length(EYEDIR.xz);
            vec3 h_dir = h_len > 1e-4 ? vec3(EYEDIR.x / h_len, 0.0, EYEDIR.z / h_len) : vec3(0.0, 0.0, 1.0);
            float sun_dot_h = clamp(dot(LIGHT0_DIRECTION, h_dir), 0.0, 1.0);
            float mie_broad_h = pow(sun_dot_h, 3.0) * 0.38 + pow(sun_dot_h, 14.0) * 0.60;
            float mie_corona_h = pow(sun_dot_h, 110.0) * 1.45;
            horizon_sky += sky_solar_horizon_color * mie_broad_h * solar_glow * 0.80;
            horizon_sky += sun_disc_color * mie_corona_h * solar_glow * 1.10;
        } else if (night_weight > 0.01) {
            // Subtle cool lunar halo around the moon at night.
            float moon_halo = pow(max(sun_dot, 0.0), 48.0) * 0.045 * night_weight;
            sky += sun_disc_color * moon_halo;
        }

        // Crisp HDR solar disc (or soft silver lunar disc at night), veiled under overcast.
        float disc_radius = mix(max(LIGHT0_SIZE, 0.011), 0.010, night_weight);
        float sun_vis = 1.0 - overcast_weight * 0.92;
        float disc_edge = (1.0 - smoothstep(disc_radius * 0.72, disc_radius * 1.15, sun_angle)) * sun_vis;
        vec3 solar_core = mix(LIGHT0_COLOR * LIGHT0_ENERGY, sun_disc_color * (5.2 * LIGHT0_ENERGY), low_sun_weight);
        vec3 lunar_core = sun_disc_color * (4.5 * LIGHT0_ENERGY + 0.35);
        vec3 core_hdr = mix(solar_core, lunar_core, night_weight);
        if (low_sun_weight > 0.001 || night_weight > 0.001) {
            sky = max(sky, mix(sky, core_hdr, disc_edge));
        } else if (sun_angle < LIGHT0_SIZE) {
            sky = mix(sky, LIGHT0_COLOR * LIGHT0_ENERGY, sun_vis);
        } else if (sun_angle < sun_angle_max) {
            float c2 = (sun_angle - LIGHT0_SIZE) / max(sun_angle_max - LIGHT0_SIZE, 1e-4);
            float disc_mix = clamp(1.0 - pow(1.0 - c2, 1.0 / sun_curve), 0.0, 1.0);
            sky = mix(sky, mix(LIGHT0_COLOR * LIGHT0_ENERGY, sky, disc_mix), sun_vis);
        }
    }

    if (lightning_flash > 0.001) {
        vec3 flash_glow = vec3(0.68, 0.80, 1.00) * lightning_flash;
        sky += flash_glow * (0.20 + 0.35 * clamp(EYEDIR.y, 0.0, 1.0));
        horizon_sky += flash_glow * 0.20;
    }

    // Below EYEDIR.y = 0, hold the exact azimuthal horizon sky across the Earth-curvature
    // dip band (0 down to -3.4 deg, covering altitudes up to ~11.5 km) so no dark/mismatched
    // ground-hemisphere skirt appears at the sea horizon or in FogAerialPerspective, then
    // transition smoothly to ground_bottom_color for deep underside IBL bounce.
    float dip_blend = smoothstep(-0.06, -0.35, EYEDIR.y);
    vec3 ground = mix(horizon_sky, ground_bottom_color, dip_blend);

    COLOR = mix(ground, sky, step(0.0, EYEDIR.y));
}
