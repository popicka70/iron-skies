using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.FlightModel.Tests;

/// <summary>Contact surface a landing scenario runs on.</summary>
public enum LandingSurfaceKind
{
    /// <summary>Ideal sea-level plane.</summary>
    Flat,

    /// <summary>Whole-metre 25 m bilinear DEM under the production <see cref="GradedAirfieldGround"/>
    /// runway deck, queried through the flat <see cref="IGroundSurface"/> path (as AirfieldSurface).</summary>
    AirfieldDem,

    /// <summary>The same DEM + runway sampled by the game's 1 m <see cref="GlobeContactSurface"/>
    /// ECEF patches and integrated in a per-tick re-anchored tangent frame (as GlobeFlight).</summary>
    GlobeAirfieldDem,

    /// <summary>Pre-fix surface: the quantised DEM plus a constant +1 m strip lift (kinks).</summary>
    LegacyLiftedDem,
}

/// <summary>How the aircraft arrives on the runway.</summary>
public enum LandingStyle
{
    /// <summary>Full-stall three-point (taildraggers) / main-wheels-first flare (tricycles).</summary>
    ThreePoint,

    /// <summary>Taildragger wheel landing: near-level attitude, faster, tail held up.</summary>
    Wheel,
}

/// <summary>Measured outcome of one landing and rollout.</summary>
public readonly record struct LandingOutcome(
    bool Touched,
    double TouchdownSpeedMs,
    double TouchdownSinkMs,
    double HealthFraction,
    bool Crashed,
    CrashCause Cause,
    bool AnyGearCollapsed,
    bool PropellerStruck,
    bool WingtipStruck,
    double FinalFire,
    double MaxReboundM,
    int Bounces,
    double RolloutPitchRateRmsDegS,
    double RolloutVerticalAccelRmsMs2,
    double RolloutPeakVerticalAccelMs2,
    double RolloutYawRateRmsDegS,
    double MaxHeadingExcursionDeg,
    double FinalSpeedMs,
    int AirframeContactSteps)
{
    public override string ToString() =>
        $"td={Touched} v={TouchdownSpeedMs:F1} sink={TouchdownSinkMs:F2} hp={HealthFraction:F3} crash={Crashed}({Cause}) " +
        $"collapse={AnyGearCollapsed} prop={PropellerStruck} tip={WingtipStruck} fire={FinalFire:F2} " +
        $"rebound={MaxReboundM:F3} bounces={Bounces} qRms={RolloutPitchRateRmsDegS:F2}deg/s " +
        $"azRms={RolloutVerticalAccelRmsMs2:F2} azPk={RolloutPeakVerticalAccelMs2:F2} rRms={RolloutYawRateRmsDegS:F2} " +
        $"hdg={MaxHeadingExcursionDeg:F1}deg vEnd={FinalSpeedMs:F1} airframeSteps={AirframeContactSteps}";
}

/// <summary>
/// Engine-free reproduction of an in-game landing (spec 0027 landing physics). The surfaces
/// mirror the production path: <c>AirfieldSurface</c> = DEM + <see cref="AirfieldCatalog.SurfaceLiftAt"/>,
/// <c>GlobeFlight</c> = the same source sampled by <see cref="GlobeContactSurface"/> and
/// integrated in an ECEF state re-anchored to a tangent frame every tick.
/// </summary>
public static class LandingScenarioHarness
{
    public const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;

    private static readonly GlobeDatum Datum = new(File.ReadAllBytes(
        Path.Combine(AppContext.BaseDirectory, "geodesy", "egm2008-europe.gz")));

    private static readonly AirfieldPlacementSpec Runway = AirfieldCatalog.DefaultNormandyPlacement;

    /// <summary>Threshold touchdown point: 250 m past the southern runway end, on the centreline.</summary>
    public static (double East, double North) TouchdownPoint =>
        (Runway.CenterEast, Runway.CenterNorth - Runway.LengthMeters * 0.5 + 250.0);

