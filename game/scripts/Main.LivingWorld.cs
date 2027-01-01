using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.Audio;
using IronSkies.Game.Combat;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double LivingWorldActiveRadiusM = 300_000.0;
    private const double LivingWorldSubStepSec = 0.1; // 10 Hz for maritime, hazards, traffic
    private const int MaxLivingWorldTargets = 64;
    private const int MaxLivingWorldAaaEvents = 64;
    private const int MaxLivingWorldStratEvents = 32;

    private bool _noAaaFlag;
    private const int LivingWorldObstacleCells = 384;
    private bool _livingWorldEnabled;
    private bool _livingWorldBuilt;
    private double _livingWorldAccumSec;
    private double _livingWorldSimTimeSec;
    private double _livingWorldVisualAccumSec;
    private long _lwPlayerForwardedImpactSeq;

    private LivingWorldCatalogs? _lwCatalogs;
    private WorldTrafficDirector? _trafficDirector;
    private RailNetworkGraph? _railGraph;
    private RailNetworkState? _railState;
    private GroundVehicleSim? _groundVehicles;
    private TrainConsistSim? _trains;
    private readonly List<MaritimeVesselSim> _vessels = new();
    private NavigableWaterQuery? _navWaterQuery;
    private AaaBatteryModel? _aaaModel;
    private StrategicHazardResolver? _strategicResolver;
    private FormationTacticsController? _formationTactics;
    private Formation? _formationTacticsBoundTo;

    private AaaSiteSpec[] _aaaActiveSites = Array.Empty<AaaSiteSpec>();
    private Vec3[] _aaaSiteOrigins = Array.Empty<Vec3>();
    private double[] _aaaUnitHeights = Array.Empty<double>();
    private AaaSiteUnitRenderItem[] _aaaRenderScratch = Array.Empty<AaaSiteUnitRenderItem>();
    private StrategicFacilitySpec[] _stratActiveFacilities = Array.Empty<StrategicFacilitySpec>();
    private Vec3[] _stratFacilityOrigins = Array.Empty<Vec3>();
    private double[] _stratComponentHeights = Array.Empty<double>();
    private StrategicComponentRenderItem[] _stratRenderScratch = Array.Empty<StrategicComponentRenderItem>();

    private RailDamageVisual? _railDamageVisual;
    private GroundVehicleRenderer? _groundVehicleRenderer;
    private TrainRenderer? _trainRenderer;
    private MaritimeVesselRenderer? _maritimeVesselRenderer;
    private AaaSiteRenderer? _aaaSiteRenderer;
    private FlakBurstPoolFx? _flakBurstPoolFx;
    private AaaBallisticVisuals? _aaaBallisticVisuals;
    private AaaAudio? _aaaAudio;
    private StrategicFacilityKit? _strategicFacilityKit;
    private StrategicPlumeRenderer? _strategicPlumeRenderer;

    private readonly AaaSearchlightBeamInfo[] _aaaSearchlightScratch = new AaaSearchlightBeamInfo[FlakAndSearchlightModel.MaxActiveSearchlights];
    private readonly FlakAndSearchlightFx.ExternalSearchlightBeam[] _aaaExternalBeamsScratch =
        new FlakAndSearchlightFx.ExternalSearchlightBeam[FlakAndSearchlightModel.MaxActiveSearchlights];

    private readonly AaaAircraftTarget[] _aaaTargetsScratch = new AaaAircraftTarget[MaxLivingWorldTargets];
    private readonly AaaFireRecord[] _aaaFireScratch = new AaaFireRecord[MaxLivingWorldAaaEvents];
    private readonly AaaAirframeDamageEvent[] _aaaDamageScratch = new AaaAirframeDamageEvent[MaxLivingWorldAaaEvents];
    private readonly AaaCookOffEvent[] _aaaCookOffScratch = new AaaCookOffEvent[MaxLivingWorldAaaEvents];
    private readonly Vec3[] _stratAircraftPosScratch = new Vec3[MaxLivingWorldTargets];
    private readonly StrategicAircraftBlastHazard[] _stratHazardScratch = new StrategicAircraftBlastHazard[MaxLivingWorldTargets];
    private readonly DetonationEvent[] _stratDetScratch = new DetonationEvent[MaxLivingWorldStratEvents];
    private readonly StrategicBlastImpulse[] _stratImpulseScratch = new StrategicBlastImpulse[MaxLivingWorldStratEvents];
    private readonly TrafficPlayerFocus[] _trafficFocusScratch = new TrafficPlayerFocus[1];

    /// <summary>
    /// Disables live ambient traffic and lethal AAA automatically inside unrelated legacy
    /// automated harnesses so all historical golden tests stay bit-identical and regression-free.
    /// </summary>
    private bool IsLegacyAutomatedTestHarness() =>
        _takeoffTest
        || _missionTest
        || _formationTest
        || _strikeTest
        || _destructionTest
        || _bridgeDamTest
        || _visibilityTest
        || _damageTest
        || _damageShowcaseDir is not null
        || _gunnerTest
        || _bombingTest
        || _warmupTest
        || _detonationBench
        || _detonationShowcaseDir is not null
        || _bridgeDamVisualProof
        || _perfBox
        || (_allocProbe && !HasUserFlag("--alloc-probe-living-world"))
        || _benchmarkMode
        || _globeReplayCheckTicks > 0;

    private void BuildLivingWorld()
    {
        if (_livingWorldBuilt)
        {
            return;
        }

        _livingWorldBuilt = true;
        _noAaaFlag = HasUserFlag("--no-aaa");
        if (IsLegacyAutomatedTestHarness())
        {
            _livingWorldEnabled = false;
            return;
        }

        TrafficDensityPreset density = GameSettings.TrafficDensity;
        if (density == TrafficDensityPreset.Off && _noAaaFlag)
        {
            _livingWorldEnabled = false;
            return;
        }

        if (!LivingWorldCatalogs.TryLoadAll(out LivingWorldCatalogs? catalogs, out string? error) || catalogs is null)
        {
            GD.PushWarning($"[living-world] catalog load skipped: {error}");
            _livingWorldEnabled = false;
            return;
        }

        _lwCatalogs = catalogs;
        MissionDate date = ResolveMissionDate() ?? new MissionDate(1944, 6, 20);
        bool isContinental = _heightmap.Meta.HalfExtentMeters >= 500_000.0;
        var nav = new GlobeNavigation(_heightmap.Meta.Origin);

        // 1. Rail graph/state (loads ISRN sidecar if present in active theatre; empty otherwise).
        _railGraph = TryLoadTheatreRailGraph() ?? LivingWorldCatalogs.CreateEmptyRailGraph();
        _railState = new RailNetworkState();

        // 2. Road/train/water sims.
        _groundVehicles = new GroundVehicleSim(catalogs.Vehicles, Array.Empty<RoadEdgeSpan>(), maxVehicles: 512);
        _trains = new TrainConsistSim(catalogs.Vehicles, _railGraph, maxConsists: 32);
        _navWaterQuery = new NavigableWaterQuery(_heightmap, _waterMask);
        ResetMaritimeTrafficState();
        ResetLivingWorldTrainBubbleState();

        // 3. Deterministic multi-domain traffic director respecting TrafficDensity setting.
        _trafficDirector = new WorldTrafficDirector(
            0x4C57_1944_0068UL ^ (ulong)(uint)date.Packed,
            date,
            density,
            maxActors: 2048,
            tickRateHz: 240,
            maritimeLanes: catalogs.MaritimeLanes);
        SeedTrafficActorsFromCatalogs(catalogs, date, isContinental);

        // 4. Historical AAA batteries (unless --no-aaa).
        if (!_noAaaFlag)
        {
            BuildLivingWorldAaa(catalogs, date, nav, isContinental);
        }

        // 5. Curated strategic hazard facilities.
        BuildLivingWorldStrategicFacilities(catalogs, date, nav, isContinental);

        // 6. Scene renderers anchored to RenderOrigin (flat UTM & --globe compatible).
        BuildLivingWorldRenderers();
        BuildLivingWorldShowcase(catalogs, date, nav);
        if (_railDamageVisual is not null)
        {
            // StructureNetwork already renders seamless PBR ballast/sleepers/rails at +0.60 m across OSM theatres;
            // keep procedural track segments only for the synthetic train-busting showcase.
            _railDamageVisual.RenderProceduralTracks = IsStagedTrainShowcase();
        }
        // Defer initial maritime/train bubble promotion until _sim exists and --spawn-lat/--spawn-lon
        // has resolved (Main.Bootstrap runs BuildLivingWorld before geodetic spawn conversion).
        if (!IsStagedMaritimeShowcase() && _sim is not null)
        {
            Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
            SyncLivingWorldMaritimeBubble(focus.X, focus.Y, force: true);
        }
        BuildLivingWorldTrains();
        _livingWorldEnabled = true;
        // Up to 24 traffic aircraft in 300 km ask for building cells as well as the player.
        if (_obstacles is StructureObstacleField obstacleField)
        {
            obstacleField.SetMaxLoadedCells(LivingWorldObstacleCells);
        }


        GD.Print($"[living-world] active density={GameSettings.ToConfigString(density)} aaa={!_noAaaFlag} " +
                 $"aaaSites={_aaaActiveSites.Length} strategic={_stratActiveFacilities.Length} " +
                 $"trafficActors={_trafficDirector.ActorCount} maritimeActors={_maritimeActorCount} " +
                 $"berths={catalogs.MaritimeBerths.Count} railEdges={_railGraph.EdgeCount} " +
                 $"trains={_trains.Count} vessels={_vessels.Count} showcase={_lwShowcaseScenario ?? "none"}");
    }

    private const string DefaultRailNetworkPath = "res://assets/traffic/rail_france_england.isrn";

    private RailNetworkGraph? TryLoadTheatreRailGraph()
    {
        string theatreId = TheatreCatalog.Resolve(_theatreRequest);
        string sidecarPath = string.IsNullOrEmpty(theatreId)
            ? DefaultRailNetworkPath
            : $"res://assets/terrain/{theatreId}/rail/network.isrn";
        if (!FileAccess.FileExists(sidecarPath))
        {
            if (TheatreCatalog.IsGlobeNativeTheatre(theatreId)) return null;
            sidecarPath = DefaultRailNetworkPath;
        }
        if (!FileAccess.FileExists(sidecarPath)) return null;

        try
        {
            byte[] bytes = FileAccess.GetFileAsBytes(sidecarPath);
            RailNetworkData data = RailNetworkCodec.Decode(bytes);
            var graph = new RailNetworkGraph(data);
            GD.Print($"[living-world] loaded rail graph '{sidecarPath}' nodes={graph.NodeCount} edges={graph.EdgeCount} yards={graph.YardCount}");
            return graph;
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[living-world] failed to load '{sidecarPath}': {ex.Message}");
            return null;
        }
    }

    private void BuildLivingWorldAaa(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        GlobeNavigation nav,
        bool isContinental)
    {
        var active = new List<AaaSiteSpec>();
        catalogs.Aaa.GetActiveSites(date, active);
        var keptSites = new List<AaaSiteSpec>(active.Count);
        var origins = new List<Vec3>(active.Count);
        int totalUnits = 0;

        bool isGlobeNative = TheatreCatalog.IsGlobeNativeTheatre(TheatreCatalog.Resolve(_theatreRequest));
        for (int i = 0; i < active.Count; i++)
        {
            AaaSiteSpec site = active[i];
            if (isGlobeNative && (site.ExactLocalEast.HasValue || !GlobeGeodesy.IsWithinProjection(site.Latitude, site.Longitude))) continue;
            Vec3 pos = ResolveSiteLocalPosition(site, nav);
            if (!isContinental && !WithinRadius(pos.X, pos.Y, 0.0, 0.0, LivingWorldActiveRadiusM)) continue;

            double groundZ = _ground.HeightAt(pos.X, pos.Y);
            keptSites.Add(site);
            origins.Add(new Vec3(pos.X, pos.Y, groundZ));
            totalUnits += site.Units.Length;
        }

        // Append deterministic procedural airfield point-defence rings (skipping curated sites within 4 km).
        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        if (airfields.Length > 0)
        {
            var ringSites = new List<AaaSiteSpec>(64);
            var ringPositions = new List<Vec3>(64);
            AaaAirfieldRingGenerator.GenerateRings(
                airfields,
                keptSites.ToArray(),
                origins.ToArray(),
                catalogs.Aaa,
                catalogs.Frontlines,
                date,
                ringSites,
                ringPositions,
                maxGeneratedSites: 64,
                gunDensityScale: 0.50,
                includeTier3: false);
            for (int r = 0; r < ringSites.Count; r++)
            {
                Vec3 rp = ringPositions[r];
                if (!isContinental && !WithinRadius(rp.X, rp.Y, 0.0, 0.0, LivingWorldActiveRadiusM))
                {
                    continue;
                }
                keptSites.Add(ringSites[r]);
                origins.Add(new Vec3(rp.X, rp.Y, _ground.HeightAt(rp.X, rp.Y)));
                totalUnits += ringSites[r].Units.Length;
            }
        }

        _aaaActiveSites = keptSites.ToArray();
        _aaaSiteOrigins = origins.ToArray();
        _aaaUnitHeights = new double[totalUnits];
        int unitCursor = 0;
        for (int s = 0; s < _aaaActiveSites.Length; s++)
        {
            AaaSiteSpec site = _aaaActiveSites[s];
            Vec3 origin = _aaaSiteOrigins[s];
            for (int u = 0; u < site.Units.Length; u++)
            {
                AaaSiteUnitPlacement up = site.Units[u];
                _aaaUnitHeights[unitCursor++] = _ground.HeightAt(origin.X + up.OffsetEastM, origin.Y + up.OffsetNorthM);
            }
        }
        _aaaRenderScratch = new AaaSiteUnitRenderItem[System.Math.Min(totalUnits, AaaSiteRenderer.MaxUnitsPerBatch)];
        catalogs.Aaa.PrewarmAllBallisticsTables();
        _aaaModel = new AaaBatteryModel(_aaaActiveSites, _aaaSiteOrigins, catalogs.Aaa, missionDate: date)
        {
            FireTempoScale = 0.62,
        };
    }

    private void BuildLivingWorldStrategicFacilities(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        GlobeNavigation nav,
        bool isContinental)
    {
        var active = new List<StrategicFacilitySpec>();
        catalogs.StrategicFacilities.GetActiveFacilities(date, active);
        var kept = new List<StrategicFacilitySpec>(active.Count);
        var origins = new List<Vec3>(active.Count);
        int totalComponents = 0;

        for (int i = 0; i < active.Count; i++)
        {
            StrategicFacilitySpec fac = active[i];
            if (!GlobeGeodesy.IsWithinProjection(fac.Latitude, fac.Longitude)) continue;
            Vec3 pos = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(fac.Latitude, fac.Longitude));
            if (!isContinental && !WithinRadius(pos.X, pos.Y, 0.0, 0.0, LivingWorldActiveRadiusM)) continue;

            double groundZ = _ground.HeightAt(pos.X, pos.Y);
            kept.Add(fac);
            origins.Add(new Vec3(pos.X, pos.Y, groundZ));
            totalComponents += fac.Components.Length;
        }

        _stratActiveFacilities = kept.ToArray();
        _stratFacilityOrigins = origins.ToArray();
        _stratComponentHeights = new double[totalComponents];
        int compCursor = 0;
        for (int f = 0; f < _stratActiveFacilities.Length; f++)
        {
            StrategicFacilitySpec fac = _stratActiveFacilities[f];
            Vec3 origin = _stratFacilityOrigins[f];
            for (int c = 0; c < fac.Components.Length; c++)
            {
                StrategicComponentSpec comp = fac.Components[c];
                _stratComponentHeights[compCursor++] = _ground.HeightAt(origin.X + comp.OffsetEastM, origin.Y + comp.OffsetNorthM);
            }
        }
        _stratRenderScratch = new StrategicComponentRenderItem[
            System.Math.Min(totalComponents, StrategicFacilityKit.MaxComponentsPerBatch)];
        _strategicResolver = new StrategicHazardResolver(_stratActiveFacilities, _stratFacilityOrigins, catalogs.Hazards);
    }

    private void SeedTrafficActorsFromCatalogs(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        bool isContinental)
    {
        if (_trafficDirector is null || GameSettings.TrafficDensity == TrafficDensityPreset.Off
            || TheatreCatalog.IsGlobeNativeTheatre(TheatreCatalog.Resolve(_theatreRequest))) return;

        SeedMaritimeTrafficActors(catalogs, date, isContinental);
    }

    /// <summary>All road and rail models (26 files, 9 MB of vertices) while the loading screen is up.</summary>
    private void PrewarmVehicleModels()
    {
        if (_lwCatalogs is null || _noWarmup || GameSettings.TrafficDensity == TrafficDensityPreset.Off)
        {
            return;
        }

        var road = new List<string>();
        var rail = new List<string>();
        foreach (VehicleArchetype archetype in _lwCatalogs.Vehicles.Archetypes)
        {
            (archetype.Domain == VehicleDomain.Rail ? rail : road).Add(archetype.ModelPath);
        }

        _groundVehicleRenderer?.PrewarmModelBatches(road);
        _trainRenderer?.PrewarmModelBatches(rail);
    }

    private void BuildLivingWorldRenderers()
    {
        _railDamageVisual = new RailDamageVisual
        {
            Name = "RailDamageVisual",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_railDamageVisual);
        _railDamageVisual.Initialize();

        _groundVehicleRenderer = new GroundVehicleRenderer
        {
            Name = "GroundVehicleRenderer",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_groundVehicleRenderer);
        _groundVehicleRenderer.Initialize();

        _trainRenderer = new TrainRenderer
        {
            Name = "TrainRenderer",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_trainRenderer);
        _trainRenderer.Initialize();

        PrewarmVehicleModels();

        _maritimeVesselRenderer = new MaritimeVesselRenderer
        {
            Name = "MaritimeVesselRenderer",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_maritimeVesselRenderer);
        _maritimeVesselRenderer.Initialize(_renderOrigin);

        _aaaSiteRenderer = new AaaSiteRenderer
        {
            Name = "AaaSiteRenderer",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_aaaSiteRenderer);
        _aaaSiteRenderer.SetRenderOrigin(_renderOrigin);

        _flakBurstPoolFx = new FlakBurstPoolFx
        {
            Name = "LiveFlakBurstPoolFx",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_flakBurstPoolFx);
        _flakBurstPoolFx.SetRenderOrigin(_renderOrigin);
        if (_weatherPreset is not null)
        {
            _flakBurstPoolFx.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        }

        _aaaBallisticVisuals = new AaaBallisticVisuals
        {
            Name = "AaaBallisticVisuals",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_aaaBallisticVisuals);
        _aaaBallisticVisuals.SetRenderOrigin(_renderOrigin);

        _aaaAudio = new AaaAudio
        {
            Name = "AaaAudio",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_aaaAudio);
        _aaaAudio.SetRenderOrigin(_renderOrigin);
        _aaaAudio.Build();

        _strategicFacilityKit = new StrategicFacilityKit
        {
            Name = "StrategicFacilityKit",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_strategicFacilityKit);
        _strategicFacilityKit.SetRenderOrigin(_renderOrigin);

        _strategicPlumeRenderer = new StrategicPlumeRenderer
        {
            Name = "StrategicPlumeRenderer",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_strategicPlumeRenderer);
        _strategicPlumeRenderer.SetRenderOrigin(_renderOrigin);
        if (_weatherPreset is not null)
        {
            double dirRad = _weatherPreset.SurfaceWindDirectionDeg * DeterministicMath.DegToRad;
            double windToE = -DeterministicMath.Sin(dirRad) * _weatherPreset.SurfaceWindSpeedMs;
            double windToN = -DeterministicMath.Cos(dirRad) * _weatherPreset.SurfaceWindSpeedMs;
            _strategicPlumeRenderer.SetWind(windToE, windToN);
        }

        WireLivingWorldExplosionsAndDestruction();
    }

    private void ForwardLivingWorldDetonations()
    {
        if (!_livingWorldEnabled || _sim is null)
        {
            return;
        }

        StoreSystem stores = _sim.Stores;
        int detCount = stores.DetonationCount;
        if (detCount == 0)
        {
            return;
        }

        for (int i = 0; i < detCount; i++)
        {
            DetonationEvent det = stores.DetonationAt(i);
            Vec3 localPos = det.Position;
            if (_globe)
            {
                if (!GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                        det.Position, _heightmap.Meta.Origin, GlobeRender.Datum, out localPos))
                {
                    continue;
                }
            }

            ApplyBlastToLivingWorld(localPos, det.Radius, det.ExplosiveKg, (uint)_tick);
        }
    }

    private void ApplyBlastToLivingWorld(Vec3 localPos, double radiusM, double explosiveKg, uint tick)
    {
        if (_railGraph is not null && _railState is not null)
        {
            _railState.ApplyBlast(_railGraph, localPos.X, localPos.Y, radiusM, tick);
        }

        _aaaModel?.ApplyBlastDamage(localPos, radiusM, explosiveKg);
        _groundVehicles?.ApplyBlast(localPos, radiusM, explosiveKg);
        _trains?.ApplyBlast(localPos, radiusM, explosiveKg, _heightmap);
        ApplyBlastToLivingWorldAir(localPos, radiusM, explosiveKg);

        for (int v = 0; v < _vessels.Count; v++)
        {
            MaritimeVesselSim vessel = _vessels[v];
            double dx = localPos.X - vessel.EastM;
            double dy = localPos.Y - vessel.NorthM;
            double maxRange = vessel.Spec.LengthM + radiusM * 3.0;
            if (dx * dx + dy * dy > maxRange * maxRange)
            {
                continue;
            }

            if (localPos.Z <= vessel.WaterSurfaceM + 2.5)
            {
                var shock = new MaritimeBlastShock(
                    localPos, explosiveKg, maxRange, ExplosiveFillerKind.Tnt, ImpactMediumKind.Water);
                vessel.ApplyUnderwaterShock(in shock);
            }
            else
            {
                var hit = new MaritimeProjectileHit(
                    VesselHitZone.Superstructure,
                    VesselWeaponKind.DirectBomb,
                    explosiveKg * 0.5,
                    explosiveKg * 8.0,
                    explosiveKg,
                    radiusM,
                    IsIncendiary: false,
                    IsWaterline: false);
                vessel.ApplyProjectileHit(in hit);
            }
        }

        if (_strategicResolver is not null)
        {
            for (int f = 0; f < _stratActiveFacilities.Length; f++)
            {
                StrategicFacilitySpec fac = _stratActiveFacilities[f];
                Vec3 origin = _stratFacilityOrigins[f];
                for (int c = 0; c < fac.Components.Length; c++)
                {
                    StrategicComponentSpec comp = fac.Components[c];
                    double dx = localPos.X - (origin.X + comp.OffsetEastM);
                    double dy = localPos.Y - (origin.Y + comp.OffsetNorthM);
                    double reach = comp.RadiusM + radiusM;
                    if (dx * dx + dy * dy <= reach * reach)
                    {
                        _strategicResolver.ApplyOrdnanceHit(
                            fac.Id, c, explosiveKg * 12.0, explosiveKg * 0.5, explosiveKg);
                    }
                }
            }
        }
    }

    private void StepLivingWorld(double dt)
    {
        if (!_livingWorldEnabled || _sim is null)
        {
            return;
        }

        _livingWorldSimTimeSec += dt;
        // Vehicles and trains ride the height source roads and tracks are laid on, not the collision ground.
        _groundVehicles?.StepFrom240Hz(_heightmap, _heightmap as IWaterSurfaceProvider, _sessionDestructionState);
        if (_trains is not null && _railState is not null)
        {
            _trains.StepFrom240Hz(_heightmap, _heightmap as IWaterSurfaceProvider, _railState, _sessionDestructionState);
        }
        ForwardLivingWorldGunProjectiles();

        _livingWorldAccumSec += dt;
        if (_livingWorldAccumSec < LivingWorldSubStepSec - 1e-9)
        {
            return;
        }

        double stepDt = _livingWorldAccumSec;
        _livingWorldAccumSec = Math.Max(0.0, _livingWorldAccumSec - LivingWorldSubStepSec);

        // 1. Advance external macro planners (0 B/tick), then tick director (always theatre-local ENU even under --globe).
        StepLivingWorldRoadMacro(stepDt);
        StepLivingWorldAirMacro(stepDt);
        if (_trafficDirector is not null)
        {
            Vec3 pPos = ResolveLivingWorldPlayerFocusLocal();
            _trafficFocusScratch[0] = new TrafficPlayerFocus(pPos.X, pPos.Y, pPos.Z);
            _trafficDirector.Tick((uint)_tick, stepDt, _trafficFocusScratch);
        }

        // 2. Step promoted Tier-0 maritime vessels (bubble sync runs at 20 Hz in UpdateLivingWorldVisuals).
        StepLivingWorldMaritimeVessels(stepDt);

        // 3. Collect airborne targets for AAA & strategic blast impulses (zero alloc).
        int targetCount = CollectLivingWorldAirTargets();

        // 4. AAA batteries, shrapnel damage, and formation tactics radio callouts.
        if (_aaaModel is not null && targetCount > 0)
        {
            double sunElevDeg = _sun is not null
                ? DeterministicMath.Asin(DeterministicMath.Clamp(_sun.GlobalTransform.Basis.Z.Y, -1.0, 1.0)) * (180.0 / System.Math.PI)
                : 35.0;
            double windMs = _weatherPreset?.SurfaceWindSpeedMs ?? 0.0;
            double windDirRad = (_weatherPreset?.SurfaceWindDirectionDeg ?? 0.0) * DeterministicMath.DegToRad;
            var windVec = new Vec3(-DeterministicMath.Sin(windDirRad) * windMs, -DeterministicMath.Cos(windDirRad) * windMs, 0.0);

            _aaaModel.Step(
                stepDt,
                _aaaTargetsScratch.AsSpan(0, targetCount),
                sunElevDeg,
                AiCloudSight(),
                windVec);

            _aaaModel.StepMobileMounts(
                stepDt,
                _lwCatalogs?.Vehicles,
                _groundVehicles,
                _trains,
                _vessels,
                _aaaTargetsScratch.AsSpan(0, targetCount),
                sunElevDeg,
                AiCloudSight(),
                windVec);

            int fireCount = _aaaModel.DrainFireEvents(_aaaFireScratch);
            for (int i = 0; i < fireCount; i++)
            {
                ref readonly AaaFireRecord rec = ref _aaaFireScratch[i];
                switch (rec.Kind)
                {
                    case AaaFireEventKind.HeavyAirburst:
                        NotifyFormationFlakThreat(rec.Position);
                        _flakBurstPoolFx?.SpawnAirburst(
                            rec.Position, rec.Faction, rec.CaliberCode, rec.RadiusCode, rec.Seed, isSelfDestruct: false);
                        _aaaAudio?.TriggerAirburstEnu(rec.Position, rec.CaliberCode, isSelfDestruct: false);
                        break;

                    case AaaFireEventKind.LightSelfDestruct:
                        _flakBurstPoolFx?.SpawnAirburst(
                            rec.Position, rec.Faction, rec.CaliberCode, rec.RadiusCode, rec.Seed, isSelfDestruct: true);
                        _aaaAudio?.TriggerAirburstEnu(rec.Position, rec.CaliberCode, isSelfDestruct: true);
                        break;

                    case AaaFireEventKind.HeavyMuzzleFire:
                        _aaaBallisticVisuals?.SpawnMuzzleFlash(rec.Position, rec.Velocity, rec.CaliberCode, rec.Seed);
                        _flakBurstPoolFx?.SpawnMuzzleDust(rec.Position, rec.Faction, rec.CaliberCode, rec.Seed);
                        _aaaAudio?.TriggerHeavyMuzzleEnu(rec.Position, rec.CaliberCode);
                        break;

                    case AaaFireEventKind.LightTracer:
                        _aaaBallisticVisuals?.SpawnMuzzleFlash(rec.Position, rec.Velocity, rec.CaliberCode, rec.Seed);
                        _aaaAudio?.TriggerLightFireEnu(rec.Position, rec.CaliberCode);
                        break;
                }
            }

            int dmgCount = _aaaModel.DrainDamageEvents(_aaaDamageScratch);
            for (int i = 0; i < dmgCount; i++)
            {
                ApplyAaaDamageEvent(in _aaaDamageScratch[i]);
            }

            _ = _aaaModel.DrainCookOffEvents(_aaaCookOffScratch);
        }

        // 5. Strategic hazard cascades, secondary detonations & aircraft blast impulses.
        DrainLivingWorldVehicleAndTrainHazards();
        if (_strategicResolver is not null)
        {
            double wet = _sessionDamageResolver?.SurfaceWetness01 ?? 0.0;
            double rain = _sessionDamageResolver?.RainIntensity01 ?? 0.0;
            double snow = _sessionDamageResolver?.SnowCover01 ?? 0.0;
            _strategicResolver.Step(
                stepDt,
                wet,
                rain,
                snow,
                _stratAircraftPosScratch.AsSpan(0, targetCount),
                _stratHazardScratch,
                out int hazardCount);

            for (int i = 0; i < hazardCount; i++)
            {
                ApplyStrategicBlastHazard(in _stratHazardScratch[i]);
            }

            int detCount = _strategicResolver.DrainDetonations(_stratDetScratch);
            for (int i = 0; i < detCount; i++)
            {
                _detonationFx?.EnqueueEvent(in _stratDetScratch[i], isEcef: false);
            }

            int cascadeCount = _strategicResolver.DrainCascadeRecords(_stratCascadeScratch);
            for (int i = 0; i < cascadeCount; i++)
            {
                ref readonly StrategicCascadeRecord cr = ref _stratCascadeScratch[i];
                _strategicFacilityKit?.NotifyStrategicCascade(
                    cr.Kind, cr.Position.X, cr.Position.Y, cr.Position.Z, cr.EquivalentTntKg);
                NotifyStrategicCascadePlumeSurge(in cr);
            }

            int impCount = _strategicResolver.DrainBlastImpulses(_stratImpulseScratch);
            for (int i = 0; i < impCount; i++)
            {
                ref readonly StrategicBlastImpulse imp = ref _stratImpulseScratch[i];
                _aaaModel?.ApplyBlastDamage(imp.Position, imp.RadiusM, imp.EquivalentTntKg);
                _groundVehicles?.ApplyBlast(imp.Position, imp.RadiusM, imp.EquivalentTntKg);
                if (_railGraph is not null && _railState is not null)
                {
                    _railState.ApplyBlast(_railGraph, imp.Position.X, imp.Position.Y, imp.RadiusM, (uint)_tick);
                }
            }
        }

        StepFormationTacticsAndRadio(stepDt);
        StepLivingWorldShowcase(stepDt);
    }

    private int CollectLivingWorldAirTargets()
    {
        if (_sim is null)
        {
            return 0;
        }

        int n = 0;
        Vec3 pPos = _sim.State.Position;
        _aaaTargetsScratch[n] = LivingWorldCatalogs.CreateAaaTarget(
            (uint)n, _sim, pPos, AircraftFactionResolver.ResolveAaaFaction(_sim.Definition.Id), _ground.HeightAt(pPos.X, pPos.Y));
        _stratAircraftPosScratch[n] = pPos;
        n++;

        for (int i = 0; i < _wingmen.Count && n < MaxLivingWorldTargets; i++)
        {
            if (_wingmen[i].Down || _wingmen[i].Sim.Destroyed) continue;
            Vec3 wp = _wingmen[i].Sim.State.Position;
            _aaaTargetsScratch[n] = LivingWorldCatalogs.CreateAaaTarget(
                (uint)n, _wingmen[i].Sim, wp, AircraftFactionResolver.ResolveAaaFaction(_wingmen[i].Sim.Definition.Id), _ground.HeightAt(wp.X, wp.Y));
            _stratAircraftPosScratch[n] = wp;
            n++;
        }

        for (int i = 0; i < _bombers.Count && n < MaxLivingWorldTargets; i++)
        {
            if (_bombers[i].Down) continue;
            Vec3 bp = _bombers[i].Sim.State.Position;
            _aaaTargetsScratch[n] = LivingWorldCatalogs.CreateAaaTarget(
                (uint)n, _bombers[i].Sim, bp, AircraftFactionResolver.ResolveAaaFaction(_bombers[i].Sim.Definition.Id), _ground.HeightAt(bp.X, bp.Y));
            _stratAircraftPosScratch[n] = bp;
            n++;
        }

        for (int i = 0; i < _enemies.Count && n < MaxLivingWorldTargets; i++)
        {
            if (_enemies[i].Down) continue;
            Vec3 ep = _enemies[i].Sim.State.Position;
            _aaaTargetsScratch[n] = LivingWorldCatalogs.CreateAaaTarget(
                (uint)n, _enemies[i].Sim, ep, AircraftFactionResolver.ResolveAaaFaction(_enemies[i].Sim.Definition.Id), _ground.HeightAt(ep.X, ep.Y));
            _stratAircraftPosScratch[n] = ep;
            n++;
        }

        return AppendLivingWorldAirAaaTargets(n);
    }

    private void ApplyAaaDamageEvent(in AaaAirframeDamageEvent evt)
    {
        AircraftSimulator? targetSim = ResolveAircraftByTargetIndex((int)evt.AircraftId);
        if (targetSim is not null)
        {
            LivingWorldCatalogs.ApplyAaaDamageEvent(targetSim, in evt);
            if (evt.AircraftId == 0u && evt.NormalizedDamage > 0.0)
            {
                _aaaAudio?.TriggerShrapnelHit(evt.NormalizedDamage, evt.BlastPosition);
            }
        }
    }

    private void ApplyStrategicBlastHazard(in StrategicAircraftBlastHazard hazard)
    {
        AircraftSimulator? targetSim = ResolveAircraftByTargetIndex(hazard.AircraftIndex);
        if (targetSim is not null)
        {
            LivingWorldCatalogs.ApplyAirframeHazard(
                targetSim, hazard.NormalizedAirframeDamage, hazard.TurbulenceImpulseMs, hazard.BlastPosition);
        }
    }

    private AircraftSimulator? ResolveAircraftByTargetIndex(int index)
    {
        if (index == 0)
        {
            return _sim;
        }

        int cursor = 1;
        for (int i = 0; i < _wingmen.Count; i++)
        {
            if (_wingmen[i].Down || _wingmen[i].Sim.Destroyed) continue;
            if (cursor == index) return _wingmen[i].Sim;
            cursor++;
        }
        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Down) continue;
            if (cursor == index) return _bombers[i].Sim;
            cursor++;
        }
        for (int i = 0; i < _enemies.Count; i++)
        {
            if (_enemies[i].Down) continue;
            if (cursor == index) return _enemies[i].Sim;
            cursor++;
        }
        return TryResolveLivingWorldAirByTargetIndex(index, cursor, out AircraftSimulator? lwAirSim)
            ? lwAirSim
            : null;
    }

    private void NotifyFormationFlakThreat(Vec3 burstPos)
    {
        if (_bomberFormation is null || _bombers.Count == 0)
        {
            return;
        }

        EnsureFormationTacticsController();
        if (_formationTactics is null)
        {
            return;
        }

        Vec3 leadPos = _bombers[0].Sim.State.Position;
        double d = (leadPos - burstPos).Length;
        if (d <= 2500.0)
        {
            _formationTactics.SetFlakThreat(true, headingAmpDeg: 16.0, altitudeAmpMeters: 140.0);
        }
    }

    private void EnsureFormationTacticsController()
    {
        if (_bomberFormation is null || ReferenceEquals(_formationTacticsBoundTo, _bomberFormation))
        {
            return;
        }

        _formationTacticsBoundTo = _bomberFormation;
        var slots = new FormationSlot[_bombers.Count];
        for (int i = 0; i < slots.Length; i++)
        {
            slots[i] = new FormationSlot(i * 45.0, i * 60.0, 0.0);
        }
        var geom = new FormationGeometry("runtime-bomber-box", 60.0, 30.0, 1, slots);
        _formationTactics = new FormationTacticsController(geom, 0xF02A_7A11UL, FormationTactic.Cruise);
    }

    private void StepFormationTacticsAndRadio(double dt)
    {
        if (_bomberFormation is null || _formationTactics is null)
        {
            return;
        }

        bool radioFailed = _sim.AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.Radio);
        while (_formationTactics.TryDequeueRadioEvent(out FormationRadioEvent evt))
        {
            if (radioFailed)
            {
                continue;
            }
            int argCount = RadioCommsCatalog.GetExpectedArgCount(evt.MessageId);
            string callsign = evt.MemberIndex == 0 ? "Lead" : $"Flight {evt.MemberIndex + 1}";
            if (argCount == 0)
            {
                RadioCommsService.Emit(_livingWorldSimTimeSec, evt.MessageId);
            }
            else if (argCount == 1)
            {
                RadioCommsService.Emit(_livingWorldSimTimeSec, evt.MessageId, callsign);
            }
        }

        _ = dt;
    }

    private double GetLivingWorldSubTickFraction() =>
        Math.Clamp(Engine.GetPhysicsInterpolationFraction(), 0.0, 1.0);

    private float GetLivingWorldMaritimeAlpha() =>
        (float)Math.Clamp(
            (_livingWorldAccumSec + GetLivingWorldSubTickFraction() * PhysicsDt) / LivingWorldSubStepSec,
            0.0,
            1.0);

    private void UpdateLivingWorldVisuals(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("living-world");
        if (!_livingWorldEnabled || _camera is null)
        {
            return;
        }

        double camE = _renderOrigin.AbsoluteEast(_camera.GlobalPosition.X);
        double camN = _renderOrigin.AbsoluteNorth(_camera.GlobalPosition.Z);
        double subTickFraction = GetLivingWorldSubTickFraction();
        float maritimeAlpha = GetLivingWorldMaritimeAlpha();
        float visualDt = (float)Math.Clamp(delta, 0.001, 0.1);

        // Per-frame interpolated sync for all moving road vehicles, trains, and maritime vessels (60+ FPS).
        if (_groundVehicleRenderer is not null && _groundVehicles is not null && _lwCatalogs is not null)
        {
            using (PerfTrace.Span("lw-vehicles")) _groundVehicleRenderer.Sync(_groundVehicles, _lwCatalogs.Vehicles, _renderOrigin, camE, camN, visualDt, subTickFraction);
        }

        if (_trainRenderer is not null && _trains is not null && _lwCatalogs is not null)
        {
            using (PerfTrace.Span("lw-trains")) _trainRenderer.Sync(_trains, _lwCatalogs.Vehicles, _renderOrigin, camE, camN, visualDt, subTickFraction);
        }

        if (_maritimeVesselRenderer is not null && _vessels.Count > 0)
        {
            using (PerfTrace.Span("lw-vessels")) _maritimeVesselRenderer.SyncVessels(_vessels, maritimeAlpha, visualDt);
        }

        // Smooth 60-160 FPS update of real cordite flak puffs, daylight muzzle flashes, curving tracers,
        // and developing wind-advected strategic fire & smoke plumes (Spec 0168).
        using (PerfTrace.Span("lw-flak")) _flakBurstPoolFx?.UpdateFx(delta);
        if (_aaaBallisticVisuals is not null)
        {
            double aaaExtrap = Math.Clamp(_livingWorldAccumSec + subTickFraction * PhysicsDt, 0.0, LivingWorldSubStepSec);
            using (PerfTrace.Span("lw-aaa-fx")) _aaaBallisticVisuals.UpdateFx(delta, _aaaModel, aaaExtrap);
        }
        using (PerfTrace.Span("lw-plumes")) UpdateStrategicPlumesPerFrame(delta);

        using (PerfTrace.Span("lw-air-preload")) StepAirTypePreload();

        // Keep bubble promotion, static rail cuts, AAA, and strategic facilities at 20 Hz.
        _livingWorldVisualAccumSec += delta;
        if (_livingWorldVisualAccumSec < 0.05)
        {
            return;
        }

        double visualStepDt = _livingWorldVisualAccumSec;
        _livingWorldVisualAccumSec = 0.0;

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        using (PerfTrace.Span("lw-seed-road")) EnsureLivingWorldRoadAndRailSeeded(focus.X, focus.Y);
        using (PerfTrace.Span("lw-seed-sea")) EnsureLivingWorldMaritimeSeeded(focus.X, focus.Y);
        using (PerfTrace.Span("lw-road-bubble")) SyncLivingWorldRoadBubble(focus.X, focus.Y, force: false);
        if (!IsStagedTrainShowcase())
        {
            using (PerfTrace.Span("lw-train-bubble")) SyncLivingWorldTrainBubble(focus.X, focus.Y, force: false);
        }

        if (_railDamageVisual is not null && _railGraph is not null && _railState is not null)
        {
            using (PerfTrace.Span("lw-rail-damage")) _railDamageVisual.Sync(_railGraph, _railState, _heightmap, _renderOrigin);
        }

        if (_maritimeVesselRenderer is not null && !IsStagedMaritimeShowcase())
        {
            using (PerfTrace.Span("lw-sea-bubble")) SyncLivingWorldMaritimeBubble(focus.X, focus.Y, force: false);
        }

        using (PerfTrace.Span("lw-air-bubble")) SyncLivingWorldAirBubblePeriodic(visualStepDt, focus.X, focus.Y);

        if (_aaaSiteRenderer is not null && _aaaModel is not null && _lwCatalogs is not null)
        {
            int written = 0;
            int flatUnitIdx = 0;
            for (int s = 0; s < _aaaActiveSites.Length && written < _aaaRenderScratch.Length; s++)
            {
                AaaSiteSpec site = _aaaActiveSites[s];
                Vec3 origin = _aaaSiteOrigins[s];
                if (!WithinRadius(origin.X, origin.Y, focus.X, focus.Y, AaaBatteryModel.ActiveEngagementBubbleM))
                {
                    flatUnitIdx += site.Units.Length;
                    continue;
                }
                for (int u = 0; u < site.Units.Length && written < _aaaRenderScratch.Length; u++)
                {
                    AaaSiteUnitPlacement up = site.Units[u];
                    double unitZ = flatUnitIdx < _aaaUnitHeights.Length ? _aaaUnitHeights[flatUnitIdx] : origin.Z;
                    flatUnitIdx++;
                    if (!_lwCatalogs.Aaa.TryGetEquipment(up.EquipmentId, out AaaEquipmentSpec? eq) || eq is null)
                    {
                        continue;
                    }
                    if (eq.Category == AaaEquipmentCategory.BarrageBalloon)
                    {
                        unitZ += 95.0;
                    }
                    double ue = origin.X + up.OffsetEastM;
                    double un = origin.Y + up.OffsetNorthM;
                    double aimAz = up.HeadingDeg * DeterministicMath.DegToRad;
                    double aimEl = 0.35;
                    if (_aaaModel.GetUnitAimAngles(s, u, out double liveAz, out double liveEl))
                    {
                        aimAz = liveAz;
                        aimEl = liveEl;
                    }
                    _aaaRenderScratch[written++] = new AaaSiteUnitRenderItem(
                        eq.Category,
                        _aaaModel.GetUnitState(s, u),
                        ue,
                        un,
                        unitZ,
                        aimAz,
                        up.Revetment,
                        Scale: 1.0,
                        ElevationRad: aimEl);
                }
            }

            using (PerfTrace.Span("lw-aaa")) _aaaSiteRenderer.UpdateUnits(_aaaRenderScratch.AsSpan(0, written), _livingWorldSimTimeSec);
        }

        if (_strategicFacilityKit is not null && _strategicResolver is not null)
        {
            int written = 0;
            int flatCompIdx = 0;
            for (int f = 0; f < _stratActiveFacilities.Length && written < _stratRenderScratch.Length; f++)
            {
                StrategicFacilitySpec fac = _stratActiveFacilities[f];
                Vec3 origin = _stratFacilityOrigins[f];
                for (int c = 0; c < fac.Components.Length && written < _stratRenderScratch.Length; c++)
                {
                    StrategicComponentSpec comp = fac.Components[c];
                    double compZ = flatCompIdx < _stratComponentHeights.Length ? _stratComponentHeights[flatCompIdx] : origin.Z;
                    flatCompIdx++;
                    _stratRenderScratch[written++] = new StrategicComponentRenderItem(
                        comp.ShapeKind,
                        _strategicResolver.GetComponentStage(f, c),
                        origin.X + comp.OffsetEastM,
                        origin.Y + comp.OffsetNorthM,
                        compZ,
                        comp.RadiusM,
                        comp.HeightM);
                }
            }

            using (PerfTrace.Span("lw-strategic")) _strategicFacilityKit.UpdateComponents(_stratRenderScratch.AsSpan(0, written));
        }
    }

    private static Vec3 ResolveSiteLocalPosition(AaaSiteSpec site, GlobeNavigation nav)
    {
        if (site.ExactLocalEast is double e && site.ExactLocalNorth is double n)
        {
            return new Vec3(e, n, 0.0);
        }

        return nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(site.Latitude, site.Longitude));
    }

    /// <summary>
    /// True when ground queries near the point need no disk read; otherwise workers start to load it. Distant
    /// traffic asks this before it spawns, because one missing tile stops the main thread for 5-10 ms.
    /// </summary>
    private bool GroundReadyNear(double eastM, double northM, double reachM) =>
        _heightmap is not CarvedTerrain carved || carved.PrepareNear(eastM, northM, reachM);

    private static bool WithinRadius(double e, double n, double ce, double cn, double radiusM)
    {
        double de = e - ce;
        double dn = n - cn;
        return de * de + dn * dn <= radiusM * radiusM;
    }

    /// <summary>Resets all 300 km singleplayer ambient traffic zones on flight reset.</summary>
    private void ResetLivingWorldTrafficForFlight()
    {
        _lwPlayerForwardedImpactSeq = 0;
        if (!_livingWorldEnabled || _lwCatalogs is null)
        {
            return;
        }

        ResetLivingWorldRoadZone();
        ResetLivingWorldMaritimeZone();
        ResetLivingWorldAirTraffic();
        _flakBurstPoolFx?.ResetAll();
        _aaaBallisticVisuals?.ResetAll();
        _aaaAudio?.ResetAll();
        _strategicPlumeRenderer?.ResetAll();

        bool hasStaged = IsStagedRoadShowcase() || IsStagedTrainShowcase() || IsStagedMaritimeShowcase();
        if (!hasStaged)
        {
            MissionDate date = ResolveMissionDate() ?? new MissionDate(1944, 6, 20);
            _trafficDirector = new WorldTrafficDirector(
                0x4C57_1944_0068UL ^ (ulong)(uint)date.Packed,
                date,
                GameSettings.TrafficDensity,
                maxActors: 2048,
                tickRateHz: 240,
                maritimeLanes: _lwCatalogs.MaritimeLanes);
        }
    }

    /// <summary>
    /// Seeds all 300 km road/rail/maritime/air zones around resolved player spawn and prewarms
    /// visual batches before <see cref="CompactHeapForFlight"/> runs.
    /// </summary>
    private void SeedLivingWorldTrafficForFlight(double spawnEastM, double spawnNorthM, bool airborne)
    {
        if (!_livingWorldEnabled || _lwCatalogs is null || _sim is null
            || GameSettings.TrafficDensity == TrafficDensityPreset.Off)
        {
            return;
        }

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        double focusE = double.IsFinite(focus.X) ? focus.X : spawnEastM;
        double focusN = double.IsFinite(focus.Y) ? focus.Y : spawnNorthM;

        bool playerStartedOnGround = !airborne;
        int playerAirfieldIndex = -1;
        if (playerStartedOnGround && Airfield.RegisteredAirfields.Length > 0)
        {
            int nearestAf = Airfield.RegisteredSpatialIndex.ClosestAirfieldIndexFlat(focusE, focusN);
            if ((uint)nearestAf < (uint)Airfield.RegisteredAirfields.Length)
            {
                AirfieldPlacementSpec af = Airfield.RegisteredAirfields[nearestAf];
                double dE = focusE - af.CenterEast;
                double dN = focusN - af.CenterNorth;
                if (dE * dE + dN * dN <= 2_000.0 * 2_000.0)
                {
                    playerAirfieldIndex = nearestAf;
                }
            }
        }

        EnsureLivingWorldRoadAndRailSeeded(focusE, focusN);
        EnsureLivingWorldMaritimeSeeded(focusE, focusN);
        SeedLivingWorldAirTrafficAfterSpawn(focusE, focusN, playerStartedOnGround, playerAirfieldIndex);

        if (_trafficDirector is not null)
        {
            _trafficFocusScratch[0] = new TrafficPlayerFocus(focusE, focusN, focus.Z);
            _trafficDirector.EvaluateTiersNow((uint)_tick, _trafficFocusScratch);
        }

        SyncLivingWorldRoadBubble(focusE, focusN, force: true);
        if (!IsStagedTrainShowcase())
        {
            SyncLivingWorldTrainBubble(focusE, focusN, force: true);
        }
        if (!IsStagedMaritimeShowcase())
        {
            SyncLivingWorldMaritimeBubble(focusE, focusN, force: true);
        }
        WireLivingWorldAirDamageTargets();

        if (_trafficDirector is not null && _groundVehicles is not null)
        {
            GD.Print($"[living-world] initial Tier-0 bubble roadMoving={_trafficDirector.ActiveTier0MovingRoad} " +
                     $"roadParked={_trafficDirector.ActiveTier0ParkedRoad} groundVehicles={_groundVehicles.Count} " +
                     $"trains={_trains?.Count ?? 0} vessels={_vessels.Count}");
        }
    }
}
