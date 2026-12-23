// Procedural 1944 airfield runway, shoulder and dispersal-apron PBR shader.
// Protected project-original shader (ADR-0015).
//
// Surface types (surface_type uniform):
//   0 = Concrete         (1944 RAF Bomber Command Class A / permanent Fliegerhorst 4.5 m slabs)
//   1 = Tarmac           (weathered tarred macadam / asphalt paving lanes)
//   2 = Grass            (forward Feldflugplatz / grass ALG rolled turf + compacted wheel tracks)
//   3 = SommerfeldTrack  (1944 Normandy Allied ALG interlocking PSP/SMT steel matting over earth)
//   4 = DesertSand       (North Africa compacted desert sand & gravel flat + wind ripples)
//   5 = CrushedLimestone (Mediterranean crushed pale limestone macadam + terracotta dust)
//   6 = CompactedEarth   (Eastern Front rolled black-earth / clay strip + wheel ruts)
//   7 = WinterSnow       (Winter compacted snow/ice strip + packed gear tracks)
//
// Vertex attributes:
//   UV   = (metres across from centreline, metres along from south threshold)
//   UV2  = (absolute ENU east, absolute ENU -north) for terrain ortho sampling
//   COLOR.r = deck weight (1.0 on runway/apron deck, ramping to 0.0 across outer shoulder)
//   COLOR.g = apron flag (0.0 runway, 1.0 dispersal apron / taxiway)
//   COLOR.b = shoulder blend (1.0 runway + inner verge, 0.0 at outer terrain skirt)
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"

uniform int surface_type = 3;
uniform float runway_length = 1200.0;
uniform float runway_half_width = 22.0;
uniform bool painted_centreline = false;
uniform bool threshold_markers = true;
uniform vec3 verge_tint : source_color = vec3(0.165, 0.138, 0.101);
uniform float verge_tint_strength = 0.0;

uniform sampler2D ortho_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 ortho_rect = vec4(-20000.0, -20000.0, 40000.0, 40000.0);
uniform float ortho_enabled = 0.0;
uniform sampler2DArray ground_detail_albedo_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray ground_detail_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float ground_detail_enabled = 0.0;

// Weather-reactive wet surface, puddles, ripples & snow dusting (0 = dry baseline invariant).
uniform float weather_wetness = 0.0;
uniform float weather_puddles = 0.0;
uniform float weather_ripples = 0.0;
uniform float weather_snow = 0.0;
uniform float weather_flash = 0.0;
uniform float weather_time = 0.0;
uniform float weather_night = 0.0;
uniform vec3 weather_sun_dir = vec3(-0.426, 0.669, 0.609);
uniform vec3 weather_sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 weather_sky_top : source_color = vec3(0.15, 0.32, 0.62);
uniform vec3 weather_sun_color : source_color = vec3(1.0, 1.0, 1.0);
#include "cloud_shadow_map.gdshaderinc"

varying vec2 metric_uv;
varying vec2 enu_pos;
varying vec3 world_pos;
varying vec3 v_flags;
varying vec3 v_world_nrm;

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm3(vec2 p) {
    float v = 0.0;
    float a = 0.55;
    for (int i = 0; i < 3; i++) {
        v += a * value_noise(p);
        p = p * 2.07 + vec2(17.3, 9.1);
        a *= 0.48;
    }
    return v;
}

