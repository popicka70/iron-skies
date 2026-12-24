#[compute]
#version 450

// Cloud shadow maps (spec 0084). A texel belongs to one ray towards the sun and is found by the point
// where that ray leaves sea level. It stores what the ray meets, not a finished shadow, so a reader at
// any height gets the right share of the sun:
//   r: share of the sun that the low deck lets pass
//   g: the same for everything above it (middle deck and cirrus)
//   b, a: height of the top and of the base of the low deck on this ray
// The left half of the picture is the near map, the right half the far one.
// Protected project-original shader (ADR-0015).

#include "volumetric_clouds_params.glslinc"
#include "volumetric_clouds_density.glslinc"

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 1) uniform sampler3D tex_base_noise;
layout(set = 0, binding = 2) uniform sampler3D tex_detail_noise;
layout(set = 0, binding = 3) uniform sampler2D tex_curl_noise;
layout(set = 0, binding = 4) uniform sampler2DArray tex_weather0;
layout(set = 0, binding = 5) uniform sampler2DArray tex_weather1;
layout(rgba16f, set = 0, binding = 6) uniform writeonly image2D out_shadow_map;
layout(set = 0, binding = 7) uniform sampler2DArray tex_weather2;

// The same numbers stand in VolumetricCloudModel.cs and cloud_shadow_map.gdshaderinc.
const float NEAR_EXTENT_M = 24576.0;
const float FAR_EXTENT_M = 163840.0;

CloudWeatherSample map_at(vec2 pos_en) {
    return vc_sample_weather_field(tex_weather0, tex_weather1, tex_weather2, pos_en, CLOUD_MAP_CENTERS);
}

// Optical depth of one deck, straight down, along the ray. Lowers and raises "hit" to the heights
// between which there is cloud.
float deck_depth(vec2 foot_en, vec2 slope, vec2 range_m, int steps, float detail, float texel_m, inout vec2 hit) {
    float step_m = (range_m.y - range_m.x) / float(steps);
    float depth = 0.0;
    for (int i = 0; i < steps; i++) {
        float alt_m = range_m.x + (float(i) + 0.5) * step_m;
        vec2 at_en = foot_en + slope * alt_m;
        float ext = vc_sample_matter(
            at_en, alt_m, map_at(at_en), u.adv_low_mid.xy, u.adv_low_mid.zw, u.glow_time_and_air.z,
            detail, texel_m * 3.0, tex_base_noise, tex_detail_noise, tex_curl_noise).ext;
        if (ext > 1.0e-4) {
            hit = vec2(min(hit.x, alt_m - 0.5 * step_m), max(hit.y, alt_m + 0.5 * step_m));
        }
        depth += ext * step_m;
    }
    return depth;
}

void main() {
    int dim = int(u.shadow_job.x + 0.5);
    ivec2 px = ivec2(gl_GlobalInvocationID.xy) + ivec2(0, int(u.shadow_job.y + 0.5));
    if (px.x >= 2 * dim || px.y >= dim) {
        return;
    }

    bool far = px.x >= dim;
    float extent_m = far ? FAR_EXTENT_M : NEAR_EXTENT_M;
    float texel_m = extent_m / float(dim);
    vec2 center = far ? u.shadow_centers.zw : u.shadow_centers.xy;
    vec2 foot_en = center + ((vec2(px.x - (far ? dim : 0), px.y) + 0.5) / float(dim) - 0.5) * extent_m;
    vec2 slope = u.shadow_job.zw;

    // The clouds on the ray stand above other places than its foot, and each has its own height. A few
    // looks along the ray find the range of the low and of the middle deck.
    float shell_lo = u.shell_bounds.x;
    float shell_hi = u.shell_bounds.y;
    CloudWeatherSample wf = map_at(foot_en + slope * shell_lo);
    float looks[3] = float[3](
        clamp(wf.low_top_m, shell_lo, shell_hi),
        clamp(wf.mid_base_m, shell_lo, shell_hi),
        mix(shell_lo, shell_hi, 0.62));
    vec2 low_range = vec2(1.0e6, 0.0);
    vec2 mid_range = vec2(1.0e6, 0.0);
    vec2 usual = vec2(wf.low_base_m, max(wf.low_top_m, wf.low_base_m + 50.0));
    for (int i = 0; ; i++) {
        bool storm = wf.storm_weight > 0.4;
        if (vc_has_low(wf)) {
            low_range = vec2(min(low_range.x, wf.low_base_m), max(low_range.y, storm ? wf.mid_top_m : wf.low_top_m));
        }
        if (vc_has_mid(wf) && !storm) {
            mid_range = vec2(min(mid_range.x, wf.mid_base_m), max(mid_range.y, wf.mid_top_m));
        }
        if (i >= 3) {
            break;
        }
        wf = map_at(foot_en + slope * looks[i]);
    }

    float low = 0.0;
    float high = 0.0;
    vec2 hit = vec2(1.0e6, 0.0);
    vec2 unused = hit;
    if (low_range.y > low_range.x) {
        low_range += vec2(-30.0, 60.0);
        low = deck_depth(foot_en, slope, low_range, far ? 5 : 6, far ? 0.0 : 0.6, texel_m, hit);
    }
    if (mid_range.y > mid_range.x && mid_range.y > low_range.y) {
        mid_range.x = max(mid_range.x, low_range.y);
        high = deck_depth(foot_en, slope, mid_range, far ? 3 : 4, far ? 0.0 : 0.6, texel_m, unused);
    }

    vec2 cirrus_en = foot_en + slope * u.shell_bounds.w;
    CloudWeatherSample wf_hi = map_at(cirrus_en);
    high += vc_cirrus(cirrus_en, wf_hi, u.adv_high_and_far_center.xy, tex_detail_noise, tex_curl_noise)
        * 2.0 * wf_hi.high_depth;

    // The ray is longer than the deck is high.
    float slant = sqrt(1.0 + dot(slope, slope));
    vec2 deck = hit.y > hit.x ? hit : usual;
    imageStore(out_shadow_map, px, vec4(exp(-vec2(low, high) * slant), deck.y, deck.x));
}
