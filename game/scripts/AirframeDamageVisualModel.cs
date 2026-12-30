using System;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Pure-math, engine-free, zero-allocation visual damage geometry and uniform helper
/// bridging <see cref="AirframeHitboxLayout"/> / <see cref="AirframeDamageState"/> data
/// into Godot-local shader bounds, exposed spar break-stub caps, control-surface
/// jam/free/detach states, and fuel/engine plume anchors (ADR-0017, ADR-0020).
/// </summary>
public static class AirframeDamageVisualModel
{
    /// <summary>One per part of <see cref="StubParts"/>, then room for the second fin, tail boom or wing of a biplane.</summary>
    public const int MaxBreakStubs = 12;
    public const float RemoteBurningFallbackIntensity = 0.65f;

    public readonly record struct Vec3F(float X, float Y, float Z);
    public readonly record struct Vec4F(float X, float Y, float Z, float W);

    /// <summary>Godot-local fracture cut coordinates (+X right, +Y up, -Z forward, m) for <c>airframe_damaged.gdshader</c>.</summary>
    public readonly record struct FractureBounds(
        Vec4F WingCutX, Vec4F TailCutZY, float InnerWingSpanM, float OuterWingSpanM,
        float TailplaneHalfSpanM, float FinHeightM, float FuselageRadiusM)
    {
        /// <summary>Tail-root cut half width, |x| of the fin, half width of its cut and where it begins (z); zero without a measured tail.</summary>
        public Vec4F TailShape { get; init; }

        /// <summary>|x| where the tail booms begin; zero without booms. A lost inner wing takes its boom along.</summary>
        public float BoomX { get; init; }
    }

    public enum StubNormalAxis : byte { NegX = 0, PosX = 1, PosY = 2, PosZ = 3 }

    public readonly record struct BreakStubSpec(
        AirframePartId PartId, Vec3F CenterGodot, Vec3F SizeGodot, bool IsExposed, StubNormalAxis NormalAxis);

    public readonly record struct SurfaceVisualState(bool Visible, float DeflectionDeg);
    public readonly record struct AnchorSpec(AirframePartId PartId, int Index, Vec3F PositionGodot);
    public readonly record struct EngineDamagePlumeOutput(
        float GlycolSteamIntensity,
        float OilSmokeIntensity,
        float OilMistIntensity,
        float FireIntensity,
        float ExtinguisherPuffIntensity);

    public readonly record struct DamageShaderUniforms(
        uint DetachedMask, Vec4F WingCutX, Vec4F TailCutZY, Vec4F DamageScorch, Vec4F PanelDamage, Vec4F TailShape, float BoomX);

    private static readonly AirframePartId[] StubParts =
    {
        AirframePartId.FuselageRear, AirframePartId.WingInnerL, AirframePartId.WingOuterL,
        AirframePartId.WingInnerR, AirframePartId.WingOuterR, AirframePartId.TailplaneL,
        AirframePartId.TailplaneR, AirframePartId.Fin,
    };

    /// <summary>Sim body (+X fwd, +Y right, +Z down) to Godot local (+X right, +Y up, -Z fwd).</summary>
    public static Vec3F BodyToGodot(Vec3 body) => new((float)body.Y, (float)-body.Z, (float)-body.X);

    /// <summary>Horizontal tail-root fracture half-width, <c>tail_shape.x</c> of <c>airframe_damaged.gdshader</c>.</summary>
    public static float ComputeTailRootX(in FractureBounds bounds)
    {
        if (bounds.TailShape.X > 0.0f) return bounds.TailShape.X;
        float innerAbs = MathF.Max(0.25f, MathF.Max(MathF.Abs(bounds.WingCutX.X), MathF.Abs(bounds.WingCutX.Z)));
        return Math.Clamp(innerAbs * 0.55f, 0.22f, 0.85f);
    }

    /// <summary>An aerial wire in Godot model space, lost with the part its <paramref name="End"/> is fixed to; for a mast that is its foot, the first point.</summary>
    public readonly record struct AerialWire(Vec3F End, Vec3F[] Path);

    public const int MaxWireSegments = 8;

    /// <summary>Reads the <c>wires</c> of <c>damage.json</c> (body axes, written by <c>build_hit_volumes.py</c>).</summary>
    public static AerialWire[] ParseAerialWires(string? damageJson)
    {
        if (string.IsNullOrWhiteSpace(damageJson)) return [];
        using JsonDocument doc = JsonDocument.Parse(damageJson);
        if (!doc.RootElement.TryGetProperty("wires", out JsonElement rows)) return [];
        var wires = new AerialWire[rows.GetArrayLength()];
        int next = 0, segments = 0;
        foreach (JsonElement row in rows.EnumerateArray())
        {
            JsonElement points = row.GetProperty("path");
            var path = new Vec3F[points.GetArrayLength()];
            for (int i = 0; i < path.Length; i++) path[i] = ReadBodyPoint(points[i]);
            segments += path.Length - 1;
            wires[next++] = new AerialWire(ReadBodyPoint(row.GetProperty("end")), path);
        }
        if (segments > MaxWireSegments) throw new InvalidDataException($"damage.json: more than {MaxWireSegments} wire segments");
        return wires;
    }

    private static Vec3F ReadBodyPoint(JsonElement p) =>
        BodyToGodot(new Vec3(p[0].GetDouble(), p[1].GetDouble(), p[2].GetDouble()));

    /// <summary>Writes both ends of each segment of the lost wires; returns the number of segments.</summary>
    public static int FillLostWires(
        ReadOnlySpan<AerialWire> wires, uint detachedMask, in FractureBounds bounds, Span<Vec3F> from, Span<Vec3F> to)
    {
        int count = 0;
        foreach (AerialWire wire in wires)
        {
            if (!IsPointDetached(wire.End.X, wire.End.Y, wire.End.Z, detachedMask, in bounds)) continue;
            for (int i = 1; i < wire.Path.Length && count < from.Length; i++) (from[count], to[count++]) = (wire.Path[i - 1], wire.Path[i]);
        }
        return count;
    }

