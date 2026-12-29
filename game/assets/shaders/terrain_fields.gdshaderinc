// Farmland (spec 0077 / spec 0079 Tier A). The photograph has 30 m pixels and shows fields as soft blobs.
// Here every place belongs to one generated field with straight edges, a 3D-shaded lumpy hedgerow, farm
// gates, emergent hedgerow trees casting directional shadows, one crop and one direction of work.
// All patterns repeat after 10,240 m, the wrap of the render origin, and match FieldBocageModel.cs 1:1.

// Runways of near airfields: x and z of both ends.
uniform int field_gap_count = 0;
uniform vec4 field_gaps[12];
// 1.0 when ForestStreamer Tier B 3D field hedgerows/trees are active (hands off at 1.5-2.0 km).
uniform float field_3d_trees_active = 0.0;

struct Field {
    vec2 id;
    vec2 centre;     // metres from this pixel to the middle of the field
    vec2 along;      // coordinates along (x) and across (y) the direction of work, in metres
    float edge_m;    // to the nearest side
    float shade;     // 1 in the directional cast shadow of the hedge
    float hedge;     // 1 where the nearest side has a hedge
    bool turned;     // work runs north-south
    float tree;      // metres outside the crown of the nearest hedgerow tree, negative inside
    vec2 hedge_dir;  // outward unit normal in det_xz (world XZ) from nearest hedge into field
    vec2 tree_dir;   // normalized offset in det_xz (world XZ) from nearest tree crown centre
    float gate;      // 1 inside a deterministic 7.2 m farm gate opening
    float lump;      // 0..1 lumpy bush height/density along the hedge (periodic 10,240 m)
    float tree_shade;// 1 in the directional cast shadow of an emergent hedgerow tree
};

// 1 on an airfield: no hedges or crops within half a kilometre of a runway.
float field_gap() {
    float nearest = 1.0e6;
    for (int i = 0; i < field_gap_count; i++) {
        vec2 a = field_gaps[i].xy;
        vec2 v = field_gaps[i].zw - a;
        vec2 p = source_pos - a;
        vec2 d = p - v * clamp(dot(p, v) / max(dot(v, v), 1.0), 0.0, 1.0);
        nearest = min(nearest, dot(d, d));
    }
    return 1.0 - smoothstep(420.0, 520.0, sqrt(nearest));
}

float field_noise(vec2 p, float period, float salt) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    vec2 i0 = mod(i, period) + salt;
    vec2 i1 = mod(i + 1.0, period) + salt;
    return mix(mix(hash12(i0), hash12(vec2(i1.x, i0.y)), u.x),
        mix(hash12(vec2(i0.x, i1.y)), hash12(i1), u.x), u.y);
}

// Bends the grid of blocks slowly, so that neighbourhoods face different ways.
vec2 field_turn(vec2 p) {
    return (vec2(field_noise(p / 1280.0, 8.0, 3.7), field_noise(p / 1280.0, 8.0, 71.3)) - 0.5) * 430.0;
}

// Bends single hedges.
vec2 field_bend(vec2 p) {
    return (vec2(field_noise(p / 160.0, 64.0, 11.9), field_noise(p / 160.0, 64.0, 37.1)) - 0.5) * 13.0;
}

// Deterministic farm-gate gap matching FieldBocageModel.EvaluateGateStrength (periodic 10,240 m).
float field_gate_at(float line_at, float along_coord, bool is_world_ns, float small) {
    float gt = along_coord / 32.0;
    vec2 gkey = vec2(mod(floor(gt), 320.0) + (is_world_ns ? 1000.0 : 0.0),
        mod(floor(line_at / 16.0 + 0.5), 640.0));
    float glot = hash12(gkey + vec2(53.1, 19.7));
    if (glot >= mix(0.10, 0.085, small)) {
        return 0.0;
    }
    float gate_off = abs(fract(gt) - 0.5 - 0.36 * (hash12(gkey + vec2(14.3, 62.9)) - 0.5)) * 32.0;
    return 1.0 - smoothstep(2.8, 4.2, gate_off);
}

