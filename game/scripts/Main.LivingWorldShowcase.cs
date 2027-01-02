using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Opt-in <c>--living-world-showcase &lt;scenario&gt;</c> deterministic staging harness for
/// showcasing Specs 0062–0068 (ADRs 0031–0037) in rendered video captures. Zero effect when
/// omitted and never enabled during legacy <c>--*-test</c> harnesses.
/// </summary>
public partial class Main : Node3D
{
    private sealed class DeepChannelShowcaseWater : INavigableWaterQuery
    {
        private readonly double _surfaceM;
        public DeepChannelShowcaseWater(double surfaceM = 0.0) => _surfaceM = surfaceM;

        public void SampleWater(double eastMeters, double northMeters, out WaterSample sample) =>
            sample = new WaterSample(
                IsWater: true,
                SurfaceElevationM: _surfaceM,
                BedElevationM: _surfaceM - 48.0,
                WaterDepthM: 48.0,
                ShoreClearanceM: 6000.0,
                IsInlandWaterway: false);
    }

    private string? _lwShowcaseScenario;
    private double _lwShowcaseCenterE;
    private double _lwShowcaseCenterN;
    private double _lwShowcaseElapsedSec;
    private bool _lwShowcaseSubAlerted;
    private bool _lwShowcasePrimaryTriggered;
    private bool _lwShowcaseConvoyAlerted;
    private double _lwShowcaseConvoyYawRad;
    private const double ShowcaseConvoySearchM = 2_000.0;
    private const double ShowcaseConvoyRouteM = 450.0;
    private bool _lwShowcaseSecondaryTriggered;
    private double _lwShowcaseTracerAccumSec;
    private double _lwShowcaseFlakBurstAccumSec;
    private int _lwShowcaseTracerSeq;
    private int _lwShowcaseFlakSeq;
    private bool _lwShowcaseCamInit;
    private bool _lwShowcaseFormationsLogged;
    private uint _lwShowcaseLoggedVesselId;
    private uint _lwShowcaseTrackedVesselId;
    private long _lwShowcaseLastOriginEpoch = -1;
    private uint _lwShowcaseLastCamVesselId;
    private Vector3 _lwShowcaseCamLook;
    private Vector3 _lwShowcaseCamPos;

    private void ResetShowcaseMaritimeCameraLock()
    {
        if (IsStagedMaritimeShowcase())
        {
            return;
        }

        _lwShowcaseTrackedVesselId = 0;
        _lwShowcaseLoggedVesselId = 0;
        _lwShowcaseCamInit = false;
    }

