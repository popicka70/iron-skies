using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Read-only query for river/lake/canal water surface elevation in theatre-local metres.
/// Returns <see langword="false"/> over dry land so bridge seating only lifts over water.
/// </summary>
public interface IWaterSurfaceProvider
{
    bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters);
}

/// <summary>
/// Engine-free, deterministic bridge deck elevation, water-clearance, span-partitioning,
/// and canonical ID calculation shared between <c>StructureNetwork</c>, <c>LandmarkKit</c>,
/// <see cref="BridgeObstacles"/>, and <c>LandmarkObstacles</c> (spec 0040).
/// </summary>
public static class BridgeGeometry
{
    public const int MaxSections = 8;

    /// <summary>High 4-bit namespace prefix for deterministic 2 km cell bridge IDs.</summary>
    public const ulong CellBridgeKeyBase = 0xB000_0000_0000_0000UL;
    public const ulong CellBridgeKeyMask = 0xF000_0000_0000_0000UL;

    [ThreadStatic]
    private static double[]? t_bedY;
    [ThreadStatic]
    private static double[]? t_waterZ;
    [ThreadStatic]
    private static bool[]? t_hasWater;

    public static bool IsCellBridgeId(ulong id) =>
        (id & CellBridgeKeyMask) == CellBridgeKeyBase;

    public static double SpanTargetMeters(StructureCell.Bridge type) => type switch
    {
        StructureCell.Bridge.StoneArch => 14.0,
        StructureCell.Bridge.Viaduct => 20.0,
        StructureCell.Bridge.Truss => 50.0,
        StructureCell.Bridge.Bascule => 30.0,
        _ => 25.0,
    };

    public static double RendererThicknessMeters(StructureCell.Bridge type) => type switch
    {
        StructureCell.Bridge.StoneArch => 0.9,
        StructureCell.Bridge.Viaduct => 1.0,
        StructureCell.Bridge.Truss => 1.0,
        _ => 1.7,
    };

    public static int ComputeVisualSpanCount(double lengthMeters, StructureCell.Bridge type) =>
        System.Math.Max(1, (int)System.Math.Round(lengthMeters / SpanTargetMeters(type)));

    /// <summary>
    /// Number of independently destructible damage sections (<c>1..8</c>) for a cell bridge.
    /// Short bridges (&lt; 35 m) have 1–2 sections; long river/viaduct bridges subdivide into up to 8.
    /// </summary>
    public static int ComputeBridgeSectionCount(double lengthMeters, StructureCell.Bridge type)
    {
        int visualSpans = ComputeVisualSpanCount(lengthMeters, type);
        if (visualSpans <= MaxSections)
        {
            return visualSpans;
        }

        return MaxSections;
    }

    /// <summary>
    /// Number of independently destructible sections (<c>1..8</c>) for a landmark bridge.
    /// Shared identically by <c>LandmarkBridgeDamObstacles</c> and <c>LandmarkKit</c>.
    /// </summary>
    public static int ComputeLandmarkBridgeSectionCount(double lengthMeters, int authoredSpans)
    {
        if (authoredSpans >= 2)
        {
            return System.Math.Clamp(authoredSpans, 2, MaxSections);
        }

        if (lengthMeters >= 180.0) return 5;
        if (lengthMeters >= 100.0) return 4;
        if (lengthMeters >= 65.0) return 3;
        if (lengthMeters >= 35.0) return 2;
        return 1;
    }

    /// <summary>
    /// Maps a visual span or deck sample fraction <paramref name="t"/> in <c>[0, 1]</c>
    /// into a discrete section index <c>[0, sectionCount - 1]</c>.
    /// </summary>
    public static int SectionIndexForFraction(double t, int sectionCount)
    {
        if (sectionCount <= 1)
        {
            return 0;
        }

        int idx = (int)DeterministicMath.Floor(DeterministicMath.Clamp(t, 0.0, 0.999999) * sectionCount);
        return System.Math.Clamp(idx, 0, sectionCount - 1);
    }

