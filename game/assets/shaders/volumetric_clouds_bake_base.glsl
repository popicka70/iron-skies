#[compute]
#version 450

// Startup GPU procedural LUT baker: 128x128x128 RGBA8 seamless tileable
// Perlin-Worley (R) + 3 Worley FBM octaves (G, B, A) with full [0, 1] dynamic range
// for crisp sculptural 3D cumulus shaping.
// Protected project-original shader (ADR-0015).

layout(local_size_x = 8, local_size_y = 8, local_size_z = 4) in;

layout(rgba8, set = 0, binding = 0) uniform writeonly image3D out_base_noise;

// Integer hash (pcg3d, Jarzynski and Olano 2020). A hash from sin() loses its last digits on the graphics
// card and drew rows of equal knobs.
vec3 hash33_tile(vec3 p, float period) {
    uvec3 v = uvec3(ivec3(mod(p, period))) + uvec3(11u, 137u, 1009u);
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z;
    v.y += v.z * v.x;
    v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z;
    v.y += v.z * v.x;
    v.z += v.x * v.y;
    return vec3(v >> 8u) / 16777216.0;
}

float gradient_noise_tile(vec3 uvw, float freq) {
    vec3 p = uvw * freq;
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);

    float n000 = dot(hash33_tile(i + vec3(0.0, 0.0, 0.0), freq) * 2.0 - 1.0, f - vec3(0.0, 0.0, 0.0));
    float n100 = dot(hash33_tile(i + vec3(1.0, 0.0, 0.0), freq) * 2.0 - 1.0, f - vec3(1.0, 0.0, 0.0));
    float n010 = dot(hash33_tile(i + vec3(0.0, 1.0, 0.0), freq) * 2.0 - 1.0, f - vec3(0.0, 1.0, 0.0));
    float n110 = dot(hash33_tile(i + vec3(1.0, 1.0, 0.0), freq) * 2.0 - 1.0, f - vec3(1.0, 1.0, 0.0));
    float n001 = dot(hash33_tile(i + vec3(0.0, 0.0, 1.0), freq) * 2.0 - 1.0, f - vec3(0.0, 0.0, 1.0));
    float n101 = dot(hash33_tile(i + vec3(1.0, 0.0, 1.0), freq) * 2.0 - 1.0, f - vec3(1.0, 0.0, 1.0));
    float n011 = dot(hash33_tile(i + vec3(0.0, 1.0, 1.0), freq) * 2.0 - 1.0, f - vec3(0.0, 1.0, 1.0));
    float n111 = dot(hash33_tile(i + vec3(1.0, 1.0, 1.0), freq) * 2.0 - 1.0, f - vec3(1.0, 1.0, 1.0));

    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z) * 0.5 + 0.5;
}

float perlin_fbm_tile(vec3 uvw, float base_freq) {
    float sum = 0.0;
    float amp = 0.5;
    float freq = base_freq;
    float norm = 0.0;
    for (int i = 0; i < 4; i++) {
        sum += amp * gradient_noise_tile(uvw, freq);
        norm += amp;
        freq *= 2.0;
        amp *= 0.5;
    }
    float raw = sum / norm;
    // Stretch 3D gradient FBM to full [0, 1] contrast
    return clamp((raw - 0.24) / 0.52, 0.0, 1.0);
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
    // Round heads with sharp seams between them, not cones.
    return clamp(1.0 - min_d2 * 1.45, 0.0, 1.0);
}

// Two octaves only: a cell needs 16 texels, or the straight lines between texels show as flat bands when
// the sun stands high.
float worley_fbm(vec3 uvw, float freq) {
    return worley_tile(uvw, freq) * 0.70 + worley_tile(uvw, freq * 2.0) * 0.30;
}

void main() {
    ivec3 gid = ivec3(gl_GlobalInvocationID.xyz);
    ivec3 dim = imageSize(out_base_noise);
    if (gid.x >= dim.x || gid.y >= dim.y || gid.z >= dim.z) {
        return;
    }

    vec3 uvw = (vec3(gid) + 0.5) / vec3(dim);

    // Nubis-style Perlin-Worley base + 3 Worley FBM octaves:
    // Perlin FBM drives irregular non-circular cloud massing while multi-scale Worley
    // adds bubbly cauliflower lobes without creating uniform circular bread-loaf domes.
    float p_fbm = perlin_fbm_tile(uvw, 4.0);
    float w0 = worley_fbm(uvw, 4.0);
    float w1 = worley_fbm(uvw, 8.0);
    float w2 = worley_fbm(uvw, 16.0);
    float billow = w0 * 0.56 + w1 * 0.30 + w2 * 0.14;
    float pw_nubis = mix(p_fbm, clamp(p_fbm * 0.62 + billow * 0.48 - 0.05, 0.0, 1.0), 0.62);
    float pw = clamp((pw_nubis - 0.12) / 0.76, 0.0, 1.0);

    imageStore(out_base_noise, gid, vec4(pw, w0, w1, w2));
}
