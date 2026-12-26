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
    private readonly record struct LiberatorMechanisms(
        Node3D? Left, Node3D? Right, Node3D? Nose, Node3D? Ball, float BallRestY);
    private readonly record struct AftFoldingGear(Node3D? Left, Node3D? Right, Node3D? Tail);
    private readonly record struct SpitfireExteriorRig(
        Node3D? AileronL,
        Node3D? AileronR,
        Node3D? ElevatorL,
        Node3D? ElevatorR,
        Node3D? Rudder,
        Node3D? FlapL,
        Node3D? FlapR,
        Node3D? GearMainL,
        Node3D? GearMainR,
        Node3D? GearTail,
        Node3D? GearOleoL,
        Vector3 GearOleoLRest,
        Node3D? GearOleoR,
        Vector3 GearOleoRRest,
        Node3D? GearWheelL,
        Node3D? GearWheelR,
        Node3D? GearWheelTail,
        Node3D? PropBlade0,
        Node3D? PropBlade1,
        Node3D? PropBlade2,
        Node3D? PropBlade3,
        Node3D? CanopyHood,
        Vector3 CanopyHoodRest,
        Node3D? RadiatorFlapL,
        Node3D? RadiatorFlapR);

    private void BindSpitfireExterior(Node3D model)
    {
        var canopyHood = model.FindChild("CanopyHood", true, false) as Node3D;
        // With a gear.json the rig moves these nodes, not the Spitfire's own code.
        Node3D? Gear(string name) => _gearRigModel is null ? model.FindChild(name, true, false) as Node3D : null;
        Node3D? gearOleoL = Gear("GearOleoL");
        Node3D? gearOleoR = Gear("GearOleoR");
        _spitfireExteriorRigs.Add(new SpitfireExteriorRig(
            AileronL: model.FindChild("AileronL", true, false) as Node3D,
            AileronR: model.FindChild("AileronR", true, false) as Node3D,
            ElevatorL: model.FindChild("ElevatorL", true, false) as Node3D,
            ElevatorR: model.FindChild("ElevatorR", true, false) as Node3D,
            Rudder: model.FindChild("Rudder", true, false) as Node3D,
            FlapL: model.FindChild("FlapL", true, false) as Node3D,
            FlapR: model.FindChild("FlapR", true, false) as Node3D,
            GearMainL: Gear("GearMainL"),
            GearMainR: Gear("GearMainR"),
            GearTail: Gear("GearTail"),
            GearOleoL: gearOleoL,
            GearOleoLRest: gearOleoL?.Position ?? Vector3.Zero,
            GearOleoR: gearOleoR,
            GearOleoRRest: gearOleoR?.Position ?? Vector3.Zero,
            GearWheelL: Gear("GearWheelL"),
            GearWheelR: Gear("GearWheelR"),
            GearWheelTail: Gear("GearWheelTail"),
            PropBlade0: model.FindChild("PropBlade0", true, false) as Node3D,
            PropBlade1: model.FindChild("PropBlade1", true, false) as Node3D,
            PropBlade2: model.FindChild("PropBlade2", true, false) as Node3D,
            PropBlade3: model.FindChild("PropBlade3", true, false) as Node3D,
            CanopyHood: canopyHood,
            CanopyHoodRest: canopyHood?.Position ?? Vector3.Zero,
            RadiatorFlapL: model.FindChild("RadiatorFlapL", true, false) as Node3D,
            RadiatorFlapR: model.FindChild("RadiatorFlapR", true, false) as Node3D));
    }

    private void UpdateShowcaseExterior(
        double elevator,
        double aileron,
        double rudder,
        double flapPosition,
        double gearPosition,
        double coolantC,
        bool onGround,
        double speedMs,
        double forwardSpeedMs,
        double engineRpm,
        bool feathered,
        double manualRadiator,
        double brake,
        double gearLeftCompM,
        double gearLeftLoadN,
        double gearRightCompM,
        double gearRightLoadN,
        double gearTailLoadN,
        double delta)
    {
        SpitfireExteriorMotionModel.ControlSurfaceAngles cs =
            SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(elevator, aileron, rudder);
        float flapDeg = SpitfireExteriorMotionModel.ComputeSplitFlapDeg(flapPosition);
        SpitfireExteriorMotionModel.MainGearAngles gear =
            SpitfireExteriorMotionModel.ComputeMainGearRetractionDeg(gearPosition);
        float canopyOffsetM = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(
            ref _canopyState, delta, onGround, speedMs, engineRpm,
            _canopyOverrideMode, _canopyOverrideFraction);
        _lastCanopyOffsetM = canopyOffsetM;
        float radDeg = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(
            coolantC, onGround, speedMs, manualRadiator);

        // Ground detail (r8): Vickers oleo compression, Dunlop tyre spin, and visual Rotol blade pitch.
        float oleoLeftM = SpitfireExteriorMotionModel.ComputeOleoOffsetM(gearLeftCompM, gearLeftLoadN, gearPosition);
        float oleoRightM = SpitfireExteriorMotionModel.ComputeOleoOffsetM(gearRightCompM, gearRightLoadN, gearPosition);
        float spinLeftRad = SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref _wheelLeftSpin, delta, forwardSpeedMs, gearLeftLoadN > 100.0, brake, gearPosition,
            SpitfireExteriorMotionModel.MainTyreRadiusM);
        float spinRightRad = SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref _wheelRightSpin, delta, forwardSpeedMs, gearRightLoadN > 100.0, brake, gearPosition,
            SpitfireExteriorMotionModel.MainTyreRadiusM);
        float spinTailRad = SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref _wheelTailSpin, delta, forwardSpeedMs, gearTailLoadN > 50.0, 0.0, 1.0,
            SpitfireExteriorMotionModel.TailTyreRadiusM);
        (_gearSpinRad[0], _gearSpinRad[1], _gearSpinRad[2]) = (spinLeftRad, spinRightRad, spinTailRad);
        float propPitchRad = Mathf.DegToRad(
            SpitfireExteriorMotionModel.ComputePropBladePitchDeltaDeg(speedMs, engineRpm, feathered));

        Basis aileronLBasis = new(SpitfireAileronLeftAxis, Mathf.DegToRad(cs.AileronLeftDeg));
        Basis aileronRBasis = new(SpitfireAileronRightAxis, Mathf.DegToRad(cs.AileronRightDeg));
        Basis elevatorLBasis = new(SpitfireElevatorLeftAxis, Mathf.DegToRad(cs.ElevatorLeftDeg));
        Basis elevatorRBasis = new(SpitfireElevatorRightAxis, Mathf.DegToRad(cs.ElevatorRightDeg));
        Basis rudderBasis = new(SpitfireRudderAxis, Mathf.DegToRad(cs.RudderDeg));
        Basis flapLBasis = new(SpitfireFlapLeftAxis, Mathf.DegToRad(flapDeg));
        Basis flapRBasis = new(SpitfireFlapRightAxis, Mathf.DegToRad(flapDeg));
        Basis gearLBasis = new(SpitfireGearLeftAxis, Mathf.DegToRad(gear.LeftDeg));
        Basis gearRBasis = new(SpitfireGearRightAxis, Mathf.DegToRad(gear.RightDeg));
        Basis radBasis = new(SpitfireRadiatorFlapAxis, Mathf.DegToRad(radDeg));
        Vector3 oleoLOffset = SpitfireOleoLeftUpAxis * oleoLeftM;
        Vector3 oleoROffset = SpitfireOleoRightUpAxis * oleoRightM;
        Basis wheelLBasis = new(Vector3.Right, spinLeftRad);
        Basis wheelRBasis = new(Vector3.Right, spinRightRad);
        Basis wheelTailBasis = new(Vector3.Right, spinTailRad);
        Basis blade0Basis = new(SpitfirePropBladeAxes[0], propPitchRad);
        Basis blade1Basis = new(SpitfirePropBladeAxes[1], propPitchRad);
        Basis blade2Basis = new(SpitfirePropBladeAxes[2], propPitchRad);
        Basis blade3Basis = new(SpitfirePropBladeAxes[3], propPitchRad);

        bool anyDmg = _cachedDamageState is { IsIntact: false };
        bool ailLVis = true, ailRVis = true, elevLVis = true, elevRVis = true, rudVis = true, flapLVis = true, flapRVis = true;
        bool gearLVis = true, gearRVis = true, gearTVis = gear.TailWheelVisible;
        if (anyDmg)
        {
            if (IsSurfaceDamaged(AirframePartId.AileronL))
            {
                var st = EvalSurfaceVisual(AirframePartId.AileronL, aileron, SpitfireExteriorMotionModel.AileronUpMaxDeg, 5.0f);
                ailLVis = st.Visible;
                aileronLBasis = new(SpitfireAileronLeftAxis, Mathf.DegToRad(st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.AileronR))
            {
                var st = EvalSurfaceVisual(AirframePartId.AileronR, aileron, SpitfireExteriorMotionModel.AileronUpMaxDeg, 5.0f);
                ailRVis = st.Visible;
                aileronRBasis = new(SpitfireAileronRightAxis, Mathf.DegToRad(-st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.ElevatorL))
            {
                var st = EvalSurfaceVisual(AirframePartId.ElevatorL, elevator, SpitfireExteriorMotionModel.ElevatorUpMaxDeg, 10.0f);
                elevLVis = st.Visible;
                elevatorLBasis = new(SpitfireElevatorLeftAxis, Mathf.DegToRad(-st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.ElevatorR))
            {
                var st = EvalSurfaceVisual(AirframePartId.ElevatorR, elevator, SpitfireExteriorMotionModel.ElevatorUpMaxDeg, 10.0f);
                elevRVis = st.Visible;
                elevatorRBasis = new(SpitfireElevatorRightAxis, Mathf.DegToRad(-st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.Rudder))
            {
                var st = EvalSurfaceVisual(AirframePartId.Rudder, rudder, SpitfireExteriorMotionModel.RudderMaxDeg, 0.0f);
                rudVis = st.Visible;
                rudderBasis = new(SpitfireRudderAxis, Mathf.DegToRad(st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.FlapL))
            {
                var st = EvalSurfaceVisual(AirframePartId.FlapL, flapPosition, SpitfireExteriorMotionModel.SplitFlapMaxDeg, 8.0f);
                flapLVis = st.Visible;
                flapLBasis = new(SpitfireFlapLeftAxis, Mathf.DegToRad(st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.FlapR))
            {
                var st = EvalSurfaceVisual(AirframePartId.FlapR, flapPosition, SpitfireExteriorMotionModel.SplitFlapMaxDeg, 8.0f);
                flapRVis = st.Visible;
                flapRBasis = new(SpitfireFlapRightAxis, Mathf.DegToRad(st.DeflectionDeg));
            }
            gearLVis = !IsDamagePartDetached(AirframePartId.GearMainL);
            gearRVis = !IsDamagePartDetached(AirframePartId.GearMainR);
            gearTVis = gear.TailWheelVisible && !IsDamagePartDetached(AirframePartId.GearTailOrNose);
        }

        for (int i = 0; i < _spitfireExteriorRigs.Count; i++)
        {
            SpitfireExteriorRig rig = _spitfireExteriorRigs[i];
            if (rig.AileronL is not null) { rig.AileronL.Visible = ailLVis; if (ailLVis) rig.AileronL.Basis = aileronLBasis; }
            if (rig.AileronR is not null) { rig.AileronR.Visible = ailRVis; if (ailRVis) rig.AileronR.Basis = aileronRBasis; }
            if (rig.ElevatorL is not null) { rig.ElevatorL.Visible = elevLVis; if (elevLVis) rig.ElevatorL.Basis = elevatorLBasis; }
            if (rig.ElevatorR is not null) { rig.ElevatorR.Visible = elevRVis; if (elevRVis) rig.ElevatorR.Basis = elevatorRBasis; }
            if (rig.Rudder is not null) { rig.Rudder.Visible = rudVis; if (rudVis) rig.Rudder.Basis = rudderBasis; }
            if (rig.FlapL is not null) { rig.FlapL.Visible = flapLVis; if (flapLVis) rig.FlapL.Basis = flapLBasis; }
            if (rig.FlapR is not null) { rig.FlapR.Visible = flapRVis; if (flapRVis) rig.FlapR.Basis = flapRBasis; }
            if (rig.GearMainL is not null)
            {
                rig.GearMainL.Visible = gearLVis;
                if (gearLVis) rig.GearMainL.Basis = gearLBasis;
            }
            if (rig.GearMainR is not null)
            {
                rig.GearMainR.Visible = gearRVis;
                if (gearRVis) rig.GearMainR.Basis = gearRBasis;
            }
            if (rig.GearOleoL is not null) rig.GearOleoL.Position = rig.GearOleoLRest + oleoLOffset;
            if (rig.GearOleoR is not null) rig.GearOleoR.Position = rig.GearOleoRRest + oleoROffset;
            if (rig.GearWheelL is not null) rig.GearWheelL.Basis = wheelLBasis;
            if (rig.GearWheelR is not null) rig.GearWheelR.Basis = wheelRBasis;
            if (rig.GearWheelTail is not null) rig.GearWheelTail.Basis = wheelTailBasis;
            if (rig.PropBlade0 is not null) rig.PropBlade0.Basis = blade0Basis;
            if (rig.PropBlade1 is not null) rig.PropBlade1.Basis = blade1Basis;
            if (rig.PropBlade2 is not null) rig.PropBlade2.Basis = blade2Basis;
            if (rig.PropBlade3 is not null) rig.PropBlade3.Basis = blade3Basis;
            if (rig.GearTail is not null)
            {
                rig.GearTail.Visible = gearTVis;
                if (gearTVis) rig.GearTail.Scale = Vector3.One;
            }
            if (rig.CanopyHood is not null)
            {
                rig.CanopyHood.Position = rig.CanopyHoodRest + new Vector3(0.0f, 0.0f, canopyOffsetM);
            }
            if (rig.RadiatorFlapL is not null) rig.RadiatorFlapL.Basis = radBasis;
            if (rig.RadiatorFlapR is not null) rig.RadiatorFlapR.Basis = radBasis;
        }
    }

    private readonly record struct BoundSurface(Node3D? Node, Basis RestBasis, Vector3 RestPosition)
    {
        public static BoundSurface Bind(Node3D? node) =>
            node is not null ? new BoundSurface(node, node.Basis, node.Position) : default;
    }

    private readonly record struct FleetControlRig(
        BoundSurface AileronL,
        BoundSurface AileronR,
        BoundSurface AileronLowerL,
        BoundSurface AileronLowerR,
        BoundSurface ElevatorL,
        BoundSurface ElevatorR,
        BoundSurface RudderLeftOrSingle,
        BoundSurface RudderRight,
        BoundSurface FlapL,
        BoundSurface FlapR,
        BoundSurface DragRudderUpperL,
        BoundSurface DragRudderLowerL,
        BoundSurface DragRudderUpperR,
        BoundSurface DragRudderLowerR,
        BoundSurface RadiatorFlapLOrCenter,
        BoundSurface RadiatorFlapR,
        BoundSurface WheelLeft,
        BoundSurface WheelRight,
        BoundSurface WheelThird,
        Node3D? CanopyHood,
        Vector3 CanopyHoodRest);

    private static Vector3 ToGodotVec(FleetExteriorKinematicsModel.Vec3F v) =>
        new(v.X, v.Y, v.Z);

    private static void ApplyPivotRotation(
        in BoundSurface bound,
        in Basis localRot,
        in Vector3 localPivot)
    {
        Node3D? node = bound.Node;
        if (node is null)
        {
            return;
        }

        node.Basis = bound.RestBasis * localRot;
        if (localPivot != Vector3.Zero)
        {
            node.Position = bound.RestPosition + bound.RestBasis * (localPivot - localRot * localPivot);
        }
    }

    private void BindFleetControlRig(Node3D model)
    {
        // Twin-tail aircraft carry RudderL and RudderR under an empty Rudder parent node:
        // bind ONLY RudderL/RudderR (NEVER parent + children) to prevent double rotation.
        Node3D? rudderLeftOrSingle;
        Node3D? rudderRight = null;
        if (_fleetKinematics.HasTwinRudder)
        {
            rudderLeftOrSingle = model.FindChild("RudderL", true, false) as Node3D;
            rudderRight = model.FindChild("RudderR", true, false) as Node3D;
        }
        else
        {
            rudderLeftOrSingle = model.FindChild("Rudder", true, false) as Node3D;
        }

        Node3D? radLeftOrCenter = null;
        Node3D? radRight = null;
        if (_fleetKinematics.Radiator.HasRadiator)
        {
            if (_fleetKinematics.Radiator.IsSingleCenter)
            {
                radLeftOrCenter = model.FindChild("RadiatorFlap", true, false) as Node3D;
            }
            else
            {
                radLeftOrCenter = model.FindChild("RadiatorFlapL", true, false) as Node3D;
                radRight = model.FindChild("RadiatorFlapR", true, false) as Node3D;
            }
        }

        Node3D? wheelL = _gearRigModel is null && _fleetKinematics.MainWheelLeft.Enabled
            ? (model.FindChild("GearWheelL", true, false) as Node3D
               ?? model.FindChild("GearTyreMainL", true, false) as Node3D)
            : null;
        Node3D? wheelR = _gearRigModel is null && _fleetKinematics.MainWheelRight.Enabled
            ? (model.FindChild("GearWheelR", true, false) as Node3D
               ?? model.FindChild("GearTyreMainR", true, false) as Node3D)
            : null;
        Node3D? wheelThird = _gearRigModel is null && _fleetKinematics.ThirdWheel.Enabled
            ? (model.FindChild("GearWheelTail", true, false) as Node3D
               ?? model.FindChild("GearTailWheel", true, false) as Node3D
               ?? model.FindChild("GearNoseWheel", true, false) as Node3D
               ?? model.FindChild("GearTyreTail", true, false) as Node3D)
            : null;

        Node3D? canopyHood = _fleetKinematics.SlidingCanopyTravelM > 0.0f
            ? model.FindChild("CanopyHood", true, false) as Node3D
            : null;

        Node3D? dragUpperL = null;
        Node3D? dragLowerL = null;
        Node3D? dragUpperR = null;
        Node3D? dragLowerR = null;
        if (_fleetKinematics.DragRudders.HasDragRudders)
        {
            dragUpperL = model.FindChild("DragRudderUpperL", true, false) as Node3D;
            dragLowerL = model.FindChild("DragRudderLowerL", true, false) as Node3D;
            dragUpperR = model.FindChild("DragRudderUpperR", true, false) as Node3D;
            dragLowerR = model.FindChild("DragRudderLowerR", true, false) as Node3D;
        }

        _fleetControlRigs.Add(new FleetControlRig(
            AileronL: BoundSurface.Bind(model.FindChild("AileronL", true, false) as Node3D),
            AileronR: BoundSurface.Bind(model.FindChild("AileronR", true, false) as Node3D),
            AileronLowerL: BoundSurface.Bind(model.FindChild("AileronLowerL", true, false) as Node3D),
            AileronLowerR: BoundSurface.Bind(model.FindChild("AileronLowerR", true, false) as Node3D),
            ElevatorL: BoundSurface.Bind(model.FindChild("ElevatorL", true, false) as Node3D),
            ElevatorR: BoundSurface.Bind(model.FindChild("ElevatorR", true, false) as Node3D),
            RudderLeftOrSingle: BoundSurface.Bind(rudderLeftOrSingle),
            RudderRight: BoundSurface.Bind(rudderRight),
            FlapL: BoundSurface.Bind(model.FindChild("FlapL", true, false) as Node3D),
            FlapR: BoundSurface.Bind(model.FindChild("FlapR", true, false) as Node3D),
            DragRudderUpperL: BoundSurface.Bind(dragUpperL),
            DragRudderLowerL: BoundSurface.Bind(dragLowerL),
            DragRudderUpperR: BoundSurface.Bind(dragUpperR),
            DragRudderLowerR: BoundSurface.Bind(dragLowerR),
            RadiatorFlapLOrCenter: BoundSurface.Bind(radLeftOrCenter),
            RadiatorFlapR: BoundSurface.Bind(radRight),
            WheelLeft: BoundSurface.Bind(wheelL),
            WheelRight: BoundSurface.Bind(wheelR),
            WheelThird: BoundSurface.Bind(wheelThird),
            CanopyHood: canopyHood,
            CanopyHoodRest: canopyHood?.Position ?? Vector3.Zero));
    }

    private void UpdateFleetLivingExterior(
        double elevator,
        double aileron,
        double rudder,
        double flapPosition,
        double gearPosition,
        double coolantC,
        bool onGround,
        double speedMs,
        double forwardSpeedMs,
        double engineRpm,
        double manualRadiator,
        double brake,
        double gearLeftLoadN,
        double gearRightLoadN,
        double gearThirdLoadN,
        double delta)
    {
        if (_fleetControlRigs.Count == 0)
        {
            return;
        }

        FleetExteriorKinematicsModel.ControlSurfaceAngles cs =
            FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(
                in _fleetKinematics, elevator, aileron, rudder);

        float flapDeg = FleetExteriorKinematicsModel.ComputeFlapDeg(in _fleetKinematics, flapPosition);

        FleetExteriorKinematicsModel.DragRudderAngles dragRudders =
            FleetExteriorKinematicsModel.ComputeDragRuddersDeg(in _fleetKinematics, rudder);

        float radDeg = FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(
            in _fleetKinematics, coolantC, onGround, speedMs, manualRadiator);

        float canopyOffsetM = FleetExteriorKinematicsModel.StepCanopySlideOffsetM(
            in _fleetKinematics, ref _canopyState, delta, onGround, speedMs, engineRpm,
            _canopyOverrideMode, _canopyOverrideFraction);
        _lastCanopyOffsetM = canopyOffsetM;

        float spinLeftRad = FleetExteriorKinematicsModel.StepWheelSpinRad(
            GearWheelSpec(LandingGearRigModel.LegSlot.MainLeft, _fleetKinematics.MainWheelLeft), ref _wheelLeftSpin, delta, forwardSpeedMs,
            gearLeftLoadN > 100.0, brake, _gearRetractable.MainLeft ? gearPosition : 1.0);
        float spinRightRad = FleetExteriorKinematicsModel.StepWheelSpinRad(
            GearWheelSpec(LandingGearRigModel.LegSlot.MainRight, _fleetKinematics.MainWheelRight), ref _wheelRightSpin, delta, forwardSpeedMs,
            gearRightLoadN > 100.0, brake, _gearRetractable.MainRight ? gearPosition : 1.0);
        float spinThirdRad = FleetExteriorKinematicsModel.StepWheelSpinRad(
            GearWheelSpec(LandingGearRigModel.LegSlot.Third, _fleetKinematics.ThirdWheel), ref _wheelTailSpin, delta, forwardSpeedMs,
            gearThirdLoadN > 50.0, 0.0, _gearRetractable.Third ? gearPosition : 1.0);
        (_gearSpinRad[0], _gearSpinRad[1], _gearSpinRad[2]) = (spinLeftRad, spinRightRad, spinThirdRad);

        Basis aileronLRot = new(ToGodotVec(_fleetKinematics.AileronLeft.Axis), Mathf.DegToRad(cs.AileronLeftDeg));
        Basis aileronRRot = new(ToGodotVec(_fleetKinematics.AileronRight.Axis), Mathf.DegToRad(cs.AileronRightDeg));
        Basis elevatorLRot = new(ToGodotVec(_fleetKinematics.ElevatorLeft.Axis), Mathf.DegToRad(cs.ElevatorLeftDeg));
        Basis elevatorRRot = new(ToGodotVec(_fleetKinematics.ElevatorRight.Axis), Mathf.DegToRad(cs.ElevatorRightDeg));
        float rudderRad = Mathf.DegToRad(cs.RudderDeg);
        Basis rudderLRot = new(ToGodotVec(_fleetKinematics.RudderLeftOrSingle.Axis), rudderRad);
        Basis rudderRRot = _fleetKinematics.HasTwinRudder
            ? new(ToGodotVec(_fleetKinematics.RudderRight.Axis), rudderRad)
            : Basis.Identity;
        float flapRad = Mathf.DegToRad(flapDeg);
        Basis flapLRot = new(ToGodotVec(_fleetKinematics.FlapLeft.Axis), flapRad);
        Basis flapRRot = new(ToGodotVec(_fleetKinematics.FlapRight.Axis), flapRad);

        Basis dragUpperLRot = _fleetKinematics.DragRudders.HasDragRudders
            ? new(ToGodotVec(_fleetKinematics.DragRudders.UpperLeft.Axis), Mathf.DegToRad(dragRudders.UpperLeftDeg))
            : Basis.Identity;
        Basis dragLowerLRot = _fleetKinematics.DragRudders.HasDragRudders
            ? new(ToGodotVec(_fleetKinematics.DragRudders.LowerLeft.Axis), Mathf.DegToRad(dragRudders.LowerLeftDeg))
            : Basis.Identity;
        Basis dragUpperRRot = _fleetKinematics.DragRudders.HasDragRudders
            ? new(ToGodotVec(_fleetKinematics.DragRudders.UpperRight.Axis), Mathf.DegToRad(dragRudders.UpperRightDeg))
            : Basis.Identity;
        Basis dragLowerRRot = _fleetKinematics.DragRudders.HasDragRudders
            ? new(ToGodotVec(_fleetKinematics.DragRudders.LowerRight.Axis), Mathf.DegToRad(dragRudders.LowerRightDeg))
            : Basis.Identity;

        float radRad = Mathf.DegToRad(radDeg);
        Basis radLRot = _fleetKinematics.Radiator.HasRadiator
            ? new(ToGodotVec(_fleetKinematics.Radiator.Hinge.Axis), radRad)
            : Basis.Identity;
        Basis radRRot = _fleetKinematics.Radiator.HasRadiator && !_fleetKinematics.Radiator.IsSingleCenter
            ? new(ToGodotVec(_fleetKinematics.Radiator.RightHinge.Axis), radRad)
            : Basis.Identity;

        Basis wheelLRot = _fleetKinematics.MainWheelLeft.Enabled
            ? new(ToGodotVec(_fleetKinematics.MainWheelLeft.AxleAxis), spinLeftRad)
            : Basis.Identity;
        Basis wheelRRot = _fleetKinematics.MainWheelRight.Enabled
            ? new(ToGodotVec(_fleetKinematics.MainWheelRight.AxleAxis), spinRightRad)
            : Basis.Identity;
        Basis wheelThirdRot = _fleetKinematics.ThirdWheel.Enabled
            ? new(ToGodotVec(_fleetKinematics.ThirdWheel.AxleAxis), spinThirdRad)
            : Basis.Identity;

        Vector3 aileronLPivot = ToGodotVec(_fleetKinematics.AileronLeft.Pivot);
        Vector3 aileronRPivot = ToGodotVec(_fleetKinematics.AileronRight.Pivot);
        Vector3 elevatorLPivot = ToGodotVec(_fleetKinematics.ElevatorLeft.Pivot);
        Vector3 elevatorRPivot = ToGodotVec(_fleetKinematics.ElevatorRight.Pivot);
        Vector3 rudderLPivot = ToGodotVec(_fleetKinematics.RudderLeftOrSingle.Pivot);
        Vector3 rudderRPivot = ToGodotVec(_fleetKinematics.RudderRight.Pivot);
        Vector3 flapLPivot = ToGodotVec(_fleetKinematics.FlapLeft.Pivot);
        Vector3 flapRPivot = ToGodotVec(_fleetKinematics.FlapRight.Pivot);
        Vector3 dragUpperLPivot = ToGodotVec(_fleetKinematics.DragRudders.UpperLeft.Pivot);
        Vector3 dragLowerLPivot = ToGodotVec(_fleetKinematics.DragRudders.LowerLeft.Pivot);
        Vector3 dragUpperRPivot = ToGodotVec(_fleetKinematics.DragRudders.UpperRight.Pivot);
        Vector3 dragLowerRPivot = ToGodotVec(_fleetKinematics.DragRudders.LowerRight.Pivot);
        Vector3 radLPivot = ToGodotVec(_fleetKinematics.Radiator.Hinge.Pivot);
        Vector3 radRPivot = ToGodotVec(_fleetKinematics.Radiator.RightHinge.Pivot);
        Vector3 wheelLPivot = ToGodotVec(_fleetKinematics.MainWheelLeft.LocalCenter);
        Vector3 wheelRPivot = ToGodotVec(_fleetKinematics.MainWheelRight.LocalCenter);
        Vector3 wheelThirdPivot = ToGodotVec(_fleetKinematics.ThirdWheel.LocalCenter);
        Vector3 canopyOffset = new(0.0f, 0.0f, canopyOffsetM);

        bool anyFleetDmg = _cachedDamageState is { IsIntact: false };
        bool fAilLVis = true, fAilRVis = true, fElevLVis = true, fElevRVis = true, fRudVis = true, fFlapLVis = true, fFlapRVis = true;
        bool fDragLVis = true, fDragRVis = true;
        if (anyFleetDmg)
        {
            if (IsSurfaceDamaged(AirframePartId.AileronL))
            {
                var st = EvalSurfaceVisual(AirframePartId.AileronL, aileron, _fleetKinematics.AileronUpDeg, 5.0f);
                fAilLVis = st.Visible;
                aileronLRot = new(ToGodotVec(_fleetKinematics.AileronLeft.Axis), Mathf.DegToRad(st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.AileronR))
            {
                var st = EvalSurfaceVisual(AirframePartId.AileronR, aileron, _fleetKinematics.AileronUpDeg, 5.0f);
                fAilRVis = st.Visible;
                aileronRRot = new(ToGodotVec(_fleetKinematics.AileronRight.Axis), Mathf.DegToRad(-st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.ElevatorL))
            {
                var st = EvalSurfaceVisual(AirframePartId.ElevatorL, elevator, _fleetKinematics.ElevatorUpDeg, 10.0f);
                fElevLVis = st.Visible;
                elevatorLRot = new(ToGodotVec(_fleetKinematics.ElevatorLeft.Axis), Mathf.DegToRad(-st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.ElevatorR))
            {
                var st = EvalSurfaceVisual(AirframePartId.ElevatorR, elevator, _fleetKinematics.ElevatorUpDeg, 10.0f);
                fElevRVis = st.Visible;
                elevatorRRot = new(ToGodotVec(_fleetKinematics.ElevatorRight.Axis), Mathf.DegToRad(-st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.Rudder))
            {
                var st = EvalSurfaceVisual(AirframePartId.Rudder, rudder, _fleetKinematics.RudderMaxDeg, 0.0f);
                fRudVis = st.Visible;
                float dRudRad = Mathf.DegToRad(st.DeflectionDeg);
                rudderLRot = new(ToGodotVec(_fleetKinematics.RudderLeftOrSingle.Axis), dRudRad);
                if (_fleetKinematics.HasTwinRudder) rudderRRot = new(ToGodotVec(_fleetKinematics.RudderRight.Axis), dRudRad);
            }
            if (IsSurfaceDamaged(AirframePartId.FlapL))
            {
                var st = EvalSurfaceVisual(AirframePartId.FlapL, flapPosition, _fleetKinematics.FlapMaxDeg, 8.0f);
                fFlapLVis = st.Visible;
                flapLRot = new(ToGodotVec(_fleetKinematics.FlapLeft.Axis), Mathf.DegToRad(st.DeflectionDeg));
            }
            if (IsSurfaceDamaged(AirframePartId.FlapR))
            {
                var st = EvalSurfaceVisual(AirframePartId.FlapR, flapPosition, _fleetKinematics.FlapMaxDeg, 8.0f);
                fFlapRVis = st.Visible;
                flapRRot = new(ToGodotVec(_fleetKinematics.FlapRight.Axis), Mathf.DegToRad(st.DeflectionDeg));
            }
            fDragLVis = !IsDamagePartDetached(AirframePartId.WingOuterL);
            fDragRVis = !IsDamagePartDetached(AirframePartId.WingOuterR);
        }

        for (int i = 0; i < _fleetControlRigs.Count; i++)
        {
            FleetControlRig rig = _fleetControlRigs[i];
            if (rig.AileronL.Node is not null) { rig.AileronL.Node.Visible = fAilLVis; if (fAilLVis) ApplyPivotRotation(rig.AileronL, in aileronLRot, in aileronLPivot); }
            if (rig.AileronR.Node is not null) { rig.AileronR.Node.Visible = fAilRVis; if (fAilRVis) ApplyPivotRotation(rig.AileronR, in aileronRRot, in aileronRPivot); }
            if (rig.AileronLowerL.Node is not null) { rig.AileronLowerL.Node.Visible = fAilLVis; if (fAilLVis) ApplyPivotRotation(rig.AileronLowerL, in aileronLRot, in aileronLPivot); }
            if (rig.AileronLowerR.Node is not null) { rig.AileronLowerR.Node.Visible = fAilRVis; if (fAilRVis) ApplyPivotRotation(rig.AileronLowerR, in aileronRRot, in aileronRPivot); }
            if (rig.ElevatorL.Node is not null) { rig.ElevatorL.Node.Visible = fElevLVis; if (fElevLVis) ApplyPivotRotation(rig.ElevatorL, in elevatorLRot, in elevatorLPivot); }
            if (rig.ElevatorR.Node is not null) { rig.ElevatorR.Node.Visible = fElevRVis; if (fElevRVis) ApplyPivotRotation(rig.ElevatorR, in elevatorRRot, in elevatorRPivot); }
            if (rig.RudderLeftOrSingle.Node is not null) { rig.RudderLeftOrSingle.Node.Visible = fRudVis; if (fRudVis) ApplyPivotRotation(rig.RudderLeftOrSingle, in rudderLRot, in rudderLPivot); }
            if (_fleetKinematics.HasTwinRudder && rig.RudderRight.Node is not null)
            {
                rig.RudderRight.Node.Visible = fRudVis;
                if (fRudVis) ApplyPivotRotation(rig.RudderRight, in rudderRRot, in rudderRPivot);
            }
            if (rig.FlapL.Node is not null) { rig.FlapL.Node.Visible = fFlapLVis; if (fFlapLVis) ApplyPivotRotation(rig.FlapL, in flapLRot, in flapLPivot); }
            if (rig.FlapR.Node is not null) { rig.FlapR.Node.Visible = fFlapRVis; if (fFlapRVis) ApplyPivotRotation(rig.FlapR, in flapRRot, in flapRPivot); }
            if (_fleetKinematics.DragRudders.HasDragRudders)
            {
                if (rig.DragRudderUpperL.Node is not null) { rig.DragRudderUpperL.Node.Visible = fDragLVis; if (fDragLVis) ApplyPivotRotation(rig.DragRudderUpperL, in dragUpperLRot, in dragUpperLPivot); }
                if (rig.DragRudderLowerL.Node is not null) { rig.DragRudderLowerL.Node.Visible = fDragLVis; if (fDragLVis) ApplyPivotRotation(rig.DragRudderLowerL, in dragLowerLRot, in dragLowerLPivot); }
                if (rig.DragRudderUpperR.Node is not null) { rig.DragRudderUpperR.Node.Visible = fDragRVis; if (fDragRVis) ApplyPivotRotation(rig.DragRudderUpperR, in dragUpperRRot, in dragUpperRPivot); }
                if (rig.DragRudderLowerR.Node is not null) { rig.DragRudderLowerR.Node.Visible = fDragRVis; if (fDragRVis) ApplyPivotRotation(rig.DragRudderLowerR, in dragLowerRRot, in dragLowerRPivot); }
            }
            if (_fleetKinematics.Radiator.HasRadiator)
            {
                ApplyPivotRotation(rig.RadiatorFlapLOrCenter, in radLRot, in radLPivot);
                if (!_fleetKinematics.Radiator.IsSingleCenter)
                {
                    ApplyPivotRotation(rig.RadiatorFlapR, in radRRot, in radRPivot);
                }
            }
            if (_fleetKinematics.MainWheelLeft.Enabled)
            {
                ApplyPivotRotation(rig.WheelLeft, in wheelLRot, in wheelLPivot);
            }
            if (_fleetKinematics.MainWheelRight.Enabled)
            {
                ApplyPivotRotation(rig.WheelRight, in wheelRRot, in wheelRPivot);
            }
            if (_fleetKinematics.ThirdWheel.Enabled)
            {
                ApplyPivotRotation(rig.WheelThird, in wheelThirdRot, in wheelThirdPivot);
            }
            if (rig.CanopyHood is not null)
            {
                rig.CanopyHood.Position = rig.CanopyHoodRest + canopyOffset;
            }
        }
    }

    private void BindAftFoldingGear(Node3D model) => _aftFoldingGear.Add(new AftFoldingGear(
        model.FindChild("GearMainL", true, false) as Node3D,
        model.FindChild("GearMainR", true, false) as Node3D,
        model.FindChild("GearTail", true, false) as Node3D));

    private static void SetAftFoldingMainGear(Node3D? leg, bool visible, double extension)
    {
        if (leg is not null)
        {
            // Fold aft about the nacelle trunnion; the fully stowed wheel is behind the skin.
            leg.Rotation = new Vector3(Mathf.Lerp(-1.68f, 0.0f, (float)extension), 0.0f, 0.0f);
            leg.Visible = visible;
        }
    }

    private readonly record struct FleetGearRig(
        BoundSurface Left,
        BoundSurface Right,
        BoundSurface Tail,
        Node3D? StowedLeft,
        Node3D? StowedRight,
        Node3D? StowedTail,
        FoldingDoorRig DoorsLeft,
        FoldingDoorRig DoorsRight);

    /// <summary>Parts around a main leg that carries its own door; empty on most aircraft.</summary>
    private readonly record struct FoldingDoorRig(BoundSurface InnerDoor, BoundSurface Brace, BoundSurface Pin, Node3D[] LegParts)
    {
        public static FoldingDoorRig Bind(Node3D model, Node3D? leg, string side)
        {
            var parts = new List<Node3D>();
            int count = leg?.GetChildCount() ?? 0;
            for (int i = 0; i < count; i++)
            {
                if (leg!.GetChild(i) is Node3D part && !part.Name.ToString().StartsWith("GearDoors", StringComparison.Ordinal))
                {
                    parts.Add(part);
                }
            }

            return new FoldingDoorRig(
                BoundSurface.Bind(model.FindChild("GearInnerDoor" + side, true, false) as Node3D),
                BoundSurface.Bind(model.FindChild("GearBrace" + side, true, false) as Node3D),
                BoundSurface.Bind(model.FindChild("GearPin" + side, true, false) as Node3D),
                parts.ToArray());
        }
    }

    private void BindFleetGear(Node3D model)
    {
        var left = model.FindChild("GearMainL", true, false) as Node3D;
        var right = model.FindChild("GearMainR", true, false) as Node3D;
        var tail = model.FindChild("GearTail", true, false) as Node3D;
        var stowedL = model.FindChild("GearStowedL", true, false) as Node3D;
        var stowedR = model.FindChild("GearStowedR", true, false) as Node3D;
        var stowedTail = model.FindChild("GearStowedTail", true, false) as Node3D;
        if (stowedL is not null) stowedL.Visible = false;
        if (stowedR is not null) stowedR.Visible = false;
        if (stowedTail is not null) stowedTail.Visible = false;
        if (left is not null || right is not null || tail is not null
            || stowedL is not null || stowedR is not null || stowedTail is not null)
        {
            _fleetGearRigs.Add(new FleetGearRig(
                BoundSurface.Bind(left),
                BoundSurface.Bind(right),
                BoundSurface.Bind(tail),
                stowedL,
                stowedR,
                stowedTail,
                FoldingDoorRig.Bind(model, left, "L"),
                FoldingDoorRig.Bind(model, right, "R")));
        }
    }

    private static void ApplyGearPose(
        in BoundSurface leg,
        Node3D? stowed,
        in FleetExteriorKinematicsModel.GearPoseVisualState pose)
    {
        if (leg.Node is not null)
        {
            leg.Node.Visible = pose.ExtendedVisible;
            if (pose.ExtendedVisible)
            {
                leg.Node.Basis = pose.RotationDeg != 0.0f
                    ? leg.RestBasis * new Basis(ToGodotVec(pose.RotationAxis), Mathf.DegToRad(pose.RotationDeg))
                    : leg.RestBasis;
                leg.Node.Position = pose.OffsetY != 0.0f
                    ? leg.RestPosition + new Vector3(0.0f, pose.OffsetY, 0.0f)
                    : leg.RestPosition;
                if (pose.ScaleY != 1.0f)
                {
                    leg.Node.Scale = new Vector3(1.0f, pose.ScaleY, 1.0f);
                }
            }
        }

        if (stowed is not null)
        {
            stowed.Visible = pose.StowedVisible;
        }
    }

    private static void ApplyFoldingDoorPose(
        in BoundSurface leg, in FoldingDoorRig rig, bool wingLost,
        in FleetExteriorKinematicsModel.FoldingDoorPose pose)
    {
        if (leg.Node is not null)
        {
            leg.Node.Position = leg.RestPosition + new Vector3(pose.LegOffsetX, pose.LegOffsetY, 0.0f);
            if (pose.LegYawDeg != 0.0f && leg.Node.Visible)
            {
                leg.Node.Basis = new Basis(Vector3.Up, Mathf.DegToRad(pose.LegYawDeg)) * leg.Node.Basis;
            }
        }

        foreach (Node3D part in rig.LegParts)
        {
            part.Visible = pose.LegVisible;
        }

        if (rig.Brace.Node is not null)
        {
            rig.Brace.Node.Visible = pose.LegVisible && !wingLost;
            rig.Brace.Node.Position = rig.Brace.RestPosition + new Vector3(0.0f, pose.BraceOffsetY, 0.0f);
            rig.Brace.Node.Basis = rig.Brace.RestBasis * new Basis(Vector3.Back, Mathf.DegToRad(pose.BraceDeg));
        }

        if (rig.InnerDoor.Node is not null)
        {
            rig.InnerDoor.Node.Visible = !wingLost;
            rig.InnerDoor.Node.Basis = rig.InnerDoor.RestBasis * new Basis(Vector3.Back, Mathf.DegToRad(pose.InnerDoorDeg));
        }

        if (rig.Pin.Node is not null)
        {
            rig.Pin.Node.Visible = !wingLost;
            rig.Pin.Node.Position = rig.Pin.RestPosition + new Vector3(0.0f, pose.PinOffsetY, 0.0f);
        }
    }

    private void BindLiberatorMechanisms(Node3D model)
    {
        var ball = model.FindChild("BallTurretLift", true, false) as Node3D;
        _liberatorMechanisms.Add(new LiberatorMechanisms(
            model.FindChild("GearMainL", true, false) as Node3D,
            model.FindChild("GearMainR", true, false) as Node3D,
            model.FindChild("GearTail", true, false) as Node3D,
            ball, ball?.Position.Y ?? 0.0f));
    }

    private static void SetLiberatorMainGear(Node3D? leg, double extension, float side)
    {
        if (leg is null)
        {
            return;
        }

        float folding = 1.0f - (float)extension;
        // The leg shortens into the well as it swings outboard.
        leg.Rotation = new Vector3(0.0f, 0.0f, side * folding * Mathf.Pi * 0.5f);
        leg.Scale = new Vector3(1.0f, 1.0f - 0.24f * folding, 1.0f);
    }

    private static void SetGearLeg(Node3D? leg, FleetExteriorKinematicsModel.GearLegVisualState state)
    {
        if (leg is null)
        {
            return;
        }

        leg.Visible = state.Visible;
        leg.Scale = new Vector3(1.0f, state.ScaleY, 1.0f);
    }

}