    /// <summary>True when the point is on a panel that has broken off: the cuts of <c>airframe_damaged.gdshader</c>.</summary>
    public static bool IsPointDetached(float x, float y, float z, uint detachedMask, in FractureBounds bounds)
    {
        if (detachedMask == 0u) return false;
        bool left = x < 0.0f;
        if (z > bounds.TailCutZY.W && z < bounds.TailCutZY.X)
        {
            float inner = MathF.Abs(left ? bounds.WingCutX.X : bounds.WingCutX.Z);
            float outer = MathF.Abs(left ? bounds.WingCutX.Y : bounds.WingCutX.W), ax = MathF.Abs(x);
            return (ax > inner && IsPartBitSet(detachedMask, left ? AirframePartId.WingInnerL : AirframePartId.WingInnerR))
                || (ax > outer && IsPartBitSet(detachedMask, left ? AirframePartId.WingOuterL : AirframePartId.WingOuterR));
        }

        if (z >= bounds.TailCutZY.X && IsPartBitSet(detachedMask, AirframePartId.FuselageRear)) return true;
        if (z >= bounds.TailCutZY.X && MathF.Abs(x) > bounds.BoomX && IsBoomLost(left, detachedMask, in bounds)) return true;
        float finZ = bounds.TailShape.Z > 0.0f ? bounds.TailShape.W : bounds.TailCutZY.Y;
        return (z > bounds.TailCutZY.Y && MathF.Abs(x) > ComputeTailRootX(in bounds)
                    && IsPartBitSet(detachedMask, left ? AirframePartId.TailplaneL : AirframePartId.TailplaneR))
                || (z > finZ && y > bounds.TailCutZY.Z && IsAtFin(x, in bounds) && IsPartBitSet(detachedMask, AirframePartId.Fin));
    }

    /// <summary>True when all of the box is on panels that have broken off, for parts that the shader does not cut.</summary>
    public static bool IsBoxDetached(Vec3F min, Vec3F max, uint detachedMask, in FractureBounds bounds)
    {
        if (detachedMask == 0u) return false;
        // A propeller or spinner ahead of the wing hangs on it.
        float ahead = bounds.TailCutZY.W + 0.01f;
        if (max.Z < ahead) (min, max) = (min with { Z = ahead }, max with { Z = ahead });
        for (int i = 0; i < 8; i++)
        {
            if (!IsPointDetached((i & 1) == 0 ? min.X : max.X, (i & 2) == 0 ? min.Y : max.Y, (i & 4) == 0 ? min.Z : max.Z,
                    detachedMask, in bounds)) return false;
        }
        return true;
    }

    private static bool IsBoomLost(bool left, uint detachedMask, in FractureBounds bounds) =>
        bounds.BoomX > 0.0f && IsPartBitSet(detachedMask, left ? AirframePartId.WingInnerL : AirframePartId.WingInnerR);

    private static bool IsAtFin(float x, in FractureBounds bounds) =>
        bounds.TailShape.Z <= 0.0f || MathF.Abs(MathF.Abs(x) - bounds.TailShape.Y) < bounds.TailShape.Z;

    public static FractureBounds ComputeFractureBounds(AircraftDefinition definition) =>
        ComputeFractureBounds(AirframeHitboxLayout.FromDefinition(definition));

