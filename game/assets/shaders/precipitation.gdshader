// Camera-local toroidal precipitation volume (rain, snow, sleet and hail).
// Protected project-original shader (ADR-0015).
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform vec3 box_size = vec3(40.0, 25.0, 40.0);
uniform vec3 precip_scroll = vec3(0.0);
uniform vec3 snow_scroll = vec3(0.0);
uniform vec3 hail_scroll = vec3(0.0);
// Speed past the eye.
uniform vec3 apparent_vel = vec3(0.0, -7.5, 0.0);
uniform vec3 snow_vel = vec3(0.0, -1.2, 0.0);
uniform vec3 hail_vel = vec3(0.0, -16.0, 0.0);
uniform float hail_intensity : hint_range(0.0, 1.0) = 0.0;
// 0 dry snow, 1 rain; in between flakes are wet: smaller, darker and heavier.
uniform float melt : hint_range(0.0, 1.0) = 0.0;
uniform float rain_intensity : hint_range(0.0, 1.0) = 0.0;
uniform float snow_intensity : hint_range(0.0, 1.0) = 0.0;
uniform float time_sec = 0.0;
uniform float near_fade_start = 1.1;
uniform float near_fade_end = 2.4;
uniform vec3 rain_color : source_color = vec3(0.68, 0.74, 0.82);
uniform vec3 snow_color : source_color = vec3(0.90, 0.94, 0.98);
uniform float lightning_flash : hint_range(0.0, 1.0) = 0.0;

varying float v_alpha;
varying float v_kind; // 0 rain, 1 snow, 2 hail

// The eye mixes what it sees within about a fiftieth of a second, so everything that moves is a streak.
const float EYE_SEC = 0.02;

void vertex() {
    vec4 seed = INSTANCE_CUSTOM; // (rx, ry, rz, unit_t) in [0, 1)
    float total_int = clamp(rain_intensity + snow_intensity, 0.0, 1.0);
    v_alpha = 0.0;
    v_kind = 0.0;
    if (seed.w > total_int || total_int <= 0.001) {
        POSITION = vec4(2.0, 2.0, 2.0, 1.0);
    } else {
        float hash = fract(seed.w * 13.73 + seed.x * 7.19);
        bool hail = hash < 0.22 * hail_intensity;
        bool snow = !hail && fract(hash * 17.31) < snow_intensity / total_int;
        v_kind = hail ? 2.0 : (snow ? 1.0 : 0.0);

        vec3 offset = seed.xyz + (hail ? hail_scroll : snow ? snow_scroll : precip_scroll) / box_size;
        if (snow) {
            float phase = seed.w * 6.2831853 + seed.y * 12.56637;
            float sway = 0.55 * (1.0 - melt);
            offset.x += sin(time_sec * 1.35 + phase) * (sway / box_size.x);
            offset.z += cos(time_sec * 1.10 + phase * 1.3) * (sway / box_size.z);
        }

        vec3 rel = fract(offset - CAMERA_POSITION_WORLD / box_size) - 0.5;
        vec3 center = CAMERA_POSITION_WORLD + rel * box_size;
        vec3 to_cam = CAMERA_POSITION_WORLD - center;
        float cam_dist = length(to_cam);
        vec3 view_dir = cam_dist > 1e-4 ? to_cam / cam_dist : vec3(0.0, 0.0, 1.0);

        // Widths are larger than life, or nothing could be seen at 20 m.
        float width = hail ? mix(0.022, 0.045, fract(seed.x * 5.7))
            : snow ? mix(0.050, 0.105, fract(seed.z * 9.31)) * mix(1.0, 0.5, melt)
            : mix(0.008, 0.015, fract(seed.x * 5.7));
        vec3 vel = hail ? hail_vel : snow ? snow_vel : apparent_vel;
        float speed = length(vel);
        vec3 along = speed > 0.05 ? vel / speed : vec3(0.0, -1.0, 0.0);
        vec3 side = cross(view_dir, along);
        float side_len = length(side);
        side = side_len > 1e-3 ? side / side_len : INV_VIEW_MATRIX[0].xyz;
        // Seen from the front a streak is short but never thinner than the drop itself.
        vec3 up = normalize(cross(side, view_dir));
        float len = clamp(speed * EYE_SEC, hail || snow ? width : 0.12, 2.6);
        vec3 stretch = along * max(len - width, 0.0) + up * width;
        vec3 world_pos = center + side * (VERTEX.x * width) + stretch * VERTEX.y;

        // The same light spread over a longer streak; by the root, because thin streaks count for more.
        float thin = sqrt(clamp((hail || snow ? 1.6 * width : 0.16) / len, 0.0, 1.0));
        float near_fade = smoothstep(near_fade_start, near_fade_end, cam_dist);
        float far_fade = 1.0 - smoothstep(box_size.x * 0.34, box_size.x * 0.48, cam_dist);
        float intensity_fade = smoothstep(seed.w, min(1.0, seed.w + 0.08), total_int);
        v_alpha = near_fade * far_fade * intensity_fade * thin
            * (hail ? 0.95 : snow ? mix(0.88, 0.50, melt) : 0.42);
        POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(world_pos, 1.0);
    }
}

void fragment() {
    if (v_alpha <= 0.002) {
        discard;
    }

    vec2 p = UV * 2.0 - 1.0;
    float alpha;
    vec3 col;
    if (v_kind > 0.5) {
        alpha = smoothstep(1.0, v_kind > 1.5 ? 0.55 : 0.12, dot(p, p)) * v_alpha;
        col = mix(snow_color, rain_color, v_kind > 1.5 ? 0.15 : 0.6 * melt) + vec3(0.25, 0.30, 0.40) * lightning_flash;
    } else {
        float rx = 1.0 - abs(p.x);
        float ry = 1.0 - abs(p.y);
        alpha = smoothstep(0.0, 0.85, rx) * smoothstep(0.0, 0.58, ry) * v_alpha;
        col = rain_color + vec3(0.35, 0.42, 0.55) * lightning_flash;
    }

    if (alpha <= 0.003) {
        discard;
    }

    ALBEDO = col;
    ALPHA = alpha;
}
