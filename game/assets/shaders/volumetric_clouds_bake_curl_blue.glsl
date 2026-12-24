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

float normal_noise(ivec2 p) {
    uvec2 h = uvec2(p) * uvec2(1597334677u, 3812015801u);
    uint n = (h.x ^ h.y) * 1597334677u;
    n = (n ^ (n >> 15)) * 2246822519u;
    uint m = (n ^ (n >> 13)) * 3266489917u;
    vec2 u01 = vec2((n ^ (n >> 16)) >> 8, (m ^ (m >> 16)) >> 8) / 16777216.0;
    return sqrt(-2.0 * log(max(u01.x, 1e-7))) * cos(6.2831853 * u01.y);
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
        // White noise without its low frequencies. Interleaved gradient noise lies in straight rows, which
        // showed as stripes where neighbouring rays differ much. All sums are of normally distributed
        // numbers, so the error function makes every value equally frequent.
        float high = 0.0;
        float variance = 0.0;
        float total = 0.0;
        for (int y = -3; y <= 3; y++) {
            for (int x = -3; x <= 3; x++) {
                total += exp(-float(x * x + y * y) / 3.6);
            }
        }
        for (int y = -3; y <= 3; y++) {
            for (int x = -3; x <= 3; x++) {
                float w = (x == 0 && y == 0 ? 1.0 : 0.0) - exp(-float(x * x + y * y) / 3.6) / total;
                high += w * normal_noise(ivec2(gid.x + x, gid.y + y) & (bn_dim - 1));
                variance += w * w;
            }
        }
        float z = high / sqrt(2.0 * variance);
        float erf = sign(z) * sqrt(1.0 - exp(-z * z * (1.27324 + 0.147 * z * z) / (1.0 + 0.147 * z * z)));
        float even = clamp(0.5 + 0.5 * erf, 0.0, 0.998);
        imageStore(out_blue_noise, gid, vec4(even, 0.0, 0.0, 1.0));
    }
}
