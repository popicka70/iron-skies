// Near forest tree material (spec 0017): alpha-tested leaf cards with a small
// deterministic wind sway. Trunks use a separate StandardMaterial3D surface, so
// this shader only sees crowns. MultiMesh custom data x carries a stable phase.
shader_type spatial;
render_mode cull_disabled, depth_prepass_alpha, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float wind_strength = 0.11;
uniform float alpha_scissor = 0.34;

void vertex() {
    float phase = INSTANCE_CUSTOM.x * 6.2831853;
    float height = clamp(VERTEX.y / 18.0, 0.0, 1.6);
    float gust = sin(TIME * 1.4 + phase) + 0.35 * sin(TIME * 2.9 + phase * 2.3);
    VERTEX.x += gust * wind_strength * height * height * 2.4;
    VERTEX.z += cos(TIME * 1.1 + phase) * wind_strength * height * height * 1.5;
}

void fragment() {
    vec4 texel = texture(albedo_tex, UV);
    ALBEDO = texel.rgb * COLOR.rgb;
    ALPHA = texel.a;
    ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
    ROUGHNESS = 0.88;
    SPECULAR = 0.14;
    BACKLIGHT = vec3(0.10, 0.15, 0.06);
}
