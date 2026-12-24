// Farmland (spec 0077). The photograph has 30 m pixels and shows fields as soft blobs. Here every place
// belongs to one generated field with straight edges, a hedge, one crop and one direction of work. The
// crop follows the photograph at the middle of the field, so the regional pattern of colours stays true.
// All patterns repeat after 10,240 m, the wrap of the render origin, and depend on the position only.

// Runways of near airfields: x and z of both ends.
uniform int field_gap_count = 0;
uniform vec4 field_gaps[12];

struct Field {
    vec2 id;
    vec2 centre;     // metres from this pixel to the middle of the field
    vec2 along;      // coordinates along (x) and across (y) the direction of work, in metres
    float edge_m;    // to the nearest side
    float shade;     // 1 in the shadow of the hedge
    float hedge;     // 1 where the nearest side has a hedge
    bool turned;     // work runs north-south
    float tree;      // metres outside the crown of the nearest hedgerow tree, negative inside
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

// small: 1 for bocage with fields of 1 to 2 ha, 0 for open country with 3 to 9 ha.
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

    // Not every line between two fields of a block has a hedge; the lines around the block have one.
    float open_x = step(mix(0.40, 0.97, small), hash12(bid + vec2(33.1, 77.9)));
    float open_y = step(mix(0.40, 0.97, small), hash12(sid + vec2(81.7, 21.3)));
    vec4 has = 1.0 - vec4(step(0.001, lo.x) * open_x, step(0.001, lo.y) * open_y,
        step(hi.x, 0.999) * open_x, step(hi.y, 0.999) * open_y);
    r.hedge = r.edge_m == a.x ? has.x : (r.edge_m == a.y ? has.y : (r.edge_m == c.x ? has.z : has.w));

    // Trees in the line, found from both sides by the same numbers.
    vec2 pl = turned ? p.yx : p;
    bool across = r.edge_m == a.x || r.edge_m == c.x;
    float line_at = across ? pl.x + (r.edge_m == a.x ? -a.x : c.x) : pl.y + (r.edge_m == a.y ? -a.y : c.y);
    float t = (across ? pl.y : pl.x) / 25.6;
    vec2 key = vec2(mod(floor(t), 400.0) + (across != turned ? 1000.0 : 0.0), mod(floor(line_at / 16.0 + 0.5), 640.0));
    float lot = hash12(key);
    r.tree = 100.0;
    if (lot < mix(0.30, 0.72, small) * r.hedge) {
        float radius = 2.6 + 3.2 * hash12(key + vec2(7.1, 3.9));
        float off = (fract(t) - 0.5 - 0.45 * (hash12(key + vec2(2.3, 8.8)) - 0.5)) * 25.6;
        r.tree = sqrt(off * off + r.edge_m * r.edge_m) - radius;
    }

    vec2 s = (turned ? to_sun.yx : to_sun) * shadow_m;
    vec4 reach = vec4(-s.x, -s.y, s.x, s.y);
    vec4 far = vec4(a, c);
    vec4 dark = has * (1.0 - smoothstep(reach * 0.75, reach + 0.6, far)) * step(vec4(0.3), reach);
    r.shade = max(max(dark.x, dark.y), max(dark.z, dark.w));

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
        vec2 at = geographic_pos + vec2(offset.x, -offset.y) * deg;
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
    float grass_share = mix(0.86, 0.22, arable);
    vec3 c;
    if (lot < grass_share) {
        worked = 0.0;
        float k = lot / grass_share;
        c = k < 0.45 ? vec3(0.075, 0.110, 0.034)          // grazed
            : (k < 0.80 ? vec3(0.100, 0.122, 0.044)       // dry pasture
            : vec3(0.185, 0.180, 0.082));                 // hay lying in the field
    } else {
        float k = (lot - grass_share) / (1.0 - grass_share);
        worked = 1.0;
        c = k < 0.34 ? vec3(0.255, 0.205, 0.098)          // ripening barley and wheat
            : (k < 0.62 ? vec3(0.155, 0.160, 0.062)       // green wheat and oats
            : (k < 0.80 ? vec3(0.066, 0.100, 0.030)       // potatoes, beet, beans
            : vec3(0.170, 0.128, 0.086)));                // bare or fallow soil
        if (k >= 0.62)
            worked = 2.0;
        c = mix(c, vec3(0.225, 0.180, 0.105), canopy_autumn_amount * 0.7);  // stubble
    }
    c = mix(c, vec3(dot(c, vec3(0.3, 0.55, 0.15))) * vec3(1.12, 1.0, 0.78), canopy_winter_amount * 0.55);
    // Half of the brightness comes from the photograph: the far ground is the photograph itself.
    float gain = dot(seen, vec3(0.2126, 0.7152, 0.0722)) / dot(c, vec3(0.2126, 0.7152, 0.0722));
    return c * mix(1.0, clamp(gain, 0.4, 1.9), 0.55) * mix(0.90, 1.10, tone);
}
