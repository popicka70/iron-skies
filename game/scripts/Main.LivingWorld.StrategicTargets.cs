using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Spec 0168 major target destruction hooks for single-player <see cref="Main"/>:
/// drains fuel-train / ammo-wagon / tanker-truck hazard explosions into
/// <see cref="DetonationFxSystem"/> and <see cref="StrategicPlumeSimulation"/>, forwards cannon
/// incendiary strafing hits to <see cref="StrategicHazardResolver"/>, updates developing
/// wind-advected plumes and raging base fires every render frame (60–160 FPS), and injects
/// scripted mission ammo depots / refineries / fuel trains into the active theatre.
/// </summary>
public partial class Main : Node3D
{
    private const uint PlumeCategoryTrain = 1u;
    private const uint PlumeCategoryVehicle = 2u;

    private readonly VehicleHazardEvent[] _lwVehicleHazardScratch = new VehicleHazardEvent[TrainConsistSim.MaxEvents];
    private double _stratPlumeWindE = 5.0;
    private double _stratPlumeWindN = 1.5;

    /// <summary>
    /// Drains fuel-car BLEVEs, ammo-wagon cook-offs, and tanker-truck explosions from
    /// <see cref="TrainConsistSim"/> and <see cref="GroundVehicleSim"/>, spawning physical
    /// fireballs and persistent developing wind-carried plumes visible to 60 km.
    /// </summary>
    private void DrainLivingWorldVehicleAndTrainHazards()
    {
        if (!_livingWorldEnabled)
        {
            return;
        }

        if (_trains is not null)
        {
            _trains.DrainHazardEvents(_lwVehicleHazardScratch, out int count);
            for (int i = 0; i < count; i++)
            {
                HandleVehicleOrTrainHazardEvent(in _lwVehicleHazardScratch[i], isTrain: true);
            }
        }

        if (_groundVehicles is not null)
        {
            _groundVehicles.DrainHazardEvents(_lwVehicleHazardScratch, out int count);
            for (int i = 0; i < count; i++)
            {
                HandleVehicleOrTrainHazardEvent(in _lwVehicleHazardScratch[i], isTrain: false);
            }
        }

        DrainMaritimeHazardsAndSyncBurningPlumes();
    }

    private void HandleVehicleOrTrainHazardEvent(in VehicleHazardEvent evt, bool isTrain)
    {
        bool isAmmo = evt.Kind == VehicleHazardEventKind.AmmoCookoff;
        bool isFuel = evt.Kind == VehicleHazardEventKind.FuelBleve;
        double tntKg = DeterministicMath.Max(evt.EquivalentTntKg, isTrain ? 450.0 : 180.0);
        double blastRadius = DeterministicMath.Max(evt.CookoffRadiusM, isTrain ? 34.0 : 18.0);
        double fuelMassKg = isFuel
            ? DeterministicMath.Clamp(tntKg * 3.2, isTrain ? 1800.0 : 450.0, 6500.0)
            : (isAmmo ? 0.0 : 350.0);

        _detonationFx?.EnqueueEvent(new DetonationEvent(
            evt.Position,
            blastRadius,
            tntKg,
            isFuel ? WarheadClass.IncendiaryOil : WarheadClass.HighCapacity,
            isFuel ? ExplosiveFillerKind.HydrocarbonFuel : ExplosiveFillerKind.Tnt,
            ImpactMediumKind.ConcreteTarmac,
            FuelMassKg: fuelMassKg,
            EventKind: isFuel ? DetonationEventKind.FuelDeflagration : DetonationEventKind.Explosive),
            isEcef: false);

        if (_strategicPlumeRenderer is not null)
        {
            ulong key = StrategicPlumeSimulation.MakeDynamicSourceKey(
                isTrain ? PlumeCategoryTrain : PlumeCategoryVehicle,
                ((ulong)evt.EntityId << 8) | (uint)(evt.CarIndex & 0xFF));
            HazardPlumeKind plumeKind = isAmmo ? HazardPlumeKind.GreyCordite : HazardPlumeKind.OilyBlack;
            double heightM = isTrain
                ? (isFuel ? 2050.0 : 1550.0)
                : (isFuel ? 1350.0 : 1050.0);
            double fireRadiusM = isTrain
                ? (isFuel ? 14.5 : 12.0)
                : (isFuel ? 9.5 : 8.0);
            double durationSec = isTrain
                ? (isFuel ? 600.0 : 360.0)
                : (isFuel ? 420.0 : 240.0);

            _strategicPlumeRenderer.Simulation.UpsertDynamicSource(
                key,
                plumeKind,
                evt.Position,
                heightM,
                fireRadiusM,
                durationSec,
                intensity01: 1.0,
                seed: (uint)(evt.Seed ^ ((ulong)(uint)evt.CarIndex * 0x9E37_79B9UL)),
                _stratPlumeWindE,
                _stratPlumeWindN);
        }

        // Propagate large rail/tanker blasts onto adjacent structures, rails, and nearby units.
        if (tntKg >= 120.0)
        {
            if (_railGraph is not null && _railState is not null)
            {
                _railState.ApplyBlast(_railGraph, evt.Position.X, evt.Position.Y, blastRadius * 0.45, (uint)_tick);
            }
            _aaaModel?.ApplyBlastDamage(evt.Position, blastRadius, tntKg);
            _groundVehicles?.ApplyBlast(evt.Position, blastRadius, tntKg);
        }
    }

