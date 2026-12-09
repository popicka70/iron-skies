// Sea and large-lake surface for the continental theatre (spec 0014 shading pass).
//
// The plane is larger than the map so the horizon is always hidden. A polder
// (negative land) must not be covered by it, so the shared sea/water mask
// discards fragments over land cells. Unknown cells keep the water surface,
// matching the height fallback for the sea, lakes and rivers.
//
// Lighting matches the river shader: wind-driven ripples from two tiling normal
// maps, Fresnel sky reflection, a sun glint, depth-based shallow colour and a
// soft shore, and a far fade to the orthophoto.
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled,
    diffuse_burley, specular_disabled;

uniform sampler2D mask_tex : filter_nearest_mipmap, repeat_disable;
uniform vec4 mask_rect = vec4(-100000.0, -600000.0, 1.0, 1.0);
uniform float mask_enabled = 0.0;
uniform sampler2D inland_tex : filter_nearest, repeat_disable;
uniform vec4 inland_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform bool inland_enabled = false;
// Match the far terrain's earth curvature (spec 0015); the plane is subdivided so
// the sea sinks with the horizon instead of covering curved lowland.
uniform float curvature = 0.0;
uniform float globe_outer_m = 100000.0;
instance uniform vec3 globe_grid = vec3(0.0);
const float EARTH_RADIUS = 6371000.0;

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
uniform vec3 sky_solar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_antisolar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 fog_light_color : source_color = vec3(0.65, 0.72, 0.80);
uniform float fog_sky_affect = 0.30;
uniform float fog_aerial_perspective = 0.65;
uniform float fog_begin = 55000.0;
uniform float fog_end = 100000.0;
uniform float fog_curve = 2.0;
uniform float fog_density = 1.0;
uniform float low_sun_weight = 0.0;
uniform float overcast_weight = 0.0;

uniform vec2 wind_dir = vec2(-0.707, 0.707);
uniform float wind_speed = 2.5;
uniform float wave_scale_a = 0.045;
uniform float wave_scale_b = 0.014;
uniform float wave_strength = 0.22;
uniform float surface_alpha = 0.93;
uniform float shore_fade_depth = 1.4;

varying vec3 world_pos;
varying vec2 source_pos;

// Exact azimuthal horizon colour + low-sun Mie glow matching sky_atmosphere.gdshader
// at EYEDIR.y = 0, so grazing reflections and the curved-horizon fade blend seamlessly
// into the sky on both the solar and antisolar sides.
vec3 azimuthal_horizon(vec3 ray_dir) {
    vec3 horizon_col = sky_horizon;
    if (low_sun_weight > 0.001) {
        float solar_glow = low_sun_weight * (1.0 - overcast_weight * 0.85);
        vec2 ray_h = ray_dir.xz;
        vec2 sun_h = sun_direction.xz;
        float ray_len = length(ray_h);
        float sun_len = length(sun_h);
        float cos_az = (ray_len > 1e-4 && sun_len > 1e-4)
            ? dot(ray_h / ray_len, sun_h / sun_len)
            : 0.0;
        float solar_w = smoothstep(-0.35, 0.92, cos_az);
        float anti_w = smoothstep(0.10, -0.85, cos_az);
        horizon_col = mix(sky_horizon, sky_solar_horizon, solar_w * 0.85);
        horizon_col = mix(horizon_col, sky_antisolar_horizon, anti_w * 0.80);

        vec3 h_dir = ray_len > 1e-4 ? vec3(ray_h.x / ray_len, 0.0, ray_h.y / ray_len) : vec3(0.0, 0.0, 1.0);
        float sun_dot_h = clamp(dot(normalize(sun_direction), h_dir), 0.0, 1.0);
        float mie_broad = pow(sun_dot_h, 3.0) * 0.38 + pow(sun_dot_h, 14.0) * 0.60;
        float mie_corona = pow(sun_dot_h, 110.0) * 1.45;
        horizon_col += sky_solar_horizon * mie_broad * solar_glow * 0.80;
        horizon_col += sun_color * mie_corona * solar_glow * 1.10;
    }
    return horizon_col;
}

