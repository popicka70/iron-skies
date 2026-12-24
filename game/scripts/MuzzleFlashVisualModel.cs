using System;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Physical WW2 aircraft gun mount archetypes A–G (ADR-0045 Pillar B, Spec 0093).
/// Governs daylight/night flash suppression, plume reach cap, cordite smoke weight,
/// and cowling/cockpit bounce-light coupling.
/// </summary>
public enum MuzzleMountArchetype : byte
{
    /// <summary>A. Recessed wing/nose port or blast tube (Spitfire .303/.50, Hurricane, P-51, P-47, Tempest V, Me 262/163, Ho 229).</summary>
    RecessedWingPort = 0,

    /// <summary>B. Protruding wing cannon barrel (Spitfire Mk IX/XIV Hispano II, Typhoon, Fw 190 A-8 outer).</summary>
    ProtrudingWingCannon = 1,

    /// <summary>C. Synchronized nose cowl or wing-root mount (Bf 109 cowl, Fw 190 cowl &amp; inner root).</summary>
    SyncCowlOrWingRoot = 2,

    /// <summary>D. Propeller-hub Motorkanone (Bf 109 F-2/G-6/K-4 hub cannon).</summary>
    PropHubMotorkanone = 3,

    /// <summary>E. Exposed nose battery or cheek gun pack (P-38J, Mosquito, A-20G, B-25J, B-26B).</summary>
    ExposedNoseOrCheek = 4,

    /// <summary>F. Open or glazed bomber defensive turret (crossflow-sheared).</summary>
    BomberTurret = 5,

    /// <summary>G. Night-fighter conical flash hider / Mündungsfeuerdämpfer (Bf 110 G-4 nose).</summary>
    NightFlashHider = 6,
}

/// <summary>Static optical &amp; aerodynamic profile for one physical mount archetype (value type, 0 B alloc).</summary>
public readonly record struct MuzzleMountProfile(
    MuzzleMountArchetype Archetype,
    float DaylightFlashScale,
    float NightFlashScale,
    float NightMaxPlumeMeters,
    float CorditeSmokeScale,
    float BounceLightScale,
    bool SuppressWhiteCore);

/// <summary>Evaluated per-frame muzzle-flash impulse state (value type, 0 B alloc).</summary>
public readonly record struct MuzzleFlashSample(
    bool Visible,
    float DurationSeconds,
    float NormalizedRemaining,
    float Intensity,
    float ForwardLengthMeters,
    float TransverseRadiusMeters,
    float SlipstreamShear,
    float NightFactor,
    float BounceLightScale,
    bool SuppressWhiteCore)
{
    public static readonly MuzzleFlashSample Off = new(
        Visible: false,
        DurationSeconds: 0.0f,
        NormalizedRemaining: 0.0f,
        Intensity: 0.0f,
        ForwardLengthMeters: 0.0f,
        TransverseRadiusMeters: 0.0f,
        SlipstreamShear: 0.0f,
        NightFactor: 0.0f,
        BounceLightScale: 0.0f,
        SuppressWhiteCore: false);
}

/// <summary>Evaluated cordite smoke puff parameters spawned per shot (value type, 0 B alloc).</summary>
public readonly record struct CorditePuffSample(
    float LifetimeSeconds,
    float StartScaleMeters,
    float EndScaleMeters,
    float Opacity,
    float AftAdvectionFactor);

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation physical model for daylight-suppressed,
/// slipstream-sheared WW2 aircraft muzzle flashes, aft-swept cordite smoke puffs, and night
/// powder embers across mount archetypes A–G (ADR-0045 Pillar B, Spec 0093).
/// </summary>
public static class MuzzleFlashVisualModel
{
    /// <summary>Sun elevation (deg) at or above which bright daylight photopic suppression is 100% active.</summary>
    public const float BrightDaySunElevationDeg = 12.0f;

    /// <summary>Sun elevation (deg) at or below which full scotopic night adaptation is 100% active.</summary>
    public const float FullNightSunElevationDeg = -4.0f;

    /// <summary>Reference combat TAS (m/s) for slipstream quenching normalization.</summary>
    public const float ReferenceTasMs = 150.0f;

    /// <summary>Maximum daylight flash duration (s): strictly &lt;= 1 frame at 60 Hz.</summary>
    public const float DaylightMaxDurationSeconds = 0.016f;

    /// <summary>Minimum night flash duration (s) for rifle-caliber mounts.</summary>
    public const float NightMinDurationSeconds = 0.020f;

