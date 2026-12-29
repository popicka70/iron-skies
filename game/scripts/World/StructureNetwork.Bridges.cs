using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Sample = IronSkies.FlightModel.World.DrapedSample;

namespace IronSkies.Game.World;

public static partial class StructureNetwork
{
    /// <summary>World-space geometry of one destructible span on a generic 2 km cell bridge.</summary>
    public readonly struct CellBridgeSpanGeometry
    {
        public double StartEastM { get; init; }
        public double StartNorthM { get; init; }
        public double EndEastM { get; init; }
        public double EndNorthM { get; init; }
        public double DeckYM { get; init; }
        public double SurfaceYM { get; init; }
        public bool OverWater { get; init; }
        public float WidthM { get; init; }
        public float ThicknessM { get; init; }
        public bool IsMasonry { get; init; }
    }

    private readonly struct CachedCellBridge
    {
        public readonly ulong BridgeId;
        public readonly StructureCell.Line Line;
        public readonly Frame Frame;
        public readonly Color RoadColour;
        public readonly float RoadSurfaceCode;

        public CachedCellBridge(ulong bridgeId, StructureCell.Line line, Frame frame,
            Color roadColour, float roadSurfaceCode)
        {
            BridgeId = bridgeId;
            Line = line;
            Frame = frame;
            RoadColour = roadColour;
            RoadSurfaceCode = roadSurfaceCode;
        }
    }

    private static readonly object s_cellBridgeCacheLock = new();
    private static readonly Dictionary<long, List<CachedCellBridge>> s_cellBridgeCache = new();
    private static readonly List<long> s_cellBridgePruneScratch = new();

    private static void CacheCellBridgeLine(int cellX, int cellY, ulong bridgeId, StructureCell.Line line,
        in Frame frame, Color roadColour, float roadSurfaceCode)
    {
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        lock (s_cellBridgeCacheLock)
        {
            if (!s_cellBridgeCache.TryGetValue(cellKey, out List<CachedCellBridge>? list))
            {
                list = new List<CachedCellBridge>(4);
                s_cellBridgeCache[cellKey] = list;
            }

            for (int i = 0; i < list.Count; i++)
            {
                if (list[i].BridgeId == bridgeId)
                {
                    list[i] = new CachedCellBridge(bridgeId, line, frame, roadColour, roadSurfaceCode);
                    return;
                }
            }

            list.Add(new CachedCellBridge(bridgeId, line, frame, roadColour, roadSurfaceCode));
        }
    }

    /// <summary>
    /// Rebuilds ONLY the bridges inside one 2 km cell into a dedicated <see cref="NetMesh"/> in
    /// <c>&lt; 0.5 ms</c> without evicting or re-streaming the surrounding cell buildings/roads
    /// (Spec 0088 Phase 3 Step 15).
    /// </summary>
    public static int BuildCellBridges(
        NetMesh bridges,
        int cellX,
        int cellY,
        ITerrainSource map,
        ISegmentedDamageReader? segmentedDamage)
    {
        CachedCellBridge[]? snapshot = null;
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        lock (s_cellBridgeCacheLock)
        {
            if (s_cellBridgeCache.TryGetValue(cellKey, out List<CachedCellBridge>? list) && list.Count > 0)
            {
                snapshot = list.ToArray();
            }
        }

        if (snapshot is null)
        {
            return 0;
        }

        int totalSamples = 0;
        for (int i = 0; i < snapshot.Length; i++)
        {
            totalSamples += AddBridge(
                bridges, snapshot[i].Line, in snapshot[i].Frame, map, cellX, cellY, segmentedDamage,
                cacheLine: false,
                roadColourOverride: snapshot[i].RoadColour,
                roadSurfaceCode: snapshot[i].RoadSurfaceCode);
        }

        return totalSamples;
    }

