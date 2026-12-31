using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Structural airframe contact point classification (ADR-0017 §1, spec 0027 phase 2).
/// </summary>
public enum AirframeContactKind
{
    ForwardBelly = 0,
    MidBelly = 1,
    AftKeel = 2,
    Nose = 3,
    Propeller = 4,
    WingtipLeft = 5,
    WingtipRight = 6,
}

/// <summary>
/// Precomputed airframe structure contact point in body coordinates (+X forward, +Y right, +Z down).
/// </summary>
public readonly record struct AirframeContactPoint(
    AirframeContactKind Kind,
    Vec3 PositionBody,
    double SpringNPerMeter,
    double DampingNsPerMeter,
    double SkidFriction,
    int EngineIndex = -1);

/// <summary>
/// Precomputed structural load limits for one landing-gear leg (ADR-0017 §1, spec 0027 phase 3).
/// </summary>
public readonly record struct GearLegLimits(
    double StaticShareN,
    double LimitLoadN,
    double UltimateLoadN,
    double SideUltimateLoadN,
    double MaxLandingSpeedMs);

/// <summary>
/// Immutable per-aircraft airframe contact geometry and landing-gear structural limits,
/// derived once from <see cref="AircraftDefinition"/> at simulator construction so
/// <see cref="AircraftSimulator.Step"/> allocates zero bytes.
/// </summary>
public sealed class AirframeContactModel
{
    // Reference sink rates used to calibrate per-leg linear-dashpot overload limits (ADR-0017 G4):
    // <= 3.2 m/s normal/firm landing stays undamaged; ~3.8-5.8 m/s inflicts hard-landing damage;
    // >= 6.0 m/s collapses the overloaded strut.
    private const double LimitSinkRateMs = 3.55;
    private const double UltimateSinkRateMs = 5.75;

    // Belly/keel spring-damper tuning (explicit Euler stable at 240 Hz: w*dt = 0.058, 2*z*w*dt = 0.146).
    private const double BellyNaturalFreqRadS = 14.0;
    private const double BellyDampingRatio = 1.25;
    private const double WingtipNaturalFreqRadS = 11.0;
    private const double WingtipDampingRatio = 1.00;

    private const double BellySkidFriction = 0.50;
    private const double WingtipSkidFriction = 0.42;

    // tan(14 deg) for tricycle rotation tail clearance; tan(5 deg) / tan(16 deg) for wingtip dihedral/bank clearance.
    private const double Tan14Deg = 0.2493280028431807;
    private const double Tan5Deg = 0.08748866352592401;
    private const double Tan16Deg = 0.2867453857588079;

    public AirframeContactPoint[] Points { get; }
    public GearLegLimits[] GearLimits { get; }

    /// <summary>AGL gate (m) above which airframe structure contacts are skipped in flight.</summary>
    public double BoundingRadiusMeters { get; }

    /// <summary>Clean sea-level stall speed (m/s) used with flaps up for fast-touchdown bounce.</summary>
    public double ReferenceCleanStallSpeedMs { get; }

    /// <summary>Flapped sea-level stall speed (m/s) used for fast-touchdown bounce and VLE derivation.</summary>
    public double ReferenceFlappedStallSpeedMs { get; }

    /// <summary>Derived belly keel offset below CoG (+Z body, m).</summary>
    public double BellyKeelZ { get; }

    private AirframeContactModel(
        AirframeContactPoint[] points,
        GearLegLimits[] gearLimits,
        double boundingRadiusMeters,
        double referenceCleanStallSpeedMs,
        double referenceFlappedStallSpeedMs,
        double bellyKeelZ)
    {
        Points = points;
        GearLimits = gearLimits;
        BoundingRadiusMeters = boundingRadiusMeters;
        ReferenceCleanStallSpeedMs = referenceCleanStallSpeedMs;
        ReferenceFlappedStallSpeedMs = referenceFlappedStallSpeedMs;
        BellyKeelZ = bellyKeelZ;
    }

