// Procedural additive flare, aviation lamp, beacon and navigation-light halo shader.
// Protected project-original shader (ADR-0015). Zero external textures.
//
// Shared by:
//   1. Batched 1944 night airfield MultiMeshInstance3D (gooseneck paraffin flares, green
//      approach-threshold bar, red stop bar, dim blue taxi markers, Watch Office red
//      obstruction beacon, warm balcony/windsock tungsten glow).
//   2. Fleet-wide aircraft navigation lights (Port RED, Starboard GREEN, Tail WHITE)
//      and gear-down forward landing-light lens halo.
//
// MultiMesh per-instance attributes:
//   COLOR.rgb          = linear lamp/flame hue
//   INSTANCE_CUSTOM.x  = base billboard diameter in metres
//   INSTANCE_CUSTOM.y  = kind code:
//                          0.00 = gooseneck paraffin flame (flickering teardrop + amber halo)
//                          0.25 = crisp aviation lamp / nav light (jewel core + halo + subtle star)
//                          0.50 = dim blackout-shielded blue dispersal/taxi marker
//                          0.75 = pulsing red Watch Office aviation obstruction beacon
//                          1.00 = soft shielded warm tungsten Watch Office / windsock glow
//   INSTANCE_CUSTOM.z  = deterministic phase seed [0..1]
//   INSTANCE_CUSTOM.w  = per-instance intensity multiplier
shader_type spatial;
render_mode blend_add, depth_draw_never, cull_disabled, unshaded, shadows_disabled, fog_disabled;

uniform float night_factor : hint_range(0.0, 1.0) = 0.0;
uniform float flare_time = 0.0;
uniform float distance_scale_gain = 0.0036;
uniform float max_distance_boost_m = 3.2;
uniform float distance_attenuation = 0.00016;
uniform float directional_forward : hint_range(0.0, 1.0) = 0.0;

varying vec3 v_color;
varying float v_kind;
varying float v_phase;
varying float v_intensity;
varying float v_dist;

void vertex() {
    vec3 center_w = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
    vec3 to_cam = CAMERA_POSITION_WORLD - center_w;
    float dist = length(to_cam);
    vec3 cam_dir = dist > 1e-4 ? (to_cam / dist) : vec3(0.0, 0.0, 1.0);

    float base_size = max(0.05, INSTANCE_CUSTOM.x);
    float kind_code = INSTANCE_CUSTOM.y;
    float phase = INSTANCE_CUSTOM.z;
    float inst_intensity = INSTANCE_CUSTOM.w;

    if (directional_forward > 0.5) {
        vec3 fwd_w = normalize(-MODEL_MATRIX[2].xyz);
        float facing = dot(fwd_w, cam_dir);
        inst_intensity *= smoothstep(-0.12, 0.38, facing);
    }

    // Gentle distance-adaptive optical glare growth so flare paths and wingtip nav lights
    // remain crisp points of light from 2-5 km approach range without ballooning close up.
    float scaled_size = base_size + clamp(dist * distance_scale_gain, 0.0, max_distance_boost_m);
    if (night_factor <= 0.0005 || inst_intensity <= 0.0005) {
        scaled_size = 0.0;
    }

    vec3 center_v = (VIEW_MATRIX * vec4(center_w, 1.0)).xyz;
    vec2 corner = VERTEX.xy * scaled_size;
    if (kind_code < 0.12) {
        // Paraffin flame rises slightly above the gooseneck burner spout.
        corner.y += scaled_size * 0.12;
    }

    vec3 pos_v = center_v + vec3(corner.x, corner.y, 0.0);
    pos_v.z += min(0.16, dist * 0.015);
    POSITION = PROJECTION_MATRIX * vec4(pos_v, 1.0);

    v_color = COLOR.rgb;
    v_kind = kind_code;
    v_phase = phase * 6.2831853;
    v_intensity = inst_intensity * night_factor;
    v_dist = dist;
}