    private bool TryUpdateLivingWorldShowcaseCamera(double delta)
    {
        if (_lwShowcaseScenario is null || _camera is null || _sim is null)
        {
            return false;
        }

        double subTickFraction = GetLivingWorldSubTickFraction();
        float maritimeAlpha = GetLivingWorldMaritimeAlpha();
        double t = _lwShowcaseElapsedSec + _livingWorldAccumSec + subTickFraction * PhysicsDt;
        Vector3 desiredPos;
        Vector3 desiredLook;
        Vector3 lookUp = Vector3.Up;
        float fov = 46.0f;

        switch (_lwShowcaseScenario)
        {
            case "formations":
            {
                if (_bombers.Count == 0)
                {
                    return false;
                }

                int leadIndex = _bomberFormation?.LeaderIndex is int li && li >= 0 && li < _bombers.Count ? li : 0;
                Basis leadBasis = SimBridge.ToGodot(_bombers[leadIndex].Sim.State.Orientation);
                Vector3 sum = Vector3.Zero;
                int alive = 0;
                for (int i = 0; i < _bombers.Count; i++)
                {
                    if (_bombers[i].Down) continue;
                    sum += SimBridge.ToGodot(_bombers[i].Sim.State.Position, _renderOrigin);
                    alive++;
                }

                Vector3 boxCenter = alive > 0
                    ? sum / alive
                    : SimBridge.ToGodot(_bombers[leadIndex].Sim.State.Position, _renderOrigin);
                float maxRadius = 120.0f;
                for (int i = 0; i < _bombers.Count; i++)
                {
                    if (_bombers[i].Down) continue;
                    float d = SimBridge.ToGodot(_bombers[i].Sim.State.Position, _renderOrigin).DistanceTo(boxCenter);
                    if (d > maxRadius) maxRadius = d;
                }
                if (!_lwShowcaseFormationsLogged)
                {
                    _lwShowcaseFormationsLogged = true;
                    GD.Print($"[living-world-showcase] formations alive={alive} maxRadius={maxRadius:F1}m center={boxCenter}");
                }
                // Front-starboard 3/4 sweep keeping all 12 B-17Gs stacked diagonally against the sky/clouds.
                double sweep = Math.Clamp(t / 16.0, 0.0, 1.0);
                float angle = (float)(0.42 + sweep * 0.68);
                Vector3 fwd = new Vector3(-leadBasis.Z.X, 0.0f, -leadBasis.Z.Z);
                if (fwd.LengthSquared() < 1e-4f) fwd = Vector3.Forward;
                fwd = fwd.Normalized();
                Vector3 right = fwd.Cross(Vector3.Up).Normalized();
                float horizDist = Math.Clamp(maxRadius * 1.48f, 360.0f, 560.0f);
                const float vertOffset = -30.0f;
                desiredLook = boxCenter;
                desiredPos = boxCenter
                    + fwd * (MathF.Cos(angle) * horizDist)
                    + right * (MathF.Sin(angle) * horizDist)
                    + Vector3.Up * vertOffset;
                fov = 46.0f;
                break;
            }
            case "train-busting":
            {
                if (_trains is null || _trains.Count == 0)
                {
                    return false;
                }

                TrainConsist consist = _trains.GetConsist(0);
                _trains.GetInterpolatedCarPose(0, 0, subTickFraction, out Vec3 locoEnu, out _, out _, out _);
                int midCar = Math.Min(3, consist.CarCount - 1);
                _trains.GetInterpolatedCarPose(0, midCar, subTickFraction, out Vec3 midEnu, out _, out _, out _);
                double uPost = Math.Clamp((t - 6.4) / 4.2, 0.0, 1.0);
                uPost = uPost * uPost * (3.0 - 2.0 * uPost); // smoothstep

                // Pre-strike: close low 3/4 tracking sweep showing BR 01 loco, armored gun car, and rolling stock.
                // Post-strike: smoothly pull back and elevate so the track cut, derailed loco, and burning cars
                // remain crisp above the blast dust instead of getting buried in smoke.
                double locoWeight = 0.58 - 0.24 * uPost;
                Vec3 focusEnu = new(
                    locoWeight * locoEnu.X + (1.0 - locoWeight) * midEnu.X,
                    locoWeight * locoEnu.Y + (1.0 - locoWeight) * midEnu.Y,
                    locoWeight * locoEnu.Z + (1.0 - locoWeight) * midEnu.Z);
                desiredLook = SimBridge.ToGodot(focusEnu, _renderOrigin) + Vector3.Up * (float)(3.2 + 2.2 * uPost);
                FocusTerrainOnShowcase(focusEnu.X, focusEnu.Y);

                double panPre = Math.Clamp(t / 6.8, 0.0, 1.0);
                double panPost = Math.Clamp((t - 6.8) / 9.2, 0.0, 1.0);
                double eastOff = (42.0 - panPre * 28.0) * (1.0 - uPost) + (12.0 - panPost * 56.0) * uPost;
                double southOff = 44.0 + panPre * 8.0 + uPost * 42.0;
                double camAlt = 19.0 + panPre * 4.0 + uPost * 31.0;
                double camE = focusEnu.X + eastOff;
                double camN = focusEnu.Y - southOff;
                double g = _ground.HeightAt(camE, camN);
                desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, g + camAlt), _renderOrigin);
                fov = (float)(44.0 + 3.0 * uPost);
                break;
            }
            case "convoy-strike":
            {
                if (_groundVehicles is null || _groundVehicles.Count == 0)
                {
                    return false;
                }

                int idxA = Math.Min(3, _groundVehicles.Count - 1);
                int idxB = Math.Min(4, _groundVehicles.Count - 1);
                _groundVehicles.GetInterpolatedPose(idxA, subTickFraction, out Vec3 pA, out _, out _, out _);
                _groundVehicles.GetInterpolatedPose(idxB, subTickFraction, out Vec3 pB, out _, out _, out _);
                Vec3 midEnu = new(0.5 * (pA.X + pB.X), 0.5 * (pA.Y + pB.Y), 0.5 * (pA.Z + pB.Z));
                desiredLook = SimBridge.ToGodot(midEnu, _renderOrigin) + Vector3.Up * 1.8f;
                FocusTerrainOnShowcase(midEnu.X, midEnu.Y);
                double uPost = Math.Clamp((t - 5.8) / 3.2, 0.0, 1.0);
                uPost = uPost * uPost * (3.0 - 2.0 * uPost);
                double panPre = Math.Clamp(t / 6.5, 0.0, 1.0);
                double panPost = Math.Clamp((t - 6.5) / 9.5, 0.0, 1.0);
                double ahead = (42.0 - panPre * 28.0) * (1.0 - uPost) + (14.0 - panPost * 42.0) * uPost;
                double toTheRight = 38.0 + panPre * 8.0 + uPost * 24.0;
                double camAlt = 17.0 + panPre * 4.0 + uPost * 16.0;
                double dirE = DeterministicMath.Cos(_lwShowcaseConvoyYawRad);
                double dirN = DeterministicMath.Sin(_lwShowcaseConvoyYawRad);
                double camE = midEnu.X + dirE * ahead + dirN * toTheRight;
                double camN = midEnu.Y + dirN * ahead - dirE * toTheRight;
                double g = _ground.HeightAt(camE, camN);
                desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, g + camAlt), _renderOrigin);
                fov = (float)(40.0 + 3.0 * uPost);
                break;
            }
            case "maritime-uboat":
            case "destroyer-v-class":
            {
                if (_vessels.Count < 1)
                {
                    return false;
                }

                _vessels[0].GetInterpolatedPose(maritimeAlpha, out double v0E, out double v0N, out _, out _, out _, out _, out _);
                if (_lwShowcaseScenario == "destroyer-v-class")
                {
                    Vec3 focusEnu = new(v0E, v0N, 0.0);
                    desiredLook = SimBridge.ToGodot(focusEnu, _renderOrigin) + Vector3.Up * 5.0f;
                    double drift = Math.Clamp(t / 18.0, 0.0, 1.0);
                    double camE = focusEnu.X + 76.0 - drift * 22.0;
                    double camN = focusEnu.Y - 68.0 + drift * 12.0;
                    desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, 26.0), _renderOrigin);
                    fov = 48.0f;
                }
                else
                {
                    Vec3 focusEnu = new(v0E + 6.0, v0N - 8.0, 0.0);
                    desiredLook = SimBridge.ToGodot(focusEnu, _renderOrigin) + Vector3.Up * 8.0f;
                    double drift = Math.Clamp(t / 18.0, 0.0, 1.0);
                    double camE = focusEnu.X + 145.0 - drift * 80.0;
                    double camN = focusEnu.Y - 175.0 - drift * 20.0;
                    double camAlt = 56.0 + drift * 12.0;
                    desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, camAlt), _renderOrigin);
                    fov = 46.0f;
                }
                break;
            }
            case "channel-traffic":
            case "biscay-traffic":
            case "channel-docked":
            case "biscay-docked":
            {
                if (!TryComputeRealMaritimeShowcaseCamera(
                        t,
                        wantDocked: _lwShowcaseScenario is "channel-docked" or "biscay-docked",
                        out desiredPos,
                        out desiredLook,
                        out lookUp,
                        out fov))
                {
                    return false;
                }
                break;
            }
            case "channel-convoy":
            case "biscay-convoy":
            {
                if (!TryComputeConvoyShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov))
                {
                    return false;
                }
                break;
            }
            case "naval-torpedo-strike":
            {
                if (!TryComputeNavalTorpedoShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov))
                {
                    return false;
                }
                break;
            }
            case "harbour-docked":
            {
                if (!TryComputeHarbourShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov))
                {
                    return false;
                }
                break;
            }
            case "france-trains":
            case "england-trains":
            case "station-idling":
            {
                if (!TryComputeRealTrainShowcaseCamera(
                        t,
                        wantParked: _lwShowcaseScenario == "station-idling",
                        out desiredPos,
                        out desiredLook,
                        out lookUp,
                        out fov))
                {
                    return false;
                }
                break;
            }
            case "road-traffic":
            {
                if (!TryComputeRoadTrafficShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov))
                {
                    return false;
                }
                break;
            }
            case "med-maritime":
            {
                if (!TryComputeMedMaritimeShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov))
                {
                    return false;
                }
                break;
            }
            case "air-traffic":
            {
                if (!TryComputeAirTrafficShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov))
                {
                    return false;
                }
                break;
            }
            case "aaa-raid":
            {
                if (_aaaSiteOrigins.Length == 0)
                {
                    return false;
                }

                Vec3 orig = _aaaSiteOrigins[0];
                double upLook = 20.0 + Math.Sin(Math.Clamp(t / 16.0, 0.0, 1.0) * Math.PI) * 14.0;
                desiredLook = SimBridge.ToGodot(orig, _renderOrigin) + Vector3.Up * (float)upLook;
                double drift = Math.Clamp(t / 16.0, 0.0, 1.0);
                double camE = orig.X + 96.0 - drift * 36.0;
                double camN = orig.Y - 102.0;
                double g = _ground.HeightAt(camE, camN);
                desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, g + 42.0), _renderOrigin);
                fov = 52.0f;
                break;
            }
            case "strategic-refinery":
            {
                if (_stratFacilityOrigins.Length == 0)
                {
                    return false;
                }

                Vec3 orig = _stratFacilityOrigins[0];
                desiredLook = SimBridge.ToGodot(orig, _renderOrigin) + Vector3.Up * 34.0f;
                double az = -0.62 + Math.Clamp(t / 20.0, 0.0, 1.0) * (22.0 * Math.PI / 180.0);
                const double dist = 245.0;
                double camE = orig.X + Math.Sin(az) * dist;
                double camN = orig.Y - Math.Cos(az) * dist;
                double g = _ground.HeightAt(camE, camN);
                desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, g + 108.0), _renderOrigin);
                fov = 48.0f;
                break;
            }
            case "major-target-pullback":
            case "fuel-train-destruction":
            case "major-target-long-range":
            {
                if (!TryComputeMajorTargetsShowcaseCamera(
                        t, subTickFraction, out desiredPos, out desiredLook, out lookUp, out fov))
                {
                    return false;
                }
                break;
            }
            default:
                return false;
        }

        _aircraft.SetCockpitView(false, _useHeroCockpit);
        _aircraft.SetCockpitPanelOffset(Vector3.Zero);

        bool snapCam = !_lwShowcaseCamInit
            || _renderOrigin.Epoch != _lwShowcaseLastOriginEpoch
            || _lwShowcaseTrackedVesselId != _lwShowcaseLastCamVesselId
            || _lwShowcaseTrackedTrainId != _lwShowcaseLastCamTrainId
            || desiredPos.DistanceTo(_lwShowcaseCamPos) > 1000.0f;
        if (snapCam)
        {
            _lwShowcaseCamPos = desiredPos;
            _lwShowcaseCamLook = desiredLook;
            _lwShowcaseCamInit = true;
            _lwShowcaseLastOriginEpoch = _renderOrigin.Epoch;
            _lwShowcaseLastCamVesselId = _lwShowcaseTrackedVesselId;
            _lwShowcaseLastCamTrainId = _lwShowcaseTrackedTrainId;
        }
        else
        {
            float alpha = 1.0f - MathF.Exp((float)(-Math.Max(0.0, delta) * 6.5));
            _lwShowcaseCamPos = _lwShowcaseCamPos.Lerp(desiredPos, alpha);
            _lwShowcaseCamLook = _lwShowcaseCamLook.Lerp(desiredLook, alpha);
        }

        _camera.Fov = fov;
        _camera.GlobalPosition = _lwShowcaseCamPos;
        if (_lwShowcaseCamPos.DistanceSquaredTo(_lwShowcaseCamLook) > 1.0f)
        {
            _camera.LookAt(_lwShowcaseCamLook, lookUp);
        }

        return true;
    }

    private bool TryComputeRealMaritimeShowcaseCamera(
        double t,
        bool wantDocked,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        desiredPos = Vector3.Zero;
        desiredLook = Vector3.Zero;
        lookUp = Vector3.Up;
        fov = 46.0f;

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        SyncLivingWorldMaritimeBubble(focus.X, focus.Y, force: _vessels.Count == 0);

        int slot = _lwShowcaseTrackedVesselId != 0
            ? FindPromotedMaritimeSlotById(_lwShowcaseTrackedVesselId)
            : -1;
        if (slot < 0)
        {
            slot = FindNearestPromotedMaritimeSlot(focus.X, focus.Y, wantDocked);
            if (slot < 0)
            {
                return false;
            }
            _lwShowcaseTrackedVesselId = _vessels[slot].Id;
            _lwShowcaseCamInit = false;
        }

        MaritimeVesselSim primary = _vessels[slot];
        float maritimeAlpha = GetLivingWorldMaritimeAlpha();
        primary.GetInterpolatedPose(
            maritimeAlpha,
            out double primE,
            out double primN,
            out double primElev,
            out _,
            out double primHdg,
            out _,
            out _);
        double lookE = primE;
        double lookN = primN;
        double lookZ = primElev + Math.Max(8.0, primary.Spec.FreeboardM * 1.1);
        double dist;
        double camAlt;
        double bearingRad;

        if (wantDocked)
        {
            // Blend toward the nearest neighbour berth within 6 km so harbour groups read together.
            double sumE = primE;
            double sumN = primN;
            int groupCount = 1;
            for (int s = 0; s < _vessels.Count; s++)
            {
                if (s == slot) continue;
                int mIdx = _vesselToMetaIndex[s];
                if (mIdx < 0 || !_maritimeActors[mIdx].IsDocked) continue;
                MaritimeVesselSim other = _vessels[s];
                if (other.State == SubmarineState.Sunk) continue;
                double dx = other.EastM - primE;
                double dy = other.NorthM - primN;
                if (dx * dx + dy * dy <= 6_000.0 * 6_000.0)
                {
                    sumE += other.EastM;
                    sumN += other.NorthM;
                    groupCount++;
                }
            }

            lookE = sumE / groupCount;
            lookN = sumN / groupCount;
            double sweep = Math.Clamp(t / 18.0, 0.0, 1.0);
            bearingRad = primHdg + 0.72 + sweep * 0.65;
            dist = Math.Max(primary.Spec.LengthM * 2.5, groupCount > 1 ? 680.0 : 420.0);
            camAlt = Math.Max(primary.Spec.LengthM * 0.42, 92.0);
            fov = 48.0f;
        }
        else
        {
            // Bow-to-stern 3/4 sweeping arc showing both hull superstructure and trailing Kelvin V-wake.
            double sweep = Math.Clamp(t / 18.0, 0.0, 1.0);
            bearingRad = primHdg + 0.85 + sweep * 1.35;
            dist = Math.Max(primary.Spec.LengthM * 2.15, 340.0);
            camAlt = Math.Max(primary.Spec.LengthM * 0.30, 56.0);
            lookE -= Math.Sin(primHdg) * (primary.Spec.LengthM * 0.32);
            lookN -= Math.Cos(primHdg) * (primary.Spec.LengthM * 0.32);
            fov = 48.0f;
        }

        if (_lwShowcaseLoggedVesselId != primary.Id)
        {
            _lwShowcaseLoggedVesselId = primary.Id;
            GD.Print($"[living-world-showcase] {_lwShowcaseScenario} tracking real vessel id={primary.Id} " +
                     $"spec={primary.Spec.Id} docked={wantDocked} E={primary.EastM:F0} N={primary.NorthM:F0} " +
                     $"hdg={primary.HeadingRad * (180.0 / Math.PI):F1}deg spd={primary.SpeedMs:F2}m/s " +
                     $"depth={primary.WaterDepthM:F1}m wake={primary.Wake.Intensity01:F2} promoted={_vessels.Count}");
        }

        double originE = _renderOrigin.East;
        double originN = _renderOrigin.North;
        GlobeRender? globe = _renderOrigin.Globe;
        GlobeGeodesy.Frame? anchor = globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        MaritimeVesselRenderer.ComputeLocalFrame(
            globe, lookE, lookN, lookZ, originE, originN, anchor,
            out desiredLook, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
        Vector3 offsetDir = eastAxis * (float)Math.Sin(bearingRad) + northAxis * (float)Math.Cos(bearingRad);
        desiredPos = desiredLook + offsetDir * (float)dist + upAxis * (float)(camAlt - lookZ);
        lookUp = upAxis;
        return true;
    }

    private int FindAaaSiteIndex(ushort siteId)
    {
        for (int i = 0; i < _aaaActiveSites.Length; i++)
        {
            if (_aaaActiveSites[i].Id == siteId)
            {
                return i;
            }
        }

        return -1;
    }

    private void BuildLivingWorldShowcase(LivingWorldCatalogs catalogs, MissionDate date, GlobeNavigation nav)
    {
        _lwShowcaseScenario = ReadUserOption("--living-world-showcase")?.Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(_lwShowcaseScenario))
        {
            _lwShowcaseScenario = null;
            return;
        }

        _lwShowcaseElapsedSec = 0.0;
        _lwShowcaseSubAlerted = false;
        _lwShowcasePrimaryTriggered = false;
        _lwShowcaseConvoyAlerted = false;
        _lwShowcaseSecondaryTriggered = false;
        _lwShowcaseTracerAccumSec = 0.0;
        _lwShowcaseFlakBurstAccumSec = 0.0;
        _lwShowcaseTracerSeq = 0;
        _lwShowcaseFlakSeq = 0;
        _lwShowcaseCamInit = false;
        _lwShowcaseFormationsLogged = false;
        _lwShowcaseLoggedVesselId = 0;
        _lwShowcaseTrackedVesselId = 0;
        _lwShowcaseLoggedTrainId = 0;
        _lwShowcaseTrackedTrainId = 0;
        _lwShowcaseLastOriginEpoch = -1;
        _lwShowcaseLastCamVesselId = 0;
        _lwShowcaseLastCamTrainId = 0;
        _lwShowcaseHasTrackRebuild = false;

        // Project a deterministic target centre ahead of the spawn point along heading.
        double spawnE = _spawnEast;
        double spawnN = _spawnNorth;
        double headingRad = _spawnHeadingRad;
        double fwdE = DeterministicMath.Sin(headingRad);
        double fwdN = DeterministicMath.Cos(headingRad);
        double groundAtSpawn = _ground.HeightAt(spawnE, spawnN);
        double altAgl = _spawnAltitudeAgl > 0.0 ? _spawnAltitudeAgl : Math.Max(160.0, _spawnAltitude - groundAtSpawn);
        double releaseSec = _scriptedReleaseTicks is { Length: > 0 } ? _scriptedReleaseTicks[0] / 240.0 : 2.0;
        double fallSec = Math.Sqrt(2.0 * Math.Max(40.0, altAgl) / 9.80665) * 1.07;
        double cruiseMs = 115.0;
        double leadDist = _lwShowcaseScenario switch
        {
            "train-busting" => 660.0,
            "convoy-strike" => 660.0,
            "maritime-uboat" => 740.0,
            "naval-torpedo-strike" => 900.0,
            "destroyer-v-class" => 650.0,
            "aaa-raid" => 820.0,
            "strategic-refinery" => 600.0,
            _ => Math.Clamp(cruiseMs * (releaseSec + fallSec), 320.0, 2600.0),
        };

        _lwShowcaseCenterE = spawnE + fwdE * leadDist;
        _lwShowcaseCenterN = spawnN + fwdN * leadDist;

        switch (_lwShowcaseScenario)
        {
            case "formations":
                StageShowcaseFormations();
                break;
            case "train-busting":
                StageShowcaseTrainBusting(catalogs, _lwShowcaseCenterE, _lwShowcaseCenterN);
                break;
            case "convoy-strike":
                StageShowcaseConvoyStrike(catalogs, _lwShowcaseCenterE, _lwShowcaseCenterN);
                break;
            case "maritime-uboat":
                StageShowcaseMaritimeUboat(catalogs, _lwShowcaseCenterE, _lwShowcaseCenterN);
                break;
            case "destroyer-v-class":
                StageShowcaseDestroyerVClass(catalogs, _lwShowcaseCenterE, _lwShowcaseCenterN);
                break;
            case "naval-torpedo-strike":
                StageShowcaseNavalTorpedoStrike(catalogs, _lwShowcaseCenterE, _lwShowcaseCenterN);
                break;
            case "channel-traffic":
            case "biscay-traffic":
            case "channel-docked":
            case "biscay-docked":
            case "channel-convoy":
            case "biscay-convoy":
            case "harbour-docked":
                GD.Print($"[living-world-showcase] observing real seeded maritime traffic scenario='{_lwShowcaseScenario}' " +
                         $"(actors={_maritimeActorCount}, berths={catalogs.MaritimeBerths.Count})");
                break;
            case "france-trains":
            case "england-trains":
            case "station-idling":
                GD.Print($"[living-world-showcase] observing real OSM rail traffic scenario='{_lwShowcaseScenario}' " +
                         $"(edges={_railGraph?.EdgeCount ?? 0}, yards={_railGraph?.YardCount ?? 0})");
                break;
            case "road-traffic":
            case "med-maritime":
            case "air-traffic":
                GD.Print($"[living-world-showcase] observing live 300 km singleplayer traffic scenario='{_lwShowcaseScenario}'");
                break;
            case "aaa-raid":
                StageShowcaseAaaRaid(catalogs, _lwShowcaseCenterE, _lwShowcaseCenterN);
                break;
            case "strategic-refinery":
                StageShowcaseStrategicRefinery(catalogs, _lwShowcaseCenterE, _lwShowcaseCenterN);
                break;
            case "major-target-pullback":
            case "fuel-train-destruction":
            case "major-target-long-range":
                StageMajorTargetsShowcase(catalogs, spawnE, spawnN);
                break;
            default:
                GD.PushWarning($"[living-world-showcase] unknown scenario '{_lwShowcaseScenario}'");
                _lwShowcaseScenario = null;
                break;
        }

        _ = date;
        _ = nav;
    }

    private void StageShowcaseFormations()
    {
        _flakFlag = true;
        EnsureFormationTacticsController();
        _formationTactics?.SetFlakThreat(true, headingAmpDeg: 14.0, altitudeAmpMeters: 120.0);
        GD.Print("[living-world-showcase] staged 'formations' (combat-box + tactical flak weave)");
    }

    private void StageShowcaseTrainBusting(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        // Build a 4 km east-west mainline corridor centred at the bomb impact point with a tunnel portal.
        double y = cy;
        var nodes = new[]
        {
            new RailNode(10, cx - 2200.0, y, RailNodeKind.Station, 1, 1435),
            new RailNode(11, cx - 200.0, y, RailNodeKind.Switch, 1, 1435),
            new RailNode(12, cx + 1000.0, y, RailNodeKind.TunnelPortal, 1, 1435),
            new RailNode(13, cx + 2200.0, y, RailNodeKind.Station, 1, 1435),
        };
        var edges = new[]
        {
            new RailEdge(5001, 0, 1, 0, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, 2000.0, 50000.0),
            new RailEdge(5002, 1, 2, 2, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, 1200.0, 50000.0),
            new RailEdge(5003, 2, 3, 4, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.Tunnel, 1435, 0, 1200.0, 50000.0),
        };
        var railData = new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = new[] { cx - 2200.0, cx - 200.0, cx - 200.0, cx + 1000.0, cx + 1000.0, cx + 2200.0 },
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
            SourcePinFingerprint = 0x5452_4149_4E30UL,
        };

        _railGraph = new RailNetworkGraph(railData);
        _railState = new RailNetworkState();
        _trains = new TrainConsistSim(catalogs.Vehicles, _railGraph, maxConsists: 4);

        string[] consistCars =
        {
            "br52_kriegslok",
            "tender_br52",
            "armoured_gun_car_bp42",
            "boxcar_g10",
            "tanker_zas",
            "ammo_wagon_de",
            "flak_flatcar_20mm",
            "tanker_zas",
            "coach_drg",
            "flatbed_ssys",
            "boxcar_g10",
            "flak_flatcar_20mm",
        };
        int[] route = { 0, 1, 2 };
        // Start locomotive ~110 m west of centre so at t = 6.8 s (18 m/s) the locomotive reaches the cut zone dead-centre.
        _trains.SpawnConsist(801u, route, consistCars, 2090.0, 18.0, _heightmap, null, seed: 0x5449_0001UL);
        GD.Print($"[living-world-showcase] staged 'train-busting' 12-car consist at E={cx:F0} N={cy:F0}");
    }

    private void StageShowcaseConvoyStrike(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        var route = new List<RoadEdgeSpan>();
        if (!_structures.TryBuildRoadRoute(cx, cy, ShowcaseConvoySearchM, ShowcaseConvoyRouteM,
                minWidthM: 4.0, openM: 45.0, speedLimitMs: 16.0, route))
        {
            GD.PushWarning($"[living-world-showcase] no road for a convoy near E={cx:F0} N={cy:F0}");
            return;
        }

        _groundVehicles = new GroundVehicleSim(catalogs.Vehicles, route.ToArray(), maxVehicles: 32);

        string[] column =
        {
            "sdkfz_222",
            "sdkfz_234",
            "opel_blitz_36",
            "opel_blitz_tanker",
            "opel_blitz_flatbed",
            "panzer_iv_h",
            "opel_blitz_tanker",
            "tiger_i",
            "wirbelwind",
            "sdkfz_7",
        };

        int leaderIdx = -1;
        // Tight 162 m column for clear framing, centred on the route.
        double leaderM = _groundVehicles.RouteLengthM * 0.5 + 60.0;
        for (int i = 0; i < column.Length; i++)
        {
            _groundVehicles.LocateOnRoute(leaderM - i * 18.0, out int startEdge, out double startArc);
            int idx = _groundVehicles.Spawn(
                entityId: (uint)(700 + i),
                archetypeId: column[i],
                startEdgeIndex: startEdge,
                startArcS: startArc,
                cruiseSpeedMs: 12.0,
                leaderIndex: leaderIdx,
                desiredSpacingM: 18.0,
                seed: 0xC047_0001UL + (ulong)i);
            if (leaderIdx < 0)
            {
                leaderIdx = idx;
            }
        }
        ref readonly GroundVehicleInstance middle = ref _groundVehicles.GetVehicleRef(3);
        _lwShowcaseConvoyYawRad = middle.YawRad;
        GD.Print($"[living-world-showcase] staged 'convoy-strike' 10-vehicle column on a mapped road at " +
                 $"E={middle.EastM:F0} N={middle.NorthM:F0} (route {_groundVehicles.RouteLengthM:F0} m, {route.Count} spans)");
    }

    private void StageShowcaseMaritimeUboat(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        _navWaterQuery = new NavigableWaterQuery(_heightmap, _waterMask);
        _vessels.Clear();

        var placements = new (uint Id, string Archetype, double OffE, double OffN, double HeadingRad)[]
        {
            (901u, "freighter", 0.0, 0.0, DeterministicMath.Pi * 0.5),
            (902u, "coastal-steamer", -480.0, 290.0, DeterministicMath.Pi * 0.5),
            (903u, "merchant-coaster-hh", 460.0, 260.0, DeterministicMath.Pi * 0.5),
            (904u, "type-viic-uboat", 360.0, -340.0, DeterministicMath.Pi * 0.46),
            (905u, "destroyer", -360.0, -360.0, DeterministicMath.Pi * 0.5),
        };

        foreach (var p in placements)
        {
            if (catalogs.Vessels.TryGetById(p.Archetype, out MaritimeVesselSpec spec))
            {
                var vessel = new MaritimeVesselSim(p.Id, spec, cx + p.OffE, cy + p.OffN, p.HeadingRad);
                _vessels.Add(vessel);
            }
        }

        // Prime initial wakes and hydrostatics immediately over deep Channel water (12 s convoy warmup).
        var deepWater = new DeepChannelShowcaseWater(surfaceM: 0.0);
        var merchantCruise = new MaritimeControlInput(Throttle: 0.80, Rudder: 0.0);
        var uboatCruise = new MaritimeControlInput(Throttle: 0.55, Rudder: 0.0);
        var escortCruise = new MaritimeControlInput(Throttle: 0.34, Rudder: 0.0);
        for (int i = 0; i < _vessels.Count; i++)
        {
            MaritimeControlInput cmd = i == 3 ? uboatCruise : (i == 4 ? escortCruise : merchantCruise);
            for (int k = 0; k < 24; k++)
            {
                _vessels[i].Step(in cmd, deepWater, _weatherPreset, 0.5);
            }
        }

        GD.Print($"[living-world-showcase] staged 'maritime-uboat' {_vessels.Count} vessels at E={cx:F0} N={cy:F0}");
    }

    private void StageShowcaseDestroyerVClass(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        _navWaterQuery = new NavigableWaterQuery(_heightmap, _waterMask);
        _vessels.Clear();
        if (catalogs.Vessels.TryGetById("destroyer", out MaritimeVesselSpec spec))
        {
            _vessels.Add(new MaritimeVesselSim(910u, spec, cx, cy, DeterministicMath.Pi * 0.5));
        }

        var deepWater = new DeepChannelShowcaseWater(surfaceM: 0.0);
        var cruise = new MaritimeControlInput(Throttle: 0.78, Rudder: 0.0);
        for (int i = 0; i < _vessels.Count; i++)
        {
            for (int k = 0; k < 4; k++)
            {
                _vessels[i].Step(in cruise, deepWater, _weatherPreset, 0.25);
            }
        }

        GD.Print($"[living-world-showcase] staged 'destroyer-v-class' {_vessels.Count} vessel at E={cx:F0} N={cy:F0}");
    }

    private void StageShowcaseAaaRaid(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        _flakFlag = true;
        _searchlightsFlag = true;

        var units = new[]
        {
            new AaaSiteUnitPlacement { EquipmentId = "freya", OffsetEastM = -115.0, OffsetNorthM = 55.0, HeadingDeg = 180.0, Revetment = false },
            new AaaSiteUnitPlacement { EquipmentId = "wurzburg-riese", OffsetEastM = -55.0, OffsetNorthM = 30.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "kommandogeraet-40", OffsetEastM = 0.0, OffsetNorthM = 0.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "flakscheinwerfer-150", OffsetEastM = -40.0, OffsetNorthM = -65.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "flakscheinwerfer-150", OffsetEastM = 60.0, OffsetNorthM = -55.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 45.0, OffsetNorthM = 28.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -35.0, OffsetNorthM = -28.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "flak-105-39", OffsetEastM = 85.0, OffsetNorthM = 5.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "flakvierling-20mm", OffsetEastM = 15.0, OffsetNorthM = -42.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "flak-37mm", OffsetEastM = -85.0, OffsetNorthM = -20.0, HeadingDeg = 180.0, Revetment = true },
            new AaaSiteUnitPlacement { EquipmentId = "barrage-balloon", OffsetEastM = 110.0, OffsetNorthM = 75.0, HeadingDeg = 0.0, Revetment = false },
            new AaaSiteUnitPlacement { EquipmentId = "barrage-balloon", OffsetEastM = -95.0, OffsetNorthM = 95.0, HeadingDeg = 0.0, Revetment = false },
        };

        var site = new AaaSiteSpec
        {
            Id = 9001,
            Slug = "showcase-flak-battery",
            Name = "Showcase Heavy Flak & Radar Battery",
            Theatre = "europe-1944",
            Faction = AaaFaction.Axis,
            ExactLocalEast = cx,
            ExactLocalNorth = cy,
            SectorId = "showcase",
            Units = units,
        };

        double gz = _ground.HeightAt(cx, cy);
        _aaaActiveSites = new[] { site };
        _aaaSiteOrigins = new[] { new Vec3(cx, cy, gz) };
        _aaaUnitHeights = new double[units.Length];
        for (int u = 0; u < units.Length; u++)
        {
            _aaaUnitHeights[u] = _ground.HeightAt(cx + units[u].OffsetEastM, cy + units[u].OffsetNorthM);
        }
        _aaaRenderScratch = new AaaSiteUnitRenderItem[units.Length];
        _aaaModel = new AaaBatteryModel(_aaaActiveSites, _aaaSiteOrigins, catalogs.Aaa);
        GD.Print($"[living-world-showcase] staged 'aaa-raid' 12-unit battery at E={cx:F0} N={cy:F0}");
    }

    private void StageShowcaseStrategicRefinery(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        var components = new[]
        {
            new StrategicComponentSpec { Name = "CrackingTower", ProfileId = "synthetic-fuel-plant", OffsetEastM = 0.0, OffsetNorthM = 48.0, RadiusM = 18.0, HeightM = 42.0, ShapeKind = "cracking_tower", OutputWeight = 3.0 },
            new StrategicComponentSpec { Name = "Tank_01", ProfileId = "oil-refinery", OffsetEastM = -62.0, OffsetNorthM = -18.0, RadiusM = 13.0, HeightM = 13.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
            new StrategicComponentSpec { Name = "Tank_02", ProfileId = "oil-refinery", OffsetEastM = -30.0, OffsetNorthM = -18.0, RadiusM = 13.0, HeightM = 13.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
            new StrategicComponentSpec { Name = "Tank_03", ProfileId = "oil-refinery", OffsetEastM = 2.0, OffsetNorthM = -18.0, RadiusM = 13.0, HeightM = 13.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
            new StrategicComponentSpec { Name = "Tank_04", ProfileId = "oil-refinery", OffsetEastM = 34.0, OffsetNorthM = -18.0, RadiusM = 13.0, HeightM = 13.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
            new StrategicComponentSpec { Name = "Tank_05", ProfileId = "fuel-depot", OffsetEastM = -46.0, OffsetNorthM = 14.0, RadiusM = 12.0, HeightM = 12.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
            new StrategicComponentSpec { Name = "Tank_06", ProfileId = "fuel-depot", OffsetEastM = 48.0, OffsetNorthM = 14.0, RadiusM = 12.0, HeightM = 12.0, ShapeKind = "storage_tank", OutputWeight = 1.0 },
            new StrategicComponentSpec { Name = "Magazine_01", ProfileId = "ammo-depot", OffsetEastM = -86.0, OffsetNorthM = 28.0, RadiusM = 16.0, HeightM = 8.0, ShapeKind = "magazine", OutputWeight = 1.6 },
            new StrategicComponentSpec { Name = "Magazine_02", ProfileId = "ammo-depot", OffsetEastM = 82.0, OffsetNorthM = -4.0, RadiusM = 16.0, HeightM = 8.0, ShapeKind = "magazine", OutputWeight = 1.6 },
            new StrategicComponentSpec { Name = "FillingHall", ProfileId = "ammo-factory", OffsetEastM = 0.0, OffsetNorthM = -58.0, RadiusM = 22.0, HeightM = 12.0, ShapeKind = "sawtooth_hall", OutputWeight = 2.2 },
        };

        var facility = new StrategicFacilitySpec
        {
            Id = 9002u,
            Slug = "showcase-refinery-ammo-complex",
            Name = "Showcase Synthetic Refinery & Munitions Depot",
            Theatre = "europe-1944",
            Faction = "axis",
            Latitude = 49.18,
            Longitude = -0.37,
            Components = components,
        };

        double gz = _ground.HeightAt(cx, cy);
        _stratActiveFacilities = new[] { facility };
        _stratFacilityOrigins = new[] { new Vec3(cx, cy, gz) };
        _stratComponentHeights = new double[components.Length];
        for (int c = 0; c < components.Length; c++)
        {
            _stratComponentHeights[c] = _ground.HeightAt(cx + components[c].OffsetEastM, cy + components[c].OffsetNorthM);
        }
        _stratRenderScratch = new StrategicComponentRenderItem[components.Length];
        _strategicResolver = new StrategicHazardResolver(_stratActiveFacilities, _stratFacilityOrigins, catalogs.Hazards);
        GD.Print($"[living-world-showcase] staged 'strategic-refinery' 10-component complex at E={cx:F0} N={cy:F0}");
    }

    private void StepLivingWorldShowcase(double dt)
    {
        if (_lwShowcaseScenario is null || _sim is null)
        {
            return;
        }

        _lwShowcaseElapsedSec += dt;

        switch (_lwShowcaseScenario)
        {
            case "maritime-uboat":
            {
                var deepWater = new DeepChannelShowcaseWater(surfaceM: 0.0);
                // Keep all 5 GLB vessels advancing across open Channel water in the showcase.
                if (_vessels.Count >= 5)
                {
                    if (!_lwShowcaseSubAlerted && _lwShowcaseElapsedSec >= 3.2)
                    {
                        _lwShowcaseSubAlerted = true;
                        GD.Print("[living-world-showcase] Type VIIC U-boat spotted aircraft -> CRASH DIVE");
                    }

                    var merchantCmd = new MaritimeControlInput(Throttle: 0.80, Rudder: 0.0);
                    var escortCmd = new MaritimeControlInput(Throttle: 0.34, Rudder: 0.0);
                    var diveCmd = new MaritimeControlInput(
                        Throttle: 0.55, Rudder: _lwShowcaseSubAlerted ? 0.06 : 0.0, HostileAircraftAlert: _lwShowcaseSubAlerted, RequestDive: _lwShowcaseSubAlerted);
                    for (int i = 0; i < _vessels.Count; i++)
                    {
                        if (i == 3)
                        {
                            _vessels[i].Step(in diveCmd, deepWater, _weatherPreset, dt);
                        }
                        else if (i == 4)
                        {
                            _vessels[i].Step(in escortCmd, deepWater, _weatherPreset, dt);
                        }
                        else
                        {
                            _vessels[i].Step(in merchantCmd, deepWater, _weatherPreset, dt);
                        }
                    }

                    // Primary anti-shipping strike at t = 6.2 s: non-catastrophic hit so freighter lists & burns visibly.
                    if (!_lwShowcasePrimaryTriggered && _lwShowcaseElapsedSec >= 6.2)
                    {
                        _lwShowcasePrimaryTriggered = true;
                        MaritimeVesselSim freighter = _vessels[0];
                        var rocket = new MaritimeProjectileHit(
                            VesselHitZone.Midships, VesselWeaponKind.Rocket, 80.0, 110.0, 45.0, 26.0, IsIncendiary: true, IsWaterline: true, SideSign: 1.0);
                        freighter.ApplyProjectileHit(in rocket);
                        // Moderate near-miss water splash offset off starboard beam + compact deck incendiary burst on hull.
                        _detonationFx?.EnqueueEvent(new DetonationEvent(
                            new Vec3(freighter.EastM + 26.0, freighter.NorthM - 22.0, 0.5),
                            14.0, 60.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Aluminized, ImpactMediumKind.Water), isEcef: false);
                        _detonationFx?.EnqueueEvent(new DetonationEvent(
                            new Vec3(freighter.EastM, freighter.NorthM, 2.0),
                            14.0, 55.0, WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.ConcreteTarmac, FuelMassKg: 140.0), isEcef: false);
                    }

                    // Secondary bow strike at t = 12.0 s: progressive bow-down sinking across t = 12..18 s while staying visible.
                    if (!_lwShowcaseSecondaryTriggered && _lwShowcaseElapsedSec >= 12.0)
                    {
                        _lwShowcaseSecondaryTriggered = true;
                        MaritimeVesselSim freighter = _vessels[0];
                        var bowHit = new MaritimeProjectileHit(
                            VesselHitZone.Bow, VesselWeaponKind.DirectBomb, 120.0, 240.0, 160.0, 28.0, IsIncendiary: true, IsWaterline: true, SideSign: 1.0);
                        freighter.ApplyProjectileHit(in bowHit);
                        _detonationFx?.EnqueueEvent(new DetonationEvent(
                            new Vec3(freighter.EastM - 6.0, freighter.NorthM + 3.0, 2.5),
                            16.0, 75.0, WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.ConcreteTarmac, FuelMassKg: 180.0), isEcef: false);
                    }
                }
                break;
            }
            case "naval-torpedo-strike":
                StepShowcaseNavalTorpedoStrike(dt);
                break;
            case "train-busting":
            {
                if (!_lwShowcasePrimaryTriggered && _lwShowcaseElapsedSec >= 6.8 && _trains is not null && _trains.Count > 0 && _railGraph is not null && _railState is not null)
                {
                    _lwShowcasePrimaryTriggered = true;
                    TrainConsist consist = _trains.GetConsist(0);
                    Vec3 locoPos = consist.Cars[0].WorldPosition;
                    Vec3 tankPos = consist.CarCount > 4 ? consist.Cars[4].WorldPosition : locoPos;
                    Vec3 cutPos = new(locoPos.X + 16.0, locoPos.Y, locoPos.Z);
                    _railState.ApplyBlast(_railGraph, cutPos.X, cutPos.Y, 12.0, (uint)_tick);
                    _trains.ApplyBlast(locoPos, 32.0, 400.0, _heightmap);
                    _trains.ApplyBlast(tankPos, 24.0, 260.0, _heightmap);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        cutPos, 12.0, 50.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass), isEcef: false);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        tankPos, 14.0, 65.0, WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.SoilGrass, FuelMassKg: 90.0), isEcef: false);
                    GD.Print($"[living-world-showcase] train track cut & blast at E={locoPos.X:F0} N={locoPos.Y:F0}");
                }
                if (!_lwShowcaseSecondaryTriggered && _lwShowcaseElapsedSec >= 8.6 && _trains is not null && _trains.Count > 0)
                {
                    _lwShowcaseSecondaryTriggered = true;
                    TrainConsist consist = _trains.GetConsist(0);
                    Vec3 ammoPos = consist.CarCount > 5 ? consist.Cars[5].WorldPosition : consist.Cars[0].WorldPosition;
                    _trains.ApplyBlast(ammoPos, 24.0, 320.0, _heightmap);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        ammoPos, 15.0, 75.0, WarheadClass.MediumCapacity, ExplosiveFillerKind.RdxCompB, ImpactMediumKind.SoilGrass), isEcef: false);
                    GD.Print($"[living-world-showcase] train ammo wagon secondary blast at E={ammoPos.X:F0} N={ammoPos.Y:F0}");
                }
                break;
            }
            case "convoy-strike":
            {
                if (!_lwShowcaseConvoyAlerted && _lwShowcaseElapsedSec >= 3.2 && _groundVehicles is not null && _groundVehicles.Count > 0)
                {
                    _lwShowcaseConvoyAlerted = true;
                    for (int i = 0; i < _groundVehicles.Count; i++)
                    {
                        _groundVehicles.AlertAirAttack(i, 25.0);
                    }
                    GD.Print("[living-world-showcase] convoy alerted -> scattering onto verges");
                }
                if (!_lwShowcasePrimaryTriggered && _lwShowcaseElapsedSec >= 6.6 && _groundVehicles is not null && _groundVehicles.Count > 3)
                {
                    _lwShowcasePrimaryTriggered = true;
                    Vec3 tankerPos = _groundVehicles.GetVehicleRef(3).WorldPosition;
                    _groundVehicles.ApplyBlast(tankerPos, 34.0, 280.0);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        tankerPos, 18.0, 120.0, WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.ConcreteTarmac, FuelMassKg: 180.0), isEcef: false);
                    GD.Print($"[living-world-showcase] convoy tanker struck at E={tankerPos.X:F0} N={tankerPos.Y:F0}");
                }
                if (!_lwShowcaseSecondaryTriggered && _lwShowcaseElapsedSec >= 8.0 && _groundVehicles is not null && _groundVehicles.Count > 6)
                {
                    _lwShowcaseSecondaryTriggered = true;
                    Vec3 truckPos = _groundVehicles.GetVehicleRef(6).WorldPosition;
                    _groundVehicles.ApplyBlast(truckPos, 28.0, 220.0);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        truckPos, 15.0, 95.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.ConcreteTarmac), isEcef: false);
                    GD.Print($"[living-world-showcase] convoy second vehicle struck at E={truckPos.X:F0} N={truckPos.Y:F0}");
                }
                break;
            }
            case "aaa-raid":
            {
                // Keep lively glowing light-AAA tracer streams climbing toward the attacking bomber in dusk sky.
                _lwShowcaseTracerAccumSec += dt;
                if (_lwShowcaseTracerAccumSec >= 0.16 && _aaaActiveSites.Length > 0 && _aaaSiteRenderer is not null)
                {
                    _lwShowcaseTracerAccumSec = 0.0;
                    AaaSiteSpec site = _aaaActiveSites[0];
                    Vec3 orig = _aaaSiteOrigins[0];
                    Vec3 pPos = _sim.State.Position;
                    int idx = _lwShowcaseTracerSeq++ % 4;
                    int unitIdx = idx switch { 0 => 8, 1 => 9, 2 => 5, _ => 6 };
                    if (unitIdx < site.Units.Length && (_aaaModel?.GetUnitState(0, unitIdx) != AaaUnitState.Destroyed))
                    {
                        double jx = ((_lwShowcaseTracerSeq * 37) % 120) - 60.0;
                        double jy = ((_lwShowcaseTracerSeq * 53) % 120) - 60.0;
                        _aaaSiteRenderer.SpawnTracer(
                            orig.X + site.Units[unitIdx].OffsetEastM,
                            orig.Y + site.Units[unitIdx].OffsetNorthM,
                            _aaaUnitHeights[unitIdx] + 2.5,
                            pPos.X + jx,
                            pPos.Y + jy,
                            pPos.Z + 18.0,
                            isAxis: true);
                    }
                }
                // Trigger heavy flak bursts in the air above the battery every 0.9 s.
                _lwShowcaseFlakBurstAccumSec += dt;
                if (_lwShowcaseFlakBurstAccumSec >= 0.9 && _aaaSiteOrigins.Length > 0)
                {
                    _lwShowcaseFlakBurstAccumSec = 0.0;
                    Vec3 orig = _aaaSiteOrigins[0];
                    int s = _lwShowcaseFlakSeq++;
                    double offE = ((s * 67) % 180) - 90.0;
                    double offN = ((s * 43) % 140) - 70.0;
                    double alt = 95.0 + ((s * 29) % 85);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(orig.X + offE, orig.Y + offN, orig.Z + alt),
                        24.0, 8.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass), isEcef: false);
                }
                if (!_lwShowcasePrimaryTriggered && _lwShowcaseElapsedSec >= 7.0 && _aaaModel is not null && _aaaActiveSites.Length > 0)
                {
                    _lwShowcasePrimaryTriggered = true;
                    Vec3 orig = _aaaSiteOrigins[0];
                    _aaaModel.ApplyBlastDamage(new Vec3(orig.X - 45.0, orig.Y + 25.0, orig.Z), 55.0, 480.0);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(orig.X - 45.0, orig.Y + 25.0, orig.Z), 32.0, 480.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass), isEcef: false);
                }
                if (!_lwShowcaseSecondaryTriggered && _lwShowcaseElapsedSec >= 8.2 && _aaaModel is not null && _aaaActiveSites.Length > 0)
                {
                    _lwShowcaseSecondaryTriggered = true;
                    Vec3 orig = _aaaSiteOrigins[0];
                    _aaaModel.ApplyBlastDamage(new Vec3(orig.X + 45.0, orig.Y + 28.0, orig.Z), 45.0, 420.0);
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(orig.X + 45.0, orig.Y + 28.0, orig.Z), 30.0, 420.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass), isEcef: false);
                }
                break;
            }
            case "strategic-refinery":
            {
                if (!_lwShowcasePrimaryTriggered && _lwShowcaseElapsedSec >= 4.8 && _strategicResolver is not null && _stratActiveFacilities.Length > 0)
                {
                    _lwShowcasePrimaryTriggered = true;
                    uint facId = _stratActiveFacilities[0].Id;
                    _strategicResolver.ApplyOrdnanceHit(facId, 1, 2400.0, 120.0, 260.0); // Tank_01
                    _strategicResolver.ApplyOrdnanceHit(facId, 2, 2400.0, 120.0, 260.0); // Tank_02
                    _strategicResolver.ApplyOrdnanceHit(facId, 7, 3200.0, 140.0, 380.0); // Magazine_01 (ammo cascade!)
                    _strategicResolver.ApplyOrdnanceHit(facId, 9, 2800.0, 110.0, 300.0); // FillingHall
                    _strategicResolver.TryEnqueueCascade(facId, 3, StrategicCascadeKind.BleveFireball, 1.8, 1200.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 4, StrategicCascadeKind.BleveFireball, 3.8, 1400.0, 1, isPrimary: true);
                    _strategicResolver.TryEnqueueCascade(facId, 8, StrategicCascadeKind.PrimarySympathetic, 2.8, 1900.0, 1, isPrimary: true);
                    GD.Print("[living-world-showcase] strategic refinery BLEVE + ammo depot cook-offs triggered");
                }
                break;
            }
            default:
                TryStepMajorTargetsShowcase(_lwShowcaseElapsedSec);
                break;
        }
    }
}