    /// <summary>
    /// Deterministic 64-bit canonical ID for a generic cell bridge line derived solely from
    /// existing v2 <c>c_X_Y.bin</c> fields (no offline bundle rebuild required; ADR-0023).
    /// </summary>
    public static ulong ComputeCellBridgeId(int cellX, int cellY, StructureCell.Line line)
    {
        const ulong fnvOffset = 14695981039346656037UL;
        const ulong fnvPrime = 1099511628211UL;
        ulong h = fnvOffset;

        static void Mix(ref ulong hash, ulong val)
        {
            hash ^= val;
            hash *= fnvPrime;
        }

        Mix(ref h, (uint)cellX);
        Mix(ref h, (uint)cellY);
        Mix(ref h, (byte)line.Kind);
        Mix(ref h, (byte)line.Bridge);
        Mix(ref h, (uint)line.Points.Length);

        if (line.Points.Length >= 4)
        {
            long sE = (long)DeterministicMath.Floor(line.Points[0] * 2.0 + 0.5);
            long sN = (long)DeterministicMath.Floor(line.Points[1] * 2.0 + 0.5);
            long eE = (long)DeterministicMath.Floor(line.Points[^2] * 2.0 + 0.5);
            long eN = (long)DeterministicMath.Floor(line.Points[^1] * 2.0 + 0.5);
            long mE = (long)DeterministicMath.Floor(line.Points[(line.Points.Length / 4) * 2] * 2.0 + 0.5);
            long mN = (long)DeterministicMath.Floor(line.Points[(line.Points.Length / 4) * 2 + 1] * 2.0 + 0.5);
            Mix(ref h, unchecked((ulong)sE));
            Mix(ref h, unchecked((ulong)sN));
            Mix(ref h, unchecked((ulong)mE));
            Mix(ref h, unchecked((ulong)mN));
            Mix(ref h, unchecked((ulong)eE));
            Mix(ref h, unchecked((ulong)eN));
        }

        return CellBridgeKeyBase | (h & ~CellBridgeKeyMask);
    }

    /// <summary>
    /// Minimum vertical clearance above river/canal water surfaces for a bridge soffit.
    /// Scales smoothly from 1.2 m on short crossings (&lt;= 25 m) to 2.4 m on major rivers (&gt;= 80 m).
    /// </summary>
    public static double MinWaterClearanceMeters(double lengthMeters) =>
        DeterministicMath.Clamp(1.2 + (lengthMeters - 25.0) * (1.2 / 55.0), 1.2, 2.4);

