using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Reusable per-thread scratch workspace for <see cref="ExtrudedRoofBuilder"/> so extruded
/// roof generation runs with zero steady-state heap allocations.
/// </summary>
public sealed class ExtrudedRoofWorkspace
{
    internal readonly struct BoundarySegment
    {
        public readonly float Ax;
        public readonly float Ay;
        public readonly float Bx;
        public readonly float By;
        public readonly float MinX;
        public readonly float MaxX;
        public readonly float MinY;
        public readonly float MaxY;

        public BoundarySegment(float ax, float ay, float bx, float by)
        {
            Ax = ax;
            Ay = ay;
            Bx = bx;
            By = by;
            MinX = ax < bx ? ax : bx;
            MaxX = ax > bx ? ax : bx;
            MinY = ay < by ? ay : by;
            MaxY = ay > by ? ay : by;
        }
    }

    internal readonly struct RidgePoint
    {
        public readonly float X;
        public readonly float Y;
        public readonly float Z;
        public readonly float RiseM;

        public RidgePoint(float x, float y, float z, float riseM)
        {
            X = x;
            Y = y;
            Z = z;
            RiseM = riseM;
        }
    }

    internal readonly List<BoundarySegment> BoundarySegs = new(256);
    internal readonly HashSet<ulong> BoundaryEdges = new(256);
    internal readonly Dictionary<ulong, RidgePoint> EdgeMids = new(512);
    internal float[] OffsetScratch = new float[256];

    internal float[] EnsureOffsetCapacity(int floatCount)
    {
        if (OffsetScratch.Length < floatCount)
        {
            OffsetScratch = new float[System.Math.Max(floatCount, System.Math.Max(64, OffsetScratch.Length * 2))];
        }
        return OffsetScratch;
    }
}

/// <summary>
/// Engine-free roof geometry builder for non-rectangular extruded OSM polygons
/// (<see cref="StructureCell.Mesh"/>, ADR-0043 / Spec 0078).
/// Builds watertight medial-subdivision pitched roofs over historic L/U/H/O courtyard blocks
/// (zero self-intersection / edge-flip fallbacks) and raised perimeter parapets over recessed
/// decks for flat/industrial polygons.
/// </summary>
public static class ExtrudedRoofBuilder
{
    [ThreadStatic]
    private static ExtrudedRoofWorkspace? t_defaultWorkspace;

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
    private const byte ArchIndustrial = 15;

    public static bool ShouldUsePitchedRoof(in StructureCell.Mesh mesh, in BuildingKitProfile kit)
    {
        // Multi-ring courtyard complexes (RingSizes.Length >= 2) classified as industrial in OSM
        // are historic European palaces, ministries, universities, and monasteries with pitched
        // courtyard roofs rather than flat single-span factory slabs.
        bool historicCourtyard = mesh.RingSizes.Length >= 2 && mesh.Archetype == ArchIndustrial;
        bool pitchedArch = historicCourtyard
            || mesh.Archetype is ArchHouse or ArchTownhouse or ArchApartment
                or ArchFarmhouse or ArchBarn or ArchChurch or ArchChapel or ArchCathedral
                or ArchAbbey or ArchChateau or ArchManor;
        if (!pitchedArch)
        {
            return false;
        }

        // Offline build_structures.py tagged extruded apartment courtyards as Roof.Flat across
        // all regions; regional kit.ExtrudedPitchedChance governs pitched vs flat (keeping North
        // Africa flat at 0.08 while restoring European pitched courtyard blocks at 0.82-0.94).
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
        List<RoofVertex> outTriangles) =>
        BuildRoof(mesh, originEast, originNorth, centreEast, centreNorth, topY, bodyTop, in kit,
            outTriangles, t_defaultWorkspace ??= new ExtrudedRoofWorkspace());

    public static BuildResult BuildRoof(
        StructureCell.Mesh mesh,
        double originEast,
        double originNorth,
        double centreEast,
        double centreNorth,
        float topY,
        float bodyTop,
        in BuildingKitProfile kit,
        List<RoofVertex> outTriangles,
        ExtrudedRoofWorkspace workspace)
    {
        int startCount = outTriangles.Count;
        int totalPts = mesh.Points.Length / 2;
        if (totalPts < 3 || mesh.Triangles.Length < 3 || mesh.RingSizes.Length == 0)
        {
            return default;
        }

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
            float maxRidge = BuildMedialPitchedRoof(
                mesh, totalPts, originEast, originNorth, centreEast, centreNorth,
                topY, bodyTop, in kit, workspace, outTriangles);
            if (outTriangles.Count > startCount && maxRidge > 0.2f)
            {
                return new BuildResult(true, maxRidge, (outTriangles.Count - startCount) / 3);
            }

            if (outTriangles.Count > startCount)
            {
                outTriangles.RemoveRange(startCount, outTriangles.Count - startCount);
            }
        }

