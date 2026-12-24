// Procedural 1944 wartime coursed hessian/burlap sandbag revetment PBR shader.
// Protected project-original shader (ADR-0015).
//
// UV carries metric wall coordinates (metres along wall, metres up battered face).
// Generates organic, pillowed running-bond hessian sandbags (0.66 m x 0.28 m) with
// rounded pinched sack ends, analytical 3D pillow normal relief, soft warm crevice AO
// (no harsh masonry mortar lines), per-bag burlap colour variation, and coarse jute weave.
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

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

void fragment() {
    // Undo glTF V-flip so p = (metres along wall, metres up battered face).
    vec2 p = vec2(UV.x, 1.0 - UV.y);

    vec2 dpx = dFdx(p);
    vec2 dpy = dFdy(p);
    float fp = max(sqrt(dot(dpx, dpx)), sqrt(dot(dpy, dpy)));
    float bag_lod = 1.0 - smoothstep(0.06, 0.24, fp);
    float weave_lod = 1.0 - smoothstep(0.008, 0.034, fp);

    // Course height matches the 0.28 m geometric courses on raf-blast-pen.glb.
    const float BAG_W = 0.68;
    const float BAG_H = 0.28;

    // Organic hand-stacked settling wave so bag courses undulate softly (never rigid brickwork).
    float settle_y = (value_noise(vec2(p.x * 0.85, p.y * 0.7)) - 0.5) * 0.036;
    float settle_x = (value_noise(vec2(p.x * 0.60 + 9.1, p.y * 1.4)) - 0.5) * 0.055;
    float y_coord = (p.y + settle_y) / BAG_H;
    float row = floor(y_coord);
    float fy = fract(y_coord) - 0.5;

    // Staggered running bond + per-row organic phase shift.
    float row_stagger = mod(row, 2.0) * 0.5 + (hash11(row + 17.3) - 0.5) * 0.22;
    float x_coord = (p.x + settle_x) / BAG_W + row_stagger;
    float col = floor(x_coord);
    float fx = fract(x_coord) - 0.5;

    vec2 bag_id = vec2(col, row);
    float r_tone = hash12(bag_id + vec2(3.1, 11.7));
    float r_warm = hash12(bag_id + vec2(19.4, 5.2));
    float r_rot  = hash12(bag_id + vec2(41.2, 8.9));

    // Rounded elliptical-pillow sack shape (softly pinched ends, NOT sharp brick corners).
    float slump = (r_warm - 0.5) * 0.05;
    float ux = (fx + slump * 0.35) * 2.0;
    float uy = (fy + slump * 0.20) * 2.0;
    // Soft oval pillow: smooth dome with rounded corners via radial-superellipse blend.
    float r_oval = length(vec2(ux * 0.96, uy * 1.02));
    float oval_h = clamp(1.0 - r_oval * r_oval, 0.0, 1.0);
    float rect_h = clamp(1.0 - pow(abs(ux), 2.4), 0.0, 1.0)
        * clamp(1.0 - pow(abs(uy), 2.0), 0.0, 1.0);
    float pillow = mix(rect_h, oval_h, 0.52);

    // Subtle stuffed-burlap surface wrinkles across each sack.
    float wrinkle = (value_noise(vec2(fx * 4.5 + col * 3.7, fy * 3.2 + row * 5.1)) - 0.5) * 0.16;

    // Analytical pillow normal gradient (rounded cloth bulge catching grazing sun).
    float grad_u = -ux * (1.25 + 0.55 * abs(ux)) * clamp(1.0 - uy * uy, 0.15, 1.0) * 0.30;
    float grad_v = -uy * (1.35 + 0.45 * abs(uy)) * clamp(1.0 - ux * ux, 0.15, 1.0) * 0.36;

    // Fine cross-hatched woven jute burlap texture.
    float weave_u = sin(p.x * 155.0 + r_tone * 6.28);
    float weave_v = sin(p.y * 155.0 + r_warm * 6.28);
    float weave = (weave_u * weave_v) * 0.5;

    // Perturb view-space normal using mesh tangent frame (glTF V-flip -> -BINORMAL for +v up).
    vec3 n_perturbed = NORMAL
        - TANGENT * ((grad_u + weave_u * 0.03 * weave_lod) * bag_lod)
        + BINORMAL * ((grad_v + weave_v * 0.03 * weave_lod) * bag_lod);
    NORMAL = normalize(n_perturbed);

    // Soft, warm earthy crevice shading between stuffed sacks (never black masonry mortar!).
    float course_ao = mix(0.60, 1.0, smoothstep(0.0, 0.45, 1.0 - abs(uy)));
    float end_ao = mix(0.68, 1.0, smoothstep(0.0, 0.42, 1.0 - abs(ux)));
    float pillow_ao = mix(0.64, 1.0, smoothstep(0.0, 0.38, pillow));
    float crevice_ao = mix(1.0, min(course_ao * end_ao, pillow_ao * 1.05), 0.85 * bag_lod + 0.15);

    // Calibrated 1944 sunlit hessian/jute burlap palette (warm buff/oatmeal/khaki).
    vec3 burlap_buff    = vec3(0.340, 0.278, 0.175); // classic warm jute burlap
    vec3 burlap_oatmeal = vec3(0.420, 0.360, 0.242); // sun-bleached pale sack
    vec3 burlap_khaki   = vec3(0.260, 0.215, 0.138); // weathered dusty tan
    vec3 burlap_olive   = vec3(0.215, 0.205, 0.128); // rot-proofed greenish wartime sack

    vec3 bag_col = mix(burlap_khaki, burlap_buff, smoothstep(0.15, 0.72, r_tone));
    bag_col = mix(bag_col, burlap_oatmeal, smoothstep(0.55, 0.94, r_warm) * 0.70);
    bag_col = mix(bag_col, burlap_olive, step(0.84, r_rot) * 0.58);

    // Broad weathering & mild lower-course Normandy earth splash near floor (v < 0.50 m).
    float broad = value_noise(p * 0.42 + vec2(7.3, 2.1));
    float splash = (1.0 - smoothstep(0.04, 0.52, p.y)) * (0.40 + 0.60 * value_noise(p * 2.2));
    vec3 damp_soil = vec3(0.155, 0.128, 0.085);
    bag_col = mix(bag_col, damp_soil, splash * 0.38);
    bag_col *= 0.92 + 0.16 * broad + wrinkle * 0.16 + weave * 0.055 * weave_lod;

    // Warm umber-tinted folds instead of neutral black shadows.
    vec3 crevice_tint = mix(vec3(0.82, 0.74, 0.62), vec3(1.05, 1.02, 0.97), smoothstep(0.05, 0.75, pillow));
    ALBEDO = bag_col * crevice_tint * crevice_ao;
    ROUGHNESS = clamp(0.94 - pillow * 0.04 + (1.0 - crevice_ao) * 0.04, 0.85, 0.98);
    METALLIC = 0.0;
    SPECULAR = 0.09;
    AO = mix(0.65, 1.0, crevice_ao);
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