    /// <summary>
    /// Extracts world-space span endpoints, deck height, and ground/water surface for a cached
    /// cell bridge so <see cref="TargetDestructionAnimator"/> can spawn hinged half-span collapse proxies.
    /// </summary>
    public static int CollectCellBridgeSpans(
        int cellX,
        int cellY,
        ulong bridgeId,
        ITerrainSource map,
        Span<CellBridgeSpanGeometry> dest)
    {
        if (dest.Length == 0)
        {
            return 0;
        }

        CachedCellBridge found = default;
        bool hasFound = false;
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        lock (s_cellBridgeCacheLock)
        {
            if (s_cellBridgeCache.TryGetValue(cellKey, out List<CachedCellBridge>? list))
            {
                for (int i = 0; i < list.Count; i++)
                {
                    if (list[i].BridgeId == bridgeId)
                    {
                        found = list[i];
                        hasFound = true;
                        break;
                    }
                }
            }
        }

        if (!hasFound || found.Line is null)
        {
            return 0;
        }

        StructureCell.Line line = found.Line;
        List<Sample> s = Densify(line, found.Frame, DeckStep);
        if (s.Count < 2)
        {
            return 0;
        }

        double length = s[^1].Along;
        if (length < 0.5)
        {
            return 0;
        }

        double lift = Lift(line.Kind);
        double thickness = BridgeGeometry.RendererThicknessMeters(line.Bridge);
        double[] ground = t_bridgeGround ??= new double[Math.Max(s.Count, 128)];
        if (ground.Length < s.Count)
        {
            ground = t_bridgeGround = new double[Math.Max(s.Count, ground.Length * 2)];
        }

        IWaterSurfaceProvider? water = map as IWaterSurfaceProvider;
        BridgeGeometry.ComputeDeckProfile(s, lift, thickness, map, water, ground.AsSpan(0, s.Count));
        RaiseEndsToApproach(s, line, map, lift, length);

        int sectionCount = BridgeGeometry.ComputeBridgeSectionCount(length, line.Bridge);
        int written = Math.Min(sectionCount, dest.Length);
        bool masonry = line.Bridge is StructureCell.Bridge.StoneArch or StructureCell.Bridge.Viaduct;
        float totalWidth = (float)(line.Width + (line.IsRail ? 1.6 : 1.4));

        for (int sec = 0; sec < written; sec++)
        {
            double a0 = length * sec / sectionCount;
            double a1 = length * (sec + 1) / sectionCount;
            Sample p0 = At(s, a0);
            Sample pMid = At(s, (a0 + a1) * 0.5);
            Sample p1 = At(s, a1);

            double surfY = map.HeightAt(pMid.East, pMid.North);
            bool overWater = false;
            if (water is not null && water.TryGetWaterSurface(pMid.East, pMid.North, out double wz)
                && double.IsFinite(wz) && wz >= surfY - 0.5)
            {
                surfY = wz;
                overWater = true;
            }

            dest[sec] = new CellBridgeSpanGeometry
            {
                StartEastM = p0.East,
                StartNorthM = p0.North,
                EndEastM = p1.East,
                EndNorthM = p1.North,
                DeckYM = pMid.Y,
                SurfaceYM = surfY,
                OverWater = overWater,
                WidthM = totalWidth,
                ThicknessM = (float)thickness,
                IsMasonry = masonry,
            };
        }

        return written;
    }

    /// <summary>Prunes unloaded 2 km cells from the cell-bridge cache.</summary>
    public static void PruneCellBridgeCache(Func<int, int, bool> isCellResident)
    {
        lock (s_cellBridgeCacheLock)
        {
            if (s_cellBridgeCache.Count == 0)
            {
                return;
            }

            s_cellBridgePruneScratch.Clear();
            foreach (long packedKey in s_cellBridgeCache.Keys)
            {
                StructureIdentity.UnpackCellKey(packedKey, out int cx, out int cy);
                if (!isCellResident(cx, cy))
                {
                    s_cellBridgePruneScratch.Add(packedKey);
                }
            }

            for (int i = 0; i < s_cellBridgePruneScratch.Count; i++)
            {
                s_cellBridgeCache.Remove(s_cellBridgePruneScratch[i]);
            }
        }
    }

    private static Color BridgeScorchTint(Color c) =>
        new(c.R * 0.42f, c.G * 0.39f, c.B * 0.36f, c.A);

    /// <summary>
    /// Vertices <see cref="AddBridge"/> can write for an undamaged bridge. A flat reserve per bridge
    /// is no substitute: a city block has over a thousand, and most are a few metres long.
    /// </summary>
    internal static int BridgeVertexCapacity(StructureCell.Bridge type, int samples, double length)
    {
        const int prism = 36, quad = 6;
        const int deckPerSegment = 5 * quad + 2 * prism; // road, walkway, two sides, underside, two parapets
        int spans = BridgeGeometry.ComputeVisualSpanCount(length, type);
        int perSpan = 0, perBridge = 0;
        switch (type)
        {
            case StructureCell.Bridge.StoneArch or StructureCell.Bridge.Viaduct:
                perSpan = 10 * 3 * quad;
                break;
            case StructureCell.Bridge.Truss:
                // Per side: 4 chords, panels - 1 posts, panels - 2 diagonals. Above: panels - 1 braces.
                int panels = Math.Max(3, (int)Math.Round((length / spans - 2.0) / 7.0) + 1);
                perSpan = (2 * (4 + panels - 1 + panels - 2) + panels - 1) * prism;
                break;
            case StructureCell.Bridge.Bascule:
                perBridge = 14 * prism;
                break;
        }

        return (samples - 1) * deckPerSegment + (spans + 1) * prism + spans * perSpan + perBridge;
    }