// small: 1 for bocage with fields of 1 to 2 ha, 0 for open/English country with 3 to 9 ha.
Field field_at(vec2 pos, float small, vec2 to_sun, float shadow_m) {
    // 32 or 24 blocks in 10,240 m.
    float count = small > 0.5 ? 32.0 : 24.0;
    float BLOCK = 10240.0 / count;
    vec2 p = pos + field_turn(pos) + field_bend(pos);
    vec2 b = p / BLOCK;
    float row = floor(b.y);
    b.x += hash12(vec2(mod(row, count), 91.7)); // rows of blocks do not line up
    vec2 bid = vec2(mod(floor(b.x), count), mod(row, count));
    vec2 f = b - floor(b);
    bool turned = hash12(bid + vec2(5.1, 11.3)) > 0.5;
    if (turned)
        f = f.yx;

    // Two or three strips, each whole or cut in two.
    float h = hash12(bid + vec2(13.7, 2.9));
    float x0 = 0.30 + 0.14 * h;
    float x1 = x0 + 0.27 + 0.13 * hash12(bid + vec2(23.1, 19.7));
    if (hash12(bid + vec2(61.3, 7.7)) > mix(0.14, 0.95, small)) {
        x0 = 0.36 + 0.28 * h;
        x1 = 1.0;
    }
    // Lines inside a block stand a little askew.
    float skew = (hash12(bid + vec2(9.9, 71.1)) - 0.5) * 0.24 * (f.y - 0.5);
    x0 += skew;
    if (x1 < 1.0)
        x1 -= skew * 0.6;
    vec2 lo = vec2(0.0);
    vec2 hi = vec2(1.0);
    float strip = 0.0;
    if (f.x < x0) { hi.x = x0; }
    else if (f.x < x1) { lo.x = x0; hi.x = x1; strip = 1.0; }
    else { lo.x = x1; strip = 2.0; }
    vec2 sid = bid + vec2(strip * 17.3 + 4.1, 9.7);
    float half_id = 0.0;
    if (hash12(sid + vec2(3.3, 51.9)) < mix(0.34, 0.92, small)) {
        float y = 0.32 + 0.36 * hash12(sid) + (hash12(sid + vec2(1.7, 2.9)) - 0.5) * 0.20 * (f.x - 0.5);
        if (f.y < y) { hi.y = y; } else { lo.y = y; half_id = 1.0; }
    }

    Field r;
    r.id = bid * 8.0 + vec2(strip + (turned ? 4.0 : 0.0), half_id);
    r.turned = turned;
    vec2 a = (f - lo) * BLOCK;  // to the west and south side
    vec2 c = (hi - f) * BLOCK;  // to the east and north side
    r.edge_m = min(min(a.x, a.y), min(c.x, c.y));
    r.along = (turned ? p.yx : p).yx;

    // Not every line between two fields of a block has a hedge; block borders always have one.
    float hedge_thresh = mix(0.52, 0.97, small);
    float open_x = step(hedge_thresh, hash12(bid + vec2(33.1, 77.9)));
    float open_y = step(hedge_thresh, hash12(sid + vec2(81.7, 21.3)));
    vec4 has = 1.0 - vec4(step(0.001, lo.x) * open_x, step(0.001, lo.y) * open_y,
        step(hi.x, 0.999) * open_x, step(hi.y, 0.999) * open_y);

    // Outward normal in det_xz (world XZ) from nearest hedge centreline into the field.
    vec2 local_dir;
    bool across;
    float edge_sign;
    if (r.edge_m == a.x) {
        r.hedge = has.x; local_dir = vec2(1.0, 0.0); across = true; edge_sign = 1.0;
    } else if (r.edge_m == a.y) {
        r.hedge = has.y; local_dir = vec2(0.0, 1.0); across = false; edge_sign = 1.0;
    } else if (r.edge_m == c.x) {
        r.hedge = has.z; local_dir = vec2(-1.0, 0.0); across = true; edge_sign = -1.0;
    } else {
        r.hedge = has.w; local_dir = vec2(0.0, -1.0); across = false; edge_sign = -1.0;
    }
    r.hedge_dir = turned ? local_dir.yx : local_dir;

    // Multi-frequency lumpy bush height along the hedge (exact 10,240 m wrap period).
    float ragged = field_noise(pos / 5.0, 2048.0, 9.0);
    float macro_lump = field_noise(pos / 20.0, 512.0, 41.3);
    r.lump = 0.65 * ragged + 0.35 * macro_lump;

    // Farm gate openings & hedgerow trees along the line (identical from both sides of the edge).
    vec2 pl = turned ? p.yx : p;
    float line_at = across ? pl.x + (r.edge_m == a.x ? -a.x : c.x) : pl.y + (r.edge_m == a.y ? -a.y : c.y);
    float along_coord = across ? pl.y : pl.x;
    bool is_world_ns = across != turned;
    r.gate = r.hedge > 0.5 ? field_gate_at(line_at, along_coord, is_world_ns, small) : 0.0;

    float tree_prob = mix(0.24, 0.44, small);
    float t = along_coord / 25.6;
    vec2 key = vec2(mod(floor(t), 400.0) + (is_world_ns ? 1000.0 : 0.0),
        mod(floor(line_at / 16.0 + 0.5), 640.0));
    float lot = hash12(key);
    r.tree = 100.0;
    r.tree_dir = vec2(0.0);
    if (lot < tree_prob * r.hedge && r.gate <= 0.25) {
        float radius = 2.6 + 3.2 * hash12(key + vec2(7.1, 3.9));
        float off = (fract(t) - 0.5 - 0.45 * (hash12(key + vec2(2.3, 8.8)) - 0.5)) * 25.6;
        r.tree = sqrt(off * off + r.edge_m * r.edge_m) - radius;
        vec2 t_local = across
            ? vec2(edge_sign * r.edge_m, off)
            : vec2(off, edge_sign * r.edge_m);
        vec2 t_world = turned ? t_local.yx : t_local;
        r.tree_dir = t_world / max(radius, 1.0);
    }

    // Ragged directional hedge cast shadow modulated by lumpy bush height and farm gates.
    vec2 s_dir = turned ? to_sun.yx : to_sun;
    vec2 s = s_dir * shadow_m;
    float lump_h = 0.68 + 0.64 * r.lump;
    vec4 reach = vec4(-s.x, -s.y, s.x, s.y) * lump_h;
    vec4 far = vec4(a, c);
    vec4 dark = has * (1.0 - smoothstep(reach * 0.62, reach + 0.85, far)) * step(vec4(0.25), reach);
    float hedge_shade = max(max(dark.x, dark.y), max(dark.z, dark.w));
    // Suppress shadow immediately behind an open farm gate.
    if (r.edge_m < shadow_m + 2.0 && r.gate > 0.1) {
        hedge_shade *= 1.0 - r.gate * 0.82;
    }
    r.shade = hedge_shade;

    // Directional cast shadow protruding from emergent hedgerow trees on sun-facing edges.
    r.tree_shade = 0.0;
    if (shadow_m > 0.6) {
        float best_reach = 0.0;
        float best_far = 1e6;
        float best_line = 0.0;
        float best_along = 0.0;
        float best_s_across = 0.0;
        float best_s_along = 0.0;
        bool best_ns = false;

        // Check whichever sun-facing hedge side(s) are closest to this pixel.
        if (has.x > 0.5 && -s_dir.x > 0.12 && a.x < shadow_m * 3.0) {
            best_reach = -s.x; best_far = a.x; best_line = pl.x - a.x; best_along = pl.y;
            best_s_across = -s_dir.x; best_s_along = s_dir.y; best_ns = !turned;
        }
        if (has.z > 0.5 && s_dir.x > 0.12 && c.x < shadow_m * 3.0 && c.x < best_far) {
            best_reach = s.x; best_far = c.x; best_line = pl.x + c.x; best_along = pl.y;
            best_s_across = s_dir.x; best_s_along = s_dir.y; best_ns = !turned;
        }
        if (has.y > 0.5 && -s_dir.y > 0.12 && a.y < shadow_m * 3.0 && a.y < best_far) {
            best_reach = -s.y; best_far = a.y; best_line = pl.y - a.y; best_along = pl.x;
            best_s_across = -s_dir.y; best_s_along = s_dir.x; best_ns = turned;
        }
        if (has.w > 0.5 && s_dir.y > 0.12 && c.y < shadow_m * 3.0 && c.y < best_far) {
            best_reach = s.y; best_far = c.y; best_line = pl.y + c.y; best_along = pl.x;
            best_s_across = s_dir.y; best_s_along = s_dir.x; best_ns = turned;
        }

        if (best_reach > 0.25 && best_far < 42.0) {
            float along_sun = best_along + (best_s_along / max(best_s_across, 0.18)) * best_far;
            float t_sh = along_sun / 25.6;
            vec2 k_sh = vec2(mod(floor(t_sh), 400.0) + (best_ns ? 1000.0 : 0.0),
                mod(floor(best_line / 16.0 + 0.5), 640.0));
            if (hash12(k_sh) < tree_prob) {
                float sz = hash12(k_sh + vec2(7.1, 3.9));
                float rad_sh = 3.0 + 3.4 * sz;
                float off_sh = (fract(t_sh) - 0.5 - 0.45 * (hash12(k_sh + vec2(2.3, 8.8)) - 0.5)) * 25.6;
                float t_reach = min(best_reach * (2.15 + 1.10 * sz), 38.0);
                float along_w = 1.0 - smoothstep(rad_sh * 0.55, rad_sh * 1.18, abs(off_sh));
                float reach_w = 1.0 - smoothstep(t_reach * 0.58, t_reach + 1.5, best_far);
                r.tree_shade = along_w * reach_w;
            }
        }
    }

    // Where is the middle? Undo the bend with two steps.
    vec2 mid = (0.5 * (lo + hi) - f) * BLOCK;
    if (turned)
        mid = mid.yx;
    vec2 q = p + mid;
    vec2 centre = q - field_turn(pos + mid);
    r.centre = q - field_turn(centre) - pos;
    return r;
}

