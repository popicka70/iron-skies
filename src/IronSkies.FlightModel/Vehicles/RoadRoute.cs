using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Turns mapped roads into vehicle routes that lie on the road surface as it is drawn.</summary>
public static class RoadRoute
{
    /// <summary>
    /// Appends one road line to a route. Uses the same drape and simplification as the near road mesh,
    /// so wheels meet the drawn surface. <paramref name="points"/> are east/north offsets.
    /// </summary>
    public static void Append(
        List<RoadEdgeSpan> route, IGroundSurface ground, float[] points, double originEast, double originNorth,
        double widthM, double liftM, double speedLimitMs)
    {
        var samples = new List<DrapedSample>();
        RoadBed.Drape(ground, points, originEast, originNorth, 0.5 * widthM, liftM, samples);
        var kept = new List<DrapedSample>();
        StructureStreamingMath.SimplifyDrapedSamples(
            samples,
            kept,
            StructureStreamingMath.CellRoadMaxSpanMeters,
            StructureStreamingMath.RoadMaxHorizErrorMeters,
            StructureStreamingMath.CellRoadMaxVertErrorMeters,
            RoadBed.MaxChordCutM);
        for (int i = 0; i + 1 < kept.Count; i++)
        {
            DrapedSample a = kept[i], b = kept[i + 1];
            route.Add(new RoadEdgeSpan(
                (ulong)(route.Count + 1), a.East, a.North, b.East, b.North, speedLimitMs,
                WidthM: widthM, StartHeightM: a.Y, EndHeightM: b.Y, StartBankM: a.Bank, EndBankM: b.Bank));
        }
    }
}
