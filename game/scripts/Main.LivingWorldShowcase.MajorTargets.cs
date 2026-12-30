using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Spec 0168 major target destruction showcase scenarios for <c>--living-world-showcase</c>:
/// <list type="bullet">
///   <item><c>major-target-pullback</c>: Oil refinery + ammo depot bombed at close range, showing
///         cascading BLEVEs, raging multi-tongue fires, and a developing wind-advected smoke cloud
///         as the camera pulls back smoothly from 230 m to 12.5 km.</item>
///   <item><c>fuel-train-destruction</c>: 11-car Axis fuel &amp; munitions train struck and derailed
///         with cascading tank-car BLEVEs and towering wind-carried oily-black plumes.</item>
///   <item><c>major-target-long-range</c>: Long-distance observation from 21.5 km showing the
///         explosion flash and dark smoke cloud developing from zero height and stretching
///         kilometers downwind across the horizon.</item>
/// </list>
/// </summary>
public partial class Main : Node3D
{
    private bool _lwShowcaseStage3Triggered;
    private bool _lwShowcaseStage4Triggered;

    private bool IsMajorTargetsShowcaseScenario() =>
        _lwShowcaseScenario is "major-target-pullback" or "fuel-train-destruction" or "major-target-long-range";

    private void StageMajorTargetsShowcase(LivingWorldCatalogs catalogs, double spawnE, double spawnN)
    {
        _lwShowcaseStage3Triggered = false;
        _lwShowcaseStage4Triggered = false;

        switch (_lwShowcaseScenario)
        {
            case "major-target-pullback":
            {
                // Brisk WSW crosswind (16.0 m/s from 262 deg -> blowing ENE left-to-right in frame).
                _lwShowcaseWindOverrideSpeedMs = 16.0;
                _lwShowcaseWindOverrideDirFromDeg = 262.0;
                double cx = spawnE;
                double cy = spawnN + 720.0;
                _lwShowcaseCenterE = cx;
                _lwShowcaseCenterN = cy;
                StageShowcaseStrategicRefinery(catalogs, cx, cy);
                RefreshStrategicPlumeWind();
                GD.Print($"[living-world-showcase] staged 'major-target-pullback' refinery+ammo at E={cx:F0} N={cy:F0} wind=15.0m/s@262deg");
                break;
            }
            case "fuel-train-destruction":
            {
                // SSW wind (13.5 m/s from 210 deg -> blowing NNE across east-west rail corridor).
                _lwShowcaseWindOverrideSpeedMs = 13.5;
                _lwShowcaseWindOverrideDirFromDeg = 210.0;
                double cx = spawnE;
                double cy = spawnN + 660.0;
                _lwShowcaseCenterE = cx;
                _lwShowcaseCenterN = cy;
                StageShowcaseFuelTrain(catalogs, cx, cy);
                RefreshStrategicPlumeWind();
                GD.Print($"[living-world-showcase] staged 'fuel-train-destruction' 11-car fuel train at E={cx:F0} N={cy:F0}");
                break;
            }
            case "major-target-long-range":
            {
                // Strong westerly wind (18.5 m/s from 264 deg -> blowing almost due east across the horizon).
                _lwShowcaseWindOverrideSpeedMs = 18.5;
                _lwShowcaseWindOverrideDirFromDeg = 264.0;
                // RenderOrigin starts near spawn (midpoint ~10 km south of target, ~10 km north of camera)
                // so DetonationFxSystem (+/-30 km) and StrategicPlumeRenderer (+/-75 km) both cover everything.
                double cx = spawnE;
                double cy = spawnN + 10_000.0;
                _lwShowcaseCenterE = cx;
                _lwShowcaseCenterN = cy;
                StageShowcaseStrategicRefinery(catalogs, cx, cy);
                RefreshStrategicPlumeWind();
                GD.Print($"[living-world-showcase] staged 'major-target-long-range' refinery+ammo at E={cx:F0} N={cy:F0} camDist=20.0km");
                break;
            }
        }
    }

