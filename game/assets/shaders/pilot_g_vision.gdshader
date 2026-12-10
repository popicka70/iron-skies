shader_type canvas_item;
render_mode unshaded, blend_mix;

// WWII unpressurized pilot G-force visual physiology overlay:
//   - Positive-G peripheral grey-out (rod-weighted luminance desaturation + soft silvery mist)
//   - Sustained positive-G organic radial blackout tunnel vision framing the central gunsight
//   - Negative-G translucent warm crimson-amber capillary redout haze
// Strictly hidden (Visible = false) whenever PilotGVisionSample.Active == false (0 draw calls).

uniform sampler2D screen_tex : hint_screen_texture, repeat_disable, filter_linear_mipmap;
uniform float grey_out : hint_range(0.0, 1.0) = 0.0;
uniform float blackout : hint_range(0.0, 1.0) = 0.0;
uniform float tunnel_strength : hint_range(0.0, 1.0) = 0.0;
uniform float red_out : hint_range(0.0, 1.0) = 0.0;
uniform float pulse_phase = 0.0;

float hash21(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.62 * value_noise(p);
    v += 0.38 * value_noise(p * 2.07 + vec2(13.7, -7.3));
    return v;
}

void fragment() {
    vec2 uv = SCREEN_UV;
    vec3 base_col = texture(screen_tex, uv).rgb;

    float any_fx = max(max(grey_out, blackout), max(tunnel_strength, red_out));
    if (any_fx <= 0.0005) {
        COLOR = vec4(base_col, 1.0);
    } else {
        // Aspect-corrected binocular coordinates centered on cockpit optical/gunsight axis.
        float aspect = SCREEN_PIXEL_SIZE.y / max(SCREEN_PIXEL_SIZE.x, 1e-6);
        vec2 delta = uv - vec2(0.5, 0.47);
        // Natural human binocular field is slightly wider horizontally than vertically.
        vec2 p = vec2(delta.x * mix(1.0, aspect, 0.68), delta.y);
        float r = length(p) * 2.0; // 0 at gunsight center, ~1.0 at top/bottom edge
        float ang = atan(p.y, p.x);

        // Organic physiological edge undulation & systolic cardiac throb.
        float heartbeat = 0.5 + 0.5 * sin(pulse_phase * 1.8 + 0.38 * sin(pulse_phase * 1.8));
        float lobe = 0.036 * sin(ang * 3.0 + pulse_phase * 0.35)
                   + 0.025 * cos(ang * 5.0 - pulse_phase * 0.28)
                   + 0.016 * sin(ang * 8.0 + pulse_phase * 0.52);

        float cloud = fbm2(p * 6.5 + vec2(pulse_phase * 0.04, -pulse_phase * 0.03));
        float fine_mottle = fbm2(p * 14.0 - vec2(pulse_phase * 0.05, pulse_phase * 0.035));
        float r_org = r + (lobe + (cloud - 0.5) * 0.18) * any_fx;

        // Subtle peripheral visual acuity softening (keeps central reflector gunsight razor sharp).
        float periph_blur_mask = smoothstep(0.24, 0.95, r_org)
            * clamp(grey_out * 0.55 + blackout * 0.65 + red_out * 0.65, 0.0, 1.0);
        vec3 col = base_col;
        if (periph_blur_mask > 0.01) {
            vec2 off = SCREEN_PIXEL_SIZE * (2.2 * periph_blur_mask);
            vec3 blur_col = (
                texture(screen_tex, clamp(uv + vec2( off.x,  off.y * 0.6), vec2(0.001), vec2(0.999))).rgb +
                texture(screen_tex, clamp(uv + vec2(-off.x,  off.y * 0.6), vec2(0.001), vec2(0.999))).rgb +
                texture(screen_tex, clamp(uv + vec2( off.x * 0.6, -off.y), vec2(0.001), vec2(0.999))).rgb +
                texture(screen_tex, clamp(uv + vec2(-off.x * 0.6, -off.y), vec2(0.001), vec2(0.999))).rgb
            ) * 0.25;
            col = mix(col, blur_col, periph_blur_mask * 0.58);
        }

        // --- 1. Positive-G Grey-Out (rod-dominated peripheral desaturation + silvery mist) ---
        if (grey_out > 0.0005) {
            // Scotopic (rod-shifted) luminance as oxygen-sensitive cones fade before rods.
            float luma = dot(col, vec3(0.25, 0.63, 0.12));
            vec3 scotopic = vec3(luma) * vec3(0.96, 0.99, 1.03);

            float grey_inner = mix(0.76, 0.12, grey_out);
            float grey_outer = mix(1.30, 0.66, grey_out);
            float grey_radial = smoothstep(grey_inner, grey_outer, r_org);

            // Keep central gunsight vivid during moderate grey-out; progressively desaturate outward.
            float desat_weight = clamp(grey_out * (0.14 + 0.86 * grey_radial), 0.0, 1.0);
            col = mix(col, scotopic, desat_weight);

            // Soft peripheral luminance compression & milky grey-out haze before blackout deepens.
            float grey_edge = smoothstep(0.28, 1.15, r_org);
            float grey_dim = grey_out * grey_edge * 0.36;
            col *= (1.0 - grey_dim);

            float grey_mist = grey_out * (1.0 - blackout * 0.85) * grey_edge * (0.16 + 0.10 * cloud);
            col = mix(col, vec3(0.32, 0.34, 0.36), clamp(grey_mist, 0.0, 0.34));
        }

        // --- 2. Positive-G Organic Radial Blackout Tunnel Vision ---
        if (tunnel_strength > 0.0005 || blackout > 0.0005) {
            float pulse_shift = (heartbeat - 0.5) * 0.032 * (0.35 + 0.65 * blackout);
            // Smooth aperture closure around the central reflector gunsight cone.
            float collapse = smoothstep(0.76, 1.0, blackout);
            float tunnel_inner = max(0.0, mix(0.86, 0.18, pow(tunnel_strength, 0.85)) * (1.0 - collapse) + pulse_shift);
            float feather_width = mix(0.64, 0.44, blackout) * (1.0 - 0.62 * smoothstep(0.82, 1.0, blackout));
            float tunnel_outer = tunnel_inner + max(0.08, feather_width);

            float tunnel_mask = smoothstep(tunnel_inner, tunnel_outer, r_org);

            // Subtle organic cloudy edge grain along the tunnel boundary (never flat banding).
            float rim_band = tunnel_mask * (1.0 - tunnel_mask) * 4.0;
            float grain = (hash21(FRAGCOORD.xy + vec2(fract(pulse_phase) * 31.7, 7.1)) - 0.5) * 0.045;
            float organic_dark = clamp(tunnel_mask + rim_band * ((fine_mottle - 0.5) * 0.16 + grain), 0.0, 1.0);

            float periph_dark = organic_dark * (0.26 * tunnel_strength + 0.74 * smoothstep(0.0, 0.72, blackout));
            // Keep the central gunsight readable at +7.2 G; full blackout only at extreme +8.5+ G.
            float center_veil = smoothstep(0.55, 1.0, blackout) * (0.12 + 0.86 * smoothstep(0.78, 1.0, blackout));
            float total_dark = clamp(max(periph_dark, center_veil), 0.0, 0.985);

            vec3 blackout_void = vec3(0.008, 0.010, 0.014);
            col = mix(col, blackout_void, total_dark);
        }

        // --- 3. Negative-G Translucent Warm Crimson-Amber Capillary Redout ---
        if (red_out > 0.0005) {
            // Slight lower-field bias (conjunctival / lower-lid engorgement) + radial periphery.
            float lower_bias = clamp((uv.y - 0.35) * 0.32, 0.0, 0.22);
            float red_radial = smoothstep(0.14, 1.12, r_org + lower_bias);

            // Organic capillary mottling & systolic venous pulse in the periphery.
            float cap_ridge = 1.0 - abs(fine_mottle * 2.0 - 1.0);
            float cap_tex = mix(cloud, cap_ridge, 0.45);
            float red_pulse = 0.94 + 0.12 * heartbeat;

            // Translucent optical absorption (blood transmits warm red-amber, absorbs green/blue).
            float absorb_weight = clamp(red_out * (0.28 + 0.72 * red_radial) * red_pulse, 0.0, 0.96);
            vec3 blood_filter = vec3(1.06, 0.30, 0.19);
            vec3 filtered = col * mix(vec3(1.0), blood_filter, absorb_weight);

            // Warm crimson-amber translucent scatter veil (brighter amber over sky, deep crimson at edges).
            float scene_luma = dot(col, vec3(0.299, 0.587, 0.114));
            vec3 crimson_deep = vec3(0.38, 0.025, 0.020);
            vec3 crimson_warm = vec3(0.74, 0.145, 0.060);
            vec3 veil_col = mix(crimson_deep, crimson_warm, clamp(scene_luma * 0.80, 0.0, 1.0));
            veil_col *= (0.84 + 0.28 * cap_tex);

            float veil_alpha = clamp(
                red_out * (0.10 + 0.68 * red_radial) * (0.86 + 0.22 * cap_tex) * red_pulse,
                0.0,
                0.82);
            col = mix(filtered, veil_col, veil_alpha);
        }

        COLOR = vec4(clamp(col, vec3(0.0), vec3(1.0)), 1.0);
    }
}
