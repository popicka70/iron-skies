// Procedural 1944 RAF / 2nd TAF camouflage netting (alpha-scissor mesh + woven scrim).
// Protected project-original shader (ADR-0015).
//
// Blender glTF export flips V -> (1.0 - V); we restore metric sheet coordinates p = (UV.x, 1.0 - UV.y):
//   Canopy interior: |p.x| <= 8.80, p.y in [-7.35, +3.35] (+3.35 is the open front mouth hem).
//   Side skirts continue |p.x| past 8.80 down to ~11.0; rear skirt continues p.y past -7.35 to ~-9.6.
//
// Designed for MSAA 0 (no alpha-to-coverage): high-frequency twine strands fade out smoothly
// before the Nyquist limit via fwidth(p), handing off to a connected lacy macro scrim web
// (~64% garnish clusters, ~36% open 0.5-1.4 m windows) so the canopy never shimmers and never
// collapses into a solid slab at 20-60 m, while casting dappled sunlight onto the aircraft below.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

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
        p = p * 2.05 + vec2(13.7, 7.9);
        a *= 0.48;
    }
    return v;
}

void fragment() {
    // Undo glTF V-flip so p is exact metric sheet coordinates (metres across x, metres along y).
    vec2 p = vec2(UV.x, 1.0 - UV.y);

    // Screen-space metric footprint (metres per pixel) for shimmer-free MSAA-0 LOD handoff.
    vec2 dpx = dFdx(p);
    vec2 dpy = dFdy(p);
    float fp = max(sqrt(dot(dpx, dpx)), sqrt(dot(dpy, dpy)));

    // Organic low-frequency domain warp so scrim clusters look hand-garnished, not gridded.
    vec2 warp = vec2(
        fbm3(p * 0.44 + vec2(2.3, 8.1)) - 0.5,
        fbm3(p * 0.44 + vec2(14.9, 3.7)) - 0.5
    ) * 0.72;

    // Gentle garnish thinning near the open front mouth (+3.35) and bottom skirt hems
    // so edges break into feathery scallops instead of hard straight cuts.
    float front_edge = smoothstep(2.15, 3.35, p.y);
    float side_hem = smoothstep(9.85, 11.15, abs(p.x));
    float rear_hem = smoothstep(-8.45, -9.65, p.y);
    float edge_thin = clamp(max(front_edge, max(side_hem, rear_hem)), 0.0, 1.0);

    // 1. Connected lacy macro garnish scrim web (~58-62% coverage, ~38-42% open daylight windows).
    //    Open holes are 0.5-1.5 m across so they stay crisp, lacy, and shimmer-free at 20-80 m.
    float macro_n = fbm3((p + warp) * 0.74 + vec2(5.1, 11.3));
    float mid_n = fbm3((p + warp * 0.55) * 1.95 + vec2(19.7, 2.9));
    // Slight ridge-web term keeps scrim clusters naturally linked across spans (no floating dots).
    float web_ridge = 1.0 - abs(fbm3((p + warp * 0.4) * 0.58 + vec2(9.2, 16.4)) - 0.5) * 2.0;
    float scrim_field = macro_n * 0.52 + mid_n * 0.28 + web_ridge * 0.20 - edge_thin * 0.14;
    float scrim_patch = smoothstep(0.455, 0.515, scrim_field);

    // 2. Diagonal knotted twine fishnet lattice (0.20 m diamond cells) + threaded hessian strips.
    vec2 q = vec2(p.x + p.y, p.x - p.y) * 0.70710678;
    q += vec2(sin(p.y * 1.25 + p.x * 0.30), cos(p.x * 1.15 - p.y * 0.35)) * 0.036;

    float cell_size = 0.20;
    vec2 grid = q / cell_size;
    vec2 cell_id = floor(grid);
    vec2 cell_f = fract(grid) - 0.5;

    // Knotted hemp/wire cords along both diagonals (clearly legible at 8-42 m).
    float d_cord = min(abs(cell_f.x), abs(cell_f.y)) * cell_size;
    float d_knot = length(cell_f) * cell_size;
    float cord_aa = max(0.005, fp * 0.50);
    float twine_cord = 1.0 - smoothstep(0.018 - cord_aa, 0.024 + cord_aa, d_cord);
    float twine_knot = 1.0 - smoothstep(0.028 - cord_aa, 0.036 + cord_aa, d_knot);
    float twine = max(twine_cord, twine_knot);

    // Individual woven hessian scrim strips threaded along diagonals around patch fringes.
    float cell_rand = hash12(cell_id + vec2(3.7, 17.1));
    float strip_axis = step(0.5, hash12(cell_id + vec2(11.3, 5.9)));
    float d_strip = mix(abs(cell_f.x), abs(cell_f.y), strip_axis) * cell_size;
    float strip_present = step(0.36, scrim_field + (cell_rand - 0.5) * 0.16);
    float strip_shape = 1.0 - smoothstep(0.048 - cord_aa, 0.062 + cord_aa, d_strip);
    float scrim_strip = strip_present * strip_shape;

    // Anti-shimmer MSAA-0 frequency handoff:
    //   - Fine 4.4 cm twine cords fade smoothly out between fp = 0.026 m (~22 m) and 0.060 m (~52 m).
    //   - Wider 11 cm woven scrim strips fade smoothly out between fp = 0.042 m and 0.095 m (~80 m).
    //   - Macro 0.5-1.4 m lacy scrim web stays open and crisp at every distance (20-100+ m).
    float twine_lod = 1.0 - smoothstep(0.026, 0.060, fp);
    float strip_lod = 1.0 - smoothstep(0.042, 0.095, fp);

    // Thin woven border rope along the open front mouth so the catenary scallop reads cleanly.
    float front_rope = smoothstep(3.23, 3.29, p.y) * (1.0 - smoothstep(3.34, 3.38, p.y))
        * (1.0 - smoothstep(0.055, 0.12, fp));

    // Organic ragged fringe along the outermost 0.5 m of the skirt/front hems.
    float hem_keep = smoothstep(0.18, 0.30, scrim_field + (1.0 - edge_thin) * 0.35);
    float coverage = max(
        scrim_patch,
        max(
            max(scrim_strip * strip_lod, twine * twine_lod * hem_keep),
            front_rope * 0.85
        )
    );

    // Period 1944 RAF / 2nd TAF Normandy garnish palette (linear sRGB):
    // dark olive green, weathered moss green, earth brown, dry burlap khaki, and hemp twine.
    float tone_a = fbm3((p + warp * 0.8) * 0.50 + vec2(27.4, 9.2));
    float tone_b = fbm3((p - warp * 0.4) * 1.15 + vec2(6.8, 31.5));
    vec3 col_olive = vec3(0.056, 0.078, 0.032);
    vec3 col_moss  = vec3(0.102, 0.128, 0.050);
    vec3 col_brown = vec3(0.132, 0.088, 0.048);
    vec3 col_khaki = vec3(0.205, 0.170, 0.105);
    vec3 col_twine = vec3(0.180, 0.148, 0.095);

    vec3 green_mix = mix(col_olive, col_moss, smoothstep(0.32, 0.68, tone_b));
    vec3 earth_mix = mix(col_brown, col_khaki, smoothstep(0.35, 0.72, cell_rand * 0.5 + tone_b * 0.5));
    vec3 scrim_col = mix(green_mix, earth_mix, smoothstep(0.40, 0.64, tone_a));

    float is_scrim = max(scrim_patch, scrim_strip * strip_lod);
    vec3 albedo = mix(col_twine, scrim_col, is_scrim);

    // Subtle woven burlap micro-variation fading cleanly with footprint.
    float weave_fade = 1.0 - smoothstep(0.015, 0.048, fp);
    float weave = value_noise(q * 26.0);
    albedo *= 0.88 + 0.22 * mid_n + (weave - 0.5) * 0.12 * weave_fade;

    ALBEDO = albedo;
    ALPHA = coverage;
    ALPHA_SCISSOR_THRESHOLD = 0.5;
    ROUGHNESS = 0.94;
    METALLIC = 0.0;
    SPECULAR = 0.08;
    // Soft translucent sunlit bounce through thin dyed hessian when viewed from beneath inside the pen.
    BACKLIGHT = albedo * 0.32;
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
