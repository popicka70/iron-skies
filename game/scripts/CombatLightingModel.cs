using System;

namespace IronSkies.Game;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation lighting model for 1944 night combat FX:
/// calibre-scaled gun muzzle flashes, aircraft engine/wing fires, pooled burning ruined-building
/// firelights, and night-sky tracer boost.
///
/// <para>Preserves strict midday invariance (<c>sunElevationDeg &gt;= +5°</c> or <c>NaN</c>):
/// building firelights return strictly <c>0.0f</c> (inactive) and night tracer boost returns
/// strictly <c>1.0f</c>, ensuring zero midday shader/light overhead or pixel drift.</para>
/// </summary>
public static class CombatLightingModel
{
    public const float DuskStartElevationDeg = 5.0f;
    public const float FullNightElevationDeg = -5.0f;
    public const float BuildingFireMaxRangeM = 600.0f;

    /// <summary>
    /// Evaluated dynamic <c>OmniLight3D</c> state (value type, 0 B heap allocations).
    /// </summary>
    public readonly record struct CombatLightSample(
        float Energy,
        float RangeM,
        float R,
        float G,
        float B,
        bool Active)
    {
        public static readonly CombatLightSample Off = new(0.0f, 0.0f, 0.0f, 0.0f, 0.0f, false);
    }