    private void NotifyStrategicCascadePlumeSurge(in StrategicCascadeRecord cr)
    {
        if (_strategicPlumeRenderer is null)
        {
            return;
        }

        ulong key = StrategicPlumeSimulation.MakeFacilitySourceKey(cr.FacilityId, cr.ComponentIndex);
        double strength = cr.Kind switch
        {
            StrategicCascadeKind.BleveFireball => 1.4,
            StrategicCascadeKind.PrimarySympathetic => 1.35,
            StrategicCascadeKind.SecondaryCookOff => 0.9,
            _ => 0.5,
        };
        _strategicPlumeRenderer.Simulation.NotifyFireSurge(key, _stratPlumeWindE, _stratPlumeWindN, strength);
    }

    /// <summary>
    /// Updates live wind, synchronizes burning strategic components into the developing
    /// Lagrangian simulation, and renders all 60 km smoke plumes and raging ground fires once
    /// per rendered frame (60–160 FPS).
    /// </summary>
    private void UpdateStrategicPlumesPerFrame(double delta)
    {
        if (_strategicPlumeRenderer is null || _camera is null)
        {
            return;
        }

        RefreshStrategicPlumeWind();
        if (_strategicResolver is not null)
        {
            _strategicPlumeRenderer.Simulation.SyncAnchors(
                _strategicResolver.ActivePlumes,
                _stratPlumeWindE,
                _stratPlumeWindN);
        }

        _strategicPlumeRenderer.StepAndRender(
            delta,
            _strategicPlumeRenderer.Simulation,
            _camera.GlobalPosition,
            hasCameraPos: true);
    }

    private void RefreshStrategicPlumeWind()
    {
        if (_strategicPlumeRenderer is null)
        {
            return;
        }

        double speedMs;
        double dirFromDeg;
        if (_weatherVisual?.LatestSample is { } wx)
        {
            speedMs = wx.WindSpeedMs;
            dirFromDeg = wx.WindDirectionDeg;
        }
        else if (_weatherPreset is not null)
        {
            speedMs = _weatherPreset.SurfaceWindSpeedMs;
            dirFromDeg = _weatherPreset.SurfaceWindDirectionDeg;
        }
        else
        {
            return;
        }

        if (_lwShowcaseWindOverrideSpeedMs >= 0.0)
        {
            speedMs = _lwShowcaseWindOverrideSpeedMs;
            dirFromDeg = _lwShowcaseWindOverrideDirFromDeg;
        }

        double blowRad = (dirFromDeg + 180.0) * DeterministicMath.DegToRad;
        double clamped = DeterministicMath.Clamp(speedMs, 0.0, 40.0);
        _stratPlumeWindE = DeterministicMath.Sin(blowRad) * clamped;
        _stratPlumeWindN = DeterministicMath.Cos(blowRad) * clamped;
        _strategicPlumeRenderer.SetWind(_stratPlumeWindE, _stratPlumeWindN);
    }

    private bool HasStrategicGunTargets() => _strategicResolver is { FacilityCount: > 0 };

