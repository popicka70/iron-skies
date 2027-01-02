using System;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Engine-free, zero-allocation exterior Perspex/Plexiglas/Lucite canopy glazing
/// classifier and optical profile table covering all 26 flyable aircraft.
/// Preserves <c>spitfire-mk9</c> showcase exterior canopy constants bit-for-bit.
/// </summary>
public static class FleetCanopyGlassModel
{
    public const float SpitfireBaseOpacity = 0.055f;
    public const float SpitfireFresnelGain = 0.64f;
    public const float SpitfireEnvReflectionStrength = 0.72f;
    public const float SpitfireGlassRoughness = 0.024f;
    public const float SpitfireEdgeStrength = 0.0f;
    public const float SpitfireGrimeStrength = 0.012f;
    public const float SpitfireLocalReflectionStrength = 0.95f;
    public const float SpitfireOpticalTintR = 0.020f;
    public const float SpitfireOpticalTintG = 0.045f;
    public const float SpitfireOpticalTintB = 0.038f;

    /// <summary>
    /// Optical shader parameters for <c>spitfire_canopy_glass.gdshader</c> in exterior mode.
    /// </summary>
    public readonly record struct ExteriorGlassProfile(
        float BaseOpacity,
        float FresnelGain,
        float EnvReflectionStrength,
        float GlassRoughness,
        float EdgeStrength,
        float GrimeStrength,
        float LocalReflectionStrength,
        bool UseSpitfireLocalReflectionTex,
        float OpticalTintR,
        float OpticalTintG,
        float OpticalTintB);

    // Exact legacy showcase constants for Spitfire LF Mk IX (bit-for-bit invariant).
    private static readonly ExteriorGlassProfile SpitfireMk9Profile = new(
        BaseOpacity: SpitfireBaseOpacity,
        FresnelGain: SpitfireFresnelGain,
        EnvReflectionStrength: SpitfireEnvReflectionStrength,
        GlassRoughness: SpitfireGlassRoughness,
        EdgeStrength: SpitfireEdgeStrength,
        GrimeStrength: SpitfireGrimeStrength,
        LocalReflectionStrength: SpitfireLocalReflectionStrength,
        UseSpitfireLocalReflectionTex: true,
        OpticalTintR: SpitfireOpticalTintR,
        OpticalTintG: SpitfireOpticalTintG,
        OpticalTintB: SpitfireOpticalTintB);

    // Blown acrylic teardrop/bubble canopies (P-51D, P-47D, Spitfire Mk XIV, Tempest V, Typhoon IB):
    // crisp, ultra-clear moulded Lucite/Perspex with vivid curved Fresnel sky reflections.
    private static readonly ExteriorGlassProfile BubbleFighterProfile = new(
        BaseOpacity: 0.052f,
        FresnelGain: 0.66f,
        EnvReflectionStrength: 0.76f,
        GlassRoughness: 0.022f,
        EdgeStrength: 0.0f,
        GrimeStrength: 0.010f,
        LocalReflectionStrength: 0.0f,
        UseSpitfireLocalReflectionTex: false,
        OpticalTintR: 0.018f,
        OpticalTintG: 0.042f,
        OpticalTintB: 0.044f);

    // Framed / faceted single-seat fighter & jet canopies (Bf 109 G-6/K-4, Fw 190 A-8/D-9, Me 262, P-38J):
    // subtle greenish crown-glass / Plexiglas optical absorption with clean grazing Fresnel sheen.
    private static readonly ExteriorGlassProfile FramedFighterProfile = new(
        BaseOpacity: 0.058f,
        FresnelGain: 0.62f,
        EnvReflectionStrength: 0.70f,
        GlassRoughness: 0.026f,
        EdgeStrength: 0.0f,
        GrimeStrength: 0.014f,
        LocalReflectionStrength: 0.0f,
        UseSpitfireLocalReflectionTex: false,
        OpticalTintR: 0.022f,
        OpticalTintG: 0.044f,
        OpticalTintB: 0.040f);

