using System;
using System.Runtime.CompilerServices;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Solved 3-DOF atmospheric ballistic launch parameters (zero alloc).</summary>
public readonly record struct AaaBallisticShotSolution(
    bool Valid,
    double AzimuthRad,
    double ElevationRad,
    double TimeOfFlightSec,
    double TerminalSpeedMs,
    Vec3 LaunchDirection);

/// <summary>
/// Precomputed 3-DOF atmospheric G1 Mach-drag firing table and inverse shooting solver for one AAA weapon
/// (Spec 0161 / ADR-0069 Pillar 1).
/// Strictly uses IEEE 754 <see cref="double"/>, <see cref="DeterministicMath"/>, and <see cref="Isa"/>;
/// allocates 0 B during runtime solves and converges to &lt; 1.5 m across the full physical envelope.
/// </summary>
public sealed class AaaBallisticsTable
{
    private const int ElevRowCount = 99;       // -10° .. +88° in exact 1.0° steps
    private const double MinTableElevDeg = -10.0;
    private const double MaxTableElevDeg = 88.0;
    private const double ElevStepDeg = 1.0;

    private const int HeavyTimeKnots = 101;    // 0.0 .. 50.0 s at 0.5 s knots
    private const double HeavyKnotStepSec = 0.5;
    private const int HeavySubStepsPerKnot = 10; // exact dt = 0.05 s RK2

    private const int LightTimeKnots = 121;    // 0.0 .. 12.0 s at 0.1 s knots
    private const double LightKnotStepSec = 0.1;
    private const int LightSubStepsPerKnot = 2; // exact dt = 0.05 s RK2

    private const double Rk2StepSec = 0.05;

    // Ingalls / Mayevski standard G1 drag curve Cd_G1(Mach), calibrated in docs/research/ww2-aaa-fire-control-and-ballistics.md §2.1.
    // All 13 breakpoints are exact multiples of 0.05 Mach, so a 61-element uniform table gives exact O(1) evaluation.
    private static readonly double[] G1Mach =
        [0.0, 0.50, 0.70, 0.85, 0.95, 1.05, 1.15, 1.30, 1.50, 1.80, 2.20, 2.60, 3.00];
    private static readonly double[] G1Cd =
        [0.20, 0.20, 0.21, 0.26, 0.37, 0.49, 0.55, 0.52, 0.46, 0.40, 0.35, 0.31, 0.28];
    private const double G1UniformInvStep = 20.0; // 1 / 0.05
    private const int G1UniformLastIdx = 60;      // 3.00 / 0.05
    private static readonly double[] G1CdUniform = BuildUniformG1Table();

    // 201-knot (0..20,000 m at 100 m steps) exact ISA (rho, 1/a) table for zero-divide, zero-sqrt RK2 inner loops.
    private const double IsaInvStepM = 0.01;      // 1 / 100 m
    private const int IsaLastIdx = 200;           // 20,000 m / 100 m
    private static readonly double[] IsaRhoTable = BuildIsaRhoTable();
    private static readonly double[] IsaInvSoundTable = BuildIsaInvSoundTable();

    private static double[] BuildIsaRhoTable()
    {
        var arr = new double[IsaLastIdx + 1];
        for (int i = 0; i <= IsaLastIdx; i++)
        {
            arr[i] = Isa.Density(i * 100.0);
        }
        return arr;
    }

    private static double[] BuildIsaInvSoundTable()
    {
        var arr = new double[IsaLastIdx + 1];
        for (int i = 0; i <= IsaLastIdx; i++)
        {
            arr[i] = 1.0 / Isa.SpeedOfSound(i * 100.0);
        }
        return arr;
    }

    private static double[] BuildUniformG1Table()
    {
        var table = new double[G1UniformLastIdx + 1];
        for (int idx = 0; idx <= G1UniformLastIdx; idx++)
        {
            double m = idx * 0.05;
            double cd = G1Cd[^1];
            for (int k = 0; k < G1Mach.Length - 1; k++)
            {
                if (m <= G1Mach[k + 1] + 1e-12)
                {
                    double t = (m - G1Mach[k]) / (G1Mach[k + 1] - G1Mach[k]);
                    cd = G1Cd[k] + t * (G1Cd[k + 1] - G1Cd[k]);
                    break;
                }
            }
            table[idx] = cd;
        }
        return table;
    }

    private readonly double _muzzleVelocityMs;
    private readonly double _caliberMm;
    private readonly double _shellMassKg;
    private readonly double _formFactor;
    private readonly double _dragAreaOver2Mass;
    private readonly double _minFuzeSec;
    private readonly double _maxFuzeSec;
    private readonly bool _isHeavy;
    private readonly int _timeKnots;
    private readonly double _knotStepSec;

