using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Builds cached multi-surface procedural <see cref="ArrayMesh"/> silhouettes for WW2
/// bombs, rockets, drop tanks, and aerial torpedoes from <see cref="StoreDefinition"/> visual fields (ADR-0015 / ADR-0030).
/// Every projectile mesh is clean: NO rocket launch rails, stubs, mortar tubes, or drop-tank pylons
/// are baked into the released store geometry (those live in <see cref="OrdnanceRackBuilder"/>).
/// Local convention: nose forward along <c>-Z</c>, tail aft along <c>+Z</c>, dorsal top along <c>+Y</c>.
/// </summary>
public static class OrdnanceMeshBuilder
{
    private const int BombRadialSegs = 20;
    private const int RocketRadialSegs = 16;
    private const int TankRadialSegs = 24;

    private static readonly Dictionary<string, ArrayMesh> s_meshCache = new(StringComparer.Ordinal);

    private sealed class SurfaceBuf
    {
        public readonly List<Vector3> Verts = new();
        public readonly List<Vector3> Norms = new();
        public readonly List<Vector2> Uvs = new();
        public readonly List<int> Indices = new();
        public readonly Material Material;

        public SurfaceBuf(Material material) => Material = material;

        public void AddQuad(Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud)
        {
            Vector3 n = (b - a).Cross(c - a);
            if (n.LengthSquared() < 1e-12f)
            {
                return;
            }
            n = n.Normalized();
            int baseIdx = Verts.Count;
            Verts.Add(a); Norms.Add(n); Uvs.Add(ua);
            Verts.Add(b); Norms.Add(n); Uvs.Add(ub);
            Verts.Add(c); Norms.Add(n); Uvs.Add(uc);
            Verts.Add(d); Norms.Add(n); Uvs.Add(ud);
            // Godot ArrayMesh front faces use clockwise winding when viewed from outside:
            // (b - a).Cross(c - a) is +n, so emitting (0, 2, 1), (0, 3, 2) faces outward along +n.
            Indices.Add(baseIdx); Indices.Add(baseIdx + 2); Indices.Add(baseIdx + 1);
            Indices.Add(baseIdx); Indices.Add(baseIdx + 3); Indices.Add(baseIdx + 2);
        }

        public void AddBox(Vector3 center, Vector3 size, float rollRad = 0.0f)
        {
            Vector3 h = size * 0.5f;
            Basis rot = rollRad != 0.0f ? new Basis(Vector3.Back, rollRad) : Basis.Identity;
            Vector3 P(float sx, float sy, float sz) => center + rot * new Vector3(sx * h.X, sy * h.Y, sz * h.Z);
            Vector2 u0 = new(0.1f, 0.5f), u1 = new(0.2f, 0.5f), u2 = new(0.2f, 0.6f), u3 = new(0.1f, 0.6f);
            // +X, -X, +Y, -Y, +Z, -Z (CCW outward)
            AddQuad(P(1, -1, 1), P(1, -1, -1), P(1, 1, -1), P(1, 1, 1), u0, u1, u2, u3);
            AddQuad(P(-1, -1, -1), P(-1, -1, 1), P(-1, 1, 1), P(-1, 1, -1), u0, u1, u2, u3);
            AddQuad(P(-1, 1, 1), P(1, 1, 1), P(1, 1, -1), P(-1, 1, -1), u0, u1, u2, u3);
            AddQuad(P(-1, -1, -1), P(1, -1, -1), P(1, -1, 1), P(-1, -1, 1), u0, u1, u2, u3);
            AddQuad(P(-1, -1, 1), P(1, -1, 1), P(1, 1, 1), P(-1, 1, 1), u0, u1, u2, u3);
            AddQuad(P(1, -1, -1), P(-1, -1, -1), P(-1, 1, -1), P(1, 1, -1), u0, u1, u2, u3);
        }

        public void AddLathe(ReadOnlySpan<Vector2> rzProfile, int segs, bool capFront = true, bool capBack = true, float yScale = 1.0f, float xScale = 1.0f, bool flatTop = false)
        {
            if (rzProfile.Length < 2)
            {
                return;
            }
            float zMin = rzProfile[0].X;
            float zMax = rzProfile[rzProfile.Length - 1].X;
            float zSpan = MathF.Max(1e-4f, zMax - zMin);
            int ringStride = segs + 1;
            int baseIdx = Verts.Count;

            for (int i = 0; i < rzProfile.Length; i++)
            {
                float z = rzProfile[i].X;
                float r = MathF.Max(0.001f, rzProfile[i].Y);
                float v = (z - zMin) / zSpan;

                // Finite-difference axial slope for smooth outward normals.
                Vector2 prev = rzProfile[Math.Max(0, i - 1)];
                Vector2 next = rzProfile[Math.Min(rzProfile.Length - 1, i + 1)];
                float dz = next.X - prev.X;
                float dr = next.Y - prev.Y;
                float slopeLen = MathF.Sqrt(dz * dz + dr * dr);
                float nRad = slopeLen > 1e-6f ? dz / slopeLen : 1.0f;
                float nZ = slopeLen > 1e-6f ? -dr / slopeLen : 0.0f;

                for (int s = 0; s <= segs; s++)
                {
                    float u = s / (float)segs;
                    float theta = u * MathF.Tau;
                    float cx = MathF.Sin(theta);
                    float cy = MathF.Cos(theta); // u=0 top (+Y), u=0.5 bottom (-Y)
                    float px = cx * r * xScale;
                    float py = cy * r * yScale;
                    Vector3 n = new Vector3(cx * nRad / MathF.Max(0.25f, xScale), cy * nRad / MathF.Max(0.25f, yScale), nZ);
                    if (flatTop && py > r * yScale * 0.22f)
                    {
                        py = r * yScale * 0.22f;
                        n = new Vector3(0.0f, 1.0f, 0.0f);
                    }
                    Verts.Add(new Vector3(px, py, z));
                    Norms.Add(n.LengthSquared() > 1e-8f ? n.Normalized() : Vector3.Up);
                    Uvs.Add(new Vector2(u, v));
                }
            }

            for (int i = 0; i < rzProfile.Length - 1; i++)
            {
                int row0 = baseIdx + i * ringStride;
                int row1 = row0 + ringStride;
                for (int s = 0; s < segs; s++)
                {
                    int a = row0 + s;
                    int b = row0 + s + 1;
                    int c = row1 + s + 1;
                    int d = row1 + s;
                    // Winding: nose (-Z) to tail (+Z), theta from +Y toward +X -> outward CCW.
                    Indices.Add(a); Indices.Add(b); Indices.Add(c);
                    Indices.Add(a); Indices.Add(c); Indices.Add(d);
                }
            }

            if (capFront && rzProfile[0].Y > 0.002f)
            {
                AddCap(rzProfile[0].X, rzProfile[0].Y, segs, forward: true, xScale, yScale, 0.0f);
            }
            if (capBack && rzProfile[rzProfile.Length - 1].Y > 0.002f)
            {
                AddCap(rzProfile[rzProfile.Length - 1].X, rzProfile[rzProfile.Length - 1].Y, segs, forward: false, xScale, yScale, 1.0f);
            }
        }

