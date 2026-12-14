using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Deterministic 25 m grid contour for a dam's impounded upstream reservoir (spec 0040).
/// Used for restored reservoirs (<c>barrage-de-vezins</c>, <c>barrage-de-la-roche-qui-boit</c>),
/// upstream dry-gap sealing, flood drawdown, and aircraft water-contact queries.
/// </summary>
public sealed class ReservoirGrid
{
    public const double DefaultCellSizeM = 25.0;
    private const int MaxGridDim = 820;

    private static readonly int[] s_dCol = { 1, -1, 0, 0 };
    private static readonly int[] s_dRow = { 0, 0, 1, -1 };

    private readonly byte[] _wet;

    public string DamId { get; }
    public double WaterLevelM { get; }
    public double ValleyFloorM { get; }
    public double OriginEastM { get; }
    public double OriginNorthM { get; }
    public double CellSizeM { get; }
    public int Width { get; }
    public int Height { get; }
    public int WetCellCount { get; }

    public double MinEastM => OriginEastM;
    public double MinNorthM => OriginNorthM;
    public double MaxEastM => OriginEastM + Width * CellSizeM;
    public double MaxNorthM => OriginNorthM + Height * CellSizeM;

    public ReadOnlySpan<byte> Cells => _wet;

    private ReservoirGrid(
        string damId,
        double waterLevelM,
        double valleyFloorM,
        double originEastM,
        double originNorthM,
        double cellSizeM,
        int width,
        int height,
        byte[] wet,
        int wetCellCount)
    {
        DamId = damId;
        WaterLevelM = waterLevelM;
        ValleyFloorM = valleyFloorM;
        OriginEastM = originEastM;
        OriginNorthM = originNorthM;
        CellSizeM = cellSizeM;
        Width = width;
        Height = height;
        _wet = wet;
        WetCellCount = wetCellCount;
    }

