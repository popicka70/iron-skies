using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free roof geometry builder for non-rectangular extruded OSM polygons
/// (<see cref="StructureCell.Mesh"/>, ADR-0043 / Spec 0078).
/// Replaces dead-flat horizontal caps on historic L/U/O courtyard blocks with bounded
/// mitered inset-ridge pitched roofs (and raises crisp perimeter parapets over recessed
/// decks for flat/industrial polygons).
/// </summary>
public static class ExtrudedRoofBuilder
{
    public readonly struct RoofVertex
    {
        public readonly float X;
        public readonly float Y;
        public readonly float Z;
        public readonly float U;
        public readonly float V;
        public readonly bool IsRoofSurface;

        public RoofVertex(float x, float y, float z, float u, float v, bool isRoofSurface)
        {
            X = x;
            Y = y;
            Z = z;
            U = u;
            V = v;
            IsRoofSurface = isRoofSurface;
        }
    }

    public readonly struct BuildResult
    {
        public readonly bool UsedPitchedRoof;
        public readonly float RidgeHeightM;
        public readonly int TriangleCount;

        public BuildResult(bool usedPitchedRoof, float ridgeHeightM, int triangleCount)
        {
            UsedPitchedRoof = usedPitchedRoof;
            RidgeHeightM = ridgeHeightM;
            TriangleCount = triangleCount;
        }
    }

    private const byte ArchHouse = 0;
    private const byte ArchTownhouse = 1;
    private const byte ArchApartment = 2;
    private const byte ArchFarmhouse = 3;
    private const byte ArchBarn = 4;
    private const byte ArchChurch = 6;
    private const byte ArchChapel = 7;
    private const byte ArchCathedral = 9;
    private const byte ArchAbbey = 10;
    private const byte ArchChateau = 12;
    private const byte ArchManor = 13;

    public static bool ShouldUsePitchedRoof(in StructureCell.Mesh mesh, in BuildingKitProfile kit)
    {
        if (mesh.Roof == StructureCell.Roof.Flat)
        {
            return false;
        }

        bool pitchedArch = mesh.Archetype is ArchHouse or ArchTownhouse or ArchApartment
            or ArchFarmhouse or ArchBarn or ArchChurch or ArchChapel or ArchCathedral
            or ArchAbbey or ArchChateau or ArchManor;
        if (!pitchedArch)
        {
            return false;
        }

        return BuildingRoofFurniturePlanner.Hash01(mesh.Id, 131) < kit.ExtrudedPitchedChance;
    }

