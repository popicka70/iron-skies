// Procedural single-material PBR shader for batched 1944 airfield revetments and static props.
// Protected project-original shader (ADR-0015). Zero external textures.
//
// Vertex attributes:
//   COLOR.rgb = linear calibrated base albedo
//   COLOR.a   = baked vertex contact/crevice ambient occlusion [0..1]
//   UV.x      = roughness [0.20..0.98]
//   UV.y      = metallic [0.00..0.85]
//   UV2.x     = surface pattern mode:
//                 0.0 = weathered matte / timber / earth / painted metal
//                 1.0 = PSP Marston-mat pierced steel planking (piercings + ribs + mud wear)
//                 2.0 = poured concrete dispersal slab (4.5 m joints + oil patina)
//                 3.0 = corrugated galvanized iron revetment wall
//                 4.0 = coursed hessian sandbag parapet
//   UV2.y     = pattern / weathering intensity [0..1]
//
// Spec 0088 Phase 4 opt-in AAA revetment & prop blast damage via INSTANCE_CUSTOM
// (default 0.0 = 100% unchanged pristine look):
//   INSTANCE_CUSTOM.r = damage / sandbag breach intensity [0..1]
//   INSTANCE_CUSTOM.g = blast scorch / soot intensity [0..1]
//   INSTANCE_CUSTOM.b = breach azimuth around local XZ ring [0..1 -> 0..2*pi]
//   INSTANCE_CUSTOM.a = per-instance damage seed [0..1]
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

varying vec3 v_world_pos;
varying vec3 v_local_pos;
varying vec3 v_local_nrm;
varying float v_ao;
varying float v_rough;
varying float v_metal;
varying float v_mode;
varying float v_detail;
varying float v_dmg;
varying float v_scorch;
varying float v_breach_mask;
varying float v_dmg_seed;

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

void vertex() {
    vec3 p = VERTEX;
    v_dmg = clamp(INSTANCE_CUSTOM.r, 0.0, 1.0);
    v_scorch = clamp(INSTANCE_CUSTOM.g, 0.0, 1.0);
    v_dmg_seed = INSTANCE_CUSTOM.a;
    v_breach_mask = 0.0;

    if (v_dmg > 0.001) {
        float breach_ang = INSTANCE_CUSTOM.b * 6.2831853;
        vec2 breach_dir = vec2(cos(breach_ang), sin(breach_ang));
        float r_xz = length(p.xz);
        vec2 p_dir = r_xz > 0.05 ? (p.xz / r_xz) : breach_dir;
        float arc = smoothstep(0.15, 0.92, dot(p_dir, breach_dir));
        float n_slump = value_noise(p.xz * 2.1 + vec2(v_dmg_seed * 19.3, -v_dmg_seed * 11.7));
        float breach_w = clamp(v_dmg * (0.28 + 0.72 * arc) * (0.75 + 0.50 * n_slump), 0.0, 1.0);
        v_breach_mask = breach_w;

        // Crumble breached parapet courses downward & spill torn sandbags slightly outward.
        float h_fac = smoothstep(0.05, 0.45, p.y);
        p.y *= mix(1.0, 0.26, breach_w * h_fac);
        p.xz += p_dir * (breach_w * 0.26 * h_fac);
        VERTEX = p;
    }

    v_local_pos = VERTEX;
    v_local_nrm = NORMAL;
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_ao = clamp(COLOR.a, 0.25, 1.0);
    v_rough = clamp(UV.x, 0.18, 0.99);
    v_metal = clamp(UV.y, 0.0, 0.90);
    v_mode = UV2.x;
    v_detail = clamp(UV2.y, 0.0, 1.0);
}