    /// <summary>
    /// Computes an upstream flooded basin contour by BFS from near the dam's upstream face,
    /// strictly bounded behind the wall tangent plane so water never leaks downstream.
    /// </summary>
    public static ReservoirGrid BuildContour(
        DamConfig config,
        Func<double, double, double> terrainHeightAt,
        double wallEastM,
        double wallNorthM,
        double upstreamDirEast,
        double upstreamDirNorth,
        double cellSizeM = DefaultCellSizeM)
    {
        ArgumentNullException.ThrowIfNull(config);
        ArgumentNullException.ThrowIfNull(terrainHeightAt);

        double uLen = DeterministicMath.Sqrt(upstreamDirEast * upstreamDirEast + upstreamDirNorth * upstreamDirNorth);
        if (uLen <= 1e-6)
        {
            upstreamDirEast = 0.0;
            upstreamDirNorth = 1.0;
        }
        else
        {
            upstreamDirEast /= uLen;
            upstreamDirNorth /= uLen;
        }

        double maxRadius = config.ReservoirMaxRadiusM;
        double span = maxRadius * 2.0 + cellSizeM * 2.0;
        int dim = System.Math.Clamp((int)(-DeterministicMath.Floor(-(span / cellSizeM))), 8, MaxGridDim);
        double actualCellSize = span / dim;
        double originE = wallEastM - span * 0.5;
        double originN = wallNorthM - span * 0.5;
        var wet = new byte[dim * dim];
        var visited = new bool[dim * dim];

        // Pick lowest point 15..110 m upstream of wall centre as deterministic valley seed.
        double bestSeedZ = double.MaxValue;
        double seedE = wallEastM + upstreamDirEast * 40.0;
        double seedN = wallNorthM + upstreamDirNorth * 40.0;
        double perpE = -upstreamDirNorth;
        double perpN = upstreamDirEast;
        for (int a = 15; a <= 110; a += 15)
        {
            for (int l = -60; l <= 60; l += 20)
            {
                double te = wallEastM + upstreamDirEast * a + perpE * l;
                double tn = wallNorthM + upstreamDirNorth * a + perpN * l;
                double z = terrainHeightAt(te, tn);
                if (z < bestSeedZ)
                {
                    bestSeedZ = z;
                    seedE = te;
                    seedN = tn;
                }
            }
        }

        int seedCol = System.Math.Clamp((int)DeterministicMath.Floor((seedE - originE) / actualCellSize), 0, dim - 1);
        int seedRow = System.Math.Clamp((int)DeterministicMath.Floor((seedN - originN) / actualCellSize), 0, dim - 1);
        double maxElev = config.ReservoirWaterLevelM + 0.35;
        double maxRadiusSq = maxRadius * maxRadius;
        double gapSealM = System.Math.Max(15.0, config.UpstreamGapSealM);

        var queue = new Queue<int>(2048);
        int seedIdx = seedRow * dim + seedCol;
        queue.Enqueue(seedIdx);
        visited[seedIdx] = true;
        int wetCount = 0;
        double valleyFloor = bestSeedZ;

        while (queue.Count > 0)
        {
            int idx = queue.Dequeue();
            int row = idx / dim;
            int col = idx % dim;
            double cellE = originE + (col + 0.5) * actualCellSize;
            double cellN = originN + (row + 0.5) * actualCellSize;
            double de = cellE - wallEastM;
            double dn = cellN - wallNorthM;
            double distSq = de * de + dn * dn;
            if (distSq > maxRadiusSq)
            {
                continue;
            }

            // Upstream half-plane check (allow -1 m tolerance so water kisses the upstream masonry).
            double alongUp = de * upstreamDirEast + dn * upstreamDirNorth;
            if (alongUp < -1.0)
            {
                continue;
            }

            if (!config.NeedsSyntheticReservoir && alongUp > gapSealM)
            {
                continue;
            }

            double z = terrainHeightAt(cellE, cellN);
            if (!double.IsFinite(z) || z > maxElev)
            {
                continue;
            }

            if (z < valleyFloor)
            {
                valleyFloor = z;
            }

            wet[idx] = z <= config.ReservoirWaterLevelM - 2.0 ? (byte)2 : (byte)1;
            wetCount++;

            for (int k = 0; k < 4; k++)
            {
                int nc = col + s_dCol[k];
                int nr = row + s_dRow[k];
                if ((uint)nc >= (uint)dim || (uint)nr >= (uint)dim)
                {
                    continue;
                }

                int nIdx = nr * dim + nc;
                if (!visited[nIdx])
                {
                    visited[nIdx] = true;
                    queue.Enqueue(nIdx);
                }
            }
        }

        // If seed sat above water level on coarse test heightfields, seed immediately upstream strip.
        if (wetCount == 0)
        {
            wet[seedIdx] = 2;
            wetCount = 1;
            valleyFloor = System.Math.Min(bestSeedZ, config.ReservoirWaterLevelM - 4.0);
        }

        return new ReservoirGrid(
            config.Id,
            config.ReservoirWaterLevelM,
            valleyFloor,
            originE,
            originN,
            actualCellSize,
            dim,
            dim,
            wet,
            wetCount);
    }

    public bool ContainsCell(int col, int row) =>
        (uint)col < (uint)Width && (uint)row < (uint)Height && _wet[row * Width + col] > 0;

    /// <summary>Zero-allocation O(1) query for restored reservoir or gap-seal surface elevation.</summary>
    public bool TryGetWaterLevel(double eastMeters, double northMeters, double drawdownMeters, out double waterLevelMeters)
    {
        int col = (int)DeterministicMath.Floor((eastMeters - OriginEastM) / CellSizeM);
        int row = (int)DeterministicMath.Floor((northMeters - OriginNorthM) / CellSizeM);
        if ((uint)col >= (uint)Width || (uint)row >= (uint)Height || _wet[row * Width + col] == 0)
        {
            waterLevelMeters = 0.0;
            return false;
        }

        double current = WaterLevelM - System.Math.Max(0.0, drawdownMeters);
        if (current <= ValleyFloorM + 0.25)
        {
            waterLevelMeters = 0.0;
            return false;
        }

        waterLevelMeters = current;
        return true;
    }
}

public readonly record struct FloodCrossSection(
    double DistanceAlongM,
    double CenterEast,
    double CenterNorth,
    double DirEast,
    double DirNorth,
    double ThalwegElevationM,
    double LeftHalfWidthM,
    double RightHalfWidthM);