    // Twin-engine glazed-nose / greenhouse bombers, heavy fighters & recon jets
    // (Ar 234 B-2, Bf 110 G-4, He 111 H-16, Ju 88 A-4, Mosquito FB VI, A-20G, B-25J, B-26B):
    // clear moulded Perspex/Plexiglas nose cones, stepped greenhouses, and turret domes.
    private static readonly ExteriorGlassProfile GlazedTwinProfile = new(
        BaseOpacity: 0.064f,
        FresnelGain: 0.64f,
        EnvReflectionStrength: 0.72f,
        GlassRoughness: 0.028f,
        EdgeStrength: 0.0f,
        GrimeStrength: 0.016f,
        LocalReflectionStrength: 0.0f,
        UseSpitfireLocalReflectionTex: false,
        OpticalTintR: 0.020f,
        OpticalTintG: 0.046f,
        OpticalTintB: 0.042f);

    // Four-engine heavy bombers & multi-engine transports
    // (B-17G, B-24J, Lancaster B I, Halifax B III, C-47, Ju 52/3m):
    // thick laminated cockpit windscreens, glazed noses, and ball/dorsal/tail Perspex turrets.
    private static readonly ExteriorGlassProfile HeavyBomberProfile = new(
        BaseOpacity: 0.068f,
        FresnelGain: 0.66f,
        EnvReflectionStrength: 0.74f,
        GlassRoughness: 0.030f,
        EdgeStrength: 0.0f,
        GrimeStrength: 0.018f,
        LocalReflectionStrength: 0.0f,
        UseSpitfireLocalReflectionTex: false,
        OpticalTintR: 0.022f,
        OpticalTintG: 0.048f,
        OpticalTintB: 0.044f);

