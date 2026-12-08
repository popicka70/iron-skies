using IronSkies.FlightModel.Aircraft;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class SpitfireExteriorMotionTests
{
    [Fact]
    public void HingeAxes_AreUnitLengthAndMirrorSymmetric()
    {
        static void AssertUnit(SpitfireExteriorMotionModel.Axis3 a)
        {
            double len = System.Math.Sqrt(a.X * a.X + a.Y * a.Y + a.Z * a.Z);
            Assert.InRange(len, 0.999, 1.001);
        }

        AssertUnit(SpitfireExteriorMotionModel.AileronLeftAxis);
        AssertUnit(SpitfireExteriorMotionModel.AileronRightAxis);
        AssertUnit(SpitfireExteriorMotionModel.FlapLeftAxis);
        AssertUnit(SpitfireExteriorMotionModel.FlapRightAxis);
        AssertUnit(SpitfireExteriorMotionModel.ElevatorLeftAxis);
        AssertUnit(SpitfireExteriorMotionModel.ElevatorRightAxis);
        AssertUnit(SpitfireExteriorMotionModel.RudderAxis);
        AssertUnit(SpitfireExteriorMotionModel.RadiatorFlapAxis);
        AssertUnit(SpitfireExteriorMotionModel.MainGearLeftAxis);
        AssertUnit(SpitfireExteriorMotionModel.MainGearRightAxis);

        // Mirror symmetry across X=0 (both wing hinge vectors point generally +X, so Y and Z flip sign).
        Assert.Equal(SpitfireExteriorMotionModel.AileronLeftAxis.X, SpitfireExteriorMotionModel.AileronRightAxis.X, precision: 4);
        Assert.Equal(-SpitfireExteriorMotionModel.AileronLeftAxis.Y, SpitfireExteriorMotionModel.AileronRightAxis.Y, precision: 4);
        Assert.Equal(-SpitfireExteriorMotionModel.AileronLeftAxis.Z, SpitfireExteriorMotionModel.AileronRightAxis.Z, precision: 4);

        Assert.Equal(SpitfireExteriorMotionModel.FlapLeftAxis.X, SpitfireExteriorMotionModel.FlapRightAxis.X, precision: 4);
        Assert.Equal(-SpitfireExteriorMotionModel.FlapLeftAxis.Y, SpitfireExteriorMotionModel.FlapRightAxis.Y, precision: 4);
        Assert.Equal(-SpitfireExteriorMotionModel.FlapLeftAxis.Z, SpitfireExteriorMotionModel.FlapRightAxis.Z, precision: 4);

        // Main gear pintle axes mirror X across fuselage centreline.
        Assert.Equal(-SpitfireExteriorMotionModel.MainGearLeftAxis.X, SpitfireExteriorMotionModel.MainGearRightAxis.X, precision: 4);
        Assert.Equal(SpitfireExteriorMotionModel.MainGearLeftAxis.Y, SpitfireExteriorMotionModel.MainGearRightAxis.Y, precision: 4);
        Assert.Equal(SpitfireExteriorMotionModel.MainGearLeftAxis.Z, SpitfireExteriorMotionModel.MainGearRightAxis.Z, precision: 4);
    }

    [Fact]
    public void ControlSurfaces_MatchSpitfireMk9DifferentialAndAsymmetricLimits()
    {
        var neutral = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(0.0, 0.0, 0.0);
        Assert.Equal(0.0f, neutral.AileronLeftDeg);
        Assert.Equal(0.0f, neutral.AileronRightDeg);
        Assert.Equal(0.0f, neutral.ElevatorLeftDeg);
        Assert.Equal(0.0f, neutral.ElevatorRightDeg);
        Assert.Equal(0.0f, neutral.RudderDeg);

        // Right roll (+1): Frise differential -> starboard TE UP (-26°), port TE DOWN (+18°).
        var rollRight = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(0.0, 1.0, 0.0);
        Assert.Equal(-26.0f, rollRight.AileronRightDeg, precision: 4);
        Assert.Equal(18.0f, rollRight.AileronLeftDeg, precision: 4);

        // Left roll (-1): port TE UP (-26°), starboard TE DOWN (+18°).
        var rollLeft = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(0.0, -1.0, 0.0);
        Assert.Equal(-26.0f, rollLeft.AileronLeftDeg, precision: 4);
        Assert.Equal(18.0f, rollLeft.AileronRightDeg, precision: 4);

        // Pitch UP (+1) -> elevators TE UP (-28°); pitch DOWN (-1) -> elevators TE DOWN (+23°).
        var pitchUp = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(1.0, 0.0, 0.0);
        Assert.Equal(-28.0f, pitchUp.ElevatorLeftDeg, precision: 4);
        Assert.Equal(-28.0f, pitchUp.ElevatorRightDeg, precision: 4);

        var pitchDown = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(-1.0, 0.0, 0.0);
        Assert.Equal(23.0f, pitchDown.ElevatorLeftDeg, precision: 4);
        Assert.Equal(23.0f, pitchDown.ElevatorRightDeg, precision: 4);

        // Right rudder (+1) -> rudder TE RIGHT (+28°); left rudder (-1) -> LEFT (-28°).
        var yawRight = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(0.0, 0.0, 1.0);
        Assert.Equal(28.0f, yawRight.RudderDeg, precision: 4);
        var yawLeft = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(0.0, 0.0, -1.0);
        Assert.Equal(-28.0f, yawLeft.RudderDeg, precision: 4);
    }

    [Fact]
    public void ControlSurfaces_ClampAndSanitizeNonFiniteInputs()
    {
        var clamped = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(5.0, -4.0, 9.0);
        Assert.Equal(-28.0f, clamped.ElevatorLeftDeg, precision: 4);
        Assert.Equal(-26.0f, clamped.AileronLeftDeg, precision: 4);
        Assert.Equal(18.0f, clamped.AileronRightDeg, precision: 4);
        Assert.Equal(28.0f, clamped.RudderDeg, precision: 4);

        var nan = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(double.NaN, double.PositiveInfinity, double.NegativeInfinity);
        Assert.Equal(0.0f, nan.AileronLeftDeg);
        Assert.Equal(0.0f, nan.AileronRightDeg);
        Assert.Equal(0.0f, nan.ElevatorLeftDeg);
        Assert.Equal(0.0f, nan.RudderDeg);
    }

    [Fact]
    public void SplitFlaps_MapZeroToEightyFiveDegrees()
    {
        Assert.Equal(0.0f, SpitfireExteriorMotionModel.ComputeSplitFlapDeg(0.0), precision: 4);
        Assert.Equal(42.5f, SpitfireExteriorMotionModel.ComputeSplitFlapDeg(0.5), precision: 4);
        Assert.Equal(85.0f, SpitfireExteriorMotionModel.ComputeSplitFlapDeg(1.0), precision: 4);
        Assert.Equal(85.0f, SpitfireExteriorMotionModel.ComputeSplitFlapDeg(1.5), precision: 4);
        Assert.Equal(0.0f, SpitfireExteriorMotionModel.ComputeSplitFlapDeg(double.NaN), precision: 4);
    }

    [Fact]
    public void MainGear_RetractsOutwardUpAndKeepsMk9TailWheelFixed()
    {
        var down = SpitfireExteriorMotionModel.ComputeMainGearRetractionDeg(1.0);
        Assert.Equal(0.0f, down.LeftDeg, precision: 4);
        Assert.Equal(0.0f, down.RightDeg, precision: 4);
        Assert.True(down.TailWheelVisible);

        var mid = SpitfireExteriorMotionModel.ComputeMainGearRetractionDeg(0.5);
        Assert.InRange(mid.LeftDeg, 38.0f, 48.0f);
        Assert.InRange(mid.RightDeg, -48.0f, -38.0f);
        // Subtle authentic hydraulic stagger: port leg slightly leads starboard in mid-transit.
        Assert.True(mid.LeftDeg > System.Math.Abs(mid.RightDeg));
        Assert.True(mid.TailWheelVisible);

        var up = SpitfireExteriorMotionModel.ComputeMainGearRetractionDeg(0.0);
        Assert.Equal(SpitfireExteriorMotionModel.MainGearRetractMaxDeg, up.LeftDeg, precision: 4);
        Assert.Equal(-SpitfireExteriorMotionModel.MainGearRetractMaxDeg, up.RightDeg, precision: 4);
        // Standard Spitfire LF Mk IX tailwheel is fixed (never hidden or retracted in flight).
        Assert.True(up.TailWheelVisible);
    }

    [Fact]
    public void CanopySlide_OpensOnGroundLowSpeedClosesInFlightAndHonoursOverride()
    {
        var state = default(SpitfireExteriorMotionModel.CanopyState);

        // Spawned parked on the ground -> snaps open immediately on first step.
        float parked = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(
            ref state, 1.0 / 60.0, onGround: true, speedMs: 0.0, engineRpm: 700.0);
        Assert.Equal(SpitfireExteriorMotionModel.CanopySlideMaxM, parked, precision: 4);

        // Accelerate past close threshold (18 m/s) -> slides smoothly closed over ~1.2 s (halfway at 0.6 s).
        float midClose = parked;
        for (int i = 0; i < 36; i++)
        {
            midClose = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(
                ref state, 1.0 / 60.0, onGround: true, speedMs: 18.0, engineRpm: 2400.0);
        }
        Assert.InRange(midClose, 0.23f, 0.29f);

        for (int i = 0; i < 60; i++)
        {
            midClose = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(
                ref state, 1.0 / 30.0, onGround: false, speedMs: 90.0, engineRpm: 2600.0);
        }
        Assert.Equal(0.0f, midClose, precision: 4);

        // Forced open in flight via CLI override.
        float forcedOpen = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(
            ref state, 1.0 / 60.0, onGround: false, speedMs: 120.0, engineRpm: 2600.0,
            SpitfireExteriorMotionModel.CanopyOverrideMode.ForceOpen);
        Assert.Equal(SpitfireExteriorMotionModel.CanopySlideMaxM, forcedOpen, precision: 4);

        // Forced closed on ground via CLI override.
        float forcedClosed = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(
            ref state, 1.0 / 60.0, onGround: true, speedMs: 0.0, engineRpm: 0.0,
            SpitfireExteriorMotionModel.CanopyOverrideMode.ForceClosed);
        Assert.Equal(0.0f, forcedClosed, precision: 4);
    }

    [Fact]
    public void RadiatorFlaps_FollowMerlin66ThermostatAndGroundRule()
    {
        // Cool cruise in flight -> streamlined closed (0 deg).
        float coolCruise = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(
            coolantC: 75.0, onGround: false, speedMs: 130.0, manualRadiator: 0.5);
        Assert.Equal(0.0f, coolCruise, precision: 4);

        // Hot climb at 115 deg C thermostat threshold -> fully open (+28 deg).
        float hotClimb = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(
            coolantC: 115.0, onGround: false, speedMs: 70.0, manualRadiator: 0.5);
        Assert.Equal(SpitfireExteriorMotionModel.RadiatorFlapMaxDeg, hotClimb, precision: 4);

        // Mid thermostat band (103.5 deg C) -> ~50% open.
        float midTemp = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(
            coolantC: 103.5, onGround: false, speedMs: 100.0, manualRadiator: 0.5);
        Assert.InRange(midTemp, 12.0f, 16.0f);

        // Ground taxi even when cool -> open to 85% for ground propwash cooling.
        float groundCool = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(
            coolantC: 55.0, onGround: true, speedMs: 4.0, manualRadiator: 0.5);
        Assert.Equal(
            (float)(SpitfireExteriorMotionModel.RadiatorGroundMinOpen * SpitfireExteriorMotionModel.RadiatorFlapMaxDeg),
            groundCool,
            precision: 4);
    }

    [Fact]
    public void Simulator_ExposesReadOnlyEffectiveControlDeflections()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory("aircraft/spitfire-mk9");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 500.0, 110.0));
        var controls = new Controls(
            Elevator: 0.4,
            Aileron: -0.6,
            Rudder: 0.25,
            Throttle: 0.8,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            Brake: 0.0,
            TrimElevator: 0.5,
            TrimAileron: 0.0,
            TrimRudder: 0.5,
            Mixture: 0.85);

        sim.Step(controls, 1.0 / 240.0);

        var atm = IronSkies.FlightModel.Atmosphere.Isa.Sample(500.0);
        double qbar = 0.5 * atm.DensityKgM3 * 110.0 * 110.0;
        double mach = 110.0 / atm.SpeedOfSoundMs;
        double machCtrl = IronSkies.FlightModel.Aero.AeroModel.MachControlFactor(def, mach);
        double elevExp = (0.4 * IronSkies.FlightModel.Aero.AeroModel.ControlStiffeningFactor(qbar, def.ElevatorStiffeningQPa)
            + 0.5 * def.TrimElevatorAuthority + def.FixedElevatorTabBias) * machCtrl;
        double ailExp = (-0.6 * IronSkies.FlightModel.Aero.AeroModel.ControlStiffeningFactor(qbar, def.AileronStiffeningQPa)
            + def.FixedAileronTabBias) * machCtrl;
        double rudExp = (0.25 * IronSkies.FlightModel.Aero.AeroModel.ControlStiffeningFactor(qbar, def.RudderStiffeningQPa)
            + 0.5 * def.TrimRudderAuthority + def.FixedRudderTabBias) * machCtrl;

        Assert.Equal(elevExp, sim.LastElevatorDeflection, precision: 6);
        Assert.Equal(ailExp, sim.LastAileronDeflection, precision: 6);
        Assert.Equal(rudExp, sim.LastRudderDeflection, precision: 6);
    }

    [Fact]
    public void ExteriorMappings_DoNotAllocate()
    {
        var canopyState = default(SpitfireExteriorMotionModel.CanopyState);
        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(0.3, -0.5, 0.2);
            _ = SpitfireExteriorMotionModel.ComputeSplitFlapDeg(0.5);
            _ = SpitfireExteriorMotionModel.ComputeMainGearRetractionDeg(0.5);
            _ = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(ref canopyState, 1.0 / 60.0, true, 5.0, 750.0);
            _ = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(100.0, false, 110.0, 0.5);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            var probeCanopy = canopyState;
            sink = 0.0f;
            for (int i = 0; i < 10_000; i++)
            {
                double frac = (i % 101) * 0.01;
                var cs = SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(frac * 2.0 - 1.0, 1.0 - frac * 2.0, frac - 0.5);
                float fl = SpitfireExteriorMotionModel.ComputeSplitFlapDeg(frac);
                var gr = SpitfireExteriorMotionModel.ComputeMainGearRetractionDeg(frac);
                float cn = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(ref probeCanopy, 1.0 / 60.0, (i & 1) == 0, frac * 30.0, 800.0);
                float rd = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(60.0 + frac * 70.0, (i & 2) == 0, frac * 100.0, 0.5);
                sink += cs.AileronLeftDeg + cs.AileronRightDeg + cs.ElevatorLeftDeg + cs.ElevatorRightDeg + cs.RudderDeg
                    + fl + gr.LeftDeg + gr.RightDeg + cn + rd;
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }
}