/// <summary>
/// Precomputed downstream valley centerline (thalweg) with gorge/floodplain half-widths
/// along a dam's spill path (spec 0040). Zero allocations during runtime flood evaluation.
/// </summary>
public sealed class FloodChannel
{
    public const double StepMeters = 40.0;
    private const double ProbeMaxHalfWidthM = 600.0;
    private const double ProbeStepM = 20.0;

    private readonly FloodCrossSection[] _sections;
    public double MinEastM { get; }
    public double MinNorthM { get; }
    public double MaxEastM { get; }
    public double MaxNorthM { get; }

    public string DamId { get; }
    public double ReservoirWaterLevelM { get; }
    public double ReservoirVolumeM3 { get; }
    public double MaxLengthM { get; }
    public double PeakSpeedMps { get; }
    public IReadOnlyList<FloodCrossSection> Sections => _sections;

    private FloodChannel(
        string damId,
        double reservoirWaterLevelM,
        double reservoirVolumeM3,
        double maxLengthM,
        double peakSpeedMps,
        FloodCrossSection[] sections)
    {
        DamId = damId;
        ReservoirWaterLevelM = reservoirWaterLevelM;
        ReservoirVolumeM3 = reservoirVolumeM3;
        MaxLengthM = maxLengthM;
        PeakSpeedMps = peakSpeedMps;
        _sections = sections;

        double minE = double.MaxValue, minN = double.MaxValue;
        double maxE = double.MinValue, maxN = double.MinValue;
        for (int i = 0; i < sections.Length; i++)
        {
            FloodCrossSection s = sections[i];
            double margin = System.Math.Max(s.LeftHalfWidthM, s.RightHalfWidthM) + 25.0;
            minE = System.Math.Min(minE, s.CenterEast - margin);
            minN = System.Math.Min(minN, s.CenterNorth - margin);
            maxE = System.Math.Max(maxE, s.CenterEast + margin);
            maxN = System.Math.Max(maxN, s.CenterNorth + margin);
        }

        MinEastM = minE;
        MinNorthM = minN;
        MaxEastM = maxE;
        MaxNorthM = maxN;
    }

    public static FloodChannel TraceValley(
        DamConfig config,
        Func<double, double, double> terrainHeightAt,
        double wallEastM,
        double wallNorthM,
        double downstreamDirEast,
        double downstreamDirNorth)
    {
        ArgumentNullException.ThrowIfNull(config);
        ArgumentNullException.ThrowIfNull(terrainHeightAt);

        double len = DeterministicMath.Sqrt(downstreamDirEast * downstreamDirEast + downstreamDirNorth * downstreamDirNorth);
        double dirE = len > 1e-6 ? downstreamDirEast / len : 0.0;
        double dirN = len > 1e-6 ? downstreamDirNorth / len : -1.0;

        int maxSteps = System.Math.Max(4, (int)DeterministicMath.Floor(config.FloodMaxLengthM / StepMeters));
        var list = new List<FloodCrossSection>(maxSteps + 1);

        double curE = wallEastM + dirE * 25.0;
        double curN = wallNorthM + dirN * 25.0;
        double prevE = curE;
        double prevN = curN;
        double totalDist = 0.0;
        double prevThalweg = terrainHeightAt(curE, curN);

        for (int step = 0; step <= maxSteps; step++)
        {
            double z = terrainHeightAt(curE, curN);
            // Smooth noise/bumps along thalweg so local ridges do not make flood height negative.
            double thalweg = step == 0 ? z : System.Math.Min(prevThalweg + 0.5, z);
            if (z < prevThalweg)
            {
                thalweg = z;
            }
            prevThalweg = thalweg;

            MeasureWidths(terrainHeightAt, curE, curN, dirE, dirN, thalweg, out double leftW, out double rightW);
            list.Add(new FloodCrossSection(totalDist, curE, curN, dirE, dirN, thalweg, leftW, rightW));

            if (step == maxSteps)
            {
                break;
            }

            // Look ahead +/- 55 degrees in 11-degree steps, weighted by inertia to prevent loops.
            double bestScore = double.MaxValue;
            double bestDirE = dirE;
            double bestDirN = dirN;
            double baseAngle = DeterministicMath.Atan2(dirN, dirE);
            for (int k = -5; k <= 5; k++)
            {
                double ang = baseAngle + k * (11.0 * DeterministicMath.DegToRad);
                double candE = DeterministicMath.Cos(ang);
                double candN = DeterministicMath.Sin(ang);
                double p1E = curE + candE * StepMeters;
                double p1N = curN + candN * StepMeters;
                double p2E = curE + candE * (StepMeters * 2.0);
                double p2N = curN + candN * (StepMeters * 2.0);
                double zAhead = terrainHeightAt(p1E, p1N) * 0.6 + terrainHeightAt(p2E, p2N) * 0.4;
                double turnPenalty = System.Math.Abs(k) * 0.25;
                double score = zAhead + turnPenalty;
                if (score < bestScore)
                {
                    bestScore = score;
                    bestDirE = candE;
                    bestDirN = candN;
                }
            }

            // Blend 35% inertia + 65% valley gradient to keep channel ribbons clean and smooth.
            double mixE = dirE * 0.35 + bestDirE * 0.65;
            double mixN = dirN * 0.35 + bestDirN * 0.65;
            double mixLen = DeterministicMath.Sqrt(mixE * mixE + mixN * mixN);
            if (mixLen > 1e-6)
            {
                dirE = mixE / mixLen;
                dirN = mixN / mixLen;
            }

            double nextE = curE + dirE * StepMeters;
            double nextN = curN + dirN * StepMeters;
            // Safety clamp: avoid looping onto previous point.
            if ((nextE - prevE) * (nextE - prevE) + (nextN - prevN) * (nextN - prevN) < StepMeters * StepMeters * 0.5 && step > 0)
            {
                nextE = curE + bestDirE * StepMeters;
                nextN = curN + bestDirN * StepMeters;
            }

            prevE = curE;
            prevN = curN;
            curE = nextE;
            curN = nextN;
            totalDist += StepMeters;
        }

        return new FloodChannel(
            config.Id,
            config.ReservoirWaterLevelM,
            config.ReservoirVolumeM3,
            totalDist,
            config.FloodPeakSpeedMps,
            list.ToArray());
    }