    private static int AddBridge(NetMesh mesh, StructureCell.Line line, in Frame frame,
        ITerrainSource map, int cellX = 0, int cellY = 0, ISegmentedDamageReader? segmentedDamage = null,
        bool cacheLine = true, Color? roadColourOverride = null, float roadSurfaceCode = 0.0f)
    {
        List<Sample> s = Densify(line, frame, DeckStep);
        if (s.Count < 2)
        {
            return 0;
        }

        double length = s[^1].Along;
        double lift = Lift(line.Kind);
        StructureCell.Bridge type = line.Bridge;
        double thickness = BridgeGeometry.RendererThicknessMeters(type);
        double[] ground = t_bridgeGround ??= new double[Math.Max(s.Count, 128)];
        if (ground.Length < s.Count)
        {
            ground = t_bridgeGround = new double[Math.Max(s.Count, ground.Length * 2)];
        }

        BridgeGeometry.ComputeDeckProfile(
            s, lift, thickness, map, map as IWaterSurfaceProvider, ground.AsSpan(0, s.Count));
        RaiseEndsToApproach(s, line, map, lift, length);

        Color roadColour = roadColourOverride ?? KindColour(line.Kind);
        int sectionCount = BridgeGeometry.ComputeBridgeSectionCount(length, type);
        bool hasSeg = false;
        SegmentedStructureSnapshot seg = default;
        if (length >= 0.1)
        {
            ulong bridgeId = BridgeGeometry.ComputeCellBridgeId(cellX, cellY, line);
            if (cacheLine && Math.Abs(frame.CentreEast - frame.OriginEast) < 2500.0)
            {
                CacheCellBridgeLine(cellX, cellY, bridgeId, line, in frame, roadColour, roadSurfaceCode);
            }

            if (segmentedDamage is not null)
            {
                hasSeg = segmentedDamage.TryGetSegmentedState(bridgeId, out seg)
                    && (seg.StageBits != 0 || seg.PierCollapsedMask != 0);
            }
        }

        // Compute per-sample section sag cleanly for Damaged spans.
        if (hasSeg && length > 1e-3)
        {
            for (int i = 0; i < s.Count; i++)
            {
                double frac = s[i].Along / length;
                int secIdx = BridgeGeometry.SectionIndexForFraction(frac, sectionCount);
                if (seg.StageAt(secIdx) == SectionStage.Damaged)
                {
                    double local = (frac * sectionCount) - secIdx;
                    double sag = 0.95 * Math.Sin(Math.PI * Math.Clamp(local, 0.0, 1.0));
                    s[i] = s[i] with { Y = s[i].Y - sag };
                }
            }
        }

        bool masonry = type is StructureCell.Bridge.StoneArch or StructureCell.Bridge.Viaduct;
        double half = line.Width * 0.5 + (line.IsRail ? 0.8 : 0.7);
        Color walkColour = masonry ? MasonryColour : PierColour;
        Color sideColour = masonry ? MasonryColour : SteelColour;

        if (!hasSeg)
        {
            AddStrip(mesh, s, frame, line.Width * 0.5, roadColour, roadSurfaceCode);
            List<Sample> walkway = t_bridgeWalkway ??= new List<Sample>(s.Count);
            walkway.Clear();
            if (walkway.Capacity < s.Count) walkway.Capacity = s.Count;
            for (int i = 0; i < s.Count; i++)
            {
                Sample w = s[i];
                walkway.Add(w with { Y = w.Y - 0.02 });
            }

            AddStrip(mesh, walkway, frame, half, walkColour);
            AddSides(mesh, s, frame, half, thickness, sideColour);
            AddParapets(mesh, s, frame, half, masonry);
        }
        else
        {
            AddSegmentedDeckAndEdges(mesh, s, frame, length, line.Width * 0.5, half,
                thickness, roadColour, walkColour, sideColour, masonry, sectionCount, in seg, roadSurfaceCode);
        }

        int spans = BridgeGeometry.ComputeVisualSpanCount(length, type);
        double pierAlong = type switch
        {
            StructureCell.Bridge.Viaduct => 3.0,
            StructureCell.Bridge.StoneArch => 2.4,
            _ => 2.2,
        };

        for (int j = 0; j <= spans; j++)
        {
            double at = length >= 3.0
                ? Math.Clamp(length * j / spans, 1.5, length - 1.5)
                : length * 0.5;
            Sample p = At(s, at);
            double groundY = map.HeightAt(p.East, p.North);
            double top = p.Y - thickness;
            if (top - groundY < 0.4)
            {
                continue;
            }

            int pierIdx = spans == sectionCount
                ? j
                : (int)DeterministicMath.Floor((double)j * sectionCount / Math.Max(spans, 1) + 0.5);
            pierIdx = Math.Clamp(pierIdx, 0, sectionCount);
            if (hasSeg && seg.IsPierCollapsed(pierIdx))
            {
                double stumpTop = Math.Min(top, groundY + 1.1);
                AddPier(mesh, s, at, frame, p, groundY - 2.0, stumpTop,
                    j == 0 || j == spans ? 3.0 : pierAlong, half + 0.4, scorched: true);
                continue;
            }

            AddPier(mesh, s, at, frame, p, groundY - 2.0, top,
                j == 0 || j == spans ? 3.0 : pierAlong, half + 0.4, scorched: false);
        }

        if (masonry)
        {
            AddArches(mesh, s, frame, map, spans, half, thickness, pierAlong,
                type == StructureCell.Bridge.Viaduct, hasSeg, sectionCount, in seg);
        }
        else if (type == StructureCell.Bridge.Truss)
        {
            AddTrusses(mesh, s, frame, spans, half - 0.2, hasSeg, sectionCount, in seg);
        }
        else if (type == StructureCell.Bridge.Bascule)
        {
            if (!hasSeg || seg.StageAt(0) != SectionStage.Collapsed)
            {
                AddBasculeFrame(mesh, s, frame, half - 0.2,
                    hasSeg && seg.StageAt(0) == SectionStage.Damaged);
            }
        }

        return s.Count + spans + 3;
    }