    /// <summary>
    /// Builds roof triangles (CW outward-facing in Godot X=east, Z=-north, Y=up) for one
    /// extruded cell building, starting at eave <paramref name="topY"/> with wall height
    /// <paramref name="bodyTop"/>.
    /// </summary>
    public static BuildResult BuildRoof(
        StructureCell.Mesh mesh,
        double originEast,
        double originNorth,
        double centreEast,
        double centreNorth,
        float topY,
        float bodyTop,
        in BuildingKitProfile kit,
        List<RoofVertex> outTriangles)
    {
        int startCount = outTriangles.Count;
        int totalPts = mesh.Points.Length / 2;
        if (totalPts < 3 || mesh.Triangles.Length < 3 || mesh.RingSizes.Length == 0)
        {
            return default;
        }

        // Compute total polygon area and perimeter in local East/North metres to estimate wing half-width.
        double totalArea = 0.0;
        double totalPerim = 0.0;
        int ringOffset = 0;
        for (int r = 0; r < mesh.RingSizes.Length; r++)
        {
            int count = mesh.RingSizes[r];
            if (count < 3 || ringOffset + count > totalPts)
            {
                ringOffset += count;
                continue;
            }

            double signed2 = ComputeRingSignedArea2(mesh.Points, ringOffset, count);
            double area = System.Math.Abs(signed2) * 0.5;
            totalArea += r == 0 ? area : -area;
            for (int i = 0; i < count; i++)
            {
                int a = (ringOffset + i) * 2;
                int b = (ringOffset + ((i + 1) % count)) * 2;
                double dx = mesh.Points[b] - mesh.Points[a];
                double dy = mesh.Points[b + 1] - mesh.Points[a + 1];
                totalPerim += System.Math.Sqrt(dx * dx + dy * dy);
            }

            ringOffset += count;
        }

        bool wantPitched = ShouldUsePitchedRoof(mesh, in kit) && totalArea > 20.0 && totalPerim > 12.0;
        if (wantPitched)
        {
            // Hydraulic half-width = Area / Perimeter (for a 12 m thick courtyard ring, Area/Perim ~= 6 m).
            float wingHalfWidth = (float)System.Math.Clamp(totalArea / System.Math.Max(totalPerim, 1.0), 1.6, 5.2);
            float insetDist = System.Math.Clamp(wingHalfWidth * 0.78f, 1.35f, 4.4f);
            float pitchTan = mesh.Roof == StructureCell.Roof.Mansard ? 0.68f : 0.58f;
            float roofH = System.Math.Clamp(insetDist * pitchTan, 1.15f, 4.6f);

            if (TryBuildInsetPitchedRoof(
                    mesh, originEast, originNorth, centreEast, centreNorth,
                    topY, bodyTop, insetDist, roofH, kit.EaveOverhangM, outTriangles))
            {
                return new BuildResult(true, roofH, (outTriangles.Count - startCount) / 3);
            }

            // Validation failed on a degenerate polygon -> roll back and emit clean parapeted roof.
            if (outTriangles.Count > startCount)
            {
                outTriangles.RemoveRange(startCount, outTriangles.Count - startCount);
            }
        }

        BuildParapetedFlatRoof(
            mesh, originEast, originNorth, centreEast, centreNorth,
            topY, bodyTop, kit.ParapetHeightM, outTriangles);
        return new BuildResult(false, kit.ParapetHeightM, (outTriangles.Count - startCount) / 3);
    }

