// Camera-local toroidal precipitation volume (rain streaks & swirling snowflakes).
// Protected project-original shader (ADR-0015).
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform vec3 box_size = vec3(40.0, 25.0, 40.0);
uniform vec3 precip_scroll = vec3(0.0);
uniform vec3 apparent_vel = vec3(0.0, -14.0, 0.0);
uniform float rain_intensity : hint_range(0.0, 1.0) = 0.0;
uniform float snow_intensity : hint_range(0.0, 1.0) = 0.0;
uniform float time_sec = 0.0;
uniform float near_fade_start = 1.1;
uniform float near_fade_end = 2.4;
uniform vec3 rain_color : source_color = vec3(0.68, 0.74, 0.82);
uniform vec3 snow_color : source_color = vec3(0.90, 0.94, 0.98);
uniform float lightning_flash : hint_range(0.0, 1.0) = 0.0;

varying float v_alpha;
varying float v_is_snow;

void vertex() {
    vec4 seed = INSTANCE_CUSTOM; // (rx, ry, rz, unit_t) in [0, 1)
    float total_int = clamp(rain_intensity + snow_intensity, 0.0, 1.0);
    if (seed.w > total_int || total_int <= 0.001) {
        POSITION = vec4(2.0, 2.0, 2.0, 1.0);
        v_alpha = 0.0;
        v_is_snow = 0.0;
    } else {
        float snow_frac = snow_intensity / total_int;
        float particle_hash = fract(seed.w * 13.73 + seed.x * 7.19);
        float is_snow = particle_hash < snow_frac ? 1.0 : 0.0;
        v_is_snow = is_snow;

        vec3 offset = seed.xyz + precip_scroll / box_size;
        if (is_snow > 0.5) {
            float phase = seed.w * 6.2831853 + seed.y * 12.56637;
            offset.x += sin(time_sec * 1.35 + phase) * (0.55 / box_size.x);
            offset.z += cos(time_sec * 1.10 + phase * 1.3) * (0.55 / box_size.z);
            // Snow falls slower than rain (~2.3 m/s vs ~14 m/s).
            offset.y += time_sec * (11.7 / box_size.y);
        }

        vec3 rel = fract(offset - CAMERA_POSITION_WORLD / box_size) - 0.5;
        vec3 world_center = CAMERA_POSITION_WORLD + rel * box_size;

        vec3 to_cam = CAMERA_POSITION_WORLD - world_center;
        float cam_dist = length(to_cam);
        vec3 view_dir = cam_dist > 1e-4 ? to_cam / cam_dist : vec3(0.0, 0.0, 1.0);

        float near_fade = smoothstep(near_fade_start, near_fade_end, cam_dist);
        float far_fade = 1.0 - smoothstep(box_size.x * 0.34, box_size.x * 0.48, cam_dist);
        float intensity_fade = smoothstep(seed.w, min(1.0, seed.w + 0.08), total_int);

        vec3 world_pos;
        if (is_snow > 0.5) {
            float flake_size = mix(0.065, 0.130, fract(seed.z * 9.31));
            vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
            vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
            world_pos = world_center
                + cam_right * (VERTEX.x * flake_size)
                + cam_up * (VERTEX.y * flake_size);
            v_alpha = near_fade * far_fade * intensity_fade * 0.88;
        } else {
            float speed = length(apparent_vel);
            vec3 streak_dir = speed > 0.1 ? apparent_vel / speed : vec3(0.0, -1.0, 0.0);
            vec3 side = cross(view_dir, streak_dir);
            float side_len = length(side);
            side = side_len > 1e-4 ? side / side_len : INV_VIEW_MATRIX[0].xyz;

            float streak_len = clamp(0.32 + speed * 0.011, 0.32, 1.15);
            float streak_w = mix(0.008, 0.015, fract(seed.x * 5.7));
            world_pos = world_center
                + side * (VERTEX.x * streak_w)
                + streak_dir * (VERTEX.y * streak_len);
            v_alpha = near_fade * far_fade * intensity_fade * 0.26;
        }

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
    if (v_is_snow > 0.5) {
        float r2 = dot(p, p);
        alpha = smoothstep(1.0, 0.12, r2) * v_alpha;
        col = snow_color + vec3(0.25, 0.30, 0.40) * lightning_flash;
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
