#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"
#include "ground_weather.gdshaderinc"
uniform sampler2D ortho_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D landcover_tex : filter_linear_mipmap, repeat_disable;
uniform bool geo_photo = false;
uniform sampler2D geo_wide_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D geo_near_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 geo_wide_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform vec4 geo_near_rect = vec4(0.0, 0.0, 1.0, 1.0);
// Optional 0.5° geodetic detail ortho tier (3,600 px/deg, ~31 m N-S, absent = off).
uniform bool geo_detail_enabled = false;
uniform sampler2D geo_detail_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 geo_detail_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform int geo_detail_mask = 0;
// Forest canopy (spec 0017), additive: R = coverage, G = canopy height,
// B = conifer share. Sampled through the same map_rect as the landcover, so the
// far-field/LOD ring code is untouched. Height fades in past 4 km.
uniform sampler2D canopy_tex : filter_linear_mipmap, repeat_disable;
uniform float canopy_enabled = 0.0;
uniform float canopy_height_m = 16.0;
// Optional east canopy page for regions beyond +2,000 km east (globe only, absent = off).
uniform sampler2D canopy_east_tex : filter_linear_mipmap, repeat_disable;
uniform vec4 canopy_east_rect = vec4(2000000.0, -2000000.0, 2000000.0, 4000000.0);
uniform float canopy_east_enabled = 0.0;
// Detailed forest pages: R = coverage, G = coverage times needleleaf share.
uniform sampler2DArray forest_pages : filter_linear_mipmap, repeat_disable;
uniform vec2 forest_page_origin;
uniform vec2 forest_page_center;
uniform int forest_page_visible = 0;
uniform float forest_page_strength = 0.0;
uniform float forest_understory_strength = 0.0;
// Seasonal canopy appearance (spec 0017 remaining work #4; summer defaults match main).
uniform float canopy_autumn_amount = 0.0;
uniform float canopy_winter_amount = 0.0;
uniform vec3 canopy_broadleaf_tint = vec3(0.55, 0.71, 0.43);
uniform vec3 canopy_conifer_tint = vec3(0.36, 0.54, 0.37);
uniform vec3 canopy_coarse_broadleaf_tint = vec3(0.50, 0.64, 0.40);
uniform vec3 canopy_coarse_conifer_tint = vec3(0.30, 0.44, 0.30);
uniform vec3 canopy_floor_broadleaf_tint = vec3(0.36, 0.47, 0.28);
uniform vec3 canopy_floor_conifer_tint = vec3(0.24, 0.36, 0.24);
uniform float canopy_broadleaf_cov_scale = 1.0;
uniform float canopy_floor_broadleaf_scale = 1.0;
uniform float canopy_night_desat = 0.0;
uniform float canopy_night_gain = 1.0;
uniform vec3 canopy_night_tint = vec3(1.0, 1.0, 1.0);
// Sea/water correction mask (spec 0010): R = land below sea level,
// G = 1944 water override. Nearest filtering keeps classes from blending.
uniform sampler2D mask_tex : filter_linear, repeat_disable;
uniform vec4 mask_rect = vec4(-100000.0, -600000.0, 1.0, 1.0);
uniform float mask_enabled = 0.0;
uniform sampler2D inland_tex : filter_nearest, repeat_disable;
uniform vec4 inland_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform bool inland_enabled = false;
uniform sampler2DArray river_mask_pages : filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D river_mask_lookup : filter_nearest, repeat_disable;
uniform vec2 river_mask_first_page;
uniform vec2 river_mask_origin;
uniform bool river_mask_enabled = false;
#include "river_light.gdshaderinc"
// x, z origin then width, height (Godot world space).
uniform vec4 map_rect = vec4(-20000.0, -20000.0, 40000.0, 40000.0);
// Optional insets layered over the base: a 400 km regional field and the
// 40 km Normandy sample. rect is x, z origin then width, height.
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 mid_rect = vec4(-200000.0, -200000.0, 400000.0, 400000.0);
uniform float mid_enabled = 0.0;
// Streamed Sentinel-2 tile (64 km at 30 m), applied between the regional and
// local insets so the 10 m airfield still wins.
uniform sampler2D detail_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 detail_rect = vec4(-32000.0, -32000.0, 64000.0, 64000.0);
uniform float detail_enabled = 0.0;
uniform int ortho_tile_coverage = 0;
uniform int ortho_coarse_tiles = 0;
uniform sampler2D local_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 local_rect = vec4(-20000.0, -20000.0, 40000.0, 40000.0);
uniform float local_enabled = 0.0;
// Optional 2-4 m/px open-portal airfield ortho pack (Spec 0047 C2-W2).
uniform sampler2D airfield_ortho_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec4 airfield_ortho_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform float airfield_ortho_enabled = 0.0;
uniform float water_wave_strength = 0.14;

// Coarse far-field base mesh only: discard within this horizontal radius of the
// camera, where the 1 km near chunks always exist. On the continental map the base
// grid is 20 km and its chords ride above valley floors, hiding the near terrain
// and everything draped on it. 0 disables (near chunks).
instance uniform float near_cutout = 0.0;
// Earth curvature for terrain meshes (spec 0015 / spec 0048). 1 applies
// drop = d^2 / 2R * smoothstep(10.5 km, 18.5 km) relative to the camera so near
// chunks (corners up to 17 km) curve identically to FarTerrainLod and WaterPlane.
instance uniform float curvature = 0.0;
// xy: source grid origin relative to the render cell; z: use source grid UV.
instance uniform vec3 globe_grid = vec3(0.0);
instance uniform vec3 lod_tint = vec3(1.0, 0.0, 1.0);
#ifdef TERRAIN_ROCK_SURFACE
// Set to 0.0 on flat lowland chunks (< 250 m MSL and < 17 deg slope everywhere)
// so Normandy/lowland pixels skip the rock/scree shader branch completely.
instance uniform float rock_chunk_enable = 1.0;
#endif
uniform int lod_debug = 0;
// Render-space XZ focus position (east - originEast, -(north - originNorth)) driving
// continuous CDLOD vertex + normal geomorphing across near chunks and far clipmap rings.
uniform vec2 terrain_focus = vec2(0.0);
// European summer biome micro-detail atlas (10 seamless 512x512 linear layers; Spec 0043 + 0045).
uniform sampler2DArray ground_detail_albedo_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray ground_detail_normal_arr : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float ground_detail_enabled = 0.0;
uniform vec2 ground_detail_origin_wrap = vec2(0.0);
// Sliding 7x7 structure/road/urban ground surface mask (Spec 0045 Milestone B2).
uniform sampler2DArray ground_mask_pages : filter_linear_mipmap, repeat_disable;
uniform sampler2D ground_mask_lookup : filter_nearest, repeat_disable;
uniform float ground_mask_enabled = 0.0;
uniform float ground_mask_cell_size = 2000.0;
uniform vec2 ground_mask_origin = vec2(0.0);
uniform vec2 ground_mask_first_cell = vec2(0.0);
// Ground plans of the same cells (spec 0077): colour of gardens, yards and pavements, and where it counts.
uniform sampler2DArray ground_plan_pages : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2DArray ground_plan_cover : filter_linear_mipmap, repeat_disable;
uniform sampler2D ground_plan_lookup : filter_nearest, repeat_disable;
uniform vec2 ground_plan_first_cell = vec2(0.0);
uniform int ground_plan_side = 0;
// Sliding 5x5 baked distant-LOD urban imagery (Spec 0050 / ADR-0026).
uniform sampler2DArray baked_lod_pages : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D baked_lod_lookup : filter_nearest, repeat_disable;
uniform float baked_lod_enabled = 0.0;
uniform float baked_lod_cell_size = 8000.0;
uniform vec2 baked_lod_origin = vec2(0.0);
uniform vec2 baked_lod_first_cell = vec2(0.0);
#ifdef TERRAIN_ROCK_SURFACE
// Render-origin wrapped modulo 4096 m (computed in double on CPU) so world-locked rock
// UVs stay stationary across floating-origin rebases with sub-mm precision.
uniform vec2 rock_origin_wrap = vec2(0.0);
// Procedural seamless alpine rock & scree linear maps (game/assets/terrain/rock/).
uniform sampler2D rock_cliff_detail_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_cliff_normal_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_scree_detail_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_scree_normal_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float rock_textures_enabled = 0.0;
// Data-driven coastal cliff lithology corridors (ADR-0026 / Spec 0048).
uniform sampler2D chalk_cliff_detail_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D chalk_cliff_normal_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float coastal_cliff_textures_enabled = 0.0;
uniform int coastal_cliff_count = 0;
uniform vec4 coastal_cliff_seg[16];
uniform vec4 coastal_cliff_meta[16];
uniform vec4 coastal_cliff_dir[16];
#endif
const float EARTH_RADIUS = 6371000.0;
varying vec3 world_pos;
varying vec2 source_pos;
varying vec2 geographic_pos;
varying vec3 world_normal;
#ifdef TERRAIN_ROCK_SURFACE
varying float elev_m;
#endif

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

// Value and analytic slope of the same crown-height field.
vec3 crown_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    vec2 du = 6.0 * f * (1.0 - f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return vec3(mix(mix(a, b, u.x), mix(c, d, u.x), u.y),
        du.x * mix(b - a, d - c, u.y), du.y * mix(c - a, d - b, u.x));
}

float inset_weight(vec2 uv, float feather) {
    vec2 edge = min(uv, 1.0 - uv);
    vec2 weight = smoothstep(vec2(0.0), vec2(feather), edge);
    return weight.x * weight.y;
}

bool geo_detail_in_mask(ivec2 cell, int mask) {
    if (any(lessThan(cell, ivec2(0))) || any(greaterThan(cell, ivec2(1))))
        return false;
    return (mask & (1 << (cell.y * 2 + cell.x))) != 0;
}

float geo_detail_tile_weight(vec2 uv) {
    if (any(lessThan(uv, vec2(0.0))) || any(greaterThanEqual(uv, vec2(1.0))))
        return 0.0;
    vec2 grid = uv * 2.0;
    ivec2 cell = ivec2(floor(grid));
    if (!geo_detail_in_mask(cell, geo_detail_mask))
        return 0.0;
    vec2 inner = fract(grid);
    ivec2 side = ivec2(inner.x < 0.5 ? -1 : 1, inner.y < 0.5 ? -1 : 1);
    vec2 edge = min(inner, 1.0 - inner);
    vec2 feather = smoothstep(vec2(0.0), vec2(0.09), edge);
    float x = geo_detail_in_mask(cell + ivec2(side.x, 0), geo_detail_mask) ? 1.0 : feather.x;
    float y = geo_detail_in_mask(cell + ivec2(0, side.y), geo_detail_mask) ? 1.0 : feather.y;
    float corner = geo_detail_in_mask(cell + side, geo_detail_mask) ? 1.0 : max(feather.x, feather.y);
    return min(min(x, y), corner);
}

bool detail_in_mask(ivec2 cell, int mask) {
    if (any(lessThan(cell, ivec2(0))) || any(greaterThan(cell, ivec2(2))))
        return false;
    return (mask & (1 << (cell.y * 3 + cell.x))) != 0;
}

float detail_tile_weight(vec2 uv) {
    vec2 grid = uv * 3.0;
    ivec2 cell = ivec2(floor(grid));
    if (!detail_in_mask(cell, ortho_tile_coverage))
        return 0.0;
    vec2 inner = fract(grid);
    ivec2 side = ivec2(inner.x < 0.5 ? -1 : 1, inner.y < 0.5 ? -1 : 1);
    vec2 edge = min(inner, 1.0 - inner);
    vec2 feather = smoothstep(vec2(0.0), vec2(0.09), edge);
    float x = detail_in_mask(cell + ivec2(side.x, 0), ortho_tile_coverage) ? 1.0 : feather.x;
    float y = detail_in_mask(cell + ivec2(0, side.y), ortho_tile_coverage) ? 1.0 : feather.y;
    float corner = detail_in_mask(cell + side, ortho_tile_coverage) ? 1.0 : max(feather.x, feather.y);
    return min(min(x, y), corner);
}

float detail_coarse_edge(vec2 uv) {
    vec2 grid = uv * 3.0;
    vec2 inner = fract(grid);
    vec2 edge = min(inner, 1.0 - inner);
    if (min(edge.x, edge.y) >= 0.09)
        return 0.0;
    ivec2 cell = ivec2(floor(grid));
    if (detail_in_mask(cell, ortho_coarse_tiles))
        return 0.0;
    ivec2 side = ivec2(inner.x < 0.5 ? -1 : 1, inner.y < 0.5 ? -1 : 1);
    vec2 feather = 1.0 - smoothstep(vec2(0.0), vec2(0.09), edge);
    float x = detail_in_mask(cell + ivec2(side.x, 0), ortho_coarse_tiles) ? feather.x : 0.0;
    float y = detail_in_mask(cell + ivec2(0, side.y), ortho_coarse_tiles) ? feather.y : 0.0;
    float corner = detail_in_mask(cell + side, ortho_coarse_tiles) ? min(feather.x, feather.y) : 0.0;
    return max(max(x, y), corner);
}

vec4 sample_canopy_lod(vec2 pos) {
    vec2 uv_main = (pos - map_rect.xy) / map_rect.zw;
    if (canopy_east_enabled <= 0.5) {
        return textureLod(canopy_tex, clamp(uv_main, vec2(0.0), vec2(1.0)), 0.0);
    }
    if (all(greaterThanEqual(uv_main, vec2(0.0))) && all(lessThanEqual(uv_main, vec2(1.0)))) {
        return textureLod(canopy_tex, uv_main, 0.0);
    }
    vec2 uv_east = (pos - canopy_east_rect.xy) / canopy_east_rect.zw;
    if (all(greaterThanEqual(uv_east, vec2(0.0))) && all(lessThanEqual(uv_east, vec2(1.0)))) {
        return textureLod(canopy_east_tex, uv_east, 0.0);
    }
    return vec4(0.0);
}

vec4 sample_canopy_grad(vec2 pos, vec2 dpx, vec2 dpy) {
    vec2 uv_main = (pos - map_rect.xy) / map_rect.zw;
    if (all(greaterThanEqual(uv_main, vec2(0.0))) && all(lessThanEqual(uv_main, vec2(1.0)))) {
        return textureGrad(canopy_tex, uv_main, dpx / map_rect.zw, dpy / map_rect.zw);
    }
    vec2 uv_east = (pos - canopy_east_rect.xy) / canopy_east_rect.zw;
    if (all(greaterThanEqual(uv_east, vec2(0.0))) && all(lessThanEqual(uv_east, vec2(1.0)))) {
        return textureGrad(canopy_east_tex, uv_east, dpx / canopy_east_rect.zw, dpy / canopy_east_rect.zw);
    }
    return vec4(0.0);
}

#include "terrain_fields.gdshaderinc"

