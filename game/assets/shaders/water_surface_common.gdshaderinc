// Shared stochastic wave-patch sampling and organic wind-gust / slick fields for
// sea (water_plane.gdshader) and inland lake/river (river.gdshader) water surfaces.
// Protected project-original shader include (ADR-0015 / LICENSE-ASSETS.md).
#ifndef WATER_SURFACE_COMMON_GD_INCLUDED
#define WATER_SURFACE_COMMON_GD_INCLUDED

// Non-harmonic ~37 deg rotation matrix to break axis-aligned noise grid bias across octaves.
const mat2 WS_ROT37 = mat2(vec2(0.7986355, 0.6018150), vec2(-0.6018150, 0.7986355));

float ws_hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 ws_hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float ws_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    vec2 i0 = mod(i, 2048.0);
    vec2 i1 = mod(i + vec2(1.0, 0.0), 2048.0);
    vec2 i2 = mod(i + vec2(0.0, 1.0), 2048.0);
    vec2 i3 = mod(i + vec2(1.0, 1.0), 2048.0);
    return mix(
        mix(ws_hash12(i0), ws_hash12(i1), u.x),
        mix(ws_hash12(i2), ws_hash12(i3), u.x),
        u.y);
}

float ws_fbm2(vec2 p) {
    float n0 = ws_noise(p);
    float n1 = ws_noise(WS_ROT37 * (p * 2.07) + vec2(13.7, 7.3));
    return n0 * 0.65 + n1 * 0.35;
}

// Organic macro wind-gust patches ("cat's paws"), meandering calm slicks, moving wave-packet
// groups, and low-frequency water-body mottling. Uses 7 ALU noise lookups and zero texture taps.
// Returns vec4(gust_amp, calm_slick, wave_group, body_mottle) and outputs a domain swirl in [-0.5, 0.5]^2.
vec4 ws_wind_patches(
    vec2 wp_pos,
    vec2 w_across,
    vec2 w_flow,
    float w_time,
    float w_speed,
    out vec2 swirl_out
) {
    vec2 pw = vec2(dot(wp_pos, w_across), dot(wp_pos, w_flow));
    float s1 = ws_noise(wp_pos * 0.00072 + vec2(3.1, 7.4));
    float s2 = ws_noise(wp_pos * 0.00083 + vec2(19.7, 2.3));
    vec2 swirl = vec2(s1, s2) - 0.5;
    swirl_out = swirl;

    // Turbulent wind-gust patches elongated gently along wind and curved by macro swirl.
    float g1 = ws_noise(pw * vec2(0.0033, 0.00145) + swirl * vec2(1.95, 1.35) - vec2(0.0, w_time * 0.0045));
    float g2 = ws_noise(WS_ROT37 * (pw * vec2(0.0073, 0.0032) + swirl * 1.15)
        + vec2(11.3, 5.7) - vec2(0.0, w_time * 0.0075));
    float gust_raw = clamp(g1 * 0.55 + g2 * 0.25 + s1 * 0.20, 0.0, 1.0);
    float gust_amp = mix(0.46, 1.56, smoothstep(0.15, 0.85, gust_raw));

    // Organic meandering calm slicks / wind-shadow pools (prominent in light-to-moderate winds).
    float slick_n = ws_noise(pw * vec2(0.0024, 0.00105) + swirl * vec2(2.35, 1.85) + vec2(47.2, 11.8));
    float slick_mix = slick_n * 0.70 + (1.0 - g1) * 0.30;
    float calm_slick = smoothstep(0.63, 0.86, slick_mix) * (1.0 - smoothstep(8.0, 16.5, w_speed) * 0.78);

    // Moving wave-group amplitude modulation (replaces regular 1D sine stripes).
    float wg_n = ws_noise(WS_ROT37 * (pw * vec2(0.0056, 0.0040) + swirl * 0.85)
        - vec2(0.0, w_time * 0.013) + vec2(-8.4, 15.2));
    float wave_group = mix(0.55, 1.46, smoothstep(0.15, 0.85, wg_n * 0.72 + g2 * 0.28));

    // Very low-frequency organic water-body colour/turbidity mottling (~550-2000 m eddies).
    float bm_n = ws_noise(WS_ROT37 * (wp_pos * 0.00145 + swirl * 0.75) + vec2(-23.5, 41.7));
    float body_mottle = clamp(bm_n * 0.65 + s2 * 0.35, 0.0, 1.0);

    return vec4(gust_amp, calm_slick, wave_group, body_mottle);
}

