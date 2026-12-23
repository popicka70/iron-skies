// Procedural 1944 Normandy airfield earthworks & cut-turf sod parapet PBR shader.
// Protected project-original shader (ADR-0015).
//
// sod_coverage = 0.92 on the cut-turf sod top parapet & crest; 0.48 on the sloped outer earth berm.
// Blends sunlit Normandy meadow turf with compacted soil/loam patches so blast-pen banks read as
// authentic grassed earthworks rather than flat dark blocks.
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

uniform float sod_coverage = 1.0;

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
    float a = 0.54;
    for (int i = 0; i < 3; i++) {
        v += a * value_noise(p);
        p = p * 2.08 + vec2(11.3, 6.7);
        a *= 0.48;
    }
    return v;
}

void fragment() {
    vec2 p = vec2(UV.x, 1.0 - UV.y);
    vec2 dpx = dFdx(p);
    vec2 dpy = dFdy(p);
    float fp = max(sqrt(dot(dpx, dpx)), sqrt(dot(dpy, dpy)));
    float fine_lod = 1.0 - smoothstep(0.025, 0.15, fp);

    float macro = fbm3(p * 0.42 + vec2(3.1, 7.9));
    float mid = fbm3(p * 1.65 + vec2(14.2, 5.3));
    float fine = fine_lod > 0.001 ? value_noise(p * 11.5) : 0.5;
    float blade = fine_lod > 0.001 ? value_noise(p * 26.0) : 0.5;

    // Warm Normandy summer meadow turf + sun-dried straw-grass + warm loamy earth
    // (calibrated so even the shaded outer embankment reads clearly as grassed soil).
    vec3 lush_sod  = vec3(0.125, 0.168, 0.074);
    vec3 dry_sod   = vec3(0.205, 0.195, 0.108);
    vec3 loam_soil = vec3(0.220, 0.175, 0.118);
    vec3 dark_soil = vec3(0.145, 0.120, 0.082);

    vec3 grass_col = mix(lush_sod, dry_sod, smoothstep(0.26, 0.74, macro * 0.65 + mid * 0.35));
    vec3 earth_col = mix(dark_soil, loam_soil, smoothstep(0.22, 0.78, mid * 0.6 + macro * 0.4));

    // Cut-turf sod blocks laid along the top parapet crest (~0.52 m x 0.40 m).
    vec2 turf_f = fract(p / vec2(0.52, 0.40));
    float turf_seam = 1.0 - smoothstep(0.0, 0.08, min(min(turf_f.x, 1.0 - turf_f.x), min(turf_f.y, 1.0 - turf_f.y)));
    float sod_mask = clamp(
        smoothstep(0.24, 0.66, macro * 0.55 + mid * 0.45 + (sod_coverage - 0.5) * 0.85),
        0.0, 1.0
    );

    vec3 col = mix(earth_col, grass_col, sod_mask);
    col = mix(col, dark_soil, turf_seam * sod_coverage * 0.28 * fine_lod);
    col *= 0.90 + 0.20 * mid + ((fine - 0.5) * 0.16 + (blade - 0.5) * 0.12) * fine_lod;

    vec3 n = NORMAL
        + TANGENT * ((fine - 0.5) * 0.24 + (blade - 0.5) * 0.15) * fine_lod
        + BINORMAL * ((mid - 0.5) * 0.20 + (blade - 0.5) * 0.15) * fine_lod;
    NORMAL = normalize(n);

    ALBEDO = col;
    ROUGHNESS = clamp(0.95 - sod_mask * 0.03 + (fine - 0.5) * 0.06 * fine_lod, 0.86, 0.99);
    METALLIC = 0.0;
    SPECULAR = 0.08;
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