// Dual-octave world-locked sampling for one ground micro-detail biome slice.
// Mid octave is rotated by the exact 3-4-5 Pythagorean angle (36.87 deg) so both
// octaves wrap cleanly across the 10,240 m floating-origin wrap period; its tangent
// normal is rotated back to world XZ via transpose(ROT_MID).
void sample_ground_detail_slice(
    int slice, vec2 uv_n, vec2 dx_n, vec2 dy_n, vec2 uv_m, vec2 dx_m, vec2 dy_m,
    float near_w, float mid_w, bool sample_normals, out vec4 det_out, out vec2 pert_xz_out
) {
    float layer = float(slice);
    vec4 det_m = vec4(0.5, 0.5, 0.5, 0.86);
    vec2 pert_m = vec2(0.0);
    if (mid_w > 0.01) {
        det_m = textureGrad(ground_detail_albedo_arr, vec3(uv_m, layer), dx_m, dy_m);
        if (sample_normals) {
            vec2 tm = textureGrad(ground_detail_normal_arr, vec3(uv_m, layer), dx_m, dy_m).rg * 2.0 - 1.0;
            pert_m = vec2(0.8 * tm.x + 0.6 * tm.y, -0.6 * tm.x + 0.8 * tm.y);
        }
    }
    if (near_w > 0.01) {
        vec4 det_n = textureGrad(ground_detail_albedo_arr, vec3(uv_n, layer), dx_n, dy_n);
        vec2 tn = sample_normals
            ? (textureGrad(ground_detail_normal_arr, vec3(uv_n, layer), dx_n, dy_n).rg * 2.0 - 1.0)
            : vec2(0.0);
        if (mid_w > 0.01) {
            vec3 rgb_c = vec3(0.5) + (det_m.rgb - vec3(0.5)) * 0.62 + (det_n.rgb - vec3(0.5)) * 0.78;
            float r_c = mix(det_m.a, det_n.a, 0.55);
            det_out = mix(det_m, vec4(rgb_c, r_c), near_w);
            pert_xz_out = sample_normals ? mix(pert_m, pert_m * 0.55 + tn * 0.85, near_w) : vec2(0.0);
        } else {
            det_out = det_n;
            pert_xz_out = tn;
        }
    } else {
        det_out = det_m;
        pert_xz_out = pert_m;
    }
}

#ifdef TERRAIN_ROCK_SURFACE
// Combined world-space triplanar detail + Whiteout normal perturbation per scale
// (shares axis UV/gradient registers and skips negligible axes < 0.08).
void sample_triplanar_rock(
    sampler2D det_tex, sampler2D nrm_tex, vec3 pos, vec3 dpx, vec3 dpy, vec3 w,
    vec3 n_base, float scale, out vec4 det_out, out vec3 pert_out
) {
    det_out = vec4(0.0);
    pert_out = vec3(0.0);
    if (w.x > 0.08) {
        vec2 uvx = pos.zy * scale;
        vec2 dux = dpx.zy * scale;
        vec2 dvx = dpy.zy * scale;
        det_out += textureGrad(det_tex, uvx, dux, dvx) * w.x;
        vec2 t = textureGrad(nrm_tex, uvx, dux, dvx).rg * 2.0 - 1.0;
        pert_out += vec3(0.0, t.y, t.x * (n_base.x >= 0.0 ? 1.0 : -1.0)) * w.x;
    }
    if (w.y > 0.08) {
        vec2 uvy = pos.xz * scale;
        vec2 duy = dpx.xz * scale;
        vec2 dvy = dpy.xz * scale;
        det_out += textureGrad(det_tex, uvy, duy, dvy) * w.y;
        vec2 t = textureGrad(nrm_tex, uvy, duy, dvy).rg * 2.0 - 1.0;
        pert_out += vec3(t.x, 0.0, t.y) * w.y;
    }
    if (w.z > 0.08) {
        vec2 uvz = pos.xy * scale;
        vec2 duz = dpx.xy * scale;
        vec2 dvz = dpy.xy * scale;
        det_out += textureGrad(det_tex, uvz, duz, dvz) * w.z;
        vec2 t = textureGrad(nrm_tex, uvz, duz, dvz).rg * 2.0 - 1.0;
        pert_out += vec3(t.x * (n_base.z >= 0.0 ? 1.0 : -1.0), t.y, 0.0) * w.z;
    }
}

vec3 sample_triplanar_normal_pert(
    sampler2D tex, vec3 pos, vec3 dpx, vec3 dpy, vec3 w, vec3 n_base, float scale
) {
    vec3 pert = vec3(0.0);
    if (w.x > 0.08) {
        vec2 t = textureGrad(tex, pos.zy * scale, dpx.zy * scale, dpy.zy * scale).rg * 2.0 - 1.0;
        pert += vec3(0.0, t.y, t.x * (n_base.x >= 0.0 ? 1.0 : -1.0)) * w.x;
    }
    if (w.y > 0.08) {
        vec2 t = textureGrad(tex, pos.xz * scale, dpx.xz * scale, dpy.xz * scale).rg * 2.0 - 1.0;
        pert += vec3(t.x, 0.0, t.y) * w.y;
    }
    if (w.z > 0.08) {
        vec2 t = textureGrad(tex, pos.xy * scale, dpx.xy * scale, dpy.xy * scale).rg * 2.0 - 1.0;
        pert += vec3(t.x * (n_base.z >= 0.0 ? 1.0 : -1.0), t.y, 0.0) * w.z;
    }
    return pert;
}

#endif
void vertex() {
    vec3 world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    source_pos = globe_grid.z > 0.5 ? UV + globe_grid.xy : world.xz;
    // Continuous CDLOD geomorphing (CUSTOM0 = (dPos, ±morphStart), CUSTOM1 = (dNrm, morphEnd)).
    // Negative CUSTOM0.w selects Chebyshev box distance (far clipmap rings); positive selects
    // Euclidean distance (circular near chunks). Zero/unset defaults skip morphing cleanly.
    float morph_start = abs(CUSTOM0.w);
    float morph_end = CUSTOM1.w;
    if (morph_end > morph_start) {
        vec2 df = source_pos - terrain_focus;
        float metric = CUSTOM0.w < 0.0 ? max(abs(df.x), abs(df.y)) : length(df);
        float m = smoothstep(morph_start, morph_end, metric);
        VERTEX += CUSTOM0.xyz * m;
        NORMAL = normalize(NORMAL + CUSTOM1.xyz * m);
        world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    }
#ifdef TERRAIN_ROCK_SURFACE
    // Orthometric elevation MSL before visual curvature drop (flat and --globe invariant).
    elev_m = globe_grid.z > 0.5
        ? world.y + dot(world, world) / (2.0 * EARTH_RADIUS)
        : world.y;
#endif
    if (curvature > 0.0) {
        vec2 delta = world.xz - CAMERA_POSITION_WORLD.xz;
        float distance = length(delta);
        float ramp = smoothstep(10500.0, 18500.0, distance);
        float drop = dot(delta, delta) / (2.0 * EARTH_RADIUS) * ramp * curvature;
        VERTEX.y -= drop;
        world.y -= drop;
    }
    world_pos = world;
    geographic_pos = UV2;
    world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    if (canopy_enabled > 0.5) {
        // Keep the shader-only vertex lift outside the range of CPU-grounded
        // 3D geometry: L1/L2 structures draw to 21 km (StructureStreamer
        // FarFadeEnd) and WaterwayStreamer water tiles cover ±16-24 km under
        // --globe (where FarWaterMask is off). Lifting vertices inside that
        // radius raises the coarse 976 m canopy above river surfaces and
        // merged city blocks and buries them. Inside 24 km, canopy tint and
        // the 16 m forest_pages crown relief carry the forest without moving
        // terrain heights.
        float horizontal = length(world_pos.xz - CAMERA_POSITION_WORLD.xz);
        if (horizontal > 24000.0) {
            vec4 canopy = sample_canopy_lod(source_pos);
            float canopy_fade = smoothstep(24000.0, 29000.0, horizontal);
            VERTEX.y += canopy.r * (0.55 + 0.45 * canopy.g)
                * canopy_height_m * canopy_fade;
        }
    }
}

