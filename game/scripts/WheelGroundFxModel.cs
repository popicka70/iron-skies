using System;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Surface classification for visual wheel-ground contact effects.
/// Pure data; never influences ground height, rolling friction, or physics.
/// </summary>
public enum GroundSurfaceKind : byte
{
    PavedConcrete = 0,
    PavedTarmac = 1,
    UnpavedPsp = 2,
    UnpavedGrass = 3,
    DesertSand = 4,
}

/// <summary>
/// Particle visual kind written into <c>wheel_ground_fx.gdshader</c> via
/// <c>INSTANCE_CUSTOM.g</c> (<c>0 = tire smoke</c>, <c>1 = wet spray</c>,
/// <c>2 = warm earth/sand dust</c>).
/// </summary>
public enum WheelPuffKind : byte
{
    TireSmoke = 0,
    WetSpray = 1,
    EarthDust = 2,
}

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model governing fleet-wide visual
/// runway touchdown tire smoke, wet runway wheel spray plumes, and dry unpaved/PSP/desert
/// propwash and tire dust across all 26 flyable aircraft.
/// </summary>
public static class WheelGroundFxModel
{
    public const float TouchdownMinSpeedMs = 18.0f;
    public const float WetSprayMinSpeedMs = 10.0f;
    public const float UnpavedTireDustMinSpeedMs = 8.0f;
    public const float StationaryMaxSpeedMs = 6.0f;
    public const float StationaryMaxThrottle = 0.35f;
    public const float PrecipitationThreshold = 0.05f;
    public const float MinGearPosition = 0.65f;
    public const float MaxGroundAglMeters = 6.0f;
    public const float MinAirborneForTouchdownSeconds = 0.55f;
    public const float TouchdownCooldownSeconds = 1.25f;
    public const float TouchdownSpinupDurationSeconds = 0.35f;
    public const float TouchdownLifetimeMinSeconds = 1.50f;
    public const float TouchdownLifetimeMaxSeconds = 2.20f;

    /// <summary>Per-frame sanitized inputs for <see cref="Step"/>.</summary>
    public readonly record struct WheelGroundFxInput(
        bool OnGround,
        float GroundSpeedMs,
        float SinkRateMs,
        float AltitudeAglMeters,
        float GearPosition,
        float Throttle,
        float PropellerRpmNorm,
        float RainIntensity,
        float SnowIntensity,
        GroundSurfaceKind Surface,
        float AirframeScale,
        bool IsJet,
        bool GalleryMode,
        float DeltaSeconds);

    /// <summary>Mutable value-type state carried per aircraft visual (zero heap allocations).</summary>
    public struct WheelGroundFxState
    {
        public bool Initialized;
        public bool PrevOnGround;
        public float AirborneSeconds;
        public float CooldownSeconds;
        public float SpinupRemainingSeconds;
        public float SpinupIntensity;

        public void Reset()
        {
            Initialized = false;
            PrevOnGround = false;
            AirborneSeconds = 0.0f;
            CooldownSeconds = 0.0f;
            SpinupRemainingSeconds = 0.0f;
            SpinupIntensity = 0.0f;
        }
    }

    /// <summary>Dry touchdown tire smoke burst parameters for main-wheel contact patches.</summary>
    public readonly record struct TouchdownBurst(
        bool Triggered,
        bool SpinupActive,
        int ImmediatePuffsPerMainWheel,
        float SpinupRatePerMainWheel,
        float Intensity,
        float StartScaleMeters,
        float EndScaleMeters,
        float LifetimeSeconds,
        float Opacity,
        float AftSpeedMetersPerSec,
        float UpSpeedMetersPerSec,
        float OutwardSpreadMetersPerSec)
    {
        public static readonly TouchdownBurst None = default;
    }

    /// <summary>Continuous ground-roll emission parameters (wet spray or dry unpaved dust).</summary>
    public readonly record struct GroundRollEmission(
        bool Active,
        WheelPuffKind Kind,
        float MainWheelRatePerSec,
        float TailWheelRatePerSec,
        float PropwashRatePerSec,
        float Intensity,
        float StartScaleMeters,
        float EndScaleMeters,
        float LifetimeSeconds,
        float Opacity,
        float AftSpeedMetersPerSec,
        float UpSpeedMetersPerSec,
        float SpreadMetersPerSec,
        float WarmthTint,
        float KindWeightTireSmoke,
        float KindWeightWetSpray,
        float KindWeightEarthDust)
    {
        public static readonly GroundRollEmission None = default;
    }

