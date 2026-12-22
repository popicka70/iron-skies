using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Stretch of a road over water that has no mapped bridge.</summary>
public readonly record struct RoadWaterCrossing(double StartAlong, double EndAlong, double WaterM);

/// <summary>
/// Lays a road on the drawn terrain (spec 0070). A road has no embankment to hide a gap, so unlike
/// <see cref="RailBed"/> it leans with the ground: each edge follows the triangles under it, and the
/// whole section rises only where a ridge runs between the edges. Samples sit where an edge or the
/// centre line crosses a triangle edge, so the straight pieces between them match the flat triangles.
/// </summary>
public static class RoadBed
{
    /// <summary>A simplified road chord may cut at most this far into the draped samples.</summary>
    public const double MaxChordCutM = 0.04;

    /// <summary>Road surface above the water where the map has no bridge: a small slab bridge.</summary>
    public const double WaterClearanceM = 0.9;

    /// <summary>Steepest ramp up to such a crossing.</summary>
    public const double WaterRampGrade = 0.10;

    /// <summary>Spacing of the search for water between samples; narrower brooks may be missed.</summary>
    private const double WaterProbeM = 4.0;

    [ThreadStatic]
    private static List<double>? t_floors;

    /// <summary>Crossings closer together than this share one sample.</summary>
    private const double MinSampleGapM = 0.75;

    /// <summary>
    /// Replaces <paramref name="samples"/> with the draped points of a polyline given as
    /// interleaved east/north offsets from an origin. Heights include <paramref name="lift"/>.
    /// Returns true when mapped water lies on or beside the road.
    /// </summary>
    public static bool Drape(
        IGroundSurface ground, float[] points, double originEast, double originNorth,
        double halfWidth, double lift, List<DrapedSample> samples,
        List<RoadWaterCrossing>? crossings = null)
    {
        samples.Clear();
        crossings?.Clear();
        List<double> floors = t_floors ??= new List<double>(256);
        floors.Clear();
        IMappedWater? water = WaterNear(ground as IMappedWater, points, originEast, originNorth, halfWidth);
        var terrain = new DrawnTerrain { Water = water };
        double along = 0.0;
        for (int i = 0; i + 3 < points.Length; i += 2)
        {
            double e0 = originEast + points[i], n0 = originNorth + points[i + 1];
            double de = originEast + points[i + 2] - e0, dn = originNorth + points[i + 3] - n0;
            double length = DeterministicMath.Sqrt(de * de + dn * dn);
            if (length < 0.05)
            {
                continue;
            }

            de /= length;
            dn /= length;
            if (samples.Count == 0)
            {
                Add(ref terrain, ground, e0, n0, de, dn, halfWidth, along, lift, samples, floors);
            }

            double s = 0.0;
            while (s < length)
            {
                double next = NextCrossing(e0, n0, de, dn, halfWidth, s + MinSampleGapM);
                bool last = next >= length - MinSampleGapM;
                next = last ? length : next;
                if (water is not null)
                {
                    for (double p = s + WaterProbeM; p < next - MinSampleGapM; p += WaterProbeM)
                    {
                        if (water.TryGetMappedWater(e0 + de * p, n0 + dn * p, out _))
                        {
                            Add(ref terrain, ground, e0 + de * p, n0 + dn * p, de, dn, halfWidth,
                                along + p, lift, samples, floors);
                        }
                    }
                }

                if (!last)
                {
                    Add(ref terrain, ground, e0 + de * next, n0 + dn * next, de, dn, halfWidth,
                        along + next, lift, samples, floors);
                }

                s = next;
            }

            along += length;
            (double me, double mn, double scale) = Mitre(points, i + 2, de, dn);
            Add(ref terrain, ground, e0 + de * length, n0 + dn * length, me, mn,
                halfWidth * scale, along, lift, samples, floors);
        }

        if (water is null)
        {
            return false;
        }

        RaiseOverWater(samples, floors, lift, crossings);
        return true;
    }

    /// <summary>Most roads are nowhere near water; one test per line saves several per sample.</summary>
    private static IMappedWater? WaterNear(
        IMappedWater? water, float[] points, double originEast, double originNorth, double halfWidth)
    {
        if (water is null || points.Length < 4)
        {
            return null;
        }

        double minE = points[0], maxE = minE, minN = points[1], maxN = minN;
        for (int i = 2; i + 1 < points.Length; i += 2)
        {
            minE = DeterministicMath.Min(minE, points[i]);
            maxE = DeterministicMath.Max(maxE, points[i]);
            minN = DeterministicMath.Min(minN, points[i + 1]);
            maxN = DeterministicMath.Max(maxN, points[i + 1]);
        }

        // Mitred edges widen at most twice, and a lattice corner is at most one cell away.
        double reach = DrawnTerrain.LatticeM + 2.0 * halfWidth;
        return water.MayHoldMappedWater(originEast + minE - reach, originNorth + minN - reach,
            originEast + maxE + reach, originNorth + maxN + reach) ? water : null;
    }

    private static void Add(
        ref DrawnTerrain terrain, IGroundSurface ground, double east, double north,
        double de, double dn, double half, double along, double lift,
        List<DrapedSample> samples, List<double> floors)
    {
        samples.Add(Section(ref terrain, ground, east, north, de, dn, half, along, lift));
        double water = double.NegativeInfinity;
        if (terrain.Water is not null)
        {
            for (int side = -1; side <= 1; side++)
            {
                if (terrain.Water.TryGetMappedWater(
                        east - dn * half * side, north + de * half * side, out double w))
                {
                    water = DeterministicMath.Max(water, w);
                }
            }
        }

        floors.Add(water);
    }