void fragment() {
    if (near_cutout > 0.0 && length(world_pos.xz - CAMERA_POSITION_WORLD.xz) < near_cutout) {
        discard;
    }
    vec2 uv = clamp((source_pos - map_rect.xy) / map_rect.zw, vec2(0.0), vec2(1.0));

    // Blend the regional (400 km) and local (40 km) insets over the base, with
    // feathered edges so the transitions are invisible in flight.
    vec2 mid_uv = (source_pos - mid_rect.xy) / mid_rect.zw;
    vec2 detail_uv = (source_pos - detail_rect.xy) / detail_rect.zw;
    vec2 local_uv = (source_pos - local_rect.xy) / local_rect.zw;
    float mid_weight = mid_enabled * inset_weight(mid_uv, 0.06);
    float detail_weight = detail_enabled * inset_weight(detail_uv, 0.03);
    float local_weight = local_enabled * inset_weight(local_uv, 0.06);
    if (ortho_tile_coverage != 511 && detail_weight > 0.0)
        detail_weight *= detail_tile_weight(detail_uv);

    vec2 dx = dFdx(source_pos);
    vec2 dy = dFdy(source_pos);

    // The ground plan (spec 0077) comes first: where it covers the ground, no photograph is read.
    vec3 plan = vec3(0.0);
    float plan_w = 0.0;
    if (ground_plan_side > 0) {
        vec2 plan_pos = (source_pos + ground_mask_origin) * vec2(1.0, -1.0) / ground_mask_cell_size;
        vec2 plan_page = floor(plan_pos);
        vec2 plan_off = plan_page - ground_plan_first_cell;
        vec3 plan_eye = world_pos - CAMERA_POSITION_WORLD;
        // The window reaches at least side/2 cells from the camera.
        float reach = float(ground_plan_side / 2) * ground_mask_cell_size;
        float plan_dist2 = dot(plan_eye, plan_eye);
        if (plan_dist2 < reach * reach && all(greaterThanEqual(plan_off, vec2(0.0)))
                && all(lessThan(plan_off, vec2(float(ground_plan_side))))) {
            ivec2 slot = ivec2(mod(plan_page, vec2(float(ground_plan_side))));
            float ready = texelFetch(ground_plan_lookup, slot, 0).r;
            if (ready > 0.0) {
                vec3 at = vec3(fract(plan_pos), float(slot.x + slot.y * ground_plan_side));
                vec2 plan_dx = dx * vec2(1.0, -1.0) / ground_mask_cell_size;
                vec2 plan_dy = dy * vec2(1.0, -1.0) / ground_mask_cell_size;
                plan_w = textureGrad(ground_plan_cover, at, plan_dx, plan_dy).r * ready
                    * (1.0 - smoothstep(reach * 0.78, reach, sqrt(plan_dist2)));
                if (plan_w > 0.004)
                    plan = textureGrad(ground_plan_pages, at, plan_dx, plan_dy).rgb * 0.62;
            }
        }
    }

    vec3 albedo = vec3(0.0);
    if (plan_w > 0.996) {
        albedo = plan;
        mid_weight = 0.0;
        detail_weight = 0.0;
        local_weight = 0.0;
    } else if (geo_photo) {
        vec2 gdx = dFdx(geographic_pos);
        vec2 gdy = dFdy(geographic_pos);
        vec2 wide_uv = (geographic_pos - geo_wide_rect.xy) / geo_wide_rect.zw;
        vec2 near_uv = (geographic_pos - geo_near_rect.xy) / geo_near_rect.zw;
        vec4 wide = textureGrad(geo_wide_tex, wide_uv, gdx / geo_wide_rect.zw, gdy / geo_wide_rect.zw);
        vec4 near_photo = textureGrad(geo_near_tex, near_uv, gdx / geo_near_rect.zw, gdy / geo_near_rect.zw);
        albedo = mix(vec3(0.12, 0.14, 0.08), wide.rgb, wide.a * inset_weight(wide_uv, 0.025));
        albedo = mix(albedo, near_photo.rgb, near_photo.a * inset_weight(near_uv, 0.15));
        if (geo_detail_enabled && geo_detail_mask != 0) {
            vec2 gdetail_uv = (geographic_pos - geo_detail_rect.xy) / geo_detail_rect.zw;
            float gdetail_w = geo_detail_tile_weight(gdetail_uv);
            if (gdetail_w > 0.0) {
                vec3 gdetail = textureGrad(geo_detail_tex, gdetail_uv,
                    gdx / geo_detail_rect.zw, gdy / geo_detail_rect.zw).rgb;
                albedo = mix(albedo, gdetail, gdetail_w);
            }
        }
    } else if (max(max(mid_weight, detail_weight), local_weight) < 1.0) {
        albedo = textureGrad(ortho_tex, uv, dx / map_rect.zw, dy / map_rect.zw).rgb;
    }
    if (local_weight < 1.0 && detail_weight < 1.0 && mid_weight > 0.0) {
        vec3 mid = textureGrad(mid_tex, mid_uv, dx / mid_rect.zw, dy / mid_rect.zw).rgb;
        albedo = mix(albedo, mid, mid_weight);
    }
    if (local_weight < 1.0 && detail_weight > 0.0) {
        vec2 detail_dx = dx / detail_rect.zw;
        vec2 detail_dy = dy / detail_rect.zw;
        // The native 120 m neighbour already has lower bandwidth. Fade the
        // 30 m side to that bandwidth without adding a second texture sample.
        if (ortho_coarse_tiles != 0) {
            float feather = detail_coarse_edge(detail_uv);
            if (feather > 0.0) {
                float footprint = sqrt(max(dot(dx, dx), dot(dy, dy)));
                float bias = mix(1.0, max(1.0, 120.0 / max(footprint, 1.0)), feather);
                detail_dx *= bias;
                detail_dy *= bias;
            }
        }
        vec3 detail = textureGrad(detail_tex, detail_uv, detail_dx, detail_dy).rgb;
        albedo = mix(albedo, detail, detail_weight);
    }
    if (local_weight > 0.0) {
        vec3 local = textureGrad(local_tex, local_uv, dx / local_rect.zw, dy / local_rect.zw).rgb;
        albedo = mix(albedo, local, local_weight);
    }
    if (airfield_ortho_enabled > 0.5) {
        vec2 af_uv = (source_pos - airfield_ortho_rect.xy) / airfield_ortho_rect.zw;
        if (all(greaterThan(af_uv, vec2(0.0))) && all(lessThan(af_uv, vec2(1.0)))) {
            float af_w = inset_weight(af_uv, 0.14);
            if (af_w > 0.0) {
                vec3 af_col = textureGrad(airfield_ortho_tex, af_uv,
                    dx / airfield_ortho_rect.zw, dy / airfield_ortho_rect.zw).rgb;
                float af_lum = max(dot(af_col, vec3(0.2126, 0.7152, 0.0722)), 0.015);
                float base_lum = max(dot(albedo, vec3(0.2126, 0.7152, 0.0722)), 0.015);
                vec3 af_toned = af_col * pow(clamp(base_lum / af_lum, 0.40, 1.25), 0.55);
                vec3 af_harm = mix(af_toned, albedo * clamp(af_lum / base_lum, 0.58, 1.38), 0.28);
                albedo = mix(albedo, af_harm, af_w);
                local_weight = max(local_weight, af_w);
            }
        }
    }
    // The photographs show bare modern soil redder than it is. Bring it back to brown.
    albedo.g += 0.45 * max(0.0, albedo.r * 0.80 - albedo.g);
    vec3 photo = albedo;

    vec4 landcover = geo_photo ? vec4(0.0) : texture(landcover_tex, uv);

    // Forest canopy (spec 0017 / spec 0079): continuous mid/far bumpy crown-dome
    // canopy surface from ~1.5 km outward at all altitudes (and overhead above 450 m AGL)
    // with dark inter-crown crevices, handing off seamlessly from near/mid 3D trees.
    float canopy_edge = 0.0;
    float terrain_sun_occ = 1.0;
    vec2 crown_slope = vec2(0.0);
    float crown_grain = 0.0;
    vec2 forest_map = vec2(0.0);
    vec2 forest_dx = vec2(0.0);
    vec2 forest_dy = vec2(0.0);
    bool forest_detail = forest_page_visible != 0
        && (forest_page_strength > 0.0 || forest_understory_strength > 0.0);
    float forest_blend = 0.0;
    float forest_dist2 = 0.0;
    float forest_horiz = 0.0;
    if (forest_detail) {
        forest_map = (source_pos + forest_page_origin) * vec2(1.0, -1.0) / 16000.0;
        forest_dx = dFdx(forest_map);
        forest_dy = dFdy(forest_map);
        vec2 delta = world_pos.xz - CAMERA_POSITION_WORLD.xz;
        forest_dist2 = dot(delta, delta);
        forest_horiz = sqrt(forest_dist2);
        forest_blend = forest_page_strength
            * (1.0 - smoothstep(72250000.0, 210250000.0, forest_dist2));
    }
    float canopy_camera_agl = max(0.0,
        CAMERA_POSITION_WORLD.y - world_pos.y);
    float canopy_agl_w = smoothstep(450.0, 1000.0, canopy_camera_agl);
    float canopy_cam_dist = forest_detail ? forest_horiz : length(world_pos.xz - CAMERA_POSITION_WORLD.xz);
    // Activate continuous mid/far canopy surface smoothly across the 1.4-2.2 km handover
    // even at low altitude (200-400 m AGL), so distant woods never read as flat ortho patches.
    float canopy_surface_w = max(canopy_agl_w, smoothstep(1400.0, 2200.0, canopy_cam_dist));
    if (canopy_enabled > 0.5 && canopy_surface_w > 0.005) {
        float forest_weight = 0.0;
        float detail_coverage = 0.0;
        vec3 detailed = albedo;
        float page_eff = forest_blend * canopy_surface_w;
        if (page_eff > 0.005) {
            vec2 page = floor(forest_map);
            vec2 slot = mod(page, vec2(3.0));
            int layer = int(slot.x + slot.y * 3.0);
            if (all(lessThanEqual(abs(page - forest_page_center), vec2(1.0)))
                    && (forest_page_visible & (1 << layer)) != 0) {
                vec2 forest = textureGrad(forest_pages, vec3(fract(forest_map), float(layer)),
                    forest_dx, forest_dy).rg;
                float coverage = smoothstep(0.14, 0.84, forest.r);
                forest_weight = page_eff;
                detail_coverage = coverage;
                if (coverage > 0.0) {
                    float needles = clamp(forest.g / max(forest.r, 0.001), 0.0, 1.0);
                    float season_cov = coverage * mix(canopy_broadleaf_cov_scale, 1.0, needles);
                    detail_coverage = season_cov;
                    vec3 tint = mix(canopy_broadleaf_tint, canopy_conifer_tint, needles);
                    vec3 canopy_base = albedo;
                    if (canopy_autumn_amount > 0.001) {
                        float lum = dot(albedo, vec3(0.24, 0.66, 0.10));
                        canopy_base = mix(albedo, vec3(lum) * vec3(1.30, 0.82, 0.32),
                            0.60 * canopy_autumn_amount * (1.0 - needles));
                    } else if (canopy_winter_amount > 0.001) {
                        float grey = dot(albedo, vec3(0.30, 0.55, 0.15));
                        canopy_base = mix(albedo, vec3(grey) * vec3(1.06, 0.98, 0.88),
                            0.55 * canopy_winter_amount * (1.0 - needles));
                    }
                    // Calibrated continuous canopy albedo matching 3D tree crowns (spec 0079).
                    vec3 canopy_shaded = canopy_base * tint;
                    if (canopy_night_desat > 0.001 || canopy_night_gain < 0.999) {
                        float c_lum = dot(canopy_shaded, vec3(0.24, 0.66, 0.10));
                        canopy_shaded = mix(canopy_shaded, vec3(c_lum), canopy_night_desat) * canopy_night_tint * canopy_night_gain;
                    }
                    detailed = mix(albedo, canopy_shaded, season_cov);
                    float footprint2 = max(dot(forest_dx, forest_dx), dot(forest_dy, forest_dy))
                        * (16000.0 * 16000.0 / (15.0 * 15.0));
                    float crown_weight = season_cov * (1.0 - smoothstep(0.25, 2.50, footprint2));
                    float macro_weight = season_cov * (1.0 - smoothstep(2.0, 14.0, footprint2));
                    if (macro_weight > 0.005) {
                        vec2 fp_world = source_pos + forest_page_origin;
                        vec3 macro_c = crown_noise(fp_world / 42.0 + vec2(19.3, 7.1));
                        // Stand-scale species hue & height patchiness visible out to ~9 km.
                        float stand_hue = (macro_c.x - 0.5);
                        detailed *= vec3(1.0 + stand_hue * 0.16, 1.0 + stand_hue * 0.06, 1.0 - stand_hue * 0.14)
                            * (1.0 + stand_hue * 0.24 * macro_weight);
                        if (crown_weight > 0.005) {
                            vec3 crown = crown_noise(fp_world / 15.0);
                            // Rounded individual tree-crown domes with dark inter-crown shadow crevices.
                            float dome = sqrt(clamp(crown.x, 0.04, 1.0));
                            float crevice = smoothstep(0.10, 0.44, crown.x);
                            float relief_gain = mix(0.62, 1.20, dome) * mix(0.72, 1.06, crevice);
                            detailed *= mix(1.0, relief_gain, crown_weight);
                            terrain_sun_occ *= mix(1.0, 0.42 + 0.58 * crevice, crown_weight * page_eff);
                            // Keep normal perturbation inside ~6.5 km for Ultra pre-pass budget.
                            float nrm_fade = 1.0 - smoothstep(4200.0, 6800.0, canopy_cam_dist);
                            if (nrm_fade > 0.01) {
                                crown_slope = (crown.yz * -0.92 + macro_c.yz * -0.42)
                                    * (page_eff * crown_weight * nrm_fade);
                            }
                        }
                    }
                    crown_grain = smoothstep(0.35, 0.90, season_cov * page_eff);
                }
            }
        }
        // A fully weighted page also describes its clearings. Only sample the
        // coarse mask in the distance/altitude blend or where pages are absent.
        if (forest_weight < 1.0) {
            vec4 canopy;
            if (canopy_east_enabled > 0.5) {
                canopy = sample_canopy_grad(source_pos, dx, dy);
            } else if (forest_detail) {
                vec2 scale = vec2(16000.0, -16000.0) / map_rect.zw;
                canopy = textureGrad(canopy_tex, uv, forest_dx * scale, forest_dy * scale);
            } else {
                canopy = texture(canopy_tex, uv);
            }
            float high = smoothstep(400.0, 1500.0, canopy_camera_agl);
            float altitude = smoothstep(1800.0, 2400.0, canopy_camera_agl);
            float fade_start = mix(mix(2000.0, 3200.0, high), 0.0, altitude);
            float fade_end = mix(mix(5200.0, 7500.0, high), 2200.0, altitude);
            float coarse_cov_scale = mix(canopy_broadleaf_cov_scale, 1.0, canopy.b);
            canopy_edge = smoothstep(0.03, 0.60, canopy.r)
                * smoothstep(fade_start, fade_end, distance(world_pos, CAMERA_POSITION_WORLD))
                * coarse_cov_scale;
            vec3 tint = mix(canopy_coarse_broadleaf_tint, canopy_coarse_conifer_tint, canopy.b);
            vec3 coarse_base = albedo;
            if (canopy_autumn_amount > 0.001) {
                float lum = dot(albedo, vec3(0.24, 0.66, 0.10));
                coarse_base = mix(albedo, vec3(lum) * vec3(1.30, 0.82, 0.32),
                    0.60 * canopy_autumn_amount * (1.0 - canopy.b));
            } else if (canopy_winter_amount > 0.001) {
                float grey = dot(albedo, vec3(0.30, 0.55, 0.15));
                coarse_base = mix(albedo, vec3(grey) * vec3(1.06, 0.98, 0.88),
                    0.55 * canopy_winter_amount * (1.0 - canopy.b));
            }
            vec3 coarse_shaded = coarse_base * tint;
            if (canopy_night_desat > 0.001 || canopy_night_gain < 0.999) {
                float cc_lum = dot(coarse_shaded, vec3(0.24, 0.66, 0.10));
                coarse_shaded = mix(coarse_shaded, vec3(cc_lum), canopy_night_desat) * canopy_night_tint * canopy_night_gain;
            }
            albedo = mix(albedo, coarse_shaded, canopy_edge * 0.90);
        }
        albedo = mix(albedo, detailed, forest_weight);
        canopy_edge = mix(canopy_edge, detail_coverage, forest_weight);
    }
    // Low-altitude under-canopy forest floor darkening under closed-canopy upland wood
    // (forest.r >= 0.75 targets natural=wood/landuse=forest while leaving open wetland=swamp
    // at 0.50 and clearings at 0.0 untouched). Smoothly yields to the continuous canopy surface past 1.5-2.2 km.
    float under_gate = forest_understory_strength * (1.0 - canopy_surface_w * 0.85);
    if (under_gate > 0.001 && forest_page_visible != 0 && forest_dist2 < 12250000.0) {
        vec2 page_u = floor(forest_map);
        vec2 slot_u = mod(page_u, vec2(3.0));
        int layer_u = int(slot_u.x + slot_u.y * 3.0);
        if (all(lessThanEqual(abs(page_u - forest_page_center), vec2(1.0)))
                && (forest_page_visible & (1 << layer_u)) != 0) {
            vec2 f_under = textureGrad(forest_pages, vec3(fract(forest_map), float(layer_u)),
                forest_dx, forest_dy).rg;
            float closed_wood = smoothstep(0.62, 0.92, f_under.r);
            if (closed_wood > 0.001) {
                float needles = clamp(f_under.g / max(f_under.r, 0.001), 0.0, 1.0);
                float under_fade = under_gate
                    * (1.0 - smoothstep(4840000.0, 12250000.0, forest_dist2));
                float dapple = 0.76 + 0.48 * value_noise((source_pos + forest_page_origin) / 11.0);
                vec3 floor_tint = mix(canopy_floor_broadleaf_tint, canopy_floor_conifer_tint, needles);
                float floor_scale = mix(canopy_floor_broadleaf_scale, 1.0, needles);
                float under_w = closed_wood * under_fade * 0.88 * floor_scale;
                vec3 floor_base = albedo;
                if (canopy_autumn_amount > 0.001) {
                    float lum = dot(albedo, vec3(0.24, 0.66, 0.10));
                    floor_base = mix(albedo, vec3(lum) * vec3(1.22, 0.76, 0.30),
                        0.50 * canopy_autumn_amount * (1.0 - needles));
                } else if (canopy_winter_amount > 0.001) {
                    float grey = dot(albedo, vec3(0.30, 0.55, 0.15));
                    floor_base = mix(albedo, vec3(grey) * vec3(1.12, 1.02, 0.90),
                        0.78 * canopy_winter_amount * (1.0 - needles));
                }
                vec3 floor_shaded = floor_base * floor_tint * dapple;
                if (canopy_night_desat > 0.001 || canopy_night_gain < 0.999) {
                    float fl_lum = dot(floor_shaded, vec3(0.24, 0.66, 0.10));
                    floor_shaded = mix(floor_shaded, vec3(fl_lum), canopy_night_desat) * canopy_night_tint * canopy_night_gain;
                }
                albedo = mix(albedo, floor_shaded, under_w);
                canopy_edge = max(canopy_edge, under_w);
            }
        }
    }

    // Crown detail replaces ground grain inside resolved stands. When the pixel
    // spans several noise cells, use the noise's mean instead of aliasing it.
    // Legacy scalar value_noise path stays intact when --no-ground-detail disables the atlas.
    if (ground_detail_enabled < 0.5 && crown_grain < 1.0) {
        float ground_footprint2 = max(dot(dx, dx), dot(dy, dy));
        float macro_weight = 1.0 - smoothstep(1.0, 16.0, ground_footprint2);
        float fine_weight = 1.0 - smoothstep(0.025, 0.35, ground_footprint2);
        float grain = 0.0;
        if (macro_weight > 0.0)
            grain += (value_noise(world_pos.xz * 0.25) - 0.5) * 0.10 * macro_weight;
        if (fine_weight > 0.0)
            grain += (value_noise(world_pos.xz * 1.7) - 0.5) * 0.04 * fine_weight;
        albedo *= 1.0 + grain * (1.0 - crown_grain);
    }

    // The height-derived landcover marks a -5 m polder as water. The mask
    // restores dry land and forces the 1944 IJsselmeer back to water.
    float mask_land = 0.0;
    float mask_water = 0.0;
    if (mask_enabled > 0.5) {
        vec2 mask_uv = (source_pos - mask_rect.xy) / mask_rect.zw;
        float mask_inside = step(0.0, mask_uv.x) * step(mask_uv.x, 1.0)
            * step(0.0, mask_uv.y) * step(mask_uv.y, 1.0);
        vec3 mask = texture(mask_tex, clamp(mask_uv, vec2(0.0), vec2(1.0))).rgb
            * mask_inside;
        mask_land = step(0.5, mask.r);
        mask_water = step(0.5, mask.g);
    }

    // Inland water and sea: cool tint, animated normal, low roughness.
    float water = smoothstep(0.20, 0.75, landcover.r);
    if (inland_enabled) {
        vec2 uv_inland = (source_pos - inland_rect.xy) / inland_rect.zw;
        if (all(greaterThanEqual(uv_inland, vec2(0.0))) && all(lessThan(uv_inland, vec2(1.0)))) {
            mask_land = max(mask_land, texture(inland_tex, uv_inland).r);
        }
    }
    water = max(water * (1.0 - mask_land), mask_water);
    albedo = mix(albedo, albedo * vec3(0.30, 0.55, 0.75), water * 0.75);
    if (water <= 0.01 && dot(crown_slope, crown_slope) > 0.0) {
        vec3 slope = (VIEW_MATRIX * vec4(crown_slope.x, 0.0, crown_slope.y, 0.0)).xyz;
        NORMAL = normalize(NORMAL + slope);
    }
    if (water > 0.01) {
        vec2 p = world_pos.xz;
        float h1 = value_noise(p * 0.015 + vec2(TIME * 0.020, 0.0));
        float h2 = value_noise(p * 0.037 - vec2(0.0, TIME * 0.017));
        vec2 grad = vec2(h1 - h2, h2 - h1) * water_wave_strength;
        vec3 water_normal = normalize(world_normal + vec3(grad.x, 0.0, grad.y));
        NORMAL = normalize((VIEW_MATRIX * vec4(water_normal, 0.0)).xyz);
        ROUGHNESS = mix(ROUGHNESS, 0.06, water);
        SPECULAR = mix(SPECULAR, 0.65, water);
    }

    // Damp coastal / inland water fringe darkening and wet specular transition inside 3.5 km.
    if (water > 0.02 && water < 0.72) {
        float coast_dist = length(world_pos - CAMERA_POSITION_WORLD);
        if (coast_dist < 3500.0) {
            float damp_coast = smoothstep(0.02, 0.30, water) * (1.0 - smoothstep(0.45, 0.72, water))
                * (1.0 - smoothstep(2000.0, 3500.0, coast_dist));
            albedo = mix(albedo, albedo * vec3(0.72, 0.70, 0.64), damp_coast * 0.45);
            ROUGHNESS = mix(ROUGHNESS, 0.45, damp_coast * 0.55);
        }
    }

    float fresnel = pow(1.0 - clamp(dot(normalize(NORMAL), normalize(-VERTEX)), 0.0, 1.0), 4.0);
    albedo = mix(albedo, vec3(0.48, 0.60, 0.70), fresnel * water * 0.55);


    // Vegetation: restrained green push (ADR-0025 / Spec 0043).
    albedo = mix(albedo, albedo * vec3(0.95, 1.04, 0.91), landcover.g * 0.12);
    // Bare soil / urban: slightly desaturate.
    float grey = dot(albedo, vec3(0.299, 0.587, 0.114));
    albedo = mix(albedo, vec3(grey), landcover.b * 0.22);

    // Sliding 7x7 ground surface mask lookup (Spec 0045 Milestone B2):
    // R = building footprint + 8 m contact-AO, G = urban lot/courtyard,
    // B = road/rail verge, A = industrial/railyard subtype.
    vec4 gm = vec4(0.0);
    float gm_fade = 0.0;
    plan_w *= 1.0 - smoothstep(0.05, 0.60, water);
    float town = 0.0; // share of built-up ground in about 120 m around this place
    if (ground_mask_enabled > 0.5) {
        vec2 gm_pos = (source_pos + ground_mask_origin) * vec2(1.0, -1.0) / max(ground_mask_cell_size, 1.0);
        vec2 gm_dx = dFdx(gm_pos);
        vec2 gm_dy = dFdy(gm_pos);
        vec3 gm_to_cam = world_pos - CAMERA_POSITION_WORLD;
        float gm_dist2 = dot(gm_to_cam, gm_to_cam);
        if (gm_dist2 < 51840000.0 && water < 0.90) {
            vec2 gm_page = floor(gm_pos);
            vec2 gm_off = gm_page - ground_mask_first_cell;
            if (all(greaterThanEqual(gm_off, vec2(0.0))) && all(lessThan(gm_off, vec2(7.0)))) {
                ivec2 gm_slot = ivec2(mod(gm_page, vec2(7.0)));
                if (texelFetch(ground_mask_lookup, gm_slot, 0).r > 0.5) {
                    vec2 gm_uv = clamp(fract(gm_pos), vec2(0.5 / 512.0), vec2(511.5 / 512.0));
                    gm = textureGrad(ground_mask_pages, vec3(gm_uv, float(gm_slot.x + gm_slot.y * 7)),
                        gm_dx, gm_dy);
                    if (plan_w < 0.5)
                        town = textureLod(ground_mask_pages, vec3(gm_uv, float(gm_slot.x + gm_slot.y * 7)), 5.0).g;
                    float gm_dist = sqrt(gm_dist2);
                    gm_fade = (1.0 - smoothstep(4200.0, 7200.0, gm_dist))
                        * (1.0 - smoothstep(0.05, 0.85, water))
                        * (1.0 - crown_grain * 0.85)
                        * mix(1.0, 0.45, canopy_winter_amount);
                }
            }
        }
    }
    float bldg_ao = gm.r * gm_fade;
    float urban_lot = gm.g * gm_fade;
    float road_verge = gm.b * gm_fade;
    float urban_ind = gm.a;

    if (urban_lot > 0.03 && plan_w < 0.99) {
        // Suppress bright neutral Sentinel-2 modern roofs/concrete aprons under 1940s towns,
        // while guarding airfield runways inside local_weight.
        vec3 u_srgb = sqrt(max(albedo, vec3(0.0)));
        float u_luma = dot(u_srgb, vec3(0.299, 0.587, 0.114));
        float u_max = max(u_srgb.r, max(u_srgb.g, u_srgb.b));
        float u_min = min(u_srgb.r, min(u_srgb.g, u_srgb.b));
        float u_sat = (u_max - u_min) / max(u_max, 0.001);
        float ghost = smoothstep(0.03, 0.35, urban_lot)
            * smoothstep(0.24, 0.42, u_luma)
            * (1.0 - smoothstep(0.20, 0.38, u_sat))
            * (1.0 - local_weight * 0.85);
        if (ghost > 0.002) {
            float cur_lin = max(dot(albedo, vec3(0.2126, 0.7152, 0.0722)), 0.001);
            float tgt_lin = mix(cur_lin, 0.105, 0.72);
            vec3 suppressed = albedo * (tgt_lin / cur_lin);
            vec3 stone_muted = vec3(dot(suppressed, vec3(0.35))) * vec3(1.02, 0.97, 0.90);
            albedo = mix(albedo, mix(suppressed, stone_muted, 0.30), ghost);
        }
    }

    albedo = mix(albedo, plan, plan_w);
    float plan_green = smoothstep(0.0, 0.03, plan.g - max(plan.r, plan.b) * 0.96) * plan_w;

    // European summer biome micro-detail atlas (ADR-0025 / Spec 0043 + 0045):
    // 3-octave world-locked sampling (6.4 m close, 32 m near, 136.5 m mid) out to 5.5 km
    // (normals to 3.2 km), plus a 1-tap 682.7 m rotated midground macro breakup (1.2-14 km)
    // with urban lot slices (8, 9), road verges (7), and rotated per-parcel arable furrows.
    float gd_roughness = 0.90;
    float gd_rough_w = 0.0;
    if (ground_detail_enabled > 0.5 && crown_grain < 0.99 && water < 0.95 && canopy_edge <= 0.90) {
        vec3 gd_to_cam = world_pos - CAMERA_POSITION_WORLD;
        float gd_cam_dist2 = dot(gd_to_cam, gd_to_cam);
        if (gd_cam_dist2 < 196000000.0) {
            float gd_cam_dist = sqrt(gd_cam_dist2);
            float gd_fp2 = min(dot(dx, dx), dot(dy, dy));
            float close_w = (1.0 - smoothstep(0.015, 0.22, gd_fp2))
                * (1.0 - smoothstep(140.0, 360.0, gd_cam_dist));
            float near_w = (1.0 - smoothstep(0.18, 3.6, gd_fp2))
                * (1.0 - smoothstep(900.0, 2200.0, gd_cam_dist));
            float mid_w = (1.0 - smoothstep(6.0, 64.0, gd_fp2))
                * (plan_w > 0.5 ? 1.0 - smoothstep(900.0, 1800.0, gd_cam_dist)
                    : 1.0 - smoothstep(2600.0, 5500.0, gd_cam_dist));
            float oct_fade = max(near_w, mid_w);
            float macro_w = plan_w > 0.5 ? 0.0 : smoothstep(450.0, 1400.0, gd_cam_dist)
                * (1.0 - smoothstep(8500.0, 14000.0, gd_cam_dist))
                * (1.0 - smoothstep(25.0, 480.0, gd_fp2));
            if (max(oct_fade, macro_w) > 0.005) {
                vec3 gd_nw = normalize(world_normal);
                vec3 gd_up = globe_grid.z > 0.5
                    ? normalize(vec3(world_pos.x / EARTH_RADIUS, 1.0, world_pos.z / EARTH_RADIUS))
                    : vec3(0.0, 1.0, 0.0);
                float gd_slope_cos = clamp(dot(gd_nw, gd_up), 0.0, 1.0);
                float gd_sin_slope = sqrt(max(0.0, 1.0 - gd_slope_cos * gd_slope_cos));
                float gd_elev_m = globe_grid.z > 0.5
                    ? world_pos.y + dot(world_pos, world_pos) / (2.0 * EARTH_RADIUS)
                    : world_pos.y;
                // geographic_pos.y is -latitude in --globe mode (GlobeRender.cs); negate to get +latitude.
                float gd_lat = geo_photo
                    ? -geographic_pos.y
                    : 49.17 + ((map_rect.y + 0.5 * map_rect.w) - source_pos.y) * (1.0 / 111320.0);
                float gd_lon = geo_photo
                    ? geographic_pos.x
                    : -0.37 + (source_pos.x - (map_rect.x + 0.5 * map_rect.z))
                        / (111320.0 * max(cos(radians(gd_lat)), 0.1));

                // Perceptual sRGB metrics of the underlying Sentinel-2 / base orthophoto.
                vec3 p_srgb = sqrt(max(photo, vec3(0.0)));
                float p_luma = dot(p_srgb, vec3(0.299, 0.587, 0.114));
                float p_max = max(p_srgb.r, max(p_srgb.g, p_srgb.b));
                float p_min = min(p_srgb.r, min(p_srgb.g, p_srgb.b));
                float p_sat = (p_max - p_min) / max(p_max, 0.001);
                float p_green = p_srgb.g - max(p_srgb.r, p_srgb.b);
                float p_warm = p_srgb.r - p_srgb.b;

                // Smooth biome weights across the 8 European slices:
                // 0: temperate_pasture, 1: arable_furrows, 2: bocage_verge,
                // 3: forest_floor_temperate, 4: alpine_meadow_scree, 5: mediterranean_dry,
                // 6: coastal_dune_marsh, 7: rural_soil_track.
                float flat_fac = 1.0 - smoothstep(0.14, 0.30, gd_sin_slope);
                float lush_green = smoothstep(-0.004, 0.055, p_green);
                float dark_wood_photo = (1.0 - smoothstep(0.24, 0.42, p_luma)) * smoothstep(-0.01, 0.03, p_green);
                float alpine_fac = max(smoothstep(650.0, 1350.0, gd_elev_m),
                    smoothstep(0.24, 0.48, gd_sin_slope) * smoothstep(260.0, 680.0, gd_elev_m));
                float med_lat = 1.0 - smoothstep(43.2, 45.6, gd_lat);
                float med_dry = smoothstep(0.02, 0.14, p_warm) * (1.0 - smoothstep(0.025, 0.075, p_green));
                // Arid North Africa / Sahara desert mask (strictly 0.0 north of 37.6 N).
                float arid_lat = 1.0 - smoothstep(36.8, 37.6, gd_lat);
                float desert_sand = arid_lat
                    * (1.0 - smoothstep(-0.004, 0.018, p_green))
                    * smoothstep(0.055, 0.135, p_warm)
                    * smoothstep(0.38, 0.54, p_luma);
                float coast_elev = (1.0 - smoothstep(4.0, 18.0, gd_elev_m)) * flat_fac;
                float coast_sand = (1.0 - smoothstep(0.015, 0.06, p_green))
                    * smoothstep(0.32, 0.62, p_luma) * (1.0 - smoothstep(0.18, 0.34, p_sat));

                float w0 = (0.30 + 0.85 * lush_green * smoothstep(0.28, 0.56, p_luma) * flat_fac)
                    * (1.0 - 0.85 * desert_sand);
                float w1 = (0.18 + 0.92 * smoothstep(0.03, 0.16, p_warm) * smoothstep(0.30, 0.62, p_luma))
                    * flat_fac * (1.0 - 0.65 * canopy_edge) * (1.0 - 0.90 * desert_sand);
                float w2 = (0.20 + 0.70 * lush_green * (1.0 - smoothstep(0.38, 0.58, p_luma)))
                    * (1.0 - 0.55 * med_lat) * (1.0 - desert_sand);
                float w3 = max(canopy_edge * 1.45, dark_wood_photo * 0.95);
                float w4 = alpine_fac * 1.65;
                float w5 = med_lat * (0.55 + 1.15 * med_dry) * (1.0 - 0.60 * alpine_fac)
                    + desert_sand * 0.95;
                float w6 = max(max(coast_elev * coast_sand * 1.35, smoothstep(0.02, 0.35, water) * 0.95),
                    desert_sand * 1.55);
                float w7 = max(landcover.b * 1.25,
                    (1.0 - smoothstep(0.0, 0.03, p_green)) * (1.0 - smoothstep(0.10, 0.24, p_sat))
                    * smoothstep(0.25, 0.58, p_luma) * flat_fac * 0.85)
                    + road_verge * 1.45 * (1.0 - urban_lot * 0.65);
                float w8 = urban_lot * (1.0 - urban_ind * 0.85) * 2.25;
                float w9 = urban_lot * urban_ind * 2.40;

                // Select top-2 dominant biome slices in registers (zero dynamic array indexing).
                int idx0 = 0; float top0 = w0;
                int idx1 = 1; float top1 = w1;
                if (top1 > top0) { idx0 = 1; top0 = w1; idx1 = 0; top1 = w0; }
                if (w2 > top0) { idx1 = idx0; top1 = top0; idx0 = 2; top0 = w2; }
                else if (w2 > top1) { idx1 = 2; top1 = w2; }
                if (w3 > top0) { idx1 = idx0; top1 = top0; idx0 = 3; top0 = w3; }
                else if (w3 > top1) { idx1 = 3; top1 = w3; }
                if (w4 > top0) { idx1 = idx0; top1 = top0; idx0 = 4; top0 = w4; }
                else if (w4 > top1) { idx1 = 4; top1 = w4; }
                if (w5 > top0) { idx1 = idx0; top1 = top0; idx0 = 5; top0 = w5; }
                else if (w5 > top1) { idx1 = 5; top1 = w5; }
                if (w6 > top0) { idx1 = idx0; top1 = top0; idx0 = 6; top0 = w6; }
                else if (w6 > top1) { idx1 = 6; top1 = w6; }
                if (w7 > top0) { idx1 = idx0; top1 = top0; idx0 = 7; top0 = w7; }
                else if (w7 > top1) { idx1 = 7; top1 = w7; }
                if (w8 > top0) { idx1 = idx0; top1 = top0; idx0 = 8; top0 = w8; }
                else if (w8 > top1) { idx1 = 8; top1 = w8; }
                if (w9 > top0) { idx1 = idx0; top1 = top0; idx0 = 9; top0 = w9; }
                else if (w9 > top1) { idx1 = 9; top1 = w9; }

                float w_sum = max(top0 + top1, 0.0001);
                float r1 = top1 / w_sum;
                float blend1 = r1 > 0.15 ? smoothstep(0.15, 0.50, r1) * 0.5 : 0.0;

                vec2 det_xz = source_pos + ground_detail_origin_wrap;

                // Attenuate cleanly on snowfields, winter snow cover, water edges, night,
                // resolved forest crowns, and bright neutral concrete runways inside local_tex.
                float gd_snow = smoothstep(0.62, 0.78, p_luma)
                    * (1.0 - smoothstep(0.14, 0.26, p_sat))
                    * smoothstep(1100.0, 1850.0, gd_elev_m);
                float runway_guard = local_weight
                    * smoothstep(0.45, 0.68, p_luma)
                    * (1.0 - smoothstep(0.06, 0.15, p_sat));
                float local_scale = mix(1.0, 0.68, local_weight) * (1.0 - runway_guard * 0.75);
                local_scale = mix(local_scale, 1.0 - runway_guard * 0.75,
                    smoothstep(0.10, 0.50, urban_lot) * 0.65);
                float env_scale = (1.0 - crown_grain)
                    * (1.0 - smoothstep(0.05, 0.85, water))
                    * (1.0 - gd_snow * 0.72)
                    * mix(1.0, 0.55, canopy_winter_amount)
                    * mix(1.0, 0.65, canopy_night_desat)
                    * local_scale;

                // Farmland (terrain_fields.gdshaderinc): not in towns and their parks, woods, on slopes or shores.
                if (plan_w > 0.5) {
                    // The plan has the pattern; the detail layer only adds grain.
                    idx0 = plan_green > 0.5 ? 0 : 8;
                    blend1 = 0.0;
                }
                env_scale *= 1.0 - 0.62 * plan_w * (1.0 - 0.5 * plan_green);
                float field_far = 1.0 - smoothstep(6500.0, 11000.0, gd_cam_dist);
                float field_w = field_far * (1.0 - plan_w)
                    * (1.0 - arid_lat)
                    * (1.0 - smoothstep(0.07, 0.22, town))
                    * (1.0 - smoothstep(0.10, 0.22, canopy_edge))
                    * (1.0 - smoothstep(0.02, 0.12, water))
                    * (1.0 - smoothstep(0.17, 0.26, gd_sin_slope))
                    * (1.0 - smoothstep(520.0, 720.0, gd_elev_m))
                    * (1.0 - clamp(w6 * 1.4, 0.0, 1.0))
                    * (1.0 - runway_guard);
                if (field_w > 0.02)
                    field_w *= 1.0 - field_gap();
                bool on_field = field_w > 0.02;
                vec2 det_xz_use = det_xz;
                bool field_turned = false;
                float field_edge = 0.0;
                float field_rough = 0.0;
                vec3 field_nrm_pert = vec3(0.0);
                if (on_field) {
                    // Bocage: small fields and a hedge on every line (matches FieldBocageModel.ComputeBocageSmallFactor).
                    float small = smoothstep(-2.8, -2.2, gd_lon) * (1.0 - smoothstep(0.10, 0.50, gd_lon))
                        * smoothstep(47.9, 48.3, gd_lat) * (1.0 - smoothstep(49.7, 50.0, gd_lat));
                    float hedge_h = mix(2.7, 4.6, small);
                    vec2 flat_sun = atmo_sun.xz / max(length(atmo_sun.xz), 0.001);
                    float shadow_m = atmo_sun.y > 0.02
                        ? min(hedge_h * length(atmo_sun.xz) / atmo_sun.y, 34.0) : 0.0;
                    Field fd = field_at(det_xz, small, flat_sun, shadow_m);
                    vec3 seen = field_photo(fd.centre);
                    float worked;
                    vec3 crop = field_crop(fd.id, seen, worked);
                    float pixel = sqrt(max(min(gd_fp2, 40000.0), 0.0001));

                    // Work leaves crisp crop/plough stripes along the field and across the headland.
                    float furrow_w = 0.0;
                    float furrow_phase = 0.0;
                    if (worked > 0.5 && pixel < 9.0) {
                        float across = fd.edge_m < 9.5 ? fd.edge_m : fd.along.y;
                        furrow_phase = across * (6.2831853 / 8.5);
                        float beds = 0.5 + 0.5 * cos(furrow_phase);
                        furrow_w = 1.0 - smoothstep(2.2, 9.0, pixel);
                        crop *= 1.0 + (beds - 0.5) * (worked > 1.5 ? 0.24 : 0.14) * furrow_w;
                        // Subtle darker headland turn band right inside the hedge bank.
                        float headland = (1.0 - smoothstep(3.0, 9.5, fd.edge_m)) * smoothstep(1.2, 3.2, fd.edge_m);
                        crop *= mix(1.0, 0.91, headland * furrow_w);
                    }
                    // Uneven growth: what the photograph shows inside the field, and patches of 40 m.
                    vec3 inside = clamp(photo / max(seen, vec3(0.01)), vec3(0.58), vec3(1.62));
                    crop *= mix(vec3(1.0), inside, 0.30)
                        * (1.0 + 0.18 * (field_noise(det_xz / 40.0, 256.0, 5.0) - 0.5));

                    // Lumpy 3D hedgerow bank or grass balk, interrupted cleanly at deterministic farm gates.
                    float ragged = fd.lump;
                    float half_w = fd.hedge > 0.5 ? mix(1.7, 3.4, small) * (0.58 + 0.84 * ragged) : 0.85;
                    float line = (1.0 - smoothstep(half_w - 0.45 * pixel, half_w + 0.55 * pixel + 0.25, fd.edge_m))
                        * clamp(2.0 * half_w / max(pixel, 0.5), 0.0, 1.0);
                    float gate_open = fd.gate * (1.0 - smoothstep(half_w + 1.5, half_w + 4.5, fd.edge_m));
                    line *= 1.0 - fd.gate * 0.95;

                    // Calibrated matte European bocage foliage matching 3D hedgerow meshes (<= 3% delta).
                    vec3 leaf = fd.hedge > 0.5
                        ? mix(vec3(0.032, 0.054, 0.017), vec3(0.076, 0.110, 0.036), ragged)
                        : vec3(0.095, 0.112, 0.044);
                    // Worn earthy mud/track patch through open farm gates.
                    if (gate_open > 0.02) {
                        vec3 gate_soil = vec3(0.115, 0.092, 0.062) * (0.85 + 0.30 * ragged);
                        crop = mix(crop, gate_soil, gate_open * 0.72);
                    }

                    // Physical directional cast shadows from ragged hedgerow ridge + emergent trees:
                    // block direct sunlight (terrain_sun_occ -> cool sky ambient fill) + subtle base AO skirt.
                    float raw_shadow = max(fd.shade, fd.tree_shade * 0.94)
                        * clamp(max(shadow_m, 1.5) / max(pixel, 0.5), 0.0, 1.0) * (1.0 - line);
                    float shadow_handoff = field_3d_trees_active > 0.5
                        ? mix(0.62, 1.0, smoothstep(340.0, 480.0, gd_cam_dist)) : 1.0;
                    float eff_shadow = raw_shadow * shadow_handoff;
                    float skirt_ao = fd.hedge * (1.0 - fd.gate)
                        * (1.0 - smoothstep(half_w * 0.7, half_w + 3.2, fd.edge_m)) * (1.0 - line);
                    crop *= (1.0 - 0.24 * eff_shadow) * (1.0 - 0.22 * skirt_ao);
                    terrain_sun_occ *= 1.0 - 0.84 * eff_shadow * field_w * env_scale;

                    // Darken hedge flanks gently near base and brighten sunlit crest slightly.
                    float flank_u = clamp(fd.edge_m / max(half_w, 0.5), 0.0, 1.0);
                    vec3 hedge_col = leaf * mix(1.08, 0.74, flank_u * flank_u);
                    crop = mix(crop, hedge_col, line);

                    // Emergent hedgerow tree crowns fade in smoothly past Tier B 3D hedgerow trees (1.45-1.95 km)
                    // or from 250-700 m when 3D field trees are inactive.
                    float tree_fade_start = field_3d_trees_active > 0.5 ? 1450.0 : 250.0;
                    float tree_fade_end = field_3d_trees_active > 0.5 ? 1950.0 : 700.0;
                    float tree = (1.0 - smoothstep(-0.6, 0.4 * pixel + 0.5, fd.tree))
                        * smoothstep(tree_fade_start, tree_fade_end, gd_cam_dist);
                    if (tree > 0.005) {
                        vec3 crown_col = mix(vec3(0.022, 0.039, 0.013), vec3(0.058, 0.084, 0.026),
                            smoothstep(-0.8, -3.8, fd.tree) * (0.42 + 0.58 * ragged));
                        crop = mix(crop, crown_col, tree);
                    }

                    // Distance- & pixel-gated 3D hedgerow ridge, tree-dome & furrow normal perturbation
                    // (strictly inside 3.6 km & pixel < 5.5 m to keep Ultra normal-roughness pre-pass lean).
                    float relief_fade = (1.0 - smoothstep(2200.0, 3600.0, gd_cam_dist))
                        * (1.0 - smoothstep(3.2, 5.5, pixel)) * field_w * env_scale;
                    if (relief_fade > 0.01) {
                        if (line > 0.02 && fd.hedge > 0.5) {
                            float ridge_slope = sin(flank_u * 1.42) * 0.92;
                            vec3 bush_n = crown_noise(det_xz / 5.5);
                            vec2 lump_tilt = bush_n.yz * 0.62;
                            vec2 h_xz = fd.hedge_dir * ridge_slope + lump_tilt;
                            field_nrm_pert += vec3(h_xz.x, 0.0, h_xz.y) * (line * relief_fade);
                        }
                        if (tree > 0.02) {
                            vec2 t_xz = clamp(fd.tree_dir, vec2(-1.0), vec2(1.0)) * 0.85;
                            field_nrm_pert += vec3(t_xz.x, 0.0, t_xz.y) * (tree * relief_fade);
                        }
                        if (furrow_w > 0.02 && gd_cam_dist < 900.0 && line < 0.5) {
                            float fur_fade = (1.0 - smoothstep(450.0, 900.0, gd_cam_dist)) * furrow_w;
                            float f_slope = -sin(furrow_phase) * (worked > 1.5 ? 0.20 : 0.11) * fur_fade * (1.0 - line);
                            vec2 f_dir = fd.turned ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
                            field_nrm_pert += vec3(f_dir.x, 0.0, f_dir.y) * (f_slope * relief_fade);
                        }
                    }

                    crop = mix(crop, vec3(0.082, 0.102, 0.040), smoothstep(0.10, 0.55, road_verge)); // grass along roads
                    albedo = mix(albedo, crop, field_w * env_scale);
                    idx0 = worked > 0.5 ? 1 : 0;
                    if (line > 0.5)
                        idx0 = 2;
                    blend1 *= 1.0 - field_w;
                    det_xz_use = fd.along;
                    field_turned = !fd.turned;
                    field_edge = max(line, tree);
                    field_rough = field_w;
                }

                if (oct_fade > 0.005) {
                    const float GD_S_CLOSE = 1.0 / 6.4; // 1,600 exact cycles per 10,240 m wrap
                    const float GD_S_NEAR = 1.0 / 32.0;
                    const float GD_S_MID = 75.0 / 10240.0; // 136.533 m exact wrap period
                    const mat2 GD_ROT_MID = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)); // exact 36.87 deg

                    vec2 dx_use = field_turned ? dx.yx : dx;
                    vec2 dy_use = field_turned ? dy.yx : dy;

                    vec2 uv_n0 = det_xz_use * GD_S_NEAR;
                    vec2 dx_n0 = dx_use * GD_S_NEAR;
                    vec2 dy_n0 = dy_use * GD_S_NEAR;
                    vec2 uv_m0 = (GD_ROT_MID * det_xz_use) * GD_S_MID;
                    vec2 dx_m0 = (GD_ROT_MID * dx_use) * GD_S_MID;
                    vec2 dy_m0 = (GD_ROT_MID * dy_use) * GD_S_MID;

                    bool gd_normals = gd_cam_dist < (plan_w > 0.5 ? 600.0 : 3200.0);
                    vec4 det_val;
                    vec2 pert_xz;
                    sample_ground_detail_slice(idx0, uv_n0, dx_n0, dy_n0, uv_m0, dx_m0, dy_m0,
                        near_w, mid_w, gd_normals, det_val, pert_xz);
                    if (close_w > 0.01) {
                        vec2 uv_c = det_xz_use * GD_S_CLOSE;
                        vec4 det_c = textureGrad(ground_detail_albedo_arr, vec3(uv_c, float(idx0)),
                            dx_use * GD_S_CLOSE, dy_use * GD_S_CLOSE);
                        vec3 rgb_c = clamp(det_val.rgb + (det_c.rgb - vec3(0.5)) * (0.68 * close_w), vec3(0.0), vec3(1.0));
                        det_val = vec4(rgb_c, mix(det_val.a, det_c.a, close_w * 0.45));
                        if (gd_normals) {
                            vec2 tc = textureGrad(ground_detail_normal_arr, vec3(uv_c, float(idx0)),
                                dx_use * GD_S_CLOSE, dy_use * GD_S_CLOSE).rg * 2.0 - 1.0;
                            pert_xz += tc * (0.58 * close_w);
                        }
                    }
                    if (field_turned)
                        pert_xz = pert_xz.yx;
                    if (blend1 > 0.08 && gd_cam_dist < 2200.0) {
                        vec2 uv_n = det_xz * GD_S_NEAR;
                        vec2 dx_n = dx * GD_S_NEAR;
                        vec2 dy_n = dy * GD_S_NEAR;
                        vec2 uv_m = (GD_ROT_MID * det_xz) * GD_S_MID;
                        vec2 dx_m = (GD_ROT_MID * dx) * GD_S_MID;
                        vec2 dy_m = (GD_ROT_MID * dy) * GD_S_MID;
                        vec4 det_b;
                        vec2 pert_b;
                        sample_ground_detail_slice(idx1, uv_n, dx_n, dy_n, uv_m, dx_m, dy_m,
                            near_w, mid_w, false, det_b, pert_b);
                        det_val = mix(det_val, det_b, blend1);
                    }

                    float micro_strength = oct_fade * env_scale;
                    vec3 det_mod = clamp(
                        vec3(1.0) + (det_val.rgb - vec3(0.5)) * (2.0 * 1.35 * micro_strength),
                        vec3(0.42), vec3(1.62));
                    albedo *= det_mod;

                    gd_roughness = det_val.a;
                    gd_rough_w = micro_strength * 0.82;

                    vec3 gd_nrm_pert = vec3(pert_xz.x, 0.0, pert_xz.y) * (0.52 * micro_strength) + field_nrm_pert;
                    if (dot(gd_nrm_pert, gd_nrm_pert) > 0.00001) {
                        gd_nrm_pert -= gd_nw * dot(gd_nrm_pert, gd_nw);
                        NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(gd_nrm_pert, 0.0)).xyz);
                    }
                } else if (dot(field_nrm_pert, field_nrm_pert) > 0.00001) {
                    field_nrm_pert -= gd_nw * dot(field_nrm_pert, gd_nw);
                    NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(field_nrm_pert, 0.0)).xyz);
                }

                if (macro_w > 0.005) {
                    const float GD_S_MACRO = 15.0 / 10240.0; // ~682.67 m rotated wrap
                    const mat2 GD_ROT_MACRO = mat2(vec2(-0.6, 0.8), vec2(-0.8, -0.6));
                    vec2 uv_mac = (GD_ROT_MACRO * det_xz) * GD_S_MACRO;
                    vec4 mac_det = textureGrad(ground_detail_albedo_arr, vec3(uv_mac, float(idx0)),
                        (GD_ROT_MACRO * dx) * GD_S_MACRO, (GD_ROT_MACRO * dy) * GD_S_MACRO);
                    float mac_str = macro_w * env_scale;
                    albedo *= clamp(vec3(1.0) + (mac_det.rgb - vec3(0.5)) * (1.85 * mac_str),
                        vec3(0.78), vec3(1.22));
                    gd_roughness = mix(gd_roughness, mac_det.a, mac_str * 0.65);
                    gd_rough_w = max(gd_rough_w, mac_str * 0.55);
                }

                gd_roughness = mix(gd_roughness, 0.94, field_edge * field_rough);
            }
        }
    }

    if (road_verge > 0.02) {
        albedo = mix(albedo, albedo * vec3(0.86, 0.83, 0.78), road_verge * (1.0 - urban_lot * 0.55) * 0.35);
    }
    if (bldg_ao > 0.01) {
        albedo *= mix(1.0, 0.56, bldg_ao);
        gd_roughness = max(gd_roughness, mix(gd_roughness, 0.92, bldg_ao));
        gd_rough_w = max(gd_rough_w, bldg_ao * 0.65);
    }

    if (baked_lod_enabled > 0.5 && water < 0.90) {
        vec3 bl_to_cam = world_pos - CAMERA_POSITION_WORLD;
        float bl_dist2 = dot(bl_to_cam, bl_to_cam);
        if (bl_dist2 > 10240000.0 && bl_dist2 < 2704000000.0) { // 3.2 km .. 52 km
            vec2 bl_pos = (source_pos + baked_lod_origin) * vec2(1.0, -1.0) / max(baked_lod_cell_size, 1.0);
            vec2 bl_dx = dFdx(bl_pos);
            vec2 bl_dy = dFdy(bl_pos);
            vec2 bl_page = floor(bl_pos);
            vec2 bl_off = bl_page - baked_lod_first_cell;
            if (all(greaterThanEqual(bl_off, vec2(0.0))) && all(lessThan(bl_off, vec2(5.0)))) {
                ivec2 bl_slot = ivec2(mod(bl_page, vec2(5.0)));
                if (texelFetch(baked_lod_lookup, bl_slot, 0).r > 0.5) {
                    vec2 bl_uv = clamp(vec2(fract(bl_pos.x), 1.0 - fract(bl_pos.y)),
                        vec2(0.5 / 1024.0), vec2(1023.5 / 1024.0));
                    vec3 baked_col = textureGrad(baked_lod_pages,
                        vec3(bl_uv, float(bl_slot.x + bl_slot.y * 5)),
                        vec2(bl_dx.x, -bl_dx.y), vec2(bl_dy.x, -bl_dy.y)).rgb * vec3(1.14, 1.13, 1.04);
                    float bl_dist = sqrt(bl_dist2);
                    float bl_w = smoothstep(3800.0, 9500.0, bl_dist)
                        * (1.0 - smoothstep(32000.0, 50000.0, bl_dist))
                        * (1.0 - smoothstep(0.05, 0.85, water))
                        * (1.0 - crown_grain * 0.80);
                    albedo = mix(albedo, baked_col, bl_w);
                }
            }
        }
    }

    // Sample the pack's bank footprint on the actual terrain surface, so it
    // cannot float over, or be buried by, the coarser curved far mesh.
    if (river_mask_enabled) {
        vec2 map_pos = (source_pos + river_mask_origin) * vec2(1.0, -1.0) / 32000.0;
        vec2 grad_x = dFdx(map_pos) * (512.0 / 520.0);
        vec2 grad_y = dFdy(map_pos) * (512.0 / 520.0);
        vec2 page = floor(map_pos);
        vec2 page_offset = page - river_mask_first_page;
        if (all(greaterThanEqual(page_offset, vec2(0.0))) && all(lessThan(page_offset, vec2(14.0)))) {
            ivec2 slot = ivec2(mod(page, vec2(14.0)));
            if (texelFetch(river_mask_lookup, slot, 0).r > 0.5) {
                vec2 page_uv = (fract(map_pos) * 512.0 + 4.0) / 520.0;
                vec3 bank_uv = vec3(page_uv, float(slot.x + slot.y * 14));
                float channel = textureGrad(river_mask_pages, bank_uv, grad_x, grad_y).r;
                vec3 to_camera = CAMERA_POSITION_WORLD - world_pos;
                float horizontal = length(to_camera.xz);
                float far_blend = smoothstep(4000.0, 7800.0, horizontal);
                if (horizontal > 12000.0 && channel > 0.0 && channel < 0.64) {
                    // A roughly one-pixel footprint along the foreshortened
                    // axis, capped at 125 m on either bank. The shared apron
                    // covers both taps even at a page edge.
                    vec2 major = dot(grad_x, grad_x) > dot(grad_y, grad_y) ? grad_x : grad_y;
                    vec2 spread = major * min(0.55, (125.0 / 32500.0) / max(length(major), 0.000001));
                    float side_a = textureGrad(river_mask_pages, bank_uv + vec3(spread, 0.0), grad_x, grad_y).r;
                    float side_b = textureGrad(river_mask_pages, bank_uv - vec3(spread, 0.0), grad_x, grad_y).r;
                    channel = max(channel, max(side_a, side_b) * 0.58
                        * smoothstep(12000.0, 24000.0, horizontal));
                }
                if (channel > 0.0) {
                    // Damp wet-bank soil rim along river/reservoir edges inside 3.2 km.
                    if (horizontal < 3200.0 && channel < 0.85) {
                        float wet_bank = smoothstep(0.01, 0.28, channel)
                            * (1.0 - smoothstep(0.45, 0.85, channel))
                            * (1.0 - smoothstep(1600.0, 3200.0, horizontal));
                        albedo = mix(albedo, albedo * vec3(0.66, 0.64, 0.58), wet_bank * 0.55);
                        ROUGHNESS = mix(ROUGHNESS, 0.42, wet_bank * 0.65);
                    }
                    // The near underlay shades only dark, non-green-dominant
                    // photo pixels near a mapped bank, not the adjacent fields.
                    float photo_luma = dot(photo, vec3(0.299, 0.587, 0.114));
                    float photo_water = (1.0 - smoothstep(0.045, 0.11, photo_luma))
                        * (1.0 - smoothstep(0.012, 0.044, photo.g - photo.b));
                    if (far_blend < 1.0) {
                        albedo = mix(albedo, vec3(grey) * vec3(0.63, 0.76, 0.80),
                            photo_water * smoothstep(0.02, 0.35, channel) * 0.45 * (1.0 - far_blend));
                    }
                    float floor_weight = smoothstep(20000.0, 36000.0, horizontal);
                    // Pale, warm imagery (exposed sediment, fields) can sit at
                    // the same brightness as the fogged sheen. Keep a cooler
                    // hue and a little more partial coverage there, without
                    // expanding into texels with no mapped water.
                    float pale = smoothstep(0.035, 0.13, photo_luma)
                        * smoothstep(0.005, 0.048, photo.r - photo.b) * floor_weight;
                    float pixel_coverage = max(sqrt(channel),
                        (0.68 * floor_weight + 0.12 * pale) * smoothstep(0.006, 0.036, channel));
                    float amount = far_blend * pixel_coverage;
                    vec3 view_dir = normalize(to_camera);
                    vec3 up = globe_grid.z > 0.5
                        ? normalize(vec3(world_pos.x / EARTH_RADIUS, 1.0, world_pos.z / EARTH_RADIUS))
                        : normalize(vec3(-to_camera.x * curvature / EARTH_RADIUS,
                            1.0, -to_camera.z * curvature / EARTH_RADIUS));
                    float reflectance = river_fresnel(dot(up, view_dir));
                    vec3 reflected = reflect(-view_dir, up);
                    // Integrate unresolved ripples into a broad glint rather than
                    // aliasing the near normal maps across subpixel channels.
                    vec3 half_vector = normalize(view_dir + sun_direction);
                    float glint = pow(max(dot(up, half_vector), 0.0), 32.0) * 0.26;
                    vec3 body = vec3(0.018, 0.042, 0.049) + vec3(photo_luma * 0.06);
                    albedo = mix(albedo, body * (1.0 - reflectance), amount);
                    vec3 sky = river_sky(reflected) * (1.0 + 0.10 * floor_weight)
                        * mix(vec3(1.0), vec3(0.84, 1.02, 1.18), max(pale, floor_weight * 0.40));
                    EMISSION = amount * (sky * reflectance * mix(0.85, 1.00, floor_weight)
                        + sun_color * glint * sun_energy);
                    ROUGHNESS = mix(ROUGHNESS, 0.45, amount);
                }
            }
        }
    }