    public bool TryEvaluateAt(
        double eastM,
        double northM,
        double breachFraction,
        double floodAgeSeconds,
        out double floodSurfaceZ,
        out double depthMeters,
        out double speedMps)
    {
        floodSurfaceZ = 0.0;
        depthMeters = 0.0;
        speedMps = 0.0;

        if (breachFraction <= 0.01 || floodAgeSeconds <= 0.0 || _sections.Length < 2)
        {
            return false;
        }

        if (eastM < MinEastM || eastM > MaxEastM || northM < MinNorthM || northM > MaxNorthM)
        {
            return false;
        }

        double bestDistSq = double.MaxValue;
        int bestSeg = -1;
        double bestT = 0.0;

        for (int i = 0; i < _sections.Length - 1; i++)
        {
            FloodCrossSection a = _sections[i];
            FloodCrossSection b = _sections[i + 1];
            double segE = b.CenterEast - a.CenterEast;
            double segN = b.CenterNorth - a.CenterNorth;
            double segLenSq = segE * segE + segN * segN;
            if (segLenSq <= 1e-6)
            {
                continue;
            }

            double t = ((eastM - a.CenterEast) * segE + (northM - a.CenterNorth) * segN) / segLenSq;
            t = DeterministicMath.Clamp(t, 0.0, 1.0);
            double projE = a.CenterEast + segE * t;
            double projN = a.CenterNorth + segN * t;
            double dSq = (eastM - projE) * (eastM - projE) + (northM - projN) * (northM - projN);
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestSeg = i;
                bestT = t;
            }
        }

        if (bestSeg < 0)
        {
            return false;
        }

        FloodCrossSection s0 = _sections[bestSeg];
        FloodCrossSection s1 = _sections[bestSeg + 1];
        double distAlong = s0.DistanceAlongM + (s1.DistanceAlongM - s0.DistanceAlongM) * bestT;
        double propSpeed = PeakSpeedMps * (0.45 + 0.55 * DeterministicMath.Clamp(breachFraction, 0.0, 1.0));
        double frontDist = DeterministicMath.Min(MaxLengthM, floodAgeSeconds * propSpeed);
        if (distAlong > frontDist)
        {
            return false;
        }

