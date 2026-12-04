// River, canal and lake water (spec 0014 shading pass).
//
// Geometry provides two attributes per vertex:
//   UV.x  = local water width in metres (2 x distance to the bank)
//   UV.y  = estimated flow speed in metres/second (0 = still water)
//   UV2   = downstream direction in world XZ (unit, zero = use the wind)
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

uniform vec3 sun_direction = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 0.94, 0.82);
uniform float sun_energy = 1.4;
uniform vec3 sky_top : source_color = vec3(0.16, 0.34, 0.66);
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);

uniform vec2 wind_dir = vec2(-0.707, 0.707);
uniform float wind_speed = 2.5;

uniform float ripple_scale_a = 0.32;
uniform float ripple_scale_b = 0.09;
uniform float ripple_strength = 0.38;
uniform float surface_alpha = 0.90;
uniform float shore_fade_depth = 0.65;
instance uniform bool fade_to_bank_mask = false;

varying vec3 world_pos;
varying vec3 world_normal;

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

vec3 sky_reflection(vec3 reflected) {
    float h = clamp(reflected.y, 0.0, 1.0);
    vec3 colour = mix(sky_horizon, sky_top, pow(h, 0.45));
    float sun = max(dot(reflected, normalize(sun_direction)), 0.0);
    colour += sun_color * (pow(sun, 1400.0) * 26.0 + pow(sun, 36.0) * 0.22);
    return colour;
}

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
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
    vec2 across = vec2(-flow.y, flow.x);

    float width = max(UV.x, 1.0);
    float speed = max(UV.y, 0.0);
    // Slow turbidity variation so a long reach is not one flat colour.
    float tint = 0.5 + 0.5 * value_noise(world_pos.xz * 0.0035);

    // The surface plane is horizontal; build a tangent frame from the flow
    // direction and sum the two ripple layers into a world-space normal.
    float drift = speed * 0.75 + wind_speed * 0.08;
    vec2 p = world_pos.xz;
    vec2 base = vec2(dot(p, across), dot(p, flow) - TIME * drift);
    // The second layer travels slightly across the flow, which breaks up the
    // regular downstream streaks and reads as wind-driven chop.
    vec2 flow_b = normalize(flow + across * 0.45);
    vec2 across_b = vec2(-flow_b.y, flow_b.x);
    vec2 uv_b = vec2(dot(p, across_b), dot(p, flow_b) - TIME * drift * 0.6)
        * ripple_scale_b;
    vec3 n_b = texture(normal_b, uv_b).xyz * 2.0 - 1.0;

    // Domain-warp the fine layer with the broad one so the tiling pattern does
    // not read as a woven grid, and add a third, very broad swell from the same
    // fine map at a much larger scale.
    vec2 uv_a = (base + n_b.xy * 0.8) * ripple_scale_a;
    vec3 n_a = texture(normal_a, uv_a).xyz * 2.0 - 1.0;
    vec2 uv_c = (base + n_b.xy * 2.0) * ripple_scale_a * 0.16;
    vec3 n_c = texture(normal_a, uv_c).xyz * 2.0 - 1.0;

    float strength = ripple_strength * mix(1.35, 0.75, smoothstep(30.0, 220.0, width))
        * (0.65 + 0.35 * clamp(wind_speed / 6.0, 0.0, 1.0))
        * (0.55 + 0.9 * tint);
    vec2 slope = (n_a.xy + n_b.xy * 0.75 + n_c.xy * 0.85) * strength;
    vec3 world_normal_mapped = normalize(
        world_normal + vec3(across.x, 0.0, across.y) * slope.x
        + vec3(flow.x, 0.0, flow.y) * slope.y);
    NORMAL = normalize((VIEW_MATRIX * vec4(world_normal_mapped, 0.0)).xyz);

    vec3 view_dir = normalize(CAMERA_POSITION_WORLD - world_pos);
    float camera_distance = length(CAMERA_POSITION_WORLD - world_pos);
    float view_dot = clamp(dot(world_normal_mapped, view_dir), 0.0, 1.0);
    float fresnel = 0.02 + 0.98 * pow(1.0 - view_dot, 5.0);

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

    float wide = smoothstep(18.0, 180.0, width);
    vec3 narrow_colour = vec3(0.020, 0.040, 0.027); // green-brown, turbid
    vec3 broad_colour = vec3(0.009, 0.030, 0.042);  // blue-green, clearer
    vec3 body = mix(narrow_colour, broad_colour, wide);
    body *= 0.88 + 0.24 * tint;

    float deep = smoothstep(1.0, 4.5, water_depth);
    body *= mix(1.0, 0.76, deep);
    float shallow = 1.0 - smoothstep(0.12, 1.7, water_depth);
    body = mix(body, mix(vec3(0.11, 0.12, 0.085), vec3(0.085, 0.12, 0.105), wide),
        shallow * 0.5);

    // A little wind chop on still water so lakes are not mirror-flat.
    float wind_chop = smoothstep(30.0, 220.0, width) * 0.35;

    vec3 reflected = reflect(-view_dir, world_normal_mapped);
    vec3 reflection = sky_reflection(reflected) * fresnel;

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
    glint *= (0.35 + 0.65 * fresnel) * (0.4 + wind_chop);
    vec3 glint_colour = sun_color * glint * sun_energy * 3.2;

    // Fade far water to the orthophoto so it matches the photo imagery.
    float fade = 0.0;
    if (!fade_to_bank_mask && ortho_enabled > 0.5) {
        fade = smoothstep(ortho_fade_start, ortho_fade_end, camera_distance);
        if (fade > 0.001) {
            vec2 uv = clamp((world_pos.xz - ortho_rect.xy) / ortho_rect.zw,
                vec2(0.0), vec2(1.0));
            vec3 photo = texture(ortho_tex, uv).rgb;
            body = mix(body, photo * vec3(0.78, 0.95, 1.04), fade);
            reflection *= 1.0 - fade * 0.85;
            glint_colour *= 1.0 - fade;
        }
    }

    ALBEDO = body;
    ROUGHNESS = 0.92;
    METALLIC = 0.0;
    SPECULAR = 0.0;
    EMISSION = reflection + glint_colour;

    float shore = smoothstep(0.02, shore_fade_depth, water_depth);
    float alpha = surface_alpha * mix(0.10, 1.0, shore);
    // Still water reflects more sky and reads slightly more transparent.
    float geometry = fade_to_bank_mask ? 1.0 - smoothstep(4500.0, 7800.0, horizontal) : 1.0;
    ALPHA = clamp(alpha * mix(0.94, 1.0, fresnel) * geometry, 0.0, 1.0);
}