// Variance-preserving C1 stochastic normal-map sampler on an exact nearly-equilateral
// triangular lattice (e1 = (cell_x, 0), e2 = (0.5*cell_x, 0.875*cell_x), cell_x a multiple of 8).
// Each lattice vertex applies an independent random UV phase offset and heading spread around
// `flow`, completely eliminating periodic carpet tiling at all altitudes while preserving
// sub-millimetre float32 precision across continental coordinates and continuous mip gradients.
vec2 ws_sample_stochastic(
    sampler2D tex,
    vec2 p_local,
    vec2 p_origin,
    vec2 dpdx,
    vec2 dpdy,
    vec2 w_across,
    vec2 w_flow,
    float tile_period,
    float cell_x,
    float drift_dist,
    float angle_spread,
    float seed_offset
) {
    float half_x = cell_x * 0.5;
    float cell_y = cell_x * 0.875;

    float v_orig_i = floor(p_origin.y / cell_y);
    float v_orig_rem = p_origin.y - v_orig_i * cell_y;
    float v_loc = (p_local.y + v_orig_rem) / cell_y;
    float v_cell = floor(v_loc);
    float jv = v_orig_i + v_cell;
    float fv = v_loc - v_cell;

    float x_shift_orig = p_origin.x - half_x * v_orig_i;
    float u_orig_i = floor(x_shift_orig / cell_x);
    float u_orig_rem = x_shift_orig - u_orig_i * cell_x;
    float u_loc = (p_local.x - half_x * v_loc + u_orig_rem) / cell_x;
    float u_cell = floor(u_loc);
    float iu = u_orig_i + u_cell;
    float fu = u_loc - u_cell;

    vec2 e1 = vec2(cell_x, 0.0);
    vec2 e2 = vec2(half_x, cell_y);

    vec2 id0, id1, id2;
    vec3 w;
    vec2 d0, d1, d2;
    if (fu + fv <= 1.0) {
        id0 = vec2(iu, jv);
        id1 = vec2(iu + 1.0, jv);
        id2 = vec2(iu, jv + 1.0);
        w = vec3(1.0 - fu - fv, fu, fv);
        d0 = fu * e1 + fv * e2;
        d1 = (fu - 1.0) * e1 + fv * e2;
        d2 = fu * e1 + (fv - 1.0) * e2;
    } else {
        id0 = vec2(iu + 1.0, jv + 1.0);
        id1 = vec2(iu + 1.0, jv);
        id2 = vec2(iu, jv + 1.0);
        w = vec3(fu + fv - 1.0, 1.0 - fv, 1.0 - fu);
        d0 = (fu - 1.0) * e1 + (fv - 1.0) * e2;
        d1 = (fu - 1.0) * e1 + fv * e2;
        d2 = fu * e1 + (fv - 1.0) * e2;
    }

    vec3 sw = w * w;
    sw *= inversesqrt(max(dot(sw, sw), 1e-6));

    float inv_period = 1.0 / tile_period;
    vec2 slope_sum = vec2(0.0);

    if (sw.x > 0.001) {
        vec2 wid = mod(id0, 2048.0);
        vec2 off = ws_hash22(wid + vec2(seed_offset, seed_offset * 1.37));
        float ang = (ws_hash12(wid + vec2(seed_offset * 2.13 + 7.1, 13.7)) - 0.5) * (2.0 * angle_spread);
        float c = cos(ang);
        float s = sin(ang);
        vec2 f_i = w_flow * c + w_across * s;
        vec2 a_i = w_across * c - w_flow * s;
        vec2 uv = vec2(dot(d0, a_i), dot(d0, f_i) - drift_dist) * inv_period + off;
        vec2 duvx = vec2(dot(dpdx, a_i), dot(dpdx, f_i)) * inv_period;
        vec2 duvy = vec2(dot(dpdy, a_i), dot(dpdy, f_i)) * inv_period;
        vec2 n = textureGrad(tex, uv, duvx, duvy).xy * 2.0 - 1.0;
        slope_sum += (a_i * n.x + f_i * n.y) * sw.x;
    }
    if (sw.y > 0.001) {
        vec2 wid = mod(id1, 2048.0);
        vec2 off = ws_hash22(wid + vec2(seed_offset, seed_offset * 1.37));
        float ang = (ws_hash12(wid + vec2(seed_offset * 2.13 + 7.1, 13.7)) - 0.5) * (2.0 * angle_spread);
        float c = cos(ang);
        float s = sin(ang);
        vec2 f_i = w_flow * c + w_across * s;
        vec2 a_i = w_across * c - w_flow * s;
        vec2 uv = vec2(dot(d1, a_i), dot(d1, f_i) - drift_dist) * inv_period + off;
        vec2 duvx = vec2(dot(dpdx, a_i), dot(dpdx, f_i)) * inv_period;
        vec2 duvy = vec2(dot(dpdy, a_i), dot(dpdy, f_i)) * inv_period;
        vec2 n = textureGrad(tex, uv, duvx, duvy).xy * 2.0 - 1.0;
        slope_sum += (a_i * n.x + f_i * n.y) * sw.y;
    }
    if (sw.z > 0.001) {
        vec2 wid = mod(id2, 2048.0);
        vec2 off = ws_hash22(wid + vec2(seed_offset, seed_offset * 1.37));
        float ang = (ws_hash12(wid + vec2(seed_offset * 2.13 + 7.1, 13.7)) - 0.5) * (2.0 * angle_spread);
        float c = cos(ang);
        float s = sin(ang);
        vec2 f_i = w_flow * c + w_across * s;
        vec2 a_i = w_across * c - w_flow * s;
        vec2 uv = vec2(dot(d2, a_i), dot(d2, f_i) - drift_dist) * inv_period + off;
        vec2 duvx = vec2(dot(dpdx, a_i), dot(dpdx, f_i)) * inv_period;
        vec2 duvy = vec2(dot(dpdy, a_i), dot(dpdy, f_i)) * inv_period;
        vec2 n = textureGrad(tex, uv, duvx, duvy).xy * 2.0 - 1.0;
        slope_sum += (a_i * n.x + f_i * n.y) * sw.z;
    }

    return slope_sum;
}

#endif