    private void IncludeStrategicFacilityBounds(
        ref double minX, ref double maxX, ref double minY, ref double maxY, ref double maxZ, ref bool any)
    {
        if (_strategicResolver is null || _stratActiveFacilities.Length == 0 || _sim is null)
        {
            return;
        }

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        const double gunSearchRadiusSq = 12_000.0 * 12_000.0;
        for (int f = 0; f < _stratActiveFacilities.Length; f++)
        {
            Vec3 orig = _stratFacilityOrigins[f];
            double de = orig.X - focus.X;
            double dn = orig.Y - focus.Y;
            if (de * de + dn * dn > gunSearchRadiusSq)
            {
                continue;
            }

            StrategicFacilitySpec fac = _stratActiveFacilities[f];
            for (int c = 0; c < fac.Components.Length; c++)
            {
                StrategicComponentSpec comp = fac.Components[c];
                double px = orig.X + comp.OffsetEastM;
                double py = orig.Y + comp.OffsetNorthM;
                double pz = orig.Z + comp.HeightM + 12.0;
                if (px - comp.RadiusM < minX) minX = px - comp.RadiusM;
                if (px + comp.RadiusM > maxX) maxX = px + comp.RadiusM;
                if (py - comp.RadiusM < minY) minY = py - comp.RadiusM;
                if (py + comp.RadiusM > maxY) maxY = py + comp.RadiusM;
                if (pz > maxZ) maxZ = pz;
                any = true;
            }
        }
    }

    private int ForwardWeaponSegmentToStrategicFacilities(
        Vec3 segStartEnu,
        Vec3 segEndEnu,
        double caliberMm,
        double penetrationMmRha,
        double kineticDamage,
        bool incendiary)
    {
        if (_strategicResolver is null || !incendiary || caliberMm < 12.7)
        {
            return 0;
        }

        double rawDamage = DeterministicMath.Max(kineticDamage * 3.5, caliberMm * 4.5);
        return _strategicResolver.TryApplyWeaponSegmentHit(
            segStartEnu, segEndEnu, caliberMm, incendiary, rawDamage, penetrationMmRha, out _, out _)
            ? 1
            : 0;
    }

    private void AppendStrategicFacilityToActiveList(
        StrategicFacilitySpec facility,
        Vec3 originEnu)
    {
        if (_lwCatalogs is null)
        {
            return;
        }

        int prevFacCount = _stratActiveFacilities.Length;
        var nextFacs = new StrategicFacilitySpec[prevFacCount + 1];
        var nextOrigins = new Vec3[prevFacCount + 1];
        Array.Copy(_stratActiveFacilities, nextFacs, prevFacCount);
        Array.Copy(_stratFacilityOrigins, nextOrigins, prevFacCount);
        nextFacs[prevFacCount] = facility;
        nextOrigins[prevFacCount] = originEnu;

        int prevCompCount = _stratComponentHeights.Length;
        int addedCompCount = facility.Components.Length;
        var nextHeights = new double[prevCompCount + addedCompCount];
        Array.Copy(_stratComponentHeights, nextHeights, prevCompCount);
        for (int c = 0; c < addedCompCount; c++)
        {
            StrategicComponentSpec comp = facility.Components[c];
            nextHeights[prevCompCount + c] = _ground.HeightAt(originEnu.X + comp.OffsetEastM, originEnu.Y + comp.OffsetNorthM);
        }

        _stratActiveFacilities = nextFacs;
        _stratFacilityOrigins = nextOrigins;
        _stratComponentHeights = nextHeights;
        int totalComps = nextHeights.Length;
        _stratRenderScratch = new StrategicComponentRenderItem[
            System.Math.Min(totalComps, StrategicFacilityKit.MaxComponentsPerBatch)];
        _strategicResolver = new StrategicHazardResolver(_stratActiveFacilities, _stratFacilityOrigins, _lwCatalogs.Hazards);
    }

    private struct MissionStrategicLink
    {
        public DamageTarget Target;
        public uint FacilityId;
        public int ComponentIndex;
        public uint TrainConsistId;
        public int TrainCarIndex;
        public bool TriggeredResolver;
    }

    private readonly System.Collections.Generic.List<MissionStrategicLink> _missionStrategicLinks = new();

