using System;

namespace IronSkies.Game;

/// <summary>
/// Opt-in deterministic showcase modes for <c>--demo-cockpit-impulse &lt;mode&gt;</c>.
/// Defaults to <see cref="None"/> and is never active during normal gameplay or test gates.
/// </summary>
public enum CockpitCameraImpulseDemoMode : byte
{
    None = 0,
    Cruise = 1,
    Buffet = 2,
    Recoil = 3,
    Touchdown = 4,
}

/// <summary>
/// Per-frame sanitized inputs for <see cref="CockpitCameraImpulseModel.Step"/>.
/// Value type (zero heap allocations).
/// </summary>
public readonly record struct CockpitCameraImpulseInput(
    double DeltaSeconds,
    bool InCockpit,
    bool LockedView,
    bool OnGround,
    double GroundSpeedMs,
    double VerticalSpeedMs,
    double BuffetIntensity,
    int CumulativeRoundsFired,
    double WeaponCaliberMm,
    GroundSurfaceKind GroundSurface);

/// <summary>
/// Bounded 6-DOF cockpit camera micro-impulse offsets evaluated in local cockpit space:
/// <list type="bullet">
///   <item><c>EyeOffsetRightM</c>: +right (Godot <c>+X</c>), metres, clamped to ±18 mm.</item>
///   <item><c>EyeOffsetUpM</c>: +up (Godot <c>+Y</c>), metres, clamped to ±18 mm.</item>
///   <item><c>EyeOffsetFwdM</c>: +forward (Godot <c>-Z</c>), metres, clamped to ±18 mm (aft recoil is negative).</item>
///   <item><c>PitchOffsetDeg</c>: +pitch up (Godot <c>+X</c> rotation), degrees, clamped to ±1.4°.</item>
///   <item><c>RollOffsetDeg</c>: roll around view forward/aft axis (Godot <c>+Z</c>), degrees, clamped to ±1.4°.</item>
///   <item><c>YawOffsetDeg</c>: yaw around up axis (Godot <c>+Y</c>), degrees, clamped to ±1.4°.</item>
/// </list>
/// </summary>
public readonly record struct CockpitCameraImpulseSample(
    float EyeOffsetRightM,
    float EyeOffsetUpM,
    float EyeOffsetFwdM,
    float PitchOffsetDeg,
    float RollOffsetDeg,
    float YawOffsetDeg,
    bool Active)
{
    public static readonly CockpitCameraImpulseSample Zero =
        new(0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, false);
}

/// <summary>
/// Pure engine-free, deterministic, zero-allocation 6-DOF tactile cockpit camera micro-impulse
/// model combining four bounded channels:
/// <list type="number">
///   <item>Aerodynamic high-AoA stall buffet (16–24 Hz lateral/vertical shudder).</item>
///   <item>Cannon / MG gunfire recoil kick (caliber-scaled aft + pitch-up micro-kick with critically damped recovery).</item>
///   <item>Touchdown impact thump (sink-rate scaled downward seat compression + damped rebound).</item>
///   <item>Runway / surface roll rumble (speed-coupled, differentiated across concrete, tarmac, PSP, grass, and desert sand).</item>
/// </list>
/// Strictly presentation/camera-only; never reads or mutates simulation physics.
/// </summary>
public sealed class CockpitCameraImpulseModel
{
    /// <summary>Hard translational clamp per axis (18 mm) preventing canopy/coaming clipping.</summary>
    public const float MaxEyeOffsetMeters = 0.018f;

    /// <summary>Hard angular clamp per axis (1.4 deg) preserving reflector-sight readability and head-tracking composition.</summary>
    public const float MaxAngleOffsetDegrees = 1.4f;

    /// <summary>Stall buffet intensity deadzone below which steady airborne cruise remains strictly zero.</summary>
    public const double BuffetActiveThreshold = 0.01;

    /// <summary>Minimum ground roll speed (m/s) before surface roll rumble engages.</summary>
    public const double MinRollSpeedMs = 1.5;