// The photograph around a place `offset` metres away from this pixel, about 70 m wide.
vec3 field_photo(vec2 offset) {
    const float W = 70.0;
    if (geo_photo) {
        vec2 deg = vec2(1.0 / max(cos(radians(geographic_pos.y)), 0.1), 1.0) / 111320.0;
        // Both det_xz.y and geographic_pos.y (-latitude) increase southward.
        vec2 at = geographic_pos + vec2(offset.x, offset.y) * deg;
        vec2 gx = vec2(W * deg.x, 0.0);
        vec2 gy = vec2(0.0, W * deg.y);
        float w = 0.0;
        vec3 fine = vec3(0.0);
        if (geo_detail_enabled && geo_detail_mask != 0) {
            vec2 uv = (at - geo_detail_rect.xy) / geo_detail_rect.zw;
            w = geo_detail_tile_weight(uv);
            if (w > 0.0)
                fine = textureGrad(geo_detail_tex, uv, gx / geo_detail_rect.zw, gy / geo_detail_rect.zw).rgb;
        }
        if (w >= 0.999)
            return fine;
        vec2 near_uv = (at - geo_near_rect.xy) / geo_near_rect.zw;
        return mix(textureGrad(geo_near_tex, near_uv, gx / geo_near_rect.zw, gy / geo_near_rect.zw).rgb, fine, w);
    }
    vec2 at = source_pos + offset;
    vec2 local_uv = (at - local_rect.xy) / local_rect.zw;
    if (local_enabled > 0.5 && inset_weight(local_uv, 0.06) > 0.5)
        return textureGrad(local_tex, local_uv, vec2(W, 0.0) / local_rect.zw, vec2(0.0, W) / local_rect.zw).rgb;
    vec2 detail_uv = (at - detail_rect.xy) / detail_rect.zw;
    if (detail_enabled > 0.5 && inset_weight(detail_uv, 0.03) > 0.5
            && (ortho_tile_coverage == 511 || detail_tile_weight(detail_uv) > 0.5))
        return textureGrad(detail_tex, detail_uv, vec2(W, 0.0) / detail_rect.zw, vec2(0.0, W) / detail_rect.zw).rgb;
    vec2 mid_uv = (at - mid_rect.xy) / mid_rect.zw;
    if (mid_enabled > 0.5 && inset_weight(mid_uv, 0.06) > 0.5)
        return textureGrad(mid_tex, mid_uv, vec2(W, 0.0) / mid_rect.zw, vec2(0.0, W) / mid_rect.zw).rgb;
    return textureGrad(ortho_tex, (at - map_rect.xy) / map_rect.zw,
        vec2(W, 0.0) / map_rect.zw, vec2(0.0, W) / map_rect.zw).rgb;
}