    private bool TryAddScriptedStrategicMissionTargets(AircraftSimulator sim)
    {
        _missionStrategicLinks.Clear();
        if (_scriptedMission is null
            || string.IsNullOrEmpty(_scriptedMission.StrategicTargetKind)
            || !_livingWorldEnabled
            || _lwCatalogs is null
            || _strategicResolver is null)
        {
            return false;
        }

        string kind = _scriptedMission.StrategicTargetKind;
        if (string.Equals(kind, "fuel_train", StringComparison.Ordinal))
        {
            return TryStageScriptedFuelTrainMission(sim);
        }

        // Attach to an existing curated facility (e.g. Cherbourg 2002 / Gelsenkirchen 2004) when
        // specified and active in the loaded theatre, or stage a mission depot/refinery ahead of spawn.
        int facIdx = _scriptedMission.StrategicFacilityId > 0
            ? _strategicResolver.FindFacilityIndex((uint)_scriptedMission.StrategicFacilityId)
            : -1;
        if (facIdx < 0)
        {
            double fwdE = Math.Sin(_resolvedStartHeadingRad);
            double fwdN = Math.Cos(_resolvedStartHeadingRad);
            double standOff = _scriptedMission.AltitudeM > 0.5 ? 1850.0 : 4200.0;
            double cx = _resolvedStartEast + fwdE * standOff;
            double cy = _resolvedStartNorth + fwdN * standOff;
            (cx, cy) = ClearSpot(cx, cy);
            double gz = _ground.HeightAt(cx, cy);

            StrategicComponentSpec[] comps = string.Equals(kind, "oil_refinery", StringComparison.Ordinal)
                ? new[]
                {
                    new StrategicComponentSpec { Name = "CrackingTower", ProfileId = "synthetic-fuel-plant", OffsetEastM = 0.0, OffsetNorthM = 46.0, RadiusM = 18.0, HeightM = 38.0, ShapeKind = "cracking_tower", OutputWeight = 3.0 },
                    new StrategicComponentSpec { Name = "Tank_01", ProfileId = "oil-refinery", OffsetEastM = -48.0, OffsetNorthM = -16.0, RadiusM = 13.0, HeightM = 12.0, ShapeKind = "storage_tank", OutputWeight = 1.2 },
                    new StrategicComponentSpec { Name = "Tank_02", ProfileId = "oil-refinery", OffsetEastM = -16.0, OffsetNorthM = -16.0, RadiusM = 13.0, HeightM = 12.0, ShapeKind = "storage_tank", OutputWeight = 1.2 },
                    new StrategicComponentSpec { Name = "Tank_03", ProfileId = "oil-refinery", OffsetEastM = 16.0, OffsetNorthM = -16.0, RadiusM = 13.0, HeightM = 12.0, ShapeKind = "storage_tank", OutputWeight = 1.2 },
                    new StrategicComponentSpec { Name = "Tank_04", ProfileId = "oil-refinery", OffsetEastM = 48.0, OffsetNorthM = -16.0, RadiusM = 13.0, HeightM = 12.0, ShapeKind = "storage_tank", OutputWeight = 1.2 },
                    new StrategicComponentSpec { Name = "Tank_05", ProfileId = "fuel-depot", OffsetEastM = -32.0, OffsetNorthM = 18.0, RadiusM = 12.0, HeightM = 11.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
                    new StrategicComponentSpec { Name = "Tank_06", ProfileId = "fuel-depot", OffsetEastM = 32.0, OffsetNorthM = 18.0, RadiusM = 12.0, HeightM = 11.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
                }
                : new[]
                {
                    new StrategicComponentSpec { Name = "Magazine_01", ProfileId = "ammo-depot", OffsetEastM = -52.0, OffsetNorthM = -18.0, RadiusM = 16.0, HeightM = 7.5, ShapeKind = "magazine", OutputWeight = 1.6 },
                    new StrategicComponentSpec { Name = "Magazine_02", ProfileId = "ammo-depot", OffsetEastM = -14.0, OffsetNorthM = -18.0, RadiusM = 16.0, HeightM = 7.5, ShapeKind = "magazine", OutputWeight = 1.6 },
                    new StrategicComponentSpec { Name = "Magazine_03", ProfileId = "ammo-depot", OffsetEastM = 24.0, OffsetNorthM = -18.0, RadiusM = 16.0, HeightM = 7.5, ShapeKind = "magazine", OutputWeight = 1.6 },
                    new StrategicComponentSpec { Name = "Magazine_04", ProfileId = "ammo-depot", OffsetEastM = 62.0, OffsetNorthM = -18.0, RadiusM = 16.0, HeightM = 7.5, ShapeKind = "magazine", OutputWeight = 1.6 },
                    new StrategicComponentSpec { Name = "FuelDump_01", ProfileId = "airfield-pol-dump", OffsetEastM = -24.0, OffsetNorthM = 28.0, RadiusM = 11.0, HeightM = 9.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
                    new StrategicComponentSpec { Name = "OrdnanceShed", ProfileId = "industrial-warehouse", OffsetEastM = 28.0, OffsetNorthM = 28.0, RadiusM = 18.0, HeightM = 9.0, ShapeKind = "sawtooth_hall", OutputWeight = 1.0 },
                };

            var missionFacility = new StrategicFacilitySpec
            {
                Id = 9500u,
                Slug = $"mission-{_scriptedMission.Id}-{kind}",
                Name = _scriptedMission.Title,
                Theatre = _scriptedMission.Theatre,
                Faction = "axis",
                Latitude = _scriptedMission.SpawnLat,
                Longitude = _scriptedMission.SpawnLon,
                Components = comps,
            };
            AppendStrategicFacilityToActiveList(missionFacility, new Vec3(cx, cy, gz));
            facIdx = _strategicResolver.FindFacilityIndex(missionFacility.Id);
        }

        if (facIdx < 0 || facIdx >= _stratActiveFacilities.Length)
        {
            return false;
        }

        StrategicFacilitySpec fac = _stratActiveFacilities[facIdx];
        Vec3 origin = _stratFacilityOrigins[facIdx];
        int limit = System.Math.Min(fac.Components.Length, System.Math.Max(_scriptedMission.StrikeTargets, 1));
        for (int c = 0; c < limit; c++)
        {
            StrategicComponentSpec comp = fac.Components[c];
            double e = origin.X + comp.OffsetEastM;
            double n = origin.Y + comp.OffsetNorthM;
            double gz = _ground.HeightAt(e, n);
            Vec3 pos = new(e, n, gz + comp.HeightM * 0.45);
            var target = new DamageTarget
            {
                Position = _globeNavigation?.GridToEcef(pos) ?? pos,
                Radius = System.Math.Max(8.0, comp.RadiusM),
                MaxHealth = 220.0,
                Health = 220.0,
            };
            sim.AddTarget(target);
            _missionTargets.Add(target);
            _missionStrategicLinks.Add(new MissionStrategicLink
            {
                Target = target,
                FacilityId = fac.Id,
                ComponentIndex = c,
            });
        }

        return _missionStrategicLinks.Count > 0;
    }

    private bool TryStageScriptedFuelTrainMission(AircraftSimulator sim)
    {
        if (_lwCatalogs is null || _scriptedMission is null)
        {
            return false;
        }

        double fwdE = Math.Sin(_resolvedStartHeadingRad);
        double fwdN = Math.Cos(_resolvedStartHeadingRad);
        double standOff = _scriptedMission.AltitudeM > 0.5 ? 1600.0 : 3800.0;
        double cx = _resolvedStartEast + fwdE * standOff;
        double cy = _resolvedStartNorth + fwdN * standOff;
        (cx, cy) = ClearSpot(cx, cy);

        // Build a dedicated east-west mainline corridor for the mission fuel train so it always spawns cleanly.
        var nodes = new[]
        {
            new RailNode(9501, cx - 3000.0, cy, RailNodeKind.Station, 1, 1435),
            new RailNode(9502, cx + 3000.0, cy, RailNodeKind.Station, 1, 1435),
        };
        var edges = new[]
        {
            new RailEdge(9501, 0, 1, 0, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, 6000.0, 50000.0),
        };
        var railData = new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = new[] { cx - 3000.0, cx + 3000.0 },
            VertexNorthM = new[] { cy, cy },
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = new uint[] { 0, 1, 2 },
            CsrEdgeRefs = new[] { new RailCsrEdgeRef(0, 1), new RailCsrEdgeRef(0, 0) },
            SourcePinFingerprint = 0x4655_454C_5452UL,
        };

        _railGraph = new RailNetworkGraph(railData);
        _railState = new RailNetworkState();
        _trains = new TrainConsistSim(_lwCatalogs.Vehicles, _railGraph, maxConsists: 8);
        if (_railDamageVisual is not null)
        {
            _railDamageVisual.RenderProceduralTracks = true;
            _railDamageVisual.RebuildAroundFocus(cx, cy, _railGraph, _heightmap, 6000.0);
        }

        string[] cars = RailConsistTemplates.BuildFuelTrainConsistCars(_lwCatalogs.Vehicles, isAllied: false);
        const uint consistId = 9501u;
        int consistIdx = _trains.SpawnConsist(consistId, new[] { 0 }, cars, 2650.0, 15.0, _heightmap, null, seed: 0x4655_454CUL);
        TrainConsist consist = _trains.GetConsist(consistIdx);

        int linked = 0;
        for (int k = 0; k < consist.CarCount && linked < System.Math.Max(_scriptedMission.StrikeTargets, 1); k++)
        {
            VehicleArchetype arch = _lwCatalogs.Vehicles.GetAt(consist.Cars[k].ArchetypeIndex);
            if (arch.Category != VehicleCategory.FuelTankCar)
            {
                continue;
            }

            Vec3 p = consist.Cars[k].WorldPosition;
            var target = new DamageTarget
            {
                Position = _globeNavigation?.GridToEcef(p) ?? p,
                Radius = 7.5,
                MaxHealth = 120.0,
                Health = 120.0,
            };
            sim.AddTarget(target);
            _missionTargets.Add(target);
            _missionStrategicLinks.Add(new MissionStrategicLink
            {
                Target = target,
                TrainConsistId = consistId,
                TrainCarIndex = k,
            });
            linked++;
        }

        return linked > 0;
    }

    private void SyncScriptedStrategicMissionTargetStatus()
    {
        if (_missionStrategicLinks.Count == 0)
        {
            return;
        }

        for (int i = 0; i < _missionStrategicLinks.Count; i++)
        {
            MissionStrategicLink link = _missionStrategicLinks[i];
            if (link.FacilityId != 0 && _strategicResolver is not null)
            {
                int facIdx = _strategicResolver.FindFacilityIndex(link.FacilityId);
                if (facIdx < 0) continue;
                StrategicComponentStage stage = _strategicResolver.GetComponentStage(facIdx, link.ComponentIndex);
                if (stage is StrategicComponentStage.BurningOrVenting
                    or StrategicComponentStage.CookOffPending
                    or StrategicComponentStage.CatastrophicDestroyed)
                {
                    link.Target.Health = 0.0;
                    link.TriggeredResolver = true;
                }
                else if (!link.Target.Alive && !link.TriggeredResolver)
                {
                    link.TriggeredResolver = true;
                    _strategicResolver.ApplyOrdnanceHit(link.FacilityId, link.ComponentIndex, 2800.0, 100.0, 350.0);
                }
                _missionStrategicLinks[i] = link;
            }
            else if (link.TrainConsistId != 0 && _trains is not null)
            {
                int cIdx = _trains.FindConsistIndex(link.TrainConsistId);
                if (cIdx < 0) continue;
                TrainConsist consist = _trains.GetConsist(cIdx);
                if ((uint)link.TrainCarIndex >= (uint)consist.CarCount) continue;
                ref readonly RailCarInstance car = ref consist.Cars[link.TrainCarIndex];
                link.Target.Position = _globeNavigation?.GridToEcef(car.WorldPosition) ?? car.WorldPosition;
                if (car.Damage.Stage is VehicleDamageStage.Burning or VehicleDamageStage.Wrecked || car.Derailed)
                {
                    link.Target.Health = 0.0;
                    link.TriggeredResolver = true;
                }
                else if (!link.Target.Alive && !link.TriggeredResolver)
                {
                    link.TriggeredResolver = true;
                    _trains.ApplyBlast(car.WorldPosition, 16.0, 260.0, _heightmap);
                }
                _missionStrategicLinks[i] = link;
            }
        }
    }

    private double _lwShowcaseWindOverrideSpeedMs = -1.0;
    private double _lwShowcaseWindOverrideDirFromDeg;
}