    /// <summary>
    /// Computes water-cleared deck elevations in-place on <paramref name="samples"/> while returning
    /// the sampled ground/riverbed elevations into <paramref name="bedOut"/> (so piers still reach
    /// the carved riverbed). Dry bridges with no water samples produce bit-identical results to pre-0040.
    /// </summary>
    public static void ComputeDeckProfile(
        List<DrapedSample> samples,
        double liftMeters,
        double thicknessMeters,
        IGroundSurface ground,
        IWaterSurfaceProvider? water,
        Span<double> bedOut)
    {
        int count = samples.Count;
        if (count < 2)
        {
            return;
        }

        EnsureScratch(count, out double[] bedY, out double[] waterZ, out bool[] hasWater);
        bool hasAnyWater = false;
        double maxWater = double.NegativeInfinity;

        for (int i = 0; i < count; i++)
        {
            DrapedSample s = samples[i];
            double g = ground.HeightAt(s.East, s.North);
            bedY[i] = g;
            if (i < bedOut.Length)
            {
                bedOut[i] = g;
            }

            if (water is not null && water.TryGetWaterSurface(s.East, s.North, out double wz)
                && double.IsFinite(wz))
            {
                hasWater[i] = true;
                waterZ[i] = wz;
                hasAnyWater = true;
                if (wz > maxWater)
                {
                    maxWater = wz;
                }
            }
            else
            {
                hasWater[i] = false;
                waterZ[i] = 0.0;
            }
        }

        double length = samples[count - 1].Along;
        if (length <= 1e-6)
        {
            return;
        }

        double startY = bedY[0] + liftMeters;
        double endY = bedY[count - 1] + liftMeters;

        if (hasAnyWater)
        {
            double clearance = MinWaterClearanceMeters(length);
            if (hasWater[0])
            {
                startY = DeterministicMath.Max(startY, waterZ[0] + thicknessMeters + clearance);
            }
            else
            {
                double bankFloor = maxWater + thicknessMeters * 0.5 + 0.6;
                if (startY < bankFloor)
                {
                    startY = bankFloor;
                }
            }

            if (hasWater[count - 1])
            {
                endY = DeterministicMath.Max(endY, waterZ[count - 1] + thicknessMeters + clearance);
            }
            else
            {
                double bankFloor = maxWater + thicknessMeters * 0.5 + 0.6;
                if (endY < bankFloor)
                {
                    endY = bankFloor;
                }
            }

            // Lift endpoints if shoreline water samples near either abutment (t <= 0.15 or t >= 0.85)
            // still sit above the linear deck chord.
            for (int i = 0; i < count; i++)
            {
                if (!hasWater[i])
                {
                    continue;
                }

                double t = samples[i].Along / length;
                double req = waterZ[i] + thicknessMeters + clearance;
                double chord = startY + (endY - startY) * t;
                if (chord < req)
                {
                    if (t <= 0.15)
                    {
                        startY = DeterministicMath.Max(startY, req + (req - endY) * (t / System.Math.Max(1.0 - t, 0.5)));
                    }
                    else if (t >= 0.85)
                    {
                        endY = DeterministicMath.Max(endY, req + (req - startY) * ((1.0 - t) / System.Math.Max(t, 0.5)));
                    }
                }
            }

            double raise = 0.0;
            for (int i = 0; i < count; i++)
            {
                double t = samples[i].Along / length;
                double chord = startY + (endY - startY) * t;
                double groundReq = bedY[i] + 1.0;
                if (groundReq > chord)
                {
                    raise = DeterministicMath.Max(raise, groundReq - chord);
                }

                if (hasWater[i])
                {
                    double waterReq = waterZ[i] + thicknessMeters + clearance;
                    if (waterReq > chord)
                    {
                        double sinT = DeterministicMath.Max(
                            DeterministicMath.Sin(DeterministicMath.Pi * t), 0.35);
                        raise = DeterministicMath.Max(raise, (waterReq - chord) / sinT);
                    }
                }
            }

            for (int i = 0; i < count; i++)
            {
                DrapedSample sample = samples[i];
                double t = sample.Along / length;
                double y = startY + (endY - startY) * t
                    + raise * DeterministicMath.Sin(DeterministicMath.Pi * t);
                if (hasWater[i])
                {
                    double hardFloor = waterZ[i] + thicknessMeters + clearance;
                    if (y < hardFloor)
                    {
                        y = hardFloor;
                    }
                }

                samples[i] = sample with { Y = y };
            }
        }
        else
        {
            double raise = 0.0;
            for (int i = 0; i < count; i++)
            {
                double chord = startY + (endY - startY) * samples[i].Along / length;
                raise = DeterministicMath.Max(raise, bedY[i] + 1.0 - chord);
            }

            for (int i = 0; i < count; i++)
            {
                DrapedSample sample = samples[i];
                double t = sample.Along / length;
                samples[i] = sample with
                {
                    Y = startY + (endY - startY) * t
                        + raise * DeterministicMath.Sin(DeterministicMath.Pi * t),
                };
            }
        }
    }