    /// <summary>Keeps the deck ends from dipping under the road or track that leads onto them.</summary>
    private static void RaiseEndsToApproach(
        List<Sample> s, StructureCell.Line line, ITerrainSource map, double lift, double length)
    {
        if (length <= 1e-3)
        {
            return;
        }

        double Approach(Sample p) => lift + (line.IsRail
            ? new RailBed().HeightAt(map, p.East, p.North)
            : RoadBed.HeightAt(map, p.East, p.North));
        double start = Math.Max(Approach(s[0]) - s[0].Y, 0.0);
        double end = Math.Max(Approach(s[^1]) - s[^1].Y, 0.0);
        for (int i = 0; i < s.Count; i++)
        {
            double t = s[i].Along / length;
            s[i] = s[i] with { Y = s[i].Y + start * (1.0 - t) + end * t };
        }
    }

    private static void AddSegmentedDeckAndEdges(
        NetMesh mesh,
        List<Sample> s,
        in Frame frame,
        double length,
        double roadHalf,
        double totalHalf,
        double thickness,
        Color roadColour,
        Color walkColour,
        Color sideColour,
        bool masonry,
        int sectionCount,
        in SegmentedStructureSnapshot seg,
        float roadSurfaceCode = 0.0f)
    {
        double pHeight = masonry ? 1.0 : 1.1;
        double pThick = masonry ? 0.45 : 0.12;
        Color parapetBase = masonry ? MasonryColour : SteelColour;

        for (int i = 0; i < s.Count - 1; i++)
        {
            double midAlong = (s[i].Along + s[i + 1].Along) * 0.5;
            int sec = BridgeGeometry.SectionIndexForFraction(midAlong / Math.Max(length, 0.1), sectionCount);
            SectionStage stage = seg.StageAt(sec);

            if (stage == SectionStage.Collapsed)
            {
                // Draw broken jagged stubs jutting inward from adjacent standing sections.
                bool prevStanding = i > 0 && seg.StageAt(
                    BridgeGeometry.SectionIndexForFraction(((s[i - 1].Along + s[i].Along) * 0.5) / Math.Max(length, 0.1), sectionCount)) != SectionStage.Collapsed;
                if (prevStanding)
                {
                    EmitBrokenSegmentStub(mesh, s, i, frame, totalHalf, thickness,
                        BridgeScorchTint(sideColour), forward: true);
                }

                bool nextStanding = i + 1 < s.Count - 1 && seg.StageAt(
                    BridgeGeometry.SectionIndexForFraction(((s[i + 1].Along + s[i + 2].Along) * 0.5) / Math.Max(length, 0.1), sectionCount)) != SectionStage.Collapsed;
                if (nextStanding)
                {
                    EmitBrokenSegmentStub(mesh, s, i + 1, frame, totalHalf, thickness,
                        BridgeScorchTint(sideColour), forward: false);
                }

                continue;
            }

            bool scorched = stage == SectionStage.Damaged;
            Color rc = scorched ? BridgeScorchTint(roadColour) : roadColour;
            Color wc = scorched ? BridgeScorchTint(walkColour) : walkColour;
            Color sc = scorched ? BridgeScorchTint(sideColour) : sideColour;
            Color pc = scorched ? BridgeScorchTint(parapetBase) : parapetBase;

            (double nx0, double ny0) = Normal(s, i);
            (double nx1, double ny1) = Normal(s, i + 1);
            float a0 = (float)s[i].Along, a1 = (float)s[i + 1].Along;

            // Road surface quad
            Vector3 rl0 = frame.Local(s[i].East + nx0 * roadHalf, s[i].North + ny0 * roadHalf, s[i].Y);
            Vector3 rr0 = frame.Local(s[i].East - nx0 * roadHalf, s[i].North - ny0 * roadHalf, s[i].Y);
            Vector3 rl1 = frame.Local(s[i + 1].East + nx1 * roadHalf, s[i + 1].North + ny1 * roadHalf, s[i + 1].Y);
            Vector3 rr1 = frame.Local(s[i + 1].East - nx1 * roadHalf, s[i + 1].North - ny1 * roadHalf, s[i + 1].Y);
            mesh.Quad(rl0, rr0, rr1, rl1,
                new Vector2(-(float)roadHalf, a0), new Vector2((float)roadHalf, a0),
                new Vector2((float)roadHalf, a1), new Vector2(-(float)roadHalf, a1),
                rc, (float)roadHalf, roadSurfaceCode);

            // Walkway deck slab
            Vector3 wl0 = frame.Local(s[i].East + nx0 * totalHalf, s[i].North + ny0 * totalHalf, s[i].Y - 0.02);
            Vector3 wr0 = frame.Local(s[i].East - nx0 * totalHalf, s[i].North - ny0 * totalHalf, s[i].Y - 0.02);
            Vector3 wl1 = frame.Local(s[i + 1].East + nx1 * totalHalf, s[i + 1].North + ny1 * totalHalf, s[i + 1].Y - 0.02);
            Vector3 wr1 = frame.Local(s[i + 1].East - nx1 * totalHalf, s[i + 1].North - ny1 * totalHalf, s[i + 1].Y - 0.02);
            mesh.Quad(wl0, wr0, wr1, wl1,
                new Vector2(-(float)totalHalf, a0), new Vector2((float)totalHalf, a0),
                new Vector2((float)totalHalf, a1), new Vector2(-(float)totalHalf, a1), wc);

            foreach (double side in stackalloc[] { 1.0, -1.0 })
            {
                double h = totalHalf * side;
                Vector3 t0 = frame.Local(s[i].East + nx0 * h, s[i].North + ny0 * h, s[i].Y);
                Vector3 t1 = frame.Local(s[i + 1].East + nx1 * h, s[i + 1].North + ny1 * h, s[i + 1].Y);
                Vector3 b0 = t0 - new Vector3(0, (float)thickness, 0);
                Vector3 b1 = t1 - new Vector3(0, (float)thickness, 0);
                mesh.Quad(t0, t1, b1, b0, new Vector2(a0, t0.Y), new Vector2(a1, t1.Y),
                    new Vector2(a1, b1.Y), new Vector2(a0, b0.Y), sc);

                double c = (totalHalf - pThick * 0.5) * side;
                Vector3 pa = frame.Local(s[i].East + nx0 * c, s[i].North + ny0 * c, s[i].Y + pHeight * 0.5);
                Vector3 pb = frame.Local(s[i + 1].East + nx1 * c, s[i + 1].North + ny1 * c, s[i + 1].Y + pHeight * 0.5);
                AddPrism(mesh, pa, pb, (float)(pThick * 0.5), (float)(pHeight * 0.5), pc, Vector3.Zero);
            }

            Vector3 ul0 = frame.Local(s[i].East + nx0 * totalHalf, s[i].North + ny0 * totalHalf, s[i].Y - thickness);
            Vector3 ur0 = frame.Local(s[i].East - nx0 * totalHalf, s[i].North - ny0 * totalHalf, s[i].Y - thickness);
            Vector3 ul1 = frame.Local(s[i + 1].East + nx1 * totalHalf, s[i + 1].North + ny1 * totalHalf, s[i + 1].Y - thickness);
            Vector3 ur1 = frame.Local(s[i + 1].East - nx1 * totalHalf, s[i + 1].North - ny1 * totalHalf, s[i + 1].Y - thickness);
            mesh.Quad(ul0, ur0, ur1, ul1, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, sc);
        }
    }