    public static FractureBounds ComputeFractureBounds(AirframeHitboxLayout layout)
    {
        DamagePartVolume[] vols = layout.Volumes;
        bool hasFuseCenter = TryFindVolume(vols, AirframePartId.FuselageCenter, out DamagePartVolume fuseCenter);
        bool hasFuseRear = TryFindVolume(vols, AirframePartId.FuselageRear, out DamagePartVolume fuseRear);
        bool hasInnerL = TryFindPanel(vols, AirframePartId.WingInnerL, out DamagePartVolume innerL);
        bool hasInnerR = TryFindPanel(vols, AirframePartId.WingInnerR, out DamagePartVolume innerR);
        bool hasOuterL = TryFindPanel(vols, AirframePartId.WingOuterL, out DamagePartVolume outerL);
        bool hasOuterR = TryFindPanel(vols, AirframePartId.WingOuterR, out DamagePartVolume outerR);
        bool hasTpL = TryFindPanel(vols, AirframePartId.TailplaneL, out DamagePartVolume tpL);
        bool hasTpR = TryFindPanel(vols, AirframePartId.TailplaneR, out DamagePartVolume tpR);
        bool hasFin = TryFindVolume(vols, AirframePartId.Fin, out DamagePartVolume fin);

        float fuseRadius = hasFuseCenter ? MathF.Max(0.30f, (float)fuseCenter.HalfExtentsBody.Y) : 0.50f;
        float innerMinAbs = fuseRadius, innerMaxAbs = fuseRadius + 1.8f;
        if (hasInnerR || hasInnerL)
        {
            DamagePartVolume w = hasInnerR ? innerR : innerL;
            innerMinAbs = MathF.Max(0.0f, (float)(DeterministicMath.Abs(w.CenterBody.Y) - w.HalfExtentsBody.Y));
            innerMaxAbs = (float)(DeterministicMath.Abs(w.CenterBody.Y) + w.HalfExtentsBody.Y);
        }
        // Keep inner wing cut outside the fuselage wall so WingInnerL/R loss never opens the cabin.
        float innerCutAbs = MathF.Max(0.25f, MathF.Max(fuseRadius * 0.96f, innerMinAbs));

        float outerMinAbs = innerMaxAbs, outerMaxAbs = innerMaxAbs + 2.0f;
        if (hasOuterR || hasOuterL)
        {
            DamagePartVolume w = hasOuterR ? outerR : outerL;
            outerMinAbs = (float)(DeterministicMath.Abs(w.CenterBody.Y) - w.HalfExtentsBody.Y);
            outerMaxAbs = (float)(DeterministicMath.Abs(w.CenterBody.Y) + w.HalfExtentsBody.Y);
        }
        float outerCutAbs = MathF.Max(innerCutAbs + 0.30f, 0.5f * (innerMaxAbs + outerMinAbs));
        // The shader tears the edge by half of these to each side: keep that off the fuselage skin, too.
        float wingTear = Math.Clamp(outerCutAbs * 0.065f, 0.14f, 0.55f);
        innerCutAbs = MathF.Max(innerCutAbs, MathF.Min(fuseRadius - 0.07f + 0.5f * wingTear, outerCutAbs - 0.30f));
        float tailTear = Math.Clamp(innerCutAbs * 0.14f, 0.08f, 0.28f);

        float wingZMin = -1.6f, wingZMax = 1.2f;
        bool initializedZ = false;
        for (int i = 0; i < vols.Length; i++)
        {
            ref readonly DamagePartVolume v = ref vols[i];
            if (!AirframePartHierarchy.IsWingPanel(v.PartId) &&
                !(IsEnginePart(v.PartId) && DeterministicMath.Abs(v.CenterBody.Y) > fuseRadius))
            {
                continue;
            }
            float minZ = (float)(-v.CenterBody.X - v.HalfExtentsBody.X);
            float maxZ = (float)(-v.CenterBody.X + v.HalfExtentsBody.X);
            if (!initializedZ) { wingZMin = minZ; wingZMax = maxZ; initializedZ = true; }
            else { if (minZ < wingZMin) wingZMin = minZ; if (maxZ > wingZMax) wingZMax = maxZ; }
        }
        // Forward safety margin covers leading-edge fairings, cannon barrels, and wing nacelles.
        wingZMin -= 0.35f;

        float tailplaneZ = hasTpL && hasTpR
            ? MathF.Min((float)(-tpL.CenterBody.X - tpL.HalfExtentsBody.X), (float)(-tpR.CenterBody.X - tpR.HalfExtentsBody.X))
            : hasTpL ? (float)(-tpL.CenterBody.X - tpL.HalfExtentsBody.X)
            : hasTpR ? (float)(-tpR.CenterBody.X - tpR.HalfExtentsBody.X) : wingZMax + 2.5f;

        float rearFuseZ = wingZMax + 0.25f;
        if (hasFuseRear)
        {
            float rearMinZ = (float)(-fuseRear.CenterBody.X - fuseRear.HalfExtentsBody.X);
            rearFuseZ = MathF.Max(wingZMax + 0.12f, rearMinZ + (float)(fuseRear.HalfExtentsBody.X * 0.5));
        }
        if (rearFuseZ > tailplaneZ - 0.30f)
        {
            rearFuseZ = MathF.Max(wingZMax + 0.05f, tailplaneZ - 0.30f);
        }

        float tpTopY = 0.20f, tpHalfSpan = outerMaxAbs * 0.28f;
        if (hasTpR || hasTpL)
        {
            DamagePartVolume tp = hasTpR ? tpR : tpL;
            TryFindVolume(vols, tp.PartId, out DamagePartVolume tpRoot); // dihedral lifts the outer pieces
            tpTopY = (float)(-tpRoot.CenterBody.Z + tpRoot.HalfExtentsBody.Z);
            tpHalfSpan = (float)(DeterministicMath.Abs(tp.CenterBody.Y) + tp.HalfExtentsBody.Y);
        }
        float finY = tpTopY, finHeight = 1.2f;
        if (hasFin)
        {
            float finBottomY = (float)(-fin.CenterBody.Z - fin.HalfExtentsBody.Z);
            float finTopY = (float)(-fin.CenterBody.Z + fin.HalfExtentsBody.Z);
            finY = MathF.Max(tpTopY, finBottomY + (float)(fin.HalfExtentsBody.Z * 0.15));
            finHeight = MathF.Max(0.30f, finTopY - finBottomY);
        }

        // The tailplane begins at its first volume, or at the narrowing fuselage when it runs through.
        float tailRoot = Math.Clamp(innerCutAbs * 0.55f, 0.22f, 0.85f);
        if (hasTpR || hasTpL)
        {
            DamagePartVolume tp = hasTpR ? tpR : tpL;
            tailRoot = MathF.Max(tailRoot, (float)(DeterministicMath.Abs(tp.CenterBody.Y) - tp.HalfExtentsBody.Y));
        }
        tailRoot = MathF.Min(tailRoot + 0.5f * tailTear, MathF.Max(0.22f, tpHalfSpan * 0.6f));
        float finX = hasFin && DeterministicMath.Abs(fin.CenterBody.Y) > 0.8 ? MathF.Abs((float)fin.CenterBody.Y) : 0.0f;
        float finBand = MathF.Max(0.30f, hasFin ? (float)fin.HalfExtentsBody.Y + 0.15f : 0.0f);

        float finZ = hasFin ? MathF.Max(rearFuseZ, (float)(-fin.CenterBody.X - fin.HalfExtentsBody.X) - 0.15f) : tailplaneZ;

        // The whole boom goes, also where the edge is torn.
        float boomX = hasFuseRear && TryFindSecondBody(vols, AirframePartId.FuselageRear, out _)
            ? MathF.Max(0.0f, (float)(DeterministicMath.Abs(fuseRear.CenterBody.Y) - fuseRear.HalfExtentsBody.Y) - 0.5f * tailTear) : 0.0f;

        return new FractureBounds(
            new Vec4F(-innerCutAbs, -outerCutAbs, innerCutAbs, outerCutAbs),
            new Vec4F(rearFuseZ, tailplaneZ, finY, wingZMin),
            MathF.Max(0.30f, outerCutAbs - innerCutAbs),
            MathF.Max(0.30f, outerMaxAbs - outerCutAbs),
            MathF.Max(0.30f, tpHalfSpan), finHeight, fuseRadius)
        { TailShape = new Vec4F(tailRoot, finX, finBand, finZ), BoomX = boomX };
    }

