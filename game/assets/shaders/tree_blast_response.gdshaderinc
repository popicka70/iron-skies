// Shared Spec 0088 Phase 4 zero-rebuild GPU forest shockwave & blast-scar response
// for tree.gdshader, tree_trunk.gdshader, and tree_impostor.gdshader (ADR-0042).
// Works identically across LOD0/LOD1/impostor, RenderOrigin rebasing, and --globe tangent frames.
// Strictly 0.00 ms idle cost when active_blast_waves == 0 && active_blast_scars == 0.
// Protected project-original shader include (LICENSE-ASSETS.md / ADR-0015).

uniform int active_blast_waves = 0;       // 0..8 active expanding shockwaves
uniform vec4 blast_wave_pos_rad[8];       // xyz = wave epicenter (RenderOrigin m), w = frontRadiusM
uniform vec4 blast_wave_params[8];        // x = impulseStrength (0..1 -> ~3.5-7.0 m peak crown whip),
                                          // y = bandWidthM (e.g. 18..45 m),
                                          // z = dampingPhase (elapsed wave oscillation phase, rad),
                                          // w = reserved

uniform int active_blast_scars = 0;       // 0..32 persistent crater / blast-fringe scars
uniform vec4 blast_scars[32];             // xyz = crater center (RenderOrigin m), w = flattenRadiusM (<= 0 inactive)
uniform vec4 blast_scar_params[32];       // x = stripRadiusM (> flattenRadiusM), y = charStrength (0..1), zw = reserved

