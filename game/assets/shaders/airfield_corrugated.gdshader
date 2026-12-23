// Procedural corrugated galvanized/painted steel PBR shader for 1944 Nissen huts & hangars.
// Protected project-original shader (ADR-0015). Zero external textures.
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

uniform vec3 base_tint = vec3(0.115, 0.130, 0.102);
uniform float base_roughness = 0.74;
uniform float base_metallic = 0.28;
uniform float rib_pitch_m = 0.14;
uniform float arch_mode = 1.0;

varying vec3 v_local_pos;
varying vec3 v_local_nrm;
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

void vertex() {
    v_local_pos = VERTEX;
    v_local_nrm = NORMAL;
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    float cam_dist = length(CAMERA_POSITION_WORLD - v_world_pos);
    float along_coord = arch_mode > 0.5
        ? v_local_pos.z
        : (abs(v_local_nrm.x) > abs(v_local_nrm.z) ? v_local_pos.z : v_local_pos.x);
    float cross_coord = arch_mode > 0.5
        ? atan(v_local_pos.y, v_local_pos.x) * 3.0
        : v_local_pos.y;

    vec2 dpx = dFdx(v_world_pos.xz);
    vec2 dpy = dFdy(v_world_pos.xz);
    float fp = max(sqrt(dot(dpx, dpx)), sqrt(dot(dpy, dpy)));
    float flute_aa = (1.0 - smoothstep(0.025, 0.11, fp)) * (1.0 - smoothstep(25.0, 95.0, cam_dist));
    float seam_aa = (1.0 - smoothstep(0.06, 0.35, fp)) * (1.0 - smoothstep(45.0, 180.0, cam_dist));

    // Corrugated steel sinusoidal flutes (~14 cm pitch)
    float phase = along_coord * (6.2831853 / rib_pitch_m);
    float flute = sin(phase);
    float d_flute = cos(phase);

    // Overlapping sheet-iron bay seams every ~1.83 m (6 ft Nissen bay) or ~2.2 m
    float sheet_f = fract(along_coord / 1.83 + 0.5);
    float sheet_seam = (1.0 - smoothstep(0.008, 0.032, min(sheet_f, 1.0 - sheet_f) * 1.83)) * seam_aa;

    // Subtle olive/zinc weathering & light seam rust
    float macro_n = value_noise(vec2(along_coord * 0.45, cross_coord * 0.55) + v_world_pos.xz * 0.07);
    float rust_n = smoothstep(0.56, 0.88, value_noise(vec2(along_coord * 1.6, cross_coord * 1.9) + vec2(4.2, 9.1)));
    vec3 col = base_tint * (0.86 + 0.28 * macro_n);
    col *= 1.0 + flute * 0.11 * flute_aa;
    col *= 1.0 - sheet_seam * 0.24;
    col = mix(col, vec3(0.140, 0.075, 0.035), (rust_n * 0.20 + sheet_seam * 0.14) * (0.65 + 0.35 * flute_aa));

    // Subtle normal perturbation along corrugation axis (world-safe via tangent approximation)
    if (flute_aa > 0.01) {
        vec3 n_axis = arch_mode > 0.5
            ? vec3(0.0, 0.0, 1.0)
            : (abs(v_local_nrm.x) > abs(v_local_nrm.z) ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0));
        vec3 world_axis = normalize((MODEL_MATRIX * vec4(n_axis, 0.0)).xyz);
        vec3 view_axis = normalize((VIEW_MATRIX * vec4(world_axis, 0.0)).xyz);
        NORMAL = normalize(NORMAL + view_axis * (d_flute * 0.18 * flute_aa));
    }

    ALBEDO = clamp(col, vec3(0.01), vec3(0.92));
    ROUGHNESS = clamp(base_roughness + rust_n * 0.14 - flute * 0.04 * flute_aa, 0.35, 0.96);
    METALLIC = clamp(base_metallic * (1.0 - rust_n * 0.45), 0.0, 0.70);
    SPECULAR = mix(0.24, 0.50, METALLIC);
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
