using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;
using Sample = IronSkies.FlightModel.World.DrapedSample;

namespace IronSkies.Game.World;

/// <summary>
/// Side walls of roads beside and over water (spec 0070). The terrain mesh is cut back up to 6 m
/// around waterways, so roads there stand above the drawn ground, and a road over water without a
/// mapped bridge becomes a small slab bridge.
/// </summary>
public static partial class StructureNetwork
{
    private const double RoadWallStepM = 12.5;
    /// <summary>Road height above the drawn ground from which the side needs a wall.</summary>
    private const double RoadWallMinM = 0.5;
    private const double RoadWallFootM = 0.3;
    private const double RoadWallMaxM = 25.0;
    private const double RoadSlabM = 0.45;

    [ThreadStatic]
    private static List<RoadWaterCrossing>? t_waterCrossings;

    private readonly record struct RoadEdge(double East, double North, double Y, double Ground);

    private static void AddRoadWalls(NetMesh mesh, List<Sample> s, List<RoadWaterCrossing> crossings,
        in Frame frame, ITerrainSource map, double half)
    {
        IGroundSurface ground = map is CarvedTerrain carved ? carved.MeshGround : map;
        for (int side = -1; side <= 1; side += 2)
        {
            var terrain = new DrawnTerrain();
            for (int i = 0; i + 1 < s.Count; i++)
            {
                Sample a = s[i], b = s[i + 1];
                double length = b.Along - a.Along;
                if (length < 0.01)
                {
                    continue;
                }

                (double nxA, double nyA) = Normal(s, i);
                (double nxB, double nyB) = Normal(s, i + 1);
                double h = half * side;
                var outward = new Vector3((float)(nxA * side), 0.0f, (float)(-nyA * side));

                double from = a.Along;
                RoadEdge start = Edge(0.0, ref terrain);
                while (from < b.Along - 0.01)
                {
                    double to = NextWallCut(crossings, from, Math.Min(from + RoadWallStepM, b.Along), out bool wet);
                    RoadEdge end = Edge((to - a.Along) / length, ref terrain);
                    if (wet || start.Y - start.Ground > RoadWallMinM || end.Y - end.Ground > RoadWallMinM)
                    {
                        AddWall(mesh, frame, start, end, from, to, wet, outward);
                    }

                    (from, start) = (to, end);
                }

                RoadEdge Edge(double t, ref DrawnTerrain drawn)
                {
                    double e = double.Lerp(a.East + nxA * h, b.East + nxB * h, t);
                    double n = double.Lerp(a.North + nyA * h, b.North + nyB * h, t);
                    return new RoadEdge(e, n, double.Lerp(a.Y + a.Bank * side, b.Y + b.Bank * side, t),
                        drawn.HeightAt(ground, e, n) + DrawnTerrain.MeshLiftM);
                }
            }
        }
    }

    /// <summary>End of the next wall piece: water starts and ends exactly at a cut.</summary>
    private static double NextWallCut(List<RoadWaterCrossing> crossings, double from, double to, out bool wet)
    {
        wet = false;
        foreach (RoadWaterCrossing c in crossings)
        {
            if (from >= c.StartAlong - 0.01 && from < c.EndAlong - 0.01)
            {
                wet = true;
                return Math.Min(to, c.EndAlong);
            }

            if (c.StartAlong > from + 0.01)
            {
                to = Math.Min(to, c.StartAlong);
            }
        }

        return to;
    }

    private static void AddWall(NetMesh mesh, in Frame frame, in RoadEdge a, in RoadEdge b,
        double from, double to, bool wet, Vector3 outward)
    {
        // Over water only the slab shows, so the stream runs on underneath.
        double Foot(in RoadEdge p) => wet
            ? p.Y - RoadSlabM
            : Math.Clamp(p.Ground - RoadWallFootM, p.Y - RoadWallMaxM, p.Y - 0.05);
        double footA = Foot(a), footB = Foot(b);
        mesh.QuadCw(
            frame.Local(a.East, a.North, a.Y), frame.Local(a.East, a.North, footA),
            frame.Local(b.East, b.North, footB), frame.Local(b.East, b.North, b.Y),
            new Vector2((float)from, 0f), new Vector2((float)from, (float)(a.Y - footA)),
            new Vector2((float)to, (float)(b.Y - footB)), new Vector2((float)to, 0f),
            outward, PierColour);
    }
}