    public static double FlappedStallSpeedMs(AircraftDefinition d)
    {
        double clMax = 0.0;
        for (double a = 0.0; a <= 25.0; a += 0.25)
        {
            clMax = DeterministicMath.Max(clMax,
                AeroModel.LiftCoefficient(d, a * DeterministicMath.DegToRad, 0.0, 1.0));
        }
        return DeterministicMath.Sqrt(
            2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMax));
    }

    public static bool IsTricycle(AircraftDefinition d)
    {
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            if (!d.GearLegs[i].IsMainLeg && d.GearLegs[i].ContactBody.X > 0.5)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Static three-point pitch on flat ground (taildraggers), radians.</summary>
    public static double StaticPitchRad(AircraftDefinition d)
    {
        var settled = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 3 * 240; i++)
        {
            settled.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
        }
        return DeterministicMath.Asin(DeterministicMath.Clamp(
            settled.State.Orientation.Rotate(Vec3.UnitX).Z, -0.5, 0.5));
    }

    public static LandingOutcome Run(
        AircraftDefinition d,
        LandingSurfaceKind surfaceKind,
        LandingStyle style,
        double sinkRateMs,
        double speedFactor = 1.0,
        double rolloutSeconds = 20.0,
        double crabDeg = 0.0,
        double bankDeg = 0.0,
        Action<double, AircraftSimulator, Controls>? observer = null)
    {
        bool tricycle = IsTricycle(d);
        if (tricycle)
        {
            style = LandingStyle.ThreePoint;
        }

        double vStall = FlappedStallSpeedMs(d);
        double staticPitch = tricycle ? 0.0 : StaticPitchRad(d);
        double pitchRad = style == LandingStyle.Wheel
            ? 1.0 * DeterministicMath.DegToRad
            : tricycle
                ? 4.0 * DeterministicMath.DegToRad
                : DeterministicMath.Max(staticPitch * 0.95, 2.0 * DeterministicMath.DegToRad);
        // A three-point / flared touchdown happens where lift at the touchdown attitude
        // balances weight (the wing is near its landing alpha, not flying); a wheel landing
        // is flown on at ~1.15 Vs. speedFactor scales the result (1.0 = nominal).
        // Ground effect at wheel height raises C_L; the aircraft is settling (lift ~92 % of weight).
        double cgHeight = 0.0;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            cgHeight = DeterministicMath.Max(cgHeight, d.GearLegs[i].ContactBody.Z);
        }
        double hOverB = d.WingSpanM > 0.0 ? cgHeight / d.WingSpanM : double.PositiveInfinity;
        double clTd = AeroModel.LiftCoefficient(d, pitchRad, 0.0, 1.0, hOverB);
        double vBalance = clTd > 0.1
            ? DeterministicMath.Sqrt(0.92 * 2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clTd))
            : 1.25 * vStall;
        double nominal = style == LandingStyle.Wheel
            ? 1.15 * vStall
            : DeterministicMath.Clamp(vBalance, 0.95 * vStall, 1.25 * vStall);
        double speed = DeterministicMath.Max(nominal * speedFactor, 15.0);
        double vy = DeterministicMath.Sqrt(DeterministicMath.Max(1.0, speed * speed - sinkRateMs * sinkRateMs));

        (double tdEast, double tdNorth) = surfaceKind == LandingSurfaceKind.Flat ? (0.0, 0.0) : TouchdownPoint;
        IGroundSurface source = surfaceKind == LandingSurfaceKind.Flat
            ? FlatGround.Instance
            : surfaceKind == LandingSurfaceKind.LegacyLiftedDem
                ? new LegacyLiftedAirfieldSurface(new QuantizedDem())
                : new GradedAirfieldGround(new QuantizedDem(), new[] { AirfieldCatalog.DefaultNormandyPlacement });
        double groundZ = source.HeightAt(tdEast, tdNorth);

        double crab = crabDeg * DeterministicMath.DegToRad;
        Quat orient = Quat.FromHeading(crab)
            * Quat.FromAxisAngle(Vec3.UnitY, pitchRad)
            * Quat.FromAxisAngle(Vec3.UnitX, bankDeg * DeterministicMath.DegToRad);
        double lowest = double.MaxValue;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            lowest = DeterministicMath.Min(lowest, orient.Rotate(d.GearLegs[i].ContactBody).Z);
        }

        // Start 0.12 m above the surface so the sink is established by the first contact.
        var state = new AircraftState
        {
            Position = new Vec3(tdEast, tdNorth, groundZ - lowest + 0.12),
            VelocityEnu = new Vec3(0.0, vy, -sinkRateMs),
            Orientation = orient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        double cmAtTd = AeroModel.PitchMomentCoefficient(d, pitchRad, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0);
        double trimElev = DeterministicMath.Clamp(-cmAtTd / d.CmElevatorPerRad, -0.3, 0.65);

        IFlightLoop loop = surfaceKind == LandingSurfaceKind.GlobeAirfieldDem
            ? new GlobeLoop(d, state, source)
            : new FlatLoop(d, state, source);
        AircraftSimulator sim = loop.Sim;
        sim.SetGearAndFlaps(1.0, 1.0);

        bool touched = false;
        bool airborneAfterTouch = false;
        int bounces = 0;
        int touchStep = -1;
        double tdSpeed = 0.0;
        double tdSink = 0.0;
        double maxRebound = 0.0;
        double qSq = 0.0, azSq = 0.0, rSq = 0.0, azPeak = 0.0;
        int rolloutSamples = 0;
        double maxHeading = 0.0;
        int airframeSteps = 0;
        double prevVz = sim.State.VelocityEnu.Z;
        int totalSteps = (int)((rolloutSeconds + 1.0) * 240.0);

        for (int i = 0; i < totalSteps; i++)
        {
            AircraftState s = sim.State;
            Vec3 fwd = s.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = s.Orientation.Rotate(Vec3.UnitY);
            double heading = DeterministicMath.Atan2(fwd.X, fwd.Y);
            double bank = DeterministicMath.Asin(DeterministicMath.Clamp(right.Z, -1.0, 1.0));
            double p = s.AngularVelocityBody.X;
            double r = s.AngularVelocityBody.Z;
            double aileron = DeterministicMath.Clamp(bank * 2.5 - p * 0.5, -0.5, 0.5);
            // Rudder brings the nose back to the runway heading (de-crab at touchdown).
            double rudder = DeterministicMath.Clamp(-(heading) * 3.0 - r * 1.5, -0.8, 0.8);

            double elevator;
            double t = touchStep < 0 ? 0.0 : (i - touchStep) * Dt;
            double pitchNow = DeterministicMath.Asin(DeterministicMath.Clamp(fwd.Z, -1.0, 1.0));
            double q = s.AngularVelocityBody.Y;
            if (tricycle || style == LandingStyle.Wheel)
            {
                // Attitude-hold pilot: keep the touchdown attitude, then lower the nosewheel
                // (tricycle) or let the tail down as the speed decays (wheel landing).
                double target = pitchRad;
                if (touchStep >= 0)
                {
                    target = tricycle
                        ? pitchRad * DeterministicMath.Max(0.0, 1.0 - DeterministicMath.Max(0.0, t - 1.0) / 3.0)
                        : t < 3.0 ? pitchRad : pitchRad + (staticPitch - pitchRad) * DeterministicMath.Min(1.0, (t - 3.0) / 4.0);
                }
                elevator = DeterministicMath.Clamp(trimElev + 4.0 * (target - pitchNow) - 1.0 * q, -1.0, 1.0);
                if (!tricycle && touchStep >= 0 && t >= 7.0)
                {
                    elevator = 1.0;
                }
            }
            else
            {
                // Three-point: stick comes back as the wing stops flying (speed decays), keeping
                // the tailwheel down without lifting the mains off again.
                double decay = touchStep < 0 ? 0.0
                    : DeterministicMath.Clamp((tdSpeed - s.VelocityEnu.Length) / (0.2 * tdSpeed), 0.0, 1.0);
                elevator = trimElev + (1.0 - trimElev) * decay;
            }

            // Tricycles brake once the nosewheel is down; taildraggers roll out unbraked.
            double brake = tricycle && touchStep >= 0 && t > 4.0 ? 0.6 : 0.0;
            var controls = new Controls(
                Elevator: elevator, Aileron: aileron, Rudder: rudder,
                Throttle: 0.0, Flaps: 1.0, GearDown: 1.0, Brake: brake);
            loop.Step(controls, Dt);
            observer?.Invoke(touchStep < 0 ? -1.0 : (i - touchStep) * Dt, sim, controls);
            s = sim.State;
            double vz = s.VelocityEnu.Z;
            double az = (vz - prevVz) / Dt;
            prevVz = vz;

            bool onGround = sim.Telemetry.OnGround;
            if (onGround && !touched)
            {
                touched = true;
                touchStep = i;
                tdSpeed = s.VelocityEnu.Length;
                tdSink = sim.LastTouchdownSinkRateMs;
            }
            if (touched && !onGround)
            {
                if (!airborneAfterTouch)
                {
                    bounces++;
                }
                airborneAfterTouch = true;
                maxRebound = DeterministicMath.Max(maxRebound, loop.MinWheelClearance());
            }
            else if (onGround)
            {
                airborneAfterTouch = false;
            }

            if (touched)
            {
                maxHeading = DeterministicMath.Max(maxHeading,
                    DeterministicMath.Abs(heading) * RadToDeg);
                if (sim.WingtipStruck || loop.AirframeTouching())
                {
                    airframeSteps++;
                }
            }

            // Rollout window: from 1.5 s after touchdown while still above 8 m/s.
            if (touched && (i - touchStep) * Dt > 1.5 && s.VelocityEnu.Length > 8.0 && !sim.Crashed)
            {
                double qDeg = s.AngularVelocityBody.Y * RadToDeg;
                double yaw = r * RadToDeg;
                qSq += qDeg * qDeg;
                rSq += yaw * yaw;
                azSq += az * az;
                azPeak = DeterministicMath.Max(azPeak, DeterministicMath.Abs(az));
                rolloutSamples++;
            }
        }

        double n = DeterministicMath.Max(1, rolloutSamples);
        return new LandingOutcome(
            touched, tdSpeed, tdSink,
            sim.Health / d.StructuralHealth, sim.Crashed, sim.CrashCause, sim.AnyGearCollapsed,
            sim.PropellerStruck, sim.WingtipStruck, sim.Damage.Fire,
            maxRebound, bounces,
            DeterministicMath.Sqrt(qSq / n), DeterministicMath.Sqrt(azSq / n), azPeak,
            DeterministicMath.Sqrt(rSq / n), maxHeading, sim.State.VelocityEnu.Length, airframeSteps);
    }

    private interface IFlightLoop
    {
        AircraftSimulator Sim { get; }
        void Step(Controls controls, double dt);
        double MinWheelClearance();
        bool AirframeTouching();
    }

    private sealed class FlatLoop : IFlightLoop
    {
        private readonly AircraftDefinition _d;
        private readonly IGroundSurface _ground;
        private readonly AirframeContactModel _contacts;

        public FlatLoop(AircraftDefinition d, AircraftState state, IGroundSurface ground)
        {
            _d = d;
            _ground = ground;
            _contacts = AirframeContactModel.FromDefinition(d);
            Sim = new AircraftSimulator(d, state, ground);
        }

        public AircraftSimulator Sim { get; }

        public void Step(Controls controls, double dt) => Sim.Step(controls, dt);

        public double MinWheelClearance()
        {
            double min = double.MaxValue;
            foreach (GearLeg leg in _d.GearLegs)
            {
                Vec3 w = Sim.State.Position + Sim.State.Orientation.Rotate(leg.ContactBody);
                min = DeterministicMath.Min(min, w.Z - _ground.HeightAt(w.X, w.Y));
            }
            return min;
        }

        public bool AirframeTouching()
        {
            foreach (AirframeContactPoint pt in _contacts.Points)
            {
                if (pt.Kind == AirframeContactKind.Propeller)
                {
                    continue;
                }
                Vec3 w = Sim.State.Position + Sim.State.Orientation.Rotate(pt.PositionBody);
                if (w.Z < _ground.HeightAt(w.X, w.Y))
                {
                    return true;
                }
            }
            return false;
        }
    }

    /// <summary>GlobeFlight-equivalent loop: ECEF state, per-tick tangent re-anchor, 1 m patches.</summary>
    private sealed class GlobeLoop : IFlightLoop
    {
        private readonly AircraftDefinition _d;
        private readonly GlobeSurface _surface;
        private readonly AirframeContactModel _contacts;
        private Vec3 _pos, _vel, _fwd, _right, _down;

        public GlobeLoop(AircraftDefinition d, AircraftState state, IGroundSurface source)
        {
            _d = d;
            _contacts = AirframeContactModel.FromDefinition(d);
            double e0 = AirfieldCatalog.DefaultEuropeOriginEasting;
            double n0 = AirfieldCatalog.DefaultEuropeOriginNorthing;
            _surface = new GlobeSurface(new GlobeContactSurface(e0, n0, source, Datum));
            Geodetic p = Datum.ToEllipsoidal(Unproject(e0 + state.Position.X, n0 + state.Position.Y, state.Position.Z));
            Frame grid = Tangent(p, Project(p).Convergence);
            _pos = grid.Origin;
            _vel = grid.ToEcefVector(state.VelocityEnu);
            _fwd = grid.ToEcefVector(state.Orientation.Rotate(Vec3.UnitX));
            _right = grid.ToEcefVector(state.Orientation.Rotate(Vec3.UnitY));
            _down = grid.ToEcefVector(state.Orientation.Rotate(Vec3.UnitZ));
            _surface.Frame = grid with { Origin = _pos };
            Sim = new AircraftSimulator(d, Local(_surface.Frame), _surface);
        }

        public AircraftSimulator Sim { get; }

        private AircraftState Local(Frame f) => new()
        {
            Position = Vec3.Zero,
            VelocityEnu = f.ToLocalVector(_vel),
            Orientation = Attitude(f),
            AngularVelocityBody = Vec3.Zero,
            MassKg = _d.MassKg,
            FuelKg = _d.FuelMassKg,
        };

        public void Step(Controls controls, double dt)
        {
            Geodetic geo = FromEcef(_pos);
            Frame f = Tangent(geo, Project(geo).Convergence) with { Origin = _pos };
            _surface.Frame = f;
            Sim.ReframePose(Vec3.Zero, f.ToLocalVector(_vel), Attitude(f));
            Sim.Step(controls, dt, new LocalFlightEnvironment(
                DeterministicMath.Max(0.0, geo.Height - 47.0), new Vec3(0.0, 0.0, -Isa.Gravity), Vec3.Zero, Isa.Gravity));
            _pos = f.ToEcef(Sim.State.Position);
            _vel = f.ToEcefVector(Sim.State.VelocityEnu);
            _fwd = f.ToEcefVector(Sim.State.Orientation.Rotate(Vec3.UnitX));
            _right = f.ToEcefVector(Sim.State.Orientation.Rotate(Vec3.UnitY));
            _down = f.ToEcefVector(Sim.State.Orientation.Rotate(Vec3.UnitZ));
        }

        private Quat Attitude(Frame f)
        {
            Vec3 x = f.ToLocalVector(_fwd), y = f.ToLocalVector(_right), z = f.ToLocalVector(_down);
            double trace = x.X + y.Y + z.Z;
            if (trace > 0)
            {
                double s = 2.0 * System.Math.Sqrt(1.0 + trace);
                return new Quat((y.Z - z.Y) / s, (z.X - x.Z) / s, (x.Y - y.X) / s, s / 4.0).Normalized();
            }
            if (x.X >= y.Y && x.X >= z.Z)
            {
                double s = 2.0 * System.Math.Sqrt(1.0 + x.X - y.Y - z.Z);
                return new Quat(s / 4.0, (x.Y + y.X) / s, (x.Z + z.X) / s, (y.Z - z.Y) / s).Normalized();
            }
            if (y.Y >= z.Z)
            {
                double s = 2.0 * System.Math.Sqrt(1.0 + y.Y - x.X - z.Z);
                return new Quat((x.Y + y.X) / s, s / 4.0, (y.Z + z.Y) / s, (z.X - x.Z) / s).Normalized();
            }
            double s4 = 2.0 * System.Math.Sqrt(1.0 + z.Z - x.X - y.Y);
            return new Quat((x.Z + z.X) / s4, (y.Z + z.Y) / s4, s4 / 4.0, (x.Y - y.X) / s4).Normalized();
        }

        public double MinWheelClearance()
        {
            double min = double.MaxValue;
            foreach (GearLeg leg in _d.GearLegs)
            {
                Vec3 w = Sim.State.Position + Sim.State.Orientation.Rotate(leg.ContactBody);
                min = DeterministicMath.Min(min, -_surface.ContactAt(w).DepthAt(w));
            }
            return min;
        }

        public bool AirframeTouching()
        {
            foreach (AirframeContactPoint pt in _contacts.Points)
            {
                if (pt.Kind == AirframeContactKind.Propeller)
                {
                    continue;
                }
                Vec3 w = Sim.State.Position + Sim.State.Orientation.Rotate(pt.PositionBody);
                if (_surface.ContactAt(w).DepthAt(w) > 0.0)
                {
                    return true;
                }
            }
            return false;
        }
    }

    private sealed class GlobeSurface(GlobeContactSurface contact) : ICurvedGroundSurface
    {
        public Frame Frame { get; set; }

        public GroundContact ContactAt(Vec3 point)
        {
            GroundContact c = contact.AtEcef(Frame.ToEcef(point));
            return new GroundContact(Frame.ToLocal(c.Point), Frame.ToLocalVector(c.Normal));
        }

        public double HeightAt(double east, double north) => ContactAt(new Vec3(east, north, 0.0)).Point.Z;
    }
}