    /// <summary>Combined deterministic output for one visual update frame.</summary>
    public readonly record struct WheelGroundFxStep(
        TouchdownBurst Touchdown,
        GroundRollEmission Roll)
    {
        public static readonly WheelGroundFxStep None = new(TouchdownBurst.None, GroundRollEmission.None);
        public bool AnyEmission => Touchdown.Triggered || Touchdown.SpinupActive || Roll.Active;
    }

    /// <summary>
    /// Maps an airfield profile ID and surface type into a <see cref="GroundSurfaceKind"/>.
    /// Off-airfield terrain defaults to unpaved grass/earth (or desert sand when a desert
    /// profile is active).
    /// </summary>
    public static GroundSurfaceKind ClassifySurface(
        string? profileId, AirfieldSurfaceType surfaceType, bool onAirfield)
    {
        if (!string.IsNullOrEmpty(profileId)
            && profileId.IndexOf("desert", StringComparison.OrdinalIgnoreCase) >= 0)
        {
            return GroundSurfaceKind.DesertSand;
        }

        if (!onAirfield)
        {
            return GroundSurfaceKind.UnpavedGrass;
        }

        return surfaceType switch
        {
            AirfieldSurfaceType.Concrete => GroundSurfaceKind.PavedConcrete,
            AirfieldSurfaceType.Tarmac => GroundSurfaceKind.PavedTarmac,
            AirfieldSurfaceType.SommerfeldTrack => GroundSurfaceKind.UnpavedPsp,
            AirfieldSurfaceType.Grass => GroundSurfaceKind.UnpavedGrass,
            AirfieldSurfaceType.DesertSand => GroundSurfaceKind.DesertSand,
            AirfieldSurfaceType.CrushedLimestone => GroundSurfaceKind.UnpavedPsp,
            AirfieldSurfaceType.CompactedEarth => GroundSurfaceKind.UnpavedGrass,
            AirfieldSurfaceType.WinterSnow => GroundSurfaceKind.UnpavedGrass,
            _ => GroundSurfaceKind.UnpavedPsp,
        };
    }

    /// <summary>
    /// Derives a bounded visual puff scale multiplier from airframe wingspan so fighters
    /// (Spitfire ~11.2 m -> 1.0x), twin-engine types (~1.25x), and four-engine heavies
    /// (B-17G/Lancaster ~1.65x) produce proportionate plumes.
    /// </summary>
    public static float ComputeAirframeScale(float wingSpanMeters)
    {
        float span = SanitizePositive(wingSpanMeters, 11.2f);
        float raw = 0.65f + 0.35f * (span / 11.2f);
        return Math.Clamp(raw, 0.80f, 1.95f);
    }

    /// <summary>Returns true for unpaved strips where dry tire/propwash dust can rise.</summary>
    public static bool IsUnpavedSurface(GroundSurfaceKind surface) =>
        surface == GroundSurfaceKind.UnpavedPsp
        || surface == GroundSurfaceKind.UnpavedGrass
        || surface == GroundSurfaceKind.DesertSand;