    /// <summary>
    /// Computes water-cleared abutment heights and mid-span arch hump for straight landmark
    /// bridges (<c>bridge_bascule</c>, <c>bridge_arch</c>). Matches <see cref="ComputeDeckProfile"/>.
    /// </summary>
    public static void ComputeStraightDeckParameters(
        double westEast,
        double westNorth,
        double eastEast,
        double eastNorth,
        double liftMeters,
        double thicknessMeters,
        Func<double, double, double> ground,
        Func<double, double, double?>? water,
        out double deckWest,
        out double deckEast,
        out double raiseMeters)
    {
        double dx = eastEast - westEast;
        double dn = eastNorth - westNorth;
        double length = DeterministicMath.Sqrt(dx * dx + dn * dn);
        deckWest = ground(westEast, westNorth) + liftMeters;
        deckEast = ground(eastEast, eastNorth) + liftMeters;
        raiseMeters = 0.0;

        if (length <= 1e-6)
        {
            return;
        }

        const int checks = 12;
        bool hasAnyWater = false;
        double maxWater = double.NegativeInfinity;
        Span<double> waterZ = stackalloc double[checks + 1];
        Span<bool> hasWater = stackalloc bool[checks + 1];
        Span<double> bedY = stackalloc double[checks + 1];

        for (int i = 0; i <= checks; i++)
        {
            double t = (double)i / checks;
            double e = westEast + dx * t;
            double n = westNorth + dn * t;
            bedY[i] = ground(e, n);
            double? wz = water?.Invoke(e, n);
            if (wz is double w && double.IsFinite(w))
            {
                hasWater[i] = true;
                waterZ[i] = w;
                hasAnyWater = true;
                if (w > maxWater)
                {
                    maxWater = w;
                }
            }
        }

        if (!hasAnyWater)
        {
            for (int i = 0; i <= checks; i++)
            {
                double t = (double)i / checks;
                double chord = deckWest + (deckEast - deckWest) * t;
                raiseMeters = DeterministicMath.Max(raiseMeters, bedY[i] + 1.0 - chord);
            }
            return;
        }

        double clearance = MinWaterClearanceMeters(length);
        if (hasWater[0])
        {
            deckWest = DeterministicMath.Max(deckWest, waterZ[0] + thicknessMeters + clearance);
        }
        else
        {
            double bankFloor = maxWater + thicknessMeters * 0.5 + 0.6;
            if (deckWest < bankFloor)
            {
                deckWest = bankFloor;
            }
        }

        if (hasWater[checks])
        {
            deckEast = DeterministicMath.Max(deckEast, waterZ[checks] + thicknessMeters + clearance);
        }
        else
        {
            double bankFloor = maxWater + thicknessMeters * 0.5 + 0.6;
            if (deckEast < bankFloor)
            {
                deckEast = bankFloor;
            }
        }

        for (int i = 0; i <= checks; i++)
        {
            if (!hasWater[i])
            {
                continue;
            }

            double t = (double)i / checks;
            double req = waterZ[i] + thicknessMeters + clearance;
            double chord = deckWest + (deckEast - deckWest) * t;
            if (chord < req)
            {
                if (t <= 0.17)
                {
                    deckWest = DeterministicMath.Max(deckWest, req);
                }
                else if (t >= 0.83)
                {
                    deckEast = DeterministicMath.Max(deckEast, req);
                }
            }
        }

        for (int i = 0; i <= checks; i++)
        {
            double t = (double)i / checks;
            double chord = deckWest + (deckEast - deckWest) * t;
            double groundReq = bedY[i] + 1.0;
            if (groundReq > chord)
            {
                raiseMeters = DeterministicMath.Max(raiseMeters, groundReq - chord);
            }

            if (hasWater[i])
            {
                double waterReq = waterZ[i] + thicknessMeters + clearance;
                if (waterReq > chord)
                {
                    double sinT = DeterministicMath.Max(
                        DeterministicMath.Sin(DeterministicMath.Pi * t), 0.35);
                    raiseMeters = DeterministicMath.Max(raiseMeters, (waterReq - chord) / sinT);
                }
            }
        }
    }

    private static void EnsureScratch(int count, out double[] bedY, out double[] waterZ, out bool[] hasWater)
    {
        bedY = t_bedY ??= new double[System.Math.Max(count, 128)];
        waterZ = t_waterZ ??= new double[System.Math.Max(count, 128)];
        hasWater = t_hasWater ??= new bool[System.Math.Max(count, 128)];
        if (bedY.Length < count)
        {
            int cap = System.Math.Max(count, bedY.Length * 2);
            bedY = t_bedY = new double[cap];
            waterZ = t_waterZ = new double[cap];
            hasWater = t_hasWater = new bool[cap];
        }
    }