    private void StageShowcaseFuelTrain(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        double y = cy;
        var nodes = new[]
        {
            new RailNode(20, cx - 2200.0, y, RailNodeKind.Station, 1, 1435),
            new RailNode(21, cx - 200.0, y, RailNodeKind.Switch, 1, 1435),
            new RailNode(22, cx + 1200.0, y, RailNodeKind.Switch, 1, 1435),
            new RailNode(23, cx + 2200.0, y, RailNodeKind.Station, 1, 1435),
        };
        var edges = new[]
        {
            new RailEdge(6001, 0, 1, 0, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, 2000.0, 50000.0),
            new RailEdge(6002, 1, 2, 2, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, 1400.0, 50000.0),
            new RailEdge(6003, 2, 3, 4, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, 1000.0, 50000.0),
        };
        var railData = new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = new[] { cx - 2200.0, cx - 200.0, cx - 200.0, cx + 1200.0, cx + 1200.0, cx + 2200.0 },
            VertexNorthM = new[] { y, y, y, y, y, y },
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = new uint[] { 0, 1, 3, 5, 6 },
            CsrEdgeRefs = new[]
            {
                new RailCsrEdgeRef(0, 1),
                new RailCsrEdgeRef(0, 0), new RailCsrEdgeRef(1, 2),
                new RailCsrEdgeRef(1, 1), new RailCsrEdgeRef(2, 3),
                new RailCsrEdgeRef(2, 2),
            },
            SourcePinFingerprint = 0x4655_454C_5452UL,
        };

        _railGraph = new RailNetworkGraph(railData);
        _railState = new RailNetworkState();
        _trains = new TrainConsistSim(catalogs.Vehicles, _railGraph, maxConsists: 4);

        string[] baseFuelCars = RailConsistTemplates.BuildFuelTrainConsistCars(catalogs.Vehicles, isAllied: false);
        // Include one ammo wagon near the tail alongside the 7 fuel tankers for mixed BLEVE + cook-off drama.
        if (baseFuelCars.Length >= 10 && catalogs.Vehicles.TryGetIndex("ammo_wagon_de", out _))
        {
            baseFuelCars[baseFuelCars.Length - 2] = "ammo_wagon_de";
        }