    /// <summary>
    /// Smooth C1 dusk-to-night factor in <c>[0, 1]</c>: strictly <c>0.0f</c> for
    /// <paramref name="sunElevationDeg"/> <c>&gt;= +5°</c> (or non-finite), ramping smoothly
    /// down to <c>1.0f</c> at <c>&lt;= -5°</c>.
    /// </summary>
    public static float ComputeNightFactor(float sunElevationDeg)
    {
        if (!float.IsFinite(sunElevationDeg) || sunElevationDeg >= DuskStartElevationDeg)
        {
            return 0.0f;
        }

        if (sunElevationDeg <= FullNightElevationDeg)
        {
            return 1.0f;
        }

        float t = (DuskStartElevationDeg - sunElevationDeg)
            / (DuskStartElevationDeg - FullNightElevationDeg);
        t = Math.Clamp(t, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Infers representative WW2 aircraft gun calibre (mm) from projectile mass (kg):
    /// <c>30 mm</c> (MK 108, &gt;= 0.250 kg), <c>20 mm</c> (Hispano / MG 151/20, &gt;= 0.080 kg),
    /// <c>12.7 mm</c> (.50 M2 / MG 131, &gt;= 0.025 kg), or <c>7.7 mm</c> (.303 / MG 17).
    /// </summary>
    public static float InferCalibreMm(double projectileMassKg)
    {
        if (!double.IsFinite(projectileMassKg) || projectileMassKg <= 0.0)
        {
            return 7.7f;
        }

        if (projectileMassKg >= FleetCombatFxModel.HeavyCannonProjectileMassThresholdKg)
        {
            return 30.0f;
        }

        if (projectileMassKg >= FleetCombatFxModel.CannonProjectileMassThresholdKg)
        {
            return 20.0f;
        }

        if (projectileMassKg >= 0.025)
        {
            return 12.7f;
        }

        return 7.7f;
    }

    /// <summary>
    /// Evaluates calibre-scaled (<c>7.7 / 12.7 / 15 / 20 / 30 mm</c>), sun-elevation coupled
    /// warm 2,400–2,800 K muzzle-flash <c>OmniLight3D</c> energy, range, and colour.
    /// Strictly <see cref="CombatLightSample.Off"/> (<c>0.0f</c> energy) in bright daylight
    /// (<paramref name="sunElevationDeg"/> <c>&gt;= +5°</c> or non-finite) and whenever
    /// <paramref name="flashIntensity"/> or <paramref name="bounceScale"/> is <c>&lt;= 0</c>
    /// (ADR-0045 Pillar B, Spec 0093).
    /// </summary>
    public static CombatLightSample ComputeMuzzleFlashLight(
        float sunElevationDeg,
        float calibreMm,
        float flashIntensity,
        double timeSec,
        float bounceScale = 1.0f)
    {
        if (!float.IsFinite(flashIntensity) || flashIntensity <= 0.0f)
        {
            return CombatLightSample.Off;
        }

        if (!float.IsFinite(bounceScale) || bounceScale <= 0.0f)
        {
            return CombatLightSample.Off;
        }

        float night = ComputeNightFactor(sunElevationDeg);
        if (night <= 0.0f)
        {
            return CombatLightSample.Off;
        }

        float flash = Math.Clamp(flashIntensity, 0.0f, 1.0f);
        float bounce = Math.Clamp(bounceScale, 0.0f, 1.5f);
        float calibre = float.IsFinite(calibreMm) && calibreMm > 0.0f
            ? Math.Clamp(calibreMm, 5.0f, 50.0f)
            : 7.7f;
        float calibreScale = MathF.Pow(calibre / 20.0f, 0.55f);

        float t = WrapTimeSec(timeSec);
        float flicker = 0.90f + 0.10f * MathF.Sin(t * 73.0f + calibre * 0.7f);

        // Zero OmniLight3D bounce in daylight; warm 2,400-2,800 K cowling/cockpit bounce at dusk/night.
        float envEnergy = 6.80f * night;
        float envRange = 6.0f + 12.5f * night;

        float energy = Math.Clamp(envEnergy * calibreScale * flash * bounce * flicker, 0.0f, 14.0f);
        float range = Math.Clamp(
            envRange * (0.78f + 0.22f * calibreScale) * (0.75f + 0.25f * flash) * MathF.Sqrt(bounce),
            2.0f,
            26.0f);

        float hotMix = Math.Clamp((calibre - 7.7f) / 22.3f, 0.0f, 1.0f);
        float r = 1.00f;
        float g = 0.52f + 0.16f * hotMix;
        float b = 0.13f + 0.14f * hotMix;

        return energy > 1e-4f
            ? new CombatLightSample(energy, range, r, g, b, true)
            : CombatLightSample.Off;
    }

    /// <summary>
    /// Evaluates flickering aircraft engine/wing fire <c>OmniLight3D</c> energy, range, and colour.
    /// Returns strictly <see cref="CombatLightSample.Off"/> when <paramref name="fireIntensity"/>
    /// is <c>&lt;= 0</c> or non-finite.
    /// </summary>
    public static CombatLightSample ComputeAircraftFireLight(
        float sunElevationDeg,
        float fireIntensity,
        double timeSec)
    {
        if (!float.IsFinite(fireIntensity) || fireIntensity <= 0.0f)
        {
            return CombatLightSample.Off;
        }

        float fire = Math.Clamp(fireIntensity, 0.0f, 1.0f);
        float night = ComputeNightFactor(sunElevationDeg);

        float t = WrapTimeSec(timeSec);
        float flicker = 0.78f
            + 0.14f * MathF.Sin(t * 17.3f)
            + 0.08f * MathF.Sin(t * 31.7f + 1.1f);

        float envEnergy = 0.55f + (5.20f - 0.55f) * night;
        float envRange = 7.0f + (20.0f - 7.0f) * night;

        float energy = Math.Clamp(envEnergy * fire * flicker, 0.0f, 10.0f);
        float range = Math.Clamp(envRange * (0.65f + 0.35f * fire), 2.5f, 26.0f);

        float r = 1.00f;
        float g = Math.Clamp(0.38f + 0.14f * flicker, 0.0f, 1.0f);
        float b = Math.Clamp(0.07f + 0.05f * flicker, 0.0f, 1.0f);

        return energy > 1e-4f
            ? new CombatLightSample(energy, range, r, g, b, true)
            : CombatLightSample.Off;
    }

    /// <summary>
    /// Evaluates pooled warm amber-orange firelight on burning destroyed 1944 buildings.
    /// Strictly <see cref="CombatLightSample.Off"/> (energy <c>0.0f</c>) for midday
    /// (<paramref name="sunElevationDeg"/> <c>&gt;= +5°</c> or <c>NaN</c>) so midday buildings
    /// and performance are 100% invariant. Ramps smoothly across <c>+5° -&gt; -5°</c> with subtle
    /// organic flicker and smooth distance attenuation to <c>600 m</c>.
    /// </summary>
    public static CombatLightSample ComputeBuildingFireLight(
        float sunElevationDeg,
        float fireIntensity,
        float distanceM,
        double timeSec)
    {
        float night = ComputeNightFactor(sunElevationDeg);
        if (night <= 0.0f)
        {
            return CombatLightSample.Off;
        }

        if (!float.IsFinite(fireIntensity) || fireIntensity <= 0.0f)
        {
            return CombatLightSample.Off;
        }

        if (!float.IsFinite(distanceM) || distanceM >= BuildingFireMaxRangeM)
        {
            return CombatLightSample.Off;
        }

        float fire = Math.Clamp(fireIntensity, 0.0f, 1.0f);
        float dist = MathF.Max(0.0f, distanceM);
        float dNorm = dist / BuildingFireMaxRangeM;
        float distAtten = 1.0f - dNorm * dNorm * (3.0f - 2.0f * dNorm);
        if (distAtten <= 0.0f)
        {
            return CombatLightSample.Off;
        }

        float t = WrapTimeSec(timeSec);
        float flicker = 0.82f
            + 0.11f * MathF.Sin(t * 9.4f)
            + 0.07f * MathF.Sin(t * 19.1f + 0.7f);

        float energy = Math.Clamp(12.5f * night * fire * distAtten * flicker, 0.0f, 18.0f);
        if (energy <= 1e-4f)
        {
            return CombatLightSample.Off;
        }

        float range = Math.Clamp((36.0f + 36.0f * fire) * (0.45f + 0.55f * night), 8.0f, 80.0f);
        float r = 1.00f;
        float g = Math.Clamp(0.40f + 0.10f * flicker, 0.0f, 1.0f);
        float b = Math.Clamp(0.08f + 0.04f * flicker, 0.0f, 1.0f);

        return new CombatLightSample(energy, range, r, g, b, true);
    }

    /// <summary>
    /// Smooth multiplier for night tracer brightness and thickness: strictly <c>1.0f</c> for
    /// <paramref name="sunElevationDeg"/> <c>&gt;= +5°</c> (or <c>NaN</c>) so daytime tracer
    /// appearance is untouched, ramping smoothly to <c>1.65f</c> at full night (<c>&lt;= -5°</c>).
    /// </summary>
    public static float ComputeNightTracerBoost(float sunElevationDeg)
    {
        float night = ComputeNightFactor(sunElevationDeg);
        return night <= 0.0f ? 1.0f : 1.0f + 0.65f * night;
    }

    private static float WrapTimeSec(double timeSec)
    {
        if (!double.IsFinite(timeSec))
        {
            return 0.0f;
        }

        double wrapped = timeSec % 1000.0;
        if (wrapped < 0.0)
        {
            wrapped += 1000.0;
        }

        return (float)wrapped;
    }
}