        private void AddCap(float z, float r, int segs, bool forward, float xScale, float yScale, float v)
        {
            Vector3 n = forward ? Vector3.Forward : Vector3.Back;
            int centerIdx = Verts.Count;
            Verts.Add(new Vector3(0.0f, 0.0f, z));
            Norms.Add(n);
            Uvs.Add(new Vector2(0.5f, v));
            for (int s = 0; s <= segs; s++)
            {
                float theta = (s / (float)segs) * MathF.Tau;
                Verts.Add(new Vector3(MathF.Sin(theta) * r * xScale, MathF.Cos(theta) * r * yScale, z));
                Norms.Add(n);
                Uvs.Add(new Vector2(0.5f + MathF.Sin(theta) * 0.1f, v));
            }
            for (int s = 0; s < segs; s++)
            {
                int i1 = centerIdx + 1 + s;
                int i2 = centerIdx + 2 + s;
                if (forward)
                {
                    Indices.Add(centerIdx); Indices.Add(i2); Indices.Add(i1);
                }
                else
                {
                    Indices.Add(centerIdx); Indices.Add(i1); Indices.Add(i2);
                }
            }
        }

        public void AddTubeRing(float zCenter, float ringRadius, float thickness, float length, int segs, bool doubleSided = true)
        {
            float hz = length * 0.5f;
            float rOut = ringRadius + thickness * 0.5f;
            float rIn = MathF.Max(0.004f, ringRadius - thickness * 0.5f);
            Span<Vector2> outer = stackalloc Vector2[2] { new(zCenter - hz, rOut), new(zCenter + hz, rOut) };
            AddLathe(outer, segs, capFront: false, capBack: false);
            if (doubleSided)
            {
                // Reverse winding for inner wall of open drum / Leitwerkkranz shroud.
                int start = Indices.Count;
                Span<Vector2> inner = stackalloc Vector2[2] { new(zCenter - hz, rIn), new(zCenter + hz, rIn) };
                AddLathe(inner, segs, capFront: false, capBack: false);
                for (int i = start; i < Indices.Count; i += 3)
                {
                    (Indices[i + 1], Indices[i + 2]) = (Indices[i + 2], Indices[i + 1]);
                }
                for (int i = Verts.Count - 2 * (segs + 1); i < Verts.Count; i++)
                {
                    Norms[i] = -Norms[i];
                }
            }
            AddAnnulus(zCenter - hz, rIn, rOut, segs, forward: true);
            AddAnnulus(zCenter + hz, rIn, rOut, segs, forward: false);
        }

        public void AddAnnulus(float z, float rIn, float rOut, int segs, bool forward)
        {
            Vector3 n = forward ? Vector3.Forward : Vector3.Back;
            int baseIdx = Verts.Count;
            for (int s = 0; s <= segs; s++)
            {
                float th = (s / (float)segs) * MathF.Tau;
                float cx = MathF.Sin(th), cy = MathF.Cos(th);
                Verts.Add(new Vector3(cx * rIn, cy * rIn, z)); Norms.Add(n); Uvs.Add(new Vector2(0.1f, 0.9f));
                Verts.Add(new Vector3(cx * rOut, cy * rOut, z)); Norms.Add(n); Uvs.Add(new Vector2(0.2f, 0.9f));
            }
            for (int s = 0; s < segs; s++)
            {
                int i0 = baseIdx + s * 2;
                int i1 = i0 + 1;
                int i2 = i0 + 2;
                int i3 = i0 + 3;
                if (forward)
                {
                    Indices.Add(i0); Indices.Add(i2); Indices.Add(i3);
                    Indices.Add(i0); Indices.Add(i3); Indices.Add(i1);
                }
                else
                {
                    Indices.Add(i0); Indices.Add(i3); Indices.Add(i2);
                    Indices.Add(i0); Indices.Add(i1); Indices.Add(i3);
                }
            }
        }

        public void AddBoxShroud(float zCenter, float width, float length, float thickness)
        {
            float hw = width * 0.5f;
            AddBox(new Vector3(0.0f, hw, zCenter), new Vector3(width + thickness, thickness, length));
            AddBox(new Vector3(0.0f, -hw, zCenter), new Vector3(width + thickness, thickness, length));
            AddBox(new Vector3(hw, 0.0f, zCenter), new Vector3(thickness, width, length));
            AddBox(new Vector3(-hw, 0.0f, zCenter), new Vector3(thickness, width, length));
        }

        public void AddFinCross(float zCenter, float finSpan, float finLen, float thickness, float spinAngleRad = 0.0f, bool diagonal = false)
        {
            float baseDeg = diagonal ? 45.0f : 0.0f;
            for (int i = 0; i < 4; i++)
            {
                float angle = Mathf.DegToRad(baseDeg + i * 90.0f);
                Basis rot = new Basis(Vector3.Back, angle) * new Basis(Vector3.Up, spinAngleRad);
                Vector3 c = new(MathF.Cos(angle) * finSpan * 0.25f, MathF.Sin(angle) * finSpan * 0.25f, zCenter);
                Vector3 h = new(finSpan * 0.25f, thickness * 0.5f, finLen * 0.5f);
                Vector3 P(float sx, float sy, float sz) => c + rot * new Vector3(sx * h.X, sy * h.Y, sz * h.Z);
                Vector2 u0 = new(0.1f, 0.85f), u1 = new(0.2f, 0.85f), u2 = new(0.2f, 0.92f), u3 = new(0.1f, 0.92f);
                AddQuad(P(1, -1, 1), P(1, -1, -1), P(1, 1, -1), P(1, 1, 1), u0, u1, u2, u3);
                AddQuad(P(-1, -1, -1), P(-1, -1, 1), P(-1, 1, 1), P(-1, 1, -1), u0, u1, u2, u3);
                AddQuad(P(-1, 1, 1), P(1, 1, 1), P(1, 1, -1), P(-1, 1, -1), u0, u1, u2, u3);
                AddQuad(P(-1, -1, -1), P(1, -1, -1), P(1, -1, 1), P(-1, -1, 1), u0, u1, u2, u3);
                AddQuad(P(-1, -1, 1), P(1, -1, 1), P(1, 1, 1), P(-1, 1, 1), u0, u1, u2, u3);
                AddQuad(P(1, -1, -1), P(-1, -1, -1), P(-1, 1, -1), P(1, 1, -1), u0, u1, u2, u3);
            }
        }

        public void AddKopfring(float zRing, float ringDia, float thickness)
        {
            float r = ringDia * 0.5f;
            AddTubeRing(zRing, r, thickness, thickness * 1.4f, 16);
            // Four radial gusset struts securing the anti-ricochet nose ring.
            for (int i = 0; i < 4; i++)
            {
                float th = i * MathF.PI * 0.5f;
                AddBox(new Vector3(MathF.Cos(th) * r * 0.65f, MathF.Sin(th) * r * 0.65f, zRing),
                    new Vector3(r * 0.7f, thickness * 0.5f, thickness * 1.0f), th);
            }
        }

        public void CommitTo(ArrayMesh mesh)
        {
            if (Indices.Count == 0)
            {
                return;
            }
            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = Verts.ToArray();
            arrays[(int)Mesh.ArrayType.Normal] = Norms.ToArray();
            arrays[(int)Mesh.ArrayType.TexUV] = Uvs.ToArray();
            arrays[(int)Mesh.ArrayType.Index] = Indices.ToArray();
            int surf = mesh.GetSurfaceCount();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            mesh.SurfaceSetMaterial(surf, Material);
        }
    }

