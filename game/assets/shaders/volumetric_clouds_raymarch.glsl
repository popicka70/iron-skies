#[compute]
#version 450

// Ray march through the cloud decks on a round earth (specs 0028, 0083 and 0084). Shape and extinction
// come from the shared cloud maps and volumetric_clouds_density.glslinc, light from
// volumetric_clouds_light.glslinc; there are no colours of its own here.
// Protected project-original shader (ADR-0015).

#include "volumetric_clouds_params.glslinc"
#include "volumetric_clouds_density.glslinc"
#include "volumetric_clouds_light.glslinc"

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 1) uniform sampler3D tex_base_noise;
layout(set = 0, binding = 2) uniform sampler3D tex_detail_noise;
layout(set = 0, binding = 3) uniform sampler2D tex_curl_noise;
layout(set = 0, binding = 4) uniform sampler2D tex_blue_noise;
layout(set = 0, binding = 5) uniform sampler2DArray tex_weather0;
layout(set = 0, binding = 6) uniform sampler2DArray tex_weather1;
layout(set = 0, binding = 7) uniform sampler2D tex_scene_depth;

layout(rgba16f, set = 0, binding = 8) uniform writeonly image2D out_raw_cloud;
layout(rg32f, set = 0, binding = 9) uniform writeonly image2D out_raw_meta;
layout(set = 0, binding = 10) uniform sampler2DArray tex_weather2;
layout(set = 0, binding = 11) uniform sampler2D tex_air_gas;
layout(set = 0, binding = 12) uniform sampler2D tex_air_haze;
layout(set = 0, binding = 13) uniform sampler2D tex_shadow_map;

// Haze up to a distance, as atmo_air() in atmosphere.gdshaderinc: added light (rgb), lost share (a).
vec4 haze_to(vec3 dir, float distance_m, float cos_theta) {
    vec2 size = vec2(textureSize(tex_air_gas, 0));
    vec2 grid = vec2(
        sqrt(min(distance_m / u.glow_time_and_air.w, 1.0)),
        0.5 + 0.5 * sign(dir.y) * sqrt(abs(dir.y)));
    vec2 uv = (grid * (size - 1.0) + 0.5) / size;
    vec4 gas = textureLod(tex_air_gas, uv, 0.0);
    float side = dir.y * u.haze_dir_and_phase.y;
    float gas_phase = mix(1.0, (1.0 + cos_theta * cos_theta) / (1.0 + side * side), u.haze_dir_and_phase.w);
    float b = 1.3844 - 1.24 * cos_theta;
    float haze_phase = 0.387267 * (1.0 + cos_theta * cos_theta) / (b * sqrt(b));
    return vec4(gas.rgb * gas_phase + textureLod(tex_air_haze, uv, 0.0).rgb * haze_phase, 1.0 - gas.a);
}

vec2 intersect_sphere(vec3 ro, vec3 rd, vec3 center, float radius) {
    vec3 oc = ro - center;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - radius * radius;
    float disc = b * b - c;
    if (disc < 0.0) {
        return vec2(-1.0, -1.0);
    }
    float s = sqrt(disc);
    return vec2(-b - s, -b + s);
}

float reconstruct_scene_distance(vec2 uv, float raw_depth) {
    if (raw_depth <= 1e-8) {
        return 1e9;
    }
    vec4 clip = vec4(uv * 2.0 - 1.0, raw_depth, 1.0);
    vec4 view_p = u.inv_proj * clip;
    if (abs(view_p.w) < 1e-7) {
        return 1e9;
    }
    vec3 vp = view_p.xyz / view_p.w;
    return length(vp);
}

// Sea level at the render origin. The camera is up to some kilometres away from there, where the sea is
// lower; without that share the camera was thought to be inside the clouds a little below them, and all
// of them vanished.
float sea_y() {
    vec2 side = u.cam_pos_and_alt.xz;
    return u.cam_pos_and_alt.y - u.cam_pos_and_alt.w + dot(side, side) / (2.0 * VC_EARTH_RADIUS_M);
}

vec3 get_earth_center() {
    return vec3(0.0, sea_y() - VC_EARTH_RADIUS_M, 0.0);
}

// Height above the sea. The distance to the centre of the earth has steps of half a metre in a float.
float height_of(vec3 p, vec3 earth_center) {
    vec2 side = p.xz - earth_center.xz;
    return p.y - sea_y() + dot(side, side) / (2.0 * VC_EARTH_RADIUS_M);
}

CloudWeatherSample map_at(vec2 pos_en) {
    return vc_sample_weather_field(tex_weather0, tex_weather1, tex_weather2, pos_en, CLOUD_MAP_CENTERS);
}

// Cloud around the eye is never even: it is mixed with drier air in lumps of about 85 m, and patches of
// 400 m are thicker above than others. Without that a pilot in cloud would see one grey that never moves.
// Inside a thick layer one sees 50 m far, so only the small lumps show in one picture; the large ones
// make it lighter and darker on the way. Seen from outside the same light would look like dirt on the
// cloud, so it needs an eye in cloud (0 to 1). The mean stays what the shared model says; amounts are estimates.
const float STIR_FAR_M = 900.0;

