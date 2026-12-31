// River, canal and lake water (spec 0014 shading pass).
//
// Geometry provides two attributes per vertex:
//   UV.x  = local water width in metres (2 x distance to the bank)
//   UV.y  = estimated flow speed in metres/second (0 = still water)
//   UV2   = downstream velocity in world XZ (zero = use the wind)
//
// The surface is lit from two scrolling tiling normal maps, the procedural sky
// is reflected with a Fresnel term, the directional sun produces a glint, the
// opaque depth buffer gives the water depth used for colour and a soft shore,
// and far water fades to the orthophoto so it matches the photo imagery.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled,
    diffuse_burley, specular_disabled, fog_disabled;

uniform sampler2D normal_a : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D normal_b : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform sampler2D ortho_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec4 ortho_rect = vec4(-200000.0, -200000.0, 400000.0, 400000.0);
uniform float ortho_enabled = 0.0;
uniform float ortho_fade_start = 4500.0;
uniform float ortho_fade_end = 22000.0;

#include "river_light.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "volumetric_cloud_overlay.gdshaderinc"
#include "water_surface_common.gdshaderinc"


uniform vec2 wind_dir = vec2(-0.707, 0.707);
uniform float wind_speed = 2.5;

uniform float ripple_scale_a = 0.32;
uniform float ripple_scale_b = 0.09;
uniform float ripple_strength = 0.38;
uniform float surface_alpha = 0.90;
uniform float shore_fade_depth = 0.65;
uniform vec2 river_render_origin;
uniform bool globe_source = false;
instance uniform bool fade_to_bank_mask = false;
instance uniform bool mapped_surface = false;
uniform bool lod_debug = false;

// Night moonlight shimmer & storm rain surface effects (spec 0014).
// All active gains default to 0.0 so calm clear midday renders stay bit-identical.
uniform vec3 moon_direction = vec3(0.350, 0.410, -0.842);
uniform float moon_illumination = 0.0;
uniform vec3 moon_color : source_color = vec3(0.84, 0.90, 1.00);
uniform float moon_glint_gain = 0.0;
uniform float rain_dimple_strength = 0.0;
uniform float storm_darkening = 0.0;
uniform float lightning_water_flash = 0.0;
uniform float rain_ripple_time = 0.0;