// Colour of the crop (linear reflectance), chosen by lot with the odds the photograph gives.
// worked: 0 grass, 1 rows of corn, 2 open soil between rows.
vec3 field_crop(vec2 id, vec3 seen, out float worked) {
    vec3 s = sqrt(max(seen, vec3(0.0)));
    float warm = s.r - s.b;
    float green = s.g - max(s.r, s.b);
    float arable = smoothstep(0.02, 0.17, warm - 2.0 * green);
    float lot = hash12(id + vec2(17.3, 43.1));
    float tone = hash12(id + vec2(41.7, 5.2));
    float grass_share = mix(0.84, 0.22, arable);
    vec3 c;
    if (lot < grass_share) {
        worked = 0.0;
        float k = lot / grass_share;
        c = k < 0.38 ? vec3(0.064, 0.104, 0.028)          // lush grazed bocage pasture
            : (k < 0.74 ? vec3(0.102, 0.128, 0.042)       // dry sunlit meadow
            : vec3(0.198, 0.188, 0.078));                 // cut hay / golden grass
    } else {
        float k = (lot - grass_share) / (1.0 - grass_share);
        worked = 1.0;
        c = k < 0.34 ? vec3(0.272, 0.214, 0.092)          // ripening barley and wheat
            : (k < 0.60 ? vec3(0.145, 0.158, 0.056)       // green wheat and oats
            : (k < 0.79 ? vec3(0.056, 0.094, 0.025)       // potatoes, beet, clover
            : vec3(0.158, 0.112, 0.070)));                // ploughed brown loam
        if (k >= 0.60)
            worked = 2.0;
        c = mix(c, vec3(0.232, 0.184, 0.102), canopy_autumn_amount * 0.7);  // stubble
    }
    c = mix(c, vec3(dot(c, vec3(0.3, 0.55, 0.15))) * vec3(1.12, 1.0, 0.78), canopy_winter_amount * 0.55);
    // Half of the brightness comes from the photograph: the far ground is the photograph itself.
    float gain = dot(seen, vec3(0.2126, 0.7152, 0.0722)) / dot(c, vec3(0.2126, 0.7152, 0.0722));
    return c * mix(1.0, clamp(gain, 0.42, 1.85), 0.50) * mix(0.84, 1.16, tone);
}
