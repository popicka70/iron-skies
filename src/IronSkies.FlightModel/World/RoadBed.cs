using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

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

    /// <summary>Crossings closer together than this share one sample.</summary>
    private const double MinSampleGapM = 0.75;

    /// <summary>
    /// Replaces <paramref name="samples"/> with the draped points of a polyline given as
    /// interleaved east/north offsets from an origin. Heights include <paramref name="lift"/>.
    /// </summary>
    public static void Drape(
        IGroundSurface ground, float[] points, double originEast, double originNorth,
        double halfWidth, double lift, List<DrapedSample> samples)
    {
        samples.Clear();
        var terrain = new DrawnTerrain();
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
                samples.Add(Section(ref terrain, ground, e0, n0, de, dn, halfWidth, along, lift));
            }

            double s = 0.0;
            while ((s = NextCrossing(e0, n0, de, dn, halfWidth, s + MinSampleGapM)) < length - MinSampleGapM)
            {
                samples.Add(Section(ref terrain, ground, e0 + de * s, n0 + dn * s, de, dn, halfWidth,
                    along + s, lift));
            }

            along += length;
            (double me, double mn, double scale) = Mitre(points, i + 2, de, dn);
            samples.Add(Section(ref terrain, ground, e0 + de * length, n0 + dn * length, me, mn,
                halfWidth * scale, along, lift));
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

    /// <summary>Height of the drawn ground at a single point.</summary>
    public static double HeightAt(IGroundSurface ground, double east, double north)
    {
        var terrain = new DrawnTerrain();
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