    private static void EmitBrokenSegmentStub(
        NetMesh mesh,
        List<Sample> s,
        int anchorIdx,
        in Frame frame,
        double half,
        double thickness,
        Color colour,
        bool forward)
    {
        Sample p = s[anchorIdx];
        (double dx, double dy) = Direction(s, p.Along);
        double dirSign = forward ? 1.0 : -1.0;
        double tipEast = p.East + dx * dirSign * 2.1;
        double tipNorth = p.North + dy * dirSign * 2.1;
        double tipY = p.Y - 1.25;
        double nx = -dy, ny = dx;

        Vector3 aL = frame.Local(p.East + nx * half, p.North + ny * half, p.Y);
        Vector3 aR = frame.Local(p.East - nx * half, p.North - ny * half, p.Y);
        Vector3 tL = frame.Local(tipEast + nx * (half * 0.9), tipNorth + ny * (half * 0.9), tipY);
        Vector3 tR = frame.Local(tipEast - nx * (half * 0.9), tipNorth - ny * (half * 0.9), tipY);
        Vector3 abL = aL - new Vector3(0, (float)thickness, 0);
        Vector3 abR = aR - new Vector3(0, (float)thickness, 0);
        Vector3 tbL = tL - new Vector3(0, (float)thickness * 0.7f, 0);
        Vector3 tbR = tR - new Vector3(0, (float)thickness * 0.7f, 0);

        mesh.Quad(aL, aR, tR, tL, Vector2.Zero, new Vector2(1, 0), Vector2.One, new Vector2(0, 1), colour);
        mesh.Quad(aL, tL, tbL, abL, Vector2.Zero, new Vector2(1, 0), Vector2.One, new Vector2(0, 1), colour);
        mesh.Quad(tR, aR, abR, tbR, Vector2.Zero, new Vector2(1, 0), Vector2.One, new Vector2(0, 1), colour);
        mesh.Quad(tL, tR, tbR, tbL, Vector2.Zero, new Vector2(1, 0), Vector2.One, new Vector2(0, 1), colour);
    }