/// <summary>
/// Raw-terrain stand-in for the theatre heightmap: a deterministic 25 m bilinear DEM of
/// whole-metre samples (like the <c>int16</c> <c>heightmap.r16</c>) on a 0.6 % regional grade
/// with long-wave undulation. Quantisation reproduces the 0 %/4 % slope kinks of the real
/// Normandy reference strip.
/// </summary>
public sealed class QuantizedDem : IGroundSurface
{
    private const double Spacing = 25.0;

    public double HeightAt(double east, double north)
    {
        double fx = east / Spacing, fy = north / Spacing;
        double x0 = DeterministicMath.Floor(fx), y0 = DeterministicMath.Floor(fy);
        double tx = fx - x0, ty = fy - y0;
        int ix = (int)x0, iy = (int)y0;
        double h00 = Node(ix, iy), h10 = Node(ix + 1, iy), h01 = Node(ix, iy + 1), h11 = Node(ix + 1, iy + 1);
        double bottom = h00 + (h10 - h00) * tx;
        double top = h01 + (h11 - h01) * tx;
        return bottom + (top - bottom) * ty;
    }

    private static double Node(int x, int y)
    {
        double e = x * Spacing, n = y * Spacing;
        ulong h = unchecked((ulong)(x * 73856093) ^ (ulong)(y * 19349663) ^ 0x9E3779B97F4A7C15UL);
        h ^= h >> 33; h = unchecked(h * 0xff51afd7ed558ccdUL); h ^= h >> 33;
        double noise = ((h & 0xFFFF) / 65535.0 - 0.5) * 0.7;
        double smooth = 60.0 + 0.006 * n + 0.004 * e + 0.8 * DeterministicMath.Sin(n / 180.0) + noise;
        return DeterministicMath.Floor(smooth + 0.5);
    }
}

/// <summary>Legacy (pre-grading) airfield surface: DEM + constant strip lift, kinks included.</summary>
public sealed class LegacyLiftedAirfieldSurface(IGroundSurface terrain) : IGroundSurface
{
    private static readonly AirfieldPlacementSpec[] Airfields = { AirfieldCatalog.DefaultNormandyPlacement };

    public double HeightAt(double east, double north) =>
        terrain.HeightAt(east, north) + AirfieldCatalog.SurfaceLiftAt(Airfields, east, north);
}