    /// <summary>Keeps the road clear of the water and ramps down to the banks on both sides.</summary>
    private static void RaiseOverWater(
        List<DrapedSample> samples, List<double> floors, double lift, List<RoadWaterCrossing>? crossings)
    {
        double need = double.NegativeInfinity;
        for (int i = 0; i < samples.Count; i++)
        {
            Ramp(samples, floors, i, i > 0 ? samples[i].Along - samples[i - 1].Along : 0.0, lift, ref need);
            if (crossings is null || double.IsNegativeInfinity(floors[i]))
            {
                continue;
            }

            if (i > 0 && !double.IsNegativeInfinity(floors[i - 1]))
            {
                RoadWaterCrossing open = crossings[^1];
                crossings[^1] = open with
                {
                    EndAlong = samples[i].Along, WaterM = DeterministicMath.Min(open.WaterM, floors[i]),
                };
            }
            else
            {
                crossings.Add(new RoadWaterCrossing(samples[i].Along, samples[i].Along, floors[i]));
            }
        }

        need = double.NegativeInfinity;
        for (int i = samples.Count - 1; i >= 0; i--)
        {
            Ramp(samples, floors, i, i + 1 < samples.Count ? samples[i + 1].Along - samples[i].Along : 0.0,
                lift, ref need);
        }
    }

    private static void Ramp(
        List<DrapedSample> samples, List<double> floors, int i, double step, double lift, ref double need)
    {
        DrapedSample s = samples[i];
        need -= WaterRampGrade * step;
        need = DeterministicMath.Max(need,
            floors[i] + WaterClearanceM + lift + DeterministicMath.Abs(s.Bank));
        if (need > s.Y)
        {
            samples[i] = s with { Y = need };
        }
    }

    /// <summary>Direction and widening of the section at a bend, as the ribbon mesh joins it.</summary>
    private static (double East, double North, double Scale) Mitre(
        float[] points, int joint, double de, double dn)
    {
        for (int k = joint; k + 3 < points.Length; k += 2)
        {
            double qe = (double)points[k + 2] - points[k], qn = (double)points[k + 3] - points[k + 1];
            double length = DeterministicMath.Sqrt(qe * qe + qn * qn);
            if (length < 0.05)
            {
                continue;
            }

            double ae = de + qe / length, an = dn + qn / length;
            double sum = DeterministicMath.Sqrt(ae * ae + an * an);
            if (sum < 1e-6)
            {
                break;
            }

            ae /= sum;
            an /= sum;
            return (ae, an, 1.0 / DeterministicMath.Max(ae * de + an * dn, 0.5));
        }

        return (de, dn, 1.0);
    }

    /// <summary>Height of the drawn ground at a single point; water counts at its surface.</summary>
    public static double HeightAt(IGroundSurface ground, double east, double north)
    {
        var terrain = new DrawnTerrain { Water = ground as IMappedWater };
        return terrain.HeightAt(ground, east, north);
    }

    private static DrapedSample Section(
        ref DrawnTerrain terrain, IGroundSurface ground, double east, double north,
        double de, double dn, double half, double along, double lift)
    {
        double ne = -dn * half, nn = de * half;
        double left = terrain.HeightAt(ground, east + ne, north + nn);
        double right = terrain.HeightAt(ground, east - ne, north - nn);
        double middle = 0.5 * (left + right);
        double bank = 0.5 * (left - right);
        double ridge = terrain.HeightAt(ground, east, north) - middle;
        ridge = DeterministicMath.Max(ridge,
            terrain.HeightAt(ground, east + ne * 0.5, north + nn * 0.5) - (middle + bank * 0.5));
        ridge = DeterministicMath.Max(ridge,
            terrain.HeightAt(ground, east - ne * 0.5, north - nn * 0.5) - (middle - bank * 0.5));
        return new DrapedSample(east, north, along,
            middle + DeterministicMath.Max(ridge, 0.0) + lift, bank);
    }

    /// <summary>Next distance along the segment, from <paramref name="from"/> on, where any of the
    /// three road lines meets a lattice line or a triangle diagonal.</summary>
    private static double NextCrossing(
        double e0, double n0, double de, double dn, double half, double from)
    {
        double best = double.PositiveInfinity;
        for (int side = -1; side <= 1; side++)
        {
            double e = e0 - dn * half * side, n = n0 + de * half * side;
            best = DeterministicMath.Min(best, NextMultiple(e, de, from));
            best = DeterministicMath.Min(best, NextMultiple(n, dn, from));
            best = DeterministicMath.Min(best, NextMultiple(e + n, de + dn, from));
        }

        return best;
    }

    /// <summary>First s >= from where start + rate * s is a multiple of the lattice.</summary>
    private static double NextMultiple(double start, double rate, double from)
    {
        if (DeterministicMath.Abs(rate) < 1e-6)
        {
            return double.PositiveInfinity;
        }

        double cell = (start + rate * from) / DrawnTerrain.LatticeM;
        double line = rate > 0.0
            ? -DeterministicMath.Floor(-cell)
            : DeterministicMath.Floor(cell);
        return DeterministicMath.Max((line * DrawnTerrain.LatticeM - start) / rate, from);
    }
}