    private static Sample At(List<Sample> s, double along)
    {
        for (int i = 0; i < s.Count - 1; i++)
        {
            if (along <= s[i + 1].Along)
            {
                double span = Math.Max(s[i + 1].Along - s[i].Along, 1e-6);
                double t = Math.Clamp((along - s[i].Along) / span, 0.0, 1.0);
                return new Sample(
                    s[i].East + (s[i + 1].East - s[i].East) * t,
                    s[i].North + (s[i + 1].North - s[i].North) * t,
                    along,
                    s[i].Y + (s[i + 1].Y - s[i].Y) * t);
            }
        }

        return s[^1];
    }

    private static (double X, double Y) Direction(List<Sample> s, double along)
    {
        Sample a = At(s, Math.Max(along - 1.0, 0.0));
        Sample b = At(s, Math.Min(along + 1.0, s[^1].Along));
        double x = b.East - a.East, y = b.North - a.North;
        double l = Math.Sqrt(x * x + y * y);
        return l < 1e-6 ? (1.0, 0.0) : (x / l, y / l);
    }

    private static void AddSides(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        double thickness, Color colour)
    {
        for (int i = 0; i < s.Count - 1; i++)
        {
            (double nx0, double ny0) = Normal(s, i);
            (double nx1, double ny1) = Normal(s, i + 1);
            float a0 = (float)s[i].Along, a1 = (float)s[i + 1].Along;
            foreach (double side in stackalloc[] { 1.0, -1.0 })
            {
                double h = half * side;
                Vector3 t0 = frame.Local(s[i].East + nx0 * h, s[i].North + ny0 * h, s[i].Y);
                Vector3 t1 = frame.Local(s[i + 1].East + nx1 * h, s[i + 1].North + ny1 * h, s[i + 1].Y);
                Vector3 b0 = t0 - new Vector3(0, (float)thickness, 0);
                Vector3 b1 = t1 - new Vector3(0, (float)thickness, 0);
                mesh.Quad(t0, t1, b1, b0, new Vector2(a0, t0.Y), new Vector2(a1, t1.Y),
                    new Vector2(a1, b1.Y), new Vector2(a0, b0.Y), colour);
            }

            // Underside.
            Vector3 l0 = frame.Local(s[i].East + nx0 * half, s[i].North + ny0 * half, s[i].Y - thickness);
            Vector3 r0 = frame.Local(s[i].East - nx0 * half, s[i].North - ny0 * half, s[i].Y - thickness);
            Vector3 l1 = frame.Local(s[i + 1].East + nx1 * half, s[i + 1].North + ny1 * half, s[i + 1].Y - thickness);
            Vector3 r1 = frame.Local(s[i + 1].East - nx1 * half, s[i + 1].North - ny1 * half, s[i + 1].Y - thickness);
            mesh.Quad(l0, r0, r1, l1, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, colour);
        }
    }

    private static void AddParapets(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        bool masonry)
    {
        double height = masonry ? 1.0 : 1.1;
        double thick = masonry ? 0.45 : 0.12;
        Color colour = masonry ? MasonryColour : SteelColour;
        for (int i = 0; i < s.Count - 1; i++)
        {
            (double nx0, double ny0) = Normal(s, i);
            (double nx1, double ny1) = Normal(s, i + 1);
            foreach (double side in stackalloc[] { 1.0, -1.0 })
            {
                double c = (half - thick * 0.5) * side;
                Vector3 a = frame.Local(s[i].East + nx0 * c, s[i].North + ny0 * c, s[i].Y + height * 0.5);
                Vector3 b = frame.Local(s[i + 1].East + nx1 * c, s[i + 1].North + ny1 * c,
                    s[i + 1].Y + height * 0.5);
                AddPrism(mesh, a, b, (float)(thick * 0.5), (float)(height * 0.5), colour,
                    Vector3.Zero);
            }
        }
    }

