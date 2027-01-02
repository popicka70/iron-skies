using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Explicit submarine and vessel operational state machine (ADR-0034).</summary>
public enum SubmarineState : byte
{
    Surfaced = 0,
    SnorkelOrPeriscope = 1,
    CrashDiving = 2,
    Submerged = 3,
    Surfacing = 4,
    Sinking = 5,
    Sunk = 6,
}

/// <summary>Caller-supplied helm and diving commands for one deterministic tick.</summary>
public readonly record struct MaritimeControlInput(
    double Throttle,
    double Rudder,
    bool HostileAircraftAlert = false,
    bool RequestPeriscope = false,
    bool RequestDive = false,
    bool RequestSurface = false);

/// <summary>Analytical Kelvin V-wake and surface plume parameters for shader rendering.</summary>
public readonly record struct WakeParams(
    double HalfAngleRad,
    double FroudeNumber,
    double LengthM,
    double WidthScale,
    double Intensity01,
    bool BallastVentFoam,
    bool RisingBubbles);

/// <summary>Compact state snapshot prepared for ADR-0036 Channel 3 replication (20–28 B wire target).</summary>
public readonly record struct MaritimeVesselNetState(
    uint Id,
    double EastM,
    double NorthM,
    double ElevationM,
    double HeadingRad,
    double SpeedMs,
    double DepthM,
    double TrimPitchDeg,
    double ListRollDeg,
    SubmarineState State,
    byte PackedFloodBits,
    byte StatusFlags);

/// <summary>
/// Engine-free, deterministic, zero-allocation maritime vessel and submarine simulator
/// (ADR-0001, ADR-0002, ADR-0007, ADR-0034). Nominal step rate is <c>10 Hz</c> (<c>dt = 0.1 s</c>).
/// Strictly uses <see cref="double"/> and <see cref="DeterministicMath"/>; zero GPU wave readbacks.
/// </summary>
public sealed class MaritimeVesselSim
{
    public const double GravityMs2 = 9.80665;
    public const double NominalStepSeconds = 0.1;
    public const double KelvinHalfAngleRad = 0.3398369094541219; // asin(1/3) ~= 19.4712 deg
    public const double MinCapsizeRollDeg = 110.0;
    public const double MaxCapsizeRollDeg = 165.0;
    public const double MaxPlungePitchDeg = 48.0;
    public const double MaxBreakFoldRad = 0.85; // ~48.7 deg keel break-back fold per hull half

    private readonly MaritimeVesselSpec _spec;
    private readonly MaritimeDamageModel _damage;
    private readonly double _phaseOffsetRad;

    private double _rudderActual;
    private double _diveElapsedSec;
    private double _crashDiveTargetDepthM;
    private double _simTimeSec;
    private double _sinkVerticalOffsetM;
    private double _sinkingElapsedSec;
    private double _sinkStartRollDeg;
    private double _sinkStartPitchDeg;
    private double _capsizeTargetRollDeg;
    private double _plungeTargetPitchDeg;
    private bool _sinkTargetsInitialized;

    public MaritimeVesselSim(
        uint id,
        MaritimeVesselSpec spec,
        double eastMeters,
        double northMeters,
        double headingRad = 0.0,
        ulong seed = 0x517cc1b727220a95UL)
    {
        Id = id;
        _spec = spec ?? throw new ArgumentNullException(nameof(spec));
        _damage = new MaritimeDamageModel(spec, id);
        EastM = eastMeters;
        NorthM = northMeters;
        HeadingRad = WrapAngle(headingRad);
        State = SubmarineState.Surfaced;
        DeckAaaActive = spec.DeckAaaMountIds.Length > 0;
        var rng = new DeterministicRandom(seed ^ id);
        _phaseOffsetRad = rng.NextDouble() * DeterministicMath.TwoPi;
        SnapshotPreviousPose();
    }

    public uint Id { get; }
    public MaritimeVesselSpec Spec => _spec;
    public MaritimeDamageModel Damage => _damage;
    /// <summary>Optional frontline-resolved faction overriding <see cref="MaritimeVesselSpec.Faction"/>.</summary>
    public VesselFaction? RuntimeFaction { get; set; }
    public VesselFaction EffectiveFaction => RuntimeFaction ?? _spec.Faction;

    public double EastM { get; private set; }
    public double NorthM { get; private set; }
    public double WaterSurfaceM { get; private set; }
    public double BedElevationM { get; private set; }
    public double WaterDepthM { get; private set; }
    public double ShoreClearanceM { get; private set; }
    public bool IsInlandWaterway { get; private set; }