    private static bool TryBuildInsetPitchedRoof(
        StructureCell.Mesh mesh,
        double originEast,
        double originNorth,
        double centreEast,
        double centreNorth,
        float topY,
        float bodyTop,
        float initialInsetM,
        float roofH,
        float eaveOverhangM,
        List<RoofVertex> outTriangles)
    {
        int totalPts = mesh.Points.Length / 2;
        float[] insetPts = new float[totalPts * 2];
        float[] outerEavePts = new float[totalPts * 2];

        // Try initial inset, then a tighter conservative inset if acute corners flip.
        float chosenInset = initialInsetM;
        bool valid = false;
        for (int attempt = 0; attempt < 2; attempt++)
        {
            float inset = attempt == 0 ? initialInsetM : initialInsetM * 0.52f;
            if (ComputeAllRingsOffset(mesh, totalPts, inset, insetPts))
            {
                chosenInset = inset;
                valid = true;
                break;
            }
        }

        if (!valid)
        {
            return false;
        }

        // Scale roof rise proportionally if we had to shrink inset on narrow wings.
        float actualRoofH = roofH * (chosenInset / MathF.Max(initialInsetM, 0.1f));
        float overhang = System.Math.Clamp(eaveOverhangM, 0.0f, 0.45f);
        bool hasOverhang = overhang > 0.05f && ComputeAllRingsOffset(mesh, totalPts, -overhang, outerEavePts);
        float[] basePts = hasOverhang ? outerEavePts : mesh.Points;

        float ridgeY = topY + actualRoofH;
        float ridgeV = bodyTop + actualRoofH;

        // 1. Sloped roof skirt quads around every ring (outer + courtyard holes).
        int ringStart = 0;
        for (int r = 0; r < mesh.RingSizes.Length; r++)
        {
            int count = mesh.RingSizes[r];
            if (count < 3 || ringStart + count > totalPts)
            {
                ringStart += count;
                continue;
            }

            float along = 0.0f;
            for (int i = 0; i < count; i++)
            {
                int ia = ringStart + i;
                int ib = ringStart + ((i + 1) % count);

                float ax = (float)(originEast + basePts[ia * 2] - centreEast);
                float az = (float)-(originNorth + basePts[ia * 2 + 1] - centreNorth);
                float bx = (float)(originEast + basePts[ib * 2] - centreEast);
                float bz = (float)-(originNorth + basePts[ib * 2 + 1] - centreNorth);

                float qax = (float)(originEast + insetPts[ia * 2] - centreEast);
                float qaz = (float)-(originNorth + insetPts[ia * 2 + 1] - centreNorth);
                float qbx = (float)(originEast + insetPts[ib * 2] - centreEast);
                float qbz = (float)-(originNorth + insetPts[ib * 2 + 1] - centreNorth);

                float edgeLen = MathF.Sqrt((bx - ax) * (bx - ax) + (bz - az) * (bz - az));
                var vA = new RoofVertex(ax, topY, az, along, bodyTop + 0.06f, true);
                var vB = new RoofVertex(bx, topY, bz, along + edgeLen, bodyTop + 0.06f, true);
                var vQB = new RoofVertex(qbx, ridgeY, qbz, along + edgeLen, ridgeV, true);
                var vQA = new RoofVertex(qax, ridgeY, qaz, along, ridgeV, true);

                EmitTopFacingTri(outTriangles, vA, vB, vQB);
                EmitTopFacingTri(outTriangles, vA, vQB, vQA);

                // Under-eave soffit strip closing the overhang cleanly back to the wall top.
                if (hasOverhang)
                {
                    float wax = (float)(originEast + mesh.Points[ia * 2] - centreEast);
                    float waz = (float)-(originNorth + mesh.Points[ia * 2 + 1] - centreNorth);
                    float wbx = (float)(originEast + mesh.Points[ib * 2] - centreEast);
                    float wbz = (float)-(originNorth + mesh.Points[ib * 2 + 1] - centreNorth);
                    var wA = new RoofVertex(wax, topY, waz, along, bodyTop - 0.02f, false);
                    var wB = new RoofVertex(wbx, topY, wbz, along + edgeLen, bodyTop - 0.02f, false);
                    var eA = new RoofVertex(ax, topY, az, along, bodyTop - 0.02f, false);
                    var eB = new RoofVertex(bx, topY, bz, along + edgeLen, bodyTop - 0.02f, false);
                    EmitBottomFacingTri(outTriangles, wA, wB, eB);
                    EmitBottomFacingTri(outTriangles, wA, eB, eA);
                }

                along += edgeLen;
            }

            ringStart += count;
        }

        // 2. Interior ridge/plateau cap using the original constrained triangulation at insetPts.
        // Because ComputeAllRingsOffset verified every edge preserves orientation and non-inversion,
        // non-degenerate triangles stay valid; skip any collapsed triangle cleanly.
        for (int t = 0; t + 2 < mesh.Triangles.Length; t += 3)
        {
            int i0 = mesh.Triangles[t];
            int i1 = mesh.Triangles[t + 1];
            int i2 = mesh.Triangles[t + 2];
            if (i0 >= totalPts || i1 >= totalPts || i2 >= totalPts)
            {
                continue;
            }

            float x0 = (float)(originEast + insetPts[i0 * 2] - centreEast);
            float z0 = (float)-(originNorth + insetPts[i0 * 2 + 1] - centreNorth);
            float x1 = (float)(originEast + insetPts[i1 * 2] - centreEast);
            float z1 = (float)-(originNorth + insetPts[i1 * 2 + 1] - centreNorth);
            float x2 = (float)(originEast + insetPts[i2 * 2] - centreEast);
            float z2 = (float)-(originNorth + insetPts[i2 * 2 + 1] - centreNorth);

            float area2 = (x1 - x0) * (z2 - z0) - (z1 - z0) * (x2 - x0);
            if (MathF.Abs(area2) < 1e-3f)
            {
                continue;
            }

            EmitTopFacingTri(
                outTriangles,
                new RoofVertex(x0, ridgeY, z0, x0, ridgeV, true),
                new RoofVertex(x1, ridgeY, z1, x1, ridgeV, true),
                new RoofVertex(x2, ridgeY, z2, x2, ridgeV, true));
        }

        return true;
    }