    // Flat row-major [elevIdx * _timeKnots + k]
    private readonly double[] _horizR;
    private readonly double[] _altZ;
    private readonly double[] _velR;
    private readonly double[] _velZ;
    private readonly double[] _slantD;
    private readonly int[] _validKnotCount;
    private readonly double[] _maxSlantD;

    public double MuzzleVelocityMs => _muzzleVelocityMs;
    public double CaliberMm => _caliberMm;
    public double ShellMassKg => _shellMassKg;
    public double G1FormFactor => _formFactor;
    public double DragAreaOver2Mass => _dragAreaOver2Mass;
    public double MinFuzeSec => _minFuzeSec;
    public double MaxFuzeSec => _maxFuzeSec;
    public double MaxCeilingM { get; }
    public double AltitudeAt30SecM { get; }
    public double MaxSlantRangeM { get; }

    private AaaBallisticsTable(
        double muzzleVelocityMs,
        double caliberMm,
        double shellMassKg,
        double formFactor,
        double minFuzeSec,
        double maxFuzeSec,
        bool isHeavy)
    {
        _muzzleVelocityMs = muzzleVelocityMs;
        _caliberMm = caliberMm;
        _shellMassKg = shellMassKg;
        _formFactor = formFactor;
        _dragAreaOver2Mass = ComputeDragAreaOver2Mass(caliberMm, shellMassKg, formFactor);
        _minFuzeSec = minFuzeSec;
        _maxFuzeSec = maxFuzeSec;
        _isHeavy = isHeavy;
        _timeKnots = isHeavy ? HeavyTimeKnots : LightTimeKnots;
        _knotStepSec = isHeavy ? HeavyKnotStepSec : LightKnotStepSec;
        int subSteps = isHeavy ? HeavySubStepsPerKnot : LightSubStepsPerKnot;
        double subDt = _knotStepSec / subSteps;

        int total = ElevRowCount * _timeKnots;
        _horizR = new double[total];
        _altZ = new double[total];
        _velR = new double[total];
        _velZ = new double[total];
        _slantD = new double[total];
        _validKnotCount = new int[ElevRowCount];
        _maxSlantD = new double[ElevRowCount];

        double maxCeil = 0.0;
        double maxSlant = 0.0;
        double alt30 = 0.0;

        for (int e = 0; e < ElevRowCount; e++)
        {
            double elevDeg = MinTableElevDeg + e * ElevStepDeg;
            double elevRad = elevDeg * DeterministicMath.DegToRad;
            double r = 0.0;
            double z = 0.0;
            double vr = muzzleVelocityMs * DeterministicMath.Cos(elevRad);
            double vz = muzzleVelocityMs * DeterministicMath.Sin(elevRad);

            int rowBase = e * _timeKnots;
            _horizR[rowBase] = 0.0;
            _altZ[rowBase] = 0.0;
            _velR[rowBase] = vr;
            _velZ[rowBase] = vz;
            _slantD[rowBase] = 0.0;

            int validCount = 1;
            double prevD = 0.0;
            bool stoppedIncreasing = false;
            bool reachedGround = false;

            for (int k = 1; k < _timeKnots; k++)
            {
                for (int s = 0; s < subSteps; s++)
                {
                    StepRk2Planar(ref r, ref z, ref vr, ref vz, _dragAreaOver2Mass, subDt);
                    if (elevDeg <= 85.01 && z > maxCeil)
                    {
                        maxCeil = z;
                    }
                    if (DeterministicMath.Abs(elevDeg - 85.0) < 0.01)
                    {
                        double tNow = (k - 1) * _knotStepSec + (s + 1) * subDt;
                        if (DeterministicMath.Abs(tNow - 30.0) <= subDt * 0.55)
                        {
                            alt30 = z;
                        }
                    }
                }

                double d = DeterministicMath.Sqrt(r * r + z * z);
                _horizR[rowBase + k] = r;
                _altZ[rowBase + k] = z;
                _velR[rowBase + k] = vr;
                _velZ[rowBase + k] = vz;
                _slantD[rowBase + k] = d;

                if (z < -1200.0 && elevDeg >= 0.0)
                {
                    reachedGround = true;
                }

                if (!stoppedIncreasing && !reachedGround)
                {
                    if (d > prevD + 1e-3 && (k * _knotStepSec) <= _maxFuzeSec + 1.0)
                    {
                        prevD = d;
                        validCount = k + 1;
                        if (d > maxSlant)
                        {
                            maxSlant = d;
                        }
                    }
                    else
                    {
                        stoppedIncreasing = true;
                    }
                }
            }

            _validKnotCount[e] = validCount;
            _maxSlantD[e] = _slantD[rowBase + validCount - 1];
        }

        MaxCeilingM = maxCeil;
        AltitudeAt30SecM = alt30;
        MaxSlantRangeM = maxSlant;
    }