    public double ElevationM { get; private set; }
    public double DepthM { get; private set; }
    public double HeadingRad { get; private set; }
    public double SpeedMs { get; private set; }
    public double RudderActual => _rudderActual;
    public double YawRateRadSec { get; private set; }

    public double SwellPitchDeg { get; private set; }
    public double SwellRollDeg { get; private set; }
    public double PitchDeg { get; private set; }
    public double RollDeg { get; private set; }
    public double PrevEastM { get; private set; }
    public double PrevNorthM { get; private set; }
    public double PrevElevationM { get; private set; }
    public double PrevDepthM { get; private set; }
    public double PrevHeadingRad { get; private set; }
    public double PrevRollDeg { get; private set; }
    public double PrevPitchDeg { get; private set; }
    public double KeelClearanceM { get; private set; }
    public bool IsGrounded { get; private set; }
    public bool CanDive { get; private set; }
    public bool EmergencyBlowActive { get; private set; }
    public bool BallastVentActive { get; private set; }
    public bool DeckAaaActive { get; private set; }
    /// <summary>True once a heavy midships hit, mining shock, or magazine/BLEVE breaks the vessel's keel.</summary>
    public bool IsHullBroken => _damage.IsHullBroken;
    /// <summary>Two-half keel break-back fold angle (rad) progressing smoothly while sinking (<c>0..0.85 rad</c>).</summary>
    public double BreakFoldRad { get; private set; }
    public double PrevBreakFoldRad { get; private set; }
    /// <summary>Non-catastrophic oily fire smoke intensity <c>[0, 1]</c>, active when <c>Damage.FireIntensity01 &gt; 0.15</c>.</summary>
    public double FireSmokeIntensity01 => _damage.FireSmokeIntensity01;
    public SubmarineState State { get; private set; }
    public WakeParams Wake { get; private set; }

    public Vec3 WorldPosition => new(EastM, NorthM, ElevationM);

    /// <summary>Consumes the one-shot hull-break trigger latch for Channel 3 <c>EntityEventKind.HullBreak</c> replication.</summary>
    public bool ConsumeHullBreakTriggered() => _damage.ConsumeHullBreakTriggered();

    /// <summary>Applies a replicated <c>EntityEventKind.HullBreak</c> event on a multiplayer client.</summary>
    public void ApplyNetHullBreak()
    {
        _damage.ForceHullBreak();
        SyncSinkingState();
        UpdateDeckAaaFlag();
    }

    public bool CanSubmergeInDepth(double waterDepthM)
    {
        if (_spec.Submarine is not { } sub)
        {
            return false;
        }

        double minDepth = DeterministicMath.Max(MaritimeVesselCatalog.MinimumSubmarineDiveDepthM, sub.MinSafeDiveDepthM);
        return waterDepthM >= minDepth && !_damage.CannotDive && !_damage.IsSinking && State != SubmarineState.Sunk;
    }

    public bool ApplyProjectileHit(in MaritimeProjectileHit hit) =>
        ApplyDetailedProjectileHit(in hit).Applied;

    public MaritimeHitResult ApplyDetailedProjectileHit(in MaritimeProjectileHit hit)
    {
        MaritimeHitResult result = _damage.ApplyDetailedProjectileHit(hit, DepthM, WorldPosition);
        if (_damage.CannotDive && _spec.IsSubmarine && IsBelowSurfaceState(State))
        {
            BeginEmergencyBlow();
        }

        SyncSinkingState();
        UpdateDeckAaaFlag();
        return result;
    }

    public bool ApplyUnderwaterShock(in MaritimeBlastShock shock)
    {
        bool applied = _damage.ApplyUnderwaterShock(shock, WorldPosition, HeadingRad, DepthM);
        if (_damage.CannotDive && _spec.IsSubmarine && IsBelowSurfaceState(State))
        {
            BeginEmergencyBlow();
        }

        SyncSinkingState();
        UpdateDeckAaaFlag();
        return applied;
    }

    /// <summary>Advances physics using a <see cref="WeatherPreset"/> surface wind (zero GPU readback).</summary>
    public void Step(
        in MaritimeControlInput input,
        INavigableWaterQuery waterQuery,
        WeatherPreset? weather,
        double dt)
    {
        double windSpeedMs = weather?.SurfaceWindSpeedMs ?? 0.0;
        double windFromDeg = weather?.SurfaceWindDirectionDeg ?? 0.0;
        Step(input, waterQuery, windSpeedMs, windFromDeg, dt);
    }