#ifdef TERRAIN_ROCK_SURFACE
    // Step 1 & 2: Per-pixel rock / scree / snow-ledge mask and layered triplanar rock material.
    // Lowland chunks (rock_chunk_enable == 0) and flat low pixels early-out at ~0 cost.
    float rock_mask = 0.0;
    float scree_mask = 0.0;
    float snow_mask = 0.0;
    float rock_veg_green = 0.0;
    float rock_forest_mask = canopy_edge;
    float rock_roughness = ROUGHNESS;
    float rock_rough_w = 0.0;
    if (rock_chunk_enable > 0.5) {
        vec3 n_w = normalize(world_normal);
        vec3 up_w = globe_grid.z > 0.5
            ? normalize(vec3(world_pos.x / EARTH_RADIUS, 1.0, world_pos.z / EARTH_RADIUS))
            : vec3(0.0, 1.0, 0.0);
        float slope_cos = clamp(dot(n_w, up_w), 0.0, 1.0);
        // Compute screen-space curvature & 3D rock gradients in uniform chunk-level control flow.
        vec3 dndx = dFdx(n_w);
        vec3 dndy = dFdy(n_w);
        vec2 rock_xz = source_pos + rock_origin_wrap;
        vec3 rock_pos = vec3(rock_xz.x, elev_m, rock_xz.y);
        vec3 rpx = dFdx(rock_pos);
        vec3 rpy = dFdy(rock_pos);
        // Fast scalar early-out for gentle lowlands (< 12.8 deg slope and < 1,200 m MSL,
        // relaxed inside coastal cliff corridors for far-ring Dover/Channel cliffs),
        // dense forested non-cliff slopes, or water.
        float cliff_cos_limit = coastal_cliff_count > 0 ? 0.994 : 0.975;
        if (water < 0.5 && !(canopy_edge > 0.96 && slope_cos > 0.75) && (slope_cos < cliff_cos_limit || elev_m > 1200.0)) {
            float sin_slope = sqrt(max(0.0, 1.0 - slope_cos * slope_cos));
            float cam_dist = length(world_pos - CAMERA_POSITION_WORLD);

            // Approximate perceptual sRGB from linear Sentinel-2 ortho for chroma/luma thresholds.
            vec3 p_srgb = sqrt(max(photo, vec3(0.0)));
            float p_luma = dot(p_srgb, vec3(0.299, 0.587, 0.114));
            float p_max = max(p_srgb.r, max(p_srgb.g, p_srgb.b));
            float p_min = min(p_srgb.r, min(p_srgb.g, p_srgb.b));
            float p_sat = (p_max - p_min) / max(p_max, 0.001);

            // True vegetation greenness: g - max(r, b) distinguishes green & olive alpine meadows
            // from bare granite/limestone (where r >= g).
            float true_green = p_srgb.g - max(p_srgb.r, p_srgb.b);
            rock_veg_green = smoothstep(0.006, 0.032, true_green);

            // Query OSM forest canopy if not already populated (e.g. below 450 m AGL).
            if (canopy_enabled > 0.5 && rock_forest_mask < 0.7) {
                if (forest_page_visible != 0) {
                    vec2 fm = forest_detail
                        ? forest_map
                        : (source_pos + forest_page_origin) * vec2(1.0, -1.0) / 16000.0;
                    vec2 pg = floor(fm);
                    if (all(lessThanEqual(abs(pg - forest_page_center), vec2(1.0)))) {
                        vec2 sl = mod(pg, vec2(3.0));
                        int ly = int(sl.x + sl.y * 3.0);
                        if ((forest_page_visible & (1 << ly)) != 0) {
                            float f_cov = textureLod(forest_pages, vec3(fract(fm), float(ly)), 0.0).r;
                            rock_forest_mask = max(rock_forest_mask, smoothstep(0.20, 0.75, f_cov));
                        }
                    }
                }
                if (rock_forest_mask < 0.25) {
                    vec4 c_far = sample_canopy_lod(source_pos);
                    rock_forest_mask = max(rock_forest_mask, smoothstep(0.08, 0.55, c_far.r));
                }
            }

            // Snow/glacier detected from bright neutral Sentinel-2 ortho above alpine snowline;
            // snow sits on gentle-to-moderate slopes (< 30 deg), breaks up on 30-48 deg ledges,
            // and sheds off vertical cliff faces (> 48 deg) to expose dark fractured bedrock.
            float snow_photo = smoothstep(0.62, 0.78, p_luma)
                * (1.0 - smoothstep(0.14, 0.26, p_sat))
                * smoothstep(1100.0, 1850.0, elev_m);
            float snow_slope_keep = 1.0 - smoothstep(0.50, 0.74, sin_slope); // 30..48 deg
            snow_mask = snow_photo * snow_slope_keep;
            float snow_shed_rock = snow_photo * (1.0 - snow_slope_keep);

            // Bare / grey-buff alpine ortho: non-green and low-to-moderate saturation.
            // Below 950 m, tight saturation (< 0.32) keeps warm heather/soil intact;
            // above 1,000 m (including northern summits like Ben Nevis 1,100-1,341 m),
            // admits weathered brown-grey granite/rhyolite scree and rock.
            float sat_cap = mix(0.32, 0.44, smoothstep(950.0, 2100.0, elev_m));
            float ortho_bare = (1.0 - rock_veg_green)
                * (1.0 - smoothstep(sat_cap - 0.14, sat_cap, p_sat))
                * (1.0 - snow_photo * 0.95);
            float alt_alpine = smoothstep(850.0, 2100.0, elev_m);

            // Screen-space geometric mean curvature: +convex ridge, -concave gully/footslope.
            // Fade out across 4.5..13 km so triangle-scale normal morphing does not jitter masks.
            float curv_raw = dot(dndx, rpx) / max(dot(rpx, rpx), 1e-3)
                + dot(dndy, rpy) / max(dot(rpy, rpy), 1e-3);
            float curv = clamp(curv_raw * 80.0, -1.0, 1.0)
                * (1.0 - smoothstep(4500.0, 13000.0, cam_dist));

            // Bedrock / cliff mask:
            float steep_rock = smoothstep(0.52, 0.72, sin_slope) * (0.08 + 0.92 * ortho_bare);
            float sheer_cliff = smoothstep(0.66, 0.81, sin_slope);
            float bare_rock = smoothstep(0.39, 0.58, sin_slope + max(curv, 0.0) * 0.06)
                * ortho_bare * (0.35 + 0.65 * alt_alpine);
            float high_ridge_rock = smoothstep(2100.0, 2900.0, elev_m) * ortho_bare
                * smoothstep(0.24, 0.44, sin_slope + max(curv, 0.0) * 0.10);

            float water_suppress = 1.0 - smoothstep(0.05, 0.35, water);
            float forest_keep = mix(1.0 - rock_forest_mask * 0.94, 1.0, sheer_cliff);
            float non_snow_rock = max(max(steep_rock, bare_rock), max(high_ridge_rock, sheer_cliff));
            float raw_rock = max(non_snow_rock * (1.0 - snow_mask), snow_shed_rock);
            rock_mask = clamp(raw_rock * forest_keep * water_suppress, 0.0, 1.0);

            // Scree / talus & alpine boulder-field mask: slope feet below cliffs (13..33 deg),
            // extending onto gentler bare non-green summit boulder fields above 1,050 m.
            float scree_lo = mix(0.22, 0.12, smoothstep(1050.0, 1350.0, elev_m));
            float scree_slope = smoothstep(scree_lo, scree_lo + 0.12, sin_slope)
                * (1.0 - smoothstep(0.46, 0.60, sin_slope));
            float scree_conc = 0.72 + 0.28 * smoothstep(0.35, -0.45, curv);
            scree_mask = clamp(scree_slope * scree_conc * ortho_bare
                * smoothstep(700.0, 1450.0, elev_m)
                * (1.0 - rock_forest_mask) * (1.0 - snow_mask)
                * (1.0 - rock_mask) * water_suppress, 0.0, 1.0);

            // Step 2 & 3: Layered triplanar rock, dipping strata, gullies, weathering, scree,
            // snow ledges, and multi-scale detail normals (preserving geomorphed normals).
            float rock_fp = sqrt(max(dot(rpx, rpx), dot(rpy, rpy)));
            float macro_fade = (1.0 - smoothstep(24.0, 130.0, rock_fp))
                * (1.0 - smoothstep(28000.0, 62000.0, cam_dist));
            // Mega-scale detail normal band (1,150 m tile) masks coarse 800..1,600 m far-ring
            // triangle normals over 10..65 km without shifting on ring boundaries.
            float mega_nrm_fade = smoothstep(7000.0, 16000.0, cam_dist)
                * (1.0 - smoothstep(46000.0, 74000.0, cam_dist))
                * (1.0 - smoothstep(75.0, 320.0, rock_fp));
            float any_rock_mat = max(max(rock_mask, scree_mask), snow_photo * smoothstep(0.32, 0.55, sin_slope));

            if (rock_textures_enabled > 0.5 && max(macro_fade, mega_nrm_fade) > 0.005 && any_rock_mat > 0.005) {
                float near_fade = (1.0 - smoothstep(2.0, 13.0, rock_fp))
                    * (1.0 - smoothstep(5000.0, 13000.0, cam_dist));
                vec3 tri_w = pow(max(abs(n_w) - 0.18, vec3(0.0)), vec3(4.0));
                tri_w /= max(tri_w.x + tri_w.y + tri_w.z, 0.0001);
                tri_w *= step(vec3(0.08), tri_w);
                tri_w /= max(tri_w.x + tri_w.y + tri_w.z, 0.0001);

                // Dipping, folded geological strata (tilted ~15 deg + 130 m tectonic fold so beds
                // cut organically across faces instead of horizontal contour stripes).
                float v_fp = max(abs(rpx.y), abs(rpy.y));
                float fold_a = value_noise(rock_xz * 0.0009);
                float fold_b = value_noise(rock_xz * 0.0031 + vec2(17.3, 41.7));
                float strata_warp = 0.26 * rock_xz.x - 0.18 * rock_xz.y
                    + 130.0 * (fold_a - 0.5) + 42.0 * (fold_b - 0.5);
                float sy = elev_m + strata_warp;
                float strata_vis = (0.35 + 0.65 * fold_b) * (1.0 - smoothstep(14000.0, 34000.0, cam_dist));
                float sb1 = sin(sy * (6.283185 / 88.0)) * (1.0 - smoothstep(12.0, 48.0, v_fp));
                float sb2 = sin(sy * (6.283185 / 26.0) + 1.3) * (1.0 - smoothstep(3.0, 13.0, v_fp));
                float sb3 = sin(sy * (6.283185 / 7.5) + 2.7) * (1.0 - smoothstep(0.9, 4.0, v_fp));
                float strata_shelf = 0.5 + 0.5 * (0.60 * sb1 + 0.40 * sb2);
                float strata_tone = 1.0 + (0.065 * sb1 + 0.05 * sb2 + 0.03 * sb3) * strata_vis;
                vec3 strata_tint = mix(vec3(0.96, 0.98, 1.02), vec3(1.04, 1.01, 0.96),
                    clamp(0.5 + 0.5 * sb1 * strata_vis, 0.0, 1.0));

                // Triplanar bedrock detail + normal at two non-harmonic scales (280 m macro + 52 m near),
                // fusing detail & normal taps per axis to minimize register pressure.
                const float S_MACRO = 1.0 / 280.0;
                const float S_NEAR = 1.0 / 52.0;
                const float S_MEGA = 1.0 / 1150.0;
                vec4 det;
                vec3 n_pert_macro;
                sample_triplanar_rock(rock_cliff_detail_tex, rock_cliff_normal_tex,
                    rock_pos, rpx, rpy, tri_w, n_w, S_MACRO, det, n_pert_macro);
                vec3 n_pert_near = vec3(0.0);
                if (near_fade > 0.01) {
                    vec4 det_n;
                    sample_triplanar_rock(rock_cliff_detail_tex, rock_cliff_normal_tex,
                        rock_pos + vec3(137.0, 29.0, 83.0), rpx, rpy, tri_w, n_w, S_NEAR,
                        det_n, n_pert_near);
                    det = mix(det, 0.46 * det + 0.54 * det_n, near_fade);
                }
                float macro_patch = 0.84 + 0.32 * value_noise(rock_xz * 0.0018 + vec2(elev_m * 0.0012, 5.1));

                // Refine snow-rock boundary using fractured crag height + couloir pockets + subtle dipping
                // ledges so snow catches in gullies & irregular shelves rather than horizontal rings.
                // Keep gentle snowfields (< 28 deg) intact and temper snow-rock edge contrast across
                // the 0.8..12 km LOD morph bands so geomorphing normals do not pop snowline boundaries.
                float snow_morph_soft = smoothstep(600.0, 9500.0, cam_dist);
                if (snow_photo > 0.01) {
                    float couloir = value_noise(rock_xz * 0.0042 + vec2(3.7, 11.2)) - 0.5;
                    float ledge_detail = 0.55 + 0.45 * near_fade;
                    float ledge_raw = (det.g - 0.48) * 0.30 * ledge_detail + couloir * 0.22
                        + (strata_shelf - 0.5) * 0.06 + clamp(-curv, -0.20, 0.30) * 0.06;
                    float ledge_bonus = clamp(ledge_raw, -0.10, 0.28) * smoothstep(0.36, 0.54, sin_slope);
                    float snow_lo = mix(0.45, 0.53, snow_morph_soft);
                    float snow_hi = mix(0.80, 0.89, snow_morph_soft);
                    float snow_ledge = 1.0 - smoothstep(snow_lo, snow_hi, sin_slope - ledge_bonus * macro_fade);
                    snow_mask = snow_photo * snow_ledge;
                    snow_shed_rock = snow_photo * (1.0 - snow_ledge);
                    float raw_r2 = max(non_snow_rock * (1.0 - snow_mask), snow_shed_rock);
                    rock_mask = clamp(raw_r2 * forest_keep * water_suppress, 0.0, 1.0);
                    scree_mask = clamp(scree_mask * (1.0 - snow_mask) * (1.0 - rock_mask), 0.0, 1.0);
                }

                // Organic rock-edge breakup along heightfield so rock/meadow/scree borders look jagged.
                float edge_jitter = (det.g - 0.5) * 0.24 * macro_fade;
                float rock_w = smoothstep(0.02, 0.96, rock_mask + edge_jitter * smoothstep(0.0, 0.35, rock_mask));
                float scree_w = smoothstep(0.06, 0.88, scree_mask - edge_jitter * 0.7 * smoothstep(0.0, 0.35, scree_mask));
                scree_w *= (1.0 - rock_w);

                vec3 rock_nrm_pert = vec3(0.0);

                // 1) Bedrock / cliff colour & multi-scale triplanar detail normals.
                if (rock_w > 0.005) {
                    float p_lin_luma = dot(photo, vec3(0.299, 0.587, 0.114));
                    vec3 rock_base = mix(photo, vec3(p_lin_luma), steep_rock * rock_veg_green * 0.55);
                    vec3 alpine_cliff_tint = mix(vec3(0.090, 0.095, 0.105), vec3(0.145, 0.142, 0.136), fold_b);
                    // Wherever exposed bedrock punches through a bright upscaled snow texel,
                    // replace the white snow albedo consistently (using snow_photo, not partial shed).
                    // Keep strong dark bedrock on close sheer cliffs while tempering transition edges
                    // across LOD morph bands.
                    float snow_bleed = snow_photo * smoothstep(0.18, 0.42, p_lin_luma);
                    float cliff_bleed = mix(0.55, 0.92, max(sheer_cliff, smoothstep(0.45, 0.95, rock_w)));
                    float bleed_strength = mix(cliff_bleed, 0.40, snow_morph_soft);
                    rock_base = mix(rock_base, alpine_cliff_tint, snow_bleed * bleed_strength);

                    float dist_soft = 1.0 - smoothstep(10000.0, 32000.0, cam_dist);
                    float detail_str = macro_fade * (0.45 + 0.25 * dist_soft + 0.30 * near_fade);
                    float ao_floor = mix(0.34, 0.52, snow_morph_soft * snow_photo);
                    float alb_mod = mix(1.0, clamp(det.r * 1.92 * macro_patch, mix(0.22, 0.38, snow_morph_soft * snow_photo), 1.72), detail_str);
                    float gully_ao = mix(1.0, ao_floor + (1.0 - ao_floor) * det.b, detail_str)
                        * (1.0 - 0.22 * smoothstep(0.10, -0.55, curv) * macro_fade);
                    vec3 gully_tint = mix(vec3(0.80, 0.88, 1.04), vec3(1.0), mix(1.0, det.b, detail_str));
                    float weather = smoothstep(0.54, 0.90, det.g)
                        * (0.50 + 0.50 * smoothstep(-0.15, 0.45, curv)) * detail_str;

                    vec3 cliff_col = rock_base * alb_mod * strata_tone * strata_tint * gully_ao * gully_tint;
                    cliff_col = mix(cliff_col, cliff_col * vec3(1.26, 1.23, 1.17) + vec3(0.011), weather * 0.52);

                    albedo = mix(albedo, cliff_col, rock_w * macro_fade);
                    rock_roughness = mix(rock_roughness, det.a, rock_w * macro_fade);
                    rock_rough_w = max(rock_rough_w, rock_w * macro_fade);

                    // Step 3: Multi-scale triplanar detail normals on bedrock/cliffs:
                    //   - Macro (280 m): crags/buttresses at 0..45 km
                    //   - Near (52 m): crisp fractured rock facets & joints at 0..12 km
                    //   - Mega (1,150 m): masks coarse 800..1,600 m far-ring triangle normals at 10..65 km
                    vec3 n_pert = n_pert_macro * (0.86 * macro_fade) + n_pert_near * (0.94 * near_fade);
                    if (mega_nrm_fade > 0.01) {
                        n_pert += sample_triplanar_normal_pert(
                            rock_cliff_normal_tex, rock_pos + vec3(419.0, 173.0, 293.0),
                            rpx, rpy, tri_w, n_w, S_MEGA) * (0.62 * mega_nrm_fade);
                    }
                    // Subtle dipping strata ledge normal bevel (vertical Y catch-light on ledges).
                    float strata_bevel = (cos(sy * (6.283185 / 26.0) + 1.3) * (1.0 - smoothstep(3.0, 13.0, v_fp))
                        + 0.55 * cos(sy * (6.283185 / 7.5) + 2.7) * (1.0 - smoothstep(0.9, 4.0, v_fp)))
                        * (0.18 * strata_vis);
                    n_pert.y += strata_bevel * sin_slope;
                    rock_nrm_pert += n_pert * rock_w;
                }

                // 2) Scree / talus aprons on concave slope feet below cliffs (albedo + rubble normals).
                if (scree_w > 0.005 && macro_fade > 0.01) {
                    const float SC_MACRO = 1.0 / 165.0;
                    const float SC_NEAR = 1.0 / 32.0;
                    float sc_near_fade = (1.0 - smoothstep(1.2, 8.5, rock_fp))
                        * (1.0 - smoothstep(3500.0, 9500.0, cam_dist));
                    vec4 sc = textureGrad(rock_scree_detail_tex, rock_xz * SC_MACRO,
                        rpx.xz * SC_MACRO, rpy.xz * SC_MACRO);
                    vec2 sc_nrm = textureGrad(rock_scree_normal_tex, rock_xz * SC_MACRO,
                        rpx.xz * SC_MACRO, rpy.xz * SC_MACRO).rg * 2.0 - 1.0;
                    sc_nrm *= 0.55 * macro_fade;
                    if (sc_near_fade > 0.01) {
                        vec2 uv_scn = (rock_xz + vec2(71.0, 113.0)) * SC_NEAR;
                        vec4 sc_n = textureGrad(rock_scree_detail_tex, uv_scn,
                            rpx.xz * SC_NEAR, rpy.xz * SC_NEAR);
                        sc = mix(sc, 0.50 * sc + 0.50 * sc_n, sc_near_fade);
                        vec2 sc_nn = textureGrad(rock_scree_normal_tex, uv_scn,
                            rpx.xz * SC_NEAR, rpy.xz * SC_NEAR).rg * 2.0 - 1.0;
                        sc_nrm += sc_nn * (0.68 * sc_near_fade);
                    }
                    float sc_str = macro_fade * (0.62 + 0.38 * sc_near_fade);
                    float p_lin_luma = dot(photo, vec3(0.299, 0.587, 0.114));
                    vec3 sc_base = mix(photo, vec3(p_lin_luma) * vec3(1.03, 1.00, 0.95), 0.25);
                    float sc_mod = mix(1.0, clamp(sc.r * 1.92, 0.32, 1.55), sc_str);
                    float sc_ao = mix(1.0, 0.52 + 0.48 * sc.b, sc_str)
                        * (1.0 - 0.18 * smoothstep(0.0, -0.50, curv) * macro_fade);
                    vec3 scree_col = sc_base * sc_mod * sc_ao;

                    albedo = mix(albedo, scree_col, scree_w * macro_fade);
                    rock_roughness = mix(rock_roughness, sc.a, scree_w * macro_fade);
                    rock_rough_w = max(rock_rough_w, scree_w * macro_fade);
                    rock_nrm_pert += vec3(sc_nrm.x, 0.0, sc_nrm.y) * scree_w;
                }

                // 3) Subtle crisp snow texture & micro-relief on retained snow ledges/glaciers.
                if (snow_mask > 0.05 && near_fade > 0.01) {
                    float s_grain = (det.g - 0.5) * 0.08 * near_fade * snow_mask;
                    albedo *= 1.0 + s_grain;
                    rock_roughness = mix(rock_roughness, 0.62, snow_mask * near_fade * 0.7);
                    rock_rough_w = max(rock_rough_w, snow_mask * near_fade * 0.7);
                }

                // Project perturbation strictly orthogonal to the geomorphed world normal n_w
                // and apply in view space so geomorphed normals and crown_slope stay intact.
                if (dot(rock_nrm_pert, rock_nrm_pert) > 0.00001) {
                    rock_nrm_pert -= n_w * dot(rock_nrm_pert, n_w);
                    vec3 view_pert = (VIEW_MATRIX * vec4(rock_nrm_pert, 0.0)).xyz;
                    NORMAL = normalize(NORMAL + view_pert);
                }
            }

            // Data-driven coastal cliff lithology (chalk, limestone, granite, warm sandstone):
            // activates only when coastal_cliff_count > 0 and slopes face seaward.
            if (coastal_cliff_count > 0 && elev_m > 0.15 && elev_m < 420.0 && cam_dist < 72000.0) {
                float best_corridor_w = 0.0;
                vec4 best_meta = vec4(750.0, 180.0, 0.18, 0.32);
                vec4 best_dir = vec4(0.0, -1.0, 0.0, 0.0);
                for (int ci = 0; ci < coastal_cliff_count && ci < 16; ci++) {
                    vec4 seg = coastal_cliff_seg[ci];
                    vec4 meta = coastal_cliff_meta[ci];
                    vec2 ab = seg.zw - seg.xy;
                    float len2 = max(dot(ab, ab), 1.0);
                    float t_seg = clamp(dot(source_pos - seg.xy, ab) / len2, 0.0, 1.0);
                    float d_seg = length(source_pos - (seg.xy + t_seg * ab));
                    float cw = 1.0 - smoothstep(meta.x * 0.45, meta.x, d_seg);
                    if (cw > best_corridor_w) {
                        best_corridor_w = cw;
                        best_meta = meta;
                        best_dir = coastal_cliff_dir[ci];
                    }
                }
                if (best_corridor_w > 0.005) {
                    float sea_dot = dot(normalize(vec2(n_w.x, n_w.z) + vec2(1e-5)), best_dir.xy);
                    float sea_aspect = smoothstep(-0.35, 0.25, sea_dot);
                    float far_relax = mix(1.0, 0.48, smoothstep(5000.0, 18000.0, cam_dist));
                    float edge_jit = (value_noise(rock_xz * 0.028) - 0.5) * 0.07;
                    float cliff_slope = smoothstep(best_meta.z * far_relax, best_meta.w * far_relax, sin_slope + edge_jit);
                    float elev_band = smoothstep(0.15, 2.2, elev_m)
                        * (1.0 - smoothstep(best_meta.y * 0.85, best_meta.y * 1.15, elev_m));
                    float dist_fade = 1.0 - smoothstep(38000.0, 72000.0, cam_dist);
                    float chalk_w = clamp(best_corridor_w * sea_aspect * cliff_slope * elev_band
                        * dist_fade * water_suppress * (1.0 - rock_forest_mask * 0.72), 0.0, 1.0);
                    if (chalk_w > 0.005) {
                        int cliff_mat = int(round(best_dir.z));
                        vec3 cliff_base = vec3(0.71, 0.69, 0.61);
                        vec3 cliff_talus = vec3(0.62, 0.60, 0.52);
                        float strata_amp = 0.08;
                        bool use_chalk_tex = true;
                        if (cliff_mat == 1) {
                            cliff_base = vec3(0.55, 0.51, 0.43);
                            cliff_talus = vec3(0.46, 0.42, 0.35);
                            strata_amp = 0.05;
                        } else if (cliff_mat == 2) {
                            cliff_base = vec3(0.11, 0.11, 0.12);
                            cliff_talus = vec3(0.085, 0.085, 0.09);
                            strata_amp = 0.0;
                            use_chalk_tex = false;
                        } else if (cliff_mat == 3) {
                            cliff_base = vec3(0.27, 0.13, 0.075);
                            cliff_talus = vec3(0.20, 0.095, 0.055);
                            strata_amp = 0.07;
                            use_chalk_tex = false;
                        }
                        float talus_w = 1.0 - smoothstep(4.0, 16.0, elev_m);
                        vec3 cliff_col = mix(cliff_base, cliff_talus, talus_w);
                        float cliff_rough = 0.90;
                        float cliff_fp = sqrt(max(dot(rpx, rpx), dot(rpy, rpy)));
                        float c_macro = 1.0 - smoothstep(22.0, 120.0, cliff_fp);
                        float c_near = (1.0 - smoothstep(2.0, 12.0, cliff_fp)) * (1.0 - smoothstep(4500.0, 11000.0, cam_dist));
                        bool has_cliff_tex = use_chalk_tex
                            ? (coastal_cliff_textures_enabled > 0.5)
                            : (rock_textures_enabled > 0.5);
                        if (has_cliff_tex && c_macro > 0.005) {
                            vec3 c_tri = pow(max(abs(n_w) - 0.18, vec3(0.0)), vec3(4.0));
                            c_tri /= max(c_tri.x + c_tri.y + c_tri.z, 0.0001);
                            c_tri *= step(vec3(0.08), c_tri);
                            c_tri /= max(c_tri.x + c_tri.y + c_tri.z, 0.0001);
                            vec4 cd;
                            vec3 cn;
                            if (use_chalk_tex) {
                                sample_triplanar_rock(chalk_cliff_detail_tex, chalk_cliff_normal_tex,
                                    rock_pos, rpx, rpy, c_tri, n_w, 1.0 / 92.0, cd, cn);
                            } else {
                                sample_triplanar_rock(rock_cliff_detail_tex, rock_cliff_normal_tex,
                                    rock_pos, rpx, rpy, c_tri, n_w, 1.0 / 92.0, cd, cn);
                            }
                            if (c_near > 0.01) {
                                vec4 cd_n;
                                vec3 cn_n;
                                if (use_chalk_tex) {
                                    sample_triplanar_rock(chalk_cliff_detail_tex, chalk_cliff_normal_tex,
                                        rock_pos + vec3(47.0, 19.0, 83.0), rpx, rpy, c_tri, n_w, 1.0 / 22.0, cd_n, cn_n);
                                } else {
                                    sample_triplanar_rock(rock_cliff_detail_tex, rock_cliff_normal_tex,
                                        rock_pos + vec3(47.0, 19.0, 83.0), rpx, rpy, c_tri, n_w, 1.0 / 22.0, cd_n, cn_n);
                                }
                                cd = mix(cd, 0.45 * cd + 0.55 * cd_n, c_near);
                                cn = mix(cn, cn * 0.45 + cn_n * 0.85, c_near);
                            }
                            float flint_strata = (1.0 - strata_amp) + strata_amp * sin((elev_m + 2.4 * value_noise(rock_xz * 0.004)) * (6.283185 / 6.5));
                            float mod_c = mix(1.0, clamp(cd.r * 1.24, 0.62, 1.26) * flint_strata, c_macro * 0.78);
                            cliff_col *= mod_c;
                            cliff_rough = mix(0.90, cd.a, c_macro);
                            vec3 c_nrm = cn * (0.72 * c_macro + 0.48 * c_near) * chalk_w;
                            c_nrm -= n_w * dot(c_nrm, n_w);
                            if (dot(c_nrm, c_nrm) > 0.00001) {
                                NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(c_nrm, 0.0)).xyz);
                            }
                        }
                        albedo = mix(albedo, cliff_col, chalk_w);
                        rock_roughness = mix(rock_roughness, cliff_rough, chalk_w);
                        rock_rough_w = max(rock_rough_w, chalk_w);
                    }
                }
            }
        }
    }

