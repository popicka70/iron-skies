// Mid forest billboard material (spec 0017): crossed quads whose UVs index the
// two-view impostor atlas baked from the near meshes. A gentle sway keeps the
// tree line from looking frozen; alpha scissor keeps it cheap.
shader_type spatial;
render_mode cull_disabled, depth_prepass_alpha, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float wind_strength = 0.035;
uniform float alpha_scissor = 0.38;

void vertex() {
    float phase = INSTANCE_CUSTOM.x * 6.2831853;
    float height = clamp(VERTEX.y / 22.0, 0.0, 1.4);
    float gust = sin(TIME * 1.2 + phase) + 0.3 * sin(TIME * 2.4 + phase);
    VERTEX.x += gust * wind_strength * height * height * 2.0;
    VERTEX.z += cos(TIME * 0.9 + phase) * wind_strength * height * height * 1.2;
}

void fragment() {
    vec4 texel = texture(albedo_tex, UV);
    ALBEDO = texel.rgb * COLOR.rgb;
    ALPHA = texel.a;
    ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
    ROUGHNESS = 0.9;
    SPECULAR = 0.1;
    BACKLIGHT = vec3(0.08, 0.12, 0.05);
}
