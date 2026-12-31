using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Engine-free ground-contact scenarios reproducing the ADR-0017 probe on
/// <see cref="FlatGround"/> (spec 0027 phase 1, step 2).
/// </summary>
public static class GroundContactScenarios
{
    public const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / DeterministicMath.Pi;

    public static readonly string[] BaselineAircraftIds =
    {
        "spitfire-mk9",
        "p51d-25",
        "bf109-g6",
        "fw190-a8",
        "b17g",
        "lancaster-b1",
        "me262-a1a",
        "p38j",
    };

    public static readonly double[] TouchdownSinkRatesMs = { 3.0, 4.5, 6.0, 9.0, 12.0 };
    public static readonly double[] GroundRollSpeedsMs = { 5.0, 15.0, 30.0 };

    public static readonly (double DiveAngleDeg, double SpeedMs)[] TerrainImpactCases =
    {
        (30.0, 120.0),
        (60.0, 150.0),
    };

    public readonly record struct TouchdownResult(
        double TouchdownSpeedMs,
        double PeakTotalGearLoadW,
        double PeakStrokePercent,
        double HealthAfter,
        bool Crashed,
        bool AnyGearCollapsed = false,
        CrashCause CrashCause = CrashCause.None);

    public readonly record struct TerrainImpactResult(
        double FinalSpeedMs,
        double PeakTotalGearLoadW,
        double FinalHealth,
        bool Crashed,
        bool OnGroundEver,
        CrashCause CrashCause = CrashCause.None);

    public readonly record struct BellyLandingResult(
        double SlideDistanceMeters,
        double FinalSpeedMs,
        double FinalHealth,
        bool Crashed,
        bool OnGroundEver,
        bool PropellerStruck = false,
        CrashCause CrashCause = CrashCause.None);

    public readonly record struct GroundRollResult(
        double HeadingChangeDeg,
        double FinalSpeedMs,
        double MaxBankDeg,
        bool Crashed,
        bool WingtipStruck = false,
        bool AnyGearCollapsed = false);

    public readonly record struct FastBounceResult(
        bool TouchedDown,
        double MaxReboundHeightMeters,
        double HealthAfter,
        bool Crashed,
        bool AnyGearCollapsed);

    public readonly record struct WingtipScrapeResult(
        bool WingtipStruck,
        double HeadingChangeDeg,
        double MaxYawRateDegS,
        double HealthAfter,
        bool Crashed);

    public static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    /// <summary>
    /// Touches down at 1.03 x flapped stall speed with the given sink rate, using the
    /// same flare attitude as <see cref="LandingAndGroundTests"/>, and measures the
    /// first impact peak total gear load (x weight) and peak stroke (% of travel).
    /// </summary>
    public static TouchdownResult RunTouchdownSink(AircraftDefinition d, double sinkRateMs)
    {
        double clMaxFlaps = MaxCl(d, flaps: 1.0);
        double vStallFlaps = DeterministicMath.Sqrt(
            2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMaxFlaps));
        double vTouchdown = DeterministicMath.Max(vStallFlaps * 1.03, 22.0);
        double vy = DeterministicMath.Sqrt(
            DeterministicMath.Max(1.0, vTouchdown * vTouchdown - sinkRateMs * sinkRateMs));