vec3 sky_reflection(vec3 reflected) {
    float h = clamp(reflected.y, 0.0, 1.0);
    vec3 hor = azimuthal_horizon(reflected);
    vec3 colour = mix(hor, sky_top, pow(h, 0.45));
    float sun = max(dot(reflected, normalize(sun_direction)), 0.0);
    colour += sun_color * (pow(sun, 1400.0) * 26.0 + pow(sun, 36.0) * 0.22);
    return colour;
}

void vertex() {
    vec3 world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    if (curvature > 0.0) {
        vec2 delta = world.xz - CAMERA_POSITION_WORLD.xz;
        float distance = length(delta);
        float ramp = smoothstep(10500.0, 18500.0, distance);
        float drop = dot(delta, delta) / (2.0 * EARTH_RADIUS) * ramp * curvature;
        VERTEX.y -= drop;
        world.y -= drop;
    }
    world_pos = world;
    source_pos = globe_grid.z > 0.5 ? UV + globe_grid.xy : world.xz;
}

uniform bool lod_debug = false;

void fragment() {
    bool era_water = false;
    if (mask_enabled > 0.5) {
        vec2 mask_uv = (source_pos - mask_rect.xy) / mask_rect.zw;
        float mask_inside = step(0.0, mask_uv.x) * step(mask_uv.x, 1.0)
            * step(0.0, mask_uv.y) * step(mask_uv.y, 1.0);
        vec3 mask = texture(mask_tex, clamp(mask_uv, vec2(0.0), vec2(1.0))).rgb;
        era_water = mask_inside > 0.5 && mask.g > 0.5;
        if (mask_inside > 0.5 && mask.r > 0.5 && mask.g < 0.5) {
            discard;
        }
        if (inland_enabled && !era_water) {
            vec2 uv_inland = (source_pos - inland_rect.xy) / inland_rect.zw;
            if (all(greaterThanEqual(uv_inland, vec2(0.0))) && all(lessThan(uv_inland, vec2(1.0)))
                && texture(inland_tex, uv_inland).r > 0.5) {
                discard;
            }
        }
    }

    vec2 flow = normalize(wind_dir + vec2(1e-5, 0.0));
    vec2 across = vec2(-flow.y, flow.x);
    float drift = max(wind_speed, 1.0) * 0.28;
    vec2 p = world_pos.xz;
    vec2 uv_a = vec2(dot(p, across), dot(p, flow) - TIME * drift) * wave_scale_a;
    vec2 flow_b = normalize(flow + across * 0.55);
    vec2 across_b = vec2(-flow_b.y, flow_b.x);
    vec2 uv_b = vec2(dot(p, across_b), dot(p, flow_b) - TIME * drift * 0.7)
        * wave_scale_b;
    vec3 n_a = texture(normal_a, uv_a).xyz * 2.0 - 1.0;
    vec3 n_b = texture(normal_b, uv_b).xyz * 2.0 - 1.0;

    float swell = 0.75 + 0.35 * sin(world_pos.x * 0.0009 + world_pos.z * 0.0013);
    float strength = wave_strength * swell
        * (0.45 + 0.55 * clamp(wind_speed / 8.0, 0.0, 1.0));
    vec2 slope = (n_a.xy * 1.2 + n_b.xy) * strength;
    vec3 n = normalize(vec3(across.x * slope.x + flow.x * slope.y, 1.0,
        across.y * slope.x + flow.y * slope.y));
    NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);

    vec3 view_dir = normalize(CAMERA_POSITION_WORLD - world_pos);
    float camera_distance = length(CAMERA_POSITION_WORLD - world_pos);
    float fresnel = 0.02 + 0.98 * pow(1.0 - clamp(dot(n, view_dir), 0.0, 1.0), 5.0);

    float water_depth = 8.0;
    if (camera_distance < 9000.0) {
        float depth = texture(depth_texture, SCREEN_UV).r;
        vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, depth);
        vec4 view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
        float scene_depth = -view.z / view.w;
        water_depth = max(0.0, scene_depth + VERTEX.z);
    }

    // Deep sea is a dark blue-green; the shelf turns greener and lighter.
    vec3 body = vec3(0.016, 0.055, 0.080);
    float shallow = 1.0 - smoothstep(0.3, 9.0, water_depth);
    body = mix(body, vec3(0.055, 0.115, 0.105), shallow * 0.75);
    body *= 0.94 + 0.12 * sin(world_pos.x * 0.0007 + world_pos.z * 0.0011);

    vec3 reflected = reflect(-view_dir, n);
    vec3 reflection = sky_reflection(reflected) * fresnel;

    vec3 light = normalize(sun_direction);
    vec3 half_vector = normalize(view_dir + light);
    float rough = mix(0.07, 0.22, clamp(wind_speed / 14.0, 0.0, 1.0));
    float power = 2.0 / (rough * rough) - 2.0;
    float glint = pow(max(dot(n, half_vector), 0.0), power);
    glint *= (0.3 + 0.7 * fresnel) * (0.35 + 0.65 * clamp(wind_speed / 8.0, 0.0, 1.0));
    vec3 glint_colour = sun_color * glint * sun_energy * 3.6;

    float fade = 0.0;
    if (ortho_enabled > 0.5) {
        vec2 uv_raw = (source_pos - ortho_rect.xy) / ortho_rect.zw;
        float ortho_margin = smoothstep(0.0, 0.08, uv_raw.x) * (1.0 - smoothstep(0.92, 1.0, uv_raw.x))
            * smoothstep(0.0, 0.08, uv_raw.y) * (1.0 - smoothstep(0.92, 1.0, uv_raw.y));
        fade = smoothstep(ortho_fade_start, ortho_fade_end, camera_distance) * ortho_margin;
        if (fade > 0.001) {
            vec2 uv = clamp(uv_raw, vec2(0.0), vec2(1.0));
            vec3 photo = texture(ortho_tex, uv).rgb;
            body = mix(body, photo * vec3(0.82, 0.96, 1.04), fade * 0.72);
            // Preserve grazing Fresnel sky reflection at distance so the far sea never
            // collapses into a dark band before reaching the curved horizon.
            reflection *= 1.0 - fade * 0.55 * (1.0 - fresnel);
            glint_colour *= 1.0 - fade;
        }
    }

    // Wind chop breaks up the horizon a little; a flat plane at range reads
    // like painted paper, so keep some normal variation at distance too.
    ALBEDO = body;
    ROUGHNESS = 0.9;
    METALLIC = 0.0;
    SPECULAR = 0.0;
    EMISSION = reflection + glint_colour;

    float shore = smoothstep(0.02, shore_fade_depth, water_depth);
    float alpha = clamp(surface_alpha * mix(0.08, 1.0, shore), 0.0, 1.0);
    // Beyond the shallow shoreline shelf (1.2..4.0 m) or 9 km depth-texture cutoff,
    // the open sea is fully opaque so underwater terrain/chunk boundaries never bleed through.
    float deep_opaque = max(
        smoothstep(1.2, 4.0, water_depth),
        smoothstep(8000.0, 9500.0, camera_distance));
    alpha = mix(alpha, 1.0, deep_opaque);

    if (globe_grid.z > 0.5 || curvature > 0.5) {
        vec3 view_ray = normalize(world_pos - CAMERA_POSITION_WORLD);
        vec3 sky_h = azimuthal_horizon(view_ray);
        vec3 horizon_sky = mix(sky_h, fog_light_color, fog_sky_affect);
        float height = max(CAMERA_POSITION_WORLD.y - 0.3, 1.0);
        float tangent = sqrt(height * (2.0 * EARTH_RADIUS + height));
        float haze = smoothstep(0.55 * tangent, 0.96 * tangent, camera_distance);
        ALBEDO *= 1.0 - haze;
        EMISSION = mix(EMISSION, horizon_sky, haze);
        alpha = mix(alpha, 1.0, haze);
    }

    ALPHA = alpha;
    if (lod_debug) {
        ALBEDO = vec3(0.0);
        EMISSION = vec3(0.02, 0.85, 0.95);
    }
}