void fragment() {
    vec3 col = COLOR.rgb;
    float rough = v_rough;
    float metal = v_metal;
    float ao = v_ao;

    vec2 wp = v_world_pos.xz;
    vec2 dpx = dFdx(v_local_pos.xz);
    vec2 dpy = dFdy(v_local_pos.xz);
    float fp_across = sqrt(dpx.x * dpx.x + dpy.x * dpy.x);
    float fp_along = sqrt(dpx.y * dpx.y + dpy.y * dpy.y);
    float fp = max(fp_across, fp_along);
    float cam_dist = length(CAMERA_POSITION_WORLD - v_world_pos);
    float fine_aa = (1.0 - smoothstep(0.03, 0.22, fp)) * (1.0 - smoothstep(14.0, 48.0, cam_dist));
    float mid_aa = (1.0 - smoothstep(0.15, 0.90, fp)) * (1.0 - smoothstep(35.0, 140.0, cam_dist));

    float broad_n = value_noise(wp * 0.35);
    float fine_n = fine_aa > 0.001 ? value_noise(v_local_pos.xz * 6.5 + v_local_pos.yy * 4.2) : 0.5;

    if (v_mode > 0.5 && v_mode < 1.5) {
        // PSP Marston-Mat steel planking matching airfield.gdshader SommerfeldTrack palette:
        // 3.05 m x 0.38 m staggered steel planks, 3 rows of punched holes over dark compacted earth,
        // with distance + anisotropic footprint anti-waffle modulation into the area-averaged far tone.
        vec2 p = v_local_pos.xz;
        float row_idx = floor((p.y + 12.0) / 0.38);
        float stagger = mod(row_idx, 2.0) * 0.5;
        vec2 plank_uv = vec2((p.x + 12.0) / 3.05 + stagger, (p.y + 12.0) / 0.38);
        vec2 plank_id = floor(plank_uv);
        vec2 plank_f = fract(plank_uv);
        float plank_var = hash12(plank_id);
        float plank_rust = hash12(plank_id + vec2(7.3, 23.1));

        float psp_detail = (1.0 - smoothstep(0.018, 0.075, fp))
            * (1.0 - smoothstep(12.0, 40.0, cam_dist));
        float plank_var_fade = (1.0 - smoothstep(0.040, 0.16, fp_along))
            * (1.0 - smoothstep(16.0, 62.0, cam_dist));
        float seam_x_fade = (1.0 - smoothstep(0.10, 0.45, fp_across))
            * (1.0 - smoothstep(25.0, 110.0, cam_dist));

        float seam_x = (1.0 - smoothstep(0.012, 0.012 + max(0.015, fp_across * 0.85),
            min(plank_f.x, 1.0 - plank_f.x) * 3.05)) * seam_x_fade;
        float seam_y = (1.0 - smoothstep(0.010, 0.010 + max(0.012, fp_along * 0.85),
            min(plank_f.y, 1.0 - plank_f.y) * 0.38)) * psp_detail;

        // 3 rows of 24 punched holes per 3.05 m x 0.38 m plank.
        vec2 hole_uv = vec2(plank_f.x * 24.0, plank_f.y * 3.0);
        float hole_d = length(fract(hole_uv) - 0.5);
        float hole_edge_aa = max(0.045, fp * 2.4);
        float hole = psp_detail > 0.001
            ? (1.0 - smoothstep(0.21 - hole_edge_aa, 0.21 + hole_edge_aa, hole_d)) * psp_detail
            : 0.0;

        float mud = smoothstep(0.32, 0.78, value_noise(p * 0.42 + vec2(4.1, 9.7)) * 0.65
            + value_noise(p * 0.16 + vec2(17.3, 2.9)) * 0.35);
        float oil = (1.0 - smoothstep(1.0, 3.8, length(p * vec2(1.0, 0.8))))
            * smoothstep(0.35, 0.75, value_noise(p * 0.85 + vec2(3.3, 8.1))) * 0.42 * v_detail;
        vec3 steel_dark = vec3(0.095, 0.092, 0.085);
        vec3 rust_col = vec3(0.155, 0.112, 0.076);
        vec3 mud_col = vec3(0.088, 0.074, 0.052);

        float p_var_eff = mix(0.5, plank_var, plank_var_fade);
        float p_rust_eff = mix(0.5, plank_rust, plank_var_fade);
        vec3 steel_col = mix(steel_dark, rust_col, 0.22 + 0.36 * p_rust_eff);
        steel_col *= 0.88 + 0.24 * p_var_eff;
        steel_col = mix(steel_col, mud_col, mud * 0.42 * v_detail);
        steel_col *= 1.0 - oil;

        vec3 far_avg = mix(steel_col, mud_col, 0.18);
        float hole_or_seam = clamp(max(hole, max(seam_x * 0.45, seam_y * 0.55)), 0.0, 1.0);
        vec3 near_psp = mix(steel_col, mud_col, hole_or_seam * 0.86);
        col = mix(far_avg, near_psp, psp_detail);
        col = mix(col, mud_col, seam_x * 0.28 * (1.0 - psp_detail));
        rough = clamp(mix(0.84 + mud * 0.10, 0.76 + hole * 0.18 + mud * 0.12, psp_detail) - oil * 0.20, 0.60, 0.98);
        metal = mix(0.10 * (1.0 - mud * 0.7), 0.28 * (1.0 - clamp(hole * 0.90 + mud * 0.65, 0.0, 1.0)), psp_detail);
    } else if (v_mode >= 1.5 && v_mode < 2.5) {
        // Poured concrete dispersal hardstand: 4.5 m slab grid + tyre/oil darkening.
        vec2 p = v_local_pos.xz;
        vec2 slab_uv = p / 4.5;
        vec2 slab_f = fract(slab_uv);
        float slab_h = hash12(floor(slab_uv));
        float jx = (1.0 - smoothstep(0.008, 0.025, min(slab_f.x, 1.0 - slab_f.x) * 4.5)) * mid_aa;
        float jy = (1.0 - smoothstep(0.008, 0.025, min(slab_f.y, 1.0 - slab_f.y) * 4.5)) * mid_aa;
        float joint = max(jx, jy);
        float oil = (1.0 - smoothstep(1.2, 4.2, length(p * vec2(1.0, 0.75)))) * 0.38 * v_detail;

        col *= 0.90 + 0.18 * slab_h;
        col = mix(col, vec3(0.065, 0.062, 0.056), joint * 0.55);
        col *= 1.0 - oil;
        rough = clamp(rough - oil * 0.22 + (fine_n - 0.5) * 0.08 * fine_aa, 0.48, 0.96);
    } else if (v_mode >= 2.5 && v_mode < 3.5) {
        // Corrugated steel retaining wall ribs (vertical flutes ~0.16 m pitch).
        float span_coord = abs(v_local_nrm.x) > abs(v_local_nrm.z) ? v_local_pos.z : v_local_pos.x;
        float flute = sin(span_coord * 39.0) * 0.5 + 0.5;
        float rust = smoothstep(0.42, 0.82, value_noise(vec2(span_coord * 1.8, v_local_pos.y * 2.2)));
        col = mix(col * (0.84 + 0.28 * flute * mid_aa), vec3(0.15, 0.09, 0.055), rust * 0.35 * v_detail);
        rough = clamp(rough + rust * 0.20, 0.42, 0.95);
        metal = mix(metal, 0.10, rust * 0.5);
    } else if (v_mode >= 3.5) {
        // Coursed sandbag wall shading.
        float span_coord = abs(v_local_nrm.x) > abs(v_local_nrm.z) ? v_local_pos.z : v_local_pos.x;
        float row_y = v_local_pos.y / 0.26;
        float row = floor(row_y);
        float fy = abs(fract(row_y) - 0.5) * 2.0;
        float col_x = span_coord / 0.64 + mod(row, 2.0) * 0.5;
        float fx = abs(fract(col_x) - 0.5) * 2.0;
        float bag_tone = hash12(vec2(floor(col_x), row));
        float bag_ao = mix(1.0, (1.0 - fy * fy * 0.35) * (1.0 - fx * fx * 0.25), mid_aa);
        col *= (0.86 + 0.26 * bag_tone) * bag_ao;
    }

    // Subtle organic surface grain for all prop categories.
    col *= (0.94 + 0.12 * broad_n) * (1.0 + (fine_n - 0.5) * 0.08 * fine_aa * v_detail);

    // Spec 0088 Phase 4: opt-in sandbag breach earth spill & blast soot charring.
    float eff_scorch = max(v_scorch, v_dmg * 0.65);
    if (v_dmg > 0.001 || eff_scorch > 0.001) {
        float dmg_n = value_noise(v_local_pos.xz * 2.8 + vec2(v_dmg_seed * 31.7, v_local_pos.y * 3.2));
        if (v_mode >= 3.5 && v_breach_mask > 0.01) {
            // Torn hessian sandbags spill dark Normandy earth fill over the slumped parapet.
            vec3 spill_earth = vec3(0.082, 0.064, 0.044) * (0.78 + 0.44 * dmg_n);
            float spill_w = clamp(v_breach_mask * (0.55 + 0.45 * dmg_n), 0.0, 0.90);
            col = mix(col, spill_earth, spill_w);
            rough = max(rough, 0.96);
        }
        float soot = clamp(eff_scorch * (0.45 + 0.55 * dmg_n) + v_breach_mask * 0.35, 0.0, 0.90);
        col = mix(col, vec3(0.018, 0.016, 0.015), soot);
        rough = mix(rough, 0.97, soot);
        metal *= (1.0 - soot * 0.85);
        ao = mix(ao, min(ao, 0.48), v_breach_mask * 0.65);
    }

    ALBEDO = clamp(col, vec3(0.01), vec3(0.95));
    ROUGHNESS = rough;
    METALLIC = metal;
    SPECULAR = mix(0.16, 0.52, metal) * (1.0 - clamp(eff_scorch, 0.0, 1.0) * 0.78);
    AO = ao;
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