    /// <summary>
    /// Writes up to <see cref="MaxBreakStubs"/> internal spar/rib cap specs seated on the shader
    /// fracture planes. Child stubs stay hidden when a structural ancestor is already detached.
    /// </summary>
    public static int FillBreakStubs(
        Span<BreakStubSpec> dest, uint detachedMask, in FractureBounds bounds, AirframeHitboxLayout layout)
    {
        DamagePartVolume[] vols = layout.Volumes;
        int count = Math.Min(dest.Length, MaxBreakStubs);
        float tailRootX = ComputeTailRootX(in bounds);
        int nextPart = 0;

        for (int i = 0; i < count; i++)
        {
            AirframePartId part;
            DamagePartVolume vol = default;
            if (i < StubParts.Length)
            {
                part = StubParts[i];
                TryFindVolume(vols, part, out vol);
            }
            else
            {
                while (nextPart < StubParts.Length && !TryFindSecondBody(vols, StubParts[nextPart], out vol)) nextPart++;
                part = nextPart < StubParts.Length ? StubParts[nextPart++] : AirframePartId.Fin;
            }

            bool exposed = IsPartBitSet(detachedMask, part) && !IsParentStructureDetached(detachedMask, part)
                && vol.HalfExtentsBody.X > 0.05; // a part the type does not have is a grain inside the body
            Vec3F c = BodyToGodot(vol.CenterBody);
            float side = MathF.Abs(c.X) > 0.8f ? c.X : 0.0f; // twin fins and tail booms
            if (side != 0.0f && part is (AirframePartId.FuselageRear or AirframePartId.Fin))
            {
                exposed &= !IsBoomLost(side < 0.0f, detachedMask, in bounds);
            }
            if (part == AirframePartId.Fin && side != 0.0f)
            {
                // A fin on the end of a tailplane goes with it.
                exposed &= !IsPartBitSet(detachedMask, side < 0.0f ? AirframePartId.TailplaneL : AirframePartId.TailplaneR);
            }
            float chord = MathF.Max(0.40f, (float)(vol.HalfExtentsBody.X * 1.30));
            float thick = MathF.Max(0.10f, (float)(vol.HalfExtentsBody.Z * 1.70));

            dest[i] = part switch
            {
                AirframePartId.FuselageRear => new BreakStubSpec(part, new Vec3F(side, c.Y, bounds.TailCutZY.X),
                    new Vec3F(MathF.Max(0.45f, (float)(vol.HalfExtentsBody.Y * 1.85)), MathF.Max(0.45f, (float)(vol.HalfExtentsBody.Z * 1.85)), 0.18f), exposed, StubNormalAxis.PosZ),
                AirframePartId.WingInnerL => new BreakStubSpec(part, new Vec3F(bounds.WingCutX.X, c.Y, c.Z), new Vec3F(0.14f, thick, chord), exposed, StubNormalAxis.NegX),
                AirframePartId.WingOuterL => new BreakStubSpec(part, new Vec3F(bounds.WingCutX.Y, c.Y, c.Z), new Vec3F(0.12f, thick, chord), exposed, StubNormalAxis.NegX),
                AirframePartId.WingInnerR => new BreakStubSpec(part, new Vec3F(bounds.WingCutX.Z, c.Y, c.Z), new Vec3F(0.14f, thick, chord), exposed, StubNormalAxis.PosX),
                AirframePartId.WingOuterR => new BreakStubSpec(part, new Vec3F(bounds.WingCutX.W, c.Y, c.Z), new Vec3F(0.12f, thick, chord), exposed, StubNormalAxis.PosX),
                AirframePartId.TailplaneL => new BreakStubSpec(part, new Vec3F(-tailRootX, c.Y, c.Z), new Vec3F(0.10f, MathF.Max(0.08f, thick), MathF.Max(0.35f, chord)), exposed, StubNormalAxis.NegX),
                AirframePartId.TailplaneR => new BreakStubSpec(part, new Vec3F(tailRootX, c.Y, c.Z), new Vec3F(0.10f, MathF.Max(0.08f, thick), MathF.Max(0.35f, chord)), exposed, StubNormalAxis.PosX),
                _ => new BreakStubSpec(AirframePartId.Fin, new Vec3F(side, bounds.TailCutZY.Z, c.Z),
                    new Vec3F(MathF.Max(0.08f, (float)(vol.HalfExtentsBody.Y * 1.60)), 0.10f, MathF.Max(0.40f, chord)), exposed, StubNormalAxis.PosY),
            };
        }
        return count;
    }

    /// <summary>
    /// Fits a stub into the skin at its cut, because a hit volume also holds dihedral, taper and fillets. Keeps the
    /// stub when the cut meets too little skin. <paramref name="triangles"/>: nine numbers each, model space.
    /// </summary>
    public static BreakStubSpec FitStubToSkin(in BreakStubSpec stub, ReadOnlySpan<float> triangles)
    {
        // Axis across the cut, long axis and thin axis of the section.
        (int cut, int wide, int thin) = stub.NormalAxis switch
        {
            // The tail of a flying wing is flat.
            StubNormalAxis.PosZ => stub.SizeGodot.X > 1.5f * stub.SizeGodot.Y ? (2, 0, 1) : (2, 1, 0),
            StubNormalAxis.PosY => (1, 2, 0),
            _ => (0, 2, 1),
        };
        Span<float> center = [stub.CenterGodot.X, stub.CenterGodot.Y, stub.CenterGodot.Z];
        Span<float> size = [stub.SizeGodot.X, stub.SizeGodot.Y, stub.SizeGodot.Z];
        // Only skin near the panel: an engine cowling or the other tail surface can cross the same plane.
        float reachWide = size[wide], reachThin = MathF.Max(size[thin] * 1.5f, 0.45f);
        float wideMin = float.MaxValue, wideMax = float.MinValue;
        const int Slices = 24;
        Span<float> at = stackalloc float[Slices], low = stackalloc float[Slices], high = stackalloc float[Slices];
        for (int pass = 0; pass < 2; pass++)
        {
            if (pass == 1)
            {
                if (wideMax - wideMin < 0.25f) return stub;
                for (int k = 0; k < Slices; k++) at[k] = wideMin + (k + 0.5f) / Slices * (wideMax - wideMin);
                low.Fill(float.MaxValue);
                high.Fill(float.MinValue);
            }

            for (int t = 0; t + 8 < triangles.Length; t += 9)
            {
                float w0 = 0.0f, h0 = 0.0f, w1 = 0.0f, h1 = 0.0f;
                int found = 0;
                for (int e = 0; e < 3 && found < 2; e++)
                {
                    int a = t + 3 * e, b = t + 3 * ((e + 1) % 3);
                    float da = triangles[a + cut] - center[cut], db = triangles[b + cut] - center[cut];
                    if (da > 0.0f == db > 0.0f) continue;
                    float f = da / (da - db);
                    float w = triangles[a + wide] + f * (triangles[b + wide] - triangles[a + wide]);
                    float h = triangles[a + thin] + f * (triangles[b + thin] - triangles[a + thin]);
                    if (found++ == 0) (w0, h0) = (w, h); else (w1, h1) = (w, h);
                }

                if (found < 2 || MathF.Abs(w0 - center[wide]) > reachWide || MathF.Abs(h0 - center[thin]) > reachThin
                    || MathF.Abs(w1 - center[wide]) > reachWide || MathF.Abs(h1 - center[thin]) > reachThin)
                {
                    continue;
                }

                if (pass == 0)
                {
                    wideMin = MathF.Min(wideMin, MathF.Min(w0, w1));
                    wideMax = MathF.Max(wideMax, MathF.Max(w0, w1));
                    continue;
                }

                for (int k = 0; k < Slices; k++)
                {
                    if (w0 < at[k] == w1 < at[k]) continue;
                    float h = h0 + (at[k] - w0) / (w1 - w0) * (h1 - h0);
                    low[k] = MathF.Min(low[k], h);
                    high[k] = MathF.Max(high[k], h);
                }
            }
        }

        // The largest rectangle inside the section. A wire or mast beside the body only adds slices without area.
        float best = 0.0f;
        for (int i = 0; i < Slices; i++)
        {
            float bottom = float.MinValue, top = float.MaxValue;
            for (int j = i; j < Slices; j++)
            {
                bottom = MathF.Max(bottom, low[j]);
                top = MathF.Min(top, high[j]);
                if (!(top - bottom > 0.02f)) break;
                if ((at[j] - at[i]) * (top - bottom) <= best) continue;
                best = (at[j] - at[i]) * (top - bottom);
                (center[wide], size[wide]) = (0.5f * (at[i] + at[j]), 0.94f * (at[j] - at[i]));
                (center[thin], size[thin]) = (0.5f * (bottom + top), 0.94f * (top - bottom));
            }
        }

        if (best <= 0.0f) return stub;
        return stub with
        {
            CenterGodot = new Vec3F(center[0], center[1], center[2]),
            SizeGodot = new Vec3F(size[0], size[1], size[2]),
        };
    }