#endif
    ROUGHNESS = mix(ROUGHNESS, gd_roughness, gd_rough_w);
#ifdef TERRAIN_ROCK_SURFACE
    ROUGHNESS = mix(ROUGHNESS, rock_roughness, rock_rough_w);
#endif
    // The lower edge of the old snow is ragged.
    vec4 on_ground = ground_weather(world_pos, (value_noise(source_pos * 0.0016) - 0.5) * 420.0);
    float weather_wetness = on_ground.x, weather_puddles = on_ground.y, ground_snow = on_ground.z;
    if (weather_wetness > 0.001 || ground_snow > 0.001) {
        vec3 wx_nw = normalize(world_normal);
        float wx_dist = length(world_pos - CAMERA_POSITION_WORLD);
        float land_mask = (1.0 - smoothstep(0.15, 0.85, water)) * (1.0 - smoothstep(0.35, 0.90, canopy_edge));
        if (weather_wetness > 0.001 && land_mask > 0.005) {
            float impermeable = clamp(
                max(urban_lot * 0.85, max(road_verge * 0.50, landcover.b * 0.35)),
                0.0, 1.0);
            albedo *= mix(1.0, mix(0.80, 0.68, impermeable), weather_wetness * land_mask);
            ROUGHNESS = mix(ROUGHNESS, mix(0.76, 0.30, impermeable),
                weather_wetness * land_mask * mix(0.28, 0.65, impermeable));
            if (weather_puddles > 0.005 && wx_dist < 3200.0) {
                float flat_hold = smoothstep(0.982, 0.997, wx_nw.y);
                vec2 wp = source_pos + ground_detail_origin_wrap;
                float p_macro = value_noise(wp * 0.0085);
                float p_local = value_noise(wp * 0.055) * 0.60
                    + value_noise(wp * 0.16) * 0.40;
                float grass_gate = smoothstep(0.68, 0.96, weather_puddles)
                    * smoothstep(0.62, 0.84, p_macro) * (1.0 - impermeable);
                float grass_puddle = smoothstep(0.74 - 0.10 * weather_puddles,
                    0.86 - 0.10 * weather_puddles, p_local) * grass_gate * 0.75;
                float hard_gate = smoothstep(0.25, 0.85, weather_puddles) * impermeable;
                float hard_puddle = smoothstep(0.72 - 0.14 * weather_puddles,
                    0.84 - 0.14 * weather_puddles, p_local) * hard_gate;
                float dist_fade = 1.0 - smoothstep(1400.0, 3200.0, wx_dist);
                float puddle = clamp(max(grass_puddle, hard_puddle), 0.0, 1.0)
                    * flat_hold * land_mask * dist_fade;
                albedo *= mix(1.0, 0.80, puddle * 0.45);
                ROUGHNESS = mix(ROUGHNESS, mix(0.20, 0.12, impermeable), puddle);
                SPECULAR = mix(SPECULAR, mix(0.32, 0.44, impermeable), puddle);
            }
        }
        if (ground_snow > 0.001 && water < 0.85) {
            float s_n = value_noise((source_pos + ground_detail_origin_wrap) * 0.025) * 0.65
                + value_noise((source_pos + ground_detail_origin_wrap) * 0.11) * 0.35;
            float slope_hold = smoothstep(0.56, 0.90, wx_nw.y);
            float snow_w = clamp(
                ground_snow * slope_hold * smoothstep(0.16, 0.72, s_n + ground_snow * 0.55)
                * (1.0 - smoothstep(0.35, 0.85, water))
                * (1.0 - smoothstep(0.45, 0.95, canopy_edge) * 0.55),
                0.0, 1.0);
            albedo = mix(albedo, vec3(0.76, 0.80, 0.86) * (0.90 + 0.12 * s_n), snow_w);
            ROUGHNESS = mix(ROUGHNESS, 0.68, snow_w);
        }
    }
    ALBEDO = albedo;
    ROUGHNESS = mix(ROUGHNESS, 0.25, water);
    ROUGHNESS = mix(ROUGHNESS, 0.96, canopy_edge);
    SPECULAR = mix(SPECULAR, 0.15, water);
    if (lod_debug != 0) {
        vec3 debug_color = lod_tint;
        if (lod_debug == 2) {
            debug_color = mix(vec3(0.9, 0.1, 0.1), vec3(0.9, 0.7, 0.1), mid_weight);
            debug_color = mix(debug_color, vec3(0.1, 0.8, 0.25), detail_weight);
            debug_color = mix(debug_color, vec3(0.15, 0.35, 0.9), local_weight);
        } else if (lod_debug == 3) {
            debug_color = mix(vec3(0.25), vec3(0.05, 0.9, 0.1), canopy_edge);
        } else if (lod_debug == 4) {
            debug_color = photo;
        } else if (lod_debug == 5) {
#ifdef TERRAIN_ROCK_SURFACE
            // Rock surface mask debug:
            //   Red-orange = exposed bedrock/cliff (rock_mask)
            //   Yellow     = scree/talus (scree_mask)
            //   Cyan-white = snow on ledges/gentle slopes (snow_mask)
            //   Green      = preserved meadows & forests
            vec3 base_d = photo * 0.45;
            float veg_vis = max(rock_forest_mask, rock_veg_green * (1.0 - rock_mask));
            debug_color = mix(base_d, vec3(0.08, 0.55, 0.12), veg_vis * 0.65);
            debug_color = mix(debug_color, vec3(0.95, 0.82, 0.12), scree_mask);
            debug_color = mix(debug_color, vec3(0.96, 0.22, 0.08), rock_mask);
            debug_color = mix(debug_color, vec3(0.55, 0.92, 1.00), snow_mask);
#else
            debug_color = mix(photo * 0.45, vec3(0.08, 0.55, 0.12), canopy_edge * 0.65);
#endif
        }
        ALBEDO = vec3(0.0);
        EMISSION = debug_color;
        SPECULAR = 0.0;
    }
    vec3 to_frag = mat3(INV_VIEW_MATRIX) * VERTEX;
    float frag_sun = cloud_sun_share(CAMERA_POSITION_WORLD + to_frag);
    FOG = atmo_fog_lit(to_frag, ALBEDO, frag_sun);
    direct_sun = vec2(frag_sun * cloud_sun_light.x * terrain_sun_occ, SPECULAR);
}