    /// <summary>Reference cannon caliber (20 mm HE) yielding a 1.0x recoil scale.</summary>
    public const double ReferenceCannonCaliberMm = 20.0;

    /// <summary>Minimum vertical sink rate (m/s) on touchdown to trigger a seat compression thump.</summary>
    public const double MinTouchdownSinkRateMs = 0.25;

    private const double TwoPi = Math.PI * 2.0;
    private const double MaxStepDt = 0.1;
    private const double EnvelopeSnapEpsilon = 1e-4;
    private const double SpringPosSnapEpsilon = 1e-6;
    private const double SpringVelSnapEpsilon = 1e-5;

    // Recoil critically damped spring frequencies (rad/s).
    private const double RecoilFwdOmega = 28.0;
    private const double RecoilPitchOmega = 30.0;
    private const double RecoilLateralOmega = 32.0;

    // Touchdown seat-suspension damped harmonic oscillator parameters (zeta = 0.62 -> crisp compression + ~8% damped rebound).
    private const double TouchdownOmega = 16.5;
    private const double TouchdownZeta = 0.62;
    private const double TouchdownCooldownSec = 0.25;

    // Peak displacement gain of unit initial velocity for the touchdown damped oscillator:
    // x_peak = v0 * exp(-zeta * omega * t_peak) * sin(omega_d * t_peak) / omega_d.
    private static readonly double TouchdownOmegaD = TouchdownOmega * Math.Sqrt(1.0 - TouchdownZeta * TouchdownZeta);
    private static readonly double TouchdownPeakTime = Math.Atan2(TouchdownOmegaD, TouchdownZeta * TouchdownOmega) / TouchdownOmegaD;
    private static readonly double TouchdownUnitVelPeakGain =
        Math.Exp(-TouchdownZeta * TouchdownOmega * TouchdownPeakTime) * Math.Sin(TouchdownOmegaD * TouchdownPeakTime) / TouchdownOmegaD;

    // Channel 1: Stall buffet state.
    private double _buffetEnv;
    private double _buffetPhaseVert;
    private double _buffetPhaseLat;
    private double _buffetPhaseRot;

    // Channel 2: Gunfire recoil critically damped springs.
    private int _prevCumulativeRoundsFired;
    private int _shotParity;
    private double _recoilFwdPos;
    private double _recoilFwdVel;
    private double _recoilPitchPos;
    private double _recoilPitchVel;
    private double _recoilRightPos;
    private double _recoilRightVel;
    private double _recoilRollPos;
    private double _recoilRollVel;
    private double _recoilYawPos;
    private double _recoilYawVel;

    // Channel 3: Touchdown impact thump damped springs.
    private bool _hasGroundHistory;
    private bool _prevOnGround;
    private double _recentAirborneSinkRateMs;
    private double _touchdownCooldown;
    private double _tdUpPos;
    private double _tdUpVel;
    private double _tdFwdPos;
    private double _tdFwdVel;
    private double _tdPitchPos;
    private double _tdPitchVel;
    private double _tdRollPos;
    private double _tdRollVel;

    // Channel 4: Runway / surface roll rumble state.
    private double _rumbleEnv;
    private double _rumblePhase1;
    private double _rumblePhase2;

    private CockpitCameraImpulseSample _current = CockpitCameraImpulseSample.Zero;

    /// <summary>Most recently evaluated impulse sample.</summary>
    public CockpitCameraImpulseSample Current => _current;

    /// <summary>Parses a <c>--demo-cockpit-impulse</c> CLI argument cleanly.</summary>
    public static CockpitCameraImpulseDemoMode ParseDemoMode(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return CockpitCameraImpulseDemoMode.None;
        }

        if (string.Equals(raw, "cruise", StringComparison.OrdinalIgnoreCase))
        {
            return CockpitCameraImpulseDemoMode.Cruise;
        }

        if (string.Equals(raw, "buffet", StringComparison.OrdinalIgnoreCase))
        {
            return CockpitCameraImpulseDemoMode.Buffet;
        }