void fragment() {
    if (v_intensity <= 0.0005) {
        discard;
    }

    vec2 p = UV * 2.0 - 1.0;
    float r2 = dot(p, p);
    if (r2 >= 1.0) {
        discard;
    }

    float r = sqrt(r2);
    float edge_fade = 1.0 - smoothstep(0.62, 1.0, r);
    float t = flare_time;
    float ph = v_phase;

    vec3 glow = vec3(0.0);

    if (v_kind < 0.12) {
        // 1. Gooseneck paraffin flare pot: organic wind-flickered teardrop flame + warm amber halo.
        float flicker = 0.84 + 0.16 * (
            0.50 * sin(t * 7.3 + ph)
            + 0.34 * sin(t * 14.1 + ph * 2.31)
            + 0.16 * sin(t * 23.7 + ph * 3.87));
        float sway = sin(t * 8.9 + ph * 4.1) * 0.045 * clamp(p.y + 0.35, 0.0, 1.0);
        vec2 fp = vec2((p.x - sway) * 1.45, (p.y + 0.08) * 0.92);
        float fr2 = dot(fp, fp);

        float wick_core = exp(-fr2 * 48.0);
        float flame_body = exp(-fr2 * 13.5);
        float halo = exp(-r2 * 4.2) * 0.44;

        vec3 hot_white = vec3(1.0, 0.90, 0.56);
        vec3 flame_col = mix(v_color, hot_white, clamp(wick_core * 0.82, 0.0, 0.85));
        glow = (flame_col * (wick_core * 1.55 + flame_body * 0.95) + v_color * halo) * flicker;
    } else if (v_kind < 0.38) {
        // 2. Crisp aviation lamp (green threshold / red stop bar / aircraft nav & landing lights).
        float shimmer = 0.96 + 0.04 * sin(t * 6.0 + ph * 2.0);
        float core = exp(-r2 * 56.0);
        float halo = exp(-r2 * 8.2) * 0.42;
        float cross_h = exp(-abs(p.y) * 28.0) * exp(-abs(p.x) * 5.0);
        float cross_v = exp(-abs(p.x) * 28.0) * exp(-abs(p.y) * 5.0);
        float star = (cross_h + cross_v) * 0.14;

        vec3 hot_center = mix(v_color, vec3(1.0, 0.98, 0.94), 0.36);
        glow = (hot_center * (core * 1.65) + v_color * (halo + star)) * shimmer;
    } else if (v_kind < 0.62) {
        // 3. Dim blackout-shielded blue dispersal/taxiway guide marker.
        float core = exp(-r2 * 30.0);
        float halo = exp(-r2 * 6.2) * 0.34;
        vec3 hot_blue = mix(v_color, vec3(0.72, 0.88, 1.0), 0.32);
        glow = hot_blue * (core * 0.95) + v_color * halo;
    } else if (v_kind < 0.88) {
        // 4. Slow-pulsing ruby-red Watch Office / tower aviation obstruction beacon.
        float wave = 0.5 + 0.5 * sin(t * 2.35 + ph);
        float pulse = 0.36 + 0.64 * wave * wave;
        float core = exp(-r2 * 32.0);
        float halo = exp(-r2 * 4.0) * 0.62;
        vec3 hot_red = mix(v_color, vec3(1.0, 0.82, 0.72), 0.35);
        glow = (hot_red * (core * 1.75) + v_color * halo) * pulse;
    } else {
        // 5. Soft shielded warm tungsten Watch Office balcony / windsock glow.
        float core = exp(-r2 * 14.0) * 0.42;
        float halo = exp(-r2 * 3.6) * 0.48;
        glow = v_color * (core + halo);
    }

    float atten = exp(-v_dist * distance_attenuation);
    ALBEDO = glow * (v_intensity * edge_fade * atten);
    ALPHA = 1.0;
}