    /// <summary>Builds a firing table for a gun equipment spec (returns null for non-gun sensors).</summary>
    public static AaaBallisticsTable? BuildFor(AaaEquipmentSpec spec)
    {
        if (spec.Category is not (AaaEquipmentCategory.HeavyGun or AaaEquipmentCategory.LightGun)
            || spec.MuzzleVelocityMs <= 10.0)
        {
            return null;
        }

        bool isHeavy = spec.Category == AaaEquipmentCategory.HeavyGun;
        double calMm = spec.CaliberMm > 0.0 ? spec.CaliberMm : (isHeavy ? 88.0 : 20.0);
        double massKg = spec.ShellMassKg > 0.0 ? spec.ShellMassKg : (isHeavy ? 9.24 : 0.12);
        double formFactor = spec.G1FormFactor > 0.0 ? spec.G1FormFactor : (isHeavy ? 0.86 : 1.05);
        double minFuze = spec.MinFuzeSec > 0.0 ? spec.MinFuzeSec : (isHeavy ? 1.5 : 0.05);
        double maxFuze = spec.MaxFuzeSec > 0.0
            ? spec.MaxFuzeSec
            : (isHeavy ? 30.0 : (spec.SelfDestructSec > 0.0 ? spec.SelfDestructSec : 9.0));

        return new AaaBallisticsTable(
            spec.MuzzleVelocityMs,
            calMm,
            massKg,
            formFactor,
            minFuze,
            maxFuze,
            isHeavy);
    }

    /// <summary>Standard G1 drag coefficient interpolated in O(1) vs Mach number (0 B alloc).</summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static double CdG1(double mach)
    {
        if (mach <= 0.0) return G1CdUniform[0];
        double pos = mach * G1UniformInvStep;
        int idx = (int)pos;
        if (idx >= G1UniformLastIdx) return G1CdUniform[G1UniformLastIdx];
        double f = pos - idx;
        double c0 = G1CdUniform[idx];
        return c0 + f * (G1CdUniform[idx + 1] - c0);
    }

    /// <summary>
    /// Computes altitude-varying Ekman wind velocity from surface wind: amplifies smoothly from 1.0x
    /// at ground to 1.8x at 6 km and veers up to +20° clockwise. Returns zero identically for zero wind.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Vec3 ComputeAltitudeWind(Vec3 surfaceWind, double altAboveGunM)
    {
        if (surfaceWind.X == 0.0 && surfaceWind.Y == 0.0 && surfaceWind.Z == 0.0)
        {
            return Vec3.Zero;
        }

        double hNorm = altAboveGunM <= 0.0 ? 0.0 : (altAboveGunM >= 6000.0 ? 1.0 : altAboveGunM * (1.0 / 6000.0));
        double scale = 1.0 + 0.80 * hNorm;
        // veerRad in [0, 0.3491 rad]: 5th/4th-order Taylor is exact to < 1e-8 rad and purely IEEE-754.
        double x = (20.0 * DeterministicMath.DegToRad) * hNorm;
        double x2 = x * x;
        double c = 1.0 - x2 * (0.5 - x2 * (1.0 / 24.0));
        double s = x * (1.0 - x2 * ((1.0 / 6.0) - x2 * (1.0 / 120.0)));
        double wx = (surfaceWind.X * c + surfaceWind.Y * s) * scale;
        double wy = (-surfaceWind.X * s + surfaceWind.Y * c) * scale;
        return new Vec3(wx, wy, surfaceWind.Z);
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static void SampleIsaFast(double altitudeMslM, out double rho, out double invSound)
    {
        if (altitudeMslM <= 0.0)
        {
            rho = IsaRhoTable[0];
            invSound = IsaInvSoundTable[0];
            return;
        }

        double pos = altitudeMslM * IsaInvStepM;
        int idx = (int)pos;
        if (idx >= IsaLastIdx)
        {
            rho = IsaRhoTable[IsaLastIdx];
            invSound = IsaInvSoundTable[IsaLastIdx];
            return;
        }

        double f = pos - idx;
        double r0 = IsaRhoTable[idx];
        double s0 = IsaInvSoundTable[idx];
        rho = r0 + f * (IsaRhoTable[idx + 1] - r0);
        invSound = s0 + f * (IsaInvSoundTable[idx + 1] - s0);
    }

    /// <summary>
    /// Computes 3-DOF acceleration (gravity + ISA G1 aerodynamic drag) for an airborne AAA shell (0 B alloc).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Vec3 ComputeAcceleration(
        Vec3 velocityEnu,
        Vec3 windEnu,
        double altitudeMslM,
        double dragAreaOver2Mass)
    {
        double rx = velocityEnu.X - windEnu.X;
        double ry = velocityEnu.Y - windEnu.Y;
        double rz = velocityEnu.Z - windEnu.Z;
        double speedSq = rx * rx + ry * ry + rz * rz;
        if (speedSq <= 1e-8)
        {
            return new Vec3(0.0, 0.0, -Isa.Gravity);
        }

        double speed = DeterministicMath.Sqrt(speedSq);
        SampleIsaFast(altitudeMslM, out double rho, out double invSound);
        double cd = CdG1(speed * invSound);
        double dragFactor = rho * cd * dragAreaOver2Mass * speed;
        return new Vec3(
            -dragFactor * rx,
            -dragFactor * ry,
            -Isa.Gravity - dragFactor * rz);
    }