    /// <summary>
    /// Returns <see langword="true"/> when <paramref name="materialName"/> names a transparent
    /// exterior canopy, greenhouse, glazed-nose, windscreen, or turret Perspex surface on
    /// <paramref name="aircraftId"/>. Allocation-free (no string allocations or regex).
    /// </summary>
    /// <remarks>
    /// Excludes opaque structural materials (<c>airframe</c>, <c>frame</c>, <c>frame_ext</c>,
    /// <c>tail_lens</c>, <c>port_lens</c>, <c>starboard_lens</c>, <c>interior</c>,
    /// <c>aft_glass</c>), fuselage skin-backed recessed side window patches (<c>window</c>),
    /// and internal reflector-gunsight combiner optics (<c>optical_glass</c> on fighters where
    /// it only labels the Revi/Stuvi/N-3B gunsight lens).
    /// </remarks>
    public static bool IsExteriorCanopyGlassMaterial(string? aircraftId, string? materialName)
    {
        if (string.IsNullOrEmpty(materialName))
        {
            return false;
        }

        ReadOnlySpan<char> mat = materialName.AsSpan().Trim();
        if (mat.IsEmpty)
        {
            return false;
        }

        ReadOnlySpan<char> id = string.IsNullOrEmpty(aircraftId)
            ? ReadOnlySpan<char>.Empty
            : aircraftId.AsSpan().Trim();

        // Strict Spitfire LF Mk IX invariance: only "glass" (never opaque "aft_glass").
        if (id.Equals("spitfire-mk9", StringComparison.OrdinalIgnoreCase))
        {
            return mat.Equals("glass", StringComparison.OrdinalIgnoreCase);
        }

        if (mat.Equals("glass", StringComparison.OrdinalIgnoreCase)
            || mat.Equals("perspex", StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        // On multi-engine bombers/transports, "optical_glass" is exterior nose glazing,
        // turret domes, ball turret glazing, bomb-aimer nose panes, and pilot windscreens.
        // On fighters/heavy fighters (p47d-25, bf110-g4, ju88-a4), it is internal gunsight glass.
        if (mat.Equals("optical_glass", StringComparison.OrdinalIgnoreCase))
        {
            return UsesOpticalGlassForExteriorGlazing(id);
        }

        return false;
    }

    private static bool UsesOpticalGlassForExteriorGlazing(ReadOnlySpan<char> id)
    {
        return id.Equals("a20g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b17g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b25j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b26b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("c47", StringComparison.OrdinalIgnoreCase)
            || id.Equals("halifax-b3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("wellington-bx", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he111-h16", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju52-3m", StringComparison.OrdinalIgnoreCase)
            || id.Equals("lancaster-b1", StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>
    /// Returns the calibrated exterior Fresnel Perspex shader profile for
    /// <paramref name="aircraftId"/>. Allocation-free; preserves <c>spitfire-mk9</c>
    /// legacy showcase constants bit-for-bit.
    /// </summary>
    public static ExteriorGlassProfile GetExteriorGlassParams(string? aircraftId)
    {
        if (string.IsNullOrEmpty(aircraftId))
        {
            return FramedFighterProfile;
        }

        ReadOnlySpan<char> id = aircraftId.AsSpan().Trim();
        if (id.Equals("spitfire-mk9", StringComparison.OrdinalIgnoreCase))
        {
            return SpitfireMk9Profile;
        }

        if (id.Equals("p51d-25", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p47d-25", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk14", StringComparison.OrdinalIgnoreCase)
            || id.Equals("tempest-v", StringComparison.OrdinalIgnoreCase)
            || id.Equals("typhoon-1b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("me163-b1a", StringComparison.OrdinalIgnoreCase)
            || id.Equals("la5fn", StringComparison.OrdinalIgnoreCase)
            || id.Equals("la7", StringComparison.OrdinalIgnoreCase)
            || id.Equals("yak3", StringComparison.OrdinalIgnoreCase))
        {
            return BubbleFighterProfile;
        }

        if (id.Equals("bf109-f2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("hurricane-mk2b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("yak1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("yak9", StringComparison.OrdinalIgnoreCase)
            || id.Equals("il2m3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk2a", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-g6", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-k4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju87d", StringComparison.OrdinalIgnoreCase)
            || id.Equals("hs129", StringComparison.OrdinalIgnoreCase)
            || id.Equals("po2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fokker-dr1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("albatros-dva", StringComparison.OrdinalIgnoreCase)
            || id.Equals("nieuport-17", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sopwith-triplane", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sopwith-camel", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-a8", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-d9", StringComparison.OrdinalIgnoreCase)
            || id.Equals("me262-a1a", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ho229-v3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p38j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p39q", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p47b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("i16", StringComparison.OrdinalIgnoreCase)
            || id.Equals("a6m2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("a6m5", StringComparison.OrdinalIgnoreCase)
            || id.Equals("d3a1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("cr42", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ki43", StringComparison.OrdinalIgnoreCase)
            || id.Equals("mc202", StringComparison.OrdinalIgnoreCase))
        {
            return FramedFighterProfile;
        }

        if (id.Equals("ar234-b2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf110-g4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he111-h16", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju88-a4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("mosquito-fb6", StringComparison.OrdinalIgnoreCase)
            || id.Equals("a20g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b25j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b26b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("pe2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("il4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("tu2", StringComparison.OrdinalIgnoreCase))
        {
            return GlazedTwinProfile;
        }

        if (id.Equals("b17g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b24j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("lancaster-b1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("halifax-b3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("wellington-bx", StringComparison.OrdinalIgnoreCase)
            || id.Equals("c47", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju52-3m", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sm79", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he177", StringComparison.OrdinalIgnoreCase)
            || id.Equals("g4m1", StringComparison.OrdinalIgnoreCase))
        {
            return HeavyBomberProfile;
        }

        return FramedFighterProfile;
    }

    /// <summary>
    /// Computes the shader <c>env_night</c> coupling factor in [0, 1] from solar elevation
    /// and the active <see cref="SkyAtmosphereState.NightFactor"/>. Strictly <c>0.0</c> at
    /// midday and above-horizon dawn/dusk (&gt;= +0.25 deg) so daytime/golden-hour glass stays
    /// bit-identical, ramping smoothly to <c>1.0</c> across civil/nautical twilight into night.
    /// </summary>
    public static float ComputeCanopyNightFactor(float sunElevationDegrees, float stateNightFactor = 0.0f)
    {
        float fromElev = float.IsFinite(sunElevationDegrees)
            ? SkyAtmosphereModel.NightFactor(sunElevationDegrees)
            : 0.0f;
        float fromState = float.IsFinite(stateNightFactor)
            ? Math.Clamp(stateNightFactor, 0.0f, 1.0f)
            : 0.0f;
        return Math.Clamp(MathF.Max(fromElev, fromState), 0.0f, 1.0f);
    }
}