    /// <summary>Advances physics by <paramref name="dt"/> seconds with zero heap allocations.</summary>
    public void Step(
        in MaritimeControlInput input,
        INavigableWaterQuery waterQuery,
        double windSpeedMs,
        double windFromDeg,
        double dt)
    {
        if (dt <= 0.0)
        {
            return;
        }

        SnapshotPreviousPose();
        _simTimeSec += dt;
        waterQuery.SampleWater(EastM, NorthM, out WaterSample water);
        WaterSurfaceM = water.SurfaceElevationM;
        BedElevationM = water.BedElevationM;
        WaterDepthM = water.WaterDepthM;
        ShoreClearanceM = water.ShoreClearanceM;
        IsInlandWaterway = water.IsInlandWaterway;

        CanDive = _spec.IsSubmarine && CanSubmergeInDepth(WaterDepthM);
        SyncSinkingState();

        double subPitchDeg = 0.0;
        if (State == SubmarineState.Sunk)
        {
            _damage.MarkSunk();
            SpeedMs = 0.0;
            YawRateRadSec = 0.0;
            BallastVentActive = false;
            EmergencyBlowActive = false;
            DeckAaaActive = false;
            SwellPitchDeg = 0.0;
            SwellRollDeg = 0.0;
            Wake = default;
            _damage.Step(dt, WorldPosition);
            return;
        }

        if (State == SubmarineState.Sinking)
        {
            StepSinking(dt, water);
            return;
        }

        // Advance submarine diving state machine before speed/pitch evaluation.
        if (_spec.Submarine is { } sub)
        {
            subPitchDeg = StepSubmarineState(input, sub, water.IsWater, WaterDepthM, dt);
        }

        // Check keel clearance and inland-waterway permissions.
        double effectiveDraft = _spec.DraftM + _damage.ExtraDraftM + DepthM;
        KeelClearanceM = water.IsWater ? WaterDepthM - effectiveDraft : -effectiveDraft;
        bool disallowedInland = water.IsInlandWaterway && !_spec.InlandAllowed;
        IsGrounded = !water.IsWater || KeelClearanceM < 0.0 || disallowedInland;

        StepManeuvering(input, waterQuery, water, dt);
        _damage.Step(dt, WorldPosition);
        SyncSinkingState();
        if (_damage.CannotDive && _spec.IsSubmarine && IsBelowSurfaceState(State))
        {
            BeginEmergencyBlow();
        }

        UpdateDeckAaaFlag();
        StepSwell(windSpeedMs, windFromDeg, water.IsInlandWaterway);

        PitchDeg = DeterministicMath.Clamp(SwellPitchDeg + _damage.TrimPitchDeg + subPitchDeg, -35.0, 35.0);
        RollDeg = DeterministicMath.Clamp(SwellRollDeg + _damage.ListRollDeg, -45.0, 45.0);
        ElevationM = WaterSurfaceM - DepthM - _damage.ExtraDraftM;

        UpdateWake();
    }

    /// <summary>
    /// Interpolates smoothly between the previous and current deterministic step poses for
    /// high-refresh-rate rendering (60+ FPS over 10 Hz physics). Zero heap allocations.
    /// </summary>
    public void GetInterpolatedPose(
        double alpha,
        out double eastM,
        out double northM,
        out double elevM,
        out double depthM,
        out double headingRad,
        out double rollDeg,
        out double pitchDeg)
    {
        double t = DeterministicMath.Clamp(alpha, 0.0, 1.0);
        eastM = PrevEastM + (EastM - PrevEastM) * t;
        northM = PrevNorthM + (NorthM - PrevNorthM) * t;
        elevM = PrevElevationM + (ElevationM - PrevElevationM) * t;
        depthM = PrevDepthM + (DepthM - PrevDepthM) * t;
        double deltaHdg = WrapAngle(HeadingRad - PrevHeadingRad);
        headingRad = WrapAngle(PrevHeadingRad + deltaHdg * t);
        rollDeg = PrevRollDeg + (RollDeg - PrevRollDeg) * t;
        pitchDeg = PrevPitchDeg + (PitchDeg - PrevPitchDeg) * t;
    }

    private void SnapshotPreviousPose()
    {
        PrevEastM = EastM;
        PrevNorthM = NorthM;
        PrevElevationM = ElevationM;
        PrevDepthM = DepthM;
        PrevHeadingRad = HeadingRad;
        PrevRollDeg = RollDeg;
        PrevPitchDeg = PitchDeg;
        PrevBreakFoldRad = BreakFoldRad;
    }