    /// <summary>Maximum night flash duration (s) for heavy 30 mm mounts.</summary>
    public const float NightMaxDurationSeconds = 0.032f;

    /// <summary>
    /// Computes normalized slipstream quenching factor <c>s = clamp(V_TAS / 150, 0, 1.4)</c>.
    /// </summary>
    public static float ComputeSlipstreamFactor(double tasMs)
    {
        if (!double.IsFinite(tasMs) || tasMs <= 0.0)
        {
            return 0.0f;
        }

        return Math.Clamp((float)(tasMs / ReferenceTasMs), 0.0f, 1.4f);
    }

    /// <summary>
    /// Forward axial flash reach multiplier <c>(1 - 0.55 * s)</c> from slipstream quenching.
    /// Static ground gun = <c>1.00</c>, <c>150 m/s</c> fighter = <c>0.45</c>, high-speed dive = <c>0.23</c>.
    /// </summary>
    public static float ComputeForwardReachScale(double tasMs)
    {
        float s = ComputeSlipstreamFactor(tasMs);
        return Math.Clamp(1.0f - 0.55f * s, 0.20f, 1.0f);
    }

    /// <summary>
    /// Smooth C1 photopic-to-scotopic night factor in <c>[0, 1]</c>:
    /// strictly <c>0.0f</c> in bright daylight (<c>sun &gt;= +12°</c> or non-finite),
    /// ramping smoothly across twilight into <c>1.0f</c> at <c>sun &lt;= -4°</c>.
    /// </summary>
    public static float ComputePhotopicNightFactor(float sunElevationDeg)
    {
        if (!float.IsFinite(sunElevationDeg) || sunElevationDeg >= BrightDaySunElevationDeg)
        {
            return 0.0f;
        }

        if (sunElevationDeg <= FullNightSunElevationDeg)
        {
            return 1.0f;
        }

        float t = (BrightDaySunElevationDeg - sunElevationDeg)
            / (BrightDaySunElevationDeg - FullNightSunElevationDeg);
        t = Math.Clamp(t, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>Parses an optional schema archetype override string ("A".."G" or enum name).</summary>
    public static bool TryParseArchetype(string? value, out MuzzleMountArchetype archetype)
    {
        archetype = MuzzleMountArchetype.RecessedWingPort;
        if (string.IsNullOrWhiteSpace(value))
        {
            return false;
        }

        string trimmed = value.Trim();
        if (trimmed.Length == 1)
        {
            char c = char.ToUpperInvariant(trimmed[0]);
            if (c >= 'A' && c <= 'G')
            {
                archetype = (MuzzleMountArchetype)(c - 'A');
                return true;
            }
        }

        return Enum.TryParse(trimmed, ignoreCase: true, out archetype)
            && Enum.IsDefined(archetype);
    }

    /// <summary>
    /// Deterministically derives mount archetype A–G from existing <see cref="WeaponDefinition"/>
    /// metadata (plus optional <see cref="WeaponDefinition.MuzzleArchetype"/> override) without
    /// requiring edits to fleet <c>aircraft.json</c> files.
    /// </summary>
    public static MuzzleMountArchetype DeriveArchetype(WeaponDefinition weapon, bool isJet = false)
    {
        ArgumentNullException.ThrowIfNull(weapon);

        if (TryParseArchetype(weapon.MuzzleArchetype, out MuzzleMountArchetype explicitArchetype))
        {
            return explicitArchetype;
        }

        string belt = weapon.BeltId ?? string.Empty;
        if (belt.Contains("glimmspur", StringComparison.OrdinalIgnoreCase)
            || belt.Contains("night", StringComparison.OrdinalIgnoreCase))
        {
            return MuzzleMountArchetype.NightFlashHider;
        }

        double absY = Math.Abs(weapon.MuzzleOffsetBody.Y);
        if (weapon.Synchronized)
        {
            return absY <= 0.05
                ? MuzzleMountArchetype.PropHubMotorkanone
                : MuzzleMountArchetype.SyncCowlOrWingRoot;
        }

        float calMm = InferCaliberMm(weapon);
        if (isJet || calMm >= 28.0f)
        {
            return MuzzleMountArchetype.RecessedWingPort;
        }

        if (absY >= 1.25)
        {
            bool isShortRecessedMkV = weapon.Name.Contains("Mk V", StringComparison.OrdinalIgnoreCase);
            if (calMm >= 19.0f && !isShortRecessedMkV)
            {
                return MuzzleMountArchetype.ProtrudingWingCannon;
            }

            return MuzzleMountArchetype.RecessedWingPort;
        }

        return MuzzleMountArchetype.ExposedNoseOrCheek;
    }

    /// <summary>Derives turret mount archetype (Archetype F by default, honoring optional override).</summary>
    public static MuzzleMountArchetype DeriveTurretArchetype(string? explicitOverride = null) =>
        TryParseArchetype(explicitOverride, out MuzzleMountArchetype parsed)
            ? parsed
            : MuzzleMountArchetype.BomberTurret;

    /// <summary>Infers gun caliber (mm) cleanly from projectile mass / belt id / name.</summary>
    public static float InferCaliberMm(WeaponDefinition weapon)
    {
        ArgumentNullException.ThrowIfNull(weapon);
        string belt = weapon.BeltId ?? string.Empty;
        if (belt.Contains("151-15", StringComparison.OrdinalIgnoreCase)
            || weapon.Name.Contains("151/15", StringComparison.OrdinalIgnoreCase))
        {
            return 15.0f;
        }
        if (belt.Contains("mg131", StringComparison.OrdinalIgnoreCase)
            || weapon.Name.Contains("MG 131", StringComparison.OrdinalIgnoreCase))
        {
            return 13.0f;
        }
        if (belt.Contains("303", StringComparison.OrdinalIgnoreCase)
            || belt.Contains("mg17", StringComparison.OrdinalIgnoreCase)
            || belt.Contains("mg81", StringComparison.OrdinalIgnoreCase))
        {
            return 7.7f;
        }
        return CombatLightingModel.InferCalibreMm(weapon.ProjectileMassKg);
    }

    /// <summary>Returns the canonical physical profile for mount archetype A–G calibrated by caliber.</summary>
    public static MuzzleMountProfile GetProfile(MuzzleMountArchetype archetype, double caliberMm)
    {
        float cal = SanitizeCaliber(caliberMm);
        float calT = Math.Clamp((cal - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f);

        return archetype switch
        {
            // A: Recessed wing/nose port: <= 12% daylight lip glint, compact night plume, strong cordite cue.
            MuzzleMountArchetype.RecessedWingPort => new(
                archetype,
                DaylightFlashScale: Lerp(0.05f, 0.115f, calT),
                NightFlashScale: 0.65f,
                NightMaxPlumeMeters: Lerp(0.22f, 0.56f, calT),
                CorditeSmokeScale: Lerp(0.62f, 1.42f, calT),
                BounceLightScale: cal >= 25.0f ? 0.55f : 0.35f,
                SuppressWhiteCore: false),

            // B: Protruding wing cannon (Hispano Mk II, outer MG 151/20).
            MuzzleMountArchetype.ProtrudingWingCannon => new(
                archetype,
                DaylightFlashScale: Lerp(0.18f, 0.27f, calT),
                NightFlashScale: 0.95f,
                NightMaxPlumeMeters: Lerp(0.45f, 0.65f, calT),
                CorditeSmokeScale: 1.15f,
                BounceLightScale: 0.55f,
                SuppressWhiteCore: false),

            // C: Synchronized cowl / wing-root directly ahead of windscreen & in propwash.
            MuzzleMountArchetype.SyncCowlOrWingRoot => new(
                archetype,
                DaylightFlashScale: Lerp(0.15f, 0.22f, calT),
                NightFlashScale: 0.85f,
                NightMaxPlumeMeters: Lerp(0.26f, 0.45f, calT),
                CorditeSmokeScale: 0.92f,
                BounceLightScale: 1.00f,
                SuppressWhiteCore: false),

            // D: Prop-hub Motorkanone (Bf 109 15/20/30 mm spinner hub).
            MuzzleMountArchetype.PropHubMotorkanone => new(
                archetype,
                DaylightFlashScale: Lerp(0.20f, 0.30f, calT),
                NightFlashScale: 0.90f,
                NightMaxPlumeMeters: Lerp(0.42f, 0.70f, calT),
                CorditeSmokeScale: 1.35f,
                BounceLightScale: 0.72f,
                SuppressWhiteCore: false),

            // E: Exposed nose/cheek battery (P-38J, Mosquito, A-20G, B-25J, B-26B).
            MuzzleMountArchetype.ExposedNoseOrCheek => new(
                archetype,
                DaylightFlashScale: Lerp(0.16f, 0.25f, calT),
                NightFlashScale: 0.90f,
                NightMaxPlumeMeters: Lerp(0.32f, 0.55f, calT),
                CorditeSmokeScale: 1.10f,
                BounceLightScale: 0.80f,
                SuppressWhiteCore: false),

            // F: Open/glazed bomber defensive turret (crossflow-sheared).
            MuzzleMountArchetype.BomberTurret => new(
                archetype,
                DaylightFlashScale: Lerp(0.14f, 0.22f, calT),
                NightFlashScale: 1.00f,
                NightMaxPlumeMeters: Lerp(0.24f, 0.55f, calT),
                CorditeSmokeScale: 0.95f,
                BounceLightScale: 0.70f,
                SuppressWhiteCore: false),

            // G: Night-fighter conical flash hider (Mündungsfeuerdämpfer).
            MuzzleMountArchetype.NightFlashHider => new(
                archetype,
                DaylightFlashScale: Lerp(0.03f, 0.06f, calT),
                NightFlashScale: Lerp(0.28f, 0.35f, calT),
                NightMaxPlumeMeters: Lerp(0.16f, 0.28f, calT),
                CorditeSmokeScale: 1.10f,
                BounceLightScale: 0.15f,
                SuppressWhiteCore: true),

            _ => new(
                MuzzleMountArchetype.RecessedWingPort,
                0.08f, 0.65f, 0.32f, 0.90f, 0.35f, false),
        };
    }

    /// <summary>
    /// Computes flash impulse duration (s): strictly <c>&lt;= 0.016 s</c> in bright daylight
    /// (<c>sun &gt;= +12°</c>) and <c>0.020–0.032 s</c> at night scaled monotonically by caliber.
    /// </summary>
    public static float ComputeDurationSeconds(double caliberMm, float sunElevationDeg)
    {
        float cal = SanitizeCaliber(caliberMm);
        float calT = Math.Clamp((cal - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f);
        float night = ComputePhotopicNightFactor(sunElevationDeg);

        float dayDur = Lerp(0.012f, DaylightMaxDurationSeconds, calT);
        float nightDur = Lerp(NightMinDurationSeconds, NightMaxDurationSeconds, calT);
        return Lerp(dayDur, nightDur, night);
    }

    /// <summary>
    /// Evaluates one muzzle flash impulse at elapsed <paramref name="ageSeconds"/>.
    /// Uses steep convex <c>pow(norm, 2.0)</c> decay, TAS slipstream forward-reach quenching
    /// <c>(1 - 0.55 * s)</c>, and smooth photopic/scotopic intensity scaling.
    /// </summary>
    public static MuzzleFlashSample EvaluateFlash(
        MuzzleMountArchetype archetype,
        double caliberMm,
        double tasMs,
        float sunElevationDeg,
        float ageSeconds)
    {
        if (!float.IsFinite(ageSeconds) || ageSeconds < 0.0f)
        {
            return MuzzleFlashSample.Off;
        }

        float cal = SanitizeCaliber(caliberMm);
        float duration = ComputeDurationSeconds(cal, sunElevationDeg);
        if (ageSeconds >= duration)
        {
            return MuzzleFlashSample.Off;
        }

        MuzzleMountProfile profile = GetProfile(archetype, cal);
        float night = ComputePhotopicNightFactor(sunElevationDeg);
        float s = ComputeSlipstreamFactor(tasMs);
        float reachScale = Math.Clamp(1.0f - 0.55f * s, 0.20f, 1.0f);

        float norm = Math.Clamp(1.0f - ageSeconds / MathF.Max(1e-4f, duration), 0.0f, 1.0f);
        // Steep convex decay (norm^2): instantaneous staccato glint, never a lingering blowtorch.
        float decay = norm * norm;

        float nightBlend = SmoothStep(0.15f, 0.85f, night);
        float regimeScale = Lerp(profile.DaylightFlashScale, profile.NightFlashScale, nightBlend);
        float intensity = Math.Clamp(regimeScale * decay, 0.0f, 1.0f);
        if (intensity <= 0.002f)
        {
            return MuzzleFlashSample.Off;
        }

        // At 140 m/s (s = 0.933), reachScale = 0.487. Reference NightMaxPlumeMeters is defined
        // at 140 m/s combat flight, so static ground guns expand up to ~1.85x while high-speed
        // dives quench tighter. Daylight lip glints stay compact (0.55x of night length).
        float flightNormReach = reachScale / 0.4867f;
        float dayLenMult = Lerp(0.55f, 1.0f, nightBlend);
        float forwardLen = profile.NightMaxPlumeMeters * flightNormReach * dayLenMult * (0.48f + 0.52f * norm);
        forwardLen = Math.Clamp(forwardLen, 0.06f, 1.15f);

        float calRadius = Lerp(0.085f, 0.255f, Math.Clamp((cal - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f));
        float archRadScale = archetype switch
        {
            MuzzleMountArchetype.RecessedWingPort => 0.72f,
            MuzzleMountArchetype.NightFlashHider => 0.58f,
            MuzzleMountArchetype.PropHubMotorkanone => 1.08f,
            _ => 0.92f,
        };
        float radius = calRadius * archRadScale * Lerp(0.68f, 1.0f, nightBlend) * (0.55f + 0.45f * norm);

        return new MuzzleFlashSample(
            Visible: true,
            DurationSeconds: duration,
            NormalizedRemaining: norm,
            Intensity: intensity,
            ForwardLengthMeters: forwardLen,
            TransverseRadiusMeters: radius,
            SlipstreamShear: s,
            NightFactor: night,
            BounceLightScale: profile.BounceLightScale,
            SuppressWhiteCore: profile.SuppressWhiteCore);
    }

    /// <summary>
    /// Evaluates the aft-swept cordite smoke puff spawned per round: prominent crisp grey-white
    /// cue in daylight, dimmed to a subtle silhouette at night.
    /// </summary>
    public static CorditePuffSample EvaluateCorditePuff(
        MuzzleMountArchetype archetype,
        double caliberMm,
        double tasMs,
        float sunElevationDeg)
    {
        float cal = SanitizeCaliber(caliberMm);
        float calT = Math.Clamp((cal - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f);
        MuzzleMountProfile profile = GetProfile(archetype, cal);
        float night = ComputePhotopicNightFactor(sunElevationDeg);
        float s = ComputeSlipstreamFactor(tasMs);

        // Faster slipstream dissipates puffs slightly faster and streams them cleanly aft from ports.
        float lifetime = Lerp(0.24f, 0.36f, calT) * Lerp(1.18f, 0.88f, Math.Clamp(s, 0.0f, 1.0f));
        float startScale = Lerp(0.20f, 0.42f, calT);
        float endScale = Lerp(0.68f, 1.42f, calT);
        float opacity = Math.Clamp(
            profile.CorditeSmokeScale * Lerp(0.66f, 0.86f, calT) * Lerp(1.0f, 0.16f, night),
            0.06f,
            0.88f);
        // Retained fraction of aircraft velocity (0.82..0.88 -> tight visible aft cordite stream past wing).
        float aftAdvection = Lerp(0.88f, 0.82f, Math.Clamp(s, 0.0f, 1.0f));

        return new CorditePuffSample(lifetime, startScale, endScale, opacity, aftAdvection);
    }

    /// <summary>
    /// Computes the number of incandescent unburned powder embers spawned per shot:
    /// strictly <c>0</c> in bright daylight, ramping to <c>3–8</c> grains at dusk/night.
    /// </summary>
    public static int ComputeNightEmberCount(
        MuzzleMountArchetype archetype,
        double caliberMm,
        float sunElevationDeg)
    {
        float night = ComputePhotopicNightFactor(sunElevationDeg);
        if (night < 0.25f)
        {
            return 0;
        }

        float cal = SanitizeCaliber(caliberMm);
        float calT = Math.Clamp((cal - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f);
        float nightRamp = SmoothStep(0.25f, 0.85f, night);
        float archMult = archetype == MuzzleMountArchetype.NightFlashHider ? 0.5f : 1.0f;
        int count = (int)MathF.Round(Lerp(3.0f, 8.0f, calT) * nightRamp * archMult);
        return Math.Clamp(count, 1, 8);
    }

    private static float SanitizeCaliber(double caliberMm)
    {
        if (!double.IsFinite(caliberMm) || caliberMm <= 0.0)
        {
            return 7.7f;
        }

        return Math.Clamp((float)caliberMm, 5.0f, 50.0f);
    }

    private static float Lerp(float a, float b, float t) =>
        a + (b - a) * Math.Clamp(t, 0.0f, 1.0f);

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        float denom = MathF.Max(edge1 - edge0, 1e-6f);
        float t = Math.Clamp((x - edge0) / denom, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }
}