    private static void BuildParapetedFlatRoof(
        StructureCell.Mesh mesh,
        double originEast,
        double originNorth,
        double centreEast,
        double centreNorth,
        float topY,
        float bodyTop,
        float parapetH,
        List<RoofVertex> outTriangles)
    {
        int totalPts = mesh.Points.Length / 2;
        float pH = System.Math.Clamp(parapetH, 0.30f, 1.0f);
        float pTopY = topY + pH;
        float deckY = topY + 0.08f;

        // Try inset parapet coping (0.38 m thick); if polygon has extreme micro-edges, keep clean flat cap.
        float[] innerPts = new float[totalPts * 2];
        bool hasParapet = ComputeAllRingsOffset(mesh, totalPts, 0.36f, innerPts);

        if (hasParapet)
        {
            int ringStart = 0;
            for (int r = 0; r < mesh.RingSizes.Length; r++)
            {
                int count = mesh.RingSizes[r];
                if (count < 3 || ringStart + count > totalPts)
                {
                    ringStart += count;
                    continue;
                }

                double signed2 = ComputeRingSignedArea2(mesh.Points, ringStart, count);
                bool flipOuter = StructureStreamingMath.ShouldFlipWallQuadToCw(signed2, isHole: r > 0);
                float along = 0.0f;

                for (int i = 0; i < count; i++)
                {
                    int ia = ringStart + i;
                    int ib = ringStart + ((i + 1) % count);

                    float ax = (float)(originEast + mesh.Points[ia * 2] - centreEast);
                    float az = (float)-(originNorth + mesh.Points[ia * 2 + 1] - centreNorth);
                    float bx = (float)(originEast + mesh.Points[ib * 2] - centreEast);
                    float bz = (float)-(originNorth + mesh.Points[ib * 2 + 1] - centreNorth);

                    float ix0 = (float)(originEast + innerPts[ia * 2] - centreEast);
                    float iz0 = (float)-(originNorth + innerPts[ia * 2 + 1] - centreNorth);
                    float ix1 = (float)(originEast + innerPts[ib * 2] - centreEast);
                    float iz1 = (float)-(originNorth + innerPts[ib * 2 + 1] - centreNorth);

                    float len = MathF.Sqrt((bx - ax) * (bx - ax) + (bz - az) * (bz - az));
                    // Outer parapet wall face (wall material).
                    EmitWallQuad(
                        outTriangles,
                        new RoofVertex(ax, topY, az, along, bodyTop - 0.10f, false),
                        new RoofVertex(bx, topY, bz, along + len, bodyTop - 0.10f, false),
                        new RoofVertex(bx, pTopY, bz, along + len, bodyTop - 0.02f, false),
                        new RoofVertex(ax, pTopY, az, along, bodyTop - 0.02f, false),
                        flipOuter);

                    // Top parapet coping rim (wall/stone material, catches sunlit rim!).
                    EmitTopFacingTri(
                        outTriangles,
                        new RoofVertex(ax, pTopY, az, along, bodyTop - 0.02f, false),
                        new RoofVertex(bx, pTopY, bz, along + len, bodyTop - 0.02f, false),
                        new RoofVertex(ix1, pTopY, iz1, along + len, bodyTop - 0.02f, false));
                    EmitTopFacingTri(
                        outTriangles,
                        new RoofVertex(ax, pTopY, az, along, bodyTop - 0.02f, false),
                        new RoofVertex(ix1, pTopY, iz1, along + len, bodyTop - 0.02f, false),
                        new RoofVertex(ix0, pTopY, iz0, along, bodyTop - 0.02f, false));

                    // Inner parapet drop wall down to recessed deck (opposite facing of outer wall).
                    EmitWallQuad(
                        outTriangles,
                        new RoofVertex(ix0, deckY, iz0, along, bodyTop - 0.10f, false),
                        new RoofVertex(ix1, deckY, iz1, along + len, bodyTop - 0.10f, false),
                        new RoofVertex(ix1, pTopY, iz1, along + len, bodyTop - 0.02f, false),
                        new RoofVertex(ix0, pTopY, iz0, along, bodyTop - 0.02f, false),
                        !flipOuter);

                    along += len;
                }

                ringStart += count;
            }
        }

        // Recessed flat roof deck cap (roof material).
        float[] deckPts = hasParapet ? innerPts : mesh.Points;
        float capY = hasParapet ? deckY : topY;
        for (int t = 0; t + 2 < mesh.Triangles.Length; t += 3)
        {
            int i0 = mesh.Triangles[t];
            int i1 = mesh.Triangles[t + 1];
            int i2 = mesh.Triangles[t + 2];
            if (i0 >= totalPts || i1 >= totalPts || i2 >= totalPts)
            {
                continue;
            }

            float x0 = (float)(originEast + deckPts[i0 * 2] - centreEast);
            float z0 = (float)-(originNorth + deckPts[i0 * 2 + 1] - centreNorth);
            float x1 = (float)(originEast + deckPts[i1 * 2] - centreEast);
            float z1 = (float)-(originNorth + deckPts[i1 * 2 + 1] - centreNorth);
            float x2 = (float)(originEast + deckPts[i2 * 2] - centreEast);
            float z2 = (float)-(originNorth + deckPts[i2 * 2 + 1] - centreNorth);

            EmitTopFacingTri(
                outTriangles,
                new RoofVertex(x0, capY, z0, x0, bodyTop + 0.08f, true),
                new RoofVertex(x1, capY, z1, x1, bodyTop + 0.08f, true),
                new RoofVertex(x2, capY, z2, x2, bodyTop + 0.08f, true));
        }
    }