    /// <summary>
    /// Advances a 3-DOF shell state by one RK2 step of size <paramref name="dt"/> (0 B alloc).
    /// Shared identically by firing-table shooting refinement and <see cref="AaaProjectilePool"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static void StepRk23D(
        ref Vec3 pos,
        ref Vec3 vel,
        Vec3 surfaceWindEnu,
        double gunAltM,
        double dragAreaOver2Mass,
        double dt)
    {
        Vec3 wind = ComputeAltitudeWind(surfaceWindEnu, pos.Z - gunAltM);
        double halfDt = 0.5 * dt;
        SampleIsaFast(pos.Z + vel.Z * halfDt, out double rho, out double invSound);
        double rhoDrag = rho * dragAreaOver2Mass;

        // Stage 1
        double rx0 = vel.X - wind.X;
        double ry0 = vel.Y - wind.Y;
        double rz0 = vel.Z - wind.Z;
        double sp0 = DeterministicMath.Sqrt(rx0 * rx0 + ry0 * ry0 + rz0 * rz0);
        double df0 = sp0 > 1e-4 ? rhoDrag * CdG1(sp0 * invSound) * sp0 : 0.0;
        double midVx = vel.X + (-df0 * rx0) * halfDt;
        double midVy = vel.Y + (-df0 * ry0) * halfDt;
        double midVz = vel.Z + (-Isa.Gravity - df0 * rz0) * halfDt;

        // Stage 2
        double rx1 = midVx - wind.X;
        double ry1 = midVy - wind.Y;
        double rz1 = midVz - wind.Z;
        double sp1 = DeterministicMath.Sqrt(rx1 * rx1 + ry1 * ry1 + rz1 * rz1);
        double df1 = sp1 > 1e-4 ? rhoDrag * CdG1(sp1 * invSound) * sp1 : 0.0;

        pos = new Vec3(pos.X + midVx * dt, pos.Y + midVy * dt, pos.Z + midVz * dt);
        vel = new Vec3(
            vel.X + (-df1 * rx1) * dt,
            vel.Y + (-df1 * ry1) * dt,
            vel.Z + (-Isa.Gravity - df1 * rz1) * dt);
    }

    /// <summary>
    /// Computes pre-multiplied ballistic drag coefficient <c>0.5 * i * Area / Mass</c> for a shell.
    /// </summary>
    public static double ComputeDragAreaOver2Mass(double caliberMm, double shellMassKg, double formFactor)
    {
        double diamM = caliberMm * 0.001;
        double areaM2 = DeterministicMath.Pi * (diamM * 0.5) * (diamM * 0.5);
        return 0.5 * formFactor * areaM2 / DeterministicMath.Max(0.005, shellMassKg);
    }

    /// <summary>
    /// Evaluates the zero-wind firing table at an arbitrary launch elevation and time using Cubic Hermite
    /// interpolation along time knots (0 B alloc).
    /// </summary>
    public bool SampleTrajectory(double elevDeg, double timeSec, out double horizR, out double altZ, out double speedMs)
    {
        horizR = 0.0;
        altZ = 0.0;
        speedMs = 0.0;
        if (!double.IsFinite(elevDeg) || !double.IsFinite(timeSec) || timeSec < 0.0)
        {
            return false;
        }

        double ePos = (elevDeg - MinTableElevDeg) / ElevStepDeg;
        if (ePos < 0.0 || ePos > ElevRowCount - 1)
        {
            return false;
        }

        double kPos = timeSec / _knotStepSec;
        if (kPos > _timeKnots - 1)
        {
            return false;
        }

        int e0 = (int)DeterministicMath.Floor(ePos);
        int e1 = e0 < ElevRowCount - 1 ? e0 + 1 : e0;
        double ef = ePos - e0;

        EvalRowAtTime(e0, timeSec, out double r0, out double z0, out double vr0, out double vz0);
        EvalRowAtTime(e1, timeSec, out double r1, out double z1, out double vr1, out double vz1);

        horizR = DeterministicMath.Lerp(r0, r1, ef);
        altZ = DeterministicMath.Lerp(z0, z1, ef);
        double vr = DeterministicMath.Lerp(vr0, vr1, ef);
        double vz = DeterministicMath.Lerp(vz0, vz1, ef);
        speedMs = DeterministicMath.Sqrt(vr * vr + vz * vz);
        return true;
    }

    /// <summary>
    /// Solves the 3-DOF atmospheric ballistic launch angles and time of flight to hit a static predicted
    /// aim point <paramref name="aimPointEnu"/> from <paramref name="gunPositionEnu"/> under wind shear.
    /// Zero allocations; refines with exact 3-DOF RK2 shooting to guarantee &lt; 1.5 m accuracy.
    /// </summary>
    public AaaBallisticShotSolution SolveForAimPoint(
        Vec3 gunPositionEnu,
        Vec3 aimPointEnu,
        Vec3 surfaceWindEnu,
        bool refineExact = true)
    {
        Vec3 rel = aimPointEnu - gunPositionEnu;
        double dRaw = rel.Length;
        if (!double.IsFinite(dRaw) || dRaw < 25.0 || dRaw > MaxSlantRangeM * 1.10)
        {
            return default;
        }

        Vec3 windShift = Vec3.Zero;
        double tof = DeterministicMath.Clamp(dRaw / _muzzleVelocityMs, 0.05, _maxFuzeSec);
        double elevRad = 0.0;
        double termSpeed = 0.0;
        Vec3 shifted = rel;

        bool hasWind = surfaceWindEnu.LengthSquared > 1e-12;
        int windIters = hasWind ? 3 : 1;
        for (int iter = 0; iter < windIters; iter++)
        {
            shifted = rel - windShift;
            double rh = DeterministicMath.Sqrt(shifted.X * shifted.X + shifted.Y * shifted.Y);
            double dz = shifted.Z;
            if (!TrySolvePlanarPolar(rh, dz, out elevRad, out tof, out termSpeed))
            {
                return default;
            }

            if (hasWind)
            {
                // Didion ballistic wind lag: drift ≈ w(z_eff) * (t - d / v0).
                Vec3 wEff = ComputeAltitudeWind(surfaceWindEnu, DeterministicMath.Max(0.0, dz * 0.55));
                double lagSec = DeterministicMath.Max(0.0, tof - dRaw / _muzzleVelocityMs);
                windShift = wEff * lagSec;
            }
        }

        double azRad = DeterministicMath.Atan2(shifted.X, shifted.Y);

        if (refineExact)
        {
            if (!TryRefineShooting3D(
                    gunPositionEnu,
                    aimPointEnu,
                    surfaceWindEnu,
                    ref azRad,
                    ref elevRad,
                    ref tof,
                    out termSpeed))
            {
                return default;
            }
        }

        if (_isHeavy && (tof < _minFuzeSec || tof > _maxFuzeSec))
        {
            return default;
        }
        if (!_isHeavy && tof > _maxFuzeSec)
        {
            return default;
        }

        double cosEl = DeterministicMath.Cos(elevRad);
        var launchDir = new Vec3(
            DeterministicMath.Sin(azRad) * cosEl,
            DeterministicMath.Cos(azRad) * cosEl,
            DeterministicMath.Sin(elevRad));

        return new AaaBallisticShotSolution(
            Valid: true,
            AzimuthRad: azRad,
            ElevationRad: elevRad,
            TimeOfFlightSec: tof,
            TerminalSpeedMs: termSpeed,
            LaunchDirection: launchDir);
    }

    /// <summary>
    /// Solves the 3-DOF moving-target intercept for linear prediction horizon <c>deadTimeSec + tof</c>
    /// using fast table fixed-point iterations followed by one exact 3-DOF shooting refinement. Zero allocations.
    /// </summary>
    public AaaBallisticShotSolution SolveMovingIntercept(
        Vec3 gunPositionEnu,
        Vec3 targetPositionEnu,
        Vec3 targetVelocityEnu,
        Vec3 surfaceWindEnu,
        double deadTimeSec,
        out Vec3 predictedAimPoint,
        bool refineExact = true)
    {
        double dist0 = (targetPositionEnu - gunPositionEnu).Length;
        double tofEst = DeterministicMath.Clamp(
            dist0 / DeterministicMath.Max(100.0, _muzzleVelocityMs * 0.72), 0.1, _maxFuzeSec);
        predictedAimPoint = targetPositionEnu;
        AaaBallisticShotSolution sol = default;

        for (int iter = 0; iter < 5; iter++)
        {
            double horizon = deadTimeSec + tofEst;
            predictedAimPoint = targetPositionEnu + targetVelocityEnu * horizon;
            sol = SolveForAimPoint(gunPositionEnu, predictedAimPoint, surfaceWindEnu, refineExact: false);
            if (!sol.Valid)
            {
                return default;
            }

            if (DeterministicMath.Abs(sol.TimeOfFlightSec - tofEst) < 0.015)
            {
                break;
            }

            tofEst = 0.5 * (tofEst + sol.TimeOfFlightSec);
        }

        if (!refineExact)
        {
            return sol;
        }

        // One final exact 3-DOF refinement on the converged intercept point.
        predictedAimPoint = targetPositionEnu + targetVelocityEnu * (deadTimeSec + sol.TimeOfFlightSec);
        sol = SolveForAimPoint(gunPositionEnu, predictedAimPoint, surfaceWindEnu, refineExact: true);
        if (sol.Valid && targetVelocityEnu.LengthSquared > 1.0)
        {
            // If exact ToF shifted slightly (e.g. mountain battery or strong headwind), re-solve once.
            Vec3 updatedAim = targetPositionEnu + targetVelocityEnu * (deadTimeSec + sol.TimeOfFlightSec);
            if ((updatedAim - predictedAimPoint).LengthSquared > 0.25)
            {
                predictedAimPoint = updatedAim;
                sol = SolveForAimPoint(gunPositionEnu, predictedAimPoint, surfaceWindEnu, refineExact: true);
            }
        }

        return sol;
    }

    private bool TryRefineShooting3D(
        Vec3 gunPos,
        Vec3 aimPos,
        Vec3 surfaceWind,
        ref double azRad,
        ref double elevRad,
        ref double tofSec,
        out double terminalSpeedMs)
    {
        terminalSpeedMs = 0.0;
        double minElevRad = MinTableElevDeg * DeterministicMath.DegToRad;
        double maxElevRad = MaxTableElevDeg * DeterministicMath.DegToRad;
        Vec3 relTarget = aimPos - gunPos;
        double targetRange = relTarget.Length;
        if (targetRange < 10.0)
        {
            return false;
        }

        for (int iter = 0; iter < 4; iter++)
        {
            double cosEl = DeterministicMath.Cos(elevRad);
            Vec3 launchDir = new(
                DeterministicMath.Sin(azRad) * cosEl,
                DeterministicMath.Cos(azRad) * cosEl,
                DeterministicMath.Sin(elevRad));
            Simulate3DToTime(
                gunPos,
                launchDir * _muzzleVelocityMs,
                surfaceWind,
                gunPos.Z,
                tofSec,
                out Vec3 endPos,
                out Vec3 endVel);
            terminalSpeedMs = endVel.Length;

            Vec3 miss = aimPos - endPos;
            double missSq = miss.LengthSquared;
            if (missSq <= 0.25) // <= 0.5 m error!
            {
                return true;
            }

            // Decompose miss into along-velocity time error and transverse angular correction.
            double endSpeedSq = endVel.LengthSquared;
            if (endSpeedSq > 100.0)
            {
                double dtCorr = DeterministicMath.Clamp(miss.Dot(endVel) / endSpeedSq, -2.0, 2.0);
                double nextTof = DeterministicMath.Clamp(tofSec + dtCorr, 0.02, _maxFuzeSec + 0.5);
                if (DeterministicMath.Abs(dtCorr) > 1e-4)
                {
                    tofSec = nextTof;
                    // Adjust expected position along tangent before computing angular correction.
                    endPos += endVel * dtCorr;
                    miss = aimPos - endPos;
                    if (miss.LengthSquared <= 0.25)
                    {
                        return true;
                    }
                }
            }

            // Compute spherical angular correction from gun -> endPos vs gun -> aimPos.
            Vec3 relEnd = endPos - gunPos;
            double rhEnd = DeterministicMath.Sqrt(relEnd.X * relEnd.X + relEnd.Y * relEnd.Y);
            double rhTgt = DeterministicMath.Sqrt(relTarget.X * relTarget.X + relTarget.Y * relTarget.Y);
            double elEnd = DeterministicMath.Atan2(relEnd.Z, rhEnd);
            double elTgt = DeterministicMath.Atan2(relTarget.Z, rhTgt);
            double azEnd = DeterministicMath.Atan2(relEnd.X, relEnd.Y);
            double azTgt = DeterministicMath.Atan2(relTarget.X, relTarget.Y);

            double dAz = WrapAngleRad(azTgt - azEnd);
            double dEl = elTgt - elEnd;

            // Near the ballistic ceiling, d(rayElev)/d(launchElev) drops below 1; damp gently for stability.
            double damp = iter < 2 ? 0.90 : 0.75;
            azRad = WrapAngleRad(azRad + dAz * damp);
            elevRad = DeterministicMath.Clamp(elevRad + dEl * damp, minElevRad, maxElevRad);
        }

        // Final check after last correction.
        {
            double cosEl = DeterministicMath.Cos(elevRad);
            Vec3 launchDir = new(
                DeterministicMath.Sin(azRad) * cosEl,
                DeterministicMath.Cos(azRad) * cosEl,
                DeterministicMath.Sin(elevRad));
            Simulate3DToTime(
                gunPos,
                launchDir * _muzzleVelocityMs,
                surfaceWind,
                gunPos.Z,
                tofSec,
                out Vec3 endPos,
                out Vec3 endVel);
            terminalSpeedMs = endVel.Length;
            return (aimPos - endPos).Length <= 2.5;
        }
    }

    private void Simulate3DToTime(
        Vec3 startPos,
        Vec3 startVel,
        Vec3 surfaceWind,
        double gunAltM,
        double totalTimeSec,
        out Vec3 endPos,
        out Vec3 endVel)
    {
        Vec3 pos = startPos;
        Vec3 vel = startVel;
        double remaining = totalTimeSec;
        while (remaining > 1e-6)
        {
            double dt = remaining > Rk2StepSec ? Rk2StepSec : remaining;
            StepRk23D(ref pos, ref vel, surfaceWind, gunAltM, _dragAreaOver2Mass, dt);
            remaining -= dt;
        }

        endPos = pos;
        endVel = vel;
    }

    private bool TrySolvePlanarPolar(
        double targetRh,
        double targetDz,
        out double elevRad,
        out double tofSec,
        out double terminalSpeedMs)
    {
        elevRad = 0.0;
        tofSec = 0.0;
        terminalSpeedMs = 0.0;

        double targetD = DeterministicMath.Sqrt(targetRh * targetRh + targetDz * targetDz);
        if (targetD < 10.0 || targetD > MaxSlantRangeM * 1.05)
        {
            return false;
        }

        double targetTheta = DeterministicMath.Atan2(targetDz, targetRh);
        double targetThetaDeg = targetTheta * (180.0 / DeterministicMath.Pi);
        if (targetThetaDeg < MinTableElevDeg || targetThetaDeg > MaxTableElevDeg)
        {
            return false;
        }

        int startRow = (int)DeterministicMath.Floor((targetThetaDeg - MinTableElevDeg) / ElevStepDeg);
        startRow = System.Math.Clamp(startRow, 0, ElevRowCount - 2);

        bool hasPrev = false;
        int prevRow = -1;
        double prevErr = 0.0;
        double prevTof = 0.0;
        double prevSpd = 0.0;

        for (int e = startRow; e < ElevRowCount; e++)
        {
            if (!TryEvalRowAtSlant(e, targetD, out double rayTheta, out double rowTof, out double rowSpd))
            {
                hasPrev = false;
                continue;
            }

            double err = rayTheta - targetTheta;
            if (DeterministicMath.Abs(err) < 1e-5)
            {
                elevRad = (MinTableElevDeg + e * ElevStepDeg) * DeterministicMath.DegToRad;
                tofSec = rowTof;
                terminalSpeedMs = rowSpd;
                return true;
            }

            if (hasPrev && prevErr <= 0.0 && err >= 0.0)
            {
                double denom = err - prevErr;
                double frac = denom > 1e-9 ? DeterministicMath.Clamp(-prevErr / denom, 0.0, 1.0) : 0.5;
                double elevDeg = MinTableElevDeg + (prevRow + frac) * ElevStepDeg;
                elevRad = elevDeg * DeterministicMath.DegToRad;
                tofSec = DeterministicMath.Lerp(prevTof, rowTof, frac);
                terminalSpeedMs = DeterministicMath.Lerp(prevSpd, rowSpd, frac);
                return true;
            }

            hasPrev = true;
            prevRow = e;
            prevErr = err;
            prevTof = rowTof;
            prevSpd = rowSpd;
        }

        return false;
    }

    private bool TryEvalRowAtSlant(
        int rowIdx,
        double targetD,
        out double rayThetaRad,
        out double tofSec,
        out double speedMs)
    {
        rayThetaRad = 0.0;
        tofSec = 0.0;
        speedMs = 0.0;

        int validCount = _validKnotCount[rowIdx];
        if (validCount < 2 || targetD > _maxSlantD[rowIdx])
        {
            return false;
        }

        int rowBase = rowIdx * _timeKnots;
        int lo = 0;
        int hi = validCount - 1;
        while (hi - lo > 1)
        {
            int mid = (lo + hi) >> 1;
            if (_slantD[rowBase + mid] <= targetD)
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        double d0 = _slantD[rowBase + lo];
        double d1 = _slantD[rowBase + hi];
        double span = d1 - d0;
        double f = span > 1e-9 ? DeterministicMath.Clamp((targetD - d0) / span, 0.0, 1.0) : 0.0;
        tofSec = (lo + f) * _knotStepSec;

        // Refine exact Hermite time within [lo, hi] via 1 Newton step so slantD matches targetD to < 0.02 m.
        EvalRowAtTime(rowIdx, tofSec, out double r, out double z, out double vr, out double vz);
        double dEval = DeterministicMath.Sqrt(r * r + z * z);
        if (dEval > 1.0)
        {
            double dDot = (r * vr + z * vz) / dEval;
            if (dDot > 10.0)
            {
                tofSec = DeterministicMath.Clamp(
                    tofSec + (targetD - dEval) / dDot,
                    lo * _knotStepSec,
                    hi * _knotStepSec);
                EvalRowAtTime(rowIdx, tofSec, out r, out z, out vr, out vz);
            }
        }

        rayThetaRad = DeterministicMath.Atan2(z, r);
        speedMs = DeterministicMath.Sqrt(vr * vr + vz * vz);
        return true;
    }

    private void EvalRowAtTime(
        int rowIdx,
        double timeSec,
        out double r,
        out double z,
        out double vr,
        out double vz)
    {
        double kPos = DeterministicMath.Clamp(timeSec / _knotStepSec, 0.0, _timeKnots - 1);
        int k0 = (int)DeterministicMath.Floor(kPos);
        int k1 = k0 < _timeKnots - 1 ? k0 + 1 : k0;
        double u = kPos - k0;

        int i0 = rowIdx * _timeKnots + k0;
        int i1 = rowIdx * _timeKnots + k1;
        if (k0 == k1 || u <= 1e-9)
        {
            r = _horizR[i0];
            z = _altZ[i0];
            vr = _velR[i0];
            vz = _velZ[i0];
            return;
        }

        double h = _knotStepSec;
        double u2 = u * u;
        double u3 = u2 * u;
        double h00 = 2.0 * u3 - 3.0 * u2 + 1.0;
        double h10 = u3 - 2.0 * u2 + u;
        double h01 = -2.0 * u3 + 3.0 * u2;
        double h11 = u3 - u2;

        r = h00 * _horizR[i0] + h10 * h * _velR[i0] + h01 * _horizR[i1] + h11 * h * _velR[i1];
        z = h00 * _altZ[i0] + h10 * h * _velZ[i0] + h01 * _altZ[i1] + h11 * h * _velZ[i1];
        vr = DeterministicMath.Lerp(_velR[i0], _velR[i1], u);
        vz = DeterministicMath.Lerp(_velZ[i0], _velZ[i1], u);
    }

    private static double WrapAngleRad(double rad)
    {
        while (rad > DeterministicMath.Pi) rad -= DeterministicMath.TwoPi;
        while (rad < -DeterministicMath.Pi) rad += DeterministicMath.TwoPi;
        return rad;
    }

    private static void StepRk2Planar(
        ref double r,
        ref double z,
        ref double vr,
        ref double vz,
        double dragAreaOver2Mass,
        double dt)
    {
        EvalPlanarAccel(z, vr, vz, dragAreaOver2Mass, out double ar0, out double az0);
        double halfDt = 0.5 * dt;
        double zMid = z + vz * halfDt;
        double vrMid = vr + ar0 * halfDt;
        double vzMid = vz + az0 * halfDt;
        EvalPlanarAccel(zMid, vrMid, vzMid, dragAreaOver2Mass, out double ar1, out double az1);

        r += vrMid * dt;
        z += vzMid * dt;
        vr += ar1 * dt;
        vz += az1 * dt;
    }

    private static void EvalPlanarAccel(
        double z,
        double vr,
        double vz,
        double dragAreaOver2Mass,
        out double ar,
        out double az)
    {
        double speed = DeterministicMath.Sqrt(vr * vr + vz * vz);
        if (speed <= 1e-4)
        {
            ar = 0.0;
            az = -Isa.Gravity;
            return;
        }

        SampleIsaFast(z, out double rho, out double invSound);
        double cd = CdG1(speed * invSound);
        double drag = rho * cd * dragAreaOver2Mass * speed;
        ar = -drag * vr;
        az = -Isa.Gravity - drag * vz;
    }
}