        BuildParapetedFlatRoof(
            mesh, originEast, originNorth, centreEast, centreNorth,
            topY, bodyTop, kit.ParapetHeightM, workspace, outTriangles);
        return new BuildResult(false, kit.ParapetHeightM, (outTriangles.Count - startCount) / 3);
    }

    /// <summary>
    /// Watertight medial-subdivision pitched roof directly over <c>mesh.Triangles</c>.
    /// Boundary vertices stay at <paramref name="topY"/> (zero wall-seam cracks); every shared
    /// interior triangulation diagonal is split at its midpoint lifted proportionally to its
    /// exact distance to the nearest boundary wall edge, producing crisp peaked ridges along
    /// every wing of arbitrary L/U/H/O courtyard blocks with zero self-intersection failures.
    /// </summary>
    private static float BuildMedialPitchedRoof(
        StructureCell.Mesh mesh,
        int totalPts,
        double originEast,
        double originNorth,
        double centreEast,
        double centreNorth,
        float topY,
        float bodyTop,
        in BuildingKitProfile kit,
        ExtrudedRoofWorkspace ws,
        List<RoofVertex> outTriangles)
    {
        ws.BoundarySegs.Clear();
        ws.BoundaryEdges.Clear();
        ws.EdgeMids.Clear();

        int ringStart = 0;
        for (int r = 0; r < mesh.RingSizes.Length; r++)
        {
            int count = mesh.RingSizes[r];
            if (count < 3 || ringStart + count > totalPts)
            {
                ringStart += count;
                continue;
            }

            for (int i = 0; i < count; i++)
            {
                int ia = ringStart + i;
                int ib = ringStart + ((i + 1) % count);
                ws.BoundaryEdges.Add(EdgeKey(ia, ib));
                ws.BoundarySegs.Add(new ExtrudedRoofWorkspace.BoundarySegment(
                    mesh.Points[ia * 2], mesh.Points[ia * 2 + 1],
                    mesh.Points[ib * 2], mesh.Points[ib * 2 + 1]));
            }

            ringStart += count;
        }

        if (ws.BoundarySegs.Count < 3)
        {
            return 0.0f;
        }

        bool isMansard = mesh.Roof == StructureCell.Roof.Mansard
            || string.Equals(kit.DefaultPitchedRoof, "mansard", StringComparison.OrdinalIgnoreCase);
        float pitchDeg = kit.DefaultPitchDeg > 5.0f ? kit.DefaultPitchDeg : 38.0f;
        float pitchTan = isMansard
            ? 0.78f
            : MathF.Tan(System.Math.Clamp(pitchDeg, 18.0f, 52.0f) * (MathF.PI / 180.0f));
        float maxHalfSpan = isMansard ? 4.0f : (pitchDeg <= 28.0f ? 6.8f : 5.6f);
        float maxRoofH = isMansard ? 3.35f : (pitchDeg <= 28.0f ? 3.25f : 4.65f);
        float maxEmittedRise = 0.0f;

        ExtrudedRoofWorkspace.RidgePoint BoundaryPoint(int idx) => new(
            (float)(originEast + mesh.Points[idx * 2] - centreEast),
            topY,
            (float)-(originNorth + mesh.Points[idx * 2 + 1] - centreNorth),
            0.0f);

        ExtrudedRoofWorkspace.RidgePoint EvalInteriorPoint(float localE, float localN)
        {
            float d = DistanceToBoundary(ws.BoundarySegs, localE, localN);
            float rise = System.Math.Clamp(MathF.Min(d, maxHalfSpan) * pitchTan, 0.28f, maxRoofH);
            if (rise > maxEmittedRise)
            {
                maxEmittedRise = rise;
            }

            return new ExtrudedRoofWorkspace.RidgePoint(
                (float)(originEast + localE - centreEast),
                topY + rise,
                (float)-(originNorth + localN - centreNorth),
                rise);
        }

        ExtrudedRoofWorkspace.RidgePoint GetEdgeMid(int u, int v)
        {
            ulong key = EdgeKey(u, v);
            if (ws.EdgeMids.TryGetValue(key, out ExtrudedRoofWorkspace.RidgePoint cached))
            {
                return cached;
            }

            float mx = 0.5f * (mesh.Points[u * 2] + mesh.Points[v * 2]);
            float my = 0.5f * (mesh.Points[u * 2 + 1] + mesh.Points[v * 2 + 1]);
            ExtrudedRoofWorkspace.RidgePoint pt = EvalInteriorPoint(mx, my);
            ws.EdgeMids.Add(key, pt);
            return pt;
        }

        for (int t = 0; t + 2 < mesh.Triangles.Length; t += 3)
        {
            int i0 = mesh.Triangles[t];
            int i1 = mesh.Triangles[t + 1];
            int i2 = mesh.Triangles[t + 2];
            if (i0 >= totalPts || i1 >= totalPts || i2 >= totalPts)
            {
                continue;
            }

            bool e0 = !ws.BoundaryEdges.Contains(EdgeKey(i0, i1));
            bool e1 = !ws.BoundaryEdges.Contains(EdgeKey(i1, i2));
            bool e2 = !ws.BoundaryEdges.Contains(EdgeKey(i2, i0));
            int interiorCount = (e0 ? 1 : 0) + (e1 ? 1 : 0) + (e2 ? 1 : 0);

            if (interiorCount == 0)
            {
                // Standalone triangle: pitch all 3 sides up to centroid apex.
                var p0 = BoundaryPoint(i0);
                var p1 = BoundaryPoint(i1);
                var p2 = BoundaryPoint(i2);
                float cx = (mesh.Points[i0 * 2] + mesh.Points[i1 * 2] + mesh.Points[i2 * 2]) * (1.0f / 3.0f);
                float cy = (mesh.Points[i0 * 2 + 1] + mesh.Points[i1 * 2 + 1] + mesh.Points[i2 * 2 + 1]) * (1.0f / 3.0f);
                var pc = EvalInteriorPoint(cx, cy);
                EmitSlopedRoofTri(outTriangles, p0, p1, pc, bodyTop);
                EmitSlopedRoofTri(outTriangles, p1, p2, pc, bodyTop);
                EmitSlopedRoofTri(outTriangles, p2, p0, pc, bodyTop);
            }
            else if (interiorCount == 1)
            {
                // Corner hip ear: rotate so (a, b) is the single interior edge and c is the corner.
                int a, b, c;
                if (e0) { a = i0; b = i1; c = i2; }
                else if (e1) { a = i1; b = i2; c = i0; }
                else { a = i2; b = i0; c = i1; }

                var pa = BoundaryPoint(a);
                var pb = BoundaryPoint(b);
                var pc = BoundaryPoint(c);
                var mab = GetEdgeMid(a, b);
                EmitSlopedRoofTri(outTriangles, pc, pa, mab, bodyTop);
                EmitSlopedRoofTri(outTriangles, pc, mab, pb, bodyTop);
            }
            else if (interiorCount == 2)
            {
                // Wing strip triangle: rotate so (a, b) is the boundary eave edge and (b, c), (c, a) are interior.
                int a, b, c;
                if (!e0) { a = i0; b = i1; c = i2; }
                else if (!e1) { a = i1; b = i2; c = i0; }
                else { a = i2; b = i0; c = i1; }

                var pa = BoundaryPoint(a);
                var pb = BoundaryPoint(b);
                var pc = BoundaryPoint(c);
                var mbc = GetEdgeMid(b, c);
                var mca = GetEdgeMid(c, a);
                EmitSlopedRoofTri(outTriangles, pa, pb, mbc, bodyTop);
                EmitSlopedRoofTri(outTriangles, pa, mbc, mca, bodyTop);
                EmitSlopedRoofTri(outTriangles, pc, mca, mbc, bodyTop);
            }
            else
            {
                // 3-way wing junction: split all 3 interior edges and crown around centroid.
                var p0 = BoundaryPoint(i0);
                var p1 = BoundaryPoint(i1);
                var p2 = BoundaryPoint(i2);
                var m01 = GetEdgeMid(i0, i1);
                var m12 = GetEdgeMid(i1, i2);
                var m20 = GetEdgeMid(i2, i0);
                float cx = (mesh.Points[i0 * 2] + mesh.Points[i1 * 2] + mesh.Points[i2 * 2]) * (1.0f / 3.0f);
                float cy = (mesh.Points[i0 * 2 + 1] + mesh.Points[i1 * 2 + 1] + mesh.Points[i2 * 2 + 1]) * (1.0f / 3.0f);
                var pg = EvalInteriorPoint(cx, cy);
                EmitSlopedRoofTri(outTriangles, p0, m01, m20, bodyTop);
                EmitSlopedRoofTri(outTriangles, p1, m12, m01, bodyTop);
                EmitSlopedRoofTri(outTriangles, p2, m20, m12, bodyTop);
                EmitSlopedRoofTri(outTriangles, m01, m12, pg, bodyTop);
                EmitSlopedRoofTri(outTriangles, m12, m20, pg, bodyTop);
                EmitSlopedRoofTri(outTriangles, m20, m01, pg, bodyTop);
            }
        }

        return maxEmittedRise;
    }

    private static void EmitSlopedRoofTri(
        List<RoofVertex> dst,
        in ExtrudedRoofWorkspace.RidgePoint a,
        in ExtrudedRoofWorkspace.RidgePoint b,
        in ExtrudedRoofWorkspace.RidgePoint c,
        float bodyTop)
    {
        float area2 = (b.X - a.X) * (c.Z - a.Z) - (b.Z - a.Z) * (c.X - a.X);
        if (MathF.Abs(area2) < 1e-4f)
        {
            return;
        }

        // Compute horizontal eave tangent perpendicular to the triangle's steepest descent so
        // roof tile/slate courses run parallel to every eave regardless of building rotation.
        float ux = b.X - a.X, uy = b.Y - a.Y, uz = b.Z - a.Z;
        float vx = c.X - a.X, vy = c.Y - a.Y, vz = c.Z - a.Z;
        float nx = uy * vz - uz * vy;
        float ny = uz * vx - ux * vz;
        float nz = ux * vy - uy * vx;
        if (ny < 0.0f)
        {
            nx = -nx;
            nz = -nz;
        }

        float hLen = MathF.Sqrt(nx * nx + nz * nz);
        float tx, tz;
        if (hLen > 1e-4f)
        {
            tx = -nz / hLen;
            tz = nx / hLen;
        }
        else
        {
            tx = 1.0f;
            tz = 0.0f;
        }

        var va = new RoofVertex(a.X, a.Y, a.Z, a.X * tx + a.Z * tz, bodyTop + MathF.Max(a.RiseM, 0.06f), true);
        var vb = new RoofVertex(b.X, b.Y, b.Z, b.X * tx + b.Z * tz, bodyTop + MathF.Max(b.RiseM, 0.06f), true);
        var vc = new RoofVertex(c.X, c.Y, c.Z, c.X * tx + c.Z * tz, bodyTop + MathF.Max(c.RiseM, 0.06f), true);
        EmitTopFacingTri(dst, va, vb, vc);
    }

    private static float DistanceToBoundary(List<ExtrudedRoofWorkspace.BoundarySegment> segs, float px, float py)
    {
        float bestSq = float.MaxValue;
        float bestDist = float.MaxValue;
        int n = segs.Count;
        bool useBoxFilter = n > 24;

        for (int i = 0; i < n; i++)
        {
            ExtrudedRoofWorkspace.BoundarySegment s = segs[i];
            if (useBoxFilter)
            {
                if (px < s.MinX - bestDist || px > s.MaxX + bestDist
                    || py < s.MinY - bestDist || py > s.MaxY + bestDist)
                {
                    continue;
                }
            }

            float dx = s.Bx - s.Ax;
            float dy = s.By - s.Ay;
            float lenSq = dx * dx + dy * dy;
            float t = lenSq > 1e-8f ? System.Math.Clamp(((px - s.Ax) * dx + (py - s.Ay) * dy) / lenSq, 0.0f, 1.0f) : 0.0f;
            float qx = s.Ax + t * dx - px;
            float qy = s.Ay + t * dy - py;
            float dSq = qx * qx + qy * qy;
            if (dSq < bestSq)
            {
                bestSq = dSq;
                if (useBoxFilter)
                {
                    bestDist = MathF.Sqrt(dSq);
                }
            }
        }

        return bestSq < float.MaxValue ? MathF.Sqrt(bestSq) : 0.0f;
    }

    private static ulong EdgeKey(int a, int b)
    {
        int lo = a < b ? a : b;
        int hi = a < b ? b : a;
        return ((ulong)(uint)lo << 32) | (uint)hi;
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
        ExtrudedRoofWorkspace ws,
        List<RoofVertex> outTriangles)
    {
        int totalPts = mesh.Points.Length / 2;
        float pH = System.Math.Clamp(parapetH, 0.30f, 1.0f);
        float pTopY = topY + pH;
        float deckY = topY + 0.08f;

        // Try inset parapet coping (0.36 m thick) using pooled workspace; keep clean flat cap on micro-edges.
        float[] innerPts = ws.EnsureOffsetCapacity(totalPts * 2);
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

                float n1x = -e1y, n1y = e1x;
                float n2x = -e2y, n2y = e2x;

                float bx = n1x + n2x;
                float by = n1y + n2y;
                float bLen = MathF.Sqrt(bx * bx + by * by);
                if (bLen < 1e-3f)
                {
                    return false;
                }

                bx /= bLen;
                by /= bLen;
                float denom = bx * n1x + by * n1y;
                if (denom < 0.32f)
                {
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
