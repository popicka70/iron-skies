using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    public void UpdateFrom(AircraftSimulator sim, double delta, Controls controls = default,
        double? trueHeadingDegrees = null, DamageTarget? damageTarget = null, double relativeHumidity = 0.55)
    {
        double rpm0 = sim.EngineRpmAt(0);
        double rpm1 = sim.EngineCount > 1 ? sim.EngineRpmAt(1) : rpm0;
        double rpm2 = sim.EngineCount > 2 ? sim.EngineRpmAt(2) : rpm1;
        double rpm3 = sim.EngineCount > 3 ? sim.EngineRpmAt(3) : rpm2;
        if (_spitfireCombatFx is not null)
        {
            _spitfireCombatFx.UpdateFrom(sim, GlobalTransform, delta, damageTarget, relativeHumidity);
        }
        if (_wheelGroundFx is not null)
        {
            _wheelGroundFx.UpdateFrom(sim, GlobalTransform, delta, controls.Throttle);
        }
        if (!sim.AirframeDamage.IsIntact || _hasUploadedDamage || _cachedDamageState is not null
            || _syncedDetachedMask != 0u || _debrisModel.ActiveCount > 0)
        {
            SyncAirframeDamage(
                sim.AirframeDamage,
                sim.State.Position,
                sim.State.Orientation,
                sim.State.VelocityEnu,
                delta,
                sim.Telemetry.SpeedMs,
                sim.HitboxLayout);
        }
        else
        {
            UpdateEquipmentFailureFlags(null);
        }
        UpdateEngines(rpm0, rpm1, rpm2, rpm3, sim.FlapPosition, sim.GearPosition, delta);
        if (_useShowcaseExterior)
        {
            double fwdSpeed = sim.State.Orientation.InverseRotate(sim.State.VelocityEnu).X;
            UpdateShowcaseExterior(
                sim.LastElevatorDeflection,
                sim.LastAileronDeflection,
                sim.LastRudderDeflection,
                sim.FlapPosition,
                sim.GearPosition,
                sim.CoolantC,
                sim.Telemetry.OnGround,
                sim.Telemetry.SpeedMs,
                fwdSpeed,
                rpm0,
                sim.EngineFeatheredAt(0),
                controls.Radiator,
                System.Math.Max(controls.Brake, 0.5 * (controls.BrakeLeft + controls.BrakeRight)),
                sim.LastGearNormalLoadAt(0),
                sim.LastGearNormalLoadAt(1),
                sim.LastGearNormalLoadAt(2),
                delta);
        }
        else if (_useFleetLivingExterior)
        {
            double fwdSpeed = sim.State.Orientation.InverseRotate(sim.State.VelocityEnu).X;
            UpdateFleetLivingExterior(
                sim.LastElevatorDeflection,
                sim.LastAileronDeflection,
                sim.LastRudderDeflection,
                sim.FlapPosition,
                sim.GearPosition,
                sim.CoolantC,
                sim.Telemetry.OnGround,
                sim.Telemetry.SpeedMs,
                fwdSpeed,
                rpm0,
                controls.Radiator,
                System.Math.Max(controls.Brake, 0.5 * (controls.BrakeLeft + controls.BrakeRight)),
                sim.LastGearNormalLoadAt(0),
                sim.LastGearNormalLoadAt(1),
                sim.LastGearNormalLoadAt(2),
                delta);
        }
        if (_heroCockpit is IShowcaseHeroCockpit showcaseCockpit)
        {
            showcaseCockpit.SetCanopySlideOffset(_lastCanopyOffsetM);
            if (showcaseCockpit.Root.Visible)
            {
                showcaseCockpit.UpdateFrom(sim, delta, controls, trueHeadingDegrees);
            }
        }
        else if (_heroCockpit is { Root.Visible: true } heroCockpit)
        {
            heroCockpit.UpdateFrom(sim, trueHeadingDegrees);
        }
        else if (_fighterCockpit is { Root.Visible: true } fighterCockpit)
        {
            fighterCockpit.UpdateFrom(sim, delta, controls, trueHeadingDegrees);
        }
        else if (_cockpitView)
        {
            UpdateNeedles(sim);
        }
        if (_damageDecals is not null)
        {
            _damageDecals.Update(sim.Damage, damageTarget);
            _damageDecals.SyncDetached(_syncedDetachedMask, in _fractureBounds);
        }
    }

    /// <summary>
    /// Drives the 3D gauge needles from sim telemetry. The 2D CockpitPanel stays
    /// authoritative; these needles only add depth to the 3D interior.
    /// </summary>
    private void UpdateNeedles(AircraftSimulator sim)
    {
        if (_needles.Count == 0 || _instrumentsFailed
            || sim.AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.Instruments))
        {
            return;
        }
        SetNeedle("NeedleAirspeed", sim.Telemetry.SpeedMs * 2.23693629, 0.0, 400.0, -135.0f, 270.0f);
        SetNeedle("NeedleAltimeter", sim.State.AltitudeMeters * 3.2808399 % 1000.0,
            0.0, 1000.0, -150.0f, 300.0f);
        SetNeedle("NeedleRpm", sim.EngineRpm, 0.0, 3500.0, -135.0f, 270.0f);
        SetNeedle("NeedleManifold", sim.ManifoldPressureInHg, 0.0, 70.0, -135.0f, 270.0f);
        SetNeedle("NeedleCoolant", sim.CoolantC, 0.0, 150.0, -135.0f, 270.0f);
        SetNeedle("NeedleFuel", sim.State.FuelKg, 0.0, 900.0, -135.0f, 270.0f);
        SetNeedle("NeedleOil", sim.OilC, 0.0, 120.0, -135.0f, 270.0f);
    }

    private void SetNeedle(
        string name, double value, double min, double max,
        float startDegrees, float sweepDegrees)
    {
        if (!_needles.TryGetValue(name, out Node3D? needle))
        {
            return;
        }
        float fraction = (float)Math.Clamp((value - min) / (max - min), 0.0, 1.0);
        needle.Rotation = new Vector3(
            0.0f, 0.0f, Mathf.DegToRad(startDegrees + fraction * sweepDegrees));
    }

    private void CachePartNodes(Node root)
    {
        if (root is Node3D node3D)
        {
            string name = node3D.NameText();
            if (name.StartsWith("Part_", StringComparison.Ordinal))
            {
                if (Enum.TryParse(name.AsSpan(5), out AirframePartId partId))
                {
                    _partNodes[(int)partId] = node3D;
                }
            }
            else if (name.StartsWith("Stub_", StringComparison.Ordinal))
            {
                if (Enum.TryParse(name.AsSpan(5), out AirframePartId partId))
                {
                    _stubNodes[(int)partId] = node3D;
                }
            }
        }

        int childCount = root.GetChildCount();
        for (int i = 0; i < childCount; i++)
        {
            CachePartNodes(root.GetChild(i));
        }
    }

    public bool HasActiveDamagePlumes => _spitfireCombatFx is { HasActiveDamagePlumes: true };

    public void UpdateRemoteAirframeDamage(
        AirframeDamageState? damage,
        Vec3 positionEnu,
        Quat orientation,
        Vec3 velocityEnu,
        double delta)
    {
        if (damage is not null && (!damage.IsIntact || damage.EngineExtinguisherActiveMask != 0
            || _hasUploadedDamage || _cachedDamageState is not null
            || _syncedDetachedMask != 0u || _debrisModel.ActiveCount > 0))
        {
            SyncAirframeDamage(damage, positionEnu, orientation, velocityEnu, delta, velocityEnu.Length, null);
            ApplyRemoteDetachedAndSurfaceOverrides(_lastExternalFlap, _lastExternalGear);
        }
    }

    /// <summary>
    /// Drives cooling-correct remote battle-damage plumes (glycol steam gated on liquid cooling,
    /// pressurized oil mist, fuel-leak mist ribbons, continuous unlatched fire tongues, and white
    /// extinguisher discharge puffs) through <see cref="SpitfireCombatFx"/> (Spec 0160).
    /// </summary>
    public void UpdateRemoteDamagePlumes(
        AircraftDefinition definition,
        AirframeDamageState damage,
        Vector3 velocityWorld,
        double speedMs,
        double delta,
        AirframeHitboxLayout? hitboxLayout = null,
        double legacyEngineDamage = 0.0,
        double legacyStructuralFraction = 1.0,
        double legacyFire = 0.0)
    {
        if (_spitfireCombatFx is null || delta <= 0.0 || !double.IsFinite(delta))
        {
            return;
        }

        _spitfireCombatFx.UpdateRemoteDamagePlumes(
            definition,
            damage,
            GlobalTransform,
            velocityWorld,
            speedMs,
            delta,
            hitboxLayout,
            legacyEngineDamage,
            legacyStructuralFraction,
            legacyFire);
    }

    /// <summary>
    /// Drives airflow-sheared muzzle flashes, aft-swept cordite smoke puffs, night bounce
    /// light, and deterministic remote round callbacks for multiplayer remote aircraft
    /// (Spec 0093 Step 4).
    /// </summary>
    public void UpdateRemoteCombatFx(
        AircraftDefinition definition,
        bool weaponsFiring,
        Vector3 velocityWorld,
        double delta,
        Action<int, int, Vector3, Vector3>? onRemoteRoundFired = null)
    {
        if (_spitfireCombatFx is null || delta <= 0.0 || !double.IsFinite(delta))
        {
            return;
        }

        _spitfireCombatFx.UpdateRemoteWeapons(
            definition,
            weaponsFiring,
            GlobalTransform,
            velocityWorld,
            (float)Math.Min(delta, 0.1),
            onRemoteRoundFired);
    }

    private void SyncAirframeDamage(
        AirframeDamageState damage,
        Vec3 positionEnu,
        Quat orientation,
        Vec3 velocityEnu,
        double delta,
        double speedMs = 0.0,
        AirframeHitboxLayout? hitboxLayout = null)
    {
        uint newMask = damage.DetachedMask;
        bool maskChanged = newMask != _syncedDetachedMask;
        if (maskChanged)
        {
            if (!_partNodesCached)
            {
                _partNodesCached = true;
                CachePartNodes(this);
            }

            for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
            {
                bool detached = (newMask & (1u << i)) != 0u;
                if (_partNodes[i] is { } pn)
                {
                    pn.Visible = !detached;
                }
                if (_stubNodes[i] is { } sn)
                {
                    sn.Visible = detached;
                }
            }

            _debrisModel.SpawnForDetachedMask(
                _syncedDetachedMask,
                newMask,
                positionEnu,
                orientation,
                velocityEnu);
            _syncedDetachedMask = newMask;
            SyncHullLinerWithDamage();
        }

        SyncDamageVisuals(damage, delta, speedMs, hitboxLayout, maskChanged);

        _debrisModel.Step(delta, _debrisGroundHeight);
        if (_debrisModel.ActiveCount <= 0)
        {
            if (_debrisNode is not null && _debrisNode.Visible)
            {
                MultiMeshBulkUpload.Commit(_debrisMmRid, _debrisNode, _debrisBuffer!, 0, ref _debrisLastVisible);
            }
            return;
        }

        if (_debrisMultiMesh is null)
        {
            _debrisMultiMesh = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                InstanceCount = AirframeDebrisModel.MaxPieces,
                VisibleInstanceCount = 0,
                Mesh = new BoxMesh { Size = Vector3.One },
            };
            _debrisMmRid = _debrisMultiMesh.GetRid();
            _debrisBuffer = new float[AirframeDebrisModel.MaxPieces * MultiMeshBulkUpload.StrideTransform];
            _debrisNode = new MultiMeshInstance3D
            {
                Name = "AirframeDebrisPool",
                TopLevel = true,
                Multimesh = _debrisMultiMesh,
                MaterialOverride = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.24f, 0.26f, 0.23f),
                    Roughness = 0.72f,
                    Metallic = 0.30f,
                },
            };
            // A plain Node breaks visibility inheritance: chunks still in the air must stay visible
            // after the wreck itself is hidden on ground impact.
            var debrisRoot = new Node { Name = "AirframeDebrisRoot" };
            AddChild(debrisRoot);
            debrisRoot.AddChild(_debrisNode);
        }

        Transform3D parentXform = GlobalTransform;
        Vec3 simPos = positionEnu;
        int vis = 0;
        ReadOnlySpan<AirframeDebrisModel.Piece> pieces = _debrisModel.Pieces;
        for (int i = 0; i < pieces.Length; i++)
        {
            ref readonly AirframeDebrisModel.Piece piece = ref pieces[i];
            if (!piece.Active)
            {
                continue;
            }

            Transform3D pose;
            if (_debrisOrigin is not null)
            {
                pose = SimBridge.ToGodot(piece.Orientation, piece.Position, _debrisOrigin);
            }
            else
            {
                Vec3 relEnu = piece.Position - simPos;
                pose = new Transform3D(SimBridge.ToGodot(piece.Orientation),
                    parentXform.Origin + new Vector3((float)relEnu.X, (float)relEnu.Z, -(float)relEnu.Y));
            }
            Vector3 scale = new(
                (float)piece.HalfExtents.Y * 2.0f,
                (float)piece.HalfExtents.Z * 2.0f,
                (float)piece.HalfExtents.X * 2.0f);
            MultiMeshBulkUpload.WriteTransform(_debrisBuffer!, vis++, new Transform3D(pose.Basis.ScaledLocal(scale), pose.Origin));
        }

        MultiMeshBulkUpload.Commit(_debrisMmRid, _debrisNode, _debrisBuffer!, vis, ref _debrisLastVisible);
    }

    private Rid _debrisMmRid;
    private float[]? _debrisBuffer;
    private int _debrisLastVisible;

    public void UpdateExternal(double rpm, double flapPosition, double gearPosition, double delta)
    {
        _lastExternalRpm = rpm;
        _lastExternalFlap = flapPosition;
        _lastExternalGear = gearPosition;
        UpdateEngines(rpm, rpm, rpm, rpm, flapPosition, gearPosition, delta);
        if (_useShowcaseExterior)
        {
            // External callers (Gallery apron, multiplayer remote players): apply true
            // 85 deg split flaps, outward-up hydraulic main gear, and fixed Mk IX tailwheel;
            // keep canopy closed unless explicitly overridden so Gallery views stay consistent.
            UpdateShowcaseExterior(
                elevator: 0.0,
                aileron: 0.0,
                rudder: 0.0,
                flapPosition: flapPosition,
                gearPosition: gearPosition,
                coolantC: 70.0,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                feathered: false,
                manualRadiator: 0.5,
                brake: 0.0,
                gearLeftLoadN: SpitfireExteriorMotionModel.StandingWheelLoadN,
                gearRightLoadN: SpitfireExteriorMotionModel.StandingWheelLoadN,
                gearTailLoadN: 0.0,
                delta: delta);
        }
        else if (_useFleetLivingExterior)
        {
            UpdateFleetLivingExterior(
                elevator: 0.0,
                aileron: 0.0,
                rudder: 0.0,
                flapPosition: flapPosition,
                gearPosition: gearPosition,
                coolantC: 70.0,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                manualRadiator: 0.5,
                brake: 0.0,
                gearLeftLoadN: 0.0,
                gearRightLoadN: 0.0,
                gearThirdLoadN: 0.0,
                delta: delta);
        }
    }

    /// <summary>
    /// Showcase update driven by the interactive Aircraft Gallery (living demo, flaps/gear
    /// toggles, and cockpit night/day lighting sync). Leaves <see cref="UpdateExternal"/>
    /// bit-identical for batch snapshot capture and multiplayer callers.
    /// </summary>
    public void UpdateShowcaseExternal(
        double rpm,
        double flapPosition,
        double gearPosition,
        double elevator,
        double aileron,
        double rudder,
        double radiator,
        double throttle,
        double delta)
    {
        _wheelGroundFx?.HideAndClear(disableForGallery: true);
        UpdateEngines(rpm, rpm, rpm, rpm, flapPosition, gearPosition, delta);
        double clampedRad = System.Math.Clamp(radiator, 0.0, 1.0);
        double manualRad = 0.5 + 0.5 * clampedRad;
        double coolantC = 70.0 + 38.0 * clampedRad;

        if (_useShowcaseExterior)
        {
            UpdateShowcaseExterior(
                elevator: elevator,
                aileron: aileron,
                rudder: rudder,
                flapPosition: flapPosition,
                gearPosition: gearPosition,
                coolantC: coolantC,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                feathered: false,
                manualRadiator: manualRad,
                brake: 0.0,
                gearLeftLoadN: SpitfireExteriorMotionModel.StandingWheelLoadN,
                gearRightLoadN: SpitfireExteriorMotionModel.StandingWheelLoadN,
                gearTailLoadN: 0.0,
                delta: delta);
        }
        else if (_useFleetLivingExterior)
        {
            UpdateFleetLivingExterior(
                elevator: elevator,
                aileron: aileron,
                rudder: rudder,
                flapPosition: flapPosition,
                gearPosition: gearPosition,
                coolantC: coolantC,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                manualRadiator: manualRad,
                brake: 0.0,
                gearLeftLoadN: 0.0,
                gearRightLoadN: 0.0,
                gearThirdLoadN: 0.0,
                delta: delta);
        }

        if (_cockpitView)
        {
            SyncCockpitAtmosphere();
            if (_heroCockpit is IShowcaseHeroCockpit showcaseCockpit)
            {
                showcaseCockpit.UpdateShowcaseIndicators(
                    elevator, aileron, rudder, throttle, rpm, flapPosition, gearPosition);
            }
            else if (_fighterCockpit is not null)
            {
                _fighterCockpit.UpdateShowcaseIndicators(
                    elevator, aileron, rudder, throttle, rpm, flapPosition, gearPosition);
            }
        }
    }

    private void UpdateEngines(
        double rpm0, double rpm1, double rpm2, double rpm3,
        double flapPosition, double gearPosition, double delta)
    {
        SyncExteriorCanopyAtmosphere();

        if (_fallbackPlane is not null)
        {
            _fallbackPlane.UpdateExternal(rpm0, flapPosition, gearPosition, delta);
            return;
        }

        if (_fallbackBomber is not null)
        {
            _fallbackBomber.UpdateExternal(rpm0, flapPosition, gearPosition, delta);
            return;
        }

        // Engine order is the aircraft.json engines array; the model contract nodes
        // are Propeller (single), PropellerL then PropellerR (twins), etc.
        float tipVapour = _spitfireCombatFx?.LastPropTipVapour ?? 0.0f;
        float cockpitViewParam = _cockpitView ? 1.0f : 0.0f;
        int engineCount = _propellers.Count;
        for (int i = 0; i < engineCount; i++)
        {
            AirframePartId propPart = (AirframePartId)((int)AirframePartId.Propeller0 + Math.Min(i, 3));
            if (IsDamagePartDetached(propPart))
            {
                for (int r = 0; r < _lodPropellerRigs.Count; r++)
                {
                    if (_lodPropellerRigs[r].Propellers[i] is { } detachedProp)
                    {
                        detachedProp.Visible = false;
                    }
                }
                if (i < _propDiscs.Count)
                {
                    _propDiscs[i].Visible = false;
                }
                continue;
            }

            double rpm = i switch
            {
                0 => rpm0,
                1 => rpm1,
                2 => rpm2,
                _ => rpm3,
            };
            float spinSign = (_propBlurProfile.CounterRotatingPortEngine && i == 0) ? -1.0f : 1.0f;
            float rpmFraction = (float)(rpm / 3000.0);
            float spinStepRad = spinSign * rpmFraction * 90.0f * (float)delta;
            bool advanceSpin = spinStepRad != 0.0f && float.IsFinite(spinStepRad);
            float spinAngle = 0.0f;
            if (advanceSpin && i < _propSpinAngles.Length)
            {
                spinAngle = (_propSpinAngles[i] + spinStepRad) % MathF.Tau;
                if (spinAngle < 0.0f)
                {
                    spinAngle += MathF.Tau;
                }
                _propSpinAngles[i] = spinAngle;
            }

            bool hasDisc = i < _propDiscs.Count;
            bool useShowcaseBlur = hasDisc && _useShowcasePropBlur && i < _propBlurMaterials.Count;
            bool bladesVisible = true;
            if (useShowcaseBlur)
            {
                FleetExhaustAndPropModel.PropBlurUpdate propUpdate = FleetExhaustAndPropModel.StepPropBlur(
                    _aircraftId, in _propBlurProfile, i, rpm, delta, _propBlurPhases[i]);
                _propDiscs[i].Visible = propUpdate.DiscVisible;
                bladesVisible = propUpdate.BladesVisible;

                if (propUpdate.DiscVisible)
                {
                    _propBlurPhases[i] = propUpdate.SpinPhaseRad;
                    ShaderMaterial mat = _propBlurMaterials[i];
                    mat.SetShaderParameter(PropBlurRpmNorm, propUpdate.RpmNorm);
                    mat.SetShaderParameter(PropBlurSpinPhase, propUpdate.SpinPhaseRad);
                    mat.SetShaderParameter(PropBlurCockpitView, cockpitViewParam);
                    mat.SetShaderParameter(PropBlurTipVapour, tipVapour);
                }
            }
            else if (hasDisc)
            {
                bool discVisible = rpm > 350.0;
                _propDiscs[i].Visible = discVisible;
                bladesVisible = !HasActiveHeroCockpit || !discVisible;
            }

            // Apply spin and blade-hiding across LOD0, LOD1, and LOD2 in lockstep so distant
            // aircraft never expose frozen solid LOD1/LOD2 blades after LOD0 fades at 160 m.
            for (int r = 0; r < _lodPropellerRigs.Count; r++)
            {
                LodPropellerRig rig = _lodPropellerRigs[r];
                if (rig.Propellers[i] is not { } propNode)
                {
                    continue;
                }

                if (advanceSpin)
                {
                    if (i < _propSpinAngles.Length)
                    {
                        propNode.Rotation = new Vector3(0.0f, 0.0f, spinAngle);
                    }
                    else
                    {
                        propNode.RotateZ(spinStepRad);
                    }
                }

                if (useShowcaseBlur)
                {
                    Node3D[] blades = rig.BladeGroups[i];
                    if (blades.Length > 0)
                    {
                        // Hide only the rotating blade meshes so spinners, hub domes, and cooling fans stay visible.
                        for (int b = 0; b < blades.Length; b++)
                        {
                            blades[b].Visible = bladesVisible;
                        }
                        propNode.Visible = true;
                    }
                    else
                    {
                        propNode.Visible = bladesVisible;
                    }
                }
                else if (hasDisc)
                {
                    propNode.Visible = bladesVisible;
                }
            }
        }

        UpdateShowcaseExhaust(rpm0, rpm1, rpm2, rpm3, gearPosition, delta);
        UpdateNavAndLandingLights(gearPosition, delta);
        bool gearRigged = UpdateGearRig(gearPosition);

        if (_useShowcaseExterior)
        {
            return;
        }

        if (!_useFleetLivingExterior)
        {
            float flap = (float)flapPosition * 0.7f;
            if (_flapLeft is not null)
            {
                if (IsSurfaceDamaged(AirframePartId.FlapL))
                {
                    var st = EvalSurfaceVisual(AirframePartId.FlapL, flapPosition, 40.1f, 6.0f);
                    _flapLeft.Visible = st.Visible;
                    if (st.Visible) _flapLeft.Basis = new Basis(Vector3.Right, Mathf.DegToRad(st.DeflectionDeg));
                }
                else
                {
                    _flapLeft.Visible = true;
                    _flapLeft.Basis = new Basis(Vector3.Right, flap);
                }
            }
            if (_flapRight is not null)
            {
                if (IsSurfaceDamaged(AirframePartId.FlapR))
                {
                    var st = EvalSurfaceVisual(AirframePartId.FlapR, flapPosition, 40.1f, 6.0f);
                    _flapRight.Visible = st.Visible;
                    if (st.Visible) _flapRight.Basis = new Basis(Vector3.Right, Mathf.DegToRad(st.DeflectionDeg));
                }
                else
                {
                    _flapRight.Visible = true;
                    _flapRight.Basis = new Basis(Vector3.Right, flap);
                }
            }
        }

        if (!gearRigged)
        {
            UpdatePlainGear(gearPosition);
        }
        if (_liberatorBalls.Count > 0)
        {
            foreach (var (ball, restY) in _liberatorBalls)
            {
                // Stow for landing; there is no separate player-operated turret lift.
                ball.Position = new Vector3(ball.Position.X,
                    restY + Mathf.Lerp(-BallTurretDropM, 0.55f, (float)gearPosition), ball.Position.Z);
            }
            SyncCrewStationBallTurretLift();
        }
    }

}
