// Physical low-sun / Rayleigh-Mie sky shader for Iron Skies.
// Protected project-original shader (ADR-0015).
//
// At midday (low_sun_weight == 0.0), reproduces Godot's ProceduralSkyMaterial gradient
// and sun disc closely so high-sun captures remain visually invariant. Below ~24 deg
// solar elevation, introduces a physically layered Rayleigh twilight-blue upper sky
// over a tight warm golden-apricot Mie horizon belt, with an incandescent warm-gold
// solar core and soft aureole. Also renders a physically shaded lunar disc, lunar
// atmospheric halo, subtle zenith twilight starfield twinkle when night_weight > 0, and
// high-latitude northern Aurora Borealis curtains when aurora_strength > 0.001.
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

uniform float aurora_strength : hint_range(0.0, 1.0) = 0.0;
uniform float aurora_oval : hint_range(0.0, 1.0) = 0.0;
uniform float aurora_moon_glare : hint_range(0.0, 1.0) = 0.0;
uniform float aurora_time = 0.0;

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

float aurora_hash21(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float aurora_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = aurora_hash21(i);
    float b = aurora_hash21(i + vec2(1.0, 0.0));
    float c = aurora_hash21(i + vec2(0.0, 1.0));
    float d = aurora_hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// High-altitude curved atmospheric shell (~105..235 km) Aurora Borealis curtains.
// Only invoked when aurora_strength > 0.001 so latitudes < 55 deg N and daytime/twilight
// incur zero extra ALU.
vec3 sample_aurora_curtains(vec3 dir, float moon_dot) {
    float y = dir.y;
    if (y <= 0.015) {
        return vec3(0.0);
    }

    float horizon_fade = smoothstep(0.02, 0.16, y);
    float north_az = -dir.z;
    float north_env = smoothstep(-0.32 - 0.18 * aurora_oval, 0.22 - 0.08 * aurora_oval, north_az);
    if (north_env <= 0.001) {
        return vec3(0.0);
    }

    float moon_att = 1.0 - 0.45 * pow(max(moon_dot, 0.0), 5.0) * aurora_moon_glare;

    // Periodic Alfvén-wave phase terms (integer multiples of 0.01 rad/s -> seamless at 200*PI).
    float s1 = sin(aurora_time * 0.07);
    float c1 = cos(aurora_time * 0.05);
    float s2 = sin(aurora_time * 0.13 + 1.1);
    float s3 = sin(aurora_time * 0.23 + 2.4);

    float y2 = y * y;
    float oval_shift = mix(1.75, 0.0, aurora_oval);

    // Authentic auroral emission lines: 557.7 nm OI emerald green lower curtain grading
    // upward through soft teal into faint 630.0 nm OI violet-crimson upper tips.
    vec3 col_emerald = vec3(0.09, 0.90, 0.44);
    vec3 col_teal = vec3(0.07, 0.68, 0.56);
    vec3 col_violet = vec3(0.72, 0.14, 0.56);

    vec3 accum = vec3(0.0);
    for (int i = 0; i < 12; i++) {
        float u = (float(i) + 0.5) / 12.0;
        // Concentric spherical shell altitude normalized by Earth radius (~102..245 km).
        float h = mix(0.0160, 0.0385, u);
        float t_shell = sqrt(y2 + 2.0 * h + h * h) - y;
        // Horizontal footprint on the shell in 100-km units (+X east, +Y north).
        vec2 q = vec2(dir.x, -dir.z) * (t_shell * 63.71);
        float dist_fade = smoothstep(14.0, 4.5, length(q));
        if (dist_fade <= 0.001) {
            continue;
        }

        // Gentle ~10 deg geomagnetic oval inclination + subtle magnetic field-line dip.
        vec2 mag = vec2(q.x * 0.985 - q.y * 0.174, q.x * 0.174 + q.y * 0.985);
        float ny = mag.y - oval_shift - u * 0.14;

        float n_large = aurora_noise(vec2(mag.x * 0.28 + s1 * 0.40, ny * 0.22 + c1 * 0.30));
        float n_med = aurora_noise(vec2(mag.x * 0.62 - s2 * 0.35 + n_large * 1.10, ny * 0.46 + s1 * 0.20));
        float fold = ny
            + (n_large - 0.5) * 2.05
            + (n_med - 0.5) * 0.80
            + 0.40 * sin(mag.x * 0.42 + 0.55 + s1 * 0.55);

        // Soft, continuously overlapping magnetic curtain ribbons (zero slice stepping).
        float d1 = abs(fold - 2.65);
        float r1 = exp(-d1 * d1 * 3.6);
        float d2 = abs(fold - 4.85);
        float r2 = exp(-d2 * d2 * 2.8) * 0.65;
        float d3 = abs(fold - 1.20);
        float r3 = exp(-d3 * d3 * 4.4) * (0.36 * aurora_oval);
        float ribbon = r1 + r2 + r3;
        if (ribbon <= 0.002) {
            continue;
        }

        float arc_var = 0.20 + 0.80 * smoothstep(
            0.22, 0.86, aurora_noise(vec2(mag.x * 0.36 + c1 * 0.28, fold * 0.26)));

        // Organic, non-periodic vertical shimmering ray pillars coherent across altitude slices.
        float ray_x = mag.x * 3.2 + n_med * 1.8 + sin(mag.x * 1.3 + s3 * 0.55) * 0.35;
        float ray_lo = aurora_noise(vec2(ray_x, ny * 0.18 + s2 * 0.18));
        float ray_hi = aurora_noise(vec2(ray_x * 2.15 + 7.3, ny * 0.24 - s3 * 0.22));
        float rays = 0.46 + 0.72 * pow(clamp(ray_lo * 0.62 + ray_hi * 0.38, 0.0, 1.0), 1.30);

        // Physical vertical emission profile: crisp 557.7 nm emerald lower edge rising
        // smoothly into diffuse 630.0 nm crimson-violet upper curtain tips.
        float lower_env = smoothstep(0.0, 0.10, u) * exp(-max(u - 0.10, 0.0) * 4.0);
        float mid_env = smoothstep(0.08, 0.28, u) * exp(-max(u - 0.24, 0.0) * 2.8) * 0.50;
        float upper_env = smoothstep(0.32, 0.66, u) * (1.0 - smoothstep(0.76, 1.0, u)) * 0.48;
        vec3 slice_emission = col_emerald * lower_env
            + col_teal * mid_env
            + col_violet * upper_env;

        accum += slice_emission * (ribbon * arc_var * rays * dist_fade);
    }

    return accum * (0.115 * aurora_strength * horizon_fade * north_env * moon_att);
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

    // High-latitude northern Aurora Borealis curtains (zero extra ALU below 55 deg N or day/twilight).
    if (aurora_strength > 0.001) {
        sky += sample_aurora_curtains(EYEDIR, moon_dot);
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