// Evaluates persistent blast scars (crater-core snapping/flattening + fringe lean/defoliation/char)
// and transient expanding shockwaves (radial crown whip + damped elastic rebound) in local tree space.
// Returns true if the vertex/crown was collapsed inside a crater core (caller skips further work).
bool apply_tree_blast_response(
    inout vec3 v_local,
    inout vec3 n_local,
    mat4 model_mat,
    float tree_phase,
    bool is_trunk,
    out float out_defoliate,
    out float out_char)
{
    out_defoliate = 0.0;
    out_char = 0.0;

    if (active_blast_scars <= 0 && active_blast_waves <= 0) {
        return false;
    }

    vec3 origin_ws = model_mat[3].xyz;
    vec3 ax_raw = model_mat[0].xyz;
    vec3 ay_raw = model_mat[1].xyz;
    vec3 az_raw = model_mat[2].xyz;
    float sx = max(length(ax_raw), 0.001);
    float sy = max(length(ay_raw), 0.001);
    float sz = max(length(az_raw), 0.001);
    vec3 ax = ax_raw / sx;
    vec3 ay = ay_raw / sy;
    vec3 az = az_raw / sz;

    float max_snap = 0.0;
    vec2 snap_dir_local = vec2(1.0, 0.0);
    vec2 lean_disp_local = vec2(0.0);
    float max_lean_mag = 0.0;

    // 1. Persistent crater & blast-fringe scars (<= 32 dot tests/vertex, skipped when 0).
    if (active_blast_scars > 0) {
        int sc_count = min(active_blast_scars, 32);
        for (int i = 0; i < 32; i++) {
            if (i >= sc_count) {
                break;
            }
            float flat_r = blast_scars[i].w;
            if (flat_r <= 0.001) {
                continue;
            }
            float strip_r = max(blast_scar_params[i].x, flat_r * 1.9);
            vec3 delta_ws = origin_ws - blast_scars[i].xyz;
            float dist_sq = dot(delta_ws, delta_ws);
            if (dist_sq >= strip_r * strip_r) {
                continue;
            }
            float dist = sqrt(dist_sq);

            // Project blast vector onto tree's local --globe tangent plane.
            vec3 delta_tan = delta_ws - ay * dot(delta_ws, ay);
            float tan_len = length(delta_tan);
            vec3 out_ws = tan_len > 0.02 ? (delta_tan / tan_len) : ax;
            vec2 out_loc = vec2(dot(out_ws, ax), dot(out_ws, az));
            float ol_len = length(out_loc);
            out_loc = ol_len > 1e-4 ? (out_loc / ol_len) : vec2(1.0, 0.0);

            float char_k = blast_scar_params[i].y > 0.001 ? blast_scar_params[i].y : 1.0;

            if (dist < flat_r) {
                float snap = smoothstep(flat_r, flat_r * 0.62, dist);
                if (snap > max_snap) {
                    max_snap = snap;
                    snap_dir_local = out_loc;
                }
                out_defoliate = max(out_defoliate, 1.0);
                out_char = max(out_char, char_k);
            } else {
                float fringe = 1.0 - smoothstep(flat_r * 0.92, strip_r, dist);
                // Permanent 15-35 deg outward lean (tan(15..35 deg) ~ 0.27..0.70).
                float lean_tan = mix(0.26, 0.68, fringe) * (0.85 + 0.30 * fract(tree_phase * 5.73));
                lean_disp_local += out_loc * lean_tan;
                max_lean_mag = max(max_lean_mag, lean_tan);
                out_defoliate = max(out_defoliate, clamp(fringe * 1.05, 0.0, 1.0));
                out_char = max(out_char, clamp(fringe * char_k * 0.92, 0.0, 1.0));
            }
        }
    }

    // Apply crater-core snapping/flattening first.
    if (max_snap > 0.001) {
        if (!is_trunk && max_snap > 0.65) {
            // Crowns inside the crater core are shredded away completely.
            v_local = vec3(0.0);
            return true;
        }
        float stump_h = 1.1 / sy;
        float above = max(v_local.y - stump_h, 0.0);
        if (is_trunk) {
            // Snap trunk radially outward away from crater into a ground-hugging fallen log.
            float fall_len = above * 0.92 * max_snap;
            v_local.x += snap_dir_local.x * fall_len * (sy / sx);
            v_local.z += snap_dir_local.y * fall_len * (sy / sz);
            v_local.y = mix(v_local.y, min(v_local.y, stump_h) + above * 0.07, max_snap);
            n_local = normalize(mix(n_local, vec3(0.0, 1.0, 0.0), max_snap * 0.65));
        } else {
            // Transition band right at crater rim: crush & lean remaining tattered crown outward.
            v_local.x += snap_dir_local.x * above * 0.85 * max_snap * (sy / sx);
            v_local.z += snap_dir_local.y * above * 0.85 * max_snap * (sy / sz);
            v_local.y *= mix(1.0, 0.22, max_snap);
        }
    }

    // Apply permanent blast-fringe outward lean (15-35 deg).
    if (max_lean_mag > 0.001) {
        float l_len = length(lean_disp_local);
        if (l_len > 0.72) {
            lean_disp_local *= 0.72 / l_len;
            l_len = 0.72;
        }
        float h_m = max(v_local.y * sy, 0.0);
        float bend_fac = smoothstep(0.0, 4.0, h_m) * (h_m / max(sy, 0.001));
        v_local.x += lean_disp_local.x * bend_fac * (sy / sx);
        v_local.z += lean_disp_local.y * bend_fac * (sy / sz);
        // Preserve arc length as tree leans outward.
        v_local.y -= max(v_local.y, 0.0) * (1.0 - inversesqrt(1.0 + l_len * l_len)) * 0.85;
    }

    // 2. Transient expanding blast shockwaves (radial +3.5-7.0 m crown whip + damped elastic rebound).
    if (active_blast_waves > 0) {
        int w_count = min(active_blast_waves, 8);
        vec2 total_whip_m = vec2(0.0);
        for (int i = 0; i < 8; i++) {
            if (i >= w_count) {
                break;
            }
            float front_r = blast_wave_pos_rad[i].w;
            float imp = blast_wave_params[i].x;
            if (front_r <= 0.2 || imp <= 0.001) {
                continue;
            }
            float band = max(blast_wave_params[i].y, 12.0);
            vec3 delta_ws = origin_ws - blast_wave_pos_rad[i].xyz;
            float dist = length(delta_ws);
            float behind = front_r - dist;
            if (behind < -band * 0.30 || behind > band * 3.8) {
                continue;
            }

            vec3 delta_tan = delta_ws - ay * dot(delta_ws, ay);
            float tan_len = length(delta_tan);
            vec3 out_ws = tan_len > 0.02 ? (delta_tan / tan_len) : ax;
            vec2 out_loc = vec2(dot(out_ws, ax), dot(out_ws, az));
            float ol_len = length(out_loc);
            out_loc = ol_len > 1e-4 ? (out_loc / ol_len) : vec2(1.0, 0.0);

            // Crisp sudden shock arrival push followed by 1.5-2.5 s damped elastic rebound.
            float onset = smoothstep(-band * 0.24, band * 0.16, behind);
            float t_pos = max(behind, 0.0);
            float decay = exp(-t_pos / (band * 1.15));
            float osc_phase = (t_pos / max(band * 0.36, 4.0)) * 3.14159 + blast_wave_params[i].z
                + fract(tree_phase * 3.17) * 0.55;
            // Bias slightly positive on initial blast impulse before swinging into elastic rebound.
            float wave_resp = onset * decay * (0.45 * exp(-t_pos / max(band * 0.45, 5.0)) + 0.72 * cos(osc_phase));
            float peak_m = mix(3.5, 7.0, clamp(imp, 0.0, 1.0)) * clamp(imp, 0.0, 1.25);
            total_whip_m += out_loc * (peak_m * wave_resp);
        }

        float whip_mag = length(total_whip_m);
        if (whip_mag > 0.001) {
            // Clamp multi-wave carpet-bombing whip to realistic maximum deflection.
            if (whip_mag > 8.5) {
                total_whip_m *= 8.5 / whip_mag;
                whip_mag = 8.5;
            }
            float h_m = max(v_local.y * sy, 0.0);
            float flex = pow(clamp(h_m / 16.0, 0.0, 1.35), 1.65);
            v_local.x += (total_whip_m.x * flex) / sx;
            v_local.z += (total_whip_m.y * flex) / sz;
            v_local.y -= (whip_mag * 0.18 * flex) / sy;
        }
    }

    return false;
}
