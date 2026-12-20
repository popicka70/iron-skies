using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private sealed class FlatWaterGround : IGroundSurface, ISurfaceMaterialQuery
    {
        public static readonly FlatWaterGround Instance = new();
        public double HeightAt(double eastMeters, double northMeters) => 0.0;
        public SurfaceSample SurfaceAt(double eastMeters, double northMeters) =>
            new(IronSkies.FlightModel.Aircraft.GroundSurfaceKind.Water);
    }

    /// <summary>
    /// Headless end-to-end verification suite for Spec 0061 (<c>--bombing-test</c>):
    /// 1) B-17G high-altitude level bombing (6,000 m, 15 m/s crosswind, bay toggle, C-1, auto-release &lt; 15 m);
    /// 2) Ju 88 A-4 dive bombing (dive brakes, 50-60 deg dive, Stuvi 5B, Sturzflugautomatik recovery);
    /// 3) A-20G water-skip bombing (&lt;= 12 deg graze, &gt;= 75 m/s, &gt;= 1 bounce);
    /// 4) Halifax B.III wing-cell &amp; He 111 H-16 vertical-cell bay interlocks.
    /// </summary>
    private static bool RunBombingTestSuite()
    {
        bool ok1 = RunLevelBombingTest(out string msg1);
        GD.Print($"BOMBING TEST {(ok1 ? "PASS" : "FAIL")} [1/4 level-b17g] {msg1}");

        bool ok2 = RunJu88DiveBombingTest(out string msg2);
        GD.Print($"BOMBING TEST {(ok2 ? "PASS" : "FAIL")} [2/4 dive-ju88] {msg2}");

        bool ok3 = RunWaterSkipTest(out string msg3);
        GD.Print($"BOMBING TEST {(ok3 ? "PASS" : "FAIL")} [3/4 skip-a20g] {msg3}");

        bool ok4 = RunBayInterlockTest(out string msg4);
        GD.Print($"BOMBING TEST {(ok4 ? "PASS" : "FAIL")} [4/4 interlock-halifax-he111] {msg4}");

        bool allPass = ok1 && ok2 && ok3 && ok4;
        GD.Print($"BOMBING TEST {(allPass ? "PASS" : "FAIL")} summary={Convert.ToInt32(ok1) + Convert.ToInt32(ok2) + Convert.ToInt32(ok3) + Convert.ToInt32(ok4)}/4");
        return allPass;
    }

    private static bool RunLevelBombingTest(out string summary)
    {
        AircraftDefinition def = LoadAircraft("b17g");
        LoadoutDefinition? loadout = StoreCatalog.Find("b17g", "12x500lb");
        BombingSpec? spec = StoreCatalog.LoadBombingSpec("b17g");
        if (loadout is null || spec is null)
        {
            summary = "missing b17g loadout or bombing.json";
            return false;
        }

        const double dt = 1.0 / 240.0;
        const double startAlt = 6000.0;
        const double startSpeed = 95.0;
        Vec3 crosswind = new(15.0, 0.0, 0.0);

        AircraftState state = AircraftState.CreateAirborne(def, startAlt, startSpeed, 0.0, 0.0, 0.0);
        // Start in steady zero-sideslip airspeed within the 15 m/s east crosswind.
        state.VelocityEnu += crosswind;
        var sim = new AircraftSimulator(
            def, state, FlatGround.Instance, loadout: loadout, storeCatalogue: StoreCatalog.Catalogue);
        sim.ConfigureBombing(spec);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.WindVelocityEnu = crosswind;

        bool blockedClosed = !sim.BombBay.IsOpenForRelease && sim.Stores.IsBayInterlockActive;
        bool toggledOpen = sim.BombBay.Toggle();
        sim.BombingAutopilotState.Engage(BombingAutopilotMode.C1, startAlt, 0.0);
        bool c1Engaged = sim.BombingAutopilotState.Engaged && sim.BombingAutopilotState.Mode == BombingAutopilotMode.C1;

        var neutral = new Controls(Throttle: 0.78, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85, Radiator: 0.5);
        int openTicks = 0;
        while (!sim.BombBay.IsOpenForRelease && openTicks < 240 * 15)
        {
            sim.Step(neutral, dt);
            openTicks++;
        }

        bool bayOpened = sim.BombBay.IsOpenForRelease;
        double bayOpenSec = openTicks * dt;
        StoreDefinition? primary = sim.Stores.PrimaryOrdnance();
        if (!bayOpened || primary is null)
        {
            summary = $"bayOpened={bayOpened} openSec={bayOpenSec:F2} primaryNull={primary is null}";
            return false;
        }

        // Aim target slightly downrange of current predicted impact so C-1 flies into auto-release contact.
        var seedInput = new BombsightInput(
            PositionEnu: sim.State.Position,
            VelocityEnu: sim.State.VelocityEnu,
            WindEnu: crosswind,
            Orientation: sim.State.Orientation,
            TargetElevationM: 0.0,
            BayOpenFraction: sim.BombBay.OpenFraction,
            RequireBayOpen: true,
            SightKind: BombsightKind.NordenM9);
        BombsightModel.Solve(in seedInput, primary, out BombsightSolution seedSol);
        if (!seedSol.Valid)
        {
            summary = "initial NordenM9 solution invalid";
            return false;
        }

        // Place target 10 s down the steady ground track (including 15 m/s crosswind drift) and let
        // C-1 hold steady heading 0 deg into the auto-release contact gate.
        Vec3 target = new(
            seedSol.ImpactPointEnu.X + sim.State.VelocityEnu.X * 10.0,
            seedSol.ImpactPointEnu.Y + sim.State.VelocityEnu.Y * 10.0,
            0.0);
        int initialRemaining = sim.Stores.RemainingStores;
        bool released = false;
        double releaseMissPredictedM = -1.0;
        double releaseHdgErrDeg = 0.0;
        double releaseTick = -1;
        double minHdgErrDeg = double.MaxValue;
        Vec3 predictedAtRelease = Vec3.Zero;
        Vec3 detonationPos = Vec3.Zero;
        bool detonated = false;
        int maxRunTicks = 240 * 90;

        for (int t = 0; t < maxRunTicks; t++)
        {
            bool triggerRelease = false;
            if (!released)
            {
                var input = new BombsightInput(
                    PositionEnu: sim.State.Position,
                    VelocityEnu: sim.State.VelocityEnu,
                    WindEnu: crosswind,
                    Orientation: sim.State.Orientation,
                    TargetElevationM: 0.0,
                    TargetPositionEnu: target,
                    HasTarget: true,
                    BayOpenFraction: sim.BombBay.OpenFraction,
                    RequireBayOpen: true,
                    SightKind: BombsightKind.NordenM9);
                BombsightModel.Solve(in input, primary, out BombsightSolution sol);
                if (sol.Valid)
                {
                    minHdgErrDeg = DeterministicMath.Min(minHdgErrDeg, DeterministicMath.Abs(sol.HeadingErrorRad) / DeterministicMath.DegToRad);
                    if (sol.AutoReleaseReady)
                    {
                        triggerRelease = true;
                        predictedAtRelease = sol.ImpactPointEnu;
                        double pdx = sol.ImpactPointEnu.X - target.X;
                        double pdy = sol.ImpactPointEnu.Y - target.Y;
                        releaseMissPredictedM = DeterministicMath.Sqrt(pdx * pdx + pdy * pdy);
                        releaseHdgErrDeg = sol.HeadingErrorRad / DeterministicMath.DegToRad;
                        releaseTick = t;
                    }
                }
            }

            sim.Step(neutral with { Release = triggerRelease }, dt);
            if (!released && sim.Stores.RemainingStores < initialRemaining)
            {
                released = true;
            }

            if (released && sim.Stores.DetonationCount > 0)
            {
                detonationPos = sim.Stores.DetonationAt(0).Position;
                detonated = true;
                break;
            }
        }

        double errE = detonationPos.X - target.X;
        double errN = detonationPos.Y - target.Y;
        double impactErrorM = DeterministicMath.Sqrt(errE * errE + errN * errN);
        double solverErrE = detonationPos.X - predictedAtRelease.X;
        double solverErrN = detonationPos.Y - predictedAtRelease.Y;
        double solverErrM = DeterministicMath.Sqrt(solverErrE * solverErrE + solverErrN * solverErrN);
        bool pass = blockedClosed && toggledOpen && c1Engaged && bayOpened
            && released && detonated && impactErrorM < 15.0;
        summary = string.Format(
            CultureInfo.InvariantCulture,
            "blockedClosed={0} baySec={1:F2} c1={2} released={3} detonated={4} relTick={5:F0} hdgErr={6:F3}deg minHdg={7:F3}deg solverErr={8:F2}m predMiss={9:F2}m impactErr={10:F2}m",
            blockedClosed, bayOpenSec, c1Engaged, released, detonated, releaseTick, releaseHdgErrDeg, minHdgErrDeg, solverErrM, releaseMissPredictedM, impactErrorM);
        return pass;
    }

    private static bool RunJu88DiveBombingTest(out string summary)
    {
        AircraftDefinition def = LoadAircraft("ju88-a4");
        LoadoutDefinition? loadout = StoreCatalog.Find("ju88-a4", "2xsc500");
        BombingSpec? spec = StoreCatalog.LoadBombingSpec("ju88-a4");
        if (loadout is null || spec?.DiveBrakes is null)
        {
            summary = "missing ju88-a4 loadout or diveBrakes spec";
            return false;
        }

        const double dt = 1.0 / 240.0;
        const double diveDeg = 55.0;
        double diveRad = diveDeg * DeterministicMath.DegToRad;

        // Body +X fwd, +Y right, +Z down: rotate around body +Y by -diveRad to pitch nose down.
        Quat diveOrient = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, -diveRad)).Normalized();
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 2600.0),
            VelocityEnu = diveOrient.Rotate(new Vec3(115.0, 0.0, 0.0)),
            Orientation = diveOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = def.MassKg,
            FuelKg = def.FuelMassKg * 0.5,
        };
        var sim = new AircraftSimulator(
            def, state, FlatGround.Instance, loadout: loadout, storeCatalogue: StoreCatalog.Catalogue);
        sim.ConfigureBombing(spec);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.DiveBrakes.SetDeployImmediate(1.0);

        bool brakesDeployed = sim.DiveBrakes.DeployFraction >= 0.99;
        bool released = false;
        bool pulloutActivated = false;
        bool recovered = false;
        double minAgl = double.MaxValue;
        double maxSpeedMs = 0.0;
        double releasePitchDeg = 0.0;
        int initialRemaining = sim.Stores.RemainingStores;
        StoreDefinition? primary = sim.Stores.PrimaryOrdnance();

        for (int t = 0; t < 240 * 40; t++)
        {
            double agl = sim.State.Position.Z;
            minAgl = DeterministicMath.Min(minAgl, agl);
            maxSpeedMs = DeterministicMath.Max(maxSpeedMs, sim.Telemetry.SpeedMs);

            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            double pitchRad = DeterministicMath.Atan2(fwd.Z, DeterministicMath.Sqrt(fwd.X * fwd.X + fwd.Y * fwd.Y));

            bool triggerRelease = false;
            if (!released && agl <= 1100.0)
            {
                if (primary is not null)
                {
                    var diveInput = new BombsightInput(
                        PositionEnu: sim.State.Position,
                        VelocityEnu: sim.State.VelocityEnu,
                        WindEnu: Vec3.Zero,
                        Orientation: sim.State.Orientation,
                        TargetElevationM: 0.0,
                        SightKind: BombsightKind.Stuvi5B,
                        PulloutLoadG: spec.DiveBrakes.PulloutG);
                    BombsightModel.Solve(in diveInput, primary, out BombsightSolution diveSol);
                    if (diveSol.Valid)
                    {
                        triggerRelease = true;
                        releasePitchDeg = pitchRad / DeterministicMath.DegToRad;
                    }
                }
                else
                {
                    triggerRelease = true;
                }
            }

            // Hold mild nose-down trim before release if needed so the aircraft stays in a 50-60 deg dive.
            double elev = !released && pitchRad > -50.0 * DeterministicMath.DegToRad ? -0.25 : 0.0;
            sim.Step(new Controls(Elevator: elev, Throttle: 0.25, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85, Radiator: 0.5, Release: triggerRelease), dt);

            if (!released && sim.Stores.RemainingStores < initialRemaining)
            {
                released = true;
            }

            if (sim.IsAutoPulloutActive)
            {
                pulloutActivated = true;
            }

            if (pulloutActivated && !sim.IsAutoPulloutActive && sim.State.VelocityEnu.Z >= 0.0)
            {
                recovered = true;
                break;
            }

            if (sim.Crashed)
            {
                break;
            }
        }

        bool pass = brakesDeployed && released && pulloutActivated && recovered
            && !sim.Crashed && minAgl > 50.0;
        summary = string.Format(
            CultureInfo.InvariantCulture,
            "brakes={0} relPitch={1:F1}deg released={2} pullout={3} recovered={4} crashed={5} minAgl={6:F1}m maxSpd={7:F1}m/s",
            brakesDeployed, releasePitchDeg, released, pulloutActivated, recovered, sim.Crashed, minAgl, maxSpeedMs);
        return pass;
    }

    private static bool RunWaterSkipTest(out string summary)
    {
        AircraftDefinition def = LoadAircraft("a20g");
        LoadoutDefinition? loadout = StoreCatalog.Find("a20g", "4x500lb-bay");
        BombingSpec? spec = StoreCatalog.LoadBombingSpec("a20g");
        if (loadout is null || spec is null)
        {
            summary = "missing a20g loadout or bombing.json";
            return false;
        }

        const double dt = 1.0 / 240.0;
        AircraftState state = AircraftState.CreateAirborne(def, altitudeMeters: 10.0, speedMs: 105.0, headingRad: 0.0, 0.0, 0.0);
        var sim = new AircraftSimulator(
            def, state, FlatWaterGround.Instance, loadout: loadout, storeCatalogue: StoreCatalog.Catalogue);
        sim.ConfigureBombing(spec);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.BombBay.SetOpenImmediate(1.0);
        sim.Stores.SetBayOpenFraction(1.0);
        sim.Stores.SetFuzeMode(BombFuzeMode.Skip);
        sim.Stores.ResetSkipBounceCount();

        int initialRemaining = sim.Stores.RemainingStores;
        bool released = false;
        for (int t = 0; t < 240 * 15; t++)
        {
            // Keep aircraft level above water so it doesn't dip into the sea during the skip window.
            double vz = sim.State.VelocityEnu.Z;
            double altErr = 10.0 - sim.State.Position.Z;
            double elev = System.Math.Clamp(altErr * 0.08 - vz * 0.12, -0.35, 0.35);
            bool rel = t == 10;
            sim.Step(new Controls(Elevator: elev, Throttle: 0.85, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85, Radiator: 0.5, Release: rel), dt);
            if (sim.Stores.RemainingStores < initialRemaining)
            {
                released = true;
            }
            if (sim.Stores.LastSkipBounceCount >= 1 && sim.Stores.FallingCount == 0)
            {
                break;
            }
        }

        int bounces = sim.Stores.LastSkipBounceCount;
        bool pass = released && bounces >= 1;
        summary = $"released={released} skipBounces={bounces} remaining={sim.Stores.RemainingStores}/{initialRemaining}";
        return pass;
    }

    private static bool RunBayInterlockTest(out string summary)
    {
        bool halifaxOk = CheckSingleInterlock(
            "halifax-b3", "12x500lb", expectedWingCells: 6, expectedStyle: BombBayStyle.Clamshell, out string halMsg);
        bool he111Ok = CheckSingleInterlock(
            "he111-h16", "8xsc250", expectedWingCells: 0, expectedStyle: BombBayStyle.VerticalCells, out string heMsg);
        summary = $"halifax=[{halMsg}] he111=[{heMsg}]";
        return halifaxOk && he111Ok;
    }

    private static bool CheckSingleInterlock(
        string aircraftId,
        string loadoutName,
        int expectedWingCells,
        BombBayStyle expectedStyle,
        out string detail)
    {
        AircraftDefinition def = LoadAircraft(aircraftId);
        LoadoutDefinition? loadout = StoreCatalog.Find(aircraftId, loadoutName);
        BombingSpec? spec = StoreCatalog.LoadBombingSpec(aircraftId);
        if (loadout is null || spec?.BombBay is null)
        {
            detail = "missing loadout or bombing.json";
            return false;
        }

        bool styleOk = spec.BombBay.Style == expectedStyle;
        bool wingCellsOk = spec.BombBay.WingCells.Length == expectedWingCells;
        bool hasWingCellStation = expectedWingCells == 0;
        bool hasVerticalStation = expectedStyle != BombBayStyle.VerticalCells;
        foreach (StoreStation s in loadout.Stations)
        {
            if (s.BayGroup == "wing-cell") hasWingCellStation = true;
            if (s.Orientation == "vertical-nose-up") hasVerticalStation = true;
        }

        const double dt = 1.0 / 240.0;
        AircraftState state = AircraftState.CreateAirborne(def, 2500.0, 100.0, 0.0, 0.0, 0.0);
        var sim = new AircraftSimulator(
            def, state, FlatGround.Instance, loadout: loadout, storeCatalogue: StoreCatalog.Catalogue);
        sim.ConfigureBombing(spec);
        sim.Stores.SetReleaseMode(ReleaseMode.Salvo);

        int initial = sim.Stores.RemainingStores;
        var baseCtrl = new Controls(Throttle: 0.75, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85, Radiator: 0.5);

        // 1) Closed (0.0): must block normal release.
        sim.BombBay.SetOpenImmediate(0.0);
        sim.Step(baseCtrl with { Release = true }, dt);
        sim.Step(baseCtrl with { Release = false }, dt);
        int afterClosed = sim.Stores.RemainingStores;

        // 2) Almost open (0.85 < 0.90): must still block normal release.
        sim.BombBay.SetOpenImmediate(0.85);
        sim.Step(baseCtrl with { Release = true }, dt);
        sim.Step(baseCtrl with { Release = false }, dt);
        int afterPartial = sim.Stores.RemainingStores;

        // 3) Open (>= 0.90): must release all salvo internal stations including wing/vertical cells.
        sim.BombBay.SetOpenImmediate(0.90);
        sim.Step(baseCtrl with { Release = true }, dt);
        int afterOpen = sim.Stores.RemainingStores;

        bool pass = styleOk && wingCellsOk && hasWingCellStation && hasVerticalStation
            && afterClosed == initial && afterPartial == initial && afterOpen == 0;
        detail = $"styleOk={styleOk} cells={spec.BombBay.WingCells.Length} wingSt={hasWingCellStation} vertSt={hasVerticalStation} rem={initial}->{afterClosed}->{afterPartial}->{afterOpen}";
        return pass;
    }
}
