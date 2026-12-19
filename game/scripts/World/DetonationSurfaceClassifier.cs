using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Presentation-layer surface classifier refining <see cref="ImpactMediumKind"/> for
/// detonation VFX without altering physics wheel-friction tables (spec 0057).
/// Zero managed allocations per query.
/// </summary>
public sealed class DetonationSurfaceClassifier
{
    private ITerrainSource? _heightmap;
    private WaterMask? _waterMask;
    private ForestStreamer? _forests;
    private AirfieldSpatialIndex? _airfields;
    private AirfieldPlacementSpec[]? _airfieldSpecs;
    private bool _isDesertRegion;

    public void Configure(
        ITerrainSource? heightmap,
        WaterMask? waterMask,
        ForestStreamer? forests,
        AirfieldSurface? airfieldSurface,
        string? weatherPresetName)
    {
        _heightmap = heightmap;
        _waterMask = waterMask;
        _forests = forests;
        _airfields = airfieldSurface?.SpatialIndex;
        if (airfieldSurface is { Airfields: AirfieldPlacementSpec[] arr })
        {
            _airfieldSpecs = arr;
        }
        else if (airfieldSurface is not null)
        {
            var specs = new AirfieldPlacementSpec[airfieldSurface.Airfields.Count];
            for (int i = 0; i < specs.Length; i++)
            {
                specs[i] = airfieldSurface.Airfields[i];
            }
            _airfieldSpecs = specs;
        }
        else
        {
            _airfieldSpecs = null;
        }
        UpdateDesertFlag(weatherPresetName);
    }

    public bool IsDesertRegion => _isDesertRegion;

    public void UpdateDesertFlag(string? weatherPresetName)
    {
        if (string.IsNullOrEmpty(weatherPresetName))
        {
            _isDesertRegion = false;
            return;
        }

        _isDesertRegion =
            weatherPresetName.Contains("desert", StringComparison.OrdinalIgnoreCase)
            || weatherPresetName.Contains("khamsin", StringComparison.OrdinalIgnoreCase)
            || weatherPresetName.Contains("sahara", StringComparison.OrdinalIgnoreCase);
    }

    public bool IsCoastalAt(double eastM, double northM, double surfaceHeightM)
    {
        if (_waterMask is null)
        {
            return surfaceHeightM <= 12.0;
        }

        // Fast 4-point coastal probe (~1.5 km radius).
        const double probeM = 1500.0;
        return _waterMask.IsWater(eastM + probeM, northM, surfaceHeightM)
            || _waterMask.IsWater(eastM - probeM, northM, surfaceHeightM)
            || _waterMask.IsWater(eastM, northM + probeM, surfaceHeightM)
            || _waterMask.IsWater(eastM, northM - probeM, surfaceHeightM);
    }

    public ImpactMediumKind Classify(
        ImpactMediumKind existing,
        double eastM,
        double northM,
        double impactAltM,
        in WorldSurfaceWeatherState weather)
    {
        if (existing == ImpactMediumKind.UrbanStructure)
        {
            return existing;
        }

        // 1. Water check (sea, lake, river, dynamic reservoir flood).
        if (_heightmap is CarvedTerrain carved)
        {
            if (carved.DynamicWaterSampler is { } dyn && dyn(eastM, northM, out _))
            {
                return ImpactMediumKind.Water;
            }

            if (carved.Waterways is { } waterways && waterways.Covers(eastM, northM))
            {
                double riverSurface = waterways.SurfaceAt(eastM, northM);
                if (double.IsFinite(riverSurface))
                {
                    return ImpactMediumKind.Water;
                }

                if (waterways.IsInland(eastM, northM))
                {
                    if (_waterMask?.ClassAt(eastM, northM) == WaterClass.Water)
                    {
                        return ImpactMediumKind.Water;
                    }
                }
                else if (_waterMask?.IsWater(eastM, northM, carved.UncarvedHeightAt(eastM, northM)) ?? impactAltM <= 0.5)
                {
                    return ImpactMediumKind.Water;
                }
            }

            if (carved.IsNearRiver(eastM, northM, 0.0))
            {
                return ImpactMediumKind.Water;
            }
        }

        double surfaceH = _heightmap is not null ? _heightmap.HeightAt(eastM, northM) : impactAltM;
        if (_waterMask?.IsWater(eastM, northM, surfaceH) ?? false)
        {
            return ImpactMediumKind.Water;
        }

        if (existing == ImpactMediumKind.Water)
        {
            return ImpactMediumKind.Water;
        }

        // 2. Airfield runway/apron material check.
        if (_airfields is not null && _airfieldSpecs is not null)
        {
            double blend = _airfields.StripBlendAt(
                eastM, northM, AirfieldCatalog.ShoulderMeters,
                out int idx, out int runwayIdx, out _);
            if (blend >= 0.35 && (uint)idx < (uint)_airfieldSpecs.Length)
            {
                ref readonly AirfieldPlacementSpec af = ref _airfieldSpecs[idx];
                string? surfaceOverride = runwayIdx == 0
                    ? af.PrimaryRunway.SurfaceOverride
                    : af.GetRunway(runwayIdx).SurfaceOverride;
                IronSkies.FlightModel.Aircraft.GroundSurfaceKind kind = GradedAirfieldGround.ResolveRunwaySurfaceKind(af.ProfileId, surfaceOverride);
                return kind switch
                {
                    IronSkies.FlightModel.Aircraft.GroundSurfaceKind.Concrete
                        or IronSkies.FlightModel.Aircraft.GroundSurfaceKind.Tarmac
                        or IronSkies.FlightModel.Aircraft.GroundSurfaceKind.SommerfeldTrack
                        or IronSkies.FlightModel.Aircraft.GroundSurfaceKind.CrushedLimestone
                        => ImpactMediumKind.ConcreteTarmac,
                    IronSkies.FlightModel.Aircraft.GroundSurfaceKind.DesertSand => ImpactMediumKind.DrySand,
                    IronSkies.FlightModel.Aircraft.GroundSurfaceKind.WinterSnow => ImpactMediumKind.Snow,
                    IronSkies.FlightModel.Aircraft.GroundSurfaceKind.Mud => ImpactMediumKind.Mud,
                    _ => weather.SnowCover >= 0.35
                        ? ImpactMediumKind.Snow
                        : (weather.Wetness >= 0.55 ? ImpactMediumKind.Mud : ImpactMediumKind.SoilGrass),
                };
            }
        }

        // 3. Desert / snow / mud environmental overrides.
        if (existing is ImpactMediumKind.ConcreteTarmac or ImpactMediumKind.DrySand or ImpactMediumKind.Snow or ImpactMediumKind.Mud)
        {
            return existing;
        }

        if (weather.SnowCover >= 0.35)
        {
            return ImpactMediumKind.Snow;
        }

        if (_isDesertRegion)
        {
            return ImpactMediumKind.DrySand;
        }

        // 4. Woodland canopy check.
        if (existing == ImpactMediumKind.ForestWoodland
            || (_forests is { Enabled: true } && _forests.CanopyHeightAt(eastM, northM) > 1.5))
        {
            return ImpactMediumKind.ForestWoodland;
        }

        if (weather.Wetness >= 0.55)
        {
            return ImpactMediumKind.Mud;
        }

        return ImpactMediumKind.SoilGrass;
    }
}
