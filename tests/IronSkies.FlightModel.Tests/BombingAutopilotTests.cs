using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class BombingAutopilotTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public BombingAutopilotTests(ITestOutputHelper output) => _output = output;

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static Dictionary<string, StoreDefinition> LoadStores() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    [Fact]
    public void C1Autopilot_HoldsWingsLevelAltitudeAndCourse()
    {
        AircraftDefinition def = LoadAircraft("b17g");
        AircraftState state = AircraftState.CreateAirborne(def, 5000.0, 105.0);
        // Start with a mild roll/bank upset.
        state.Orientation = state.Orientation * Quat.FromAxisAngle(Vec3.UnitX, 8.0 * DeterministicMath.DegToRad);
        var sim = new AircraftSimulator(def, state);
        sim.ConfigureBombing(new BombingSpec { Autopilot = BombingAutopilotMode.C1 });

        Vec3 fwd0 = sim.State.Orientation.Rotate(Vec3.UnitX);
        double targetHeading = DeterministicMath.Atan2(fwd0.X, fwd0.Y);
        sim.BombingAutopilotState.Engage(BombingAutopilotMode.C1, 5000.0, targetHeading);

        var baseControls = new Controls(Throttle: 0.72, GearDown: 0.0, Radiator: 0.4, Mixture: 0.85);
        for (int i = 0; i < 240 * 15; i++)
        {
            sim.Step(baseControls, Dt);
        }

        Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -sim.State.Orientation.Rotate(Vec3.UnitZ);
        double bankDeg = DeterministicMath.Abs(DeterministicMath.Atan2(-right.Z, up.Z) / DeterministicMath.DegToRad);
        double altErrM = DeterministicMath.Abs(sim.State.Position.Z - 5000.0);
        Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
        double hdgErrDeg = DeterministicMath.Abs(
            (DeterministicMath.Atan2(fwd.X, fwd.Y) - targetHeading) / DeterministicMath.DegToRad);

        _output.WriteLine($"C-1 15s hold: bank={bankDeg:F2}deg altErr={altErrM:F1}m hdgErr={hdgErrDeg:F2}deg");
        Assert.True(sim.BombingAutopilotState.Engaged);
        Assert.True(bankDeg < 5.0, $"Expected wings near level, got bank={bankDeg:F2} deg");
        Assert.True(altErrM < 120.0, $"Expected altitude hold within 120 m, got {altErrM:F1} m");
        Assert.True(hdgErrDeg < 8.0, $"Expected course hold within 8 deg, got {hdgErrDeg:F2} deg");
    }

    [Fact]
    public void VirtualPilotPdi_ExhibitsHumanTalkOnLagVsC1()
    {
        AircraftDefinition def = LoadAircraft("lancaster-b1");
        AircraftState state = AircraftState.CreateAirborne(def, 4500.0, 95.0);
        var pdi = new BombingAutopilot();
        var c1 = new BombingAutopilot();
        pdi.Engage(BombingAutopilotMode.VirtualPilotPdi, 4500.0, 0.0);
        c1.Engage(BombingAutopilotMode.C1, 4500.0, 0.0);

        double errRad = 8.0 * DeterministicMath.DegToRad;
        Controls manual = new(Throttle: 0.7, GearDown: 0.0);
        Controls pdiFirst = pdi.Step(state, in manual, errRad, Dt, useExternalHeadingError: true);
        Controls c1First = c1.Step(state, in manual, errRad, Dt, useExternalHeadingError: true);

        Assert.True(DeterministicMath.Abs(pdiFirst.Aileron) < DeterministicMath.Abs(c1First.Aileron) * 0.25,
            "VirtualPilotPdi should lag behind immediate C-1 servo response");

        Controls pdiLate = pdiFirst;
        for (int i = 0; i < 240 * 2; i++)
        {
            pdiLate = pdi.Step(state, in manual, errRad, Dt, useExternalHeadingError: true);
        }

        Assert.True(DeterministicMath.Abs(pdiLate.Aileron) > 0.15,
            "VirtualPilotPdi should converge toward the commanded PDI turn after ~2 s");
    }

    [Theory]
    [InlineData(0.20, 0.0, 0.0)]
    [InlineData(0.0, -0.18, 0.0)]
    [InlineData(0.0, 0.0, 0.25)]
    public void ManualStickOrRudderPastThreshold_ImmediatelyDisengagesAutopilot(
        double aileron, double elevator, double rudder)
    {
        AircraftDefinition def = LoadAircraft("b17g");
        AircraftState state = AircraftState.CreateAirborne(def, 5000.0, 100.0);
        var ap = new BombingAutopilot();
        ap.Engage(BombingAutopilotMode.C1, 5000.0, 0.0);

        var manual = new Controls(Elevator: elevator, Aileron: aileron, Rudder: rudder, Throttle: 0.7);
        Controls result = ap.Step(state, in manual, 0.1, Dt, useExternalHeadingError: true);

        Assert.False(ap.Engaged);
        Assert.True(ap.DisengagedByBreakout);
        Assert.Equal(manual, result);
    }

    [Fact]
    public void Ju88A4_DiveBrakesAndSturzflugautomatik_RecoverSafely()
    {
        AircraftDefinition def = LoadAircraft("ju88-a4");
        AircraftState state = AircraftState.CreateAirborne(def, 1800.0, 115.0);
        // Pitch nose down 55 degrees into a steep dive aligned with velocity vector.
        double diveAngle = 55.0 * DeterministicMath.DegToRad;
        Quat diveOrient = state.Orientation * Quat.FromAxisAngle(Vec3.UnitY, -diveAngle);
        state.Orientation = diveOrient;
        state.VelocityEnu = diveOrient.Rotate(Vec3.UnitX) * 115.0;

        var loadout = new LoadoutDefinition
        {
            Name = "dive-test",
            Stations = [new StoreStation { StoreId = "sc-500", Count = 1, PositionBody = new Vec3(0.0, -2.5, 0.8) }],
        };
        var sim = new AircraftSimulator(def, state, loadout: loadout, storeCatalogue: LoadStores());
        sim.ConfigureBombing(new BombingSpec
        {
            Sight = BombsightKind.Lotfe7,
            SecondarySight = BombsightKind.Stuvi5B,
            Autopilot = BombingAutopilotMode.PatinPds,
            DiveBrakes = new DiveBrakeSpec
            {
                Cd0Increment = 0.065,
                TransitSeconds = 1.5,
                HasAutoPullout = true,
                PulloutG = 4.2,
                DefaultReleaseAglM = 750.0,
            },
        });
        sim.DiveBrakes.SetDeployImmediate(1.0);

        var diveHoldControls = new Controls(Elevator: -0.08, Throttle: 0.15, GearDown: 0.0, Radiator: 0.2, Mixture: 0.85);
        var neutralControls = new Controls(Throttle: 0.15, GearDown: 0.0, Radiator: 0.2, Mixture: 0.85);
        bool sawPullout = false;
        double peakG = 0.0;
        double minAlt = double.MaxValue;
        double maxIasKmh = 0.0;
        bool recovered = false;

        for (int i = 0; i < 240 * 18; i++)
        {
            sim.Step(sawPullout ? neutralControls : diveHoldControls, Dt);
            if (sim.IsAutoPulloutActive) sawPullout = true;
            peakG = DeterministicMath.Max(peakG, sim.Telemetry.LoadFactorG);
            minAlt = DeterministicMath.Min(minAlt, sim.State.Position.Z);
            double iasMs = DeterministicMath.Sqrt(2.0 * sim.Telemetry.DynamicPressurePa / 1.225);
            maxIasKmh = DeterministicMath.Max(maxIasKmh, iasMs * 3.6);

            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            double pitchDeg = DeterministicMath.Atan2(
                fwd.Z, DeterministicMath.Sqrt(fwd.X * fwd.X + fwd.Y * fwd.Y)) / DeterministicMath.DegToRad;
            if (sawPullout && pitchDeg >= 4.0)
            {
                recovered = true;
                break;
            }
        }

        _output.WriteLine(
            $"Ju88 dive: sawPullout={sawPullout} recovered={recovered} minAlt={minAlt:F1}m peakG={peakG:F2}g maxIAS={maxIasKmh:F1}km/h");
        Assert.False(sim.Crashed, "Ju 88 A-4 should not crash during automatic dive recovery");
        Assert.True(sawPullout, "Sturzflugautomatik must engage below contact altitude");
        Assert.True(recovered, "Sturzflugautomatik must recover nose above horizon");
        Assert.True(minAlt > 150.0, $"Expected safe ground clearance, got minAlt={minAlt:F1} m");
        Assert.True(maxIasKmh < 675.0, $"Dive brakes should cap IAS below 675 km/h, got {maxIasKmh:F1} km/h");
        Assert.True(peakG < 6.0, $"Peak pullout load should stay controlled, got {peakG:F2} g");
    }

    [Fact]
    public void AutopilotStep_DoesNotAllocate()
    {
        AircraftDefinition def = LoadAircraft("b17g");
        AircraftState state = AircraftState.CreateAirborne(def, 5000.0, 100.0);
        var ap = new BombingAutopilot();
        ap.Engage(BombingAutopilotMode.VirtualPilotPdi, 5000.0, 0.2);
        var manual = new Controls(Throttle: 0.7, GearDown: 0.0);

        for (int i = 0; i < 64; i++)
        {
            _ = ap.Step(state, in manual, 0.05, Dt, useExternalHeadingError: true);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                _ = ap.Step(state, in manual, 0.05, Dt, useExternalHeadingError: true);
            }
        });
        Assert.Equal(0, allocated);
    }
}