    private static void AddPier(NetMesh mesh, List<Sample> s, double along, in Frame frame,
        Sample p, double bottom, double top, double alongSize, double acrossHalf, bool scorched)
    {
        if (top <= bottom) return;
        (double dx, double dy) = Direction(s, along);
        Vector3 across = new Vector3((float)-dy, 0.0f, (float)-dx).Normalized();
        Vector3 a = frame.Local(p.East, p.North, bottom);
        Vector3 b = frame.Local(p.East, p.North, top);
        AddPrism(mesh, a, b, (float)acrossHalf, (float)(alongSize * 0.5),
            scorched ? BridgeScorchTint(PierColour) : PierColour, across);
    }

    /// <summary>Spandrel walls and arch soffits between piers (masonry bridges).</summary>
    private static void AddArches(NetMesh mesh, List<Sample> s, in Frame frame,
        ITerrainSource map, int spans, double half, double thickness, double pierAlong,
        bool viaduct, bool hasSeg, int sectionCount, in SegmentedStructureSnapshot seg)
    {
        double length = s[^1].Along;
        const int segments = 10;
        for (int j = 0; j < spans; j++)
        {
            SectionStage stage = hasSeg
                ? seg.StageAt(BridgeGeometry.SectionIndexForFraction((j + 0.5) / Math.Max(spans, 1), sectionCount))
                : SectionStage.Intact;
            if (stage == SectionStage.Collapsed)
            {
                continue;
            }

            Color archWallCol = stage == SectionStage.Damaged ? BridgeScorchTint(MasonryColour) : MasonryColour;
            Color intradosBase = PierColour * new Color(0.8f, 0.8f, 0.8f, 1.0f);
            Color intradosCol = stage == SectionStage.Damaged ? BridgeScorchTint(intradosBase) : intradosBase;

            double s0 = length * j / spans + (j == 0 ? 3.0 : pierAlong * 0.5);
            double s1 = length * (j + 1) / spans - (j == spans - 1 ? 3.0 : pierAlong * 0.5);
            if (s1 - s0 < 2.0)
            {
                continue;
            }

            double groundMin = double.MaxValue, deckBottom = double.MaxValue;
            for (int k = 0; k <= 4; k++)
            {
                Sample p = At(s, s0 + (s1 - s0) * k / 4.0);
                groundMin = Math.Min(groundMin, map.HeightAt(p.East, p.North));
                deckBottom = Math.Min(deckBottom, p.Y - thickness);
            }

            double clearance = deckBottom - groundMin;
            if (clearance < 1.0)
            {
                continue;
            }

            double span = s1 - s0;
            double rise = Math.Min(
                Math.Max(clearance - 0.4, 0.8), span * (viaduct ? 0.5 : 0.38));
            double crown = deckBottom - 0.35;
            double spring = crown - rise;
            Vector3 prevL = default, prevR = default, prevTopL = default, prevTopR = default;
            float prevAlong = 0;
            for (int k = 0; k <= segments; k++)
            {
                double t = (double)k / segments;
                Sample p = At(s, s0 + span * t);
                (double nx, double ny) = Direction(s, p.Along);
                (nx, ny) = (-ny, nx);
                double archY = spring + rise * Math.Sin(Math.PI * t);
                double topY = p.Y - thickness;
                Vector3 l = frame.Local(p.East + nx * half, p.North + ny * half, archY);
                Vector3 r = frame.Local(p.East - nx * half, p.North - ny * half, archY);
                Vector3 topL = frame.Local(p.East + nx * half, p.North + ny * half, topY);
                Vector3 topR = frame.Local(p.East - nx * half, p.North - ny * half, topY);
                float a = (float)p.Along;
                if (k > 0)
                {
                    mesh.Quad(prevTopL, topL, l, prevL, new Vector2(prevAlong, prevTopL.Y),
                        new Vector2(a, topL.Y), new Vector2(a, l.Y), new Vector2(prevAlong, prevL.Y),
                        archWallCol);
                    mesh.Quad(prevTopR, topR, r, prevR, new Vector2(prevAlong, prevTopR.Y),
                        new Vector2(a, topR.Y), new Vector2(a, r.Y), new Vector2(prevAlong, prevR.Y),
                        archWallCol);
                    mesh.Quad(prevL, l, r, prevR, new Vector2(prevAlong, 0), new Vector2(a, 0),
                        new Vector2(a, 2), new Vector2(prevAlong, 2), intradosCol);
                }

                prevL = l;
                prevR = r;
                prevTopL = topL;
                prevTopR = topR;
                prevAlong = a;
            }
        }
    }