void stir(inout CloudMatter m, vec3 at, float t, float eye_in_cloud) {
    float near = 1.0 - smoothstep(0.4 * STIR_FAR_M, STIR_FAR_M, t);
    float lumps = textureLod(tex_detail_noise, at / VC_DETAIL_FINE_M, 0.0).a - 0.5;
    float patches = textureLod(tex_detail_noise, at.yzx / (2.0 * VC_DETAIL_MED_M), 0.0).a - 0.5;
    m.ext *= clamp(1.0 + near * (mix(2.6, 4.0, eye_in_cloud) * lumps + mix(1.2, 2.4, eye_in_cloud) * patches), 0.12, 2.4);
    float above = near * eye_in_cloud * (7.0 * lumps + 4.0 * patches);
    m.above_m *= clamp(1.0 + above, 0.08, 2.5);
    m.below_m *= clamp(1.0 - 0.7 * above, 0.08, 2.5);
}

CloudMatter matter_at(vec2 pos_en, float alt, CloudWeatherSample wf, float detail, float footprint_m, float sheet_footprint_m) {
    return vc_sample_matter(
        pos_en, alt, wf, u.adv_low_mid.xy, u.adv_low_mid.zw, u.glow_time_and_air.z, detail, footprint_m, sheet_footprint_m,
        tex_base_noise, tex_detail_noise, tex_curl_noise);
}

// Optical depth towards the light: steps 0..2 use deterministic (non-jittered) billow-scale detail
// band-limited against footprint so cumulus lobes and stratocumulus crevices cast crisp self-shadows
// even at high noon with zero shadow-jitter shimmer; step 3 uses macro matter_at so thin deck seams
// actually let sunlight penetrate instead of being blocked by flat vc_smooth_density.
float depth_to_light(
    vec3 start, vec3 light_dir, vec3 earth_center, CloudWeatherSample wf_start,
    float min_m, float max_m, int steps, float jitter,
    float footprint_m, float sheet_footprint_m, bool deep_fast)
{
    float depth = 0.0;
    float step_len = 20.0;
    float dist = 0.0;
    float light_foot0 = max(footprint_m * 1.05, 52.0);
    float light_sfoot0 = max(sheet_footprint_m * 1.05, 58.0);
    float light_foot1 = max(footprint_m * 1.35, 88.0);
    float light_sfoot1 = max(sheet_footprint_m * 1.35, 96.0);
    float light_foot2 = max(footprint_m * 1.95, 148.0);
    float light_sfoot2 = max(sheet_footprint_m * 1.95, 156.0);
    float detail0 = deep_fast ? 0.0 : (0.95 * (1.0 - smoothstep(100.0, 235.0, light_foot0)));
    float detail1 = deep_fast ? 0.0 : (0.90 * (1.0 - smoothstep(115.0, 250.0, light_foot1)));
    float detail2 = deep_fast ? 0.0 : (0.65 * (1.0 - smoothstep(155.0, 275.0, light_foot2)));
    int eff_steps = deep_fast ? min(steps, 4) : steps;
    for (int i = 0; i < eff_steps && depth < 80.0; i++) {
        bool det_step = (i == 0 && detail0 > 0.01) || (i == 1 && detail1 > 0.01) || (i == 2 && detail2 > 0.01);
        float offset = det_step ? (step_len * 0.5) : (step_len * (0.25 + 0.5 * jitter));
        vec3 p = start + light_dir * (dist + offset);
        float alt = height_of(p, earth_center);
        if (alt > max_m + 30.0) {
            break;
        }
        if (alt >= min_m - 30.0) {
            vec2 pos_en = vec2(p.x, -p.z);
            // Steps 0 and 1 are only 10 m and 42 m from start (well inside a single 250 m near weather texel);
            // reusing wf_start saves 8-12 texture fetches per occupied step with imperceptible difference.
            CloudWeatherSample wf = (i <= 1) ? wf_start : map_at(pos_en);
            float e;
            if (deep_fast) {
                e = (i == 0) ? matter_at(pos_en, alt, wf, 0.0, light_foot0, light_sfoot0).ext : vc_smooth_density(wf, alt);
            } else if (i == 0) {
                e = matter_at(pos_en, alt, wf, detail0, light_foot0, light_sfoot0).ext;
            } else if (i == 1) {
                e = matter_at(pos_en, alt, wf, detail1, light_foot1, light_sfoot1).ext;
            } else if (i == 2) {
                e = matter_at(pos_en, alt, wf, detail2, light_foot2, light_sfoot2).ext;
            } else if (i == 3) {
                e = matter_at(pos_en, alt, wf, 0.0, 500.0, 500.0).ext;
            } else {
                e = vc_smooth_density(wf, alt);
            }
            depth += step_len * e;
        }
        dist += step_len;
        step_len *= 2.25;
    }
    return depth;
}

// Rings around the point opposite the sun, where the shadow of the aircraft falls on a cloud: a glory in
// small drops, and the wide white bow at 40 degrees. Strengths are estimates from photographs.
vec3 cloud_bows = vec3(0.0);

vec3 bows_of_drops(float cos_theta) {
    float angle = degrees(acos(clamp(-cos_theta, -1.0, 1.0)));
    if (angle > 48.0) {
        return vec3(0.0);
    }
    vec3 size = vec3(1.0, 0.86, 0.74); // red rings are wider than blue ones
    vec3 first = (angle - 2.4 * size) / 0.45;
    vec3 second = (angle - 4.4 * size) / 0.65;
    float bow = (angle - 39.0) / 2.6;
    return 0.42 * exp(-first * first) + 0.17 * exp(-second * second) + 0.05 * exp(-angle * angle / 1.2)
        + vec3(0.035 * exp(-bow * bow));
}