    public MaritimeVesselNetState GetNetState()
    {
        byte flags = 0;
        if (IsGrounded) flags |= 1 << 0;
        if (_damage.FireIntensity01 > 0.05) flags |= 1 << 1;
        if (_damage.OilSlickActive) flags |= 1 << 2;
        if (_damage.OilSlickIgnited) flags |= 1 << 3;
        if (BallastVentActive) flags |= 1 << 4;
        if (EmergencyBlowActive) flags |= 1 << 5;
        if (_damage.CannotDive) flags |= 1 << 6;
        if (_damage.RisingOilAndBubblesActive) flags |= 1 << 7;

        return new MaritimeVesselNetState(
            Id,
            EastM,
            NorthM,
            ElevationM,
            HeadingRad,
            SpeedMs,
            DepthM,
            PitchDeg,
            RollDeg,
            State,
            _damage.PackFloodSummaryByte(),
            flags);
    }

    public ulong StateHash()
    {
        ulong hash = 14695981039346656037UL;
        hash ^= Id;
        hash *= 1099511628211UL;
        hash = MixDouble(hash, EastM);
        hash = MixDouble(hash, NorthM);
        hash = MixDouble(hash, ElevationM);
        hash = MixDouble(hash, DepthM);
        hash = MixDouble(hash, HeadingRad);
        hash = MixDouble(hash, SpeedMs);
        hash = MixDouble(hash, _rudderActual);
        hash = MixDouble(hash, YawRateRadSec);
        hash = MixDouble(hash, PitchDeg);
        hash = MixDouble(hash, RollDeg);
        hash = MixDouble(hash, SwellPitchDeg);
        hash = MixDouble(hash, SwellRollDeg);
        hash = MixDouble(hash, _diveElapsedSec);
        hash = MixDouble(hash, _sinkVerticalOffsetM);
        hash = MixDouble(hash, _sinkingElapsedSec);
        hash = MixDouble(hash, BreakFoldRad);
        hash = MixByte(hash, (byte)State);
        hash = MixByte(hash, IsGrounded ? (byte)1 : (byte)0);
        hash = MixByte(hash, CanDive ? (byte)1 : (byte)0);
        hash = MixByte(hash, EmergencyBlowActive ? (byte)1 : (byte)0);
        hash = MixByte(hash, BallastVentActive ? (byte)1 : (byte)0);
        hash = MixByte(hash, DeckAaaActive ? (byte)1 : (byte)0);
        return _damage.MixStateHash(hash);
    }

