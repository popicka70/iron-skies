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
                    || (_waterMask is not null && _waterMask.ClassAt(eastMeters, northMeters) != WaterClass.Water);
                double surfaceM = isInland ? riverSurfaceM : Math.Max(_seaLevelM, riverSurfaceM);
                double bedM = Math.Min(carvedBedM, surfaceM - 1.5);
                double depthM = Math.Max(0.0, surfaceM - bedM);
                double clearanceM = EstimateShoreClearance(
                    eastMeters, northMeters, isWater: true, isInland: isInland, RiverShoreShoulderM);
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
                double bedM = Math.Min(rawBedM, _seaLevelM - 0.5);
                double depthM = Math.Max(0.0, _seaLevelM - bedM);
                double clearanceM = EstimateShoreClearance(
                    eastMeters, northMeters, isWater: true, isInland: false, _waterMask.CellSize * MaxShoreSearchRings);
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

        // 4. Outside mask coverage: NOAA ETOPO1 / terrain elevation bathymetry fallback.
        if (rawBedM < _seaLevelM)
        {
            double depthM = _seaLevelM - rawBedM;
            sample = new WaterSample(
                IsWater: true,
                SurfaceElevationM: _seaLevelM,
                BedElevationM: rawBedM,
                WaterDepthM: depthM,
                ShoreClearanceM: Math.Min(2000.0, depthM * 25.0),
                IsInlandWaterway: false);
            return;
        }

        sample = new WaterSample(
            IsWater: false,
            SurfaceElevationM: _seaLevelM,
            BedElevationM: rawBedM,
            WaterDepthM: 0.0,
            ShoreClearanceM: -Math.Max(1.0, rawBedM * 10.0),
            IsInlandWaterway: false);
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