    /// <summary>
    /// Zero-allocation exact evaluation of a rendered bridge's top deck elevation at normalized
    /// span fraction <paramref name="t"/> in <c>[0, 1]</c>, matching
    /// <see cref="ComputeDeckProfile"/> plus <c>StructureNetwork.RaiseEndsToApproach</c>
    /// (Spec 0072 / ADR-0032 / ADR-0033). Strictly <c>double</c> and <see cref="DeterministicMath"/>.
    /// </summary>
    public static double SampleBridgeDeckTopElevation(
        double t,
        double queryEastM,
        double queryNorthM,
        double lengthMeters,
        double liftMeters,
        double thicknessMeters,
        bool isRail,
        ReadOnlySpan<double> sampleEastM,
        ReadOnlySpan<double> sampleNorthM,
        ReadOnlySpan<double> sampleAlongM,
        IGroundSurface ground,
        IWaterSurfaceProvider? water)
    {
        int count = sampleEastM.Length;
        if (count < 2 || lengthMeters <= 1e-6)
        {
            return ground.HeightAt(queryEastM, queryNorthM) + liftMeters;
        }

        double clampedT = DeterministicMath.Clamp(t, 0.0, 1.0);
        Span<double> bedY = stackalloc double[count];
        Span<double> waterZ = stackalloc double[count];
        Span<bool> hasWater = stackalloc bool[count];
        bool hasAnyWater = false;
        double maxWater = double.NegativeInfinity;

        for (int i = 0; i < count; i++)
        {
            double g = ground.HeightAt(sampleEastM[i], sampleNorthM[i]);
            bedY[i] = g;
            if (water is not null
                && water.TryGetWaterSurface(sampleEastM[i], sampleNorthM[i], out double wz)
                && double.IsFinite(wz))
            {
                hasWater[i] = true;
                waterZ[i] = wz;
                hasAnyWater = true;
                if (wz > maxWater)
                {
                    maxWater = wz;
                }
            }
        }

        double startY = bedY[0] + liftMeters;
        double endY = bedY[count - 1] + liftMeters;
        double clearance = MinWaterClearanceMeters(lengthMeters);
        double raise = 0.0;

        if (hasAnyWater)
        {
            if (hasWater[0])
            {
                startY = DeterministicMath.Max(startY, waterZ[0] + thicknessMeters + clearance);
            }
            else
            {
                double bankFloor = maxWater + thicknessMeters * 0.5 + 0.6;
                if (startY < bankFloor) startY = bankFloor;
            }

            if (hasWater[count - 1])
            {
                endY = DeterministicMath.Max(endY, waterZ[count - 1] + thicknessMeters + clearance);
            }
            else
            {
                double bankFloor = maxWater + thicknessMeters * 0.5 + 0.6;
                if (endY < bankFloor) endY = bankFloor;
            }

            for (int i = 0; i < count; i++)
            {
                if (!hasWater[i]) continue;
                double si = sampleAlongM[i] / lengthMeters;
                double req = waterZ[i] + thicknessMeters + clearance;
                double chord = startY + (endY - startY) * si;
                if (chord < req)
                {
                    if (si <= 0.15)
                    {
                        startY = DeterministicMath.Max(startY, req + (req - endY) * (si / DeterministicMath.Max(1.0 - si, 0.5)));
                    }
                    else if (si >= 0.85)
                    {
                        endY = DeterministicMath.Max(endY, req + (req - startY) * ((1.0 - si) / DeterministicMath.Max(si, 0.5)));
                    }
                }
            }

            for (int i = 0; i < count; i++)
            {
                double si = sampleAlongM[i] / lengthMeters;
                double chord = startY + (endY - startY) * si;
                double groundReq = bedY[i] + 1.0;
                if (groundReq > chord)
                {
                    raise = DeterministicMath.Max(raise, groundReq - chord);
                }

                if (hasWater[i])
                {
                    double waterReq = waterZ[i] + thicknessMeters + clearance;
                    if (waterReq > chord)
                    {
                        double sinT = DeterministicMath.Max(DeterministicMath.Sin(DeterministicMath.Pi * si), 0.35);
                        raise = DeterministicMath.Max(raise, (waterReq - chord) / sinT);
                    }
                }
            }
        }
        else
        {
            for (int i = 0; i < count; i++)
            {
                double si = sampleAlongM[i] / lengthMeters;
                double chord = startY + (endY - startY) * si;
                raise = DeterministicMath.Max(raise, bedY[i] + 1.0 - chord);
            }
        }

        double y = startY + (endY - startY) * clampedT
            + raise * DeterministicMath.Sin(DeterministicMath.Pi * clampedT);
        if (hasAnyWater
            && water is not null
            && water.TryGetWaterSurface(queryEastM, queryNorthM, out double qWater)
            && double.IsFinite(qWater))
        {
            double hardFloor = qWater + thicknessMeters + clearance;
            if (y < hardFloor)
            {
                y = hardFloor;
            }
        }

        // Match StructureNetwork.RaiseEndsToApproach so deck transitions meet RailBed/RoadBed seamlessly.
        double y0 = startY;
        if (hasWater[0]) y0 = DeterministicMath.Max(y0, waterZ[0] + thicknessMeters + clearance);
        double y1 = endY;
        if (hasWater[count - 1]) y1 = DeterministicMath.Max(y1, waterZ[count - 1] + thicknessMeters + clearance);

        double approachStart = liftMeters + (isRail
            ? RailBed.OnDryGround.HeightAt(ground, sampleEastM[0], sampleNorthM[0])
            : RoadBed.HeightAt(ground, sampleEastM[0], sampleNorthM[0]));
        double approachEnd = liftMeters + (isRail
            ? RailBed.OnDryGround.HeightAt(ground, sampleEastM[count - 1], sampleNorthM[count - 1])
            : RoadBed.HeightAt(ground, sampleEastM[count - 1], sampleNorthM[count - 1]));
        double raiseStart = DeterministicMath.Max(approachStart - y0, 0.0);
        double raiseEnd = DeterministicMath.Max(approachEnd - y1, 0.0);
        y += raiseStart * (1.0 - clampedT) + raiseEnd * clampedT;

        return y;
    }
}
