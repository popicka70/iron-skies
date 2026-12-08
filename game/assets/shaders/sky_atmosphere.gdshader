// Physical low-sun / Rayleigh-Mie sky shader for Iron Skies.
// Protected project-original shader (ADR-0015).
//
// At midday (low_sun_weight == 0.0), reproduces Godot's ProceduralSkyMaterial gradient
// and sun disc closely so high-sun captures remain visually invariant. Below ~24 deg
// solar elevation, introduces a physically layered Rayleigh twilight-blue upper sky
// over a tight warm golden-apricot Mie horizon belt, with an incandescent warm-gold
// solar core and soft aureole. Also renders a physically shaded lunar disc, lunar
// atmospheric halo, and subtle zenith twilight starfield twinkle when night_weight > 0.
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
uniform vec3 sun_dir = vec3(-0.426, 0.669, 0.609);

uniform vec3 moon_dir = vec3(0.350, 0.410, -0.842);
uniform float moon_angular_radius : hint_range(0.002, 0.05) = 0.011;
uniform float moon_illumination : hint_range(0.0, 1.0) = 0.85;
uniform vec3 moon_disc_color : source_color = vec3(0.84, 0.90, 1.00);

uniform float low_sun_weight : hint_range(0.0, 1.0) = 0.0;
uniform float night_weight : hint_range(0.0, 1.0) = 0.0;
uniform float overcast_weight : hint_range(0.0, 1.0) = 0.0;
uniform float lightning_flash : hint_range(0.0, 1.0) = 0.0;
uniform float time_sec = 0.0;

vec3 star_hash33(vec3 p) {
    vec3 q = vec3(
        dot(p, vec3(127.1, 311.7, 74.7)),
        dot(p, vec3(269.5, 183.3, 246.1)),
        dot(p, vec3(113.5, 271.9, 124.6))
    );
    return fract(sin(q) * 43758.5453123);
}

vec3 sample_star_layer(vec3 dir, float scale, float threshold, float moon_dot, float t_sec) {
    vec3 grid = floor(dir * scale);
    vec3 h = star_hash33(grid);
    if (h.x < threshold) {
        return vec3(0.0);
    }

    vec3 center = normalize(grid + 0.18 + 0.64 * h);
    float dist = length(dir - center) * scale;
    float radius = mix(0.045, 0.088, (h.x - threshold) / max(1.0 - threshold, 1e-4));
    float pinpoint = 1.0 - smoothstep(radius * 0.25, radius, dist);
    if (pinpoint <= 0.001) {
        return vec3(0.0);
    }

    float mag = pow((h.x - threshold) / max(1.0 - threshold, 1e-4), 1.4);
    float twinkle = 0.78 + 0.22 * sin(t_sec * (1.8 + 1.6 * h.y) + h.y * 62.83185);
    float moon_glare_att = 1.0 - 0.60 * pow(max(moon_dot, 0.0), 10.0) * moon_illumination;
    vec3 tint = mix(vec3(0.78, 0.86, 1.00), vec3(1.00, 0.90, 0.76), h.z);
    return tint * pinpoint * (0.25 + 0.95 * mag) * twinkle * moon_glare_att;
}

