using System;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Godot-side <see cref="INavigableWaterQuery"/> unifying <see cref="WaterMask"/> coastal SDF
/// shoreline checks, <see cref="WaterwayData"/> inland river/canal hydrography (shared source
/// for <see cref="FarWaterMask"/>), and <see cref="ITerrainSource"/> / ETOPO1 bathymetry
/// (ADR-0026, ADR-0034, Spec 0014). Zero per-call heap allocations.
/// </summary>
public sealed class NavigableWaterQuery : INavigableWaterQuery
{
    private const double DefaultSeaFallbackLevelM = 0.0;
    private const double RiverShoreShoulderM = WaterwayData.MaxBankShoulder;
    private const int MaxShoreSearchRings = 8;

    private readonly ITerrainSource _terrain;
    private readonly WaterMask? _waterMask;
    private readonly WaterwayData? _waterways;
    private readonly CarvedTerrain? _carved;
    private readonly double _seaLevelM;

    public NavigableWaterQuery(
        ITerrainSource terrain,
        WaterMask? waterMask = null,
        double seaLevelM = DefaultSeaFallbackLevelM)
        : this(terrain, waterMask, (terrain as CarvedTerrain)?.Waterways, seaLevelM)
    {
    }

    internal NavigableWaterQuery(
        ITerrainSource terrain,
        WaterMask? waterMask,
        WaterwayData? waterways,
        double seaLevelM = DefaultSeaFallbackLevelM)
    {
        _terrain = terrain ?? throw new ArgumentNullException(nameof(terrain));
        _waterMask = waterMask;
        _waterways = waterways;
        _carved = terrain as CarvedTerrain;
        _seaLevelM = seaLevelM;
    }