// Spatial skylight map (spec 0084 step 6, Tile 0 in the bottom 128-row strip of tex_shadow_map):
//   r: sky_open (0..1), g: cloud_sun_base (0..1), b: storm_cover (0..1), a: cloud_base_m.
vec4 skylight_at(vec2 en) {
    if (u.beam_slope.w <= 0.0) {
        return vec4(1.0, 0.0, 0.0, 10000.0);
    }
    ivec2 sz = textureSize(tex_shadow_map, 0);
    int dim = sz.x / 2;
    if (sz.y <= dim) {
        return vec4(1.0, 0.0, 0.0, 10000.0);
    }
    vec2 rel = (en - u.beam_centers.xy) / VC_NEAR_EXTENT_M;
    float edge_w = 1.0 - smoothstep(0.42, 0.49, max(abs(rel.x), abs(rel.y)));
    vec2 tc = clamp(rel + 0.5, vec2(0.0), vec2(1.0));
    vec2 uv = vec2((tc.x * 127.0 + 0.5) / float(sz.x), (float(dim) + tc.y * 127.0 + 0.5) / float(sz.y));
    vec4 s = textureLod(tex_shadow_map, uv, 0.0);
    vec4 fallback = vec4(mix(0.35, 1.0, u.beam_share.x), 0.18 * u.beam_share.x, 0.0, 10000.0);
    return mix(fallback, s, edge_w * u.beam_slope.w);
}

// Light that a point in a cloud sends to the eye (per unit of extinction).
vec3 light_at(vec3 p, float alt, vec3 earth_center, CloudWeatherSample wf, CloudMatter m,
    vec3 light_dir, vec4 phases, float min_m, float max_m, int steps, float jitter,
    float footprint_m, float sheet_footprint_m, float cur_transmittance)
{
    vec3 light = u.light_and_flash.rgb;
    vec3 sky = u.sky_light_and_night.rgb;
    float light_sin = max(light_dir.y, 0.0);
    bool tower = wf.storm_weight > 0.4;
    bool in_low = tower || !vc_has_mid(wf) || alt < wf.mid_base_m;
    float deck_ext = in_low ? wf.low_ext : wf.mid_ext;
    bool deep_fast = cur_transmittance < 0.14;

    // Through how much cloud the light from above and from below comes: this deck and the others.
    float local_density_ratio = clamp(m.ext / max(deck_ext, 1e-4), 0.0, 1.35);
    vec2 around = vec2(m.above_m, m.below_m) * deck_ext * mix(0.50, 0.92, clamp(local_density_ratio, 0.0, 1.0));
    float above_deck = wf.high_depth * vc_high_cover(wf);
    if (in_low && !tower && vc_has_mid(wf)) {
        above_deck += vc_deck_depths(wf.mid_rim, wf.mid_base_m, wf.mid_top_m, wf.mid_ext, alt).x;
    }
    float below_deck = !in_low && vc_has_low(wf)
        ? vc_deck_depths(wf.low_rim, wf.low_base_m, wf.low_top_m, wf.low_ext, alt).y : 0.0;
    // One upward look resolves billow crevices and underside thickness pockets (band-limited medium detail).
    // Deep inside an already-opaque cloud wall (cur_transmittance < 0.14), reuse local extinction instead of
    // paying another full 3D noise evaluation.
    float up_ext;
    if (deep_fast) {
        up_ext = m.ext;
    } else {
        vec3 p_up = p + vec3(0.0, 68.0, 0.0);
        float up_foot = max(footprint_m * 1.25, 92.0);
        float up_sfoot = max(sheet_footprint_m * 1.25, 98.0);
        float up_detail = 0.92 * (1.0 - smoothstep(105.0, 245.0, up_foot));
        up_ext = matter_at(vec2(p_up.x, -p_up.z), alt + 68.0, wf, up_detail, up_foot, up_sfoot).ext;
    }
    around.x = max(around.x * mix(0.55, 0.78, m.sheet),
        mix(235.0, 185.0, m.sheet) * up_ext);

    float from_sky = vc_sky_share(around.x + above_deck, around.y + below_deck, m.sheet);
    // Spatial skylight modulates ground bounce beneath thick storm cores vs bright sunlit gaps (spec 0084 step 6).
    vec4 sl = skylight_at(vec2(p.x, -p.z));
    float ground_lit = mix(0.42, 1.06, clamp(sl.x, 0.0, 1.0)) * (1.0 - 0.28 * clamp(sl.z, 0.0, 1.0));
    // Above a lower deck the light from below comes from its top, not from the ground.
    float deck = VC_TURN * below_deck / (VC_TURN * below_deck + 1.5);
    vec3 below = mix(u.ground_light_and_outer.rgb * ground_lit, sky + light * light_sin, deck);
    vec3 result = mix(below, sky, from_sky);

    // Decks far above are not reached by the few steps.
    float depth = depth_to_light(
        p, light_dir, earth_center, wf, min_m, max_m, steps, jitter, footprint_m, sheet_footprint_m, deep_fast)
        + above_deck / max(light_sin, 0.15);
    // Physical local cavity occlusion: thick shaded pillows & billow troughs (high optical depth both
    // directly overhead and toward the sun) block oblique skylight/side-scatter while sunlit rims stay untouched.
    float up_tau = up_ext * 68.0;
    float cavity_occ = smoothstep(1.2, 5.6, up_tau) * smoothstep(2.2, 11.5, depth);
    float cavity_ao = mix(1.0, mix(0.64, 0.50, m.sheet), cavity_occ);
    result *= cavity_ao;

    float away = min(around.y / max(light_sin, 0.15), m.ext * mix(0.5, 4.0, m.sheet) * wf.low_cell_m);
    float sun_contrib = vc_sun_light(phases, depth, away, light_sin, m.sheet)
        * mix(1.0, mix(0.78, 0.66, m.sheet), cavity_occ);
    return result + light * (sun_contrib + cloud_bows * exp(-depth));
}