varying vec3 world_pos;
varying vec3 world_normal;
varying vec3 bank_edges;
varying vec2 source_pos;

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(mod(i, 2048.0));
    float b = hash12(mod(i + vec2(1.0, 0.0), 2048.0));
    float c = hash12(mod(i + vec2(0.0, 1.0), 2048.0));
    float d = hash12(mod(i + vec2(1.0, 1.0), 2048.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

vec3 river_rain_ring_layer(vec2 pos, float cell_size, float rate, float t, float seed_bias) {
    vec2 g = pos / cell_size;
    vec2 base = floor(g - 0.5);
    vec2 slope_sum = vec2(0.0);
    float crown_sum = 0.0;
    for (int dy = 0; dy <= 1; dy++) {
        for (int dx = 0; dx <= 1; dx++) {
            vec2 cell = base + vec2(float(dx), float(dy));
            vec2 wcell = mod(cell, 2048.0);
            float phase_off = hash12(wcell + vec2(seed_bias, seed_bias * 1.73));
            float cycle = t * rate + phase_off * 6.0;
            float drop_id = floor(cycle);
            float age = fract(cycle);
            vec2 jitter = hash22(wcell + vec2(mod(drop_id, 512.0) * 1.37 + seed_bias, 7.13));
            vec2 center = cell + vec2(0.18) + jitter * 0.64;
            vec2 delta = g - center;
            float dist = length(delta);
            float radius = 0.06 + age * 0.54;
            float band = dist - radius;
            float env = exp(-band * band * 26.0)
                * (1.0 - age)
                * smoothstep(0.0, 0.06, age)
                * (1.0 - smoothstep(0.42, 0.64, dist));
            float ripple = sin(band * 22.0) * env;
            vec2 dir = dist > 1e-4 ? delta / dist : vec2(0.0);
            slope_sum += dir * ripple;
            float ring_crest = max(sin(band * 22.0), 0.0) * env * 0.50;
            float crown = (1.0 - smoothstep(0.015, 0.11, dist))
                * (1.0 - smoothstep(0.0, 0.14, age))
                * smoothstep(0.0, 0.025, age);
            crown_sum += crown + ring_crest;
        }
    }
    return vec3(slope_sum, min(crown_sum, 1.0));
}

// Multi-scale concentric raindrop splash dimples (< 1,600 m full, fading to 0 at 2,200 m).
vec3 river_rain_dimples(vec2 pos, float camera_distance, float t) {
    float master_fade = 1.0 - smoothstep(1600.0, 2200.0, camera_distance);
    if (master_fade <= 0.001) {
        return vec3(0.0);
    }
    vec3 acc = vec3(0.0);
    float w_fine = 1.0 - smoothstep(90.0, 280.0, camera_distance);
    if (w_fine > 0.001) {
        acc += river_rain_ring_layer(pos, 1.3, 1.85, t, 5.3) * (0.60 * w_fine);
    }
    float w_med = 1.0 - smoothstep(460.0, 1080.0, camera_distance);
    if (w_med > 0.001) {
        acc += river_rain_ring_layer(pos, 3.6, 1.35, t, 19.9) * (0.52 * w_med);
    }
    float w_broad = smoothstep(60.0, 220.0, camera_distance);
    if (w_broad > 0.001) {
        acc += river_rain_ring_layer(pos, 8.5, 0.98, t, 47.1) * (0.36 * w_broad);
    }
    return acc * master_fade;
}

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    bank_edges = CUSTOM0.xyz;
    source_pos = CUSTOM1.xy;
}

void fragment() {
    float horizontal = distance(CAMERA_POSITION_WORLD.xz, world_pos.xz);
    if (fade_to_bank_mask && horizontal >= 7800.0) {
        discard;
    }
    vec2 flow = UV2;
    float flow_length = length(flow);
    if (flow_length < 0.01) {
        flow = normalize(wind_dir + vec2(1e-5, 0.0));
    } else {
        flow /= flow_length;
    }
    vec2 wind_flow = normalize(wind_dir + vec2(1e-5, 0.0));
    vec2 wind_across = vec2(-wind_flow.y, wind_flow.x);
    float width = max(UV.x, 1.0);
    float speed = max(UV.y, 0.0);

    vec2 p_local = globe_source ? source_pos : world_pos.xz;
    vec2 p_origin = globe_source ? vec2(0.0) : river_render_origin;
    vec2 p = p_local + p_origin;
    // Continuous screen-space derivatives in uniform control flow for textureGrad.
    vec2 dpdx = dFdx(p_local);
    vec2 dpdy = dFdy(p_local);
    float camera_distance = length(CAMERA_POSITION_WORLD - world_pos);

    vec2 macro_swirl;
    vec4 wp = ws_wind_patches(p, wind_across, wind_flow, TIME, wind_speed, macro_swirl);
    float gust_amp = wp.x;
    float calm_slick = wp.y;
    float wave_group = wp.z;
    float body_mottle = wp.w;
    float tint = 0.25 + 0.75 * body_mottle;

    float bank_distance = min(bank_edges.x, min(bank_edges.y, bank_edges.z));
    float lake_factor = smoothstep(55.0, 240.0, width) * (1.0 - smoothstep(0.18, 0.65, speed));
    float wind_norm = clamp(wind_speed / 14.0, 0.0, 1.0);

    // Advection phases (shared with flowing-river foam below).
    vec2 drift = UV2 * 0.75 + wind_flow * wind_speed * 0.08;
    float phase_a = fract(TIME / 6.0);
    float phase_b = fract(phase_a + 0.5);
    float flow_blend = 1.0 - abs(2.0 * phase_a - 1.0);

    // Flowing-river ripple synthesis (non-harmonic rotated layers + organic swirl warp so
    // reaches never form rigid world-axis corduroy stripes).
    vec2 river_slope = vec2(0.0);
    if (lake_factor < 0.995) {
        vec2 base_a = p - (6.0 * phase_a) * drift + macro_swirl * 3.5;
        vec2 base_b = p - (6.0 * phase_b) * (drift * 0.65 + wind_flow * 0.12) - macro_swirl * 4.5;
        vec2 uv_a = base_a * ripple_scale_a;
        vec2 uv_b = (WS_ROT37 * base_b) * ripple_scale_b;
        vec2 flow_c = normalize(wind_flow - wind_across * 0.62);
        vec2 across_c = vec2(-flow_c.y, flow_c.x);
        vec2 base_c = p - TIME * wind_flow * 0.12 + macro_swirl * 8.0;
        vec2 uv_c = vec2(dot(base_c, across_c), dot(base_c, flow_c)) * (ripple_scale_a * 0.145);

        vec2 n_a = textureGrad(normal_a, uv_a, dpdx * ripple_scale_a, dpdy * ripple_scale_a).xy * 2.0 - 1.0;
        vec2 n_b_raw = textureGrad(normal_b, uv_b,
            (WS_ROT37 * dpdx) * ripple_scale_b, (WS_ROT37 * dpdy) * ripple_scale_b).xy * 2.0 - 1.0;
        vec2 n_b = transpose(WS_ROT37) * n_b_raw;
        vec2 n_c_raw = textureGrad(normal_a, uv_c,
            vec2(dot(dpdx, across_c), dot(dpdx, flow_c)) * (ripple_scale_a * 0.145),
            vec2(dot(dpdy, across_c), dot(dpdy, flow_c)) * (ripple_scale_a * 0.145)).xy * 2.0 - 1.0;
        vec2 n_c = across_c * n_c_raw.x + flow_c * n_c_raw.y;

        float r_strength = ripple_strength * mix(1.30, 0.72, smoothstep(30.0, 220.0, width))
            * (0.62 + 0.38 * clamp(wind_speed / 6.0, 0.0, 1.0))
            * (0.58 + 0.72 * body_mottle) * mix(1.0, 0.55, calm_slick * 0.5);
        river_slope = (mix(n_b, n_a, flow_blend) * 1.45 + n_c * 0.85) * r_strength;
        river_slope -= flow * dot(river_slope, flow) * (0.25 * smoothstep(0.1, 0.8, speed));
    }

    // Wide-lake stochastic multi-scale wind-wave synthesis: completely eliminates carpet tiling
    // across lakes (Lake Garda, Geneva, Constance, Balaton, Loch Ness) with organic wind-gust
    // cat's-paws, calm glossy slicks, and leeward shore wind-shelter damping.
    vec2 lake_slope = vec2(0.0);
    float l_w0 = 0.0;
    float l_w1 = 0.0;
    if (lake_factor > 0.005) {
        float lake_drift = max(wind_speed, 0.8) * 0.22;
        vec2 l_flow1 = normalize(wind_flow + wind_across * 0.37);
        vec2 l_across1 = vec2(-l_flow1.y, l_flow1.x);
        vec2 l_flow2 = normalize(wind_flow - wind_across * 0.55);
        vec2 l_across2 = vec2(-l_flow2.y, l_flow2.x);

        l_w0 = 1.0 - smoothstep(260.0, 1050.0, camera_distance);
        l_w1 = 1.0 - smoothstep(1800.0, 6200.0, camera_distance);
        float l_w2 = mix(0.45, 1.0, smoothstep(120.0, 700.0, camera_distance));

        vec2 s0 = vec2(0.0);
        vec2 s1 = vec2(0.0);
        if (l_w0 > 0.005) {
            s0 = ws_sample_stochastic(
                normal_a, p_local + macro_swirl * 7.5, p_origin, dpdx, dpdy,
                wind_across, wind_flow, 14.0, 40.0, TIME * lake_drift * 1.05, 0.38, 3.1);
        }
        if (l_w1 > 0.005) {
            s1 = ws_sample_stochastic(
                normal_a, p_local + macro_swirl * 14.0, p_origin, dpdx, dpdy,
                l_across1, l_flow1, 47.0, 128.0, TIME * lake_drift * 0.72, 0.44, 19.7);
        }
        vec2 s2 = ws_sample_stochastic(
            normal_b, p_local + macro_swirl * 28.0, p_origin, dpdx, dpdy,
            l_across2, l_flow2, 163.0, 384.0, TIME * lake_drift * 0.45, 0.55, 41.3);

        // Sheltered coves and near-bank strips are calmer and glassier than open mid-lake fetch.
        float shelter = mapped_surface
            ? mix(0.35, 1.0, smoothstep(1.0, 14.0, bank_distance) * smoothstep(45.0, 320.0, width))
            : 1.0;
        float chop_mod = gust_amp * mix(1.0, 0.24, calm_slick) * shelter;
        float swell_mod = wave_group * mix(1.0, 0.62, calm_slick) * mix(0.55, 1.0, shelter);
        float lake_strength = 0.20 * (0.42 + 0.58 * clamp(wind_speed / 8.0, 0.0, 1.0));
        lake_slope = ((s0 * (0.95 * l_w0) + s1 * (0.88 * l_w1)) * chop_mod
            + s2 * (0.68 * l_w2) * swell_mod) * lake_strength;
    }

    vec2 slope = mix(river_slope, lake_slope, lake_factor);
    if (storm_darkening > 0.001) {
        slope *= 1.0 + 0.22 * storm_darkening;
    }
    float rain_crown = 0.0;
    if (rain_dimple_strength > 0.001 && camera_distance < 2200.0) {
        vec3 dimples = river_rain_dimples(p, camera_distance, rain_ripple_time);
        slope += dimples.xy * (0.56 * rain_dimple_strength);
        rain_crown = dimples.z * rain_dimple_strength;
    }
    vec3 world_normal_mapped = normalize(
        world_normal + vec3(slope.x, 0.0, slope.y));
    NORMAL = normalize((VIEW_MATRIX * vec4(world_normal_mapped, 0.0)).xyz);

    vec3 view_dir = normalize(CAMERA_POSITION_WORLD - world_pos);
    float view_dot = clamp(dot(world_normal_mapped, view_dir), 0.0, 1.0);
    float fresnel = river_fresnel(view_dot);

    // Water depth from the opaque scene; near the bank it approaches zero,
    // which softens the edge and turns the colour shallow/green.
    float water_depth = 2.0;
    if (camera_distance < 9000.0) {
        // VERTEX.z is the negative view-space distance of this fragment, so
        // scene + VERTEX.z is the thickness of water along the view ray.
        float depth = texture(depth_texture, SCREEN_UV).r;
        vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, depth);
        vec4 view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
        float scene_depth = -view.z / view.w;
        water_depth = max(0.0, scene_depth + VERTEX.z);
    }
    // At a grazing angle a shallow shelf can be many metres thick along
    // the sight ray. Blend the mapped bank by vertical depth instead.
    float bank_depth = mapped_surface && camera_distance < 9000.0
        ? water_depth * clamp(abs(view_dir.y), 0.15, 1.0) : water_depth;

    float wide = smoothstep(18.0, 180.0, width);
    vec3 narrow_colour = vec3(0.020, 0.040, 0.027); // green-brown, turbid
    vec3 broad_colour = mix(vec3(0.009, 0.030, 0.042), vec3(0.014, 0.040, 0.048), body_mottle);
    vec3 lake_deep = mix(vec3(0.010, 0.033, 0.056), vec3(0.017, 0.047, 0.062), body_mottle);
    vec3 body = mix(narrow_colour, mix(broad_colour, lake_deep, lake_factor), wide);
    float patch_rough = clamp((gust_amp - 0.46) / 1.10, 0.0, 1.0) * (1.0 - calm_slick * 0.78);
    body *= mix(1.0, mix(1.07, 0.89, patch_rough), lake_factor * 0.85);
    float natural_shore = mapped_surface
        ? 1.0 - smoothstep(0.0, clamp(width * 0.08, 0.65, 3.0), bank_distance) : 0.0;
    // The interpolated edge distances describe only real natural banks, not
    // tile cuts or quays. Integrate their coverage over the projected pixel.
    float bank_softness = clamp(fwidth(bank_distance), 0.65, 12.0);
    float bank_coverage = mapped_surface ? smoothstep(0.0, bank_softness, bank_distance) : 1.0;

    float shore_n = value_noise(p * 0.28);
    float reed_patch = value_noise(p * 0.09) * 0.60 + shore_n * 0.40;
    // Surface-derived DEMs sit only ~0.5-1.5 m below wide lakes/rivers; synthesize realistic
    // bathymetric depth away from real mapped banks so open lakes stay deep and opaque while
    // keeping soft translucent shorelines right next to the bank.
    float bank_bed_depth = mapped_surface
        ? smoothstep(0.6, 12.0, bank_distance) * mix(0.65, 5.2, wide)
        : 0.0;
    float eff_depth = max(0.0, max(bank_depth, bank_bed_depth) + (shore_n - 0.5) * 0.22);
    // Beer-Lambert exponential absorption across shallow sand/silt shelves into deep water.
    vec3 absorb = exp(-eff_depth * vec3(1.05, 0.50, 0.36));
    body *= mix(1.0, 0.72, 1.0 - absorb.b);
    vec3 shelf_col = mix(vec3(0.115, 0.118, 0.080), vec3(0.082, 0.115, 0.095), wide);
    body = mix(body, shelf_col, clamp(absorb.r * 0.58, 0.0, 0.65));
    float reed_w = natural_shore * smoothstep(0.28, 0.78, reed_patch);
    body = mix(body, vec3(0.056, 0.088, 0.042), 0.30 * reed_w);
    if (storm_darkening > 0.001) {
        body = mix(body, vec3(0.010, 0.022, 0.025), storm_darkening * 0.55);
    }

    // A little wind chop on still water so lakes are not mirror-flat.
    float wind_chop = smoothstep(30.0, 220.0, width) * 0.35;

    vec3 reflected = reflect(-view_dir, world_normal_mapped);
    vec3 refl_dir = normalize(mix(reflected,
        normalize(vec3(reflected.x, max(reflected.y, 0.0) + 0.16, reflected.z)),
        lake_factor * patch_rough * 0.26 * (0.40 + 0.60 * wind_norm)));
    vec3 reflection = river_sky(refl_dir) * fresnel
        * mix(1.0, mix(1.08, 0.88, patch_rough * 0.78), lake_factor);

    // Dual-lobe wind-rippled specular glint with energy-conserving distance-adaptive roughness
    // on lakes so sun paths stay crisp and natural without carpet shimmer or milky washout.
    vec3 light = normalize(sun_direction);
    vec3 half_vector = normalize(view_dir + light);
    float rough_base = mix(0.055, 0.16, clamp(wind_speed / 12.0, 0.0, 1.0));
    float unresolved_lake = lake_factor * ((1.0 - l_w0) * 0.30 + (1.0 - l_w1) * 0.40);
    float gust_r_scale = mix(1.0, mix(0.86, 1.20, patch_rough) * mix(1.0, 0.76, calm_slick), lake_factor);
    float rough = clamp(
        rough_base * gust_r_scale + unresolved_lake * mix(0.025, 0.065, wind_norm),
        0.045, 0.28);
    float power = 2.0 / (rough * rough) - 2.0;
    float ndh = max(dot(world_normal_mapped, half_vector), 0.0);
    float energy_norm = mix(1.0, clamp((rough_base * rough_base) / max(rough * rough, 1e-4), 0.38, 1.35), lake_factor);
    float glint = (pow(ndh, power * 1.45) * 0.55
        + pow(ndh, power * 0.65) * 0.45
        + pow(ndh, 24.0) * 0.08) * energy_norm;
    // One sun lobe, with Fresnel at the reflecting facet. A second hard
    // sun disc in the sky term used to wash out whole bends near the glint.
    glint *= river_fresnel(dot(view_dir, half_vector)) * (0.4 + wind_chop);
    vec3 glint_colour = sun_color * glint * sun_energy * 3.2;

    // Subtle night moonlight shimmer across flowing rivers and lakes (dark banks stay shadowed).
    vec3 moon_glint_colour = vec3(0.0);
    if (moon_glint_gain > 0.001 && moon_illumination > 0.01) {
        glint_colour *= 1.0 - smoothstep(0.001, 0.30, moon_glint_gain);
        vec3 m_dir = normalize(moon_direction);
        float m_above = smoothstep(-0.01, 0.04, m_dir.y);
        if (m_above > 0.001) {
            vec3 h_moon = normalize(view_dir + m_dir);
            float ndh_m = max(dot(world_normal_mapped, h_moon), 0.0);
            float f_moon = river_fresnel(dot(view_dir, h_moon));
            float w_norm = clamp(wind_speed / 14.0, 0.0, 1.0);
            float dist_aa = smoothstep(2500.0, 14000.0, camera_distance);

            float alpha_sharp = mix(mix(0.032, 0.064, w_norm), 0.085, dist_aa);
            float a2_sharp = alpha_sharp * alpha_sharp;
            float d_sharp_den = ndh_m * ndh_m * (a2_sharp - 1.0) + 1.0;
            float d_sharp = a2_sharp / max(3.14159265 * d_sharp_den * d_sharp_den, 1e-5);

            float alpha_sheen = mix(0.092, 0.150, w_norm);
            float a2_sheen = alpha_sheen * alpha_sheen;
            float d_sheen_den = ndh_m * ndh_m * (a2_sheen - 1.0) + 1.0;
            float d_sheen = a2_sheen / max(3.14159265 * d_sheen_den * d_sheen_den, 1e-5);

            float corridor = smoothstep(0.84, 0.975, h_moon.y);
            float bank_shadow = 1.0 - 0.58 * natural_shore;
            float horizon_fade = smoothstep(0.008, 0.045, abs(view_dir.y));
            float moon_spec = (d_sharp * 0.0044 + d_sheen * 0.0040)
                * mix(0.32, 1.0, f_moon)
                * corridor * bank_shadow * horizon_fade * (0.76 + 0.42 * wide);
            moon_glint_colour = moon_color * moon_spec * moon_glint_gain * m_above;
        }
    }

    // Fade far water to the orthophoto so it matches the photo imagery.
    float fade = 0.0;
    if (!fade_to_bank_mask && ortho_enabled > 0.5) {
        fade = smoothstep(ortho_fade_start, ortho_fade_end, camera_distance);
        if (fade > 0.001) {
            vec2 source_relative = globe_source ? source_pos - river_render_origin : world_pos.xz;
            vec2 uv = clamp((source_relative - ortho_rect.xy) / ortho_rect.zw,
                vec2(0.0), vec2(1.0));
            vec3 photo = texture(ortho_tex, uv).rgb;
            body = mix(body, photo * vec3(0.78, 0.95, 1.04), fade);
            reflection *= 1.0 - fade * 0.85;
            glint_colour *= 1.0 - fade;
            moon_glint_colour *= 1.0 - fade * 0.85;
        }
    }

    // Distance-faded bank-edge froth & fast-water ripple foam (speed > 1.2 m/s),
    // keyed to source-grid coordinates so floating-origin rebases never swim/pop.
    float river_foam = 0.0;
    vec3 river_foam_scatter = vec3(0.0);
    if (camera_distance < 1800.0 && speed > 0.55 && flow_length > 0.45 && width > 18.0) {
        float foam_dist = (1.0 - smoothstep(450.0, 1600.0, camera_distance))
            * smoothstep(18.0, 55.0, width);
        float foam_detail = 1.0 - smoothstep(120.0, 500.0, camera_distance);
        float flow_activity = smoothstep(0.55, 1.30, speed);
        float fast_factor = smoothstep(1.20, 1.95, speed);

        vec2 adv_a = p - (6.0 * phase_a) * UV2 * 0.85;
        vec2 adv_b = p - (6.0 * phase_b) * UV2 * 0.85;
        float n_bank_macro = value_noise(p * 0.032);
        float n_edge_a = value_noise(adv_a * 0.09);
        float n_edge_b = value_noise(adv_b * 0.09);
        float n_edge = mix(n_edge_b, n_edge_a, flow_blend);
        float n_lace = mix(0.58, value_noise(mix(adv_b, adv_a, flow_blend) * 0.22), foam_detail);

        float bank_froth = 0.0;
        if (mapped_surface) {
            float d_bank = bank_distance + (n_bank_macro - 0.5) * 0.95;
            float bank_band = smoothstep(0.22, 0.70, bank_distance)
                * (1.0 - smoothstep(0.85, 2.20, d_bank));
            bank_froth = bank_band * natural_shore
                * smoothstep(0.30, 0.78, n_edge * 0.60 + n_lace * 0.40)
                * (0.32 * flow_activity + 0.28 * fast_factor);
        }

        float rapid_foam = 0.0;
        if (fast_factor > 0.001) {
            vec2 across_f = vec2(-flow.y, flow.x);
            vec2 r_a = vec2(dot(adv_a, across_f) * 0.055, dot(adv_a, flow) * 0.018);
            vec2 r_b = vec2(dot(adv_b, across_f) * 0.055, dot(adv_b, flow) * 0.018);
            float riffle_a = value_noise(r_a + vec2(n_bank_macro * 1.4, 0.0));
            float riffle_b = value_noise(r_b + vec2(n_bank_macro * 1.4, 0.0));
            float riffle = mix(riffle_b, riffle_a, flow_blend);
            float steep_slope = clamp(length(slope) * 1.1, 0.0, 1.0);
            float patch_env = smoothstep(0.35, 0.80, n_bank_macro);
            rapid_foam = smoothstep(0.60, 0.94, riffle * 0.62 + steep_slope * 0.24 + patch_env * 0.20)
                * smoothstep(0.24, 0.76, n_lace + 0.24)
                * fast_factor * 0.42;
        }

        river_foam = clamp(max(bank_froth, rapid_foam) * foam_dist, 0.0, 0.58);
        if (river_foam > 0.001) {
            vec3 river_foam_albedo = vec3(0.76, 0.80, 0.78);
            body = mix(body, river_foam_albedo, river_foam);
            reflection *= 1.0 - river_foam * 0.85;
            glint_colour *= 1.0 - river_foam * 0.90;
            moon_glint_colour *= 1.0 - river_foam * 0.88;
            vec3 sky_amb = mix(sky_horizon, sky_top, 0.40);
            river_foam_scatter = river_foam_albedo * (
                sun_color * (sun_energy * 0.10)
                + sky_amb * (0.08 * clamp(sun_energy, 0.02, 1.2))
            ) * river_foam;
            if (lightning_water_flash > 0.001) {
                river_foam_scatter += river_foam_albedo * vec3(0.78, 0.88, 1.00)
                    * (lightning_water_flash * 0.25 * river_foam);
            }
        }
    }

    vec3 storm_fx_emission = vec3(0.0);
    if (rain_crown > 0.001) {
        vec3 crown_tint = mix(sky_horizon, vec3(0.84, 0.90, 0.96), 0.35);
        storm_fx_emission += crown_tint * (rain_crown * (0.20 + 0.36 * lightning_water_flash))
            * (1.0 - river_foam * 0.85);
    }
    if (lightning_water_flash > 0.001) {
        vec3 flash_col = vec3(0.76, 0.86, 1.00);
        vec3 flash_half = normalize(view_dir + vec3(0.0, 0.88, 0.0));
        float flash_spec = pow(max(dot(world_normal_mapped, flash_half), 0.0), 18.0);
        storm_fx_emission += flash_col * lightning_water_flash
            * ((0.12 + 0.42 * fresnel) + flash_spec * 0.45)
            * (1.0 - river_foam * 0.72);
    }

    // Glint and foam get the average sun below the clouds from the weather code; use the sun here.
    float here = cloud_sun_share(world_pos) * cloud_sun_light.z;
    glint_colour *= here;
    river_foam_scatter *= mix(1.0, here, 0.6);

    ALBEDO = body;
    ROUGHNESS = mix(0.92, 0.98, river_foam);
    METALLIC = 0.0;
    SPECULAR = 0.0;
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
    EMISSION = reflection + glint_colour + moon_glint_colour + river_foam_scatter + storm_fx_emission;

    // Haze comes before the clouds, so that clouds over rivers are not tinted by the haze behind them.
    atmo_apply(world_pos - CAMERA_POSITION_WORLD, ALBEDO, EMISSION);

    apply_volumetric_cloud_overlay(SCREEN_UV, ALBEDO, EMISSION);

    // Keep narrow centreline rivers legible even when the terrain beneath
    // them is coarser than their width, while eliminating hard polygon shore steps.
    float blend_depth = mapped_surface ? mix(0.42, 1.25, wide) : shore_fade_depth;
    float shore = smoothstep(0.02, blend_depth, eff_depth);
    float edge_feather = smoothstep(0.0, 0.14, eff_depth);
    float alpha = surface_alpha * shore * edge_feather * (1.0 - 0.35 * natural_shore);
    alpha = max(alpha, river_foam * 0.72 * smoothstep(0.02, 0.12, eff_depth));
    // Open lake/broad-river interiors away from natural banks turn fully opaque so submerged
    // terrain triangles never bleed through, while keeping soft feathered banks at the shore.
    float deep_opaque = mapped_surface
        ? smoothstep(1.6, 3.8, eff_depth) * smoothstep(1.5, 8.0, bank_distance) * wide
        : 0.0;
    alpha = mix(alpha, 1.0, deep_opaque);
    // Still water reflects more sky and reads slightly more transparent near edges.
    float geometry = fade_to_bank_mask ? 1.0 - smoothstep(4500.0, 7800.0, horizontal) : 1.0;
    ALPHA = clamp(alpha * mix(0.94, 1.0, max(fresnel, deep_opaque)) * geometry * bank_coverage, 0.0, 1.0);
    if (lod_debug) {
        ALBEDO = vec3(0.0);
        EMISSION = vec3(0.03, 0.15, 0.95);
    }
}