    /// <summary>Pratt through-trusses on both sides of each span, with top bracing.</summary>
    private static void AddTrusses(NetMesh mesh, List<Sample> s, in Frame frame, int spans,
        double half, bool hasSeg, int sectionCount, in SegmentedStructureSnapshot seg)
    {
        double length = s[^1].Along;
        const float member = 0.18f;
        for (int j = 0; j < spans; j++)
        {
            SectionStage stage = hasSeg
                ? seg.StageAt(BridgeGeometry.SectionIndexForFraction((j + 0.5) / Math.Max(spans, 1), sectionCount))
                : SectionStage.Intact;
            if (stage == SectionStage.Collapsed)
            {
                continue;
            }

            Color col = stage == SectionStage.Damaged ? BridgeScorchTint(SteelColour) : SteelColour;
            double s0 = length * j / spans + 1.0, s1 = length * (j + 1) / spans - 1.0;
            double span = s1 - s0;
            double height = Math.Clamp(span * 0.15, 5.0, 9.0);
            int panels = Math.Max(3, (int)Math.Round(span / 7.0));
            var bottomL = new Vector3[panels + 1];
            var bottomR = new Vector3[panels + 1];
            var topL = new Vector3[panels + 1];
            var topR = new Vector3[panels + 1];
            for (int k = 0; k <= panels; k++)
            {
                Sample p = At(s, s0 + span * k / panels);
                (double dx, double dy) = Direction(s, p.Along);
                double nx = -dy, ny = dx;
                bottomL[k] = frame.Local(p.East + nx * half, p.North + ny * half, p.Y + 0.2);
                bottomR[k] = frame.Local(p.East - nx * half, p.North - ny * half, p.Y + 0.2);
                topL[k] = bottomL[k] + new Vector3(0, (float)height, 0);
                topR[k] = bottomR[k] + new Vector3(0, (float)height, 0);
            }

            for (int side = 0; side < 2; side++)
            {
                Vector3[] b = side == 0 ? bottomL : bottomR;
                Vector3[] t = side == 0 ? topL : topR;
                Vector3 across = (bottomL[0] - bottomR[0]).Normalized();
                AddPrism(mesh, b[0], b[panels], member, member, col, across);
                AddPrism(mesh, b[0], t[1], member, member, col, across);
                AddPrism(mesh, t[1], t[panels - 1], member, member, col, across);
                AddPrism(mesh, t[panels - 1], b[panels], member, member, col, across);
                for (int k = 1; k < panels; k++)
                {
                    AddPrism(mesh, b[k], t[k], member * 0.8f, member * 0.8f, col, across);
                }

                int middle = panels / 2;
                for (int k = 1; k < panels - 1; k++)
                {
                    if (k < middle)
                    {
                        AddPrism(mesh, t[k], b[k + 1], member * 0.7f, member * 0.7f, col, across);
                    }
                    else
                    {
                        AddPrism(mesh, b[k], t[k + 1], member * 0.7f, member * 0.7f, col, across);
                    }
                }
            }

            for (int k = 1; k < panels; k++)
            {
                AddPrism(mesh, topL[k], topR[k], member * 0.7f, member * 0.7f, col, Vector3.Up);
            }
        }
    }

    /// <summary>Raised lifting-leaf frame and counterweight (Pegasus Bridge style).</summary>
    private static void AddBasculeFrame(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        bool scorched)
    {
        Color col = scorched ? BridgeScorchTint(SteelColour) : SteelColour;
        double length = s[^1].Along;
        double peakAt = length * 0.22, footAt = length * 0.72;
        const double height = 6.5;
        const float member = 0.3f;
        Frame f = frame;
        for (int side = 0; side < 2; side++)
        {
            double sign = side == 0 ? 1.0 : -1.0;
            Vector3 Point(double along, double up)
            {
                Sample p = At(s, along);
                (double dx, double dy) = Direction(s, along);
                double nx = -dy * half * sign, ny = dx * half * sign;
                return f.Local(p.East + nx, p.North + ny, p.Y + up);
            }

            Vector3 heel = Point(1.0, 0.3), peak = Point(peakAt, height), toe = Point(footAt, 0.3);
            (double dx0, double dy0) = Direction(s, 1.0);
            var across = new Vector3((float)-dy0, 0.0f, (float)-dx0);
            AddPrism(mesh, heel, peak, member, member * 1.6f, col, Vector3.Up);
            AddPrism(mesh, peak, toe, member, member * 1.6f, col, Vector3.Up);
            for (int k = 1; k <= 4; k++)
            {
                double along = 1.0 + (footAt - 1.0) * k / 5.0;
                double up = along <= peakAt
                    ? 0.3 + (height - 0.3) * (along - 1.0) / (peakAt - 1.0)
                    : 0.3 + (height - 0.3) * (footAt - along) / (footAt - peakAt);
                AddPrism(mesh, Point(along, 0.3), Point(along, up), member * 0.6f, member * 0.6f,
                    col, across);
            }

            AddPrism(mesh, Point(0.5, -2.5), Point(0.5, 2.0), member * 2.5f, 1.6f, col, across);
        }
    }
}