    public static AirframeContactModel FromDefinition(AircraftDefinition d)
    {
        double length = d.FuselageLengthM > 0.0
            ? d.FuselageLengthM
            : d.MeanChordM * 4.5;
        double halfSpan = d.WingSpanM * 0.5;
        double boundingRadius = DeterministicMath.Max(halfSpan, length * 0.65) + 3.0;

        // Classify landing gear into main and auxiliary (tail or nose) legs.
        int mainCount = 0;
        double sumMainX = 0.0;
        double sumMainY = 0.0;
        double sumMainZ = 0.0;
        double sumMainTravel = 0.0;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            GearLeg leg = d.GearLegs[i];
            if (leg.IsMainLeg)
            {
                mainCount++;
                sumMainX += leg.ContactBody.X;
                sumMainY += DeterministicMath.Abs(leg.ContactBody.Y);
                sumMainZ += leg.ContactBody.Z;
                sumMainTravel += leg.MaxCompressionMeters;
            }
        }

        if (mainCount == 0)
        {
            for (int i = 0; i < d.GearLegs.Length; i++)
            {
                GearLeg leg = d.GearLegs[i];
                mainCount++;
                sumMainX += leg.ContactBody.X;
                sumMainY += DeterministicMath.Abs(leg.ContactBody.Y);
                sumMainZ += leg.ContactBody.Z;
                sumMainTravel += leg.MaxCompressionMeters;
            }
        }

        double mainX = sumMainX / mainCount;
        double mainTrackHalf = sumMainY / mainCount;
        double mainZ = sumMainZ / mainCount;
        double mainTravel = sumMainTravel / mainCount;