    /// <summary>Returns a cached multi-surface <see cref="ArrayMesh"/> for the given store definition.</summary>
    public static ArrayMesh GetOrBuildMesh(StoreDefinition store)
    {
        if (s_meshCache.TryGetValue(store.Id, out ArrayMesh? cached))
        {
            return cached;
        }

        var body = new SurfaceBuf(OrdnanceTextureFactory.GetStoreMaterial(store));
        var steel = new SurfaceBuf(OrdnanceTextureFactory.DarkSteel);
        var brass = new SurfaceBuf(OrdnanceTextureFactory.BrassVane);
        var alloy = new SurfaceBuf(OrdnanceTextureFactory.NaturalAlloy);
        var gun = new SurfaceBuf(OrdnanceTextureFactory.Gunmetal);

        float len = (float)store.EffectiveVisualLengthM;
        float dia = (float)store.EffectiveVisualDiameterM;
        float bodyLen = (float)(store.VisualBodyLengthM ?? (len * 0.72));
        float finSpan = (float)(store.VisualFinSpanM ?? (dia * 1.05));
        float warheadDia = (float)(store.VisualWarheadDiameterM ?? dia);
        float kopfring = (float)(store.VisualKopfringM ?? 0.0);
        float lugSpacing = (float)(store.VisualLugSpacingM ?? 0.0);
        string profile = store.VisualProfile ?? InferFallbackProfile(store);

        switch (profile)
        {
            case "us-gp-boxfin":
            case "us-sap-boxfin":
            case "us-ap-boxfin":
                BuildUsBoxFinBomb(body, steel, brass, len, bodyLen, dia, finSpan, lugSpacing, profile);
                break;
            case "us-m47-inc":
                BuildUsM47Incendiary(body, steel, brass, len, bodyLen, dia, finSpan, lugSpacing);
                break;
            case "uk-mc-drum":
                BuildUkMcDrumBomb(body, steel, gun, len, bodyLen, dia, finSpan, sharpNose: store.WarheadClass == WarheadClass.SemiArmorPiercing);
                break;
            case "uk-hc-cookie":
                BuildUkCookieDrum(body, steel, gun, len, bodyLen, dia);
                break;
            case "uk-hc-2000-slotted":
                BuildUkHc2000Slotted(body, steel, gun, len, bodyLen, dia);
                break;
            case "uk-tallboy-spin":
                BuildUkTallboy(body, steel, gun, len, bodyLen, dia, finSpan);
                break;
            case "uk-sbc-box":
                BuildUkSbcBox(body, steel, len, dia, finSpan);
                break;
            case "uk-ti-marker":
                BuildUkTiMarker(body, steel, gun, len, bodyLen, dia, finSpan);
                break;
            case "lw-sc-ring":
            case "lw-sd-ring":
            case "lw-pc-ring":
            case "lw-ab-cluster":
                BuildLuftwaffeBomb(body, steel, gun, len, bodyLen, dia, finSpan, kopfring, profile);
                break;
            case "vvs-fab-ring":
                BuildVvsFabRingBomb(body, steel, gun, len, bodyLen, dia, finSpan, lugSpacing);
                break;
            case "rocket-rp3":
                BuildRp3Rocket(body, steel, gun, len, bodyLen, dia, warheadDia, finSpan);
                break;
            case "rocket-hvar":
                BuildHvarRocket(body, steel, gun, len, bodyLen, dia, finSpan);
                break;
            case "rocket-r4m":
                BuildR4mRocket(body, steel, gun, len, dia, finSpan);
                break;
            case "rocket-wgr21":
                BuildWgr21Rocket(body, gun, len, dia);
                break;
            case "rocket-rs82":
            case "rocket-rs132":
                BuildVvsRsRocket(body, steel, gun, len, bodyLen, dia, finSpan);
                break;
            case "tank-teardrop":
                BuildTeardropTank(body, alloy, steel, len, dia);
                break;
            case "tank-paper-cigar":
                BuildPaperCigarTank(body, steel, alloy, len, dia);
                break;
            case "tank-lw-flanged":
                BuildLwFlangedTank(body, alloy, steel, len, dia);
                break;
            case "tank-slipper":
                BuildSlipperTank(body, steel, alloy, len, dia);
                break;
            case "torpedo-ww2":
                BuildTorpedo(body, steel, brass, alloy, gun, len, bodyLen, dia, finSpan, lugSpacing, withTailbox: false);
                break;
            case "torpedo-ww2-tailbox":
                BuildTorpedo(body, steel, brass, alloy, gun, len, bodyLen, dia, finSpan, lugSpacing, withTailbox: true);
                break;
            default:
                BuildUsBoxFinBomb(body, steel, brass, len, bodyLen, dia, finSpan, lugSpacing, "us-gp-boxfin");
                break;
        }

        var mesh = new ArrayMesh { ResourceName = $"store_{store.Id}" };
        body.CommitTo(mesh);
        steel.CommitTo(mesh);
        brass.CommitTo(mesh);
        alloy.CommitTo(mesh);
        gun.CommitTo(mesh);
        s_meshCache[store.Id] = mesh;
        return mesh;
    }

    private static string InferFallbackProfile(StoreDefinition store) => store.Kind switch
    {
        StoreKind.Torpedo => store.Id is "us-mk13-torp" or "ijn-type91-mod2" or "it-f200-torp"
            ? "torpedo-ww2-tailbox"
            : "torpedo-ww2",
        StoreKind.Rocket => store.Id.StartsWith("rp3", StringComparison.Ordinal) ? "rocket-rp3"
            : store.Id.StartsWith("hvar", StringComparison.Ordinal) ? "rocket-hvar"
            : store.Id.StartsWith("wgr", StringComparison.Ordinal) ? "rocket-wgr21"
            : store.Id.StartsWith("rs-82", StringComparison.Ordinal) ? "rocket-rs82"
            : store.Id.StartsWith("rs-132", StringComparison.Ordinal) ? "rocket-rs132"
            : "rocket-r4m",
        StoreKind.DropTank => store.Id.Contains("slipper", StringComparison.Ordinal) ? "tank-slipper"
            : store.Id.Contains("lw", StringComparison.Ordinal) ? "tank-lw-flanged"
            : store.Id.Contains("108", StringComparison.Ordinal) || store.Id.Contains("90imp", StringComparison.Ordinal)
                ? "tank-paper-cigar"
                : "tank-teardrop",
        _ => store.Id.StartsWith("uk-hc-4000", StringComparison.Ordinal) ? "uk-hc-cookie"
            : store.Id.StartsWith("uk-sbc", StringComparison.Ordinal) ? "uk-sbc-box"
            : store.Id.StartsWith("uk-", StringComparison.Ordinal) ? "uk-mc-drum"
            : store.Id.StartsWith("sc-", StringComparison.Ordinal) || store.Id.StartsWith("it-", StringComparison.Ordinal) ? "lw-sc-ring"
            : store.Id.StartsWith("ijn-type99", StringComparison.Ordinal) ? "us-ap-boxfin"
            : store.Id.StartsWith("fab-", StringComparison.Ordinal)
                || store.Id.StartsWith("ija-", StringComparison.Ordinal)
                || store.Id.StartsWith("ijn-", StringComparison.Ordinal) ? "vvs-fab-ring"
            : "us-gp-boxfin",
    };