        double segDirE = s0.DirEast + (s1.DirEast - s0.DirEast) * bestT;
        double segDirN = s0.DirNorth + (s1.DirNorth - s0.DirNorth) * bestT;
        double cenE = s0.CenterEast + (s1.CenterEast - s0.CenterEast) * bestT;
        double cenN = s0.CenterNorth + (s1.CenterNorth - s0.CenterNorth) * bestT;
        double signedLateral = -(eastM - cenE) * segDirN + (northM - cenN) * segDirE;
        double maxHalfW = signedLateral >= 0.0
            ? s0.LeftHalfWidthM + (s1.LeftHalfWidthM - s0.LeftHalfWidthM) * bestT
            : s0.RightHalfWidthM + (s1.RightHalfWidthM - s0.RightHalfWidthM) * bestT;
        double latAbs = System.Math.Abs(signedLateral);
        if (latAbs > maxHalfW)
        {
            return false;
        }

        double headDrop = ReservoirWaterLevelM - _sections[0].ThalwegElevationM;
        double baseWaveHeight = DeterministicMath.Clamp(headDrop * 0.48, 6.0, 18.0);
        double drainDuration = System.Math.Max(60.0, ReservoirVolumeM3 / (220000.0 * System.Math.Max(0.25, breachFraction)));
        double timeBehindFront = (frontDist - distAlong) / System.Math.Max(propSpeed, 1.0);
        double frontRamp = DeterministicMath.Clamp(timeBehindFront * 0.35, 0.15, 1.0);
        double distanceAtten = 1.0 / (1.0 + distAlong / 6500.0);
        double tailDrain = DeterministicMath.Clamp(1.0 - (floodAgeSeconds - timeBehindFront * 0.25) / (drainDuration * 1.8), 0.12, 1.0);
        double bankTaper = 1.0 - 0.35 * (latAbs / System.Math.Max(maxHalfW, 1.0));

        double depth = baseWaveHeight * breachFraction * frontRamp * distanceAtten * tailDrain * bankTaper;
        if (depth < 0.25)
        {
            return false;
        }

        double thalweg = s0.ThalwegElevationM + (s1.ThalwegElevationM - s0.ThalwegElevationM) * bestT;
        floodSurfaceZ = thalweg + depth;
        depthMeters = depth;
        speedMps = propSpeed * distanceAtten * DeterministicMath.Clamp(tailDrain + 0.2, 0.25, 1.0);
        return true;
    }

    public static double ComputeDrawdownMeters(DamConfig config, double breachFraction, double floodAgeSeconds)
    {
        if (breachFraction <= 0.01 || floodAgeSeconds <= 0.0)
        {
            return 0.0;
        }

        double maxDrawdown = DeterministicMath.Clamp(config.CrestAltitudeM - (config.ReservoirWaterLevelM - 16.0), 4.0, 22.0);
        double drainRateMps = 0.08 + 0.18 * DeterministicMath.Clamp(breachFraction, 0.0, 1.0);
        return DeterministicMath.Min(maxDrawdown, floodAgeSeconds * drainRateMps);
    }

    private static void MeasureWidths(
        Func<double, double, double> terrainHeightAt,
        double centerE,
        double centerN,
        double dirE,
        double dirN,
        double thalwegZ,
        out double leftW,
        out double rightW)
    {
        double perpE = -dirN;
        double perpN = dirE;
        double bankLimit = thalwegZ + 11.0;

        leftW = ProbeSide(terrainHeightAt, centerE, centerN, perpE, perpN, bankLimit);
        rightW = ProbeSide(terrainHeightAt, centerE, centerN, -perpE, -perpN, bankLimit);
    }

    private static double ProbeSide(
        Func<double, double, double> terrainHeightAt,
        double centerE,
        double centerN,
        double axisE,
        double axisN,
        double bankLimit)
    {
        double w = 35.0;
        for (double d = ProbeStepM; d <= ProbeMaxHalfWidthM; d += ProbeStepM)
        {
            double z = terrainHeightAt(centerE + axisE * d, centerN + axisN * d);
            w = d;
            if (z > bankLimit)
            {
                break;
            }
        }

        return DeterministicMath.Clamp(w, 35.0, 550.0);
    }
}
