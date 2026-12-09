// Cumulus billboard shader with Henyey-Greenstein forward scattering, thin-edge
// silver lining, and azimuthal sky-dome ambient lift (mirrored in CloudLightingModel.cs).
// Uses Godot's standard shaded Lambert+IBL base so midday front/side-lit clouds match
// the Sprite3D baseline within Delta-E <= 2 while backlit dawn/dusk clouds glow warmly.
// Protected project-original shader (ADR-0015).
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D cloud_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec3 cloud_tint : source_color = vec3(0.97, 0.98, 1.0);
uniform float cloud_alpha = 0.90;

uniform vec3 sun_direction = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 1.0, 1.0);
uniform vec3 sun_disc_color : source_color = vec3(1.0, 0.94, 0.82);
uniform float sun_energy = 1.4;

uniform vec3 sky_top : source_color = vec3(0.15, 0.32, 0.62);
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_solar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform vec3 sky_antisolar_horizon : source_color = vec3(0.68, 0.76, 0.84);
uniform float low_sun_weight = 0.0;
uniform float overcast_weight = 0.0;
uniform vec3 fog_light_color : source_color = vec3(0.65, 0.72, 0.80);
uniform float fog_sky_affect = 0.30;
uniform float fog_aerial_perspective = 0.65;
uniform float fog_begin = 55000.0;
uniform float fog_end = 100000.0;
uniform float fog_curve = 2.0;
uniform float fog_density = 1.0;
uniform float globe_fade_in_begin = 0.0;
uniform float globe_fade_in_end = 0.0;
uniform float globe_fade_out_begin = 0.0;
uniform float globe_fade_out_end = 0.0;
uniform float lightning_flash = 0.0;
uniform bool use_vertex_color = false;

varying vec3 v_world_pos;
varying vec4 v_instance_modulate;

float hg_isotropic_norm(float mu, float g) {
    float g2 = g * g;
    float denom = max(1.0 + g2 - 2.0 * g * mu, 1e-4);
    return (1.0 - g2) / (denom * sqrt(denom));
}

vec3 azimuthal_sky_horizon(vec3 ray_dir) {
    vec3 hor = sky_horizon;
    if (low_sun_weight > 0.001) {
        float solar_glow = low_sun_weight * (1.0 - overcast_weight * 0.75);
        vec2 ray_h = ray_dir.xz;
        vec2 sun_h = sun_direction.xz;
        float ray_len = length(ray_h);
        float sun_len = length(sun_h);
        float cos_az = (ray_len > 1e-4 && sun_len > 1e-4)
            ? dot(ray_h / ray_len, sun_h / sun_len)
            : 0.0;
        float solar_w = smoothstep(-0.35, 0.92, cos_az);
        float anti_w = smoothstep(0.10, -0.85, cos_az);
        hor = mix(sky_horizon, sky_solar_horizon, solar_w * 0.85);
        hor = mix(hor, sky_antisolar_horizon, anti_w * 0.80);

        vec3 h_dir = ray_len > 1e-4 ? vec3(ray_h.x / ray_len, 0.0, ray_h.y / ray_len) : vec3(0.0, 0.0, 1.0);
        float sun_dot_h = clamp(dot(normalize(sun_direction), h_dir), 0.0, 1.0);
        float mie_broad = pow(sun_dot_h, 3.0) * 0.38 + pow(sun_dot_h, 14.0) * 0.60;
        float mie_corona = pow(sun_dot_h, 110.0) * 1.45;
        hor += sky_solar_horizon * mie_broad * solar_glow * 0.72;
        hor += sun_disc_color * mie_corona * solar_glow * 0.85;
    }
    return hor;
}

void vertex() {
    float sx = length(MODEL_MATRIX[0].xyz);
    float sy = length(MODEL_MATRIX[1].xyz);
    vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
    vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
    vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;
    v_world_pos = MODEL_MATRIX[3].xyz + cam_right * (VERTEX.x * sx) + cam_up * (VERTEX.y * sy);
    v_instance_modulate = use_vertex_color ? COLOR : vec4(1.0);
    // Standard spherical billboard preserving automatic depth fog, IBL and directional light.
    MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
        vec4(cam_right * sx, 0.0),
        vec4(cam_up * sy, 0.0),
        vec4(cam_fwd, 0.0),
        MODEL_MATRIX[3]);
    NORMAL = vec3(0.0, 0.0, 1.0);
}

