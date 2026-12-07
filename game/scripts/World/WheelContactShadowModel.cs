using System;

namespace IronSkies.Game.World;

/// <summary>
/// Computed contact-shadow decal parameters for one wheel or the under-fuselage ground AO.
/// </summary>
public readonly record struct ContactShadowSample(
    bool Visible,
    float WidthMeters,
    float LengthMeters,
    float Opacity);

/// <summary>
/// Derived tyre contact footprint dimensions from a gear subtree's bottom-vertex bounds.
/// </summary>
public readonly record struct WheelFootprint(
    float BaseWidthMeters,
    float BaseLengthMeters,
    float BoxHeightMeters,
    float MaxOpacity);

/// <summary>
/// Engine-free math for parked and taxiing aircraft ground contact shadows / tyre AO.
/// Computes tyre footprint sizing from visual gear bounds, height-based exponential AO
/// falloff + penumbra spread during lift-off, gear-retraction gating, and soft belly AO.
/// </summary>
public static class WheelContactShadowModel
{
    public const float MinGearForShadow = 0.55f;
    public const float FullGearForShadow = 0.92f;
    public const float ContactPlateauMeters = 0.28f;
    public const float MaxWheelShadowHeightM = 2.10f;
    public const float MaxBellyShadowHeightM = 4.00f;

    public static float SmoothStep(float edge0, float edge1, float x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0f : 0.0f;
        }

        float t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Derives elliptical contact-shadow decal dimensions from the measured width/depth
    /// of a landing-gear node's tyre contact vertices.
    /// </summary>
    public static WheelFootprint DeriveWheelFootprint(
        float tyreWidthM, float tyreLengthM, bool isSecondaryWheel)
    {
        float w = Math.Max(tyreWidthM, isSecondaryWheel ? 0.14f : 0.24f);
        float l = Math.Max(tyreLengthM, isSecondaryWheel ? 0.26f : 0.58f);

        // Expand cleanly beyond the rubber contact patch to capture the tight ambient
        // occlusion ring right under the tyre sidewall and axle.
        if (isSecondaryWheel)
        {
            float width = Math.Clamp(w * 2.8f + 0.28f, 0.52f, 1.35f);
            float length = Math.Clamp(l * 2.4f + 0.34f, 0.72f, 1.90f);
            return new WheelFootprint(width, length, BoxHeightMeters: 0.34f, MaxOpacity: 0.88f);
        }
        else
        {
            float width = Math.Clamp(w * 3.0f + 0.38f, 0.92f, 2.40f);
            float length = Math.Clamp(l * 2.5f + 0.48f, 1.32f, 3.40f);
            return new WheelFootprint(width, length, BoxHeightMeters: 0.46f, MaxOpacity: 0.94f);
        }
    }

    /// <summary>
    /// Evaluates one wheel's contact-shadow opacity and penumbra spread for the given
    /// wheel clearance above ground and landing-gear extension.
    /// </summary>
    public static ContactShadowSample ComputeWheelShadow(
        float heightAboveGroundM,
        float gearPosition,
        WheelFootprint footprint)
    {
        if (gearPosition <= MinGearForShadow || heightAboveGroundM >= MaxWheelShadowHeightM)
        {
            return new ContactShadowSample(false, 0.0f, 0.0f, 0.0f);
        }

        // Small contact plateau absorbs oleo compression, visual/physics wheel-station
        // tolerances at taildragger pitch, and sloped runway chord differences so parked
        // tyres stay firmly anchored; lift-off above the plateau fades smoothly.
        float h = Math.Max(0.0f, heightAboveGroundM - ContactPlateauMeters);
        float gearGate = SmoothStep(MinGearForShadow, FullGearForShadow, gearPosition);
        float heightFalloff = MathF.Exp(-h * 2.55f)
            * (1.0f - SmoothStep(1.10f, MaxWheelShadowHeightM - ContactPlateauMeters, h));
        float opacity = footprint.MaxOpacity * gearGate * heightFalloff;
        if (opacity < 0.01f)
        {
            return new ContactShadowSample(false, 0.0f, 0.0f, 0.0f);
        }

        float spread = 1.0f + h * 0.42f;
        return new ContactShadowSample(
            Visible: true,
            WidthMeters: footprint.BaseWidthMeters * spread,
            LengthMeters: footprint.BaseLengthMeters * spread,
            Opacity: opacity);
    }

    /// <summary>
    /// Evaluates the broad, very soft ambient-occlusion pool directly underneath the
    /// fuselage and inner wing roots when parked or rolling on the airfield.
    /// </summary>
    public static ContactShadowSample ComputeBellyAoShadow(
        float fuselageClearanceM,
        float gearPosition,
        float wingSpanMeters,
        float fuselageLengthMeters)
    {
        if (gearPosition <= MinGearForShadow || fuselageClearanceM >= MaxBellyShadowHeightM)
        {
            return new ContactShadowSample(false, 0.0f, 0.0f, 0.0f);
        }

        float h = Math.Max(0.0f, fuselageClearanceM);
        float gearGate = SmoothStep(MinGearForShadow, FullGearForShadow, gearPosition);
        float heightFalloff = MathF.Exp(-h * 0.42f)
            * (1.0f - SmoothStep(2.2f, MaxBellyShadowHeightM, h));
        float opacity = 0.44f * gearGate * heightFalloff;
        if (opacity < 0.01f)
        {
            return new ContactShadowSample(false, 0.0f, 0.0f, 0.0f);
        }

        float width = Math.Clamp(wingSpanMeters * 0.44f, 3.2f, 12.0f) * (1.0f + h * 0.12f);
        float length = Math.Clamp(fuselageLengthMeters * 0.56f, 3.8f, 11.5f) * (1.0f + h * 0.12f);
        return new ContactShadowSample(true, width, length, opacity);
    }
}