    /// <summary>
    /// Samples water membership, surface elevation, bed depth, shore clearance, and inland
    /// classification at absolute theatre-local ENU metres (<paramref name="eastMeters"/>,
    /// <paramref name="northMeters"/>).
    /// </summary>
    public void SampleWater(double eastMeters, double northMeters, out WaterSample sample)
    {
        double rawBedM = _carved is not null
            ? _carved.UncarvedHeightAt(eastMeters, northMeters)
            : _terrain.HeightAt(eastMeters, northMeters);
        double carvedBedM = _carved is not null
            ? _carved.HeightAt(eastMeters, northMeters)
            : rawBedM;

        // 1. Check bank-bounded inland hydrography tiles (WaterwayData, Spec 0014).
        if (_waterways is not null && _waterways.Covers(eastMeters, northMeters))
        {
            double riverSurfaceM = _waterways.SurfaceAt(
                eastMeters, northMeters, RiverShoreShoulderM, out double bankDistM);
            if (double.IsFinite(riverSurfaceM) && bankDistM <= 0.001)
            {
                bool isInland = _waterways.IsInland(eastMeters, northMeters)
                    || (_waterMask is not null && _waterMask.ClassAt(eastMeters, northMeters) == WaterClass.Land);
                double surfaceM = isInland ? riverSurfaceM : Math.Max(_seaLevelM, riverSurfaceM);
                double clearanceM = isInland
                    ? EstimateShoreClearance(eastMeters, northMeters, isWater: true, isInland: true, RiverShoreShoulderM)
                    : (_waterMask is not null && _waterMask.Covers(eastMeters, northMeters)
                        ? EstimateShoreClearance(
                            eastMeters, northMeters, isWater: true, isInland: false, _waterMask.CellSize * MaxShoreSearchRings)
                        : EstimateTerrainShoreClearance(eastMeters, northMeters));
                double depthM = Math.Max(0.0, surfaceM - carvedBedM);
                depthM = isInland
                    ? Math.Max(depthM, 1.5)
                    : Math.Max(depthM, EstimateOpenSeaDepth(clearanceM));
                double bedM = surfaceM - depthM;
                sample = new WaterSample(
                    IsWater: true,
                    SurfaceElevationM: surfaceM,
                    BedElevationM: bedM,
                    WaterDepthM: depthM,
                    ShoreClearanceM: clearanceM,
                    IsInlandWaterway: isInland);
                return;
            }
        }

        // 2. Check dynamic floodwater / reservoir surface if CarvedTerrain exposes one.
        if (_carved?.DynamicWaterSampler is { } dynamicSampler
            && dynamicSampler(eastMeters, northMeters, out double dynamicSurfaceM)
            && double.IsFinite(dynamicSurfaceM)
            && dynamicSurfaceM > carvedBedM + 0.1)
        {
            double depthM = Math.Max(0.0, dynamicSurfaceM - carvedBedM);
            sample = new WaterSample(
                IsWater: true,
                SurfaceElevationM: dynamicSurfaceM,
                BedElevationM: carvedBedM,
                WaterDepthM: depthM,
                ShoreClearanceM: Math.Min(150.0, depthM * 8.0),
                IsInlandWaterway: true);
            return;
        }

        // 3. Open sea / coastal mask classification unifying WaterMask (ADR-0026) and ETOPO1 bathymetry.
        if (_waterMask is not null)
        {
            WaterClass maskClass = _waterMask.ClassAt(eastMeters, northMeters);
            if (maskClass == WaterClass.Land)
            {
                double negClearance = -EstimateShoreClearance(
                    eastMeters, northMeters, isWater: false, isInland: false, _waterMask.CellSize * MaxShoreSearchRings);
                sample = new WaterSample(
                    IsWater: false,
                    SurfaceElevationM: _seaLevelM,
                    BedElevationM: rawBedM,
                    WaterDepthM: 0.0,
                    ShoreClearanceM: negClearance,
                    IsInlandWaterway: false);
                return;
            }

            if (maskClass == WaterClass.Water)
            {
                double clearanceM = EstimateShoreClearance(
                    eastMeters, northMeters, isWater: true, isInland: false, _waterMask.CellSize * MaxShoreSearchRings);
                double depthM = Math.Max(Math.Max(0.0, _seaLevelM - rawBedM), EstimateOpenSeaDepth(clearanceM));
                double bedM = _seaLevelM - depthM;
                sample = new WaterSample(
                    IsWater: true,
                    SurfaceElevationM: _seaLevelM,
                    BedElevationM: bedM,
                    WaterDepthM: depthM,
                    ShoreClearanceM: clearanceM,
                    IsInlandWaterway: false);
                return;
            }
        }

        // 4. Outside mask coverage (or WaterClass.Unknown): GLO-30 returns 0.0 m for open ocean,
        //    so <= seaLevel + 0.05 is treated as water with shelf-scaled bathymetry fallback.
        if (rawBedM <= _seaLevelM + 0.05)
        {
            double depthM;
            double clearanceM;
            if (rawBedM < _seaLevelM - 1.0)
            {
                depthM = _seaLevelM - rawBedM;
                clearanceM = Math.Min(2000.0, depthM * 25.0);
            }
            else
            {
                depthM = EstimateOpenSeaDepthFromTerrain(eastMeters, northMeters, out clearanceM);
            }

            double bedM = _seaLevelM - depthM;
            sample = new WaterSample(
                IsWater: true,
                SurfaceElevationM: _seaLevelM,
                BedElevationM: bedM,
                WaterDepthM: depthM,
                ShoreClearanceM: clearanceM,
                IsInlandWaterway: false);
            return;
        }

        sample = new WaterSample(
            IsWater: false,
            SurfaceElevationM: _seaLevelM,
            BedElevationM: rawBedM,
            WaterDepthM: 0.0,
            ShoreClearanceM: -Math.Max(1.0, (rawBedM - _seaLevelM) * 10.0),
            IsInlandWaterway: false);
    }