        int[] route = { 0, 1, 2 };
        _trains.SpawnConsist(811u, route, baseFuelCars, 2140.0, 16.0, _heightmap, null, seed: 0x4655_454CUL);
    }

    private bool TryComputeMajorTargetsShowcaseCamera(
        double t,
        double subTickFraction,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        desiredPos = Vector3.Zero;
        desiredLook = Vector3.Zero;
        lookUp = Vector3.Up;
        fov = 46.0f;

        switch (_lwShowcaseScenario)
        {
            case "major-target-pullback":
            {
                if (_stratFacilityOrigins.Length == 0)
                {
                    return false;
                }

                Vec3 orig = _stratFacilityOrigins[0];
                // t = 0..5.0 s: close 3/4 view showing intact refinery/ammo depot, initial bomb hits, BLEVE fireballs & roaring fires.
                // t = 5.0..28.0 s: smooth exponential pullback from 260 m -> 12.5 km while climbing 105 m -> 2,300 m AGL.
                double uClose = Math.Clamp(t / 5.0, 0.0, 1.0);
                double uPullRaw = Math.Clamp((t - 5.0) / 23.0, 0.0, 1.0);
                double uPull = uPullRaw * uPullRaw * (3.0 - 2.0 * uPullRaw); // smoothstep

                double dist = uPull <= 0.0
                    ? 230.0 + 45.0 * uClose
                    : 275.0 * Math.Exp(Math.Pow(uPull, 1.12) * Math.Log(11_500.0 / 275.0));
                double camAlt = uPull <= 0.0
                    ? 88.0 + 24.0 * uClose
                    : 112.0 + 1_240.0 * Math.Pow(uPull, 1.25);

                // Camera sits SSW->SSE looking north-northeast so ENE wind sweeps the rising smoke left-to-right across frame.
                double az = -0.34 + 0.16 * uClose + 0.34 * uPull;
                double camE = orig.X + Math.Sin(az) * dist + 550.0 * uPull;
                double camN = orig.Y - Math.Cos(az) * dist;
                double gCam = _ground.HeightAt(camE, camN);

                // Aim shifts smoothly upward and slightly downwind so both ground flames and full rising banner remain framed.
                double lookE = orig.X + 480.0 * Math.Pow(uPull, 1.22);
                double lookN = orig.Y + 65.0 * uPull;
                double lookAlt = orig.Z + 32.0 + 18.0 * uClose + 460.0 * Math.Pow(uPull, 1.12);

                FocusTerrainOnShowcase(
                    orig.X * (1.0 - 0.35 * uPull) + camE * (0.35 * uPull),
                    orig.Y * (1.0 - 0.35 * uPull) + camN * (0.35 * uPull));

                desiredLook = SimBridge.ToGodot(new Vec3(lookE, lookN, lookAlt), _renderOrigin);
                desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, gCam + camAlt), _renderOrigin);
                fov = (float)(47.0 - 8.0 * uPull);
                return true;
            }
            case "fuel-train-destruction":
            {
                if (_trains is null || _trains.Count == 0)
                {
                    return false;
                }

                TrainConsist consist = _trains.GetConsist(0);
                _trains.GetInterpolatedCarPose(0, 0, subTickFraction, out Vec3 locoEnu, out _, out _, out _);
                int midIdx = Math.Min(4, consist.CarCount - 1);
                _trains.GetInterpolatedCarPose(0, midIdx, subTickFraction, out Vec3 midEnu, out _, out _, out _);

                double uPullRaw = Math.Clamp((t - 4.8) / 19.2, 0.0, 1.0);
                double uPull = uPullRaw * uPullRaw * (3.0 - 2.0 * uPullRaw);

                double locoWeight = 0.42 * (1.0 - uPull) + 0.25 * uPull;
                Vec3 focusEnu = new(
                    locoWeight * locoEnu.X + (1.0 - locoWeight) * midEnu.X,
                    locoWeight * locoEnu.Y + (1.0 - locoWeight) * midEnu.Y,
                    locoWeight * locoEnu.Z + (1.0 - locoWeight) * midEnu.Z);

                double dist = 88.0 * Math.Exp(Math.Pow(uPull, 1.15) * Math.Log(2_650.0 / 88.0));
                double camAlt = 40.0 + 540.0 * Math.Pow(uPull, 1.32);
                double panPre = Math.Clamp(t / 4.8, 0.0, 1.0);
                double az = 0.42 - 0.28 * panPre - 0.26 * uPull;

                double camE = focusEnu.X + Math.Sin(az) * dist;
                double camN = focusEnu.Y - Math.Cos(az) * dist;
                double gCam = _ground.HeightAt(camE, camN);

                double lookE = focusEnu.X + 125.0 * uPull;
                double lookN = focusEnu.Y + 210.0 * uPull;
                double lookAlt = focusEnu.Z + 6.0 + 235.0 * Math.Pow(uPull, 1.18);

                FocusTerrainOnShowcase(focusEnu.X, focusEnu.Y);
                desiredLook = SimBridge.ToGodot(new Vec3(lookE, lookN, lookAlt), _renderOrigin);
                desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, gCam + camAlt), _renderOrigin);
                fov = (float)(45.0 - 2.0 * uPull);
                return true;
            }
            case "major-target-long-range":
            {
                if (_stratFacilityOrigins.Length == 0)
                {
                    return false;
                }

                Vec3 orig = _stratFacilityOrigins[0];
                // Long-range airborne recon vantage 20.0 km SSW of the target complex, 1,100 m AGL,
                // looking NNE across the Normandy landscape so the smoke erupts from zero, climbs
                // rapidly above 1 km, curves downwind, and streams eastward (left-to-right) across the horizon.
                double drift = Math.Clamp(t / 36.0, 0.0, 1.0);
                double camE = orig.X - 950.0 + 700.0 * drift;
                double camN = orig.Y - 20_000.0;
                double gCam = _ground.HeightAt(camE, camN);
                double camAlt = 1_050.0 + 180.0 * drift;

                // Keep the refinery fire base on the left third so the eastward wind banner fills the center/right.
                double lookE = orig.X + 780.0 + 520.0 * drift;
                double lookN = orig.Y + 120.0;
                double lookAlt = orig.Z + 440.0 + 360.0 * drift;

                FocusTerrainOnShowcase(orig.X, orig.Y - 8_500.0);
                desiredLook = SimBridge.ToGodot(new Vec3(lookE, lookN, lookAlt), _renderOrigin);
                desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, gCam + camAlt), _renderOrigin);
                fov = 23.0f;
                return true;
            }
            default:
                return false;
        }
    }

    private bool TryStepMajorTargetsShowcase(double t)
    {
        switch (_lwShowcaseScenario)
        {
            case "major-target-pullback":
            {
                if (_strategicResolver is null || _stratActiveFacilities.Length == 0)
                {
                    return true;
                }

                uint facId = _stratActiveFacilities[0].Id;
                Vec3 orig = _stratFacilityOrigins[0];

                if (!_lwShowcasePrimaryTriggered && t >= 1.6)
                {
                    _lwShowcasePrimaryTriggered = true;
                    // Primary raid salvo strikes oil tanks + ammo magazine + filling hall.
                    _strategicResolver.ApplyOrdnanceHit(facId, 1, 2600.0, 120.0, 320.0); // Tank_01
                    _strategicResolver.ApplyOrdnanceHit(facId, 2, 2600.0, 120.0, 320.0); // Tank_02
                    _strategicResolver.ApplyOrdnanceHit(facId, 7, 3400.0, 140.0, 420.0); // Magazine_01 (ammo cascade)
                    _strategicResolver.ApplyOrdnanceHit(facId, 9, 2800.0, 110.0, 300.0); // FillingHall
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(orig.X - 62.0, orig.Y - 18.0, _stratComponentHeights[1] + 2.0),
                        42.0, 650.0, WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel,
                        ImpactMediumKind.ConcreteTarmac, FuelMassKg: 2600.0,
                        EventKind: DetonationEventKind.FuelDeflagration), isEcef: false);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(orig.X - 86.0, orig.Y + 28.0, _stratComponentHeights[7] + 2.0),
                        54.0, 1100.0, WarheadClass.HighCapacity, ExplosiveFillerKind.Tnt,
                        ImpactMediumKind.UrbanStructure, EventKind: DetonationEventKind.Explosive), isEcef: false);
                    GD.Print("[living-world-showcase] major-target-pullback: primary refinery + ammo depot strike");
                }

                if (!_lwShowcaseSecondaryTriggered && t >= 3.4)
                {
                    _lwShowcaseSecondaryTriggered = true;
                    _strategicResolver.ApplyOrdnanceHit(facId, 3, 2800.0, 120.0, 350.0); // Tank_03
                    _strategicResolver.ApplyOrdnanceHit(facId, 8, 3600.0, 140.0, 480.0); // Magazine_02
                    _strategicResolver.TryEnqueueCascade(facId, 3, StrategicCascadeKind.BleveFireball, 0.3, 1800.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 8, StrategicCascadeKind.PrimarySympathetic, 0.8, 2400.0, 1, isPrimary: true);
                    GD.Print("[living-world-showcase] major-target-pullback: Tank_03 BLEVE + Magazine_02 sympathetic blast");
                }

                if (!_lwShowcaseStage3Triggered && t >= 5.6)
                {
                    _lwShowcaseStage3Triggered = true;
                    _strategicResolver.ApplyOrdnanceHit(facId, 4, 2800.0, 120.0, 350.0); // Tank_04
                    _strategicResolver.ApplyOrdnanceHit(facId, 5, 2600.0, 120.0, 320.0); // Tank_05
                    _strategicResolver.TryEnqueueCascade(facId, 4, StrategicCascadeKind.BleveFireball, 0.4, 2000.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 5, StrategicCascadeKind.BleveFireball, 1.4, 1500.0, 1, isPrimary: true);
                }

                if (!_lwShowcaseStage4Triggered && t >= 8.2)
                {
                    _lwShowcaseStage4Triggered = true;
                    _strategicResolver.ApplyOrdnanceHit(facId, 0, 3600.0, 140.0, 420.0); // CrackingTower
                    _strategicResolver.ApplyOrdnanceHit(facId, 6, 2600.0, 120.0, 320.0); // Tank_06
                    _strategicResolver.TryEnqueueCascade(facId, 0, StrategicCascadeKind.BleveFireball, 0.5, 2200.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 6, StrategicCascadeKind.BleveFireball, 1.8, 1600.0, 1, isPrimary: true);
                }

                return true;
            }
            case "fuel-train-destruction":
            {
                if (_trains is null || _trains.Count == 0 || _railGraph is null || _railState is null)
                {
                    return true;
                }

                TrainConsist consist = _trains.GetConsist(0);
                if (!_lwShowcasePrimaryTriggered && t >= 2.6)
                {
                    _lwShowcasePrimaryTriggered = true;
                    Vec3 locoPos = consist.Cars[0].WorldPosition;
                    Vec3 car3Pos = consist.CarCount > 3 ? consist.Cars[3].WorldPosition : locoPos;
                    Vec3 car4Pos = consist.CarCount > 4 ? consist.Cars[4].WorldPosition : locoPos;
                    _railState.ApplyBlast(_railGraph, locoPos.X + 16.0, locoPos.Y, 14.0, (uint)_tick);
                    _trains.ApplyBlast(locoPos, 28.0, 520.0, _heightmap);
                    _trains.ApplyBlast(car3Pos, 28.0, 880.0, _heightmap);
                    _trains.ApplyBlast(car4Pos, 28.0, 880.0, _heightmap);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(locoPos.X + 14.0, locoPos.Y, locoPos.Z + 1.0),
                        24.0, 240.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt,
                        ImpactMediumKind.SoilGrass), isEcef: false);
                    GD.Print("[living-world-showcase] fuel-train-destruction: track cut & first fuel-car BLEVEs");
                }

                if (!_lwShowcaseSecondaryTriggered && t >= 4.4)
                {
                    _lwShowcaseSecondaryTriggered = true;
                    int idx6 = Math.Min(6, consist.CarCount - 1);
                    int idx9 = Math.Min(9, consist.CarCount - 1);
                    _trains.ApplyBlast(consist.Cars[idx6].WorldPosition, 28.0, 920.0, _heightmap);
                    _trains.ApplyBlast(consist.Cars[idx9].WorldPosition, 30.0, 820.0, _heightmap);
                    GD.Print("[living-world-showcase] fuel-train-destruction: secondary tanker BLEVE + ammo wagon cook-off");
                }

                if (!_lwShowcaseStage3Triggered && t >= 6.4)
                {
                    _lwShowcaseStage3Triggered = true;
                    int idx5 = Math.Min(5, consist.CarCount - 1);
                    int idx7 = Math.Min(7, consist.CarCount - 1);
                    _trains.ApplyBlast(consist.Cars[idx5].WorldPosition, 28.0, 920.0, _heightmap);
                    _trains.ApplyBlast(consist.Cars[idx7].WorldPosition, 28.0, 920.0, _heightmap);
                }

                return true;
            }
            case "major-target-long-range":
            {
                if (_strategicResolver is null || _stratActiveFacilities.Length == 0)
                {
                    return true;
                }

                uint facId = _stratActiveFacilities[0].Id;
                Vec3 orig = _stratFacilityOrigins[0];

                // t = 0..1.5 s: clear horizon with no smoke yet, proving real-time development from zero.
                if (!_lwShowcasePrimaryTriggered && t >= 1.5)
                {
                    _lwShowcasePrimaryTriggered = true;
                    _strategicResolver.ApplyOrdnanceHit(facId, 1, 3000.0, 140.0, 420.0); // Tank_01
                    _strategicResolver.ApplyOrdnanceHit(facId, 2, 3000.0, 140.0, 420.0); // Tank_02
                    _strategicResolver.ApplyOrdnanceHit(facId, 7, 3800.0, 140.0, 550.0); // Magazine_01
                    _strategicResolver.ApplyOrdnanceHit(facId, 8, 3800.0, 140.0, 550.0); // Magazine_02
                    _strategicResolver.TryEnqueueCascade(facId, 1, StrategicCascadeKind.BleveFireball, 0.2, 2600.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 7, StrategicCascadeKind.PrimarySympathetic, 0.4, 3200.0, 1, isPrimary: true);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(orig.X, orig.Y, orig.Z + 8.0),
                        110.0, 3800.0, WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel,
                        ImpactMediumKind.ConcreteTarmac, FuelMassKg: 6500.0,
                        EventKind: DetonationEventKind.FuelDeflagration), isEcef: false);
                    GD.Print("[living-world-showcase] major-target-long-range: distant refinery + ammo depot strike (21.5 km)");
                }

                if (!_lwShowcaseSecondaryTriggered && t >= 4.0)
                {
                    _lwShowcaseSecondaryTriggered = true;
                    _strategicResolver.ApplyOrdnanceHit(facId, 0, 3800.0, 140.0, 480.0); // CrackingTower
                    _strategicResolver.ApplyOrdnanceHit(facId, 3, 3000.0, 140.0, 420.0); // Tank_03
                    _strategicResolver.ApplyOrdnanceHit(facId, 4, 3000.0, 140.0, 420.0); // Tank_04
                    _strategicResolver.TryEnqueueCascade(facId, 0, StrategicCascadeKind.BleveFireball, 0.3, 2800.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 3, StrategicCascadeKind.BleveFireball, 1.2, 2200.0, 1, isPrimary: true);
                }

                if (!_lwShowcaseStage3Triggered && t >= 7.5)
                {
                    _lwShowcaseStage3Triggered = true;
                    _strategicResolver.ApplyOrdnanceHit(facId, 5, 3000.0, 140.0, 420.0); // Tank_05
                    _strategicResolver.ApplyOrdnanceHit(facId, 6, 3000.0, 140.0, 420.0); // Tank_06
                    _strategicResolver.ApplyOrdnanceHit(facId, 9, 3200.0, 140.0, 400.0); // FillingHall
                    _strategicResolver.TryEnqueueCascade(facId, 5, StrategicCascadeKind.BleveFireball, 0.4, 2400.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 8, StrategicCascadeKind.PrimarySympathetic, 1.0, 2600.0, 1, isPrimary: true);
                }

                return true;
            }
            default:
                return false;
        }
    }
}
