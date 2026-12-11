#[compute]
#version 450

// Startup GPU procedural LUT baker: 128x128 RG8 seamless 2D curl-noise domain warp
// and 64x64 R8 blue-noise-like spatiotemporal jitter LUT.
// Protected project-original shader (ADR-0015).

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(rg8, set = 0, binding = 0) uniform writeonly image2D out_curl;
layout(r8, set = 0, binding = 1) uniform writeonly image2D out_blue_noise;

vec2 hash22_tile(vec2 p, float period) {
    p = mod(p, period);
    vec2 q = vec2(
        dot(p, vec2(127.1, 311.7)),
        dot(p, vec2(269.5, 183.3))
    );
    return fract(sin(q) * 43758.5453123);
}

float grad_noise_2d(vec2 uv, float freq) {
    vec2 p = uv * freq;
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);

    float a = dot(hash22_tile(i + vec2(0.0, 0.0), freq) * 2.0 - 1.0, f - vec2(0.0, 0.0));
    float b = dot(hash22_tile(i + vec2(1.0, 0.0), freq) * 2.0 - 1.0, f - vec2(1.0, 0.0));
    float c = dot(hash22_tile(i + vec2(0.0, 1.0), freq) * 2.0 - 1.0, f - vec2(0.0, 1.0));
    float d = dot(hash22_tile(i + vec2(1.0, 1.0), freq) * 2.0 - 1.0, f - vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float scalar_potential(vec2 uv) {
    // Smooth low/mid-frequency potential avoids Jacobian fold-over comb streaks
    // while still breaking horizontal lattice symmetry cleanly.
    float v = 0.0;
    v += 0.76 * grad_noise_2d(uv, 4.0);
    v += 0.24 * grad_noise_2d(uv, 8.0);
    return v;
}

void main() {
    ivec2 gid = ivec2(gl_GlobalInvocationID.xy);
    ivec2 curl_dim = imageSize(out_curl);
    if (gid.x < curl_dim.x && gid.y < curl_dim.y) {
        vec2 uv = (vec2(gid) + 0.5) / vec2(curl_dim);
        float eps = 1.0 / float(curl_dim.x);
        float dpdx = (scalar_potential(uv + vec2(eps, 0.0)) - scalar_potential(uv - vec2(eps, 0.0))) / (2.0 * eps);
        float dpdy = (scalar_potential(uv + vec2(0.0, eps)) - scalar_potential(uv - vec2(0.0, eps))) / (2.0 * eps);
        vec2 curl = vec2(dpdy, -dpdx) * 0.14;
        vec2 enc = clamp(curl * 0.5 + 0.5, 0.0, 1.0);
        imageStore(out_curl, gid, vec4(enc, 0.0, 1.0));
    }

    ivec2 bn_dim = imageSize(out_blue_noise);
    if (gid.x < bn_dim.x && gid.y < bn_dim.y) {
        // Pure high-frequency Interleaved Gradient Noise (Jimenez 2014) gives clean
        // isotropic blue-spectrum spatial dispersion without any 4x4 block tiling.
        vec2 p = vec2(gid);
        float ign = fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
        imageStore(out_blue_noise, gid, vec4(ign, 0.0, 0.0, 1.0));
    }
}
