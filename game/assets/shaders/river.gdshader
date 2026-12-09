// River, canal and lake water (spec 0014 shading pass).
//
// Geometry provides two attributes per vertex:
//   UV.x  = local water width in metres (2 x distance to the bank)
//   UV.y  = estimated flow speed in metres/second (0 = still water)
//   UV2   = downstream velocity in world XZ (zero = use the wind)
//
// The surface is lit from two scrolling tiling normal maps, the procedural sky
// is reflected with a Fresnel term, the directional sun produces a glint, the
// opaque depth buffer gives the water depth used for colour and a soft shore,
// and far water fades to the orthophoto so it matches the photo imagery.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled,
    diffuse_burley, specular_disabled;

uniform sampler2D normal_a : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D normal_b : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D depth_texture : hint_depth_texture, filter_nearest;
uniform sampler2D ortho_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec4 ortho_rect = vec4(-200000.0, -200000.0, 400000.0, 400000.0);
uniform float ortho_enabled = 0.0;
uniform float ortho_fade_start = 4500.0;
uniform float ortho_fade_end = 22000.0;

#include "river_light.gdshaderinc"

uniform vec2 wind_dir = vec2(-0.707, 0.707);
uniform float wind_speed = 2.5;

uniform float ripple_scale_a = 0.32;
uniform float ripple_scale_b = 0.09;
uniform float ripple_strength = 0.38;
uniform float surface_alpha = 0.90;
uniform float shore_fade_depth = 0.65;
uniform vec2 river_render_origin;
uniform bool globe_source = false;
instance uniform bool fade_to_bank_mask = false;
instance uniform bool mapped_surface = false;
uniform bool lod_debug = false;