        var settled = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 3 * 240; i++)
        {
            settled.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
        }

        double staticPitchRad = DeterministicMath.Asin(DeterministicMath.Clamp(
            settled.State.Orientation.Rotate(Vec3.UnitX).Z, -0.5, 0.5));

        bool isTricycle = false;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            if (!d.GearLegs[i].IsMainLeg && d.GearLegs[i].ContactBody.X > 0.5)
            {
                isTricycle = true;
                break;
            }
        }

        // Main wheels first: a P-38 parks at 5.8 deg, so 2 deg would put it on the nose wheel.
        double tdPitchRad = isTricycle
            ? DeterministicMath.Max(staticPitchRad + 1.0 * DeterministicMath.DegToRad, 2.0 * DeterministicMath.DegToRad)
            : DeterministicMath.Max(staticPitchRad * 0.90, 2.0 * DeterministicMath.DegToRad);

        Quat tdOrient = Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, tdPitchRad);
        double lowestRelativeZ = double.MaxValue;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            double rz = tdOrient.Rotate(d.GearLegs[i].ContactBody).Z;
            if (rz < lowestRelativeZ)
            {
                lowestRelativeZ = rz;
            }
        }

        double startZ = -lowestRelativeZ + 0.001;
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, startZ),
            VelocityEnu = new Vec3(0.0, vy, -sinkRateMs),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(1.0, 1.0);

        double weightN = d.MassKg * Isa.Gravity;
        double cmAtTd = AeroModel.PitchMomentCoefficient(d, tdPitchRad, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0);
        double elevator = isTricycle
            ? 0.0
            : DeterministicMath.Clamp(-cmAtTd / d.CmElevatorPerRad, 0.0, 0.65);

        bool inFirstImpact = false;
        bool hadDownwardCompression = false;
        int contactSteps = 0;
        double peakLoadW = 0.0;
        double peakStrokePct = 0.0;

        for (int i = 0; i < 3 * 240; i++)
        {
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
            double headingRad = DeterministicMath.Atan2(fwd.X, fwd.Y);
            double bankRad = DeterministicMath.Asin(DeterministicMath.Clamp(right.Z, -1.0, 1.0));
            double p = sim.State.AngularVelocityBody.X;
            double r = sim.State.AngularVelocityBody.Z;
            double aileron = DeterministicMath.Clamp(bankRad * 2.5 - p * 0.5, -0.35, 0.35);
            double rudder = DeterministicMath.Clamp(-headingRad * 3.0 - r * 1.5, -0.6, 0.6);

            sim.Step(new Controls(
                Elevator: elevator,
                Aileron: aileron,
                Rudder: rudder,
                Throttle: 0.0,
                Flaps: 1.0,
                GearDown: 1.0), Dt);

            if (sim.Telemetry.OnGround)
            {
                inFirstImpact = true;
                contactSteps++;

                double totalLoadN = 0.0;
                for (int leg = 0; leg < sim.GearLegCount; leg++)
                {
                    totalLoadN += sim.LastGearNormalLoadAt(leg);
                    double strokePct = sim.LastGearCompressionAt(leg)
                        / d.GearLegs[leg].MaxCompressionMeters * 100.0;
                    if (strokePct > peakStrokePct)
                    {
                        peakStrokePct = strokePct;
                    }
                }

                double loadW = totalLoadN / weightN;
                if (loadW > peakLoadW)
                {
                    peakLoadW = loadW;
                }

                if (sim.State.VelocityEnu.Z < 0.0)
                {
                    hadDownwardCompression = true;
                }
                else if (hadDownwardCompression && contactSteps > 24 && sim.State.VelocityEnu.Z > 0.05)
                {
                    // First compression cycle ended without liftoff; stop before secondary tail slap or bounce.
                    break;
                }
            }
            else if (inFirstImpact)
            {
                // Left the ground after first impact; do not measure subsequent bounces.
                break;
            }
        }

        return new TouchdownResult(
            vTouchdown,
            peakLoadW,
            peakStrokePct,
            sim.Health,
            sim.Crashed,
            sim.AnyGearCollapsed,
            sim.CrashCause);
    }

    /// <summary>
    /// Flies the aircraft into flat ground at <paramref name="diveAngleDeg"/> and
    /// <paramref name="speedMs"/> with gear up or down, then steps for 3 s after impact.
    /// </summary>
    public static TerrainImpactResult RunTerrainImpact(
        AircraftDefinition d, double diveAngleDeg, double speedMs, bool gearDown)
    {
        double pitchRad = -diveAngleDeg * DeterministicMath.DegToRad;
        Quat orient = Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, pitchRad);

        // Start 75 m above terrain so both 30 deg (120 m/s) and 60 deg (150 m/s) dives
        // hit flat ground well within 3 s, matching ADR-0017's "Result 3 s later" probe.
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 75.0),
            VelocityEnu = orient.Rotate(new Vec3(speedMs, 0.0, 0.0)),
            Orientation = orient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        double gearCmd = gearDown ? 1.0 : 0.0;
        sim.SetGearAndFlaps(gearCmd, 0.0);

        double weightN = d.MassKg * Isa.Gravity;
        double peakLoadW = 0.0;
        bool onGroundEver = false;

        for (int i = 0; i < 3 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: gearCmd), Dt);

            if (sim.Telemetry.OnGround)
            {
                onGroundEver = true;
            }

            double totalLoadN = 0.0;
            for (int leg = 0; leg < sim.GearLegCount; leg++)
            {
                totalLoadN += sim.LastGearNormalLoadAt(leg);
            }

            double loadW = totalLoadN / weightN;
            if (loadW > peakLoadW)
            {
                peakLoadW = loadW;
            }
        }

        return new TerrainImpactResult(
            sim.State.VelocityEnu.Length,
            peakLoadW,
            sim.Health,
            sim.Crashed,
            onGroundEver,
            sim.CrashCause);
    }

    /// <summary>
    /// Gear-up belly landing at 45 m/s on flat ground, idle power, stepped for 60 s.
    /// </summary>
    public static BellyLandingResult RunBellyLanding(
        AircraftDefinition d, double initialSpeedMs = 45.0, double durationSeconds = 60.0)
    {
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 1.0),
            VelocityEnu = new Vec3(0.0, initialSpeedMs, 0.0),
            Orientation = Quat.FromHeading(0.0),
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(0.0, 1.0);

        bool onGroundEver = false;
        int steps = (int)System.Math.Round(durationSeconds * 240.0);
        for (int i = 0; i < steps; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 0.0), Dt);
            if (sim.Telemetry.OnGround)
            {
                onGroundEver = true;
            }
        }

        double dist = DeterministicMath.Sqrt(
            sim.State.Position.X * sim.State.Position.X
            + sim.State.Position.Y * sim.State.Position.Y);
        return new BellyLandingResult(
            dist,
            sim.State.VelocityEnu.Length,
            sim.Health,
            sim.Crashed,
            onGroundEver,
            sim.PropellerStruck,
            sim.CrashCause);
    }

    /// <summary>
    /// Ground roll at idle with no brakes and full right rudder for 3 s.
    /// </summary>
    public static GroundRollResult RunFullRudderGroundRoll(
        AircraftDefinition d, double initialSpeedMs, double durationSeconds = 3.0)
    {
        // Settle onto the gear at rest, then impart the initial roll speed along heading 0 (+Y).
        var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 2 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 1.0), Dt);
        }

        sim.ReframePose(
            new Vec3(0.0, 0.0, sim.State.Position.Z),
            new Vec3(0.0, initialSpeedMs, 0.0),
            sim.State.Orientation);
        sim.State.AngularVelocityBody = Vec3.Zero;

        Vec3 fwd0 = sim.State.Orientation.Rotate(Vec3.UnitX);
        double heading0 = DeterministicMath.Atan2(fwd0.X, fwd0.Y);
        double prevHeading = heading0;
        double cumulativeHeadingRad = 0.0;
        double maxBankDeg = 0.0;

        int steps = (int)System.Math.Round(durationSeconds * 240.0);
        for (int i = 0; i < steps; i++)
        {
            sim.Step(new Controls(Rudder: 1.0, Throttle: 0.0, GearDown: 1.0), Dt);
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
            double heading = DeterministicMath.Atan2(fwd.X, fwd.Y);
            double delta = heading - prevHeading;
            if (delta > DeterministicMath.Pi) delta -= DeterministicMath.TwoPi;
            if (delta < -DeterministicMath.Pi) delta += DeterministicMath.TwoPi;
            cumulativeHeadingRad += delta;
            prevHeading = heading;

            double bankDeg = DeterministicMath.Abs(
                DeterministicMath.Asin(DeterministicMath.Clamp(right.Z, -1.0, 1.0)) * RadToDeg);
            if (bankDeg > maxBankDeg)
            {
                maxBankDeg = bankDeg;
            }
        }

        return new GroundRollResult(
            DeterministicMath.Abs(cumulativeHeadingRad * RadToDeg),
            sim.State.VelocityEnu.Length,
            maxBankDeg,
            sim.Crashed,
            sim.WingtipStruck,
            sim.AnyGearCollapsed);
    }

    /// <summary>
    /// Touches down flat at excessive speed (e.g. 58 m/s on Spitfire IX, &gt; 1.35 x V_stall)
    /// with firm sink to verify authentic elastic + aerodynamic bounce without false destruction.
    /// </summary>
    public static FastBounceResult RunFastFlatTouchdown(
        AircraftDefinition d, double speedMs, double sinkRateMs = 2.4, double durationSeconds = 4.0)
    {
        double vy = DeterministicMath.Sqrt(
            DeterministicMath.Max(1.0, speedMs * speedMs - sinkRateMs * sinkRateMs));
        Quat tdOrient = Quat.FromHeading(0.0)
            * Quat.FromAxisAngle(Vec3.UnitY, 2.0 * DeterministicMath.DegToRad);
        double lowestRelativeZ = double.MaxValue;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            double rz = tdOrient.Rotate(d.GearLegs[i].ContactBody).Z;
            if (rz < lowestRelativeZ)
            {
                lowestRelativeZ = rz;
            }
        }

        double startZ = -lowestRelativeZ + 0.03;
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, startZ),
            VelocityEnu = new Vec3(0.0, vy, -sinkRateMs),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(1.0, 1.0);

        bool touched = false;
        double maxReboundM = 0.0;
        int steps = (int)System.Math.Round(durationSeconds * 240.0);
        for (int i = 0; i < steps; i++)
        {
            Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
            double bankRad = DeterministicMath.Asin(DeterministicMath.Clamp(right.Z, -1.0, 1.0));
            double aileron = DeterministicMath.Clamp(bankRad * 2.5 - sim.State.AngularVelocityBody.X * 0.5, -0.35, 0.35);
            sim.Step(new Controls(
                Elevator: 0.0,
                Aileron: aileron,
                Rudder: 0.0,
                Throttle: 0.0,
                Flaps: 1.0,
                GearDown: 1.0), Dt);

            if (sim.Telemetry.OnGround)
            {
                touched = true;
            }
            else if (touched)
            {
                double minWheelZ = double.MaxValue;
                for (int leg = 0; leg < d.GearLegs.Length; leg++)
                {
                    double wz = sim.State.Position.Z + sim.State.Orientation.Rotate(d.GearLegs[leg].ContactBody).Z;
                    if (wz < minWheelZ)
                    {
                        minWheelZ = wz;
                    }
                }
                if (minWheelZ > maxReboundM)
                {
                    maxReboundM = minWheelZ;
                }
            }
        }

        return new FastBounceResult(
            touched,
            maxReboundM,
            sim.Health,
            sim.Crashed,
            sim.AnyGearCollapsed);
    }

    /// <summary>
    /// Scrapes the right wingtip along flat terrain in a banked low pass to verify yawing
    /// drag moment, restoring roll kick, and progressive structural damage without fatal crash.
    /// </summary>
    public static WingtipScrapeResult RunWingtipScrape(
        AircraftDefinition d, double speedMs = 42.0, double bankDeg = 22.0, double durationSeconds = 1.0)
    {
        Quat orient = Quat.FromHeading(0.0)
            * Quat.FromAxisAngle(Vec3.UnitX, bankDeg * DeterministicMath.DegToRad);
        var model = AirframeContactModel.FromDefinition(d);
        Vec3 rightTip = Vec3.Zero;
        for (int i = 0; i < model.Points.Length; i++)
        {
            if (model.Points[i].Kind == AirframeContactKind.WingtipRight)
            {
                rightTip = model.Points[i].PositionBody;
                break;
            }
        }

        double tipRelativeZ = orient.Rotate(rightTip).Z;
        double startZ = -tipRelativeZ - 0.12;
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, startZ),
            VelocityEnu = new Vec3(0.0, speedMs, 0.0),
            Orientation = orient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(0.0, 0.0);

        double maxYawRateDegS = 0.0;
        int steps = (int)System.Math.Round(durationSeconds * 240.0);
        for (int i = 0; i < steps; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0), Dt);
            double yawRateDegS = sim.State.AngularVelocityBody.Z * RadToDeg;
            if (yawRateDegS > maxYawRateDegS)
            {
                maxYawRateDegS = yawRateDegS;
            }
        }

        Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = DeterministicMath.Atan2(fwd.X, fwd.Y) * RadToDeg;
        return new WingtipScrapeResult(
            sim.WingtipStruck,
            headingDeg,
            maxYawRateDegS,
            sim.Health,
            sim.Crashed);
    }

    private static double MaxCl(AircraftDefinition d, double flaps)
    {
        double max = 0.8;
        for (int deg = 0; deg <= 22; deg++)
        {
            double cl = AeroModel.LiftCoefficient(d, deg * DeterministicMath.DegToRad, 0.0, flaps);
            if (cl > max)
            {
                max = cl;
            }
        }

        return max;
    }
}
