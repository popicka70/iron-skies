using System;
using System.Collections.Generic;

namespace IronSkies.Game;

/// <summary>
/// Finds places for bullet holes on the real skin of an aircraft model. Pure geometry without engine types.
/// Axes: +X right, +Y up, -Z forward, metres. All rays run square to Z, so a table over Z keeps them cheap.
/// </summary>
public sealed class SkinAnchorModel
{
    public readonly record struct SkinAnchor(
        float X, float Y, float Z, float NormalX, float NormalY, float NormalZ, float SizeM);

    /// <summary>Furthest a hole may be from the skin around it, so a quad never hangs over an edge.</summary>
    public const float FlatToleranceM = 0.035f;

    private const int BinCount = 96;
    private static readonly float[] s_sideStations = [0.16f, 0.24f, 0.34f, 0.46f, 0.58f, 0.70f, 0.82f];
    private static readonly float[] s_sideHeights = [0.12f, -0.18f, 0.25f, -0.10f, 0.22f, -0.15f, 0.10f];
    private static readonly float[] s_spanStations = [0.18f, 0.30f, 0.45f, 0.62f, 0.80f];
    private static readonly float[] s_chordStations = [0.35f, 0.62f];

    private readonly float[] _tris; // nine numbers per triangle
    private readonly List<int>[] _bins = new List<int>[BinCount];
    private readonly float _minZ, _maxZ, _minY, _maxY, _halfSpan;

    private SkinAnchorModel(float[] triangles)
    {
        _tris = triangles;
        (_minZ, _maxZ, _minY, _maxY) = (float.MaxValue, float.MinValue, float.MaxValue, float.MinValue);
        for (int i = 0; i < _tris.Length; i += 3)
        {
            _halfSpan = MathF.Max(_halfSpan, MathF.Abs(_tris[i]));
            _minY = MathF.Min(_minY, _tris[i + 1]);
            _maxY = MathF.Max(_maxY, _tris[i + 1]);
            _minZ = MathF.Min(_minZ, _tris[i + 2]);
            _maxZ = MathF.Max(_maxZ, _tris[i + 2]);
        }

        for (int b = 0; b < BinCount; b++) _bins[b] = [];
        for (int t = 0; t + 8 < _tris.Length; t += 9)
        {
            float a = _tris[t + 2], b = _tris[t + 5], c = _tris[t + 8];
            int last = Bin(MathF.Max(a, MathF.Max(b, c)));
            for (int k = Bin(MathF.Min(a, MathF.Min(b, c))); k <= last; k++) _bins[k].Add(t);
        }
    }

    /// <summary>Samples fuselage sides and both faces of the wing. The first anchor is on the forward fuselage.</summary>
    /// <param name="triangles">Fixed exterior skin, nine numbers per triangle, outside faces counter-clockwise.</param>
    public static SkinAnchor[] Sample(float[] triangles)
    {
        if (triangles.Length < 9) return [];
        var skin = new SkinAnchorModel(triangles);
        float length = skin._maxZ - skin._minZ;
        if (!(length > 0.5f) || !(skin._halfSpan > 0.5f)) return [];

        var anchors = new List<SkinAnchor>(56);
        for (int i = 0; i < s_sideStations.Length; i++)
        {
            float z = skin._minZ + s_sideStations[i] * length;
            if (!skin.TryBodyHeight(z, out float y, out float half)) continue;
            y += s_sideHeights[i] * half; // not all in one line
            skin.TryAdd(anchors, alongX: true, sign: -1.0f, y, z, 0.27f);
            skin.TryAdd(anchors, alongX: true, sign: 1.0f, y, z, 0.27f);
        }

        foreach (float f in s_spanStations)
        {
            for (int side = -1; side <= 1; side += 2)
            {
                float x = side * f * skin._halfSpan;
                if (!skin.TryChord(x, out float front, out float back)) continue;
                foreach (float c in s_chordStations)
                {
                    float z = front + c * (back - front);
                    skin.TryAdd(anchors, alongX: false, sign: 1.0f, x, z, 0.30f);
                    skin.TryAdd(anchors, alongX: false, sign: -1.0f, x, z, 0.30f);
                }
            }
        }

        return anchors.ToArray();
    }

    private int Bin(float z) => Math.Clamp((int)((z - _minZ) / MathF.Max(1e-4f, _maxZ - _minZ) * BinCount), 0, BinCount - 1);

    /// <summary>Middle and half height of the body on the centre line.</summary>
    private bool TryBodyHeight(float z, out float y, out float half)
    {
        y = half = 0.0f;
        if (!TryHit(false, 1.0f, 0.03f, z, float.MaxValue, out Hit top)
            || !TryHit(false, -1.0f, 0.03f, z, float.MaxValue, out Hit bottom))
        {
            return false;
        }

        y = 0.5f * (top.At + bottom.At);
        half = 0.5f * (top.At - bottom.At);
        return true;
    }