    private static void BuildUsBoxFinBomb(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf brass,
        float len, float bodyLen, float dia, float finSpan, float lugSpacing, string profile)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTailEnd = len * 0.5f;
        float ogiveRatio = profile == "us-ap-boxfin" ? 1.80f : profile == "us-sap-boxfin" ? 1.50f : 1.28f;
        float zOgiveEnd = MathF.Min(zNose + dia * ogiveRatio, zNose + bodyLen * 0.55f);
        float zBodyEnd = zNose + bodyLen;
        float tailLen = MathF.Max(dia * 0.72f, zTailEnd - zBodyEnd);
        float zFinStart = zTailEnd - tailLen;

        Span<Vector2> prof = stackalloc Vector2[11]
        {
            new(zNose, 0.008f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.16f), r * 0.42f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.36f), r * 0.70f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.62f), r * 0.89f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.84f), r * 0.98f),
            new(zOgiveEnd, r),
            new(Mathf.Lerp(zOgiveEnd, zBodyEnd, 0.55f), r),
            new(zBodyEnd - 0.06f, r * 0.96f),
            new(zFinStart + tailLen * 0.18f, r * 0.72f),
            new(zFinStart + tailLen * 0.52f, r * 0.36f),
            new(zTailEnd - 0.02f, r * 0.16f),
        };
        body.AddLathe(prof, BombRadialSegs);

        // Square open-ended box-fin shroud + 4 sheet vanes.
        float shroudLen = MathF.Max(dia * 0.55f, tailLen * 0.68f);
        float zShroud = zTailEnd - shroudLen * 0.52f;
        float shroudW = MathF.Max(finSpan, dia * 0.98f);
        body.AddBoxShroud(zShroud, shroudW, shroudLen, 0.014f);
        body.AddFinCross(zShroud - 0.01f, shroudW * 0.94f, tailLen * 0.88f, 0.012f);

        // Spinning brass nose fuze vane (GP only; SAP/AP have solid forged noses) + recessed tail vane.
        if (profile == "us-gp-boxfin")
        {
            brass.AddBox(new Vector3(0.0f, 0.0f, zNose - 0.025f), new Vector3(0.026f, 0.026f, 0.055f));
            brass.AddBox(new Vector3(0.0f, 0.0f, zNose - 0.048f), new Vector3(MathF.Max(0.08f, dia * 0.28f), 0.018f, 0.008f), 0.4f);
            brass.AddBox(new Vector3(0.0f, 0.0f, zNose - 0.048f), new Vector3(MathF.Max(0.08f, dia * 0.28f), 0.018f, 0.008f), -1.17f);
        }
        brass.AddBox(new Vector3(0.0f, 0.0f, zTailEnd - 0.045f), new Vector3(MathF.Max(0.07f, dia * 0.24f), 0.014f, 0.008f), 0.7f);
        brass.AddBox(new Vector3(0.0f, 0.0f, zTailEnd - 0.045f), new Vector3(0.014f, MathF.Max(0.07f, dia * 0.24f), 0.008f), 0.7f);

        AddDualSuspensionLugs(steel, r, zNose + bodyLen * 0.56f, lugSpacing > 0.01f ? lugSpacing : 0.356f);
    }

    private static void BuildUsM47Incendiary(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf brass,
        float len, float bodyLen, float dia, float finSpan, float lugSpacing)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        float zBodyEnd = zNose + bodyLen;
        Span<Vector2> prof = stackalloc Vector2[8]
        {
            new(zNose, 0.01f),
            new(zNose + r * 0.25f, r * 0.65f),
            new(zNose + r * 0.62f, r * 0.94f),
            new(zNose + r, r),
            new(zBodyEnd, r),
            new(zBodyEnd + 0.04f, r * 0.72f),
            new(zTail - 0.04f, r * 0.24f),
            new(zTail, r * 0.14f),
        };
        body.AddLathe(prof, BombRadialSegs);
        float finLen = MathF.Max(0.18f, len - bodyLen);
        float zFin = zTail - finLen * 0.52f;
        body.AddBoxShroud(zFin, MathF.Max(finSpan, dia * 0.98f), finLen * 0.85f, 0.010f);
        body.AddFinCross(zFin, finSpan * 0.92f, finLen, 0.009f);
        brass.AddBox(new Vector3(0.0f, 0.0f, zNose - 0.015f), new Vector3(0.025f, 0.025f, 0.032f));
        AddDualSuspensionLugs(steel, r, zNose + bodyLen * 0.45f, lugSpacing > 0.01f ? lugSpacing : 0.356f);
    }

    private static void BuildUkMcDrumBomb(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun,
        float len, float bodyLen, float dia, float finSpan, bool sharpNose)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        float zOgiveEnd = zNose + dia * (sharpNose ? 1.45f : 1.05f);
        float zBodyEnd = zNose + bodyLen;
        float tailLen = MathF.Max(0.28f, zTail - zBodyEnd);

        Span<Vector2> prof = stackalloc Vector2[10]
        {
            new(zNose, 0.01f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.22f), r * (sharpNose ? 0.36f : 0.52f)),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.55f), r * 0.84f),
            new(zOgiveEnd, r),
            new(Mathf.Lerp(zOgiveEnd, zBodyEnd, 0.65f), r),
            new(zBodyEnd, r * 0.90f),
            new(zBodyEnd + tailLen * 0.26f, r * 0.52f),
            new(zBodyEnd + tailLen * 0.48f, r * 0.34f),
            new(zTail - 0.05f, r * 0.24f),
            new(zTail, r * 0.16f),
        };
        body.AddLathe(prof, BombRadialSegs);

        // Distinctive British conical neck + open cylindrical drum tail shroud around 4 vanes.
        float drumLen = tailLen * 0.62f;
        float zDrum = zTail - drumLen * 0.5f;
        body.AddTubeRing(zDrum, MathF.Max(r * 0.96f, finSpan * 0.5f), 0.014f, drumLen, BombRadialSegs);
        body.AddFinCross(zDrum, MathF.Max(dia * 0.92f, finSpan * 0.94f), drumLen * 1.06f, 0.011f);
        Span<Vector2> fuzePlug = stackalloc Vector2[2] { new(zNose - 0.014f, dia * 0.08f), new(zNose + 0.022f, dia * 0.11f) };
        gun.AddLathe(fuzePlug, 12);
        steel.AddBox(new Vector3(0.0f, r + 0.018f, zNose + bodyLen * 0.50f), new Vector3(0.036f, 0.040f, 0.090f));
    }

    private static void BuildUkCookieDrum(SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun, float len, float bodyLen, float dia)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zBodyEnd = zNose + bodyLen;
        float zTail = len * 0.5f;
        float tailDrumLen = MathF.Max(0.42f, zTail - zBodyEnd);

        // Blunt flat-ended thin-walled sheet-steel boiler drum.
        Span<Vector2> prof = stackalloc Vector2[8]
        {
            new(zNose, r * 0.30f),
            new(zNose + 0.08f, r * 0.86f),
            new(zNose + 0.18f, r),
            new(zNose + bodyLen * 0.35f, r),
            new(zNose + bodyLen * 0.72f, r),
            new(zBodyEnd - 0.06f, r),
            new(zBodyEnd, r * 0.95f),
            new(zBodyEnd + 0.04f, r * 0.35f),
        };
        body.AddLathe(prof, 24);
        // Three bolted circumferential drum seam bands + 3 recessed nose fuze pockets.
        for (int i = 0; i < 3; i++)
        {
            float zb = Mathf.Lerp(zNose + 0.36f, zBodyEnd - 0.26f, i * 0.5f);
            steel.AddTubeRing(zb, r + 0.008f, 0.020f, 0.045f, 24, doubleSided: false);
        }
        for (int i = 0; i < 3; i++)
        {
            float th = i * MathF.Tau / 3.0f;
            gun.AddBox(new Vector3(MathF.Cos(th) * r * 0.42f, MathF.Sin(th) * r * 0.42f, zNose + 0.04f),
                new Vector3(0.08f, 0.08f, 0.06f));
        }
        // Short open cylindrical drum tail — NO aerodynamic fins!
        body.AddTubeRing(zBodyEnd + tailDrumLen * 0.5f, r * 0.98f, 0.018f, tailDrumLen, 24);
    }

    private static void BuildUkHc2000Slotted(SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun, float len, float bodyLen, float dia)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zBodyEnd = zNose + bodyLen;
        float zTail = len * 0.5f;
        float tailLen = MathF.Max(0.8f, zTail - zBodyEnd);

        Span<Vector2> prof = stackalloc Vector2[6]
        {
            new(zNose, r * 0.25f),
            new(zNose + 0.12f, r * 0.88f),
            new(zNose + 0.22f, r),
            new(zBodyEnd - 0.06f, r),
            new(zBodyEnd, r * 0.94f),
            new(zBodyEnd + 0.06f, r * 0.45f),
        };
        body.AddLathe(prof, 22);
        Span<Vector2> hcFuze = stackalloc Vector2[2] { new(zNose - 0.016f, 0.045f), new(zNose + 0.032f, 0.056f) };
        gun.AddLathe(hcFuze, 12);
        // Long slotted cylindrical tail drum approximated by front/aft rings + 4 curved sheet panels.
        body.AddTubeRing(zBodyEnd + 0.14f, r * 0.99f, 0.016f, 0.26f, 22);
        body.AddTubeRing(zTail - 0.18f, r * 0.99f, 0.016f, 0.34f, 22);
        for (int i = 0; i < 4; i++)
        {
            float th = i * MathF.PI * 0.5f;
            steel.AddBox(new Vector3(MathF.Cos(th) * r * 0.96f, MathF.Sin(th) * r * 0.96f, zBodyEnd + tailLen * 0.5f),
                new Vector3(0.024f, r * 0.45f, tailLen * 0.92f), th);
        }
    }

    private static void BuildUkTallboy(SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun, float len, float bodyLen, float dia, float finSpan)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        float zMax = zNose + bodyLen * 0.48f;

        Span<Vector2> prof = stackalloc Vector2[12]
        {
            new(zNose, 0.012f),
            new(zNose + 0.25f, r * 0.28f),
            new(zNose + 0.65f, r * 0.58f),
            new(zNose + 1.15f, r * 0.84f),
            new(zMax, r),
            new(zMax + 0.70f, r * 0.96f),
            new(zMax + 1.45f, r * 0.80f),
            new(zMax + 2.25f, r * 0.56f),
            new(zTail - 1.25f, r * 0.35f),
            new(zTail - 0.50f, r * 0.22f),
            new(zTail - 0.08f, r * 0.14f),
            new(zTail, 0.03f),
        };
        body.AddLathe(prof, 24);
        // No. 78 Mk I spin tail: 4 large 5-degree offset stabilizing fins.
        float finLen = 1.65f;
        body.AddFinCross(zTail - finLen * 0.56f, MathF.Max(dia * 1.05f, finSpan), finLen, 0.024f, Mathf.DegToRad(5.0f));
        steel.AddTubeRing(zTail - finLen * 0.56f, r * 0.96f, 0.022f, 0.14f, 20);
        gun.AddBox(new Vector3(0.0f, 0.0f, zTail - 0.12f), new Vector3(0.18f, 0.18f, 0.18f));
    }

    private static void BuildUkSbcBox(SurfaceBuf body, SurfaceBuf steel, float len, float width, float height)
    {
        float w = width > 0.1f ? width : 0.279f;
        float h = height > 0.1f ? height : 0.189f;
        // Faceted rectangular sheet-metal canister holding 90× 4 lb incendiaries.
        body.AddBox(Vector3.Zero, new Vector3(w, h, len));
        // End-cap rims, 3 hinged bottom-drop divider ribs, and dorsal suspension strap.
        steel.AddBox(new Vector3(0.0f, 0.0f, -len * 0.49f), new Vector3(w + 0.018f, h + 0.018f, 0.04f));
        steel.AddBox(new Vector3(0.0f, 0.0f, len * 0.49f), new Vector3(w + 0.018f, h + 0.018f, 0.04f));
        for (int i = -1; i <= 1; i++)
        {
            steel.AddBox(new Vector3(0.0f, -h * 0.51f, i * len * 0.24f), new Vector3(w + 0.01f, 0.014f, 0.03f));
        }
        steel.AddBox(new Vector3(0.0f, h * 0.52f, 0.0f), new Vector3(0.045f, 0.025f, len * 0.72f));
    }

    private static void BuildUkTiMarker(SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun, float len, float bodyLen, float dia, float finSpan)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zBodyEnd = zNose + bodyLen;
        float zTail = len * 0.5f;
        float tailLen = MathF.Max(0.45f, zTail - zBodyEnd);

        Span<Vector2> prof = stackalloc Vector2[8]
        {
            new(zNose, r * 0.28f),
            new(zNose + 0.06f, r * 0.78f),
            new(zNose + 0.14f, r),
            new(zBodyEnd - 0.04f, r),
            new(zBodyEnd + tailLen * 0.22f, r * 0.48f),
            new(zBodyEnd + tailLen * 0.52f, r * 0.30f),
            new(zTail - 0.04f, r * 0.20f),
            new(zTail, r * 0.14f),
        };
        body.AddLathe(prof, BombRadialSegs);
        Span<Vector2> tiFuze = stackalloc Vector2[2] { new(zNose - 0.022f, r * 0.20f), new(zNose + 0.016f, r * 0.26f) };
        gun.AddLathe(tiFuze, 12);
        float drumLen = tailLen * 0.78f;
        body.AddTubeRing(zTail - drumLen * 0.5f, MathF.Max(r * 0.98f, finSpan * 0.5f), 0.012f, drumLen, BombRadialSegs);
        body.AddFinCross(zTail - drumLen * 0.5f, finSpan * 0.95f, drumLen * 1.02f, 0.010f);
        steel.AddBox(new Vector3(0.0f, r + 0.018f, zNose + bodyLen * 0.48f), new Vector3(0.032f, 0.038f, 0.08f));
    }

    private static void BuildLuftwaffeBomb(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun,
        float len, float bodyLen, float dia, float finSpan, float kopfringDia, string profile)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zBodyEnd = zNose + bodyLen;
        float zTail = len * 0.5f;
        float tailLen = MathF.Max(dia * 0.85f, zTail - zBodyEnd);
        bool sharpNose = profile == "lw-sd-ring" || profile == "lw-pc-ring";
        bool bluntCluster = profile == "lw-ab-cluster";
        float zOgiveEnd = zNose + (bluntCluster ? dia * 0.65f : sharpNose ? dia * 1.38f : dia * 1.15f);

        Span<Vector2> prof = stackalloc Vector2[11]
        {
            new(zNose, bluntCluster ? r * 0.25f : 0.008f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.20f), r * (bluntCluster ? 0.68f : sharpNose ? 0.34f : 0.44f)),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.50f), r * (bluntCluster ? 0.92f : 0.78f)),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.80f), r * 0.97f),
            new(zOgiveEnd, r),
            new(Mathf.Lerp(zOgiveEnd, zBodyEnd, 0.60f), r),
            new(zBodyEnd - 0.04f, r * 0.96f),
            new(zBodyEnd + tailLen * 0.18f, r * 0.62f),
            new(zBodyEnd + tailLen * 0.48f, r * 0.34f),
            new(zTail - 0.05f, r * 0.22f),
            new(zTail, r * 0.14f),
        };
        body.AddLathe(prof, BombRadialSegs);

        // Riveted tail-cone flange seam + cruciform fins + circular Leitwerkkranz ring strut.
        steel.AddTubeRing(zBodyEnd, r * 0.96f, 0.014f, 0.032f, BombRadialSegs, doubleSided: false);
        float zFin = zTail - tailLen * 0.44f;
        float ringDia = MathF.Max(finSpan, dia * 1.04f);
        body.AddFinCross(zFin, ringDia, tailLen * 0.82f, 0.011f);
        steel.AddTubeRing(zFin + tailLen * 0.16f, ringDia * 0.48f, 0.014f, MathF.Max(0.030f, tailLen * 0.12f), BombRadialSegs);

        // Dorsal H-lug (Aufhängeöse) at CoG.
        float zLug = zNose + bodyLen * 0.52f;
        steel.AddBox(new Vector3(0.0f, r + 0.018f, zLug), new Vector3(0.026f, 0.040f, 0.11f));
        steel.AddBox(new Vector3(0.0f, r + 0.036f, zLug), new Vector3(0.048f, 0.014f, 0.042f));

        // Lateral El.AZ electrical fuze pocket(s) on side flank (iconic Luftwaffe cue).
        if (profile == "lw-sc-ring" || profile == "lw-sd-ring")
        {
            float zFuze = zNose + bodyLen * 0.38f;
            gun.AddBox(new Vector3(r * 0.98f, 0.01f, zFuze), new Vector3(0.028f, 0.056f, 0.088f));
            if (dia >= 0.35f)
            {
                gun.AddBox(new Vector3(-r * 0.98f, 0.01f, zFuze + bodyLen * 0.22f), new Vector3(0.026f, 0.050f, 0.078f));
            }
        }
        else if (bluntCluster)
        {
            // Axial clamshell seam ridge + 3 hinge bands on AB 250-2 container.
            steel.AddBox(new Vector3(r * 0.98f, 0.0f, zNose + bodyLen * 0.52f), new Vector3(0.018f, 0.018f, bodyLen * 0.78f));
            steel.AddBox(new Vector3(-r * 0.98f, 0.0f, zNose + bodyLen * 0.52f), new Vector3(0.018f, 0.018f, bodyLen * 0.78f));
            for (int i = 0; i < 3; i++)
            {
                steel.AddTubeRing(zNose + bodyLen * (0.28f + i * 0.24f), r + 0.008f, 0.012f, 0.026f, BombRadialSegs, doubleSided: false);
            }
        }

        // Anti-ricochet triangular-section nose Kopfring collar when specified.
        if (kopfringDia > 0.01f)
        {
            float zKopfring = zNose + MathF.Max(0.08f, dia * 0.36f);
            steel.AddKopfring(zKopfring, kopfringDia, MathF.Max(0.014f, dia * 0.042f));
        }
    }

    private static void BuildRp3Rocket(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun,
        float len, float motorBodyLen, float motorDia, float warheadDia, float finSpan)
    {
        float rm = motorDia * 0.5f;
        float rw = warheadDia * 0.5f;
        float zNose = -len * 0.5f;
        float zHeadEnd = zNose + MathF.Max(0.38f, len - motorBodyLen);
        float zTail = len * 0.5f;

        // Bulbous 60 lb warhead stepping cleanly down to narrow 3-inch cordite tube (NO rail!).
        Span<Vector2> prof = stackalloc Vector2[11]
        {
            new(zNose, 0.008f),
            new(zNose + 0.06f, rw * 0.55f),
            new(zNose + 0.14f, rw * 0.90f),
            new(zNose + 0.22f, rw),
            new(zHeadEnd - 0.08f, rw),
            new(zHeadEnd, rw * 0.72f),
            new(zHeadEnd + 0.04f, rm),
            new(zTail - 0.08f, rm),
            new(zTail - 0.03f, rm * 1.10f),
            new(zTail, rm * 0.85f),
            new(zTail + 0.01f, rm * 0.52f),
        };
        body.AddLathe(prof, RocketRadialSegs);
        gun.AddTubeRing(zTail - 0.02f, rm * 0.96f, 0.010f, 0.045f, RocketRadialSegs, doubleSided: false);
        steel.AddFinCross(zTail - 0.10f, finSpan, 0.16f, 0.008f);
    }

    private static void BuildHvarRocket(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun,
        float len, float bodyLen, float dia, float finSpan)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        // Constant 5-inch body with blunt rounded-ogive nose & fuze plug (NO stub!).
        Span<Vector2> prof = stackalloc Vector2[9]
        {
            new(zNose, r * 0.22f),
            new(zNose + 0.05f, r * 0.62f),
            new(zNose + 0.14f, r * 0.90f),
            new(zNose + 0.24f, r),
            new(zNose + bodyLen, r),
            new(zTail - 0.14f, r * 0.94f),
            new(zTail - 0.04f, r * 0.78f),
            new(zTail, r * 0.65f),
            new(zTail + 0.01f, r * 0.40f),
        };
        body.AddLathe(prof, RocketRadialSegs);
        Span<Vector2> hvarFuze = stackalloc Vector2[2] { new(zNose - 0.028f, r * 0.22f), new(zNose + 0.008f, r * 0.30f) };
        gun.AddLathe(hvarFuze, 12);
        steel.AddFinCross(zTail - 0.16f, finSpan, 0.24f, 0.008f);
    }

    private static void BuildR4mRocket(SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun, float len, float dia, float finSpan)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        Span<Vector2> prof = stackalloc Vector2[6]
        {
            new(zNose, r * 0.24f),
            new(zNose + 0.03f, r * 0.78f),
            new(zNose + 0.08f, r),
            new(zTail - 0.05f, r),
            new(zTail - 0.01f, r * 0.85f),
            new(zTail, r * 0.55f),
        };
        body.AddLathe(prof, 12);
        gun.AddTubeRing(zTail - 0.01f, r * 0.92f, 0.006f, 0.025f, 12, doubleSided: false);
        // Compact tucked folding flip-fins (no comb rack baked in!).
        float tuckedSpan = MathF.Min(finSpan * 0.45f, dia * 1.5f);
        steel.AddFinCross(zTail - 0.07f, tuckedSpan, 0.11f, 0.005f);
    }

    private static void BuildWgr21Rocket(SurfaceBuf body, SurfaceBuf gun, float len, float dia)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        // Heavy blunt 21 cm mortar shell, boat-tailed spin-stabilized base (finless, NO tube!).
        Span<Vector2> prof = stackalloc Vector2[8]
        {
            new(zNose, r * 0.18f),
            new(zNose + 0.08f, r * 0.58f),
            new(zNose + 0.20f, r * 0.88f),
            new(zNose + 0.34f, r),
            new(zTail - 0.18f, r),
            new(zTail - 0.06f, r * 0.84f),
            new(zTail, r * 0.68f),
            new(zTail + 0.01f, r * 0.45f),
        };
        body.AddLathe(prof, 18);
        gun.AddTubeRing(zTail - 0.02f, r * 0.72f, 0.014f, 0.055f, 18, doubleSided: false);
    }

    private static void BuildVvsFabRingBomb(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun,
        float len, float bodyLen, float dia, float finSpan, float lugSpacing)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zBodyEnd = zNose + bodyLen;
        float zTail = len * 0.5f;
        float tailLen = MathF.Max(dia * 0.90f, zTail - zBodyEnd);
        float zOgiveEnd = MathF.Min(zNose + dia * 0.95f, zNose + bodyLen * 0.48f);

        // Soviet FAB-50sv/100/250sv/500sv: blunt welded-steel ogive + cylindrical casing + tapered tail cone.
        Span<Vector2> prof = stackalloc Vector2[11]
        {
            new(zNose, r * 0.14f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.22f), r * 0.56f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.55f), r * 0.86f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.84f), r * 0.98f),
            new(zOgiveEnd, r),
            new(Mathf.Lerp(zOgiveEnd, zBodyEnd, 0.65f), r),
            new(zBodyEnd - 0.03f, r * 0.97f),
            new(zBodyEnd + tailLen * 0.22f, r * 0.66f),
            new(zBodyEnd + tailLen * 0.54f, r * 0.36f),
            new(zTail - 0.04f, r * 0.22f),
            new(zTail, r * 0.15f),
        };
        body.AddLathe(prof, BombRadialSegs);

        // Exposed AM-A nose fuze boss + circumferential weld seam ring behind casing.
        Span<Vector2> fuzeBoss = stackalloc Vector2[2] { new(zNose - 0.022f, r * 0.14f), new(zNose + 0.016f, r * 0.20f) };
        gun.AddLathe(fuzeBoss, 12);
        steel.AddTubeRing(zBodyEnd, r * 0.97f, 0.014f, 0.028f, BombRadialSegs, doubleSided: false);

        // Cruciform flat-sheet tail fins enclosed by Soviet cylindrical outer stabilizing ring (stabilizator).
        float zFin = zTail - tailLen * 0.44f;
        float ringDia = MathF.Max(finSpan, dia * 1.08f);
        float ringBandLen = MathF.Max(0.055f, tailLen * 0.34f);
        body.AddFinCross(zFin, ringDia * 0.98f, tailLen * 0.84f, 0.011f);
        body.AddTubeRing(zTail - ringBandLen * 0.54f, ringDia * 0.49f, 0.013f, ringBandLen, BombRadialSegs);

        // Single dorsal suspension lug for 50-100 kg FAB, dual 250 mm lugs for 250-500 kg FAB.
        float zLug = zNose + bodyLen * 0.50f;
        if (lugSpacing > 0.01f)
        {
            AddDualSuspensionLugs(steel, r, zLug, lugSpacing);
        }
        else
        {
            steel.AddBox(new Vector3(0.0f, r + 0.018f, zLug), new Vector3(0.028f, 0.040f, 0.095f));
        }
    }

    private static void BuildVvsRsRocket(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf gun,
        float len, float bodyLen, float dia, float finSpan)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        float zOgiveEnd = zNose + MathF.Min(dia * 1.35f, bodyLen * 0.42f);

        // Soviet RS-82 / RS-132: ogive warhead, constant-diameter motor casing, slight rear nozzle flare (NO rail!).
        Span<Vector2> prof = stackalloc Vector2[10]
        {
            new(zNose, r * 0.14f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.28f), r * 0.58f),
            new(Mathf.Lerp(zNose, zOgiveEnd, 0.65f), r * 0.89f),
            new(zOgiveEnd, r),
            new(zNose + bodyLen, r),
            new(zTail - 0.08f, r * 0.96f),
            new(zTail - 0.035f, r * 0.72f),
            new(zTail - 0.015f, r * 0.86f),
            new(zTail, r * 0.92f),
            new(zTail + 0.008f, r * 0.58f),
        };
        body.AddLathe(prof, RocketRadialSegs);
        Span<Vector2> noseFuze = stackalloc Vector2[2] { new(zNose - 0.020f, r * 0.14f), new(zNose + 0.008f, r * 0.22f) };
        gun.AddLathe(noseFuze, 12);
        gun.AddTubeRing(zTail - 0.012f, r * 0.88f, 0.009f, 0.030f, RocketRadialSegs, doubleSided: false);

        // Four fixed stamped-steel cruciform stabilizing fins + dorsal T-guide buttons riding RO-82/RO-132 rail.
        float finLen = MathF.Max(0.12f, len * 0.24f);
        steel.AddFinCross(zTail - finLen * 0.58f, finSpan, finLen, 0.007f);
        steel.AddBox(new Vector3(0.0f, r + 0.009f, zNose + bodyLen * 0.35f), new Vector3(0.018f, 0.016f, 0.028f));
        steel.AddBox(new Vector3(0.0f, r + 0.009f, zNose + bodyLen * 0.78f), new Vector3(0.018f, 0.016f, 0.028f));
    }

    private static void BuildTorpedo(
        SurfaceBuf body, SurfaceBuf steel, SurfaceBuf brass, SurfaceBuf alloy, SurfaceBuf gun,
        float len, float bodyLen, float dia, float finSpan, float lugSpacing, bool withTailbox)
    {
        float r = dia * 0.5f;
        float zNose = -len * 0.5f;
        float zTail = len * 0.5f;
        float noseLen = MathF.Min(r * 1.15f, len * 0.14f);
        float zBodyEnd = zNose + MathF.Max(bodyLen, len * 0.68f);
        float tailLen = MathF.Max(0.45f, zTail - zBodyEnd);

        // Hemispherical warhead nose -> cylindrical air-flask/warhead body -> tapered afterbody cone.
        Span<Vector2> prof = stackalloc Vector2[12]
        {
            new(zNose, r * 0.18f),
            new(zNose + noseLen * 0.18f, r * 0.58f),
            new(zNose + noseLen * 0.48f, r * 0.86f),
            new(zNose + noseLen * 0.80f, r * 0.98f),
            new(zNose + noseLen, r),
            new(Mathf.Lerp(zNose + noseLen, zBodyEnd, 0.50f), r),
            new(zBodyEnd, r),
            new(zBodyEnd + tailLen * 0.25f, r * 0.84f),
            new(zBodyEnd + tailLen * 0.55f, r * 0.58f),
            new(zBodyEnd + tailLen * 0.82f, r * 0.34f),
            new(zTail - 0.10f, r * 0.22f),
            new(zTail, r * 0.14f),
        };
        body.AddLathe(prof, TankRadialSegs);

        // Contact pistol whisker ring & warhead seam collar.
        steel.AddBox(new Vector3(0.0f, 0.0f, zNose - 0.025f), new Vector3(r * 0.32f, r * 0.32f, 0.05f));
        alloy.AddTubeRing(zNose + len * 0.23f, r * 0.99f, 0.012f, 0.045f, TankRadialSegs, doubleSided: false);
        gun.AddTubeRing(zBodyEnd, r * 0.98f, 0.012f, 0.032f, TankRadialSegs, doubleSided: false);

        // Cruciform tail fins + protective shroud ring (or breakaway wooden tailbox on Mk 13 / Type 91).
        float finLen = MathF.Max(0.32f, tailLen * 0.55f);
        float zFin = zTail - finLen * 0.72f;
        steel.AddFinCross(zFin, finSpan, finLen, 0.012f);
        if (withTailbox)
        {
            steel.AddBoxShroud(zTail - 0.22f, finSpan * 0.96f, 0.44f, 0.016f);
        }
        else
        {
            steel.AddTubeRing(zFin, finSpan * 0.48f, 0.012f, finLen * 0.36f, 16);
        }

        // Twin contra-rotating brass propellers at aft tail hub.
        for (int p = 0; p < 2; p++)
        {
            float zProp = zTail - 0.08f + p * 0.075f;
            float twist = p == 0 ? 0.35f : -0.35f;
            brass.AddFinCross(zProp, dia * 0.74f, 0.035f, 0.009f, spinAngleRad: twist, diagonal: p == 1);
        }

        // Overhead lifting band / lug spacing for ventral torpedo crutches.
        float zLug = zNose + len * 0.44f;
        if (lugSpacing > 0.01f)
        {
            AddDualSuspensionLugs(steel, r, zLug, lugSpacing);
        }
    }

    private static void BuildTeardropTank(SurfaceBuf body, SurfaceBuf alloy, SurfaceBuf steel, float len, float dia)
    {
        float r = dia * 0.5f;
        float z0 = -len * 0.5f;
        Span<Vector2> prof = stackalloc Vector2[13];
        for (int i = 0; i < prof.Length; i++)
        {
            float t = i / (float)(prof.Length - 1);
            // Streamlined teardrop with fuller nose (peak at t ≈ 0.38) and tapered aft cone.
            float rad = t < 0.38f
                ? r * MathF.Sin((t / 0.38f) * MathF.PI * 0.5f)
                : r * MathF.Pow(MathF.Cos(((t - 0.38f) / 0.62f) * MathF.PI * 0.5f), 0.82f);
            prof[i] = new Vector2(z0 + t * len, MathF.Max(0.01f, rad));
        }
        body.AddLathe(prof, TankRadialSegs);
        // Prominent horizontal weld flange seam + dorsal filler cap (NO pylon!).
        alloy.AddBox(new Vector3(r * 1.00f, 0.0f, 0.0f), new Vector3(0.022f, 0.014f, len * 0.66f));
        alloy.AddBox(new Vector3(-r * 1.00f, 0.0f, 0.0f), new Vector3(0.022f, 0.014f, len * 0.66f));
        steel.AddBox(new Vector3(0.0f, r * 0.96f, -len * 0.14f), new Vector3(0.065f, 0.026f, 0.065f));
    }

    private static void BuildPaperCigarTank(SurfaceBuf body, SurfaceBuf steel, SurfaceBuf alloy, float len, float dia)
    {
        float r = dia * 0.5f;
        float z0 = -len * 0.5f;
        Span<Vector2> prof = stackalloc Vector2[11]
        {
            new(z0, 0.01f),
            new(z0 + len * 0.08f, r * 0.52f),
            new(z0 + len * 0.18f, r * 0.85f),
            new(z0 + len * 0.30f, r),
            new(z0 + len * 0.50f, r),
            new(z0 + len * 0.70f, r),
            new(z0 + len * 0.82f, r * 0.84f),
            new(z0 + len * 0.91f, r * 0.56f),
            new(z0 + len * 0.97f, r * 0.28f),
            new(z0 + len, 0.01f),
            new(z0 + len + 0.005f, 0.008f),
        };
        body.AddLathe(prof, TankRadialSegs);
        // Two raised clamping hoop bands joining the 3-piece paper shell (NO pylon!).
        steel.AddTubeRing(z0 + len * 0.34f, r + 0.008f, 0.016f, 0.036f, TankRadialSegs, doubleSided: false);
        steel.AddTubeRing(z0 + len * 0.66f, r + 0.008f, 0.016f, 0.036f, TankRadialSegs, doubleSided: false);
        alloy.AddBox(new Vector3(0.0f, r * 0.98f, -len * 0.10f), new Vector3(0.060f, 0.022f, 0.060f));
    }

    private static void BuildLwFlangedTank(SurfaceBuf body, SurfaceBuf alloy, SurfaceBuf steel, float len, float dia)
    {
        float r = dia * 0.5f;
        float z0 = -len * 0.5f;
        Span<Vector2> prof = stackalloc Vector2[11];
        for (int i = 0; i < prof.Length; i++)
        {
            float t = i / (float)(prof.Length - 1);
            float rad = t < 0.32f
                ? r * MathF.Sin((t / 0.32f) * MathF.PI * 0.5f)
                : t <= 0.64f ? r
                : r * MathF.Cos(((t - 0.64f) / 0.36f) * MathF.PI * 0.5f);
            prof[i] = new Vector2(z0 + t * len, MathF.Max(0.01f, rad));
        }
        body.AddLathe(prof, TankRadialSegs);
        // Iconic pinched horizontal pressed-steel midline flange lip running nose-to-tail!
        alloy.AddBox(new Vector3(r * 1.01f, 0.0f, 0.0f), new Vector3(0.034f, 0.012f, len * 0.86f));
        alloy.AddBox(new Vector3(-r * 1.01f, 0.0f, 0.0f), new Vector3(0.034f, 0.012f, len * 0.86f));
        steel.AddTubeRing(z0 + len * 0.33f, r + 0.006f, 0.014f, 0.028f, TankRadialSegs, doubleSided: false);
        steel.AddTubeRing(z0 + len * 0.63f, r + 0.006f, 0.014f, 0.028f, TankRadialSegs, doubleSided: false);
    }

    private static void BuildSlipperTank(SurfaceBuf body, SurfaceBuf steel, SurfaceBuf alloy, float len, float width)
    {
        float rw = width * 0.5f;
        float z0 = -len * 0.5f;
        Span<Vector2> prof = stackalloc Vector2[11];
        for (int i = 0; i < prof.Length; i++)
        {
            float t = i / (float)(prof.Length - 1);
            float rad = t < 0.25f
                ? rw * MathF.Pow(t / 0.25f, 0.55f)
                : t < 0.62f ? rw
                : rw * MathF.Cos(((t - 0.62f) / 0.38f) * MathF.PI * 0.5f);
            prof[i] = new Vector2(z0 + t * len, MathF.Max(0.012f, rad));
        }
        // Conformal flat-topped D-section hugging Spitfire fuselage belly (NO pylon!).
        body.AddLathe(prof, TankRadialSegs, capFront: true, capBack: true, yScale: 0.72f, xScale: 1.0f, flatTop: true);
        float rimY = rw * 0.72f * 0.22f;
        steel.AddBox(new Vector3(0.0f, rimY + 0.008f, 0.0f), new Vector3(width * 0.90f, 0.016f, len * 0.72f));
        alloy.AddBox(new Vector3(0.0f, rimY + 0.018f, -len * 0.16f), new Vector3(0.055f, 0.018f, 0.055f));
    }

    private static void AddDualSuspensionLugs(SurfaceBuf steel, float r, float zCenter, float spacing)
    {
        float hz = spacing * 0.5f;
        for (int side = -1; side <= 1; side += 2)
        {
            float z = zCenter + side * hz;
            steel.AddBox(new Vector3(0.0f, r + 0.018f, z), new Vector3(0.028f, 0.042f, 0.036f));
        }
    }
}