    /// <summary>
    /// Computes per-control-surface visibility and deflection (deg) across intact, jammed,
    /// free-floating (deterministic droop + aerodynamic flutter), and detached states.
    /// </summary>
    public static SurfaceVisualState ComputeSurfaceState(
        AirframePartId part, uint detachedMask, uint jammedMask, uint freeMask,
        double commandedDeflection, double jammedDeflection, float maxDeflectionDeg,
        double speedMs, double timeSec, float droopBiasDeg = 0.0f)
    {
        float maxDeg = float.IsFinite(maxDeflectionDeg) ? MathF.Max(0.0f, maxDeflectionDeg) : 0.0f;
        bool isFlap = part is AirframePartId.FlapL or AirframePartId.FlapR;
        double minNorm = isFlap ? 0.0 : -1.0;
        double minDeg = isFlap ? 0.0 : -maxDeg;
        if (IsPartBitSet(detachedMask, part) || IsParentStructureDetached(detachedMask, part))
        {
            return new SurfaceVisualState(Visible: false, DeflectionDeg: 0.0f);
        }
        if (IsPartBitSet(jammedMask, part))
        {
            double jammed = double.IsFinite(jammedDeflection) ? DeterministicMath.Clamp(jammedDeflection, minNorm, 1.0) : 0.0;
            return new SurfaceVisualState(Visible: true, DeflectionDeg: (float)jammed * maxDeg);
        }
        if (IsPartBitSet(freeMask, part))
        {
            double speed = double.IsFinite(speedMs) ? DeterministicMath.Max(0.0, speedMs) : 0.0;
            double t = double.IsFinite(timeSec) ? timeSec : 0.0;
            double phase = (int)part * 1.73;
            double aeroScale = DeterministicMath.Clamp(speed / 45.0, 0.0, 1.0);
            double droop = (double.IsFinite(droopBiasDeg) ? droopBiasDeg : 0.0) * (1.0 - aeroScale);
            double amp = maxDeg * DeterministicMath.Clamp((speed - 8.0) / 140.0, 0.0, 0.55);
            double flutter = amp * (
                0.65 * DeterministicMath.Sin(t * (6.2 + (int)part * 0.41 + aeroScale * 9.5) + phase) +
                0.35 * DeterministicMath.Sin(t * (13.7 + (int)part * 0.67 + aeroScale * 14.0) - phase * 0.6));
            return new SurfaceVisualState(Visible: true, DeflectionDeg: (float)DeterministicMath.Clamp(droop + flutter, minDeg, maxDeg));
        }
        double cmd = double.IsFinite(commandedDeflection) ? DeterministicMath.Clamp(commandedDeflection, minNorm, 1.0) : 0.0;
        return new SurfaceVisualState(Visible: true, DeflectionDeg: (float)cmd * maxDeg);
    }

    /// <summary>Writes fuel-tank leak anchors (Main=0, WingL=1, WingR=2) in Godot local space.</summary>
    public static int FillTankAnchors(Span<AnchorSpec> dest, AirframeHitboxLayout layout)
    {
        int written = 0;
        for (int z = 0; z < AirframeDamageState.MaxFuelZones && written < dest.Length; z++)
        {
            AirframePartId part = ZoneToTankPart(z);
            if (TryFindVolume(layout.Volumes, part, out DamagePartVolume vol))
            {
                dest[written++] = new AnchorSpec(part, z, BodyToGodot(vol.CenterBody));
            }
        }
        return written;
    }

    /// <summary>Writes engine fire/smoke anchors (Engine0..EngineN-1) in Godot local space.</summary>
    public static int FillEngineAnchors(Span<AnchorSpec> dest, AirframeHitboxLayout layout, int engineCount)
    {
        int clamped = Math.Clamp(engineCount, 1, AirframeDamageState.MaxEngines);
        int written = 0;
        for (int e = 0; e < clamped && written < dest.Length; e++)
        {
            var part = (AirframePartId)((int)AirframePartId.Engine0 + e);
            if (TryFindVolume(layout.Volumes, part, out DamagePartVolume vol))
            {
                dest[written++] = new AnchorSpec(part, e, BodyToGodot(vol.CenterBody));
            }
        }
        return written;
    }

    public static Vec3F GetZoneFireAnchorGodot(int zone, AirframeHitboxLayout layout) =>
        TryFindVolume(layout.Volumes, ZoneToTankPart(zone), out DamagePartVolume vol)
            ? BodyToGodot(vol.CenterBody)
            : new Vec3F(zone == 1 ? -1.5f : (zone == 2 ? 1.5f : 0.0f), 0.0f, 0.0f);

