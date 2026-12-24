// Live wind-driven 1944 RAF airfield windsock fabric cone vertex + fragment shader.
// Protected project-original shader (ADR-0015).
//
// Input mesh is a straight tapered cone extending along +X from the swivel hoop at x = MOUTH_X
// (0.36 m from mast centre) to tail at x = MOUTH_X + SOCK_LEN (2.96 m).
//   UV.x = normalized distance s along the sock (0.0 at steel mouth hoop, 1.0 at open tail).
//   UV.y = circumferential angle [0..1].
//   COLOR.r = 1.0 for rigid steel swivel bracket/hoop (never droops), 0.0 for fabric cone.
//
// Zero-allocation animation: Airfield.cs rotates the swivel pivot Node3D to downwind yaw and
// updates four float uniforms (wind_fill, wind_speed_ms, wind_turbulence, wind_time).
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "atmosphere.gdshaderinc"
#include "direct_sun.gdshaderinc"

uniform float wind_fill = 0.0;        // 0.0 = calm limp hang, 1.0 = taut horizontal (>= 10-12 m/s)
uniform float wind_speed_ms = 0.0;    // live wind speed at mast height (6.55 m AGL)
uniform float wind_turbulence = 0.0;  // 0..1 turbulence intensity at mast height
uniform float wind_time = 0.0;        // monotonic animation phase clock (seconds)

const float MOUTH_X = 0.36;
const float SOCK_LEN = 2.60;

varying float v_s;
varying float v_is_metal;

void vertex() {
    float is_metal = COLOR.r;
    v_is_metal = is_metal;
    float s = UV.x;
    v_s = s;

    if (is_metal < 0.5) {
        // Arc-length-preserving cantilever droop from rigid mouth hoop (s=0) to open tail (s=1).
        // Max curvature increases smoothly as wind_fill drops toward 0 (calm -> limp vertical hang).
        float limp = clamp(1.0 - wind_fill, 0.0, 1.0);
        // Total bend angle at tail: ~1.36 rad (78 deg) when calm, ~0.04 rad (2.3 deg) when taut.
        float total_bend = mix(0.04, 1.38, limp * limp * 0.55 + limp * 0.45);

        // Analytical 4-step arc integration of spine (x, y) from 0..s with theta(t) = total_bend * t^0.85
        // so the fabric drapes realistically downward without stretching or clipping the mast.
        float ds = s * 0.25;
        float cx = MOUTH_X;
        float cy = 0.0;
        float theta = 0.0;
        for (int k = 0; k < 4; k++) {
            float t_mid = (float(k) + 0.5) * ds;
            theta = total_bend * pow(max(t_mid, 0.0001), 0.82);
            cx += cos(theta) * (SOCK_LEN * ds);
            cy -= sin(theta) * (SOCK_LEN * ds);
        }
        float local_theta = total_bend * pow(max(s, 0.0001), 0.82);

        // Radial offset from original straight cone axis (y, z around (x, 0, 0)).
        float ry = VERTEX.y;
        float rz = VERTEX.z;

        // Slack cross-section flattening when limp (calm air flattens the uninflated fabric slightly,
        // full wind inflates the sock into a taut circular cone).
        float slack_scale_z = mix(0.45, 1.0, smoothstep(0.0, 0.65, wind_fill));
        float slack_scale_y = mix(0.88, 1.0, smoothstep(0.0, 0.65, wind_fill));
        float inflate_t = smoothstep(0.0, 0.22, s);
        ry *= mix(1.0, slack_scale_y, inflate_t);
        rz *= mix(1.0, slack_scale_z, inflate_t);

        // Traveling aerodynamic flutter wave & gentle gust ripple (zero at 0 m/s, lively in wind).
        float speed_factor = smoothstep(0.8, 14.0, wind_speed_ms);
        float freq = 4.5 + wind_speed_ms * 1.15;
        float wave1 = sin(s * 9.5 - wind_time * freq);
        float wave2 = sin(s * 16.0 - wind_time * (freq * 1.65) + 1.7);
        float flutter_amp = (0.045 + 0.065 * wind_turbulence) * speed_factor * (s * s);
        float wag_z = (wave1 * 0.72 + wave2 * 0.28) * flutter_amp * 1.35;
        float wag_y = sin(s * 7.5 - wind_time * (freq * 0.88) + 0.9) * flutter_amp * 0.70;

        // Rotate radial cross-section perpendicular to bent spine tangent (cos, -sin).
        float ct = cos(local_theta);
        float st = sin(local_theta);
        vec3 pos;
        pos.x = cx + ry * st;
        pos.y = cy + ry * ct + wag_y;
        pos.z = rz + wag_z;
        VERTEX = pos;

        // Rotate vertex normal to match local bent spine tangent.
        vec3 n = NORMAL;
        NORMAL = normalize(vec3(n.x * ct + n.y * st, -n.x * st + n.y * ct, n.z));
    }
}

void fragment() {
    if (v_is_metal > 0.5) {
        ALBEDO = vec3(0.045, 0.048, 0.046);
        ROUGHNESS = 0.55;
        METALLIC = 0.52;
        SPECULAR = 0.45;
    } else {
        // Classic 5-band RAF aerodrome windsock (international orange / weathered off-white cream).
        float band = floor(clamp(v_s, 0.0, 0.999) * 5.0);
        float is_orange = 1.0 - mod(band, 2.0);
        vec3 col_orange = vec3(0.58, 0.115, 0.025); // calibrated linear weathered aviation orange
        vec3 col_cream  = vec3(0.56, 0.53, 0.45);   // sun-weathered off-white canvas
        vec3 col = mix(col_cream, col_orange, is_orange);

        // Subtle seam darkening between sewn fabric bands + tail wear.
        float seam = smoothstep(0.02, 0.07, abs(fract(v_s * 5.0) - 0.5) * 2.0);
        float tail_wear = 1.0 - 0.14 * smoothstep(0.65, 1.0, v_s);
        col *= mix(0.84, 1.0, seam) * tail_wear;

        ALBEDO = col;
        ROUGHNESS = 0.90;
        METALLIC = 0.0;
        SPECULAR = 0.08;
        // Thin sunlit canvas translucency glow when backlit against the sky.
        BACKLIGHT = col * 0.36;
    }
    FOG = atmo_fog(mat3(INV_VIEW_MATRIX) * VERTEX, ALBEDO);
    direct_sun = vec2(sun_factor(CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * VERTEX), SPECULAR);
}
