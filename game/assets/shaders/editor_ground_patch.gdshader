// Procedural terrain-conforming ground decal shader for the M4 in-engine map editor.
// Protected project-original shader (ADR-0015). Zero external textures.
//
// Vertex attributes:
//   UV.xy   = patch-local coordinates in [-1..+1] (length(UV) = radial distance)
//   UV2.x   = brush kind (0=Dirt, 1=Gravel, 2=Concrete, 3=Scorch, 4=Crater, 5=Grass)
//   UV2.y   = brush opacity [0.05..1.0]
//   COLOR.r = deterministic per-patch noise seed [0..1]
//   COLOR.g = patch radius in metres
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, diffuse_burley, specular_schlick_ggx;

varying vec2 v_patch_uv;
varying float v_brush_kind;
varying float v_opacity;
varying float v_seed;
varying float v_radius_m;
varying vec3 v_world_pos;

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

float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        v += a * value_noise(p);
        p *= 2.07;
        a *= 0.5;
    }
    return v;
}

void vertex() {
    v_patch_uv = UV;
    v_brush_kind = UV2.x;
    v_opacity = clamp(UV2.y, 0.0, 1.0);
    v_seed = COLOR.r * 57.31;
    v_radius_m = max(COLOR.g, 1.0);
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    vec2 p = v_patch_uv;
    float r = length(p);
    float angle = atan(p.y, p.x);
    vec2 wp = v_world_pos.xz;
    vec2 seed_ofs = vec2(v_seed, v_seed * 1.37);

    float edge_noise = fbm(p * 3.8 + seed_ofs) - 0.5;
    float micro_n = value_noise(wp * 2.4 + seed_ofs);
    float mid_n = fbm(wp * 0.35 + seed_ofs);

    vec3 col = vec3(0.14, 0.11, 0.07);
    float rough = 0.92;
    float mask = 1.0 - smoothstep(0.55, 0.96, r + edge_noise * 0.22);

    if (v_brush_kind < 0.5) {
        // 0: Dirt (compacted Normandy loam + subtle rutting)
        float rut = sin((p.x + edge_noise * 0.15) * 14.0) * 0.5 + 0.5;
        vec3 dry_loam = vec3(0.185, 0.138, 0.088);
        vec3 damp_mud = vec3(0.105, 0.076, 0.048);
        col = mix(damp_mud, dry_loam, clamp(0.45 + 0.35 * mid_n + 0.20 * rut, 0.0, 1.0));
        col *= 0.88 + 0.24 * micro_n;
        rough = 0.90 - 0.12 * (1.0 - rut);
    } else if (v_brush_kind < 1.5) {
        // 1: Gravel (crushed chalk / limestone aggregate pad)
        float pebble = value_noise(wp * 9.5 + seed_ofs);
        vec3 buff = vec3(0.285, 0.268, 0.228);
        vec3 grey = vec3(0.195, 0.190, 0.176);
        col = mix(grey, buff, clamp(0.4 + 0.4 * mid_n + 0.3 * pebble, 0.0, 1.0));
        col *= 0.90 + 0.20 * micro_n;
        rough = 0.94;
    } else if (v_brush_kind < 2.5) {
        // 2: Concrete (poured dispersal apron slab with 4.5 m joints & oil patina)
        float box_d = max(abs(p.x), abs(p.y));
        mask = 1.0 - smoothstep(0.76, 0.96, box_d + edge_noise * 0.08);
        vec2 slab_uv = (p * v_radius_m) / 4.5;
        vec2 slab_f = fract(slab_uv);
        float jx = 1.0 - smoothstep(0.015, 0.05, min(slab_f.x, 1.0 - slab_f.x) * 4.5);
        float jy = 1.0 - smoothstep(0.015, 0.05, min(slab_f.y, 1.0 - slab_f.y) * 4.5);
        float joint = max(jx, jy);
        float oil = (1.0 - smoothstep(0.15, 0.65, r)) * 0.30;
        col = vec3(0.245, 0.238, 0.218) * (0.90 + 0.16 * hash12(floor(slab_uv)));
        col = mix(col, vec3(0.075, 0.070, 0.064), joint * 0.55);
        col *= 1.0 - oil;
        rough = 0.84 - oil * 0.18;
    } else if (v_brush_kind < 3.5) {
        // 3: Scorch (radial blast soot + ash halo)
        float ray_n = value_noise(vec2(angle * 4.5 + v_seed, r * 3.0));
        mask = 1.0 - smoothstep(0.42, 0.95, r + (ray_n - 0.5) * 0.32);
        vec3 soot = vec3(0.025, 0.022, 0.020);
        vec3 ash = vec3(0.115, 0.102, 0.088);
        col = mix(soot, ash, smoothstep(0.25, 0.78, r + (ray_n - 0.5) * 0.15));
        col *= 0.85 + 0.30 * micro_n;
        rough = 0.96;
    } else if (v_brush_kind < 4.5) {
        // 4: Crater (scorched pit, raised clay rim, radial ejecta & bowl normal)
        float ray_n = value_noise(vec2(angle * 6.0 + v_seed, r * 2.5));
        mask = 1.0 - smoothstep(0.48, 0.98, r + (ray_n - 0.5) * 0.28);
        float pit = 1.0 - smoothstep(0.20, 0.44, r + edge_noise * 0.08);
        float rim = smoothstep(0.28, 0.48, r) * (1.0 - smoothstep(0.50, 0.76, r));
        vec3 pit_col = vec3(0.030, 0.024, 0.020);
        vec3 rim_col = vec3(0.210, 0.158, 0.100);
        vec3 ejecta_col = vec3(0.135, 0.105, 0.072);
        col = mix(ejecta_col, rim_col, rim);
        col = mix(col, pit_col, pit);
        col *= 0.86 + 0.28 * micro_n;
        rough = 0.95;

        // Perturb view-space normal radially to fake 3D bowl & raised ejecta rim shading.
        float slope = 0.0;
        if (r > 0.04 && r < 0.75) {
            slope = (r < 0.48) ? -0.55 * (1.0 - r / 0.48) : 0.38 * (1.0 - (r - 0.48) / 0.27);
        }
        vec2 dir = r > 0.001 ? p / r : vec2(0.0);
        vec3 local_n = normalize(vec3(dir.x * slope, 1.0, dir.y * slope));
        NORMAL = normalize((VIEW_MATRIX * vec4(local_n, 0.0)).xyz);
    } else {
        // 5: Grass (Normandy meadow turf)
        vec3 lush = vec3(0.110, 0.165, 0.068);
        vec3 dry_blade = vec3(0.160, 0.185, 0.082);
        col = mix(lush, dry_blade, clamp(0.35 + 0.45 * mid_n + 0.20 * micro_n, 0.0, 1.0));
        rough = 0.93;
    }

    float alpha = clamp(mask * v_opacity, 0.0, 0.96);
    if (alpha < 0.01) {
        discard;
    }

    ALBEDO = clamp(col, vec3(0.01), vec3(0.95));
    ROUGHNESS = rough;
    METALLIC = 0.0;
    SPECULAR = 0.12;
    ALPHA = alpha;
}