    private static bool ComputeAllRingsOffset(
        StructureCell.Mesh mesh, int totalPts, float insetDist, float[] outPts)
    {
        int ringStart = 0;
        for (int r = 0; r < mesh.RingSizes.Length; r++)
        {
            int count = mesh.RingSizes[r];
            if (count < 3 || ringStart + count > totalPts)
            {
                ringStart += count;
                continue;
            }

            double signed2 = ComputeRingSignedArea2(mesh.Points, ringStart, count);
            if (System.Math.Abs(signed2) < 1e-3)
            {
                return false;
            }

            // Inward direction into solid building interior:
            // Outer ring (r==0): left of CCW edge, right of CW edge.
            // Inner hole (r>0): outward from hole into building = opposite of interior of hole!
            bool isCcw = signed2 > 0.0;
            float inwardSign = (r == 0 ? 1.0f : -1.0f) * (isCcw ? 1.0f : -1.0f);
            float signedOffset = insetDist * inwardSign;

            for (int i = 0; i < count; i++)
            {
                int prev = ringStart + ((i + count - 1) % count);
                int curr = ringStart + i;
                int next = ringStart + ((i + 1) % count);

                float px = mesh.Points[prev * 2], py = mesh.Points[prev * 2 + 1];
                float cx = mesh.Points[curr * 2], cy = mesh.Points[curr * 2 + 1];
                float nx = mesh.Points[next * 2], ny = mesh.Points[next * 2 + 1];

                float e1x = cx - px, e1y = cy - py;
                float e2x = nx - cx, e2y = ny - cy;
                float l1 = MathF.Sqrt(e1x * e1x + e1y * e1y);
                float l2 = MathF.Sqrt(e2x * e2x + e2y * e2y);
                if (l1 < 1e-4f || l2 < 1e-4f)
                {
                    outPts[curr * 2] = cx;
                    outPts[curr * 2 + 1] = cy;
                    continue;
                }

                e1x /= l1; e1y /= l1;
                e2x /= l2; e2y /= l2;

                // Left-hand normals of unit edges.
                float n1x = -e1y, n1y = e1x;
                float n2x = -e2y, n2y = e2x;

                float bx = n1x + n2x;
                float by = n1y + n2y;
                float bLen = MathF.Sqrt(bx * bx + by * by);
                if (bLen < 1e-3f)
                {
                    // 180-degree spike -> bail cleanly.
                    return false;
                }

                bx /= bLen;
                by /= bLen;
                float denom = bx * n1x + by * n1y;
                if (denom < 0.32f)
                {
                    // Very sharp acute reflex/convex corner -> clamp miter gently or reject on deep inset.
                    if (MathF.Abs(insetDist) > 0.6f && denom < 0.20f)
                    {
                        return false;
                    }
                    denom = 0.32f;
                }

                float scale = System.Math.Clamp(signedOffset / denom, -MathF.Abs(insetDist) * 2.2f, MathF.Abs(insetDist) * 2.2f);
                outPts[curr * 2] = cx + bx * scale;
                outPts[curr * 2 + 1] = cy + by * scale;
            }

            // Validate: no edge may reverse direction (edge inversion indicates self-crossing).
            for (int i = 0; i < count; i++)
            {
                int a = ringStart + i;
                int b = ringStart + ((i + 1) % count);
                float ox = mesh.Points[b * 2] - mesh.Points[a * 2];
                float oy = mesh.Points[b * 2 + 1] - mesh.Points[a * 2 + 1];
                float nx = outPts[b * 2] - outPts[a * 2];
                float ny = outPts[b * 2 + 1] - outPts[a * 2 + 1];
                float origLenSq = ox * ox + oy * oy;
                if (origLenSq > 0.25f && (ox * nx + oy * ny) <= origLenSq * 0.05f)
                {
                    return false;
                }
            }

            // Preserve signed area sign for positive inset on outer ring (must not invert inside-out).
            if (r == 0 && insetDist > 0.0f)
            {
                double newSigned2 = ComputeRingSignedArea2(outPts, ringStart, count);
                if (newSigned2 * signed2 <= 0.0 || System.Math.Abs(newSigned2) < System.Math.Abs(signed2) * 0.04)
                {
                    return false;
                }
            }

            ringStart += count;
        }

        return true;
    }

