// Flat sea surface for the continental theatre.
//
// The plane is larger than the map so the horizon is always hidden. A polder
// (negative land) must not be covered by it, so the shared sea/water mask
// discards fragments over land cells. Unknown cells keep the water surface,
// matching the height fallback for the sea, lakes and rivers.
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

uniform sampler2D mask_tex : filter_nearest_mipmap, repeat_disable;
uniform vec4 mask_rect = vec4(-100000.0, -600000.0, 1.0, 1.0);
uniform float mask_enabled = 0.0;
uniform sampler2D inland_tex : filter_nearest, repeat_disable;
uniform vec4 inland_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform bool inland_enabled = false;
// Match the far terrain's earth curvature (spec 0015); the plane is subdivided so
// the sea sinks with the horizon instead of covering curved lowland.
uniform float curvature = 0.0;
const float EARTH_RADIUS = 6371000.0;

varying vec3 world_pos;

void vertex() {
    vec3 world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    if (curvature > 0.0) {
        vec2 delta = world.xz - CAMERA_POSITION_WORLD.xz;
        float distance = length(delta);
        float ramp = smoothstep(8000.0, 16000.0, distance);
        float drop = dot(delta, delta) / (2.0 * EARTH_RADIUS) * ramp * curvature;
        VERTEX.y -= drop;
        world.y -= drop;
    }
    world_pos = world;
}

void fragment() {
    bool era_water = false;
    if (mask_enabled > 0.5) {
        vec2 mask_uv = (world_pos.xz - mask_rect.xy) / mask_rect.zw;
        float mask_inside = step(0.0, mask_uv.x) * step(mask_uv.x, 1.0)
            * step(0.0, mask_uv.y) * step(mask_uv.y, 1.0);
        vec3 mask = texture(mask_tex, clamp(mask_uv, vec2(0.0), vec2(1.0))).rgb;
        era_water = mask_inside > 0.5 && mask.g > 0.5;
        if (mask_inside > 0.5 && mask.r > 0.5 && mask.g < 0.5) {
            discard;
        }
        if (inland_enabled && !era_water) {
            vec2 uv_inland = (world_pos.xz - inland_rect.xy) / inland_rect.zw;
            if (all(greaterThanEqual(uv_inland, vec2(0.0))) && all(lessThan(uv_inland, vec2(1.0)))
                && texture(inland_tex, uv_inland).r > 0.5) {
                discard;
            }
        }
    }

    ALBEDO = vec3(0.018, 0.052, 0.072);
    ALPHA = 0.62;
    ROUGHNESS = 0.10;
    METALLIC = 0.10;
    SPECULAR = 0.50;
}
