#[compute]
#version 450

// Startup GPU procedural LUT baker: 32x32x32 RGBA8 seamless high-frequency
// Worley FBM detail erosion texture for volumetric cloud billow margins.
// Protected project-original shader (ADR-0015).

layout(local_size_x = 8, local_size_y = 8, local_size_z = 4) in;

layout(rgba8, set = 0, binding = 0) uniform writeonly image3D out_detail_noise;

vec3 hash33_tile(vec3 p, float period) {
    p = mod(p, period);
    vec3 q = vec3(
        dot(p, vec3(127.1, 311.7, 74.7)),
        dot(p, vec3(269.5, 183.3, 246.1)),
        dot(p, vec3(113.5, 271.9, 124.6))
    );
    return fract(sin(q) * 43758.5453123);
}

float worley_tile(vec3 uvw, float freq) {
    vec3 p = uvw * freq;
    vec3 i = floor(p);
    vec3 f = fract(p);
    float min_d2 = 10.0;
    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 cell = vec3(float(x), float(y), float(z));
                vec3 rnd = hash33_tile(i + cell, freq);
                vec3 diff = cell + rnd - f;
                min_d2 = min(min_d2, dot(diff, diff));
            }
        }
    }
    return clamp(1.0 - sqrt(min_d2), 0.0, 1.0);
}

float worley_fbm(vec3 uvw, float freq) {
    float w0 = worley_tile(uvw, freq);
    float w1 = worley_tile(uvw, freq * 2.0);
    float w2 = worley_tile(uvw, freq * 4.0);
    return clamp(w0 * 0.625 + w1 * 0.250 + w2 * 0.125, 0.0, 1.0);
}

void main() {
    ivec3 gid = ivec3(gl_GlobalInvocationID.xyz);
    ivec3 dim = imageSize(out_detail_noise);
    if (gid.x >= dim.x || gid.y >= dim.y || gid.z >= dim.z) {
        return;
    }

    vec3 uvw = (vec3(gid) + 0.5) / vec3(dim);
    // Stretch 3D Worley FBM octaves to full [0, 1] contrast so detail erosion carves
    // crisp billowing cauliflower lobes and wispy margins instead of soft cotton balls.
    float r = smoothstep(0.22, 0.78, worley_fbm(uvw, 4.0));
    float g = smoothstep(0.22, 0.78, worley_fbm(uvw, 8.0));
    float b = smoothstep(0.22, 0.78, worley_fbm(uvw, 16.0));
    imageStore(out_detail_noise, gid, vec4(r, g, b, 1.0));
}