// Share of the sun at a place in the air; cloud_sun_share() of cloud_shadow_map.gdshaderinc.
float sun_share(vec2 en, float height) {
    ivec2 sz = textureSize(tex_shadow_map, 0);
    float dim_f = float(sz.x / 2);
    float inv_w = 1.0 / float(sz.x);
    float inv_h = 1.0 / float(sz.y);
    vec2 foot = en - u.beam_slope.xy * height;
    vec2 near_uv = (foot - u.beam_centers.xy) / VC_SHADOW_NEAR_M;
    vec2 far_uv = clamp((foot - u.beam_centers.zw) / VC_SHADOW_FAR_M + 0.5, vec2(0.0), vec2(1.0));
    bool near = max(abs(near_uv.x), abs(near_uv.y)) < 0.49;
    vec2 tile_uv = near ? clamp(near_uv + 0.5, vec2(0.0), vec2(1.0)) : far_uv;
    float u_tex = ((near ? 0.0 : dim_f) + tile_uv.x * (dim_f - 1.0) + 0.5) * inv_w;
    float v_tex = (tile_uv.y * (dim_f - 1.0) + 0.5) * inv_h;
    vec4 deck = textureLod(tex_shadow_map, vec2(u_tex, v_tex), 0.0);
    float low = clamp((deck.b - height) / max(deck.b - deck.a, 20.0), 0.0, 1.0);
    float high = clamp((u.beam_slope.z - height) / max(u.beam_slope.z - deck.b, 20.0), 0.0, 1.0);
    return pow(max(deck.r, 1e-4), low) * pow(max(deck.g, 1e-4), high);
}

// Haze table up to a distance: light of the haze droplets before their phase, and in a the lost share.
vec4 haze_light(vec3 rd, float distance_m) {
    vec2 size = vec2(textureSize(tex_air_haze, 0));
    vec2 grid = vec2(sqrt(min(distance_m / u.glow_time_and_air.w, 1.0)), 0.5 + 0.5 * sign(rd.y) * sqrt(abs(rd.y)));
    vec2 uv = (grid * (size - 1.0) + 0.5) / size;
    return vec4(textureLod(tex_air_haze, uv, 0.0).rgb, 1.0 - textureLod(tex_air_gas, uv, 0.0).a);
}

// Sunbeams: the haze table knows only the mean share of the sun below the clouds. Returns the light to
// add, below zero where most of the haze on the way lies in shadow. Sunlit shafts through cloud gaps use
// a narrower forward-scatter aerosol lobe when looking toward the sun without brightening shadowed air.
const int BEAM_STEPS = 12;
const float BEAM_REACH_M = 30000.0;

vec3 sunbeams(
    vec3 ro, vec3 rd, vec3 earth_center, float cloud_m, float scene_m, float transmittance, float cos_theta, float jitter)
{
    float mean = u.beam_share.x;
    // Under a closed deck there are no beams, and the light of the haze comes from everywhere.
    float strength = u.beam_slope.w * smoothstep(0.015, 0.14, mean);
    float reach = mix(min(cloud_m, BEAM_REACH_M), min(scene_m, BEAM_REACH_M), smoothstep(0.15, 0.75, transmittance));
    if (strength <= 0.0 || reach < 60.0) {
        return vec3(0.0);
    }
    float lit = 0.0;
    float sum = 0.0;
    float from = 0.0;
    for (int i = 1; i <= BEAM_STEPS; i++) {
        float x = float(i) / float(BEAM_STEPS);
        float to = reach * x * sqrt(x);
        vec3 p = ro + rd * mix(from, to, jitter);
        float height = height_of(p, earth_center);
        // Most haze is near the ground, and what is far away is hidden by what is near.
        float w = (to - from) * exp(-max(height, 0.0) / 1500.0 - to / 25000.0);
        lit += w * sun_share(vec2(p.x, -p.z), height);
        sum += w;
        from = to;
    }
    float change = clamp(lit / max(sum, 1.0) / max(mean, 0.045), 0.12, 4.2) - 1.0;

    vec4 haze = mix(haze_light(rd, min(cloud_m, BEAM_REACH_M)), haze_light(rd, min(scene_m, BEAM_REACH_M)), transmittance);
    float b = 1.3844 - 1.24 * cos_theta;
    float phase = 0.387267 * (1.0 + cos_theta * cos_theta) / (b * sqrt(b));
    // Forward-scattered crepuscular shaft enhancement applies strictly to sunlit shafts (change > 0).
    float b_shaft = max(1.6084 - 1.56 * cos_theta, 0.03);
    float phase_shaft = min(0.3118 / (b_shaft * sqrt(b_shaft)), 3.8);
    float shaft_phase = mix(phase, max(phase, phase_shaft), 0.58 * smoothstep(0.35, 0.96, cos_theta));
    float eff_phase = change > 0.0 ? shaft_phase : phase;
    // Haze in shadow keeps sky/ground fill scaled by local spatial skylight so storm shadows never brighten.
    vec4 sl = skylight_at(vec2(ro.x + rd.x * min(reach * 0.35, 6000.0), -(ro.z + rd.z * min(reach * 0.35, 6000.0))));
    float shadow_fill = mix(0.28, 0.85, clamp(sl.x, 0.0, 1.0));
    vec3 around = 0.42 * shadow_fill * (u.sky_light_and_night.rgb + u.ground_light_and_outer.rgb)
        * (haze.a * max(-change, 0.0) * smoothstep(0.05, 0.45, mean));
    return (haze.rgb * (eff_phase * change) + around) * strength;
}