void fragment() {
    vec4 tex = texture(cloud_tex, UV);
    float alpha = tex.a * cloud_alpha * v_instance_modulate.a;
    float cam_dist = length(v_world_pos - CAMERA_POSITION_WORLD);
    alpha *= smoothstep(20.0, 75.0, cam_dist);
    if (globe_fade_out_end > globe_fade_out_begin) {
        if (globe_fade_in_end > globe_fade_in_begin) {
            alpha *= smoothstep(globe_fade_in_begin, globe_fade_in_end, cam_dist);
        }
        alpha *= 1.0 - smoothstep(globe_fade_out_begin, globe_fade_out_end, cam_dist);
    }
    if (alpha < 0.004) {
        discard;
    }

    vec3 local_tint = cloud_tint * v_instance_modulate.rgb;
    ALBEDO = local_tint;
    ROUGHNESS = 1.0;
    METALLIC = 0.0;
    SPECULAR = 0.0;
    ALPHA = alpha;

    vec3 view_dir = normalize(v_world_pos - CAMERA_POSITION_WORLD);
    vec3 sun_dir = normalize(sun_direction);
    // +1 when looking directly toward sun (backlit), -1 when front-lit.
    float cos_theta = clamp(dot(view_dir, sun_dir), -1.0, 1.0);

    // Zero emission on front/side-lit midday poses (low_sun_weight == 0 and cos_theta < 0.60)
    // so midday clouds remain visually identical to the Sprite3D baseline.
    float midday_near_sun = smoothstep(0.60, 0.96, cos_theta) * 0.24;
    float scatter_weight = mix(midday_near_sun, 1.0, low_sun_weight);
    vec3 emission = vec3(0.0);
    if (scatter_weight > 0.001 || low_sun_weight > 0.001) {
        float puff_top = clamp(1.0 - UV.y, 0.0, 1.0);

        // Dual-lobe Henyey-Greenstein forward scattering + thin-edge silver lining.
        float p_broad = hg_isotropic_norm(cos_theta, 0.45);
        float p_peak_raw = hg_isotropic_norm(cos_theta, 0.78);
        float p_peak = p_peak_raw / (1.0 + 0.16 * p_peak_raw);
        float edge = 1.0 - smoothstep(0.18, 0.88, tex.a);
        float edge_boost = 0.48 + 0.92 * edge;
        float phase = mix(0.22 * p_broad + 0.28 * p_peak * edge_boost,
            0.36 * p_broad + 0.44 * p_peak * edge_boost, low_sun_weight);

        float backlit = smoothstep(-0.25, 0.65, cos_theta);
        float eff_sun_energy = mix(sun_energy, max(sun_energy, 0.95), low_sun_weight * 0.85);
        vec3 warm_aureole = max(sun_disc_color, sky_solar_horizon * 1.45);
        vec3 base_scatter_col = mix(sun_color, sun_disc_color, 0.55 + 0.45 * edge);
        vec3 scatter_col = mix(base_scatter_col, warm_aureole, low_sun_weight * (0.45 + 0.40 * edge));
        vec3 forward_lit = scatter_col * eff_sun_energy * phase * scatter_weight;

        // Azimuthal sky-coloured backlit ambient lift so low-sun clouds (including regional
        // frontal/overcast decks) never drop darker than the bright dawn horizon sky behind them.
        vec3 hor_sky = azimuthal_sky_horizon(view_dir);
        vec3 sky_amb = mix(hor_sky, sky_top, 0.10 + 0.14 * puff_top);
        vec3 amb_lift = sky_amb * (0.76 + 0.74 * backlit) * low_sun_weight;

        // Keep thin backlit rims & forward-scattered glow bright even when regional storm tint
        // darkens the cloud core (strictly gated on low_sun_weight so midday stays invariant).
        vec3 rim_tint = mix(local_tint, max(local_tint, cloud_tint * vec3(0.96, 0.92, 0.88)),
            (0.48 + 0.52 * edge) * low_sun_weight);
        vec3 wrap_tint = mix(local_tint, max(local_tint, vec3(0.84, 0.82, 0.80)),
            low_sun_weight * (0.55 + 0.42 * backlit));

        emission += rim_tint * forward_lit + wrap_tint * amb_lift;
    }

    if (lightning_flash > 0.001) {
        float storm_body = clamp(1.0 - v_instance_modulate.r * 0.85, 0.15, 1.0);
        emission += vec3(0.75, 0.86, 1.00) * lightning_flash * storm_body * (0.28 + 0.32 * tex.a);
    }

    // Analytical distance haze (fog_disabled prevents Godot VolumetricFog + flat FogLightColor
    // from crushing distant backlit dawn clouds to black silhouettes). At midday (low_sun_weight == 0)
    // this reproduces standard DepthFog aerial perspective; at low sun it blends toward the
    // directional dawn horizon glow.
    float fog_span = max(fog_end - fog_begin, 1.0);
    float fog_u = clamp((cam_dist - fog_begin) / fog_span, 0.0, 1.0);
    float depth_fog = pow(fog_u, max(fog_curve, 0.1)) * fog_density;
    depth_fog *= mix(1.0, 0.58, low_sun_weight);
    if (depth_fog > 0.001) {
        vec3 clear_hor = mix(sky_horizon, fog_light_color, fog_sky_affect);
        vec3 dawn_hor = mix(azimuthal_sky_horizon(view_dir), fog_light_color, fog_sky_affect * 0.45);
        vec3 horizon_col = mix(clear_hor, dawn_hor, low_sun_weight);
        vec3 depth_col = mix(fog_light_color, horizon_col, mix(fog_aerial_perspective, 1.0, low_sun_weight * 0.85));
        ALBEDO *= 1.0 - depth_fog;
        emission = mix(emission, depth_col, depth_fog);
    }
    EMISSION = emission;
}
