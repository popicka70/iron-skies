using System;
using System.Globalization;
using System.IO;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double ShowcaseBaseAltitudeM = 1500.0;
    private const double ShowcaseCruiseSpeedMs = 135.0;

    private int _dmgStage;
    private int _dmgSettleFrames;
    private ulong _dmgReadyMs;
    private bool _dmgStagePrepared;
    private bool _dmgAssertionsDone;
    private bool _dmgAssertionsPassed = true;
    private bool _dmgComplete;
    private bool _dmgAnchorSaved;
    private Vec3 _dmgAnchorPos;
    private double _dmgHeadingRad;
    private double _dmgFrozenBaselineSpeed;
    private double _dmgFrozenBaselineAlt;

    private void UpdateDamageShowcase()
    {
        if (_damageShowcaseDir is null || _dmgComplete || _sim is null)
        {
            return;
        }

        if (_dmgStage == 0 && !_dmgStagePrepared)
        {
            if (LoadingScreen.Instance is { IsBusy: true }) { _dmgReadyMs = 0; return; }
            if (_dmgReadyMs == 0) { _dmgReadyMs = Time.GetTicksMsec(); return; }
            if (Time.GetTicksMsec() - _dmgReadyMs < 650 || _dmgSettleFrames < 6) { _dmgSettleFrames++; return; }
        }

        if (!_dmgAnchorSaved)
        {
            _dmgAnchorSaved = true;
            _dmgHeadingRad = _resolvedStartHeadingRad;
            double ground = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
            _dmgAnchorPos = new Vec3(
                _sim.State.Position.X,
                _sim.State.Position.Y,
                Math.Max(ShowcaseBaseAltitudeM, ground + 900.0));
        }

        if (!_dmgAssertionsDone)
        {
            _dmgAssertionsDone = true;
            _dmgAssertionsPassed = RunDamageShowcaseAssertions();
        }

        switch (_dmgStage)
        {
            case 0: RunShowcaseStageFuelLeakAndSmoke(); break;
            case 1: RunShowcaseStageFireAndEquipment(); break;
            case 2: RunShowcaseStageCockpitFailures(); break;
            case 3: RunShowcaseStagePartialAndWingLoss(); break;
            case 4: RunShowcaseStageWreckFalls(); break;
            default:
                _dmgComplete = true;
                GD.Print($"[damage-showcase] COMPLETE pass={_dmgAssertionsPassed} shots=5 dir={_damageShowcaseDir}");
                _quitAfterInit = true;
                GetTree().Quit(_dmgAssertionsPassed ? 0 : 1);
                break;
        }
    }

    private void RunShowcaseStageFuelLeakAndSmoke()
    {
        if (!_dmgStagePrepared)
        {
            _dmgStagePrepared = true;
            _dmgSettleFrames = 0;
            _hudVisible = false;
            _debugHudTextVisible = false;
            _forceCockpitOverlay = false;
            _cameraMode = CameraMode.Chase;
            ResetShowcasePose(ShowcaseCruiseSpeedMs, 1.0);

            var rng = new DeterministicRandom(0x0071_F0E1UL);
            // Zone 1 = FuelTankWingL; keep tank 0 intact so pale wing fuel mist, white belly glycol steam,
            // and thick dark nose-cowl oil smoke stay visually separated.
            _sim.AirframeDamage.PunctureTank(1, 22.0, selfSealing: false, incendiary: false, ref rng);
            _sim.AirframeDamage.DamagePart(AirframePartId.Engine0, 0.45);
            _sim.AirframeDamage.DamageEngineFluid(0, coolantLeakRate: 0.35, oilLeakRate: 0.40);
            AdvanceShowcaseAirframe(2.0, new Controls(Throttle: 0.90, Radiator: 0.25, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85));
            AimShowcaseCamera(fwdOffset: -11.5, rightOffset: -8.5, upOffset: 3.2, lookFwd: -1.5, lookRight: 0.0, fovDeg: 48.0f);
            return;
        }

        AimShowcaseCamera(fwdOffset: -11.5, rightOffset: -8.5, upOffset: 3.2, lookFwd: -1.5, lookRight: 0.0, fovDeg: 48.0f);
        if (++_dmgSettleFrames < 4) return;
        SaveShowcaseShot("01_fuel_leak_and_smoke.jpg");
        AdvanceStage();
    }

    private void RunShowcaseStageFireAndEquipment()
    {
        if (!_dmgStagePrepared)
        {
            _dmgStagePrepared = true;
            _dmgSettleFrames = 0;
            _hudVisible = true;
            _debugHudTextVisible = true;
            _enginePanelVisible = true;
            _hud.Visible = true;
            _forceCockpitOverlay = false;
            _cameraMode = CameraMode.Chase;
            ResetShowcasePose(ShowcaseCruiseSpeedMs, 1.0);

            var rng = new DeterministicRandom(0x0071_F12EUL);
            _sim.AirframeDamage.PunctureTank(1, 18.0, selfSealing: false, incendiary: true, ref rng);
            _sim.AirframeDamage.IgniteEngine(0, 0.92);
            _sim.AirframeDamage.IgniteZone(1, 0.95);
            _sim.AirframeDamage.IgniteZone(0, 0.78);
            _sim.AirframeDamage.FailEquipment(
                EquipmentFailureFlags.Electrical
                | EquipmentFailureFlags.Hydraulics
                | EquipmentFailureFlags.Instruments
                | EquipmentFailureFlags.Radio
                | EquipmentFailureFlags.GunsLeft);
            AdvanceShowcaseAirframe(1.0, new Controls(Throttle: 0.80, Radiator: 0.30, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85));
            _hudTimer = 0.0;
            UpdateHud();
            AimShowcaseCamera(fwdOffset: 7.5, rightOffset: -11.0, upOffset: 2.8, lookFwd: -0.5, lookRight: 0.0, fovDeg: 50.0f);
            return;
        }

        AimShowcaseCamera(fwdOffset: 7.5, rightOffset: -11.0, upOffset: 2.8, lookFwd: -0.5, lookRight: 0.0, fovDeg: 50.0f);
        if (++_dmgSettleFrames < 4) return;
        SaveShowcaseShot("02_fire_and_equipment_fail.jpg");
        AdvanceStage();
    }

    private void RunShowcaseStageCockpitFailures()
    {
        if (!_dmgStagePrepared)
        {
            _dmgStagePrepared = true;
            _dmgSettleFrames = 0;
            _hudVisible = true;
            _debugHudTextVisible = true;
            _enginePanelVisible = true;
            _hud.Visible = true;
            _cameraMode = CameraMode.Cockpit;
            _forceCockpitOverlay = true;
            _camPosOverride = null;
            _camTargetOverride = null;
            _camFovOverride = null;
            _cockpitLook.SetImmediate(0.0, -0.14);
            ResetShowcasePose(ShowcaseCruiseSpeedMs, 0.6);
            // Step 1 tick so Telemetry.SpeedMs reflects the fresh cruise pose before baseline capture.
            var cruiseControls = new Controls(Throttle: 0.85, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85);
            if (_globeFlight is { } gfBase) gfBase.Step(_sim, cruiseControls, PhysicsDt);
            else _sim.Step(cruiseControls, PhysicsDt);
            _sim.State.Position = new Vec3(_dmgAnchorPos.X, _dmgAnchorPos.Y, _dmgAnchorPos.Z);
            _dmgFrozenBaselineSpeed = _sim.Telemetry.SpeedMs;
            _dmgFrozenBaselineAlt = _sim.State.AltitudeMeters;
            _sim.AirframeDamage.FailEquipment(
                EquipmentFailureFlags.Electrical
                | EquipmentFailureFlags.Hydraulics
                | EquipmentFailureFlags.Radio
                | EquipmentFailureFlags.GunsLeft
                | EquipmentFailureFlags.CockpitSmoke);
            _cockpitPanel.Bind(_sim);
            _hudTimer = 0.0;
            UpdateHud();
            return;
        }

        _dmgSettleFrames++;
        if (_dmgSettleFrames == 3)
        {
            // After >= 2 healthy rendered cockpit frames, fail instruments, jump speed/alt,
            // and step 1 tick so Telemetry.SpeedMs updates while CockpitPanel stays frozen.
            _sim.AirframeDamage.FailEquipment(EquipmentFailureFlags.Instruments);
            _sim.State.Position = new Vec3(
                _sim.State.Position.X, _sim.State.Position.Y, _sim.State.Position.Z + 180.0);
            _sim.State.VelocityEnu *= 1.35;
            var jumpedControls = new Controls(Throttle: 0.85, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85);
            if (_globeFlight is { } gfJump) gfJump.Step(_sim, jumpedControls, PhysicsDt);
            else _sim.Step(jumpedControls, PhysicsDt);
            _hudTimer = 0.0;
            UpdateHud();
            GD.Print(string.Create(
                CultureInfo.InvariantCulture,
                $"[damage-showcase] cockpit-freeze baseSpeed={_dmgFrozenBaselineSpeed:F1}m/s jumpedSpeed={_sim.Telemetry.SpeedMs:F1}m/s baseAlt={_dmgFrozenBaselineAlt:F0}m jumpedAlt={_sim.State.AltitudeMeters:F0}m"));
            return;
        }
        if (_dmgSettleFrames < 6) return;
        SaveShowcaseShot("02b_cockpit_failures.jpg");
        AdvanceStage();
    }

    private void RunShowcaseStagePartialAndWingLoss()
    {
        if (!_dmgStagePrepared)
        {
            _dmgStagePrepared = true;
            _dmgSettleFrames = 0;
            _hudVisible = false;
            _debugHudTextVisible = false;
            _forceCockpitOverlay = false;
            _cameraMode = CameraMode.Chase;
            ResetShowcasePose(ShowcaseCruiseSpeedMs, 0.85);
            _aircraft.UpdateFrom(_sim, 0.0, _lastPlayerControls, damageTarget: _playerTarget);
            _sim.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.22);
            _sim.AirframeDamage.DamagePart(AirframePartId.TailplaneL, 0.20);
            _sim.AirframeDamage.DetachPart(AirframePartId.WingOuterL);
            _sim.AirframeDamage.DetachPart(AirframePartId.AileronL);
            _sim.AirframeDamage.DetachPart(AirframePartId.FlapL);
            _sim.AirframeDamage.DetachPart(AirframePartId.Rudder);
            // Advance ~0.18 s right after detachment so debris chunks tumble beside the break seam.
            AdvanceShowcaseAirframe(0.18, new Controls(Throttle: 0.70, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85));
            AimShowcaseCamera(fwdOffset: -8.0, rightOffset: -11.5, upOffset: 4.8, lookFwd: -0.8, lookRight: -1.5, fovDeg: 52.0f);
            return;
        }

        AimShowcaseCamera(fwdOffset: -8.0, rightOffset: -11.5, upOffset: 4.8, lookFwd: -0.8, lookRight: -1.5, fovDeg: 52.0f);
        if (++_dmgSettleFrames < 4) return;
        SaveShowcaseShot("03_partial_surface_and_wing_loss.jpg");
        AdvanceStage();
    }

    /// <summary>Tail shot off in flight: the wreck must tumble down under free physics, never hang in the air.</summary>
    private void RunShowcaseStageWreckFalls()
    {
        if (!_dmgStagePrepared)
        {
            _dmgStagePrepared = true;
            _dmgSettleFrames = 0;
            ResetShowcasePose(ShowcaseCruiseSpeedMs, 0.85);
            _sim.AirframeDamage.DetachPart(AirframePartId.FuselageRear);
            double startZ = _sim.State.Position.Z;
            StepShowcaseWreck(2.0);
            double midZ = _sim.State.Position.Z;
            bool fallingFreely = !_sim.Crashed && midZ < startZ - 5.0 && _sim.State.VelocityEnu.Length > 20.0;
            AimShowcaseCamera(fwdOffset: -14.0, rightOffset: -14.0, upOffset: 6.0, lookFwd: 0.0, lookRight: 0.0, fovDeg: 60.0f);
            GD.Print(string.Create(
                CultureInfo.InvariantCulture,
                $"[damage-showcase] ASSERT wreck-falls pass={fallingFreely} globe={_globeFlight is not null} startZ={startZ:F0}m after2s={midZ:F0}m speed={_sim.State.VelocityEnu.Length:F0}m/s"));
            _dmgAssertionsPassed &= fallingFreely;
            return;
        }

        if (++_dmgSettleFrames < 4) return;
        SaveShowcaseShot("04_wreck_falls.jpg");

        double seconds = 2.0;
        for (; seconds < 180.0 && !_sim.Crashed; seconds += 1.0) StepShowcaseWreck(1.0);
        StepShowcaseWreck(5.0); // a treetop or wall strike still has to drop to the ground
        double agl = _sim.State.Position.Z - _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
        bool grounded = _sim.Crashed && agl < _definition.WingSpanM;
        _dmgAssertionsPassed &= grounded;
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[damage-showcase] ASSERT wreck-grounded pass={grounded} cause={AircraftSimulator.CrashCauseLabel(_sim.CrashCause)} seconds={seconds:F0} agl={agl:F1}m"));
        AdvanceStage();
    }

    private void StepShowcaseWreck(double seconds)
    {
        var controls = new Controls(GearDown: 0.0, Mixture: 0.9);
        const int ticksPerFrame = 4;
        int frames = (int)Math.Round(seconds / (ticksPerFrame * PhysicsDt));
        for (int i = 0; i < frames; i++)
        {
            for (int t = 0; t < ticksPerFrame; t++)
            {
                if (_globeFlight is { } gf) gf.Step(_sim, controls, PhysicsDt);
                else _sim.Step(controls, PhysicsDt);
            }
            _viewPosition = _sim.State.Position;
            _viewVelocity = _sim.State.VelocityEnu;
            _viewOrientation = _sim.State.Orientation;
            _aircraft.GlobalTransform = SimBridge.ToGodot(_viewOrientation, _viewPosition, _renderOrigin);
            _aircraft.UpdateFrom(_sim, ticksPerFrame * PhysicsDt, controls, damageTarget: _playerTarget, relativeHumidity: 0.72);
        }
        UpdateRenderOrigin(force: true);
    }

    private void AdvanceStage()
    {
        _dmgStage++;
        _dmgStagePrepared = false;
        _dmgSettleFrames = 0;
    }

    private void ResetShowcasePose(double speedMs, double fuelFraction)
    {
        AircraftState reset = AircraftState.CreateAirborne(
            _definition, _dmgAnchorPos.Z, speedMs, _dmgHeadingRad, _dmgAnchorPos.X, _dmgAnchorPos.Y);
        _sim.State.Position = reset.Position;
        _sim.State.VelocityEnu = reset.VelocityEnu;
        _sim.State.Orientation = reset.Orientation;
        _sim.State.AngularVelocityBody = Vec3.Zero;
        _sim.State.FuelKg = _definition.FuelMassKg * fuelFraction;
        _sim.State.MassKg = _definition.EmptyMassKg + _sim.State.FuelKg;
        _sim.AirframeDamage.Reset();
        _sim.Damage.SetComponents(0.0, 0.0, 0.0);
        _sim.Damage.SetFire(0.0);
        _sim.Health = _definition.StructuralHealth;
        _playerTarget.Reset();
        _playerTarget.Health = _definition.StructuralHealth;
        _playerTarget.AirframeDamage = _sim.AirframeDamage;
        _playerTarget.HitboxLayout = _sim.HitboxLayout;
        _playerTarget.Stores = _sim.Stores;
        _playerDown = false;
        _downTimer = 0.0;
        _globeFlight?.ResetPoseFromGrid(_sim.State);
        PublishCombatTarget(_playerTarget, _sim.State, _globeFlight);
        _viewPosition = _sim.State.Position;
        _viewVelocity = _sim.State.VelocityEnu;
        _viewOrientation = _sim.State.Orientation;
        _aircraft.GlobalTransform = SimBridge.ToGodot(_viewOrientation, _viewPosition, _renderOrigin);
        _aircraft.UpdateFrom(_sim, 0.0, _lastPlayerControls, damageTarget: _playerTarget);
    }

    private void AdvanceShowcaseAirframe(double durationSec, Controls controls)
    {
        const double visualDt = 0.025;
        int outerSteps = Math.Max(1, (int)Math.Round(durationSec / visualDt));
        int physSubsteps = Math.Max(1, (int)Math.Round(visualDt / PhysicsDt));
        double subDt = visualDt / physSubsteps;
        for (int i = 0; i < outerSteps; i++)
        {
            for (int s = 0; s < physSubsteps; s++)
            {
                if (_globeFlight is { } gf)
                    gf.Step(_sim, controls, subDt);
                else
                    _sim.Step(controls, subDt);
            }
            // Hold level flight orientation/altitude for consistent showcase framing.
            _sim.State.Orientation = Quat.FromHeading(_dmgHeadingRad);
            Vec3 fwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
            _sim.State.VelocityEnu = fwd * ShowcaseCruiseSpeedMs;
            _sim.State.AngularVelocityBody = Vec3.Zero;
            _sim.State.Position = new Vec3(_sim.State.Position.X, _sim.State.Position.Y, _dmgAnchorPos.Z);
            _viewPosition = _sim.State.Position;
            _viewVelocity = _sim.State.VelocityEnu;
            _viewOrientation = _sim.State.Orientation;
            _aircraft.GlobalTransform = SimBridge.ToGodot(_viewOrientation, _viewPosition, _renderOrigin);
            _aircraft.UpdateFrom(_sim, visualDt, controls, damageTarget: _playerTarget, relativeHumidity: 0.72);
        }
        UpdateRenderOrigin(force: true);
    }

    private void AimShowcaseCamera(
        double fwdOffset, double rightOffset, double upOffset,
        double lookFwd, double lookRight, float fovDeg)
    {
        Vec3 fwd = _viewOrientation.Rotate(Vec3.UnitX);
        Vec3 right = _viewOrientation.Rotate(Vec3.UnitY);
        Vec3 up = Vec3.UnitZ;
        Vec3 camPosEnu = _viewPosition + fwd * fwdOffset + right * rightOffset + up * upOffset;
        Vec3 targetEnu = _viewPosition + fwd * lookFwd + right * lookRight;
        _camPosOverride = SimBridge.ToGodot(camPosEnu, _renderOrigin);
        _camTargetOverride = SimBridge.ToGodot(targetEnu, _renderOrigin);
        _camFovOverride = fovDeg;
    }

    private void SaveShowcaseShot(string fileName)
    {
        string outPath = Path.Combine(_damageShowcaseDir!, fileName);
        if (_isHeadlessDisplay)
        {
            GD.Print($"[damage-showcase] headless skip image {fileName}");
            return;
        }
        if (GetViewport().GetTexture()?.GetImage() is { } img)
        {
            Error err = img.SaveJpg(outPath, 0.92f);
            GD.Print($"[damage-showcase] saved {fileName} {img.GetWidth()}x{img.GetHeight()} err={err} " +
                     $"detached=0x{_sim.AirframeDamage.DetachedMask:X8} equip=0x{(ushort)_sim.AirframeDamage.EquipmentFailures:X4} " +
                     $"leak={_sim.AirframeDamage.EffectiveFuelLeakKgPerSecond(_sim.State.FuelKg):F2}kg/s " +
                     $"fuel={_sim.State.FuelKg:F1}kg hp={_sim.Health:F0}/{_definition.StructuralHealth:F0}");
        }
        else
        {
            GD.PushWarning($"[damage-showcase] viewport image unavailable for {fileName}");
        }
    }

    private bool RunDamageShowcaseAssertions()
    {
        bool ok = true;

        // (a) Friendly fire: player target list includes wingman and player rounds hit & damage wingman.
        bool wingmanWired = _wingmen.Count > 0 && ContainsTarget(_sim, _wingmen[0].Target);
        var ffShooter = new AircraftSimulator(
            _definition, AircraftState.CreateAirborne(_definition, 1500.0, 120.0, 0.0, 0.0, 0.0),
            _ground, 0x0071_AA01UL, ammoCatalogue: AmmoCatalog.Catalogue);
        var ffVictim = new AircraftSimulator(
            _definition, AircraftState.CreateAirborne(_definition, 1500.0, 120.0, 0.0, 0.0, 45.0),
            _ground, 0x0071_AA02UL, ammoCatalogue: AmmoCatalog.Catalogue);
        var ffTarget = new DamageTarget
        {
            Position = ffVictim.State.Position,
            Orientation = ffVictim.State.Orientation,
            Radius = 6.0,
            MaxHealth = _definition.StructuralHealth,
            Health = _definition.StructuralHealth,
            Static = false,
            AirframeDamage = ffVictim.AirframeDamage,
            HitboxLayout = ffVictim.HitboxLayout,
            Stores = ffVictim.Stores,
        };
        ffShooter.AddTarget(ffTarget);
        Controls fireLevel = new(Throttle: 0.75, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85, Fire: true);
        Controls holdLevel = new(Throttle: 0.75, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85, Fire: false);
        for (int t = 0; t < 60; t++)
        {
            ffTarget.Position = ffVictim.State.Position;
            ffTarget.Orientation = ffVictim.State.Orientation;
            ffShooter.Step(t < 30 ? fireLevel : holdLevel, PhysicsDt);
            ffVictim.Step(holdLevel, PhysicsDt);
        }
        bool ffDamaged = ffTarget.Health < ffTarget.MaxHealth || !ffVictim.AirframeDamage.IsIntact;
        bool checkA = wingmanWired && ffDamaged;
        ok &= checkA;
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[damage-showcase] ASSERT friendly-fire pass={checkA} wingmen={_wingmen.Count} wired={wingmanWired} victimHp={ffTarget.Health:F1}/{ffTarget.MaxHealth:F1} intact={ffVictim.AirframeDamage.IsIntact}"));

        // (b) 7.7 mm vs 30 mm hit damage delta on identical WingInnerL hits.
        double dmg77 = MeasureCaliberWingDamage("303-ball", 7.7, 744.0, 5.0, AmmunitionKind.Ball, 6.0, 0.0, 0.0, false);
        double dmg30 = MeasureCaliberWingDamage("30mm-mk108-minengeschoss", 30.0, 505.0, 75.0, AmmunitionKind.Minengeschoss, 5.0, 0.085, 2.35, true);
        bool checkB = dmg30 > dmg77 * 3.0;
        ok &= checkB;
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[damage-showcase] ASSERT caliber-delta pass={checkB} dmg7_7mm={dmg77:F4} dmg30mm={dmg30:F4} ratio={(dmg77 > 1e-6 ? dmg30 / dmg77 : 999.0):F2}x"));

        // (c) Delayed oil/coolant degradation -> permanent seizure.
        var engSim = new AircraftSimulator(
            _definition, AircraftState.CreateAirborne(_definition, 1500.0, 120.0, 0.0, 0.0, 0.0),
            _ground, 0x0071_CC01UL, ammoCatalogue: AmmoCatalog.Catalogue);
        engSim.AirframeDamage.DamagePart(AirframePartId.Engine0, 0.08);
        engSim.AirframeDamage.DamageEngineFluid(0, coolantLeakRate: 0.14, oilLeakRate: 0.14);
        Controls fullThr = new(Throttle: 1.0, Radiator: 0.20, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85);
        bool seizedAt1s = false;
        double seizedTime = -1.0;
        for (int t = 0; t < 240 * 90; t++)
        {
            engSim.Step(fullThr, PhysicsDt);
            if (t == 239) seizedAt1s = engSim.EngineFailedAt(0);
            if (engSim.EngineFailedAt(0))
            {
                seizedTime = (t + 1) * PhysicsDt;
                break;
            }
        }
        bool checkC = !seizedAt1s && seizedTime > 1.0 && engSim.EnginePowerWatts == 0.0;
        ok &= checkC;
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[damage-showcase] ASSERT delayed-seizure pass={checkC} seizedAt1s={seizedAt1s} seizedTime={seizedTime:F2}s coolant={engSim.AirframeDamage.EngineCoolantAt(0):F2} oil={engSim.AirframeDamage.EngineOilAt(0):F2} powerW={engSim.EnginePowerWatts:F0}"));

        // (d) Finite fuel depletion stops leak & cuts engine power to 0.
        var fuelSim = new AircraftSimulator(
            _definition, AircraftState.CreateAirborne(_definition, 1500.0, 120.0, 0.0, 0.0, 0.0),
            _ground, 0x0071_DD01UL, ammoCatalogue: AmmoCatalog.Catalogue);
        fuelSim.State.FuelKg = 12.0;
        var fuelRng = new DeterministicRandom(0x0071_DD02UL);
        fuelSim.AirframeDamage.PunctureTank(0, 28.0, selfSealing: false, incendiary: false, ref fuelRng);
        double leakBefore = fuelSim.AirframeDamage.EffectiveFuelLeakKgPerSecond(fuelSim.State.FuelKg);
        double dryTime = -1.0;
        for (int t = 0; t < 240 * 30; t++)
        {
            fuelSim.Step(new Controls(Throttle: 0.85, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85), PhysicsDt);
            if (fuelSim.State.FuelKg <= 0.0)
            {
                dryTime = (t + 1) * PhysicsDt;
                break;
            }
        }
        double leakAfter = fuelSim.AirframeDamage.EffectiveFuelLeakKgPerSecond(fuelSim.State.FuelKg);
        bool checkD = leakBefore > 0.0 && fuelSim.State.FuelKg == 0.0 && leakAfter == 0.0 && fuelSim.EnginePowerWatts == 0.0;
        ok &= checkD;
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[damage-showcase] ASSERT finite-fuel-stop pass={checkD} leakBefore={leakBefore:F2}kg/s dryTime={dryTime:F2}s fuelAfter={fuelSim.State.FuelKg:F2}kg leakAfter={leakAfter:F2}kg/s powerW={fuelSim.EnginePowerWatts:F0} rpm={fuelSim.EngineRpm:F0}"));

        return ok;
    }

    private double MeasureCaliberWingDamage(
        string roundId, double fallbackCaliberMm, double fallbackMuzzleMs, double fallbackDmg,
        AmmunitionKind fallbackKind, double fallbackPenMm, double fallbackHeKg, double fallbackBlastM, bool fallbackInc)
    {
        var sim = new AircraftSimulator(
            _definition, AircraftState.CreateAirborne(_definition, 1500.0, 120.0, 0.0, 0.0, 0.0),
            _ground, 0x0071_BB01UL);
        Vec3 center = Vec3.Zero;
        for (int i = 0; i < sim.HitboxLayout.Volumes.Length; i++)
        {
            if (sim.HitboxLayout.Volumes[i].PartId == AirframePartId.WingInnerL)
            {
                center = sim.HitboxLayout.Volumes[i].CenterBody;
                break;
            }
        }
        Vec3 worldCenter = sim.State.Position + sim.State.Orientation.Rotate(center);
        var proj = new Projectile
        {
            Position = worldCenter,
            Velocity = new Vec3(0.0, 0.0, -fallbackMuzzleMs),
            MuzzleSpeedMs = fallbackMuzzleMs,
            Damage = fallbackDmg,
            CaliberMm = fallbackCaliberMm,
            Kind = fallbackKind,
            PenetrationMmRha = fallbackPenMm,
            ExplosiveMassKg = fallbackHeKg,
            BlastRadiusM = fallbackBlastM,
            Incendiary = fallbackInc,
            Alive = true,
        };
        if (AmmoCatalog.Catalogue is { } cat && cat.TryGetAmmunition(roundId, out AmmunitionDefinition def))
        {
            proj.CaliberMm = def.CaliberMm;
            proj.Kind = def.Kind;
            proj.PenetrationMmRha = def.PenetrationMmRha;
            proj.ExplosiveMassKg = def.ExplosiveMassKg;
            proj.BlastRadiusM = def.BlastRadiusM;
            proj.Incendiary = def.Incendiary;
            proj.Damage = fallbackDmg * (def.DamageScale > 0.0 ? def.DamageScale : 1.0);
        }
        var rng = new DeterministicRandom(0x0071_BB99UL);
        BallisticHitResolver.ResolveProjectileHit(
            worldCenter + new Vec3(0.0, 0.0, 3.0),
            worldCenter + new Vec3(0.0, 0.0, -3.0),
            proj, sim.State.Position, sim.State.Orientation,
            sim.HitboxLayout, sim.AirframeDamage, ref rng, out _);
        return 1.0 - sim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL);
    }
}
