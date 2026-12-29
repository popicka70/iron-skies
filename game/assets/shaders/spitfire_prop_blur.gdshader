shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled;

// Fleet-wide showcase motion-blur propeller disc shader (default values preserve
// spitfire-mk9 Rotol 4-blade 100% bit-identically).
// Activated for all 24 propeller aircraft via AircraftVisual.UsesShowcasePropBlur(aircraftId);
// turbojets keep their static axial compressor faces untouched.

uniform float rpm_norm : hint_range(0.0, 1.0) = 0.85;
uniform float spin_phase = 0.0;
uniform float cockpit_view : hint_range(0.0, 1.0) = 0.0;
uniform float tip_vapour : hint_range(0.0, 1.0) = 0.0;
uniform float blade_count : hint_range(2.0, 5.0) = 4.0;
uniform float inner_radius : hint_range(0.05, 0.35) = 0.122;
uniform vec3 blade_color = vec3(0.017, 0.019, 0.022);
uniform vec3 tip_color = vec3(0.46, 0.31, 0.042);
uniform float tip_band_strength : hint_range(0.0, 1.0) = 1.0;

varying float v_slice;
varying vec3 v_right_view;
varying vec3 v_up_view;

void vertex() {
    v_slice = COLOR.r;
    // Disc local +X and +Y axes transformed into view space for radial anisotropy.
    v_right_view = normalize((MODELVIEW_MATRIX * vec4(1.0, 0.0, 0.0, 0.0)).xyz);
    v_up_view = normalize((MODELVIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
}

void fragment() {
    vec2 p = UV * 2.0 - 1.0;
    float r = length(p);
    if (r > 1.0 || r < inner_radius - 0.007) {
        discard;
    }

    float angle = atan(p.y, p.x);
    float speed = clamp(rpm_norm, 0.0, 1.0);

    // Inner spinner/hub clearance (Spitfire default: 0.122..0.195) and feathered tip.
    // Exterior view feathers slightly earlier toward the tips so shutter spokes taper naturally.
    float inner = smoothstep(inner_radius, inner_radius + 0.068, r);
    float outer_start = mix(0.835, 0.900, cockpit_view);
    float outer = 1.0 - smoothstep(outer_start, 1.000, r);

    // Paddle-blade chord envelope: widest across mid-span (r ~ 0.28..0.68), tapering at tips.
    float chord = mix(0.68, 1.0, smoothstep(0.14, 0.34, r))
                * mix(1.0, 0.46, smoothstep(0.65, 0.97, r));
    // Physical 1/r angular blade solidity in exterior view: bold dark paddle roots near spinner
    // and inner-mid span (r ~ 0.15..0.70) tapering cleanly toward feathered translucent tips.
    float hub_solidity = mix(1.48, 0.76, smoothstep(0.16, 0.84, r));
    float radial_profile = mix(chord * hub_solidity, chord, cockpit_view);

    // N-blade swept motion blur with slight pitch-twist lag across axial slices & radius.
    float slice_offset = (v_slice - 0.5) * 0.16;
    float twist_angle = angle + spin_phase + slice_offset + r * 0.15;
    float wave_n = 0.5 + 0.5 * cos(blade_count * twist_angle);
    float wave_n_trail = 0.5 + 0.5 * cos(blade_count * twist_angle - 0.48);
    float wave_n_trail2 = 0.5 + 0.5 * cos(blade_count * twist_angle - 0.92);

    // Exterior view (Spec 0154): camera-shutter swept dark N-blade spokes even at cruise RPM;
    // cockpit view keeps its original subtle, unobstructed sweep for pilot visibility.
    float sharpness_cockpit = mix(2.5, 1.15, smoothstep(0.05, 0.85, speed));
    float sharpness_ext = mix(2.85, 2.05, smoothstep(0.05, 0.85, speed));
    float sharpness = mix(sharpness_ext, sharpness_cockpit, cockpit_view);
    float blade_pulse = pow(wave_n, sharpness);
    float strobe_cockpit = 0.68 * blade_pulse + 0.32 * pow(wave_n_trail, max(1.0, sharpness * 0.72));
    float strobe_ext = 0.62 * blade_pulse
                     + 0.27 * pow(wave_n_trail, max(1.0, sharpness * 0.64))
                     + 0.11 * pow(wave_n_trail2, max(1.0, sharpness * 0.48));
    float strobe = mix(strobe_ext, strobe_cockpit, cockpit_view);

    // Subtle concentric radial motion streaks from spinning blade paint & micro-wear.
    float micro_ring = 0.93 + 0.07 * sin(r * 86.0 + 0.4) * cos(r * 39.0 - 0.9);

    float base_fill_ext = mix(0.055, 0.175, smoothstep(0.0, 0.75, speed));
    float base_fill_cockpit = mix(0.065, 0.245, smoothstep(0.0, 0.75, speed));
    float base_fill = mix(base_fill_ext, base_fill_cockpit, cockpit_view);

    float strobe_amp_ext = mix(0.74, 0.56, smoothstep(0.05, 0.85, speed));
    float strobe_amp_cockpit = mix(0.50, 0.175, smoothstep(0.05, 0.85, speed));
    float strobe_amp = mix(strobe_amp_ext, strobe_amp_cockpit, cockpit_view);

    float density = (base_fill + strobe_amp * strobe) * radial_profile * inner * outer * micro_ring;

    // Authentic 4-inch tip warning band (r ~ 0.915..0.985) — subtle painted tips,
    // never an opaque neon ring; muted further from cockpit rear view.
    float tip_band = smoothstep(0.910, 0.935, r) * (1.0 - smoothstep(0.968, 0.996, r));
    vec3 blade_col = blade_color;
    // Deepen charcoal core of exterior shutter spokes so blades read bold against bright sky.
    blade_col = mix(blade_col, blade_col * 0.52, strobe * 0.65 * (1.0 - cockpit_view));
    float root_metal = (1.0 - smoothstep(inner_radius + 0.038, inner_radius + 0.158, r)) * inner;
    blade_col = mix(blade_col, vec3(0.055, 0.058, 0.062), root_metal * 0.34);

    float tip_mix = tip_band * tip_band_strength * mix(0.74, 0.28, cockpit_view);
    vec3 albedo = mix(blade_col, tip_color, tip_mix);

    // Slight tip read at exterior cruise without creating a glowing halo.
    density += tip_band * tip_band_strength * mix(0.015, 0.036, speed) * (0.50 + 0.50 * strobe) * outer * mix(1.0, 0.25, cockpit_view);

    // Compensate for 3 stacked axial slices: soften face-on overlap, preserve edge-on presence.
    float ndotv = abs(dot(normalize(NORMAL), normalize(VIEW)));
    float slice_norm = mix(1.25, mix(2.25, 2.65, cockpit_view), smoothstep(0.08, 0.65, ndotv));
    float alpha = density / slice_norm;

    // From inside the cockpit, the pilot focuses past the prop at infinity: keep it subtle and clean.
    alpha *= mix(1.0, 0.28, cockpit_view);

    // Optional humid-air propeller-tip vapour condensation ring (strictly 0 in dry/calm air).
    if (tip_vapour > 0.002) {
        float vap_ring = smoothstep(0.905, 0.955, r) * (1.0 - smoothstep(0.972, 1.000, r));
        float vap_swirl = 0.72 + 0.28 * sin(angle * blade_count + spin_phase * 1.4 + v_slice * 2.1);
        float vap_alpha = vap_ring * vap_swirl * tip_vapour * 0.26 * mix(1.0, 0.22, cockpit_view);
        albedo = mix(albedo, vec3(0.92, 0.94, 0.97), clamp(vap_alpha * 2.5, 0.0, 0.85));
        alpha = clamp(alpha + vap_alpha, 0.0, 0.82);
    }

    ALBEDO = albedo;
    ROUGHNESS = mix(0.48, 0.40, tip_band * tip_band_strength);
    METALLIC = 0.05;
    ALPHA = clamp(alpha, 0.0, mix(0.82, 0.72, cockpit_view));
}

void light() {
    vec2 p = UV * 2.0 - 1.0;
    float r = max(length(p), 1e-4);
    vec2 dir = p / r;

    // Radial blade axis in view space: anisotropic satin sheen perpendicular to radial blade axis.
    vec3 radial_v = normalize(dir.x * v_right_view + dir.y * v_up_view);
    vec3 h = normalize(LIGHT + VIEW);
    float bow_tie = pow(max(0.0, 1.0 - abs(dot(h, radial_v))), 9.0);
    float inner_fade = smoothstep(inner_radius + 0.038, inner_radius + 0.178, r);
    float outer_fade = 1.0 - smoothstep(0.86, 0.990, r);
    float tip_band = smoothstep(0.910, 0.935, r) * (1.0 - smoothstep(0.968, 0.996, r));

    // Double-sided diffuse illumination (slightly deeper shadow side on exterior blades).
    float ndotl = abs(dot(NORMAL, LIGHT));
    vec3 light_energy = LIGHT_COLOR * ATTENUATION;
    float amb_fill = mix(0.24, 0.30, cockpit_view);
    DIFFUSE_LIGHT += ALBEDO * light_energy * (amb_fill + (1.0 - amb_fill) * ndotl);

    // Modulate exterior satin sheen along the actual swept shutter spokes for crisp grazing glint.
    float light_twist = atan(p.y, p.x) + spin_phase + (v_slice - 0.5) * 0.16 + r * 0.15;
    float light_spoke = 0.45 + 0.55 * pow(0.5 + 0.5 * cos(blade_count * light_twist), 1.8);
    vec3 sheen_tint = mix(vec3(0.76, 0.79, 0.82), vec3(0.90, 0.70, 0.26), tip_band * tip_band_strength * 0.55);
    float sheen_strength = mix(0.048 * light_spoke, 0.026 * 0.22, cockpit_view) * inner_fade * outer_fade;
    SPECULAR_LIGHT += light_energy * sheen_tint * bow_tie * sheen_strength;
}