    private static double ComputeRingSignedArea2(float[] pts, int start, int count)
    {
        double area2 = 0.0;
        for (int i = 0; i < count; i++)
        {
            int a = (start + i) * 2;
            int b = (start + ((i + 1) % count)) * 2;
            area2 += (double)pts[a] * pts[b + 1] - (double)pts[b] * pts[a + 1];
        }
        return area2;
    }

    private static void EmitTopFacingTri(List<RoofVertex> dst, RoofVertex a, RoofVertex b, RoofVertex c)
    {
        if (StructureStreamingMath.ShouldFlipTopFacingToCw(a.X, a.Z, b.X, b.Z, c.X, c.Z))
        {
            (b, c) = (c, b);
        }
        dst.Add(a);
        dst.Add(b);
        dst.Add(c);
    }

    private static void EmitBottomFacingTri(List<RoofVertex> dst, RoofVertex a, RoofVertex b, RoofVertex c)
    {
        if (!StructureStreamingMath.ShouldFlipTopFacingToCw(a.X, a.Z, b.X, b.Z, c.X, c.Z))
        {
            (b, c) = (c, b);
        }
        dst.Add(a);
        dst.Add(b);
        dst.Add(c);
    }

    private static void EmitWallQuad(
        List<RoofVertex> dst, RoofVertex a0, RoofVertex b0, RoofVertex b1, RoofVertex a1, bool flipToCw)
    {
        if (flipToCw)
        {
            dst.Add(a0); dst.Add(b1); dst.Add(b0);
            dst.Add(a0); dst.Add(a1); dst.Add(b1);
        }
        else
        {
            dst.Add(a0); dst.Add(b0); dst.Add(b1);
            dst.Add(a0); dst.Add(b1); dst.Add(a1);
        }
    }
}