    public static float ComputeZoneFireIntensity(int zone, uint burningMask, double zoneFireLevel)
    {
        if ((uint)zone >= AirframeDamageState.MaxFuelZones) return 0.0f;
        if (double.IsFinite(zoneFireLevel) && zoneFireLevel > 0.0)
        {
            return (float)DeterministicMath.Clamp(zoneFireLevel, 0.0, 1.0);
        }
        return (burningMask & (1u << zone)) != 0u ? RemoteBurningFallbackIntensity : 0.0f;
    }

    /// <summary>Continuous unlatched fuel-zone fire intensity (0..1) without binary 0.65 fallback (Spec 0160).</summary>
    public static float ComputeContinuousZoneFireIntensity(int zone, double zoneFireLevel) =>
        (uint)zone < AirframeDamageState.MaxFuelZones && double.IsFinite(zoneFireLevel) && zoneFireLevel > 0.0
            ? (float)DeterministicMath.Clamp(zoneFireLevel, 0.0, 1.0)
            : 0.0f;

    /// <summary>Continuous unlatched engine fire intensity (0..1) without binary 0.65 fallback (Spec 0160).</summary>
    public static float ComputeContinuousEngineFireIntensity(int engineIndex, double engineFireLevel) =>
        (uint)engineIndex < AirframeDamageState.MaxEngines && double.IsFinite(engineFireLevel) && engineFireLevel > 0.0
            ? (float)DeterministicMath.Clamp(engineFireLevel, 0.0, 1.0)
            : 0.0f;

    /// <summary>Extinguisher discharge plume intensity (1 when active on engine, else 0; Spec 0160).</summary>
    public static float ComputeExtinguisherPuffIntensity(byte extinguisherActiveMask, int engineIndex) =>
        (uint)engineIndex < AirframeDamageState.MaxEngines && (extinguisherActiveMask & (1 << engineIndex)) != 0
            ? 1.0f
            : 0.0f;

    /// <summary>
    /// Evaluates cooling-correct engine battle-damage plumes (Spec 0160): white glycol steam is
    /// strictly gated on <see cref="CoolingType.Liquid"/> (air-cooled radials, axial jets, and
    /// rockets emit strictly 0 white glycol steam), oil leaks emit pressurized dark oil mist +
    /// oil smoke, fire intensity stays continuous without 0.65 binary clamping, and active
    /// chemical extinguishers emit white CO2/Graviner discharge puffs. Zero heap allocations.
    /// </summary>
    public static EngineDamagePlumeOutput ComputeEnginePlumes(
        CoolingType coolingType,
        double engineIntegrity,
        double coolantLevel,
        double coolantLeakRate,
        double oilLevel,
        double oilLeakRate,
        double coolantC,
        bool seized,
        double engineFireIntensity,
        double peakZoneFireIntensity,
        bool extinguisherDischarging,
        float legacyGlycolIntensity = 0.0f,
        float legacyOilIntensity = 0.0f,
        float legacyFireIntensity = 0.0f,
        bool useLegacyFireFallback = false)
    {
        double engInt = double.IsFinite(engineIntegrity) ? DeterministicMath.Clamp(engineIntegrity, 0.0, 1.0) : 1.0;
        double engDmg = 1.0 - engInt;
        double coolFrac = double.IsFinite(coolantLevel) ? DeterministicMath.Clamp(coolantLevel, 0.0, 1.0) : 1.0;
        double coolLoss = 1.0 - coolFrac;
        double coolLeak = double.IsFinite(coolantLeakRate) ? DeterministicMath.Max(0.0, coolantLeakRate) : 0.0;
        double oilFrac = double.IsFinite(oilLevel) ? DeterministicMath.Clamp(oilLevel, 0.0, 1.0) : 1.0;
        double oilLoss = 1.0 - oilFrac;
        double oilLeak = double.IsFinite(oilLeakRate) ? DeterministicMath.Max(0.0, oilLeakRate) : 0.0;
        double coolTemp = double.IsFinite(coolantC) ? coolantC : 75.0;

        float glycol = 0.0f;
        if (coolingType == CoolingType.Liquid)
        {
            if (float.IsFinite(legacyGlycolIntensity) && legacyGlycolIntensity > 0.0f)
            {
                glycol = Math.Clamp(legacyGlycolIntensity, 0.0f, 1.0f);
            }
            if (coolTemp >= 132.0 && coolFrac > 0.005)
            {
                glycol = MathF.Max(glycol, Math.Clamp((float)((coolTemp - 132.0) / 16.0), 0.0f, 1.0f));
            }
            if (engDmg >= 0.15 && coolFrac > 0.005)
            {
                glycol = MathF.Max(glycol, Math.Clamp((float)((engDmg - 0.15) / 0.40), 0.0f, 1.0f));
            }
            if ((coolLoss > 0.01 || coolLeak > 1e-5) && coolFrac > 0.005)
            {
                float leakBoost = (float)DeterministicMath.Min(coolLeak * 12.0, 0.35);
                glycol = MathF.Max(glycol, Math.Clamp(0.45f + (float)coolLoss * 0.65f + leakBoost, 0.0f, 1.0f));
            }
        }

        float fire = ComputeContinuousEngineFireIntensity(0, engineFireIntensity);
        if (useLegacyFireFallback && float.IsFinite(legacyFireIntensity) && legacyFireIntensity > 0.0f)
        {
            fire = MathF.Max(fire, Math.Clamp(legacyFireIntensity, 0.0f, 1.0f));
        }

        float oilSmoke = float.IsFinite(legacyOilIntensity) && legacyOilIntensity > 0.0f
            ? Math.Clamp(legacyOilIntensity, 0.0f, 1.0f)
            : 0.0f;
        if (engDmg > 0.12)
        {
            oilSmoke = MathF.Max(oilSmoke, Math.Clamp(((float)engDmg - 0.12f) * 1.45f + 0.35f, 0.0f, 1.0f));
        }
        if (seized)
        {
            oilSmoke = MathF.Max(oilSmoke, 0.85f);
        }

        float oilMist = 0.0f;
        if ((oilLeak > 1e-5 || oilLoss > 0.01) && oilFrac > 0.005)
        {
            float leakScale = (float)DeterministicMath.Clamp(oilLeak * 28.0, 0.0, 0.55);
            oilMist = Math.Clamp(0.38f + (float)oilLoss * 0.50f + leakScale, 0.0f, 1.0f);
            oilSmoke = MathF.Max(oilSmoke, Math.Clamp(0.45f + (float)oilLoss * 0.70f + leakScale * 0.45f, 0.0f, 1.0f));
        }
        else if (oilLoss > 0.01)
        {
            oilSmoke = MathF.Max(oilSmoke, Math.Clamp(0.25f + (float)oilLoss * 0.45f, 0.0f, 0.80f));
        }

        float zoneFire = double.IsFinite(peakZoneFireIntensity)
            ? (float)DeterministicMath.Clamp(peakZoneFireIntensity, 0.0, 1.0)
            : 0.0f;
        float smokeFire = MathF.Max(fire, zoneFire);
        if (smokeFire > 0.02f)
        {
            oilSmoke = MathF.Max(oilSmoke, 0.70f + 0.30f * smokeFire);
        }

        return new EngineDamagePlumeOutput(
            GlycolSteamIntensity: glycol,
            OilSmokeIntensity: oilSmoke,
            OilMistIntensity: oilMist,
            FireIntensity: fire,
            ExtinguisherPuffIntensity: extinguisherDischarging ? 1.0f : 0.0f);
    }

