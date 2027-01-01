using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private CockpitCameraImpulseSample StepCockpitCameraImpulse(double delta, bool inCockpit)
    {
        if (_sim is null)
        {
            return CockpitCameraImpulseSample.Zero;
        }

        bool shakeAllowed = GameSettings.CockpitCameraShakeEnabled
            || _demoCockpitImpulseMode != CockpitCameraImpulseDemoMode.None;
        bool lockedOrSuppressed = _cockpitImpulseSuppressed || _lockCockpitLook || !shakeAllowed;
        if (inCockpit
            && !lockedOrSuppressed
            && _demoCockpitImpulseMode != CockpitCameraImpulseDemoMode.None
            && double.IsFinite(delta)
            && delta > 0.0)
        {
            _demoCockpitImpulseElapsed += Math.Min(delta, 0.1);
        }

        WeaponSystem weapons = _sim.Weapons;
        int slotCount = Math.Min(weapons.SlotCount, _cockpitImpulseLastSlotFired.Length);
        int cumulativeRounds = 0;
        double maxFiredCaliberMm = 0.0;
        if (!_cockpitImpulseWeaponInit)
        {
            for (int s = 0; s < slotCount; s++)
            {
                int count = weapons.SlotFiredCount(s);
                _cockpitImpulseLastSlotFired[s] = count;
                cumulativeRounds += count;
            }
            _cockpitImpulseWeaponInit = true;
        }
        else
        {
            for (int s = 0; s < slotCount; s++)
            {
                int count = weapons.SlotFiredCount(s);
                cumulativeRounds += count;
                if (count > _cockpitImpulseLastSlotFired[s])
                {
                    WeaponDefinition w = weapons.SlotDefinition(s);
                    double cal = CockpitCameraImpulseModel.InferCaliberMm(w.ProjectileMassKg, w.Damage);
                    if (cal > maxFiredCaliberMm)
                    {
                        maxFiredCaliberMm = cal;
                    }
                }
                _cockpitImpulseLastSlotFired[s] = count;
            }
        }

        bool onGround = _sim.Telemetry.OnGround;
        double vx = _sim.State.VelocityEnu.X;
        double vy = _sim.State.VelocityEnu.Y;
        double groundSpeedMs = DeterministicMath.Sqrt(vx * vx + vy * vy);
        double verticalSpeedMs = _sim.State.VelocityEnu.Z;
        double buffetIntensity = _sim.Telemetry.BuffetIntensity;
        GroundSurfaceKind groundSurface = onGround
            ? ResolveCockpitImpulseGroundSurface()
            : _cachedImpulseGroundSurface;

        if (!lockedOrSuppressed && inCockpit)
        {
            switch (_demoCockpitImpulseMode)
            {
                case CockpitCameraImpulseDemoMode.Cruise:
                    onGround = false;
                    buffetIntensity = 0.0;
                    cumulativeRounds = 0;
                    verticalSpeedMs = 0.0;
                    break;
                case CockpitCameraImpulseDemoMode.Buffet:
                    onGround = false;
                    buffetIntensity = Math.Max(buffetIntensity, 0.88);
                    break;
                case CockpitCameraImpulseDemoMode.Recoil:
                    onGround = false;
                    buffetIntensity = 0.0;
                    if (maxFiredCaliberMm <= 0.0)
                    {
                        maxFiredCaliberMm = CockpitCameraImpulseModel.ReferenceCannonCaliberMm;
                    }
                    break;
                case CockpitCameraImpulseDemoMode.Touchdown:
                    // Hold an airborne approach state until ~70 ms before screenshot capture
                    // (peak downward seat-suspension compression), then touch down crisply.
                    double captureTimeSec = _screenshotTicks > 0 ? _screenshotTicks / 240.0 : 2.5;
                    double triggerSec = Math.Max(0.4, captureTimeSec - 0.075);
                    if (!_demoCockpitImpulseTouchdownFired && _demoCockpitImpulseElapsed < triggerSec)
                    {
                        onGround = false;
                        verticalSpeedMs = -3.4;
                    }
                    else
                    {
                        _demoCockpitImpulseTouchdownFired = true;
                        onGround = true;
                        verticalSpeedMs = -3.4;
                        groundSpeedMs = Math.Max(groundSpeedMs, 34.0);
                    }
                    break;
            }
        }

        var input = new CockpitCameraImpulseInput(
            DeltaSeconds: delta,
            InCockpit: inCockpit,
            LockedView: lockedOrSuppressed,
            OnGround: onGround,
            GroundSpeedMs: groundSpeedMs,
            VerticalSpeedMs: verticalSpeedMs,
            BuffetIntensity: buffetIntensity,
            CumulativeRoundsFired: cumulativeRounds,
            WeaponCaliberMm: maxFiredCaliberMm > 0.0
                ? maxFiredCaliberMm
                : CockpitCameraImpulseModel.ReferenceCannonCaliberMm,
            GroundSurface: groundSurface);

        CockpitCameraImpulseSample sample = _cockpitImpulseModel.Step(in input);
        if (inCockpit && !lockedOrSuppressed && GameSettings.CockpitCameraShakeEnabled)
        {
            if (_detonationFx is { LastBlastImpulseAgeSec: < 0.45 } blastFx)
            {
                double fade = 1.0 - blastFx.LastBlastImpulseAgeSec / 0.45;
                double osc = Math.Sin(blastFx.LastBlastImpulseAgeSec * 52.0);
                float amp = (float)(0.016 * fade * fade * osc);
                Vector3 imp = blastFx.LastBlastImpulseLocal;
                sample = sample with
                {
                    EyeOffsetRightM = Math.Clamp(sample.EyeOffsetRightM + imp.X * amp, -0.018f, 0.018f),
                    EyeOffsetUpM = Math.Clamp(sample.EyeOffsetUpM + imp.Y * amp, -0.018f, 0.018f),
                    RollOffsetDeg = Math.Clamp(sample.RollOffsetDeg + imp.X * amp * 55.0f, -1.4f, 1.4f),
                    Active = true,
                };
            }
            if (_shockBuffetAgeSec < 0.45 && _shockBuffetStrength01 > 0.01f)
            {
                double fade = 1.0 - _shockBuffetAgeSec / 0.45;
                double osc = Math.Sin(_shockBuffetAgeSec * 58.0);
                float amp = (float)(0.015 * _shockBuffetStrength01 * fade * fade * osc);
                sample = sample with
                {
                    EyeOffsetRightM = Math.Clamp(sample.EyeOffsetRightM + _shockBuffetImpulseLocal.X * amp, -0.018f, 0.018f),
                    EyeOffsetUpM = Math.Clamp(sample.EyeOffsetUpM + _shockBuffetImpulseLocal.Y * amp, -0.018f, 0.018f),
                    RollOffsetDeg = Math.Clamp(sample.RollOffsetDeg + _shockBuffetImpulseLocal.X * amp * 52.0f, -1.4f, 1.4f),
                    Active = true,
                };
            }
        }
        return sample;
    }

    private GroundSurfaceKind ResolveCockpitImpulseGroundSurface()
    {
        if (_ground is not AirfieldSurface airfieldSurface)
        {
            return _cachedImpulseGroundSurface;
        }

        IReadOnlyList<AirfieldPlacementSpec> airfields = airfieldSurface.Airfields;
        double east = _sim.State.Position.X;
        double north = _sim.State.Position.Y;
        if (_globeFlight is { } globe)
        {
            (east, north) = globe.IntegrationLocalToGrid(east, north);
        }

        int matched = -1;
        for (int i = 0; i < airfields.Count; i++)
        {
            AirfieldPlacementSpec spec = airfields[i];
            double de = east - spec.CenterEast;
            double dn = north - spec.CenterNorth;
            if (Math.Abs(de) > spec.ClearBoundingHalfEast + 80.0
                || Math.Abs(dn) > spec.ClearBoundingHalfNorth + 80.0)
            {
                continue;
            }

            double along = de * spec.FwdE + dn * spec.FwdN;
            double across = de * spec.RightE + dn * spec.RightN;
            if (Math.Abs(along) <= spec.LengthMeters * 0.5 + 110.0
                && Math.Abs(across) <= spec.HalfWidthMeters + 140.0)
            {
                matched = i;
                break;
            }
        }

        if (matched == _cachedImpulseAirfieldIndex)
        {
            return _cachedImpulseGroundSurface;
        }

        _cachedImpulseAirfieldIndex = matched;
        AirfieldProfileLibrary lib = _impulseAirfieldProfileLibrary ?? AirfieldProfileLibrary.Fallback;
        if (matched >= 0)
        {
            AirfieldPlacementSpec spec = airfields[matched];
            AirfieldSurfaceProfile profile = spec.IsDefault
                ? lib.Resolve(null, _impulseAirfieldProfileOverride, _impulseAirfieldSurfaceOverride)
                : lib.Resolve(null, profileOverride: spec.ProfileId, surfaceOverride: null);
            _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface(
                profile.Id, profile.Surface, onAirfield: true);
        }
        else
        {
            _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface(
                _impulseAirfieldProfileOverride, AirfieldSurfaceType.Grass, onAirfield: false);
        }

        return _cachedImpulseGroundSurface;
    }

    private double SampleCinemaGroundHeight(double east, double north)
    {
        if (!double.IsFinite(east) || !double.IsFinite(north))
        {
            return 0.0;
        }

        double groundH = _ground is not null ? _ground.HeightAt(east, north) : 0.0;
        double mapH = _heightmap is not null ? _heightmap.HeightAt(east, north) : groundH;
        if (!double.IsFinite(groundH))
        {
            groundH = 0.0;
        }

        if (!double.IsFinite(mapH))
        {
            mapH = groundH;
        }

        return Math.Max(groundH, mapH);
    }

    private void ResetTrackCinemaTargetHysteresis()
    {
        _trackHeldKind = CinemaTargetKind.None;
        _trackHeldBomber = null;
        _trackHeldEnemy = null;
        _trackHeldStrike = null;
        _trackCandKind = CinemaTargetKind.None;
        _trackCandBomber = null;
        _trackCandEnemy = null;
        _trackCandStrike = null;
        _trackCandHoldSec = 0.0;
    }

    private void ClearTrackCandidate()
    {
        _trackCandKind = CinemaTargetKind.None;
        _trackCandBomber = null;
        _trackCandEnemy = null;
        _trackCandStrike = null;
        _trackCandHoldSec = 0.0;
    }

    private CinemaTargetInput ResolveTrackCinemaTarget(Vec3 playerPos, double deltaSeconds)
    {
        // Priority 1: Active bomber formation (formation centroid near the selected alive bomber).
        Bomber? nearestBomber = null;
        double nearestBomberDistSq = double.PositiveInfinity;
        Vec3 nearestBomberPos = Vec3.Zero;
        double heldBomberDistSq = double.PositiveInfinity;
        Vec3 heldBomberPos = Vec3.Zero;
        bool heldBomberAlive = false;

        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber b = _bombers[i];
            if (b.Down || b.Sim.Destroyed)
            {
                continue;
            }

            Vec3 bp = RenderTimePosition(b.Sim);
            double dSq = (bp - playerPos).LengthSquared;
            if (dSq < nearestBomberDistSq)
            {
                nearestBomberDistSq = dSq;
                nearestBomberPos = bp;
                nearestBomber = b;
            }

            if (_trackHeldKind == CinemaTargetKind.BomberFormation && ReferenceEquals(b, _trackHeldBomber))
            {
                heldBomberAlive = true;
                heldBomberDistSq = dSq;
                heldBomberPos = bp;
            }
        }

        if (nearestBomber is not null)
        {
            Bomber selectedBomber = nearestBomber;
            Vec3 selectedPos = nearestBomberPos;
            if (heldBomberAlive && !ReferenceEquals(nearestBomber, _trackHeldBomber))
            {
                bool sameCand = _trackCandKind == CinemaTargetKind.BomberFormation
                    && ReferenceEquals(_trackCandBomber, nearestBomber);
                bool switchNow = CameraCinemaModel.UpdateTargetSwitchHysteresis(
                    sameCand,
                    DeterministicMath.Sqrt(nearestBomberDistSq),
                    DeterministicMath.Sqrt(heldBomberDistSq),
                    deltaSeconds,
                    ref _trackCandHoldSec);
                if (!switchNow)
                {
                    _trackCandKind = CinemaTargetKind.BomberFormation;
                    _trackCandBomber = nearestBomber;
                    _trackCandEnemy = null;
                    _trackCandStrike = null;
                    selectedBomber = _trackHeldBomber!;
                    selectedPos = heldBomberPos;
                }
                else
                {
                    ClearTrackCandidate();
                }
            }
            else
            {
                ClearTrackCandidate();
            }

            _trackHeldKind = CinemaTargetKind.BomberFormation;
            _trackHeldBomber = selectedBomber;
            _trackHeldEnemy = null;
            _trackHeldStrike = null;

            const double clusterRadiusSq = 1500.0 * 1500.0;
            Vec3 sum = Vec3.Zero;
            int count = 0;
            for (int i = 0; i < _bombers.Count; i++)
            {
                Bomber b = _bombers[i];
                if (b.Down || b.Sim.Destroyed)
                {
                    continue;
                }

                Vec3 bp = RenderTimePosition(b.Sim);
                if ((bp - selectedPos).LengthSquared <= clusterRadiusSq)
                {
                    sum += bp;
                    count++;
                }
            }

            Vec3 centroid = count > 0 ? sum / count : selectedPos;
            return new CinemaTargetInput(true, centroid, CinemaTargetKind.BomberFormation);
        }

        // Priority 2: Nearest active enemy bandit (with 0.72x distance / 0.5 s hysteresis).
        Enemy? nearestEnemy = null;
        double nearestEnemyDistSq = double.PositiveInfinity;
        Vec3 nearestEnemyPos = Vec3.Zero;
        double heldEnemyDistSq = double.PositiveInfinity;
        Vec3 heldEnemyPos = Vec3.Zero;
        bool heldEnemyAlive = false;

        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy e = _enemies[i];
            if (e.Down || e.Sim.Destroyed)
            {
                continue;
            }

            Vec3 ep = RenderTimePosition(e.Sim);
            double dSq = (ep - playerPos).LengthSquared;
            if (dSq < nearestEnemyDistSq)
            {
                nearestEnemyDistSq = dSq;
                nearestEnemyPos = ep;
                nearestEnemy = e;
            }

            if (_trackHeldKind == CinemaTargetKind.EnemyBandit && ReferenceEquals(e, _trackHeldEnemy))
            {
                heldEnemyAlive = true;
                heldEnemyDistSq = dSq;
                heldEnemyPos = ep;
            }
        }

        if (nearestEnemy is not null)
        {
            Enemy selectedEnemy = nearestEnemy;
            Vec3 selectedPos = nearestEnemyPos;
            if (heldEnemyAlive && !ReferenceEquals(nearestEnemy, _trackHeldEnemy))
            {
                bool sameCand = _trackCandKind == CinemaTargetKind.EnemyBandit
                    && ReferenceEquals(_trackCandEnemy, nearestEnemy);
                bool switchNow = CameraCinemaModel.UpdateTargetSwitchHysteresis(
                    sameCand,
                    DeterministicMath.Sqrt(nearestEnemyDistSq),
                    DeterministicMath.Sqrt(heldEnemyDistSq),
                    deltaSeconds,
                    ref _trackCandHoldSec);
                if (!switchNow)
                {
                    _trackCandKind = CinemaTargetKind.EnemyBandit;
                    _trackCandBomber = null;
                    _trackCandEnemy = nearestEnemy;
                    _trackCandStrike = null;
                    selectedEnemy = _trackHeldEnemy!;
                    selectedPos = heldEnemyPos;
                }
                else
                {
                    ClearTrackCandidate();
                }
            }
            else
            {
                ClearTrackCandidate();
            }

            _trackHeldKind = CinemaTargetKind.EnemyBandit;
            _trackHeldBomber = null;
            _trackHeldEnemy = selectedEnemy;
            _trackHeldStrike = null;
            return new CinemaTargetInput(true, selectedPos, CinemaTargetKind.EnemyBandit);
        }

        // Priority 3: Nearest active strike target (with 0.72x distance / 0.5 s hysteresis).
        DamageTarget? nearestStrike = null;
        double nearestStrikeDistSq = double.PositiveInfinity;
        Vec3 nearestStrikePos = Vec3.Zero;
        double heldStrikeDistSq = double.PositiveInfinity;
        Vec3 heldStrikePos = Vec3.Zero;
        bool heldStrikeAlive = false;

        for (int i = 0; i < _missionTargets.Count; i++)
        {
            DamageTarget t = _missionTargets[i];
            if (!t.Alive)
            {
                continue;
            }

            Vec3 tp = CombatGridPosition(t.Position);
            double dSq = (tp - playerPos).LengthSquared;
            if (dSq < nearestStrikeDistSq)
            {
                nearestStrikeDistSq = dSq;
                nearestStrikePos = tp;
                nearestStrike = t;
            }

            if (_trackHeldKind == CinemaTargetKind.StrikeTarget && ReferenceEquals(t, _trackHeldStrike))
            {
                heldStrikeAlive = true;
                heldStrikeDistSq = dSq;
                heldStrikePos = tp;
            }
        }

        if (nearestStrike is not null)
        {
            DamageTarget selectedStrike = nearestStrike;
            Vec3 selectedPos = nearestStrikePos;
            if (heldStrikeAlive && !ReferenceEquals(nearestStrike, _trackHeldStrike))
            {
                bool sameCand = _trackCandKind == CinemaTargetKind.StrikeTarget
                    && ReferenceEquals(_trackCandStrike, nearestStrike);
                bool switchNow = CameraCinemaModel.UpdateTargetSwitchHysteresis(
                    sameCand,
                    DeterministicMath.Sqrt(nearestStrikeDistSq),
                    DeterministicMath.Sqrt(heldStrikeDistSq),
                    deltaSeconds,
                    ref _trackCandHoldSec);
                if (!switchNow)
                {
                    _trackCandKind = CinemaTargetKind.StrikeTarget;
                    _trackCandBomber = null;
                    _trackCandEnemy = null;
                    _trackCandStrike = nearestStrike;
                    selectedStrike = _trackHeldStrike!;
                    selectedPos = heldStrikePos;
                }
                else
                {
                    ClearTrackCandidate();
                }
            }
            else
            {
                ClearTrackCandidate();
            }

            _trackHeldKind = CinemaTargetKind.StrikeTarget;
            _trackHeldBomber = null;
            _trackHeldEnemy = null;
            _trackHeldStrike = selectedStrike;
            return new CinemaTargetInput(true, selectedPos, CinemaTargetKind.StrikeTarget);
        }

        ResetTrackCinemaTargetHysteresis();
        return CinemaTargetInput.None;
    }

    private void ApplyCinemaCameraPose(in CameraCinemaPose pose, double deltaSeconds)
    {
        Vector3 camPos = SimBridge.ToGodot(pose.PositionEnu, _renderOrigin);
        Vector3 lookTarget = SimBridge.ToGodot(pose.LookTargetEnu, _renderOrigin);

        Vector3 localUp;
        Vector3 fallbackFwd;
        if (_renderOrigin.Globe is { } globe)
        {
            Basis tangent = globe.Orientation(pose.PositionEnu, Basis.Identity);
            localUp = tangent.Y;
            fallbackFwd = -tangent.Z;
        }
        else
        {
            localUp = Vector3.Up;
            fallbackFwd = Vector3.Forward;
        }

        Vec3 safeUp = CameraCinemaModel.StepContinuousUpHint(
            ref _cinemaSmoothedUp,
            ref _hasCinemaSmoothedUp,
            new Vec3(lookTarget.X - camPos.X, lookTarget.Y - camPos.Y, lookTarget.Z - camPos.Z),
            new Vec3(localUp.X, localUp.Y, localUp.Z),
            new Vec3(fallbackFwd.X, fallbackFwd.Y, fallbackFwd.Z),
            deltaSeconds,
            reset: pose.ReplantedThisFrame);
        Vector3 upHint = new((float)safeUp.X, (float)safeUp.Y, (float)safeUp.Z);

        _camera.Fov = (float)pose.FovDegrees;
        _camera.GlobalPosition = camPos;
        if ((lookTarget - camPos).LengthSquared() > 1e-6f)
        {
            _camera.LookAt(lookTarget, upHint);
        }
    }

    private void UpdateCinemaCameraBadge(bool cinemaCamera)
    {
        if (_cinemaCameraBadge is null)
        {
            return;
        }

        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        bool visible = _hudVisible && !paused && cinemaCamera;
        _cinemaCameraBadge.Visible = visible;
        if (!visible)
        {
            return;
        }

        string text = CameraCinemaModel.FormatCinemaBadgeText(
            _cameraMode == CameraMode.Flyby,
            _lastTrackTargetKind,
            _flybyManualPositioned);
        if (!string.Equals(text, _lastCinemaBadgeText, StringComparison.Ordinal))
        {
            _cinemaCameraBadge.Text = text;
            _lastCinemaBadgeText = text;
        }

        float scale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.3f);
        _cinemaCameraBadge.Scale = new Vector2(scale, scale);
        Vector2 vp = GetViewport().GetVisibleRect().Size;
        _cinemaCameraBadge.Position = _hud.Visible
            ? new Vector2(18.0f, Mathf.Max(18.0f, vp.Y - 56.0f * scale))
            : new Vector2(20.0f, 18.0f);
    }

}