// Light of a flash inside a cloud (spec 0086). Drops absorb nothing, so the light wanders outwards until
// it leaves the cloud, and the whole tower glows. Reach and strength are estimates from photographs.
vec3 flash_light(vec3 pos, float height) {
    float light = 0.0;
    if (u.flash_a.w > 0.0) {
        vec3 off = vec3(pos.x - u.flash_a.x, -pos.z - u.flash_a.y, (height - u.flash_a.z) * 0.6);
        float r = length(off);
        light += u.flash_a.w * exp(-r / 9000.0) / (1.0 + r * r / 2250000.0);
        if (u.flash_b.w > 0.0) {
            off = vec3(pos.x - u.flash_b.x, -pos.z - u.flash_b.y, (height - u.flash_b.z) * 0.6);
            r = length(off);
            light += u.flash_b.w * exp(-r / 9000.0) / (1.0 + r * r / 2250000.0);
        }
    }
    return vec3(0.76, 0.86, 1.05) * (light * 14.0);
}

#include "volumetric_clouds_rain.glslinc"

// Flat crystals mirror a low sun into a pillar; the same as in sky_physical.gdshader.
float sun_pillar(vec3 dir, vec3 sun) {
    float low = smoothstep(0.14, 0.05, sun.y);
    if (low <= 0.0 || dot(dir.xz, sun.xz) <= 0.0) {
        return 0.0;
    }
    float across = (dir.x * sun.z - dir.z * sun.x) / (length(dir.xz) * length(sun.xz)) * 57.3 / 0.55;
    float along = abs(asin(dir.y) - asin(sun.y)) * 57.3;
    return low * exp(-across * across - along / 3.5);
}

// High ice cloud, drawn as one thin layer.
void evaluate_high_cirrus(
    vec3 ro,
    vec3 rd,
    vec3 earth_center,
    float scene_dist,
    float max_dist,
    vec3 light_dir,
    float cos_theta,
    inout vec3 accum_col,
    inout float transmittance,
    inout float weighted_dist,
    inout float dist_weight)
{
    float cirrus_alt = u.shell_bounds.w;
    vec2 hit = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + cirrus_alt);
    if (hit.y <= 50.0) {
        return;
    }
    float t = hit.x > 50.0 ? hit.x : hit.y;
    if (t <= 50.0 || t >= min(scene_dist, max_dist)) {
        return;
    }

    vec3 p = ro + rd * t;
    vec2 pos_en = vec2(p.x, -p.z);
    CloudWeatherSample wf = map_at(pos_en);
    if (wf.high_rim <= -0.98) {
        return;
    }

    vec3 up = normalize(p - earth_center);
    float view_sin = max(abs(dot(rd, up)), 0.06);
    float sheet_footprint_m = t * max(u.adv_delta_and_cone.z, 1e-4) / view_sin;
    float cover = vc_cirrus(pos_en, wf, u.adv_high_and_far_center.xy, sheet_footprint_m, tex_detail_noise, tex_curl_noise);
    if (cover <= 0.002) {
        return;
    }

    // Straight down through the layer; a flat view goes through more of it.
    float depth = cover * 2.0 * wf.high_depth / max(abs(dot(rd, up)), 0.12);
    depth *= smoothstep(max_dist, max_dist * 0.58, t);
    float c_trans = exp(-depth);
    float alpha = 1.0 - c_trans;

    // Ice crystals throw light forward even more than droplets; the layer is thin, so the light that
    // passes it hardly loses its direction.
    // Most of it goes into a narrow peak; at 20 degrees little is left, which is why a halo stands out.
    float phase = VC_PI * (0.6 * min(vc_hg(cos_theta, 0.93), 2.5) + 0.4 * vc_hg(cos_theta, 0.35));
    float sun_depth = 0.5 * wf.high_depth * cover / max(light_dir.y, 0.1);
    // The veil of cirrostratus has the crystals for a halo: dark inside, a red inner edge at 21.7 degrees.
    float angle = degrees(acos(clamp(cos_theta, -1.0, 1.0)));
    vec3 past = angle - vec3(21.7, 22.0, 22.4);
    vec3 halo = 0.80 * smoothstep(vec3(-0.35), vec3(0.25), past) * exp(-max(past, vec3(0.0)) / 1.3);
    halo *= exp(-0.5 * depth);
    // The pillar stays visible through a long flat way: crystals on all of it mirror the sun alike.
    halo += 16.0 * exp(-0.5 * cover * wf.high_depth) * sun_pillar(rd, light_dir);
    halo *= smoothstep(0.55, 0.85, wf.high_type);
    vec3 light = u.light_and_flash.rgb * ((phase + halo) * exp(-0.3 * sun_depth) * smoothstep(-0.02, 0.02, light_dir.y + 0.05))
        + 0.5 * (u.sky_light_and_night.rgb + u.ground_light_and_outer.rgb);

    accum_col += transmittance * light * alpha;
    weighted_dist += t * (transmittance * alpha);
    dist_weight += transmittance * alpha;
    transmittance *= c_trans;
}