void vertex() {
    metric_uv = UV;
    enu_pos = UV2;
    v_flags = COLOR.rgb;
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

// Multi-scale concentric raindrop ring gradient in metric runway coordinates.
// Uses a 2x2 neighborhood across two incommensurate raindrop scales (~20-35 cm rings)
// so impacts expand seamlessly across cell borders without clipping or oversized rings.
vec2 compute_rain_ripples(vec2 pos_m, float t) {
    vec2 grad = vec2(0.0);
    for (int layer = 0; layer < 2; layer++) {
        float scale = (layer == 0) ? 1.50 : 2.65;
        float speed = (layer == 0) ? 1.35 : 1.90;
        vec2 uv = pos_m * scale + vec2(float(layer) * 23.7, float(layer) * 11.3);
        vec2 base_cell = floor(uv);
        vec2 local_f = fract(uv);
        vec2 step_dir = vec2(local_f.x < 0.5 ? -1.0 : 1.0, local_f.y < 0.5 ? -1.0 : 1.0);

        for (int iy = 0; iy < 2; iy++) {
            for (int ix = 0; ix < 2; ix++) {
                vec2 cell = base_cell + vec2(ix == 0 ? 0.0 : step_dir.x, iy == 0 ? 0.0 : step_dir.y);
                float seed = hash12(cell + vec2(float(layer) * 7.1, 13.7));
                float raw_phase = t * speed + seed;
                float cycle = floor(raw_phase);
                float phase = fract(raw_phase);
                vec2 drop_off = vec2(
                    hash12(cell + vec2(cycle * 17.3, 5.1)),
                    hash12(cell + vec2(3.7, cycle * 29.7))
                ) * 0.74 + 0.13;
                vec2 d = (cell + drop_off) - uv;
                float r = length(d);
                float ring_r = phase * 0.72;
                float wave_dist = r - ring_r;
                float env = exp(-abs(wave_dist) * 13.0)
                    * (1.0 - phase) * (1.0 - phase * 0.35)
                    * smoothstep(0.0, 0.08, phase)
                    * (1.0 - smoothstep(0.38, 0.80, r));
                float wave = sin(wave_dist * 30.0) * env;
                grad += (d / max(r, 1e-4)) * wave * (layer == 0 ? 0.58 : 0.42);
            }
        }
    }
    return grad;
}

void fragment() {
    vec2 p = metric_uv;
    float across = p.x;
    float along = p.y;
    float abs_x = abs(across);
    float deck_w = v_flags.r;
    float is_apron = v_flags.g;
    float shoulder_w = v_flags.b;

    // Screen-space metric footprint (isotropic & axis-aligned) + camera distance
    // for shimmer-free multi-band mip/distance fading.
    vec2 dpx = dFdx(p);
    vec2 dpy = dFdy(p);
    vec2 edx = dFdx(enu_pos);
    vec2 edy = dFdy(enu_pos);
    float fp_across = sqrt(dpx.x * dpx.x + dpy.x * dpy.x);
    float fp_along = sqrt(dpx.y * dpx.y + dpy.y * dpy.y);
    float footprint = max(fp_across, fp_along);
    float cam_dist = length(CAMERA_POSITION_WORLD - world_pos);
    float fine_aa = 1.0 - smoothstep(0.04, 0.30, footprint);
    float mid_aa = 1.0 - smoothstep(0.18, 1.40, footprint);

    // Multi-scale organic weathering noise (including ~180 m strip-scale macro field).
    float ultra_broad_n = fbm3(p * 0.0055 + vec2(3.7, 14.2));
    float broad_n = fbm3(p * 0.016 + vec2(1.9, 6.4));
    float macro_n = fbm3(p * 0.065);
    float mid_n = fbm3(p * 0.34 + vec2(4.2, 11.7));
    float fine_n = fine_aa > 0.001 ? value_noise(p * 5.2) : 0.5;
    float micro_n = fine_aa > 0.001 ? value_noise(p * 22.0) : 0.5;

    // Underlying Sentinel-2 terrain ortho + matching terrain.gdshader micro-grain
    // so the graded 22 m shoulder blends invisibly into the surrounding landscape.
    vec3 terrain_col = vec3(0.13, 0.16, 0.09);
    if (ortho_enabled > 0.5) {
        vec2 ouv = clamp((enu_pos - ortho_rect.xy) / ortho_rect.zw, vec2(0.0), vec2(1.0));
        vec2 odx = dFdx(enu_pos) / ortho_rect.zw;
        vec2 ody = dFdy(enu_pos) / ortho_rect.zw;
        terrain_col = textureGrad(ortho_tex, ouv, odx, ody).rgb;
    }
    float t_macro = 1.0 - smoothstep(1.0, 16.0, footprint * footprint);
    float t_fine = 1.0 - smoothstep(0.025, 0.35, footprint * footprint);
    float t_grain = (value_noise(world_pos.xz * 0.25) - 0.5) * 0.10 * t_macro
        + (value_noise(world_pos.xz * 1.7) - 0.5) * 0.04 * t_fine;
    terrain_col *= 1.0 + t_grain;

    // Compacted dusty Normandy earth / verge soil (bridges surface -> terrain grass).
    vec3 earth_col = mix(vec3(0.135, 0.112, 0.082), vec3(0.195, 0.165, 0.120), mid_n);
    earth_col = mix(earth_col, terrain_col * vec3(1.06, 0.96, 0.82), 0.38);
    if (verge_tint_strength > 0.001) {
        earth_col = mix(earth_col, verge_tint * (0.82 + 0.36 * mid_n), clamp(verge_tint_strength, 0.0, 1.0));
    }
    vec3 verge_earth = earth_col;

    // Base surface shading outputs (in linear space).
    vec3 surf_col = vec3(0.18, 0.175, 0.16);
    float surf_rough = 0.88;
    float surf_metal = 0.0;
    vec2 slope = vec2(0.0);
    float surf_joint = 0.0;
    float surf_rut = 0.0;
    float surf_steel = 0.0;

    // Broad, natural runway touchdown & wheel-track envelope (active on runway, not apron).
    float runway_body = (1.0 - is_apron) * smoothstep(0.0, 24.0, along)
        * (1.0 - smoothstep(runway_length - 24.0, runway_length, along));
    // Touchdown zones 110..380 m from each threshold, spread broadly across varied aircraft tracks.
    float td_south = smoothstep(70.0, 175.0, along) * (1.0 - smoothstep(260.0, 440.0, along));
    float td_north = smoothstep(runway_length - 440.0, runway_length - 260.0, along)
        * (1.0 - smoothstep(runway_length - 175.0, runway_length - 70.0, along));
    float td_zone = max(td_south, td_north);
    float track_band = exp(-pow((abs_x - 3.2) / 3.8, 2.0)) * 0.72
        + exp(-pow(abs_x / 4.2, 2.0)) * 0.35;
    float streak_n = fbm3(vec2(across * 0.85, along * 0.018));
    float tyre_wear = runway_body * track_band * (0.14 + 0.86 * td_zone)
        * smoothstep(0.22, 0.82, streak_n);

    // Engine oil & glycol drip staining at run-up pads and dispersal apron hardstandings.
    float runup_zone = (1.0 - is_apron)
        * smoothstep(75.0, 125.0, along) * (1.0 - smoothstep(145.0, 225.0, along))
        * exp(-pow(abs_x / 2.6, 2.0));
    float apron_oil = is_apron * smoothstep(0.58, 0.82, fbm3(p * 0.19 + vec2(31.0, 7.0)))
        * smoothstep(0.42, 0.76, value_noise(p * 0.90));
    float oil_stain = clamp(runup_zone * smoothstep(0.32, 0.78, mid_n) * 0.55 + apron_oil * 0.82, 0.0, 1.0);

    if (surface_type == 0) {
        // ---- CONCRETE (1944 RAF Bomber Command Class A / Fliegerhorst) ----
        // 4.5 m x 4.5 m (~15x15 ft) poured concrete slabs with weathered bituminous joints.
        vec2 slab_uv = p / 4.5;
        vec2 slab_id = floor(slab_uv);
        vec2 slab_f = fract(slab_uv);
        float slab_hash = hash12(slab_id);
        float slab_warm = hash12(slab_id + vec2(19.7, 5.3));

        // Aged wartime olive-buff / cool-limestone poured concrete (toned to natural outdoor albedo).
        vec3 warm_conc = vec3(0.215, 0.205, 0.180);
        vec3 cool_conc = vec3(0.175, 0.178, 0.172);
        surf_col = mix(cool_conc, warm_conc, slab_warm);
        surf_col *= 0.86 + 0.26 * slab_hash;
        // Broad wartime grime & moisture patina across multiple slabs.
        surf_col *= 0.82 + 0.30 * broad_n;
        surf_col *= 0.91 + 0.18 * macro_n;
        // Fine broom-finish & stone aggregate micro-grain.
        surf_col *= 1.0 + ((fine_n - 0.5) * 0.09 + (micro_n - 0.5) * 0.07) * fine_aa;

        // Subtle, narrow bituminous expansion joints (~2.4 cm wide) broken up by dust/wear.
        float j_wobble = (mid_n - 0.5) * 0.006;
        float dist_jx = min(slab_f.x, 1.0 - slab_f.x) * 4.5;
        float dist_jy = min(slab_f.y, 1.0 - slab_f.y) * 4.5;
        float j_width = max(0.018, footprint * 0.95);
        float jx = 1.0 - smoothstep(0.010, 0.010 + j_width, dist_jx + j_wobble);
        float jy = 1.0 - smoothstep(0.010, 0.010 + j_width, dist_jy - j_wobble);
        float joint_wear = 0.55 + 0.45 * mid_n;
        float joint = max(jx, jy) * mid_aa * joint_wear;
        surf_joint = joint;

        surf_col = mix(surf_col, vec3(0.065, 0.062, 0.056), joint * 0.55);
        // Dust and sparse grass tufts collecting in outer-slab joints.
        float outer_tuft = smoothstep(runway_half_width - 7.0, runway_half_width, abs_x);
        float joint_grass = joint * outer_tuft * smoothstep(0.40, 0.72, mid_n);
        surf_col = mix(surf_col, terrain_col * vec3(0.85, 1.04, 0.76), joint_grass * 0.78);
        // Light soil dust blown onto the outer 3 m of the slab edges.
        surf_col = mix(surf_col, earth_col, outer_tuft * smoothstep(0.45, 0.82, macro_n) * 0.35);

        float gx = (slab_f.x < 0.5 ? -1.0 : 1.0) * jx;
        float gy = (slab_f.y < 0.5 ? -1.0 : 1.0) * jy;
        slope = vec2(gx, gy) * 0.14 * mid_aa
            + vec2(fine_n - 0.5, micro_n - 0.5) * 0.09 * fine_aa;

        // Rubber touchdown marks and dark oil stains.
        surf_col = mix(surf_col, vec3(0.052, 0.050, 0.048), tyre_wear * 0.55);
        surf_col = mix(surf_col, vec3(0.040, 0.036, 0.030), oil_stain * 0.62);
        surf_rough = clamp(0.89 - joint * 0.10 - oil_stain * 0.24 - tyre_wear * 0.08
            + (fine_n - 0.5) * 0.08 * fine_aa, 0.48, 0.96);
    } else if (surface_type == 1) {
        // ---- TARMAC / ASPHALT (Permanent Luftwaffe Fliegerhorst / resurfaced RAF) ----
        // 3.8 m longitudinal paving lanes with subtle joints and rectangular patch repairs.
        float lane_id = floor((across + 40.0) / 3.8);
        float lane_f = fract((across + 40.0) / 3.8);
        float lane_var = hash12(vec2(lane_id, 3.1));
        float lane_seam = (1.0 - smoothstep(0.012, 0.012 + max(0.025, footprint * 0.85),
            min(lane_f, 1.0 - lane_f) * 3.8)) * mid_aa;
        surf_joint = lane_seam;

        vec3 dark_tar = vec3(0.082, 0.085, 0.088);
        vec3 worn_tar = vec3(0.142, 0.145, 0.140);
        surf_col = mix(dark_tar, worn_tar, 0.30 + 0.42 * broad_n + 0.20 * lane_var);
        surf_col *= 0.88 + 0.24 * macro_n;

        // Occasional irregular wartime asphalt patch repairs (varied size/offset, soft blend).
        vec2 patch_cell = floor(p / vec2(7.5, 11.0));
        float patch_seed = hash12(patch_cell + vec2(11.3, 4.7));
        float patch_on = step(0.92, patch_seed);
        vec2 patch_f = fract(p / vec2(7.5, 11.0));
        vec2 p_off = vec2(hash12(patch_cell + vec2(3.1, 8.2)), hash12(patch_cell + vec2(9.7, 1.4))) * 0.25;
        vec2 p_min = 0.14 + p_off;
        vec2 p_max = 0.60 + p_off;
        float patch_box = smoothstep(p_min.x, p_min.x + 0.04, patch_f.x)
            * (1.0 - smoothstep(p_max.x - 0.04, p_max.x, patch_f.x))
            * smoothstep(p_min.y, p_min.y + 0.04, patch_f.y)
            * (1.0 - smoothstep(p_max.y - 0.04, p_max.y, patch_f.y));
        surf_col = mix(surf_col, dark_tar * 0.84, patch_on * patch_box * 0.42);
        surf_col = mix(surf_col, vec3(0.052, 0.052, 0.054), lane_seam * 0.30);

        // Fine stone-chip asphalt aggregate.
        surf_col *= 1.0 + ((fine_n - 0.5) * 0.12 + (micro_n - 0.5) * 0.10) * fine_aa;

        // Touchdown rubber & oil stains.
        surf_col = mix(surf_col, vec3(0.036, 0.036, 0.038), tyre_wear * 0.54);
        surf_col = mix(surf_col, vec3(0.030, 0.028, 0.026), oil_stain * 0.62);

        slope = vec2(fine_n - 0.5, micro_n - 0.5) * 0.15 * fine_aa;
        surf_rough = clamp(0.86 - patch_on * patch_box * 0.08 - oil_stain * 0.26 - tyre_wear * 0.08
            + (micro_n - 0.5) * 0.10 * fine_aa, 0.42, 0.96);
    } else if (surface_type == 2) {
        // ---- GRASS STRIP (Forward Luftwaffe Feldflugplatz / grass aerodrome) ----
        // Rolled / mown turf bands anchored to local theatre terrain ortho.
        float mow_band = sin(across * 0.52) * 0.5 + 0.5;
        vec3 lush_turf = mix(terrain_col * vec3(0.95, 1.09, 0.86), vec3(0.105, 0.145, 0.068), 0.36);
        vec3 dry_turf = mix(terrain_col * vec3(1.12, 1.02, 0.78), vec3(0.175, 0.165, 0.098), 0.36);
        surf_col = mix(lush_turf, dry_turf, 0.26 + 0.42 * broad_n + 0.14 * mow_band);

        // Compacted ochre-brown mud/earth wheel ruts & worn grass tracks.
        float rut_tracks = runway_body * (
            exp(-pow((abs_x - 1.6) / 2.2, 2.0)) * 0.65
            + exp(-pow((abs_x - 4.6) / 2.8, 2.0)) * 0.42
            + exp(-pow(abs_x / 1.4, 2.0)) * 0.35
        ) * (0.40 + 0.60 * streak_n);
        float apron_dirt = is_apron * smoothstep(0.28, 0.74, macro_n) * 0.68;
        float dirt_wear = clamp(rut_tracks * (0.45 + 0.55 * td_zone) + apron_dirt, 0.0, 0.85);
        surf_rut = clamp(rut_tracks, 0.0, 1.0);
        surf_col = mix(surf_col, earth_col, dirt_wear);
        surf_col = mix(surf_col, vec3(0.055, 0.048, 0.036), oil_stain * 0.52);

        // Crisp close-up grass blade & soil clod micro-texture.
        float blade_n = fine_aa > 0.001 ? value_noise(vec2(p.x * 16.0, p.y * 12.0)) : 0.5;
        surf_col *= 1.0 + ((fine_n - 0.5) * 0.16 + (blade_n - 0.5) * 0.14 + (micro_n - 0.5) * 0.10) * fine_aa;

        slope = vec2(blade_n - 0.5, fine_n - 0.5) * 0.22 * fine_aa;
        surf_rough = clamp(0.94 - oil_stain * 0.16 + (fine_n - 0.5) * 0.05, 0.68, 0.98);
    } else if (surface_type == 3) {
        // ---- SOMMERFELD TRACK / PSP MAT (1944 Allied Normandy ALG) ----
        // Interlocking Marston Mat (Pierced Steel Planking): 3.05 m x 0.38 m transverse planks
        // laid in staggered running bond with flat stamped steel faces, narrow longitudinal
        // ribs, and 3 rows of 6.4 cm punched holes over compacted Normandy earth & sparse grass.
        //
        // Multi-band mip + distance fade (mirrored in AirfieldSurfaceProfile.Psp*Fade):
        //   1. Perforations & flutes fade by ~35-42 m / 0.075 m footprint into exact area average.
        //   2. Per-plank 0.38 m tonal/rust variation fades by ~95 m / 0.24 m along-footprint so
        //      mid-range views never alias into a uniform horizontal waffle.
        //   3. Large-scale replaced mat bays, prop-wash / wheel wear lanes, and chalk-clay dust
        //      patches carry authentic 1944 ALG variation cleanly from 50 m out to 2+ km.
        float plank_w = 0.38;
        float plank_l = 3.05;
        float row_idx = floor(along / plank_w);
        float stagger = mod(row_idx, 2.0) * 0.5;
        vec2 plank_coord = vec2(across / plank_l + stagger, along / plank_w);
        vec2 plank_id = floor(plank_coord);
        vec2 plank_f = fract(plank_coord);
        float p_hash = hash12(plank_id);
        float p_rust = hash12(plank_id + vec2(7.3, 23.1));

        float psp_detail = (1.0 - smoothstep(0.018, 0.075, footprint))
            * (1.0 - smoothstep(12.0, 42.0, cam_dist));
        float plank_var_fade = (1.0 - smoothstep(0.040, 0.16, fp_along))
            * (1.0 - smoothstep(16.0, 65.0, cam_dist));
        float seam_x_fade = (1.0 - smoothstep(0.10, 0.45, fp_across))
            * (1.0 - smoothstep(25.0, 115.0, cam_dist));

        float seam_aa_x = max(0.012, fp_across * 0.85);
        float seam_aa_y = max(0.010, fp_along * 0.85);
        float edge_x = min(plank_f.x, 1.0 - plank_f.x) * plank_l;
        float edge_y = min(plank_f.y, 1.0 - plank_f.y) * plank_w;
        float seam_x = (1.0 - smoothstep(0.006, 0.006 + seam_aa_x, edge_x)) * seam_x_fade;
        float seam_y = (1.0 - smoothstep(0.005, 0.005 + seam_aa_y, edge_y)) * psp_detail;
        float plank_seam = max(seam_x * 0.65, seam_y);

        // 3 rows of 24 punched circular holes (~5.8 cm visual core) per 3.05 m x 0.38 m plank.
        vec2 hole_uv = vec2(plank_f.x * 24.0, plank_f.y * 3.0);
        vec2 hole_cell = fract(hole_uv) - 0.5;
        float hole_r = length(hole_cell);
        float hole_edge_aa = max(0.045, footprint * 2.4);
        float hole_mask = psp_detail > 0.001
            ? (1.0 - smoothstep(0.21 - hole_edge_aa, 0.21 + hole_edge_aa, hole_r)) * psp_detail
            : 0.0;
        // Flat stamped steel with two narrow depressed longitudinal flutes between the 3 hole rows.
        float flute_dist = min(abs(plank_f.y - 0.3333), abs(plank_f.y - 0.6667));
        float flute = psp_detail > 0.001
            ? (1.0 - smoothstep(0.028, 0.062, flute_dist)) * psp_detail
            : 0.0;

        // Large-scale wartime ALG variation (readable at 50 m .. 2 km, zero aliasing):
        // (a) Replaced / relaid PSP mat bays (~12 m x 44 m and ~22 m x 85 m soft-edged sections)
        //     with organic domain warp so bays never read as a regular grid from altitude.
        vec2 bay_warp = vec2(macro_n - 0.5, mid_n - 0.5) * 0.28;
        vec2 bay_a_uv = vec2((across + 30.0) / 12.0, along / 44.0) + bay_warp;
        vec2 bay_a_id = floor(bay_a_uv);
        vec2 bay_a_f = fract(bay_a_uv);
        float bay_a_edge = smoothstep(0.0, 0.14, min(bay_a_f.x, 1.0 - bay_a_f.x))
            * smoothstep(0.0, 0.12, min(bay_a_f.y, 1.0 - bay_a_f.y));
        float bay_a_tone = (hash12(bay_a_id + vec2(5.1, 13.7)) - 0.5) * bay_a_edge;
        float bay_a_rust = hash12(bay_a_id + vec2(29.3, 4.1)) * bay_a_edge;

        vec2 bay_b_uv = vec2((across + 44.0) / 22.0, along / 85.0) + bay_warp * 0.5;
        vec2 bay_b_id = floor(bay_b_uv);
        vec2 bay_b_f = fract(bay_b_uv);
        float bay_b_edge = smoothstep(0.0, 0.18, min(bay_b_f.x, 1.0 - bay_b_f.x))
            * smoothstep(0.0, 0.14, min(bay_b_f.y, 1.0 - bay_b_f.y));
        float bay_b_tone = (hash12(bay_b_id + vec2(41.7, 19.2)) - 0.5) * bay_b_edge;
        float oil_mottle = smoothstep(0.44, 0.78, fbm3(p * 0.085 + vec2(12.4, 27.9)));

        // (b) Longitudinal wear lanes: prop-wash scoured centre corridor + worn gear tracks
        //     + dusty Normandy ochre-clay verge accumulation along the outer 6-8 m of the deck.
        float centre_corridor = runway_body * exp(-pow(abs_x / 6.5, 2.0))
            * (0.65 + 0.35 * streak_n);
        float gear_tracks = runway_body * (
            exp(-pow((abs_x - 2.6) / 1.9, 2.0)) * 0.80
            + exp(-pow((abs_x - 5.4) / 2.2, 2.0)) * 0.38
        ) * (0.45 + 0.55 * streak_n);
        float edge_dust = smoothstep(runway_half_width - 9.0, runway_half_width - 0.5, abs_x);
        float apron_pad = is_apron * smoothstep(0.36, 0.76, broad_n * 0.55 + macro_n * 0.45);

        // Compacted Normandy clay/earth & patchy green grass pushing through the matting.
        float grass_clump = smoothstep(0.46, 0.76, macro_n * 0.55 + mid_n * 0.45 + edge_dust * 0.34);
        vec3 under_earth = mix(earth_col * 0.78, terrain_col * vec3(0.84, 1.02, 0.72), grass_clump * 0.70);
        vec3 hole_col = under_earth * 0.68;

        // Weathered wartime steel: olive-gunmetal + warm rust-ochre + faded per-plank variation.
        float p_hash_eff = mix(0.5, p_hash, plank_var_fade);
        float p_rust_eff = mix(0.5, p_rust, plank_var_fade);
        vec3 steel_dark = vec3(0.102, 0.104, 0.098);
        vec3 steel_rust = vec3(0.175, 0.128, 0.088);
        float rust_mix = clamp(
            0.22 + 0.34 * p_rust_eff * (0.45 + 0.55 * broad_n)
            + 0.24 * bay_a_rust + 0.16 * ultra_broad_n,
            0.0, 0.92);
        vec3 steel_col = mix(steel_dark, steel_rust, rust_mix);
        steel_col *= 0.88 + 0.24 * p_hash_eff;
        // Large-scale bay tone and ~180 m chalk-dust / damp moisture variation.
        steel_col *= 1.0 + bay_a_tone * 0.26 + bay_b_tone * 0.20;
        steel_col *= 0.84 + 0.34 * ultra_broad_n;
        steel_col *= 0.90 + 0.20 * macro_n;

        // Irregular Normandy chalk-clay dust, mud smears and outer verge encroachment.
        float mud_patch = clamp(
            0.18 + 0.42 * smoothstep(0.28, 0.78, ultra_broad_n * 0.45 + broad_n * 0.35 + mid_n * 0.20)
            + edge_dust * 0.44 - centre_corridor * 0.24 - tyre_wear * 0.14,
            0.0, 0.90);
        vec3 dusty_clay = mix(earth_col * 0.96, vec3(0.235, 0.205, 0.158), 0.30 * ultra_broad_n);
        steel_col = mix(steel_col, dusty_clay, mud_patch * 0.60);
        // Lighter scoured/burnished steel-dust sheen down the central prop-wash corridor.
        steel_col = mix(steel_col, steel_col * vec3(1.16, 1.15, 1.12) + vec3(0.015, 0.014, 0.011),
            centre_corridor * 0.45 * (1.0 - tyre_wear * 0.65));
        // Scattered grass blades peeking through outer matting zones.
        float outer_tuft = edge_dust * smoothstep(0.54, 0.78, mid_n) * smoothstep(0.42, 0.76, fine_n);
        steel_col = mix(steel_col, terrain_col * vec3(0.86, 1.05, 0.74), outer_tuft * 0.62);

        // Area-averaged far appearance (~18% hole area + ~82% dusty weathered steel).
        vec3 far_avg = mix(steel_col, hole_col, 0.18);
        float hole_or_seam = clamp(max(hole_mask, plank_seam * 0.76), 0.0, 1.0);
        vec3 near_psp = mix(steel_col, hole_col, hole_or_seam);
        near_psp *= 1.0 - flute * 0.14 + ((fine_n - 0.5) * 0.07 + (micro_n - 0.5) * 0.05) * fine_aa;
        surf_col = mix(far_avg, near_psp, psp_detail);
        // Keep transverse 3.05 m section seams softly visible in the intermediate band.
        surf_col = mix(surf_col, hole_col, seam_x * 0.32 * (1.0 - psp_detail));

        // Darker worn main-gear track lanes, touchdown rubber, and apron oil/exhaust pads.
        float track_dark = clamp(tyre_wear * 0.56 + gear_tracks * (0.20 + 0.32 * td_zone), 0.0, 0.72);
        surf_col = mix(surf_col, vec3(0.044, 0.042, 0.038), track_dark);
        surf_col = mix(surf_col, vec3(0.036, 0.032, 0.026),
            clamp(oil_stain * 0.62 + apron_pad * 0.24 + oil_mottle * runway_body * 0.16, 0.0, 0.72));

        // Subtle dusty-steel metallic sheen (stronger in scoured wear lanes, matte on mud).
        float clean_steel = (1.0 - hole_or_seam) * (1.0 - mud_patch * 0.76) * (1.0 - oil_stain * 0.5);
        surf_joint = max(hole_or_seam, seam_x * 0.45);
        surf_steel = clean_steel;
        float far_metal = clamp(0.08 + 0.08 * centre_corridor - 0.05 * mud_patch, 0.02, 0.16);
        surf_metal = mix(far_metal, 0.20 * clean_steel, psp_detail);
        surf_rough = clamp(
            mix(0.84 - 0.08 * centre_corridor + 0.06 * mud_patch,
                0.70 + hole_or_seam * 0.24 + mud_patch * 0.18 + flute * 0.06, psp_detail)
            - oil_stain * 0.20 - track_dark * 0.06,
            0.46, 0.96);

        // Crisp, flat sheet-metal relief fading cleanly with psp_detail.
        if (psp_detail > 0.001) {
            float rim_band = smoothstep(0.18, 0.22, hole_r) * (1.0 - smoothstep(0.22, 0.28, hole_r));
            vec2 hole_slope = -normalize(hole_cell + vec2(1e-5)) * rim_band * 0.11 * psp_detail;
            float flute_sign = (plank_f.y < 0.5)
                ? (plank_f.y < 0.3333 ? 1.0 : -1.0)
                : (plank_f.y < 0.6667 ? 1.0 : -1.0);
            float flute_slope = flute_sign * flute * 0.10 * psp_detail;
            slope = vec2(hole_slope.x, hole_slope.y + flute_slope)
                + vec2(fine_n - 0.5, micro_n - 0.5) * 0.07 * fine_aa;
        }
    } else if (surface_type == 4) {
        // ---- COMPACTED DESERT SAND & GRAVEL FLAT (North Africa / Levant) ----
        float aeolian = value_noise(vec2(across * 1.4, along * 0.18 + macro_n * 1.8));
        float ripple_fine = value_noise(vec2(across * 8.0 + mid_n * 2.0, along * 2.2));
        float gravel_speck = smoothstep(0.62, 0.88, micro_n) * fine_aa;
        vec3 sand_ochre = mix(vec3(0.355, 0.275, 0.175), vec3(0.435, 0.355, 0.240), broad_n);
        vec3 alkali_salt = vec3(0.485, 0.435, 0.345);
        float alkali = smoothstep(0.56, 0.86, ultra_broad_n) * (1.0 - track_band * 0.45);
        surf_col = mix(sand_ochre, alkali_salt, alkali * 0.35);
        surf_col *= 0.90 + 0.18 * aeolian + (fine_n - 0.5) * 0.07;
        surf_col = mix(surf_col, surf_col * 0.72, gravel_speck * 0.25);

        float desert_rut = runway_body * (
            exp(-pow((abs_x - 2.6) / 2.2, 2.0)) * 0.78
            + exp(-pow((abs_x - 5.2) / 2.6, 2.0)) * 0.40
        ) * (0.45 + 0.55 * streak_n);
        surf_rut = clamp(desert_rut + tyre_wear * 0.35, 0.0, 1.0);
        surf_col = mix(surf_col, vec3(0.285, 0.215, 0.135), surf_rut * 0.36);
        surf_col = mix(surf_col, vec3(0.115, 0.095, 0.072), oil_stain * 0.58);

        verge_earth = mix(vec3(0.34, 0.265, 0.175), terrain_col * vec3(1.04, 1.00, 0.92), 0.35);
        if (verge_tint_strength > 0.001) {
            verge_earth = mix(verge_earth, verge_tint * (0.85 + 0.30 * mid_n), clamp(verge_tint_strength, 0.0, 1.0));
        }
        slope = vec2(ripple_fine - 0.5, (aeolian - 0.5) * 0.6) * 0.16 * fine_aa;
        surf_rough = clamp(0.93 - surf_rut * 0.06 - oil_stain * 0.15 + (fine_n - 0.5) * 0.05, 0.72, 0.98);
    } else if (surface_type == 5) {
        // ---- CRUSHED LIMESTONE MACADAM (Mediterranean / Sicily / Italy / Greece) ----
        float coarse_stone = value_noise(p * 1.9);
        float aggregate = smoothstep(0.30, 0.78, micro_n * 0.55 + fine_n * 0.45);
        vec3 lime_pale = vec3(0.395, 0.368, 0.312);
        vec3 lime_buff = vec3(0.325, 0.285, 0.228);
        vec3 terra_dust = vec3(0.285, 0.210, 0.150);
        surf_col = mix(lime_buff, lime_pale, smoothstep(0.25, 0.78, macro_n * 0.55 + coarse_stone * 0.45));
        surf_col *= 0.88 + 0.24 * aggregate * fine_aa + 0.12 * broad_n;
        float roller_seam = smoothstep(0.86, 0.98, abs(sin(across * (3.14159 / 3.8)))) * mid_aa * 0.15;
        surf_col *= 1.0 - roller_seam;

        float edge_terra = smoothstep(runway_half_width - 7.5, runway_half_width - 0.4, abs_x) * (0.45 + 0.55 * mid_n);
        surf_col = mix(surf_col, terra_dust, edge_terra * 0.42);
        float track_dark = clamp(tyre_wear * 0.64, 0.0, 0.68);
        surf_col = mix(surf_col, vec3(0.085, 0.080, 0.072), track_dark);
        surf_col = mix(surf_col, vec3(0.068, 0.060, 0.050), oil_stain * 0.64);

        verge_earth = mix(terra_dust * 0.88, terrain_col * vec3(1.06, 0.98, 0.88), 0.40);
        if (verge_tint_strength > 0.001) {
            verge_earth = mix(verge_earth, verge_tint * (0.85 + 0.30 * mid_n), clamp(verge_tint_strength, 0.0, 1.0));
        }
        slope = vec2(fine_n - 0.5, micro_n - 0.5) * 0.21 * fine_aa;
        surf_rough = clamp(0.89 - track_dark * 0.12 - oil_stain * 0.18 + (coarse_stone - 0.5) * 0.07, 0.60, 0.97);
    } else if (surface_type == 6) {
        // ---- COMPACTED BLACK-EARTH / CLAY STRIP (Eastern Front VVS / Forward Feldflugplatz) ----
        vec3 black_earth = vec3(0.095, 0.084, 0.068);
        vec3 clay_loam = vec3(0.165, 0.136, 0.098);
        surf_col = mix(black_earth, clay_loam, smoothstep(0.28, 0.76, broad_n * 0.6 + macro_n * 0.4));
        float turf_patch = smoothstep(0.52, 0.82, macro_n * 0.6 + mid_n * 0.4) * (1.0 - tyre_wear * 0.65);
        surf_col = mix(surf_col, terrain_col * vec3(0.88, 1.02, 0.78), turf_patch * 0.38);

        float earth_rut = runway_body * (
            exp(-pow((abs_x - 2.4) / 1.8, 2.0)) * 0.85
            + exp(-pow((abs_x - 4.9) / 2.2, 2.0)) * 0.44
        ) * (0.48 + 0.52 * streak_n);
        surf_rut = clamp(earth_rut + tyre_wear * 0.42, 0.0, 1.0);
        surf_col = mix(surf_col, vec3(0.062, 0.052, 0.040), surf_rut * 0.55);
        surf_col = mix(surf_col, vec3(0.048, 0.042, 0.032), oil_stain * 0.68);
        surf_col *= 0.92 + 0.16 * mid_n + (fine_n - 0.5) * 0.08 * fine_aa;

        verge_earth = mix(vec3(0.115, 0.098, 0.076), terrain_col * vec3(0.95, 0.98, 0.86), 0.42);
        if (verge_tint_strength > 0.001) {
            verge_earth = mix(verge_earth, verge_tint * (0.85 + 0.30 * mid_n), clamp(verge_tint_strength, 0.0, 1.0));
        }
        slope = vec2(fine_n - 0.5, (mid_n - 0.5) * 0.7) * 0.24 * fine_aa;
        surf_rough = clamp(0.92 - surf_rut * 0.14 - oil_stain * 0.18 + (fine_n - 0.5) * 0.06, 0.64, 0.98);
    } else {
        // ---- WINTER COMPACTED SNOW / ICE STRIP (East Prussia / Russia / Finland) ----
        vec3 snow_shadow = vec3(0.495, 0.560, 0.655);
        vec3 snow_packed = vec3(0.715, 0.750, 0.800);
        surf_col = mix(snow_shadow, snow_packed, smoothstep(0.24, 0.78, broad_n * 0.5 + macro_n * 0.5));
        float wind_sastrugi = value_noise(vec2(across * 0.85, along * 0.22 + macro_n * 1.2));
        surf_col *= 0.90 + 0.16 * wind_sastrugi + (fine_n - 0.5) * 0.06 * fine_aa;

        float ice_rut = runway_body * (
            exp(-pow((abs_x - 2.6) / 1.9, 2.0)) * 0.84
            + exp(-pow((abs_x - 5.2) / 2.2, 2.0)) * 0.40
        ) * (0.45 + 0.55 * streak_n);
        surf_rut = clamp(ice_rut + tyre_wear * 0.35, 0.0, 1.0);
        vec3 slush_ice = vec3(0.245, 0.265, 0.285);
        surf_col = mix(surf_col, slush_ice, surf_rut * 0.58);
        surf_col = mix(surf_col, vec3(0.115, 0.110, 0.105), oil_stain * 0.55);

        verge_earth = mix(vec3(0.56, 0.61, 0.68), terrain_col * vec3(1.05, 1.05, 1.08), 0.30);
        if (verge_tint_strength > 0.001) {
            verge_earth = mix(verge_earth, verge_tint * (0.85 + 0.30 * mid_n), clamp(verge_tint_strength, 0.0, 1.0));
        }
        slope = vec2(wind_sastrugi - 0.5, fine_n - 0.5) * 0.18 * fine_aa;
        surf_rough = clamp(0.76 - surf_rut * 0.34 - oil_stain * 0.16 + (fine_n - 0.5) * 0.08, 0.32, 0.92);
    }

    // ---- PERIOD-CORRECT 1944 MARKINGS (integrated into surface, zero floating meshes) ----
    float paint = 0.0;
    if (is_apron < 0.5 && deck_w > 0.5) {
        if (painted_centreline) {
            float in_mid = smoothstep(55.0, 62.0, along)
                * (1.0 - smoothstep(runway_length - 62.0, runway_length - 55.0, along));
            float dash = step(fract((along - 60.0) / 38.0), 0.30);
            float cw = max(0.16, footprint * 0.65);
            float line_x = 1.0 - smoothstep(0.15, 0.15 + cw, abs_x);
            float wear = smoothstep(0.30, 0.74, mid_n * 0.65 + fine_n * 0.35) * (1.0 - tyre_wear * 0.55);
            paint = max(paint, in_mid * dash * line_x * wear * 0.46);
        }

        if (threshold_markers) {
            float end_dist = min(along, runway_length - along);
            if (surface_type == 0 || surface_type == 1) {
                // RAF/Luftwaffe 1944 paved end-bar: subtle broken white transverse line 14 m inside each end.
                float bar_y = (1.0 - smoothstep(0.42, 0.42 + max(0.18, footprint), abs(end_dist - 14.0)))
                    * step(abs_x, runway_half_width - 4.0);
                float bar_seg = step(0.18, fract((across + 20.0) / 5.5));
                float wear = smoothstep(0.28, 0.76, mid_n);
                paint = max(paint, bar_y * bar_seg * wear * 0.48);
            } else {
                // Grass / Normandy ALG: subtle whitewashed chalk corner L-markers at strip ends.
                float corner_x = step(runway_half_width - 5.5, abs_x) * step(abs_x, runway_half_width - 1.5);
                float corner_y = step(6.0, end_dist) * step(end_dist, 16.0);
                float l_arm_x = step(runway_half_width - 3.0, abs_x) * step(abs_x, runway_half_width - 1.5) * corner_y;
                float l_arm_y = corner_x * step(6.0, end_dist) * step(end_dist, 7.6);
                float chalk_wear = smoothstep(0.32, 0.78, mid_n * 0.7 + fine_n * 0.3);
                paint = max(paint, max(l_arm_x, l_arm_y) * chalk_wear * 0.44);
            }
        }
    }
    vec3 paint_col = vec3(0.58, 0.57, 0.52); // weathered off-white / chalk
    surf_col = mix(surf_col, paint_col, paint);
    surf_rough = mix(surf_rough, 0.91, paint);
    surf_metal = mix(surf_metal, 0.0, paint);

    // ---- ORGANIC EDGE & SHOULDER BLENDING INTO TERRAIN (ZERO HARD SLAB BORDER) ----
    float edge_jitter = (broad_n - 0.5) * 0.22 + (macro_n - 0.5) * 0.28 + (mid_n - 0.5) * 0.14;
    float deck_blend = smoothstep(0.16, 0.88, deck_w + edge_jitter);
    float verge_dirt = (1.0 - deck_blend) * smoothstep(0.14, 0.80, shoulder_w + edge_jitter * 0.55);

    float sh_rough = 0.90;
    vec2 sh_slope = vec2(0.0);
    if (ground_detail_enabled > 0.5 && cam_dist < 4200.0 && deck_blend < 0.995) {
        float gd_fade = (1.0 - smoothstep(2600.0, 4200.0, cam_dist)) * (1.0 - deck_blend);
        float c_w = (1.0 - smoothstep(140.0, 360.0, cam_dist)) * (1.0 - smoothstep(0.015, 0.22, footprint * footprint));
        vec2 det_p = mod(enu_pos, vec2(10240.0));
        vec2 uv_n = det_p * (1.0 / 32.0);
        vec2 dx_n = edx * (1.0 / 32.0);
        vec2 dy_n = edy * (1.0 / 32.0);
        vec4 d0 = textureGrad(ground_detail_albedo_arr, vec3(uv_n, 0.0), dx_n, dy_n);
        vec2 p0 = textureGrad(ground_detail_normal_arr, vec3(uv_n, 0.0), dx_n, dy_n).rg * 2.0 - 1.0;
        if (c_w > 0.01) {
            vec2 uv_c = det_p * (1.0 / 6.4);
            vec4 dc = textureGrad(ground_detail_albedo_arr, vec3(uv_c, 0.0), edx * (1.0 / 6.4), edy * (1.0 / 6.4));
            d0 = vec4(clamp(d0.rgb + (dc.rgb - vec3(0.5)) * (0.68 * c_w), vec3(0.0), vec3(1.0)),
                mix(d0.a, dc.a, c_w * 0.45));
            vec2 pc = textureGrad(ground_detail_normal_arr, vec3(uv_c, 0.0), edx * (1.0 / 6.4), edy * (1.0 / 6.4)).rg * 2.0 - 1.0;
            p0 += pc * (0.58 * c_w);
        }
        if (verge_dirt > 0.08) {
            vec4 d7 = textureGrad(ground_detail_albedo_arr, vec3(uv_n, 7.0), dx_n, dy_n);
            d0 = mix(d0, d7, verge_dirt * 0.55);
        }
        vec3 det_mod = clamp(vec3(1.0) + (d0.rgb - vec3(0.5)) * (2.0 * 1.25 * gd_fade), vec3(0.45), vec3(1.55));
        terrain_col *= det_mod;
        verge_earth *= det_mod;
        sh_rough = mix(0.90, d0.a, gd_fade * 0.82);
        sh_slope = p0 * (0.36 * gd_fade);
    }

    vec3 verge_col = mix(terrain_col, verge_earth, verge_dirt * 0.58);
    vec3 final_col = mix(verge_col, surf_col, deck_blend);
    float final_rough = mix(sh_rough, surf_rough, deck_blend);
    float final_metal = mix(0.0, surf_metal, deck_blend);

    float final_spec = mix(0.50, 0.46, deck_blend);
    vec2 final_slope = mix(vec2(sh_slope.x, -sh_slope.y), slope, deck_blend);
    vec3 wx_emission = vec3(0.0);
    vec3 wx_normal_w = vec3(0.0);
    bool has_wx_normal = false;

    // ---- WEATHER-REACTIVE WETNESS, PUDDLES, RIPPLES & WINTER SNOW DUSTING ----
    // Strictly bypassed when weather_wetness <= 0.001 && weather_snow <= 0.001 so calm/clear/desert
    // runs stay 100% bit-identical to the dry baseline.
    if (weather_wetness > 0.001 || weather_snow > 0.001) {
        vec3 base_up_w = normalize(v_world_nrm);
        vec3 ref_axis = abs(base_up_w.y) < 0.92 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
        vec3 t_w = normalize(cross(ref_axis, base_up_w));
        vec3 b_w = normalize(cross(base_up_w, t_w));
        vec3 view_dir = normalize(CAMERA_POSITION_WORLD - world_pos);
        float dist_fade = 1.0 - smoothstep(450.0, 1500.0, cam_dist);

        float puddle_mask = 0.0;
        vec2 ripple_grad = vec2(0.0);

        if (weather_wetness > 0.001) {
            float wet_surface = weather_wetness * mix(0.55, 1.0, deck_blend);

            // Multi-scale domain-warped organic drainage basins (zero grid tiling at any altitude).
            vec2 p_warp = vec2(broad_n - 0.5, macro_n - 0.5) * 6.5;
            float basin_macro = fbm3((p + p_warp) * 0.022 + vec2(9.4, 21.7));
            float basin_med = fbm3((p + p_warp * 0.4) * 0.085 + vec2(31.2, 5.8));
            float basin_fine = value_noise(p * 0.36 + vec2(14.7, 38.3));
            float puddle_h = basin_macro * 0.52 + basin_med * 0.34 + basin_fine * 0.14;

            float hard_deck = 1.0;
            if (surface_type == 0) {
                // Concrete: pools in worn wheel tracks, subtle slab hollows, and along 4.5 m joints.
                float edge_drain = smoothstep(4.0, max(5.0, runway_half_width - 2.0), abs_x) * 0.05;
                puddle_h += track_band * 0.09 + surf_joint * 0.15 + edge_drain + is_apron * 0.04;
            } else if (surface_type == 1) {
                // Tarmac: longitudinal wheel-track depressions and subtle macadam sags.
                float edge_drain = smoothstep(5.0, max(6.0, runway_half_width - 2.0), abs_x) * 0.05;
                puddle_h += track_band * 0.13 + surf_joint * 0.09 + edge_drain + is_apron * 0.04;
            } else if (surface_type == 2) {
                // Grass: strictly localized to compacted muddy wheel ruts — never a glassy sheet on turf.
                hard_deck = 0.08;
                puddle_h = puddle_h * 0.52 + surf_rut * 0.48 - 0.18;
            } else if (surface_type == 3) {
                // SommerfeldTrack / PSP: muddy hollows & perforated channels gleam between steel ribs.
                puddle_h += track_band * 0.09 + surf_joint * 0.17 - surf_steel * 0.06 * (1.0 - weather_puddles * 0.45);
            } else if (surface_type == 4) {
                // DesertSand: rapid percolation except in compacted camel/tyre ruts.
                hard_deck = 0.12;
                puddle_h = puddle_h * 0.44 + surf_rut * 0.52 - 0.22;
            } else if (surface_type == 5) {
                // CrushedLimestone: porous rolled aggregate holds shallow cloudy pools in low dips.
                hard_deck = 0.55;
                puddle_h += track_band * 0.12 - 0.05;
            } else if (surface_type == 6) {
                // CompactedEarth: deep muddy waterlogged wheel ruts during rainfall.
                hard_deck = 0.24;
                puddle_h = puddle_h * 0.56 + surf_rut * 0.54 - 0.08;
            } else {
                // WinterSnow: glazed meltwater ruts along packed ice tracks.
                hard_deck = 0.35;
                puddle_h = puddle_h * 0.45 + surf_rut * 0.55 - 0.10;
            }

            float p_thresh = mix(0.84, 0.50, weather_puddles);
            float puddle_raw = smoothstep(p_thresh - 0.055, p_thresh + 0.045, puddle_h);
            bool rut_limited = (surface_type == 2 || surface_type == 4 || surface_type == 6 || surface_type == 7);
            float puddle_area = rut_limited
                ? deck_blend * smoothstep(0.24, 0.70, surf_rut) * weather_puddles
                : deck_blend * smoothstep(0.02, 0.14, weather_puddles);
            puddle_mask = clamp(puddle_raw * puddle_area, 0.0, 1.0);

            // Wet porosity darkening & surface-specific moisture tint.
            vec3 wet_darken = vec3(0.46, 0.47, 0.50);
            float damp_rough_target = 0.28;
            float puddle_rough_target = 0.055;
            if (surface_type == 1) {
                wet_darken = vec3(0.42, 0.43, 0.46);
                damp_rough_target = 0.23;
                puddle_rough_target = 0.045;
            } else if (surface_type == 2) {
                wet_darken = vec3(0.58, 0.63, 0.56);
                damp_rough_target = 0.76;
                puddle_rough_target = 0.34;
            } else if (surface_type == 3) {
                // Saturate Normandy ochre clay/earth into dark wet muddy brown-slate.
                wet_darken = vec3(0.46, 0.43, 0.40);
                damp_rough_target = mix(0.38, 0.21, surf_steel);
                puddle_rough_target = 0.065;
                final_metal = mix(final_metal, min(final_metal + 0.06 * surf_steel, 0.28), wet_surface * deck_blend);
            } else if (surface_type == 4) {
                wet_darken = vec3(0.54, 0.50, 0.44);
                damp_rough_target = 0.68;
                puddle_rough_target = 0.26;
            } else if (surface_type == 5) {
                wet_darken = vec3(0.60, 0.59, 0.57);
                damp_rough_target = 0.44;
                puddle_rough_target = 0.12;
            } else if (surface_type == 6) {
                wet_darken = vec3(0.44, 0.42, 0.40);
                damp_rough_target = 0.56;
                puddle_rough_target = 0.18;
            } else if (surface_type == 7) {
                wet_darken = vec3(0.76, 0.80, 0.86);
                damp_rough_target = 0.34;
                puddle_rough_target = 0.08;
            }

            // Markings darken more modestly than raw concrete/asphalt so runway cues stay readable.
            // Outer grass shoulders stay matte and absorb moisture per permeability rules.
            vec3 deck_darken = mix(wet_darken, vec3(0.70, 0.71, 0.73), paint * 0.75);
            vec3 eff_darken = mix(vec3(0.80), deck_darken, deck_blend);
            final_col *= mix(vec3(1.0), eff_darken, wet_surface);
            final_col *= mix(1.0, 0.72, puddle_mask * hard_deck);

            // Damp matte-sheen -> mirror-smooth standing water roughness.
            float damp_rough_eff = mix(0.76, damp_rough_target, deck_blend);
            final_rough = mix(final_rough, damp_rough_eff, wet_surface * mix(0.28, 1.0, deck_blend));
            final_rough = mix(final_rough, puddle_rough_target, puddle_mask);
            final_spec = mix(final_spec, 0.68, puddle_mask * hard_deck);
            final_metal *= 1.0 - puddle_mask * 0.85;

            // Standing water levels out underlying aggregate / slab micro-relief.
            final_slope *= 1.0 - puddle_mask * 0.90;

            // Animated concentric raindrop ripples strictly inside pooled puddle regions.
            if (puddle_mask > 0.15 && weather_ripples > 0.001 && cam_dist < 90.0) {
                float ripple_fade = (1.0 - smoothstep(18.0, 74.0, cam_dist))
                    * (1.0 - smoothstep(0.045, 0.22, footprint))
                    * smoothstep(0.15, 0.42, puddle_mask);
                if (ripple_fade > 0.001) {
                    ripple_grad = compute_rain_ripples(p, weather_time) * weather_ripples * ripple_fade;
                    float ripple_amp = length(ripple_grad);
                    final_rough = clamp(final_rough + ripple_amp * 0.06, 0.04, 0.96);
                }
            }

            // World-space perturbed water normal (supports both flat mode and curved --globe).
            vec2 n_pert = final_slope * 0.32 + ripple_grad * 0.20;
            vec3 surf_nrm_w = normalize(base_up_w + t_w * n_pert.x + b_w * n_pert.y);
            wx_normal_w = surf_nrm_w;
            has_wx_normal = (length(ripple_grad) > 1e-4);

            // Physically based Schlick Fresnel sky, sun/moon, and lightning puddle reflections.
            float ndotv = clamp(dot(surf_nrm_w, view_dir), 0.001, 1.0);
            float fresnel = 0.02 + 0.98 * pow(1.0 - ndotv, 4.2);
            vec3 refl_dir = reflect(-view_dir, surf_nrm_w);
            float refl_up = clamp(dot(refl_dir, base_up_w), 0.0, 1.0);

            vec3 sky_refl = mix(weather_sky_horizon, weather_sky_top, pow(refl_up, 0.46));
            float cloud_mottle = value_noise(
                refl_dir.xz / max(refl_up + 0.22, 0.22) * 1.4
                + vec2(weather_time * 0.008, -weather_time * 0.005));
            sky_refl *= 0.84 + 0.28 * cloud_mottle;

            vec3 sun_n = normalize(weather_sun_dir);
            float sun_align = max(dot(refl_dir, sun_n), 0.0);
            float ripple_sparkle = 1.0 + clamp(length(ripple_grad) * 1.6, 0.0, 0.45);
            float sun_glint = (pow(sun_align, 210.0) * 1.35 + pow(sun_align, 26.0) * 0.14)
                * (1.0 - 0.55 * weather_night) * ripple_sparkle;
            vec3 glint_col = weather_sun_color * sun_glint;
            vec3 flash_refl = vec3(0.76, 0.86, 1.00) * weather_flash * (0.45 + 0.85 * fresnel);

            float refl_w = puddle_mask * hard_deck * clamp(0.18 + 0.82 * fresnel, 0.0, 0.94);
            float damp_sheen = wet_surface * deck_blend * (1.0 - puddle_mask) * hard_deck
                * pow(1.0 - ndotv, 3.8) * 0.30;
            // Subtle sky-highlight sparkle on concentric raindrop ripple crests inside puddles.
            float ripple_rim = clamp(length(ripple_grad) * 0.55, 0.0, 0.24) * puddle_mask * hard_deck;

            final_col *= 1.0 - refl_w * 0.50;
            wx_emission += (
                sky_refl * (refl_w * 0.94 + damp_sheen + ripple_rim * (0.45 + 0.55 * fresnel))
                + (glint_col + flash_refl) * (refl_w + damp_sheen * 0.45)
            ) * dist_fade;

            // Rainy Night Reflection Bonus: restrained warm amber-orange gooseneck flare glints &
            // threshold/stop-bar specular streaks along wet runway edges and puddles (strictly
            // localized to lit flare pots so unlit corners and dark shoulders stay pitch-dark).
            if (weather_night > 0.01) {
                float wet_flare_gain = (0.14 * wet_surface * deck_blend + 0.86 * puddle_mask)
                    * mix(0.18, 1.0, hard_deck);
                if (is_apron < 0.5 && along >= -35.0 && along <= runway_length + 30.0) {
                    float nearest_a = clamp(round(along / 60.0) * 60.0, 60.0, max(60.0, runway_length - 60.0));
                    float dx_flare = abs(abs_x - (runway_half_width + 2.8));
                    float da_flare = abs(along - nearest_a);
                    float flicker = 0.85 + 0.15 * sin(
                        weather_time * 7.2 + nearest_a * 0.43 + hash12(vec2(nearest_a, sign(across))) * 6.28);

                    // Tight warm reflection pool beside each flare pot + grazing specular streak on outer wet deck.
                    float flare_near = exp(-dx_flare * 0.34) * exp(-da_flare * 0.18);
                    float flare_corridor = exp(-pow((abs_x - (runway_half_width - 2.6)) / 4.4, 2.0))
                        * exp(-da_flare * 0.085) * (0.28 + 0.72 * fresnel);
                    // Subtle secondary amber shimmer strictly inside standing puddles along main tyre lanes.
                    float tyre_echo = exp(-pow((abs_x - 3.6) / 4.2, 2.0))
                        * exp(-da_flare * 0.070) * puddle_mask * (0.20 + 0.65 * fresnel) * 0.14;
                    float on_runway_span = smoothstep(24.0, 52.0, along)
                        * (1.0 - smoothstep(runway_length - 52.0, runway_length - 24.0, along));

                    vec3 amber_flare = vec3(1.00, 0.40, 0.07);
                    wx_emission += amber_flare
                        * (flare_near * 0.46 + flare_corridor * 0.28 + tyre_echo)
                        * on_runway_span * wet_flare_gain * flicker * ripple_sparkle * weather_night * dist_fade;

                    // Green south approach threshold bar & red far stop bar reflections.
                    float in_bar_x = 1.0 - smoothstep(runway_half_width + 1.5, runway_half_width + 6.0, abs_x);
                    float thresh_g = exp(-abs(along + 2.0) * 0.16) * in_bar_x;
                    float stop_r = exp(-abs(along - runway_length) * 0.14) * in_bar_x;
                    wx_emission += (vec3(0.10, 0.94, 0.28) * thresh_g * 0.34
                        + vec3(0.98, 0.10, 0.06) * stop_r * 0.38)
                        * wet_flare_gain * (0.45 + 0.55 * fresnel) * ripple_sparkle * weather_night * dist_fade;
                } else if (is_apron >= 0.5) {
                    // Dim discrete blue dispersal marker glint right beside Bay 0/Bay 1 corner lamps only.
                    float dx_blue = abs(across + (runway_half_width + 9.0));
                    float d_bay0 = min(abs(along - 64.0), abs(along - 166.0));
                    float d_bay1 = min(abs(along - 474.0), abs(along - 586.0));
                    float d_marker = min(d_bay0, d_bay1);
                    float blue_pool = exp(-dx_blue * 0.38) * exp(-d_marker * 0.18)
                        * puddle_mask * (0.30 + 0.70 * fresnel);
                    wx_emission += vec3(0.12, 0.36, 0.95) * blue_pool * 0.14 * weather_night * dist_fade;
                }
            }
        }

        // ---- WINTER SNOW DUSTING (shoulders, apron perimeters, patchy joints & windblown drifts) ----
        if (weather_snow > 0.001) {
            // Organic feathered skirt mask so snowbanks melt naturally into the surrounding winter verge
            // instead of ending in a straight hard white border against the outer terrain mesh.
            float skirt_noise = (broad_n - 0.5) * 0.42 + (macro_n - 0.5) * 0.24 + (mid_n - 0.5) * 0.14;
            float skirt_fade = smoothstep(0.14, 0.82, shoulder_w + skirt_noise);

            // Anisotropic windblown snow drifts angled gently across the runway.
            float drift_macro = fbm3(vec2(across * 0.044 + along * 0.016, along * 0.014) + vec2(4.1, 13.7));
            float drift_med = fbm3(vec2(across * 0.11 + along * 0.045, along * 0.04) + vec2(27.4, 9.1));
            float drift_fine = fbm3(vec2(across * 0.24 + along * 0.09, along * 0.09) + vec2(19.3, 6.2));
            float drift_field = drift_macro * 0.52 + drift_med * 0.30 + drift_fine * 0.18;

            // Plowed / wind-piled snowbanks concentrated along the runway & apron shoulders (deck_w < 0.88),
            // breaking up organically into patchy drifts on the outer grassy verge.
            float inner_berm = (1.0 - smoothstep(0.55, 0.90, deck_w + (macro_n - 0.5) * 0.16))
                * smoothstep(0.20, 0.72, shoulder_w + (macro_n - 0.5) * 0.20);
            float outer_verge_patches = (1.0 - deck_blend) * skirt_fade
                * smoothstep(0.28, 0.72, drift_macro * 0.65 + mid_n * 0.35);
            float shoulder_snow = clamp(
                inner_berm * (0.68 + 0.32 * drift_med) + outer_verge_patches * 0.72,
                0.0, 0.94);

            float deck_snow = 0.0;
            if (is_apron >= 0.5) {
                // Apron perimeter banks + patchy windblown drifts outside parked/oiled areas.
                float apron_drift = smoothstep(0.46, 0.80, drift_field) * (1.0 - oil_stain * 0.72) * 0.56;
                float apron_joint = surf_joint * smoothstep(0.36, 0.76, drift_field) * 0.46;
                deck_snow = max(apron_drift, apron_joint);
            } else if (surface_type == 2 || surface_type == 4 || surface_type == 6) {
                // Unpaved grass / sand / compacted-earth strip: snow blankets deck while wheel ruts cut through.
                float turf_snow = smoothstep(0.26, 0.70, drift_field) * (0.82 - surf_rut * 0.58);
                deck_snow = turf_snow;
            } else if (surface_type == 7) {
                // Compacted winter snow strip: already frozen/snowbound, preserve dark glazed wheel ruts.
                deck_snow = clamp(0.70 - surf_rut * 0.52, 0.10, 0.78);
            } else {
                // Paved / limestone / PSP runway: snow drifts encroach irregularly from outer shoulders and pack
                // into windblown patches of joints/seams, while the swept central strip stays dark & readable.
                float edge_encroach = smoothstep(runway_half_width * 0.46, runway_half_width - 0.3, abs_x);
                float edge_drift = edge_encroach * smoothstep(0.28, 0.70, drift_field) * 0.82;
                float cross_wisps = smoothstep(0.60, 0.86, drift_field)
                    * (1.0 - tyre_wear * 0.70) * (1.0 - track_band * 0.45) * 0.28;
                // Break up joint/seam snow organically so tarmac lanes never read as solid white stripes.
                float joint_gate = smoothstep(0.40, 0.80, drift_field)
                    * (surface_type == 1 ? (0.14 + 0.52 * edge_encroach) : (0.26 + 0.50 * edge_encroach));
                float joint_snow = surf_joint * (surface_type == 3 ? 0.58 : 0.70) * joint_gate;
                deck_snow = max(max(edge_drift, cross_wisps), joint_snow);
            }

            float raw_snow = max(shoulder_snow, deck_snow * deck_blend);
            // Smooth onset from snow cover strength; rain puddles melt loose snow.
            float snow_mask = clamp(raw_snow * weather_snow * 1.12, 0.0, 0.94) * (1.0 - puddle_mask * 0.75);
            // Keep runway markings partially legible through light windblown powder.
            snow_mask *= 1.0 - paint * 0.38 * deck_blend;

            if (snow_mask > 0.001) {
                // Natural textured winter snow (cool blue-grey shadows, soft wind-sculpted highlights,
                // slight slushy earth tint where thin powder meets the outer shoulder).
                float drift_tex = clamp(0.35 + 0.40 * drift_fine + 0.25 * fine_n, 0.0, 1.0);
                vec3 snow_col = mix(vec3(0.54, 0.60, 0.69), vec3(0.76, 0.79, 0.84), drift_tex);
                vec3 sky_tint = clamp(weather_sky_horizon * 1.12 + vec3(0.18), vec3(0.55), vec3(1.08));
                snow_col *= mix(vec3(1.0), sky_tint, 0.26);
                // Subtle slushy grime right along the plowed runway-edge transition.
                float edge_slush = (1.0 - smoothstep(0.0, 0.55, snow_mask)) * deck_blend * 0.30;
                snow_col = mix(snow_col, final_col * 1.35 + vec3(0.10, 0.11, 0.12), edge_slush);

                final_col = mix(final_col, snow_col, snow_mask);
                final_rough = mix(final_rough, 0.80 + (fine_n - 0.5) * 0.12, snow_mask);
                final_metal *= 1.0 - snow_mask;
                final_spec = mix(final_spec, 0.28, snow_mask);
                wx_emission *= 1.0 - snow_mask * 0.90;
                // Subtle snow drift wind-ripple micro-relief.
                final_slope = mix(final_slope, vec2(drift_fine - 0.5, fine_n - 0.5) * 0.16, snow_mask);
                // Brief winter-storm lightning bounce off snowbanks.
                if (weather_flash > 0.001) {
                    wx_emission += snow_col * weather_flash * 0.18 * snow_mask * dist_fade;
                }
            }
        }
    }

    // Perturb vertex normal in view space (preserves draped hill slope and fades
    // cleanly across the outer shoulder to match the bare terrain chunks).
    if (has_wx_normal) {
        vec3 n_view = normalize((VIEW_MATRIX * vec4(wx_normal_w, 0.0)).xyz);
        if (dot(final_slope, final_slope) > 1e-6) {
            vec3 slope_v = (VIEW_MATRIX * vec4(final_slope.x, 0.0, -final_slope.y, 0.0)).xyz;
            NORMAL = normalize(n_view + slope_v * 0.35);
        } else {
            NORMAL = n_view;
        }
    } else if (dot(final_slope, final_slope) > 1e-6) {
        vec3 slope_v = (VIEW_MATRIX * vec4(final_slope.x, 0.0, -final_slope.y, 0.0)).xyz;
        NORMAL = normalize(NORMAL + slope_v);
    }

    if (cloud_shadow_map_enabled > 0.5) {
        float cs_w = sample_volumetric_cloud_shadow(world_pos);
        if (cs_w > 0.001) {
            final_col *= mix(vec3(1.0), vec3(0.44, 0.51, 0.61), cs_w);
            final_spec *= 1.0 - cs_w * 0.65;
            wx_emission *= mix(1.0 - cs_w * 0.45, 1.0, weather_night);
        }
    }

    ALBEDO = final_col;
    ROUGHNESS = final_rough;
    METALLIC = final_metal;
    SPECULAR = final_spec;
    if (dot(wx_emission, wx_emission) > 1e-8) {
        EMISSION = wx_emission;
    }
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
}
