using System;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class FarTerrainLod
{
    internal CoastalCliffCatalog? CoastalCliffs { get; init; }

    private bool ResolveRingRockPotential(
        in TerrainLodMath.ClipmapRing ring, bool detectedRock) =>
        detectedRock
        || (CoastalCliffs is { } cliffs
            && cliffs.IntersectsBox(ring.MinEast, ring.MinNorth, ring.MaxEast, ring.MaxNorth));

    /// <summary>
    /// Sinks isolated 1-vertex low coastal outliers on coarse clipmap rings (&gt;= 400 m)
    /// when all four cardinal neighbours sit at the sea floor (&lt;= -9.5 m), preventing
    /// single-pixel spits or DEM outliers from creating kilometre-wide sea triangles.
    /// </summary>
    private static void SanitizeCoarseCoastalSpikes(RingSampleData data, double stepMeters)
    {
        if (stepMeters < 400.0)
            return;

        int side = data.Ring.VerticesPerSide;
        float[] heights = data.Heights;
        Vector3[] normals = data.Normals;
        bool[] active = data.VertActive;
        const float seaFloor = (float)TerrainLodMath.WaterFloorMeters;
        const float maxIsolatedHeight = 4.0f;

        for (int j = 1; j < side - 1; j++)
        {
            int row = j * side;
            for (int i = 1; i < side - 1; i++)
            {
                int idx = row + i;
                if (!active[idx])
                    continue;
                float h = heights[idx];
                if (h <= seaFloor || h > maxIsolatedHeight)
                    continue;

                if (IsSeaNeighbour(idx - 1)
                    && IsSeaNeighbour(idx + 1)
                    && IsSeaNeighbour(idx - side)
                    && IsSeaNeighbour(idx + side))
                {
                    heights[idx] = -10.0f;
                    normals[idx] = Vector3.Up;
                }
            }
        }

        bool IsSeaNeighbour(int nIdx) => !active[nIdx] || heights[nIdx] <= seaFloor;
    }

    /// <summary>
    /// Emits a clockwise terrain quad, choosing the elevation-aligned diagonal on
    /// shoreline quads so cliff/water intersections do not form sawtooth teeth.
    /// </summary>
    private static void EmitRingQuad(
        int[] indices, ref int cursor, int a, int b, int c, int d, float[] fineHeights)
    {
        float ha = fineHeights[a], hb = fineHeights[b], hc = fineHeights[c], hd = fineHeights[d];
        float minH = MathF.Min(MathF.Min(ha, hb), MathF.Min(hc, hd));
        float maxH = MathF.Max(MathF.Max(ha, hb), MathF.Max(hc, hd));
        if (minH <= -2.0f && maxH >= 0.5f && MathF.Abs(ha - hd) < MathF.Abs(hb - hc))
        {
            indices[cursor++] = a;
            indices[cursor++] = c;
            indices[cursor++] = d;
            indices[cursor++] = a;
            indices[cursor++] = d;
            indices[cursor++] = b;
            return;
        }

        indices[cursor++] = a;
        indices[cursor++] = c;
        indices[cursor++] = b;
        indices[cursor++] = b;
        indices[cursor++] = c;
        indices[cursor++] = d;
    }
}