    /// <summary>
    /// Computes interior cabin smoke haze intensity (0..1) strictly for cockpit view (0 in chase
    /// view or when clear, Spec 0160).
    /// </summary>
    public static float ComputeCockpitSmokeIntensity(
        EquipmentFailureFlags equipmentFailures, double cockpitTempC, bool inCockpitView)
    {
        if (!inCockpitView) return 0.0f;
        bool smokeFlag = (equipmentFailures & EquipmentFailureFlags.CockpitSmoke) != 0;
        double temp = double.IsFinite(cockpitTempC) ? cockpitTempC : AirframeDamageState.DefaultAmbientTempC;
        float tempDrive = temp > 45.0 ? Math.Clamp((float)((temp - 45.0) / 85.0), 0.0f, 1.0f) : 0.0f;
        if (!smokeFlag && tempDrive <= 0.001f) return 0.0f;
        float smoke = smokeFlag ? MathF.Max(0.45f, tempDrive) : tempDrive * 0.65f;
        return Math.Clamp(smoke, 0.0f, 1.0f);
    }

    /// <summary>
    /// Computes peripheral cockpit heat/smoke eye-sting intensity (0..1) strictly in cockpit view.
    /// </summary>
    public static float ComputeCockpitHeatSting(double cockpitTempC, bool inCockpitView)
    {
        if (!inCockpitView || !double.IsFinite(cockpitTempC) || cockpitTempC <= 55.0) return 0.0f;
        return Math.Clamp((float)((cockpitTempC - 55.0) / 95.0), 0.0f, 1.0f);
    }

    /// <summary>
    /// Evaluates all 7 movable control surfaces for a remote aircraft using replicated
    /// <paramref name="jammedDeflections7"/> (indexed by <see cref="AirframePartHierarchy.MovableSurfaceIndex"/>).
    /// Zero heap allocations.
    /// </summary>
    public static void FillRemoteSurfaceStates(
        Span<SurfaceVisualState> dest7,
        uint detachedMask,
        uint jammedMask,
        uint freeMask,
        ReadOnlySpan<double> jammedDeflections7,
        ReadOnlySpan<float> maxDeflectionsDeg7,
        double speedMs,
        double timeSec,
        double flapPosition = 0.0)
    {
        int count = Math.Min(dest7.Length, AirframeDamageState.MovableSurfaceCount);
        for (int i = 0; i < count; i++)
        {
            AirframePartId part = AirframePartHierarchy.MovableSurfacePart(i);
            double cmd = (i == 2 || i == 3) ? flapPosition : 0.0;
            double jammed = i < jammedDeflections7.Length ? jammedDeflections7[i] : 0.0;
            float maxDeg = i < maxDeflectionsDeg7.Length ? maxDeflectionsDeg7[i] : 22.0f;
            float droop = (i == 4 || i == 5) ? 7.0f : (i == 0 || i == 1) ? 5.0f : 0.0f;
            dest7[i] = ComputeSurfaceState(
                part, detachedMask, jammedMask, freeMask,
                cmd, jammed, maxDeg, speedMs, timeSec, droop);
        }
    }

    public static DamageShaderUniforms ComputeShaderUniforms(
        uint detachedMask, uint burningMask, double zoneFire0, double zoneFire1, double zoneFire2,
        ReadOnlySpan<double> partIntegrities, in FractureBounds bounds)
    {
        float wingLDmg = Math.Clamp(1.0f - MathF.Min(IntegrityAt(partIntegrities, AirframePartId.WingInnerL), IntegrityAt(partIntegrities, AirframePartId.WingOuterL)), 0.0f, 1.0f);
        float wingRDmg = Math.Clamp(1.0f - MathF.Min(IntegrityAt(partIntegrities, AirframePartId.WingInnerR), IntegrityAt(partIntegrities, AirframePartId.WingOuterR)), 0.0f, 1.0f);
        float tailDmg = Math.Clamp(1.0f - MathF.Min(
            MathF.Min(IntegrityAt(partIntegrities, AirframePartId.FuselageRear), IntegrityAt(partIntegrities, AirframePartId.Fin)),
            MathF.Min(IntegrityAt(partIntegrities, AirframePartId.TailplaneL), IntegrityAt(partIntegrities, AirframePartId.TailplaneR))), 0.0f, 1.0f);
        float fuseDmg = Math.Clamp(1.0f - MathF.Min(IntegrityAt(partIntegrities, AirframePartId.FuselageCenter),
            MathF.Min(IntegrityAt(partIntegrities, AirframePartId.FuselageFront), IntegrityAt(partIntegrities, AirframePartId.Cockpit))), 0.0f, 1.0f);

        float f0 = ComputeZoneFireIntensity(0, burningMask, zoneFire0);
        float f1 = ComputeZoneFireIntensity(1, burningMask, zoneFire1);
        float f2 = ComputeZoneFireIntensity(2, burningMask, zoneFire2);
        float overallScorch = Math.Clamp(MathF.Max(f0, MathF.Max(f1, f2)) * 0.85f + MathF.Max(MathF.Max(wingLDmg, wingRDmg), MathF.Max(tailDmg, fuseDmg)) * 0.65f, 0.0f, 1.0f);

        return new DamageShaderUniforms(
            detachedMask, bounds.WingCutX, bounds.TailCutZY,
            new Vec4F(f0, f1, f2, overallScorch),
            new Vec4F(wingLDmg, wingRDmg, tailDmg, fuseDmg),
            new Vec4F(ComputeTailRootX(in bounds), bounds.TailShape.Y, bounds.TailShape.Z > 0.0f ? bounds.TailShape.Z : 100.0f,
                bounds.TailShape.Z > 0.0f ? bounds.TailShape.W : bounds.TailCutZY.Y),
            bounds.BoomX);
    }

