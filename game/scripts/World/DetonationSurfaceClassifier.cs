using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Presentation-layer surface classifier refining <see cref="ImpactMediumKind"/> for
/// detonation VFX without altering physics wheel-friction tables (spec 0057 / spec 0088).
/// Zero managed allocations per query.
/// </summary>
public sealed class DetonationSurfaceClassifier
{
    /// <summary>Minimum height above terrain/water (m) classified as <see cref="ImpactMediumKind.Air"/>.</summary>
    public const double AirburstMinAglMeters = 8.0;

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

    /// <summary>Returns true if the surface at <c>(eastM, northM)</c> is open water (sea, river, lake, reservoir).</summary>
    public bool IsWaterAt(double eastM, double northM, double referenceAltM)
    {
        return ProbeWaterSurface(eastM, northM, referenceAltM, out _);
    }

    public ImpactMediumKind Classify(
        ImpactMediumKind existing,
        double eastM,
        double northM,
        double impactAltM,
        in WorldSurfaceWeatherState weather)
    {
        if (existing == ImpactMediumKind.Air)
        {
            return ImpactMediumKind.Air;
        }

        // 0. Airburst AGL check (Spec 0088 Phase 1): detonations >= 8 m above both terrain and
        //    water (e.g. heavy AA flak at 4,000 m) classify cleanly as Air so they never spawn
        //    midair water spires, craters, or ground dust skirts.
        double terrainH = _heightmap is not null ? _heightmap.HeightAt(eastM, northM) : impactAltM;
        bool overWater = ProbeWaterSurface(eastM, northM, impactAltM, out double waterH);
        double surfaceH = overWater ? Math.Max(terrainH, waterH) : terrainH;
        if (double.IsFinite(impactAltM) && double.IsFinite(surfaceH) && (impactAltM - surfaceH) >= AirburstMinAglMeters)
        {
            return ImpactMediumKind.Air;
        }

        if (existing == ImpactMediumKind.UrbanStructure)
        {
            return existing;
        }

        // 1. Water check (sea, lake, river, dynamic reservoir flood).
        if (overWater || existing == ImpactMediumKind.Water)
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

    private bool ProbeWaterSurface(double eastM, double northM, double impactAltM, out double waterHeightM)
    {
        waterHeightM = 0.0;
        if (_heightmap is CarvedTerrain carved)
        {
            if (carved.DynamicWaterSampler is { } dyn && dyn(eastM, northM, out double dynH))
            {
                waterHeightM = double.IsFinite(dynH) ? dynH : 0.0;
                return true;
            }

            if (carved.Waterways is { } waterways && waterways.Covers(eastM, northM))
            {
                double riverSurface = waterways.SurfaceAt(eastM, northM);
                if (double.IsFinite(riverSurface))
                {
                    waterHeightM = riverSurface;
                    return true;
                }

                if (waterways.IsInland(eastM, northM))
                {
                    if (_waterMask?.ClassAt(eastM, northM) == WaterClass.Water)
                    {
                        waterHeightM = Math.Max(0.0, carved.HeightAt(eastM, northM));
                        return true;
                    }
                }
                else if (_waterMask?.IsWater(eastM, northM, carved.UncarvedHeightAt(eastM, northM)) ?? impactAltM <= 0.5)
                {
                    waterHeightM = 0.0;
                    return true;
                }
            }

            if (carved.IsNearRiver(eastM, northM, 0.0))
            {
                waterHeightM = Math.Max(0.0, carved.HeightAt(eastM, northM));
                return true;
            }
        }

        double surfaceH = _heightmap is not null ? _heightmap.HeightAt(eastM, northM) : impactAltM;
        if (_waterMask?.IsWater(eastM, northM, surfaceH) ?? false)
        {
            waterHeightM = Math.Max(0.0, surfaceH);
            return true;
        }

        return false;
    }
}