        if (string.Equals(raw, "recoil", StringComparison.OrdinalIgnoreCase))
        {
            return CockpitCameraImpulseDemoMode.Recoil;
        }

        if (string.Equals(raw, "touchdown", StringComparison.OrdinalIgnoreCase))
        {
            return CockpitCameraImpulseDemoMode.Touchdown;
        }

        return CockpitCameraImpulseDemoMode.None;
    }

    /// <summary>
    /// Infers nominal weapon caliber in millimetres from projectile mass or damage using the
    /// same thresholds as <c>WeaponSystem</c>, without allocating.
    /// </summary>
    public static double InferCaliberMm(double projectileMassKg, double damage)
    {
        if (double.IsFinite(projectileMassKg) && projectileMassKg > 0.0)
        {
            if (projectileMassKg >= 0.250)
            {
                return 30.0;
            }

            if (projectileMassKg >= 0.080)
            {
                return 20.0;
            }

            if (projectileMassKg >= 0.025)
            {
                return 12.7;
            }

            return 7.7;
        }

        if (double.IsFinite(damage))
        {
            if (damage >= 18.0)
            {
                return 30.0;
            }

            if (damage >= 8.0)
            {
                return 20.0;
            }

            if (damage >= 3.0)
            {
                return 12.7;
            }
        }

        return 7.7;
    }

    /// <summary>
    /// Computes the recoil energy scale relative to a 20 mm HE cannon (1.0x).
    /// Rifle-caliber MGs (7.7 mm) produce ~0.25x, 12.7 mm HMGs ~0.52x, 20 mm cannons 1.0x,
    /// and 30 mm heavy cannons ~1.80x.
    /// </summary>
    public static double ComputeRecoilCaliberScale(double weaponCaliberMm)
    {
        double caliber = weaponCaliberMm > 0.0 ? weaponCaliberMm : ReferenceCannonCaliberMm;
        double ratio = caliber / ReferenceCannonCaliberMm;
        return Math.Clamp(Math.Pow(ratio, 1.45), 0.20, 1.85);
    }

    /// <summary>
    /// Returns the relative rolling-rumble intensity multiplier for a ground surface class:
    /// Concrete &lt; Tarmac &lt; Normandy PSP &lt; Desert Sand &lt; Unpaved Grass.
    /// </summary>
    public static double SurfaceRumbleScale(GroundSurfaceKind surface) => surface switch
    {
        GroundSurfaceKind.PavedConcrete => 0.28,
        GroundSurfaceKind.PavedTarmac => 0.36,
        GroundSurfaceKind.UnpavedPsp => 0.86,
        GroundSurfaceKind.DesertSand => 0.92,
        GroundSurfaceKind.UnpavedGrass => 1.00,
        _ => 0.86,
    };

    /// <summary>Resets all internal oscillators, envelopes, and edge trackers to exact zero.</summary>
    public void Reset()
    {
        _buffetEnv = 0.0;
        _buffetPhaseVert = 0.0;
        _buffetPhaseLat = 0.0;
        _buffetPhaseRot = 0.0;

        _prevCumulativeRoundsFired = 0;
        _shotParity = 0;
        ClearRecoilSprings();

        _hasGroundHistory = false;
        _prevOnGround = false;
        _recentAirborneSinkRateMs = 0.0;
        _touchdownCooldown = 0.0;
        ClearTouchdownSprings();

        _rumbleEnv = 0.0;
        _rumblePhase1 = 0.0;
        _rumblePhase2 = 0.0;

        _current = CockpitCameraImpulseSample.Zero;
    }

    /// <summary>
    /// Advances the tactile camera impulse state machine by one frame and returns the bounded
    /// 6-DOF cockpit camera micro-impulse sample. Deterministic and strictly allocation-free.
    /// </summary>
    public CockpitCameraImpulseSample Step(in CockpitCameraImpulseInput input)
    {
        // Strict NaN/Infinity safety: return exact zero without corrupting internal state.
        if (!double.IsFinite(input.DeltaSeconds)
            || !double.IsFinite(input.GroundSpeedMs)
            || !double.IsFinite(input.VerticalSpeedMs)
            || !double.IsFinite(input.BuffetIntensity)
            || !double.IsFinite(input.WeaponCaliberMm))
        {
            _current = CockpitCameraImpulseSample.Zero;
            return CockpitCameraImpulseSample.Zero;
        }

        int safeRounds = Math.Max(0, input.CumulativeRoundsFired);

        // Strict zero invariant when outside cockpit or view is locked: keep edge trackers
        // synced so entering cockpit later never causes a phantom recoil or touchdown pop.
        if (!input.InCockpit || input.LockedView)
        {
            _buffetEnv = 0.0;
            _buffetPhaseVert = 0.0;
            _buffetPhaseLat = 0.0;
            _buffetPhaseRot = 0.0;

            _prevCumulativeRoundsFired = safeRounds;
            ClearRecoilSprings();

            _hasGroundHistory = true;
            _prevOnGround = input.OnGround;
            _recentAirborneSinkRateMs = input.OnGround ? 0.0 : Math.Max(0.0, -input.VerticalSpeedMs);
            _touchdownCooldown = 0.0;
            ClearTouchdownSprings();

            _rumbleEnv = 0.0;
            _rumblePhase1 = 0.0;
            _rumblePhase2 = 0.0;

            _current = CockpitCameraImpulseSample.Zero;
            return CockpitCameraImpulseSample.Zero;
        }

        double dt = input.DeltaSeconds > 0.0 ? Math.Min(input.DeltaSeconds, MaxStepDt) : 0.0;

        // ------------------------------------------------------------------
        // 1. Aerodynamic Stall Buffet (16-24 Hz lateral/vertical shudder)
        // ------------------------------------------------------------------
        double buffetRight = 0.0;
        double buffetUp = 0.0;
        double buffetFwd = 0.0;
        double buffetPitch = 0.0;
        double buffetRoll = 0.0;
        double buffetYaw = 0.0;

        double buffetRaw = Math.Clamp(input.BuffetIntensity, 0.0, 1.0);
        if (!input.OnGround && buffetRaw > BuffetActiveThreshold)
        {
            double norm = (buffetRaw - BuffetActiveThreshold) / (1.0 - BuffetActiveThreshold);
            double targetBuffet = norm * (0.40 + 0.60 * norm);
            if (dt > 0.0)
            {
                double alpha = 1.0 - Math.Exp(-dt / 0.040);
                _buffetEnv += (targetBuffet - _buffetEnv) * alpha;
            }
            else if (_buffetEnv <= 0.0)
            {
                _buffetEnv = targetBuffet;
            }
        }
        else if (_buffetEnv > 0.0)
        {
            if (dt > 0.0)
            {
                _buffetEnv *= Math.Exp(-dt / 0.055);
            }

            if (_buffetEnv < EnvelopeSnapEpsilon)
            {
                _buffetEnv = 0.0;
                _buffetPhaseVert = 0.0;
                _buffetPhaseLat = 0.0;
                _buffetPhaseRot = 0.0;
            }
        }

        if (_buffetEnv > 0.0)
        {
            // Frequencies stay strictly inside the 16-24 Hz aerodynamic buffet band.
            double fVert = 17.4 + 4.4 * _buffetEnv; // 17.4 - 21.8 Hz
            double fLat = 19.6 + 4.0 * _buffetEnv;  // 19.6 - 23.6 Hz
            double fRot = 16.3 + 6.2 * _buffetEnv;  // 16.3 - 22.5 Hz

            if (dt > 0.0)
            {
                _buffetPhaseVert = (_buffetPhaseVert + TwoPi * fVert * dt) % TwoPi;
                _buffetPhaseLat = (_buffetPhaseLat + TwoPi * fLat * dt) % TwoPi;
                _buffetPhaseRot = (_buffetPhaseRot + TwoPi * fRot * dt) % TwoPi;
            }

            double pV = _buffetPhaseVert;
            double pL = _buffetPhaseLat;
            double pR = _buffetPhaseRot;

            double wVert = 0.68 * Math.Sin(pV + 0.40) + 0.32 * Math.Sin(pR + 1.70);
            double wLat = 0.66 * Math.Cos(pL + 0.25) + 0.34 * Math.Sin(pV + 2.15);
            double wFwd = 0.60 * Math.Sin(pL + 1.35) + 0.40 * Math.Cos(pR + 0.55);
            double wPitch = 0.62 * Math.Sin(pV + 0.95) + 0.38 * Math.Cos(pR + 2.40);
            double wRoll = 0.65 * Math.Sin(pR + 0.60) + 0.35 * Math.Cos(pL + 1.90);
            double wYaw = 0.60 * Math.Cos(pL + 1.10) + 0.40 * Math.Sin(pR + 0.20);

            buffetRight = _buffetEnv * 0.0068 * wLat;
            buffetUp = _buffetEnv * 0.0078 * wVert;
            buffetFwd = _buffetEnv * 0.0022 * wFwd;
            buffetPitch = _buffetEnv * 0.42 * wPitch;
            buffetRoll = _buffetEnv * 0.68 * wRoll;
            buffetYaw = _buffetEnv * 0.38 * wYaw;
        }

        // ------------------------------------------------------------------
        // 2. Cannon / MG Gunfire Recoil Kick (critically damped recovery)
        // ------------------------------------------------------------------
        int deltaRounds = safeRounds > _prevCumulativeRoundsFired
            ? safeRounds - _prevCumulativeRoundsFired
            : 0;
        _prevCumulativeRoundsFired = safeRounds;

        if (deltaRounds > 0)
        {
            double caliberScale = ComputeRecoilCaliberScale(input.WeaponCaliberMm);
            double burstFactor = Math.Sqrt(Math.Min(deltaRounds, 4));
            double energy = caliberScale * burstFactor;
            double paritySign = (_shotParity & 1) == 0 ? 1.0 : -1.0;
            _shotParity += deltaRounds;

            // Critically damped peak displacement for velocity kick v0 is x_peak = v0 / (omega * e).
            double aftImpulseVel = -0.0052 * RecoilFwdOmega * Math.E * energy;
            double pitchImpulseVel = 0.26 * RecoilPitchOmega * Math.E * energy;
            double latImpulseVel = paritySign * 0.0014 * RecoilLateralOmega * Math.E * energy;
            double rollImpulseVel = paritySign * 0.16 * RecoilLateralOmega * Math.E * energy;
            double yawImpulseVel = -paritySign * 0.08 * RecoilLateralOmega * Math.E * energy;

            _recoilFwdVel = Math.Clamp(_recoilFwdVel + aftImpulseVel, -1.60, 1.60);
            _recoilPitchVel = Math.Clamp(_recoilPitchVel + pitchImpulseVel, -95.0, 95.0);
            _recoilRightVel = Math.Clamp(_recoilRightVel + latImpulseVel, -0.60, 0.60);
            _recoilRollVel = Math.Clamp(_recoilRollVel + rollImpulseVel, -65.0, 65.0);
            _recoilYawVel = Math.Clamp(_recoilYawVel + yawImpulseVel, -40.0, 40.0);
        }

        if (dt > 0.0)
        {
            StepCriticallyDamped(ref _recoilFwdPos, ref _recoilFwdVel, RecoilFwdOmega, dt);
            StepCriticallyDamped(ref _recoilPitchPos, ref _recoilPitchVel, RecoilPitchOmega, dt);
            StepCriticallyDamped(ref _recoilRightPos, ref _recoilRightVel, RecoilLateralOmega, dt);
            StepCriticallyDamped(ref _recoilRollPos, ref _recoilRollVel, RecoilLateralOmega, dt);
            StepCriticallyDamped(ref _recoilYawPos, ref _recoilYawVel, RecoilLateralOmega, dt);
        }

        // ------------------------------------------------------------------
        // 3. Touchdown Impact Thump (downward compression + damped rebound)
        // ------------------------------------------------------------------
        if (_touchdownCooldown > 0.0 && dt > 0.0)
        {
            _touchdownCooldown = Math.Max(0.0, _touchdownCooldown - dt);
        }

        double sinkNow = Math.Max(0.0, -input.VerticalSpeedMs);
        if (!_hasGroundHistory)
        {
            _hasGroundHistory = true;
            _prevOnGround = input.OnGround;
            _recentAirborneSinkRateMs = input.OnGround ? 0.0 : sinkNow;
        }
        else
        {
            if (!_prevOnGround && input.OnGround && _touchdownCooldown <= 0.0)
            {
                double impactSink = Math.Max(sinkNow, _recentAirborneSinkRateMs);
                if (impactSink >= MinTouchdownSinkRateMs)
                {
                    double severity = Math.Clamp((impactSink - 0.20) / 5.0, 0.05, 1.0);
                    double curve = Math.Pow(severity, 0.85);
                    double invGain = 1.0 / TouchdownUnitVelPeakGain;

                    // Downward seat compression (-Up), subtle forward head nod (+Fwd) and pitch-down (-Pitch).
                    _tdUpVel = Math.Clamp(_tdUpVel - (0.0145 * curve * invGain), -1.20, 1.20);
                    _tdFwdVel = Math.Clamp(_tdFwdVel + (0.0038 * curve * invGain), -0.45, 0.45);
                    _tdPitchVel = Math.Clamp(_tdPitchVel - (0.78 * curve * invGain), -70.0, 70.0);
                    _tdRollVel = Math.Clamp(_tdRollVel + (0.24 * curve * invGain), -35.0, 35.0);
                    _touchdownCooldown = TouchdownCooldownSec;
                }

                _recentAirborneSinkRateMs = 0.0;
            }
            else if (!input.OnGround)
            {
                double decayed = dt > 0.0
                    ? _recentAirborneSinkRateMs * Math.Exp(-dt / 0.15)
                    : _recentAirborneSinkRateMs;
                _recentAirborneSinkRateMs = Math.Max(sinkNow, decayed);
            }
            else
            {
                _recentAirborneSinkRateMs = 0.0;
            }

            _prevOnGround = input.OnGround;
        }

        if (dt > 0.0)
        {
            StepDampedOscillator(ref _tdUpPos, ref _tdUpVel, TouchdownOmega, TouchdownZeta, TouchdownOmegaD, dt);
            StepDampedOscillator(ref _tdFwdPos, ref _tdFwdVel, TouchdownOmega, TouchdownZeta, TouchdownOmegaD, dt);
            StepDampedOscillator(ref _tdPitchPos, ref _tdPitchVel, TouchdownOmega, TouchdownZeta, TouchdownOmegaD, dt);
            StepDampedOscillator(ref _tdRollPos, ref _tdRollVel, TouchdownOmega, TouchdownZeta, TouchdownOmegaD, dt);
        }

        // ------------------------------------------------------------------
        // 4. Runway / Surface Roll Rumble (speed-coupled, surface-differentiated)
        // ------------------------------------------------------------------
        double rumbleRight = 0.0;
        double rumbleUp = 0.0;
        double rumbleFwd = 0.0;
        double rumblePitch = 0.0;
        double rumbleRoll = 0.0;
        double rumbleYaw = 0.0;

        double speed = Math.Max(0.0, input.GroundSpeedMs);
        if (input.OnGround && speed > MinRollSpeedMs)
        {
            double speedNorm = Math.Clamp((speed - MinRollSpeedMs) / 42.0, 0.0, 1.0);
            double targetRumble = Math.Sqrt(speedNorm) * SurfaceRumbleScale(input.GroundSurface);
            if (dt > 0.0)
            {
                double alpha = 1.0 - Math.Exp(-dt / 0.075);
                _rumbleEnv += (targetRumble - _rumbleEnv) * alpha;
            }
            else if (_rumbleEnv <= 0.0)
            {
                _rumbleEnv = targetRumble;
            }
        }
        else if (_rumbleEnv > 0.0)
        {
            if (dt > 0.0)
            {
                _rumbleEnv *= Math.Exp(-dt / 0.055);
            }

            if (_rumbleEnv < EnvelopeSnapEpsilon)
            {
                _rumbleEnv = 0.0;
                _rumblePhase1 = 0.0;
                _rumblePhase2 = 0.0;
            }
        }

        if (_rumbleEnv > 0.0)
        {
            double surfaceFreq = input.GroundSurface switch
            {
                GroundSurfaceKind.UnpavedPsp => 1.28,
                GroundSurfaceKind.DesertSand => 1.12,
                GroundSurfaceKind.PavedConcrete => 0.95,
                GroundSurfaceKind.PavedTarmac => 1.05,
                _ => 0.88,
            };
            double clampedSpeed = Math.Min(speed, 80.0);
            double f1 = (4.8 + 0.26 * clampedSpeed) * surfaceFreq;
            double f2 = (11.5 + 0.40 * clampedSpeed) * surfaceFreq;

            if (dt > 0.0)
            {
                _rumblePhase1 = (_rumblePhase1 + TwoPi * f1 * dt) % TwoPi;
                _rumblePhase2 = (_rumblePhase2 + TwoPi * f2 * dt) % TwoPi;
            }

            double r1 = _rumblePhase1;
            double r2 = _rumblePhase2;

            double waveUp = 0.62 * Math.Sin(r1 + 0.30) + 0.38 * Math.Sin(r2 + 1.40);
            double waveRight = 0.58 * Math.Cos(r1 + 0.85) + 0.42 * Math.Sin(r2 + 2.25);
            double waveFwd = 0.65 * Math.Sin(r1 + 1.95) + 0.35 * Math.Cos(r2 + 0.50);
            double wavePitch = 0.60 * Math.Cos(r1 + 1.25) + 0.40 * Math.Sin(r2 + 0.35);
            double waveRoll = 0.64 * Math.Sin(r1 + 0.65) + 0.36 * Math.Cos(r2 + 1.85);
            double waveYaw = 0.55 * Math.Sin(r2 + 0.90) + 0.45 * Math.Cos(r1 + 2.10);

            rumbleRight = _rumbleEnv * 0.0032 * waveRight;
            rumbleUp = _rumbleEnv * 0.0052 * waveUp;
            rumbleFwd = _rumbleEnv * 0.0014 * waveFwd;
            rumblePitch = _rumbleEnv * 0.28 * wavePitch;
            rumbleRoll = _rumbleEnv * 0.42 * waveRoll;
            rumbleYaw = _rumbleEnv * 0.16 * waveYaw;
        }

        // ------------------------------------------------------------------
        // Combine and apply strict physical clamps
        // ------------------------------------------------------------------
        bool anyChannelActive = _buffetEnv > 0.0
            || _rumbleEnv > 0.0
            || HasActiveRecoil()
            || HasActiveTouchdown();

        if (!anyChannelActive)
        {
            _current = CockpitCameraImpulseSample.Zero;
            return CockpitCameraImpulseSample.Zero;
        }

        float eyeRight = ClampFinite(buffetRight + _recoilRightPos + rumbleRight, MaxEyeOffsetMeters);
        float eyeUp = ClampFinite(buffetUp + _tdUpPos + rumbleUp, MaxEyeOffsetMeters);
        float eyeFwd = ClampFinite(buffetFwd + _recoilFwdPos + _tdFwdPos + rumbleFwd, MaxEyeOffsetMeters);
        float pitchDeg = ClampFinite(buffetPitch + _recoilPitchPos + _tdPitchPos + rumblePitch, MaxAngleOffsetDegrees);
        float rollDeg = ClampFinite(buffetRoll + _recoilRollPos + _tdRollPos + rumbleRoll, MaxAngleOffsetDegrees);
        float yawDeg = ClampFinite(buffetYaw + _recoilYawPos + rumbleYaw, MaxAngleOffsetDegrees);

        bool anyNonZero = eyeRight != 0.0f
            || eyeUp != 0.0f
            || eyeFwd != 0.0f
            || pitchDeg != 0.0f
            || rollDeg != 0.0f
            || yawDeg != 0.0f;

        _current = anyNonZero
            ? new CockpitCameraImpulseSample(eyeRight, eyeUp, eyeFwd, pitchDeg, rollDeg, yawDeg, Active: true)
            : CockpitCameraImpulseSample.Zero;
        return _current;
    }

    private bool HasActiveRecoil() =>
        _recoilFwdPos != 0.0 || _recoilFwdVel != 0.0
        || _recoilPitchPos != 0.0 || _recoilPitchVel != 0.0
        || _recoilRightPos != 0.0 || _recoilRightVel != 0.0
        || _recoilRollPos != 0.0 || _recoilRollVel != 0.0
        || _recoilYawPos != 0.0 || _recoilYawVel != 0.0;

    private bool HasActiveTouchdown() =>
        _tdUpPos != 0.0 || _tdUpVel != 0.0
        || _tdFwdPos != 0.0 || _tdFwdVel != 0.0
        || _tdPitchPos != 0.0 || _tdPitchVel != 0.0
        || _tdRollPos != 0.0 || _tdRollVel != 0.0;

    private void ClearRecoilSprings()
    {
        _recoilFwdPos = 0.0;
        _recoilFwdVel = 0.0;
        _recoilPitchPos = 0.0;
        _recoilPitchVel = 0.0;
        _recoilRightPos = 0.0;
        _recoilRightVel = 0.0;
        _recoilRollPos = 0.0;
        _recoilRollVel = 0.0;
        _recoilYawPos = 0.0;
        _recoilYawVel = 0.0;
    }

    private void ClearTouchdownSprings()
    {
        _tdUpPos = 0.0;
        _tdUpVel = 0.0;
        _tdFwdPos = 0.0;
        _tdFwdVel = 0.0;
        _tdPitchPos = 0.0;
        _tdPitchVel = 0.0;
        _tdRollPos = 0.0;
        _tdRollVel = 0.0;
    }

    private static void StepCriticallyDamped(ref double x, ref double v, double omega, double dt)
    {
        if (x == 0.0 && v == 0.0)
        {
            return;
        }

        double e = Math.Exp(-omega * dt);
        double a = x;
        double b = v + omega * x;
        x = (a + b * dt) * e;
        v = (v - omega * b * dt) * e;

        if (Math.Abs(x) < SpringPosSnapEpsilon && Math.Abs(v) < SpringVelSnapEpsilon)
        {
            x = 0.0;
            v = 0.0;
        }
    }

    private static void StepDampedOscillator(
        ref double x,
        ref double v,
        double omega,
        double zeta,
        double omegaD,
        double dt)
    {
        if (x == 0.0 && v == 0.0)
        {
            return;
        }

        double decay = Math.Exp(-zeta * omega * dt);
        double angle = omegaD * dt;
        double cos = Math.Cos(angle);
        double sin = Math.Sin(angle);

        double c1 = x;
        double c2 = (v + zeta * omega * x) / omegaD;
        x = decay * (c1 * cos + c2 * sin);
        v = decay * ((c2 * omegaD - c1 * zeta * omega) * cos - (c1 * omegaD + c2 * zeta * omega) * sin);

        if (Math.Abs(x) < SpringPosSnapEpsilon && Math.Abs(v) < SpringVelSnapEpsilon)
        {
            x = 0.0;
            v = 0.0;
        }
    }

    private static float ClampFinite(double value, float limit)
    {
        if (!double.IsFinite(value))
        {
            return 0.0f;
        }

        return (float)Math.Clamp(value, -limit, limit);
    }
}
