// Procedural 1944 airfield runway, shoulder and dispersal-apron PBR shader.
// Protected project-original shader (ADR-0015).
//
// Surface types (surface_type uniform):
//   0 = Concrete (1944 RAF Bomber Command Class A / permanent Fliegerhorst 4.5 m slabs)
//   1 = Tarmac   (weathered tarred macadam / asphalt paving lanes)
//   2 = Grass    (forward Feldflugplatz / grass ALG rolled turf + compacted wheel tracks)
//   3 = SommerfeldTrack / PSP (1944 Normandy Allied ALG interlocking steel matting over earth)
//
// Vertex attributes:
//   UV   = (metres across from centreline, metres along from south threshold)
//   UV2  = (absolute ENU east, absolute ENU -north) for terrain ortho sampling
//   COLOR.r = deck weight (1.0 on runway/apron deck, ramping to 0.0 across outer shoulder)
//   COLOR.g = apron flag (0.0 runway, 1.0 dispersal apron / taxiway)
//   COLOR.b = shoulder blend (1.0 runway + inner verge, 0.0 at outer terrain skirt)
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;

uniform int surface_type = 3;
uniform float runway_length = 1200.0;
uniform float runway_half_width = 22.0;
uniform bool painted_centreline = false;
uniform bool threshold_markers = true;

uniform sampler2D ortho_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 ortho_rect = vec4(-20000.0, -20000.0, 40000.0, 40000.0);
uniform float ortho_enabled = 0.0;

varying vec2 metric_uv;
varying vec2 enu_pos;
varying vec3 world_pos;
varying vec3 v_flags;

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

    // Base surface shading outputs (in linear space).
    vec3 surf_col = vec3(0.18, 0.175, 0.16);
    float surf_rough = 0.88;
    float surf_metal = 0.0;
    vec2 slope = vec2(0.0);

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
        surf_col = mix(surf_col, earth_col, dirt_wear);
        surf_col = mix(surf_col, vec3(0.055, 0.048, 0.036), oil_stain * 0.52);

        // Crisp close-up grass blade & soil clod micro-texture.
        float blade_n = fine_aa > 0.001 ? value_noise(vec2(p.x * 16.0, p.y * 12.0)) : 0.5;
        surf_col *= 1.0 + ((fine_n - 0.5) * 0.16 + (blade_n - 0.5) * 0.14 + (micro_n - 0.5) * 0.10) * fine_aa;

        slope = vec2(blade_n - 0.5, fine_n - 0.5) * 0.22 * fine_aa;
        surf_rough = clamp(0.94 - oil_stain * 0.16 + (fine_n - 0.5) * 0.05, 0.68, 0.98);
    } else {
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
    float edge_jitter = (macro_n - 0.5) * 0.30 + (mid_n - 0.5) * 0.16;
    float deck_blend = smoothstep(0.16, 0.88, deck_w + edge_jitter);
    float verge_dirt = (1.0 - deck_blend) * smoothstep(0.15, 0.78, shoulder_w + edge_jitter * 0.5);
    vec3 verge_col = mix(terrain_col, earth_col, verge_dirt * 0.70);
    vec3 final_col = mix(verge_col, surf_col, deck_blend);
    float final_rough = mix(0.96, surf_rough, deck_blend);
    float final_metal = mix(0.0, surf_metal, deck_blend);

    // Perturb vertex normal in view space (preserves draped hill slope and fades
    // cleanly across the outer shoulder to match the bare terrain chunks).
    vec2 final_slope = slope * deck_blend;
    if (dot(final_slope, final_slope) > 1e-6) {
        vec3 slope_v = (VIEW_MATRIX * vec4(final_slope.x, 0.0, -final_slope.y, 0.0)).xyz;
        NORMAL = normalize(NORMAL + slope_v);
    }

    ALBEDO = final_col;
    ROUGHNESS = final_rough;
    METALLIC = final_metal;
    SPECULAR = mix(0.30, 0.46, deck_blend);
}