        GearLeg? auxLeg = null;
        double maxAuxDist = -1.0;
        bool isTricycle = false;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            GearLeg leg = d.GearLegs[i];
            if (!leg.IsMainLeg)
            {
                if (leg.ContactBody.X > mainX + 0.5)
                {
                    isTricycle = true;
                }

                double dist = DeterministicMath.Abs(leg.ContactBody.X - mainX);
                if (dist > maxAuxDist)
                {
                    maxAuxDist = dist;
                    auxLeg = leg;
                }
            }
        }

        // Belly keel Z: sits below CoG, never protruding below compressed main wheels.
        double maxSafeBellyZ = DeterministicMath.Max(0.20, mainZ - mainTravel - 0.25);
        double bellyZ = DeterministicMath.Min(
            DeterministicMath.Max(mainZ * 0.36, 0.25),
            maxSafeBellyZ);
        double bellyHalfWidth = DeterministicMath.Clamp(d.MeanChordM * 0.25, 0.35, 1.10);
        if (mainTrackHalf > 0.2)
        {
            bellyHalfWidth = DeterministicMath.Min(bellyHalfWidth, mainTrackHalf * 0.55);
        }

        // Aft keel: clears tailwheel compression on taildraggers and 14 deg rotation on tricycles.
        double xAft;
        double zAft;
        if (!isTricycle && auxLeg is not null)
        {
            xAft = auxLeg.ContactBody.X * 0.85;
            double zSafeTail = auxLeg.ContactBody.Z - auxLeg.MaxCompressionMeters - 0.10;
            zAft = DeterministicMath.Min(bellyZ * 0.55, zSafeTail);
        }
        else
        {
            xAft = -length * 0.40;
            double zMainComp = mainZ - mainTravel;
            double zLimRot = zMainComp + (xAft - mainX) * Tan14Deg - 0.20;
            zAft = DeterministicMath.Min(bellyZ * 0.65, zLimRot);
        }

        // Wingtip lower contact: accounts for ~5 deg dihedral and clears up to 16 deg bank on compressed gear.
        double spanOutsideMain = DeterministicMath.Max(0.5, halfSpan - mainTrackHalf);
        double zDihedral = bellyZ * 0.5 - spanOutsideMain * Tan5Deg;
        double zClear16 = (mainZ - 0.75 * mainTravel) - spanOutsideMain * Tan16Deg;
        double wingtipZ = DeterministicMath.Min(zDihedral, zClear16);

        // Count piston propeller points.
        EngineDefinition[] engines = d.EngineUnits;
        int propCount = 0;
        for (int i = 0; i < engines.Length; i++)
        {
            if (!engines[i].IsDirectThrust && engines[i].PropellerDiameterM > 0.0)
            {
                propCount++;
            }
        }

        // Fixed structure points: ForwardBelly, MidBelly (L/R), AftKeel, Nose, WingtipLeft, WingtipRight + Propellers.
        var points = new AirframeContactPoint[7 + propCount];
        int idx = 0;
        points[idx++] = MakeSupportPoint(d, AirframeContactKind.ForwardBelly,
            new Vec3(length * 0.22, 0.0, bellyZ),
            BellyNaturalFreqRadS, BellyDampingRatio, BellySkidFriction);
        points[idx++] = MakeSupportPoint(d, AirframeContactKind.MidBelly,
            new Vec3(-length * 0.04, -bellyHalfWidth, bellyZ),
            BellyNaturalFreqRadS, BellyDampingRatio, BellySkidFriction);
        points[idx++] = MakeSupportPoint(d, AirframeContactKind.MidBelly,
            new Vec3(-length * 0.04, bellyHalfWidth, bellyZ),
            BellyNaturalFreqRadS, BellyDampingRatio, BellySkidFriction);
        points[idx++] = MakeSupportPoint(d, AirframeContactKind.AftKeel,
            new Vec3(xAft, 0.0, zAft),
            BellyNaturalFreqRadS, BellyDampingRatio, BellySkidFriction);
        points[idx++] = MakeSupportPoint(d, AirframeContactKind.Nose,
            new Vec3(length * 0.38, 0.0, 0.0),
            BellyNaturalFreqRadS, BellyDampingRatio, BellySkidFriction);
        points[idx++] = MakeSupportPoint(d, AirframeContactKind.WingtipLeft,
            new Vec3(0.0, -halfSpan, wingtipZ),
            WingtipNaturalFreqRadS, WingtipDampingRatio, WingtipSkidFriction);
        points[idx++] = MakeSupportPoint(d, AirframeContactKind.WingtipRight,
            new Vec3(0.0, halfSpan, wingtipZ),
            WingtipNaturalFreqRadS, WingtipDampingRatio, WingtipSkidFriction);

        double maxSafePropZ = DeterministicMath.Max(bellyZ + 0.12, mainZ - mainTravel - 0.12);
        double minPropZ = DeterministicMath.Min(bellyZ + 0.22, maxSafePropZ);
        for (int i = 0; i < engines.Length; i++)
        {
            EngineDefinition eng = engines[i];
            if (eng.IsDirectThrust || eng.PropellerDiameterM <= 0.0)
            {
                continue;
            }

            bool hasExplicitPos = eng.PositionBody.LengthSquared > 1e-6;
            double propX = hasExplicitPos ? eng.PositionBody.X : length * 0.36;
            double propY = hasExplicitPos ? eng.PositionBody.Y : 0.0;
            double rawPropZ = (hasExplicitPos ? eng.PositionBody.Z : 0.0) + 0.5 * eng.PropellerDiameterM;
            double propZ = DeterministicMath.Clamp(rawPropZ, minPropZ, maxSafePropZ);

            points[idx++] = new AirframeContactPoint(
                AirframeContactKind.Propeller,
                new Vec3(propX, propY, propZ),
                SpringNPerMeter: 0.0,
                DampingNsPerMeter: 0.0,
                SkidFriction: 0.0,
                EngineIndex: i);
        }

        double vStallClean = ComputeStallSpeedMs(d, flaps: 0.0);
        double vStallFlaps = ComputeStallSpeedMs(d, flaps: 1.0);
        GearLegLimits[] gearLimits = BuildGearLimits(d, mainX, mainCount, auxLeg, vStallFlaps);

        return new AirframeContactModel(points, gearLimits, boundingRadius, vStallClean, vStallFlaps, bellyZ);
    }

    private static AirframeContactPoint MakeSupportPoint(
        AircraftDefinition d,
        AirframeContactKind kind,
        Vec3 pos,
        double omegaN,
        double zeta,
        double skidFriction)
    {
        // Effective point mass along vertical normal accounts for both linear mass and pitch/roll inertia,
        // guaranteeing explicit Euler stability at 240 Hz regardless of arm length.
        double invMass = 1.0 / d.MassKg
            + (pos.Y * pos.Y + pos.Z * pos.Z) / d.IxxKgM2
            + (pos.X * pos.X + pos.Z * pos.Z) / d.IyyKgM2;
        double mEff = 1.0 / invMass;
        double spring = mEff * omegaN * omegaN;
        double damping = 2.0 * zeta * mEff * omegaN;
        return new AirframeContactPoint(kind, pos, spring, damping, skidFriction, EngineIndex: -1);
    }

    private static double ComputeStallSpeedMs(AircraftDefinition d, double flaps)
    {
        double maxCl = 0.8;
        for (int deg = 0; deg <= 22; deg++)
        {
            double cl = AeroModel.LiftCoefficient(d, deg * DeterministicMath.DegToRad, 0.0, flaps);
            if (cl > maxCl)
            {
                maxCl = cl;
            }
        }

        double denom = Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * maxCl;
        if (denom <= 0.0)
        {
            return 35.0;
        }

        return DeterministicMath.Sqrt(2.0 * d.MassKg * Isa.Gravity / denom);
    }

    private static GearLegLimits[] BuildGearLimits(
        AircraftDefinition d,
        double mainX,
        int mainCount,
        GearLeg? auxLeg,
        double vStallFlaps)
    {
        double weightN = d.MassKg * Isa.Gravity;
        double auxX = auxLeg?.ContactBody.X ?? -mainX;
        double spanX = mainX - auxX;
        double auxTotalShare = DeterministicMath.Abs(spanX) > 0.25
            ? DeterministicMath.Clamp(mainX / spanX, 0.08, 0.35)
            : 0.15;
        double mainTotalShare = 1.0 - auxTotalShare;

        int auxCount = d.GearLegs.Length - mainCount;
        double defaultMainShareN = DeterministicMath.Max(
            weightN * mainTotalShare / DeterministicMath.Max(1, mainCount),
            weightN * 0.35);
        double defaultAuxShareN = DeterministicMath.Max(
            weightN * auxTotalShare / DeterministicMath.Max(1, auxCount),
            weightN * 0.12);
        double defaultVleMs = DeterministicMath.Max(78.0, vStallFlaps * 2.15);

        var limits = new GearLegLimits[d.GearLegs.Length];
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            GearLeg leg = d.GearLegs[i];
            double staticShareN = leg.IsMainLeg ? defaultMainShareN : defaultAuxShareN;

            double limitN;
            double ultN;
            if (leg.LimitLoadFactor > 0.0)
            {
                limitN = leg.LimitLoadFactor * staticShareN;
                ultN = leg.UltimateLoadFactor > 0.0
                    ? leg.UltimateLoadFactor * staticShareN
                    : limitN * 1.5;
            }
            else
            {
                double limitDashpot = leg.DampingNsPerMeter * (LimitSinkRateMs * 0.72)
                    + leg.SpringNPerMeter * DeterministicMath.Min(0.05 * LimitSinkRateMs, leg.MaxCompressionMeters * 0.85);
                double ultDashpot = leg.DampingNsPerMeter * (UltimateSinkRateMs * 0.72)
                    + leg.SpringNPerMeter * DeterministicMath.Min(0.05 * UltimateSinkRateMs, leg.MaxCompressionMeters * 0.85);
                // Auxiliary (tail/nose) wheels experience large local pitch-settling rates
                // (omega_y * arm) during normal three-point landings and ground spawns; give
                // them an appropriate margin so normal tail drops never collapse the tailwheel.
                double auxScale = leg.IsMainLeg ? 1.0 : 2.5;
                limitN = DeterministicMath.Max(limitDashpot * auxScale, staticShareN * 3.2 * auxScale);
                ultN = DeterministicMath.Max(ultDashpot * auxScale,
                    DeterministicMath.Max(limitN * 1.45, staticShareN * 5.0 * auxScale));
                if (leg.UltimateLoadFactor > 0.0)
                {
                    ultN = leg.UltimateLoadFactor * staticShareN;
                }
            }

            double sideUltN = leg.MaxSideLoadFactor > 0.0
                ? leg.MaxSideLoadFactor * staticShareN
                : ultN * 0.65;
            double vleMs = leg.MaxLandingSpeedMs > 0.0 ? leg.MaxLandingSpeedMs : defaultVleMs;

            limits[i] = new GearLegLimits(staticShareN, limitN, ultN, sideUltN, vleMs);
        }

        return limits;
    }
}