    /// <summary>
    /// True when the airframe carries exterior visual damage (detached panels, fire/burning, or
    /// battle damage on any of the 11 exterior shader panels). Returns false for internal-only
    /// state such as wing crack fatigue, severed linkages, wounded pilot, or equipment faults so
    /// undamaged aircraft avoid cloning exterior fracture ShaderMaterials (0 B/frame).
    /// </summary>
    public static bool HasExteriorVisualDamage(AirframeDamageState state)
    {
        if (state.DetachedMask != 0u || state.BurningMask != 0u
            || state.ZoneFire(0) > 0.0 || state.ZoneFire(1) > 0.0 || state.ZoneFire(2) > 0.0)
        {
            return true;
        }

        return state.GetIntegrity(AirframePartId.WingInnerL) < 1.0
            || state.GetIntegrity(AirframePartId.WingOuterL) < 1.0
            || state.GetIntegrity(AirframePartId.WingInnerR) < 1.0
            || state.GetIntegrity(AirframePartId.WingOuterR) < 1.0
            || state.GetIntegrity(AirframePartId.FuselageRear) < 1.0
            || state.GetIntegrity(AirframePartId.Fin) < 1.0
            || state.GetIntegrity(AirframePartId.TailplaneL) < 1.0
            || state.GetIntegrity(AirframePartId.TailplaneR) < 1.0
            || state.GetIntegrity(AirframePartId.FuselageCenter) < 1.0
            || state.GetIntegrity(AirframePartId.FuselageFront) < 1.0
            || state.GetIntegrity(AirframePartId.Cockpit) < 1.0;
    }

    public static DamageShaderUniforms ComputeShaderUniforms(AirframeDamageState state, in FractureBounds bounds)
    {
        Span<double> integrities = stackalloc double[AirframePartHierarchy.PartCount];
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            integrities[i] = state.GetIntegrity((AirframePartId)i);
        }
        return ComputeShaderUniforms(state.DetachedMask, state.BurningMask, state.ZoneFire(0), state.ZoneFire(1), state.ZoneFire(2), integrities, in bounds);
    }

    private static AirframePartId ZoneToTankPart(int zone) => zone switch
    {
        1 => AirframePartId.FuelTankWingL,
        2 => AirframePartId.FuelTankWingR,
        _ => AirframePartId.FuelTankMain,
    };

    private static float IntegrityAt(ReadOnlySpan<double> partIntegrities, AirframePartId part)
    {
        int idx = (int)part;
        if ((uint)idx >= (uint)partIntegrities.Length) return 1.0f;
        double v = partIntegrities[idx];
        return double.IsFinite(v) ? (float)DeterministicMath.Clamp(v, 0.0, 1.0) : 1.0f;
    }

    private static bool TryFindVolume(DamagePartVolume[] volumes, AirframePartId part, out DamagePartVolume found)
    {
        for (int i = 0; i < volumes.Length; i++)
        {
            if (volumes[i].PartId == part) { found = volumes[i]; return true; }
        }
        found = default;
        return false;
    }

    /// <summary>The first volume of a part and all that touch it, as one box: a panel measured in pieces along the span.</summary>
    private static bool TryFindPanel(DamagePartVolume[] volumes, AirframePartId part, out DamagePartVolume found)
    {
        if (!TryFindVolume(volumes, part, out found)) return false;
        for (int i = 0; i < volumes.Length; i++)
        {
            ref readonly DamagePartVolume v = ref volumes[i];
            if (v.PartId != part || !Touches(in found, in v)) continue;
            Vec3 a = found.CenterBody - found.HalfExtentsBody, b = v.CenterBody - v.HalfExtentsBody;
            Vec3 c = found.CenterBody + found.HalfExtentsBody, d = v.CenterBody + v.HalfExtentsBody;
            Vec3 low = new(DeterministicMath.Min(a.X, b.X), DeterministicMath.Min(a.Y, b.Y), DeterministicMath.Min(a.Z, b.Z));
            Vec3 high = new(DeterministicMath.Max(c.X, d.X), DeterministicMath.Max(c.Y, d.Y), DeterministicMath.Max(c.Z, d.Z));
            found = found with { CenterBody = (low + high) * 0.5, HalfExtentsBody = (high - low) * 0.5 };
        }
        return true;
    }

    /// <summary>The first volume of a part that stands apart from the others: the second fin, boom or wing.</summary>
    private static bool TryFindSecondBody(DamagePartVolume[] volumes, AirframePartId part, out DamagePartVolume found)
    {
        found = default;
        if (!TryFindPanel(volumes, part, out DamagePartVolume panel)) return false;
        for (int i = 0; i < volumes.Length; i++)
        {
            if (volumes[i].PartId == part && !Touches(in panel, in volumes[i])) { found = volumes[i]; return true; }
        }
        return false;
    }

    private static bool Touches(in DamagePartVolume a, in DamagePartVolume b)
    {
        const double Gap = 0.10;
        Vec3 d = a.CenterBody - b.CenterBody, reach = a.HalfExtentsBody + b.HalfExtentsBody;
        return DeterministicMath.Abs(d.X) <= reach.X + Gap && DeterministicMath.Abs(d.Y) <= reach.Y + Gap
            && DeterministicMath.Abs(d.Z) <= reach.Z + Gap;
    }

    private static bool IsEnginePart(AirframePartId part) =>
        part is AirframePartId.Engine0 or AirframePartId.Engine1 or AirframePartId.Engine2 or AirframePartId.Engine3;

    private static bool IsPartBitSet(uint mask, AirframePartId part) =>
        (mask & AirframePartHierarchy.Mask(part)) != 0u;

    private static bool IsParentStructureDetached(uint detachedMask, AirframePartId part)
    {
        AirframePartId? parent = AirframePartHierarchy.ParentOf(part);
        while (parent is { } p)
        {
            if (IsPartBitSet(detachedMask, p)) return true;
            parent = AirframePartHierarchy.ParentOf(p);
        }
        return false;
    }
}
