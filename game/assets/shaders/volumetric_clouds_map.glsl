#[compute]
#version 450

// Mixes two time steps of a cloud map into the map that the raymarcher and the shadow pass read
// (spec 0082 step 10). Protected project-original shader (ADR-0015).

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 0) uniform sampler2DArray tex_steps;
layout(rgba16f, set = 0, binding = 1) uniform writeonly image2DArray out_shown;

layout(push_constant, std430) uniform Params {
    vec2 shift_from; // window of the older step relative to the newer one, in texture units
    float blend;     // share of the newer step
    int size;
    int layer_from;
    int layer_to;
    int layer_shown;
    int pad0;
} p;

void main() {
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= p.size || px.y >= p.size) {
        return;
    }

    vec2 uv = (vec2(px) + 0.5) / float(p.size);
    vec4 newer = textureLod(tex_steps, vec3(uv, float(p.layer_to)), 0.0);
    vec2 uv_from = uv + p.shift_from;
    bool covered = all(greaterThanEqual(uv_from, vec2(0.0))) && all(lessThanEqual(uv_from, vec2(1.0)));
    vec4 older = covered ? textureLod(tex_steps, vec3(uv_from, float(p.layer_from)), 0.0) : newer;
    imageStore(out_shown, ivec3(px, p.layer_shown), mix(older, newer, p.blend));
}