    private double StepSubmarineState(
        in MaritimeControlInput input, SubmarineSpec sub, bool isWater, double waterDepthM, double dt)
    {
        double minSafeDepth = DeterministicMath.Max(MaritimeVesselCatalog.MinimumSubmarineDiveDepthM, sub.MinSafeDiveDepthM);
        bool shallowWater = !isWater || waterDepthM < minSafeDepth;
        bool forcedSurface = _damage.CannotDive || shallowWater;

        if (forcedSurface && IsBelowSurfaceState(State))
        {
            if (_damage.CannotDive)
            {
                BeginEmergencyBlow();
            }
            else
            {
                State = SubmarineState.Surfacing;
                EmergencyBlowActive = false;
                BallastVentActive = true;
            }
        }

        switch (State)
        {
            case SubmarineState.Surfaced:
                DepthM = 0.0;
                BallastVentActive = false;
                EmergencyBlowActive = false;
                _diveElapsedSec = 0.0;
                if (!forcedSurface && (input.HostileAircraftAlert || input.RequestDive))
                {
                    BeginCrashDive(sub, waterDepthM);
                    return sub.CrashDivePitchDeg * 0.25;
                }

                if (!forcedSurface && input.RequestPeriscope)
                {
                    State = SubmarineState.SnorkelOrPeriscope;
                }

                return 0.0;

            case SubmarineState.SnorkelOrPeriscope:
                BallastVentActive = false;
                EmergencyBlowActive = false;
                if (!forcedSurface && (input.HostileAircraftAlert || input.RequestDive))
                {
                    BeginCrashDive(sub, waterDepthM);
                    return sub.CrashDivePitchDeg * 0.35;
                }

                if (input.RequestSurface)
                {
                    State = SubmarineState.Surfacing;
                    return 5.0;
                }

                double targetPeri = DeterministicMath.Min(sub.PeriscopeDepthM, waterDepthM - 5.0);
                DepthM = MoveTowards(DepthM, DeterministicMath.Max(0.0, targetPeri), sub.NormalDiveRateMs * dt);
                return DepthM < targetPeri - 0.2 ? -6.0 : 0.0;

            case SubmarineState.CrashDiving:
            {
                BallastVentActive = true;
                EmergencyBlowActive = false;
                _diveElapsedSec += dt;
                double frac = DeterministicMath.Clamp(_diveElapsedSec / sub.CrashDiveDurationSec, 0.0, 1.0);
                double targetDepth = DeterministicMath.Clamp(_crashDiveTargetDepthM, sub.PeriscopeDepthM, sub.MaxOperatingDepthM);
                double desiredDepth = targetDepth * frac;
                double minRate = DeterministicMath.Max(sub.NormalDiveRateMs, targetDepth / sub.CrashDiveDurationSec);
                DepthM = MoveTowards(DepthM, desiredDepth, minRate * dt);
                if (DepthM > waterDepthM - 3.0)
                {
                    DepthM = DeterministicMath.Max(0.0, waterDepthM - 3.0);
                }

                double pitchEnvelope = frac < 0.8 ? 1.0 : (1.0 - (frac - 0.8) / 0.2);
                double pitch = sub.CrashDivePitchDeg * DeterministicMath.Clamp(pitchEnvelope, 0.15, 1.0);
                if (_diveElapsedSec >= sub.CrashDiveDurationSec && DepthM >= sub.PeriscopeDepthM)
                {
                    State = SubmarineState.Submerged;
                    BallastVentActive = false;
                }

                return pitch;
            }

            case SubmarineState.Submerged:
                BallastVentActive = false;
                EmergencyBlowActive = false;
                if (input.RequestSurface)
                {
                    State = SubmarineState.Surfacing;
                    return 6.0;
                }

                if (input.RequestPeriscope && !input.HostileAircraftAlert)
                {
                    double pDepth = DeterministicMath.Min(sub.PeriscopeDepthM, waterDepthM - 5.0);
                    DepthM = MoveTowards(DepthM, DeterministicMath.Max(0.0, pDepth), sub.NormalDiveRateMs * dt);
                    if (DeterministicMath.Abs(DepthM - pDepth) <= 0.25)
                    {
                        State = SubmarineState.SnorkelOrPeriscope;
                    }

                    return 4.0;
                }

                double holdDepth = DeterministicMath.Clamp(_crashDiveTargetDepthM, sub.PeriscopeDepthM, DeterministicMath.Max(sub.PeriscopeDepthM, waterDepthM - 5.0));
                DepthM = MoveTowards(DepthM, holdDepth, sub.NormalDiveRateMs * dt);
                return 0.0;

            case SubmarineState.Surfacing:
            {
                double rate = EmergencyBlowActive ? sub.EmergencyBlowRateMs : sub.SurfaceRateMs;
                BallastVentActive = EmergencyBlowActive;
                DepthM = MoveTowards(DepthM, 0.0, rate * dt);
                if (DepthM <= 0.01)
                {
                    DepthM = 0.0;
                    State = SubmarineState.Surfaced;
                    EmergencyBlowActive = false;
                    BallastVentActive = false;
                    _diveElapsedSec = 0.0;
                    return 0.0;
                }

                return EmergencyBlowActive ? 12.0 : 6.0;
            }

            default:
                return 0.0;
        }
    }

    private void BeginCrashDive(SubmarineSpec sub, double waterDepthM)
    {
        State = SubmarineState.CrashDiving;
        _diveElapsedSec = 0.0;
        double safeCeiling = DeterministicMath.Max(sub.PeriscopeDepthM, waterDepthM - 5.0);
        _crashDiveTargetDepthM = DeterministicMath.Min(sub.PatrolDepthM, safeCeiling);
        BallastVentActive = true;
        EmergencyBlowActive = false;
        DeckAaaActive = false;
    }

    private void BeginEmergencyBlow()
    {
        State = SubmarineState.Surfacing;
        EmergencyBlowActive = true;
        BallastVentActive = true;
        DeckAaaActive = false;
    }