// A cloud that lets less light through counts as closed.
const float CLOSED = 0.025;

void main() {
    ivec2 low_size = ivec2(u.screen.zw);
    ivec2 dispatch_id = ivec2(gl_GlobalInvocationID.xy);
    int cb = u.frame_and_quality.y;

    ivec2 px = (cb > 1)
        ? dispatch_id * cb + ivec2(u.flags_and_bayer.y, u.flags_and_bayer.z)
        : dispatch_id;

    if (px.x >= low_size.x || px.y >= low_size.y) {
        return;
    }

    vec2 uv = (vec2(px) + 0.5) / vec2(low_size);

    // Depth-conservative 2x2 fetch for distant ridges/horizon only; keep close foreground (cockpit struts,
    // wings: raw_depth > 0.002) exact so sky clouds never punch through canopy frames and tag foreground
    // depth in out_raw_meta.g. Always store clip_raw_depth so radiance and meta depth stay 1:1 consistent.
    ivec2 full_size = ivec2(u.screen.xy);
    ivec2 fpx = clamp(ivec2(uv * vec2(full_size)), ivec2(0), full_size - 1);
    float raw_depth = texelFetch(tex_scene_depth, fpx, 0).r;
    float clip_raw_depth = raw_depth;
    if (raw_depth <= 0.002) {
        float d01 = texelFetch(tex_scene_depth, min(fpx + ivec2(1, 0), full_size - 1), 0).r;
        float d10 = texelFetch(tex_scene_depth, min(fpx + ivec2(0, 1), full_size - 1), 0).r;
        float d11 = texelFetch(tex_scene_depth, min(fpx + ivec2(1, 1), full_size - 1), 0).r;
        clip_raw_depth = min(min(raw_depth, d01), min(d10, d11));
    }
    float scene_dist = reconstruct_scene_distance(uv, clip_raw_depth);

    vec4 view_far = u.inv_proj * vec4(uv * 2.0 - 1.0, 0.0, 1.0);
    vec3 view_dir = normalize(view_far.xyz / max(abs(view_far.w), 1e-6));
    if (view_dir.z > 0.0) {
        view_dir = -view_dir;
    }
    vec3 rd = normalize(mat3(u.cam_to_world) * view_dir);
    vec3 ro = u.cam_pos_and_alt.xyz;
    float cam_alt = u.cam_pos_and_alt.w;
    vec3 earth_center = get_earth_center();

    float shell_min_m = max(u.shell_bounds.x - 150.0, 40.0);
    float shell_max_m = max(u.shell_bounds.y + 340.0, shell_min_m + 340.0);
    float outer_max_m = max(u.ground_light_and_outer.w, 130000.0);
    float max_march_dist = min(outer_max_m * 1.25, 220000.0);
    float cone_angle = max(u.adv_delta_and_cone.z, 1e-4);

    vec2 hit_inner = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + shell_min_m);
    vec2 hit_outer = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M + shell_max_m);
    vec2 hit_earth = intersect_sphere(ro, rd, earth_center, VC_EARTH_RADIUS_M - 300.0);

    bool inner_hit = (hit_inner.y > 0.0);
    bool earth_hit = (hit_earth.y > 0.0 && hit_earth.x > 0.0);
    float earth_clip = earth_hit ? hit_earth.x : max_march_dist;
    float ray_limit = min(scene_dist, min(max_march_dist, earth_clip));

    float t_start = 0.0;
    float t_end = 0.0;
    bool has_shell_interval = false;

    if (hit_outer.y > 0.0) {
        if (cam_alt < shell_min_m) {
            // Without a hit the camera is within the rounding of the sphere, half a metre below it.
            t_start = inner_hit ? max(hit_inner.y, 0.5) : 0.5;
            t_end = min(hit_outer.y, ray_limit);
            has_shell_interval = (t_end > t_start + 5.0);
        } else if (cam_alt > shell_max_m) {
            if (hit_outer.x > 0.0) {
                t_start = max(hit_outer.x, 0.5);
                float exit_t = (inner_hit && hit_inner.x > t_start) ? hit_inner.x : hit_outer.y;
                t_end = min(exit_t, ray_limit);
                has_shell_interval = (t_end > t_start + 5.0);
            }
        } else {
            t_start = 0.5;
            float exit_t = (inner_hit && hit_inner.x > 0.5) ? hit_inner.x : hit_outer.y;
            t_end = min(exit_t, ray_limit);
            has_shell_interval = (t_end > t_start + 2.0);
        }
    }

    vec3 light_dir = u.light_dir_and_elev.xyz;
    float cos_theta = dot(rd, light_dir);
    vec4 phases = vc_sun_phases(cos_theta);
    cloud_bows = bows_of_drops(cos_theta);

    vec3 accum_col = vec3(0.0);
    float transmittance = 1.0;
    float weighted_dist = 0.0;
    float dist_weight = 0.0;

    bool cirrus_before_main = (cam_alt > u.shell_bounds.w);
    if (cirrus_before_main) {
        evaluate_high_cirrus(
            ro, rd, earth_center, scene_dist, max_march_dist,
            light_dir, cos_theta,
            accum_col, transmittance, weighted_dist, dist_weight);
    }

    if (has_shell_interval && transmittance > 0.01) {
        int primary_steps = clamp(u.frame_and_quality.z, 16, 96);
        int light_steps = clamp(u.frame_and_quality.w, 3, 6);

        ivec2 bn_coord = px & 63;
        float bn = texelFetch(tex_blue_noise, bn_coord, 0).r;
        // A pixel is new only every checkerboard-squared frames, so count those.
        int turn = (u.frame_and_quality.x & 1023) / max(u.frame_and_quality.y * u.frame_and_quality.y, 1);
        vec3 jitters = fract(bn + vec3(0.0, 0.37, 0.71) + float(turn) * vec3(0.6180340, 0.7548777, 0.5698403));
        float jitter = jitters.x;

        float span = t_end - t_start;
        float march_span = min(span, 115000.0);
        float t_stop = min(t_end, t_start + march_span);
        bool inside_deck = (cam_alt >= shell_min_m && cam_alt <= shell_max_m);

        int max_iters = clamp(primary_steps * 2 + 44, 96, 156);
        float abs_rdy = abs(rd.y);
        float sheet_inv_sin = 1.0 / max(abs_rdy, 0.06);
        float budget_step = march_span / max(float(max_iters) * 0.65, 48.0);
        float vert_coarse = 48.0 / max(abs_rdy, 0.05);
        float span_coarse = march_span / max(float(primary_steps) * 0.75, 24.0);
        float coarse_cap = max(budget_step, min(vert_coarse, span_coarse));
        float vert_fine_cap = max(16.0, 38.0 / max(abs_rdy, 0.20));
        float init_coarse = min(clamp(55.0 + t_start * 0.020, 28.0, 130.0), coarse_cap * 0.85);
        float t = t_start + jitter * (inside_deck ? 14.0 : init_coarse);
        bool in_cloud = inside_deck;
        int empty_steps_in_cloud = 0;
        // Everything before t_done was searched with fine steps. Stepping back further would search the
        // frayed rim of a cloud again and again, until the last few steps jump deep into it.
        float t_done = t_start;
        float t_hit = 0.0;
        float last_ext = 0.0;
        vec3 last_radiance = vec3(0.0);

        float eye_in_cloud = 0.0;
        if (inside_deck) {
            vec2 eye_en = vec2(ro.x, -ro.z);
            eye_in_cloud = smoothstep(0.0, 0.015, matter_at(eye_en, cam_alt, map_at(eye_en), 0.0, 100.0, 100.0).ext);
        }

        for (int i = 0; i < 156; i++) {
            if (i >= max_iters || t >= t_stop || transmittance < CLOSED) {
                break;
            }

            float dt_fine = clamp(15.0 + t * 0.0034, 15.0, 148.0);
            if (inside_deck) {
                dt_fine = mix(clamp(10.0 + t * 0.024, 10.0, 46.0), dt_fine, smoothstep(180.0, 950.0, t));
            }
            dt_fine = min(dt_fine, vert_fine_cap);
            float near_coarse_cap = min(coarse_cap, mix(175.0, 355.0, smoothstep(8000.0, 55000.0, t)));
            float dt_coarse = min(clamp(80.0 + t * 0.023, dt_fine * 1.5, 630.0), near_coarse_cap);
            dt_coarse = max(dt_coarse, dt_fine * 1.25);
            float dt = in_cloud ? dt_fine : dt_coarse;

            // Smooth horizon completion avoids abrupt truncation flicker at grazing angles.
            int iters_left = max_iters - i;
            if (iters_left <= 10) {
                float rem = max(t_stop - t, dt);
                dt = mix(dt, rem / float(max(iters_left, 1)), 0.65);
            }

            vec3 p = ro + rd * t;
            float alt = height_of(p, earth_center);
            if (alt < shell_min_m - 40.0 || alt > shell_max_m + 40.0) {
                t += dt;
                continue;
            }

            vec2 pos_en = vec2(p.x, -p.z);
            CloudWeatherSample wf = map_at(pos_en);

            // A ray that searches with fine steps goes on with them: with a coarse one it would find the
            // same cloud again and step back here, until all of its steps are used up.
            if (!in_cloud && !vc_has_low(wf) && !vc_has_mid(wf)) {
                last_ext = 0.0;
                t += dt_coarse;
                continue;
            }

            float footprint_m = t * cone_angle;
            float sheet_footprint_m = footprint_m * sheet_inv_sin;
            float detail_w = in_cloud ? (1.0 - smoothstep(26000.0, 68000.0, t)) : -1.0;
            CloudMatter m = matter_at(pos_en, alt, wf, detail_w, footprint_m, sheet_footprint_m);
            if (inside_deck && t < STIR_FAR_M && m.ext > 1.0e-6) {
                stir(m, vec3(pos_en + u.adv_low_mid.xy, alt), t, eye_in_cloud);
            }
            float ext = m.ext;

            if (ext <= 1.0e-6) {
                last_ext = 0.0;
                if (in_cloud) {
                    empty_steps_in_cloud++;
                    t_done = t + dt;
                    if (empty_steps_in_cloud >= 3 && t > t_hit && (!inside_deck || t > 260.0)) {
                        in_cloud = false;
                    }
                }
                t += dt;
                continue;
            }

            // Search the last coarse step again with fine ones, from a new random place: the coarse steps
            // are much the same for all neighbours and would draw contour lines on the cloud.
            if (!in_cloud) {
                in_cloud = true;
                empty_steps_in_cloud = 0;
                t_hit = t;
                t = max(t_done, t - dt_coarse) + dt_fine * jitters.z;
                continue;
            }

            empty_steps_in_cloud = 0;

            // Between two looks the extinction is taken as a straight line; that makes the edge of a cloud
            // smooth even when a step is longer than the light reaches into it.
            float step_dist = min(dt, t - t_start + 1.0);
            float near_ramp = smoothstep(2.0, 20.0, t);
            float step_depth = 0.5 * (last_ext + ext) * near_ramp * step_dist
                * smoothstep(max_march_dist, max_march_dist * 0.65, t);
            // The part of the step that is seen, not its end, decides about the light.
            float seen_m = last_ext < 0.5 * ext ? sqrt(1.4 * step_dist / ext) : step_dist * 0.5;
            last_ext = ext;
            float back_m = clamp(step_dist - seen_m, 0.0, step_dist * 0.9);
            vec3 p_lit = p - rd * back_m;
            vec3 radiance = light_at(
                p_lit, alt - rd.y * back_m, earth_center, wf, m, light_dir, phases,
                shell_min_m, shell_max_m, light_steps, jitters.y, footprint_m, sheet_footprint_m, transmittance);
            radiance += vec3(0.10, 0.62, 0.40) * (u.glow_time_and_air.x * 0.12);
            radiance += flash_light(p_lit, alt - rd.y * back_m);

            float step_trans = exp(-step_depth);
            float step_alpha = 1.0 - step_trans;
            last_radiance = radiance;
            accum_col += radiance * (transmittance * step_alpha);
            weighted_dist += (t - back_m) * (transmittance * step_alpha);
            dist_weight += transmittance * step_alpha;
            transmittance *= step_trans;

            t += dt;
        }

        // The rest between the last look and the ground or a wing.
        if (last_ext > 0.0 && t >= t_stop) {
            float rest_alpha = 1.0 - exp(-last_ext * min(20.0, t_stop - t_start));
            accum_col += last_radiance * (transmittance * rest_alpha);
            transmittance *= 1.0 - rest_alpha;
        }

        // The march ends when almost nothing comes through. What is left would let the sky behind show in
        // spots, so the scale runs down to zero at that point.
        float open = max((transmittance - CLOSED) / (1.0 - CLOSED), 0.0);
        float fill = (1.0 - open) / max(1.0 - transmittance, 1e-4);
        accum_col *= fill;
        transmittance = open;
    }

    if (!cirrus_before_main && transmittance > 0.01) {
        evaluate_high_cirrus(
            ro, rd, earth_center, scene_dist, max_march_dist,
            light_dir, cos_theta,
            accum_col, transmittance, weighted_dist, dist_weight);
    }

    float mean_cloud_dist = dist_weight > 1e-4 ? (weighted_dist / dist_weight) : min(scene_dist, max_march_dist);
    vec4 air = haze_to(rd, mean_cloud_dist, dot(rd, u.haze_dir_and_phase.xyz));
    accum_col = accum_col * (1.0 - air.a) + air.rgb * (1.0 - transmittance);
    int beam_turn = (u.frame_and_quality.x & 1023) / max(u.frame_and_quality.y * u.frame_and_quality.y, 1);
    float beam_jitter = fract(texelFetch(tex_blue_noise, px & 63, 0).r + float(beam_turn) * 0.6180340);
    accum_col += sunbeams(
        ro, rd, earth_center, mean_cloud_dist, min(scene_dist, max_march_dist), transmittance,
        dot(rd, u.haze_dir_and_phase.xyz), beam_jitter);

    // Rain stands below the clouds: in front of them for an eye below, behind them for one above.
    float rain_scene_m = min(scene_dist, max_march_dist);
    if (u.rain.x > 0.0 && (cam_alt < u.rain.x || transmittance > 0.02)) {
        RainShaft rain = rain_shafts(
            ro, rd, earth_center, rain_scene_m, cos_theta, phases, u.frame_and_quality.z >= 64 ? 40 : 26, beam_jitter);
        if (rain.transmittance < 0.999) {
            vec4 rain_air = haze_to(rd, rain.distance_m, dot(rd, u.haze_dir_and_phase.xyz));
            vec3 light = rain.light * (1.0 - rain_air.a) + rain_air.rgb * (1.0 - rain.transmittance);
            accum_col = rain.distance_m < mean_cloud_dist || transmittance > 0.98
                ? light + accum_col * rain.transmittance
                : accum_col + light * transmittance;
            mean_cloud_dist = mix(rain.distance_m, mean_cloud_dist, clamp(
                (1.0 - transmittance) / max(2.0 - transmittance - rain.transmittance, 1e-3), 0.0, 1.0));
            transmittance *= rain.transmittance;
        }
    }
    imageStore(out_raw_cloud, px, vec4(accum_col, clamp(transmittance, 0.0, 1.0)));
    imageStore(out_raw_meta, px, vec4(mean_cloud_dist, clip_raw_depth, 0.0, 0.0));
}