varying vec3 world_pos;
varying vec3 world_normal;
varying vec3 bank_edges;
varying vec2 source_pos;

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(mod(i, 2048.0));
    float b = hash12(mod(i + vec2(1.0, 0.0), 2048.0));
    float c = hash12(mod(i + vec2(0.0, 1.0), 2048.0));
    float d = hash12(mod(i + vec2(1.0, 1.0), 2048.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    bank_edges = CUSTOM0.xyz;
    source_pos = CUSTOM1.xy;
}

void fragment() {
    float horizontal = distance(CAMERA_POSITION_WORLD.xz, world_pos.xz);
    if (fade_to_bank_mask && horizontal >= 7800.0) {
        discard;
    }
    vec2 flow = UV2;
    float flow_length = length(flow);
    if (flow_length < 0.01) {
        flow = wind_dir;
    } else {
        flow /= flow_length;
    }
    float width = max(UV.x, 1.0);
    float speed = max(UV.y, 0.0);
    // Slow turbidity variation so a long reach is not one flat colour.
    vec2 p = globe_source ? source_pos : world_pos.xz + river_render_origin;
    float tint = 0.5 + 0.5 * value_noise(p * 0.0035);

    // Keep the texture frame fixed while flow varies across the bank. Rotating
    // the world coordinates by the local flow made ripples jump at triangles.
    vec2 drift = UV2 * 0.75 + wind_dir * wind_speed * 0.08;
    float phase_a = fract(TIME / 6.0);
    float phase_b = fract(phase_a + 0.5);
    float flow_blend = 1.0 - abs(2.0 * phase_a - 1.0);
    vec2 base = p - (6.0 * phase_a) * drift;
    vec2 uv_b = (p - (6.0 * phase_b) * (drift * 0.65 + wind_dir * 0.12)) * ripple_scale_b;
    vec3 n_b = texture(normal_b, uv_b).xyz * 2.0 - 1.0;

    // Two staggered advected layers crossfade at their resets, so a varying
    // velocity field cannot accumulate minutes of distortion. The swell stays
    // wind-driven underneath them.
    vec2 uv_a = base * ripple_scale_a;
    vec3 n_a = texture(normal_a, uv_a).xyz * 2.0 - 1.0;
    vec2 uv_c = (p - TIME * wind_dir * 0.12) * ripple_scale_a * 0.16;
    vec3 n_c = texture(normal_a, uv_c).xyz * 2.0 - 1.0;

    float strength = ripple_strength * mix(1.35, 0.75, smoothstep(30.0, 220.0, width))
        * (0.65 + 0.35 * clamp(wind_speed / 6.0, 0.0, 1.0))
        * (0.55 + 0.9 * tint);
    vec2 slope = (mix(n_b.xy, n_a.xy, flow_blend) * 1.55 + n_c.xy * 0.85) * strength;
    slope -= flow * dot(slope, flow) * (0.25 * smoothstep(0.1, 0.8, speed));
    vec3 world_normal_mapped = normalize(
        world_normal + vec3(slope.x, 0.0, slope.y));
    NORMAL = normalize((VIEW_MATRIX * vec4(world_normal_mapped, 0.0)).xyz);

    vec3 view_dir = normalize(CAMERA_POSITION_WORLD - world_pos);
    float camera_distance = length(CAMERA_POSITION_WORLD - world_pos);
    float view_dot = clamp(dot(world_normal_mapped, view_dir), 0.0, 1.0);
    float fresnel = river_fresnel(view_dot);

    // Water depth from the opaque scene; near the bank it approaches zero,
    // which softens the edge and turns the colour shallow/green.
    float water_depth = 2.0;
    if (camera_distance < 9000.0) {
        // VERTEX.z is the negative view-space distance of this fragment, so
        // scene + VERTEX.z is the thickness of water along the view ray.
        float depth = texture(depth_texture, SCREEN_UV).r;
        vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, depth);
        vec4 view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
        float scene_depth = -view.z / view.w;
        water_depth = max(0.0, scene_depth + VERTEX.z);
    }
    // At a grazing angle a shallow shelf can be many metres thick along
    // the sight ray. Blend the mapped bank by vertical depth instead.
    float bank_depth = mapped_surface && camera_distance < 9000.0
        ? water_depth * clamp(abs(view_dir.y), 0.15, 1.0) : water_depth;

    float wide = smoothstep(18.0, 180.0, width);
    vec3 narrow_colour = vec3(0.020, 0.040, 0.027); // green-brown, turbid
    vec3 broad_colour = vec3(0.009, 0.030, 0.042);  // blue-green, clearer
    vec3 body = mix(narrow_colour, broad_colour, wide);
    body *= 0.88 + 0.24 * tint;
    float bank_distance = min(bank_edges.x, min(bank_edges.y, bank_edges.z));
    float natural_shore = mapped_surface
        ? 1.0 - smoothstep(0.0, clamp(width * 0.08, 0.65, 3.0), bank_distance) : 0.0;
    // The interpolated edge distances describe only real natural banks, not
    // tile cuts or quays. Integrate their coverage over the projected pixel.
    float bank_softness = clamp(fwidth(bank_distance), 0.65, 12.0);
    float bank_coverage = mapped_surface ? smoothstep(0.0, bank_softness, bank_distance) : 1.0;

    float deep = smoothstep(1.0, 4.5, water_depth);
    body *= mix(1.0, 0.76, deep);
    float shallow = 1.0 - smoothstep(0.12, 1.7, bank_depth);
    body = mix(body, mix(vec3(0.11, 0.12, 0.085), vec3(0.085, 0.12, 0.105), wide),
        shallow * 0.5);
    body = mix(body, vec3(0.065, 0.10, 0.046), 0.22 * natural_shore);

    // A little wind chop on still water so lakes are not mirror-flat.
    float wind_chop = smoothstep(30.0, 220.0, width) * 0.35;

    vec3 reflected = reflect(-view_dir, world_normal_mapped);
    vec3 reflection = river_sky(reflected) * fresnel;

    // Blinn glint on the rippled normal; broad and soft on a choppy surface.
    vec3 light = normalize(sun_direction);
    vec3 half_vector = normalize(view_dir + light);
    float rough = mix(0.055, 0.16, clamp(wind_speed / 12.0, 0.0, 1.0));
    float power = 2.0 / (rough * rough) - 2.0;
    float ndh = max(dot(world_normal_mapped, half_vector), 0.0);
    float glint = pow(ndh, power);
    // A broad, low-power sheen keeps the sun's side of the water from going
    // completely matte when the sharp glint is out of frame.
    glint += pow(ndh, 24.0) * 0.12;
    // One sun lobe, with Fresnel at the reflecting facet. A second hard
    // sun disc in the sky term used to wash out whole bends near the glint.
    glint *= river_fresnel(dot(view_dir, half_vector)) * (0.4 + wind_chop);
    vec3 glint_colour = sun_color * glint * sun_energy * 3.2;

    // Fade far water to the orthophoto so it matches the photo imagery.
    float fade = 0.0;
    if (!fade_to_bank_mask && ortho_enabled > 0.5) {
        fade = smoothstep(ortho_fade_start, ortho_fade_end, camera_distance);
        if (fade > 0.001) {
            vec2 source_relative = globe_source ? source_pos - river_render_origin : world_pos.xz;
            vec2 uv = clamp((source_relative - ortho_rect.xy) / ortho_rect.zw,
                vec2(0.0), vec2(1.0));
            vec3 photo = texture(ortho_tex, uv).rgb;
            body = mix(body, photo * vec3(0.78, 0.95, 1.04), fade);
            reflection *= 1.0 - fade * 0.85;
            glint_colour *= 1.0 - fade;
        }
    }

    // Distance-faded bank-edge froth & fast-water ripple foam (speed > 1.2 m/s),
    // keyed to source-grid coordinates so floating-origin rebases never swim/pop.
    float river_foam = 0.0;
    vec3 river_foam_scatter = vec3(0.0);
    if (camera_distance < 1800.0 && speed > 0.55 && flow_length > 0.45 && width > 18.0) {
        float foam_dist = (1.0 - smoothstep(450.0, 1600.0, camera_distance))
            * smoothstep(18.0, 55.0, width);
        float foam_detail = 1.0 - smoothstep(120.0, 500.0, camera_distance);
        float flow_activity = smoothstep(0.55, 1.30, speed);
        float fast_factor = smoothstep(1.20, 1.95, speed);

        vec2 adv_a = p - (6.0 * phase_a) * UV2 * 0.85;
        vec2 adv_b = p - (6.0 * phase_b) * UV2 * 0.85;
        float n_bank_macro = value_noise(p * 0.032);
        float n_edge_a = value_noise(adv_a * 0.09);
        float n_edge_b = value_noise(adv_b * 0.09);
        float n_edge = mix(n_edge_b, n_edge_a, flow_blend);
        float n_lace = mix(0.58, value_noise(mix(adv_b, adv_a, flow_blend) * 0.22), foam_detail);

        float bank_froth = 0.0;
        if (mapped_surface) {
            float d_bank = bank_distance + (n_bank_macro - 0.5) * 0.95;
            float bank_band = smoothstep(0.22, 0.70, bank_distance)
                * (1.0 - smoothstep(0.85, 2.20, d_bank));
            bank_froth = bank_band * natural_shore
                * smoothstep(0.30, 0.78, n_edge * 0.60 + n_lace * 0.40)
                * (0.32 * flow_activity + 0.28 * fast_factor);
        }

        float rapid_foam = 0.0;
        if (fast_factor > 0.001) {
            vec2 across_f = vec2(-flow.y, flow.x);
            vec2 r_a = vec2(dot(adv_a, across_f) * 0.055, dot(adv_a, flow) * 0.018);
            vec2 r_b = vec2(dot(adv_b, across_f) * 0.055, dot(adv_b, flow) * 0.018);
            float riffle_a = value_noise(r_a + vec2(n_bank_macro * 1.4, 0.0));
            float riffle_b = value_noise(r_b + vec2(n_bank_macro * 1.4, 0.0));
            float riffle = mix(riffle_b, riffle_a, flow_blend);
            float steep_slope = clamp(length(slope) * 1.1, 0.0, 1.0);
            float patch_env = smoothstep(0.35, 0.80, n_bank_macro);
            rapid_foam = smoothstep(0.60, 0.94, riffle * 0.62 + steep_slope * 0.24 + patch_env * 0.20)
                * smoothstep(0.24, 0.76, n_lace + 0.24)
                * fast_factor * 0.42;
        }

        river_foam = clamp(max(bank_froth, rapid_foam) * foam_dist, 0.0, 0.58);
        if (river_foam > 0.001) {
            vec3 river_foam_albedo = vec3(0.76, 0.80, 0.78);
            body = mix(body, river_foam_albedo, river_foam);
            reflection *= 1.0 - river_foam * 0.85;
            glint_colour *= 1.0 - river_foam * 0.90;
            vec3 sky_amb = mix(sky_horizon, sky_top, 0.40);
            river_foam_scatter = river_foam_albedo * (
                sun_color * (sun_energy * 0.10)
                + sky_amb * (0.08 * clamp(sun_energy, 0.02, 1.2))
            ) * river_foam;
        }
    }

    ALBEDO = body;
    ROUGHNESS = mix(0.92, 0.98, river_foam);
    METALLIC = 0.0;
    SPECULAR = 0.0;
    EMISSION = reflection + glint_colour + river_foam_scatter;

    // Keep narrow centreline rivers legible even when the terrain beneath
    // them is coarser than their width.
    float blend_depth = mapped_surface ? mix(0.35, 1.10, wide) : shore_fade_depth;
    float shore = smoothstep(0.02, blend_depth, bank_depth);
    float alpha = surface_alpha * mix(0.10, 1.0, shore) * (1.0 - 0.42 * natural_shore);
    alpha = max(alpha, river_foam * 0.72 * smoothstep(0.02, 0.12, bank_depth));
    // Still water reflects more sky and reads slightly more transparent.
    float geometry = fade_to_bank_mask ? 1.0 - smoothstep(4500.0, 7800.0, horizontal) : 1.0;
    ALPHA = clamp(alpha * mix(0.94, 1.0, fresnel) * geometry * bank_coverage, 0.0, 1.0);
    if (lod_debug) {
        ALBEDO = vec3(0.0);
        EMISSION = vec3(0.03, 0.15, 0.95);
    }
}