    private void StepManeuvering(
        in MaritimeControlInput input, INavigableWaterQuery waterQuery, in WaterSample currentWater, double dt)
    {
        double throttle = DeterministicMath.Clamp(input.Throttle, -1.0, 1.0);
        double rudderCmd = _damage.RudderJammed
            ? _damage.JammedRudderAngle
            : DeterministicMath.Clamp(input.Rudder, -1.0, 1.0);

        double maxAhead = _spec.MaxSpeedMs;
        if (_spec.IsSubmarine && State == SubmarineState.Submerged)
        {
            maxAhead = _spec.SubmergedSpeedMs;
        }

        double propFactor = _damage.PropulsionAuthority01 * (1.0 - 0.55 * _damage.TotalFlood01);
        double effectiveAhead = maxAhead * DeterministicMath.Clamp(propFactor, 0.0, 1.0);
        double effectiveReverse = _spec.MaxReverseSpeedMs * DeterministicMath.Clamp(propFactor, 0.0, 1.0);
        double targetSpeed = throttle >= 0.0 ? throttle * effectiveAhead : throttle * effectiveReverse;

        if (IsGrounded)
        {
            // Grounded hull stops smoothly unless backing clear into deeper water.
            targetSpeed = throttle < 0.0 ? throttle * effectiveReverse * 0.35 : 0.0;
        }

        double deltaV = targetSpeed - SpeedMs;
        bool accelerating = deltaV * SpeedMs >= 0.0
            && DeterministicMath.Abs(targetSpeed) > DeterministicMath.Abs(SpeedMs);
        double accelLimit = accelerating ? _spec.AccelMs2 : _spec.DecelMs2;
        double dv = DeterministicMath.Clamp(deltaV, -accelLimit * dt, accelLimit * dt);
        if (!accelerating && DeterministicMath.Abs(targetSpeed) < DeterministicMath.Abs(SpeedMs))
        {
            double dragStep = 0.015 * DeterministicMath.Abs(SpeedMs) * DeterministicMath.Abs(SpeedMs) * dt * 0.1;
            double decelMag = DeterministicMath.Clamp(accelLimit * dt + dragStep, 0.0, DeterministicMath.Abs(deltaV));
            dv = DeterministicMath.Sign(deltaV) * decelMag;
        }
        SpeedMs = SpeedMs + dv;
        if (DeterministicMath.Abs(targetSpeed) < 0.001 && DeterministicMath.Abs(SpeedMs) < 0.02)
        {
            SpeedMs = 0.0;
        }

        // Smooth rudder actuator rate scales inversely with hull length.
        double rudderRate = DeterministicMath.Clamp(0.42 / DeterministicMath.Max(0.4, _spec.LengthM / 80.0), 0.12, 0.55);
        _rudderActual = MoveTowards(_rudderActual, rudderCmd, rudderRate * dt);

        double turnRadius = DeterministicMath.Max(5.0, 0.5 * _spec.TurningCircleDiameterM);
        YawRateRadSec = IsGrounded && DeterministicMath.Abs(SpeedMs) < 0.05
            ? 0.0
            : (_rudderActual * _damage.RudderAuthority01 * SpeedMs) / turnRadius;
        HeadingRad = WrapAngle(HeadingRad + YawRateRadSec * dt);

        double nextEast = EastM + SpeedMs * DeterministicMath.Sin(HeadingRad) * dt;
        double nextNorth = NorthM + SpeedMs * DeterministicMath.Cos(HeadingRad) * dt;

        waterQuery.SampleWater(nextEast, nextNorth, out WaterSample nextWater);
        double nextEffectiveDraft = _spec.DraftM + _damage.ExtraDraftM + DepthM;
        bool nextDisallowedInland = nextWater.IsInlandWaterway && !_spec.InlandAllowed;
        bool nextBlocked = !nextWater.IsWater || nextWater.WaterDepthM < nextEffectiveDraft || nextDisallowedInland;

        if (nextBlocked && currentWater.IsWater && SpeedMs > 0.0)
        {
            IsGrounded = true;
            SpeedMs = 0.0;
            YawRateRadSec = 0.0;
            return;
        }

        EastM = nextEast;
        NorthM = nextNorth;
    }