    /// <summary>
    /// Advances per-aircraft ground-FX state by one frame and computes deterministic,
    /// zero-allocation touchdown smoke, wet spray, and unpaved dust emissions.
    /// </summary>
    public static WheelGroundFxStep Step(ref WheelGroundFxState state, in WheelGroundFxInput input)
    {
        if (input.GalleryMode)
        {
            state.SpinupRemainingSeconds = 0.0f;
            state.SpinupIntensity = 0.0f;
            return WheelGroundFxStep.None;
        }

        float dt = SanitizeDelta(input.DeltaSeconds);
        float speed = SanitizeNonNegative(input.GroundSpeedMs);
        float sinkRate = SanitizeNonNegative(input.SinkRateMs);
        float agl = SanitizeNonNegative(input.AltitudeAglMeters);
        float gear = SanitizeUnit(input.GearPosition);
        float throttle = SanitizeUnit(input.Throttle);
        float rpmNorm = SanitizeUnit(input.PropellerRpmNorm);
        float rain = SanitizeUnit(input.RainIntensity);
        float snow = SanitizeUnit(input.SnowIntensity);
        float scale = Math.Clamp(SanitizePositive(input.AirframeScale, 1.0f), 0.75f, 2.20f);

        // First-frame bootstrap: aircraft starting on the ground do not fire a bogus
        // touchdown burst; aircraft starting airborne are immediately armed to smoke on landing.
        if (!state.Initialized)
        {
            state.Initialized = true;
            state.PrevOnGround = input.OnGround;
            state.AirborneSeconds = input.OnGround ? 0.0f : 1.0f;
            state.CooldownSeconds = 0.0f;
            state.SpinupRemainingSeconds = 0.0f;
            state.SpinupIntensity = 0.0f;
            if (!input.OnGround)
            {
                return WheelGroundFxStep.None;
            }
        }

        if (state.CooldownSeconds > 0.0f)
        {
            state.CooldownSeconds = Math.Max(0.0f, state.CooldownSeconds - dt);
        }

        bool isWetRain = rain > PrecipitationThreshold;
        bool isSnowing = snow > PrecipitationThreshold;
        bool dryClear = !isWetRain && !isSnowing;

        bool gearDeployed = gear >= MinGearPosition;
        bool groundContactValid = input.OnGround && gearDeployed && agl <= MaxGroundAglMeters;

        if (!groundContactValid)
        {
            // Strictly zero emission when airborne or gear retracted; accumulate airborne
            // duration so the next landing contact triggers a crisp touchdown burst.
            if (!input.OnGround)
            {
                state.AirborneSeconds = Math.Min(state.AirborneSeconds + dt, 10.0f);
            }
            state.PrevOnGround = input.OnGround;
            state.SpinupRemainingSeconds = 0.0f;
            state.SpinupIntensity = 0.0f;
            return WheelGroundFxStep.None;
        }

        // 1. Touchdown Tire Smoke Burst (!PrevOnGround -> OnGround at >= 18 m/s in dry weather).
        TouchdownBurst touchdown = TouchdownBurst.None;
        bool landedNow = !state.PrevOnGround
            && state.AirborneSeconds >= MinAirborneForTouchdownSeconds
            && state.CooldownSeconds <= 0.0f;

        if (landedNow)
        {
            state.AirborneSeconds = 0.0f;
            if (dryClear && speed >= TouchdownMinSpeedMs)
            {
                float speedFactor = SmoothStep(TouchdownMinSpeedMs, 65.0f, speed);
                float sinkFactor = SmoothStep(0.35f, 4.2f, sinkRate);
                float intensity = Math.Clamp(0.45f + 0.35f * speedFactor + 0.25f * sinkFactor, 0.35f, 1.0f);

                state.CooldownSeconds = TouchdownCooldownSeconds;
                state.SpinupRemainingSeconds = TouchdownSpinupDurationSeconds;
                state.SpinupIntensity = intensity;

                touchdown = BuildTouchdownBurst(
                    triggered: true,
                    spinupActive: true,
                    intensity: intensity,
                    scale: scale);
            }
        }
        else if (state.SpinupRemainingSeconds > 0.0f)
        {
            state.SpinupRemainingSeconds = Math.Max(0.0f, state.SpinupRemainingSeconds - dt);
            if (dryClear && speed >= TouchdownMinSpeedMs * 0.70f && state.SpinupRemainingSeconds > 0.0f)
            {
                float decay = state.SpinupRemainingSeconds / TouchdownSpinupDurationSeconds;
                touchdown = BuildTouchdownBurst(
                    triggered: false,
                    spinupActive: true,
                    intensity: state.SpinupIntensity * (0.45f + 0.55f * decay),
                    scale: scale);
            }
            else
            {
                state.SpinupRemainingSeconds = 0.0f;
                state.SpinupIntensity = 0.0f;
            }
        }
        else
        {
            state.AirborneSeconds = 0.0f;
        }

        state.PrevOnGround = true;

        // Stationary parked gate: strictly zero roll/dust emission when idle on ground.
        float effectivePropDrive = input.IsJet ? throttle : Math.Max(throttle, rpmNorm);
        if (speed < StationaryMaxSpeedMs && effectivePropDrive < StationaryMaxThrottle)
        {
            return new WheelGroundFxStep(touchdown, GroundRollEmission.None);
        }

        // 2. Wet Runway Wheel Spray Plumes (rain > 0.05 and ground speed >= 10 m/s).
        if (isWetRain)
        {
            if (speed < WetSprayMinSpeedMs)
            {
                return new WheelGroundFxStep(touchdown, GroundRollEmission.None);
            }

            float speedFactor = SmoothStep(WetSprayMinSpeedMs, 62.0f, speed);
            float rainFactor = SmoothStep(PrecipitationThreshold, 0.78f, rain);
            float intensity = Math.Clamp((0.28f + 0.72f * speedFactor) * (0.42f + 0.58f * rainFactor), 0.12f, 1.0f);

            float mainRate = Lerp(16.0f, 28.0f, intensity);
            float tailRate = mainRate * 0.28f;
            float startScale = Lerp(0.58f, 1.05f, intensity) * scale;
            float endScale = Lerp(2.05f, 3.85f, intensity) * scale;
            float lifetime = Lerp(0.68f, 1.05f, intensity);
            float opacity = Lerp(0.20f, 0.40f, intensity);
            float aftSpeed = Lerp(4.5f, 12.5f, speedFactor);
            float upSpeed = Lerp(1.90f, 4.10f, speedFactor) * (0.85f + 0.15f * scale);
            float spread = Lerp(0.95f, 2.25f, intensity) * scale;

            var spray = new GroundRollEmission(
                Active: true,
                Kind: WheelPuffKind.WetSpray,
                MainWheelRatePerSec: mainRate,
                TailWheelRatePerSec: tailRate,
                PropwashRatePerSec: 0.0f,
                Intensity: intensity,
                StartScaleMeters: startScale,
                EndScaleMeters: endScale,
                LifetimeSeconds: lifetime,
                Opacity: opacity,
                AftSpeedMetersPerSec: aftSpeed,
                UpSpeedMetersPerSec: upSpeed,
                SpreadMetersPerSec: spread,
                WarmthTint: 0.0f,
                KindWeightTireSmoke: touchdown.Triggered || touchdown.SpinupActive ? 1.0f : 0.0f,
                KindWeightWetSpray: intensity,
                KindWeightEarthDust: 0.0f);

            return new WheelGroundFxStep(touchdown, spray);
        }

        // 3. Dry Unpaved / PSP / Desert Propwash & Tire Dust (suppressed in snow or on paved strips).
        if (!dryClear || !IsUnpavedSurface(input.Surface))
        {
            return new WheelGroundFxStep(touchdown, GroundRollEmission.None);
        }

        float tireDustFactor = speed >= UnpavedTireDustMinSpeedMs
            ? SmoothStep(UnpavedTireDustMinSpeedMs, 52.0f, speed)
            : 0.0f;

        // Propwash dust rises cleanly under takeoff throttle / brisk run-up on dry unpaved strips
        // (piston props kick strong downwash/slipstream; jets kick gentler exhaust blast dust).
        float propDustFactor = 0.0f;
        if (effectivePropDrive >= StationaryMaxThrottle)
        {
            float driveNorm = SmoothStep(StationaryMaxThrottle, 0.92f, effectivePropDrive);
            float jetScale = input.IsJet ? 0.45f : 1.0f;
            // Propwash dust is richest during run-up and early/mid roll and stays present to liftoff.
            float rollEnvelope = 1.0f - 0.30f * SmoothStep(42.0f, 72.0f, speed);
            propDustFactor = driveNorm * jetScale * rollEnvelope;
        }

        if (tireDustFactor <= 0.001f && propDustFactor <= 0.001f)
        {
            return new WheelGroundFxStep(touchdown, GroundRollEmission.None);
        }

        float surfaceGain = input.Surface switch
        {
            GroundSurfaceKind.DesertSand => 1.18f,
            GroundSurfaceKind.UnpavedPsp => 1.00f,
            _ => 0.80f,
        };

        float warmthTint = input.Surface switch
        {
            GroundSurfaceKind.DesertSand => 1.00f,
            GroundSurfaceKind.UnpavedPsp => 0.48f,
            _ => 0.22f,
        };

        float combined = Math.Clamp(Math.Max(tireDustFactor, propDustFactor * 0.88f) * surfaceGain, 0.08f, 1.0f);
        float mainDustRate = tireDustFactor > 0.001f
            ? Lerp(9.0f, 20.0f, Math.Clamp(tireDustFactor * surfaceGain, 0.0f, 1.0f))
            : 0.0f;
        float tailDustRate = mainDustRate * 0.24f;
        float propRate = propDustFactor > 0.001f
            ? Lerp(7.5f, 15.5f, Math.Clamp(propDustFactor * surfaceGain, 0.0f, 1.0f))
            : 0.0f;

        var dust = new GroundRollEmission(
            Active: mainDustRate > 0.0f || propRate > 0.0f,
            Kind: WheelPuffKind.EarthDust,
            MainWheelRatePerSec: mainDustRate,
            TailWheelRatePerSec: tailDustRate,
            PropwashRatePerSec: propRate,
            Intensity: combined,
            StartScaleMeters: Lerp(0.72f, 1.25f, combined) * scale,
            EndScaleMeters: Lerp(2.45f, 4.25f, combined) * scale,
            LifetimeSeconds: Lerp(1.10f, 1.65f, combined),
            Opacity: Lerp(0.16f, 0.34f, combined),
            AftSpeedMetersPerSec: Lerp(4.8f, 12.0f, Math.Max(propDustFactor, tireDustFactor)),
            UpSpeedMetersPerSec: Lerp(0.65f, 1.55f, combined) * (0.85f + 0.15f * scale),
            SpreadMetersPerSec: Lerp(1.45f, 3.10f, combined) * scale,
            WarmthTint: warmthTint,
            KindWeightTireSmoke: touchdown.Triggered || touchdown.SpinupActive ? 1.0f : 0.0f,
            KindWeightWetSpray: 0.0f,
            KindWeightEarthDust: combined);

        return new WheelGroundFxStep(touchdown, dust);
    }