    private static double EstimateOpenSeaDepth(double clearanceM)
    {
        // Keep coastal/harbour roadsteads >= 14 m (clears capital-ship drafts ~9.6 m),
        // deepening across the shelf to >= 50 m offshore (clears U-boat dive floor).
        double c = Math.Max(0.0, clearanceM);
        double t = Math.Min(1.0, c / 1000.0);
        return 14.0 + 36.0 * t;
    }

    private double EstimateOpenSeaDepthFromTerrain(double eastM, double northM, out double clearanceM)
    {
        clearanceM = EstimateTerrainShoreClearance(eastM, northM);
        if (clearanceM <= 250.0)
        {
            return 15.0;
        }
        if (clearanceM <= 1000.0)
        {
            return 32.0;
        }
        if (clearanceM <= 2500.0)
        {
            return 44.0;
        }
        return 50.0;
    }

    private double EstimateTerrainShoreClearance(double eastM, double northM)
    {
        // Probe 4 cardinal directions at 250 m / 1000 m / 2500 m with zero allocations.
        const double r0 = 250.0;
        const double r1 = 1000.0;
        const double r2 = 2500.0;
        if (IsTerrainLand(eastM + r0, northM) || IsTerrainLand(eastM - r0, northM)
            || IsTerrainLand(eastM, northM + r0) || IsTerrainLand(eastM, northM - r0))
        {
            return r0;
        }
        if (IsTerrainLand(eastM + r1, northM) || IsTerrainLand(eastM - r1, northM)
            || IsTerrainLand(eastM, northM + r1) || IsTerrainLand(eastM, northM - r1))
        {
            return r1;
        }
        if (IsTerrainLand(eastM + r2, northM) || IsTerrainLand(eastM - r2, northM)
            || IsTerrainLand(eastM, northM + r2) || IsTerrainLand(eastM, northM - r2))
        {
            return r2;
        }
        return 5000.0;
    }

    private bool IsTerrainLand(double eastM, double northM)
    {
        double h = _carved is not null
            ? _carved.UncarvedHeightAt(eastM, northM)
            : _terrain.HeightAt(eastM, northM);
        return h > _seaLevelM + 0.05;
    }

    private double EstimateShoreClearance(
        double eastM, double northM, bool isWater, bool isInland, double maxRangeM)
    {
        if (isInland && _waterways is not null)
        {
            // Probe 4 cardinal directions out to maxRangeM in 4 fixed steps to avoid allocations.
            double best = maxRangeM;
            for (int step = 1; step <= 4; step++)
            {
                double r = maxRangeM * (step * 0.25);
                if (IsLandWaterwayEdge(eastM + r, northM)
                    || IsLandWaterwayEdge(eastM - r, northM)
                    || IsLandWaterwayEdge(eastM, northM + r)
                    || IsLandWaterwayEdge(eastM, northM - r))
                {
                    best = r;
                    break;
                }
            }

            return best;
        }

        if (_waterMask is null)
        {
            return maxRangeM;
        }

        WaterClass targetOpposite = isWater ? WaterClass.Land : WaterClass.Water;
        double cell = Math.Max(10.0, _waterMask.CellSize);
        for (int ring = 1; ring <= MaxShoreSearchRings; ring++)
        {
            double dist = ring * cell;
            if (_waterMask.ClassAt(eastM + dist, northM) == targetOpposite
                || _waterMask.ClassAt(eastM - dist, northM) == targetOpposite
                || _waterMask.ClassAt(eastM, northM + dist) == targetOpposite
                || _waterMask.ClassAt(eastM, northM - dist) == targetOpposite)
            {
                return dist;
            }
        }

        return MaxShoreSearchRings * cell;
    }

    private bool IsLandWaterwayEdge(double eastM, double northM)
    {
        if (_waterways is null || !_waterways.Covers(eastM, northM))
        {
            return true;
        }

        return !_waterways.IsWater(eastM, northM);
    }
}