    private void StepSinking(double dt, in WaterSample water)
    {
        if (!_sinkTargetsInitialized)
        {
            InitializeSinkingTargets();
        }

        DeckAaaActive = false;
        BallastVentActive = false;
        EmergencyBlowActive = false;
        SpeedMs = MoveTowards(SpeedMs, 0.0, _spec.DecelMs2 * 1.6 * dt);
        YawRateRadSec = 0.0;
        EastM += SpeedMs * DeterministicMath.Sin(HeadingRad) * dt;
        NorthM += SpeedMs * DeterministicMath.Cos(HeadingRad) * dt;

        _damage.Step(dt, WorldPosition);
        _sinkingElapsedSec += dt;

        // Drive capsize (±110°..±165°) and bow/stern plunge (±48°) across the visible surface submergence window.
        double submergeSpan = DeterministicMath.Max(6.0, _spec.FreeboardM + _spec.DraftM + 6.0);
        double sinkRate;
        if (_damage.IsHullBroken)
        {
            // Catastrophic keel-break plunge: ~5-8 s surface capsize/fold, then rapid settling.
            sinkRate = _sinkVerticalOffsetM < submergeSpan
                ? (1.8 + _damage.TotalFlood01 * 1.8)
                : 4.5;
        }
        else
        {
            // Realistic intact-keel flooding sink: 45-180 s on surface scaled by displacement.
            double dispScale = DeterministicMath.Clamp(
                DeterministicMath.Sqrt(1000.0 / DeterministicMath.Max(150.0, _spec.DisplacementTonnes)),
                0.30,
                1.45);
            double surfaceRate = DeterministicMath.Clamp(
                (submergeSpan / (55.0 / dispScale)) * (0.65 + 0.70 * _damage.TotalFlood01),
                0.12,
                1.40);
            sinkRate = _sinkVerticalOffsetM < submergeSpan ? surfaceRate : 2.8;
        }

        _sinkVerticalOffsetM += sinkRate * dt;
        double capsizeFrac = DeterministicMath.Clamp(_sinkVerticalOffsetM / submergeSpan, 0.0, 1.0);
        double ease = capsizeFrac * capsizeFrac * (3.0 - 2.0 * capsizeFrac);
        PitchDeg = DeterministicMath.Clamp(
            DeterministicMath.Lerp(_sinkStartPitchDeg, _plungeTargetPitchDeg, ease),
            -MaxPlungePitchDeg,
            MaxPlungePitchDeg);
        RollDeg = DeterministicMath.Clamp(
            DeterministicMath.Lerp(_sinkStartRollDeg, _capsizeTargetRollDeg, ease),
            -MaxCapsizeRollDeg,
            MaxCapsizeRollDeg);
        SwellPitchDeg = 0.0;
        SwellRollDeg = 0.0;

        if (_damage.IsHullBroken)
        {
            BreakFoldRad = MoveTowards(BreakFoldRad, MaxBreakFoldRad, 0.22 * dt);
        }

        ElevationM = water.SurfaceElevationM - DepthM - _damage.ExtraDraftM - _sinkVerticalOffsetM;
        double sunkLimit = DeterministicMath.Max(water.WaterDepthM, _spec.FreeboardM + _spec.DraftM + 6.0);
        if (_sinkVerticalOffsetM >= sunkLimit || ElevationM <= water.BedElevationM)
        {
            ElevationM = DeterministicMath.Max(water.BedElevationM, water.SurfaceElevationM - sunkLimit);
            State = SubmarineState.Sunk;
            _damage.MarkSunk();
            SpeedMs = 0.0;
            Wake = default;
            return;
        }

        UpdateWake();
    }

    private void InitializeSinkingTargets()
    {
        _sinkTargetsInitialized = true;
        _sinkStartRollDeg = RollDeg;
        _sinkStartPitchDeg = PitchDeg;

        double u = DeterministicMath.Clamp(_phaseOffsetRad / DeterministicMath.TwoPi, 0.0, 1.0);
        double rollSign = DeterministicMath.Abs(_damage.ListRollDeg) >= 0.5
            ? (_damage.ListRollDeg >= 0.0 ? 1.0 : -1.0)
            : ((Id & 1u) == 0u ? 1.0 : -1.0);
        double listBias = DeterministicMath.Clamp(DeterministicMath.Abs(_damage.ListRollDeg) / 45.0, 0.0, 1.0);
        double capsizeMag = DeterministicMath.Clamp(
            MinCapsizeRollDeg + (MaxCapsizeRollDeg - MinCapsizeRollDeg) * (0.25 + 0.45 * listBias + 0.30 * u),
            MinCapsizeRollDeg,
            MaxCapsizeRollDeg);
        _capsizeTargetRollDeg = rollSign * capsizeMag;

        double trimSign = DeterministicMath.Abs(_damage.TrimPitchDeg) >= 0.5
            ? (_damage.TrimPitchDeg >= 0.0 ? 1.0 : -1.0)
            : -1.0; // Default bow-first plunge
        double trimBias = DeterministicMath.Clamp(DeterministicMath.Abs(_damage.TrimPitchDeg) / 24.0, 0.0, 1.0);
        double plungeMag = _damage.IsHullBroken
            ? DeterministicMath.Clamp(36.0 + 12.0 * u, 36.0, MaxPlungePitchDeg)
            : DeterministicMath.Clamp(26.0 + 18.0 * trimBias + 4.0 * u, 24.0, MaxPlungePitchDeg);
        _plungeTargetPitchDeg = trimSign * plungeMag;
    }