    private static TouchdownBurst BuildTouchdownBurst(
        bool triggered, bool spinupActive, float intensity, float scale)
    {
        float clamped = Math.Clamp(intensity, 0.0f, 1.0f);
        int immediateCount = triggered
            ? Math.Clamp((int)MathF.Round(Lerp(6.0f, 10.0f, clamped)), 6, 10)
            : 0;

        return new TouchdownBurst(
            Triggered: triggered,
            SpinupActive: spinupActive,
            ImmediatePuffsPerMainWheel: immediateCount,
            SpinupRatePerMainWheel: spinupActive ? Lerp(26.0f, 42.0f, clamped) : 0.0f,
            Intensity: clamped,
            StartScaleMeters: Lerp(0.65f, 1.15f, clamped) * scale,
            EndScaleMeters: Lerp(2.60f, 4.35f, clamped) * scale,
            LifetimeSeconds: Lerp(TouchdownLifetimeMinSeconds, TouchdownLifetimeMaxSeconds, clamped),
            Opacity: Lerp(0.66f, 0.90f, clamped),
            AftSpeedMetersPerSec: Lerp(1.8f, 4.5f, clamped),
            UpSpeedMetersPerSec: Lerp(0.85f, 1.65f, clamped),
            OutwardSpreadMetersPerSec: Lerp(1.45f, 2.95f, clamped) * scale);
    }

    private static float SanitizeDelta(float value)
    {
        if (!float.IsFinite(value) || value <= 0.0f)
        {
            return 0.0f;
        }
        return Math.Min(value, 0.25f);
    }

    private static float SanitizeNonNegative(float value)
    {
        if (!float.IsFinite(value) || value <= 0.0f)
        {
            return 0.0f;
        }
        return value;
    }

    private static float SanitizeUnit(float value)
    {
        if (!float.IsFinite(value))
        {
            return 0.0f;
        }
        return Math.Clamp(value, 0.0f, 1.0f);
    }

    private static float SanitizePositive(float value, float fallback)
    {
        if (!float.IsFinite(value) || value <= 0.0f)
        {
            return fallback;
        }
        return value;
    }

    private static float Lerp(float a, float b, float t) => a + (b - a) * Math.Clamp(t, 0.0f, 1.0f);

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        float denom = Math.Max(edge1 - edge0, 1e-6f);
        float t = Math.Clamp((x - edge0) / denom, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }
}
