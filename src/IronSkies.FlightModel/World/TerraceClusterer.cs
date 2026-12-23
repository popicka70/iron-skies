using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Per-record coherence output produced off-thread by <see cref="TerraceClusterer"/>.
/// Unifies multi-part OBB siblings (<c>Id &gt;&gt; 3</c>) and harmonizes touching terrace rows
/// without changing the <c>ISST v2</c> bundle format (ADR-0043 / Spec 0078).
/// </summary>
public struct RecordClusterInfo
{
    public byte CanonicalVariant;
    public float WeatheringShift; // [-1, 1] subtle per-building age/soot offset
    public byte Flags;

    public const byte FlagMultiPart = 1;
    public const byte FlagTerraceMember = 2;
    public const byte FlagLeftNeighbor = 4;
    public const byte FlagRightNeighbor = 8;

    public bool IsMultiPart => (Flags & FlagMultiPart) != 0;
    public bool IsTerraceMember => (Flags & FlagTerraceMember) != 0;
    public bool HasLeftNeighbor => (Flags & FlagLeftNeighbor) != 0;
    public bool HasRightNeighbor => (Flags & FlagRightNeighbor) != 0;
}

/// <summary>
/// Reusable worker-thread scratch buffers for <see cref="TerraceClusterer"/> to avoid GC churn.
/// </summary>
public sealed class TerraceClusterWorkspace
{
    public readonly Dictionary<ulong, int> FootprintFirstIndex = new(1024);
    public readonly Dictionary<long, int> GridHead = new(2048);
    public int[] GridNext = Array.Empty<int>();
    public int[] Parent = Array.Empty<int>();
    public int[] CompSize = Array.Empty<int>();
    public byte[] CompVariant = Array.Empty<byte>();
    public float[] CompMaxArea = Array.Empty<float>();

    public void EnsureCapacity(int count)
    {
        if (GridNext.Length < count)
        {
            int cap = System.Math.Max(count, System.Math.Max(512, GridNext.Length * 2));
            GridNext = new int[cap];
            Parent = new int[cap];
            CompSize = new int[cap];
            CompVariant = new byte[cap];
            CompMaxArea = new float[cap];
        }
    }
}

/// <summary>
/// Deterministic O(N) spatial-hash clusterer run on the structure streaming worker thread.
/// </summary>
public static class TerraceClusterer
{
    private const float GridStepM = 18.0f;
    private const float InvGridStep = 1.0f / GridStepM;
    private const float MaxYawDiffRad = 9.0f * (MathF.PI / 180.0f);
    private const float MaxEaveDiffM = 1.6f;
    private const float MaxTouchGapM = 1.55f;

    private const byte ArchHouse = 0;
    private const byte ArchTownhouse = 1;
    private const byte ArchApartment = 2;

    public static void Analyze(
        ReadOnlySpan<StructureCell.Record> records,
        in BuildingKitProfile kit,
        TerraceClusterWorkspace ws,
        Span<RecordClusterInfo> output)
    {
        int n = records.Length;
        if (n == 0)
        {
            return;
        }

        ws.EnsureCapacity(n);
        ws.FootprintFirstIndex.Clear();
        ws.GridHead.Clear();

        for (int i = 0; i < n; i++)
        {
            ws.Parent[i] = i;
            ws.CompSize[i] = 1;
            ws.CompVariant[i] = records[i].Variant;
            ws.CompMaxArea[i] = records[i].Length * records[i].Width;
            ws.GridNext[i] = -1;
            output[i] = new RecordClusterInfo
            {
                CanonicalVariant = records[i].Variant,
                WeatheringShift = (BuildingRoofFurniturePlanner.Hash01(records[i].Id, 7) - 0.5f) * 2.0f,
                Flags = 0,
            };
        }

        // Pass 1: Multi-part unification (same OSM footprint id = record.Id >> 3).
        for (int i = 0; i < n; i++)
        {
            ulong fpId = records[i].Id >> 3;
            if (ws.FootprintFirstIndex.TryGetValue(fpId, out int first))
            {
                Union(ws, first, i);
                output[first].Flags |= RecordClusterInfo.FlagMultiPart;
                output[i].Flags |= RecordClusterInfo.FlagMultiPart;
            }
            else
            {
                ws.FootprintFirstIndex[fpId] = i;
            }
        }

        // Pass 2: Spatial hash insertion for terrace-eligible residential buildings.
        for (int i = 0; i < n; i++)
        {
            ref readonly StructureCell.Record r = ref records[i];
            if (!IsTerraceEligible(in r))
            {
                continue;
            }

            int gx = (int)MathF.Floor(r.East * InvGridStep);
            int gy = (int)MathF.Floor(r.North * InvGridStep);
            long cellKey = PackGrid(gx, gy);
            ws.GridNext[i] = ws.GridHead.TryGetValue(cellKey, out int head) ? head : -1;
            ws.GridHead[cellKey] = i;
        }

        // Pass 3: Detect touching co-aligned terrace neighbours in 3x3 grid cells.
        for (int i = 0; i < n; i++)
        {
            ref readonly StructureCell.Record a = ref records[i];
            if (!IsTerraceEligible(in a))
            {
                continue;
            }

            int gx = (int)MathF.Floor(a.East * InvGridStep);
            int gy = (int)MathF.Floor(a.North * InvGridStep);
            float ca = MathF.Cos(a.Yaw);
            float sa = MathF.Sin(a.Yaw);

            for (int dy = -1; dy <= 1; dy++)
            {
                for (int dx = -1; dx <= 1; dx++)
                {
                    if (!ws.GridHead.TryGetValue(PackGrid(gx + dx, gy + dy), out int j))
                    {
                        continue;
                    }

                    while (j >= 0)
                    {
                        if (j > i)
                        {
                            ref readonly StructureCell.Record b = ref records[j];
                            if (AreTerraceNeighbors(in a, ca, sa, in b, out int sideSignA, out int sideSignB))
                            {
                                Union(ws, i, j);
                                output[i].Flags |= RecordClusterInfo.FlagTerraceMember;
                                output[j].Flags |= RecordClusterInfo.FlagTerraceMember;
                                if (sideSignA < 0) output[i].Flags |= RecordClusterInfo.FlagLeftNeighbor;
                                else if (sideSignA > 0) output[i].Flags |= RecordClusterInfo.FlagRightNeighbor;
                                if (sideSignB < 0) output[j].Flags |= RecordClusterInfo.FlagLeftNeighbor;
                                else if (sideSignB > 0) output[j].Flags |= RecordClusterInfo.FlagRightNeighbor;
                            }
                        }

                        j = ws.GridNext[j];
                    }
                }
            }
        }

        // Pass 4: Assign canonical palette variant per component.
        // Multi-part siblings ALWAYS share the canonical variant; terrace rows harmonize
        // according to kit.TerraceCoherence (leaving occasional painted/refaced houses).
        for (int i = 0; i < n; i++)
        {
            int root = Find(ws, i);
            if (ws.CompSize[root] <= 1)
            {
                continue;
            }

            if (output[i].IsMultiPart)
            {
                output[i].CanonicalVariant = ws.CompVariant[root];
            }
            else if (output[i].IsTerraceMember)
            {
                float roll = BuildingRoofFurniturePlanner.Hash01(records[i].Id, 97);
                if (roll < kit.TerraceCoherence)
                {
                    output[i].CanonicalVariant = ws.CompVariant[root];
                }
            }
        }
    }