    /// <summary>Longest unbroken run of skin along Z at this span: the wing, not the tailplane.</summary>
    private bool TryChord(float x, out float front, out float back)
    {
        const int steps = 60;
        float step = (_maxZ - _minZ) / steps;
        int best = 0, run = 0, end = 0;
        for (int i = 0; i <= steps; i++)
        {
            bool hit = i < steps && TryHit(false, 1.0f, x, _minZ + (i + 0.5f) * step, float.MaxValue, out _);
            run = hit ? run + 1 : 0;
            if (run > best) (best, end) = (run, i);
        }

        front = _minZ + (end - best + 1) * step;
        back = _minZ + (end + 1) * step;
        return best >= 3;
    }

    private void TryAdd(List<SkinAnchor> anchors, bool alongX, float sign, float across, float z, float size)
    {
        // Along X only the body counts: a wing or tailplane tip is much further out.
        float limit = alongX ? 0.24f * _halfSpan : float.MaxValue;
        for (int attempt = 0; attempt < 3; attempt++) // a wing tip or nacelle edge can be in front of the body
        {
            if (!TryHit(alongX, sign, across, z, limit, out Hit hit)) return;
            if (IsFlat(alongX, sign, across, z, in hit))
            {
                anchors.Add(alongX
                    ? new SkinAnchor(hit.At, across, z, hit.Nx, hit.Ny, hit.Nz, size)
                    : new SkinAnchor(across, hit.At, z, hit.Nx, hit.Ny, hit.Nz, size));
                return;
            }

            limit = sign * hit.At - 0.05f;
        }
    }

    /// <summary>The skin under the whole quad, with the spread along Z, must lie in the plane of the hit.</summary>
    private bool IsFlat(bool alongX, float sign, float across, float z, in Hit hit)
    {
        float along = alongX ? hit.Nx : hit.Ny, other = alongX ? hit.Ny : hit.Nx;
        if (sign * along < 0.6f) return false;
        ReadOnlySpan<float> offsets = [0.0f, 0.20f, 0.0f, -0.20f, 0.13f, 0.0f, -0.13f, 0.0f];
        for (int i = 0; i < offsets.Length; i += 2)
        {
            if (!TryHit(alongX, sign, across + offsets[i], z + offsets[i + 1], sign * hit.At + 0.5f, out Hit near)) return false;
            float plane = hit.At - (other * offsets[i] + hit.Nz * offsets[i + 1]) / along;
            if (MathF.Abs(near.At - plane) > FlatToleranceM) return false;
        }

        return true;
    }

    private readonly record struct Hit(float At, float Nx, float Ny, float Nz);

    /// <summary>First outside face met by a ray that comes from <paramref name="sign"/> infinity along X or Y.</summary>
    private bool TryHit(bool alongX, float sign, float across, float z, float limit, out Hit hit)
    {
        hit = default;
        if (z < _minZ || z > _maxZ) return false;
        int a = alongX ? 0 : 1, o = alongX ? 1 : 0;
        float best = float.MinValue;
        foreach (int t in _bins[Bin(z)])
        {
            float o0 = _tris[t + o] - across, o1 = _tris[t + 3 + o] - across, o2 = _tris[t + 6 + o] - across;
            float z0 = _tris[t + 2] - z, z1 = _tris[t + 5] - z, z2 = _tris[t + 8] - z;
            float w0 = o1 * z2 - o2 * z1, w1 = o2 * z0 - o0 * z2, w2 = o0 * z1 - o1 * z0;
            if (!((w0 >= 0.0f && w1 >= 0.0f && w2 >= 0.0f) || (w0 <= 0.0f && w1 <= 0.0f && w2 <= 0.0f))) continue;
            float sum = w0 + w1 + w2;
            if (MathF.Abs(sum) < 1e-9f) continue;
            float at = (w0 * _tris[t + a] + w1 * _tris[t + 3 + a] + w2 * _tris[t + 6 + a]) / sum;
            if (sign * at <= best || sign * at > limit) continue;

            float ux = _tris[t + 3] - _tris[t], uy = _tris[t + 4] - _tris[t + 1], uz = _tris[t + 5] - _tris[t + 2];
            float vx = _tris[t + 6] - _tris[t], vy = _tris[t + 7] - _tris[t + 1], vz = _tris[t + 8] - _tris[t + 2];
            float nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
            float len = MathF.Sqrt(nx * nx + ny * ny + nz * nz);
            if (len < 1e-9f || sign * (alongX ? nx : ny) <= 0.0f) continue;
            best = sign * at;
            hit = new Hit(at, nx / len, ny / len, nz / len);
        }

        return best > float.MinValue;
    }
}