void sky() {
    float v_angle = acos(clamp(EYEDIR.y, -1.0, 1.0));
    float c = 1.0 - v_angle / (PI * 0.5);
    float twilight_fade = 1.0 - night_weight;
    float solar_glow = low_sun_weight * twilight_fade * (1.0 - overcast_weight * 0.85);

    vec3 s_dir = normalize(sun_dir);
    vec3 m_dir = normalize(moon_dir);

    // Azimuthal horizon colour: warm golden-amber toward the sun, peach-gold across the
    // flanks, and cool dusty twilight slate-blue opposite the sun.
    vec3 horizon_col = sky_horizon_color;
    if (low_sun_weight > 0.001) {
        vec2 eye_h = EYEDIR.xz;
        vec2 sun_h = s_dir.xz;
        float eye_len = length(eye_h);
        float sun_len = length(sun_h);
        float cos_az = (eye_len > 1e-4 && sun_len > 1e-4)
            ? dot(eye_h / eye_len, sun_h / sun_len)
            : 0.0;
        float solar_w = smoothstep(-0.35, 0.92, cos_az);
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

    // Subtle Rayleigh zenith twilight deepening & starfield twinkle at dusk/night.
    float moon_dot = clamp(dot(m_dir, EYEDIR), -1.0, 1.0);
    if (night_weight > 0.01 && EYEDIR.y > 0.01 && overcast_weight < 0.96) {
        float star_vis = smoothstep(0.18, 0.95, night_weight)
            * smoothstep(0.015, 0.28, EYEDIR.y)
            * (1.0 - overcast_weight * 0.96);
        if (star_vis > 0.001) {
            vec3 stars = sample_star_layer(EYEDIR, 155.0, 0.940, moon_dot, time_sec) * 0.70
                + sample_star_layer(EYEDIR, 72.0, 0.965, moon_dot, time_sec) * 1.10;
            sky += stars * star_vis;
        }
    }

    // Solar Mie forward-scattering glow and luminous sun disc.
    vec3 horizon_sky = horizon_col;
    float sun_dot = clamp(dot(s_dir, EYEDIR), -1.0, 1.0);
    float sun_angle = acos(sun_dot);
    float sun_vis = 1.0 - overcast_weight * 0.92;

    if (solar_glow > 0.001) {
        float elev_band = exp(-pow(max(EYEDIR.y, 0.0) / 0.16, 1.5));
        float mie_broad = pow(max(sun_dot, 0.0), 3.0) * 0.38 + pow(max(sun_dot, 0.0), 14.0) * 0.60;
        float mie_corona = pow(max(sun_dot, 0.0), 110.0) * 1.45;
        sky += sky_solar_horizon_color * elev_band * mie_broad * solar_glow * 0.80;
        sky += sun_disc_color * mie_corona * solar_glow * 1.10;

        // Exact horizon-level Mie glow for seamless continuity across the curved-horizon dip.
        float h_len = length(EYEDIR.xz);
        vec3 h_dir = h_len > 1e-4 ? vec3(EYEDIR.x / h_len, 0.0, EYEDIR.z / h_len) : vec3(0.0, 0.0, 1.0);
        float sun_dot_h = clamp(dot(s_dir, h_dir), 0.0, 1.0);
        float mie_broad_h = pow(sun_dot_h, 3.0) * 0.38 + pow(sun_dot_h, 14.0) * 0.60;
        float mie_corona_h = pow(sun_dot_h, 110.0) * 1.45;
        horizon_sky += sky_solar_horizon_color * mie_broad_h * solar_glow * 0.80;
        horizon_sky += sun_disc_color * mie_corona_h * solar_glow * 1.10;
    }

    // Crisp HDR solar disc while sun is near/above the horizon, veiled under overcast.
    float sun_above = smoothstep(-0.025, 0.008, s_dir.y) * smoothstep(-0.015, 0.005, EYEDIR.y);
    if (sun_above > 0.001 && night_weight < 0.95) {
        float sun_radius = LIGHT0_ENABLED ? max(LIGHT0_SIZE, 0.011) : 0.011;
        float disc_edge = (1.0 - smoothstep(sun_radius * 0.72, sun_radius * 1.15, sun_angle))
            * sun_vis * sun_above * twilight_fade;
        vec3 active_light_col = LIGHT0_ENABLED ? LIGHT0_COLOR * LIGHT0_ENERGY : sun_disc_color * 1.4;
        vec3 solar_core = mix(active_light_col, sun_disc_color * 4.5, low_sun_weight);
        if (low_sun_weight > 0.001) {
            sky = max(sky, mix(sky, solar_core, disc_edge));
        } else if (sun_angle < sun_radius) {
            sky = mix(sky, active_light_col, sun_vis * sun_above);
        } else if (sun_angle < sun_angle_max) {
            float c2 = (sun_angle - sun_radius) / max(sun_angle_max - sun_radius, 1e-4);
            float disc_mix = clamp(1.0 - pow(1.0 - c2, 1.0 / sun_curve), 0.0, 1.0);
            sky = mix(sky, mix(active_light_col, sky, disc_mix), sun_vis * sun_above);
        }
    }

    // Physical lunar Rayleigh/Mie halo and 3D phase-shaded moon disc.
    float moon_above = smoothstep(-0.04, 0.01, m_dir.y);
    if (moon_above > 0.001 && (night_weight > 0.01 || low_sun_weight > 0.01)) {
        float moon_phase_vis = 0.15 + 0.85 * moon_illumination;
        if (night_weight > 0.01) {
            float halo_elev = exp(-pow(max(EYEDIR.y - m_dir.y, 0.0) / 0.35, 1.4));
            float moon_halo = (pow(max(moon_dot, 0.0), 16.0) * 0.024 * halo_elev
                + pow(max(moon_dot, 0.0), 84.0) * 0.075)
                * night_weight * moon_phase_vis * moon_above * (1.0 - overcast_weight * 0.85);
            sky += moon_disc_color * moon_halo;

            float h_len_m = length(EYEDIR.xz);
            vec3 h_dir_m = h_len_m > 1e-4 ? vec3(EYEDIR.x / h_len_m, 0.0, EYEDIR.z / h_len_m) : vec3(0.0, 0.0, 1.0);
            float moon_dot_h = clamp(dot(m_dir, h_dir_m), 0.0, 1.0);
            float moon_halo_h = (pow(moon_dot_h, 16.0) * 0.024 + pow(moon_dot_h, 84.0) * 0.075)
                * night_weight * moon_phase_vis * moon_above * (1.0 - overcast_weight * 0.85);
            horizon_sky += moon_disc_color * moon_halo_h;
        }

        float moon_angle = acos(moon_dot);
        float moon_vis = (1.0 - overcast_weight * 0.94) * moon_above * smoothstep(-0.015, 0.008, EYEDIR.y);
        if (moon_angle < moon_angular_radius * 1.12 && moon_vis > 0.001) {
            vec3 up_ref = abs(m_dir.y) < 0.99 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
            vec3 m_right = normalize(cross(up_ref, m_dir));
            vec3 m_up = cross(m_dir, m_right);
            vec2 disc_uv = vec2(dot(EYEDIR, m_right), dot(EYEDIR, m_up)) / moon_angular_radius;
            float r2 = dot(disc_uv, disc_uv);
            float nz = sqrt(max(0.0, 1.0 - r2));
            vec3 n_world = normalize(m_right * disc_uv.x + m_up * disc_uv.y - m_dir * nz);

            float maria = 0.82 + 0.18 * sin(disc_uv.x * 4.7 + 0.8 * cos(disc_uv.y * 3.9))
                * cos(disc_uv.y * 4.1 - 0.6 * sin(disc_uv.x * 3.2));
            float ndl = dot(n_world, s_dir);
            float phase_lit = smoothstep(-0.04, 0.14, ndl) * pow(max(ndl, 0.04), 0.42);
            float limb = pow(max(nz, 0.04), 0.22);
            float earthshine = 0.022 * night_weight;
            float moon_hdr = mix(0.75, 1.55, night_weight);
            vec3 moon_col = moon_disc_color * maria * limb
                * (earthshine + phase_lit * (0.28 + 0.72 * moon_illumination)) * moon_hdr;

            float edge_aa = (1.0 - smoothstep(moon_angular_radius * 0.84, moon_angular_radius * 1.06, moon_angle))
                * moon_vis;
            sky = mix(sky, max(sky, moon_col), edge_aa);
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