    private static bool IsTerraceEligible(in StructureCell.Record r) =>
        r.Archetype is ArchHouse or ArchTownhouse or ArchApartment
        && r.Eave >= 4.0f
        && r.Length >= 4.5f && r.Length <= 48.0f
        && r.Width >= 3.5f && r.Width <= 18.0f;

    private static bool AreTerraceNeighbors(
        in StructureCell.Record a, float ca, float sa,
        in StructureCell.Record b,
        out int sideSignA, out int sideSignB)
    {
        sideSignA = 0;
        sideSignB = 0;

        if (MathF.Abs(a.Eave - b.Eave) > MaxEaveDiffM)
        {
            return false;
        }

        float dYaw = MathF.Abs(a.Yaw - b.Yaw);
        if (dYaw > MathF.PI * 0.5f)
        {
            dYaw = MathF.PI - dYaw;
        }
        if (dYaw > MaxYawDiffRad)
        {
            return false;
        }

        float de = b.East - a.East;
        float dn = b.North - a.North;
        // Project separation onto A's local axes: along (+X = length) and across (+Z = width).
        float along = de * ca + dn * sa;
        float across = -de * sa + dn * ca;

        float halfLenSum = (a.Length + b.Length) * 0.5f;
        float halfWidSum = (a.Width + b.Width) * 0.5f;
        float minWid = MathF.Min(a.Width, b.Width);
        float minLen = MathF.Min(a.Length, b.Length);

        // Case 1: End-to-end terrace (sharing gable end along X axis, aligned ridges).
        float endGap = MathF.Abs(along) - halfLenSum;
        if (endGap >= -1.2f && endGap <= MaxTouchGapM && MathF.Abs(across) <= minWid * 0.42f)
        {
            sideSignA = along >= 0.0f ? 1 : -1;
            float cb = MathF.Cos(b.Yaw);
            float sb = MathF.Sin(b.Yaw);
            float alongB = -de * cb - dn * sb;
            sideSignB = alongB >= 0.0f ? 1 : -1;
            return true;
        }

        // Case 2: Side-by-side narrow terrace houses (OSM sometimes orients narrow plots depth-wise).
        float sideGap = MathF.Abs(across) - halfWidSum;
        if (sideGap >= -1.0f && sideGap <= MaxTouchGapM && MathF.Abs(along) <= minLen * 0.40f)
        {
            return true;
        }

        return false;
    }

    private static int Find(TerraceClusterWorkspace ws, int x)
    {
        int root = x;
        while (ws.Parent[root] != root)
        {
            root = ws.Parent[root];
        }

        while (ws.Parent[x] != root)
        {
            int next = ws.Parent[x];
            ws.Parent[x] = root;
            x = next;
        }

        return root;
    }

    private static void Union(TerraceClusterWorkspace ws, int a, int b)
    {
        int ra = Find(ws, a);
        int rb = Find(ws, b);
        if (ra == rb)
        {
            return;
        }

        if (ws.CompSize[ra] < ws.CompSize[rb])
        {
            (ra, rb) = (rb, ra);
        }

        ws.Parent[rb] = ra;
        ws.CompSize[ra] += ws.CompSize[rb];
        if (ws.CompMaxArea[rb] > ws.CompMaxArea[ra])
        {
            ws.CompMaxArea[ra] = ws.CompMaxArea[rb];
            ws.CompVariant[ra] = ws.CompVariant[rb];
        }
    }

    private static long PackGrid(int gx, int gy) => ((long)gx << 32) | (uint)gy;
}
