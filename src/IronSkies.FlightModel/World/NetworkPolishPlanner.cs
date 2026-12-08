using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Planned intersection apron cap at a road junction (T-junction, Y-junction,
/// crossroads, or class/angle transition) in world grid coordinates.
/// </summary>
public readonly record struct JunctionCapPlan(
    double East,
    double North,
    double Radius,
    StructureCell.LineKind HighestKind,
    double SurfaceLift);

/// <summary>
/// Planned road/rail level crossing: skewed timber/ashlar crossing deck apron,
/// approach ramps, steel rail strips, and two roadside St Andrew's cross
/// warning posts oriented perpendicular to the road/track axes.
/// </summary>
public readonly record struct LevelCrossingPlan(
    double CenterEast,
    double CenterNorth,
    double RoadDirEast,
    double RoadDirNorth,
    double RailDirEast,
    double RailDirNorth,
    double StepAlongRoad,
    double StepAlongRail,
    double RoadHalfWidth,
    double RailGaugeHalf,
    double RampLength,
    double RoadLift,
    double RailLift,
    double DeckLift,
    double Post1East,
    double Post1North,
    double Post2East,
    double Post2North,
    StructureCell.LineKind RoadKind,
    StructureCell.LineKind RailKind);

/// <summary>
/// Planned ballast/embankment skirt run along a non-bridge railway line.
/// References a contiguous slice of <see cref="NetworkPolishPlan.EmbankmentNodes"/>.
/// </summary>
public readonly record struct RailEmbankmentRun(
    int StartNode,
    int NodeCount,
    double HalfTop,
    double HalfFoot,
    double Lift,
    StructureCell.LineKind Kind);

/// <summary>
/// One densified centerline sample along a <see cref="RailEmbankmentRun"/> with
/// mitred unit-scaled left normal in world grid coordinates.
/// </summary>
public readonly record struct RailEmbankmentNode(
    double East,
    double North,
    double NormalEast,
    double NormalNorth);

/// <summary>
/// Reusable output container for <see cref="NetworkPolishPlanner"/>.
/// </summary>
public sealed class NetworkPolishPlan
{
    public List<JunctionCapPlan> JunctionCaps { get; } = new(32);
    public List<LevelCrossingPlan> LevelCrossings { get; } = new(8);
    public List<RailEmbankmentRun> Embankments { get; } = new(16);
    public List<RailEmbankmentNode> EmbankmentNodes { get; } = new(128);

    public void Clear()
    {
        JunctionCaps.Clear();
        LevelCrossings.Clear();
        Embankments.Clear();
        EmbankmentNodes.Clear();
    }
}

/// <summary>
/// Reusable scratch workspace for <see cref="NetworkPolishPlanner"/>.
/// Keeping scratch buffers separate from <see cref="NetworkPolishPlan"/> lets a
/// worker thread reuse one workspace across all cells with zero scratch allocations.
/// </summary>
public sealed class NetworkPolishWorkspace
{
    internal const int GridDim = 32;
    internal const int GridCells = GridDim * GridDim;

    internal readonly List<NetworkPolishPlanner.RoadEndpoint> Endpoints = new(128);
    internal readonly List<NetworkPolishPlanner.SegmentInfo> RoadSegments = new(256);
    internal readonly List<NetworkPolishPlanner.SegmentInfo> RailSegments = new(128);
    internal readonly List<bool> EndpointVisited = new(128);
    internal readonly List<int> ClusterIndices = new(16);
    internal readonly int[] GridHeads = new int[GridCells];
    internal readonly List<int> GridTargets = new(512);
    internal readonly List<int> GridNext = new(512);
    internal readonly List<int> QueryResults = new(64);
    internal readonly List<int> QuerySeenStamp = new(256);
    internal int QueryStamp;
    internal readonly List<NetworkPolishPlanner.TempNode> TempNodes = new(256);

    internal void Reset()
    {
        Endpoints.Clear();
        RoadSegments.Clear();
        RailSegments.Clear();
        EndpointVisited.Clear();
        ClusterIndices.Clear();
        GridTargets.Clear();
        GridNext.Clear();
        QueryResults.Clear();
        QuerySeenStamp.Clear();
        QueryStamp = 0;
        TempNodes.Clear();
    }
}

/// <summary>
/// Engine-free, deterministic network geometry planner (spec 0009 remaining work #4).
/// Consumes decoded <see cref="StructureCell.Data"/> lines and plans:
/// <list type="bullet">
///   <item>Octagonal/fan junction caps at endpoint-to-endpoint and endpoint-to-segment road intersections.</item>
///   <item>Timber/ashlar level-crossing deck aprons and roadside St Andrew's cross warning posts at non-bridge road/rail intersections.</item>
///   <item>Sloped railway ballast embankment shoulders along non-bridge rail runs.</item>
/// </list>
/// Pure double-precision + <see cref="DeterministicMath"/> only; engine-free and allocation-free in steady state.
/// </summary>
public static class NetworkPolishPlanner
{
    public const double DrapeStepMeters = 25.0;
    public const int MaxDensifySteps = 200;

    public const double EndpointSnapMeters = 0.75;
    public const double EndpointSegmentMarginMeters = 1.25;
    public const double CapDedupeMeters = 2.0;
    public const double CrossingDedupeMeters = 3.0;
    public const double CapEpsilonMeters = 0.01;

    // cos(168 deg) ~= -0.9781476: same-class degree-2 joins straighter than 12 deg bend are chunk splits.
    public const double CollinearDotThreshold = -0.9781476;
    public const double MinCrossingSinTheta = 0.15;
    public const double MaxCrossingSkewFactor = 2.5;
    public const double EmbankmentShoulderMeters = 1.4;
    public const double EmbankmentFootDepthMeters = 0.35;
    public const double CrossingDeckMarginAlongRoadMeters = 0.35;
    public const double StandardRailDeckHalfMeters = 1.75;
    public const double NarrowGaugeDeckHalfMeters = 1.35;
    public const double StandardGaugeHalfMeters = 0.7175;
    public const double NarrowGaugeHalfMeters = 0.50;
    public const double CrossingRampLengthMeters = 2.5;
    public const double CrossingPostAlongMarginMeters = 2.2;
    public const double CrossingPostSideMarginMeters = 0.9;

    internal readonly record struct RoadEndpoint(
        double East,
        double North,
        double OutDirEast,
        double OutDirNorth,
        double HalfWidth,
        int LineIndex,
        StructureCell.LineKind Kind);

    internal readonly record struct SegmentInfo(
        double Ae,
        double An,
        double Be,
        double Bn,
        double HalfWidth,
        int LineIndex,
        StructureCell.LineKind Kind);

    internal readonly record struct TempNode(
        double East,
        double North);

    public static double LineLift(StructureCell.LineKind kind) => kind switch
    {
        StructureCell.LineKind.Primary => 0.55,
        StructureCell.LineKind.Secondary => 0.52,
        StructureCell.LineKind.Tertiary => 0.49,
        StructureCell.LineKind.Minor => 0.46,
        StructureCell.LineKind.Lane => 0.43,
        StructureCell.LineKind.Rail => 0.60,
        _ => 0.57,
    };

    public static int RoadClassRank(StructureCell.LineKind kind) => kind switch
    {
        StructureCell.LineKind.Primary => 5,
        StructureCell.LineKind.Secondary => 4,
        StructureCell.LineKind.Tertiary => 3,
        StructureCell.LineKind.Minor => 2,
        StructureCell.LineKind.Lane => 1,
        _ => 0,
    };

    public static bool IsBridge(StructureCell.Line line) =>
        (line.Flags & StructureCell.LineBridge) != 0
        || line.Bridge != StructureCell.Bridge.None;

    /// <summary>
    /// Allocates and returns a fresh <see cref="NetworkPolishPlan"/> for <paramref name="data"/>.
    /// For zero-allocation steady-state execution, pass reusable instances to
    /// <see cref="Plan(StructureCell.Data, double, double, NetworkPolishPlan, NetworkPolishWorkspace)"/>.
    /// </summary>
    public static NetworkPolishPlan Plan(
        StructureCell.Data data,
        double originEast = 0.0,
        double originNorth = 0.0)
    {
        var plan = new NetworkPolishPlan();
        var workspace = new NetworkPolishWorkspace();
        Plan(data, originEast, originNorth, plan, workspace);
        return plan;
    }

    /// <summary>
    /// Populates <paramref name="plan"/> deterministically from <paramref name="data"/>
    /// using <paramref name="workspace"/> for scratch storage.
    /// Allocates zero heap memory once both instances have warmed.
    /// </summary>
    public static void Plan(
        StructureCell.Data data,
        double originEast,
        double originNorth,
        NetworkPolishPlan plan,
        NetworkPolishWorkspace workspace)
    {
        ArgumentNullException.ThrowIfNull(data);
        ArgumentNullException.ThrowIfNull(plan);
        ArgumentNullException.ThrowIfNull(workspace);

        plan.Clear();
        workspace.Reset();

        StructureCell.Line[] lines = data.Lines;
        if (lines.Length == 0)
        {
            return;
        }

        double minE = double.MaxValue;
        double minN = double.MaxValue;
        double maxE = double.MinValue;
        double maxN = double.MinValue;

        for (int lineIndex = 0; lineIndex < lines.Length; lineIndex++)
        {
            StructureCell.Line line = lines[lineIndex];
            if (line.Points.Length < 4 || IsBridge(line))
            {
                continue;
            }

            double halfWidth = (double)line.Width * 0.5;
            int ptCount = line.Points.Length / 2;
            bool isRail = line.IsRail;

            double prevE = originEast + line.Points[0];
            double prevN = originNorth + line.Points[1];
            UpdateBounds(prevE, prevN, ref minE, ref minN, ref maxE, ref maxN);

            bool haveStart = false;
            double startE = prevE;
            double startN = prevN;
            double startDirE = 0.0;
            double startDirN = 0.0;
            double endDirE = 0.0;
            double endDirN = 0.0;

            for (int i = 1; i < ptCount; i++)
            {
                double curE = originEast + line.Points[i * 2];
                double curN = originNorth + line.Points[i * 2 + 1];
                UpdateBounds(curE, curN, ref minE, ref minN, ref maxE, ref maxN);

                double dx = curE - prevE;
                double dy = curN - prevN;
                double lenSq = dx * dx + dy * dy;
                if (lenSq >= 0.0025)
                {
                    double len = DeterministicMath.Sqrt(lenSq);
                    double ux = dx / len;
                    double uy = dy / len;
                    if (!haveStart)
                    {
                        haveStart = true;
                        startDirE = ux;
                        startDirN = uy;
                    }

                    endDirE = -ux;
                    endDirN = -uy;

                    var seg = new SegmentInfo(prevE, prevN, curE, curN, halfWidth, lineIndex, line.Kind);
                    if (isRail)
                    {
                        workspace.RailSegments.Add(seg);
                    }
                    else
                    {
                        workspace.RoadSegments.Add(seg);
                    }

                    prevE = curE;
                    prevN = curN;
                }
            }

            if (haveStart && !isRail)
            {
                workspace.Endpoints.Add(new RoadEndpoint(
                    startE, startN, startDirE, startDirN, halfWidth, lineIndex, line.Kind));
                workspace.EndpointVisited.Add(false);
                workspace.Endpoints.Add(new RoadEndpoint(
                    prevE, prevN, endDirE, endDirN, halfWidth, lineIndex, line.Kind));
                workspace.EndpointVisited.Add(false);
            }
        }

        if (minE > maxE)
        {
            return;
        }

        double spanE = DeterministicMath.Max(maxE - minE, 10.0);
        double spanN = DeterministicMath.Max(maxN - minN, 10.0);
        double invCellE = NetworkPolishWorkspace.GridDim / (spanE + 1.0);
        double invCellN = NetworkPolishWorkspace.GridDim / (spanN + 1.0);

        PlanJunctionCaps(plan, workspace, minE, minN, invCellE, invCellN);
        PlanLevelCrossings(plan, workspace, minE, minN, invCellE, invCellN);
        PlanRailEmbankments(lines, originEast, originNorth, plan, workspace);
    }

    private static void UpdateBounds(
        double e, double n,
        ref double minE, ref double minN, ref double maxE, ref double maxN)
    {
        if (e < minE) minE = e;
        if (n < minN) minN = n;
        if (e > maxE) maxE = e;
        if (n > maxN) maxN = n;
    }

    private static void ClearGrid(NetworkPolishWorkspace ws, int stampCapacity)
    {
        Array.Fill(ws.GridHeads, -1);
        ws.GridTargets.Clear();
        ws.GridNext.Clear();
        ws.QuerySeenStamp.Clear();
        for (int i = 0; i < stampCapacity; i++)
        {
            ws.QuerySeenStamp.Add(0);
        }

        ws.QueryStamp = 0;
    }

    private static int ClampCell(double val)
    {
        int c = (int)DeterministicMath.Floor(val);
        if (c < 0) return 0;
        if (c >= NetworkPolishWorkspace.GridDim) return NetworkPolishWorkspace.GridDim - 1;
        return c;
    }

    private static void InsertGridBox(
        NetworkPolishWorkspace ws,
        int targetIndex,
        double boxMinE, double boxMinN, double boxMaxE, double boxMaxN,
        double minE, double minN, double invCellE, double invCellN)
    {
        int x0 = ClampCell((boxMinE - minE) * invCellE);
        int x1 = ClampCell((boxMaxE - minE) * invCellE);
        int y0 = ClampCell((boxMinN - minN) * invCellN);
        int y1 = ClampCell((boxMaxN - minN) * invCellN);

        for (int gy = y0; gy <= y1; gy++)
        {
            int row = gy * NetworkPolishWorkspace.GridDim;
            for (int gx = x0; gx <= x1; gx++)
            {
                int cell = row + gx;
                int entryIdx = ws.GridTargets.Count;
                ws.GridTargets.Add(targetIndex);
                ws.GridNext.Add(ws.GridHeads[cell]);
                ws.GridHeads[cell] = entryIdx;
            }
        }
    }

    private static void QueryGridBox(
        NetworkPolishWorkspace ws,
        double boxMinE, double boxMinN, double boxMaxE, double boxMaxN,
        double minE, double minN, double invCellE, double invCellN)
    {
        ws.QueryResults.Clear();
        ws.QueryStamp++;
        int stamp = ws.QueryStamp;

        int x0 = ClampCell((boxMinE - minE) * invCellE);
        int x1 = ClampCell((boxMaxE - minE) * invCellE);
        int y0 = ClampCell((boxMinN - minN) * invCellN);
        int y1 = ClampCell((boxMaxN - minN) * invCellN);

        for (int gy = y0; gy <= y1; gy++)
        {
            int row = gy * NetworkPolishWorkspace.GridDim;
            for (int gx = x0; gx <= x1; gx++)
            {
                int entry = ws.GridHeads[row + gx];
                while (entry >= 0)
                {
                    int target = ws.GridTargets[entry];
                    if (ws.QuerySeenStamp[target] != stamp)
                    {
                        ws.QuerySeenStamp[target] = stamp;
                        ws.QueryResults.Add(target);
                    }

                    entry = ws.GridNext[entry];
                }
            }
        }
    }

    private static void PlanJunctionCaps(
        NetworkPolishPlan plan,
        NetworkPolishWorkspace ws,
        double minE, double minN, double invCellE, double invCellN)
    {
        int epCount = ws.Endpoints.Count;
        if (epCount == 0)
        {
            return;
        }

        // 1. Endpoint-to-endpoint clustering via spatial grid.
        ClearGrid(ws, epCount);
        for (int i = 0; i < epCount; i++)
        {
            RoadEndpoint ep = ws.Endpoints[i];
            InsertGridBox(ws, i,
                ep.East - EndpointSnapMeters, ep.North - EndpointSnapMeters,
                ep.East + EndpointSnapMeters, ep.North + EndpointSnapMeters,
                minE, minN, invCellE, invCellN);
        }

        double snapSq = EndpointSnapMeters * EndpointSnapMeters;
        double segMarginSearch = 6.0;
        int segCount = ws.RoadSegments.Count;

        for (int i = 0; i < epCount; i++)
        {
            if (ws.EndpointVisited[i])
            {
                continue;
            }

            RoadEndpoint seed = ws.Endpoints[i];
            QueryGridBox(ws,
                seed.East - EndpointSnapMeters, seed.North - EndpointSnapMeters,
                seed.East + EndpointSnapMeters, seed.North + EndpointSnapMeters,
                minE, minN, invCellE, invCellN);

            ws.ClusterIndices.Clear();
            ws.ClusterIndices.Add(i);
            ws.EndpointVisited[i] = true;

            for (int q = 0; q < ws.QueryResults.Count; q++)
            {
                int j = ws.QueryResults[q];
                if (j == i || ws.EndpointVisited[j])
                {
                    continue;
                }

                RoadEndpoint other = ws.Endpoints[j];
                double de = other.East - seed.East;
                double dn = other.North - seed.North;
                if (de * de + dn * dn <= snapSq)
                {
                    ws.EndpointVisited[j] = true;
                    ws.ClusterIndices.Add(j);
                }
            }

            int clusterSize = ws.ClusterIndices.Count;
            if (clusterSize == 1)
            {
                ws.EndpointVisited[i] = false;
                continue;
            }

            bool emit = clusterSize >= 3;
            if (!emit && clusterSize == 2)
            {
                RoadEndpoint a = ws.Endpoints[ws.ClusterIndices[0]];
                RoadEndpoint b = ws.Endpoints[ws.ClusterIndices[1]];
                if (a.Kind != b.Kind)
                {
                    emit = true;
                }
                else
                {
                    double dot = a.OutDirEast * b.OutDirEast + a.OutDirNorth * b.OutDirNorth;
                    if (dot > CollinearDotThreshold)
                    {
                        emit = true;
                    }
                }
            }

            if (!emit)
            {
                continue;
            }

            double sumE = 0.0;
            double sumN = 0.0;
            double maxHalf = 0.0;
            StructureCell.LineKind highestKind = StructureCell.LineKind.Lane;
            int highestRank = -1;

            for (int k = 0; k < clusterSize; k++)
            {
                RoadEndpoint ep = ws.Endpoints[ws.ClusterIndices[k]];
                sumE += ep.East;
                sumN += ep.North;
                if (ep.HalfWidth > maxHalf)
                {
                    maxHalf = ep.HalfWidth;
                }

                int rank = RoadClassRank(ep.Kind);
                if (rank > highestRank)
                {
                    highestRank = rank;
                    highestKind = ep.Kind;
                }
            }

            double ce = sumE / clusterSize;
            double cn = sumN / clusterSize;
            double radius = maxHalf * 1.08;
            AddOrUpgradeCap(plan, new JunctionCapPlan(
                ce, cn, radius, highestKind, LineLift(highestKind) - CapEpsilonMeters));
        }

        // 2. Endpoint-to-segment T-junctions for remaining degree-1 endpoints.
        if (segCount == 0)
        {
            return;
        }

        ClearGrid(ws, segCount);
        for (int s = 0; s < segCount; s++)
        {
            SegmentInfo seg = ws.RoadSegments[s];
            double sMinE = DeterministicMath.Min(seg.Ae, seg.Be) - seg.HalfWidth - EndpointSegmentMarginMeters;
            double sMaxE = DeterministicMath.Max(seg.Ae, seg.Be) + seg.HalfWidth + EndpointSegmentMarginMeters;
            double sMinN = DeterministicMath.Min(seg.An, seg.Bn) - seg.HalfWidth - EndpointSegmentMarginMeters;
            double sMaxN = DeterministicMath.Max(seg.An, seg.Bn) + seg.HalfWidth + EndpointSegmentMarginMeters;
            InsertGridBox(ws, s, sMinE, sMinN, sMaxE, sMaxN, minE, minN, invCellE, invCellN);
        }

        for (int i = 0; i < epCount; i++)
        {
            if (ws.EndpointVisited[i])
            {
                continue;
            }

            RoadEndpoint ep = ws.Endpoints[i];
            QueryGridBox(ws,
                ep.East - segMarginSearch, ep.North - segMarginSearch,
                ep.East + segMarginSearch, ep.North + segMarginSearch,
                minE, minN, invCellE, invCellN);

            double bestDistSq = double.MaxValue;
            double bestPx = 0.0;
            double bestPy = 0.0;
            int bestSegIdx = -1;

            for (int q = 0; q < ws.QueryResults.Count; q++)
            {
                int s = ws.QueryResults[q];
                SegmentInfo seg = ws.RoadSegments[s];
                if (seg.LineIndex == ep.LineIndex)
                {
                    continue;
                }

                double dx = seg.Be - seg.Ae;
                double dy = seg.Bn - seg.An;
                double lenSq = dx * dx + dy * dy;
                if (lenSq < 1e-6)
                {
                    continue;
                }

                double t = DeterministicMath.Clamp(
                    ((ep.East - seg.Ae) * dx + (ep.North - seg.An) * dy) / lenSq,
                    0.0, 1.0);
                double px = seg.Ae + t * dx;
                double py = seg.An + t * dy;
                double distSq = (ep.East - px) * (ep.East - px) + (ep.North - py) * (ep.North - py);
                double maxAllowed = seg.HalfWidth + EndpointSegmentMarginMeters;
                if (distSq <= maxAllowed * maxAllowed && distSq < bestDistSq)
                {
                    bestDistSq = distSq;
                    bestPx = px;
                    bestPy = py;
                    bestSegIdx = s;
                }
            }

            if (bestSegIdx >= 0)
            {
                SegmentInfo hitSeg = ws.RoadSegments[bestSegIdx];
                double dist = DeterministicMath.Sqrt(bestDistSq);
                StructureCell.LineKind highestKind =
                    RoadClassRank(hitSeg.Kind) >= RoadClassRank(ep.Kind)
                        ? hitSeg.Kind : ep.Kind;
                double baseHalf = DeterministicMath.Max(hitSeg.HalfWidth, ep.HalfWidth);
                double radius = DeterministicMath.Max(
                    baseHalf * 1.06,
                    DeterministicMath.Min(dist + ep.HalfWidth * 0.35, baseHalf * 1.45));

                AddOrUpgradeCap(plan, new JunctionCapPlan(
                    bestPx, bestPy, radius, highestKind,
                    LineLift(highestKind) - CapEpsilonMeters));
            }
        }
    }

    private static void AddOrUpgradeCap(NetworkPolishPlan plan, JunctionCapPlan candidate)
    {
        double dedupeSq = CapDedupeMeters * CapDedupeMeters;
        int count = plan.JunctionCaps.Count;
        for (int i = 0; i < count; i++)
        {
            JunctionCapPlan existing = plan.JunctionCaps[i];
            double de = existing.East - candidate.East;
            double dn = existing.North - candidate.North;
            if (de * de + dn * dn <= dedupeSq)
            {
                int candRank = RoadClassRank(candidate.HighestKind);
                int existRank = RoadClassRank(existing.HighestKind);
                if (candRank > existRank
                    || (candRank == existRank && candidate.Radius > existing.Radius))
                {
                    plan.JunctionCaps[i] = new JunctionCapPlan(
                        existing.East, existing.North,
                        DeterministicMath.Max(existing.Radius, candidate.Radius),
                        candidate.HighestKind,
                        candidate.SurfaceLift);
                }

                return;
            }
        }

        plan.JunctionCaps.Add(candidate);
    }

    private static void PlanLevelCrossings(
        NetworkPolishPlan plan,
        NetworkPolishWorkspace ws,
        double minE, double minN, double invCellE, double invCellN)
    {
        int roadCount = ws.RoadSegments.Count;
        int railCount = ws.RailSegments.Count;
        if (roadCount == 0 || railCount == 0)
        {
            return;
        }

        ClearGrid(ws, railCount);
        for (int r = 0; r < railCount; r++)
        {
            SegmentInfo seg = ws.RailSegments[r];
            double rMinE = DeterministicMath.Min(seg.Ae, seg.Be) - 0.5;
            double rMaxE = DeterministicMath.Max(seg.Ae, seg.Be) + 0.5;
            double rMinN = DeterministicMath.Min(seg.An, seg.Bn) - 0.5;
            double rMaxN = DeterministicMath.Max(seg.An, seg.Bn) + 0.5;
            InsertGridBox(ws, r, rMinE, rMinN, rMaxE, rMaxN, minE, minN, invCellE, invCellN);
        }

        double dedupeSq = CrossingDedupeMeters * CrossingDedupeMeters;
        for (int i = 0; i < roadCount; i++)
        {
            SegmentInfo road = ws.RoadSegments[i];
            double rx = road.Be - road.Ae;
            double ry = road.Bn - road.An;
            double roadLenSq = rx * rx + ry * ry;
            if (roadLenSq < 0.01)
            {
                continue;
            }

            double roadLen = DeterministicMath.Sqrt(roadLenSq);

            double bMinE = DeterministicMath.Min(road.Ae, road.Be) - 0.5;
            double bMaxE = DeterministicMath.Max(road.Ae, road.Be) + 0.5;
            double bMinN = DeterministicMath.Min(road.An, road.Bn) - 0.5;
            double bMaxN = DeterministicMath.Max(road.An, road.Bn) + 0.5;
            QueryGridBox(ws, bMinE, bMinN, bMaxE, bMaxN, minE, minN, invCellE, invCellN);

            for (int q = 0; q < ws.QueryResults.Count; q++)
            {
                SegmentInfo rail = ws.RailSegments[ws.QueryResults[q]];
                double sx = rail.Be - rail.Ae;
                double sy = rail.Bn - rail.An;
                double railLenSq = sx * sx + sy * sy;
                if (railLenSq < 0.01)
                {
                    continue;
                }

                double denom = rx * sy - ry * sx;
                double railLen = DeterministicMath.Sqrt(railLenSq);
                double sinTheta = DeterministicMath.Abs(denom) / (roadLen * railLen);
                if (sinTheta < MinCrossingSinTheta)
                {
                    continue;
                }

                double dx = rail.Ae - road.Ae;
                double dy = rail.An - road.An;
                double t = (dx * sy - dy * sx) / denom;
                double u = (dx * ry - dy * rx) / denom;
                if (t < 0.0 || t > 1.0 || u < 0.0 || u > 1.0)
                {
                    continue;
                }

                double ce = road.Ae + t * rx;
                double cn = road.An + t * ry;

                bool duplicate = false;
                for (int k = 0; k < plan.LevelCrossings.Count; k++)
                {
                    LevelCrossingPlan existing = plan.LevelCrossings[k];
                    double de = existing.CenterEast - ce;
                    double dn = existing.CenterNorth - cn;
                    if (de * de + dn * dn <= dedupeSq)
                    {
                        duplicate = true;
                        break;
                    }
                }

                if (duplicate)
                {
                    continue;
                }

                double uRoadE = rx / roadLen;
                double uRoadN = ry / roadLen;
                if (uRoadE < 0.0 || (uRoadE == 0.0 && uRoadN < 0.0))
                {
                    uRoadE = -uRoadE;
                    uRoadN = -uRoadN;
                }

                double uRailE = sx / railLen;
                double uRailN = sy / railLen;
                double cross = uRoadE * uRailN - uRoadN * uRailE;
                if (cross < 0.0)
                {
                    uRailE = -uRailE;
                    uRailN = -uRailN;
                }

                double skew = DeterministicMath.Min(1.0 / sinTheta, MaxCrossingSkewFactor);
                double roadHalf = road.HalfWidth + CrossingDeckMarginAlongRoadMeters;
                double railDeckHalf = rail.Kind == StructureCell.LineKind.NarrowGauge
                    ? NarrowGaugeDeckHalfMeters
                    : StandardRailDeckHalfMeters;
                double railGaugeHalf = rail.Kind == StructureCell.LineKind.NarrowGauge
                    ? NarrowGaugeHalfMeters
                    : StandardGaugeHalfMeters;

                double stepAlongRoad = railDeckHalf * skew;
                double stepAlongRail = roadHalf * skew;

                double postAlong = stepAlongRoad + CrossingPostAlongMarginMeters;
                double postSide = stepAlongRail + CrossingPostSideMarginMeters;

                double post1E = ce - postAlong * uRoadE - postSide * uRailE;
                double post1N = cn - postAlong * uRoadN - postSide * uRailN;
                double post2E = ce + postAlong * uRoadE + postSide * uRailE;
                double post2N = cn + postAlong * uRoadN + postSide * uRailN;

                double roadLift = LineLift(road.Kind);
                double railLift = LineLift(rail.Kind);
                double deckLift = railLift + 0.008;

                plan.LevelCrossings.Add(new LevelCrossingPlan(
                    ce, cn,
                    uRoadE, uRoadN,
                    uRailE, uRailN,
                    stepAlongRoad, stepAlongRail,
                    road.HalfWidth, railGaugeHalf,
                    CrossingRampLengthMeters,
                    roadLift, railLift, deckLift,
                    post1E, post1N,
                    post2E, post2N,
                    road.Kind, rail.Kind));
            }
        }
    }

    private static void PlanRailEmbankments(
        StructureCell.Line[] lines,
        double originEast,
        double originNorth,
        NetworkPolishPlan plan,
        NetworkPolishWorkspace ws)
    {
        for (int lineIndex = 0; lineIndex < lines.Length; lineIndex++)
        {
            StructureCell.Line line = lines[lineIndex];
            if (!line.IsRail || line.Points.Length < 4 || IsBridge(line))
            {
                continue;
            }

            ws.TempNodes.Clear();
            int ptCount = line.Points.Length / 2;
            for (int i = 0; i < ptCount - 1; i++)
            {
                double e0 = originEast + line.Points[i * 2];
                double n0 = originNorth + line.Points[i * 2 + 1];
                double e1 = originEast + line.Points[i * 2 + 2];
                double n1 = originNorth + line.Points[i * 2 + 3];
                double lenSq = (e1 - e0) * (e1 - e0) + (n1 - n0) * (n1 - n0);
                if (lenSq < 0.0025)
                {
                    continue;
                }

                double length = DeterministicMath.Sqrt(lenSq);
                int steps = (int)DeterministicMath.Clamp(
                    CeilingPositive(length / DrapeStepMeters),
                    1.0, MaxDensifySteps);
                int startK = ws.TempNodes.Count == 0 ? 0 : 1;
                for (int k = startK; k <= steps; k++)
                {
                    double t = (double)k / steps;
                    ws.TempNodes.Add(new TempNode(
                        e0 + (e1 - e0) * t,
                        n0 + (n1 - n0) * t));
                }
            }

            int nodeCount = ws.TempNodes.Count;
            if (nodeCount < 2)
            {
                continue;
            }

            int startNode = plan.EmbankmentNodes.Count;
            for (int i = 0; i < nodeCount; i++)
            {
                (double nx, double ny) = MitredLeftNormal(ws.TempNodes, i);
                TempNode node = ws.TempNodes[i];
                plan.EmbankmentNodes.Add(new RailEmbankmentNode(node.East, node.North, nx, ny));
            }

            double halfTop = (double)line.Width * 0.5;
            plan.Embankments.Add(new RailEmbankmentRun(
                startNode,
                nodeCount,
                halfTop,
                halfTop + EmbankmentShoulderMeters,
                LineLift(line.Kind),
                line.Kind));
        }
    }

    private static double CeilingPositive(double x)
    {
        double f = DeterministicMath.Floor(x);
        return x > f ? f + 1.0 : f;
    }

    private static (double X, double Y) MitredLeftNormal(List<TempNode> nodes, int i)
    {
        (double dx, double dy) = i > 0
            ? SegmentDir(nodes[i - 1], nodes[i])
            : SegmentDir(nodes[i], nodes[i + 1]);
        (double qx, double qy) = i < nodes.Count - 1
            ? SegmentDir(nodes[i], nodes[i + 1])
            : (dx, dy);
        double ax = dx + qx;
        double ay = dy + qy;
        double alSq = ax * ax + ay * ay;
        if (alSq < 1e-12)
        {
            return (-dy, dx);
        }

        double al = DeterministicMath.Sqrt(alSq);
        ax /= al;
        ay /= al;
        double dot = ax * dx + ay * dy;
        double scale = 1.0 / DeterministicMath.Max(dot, 0.5);
        return (-ay * scale, ax * scale);
    }

    private static (double X, double Y) SegmentDir(TempNode a, TempNode b)
    {
        double x = b.East - a.East;
        double y = b.North - a.North;
        double lenSq = x * x + y * y;
        if (lenSq < 1e-12)
        {
            return (1.0, 0.0);
        }

        double len = DeterministicMath.Sqrt(lenSq);
        return (x / len, y / len);
    }
}