    private void StepSwell(double windSpeedMs, double windFromDeg, bool isInland)
    {
        double u = DeterministicMath.Clamp(double.IsFinite(windSpeedMs) ? windSpeedMs : 0.0, 0.0, 40.0);
        if (u <= 0.01)
        {
            SwellPitchDeg = 0.0;
            SwellRollDeg = 0.0;
            return;
        }

        double sigHeightM = DeterministicMath.Min(6.5, 0.0246 * u * u);
        if (isInland)
        {
            sigHeightM *= 0.15;
        }

        double lengthAtten = DeterministicMath.Exp(-_spec.LengthM / 260.0);
        double depthAtten = DeterministicMath.Exp(-DepthM / 12.0);
        double ampScale = sigHeightM * lengthAtten * depthAtten;

        double waveHeadingRad = (windFromDeg + 180.0) * DeterministicMath.DegToRad;
        double relHeading = waveHeadingRad - HeadingRad;
        double beamFactor = DeterministicMath.Abs(DeterministicMath.Sin(relHeading));
        double bowFactor = DeterministicMath.Abs(DeterministicMath.Cos(relHeading));

        double rollOmega = DeterministicMath.TwoPi / DeterministicMath.Max(2.0, _spec.NaturalRollPeriodSec);
        double pitchOmega = DeterministicMath.TwoPi / DeterministicMath.Max(2.0, _spec.NaturalPitchPeriodSec);

        double rollWave = DeterministicMath.Sin(_simTimeSec * rollOmega + _phaseOffsetRad)
            + 0.35 * DeterministicMath.Sin(_simTimeSec * rollOmega * 1.37 + _phaseOffsetRad * 1.9);
        double pitchWave = DeterministicMath.Cos(_simTimeSec * pitchOmega + _phaseOffsetRad * 0.7)
            + 0.30 * DeterministicMath.Cos(_simTimeSec * pitchOmega * 1.29 + _phaseOffsetRad * 2.1);

        SwellRollDeg = rollWave * ampScale * (0.45 + 0.85 * beamFactor) * 3.1;
        SwellPitchDeg = pitchWave * ampScale * (0.35 + 0.75 * bowFactor) * 1.8;
    }

    private void UpdateWake()
    {
        double absSpeed = DeterministicMath.Abs(SpeedMs);
        double froude = absSpeed / DeterministicMath.Sqrt(GravityMs2 * _spec.LengthM);
        double surfaceVis = DepthM > 4.0 ? 0.0 : DeterministicMath.Clamp(1.0 - DepthM / 4.0, 0.0, 1.0);
        double intensity = DeterministicMath.Clamp(absSpeed / DeterministicMath.Max(0.5, _spec.MaxSpeedMs), 0.0, 1.0)
            * surfaceVis;
        double wakeLength = DeterministicMath.Clamp(absSpeed * 18.0, 0.0, 450.0) * surfaceVis;
        double widthScale = DeterministicMath.Clamp(0.6 + froude * 1.4, 0.6, 2.2);

        Wake = new WakeParams(
            KelvinHalfAngleRad,
            froude,
            wakeLength,
            widthScale,
            intensity,
            BallastVentActive,
            _damage.RisingOilAndBubblesActive);
    }

    private void SyncSinkingState()
    {
        if (_damage.IsSinking && State != SubmarineState.Sinking && State != SubmarineState.Sunk)
        {
            State = SubmarineState.Sinking;
            DeckAaaActive = false;
            InitializeSinkingTargets();
        }
    }

    private void UpdateDeckAaaFlag()
    {
        bool surfaced = State == SubmarineState.Surfaced;
        DeckAaaActive = surfaced && !_damage.DeckArmamentSilenced && !_damage.IsSinking;
    }

    private static bool IsBelowSurfaceState(SubmarineState state) =>
        state == SubmarineState.SnorkelOrPeriscope
        || state == SubmarineState.CrashDiving
        || state == SubmarineState.Submerged;

    private static double MoveTowards(double current, double target, double maxDelta)
    {
        if (target > current)
        {
            return DeterministicMath.Min(target, current + maxDelta);
        }

        return DeterministicMath.Max(target, current - maxDelta);
    }

    private static double WrapAngle(double rad)
    {
        double wrapped = rad - DeterministicMath.TwoPi * DeterministicMath.Floor(rad / DeterministicMath.TwoPi + 0.5);
        return wrapped;
    }

    private static ulong MixDouble(ulong hash, double value)
    {
        ulong bits = (ulong)BitConverter.DoubleToInt64Bits(value == 0.0 ? 0.0 : value);
        hash ^= bits;
        return hash * 1099511628211UL;
    }

    private static ulong MixByte(ulong hash, byte value)
    {
        hash ^= value;
        return hash * 1099511628211UL;
    }
}
