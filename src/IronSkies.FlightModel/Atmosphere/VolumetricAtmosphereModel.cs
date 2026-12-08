using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Pure, clamped volumetric fog and SDFGI lighting parameters derived from solar
/// elevation, meteorological visibility, haze top height, cloud overcast, precipitation,
/// and quality feature flags. All values are deterministic double-precision scalars.
/// </summary>
public readonly record struct VolumetricAtmosphereState(
    bool VolumetricFogEnabled,
    double VolumetricFogDensity,
    double VolumetricFogAlbedoR,
    double VolumetricFogAlbedoG,
    double VolumetricFogAlbedoB,
    double VolumetricFogAnisotropy,
    double VolumetricFogLengthMeters,
    double VolumetricFogSkyAffect,
    double VolumetricFogEmissionR,
    double VolumetricFogEmissionG,
    double VolumetricFogEmissionB,
    double VolumetricFogEmissionEnergy,
    double VolumetricFogGiInject,
    double VolumetricFogAmbientInject,
    double VolumetricFogDetailSpread,
    bool SdfgiEnabled,
    double SdfgiBounceFeedback,
    double SdfgiEnergy,
    double SdfgiCascade0DistanceMeters,
    double SdfgiMaxDistanceMeters,
    double SdfgiMinCellSizeMeters);

/// <summary>
/// Deterministic, zero-allocation atmospheric scatter and indirect-illumination solver
/// coupling weather presets and solar elevation to Godot volumetric fog and SDFGI without
/// degrading clear-daytime terrain visibility.
/// </summary>
public static class VolumetricAtmosphereModel
{
    public const double MinFogDensity = 0.000006;
    public const double MaxFogDensity = 0.004500;
    public const double MinFogLengthMeters = 1200.0;
    public const double MaxFogLengthMeters = 3200.0;
    public const double MaxAnisotropy = 0.90;
    public const double MaxSkyAffect = 0.40;
    public const double MinSdfgiBounce = 0.20;
    public const double MaxSdfgiBounce = 0.55;
    public const double MinSdfgiEnergy = 0.35;
    public const double MaxSdfgiEnergy = 1.00;

    /// <summary>
    /// Computes clamped volumetric fog and SDFGI parameters.
    /// </summary>
    public static VolumetricAtmosphereState Compute(
        double solarElevationDeg,
        double visibilityKm,
        double hazeTopMeters,
        double overcastFactor,
        double precipitationIntensity,
        bool volumetricFogEnabled,
        bool sdfgiEnabled)
    {
        double solarEl = double.IsFinite(solarElevationDeg)
            ? DeterministicMath.Clamp(solarElevationDeg, -90.0, 90.0)
            : 42.0;
        double visKm = double.IsFinite(visibilityKm)
            ? DeterministicMath.Clamp(visibilityKm, 0.2, 200.0)
            : 60.0;
        double hazeTop = double.IsFinite(hazeTopMeters)
            ? DeterministicMath.Clamp(hazeTopMeters, 150.0, 12000.0)
            : 2500.0;
        double overcast = double.IsFinite(overcastFactor)
            ? DeterministicMath.Clamp(overcastFactor, 0.0, 1.0)
            : 0.0;
        double precip = double.IsFinite(precipitationIntensity)
            ? DeterministicMath.Clamp(precipitationIntensity, 0.0, 1.0)
            : 0.0;

        double lowSun = 1.0 - WeatherVisualParams.SmoothStep(0.0, 24.0, solarEl);
        double night = 1.0 - WeatherVisualParams.SmoothStep(-6.0, 0.5, solarEl);
        double golden = lowSun * (1.0 - night);

        double fogFromVis = 1.0 - WeatherVisualParams.SmoothStep(2.0, 18.0, visKm);
        double stormOrFog = DeterministicMath.Clamp(
            DeterministicMath.Max(overcast * 0.65 + precip * 0.55, fogFromVis),
            0.0,
            1.0);

        double fogDensity = 0.0;
        double fogLength = 2400.0;
        double anisotropy = 0.35;
        double skyAffect = 0.0;
        double albedoR = 0.86;
        double albedoG = 0.91;
        double albedoB = 0.97;
        double emissionR = 0.0;
        double emissionG = 0.0;
        double emissionB = 0.0;
        double emissionEnergy = 0.0;
        double giInject = 0.0;
        double ambientInject = 0.0;
        double detailSpread = 2.0;

        if (volumetricFogEnabled)
        {
            double sigma = WeatherVisibility.KoschmiederConstant / (visKm * 1000.0);
            double hazeScale = DeterministicMath.Clamp(2500.0 / hazeTop, 0.50, 1.60);
            double scatterScale = 0.08 + 0.52 * stormOrFog + 0.14 * golden;
            double rawDensity = sigma * scatterScale * hazeScale
                + (0.000018 * golden + 0.000240 * precip) * (1.0 - 0.55 * night);

            fogDensity = DeterministicMath.Clamp(rawDensity, MinFogDensity, MaxFogDensity);
            fogLength = DeterministicMath.Clamp(
                2600.0 - 1100.0 * stormOrFog + 400.0 * golden,
                MinFogLengthMeters,
                MaxFogLengthMeters);

            double rawAniso = 0.32 + 0.42 * golden * (1.0 - overcast * 0.70) - 0.16 * stormOrFog;
            anisotropy = DeterministicMath.Clamp(rawAniso, -MaxAnisotropy, MaxAnisotropy);

            skyAffect = DeterministicMath.Clamp(
                0.06 + 0.26 * stormOrFog + 0.06 * golden,
                0.0,
                MaxSkyAffect);

            // Blend clear -> golden -> storm -> night scatter albedo.
            double r = DeterministicMath.Lerp(0.86, 1.00, golden);
            double g = DeterministicMath.Lerp(0.91, 0.78, golden);
            double b = DeterministicMath.Lerp(0.97, 0.56, golden);

            r = DeterministicMath.Lerp(r, 0.58, stormOrFog * 0.85);
            g = DeterministicMath.Lerp(g, 0.63, stormOrFog * 0.85);
            b = DeterministicMath.Lerp(b, 0.70, stormOrFog * 0.85);

            albedoR = DeterministicMath.Clamp(DeterministicMath.Lerp(r, 0.36, night), 0.10, 1.00);
            albedoG = DeterministicMath.Clamp(DeterministicMath.Lerp(g, 0.46, night), 0.10, 1.00);
            albedoB = DeterministicMath.Clamp(DeterministicMath.Lerp(b, 0.65, night), 0.10, 1.00);

            double emitBlend = DeterministicMath.Clamp(
                stormOrFog * 0.75 + golden * 0.35 + night * 0.25, 0.0, 1.0);
            emissionR = DeterministicMath.Lerp(albedoR, 0.46, 0.35);
            emissionG = DeterministicMath.Lerp(albedoG, 0.50, 0.35);
            emissionB = DeterministicMath.Lerp(albedoB, 0.58, 0.35);
            emissionEnergy = DeterministicMath.Clamp(0.035 * emitBlend * (1.0 - 0.55 * night), 0.0, 0.05);
            giInject = 0.65;
            ambientInject = 0.25;
        }

        double sdfgiBounce = 0.0;
        double sdfgiEnergy = 0.0;
        double minCell = 2.5;
        double cascade0Dist = minCell * 64.0;
        double maxDist = cascade0Dist * 8.0;

        if (sdfgiEnabled)
        {
            sdfgiBounce = DeterministicMath.Clamp(
                0.42 - 0.12 * overcast - 0.14 * night,
                MinSdfgiBounce,
                MaxSdfgiBounce);
            sdfgiEnergy = DeterministicMath.Clamp(
                0.85 - 0.22 * overcast - 0.32 * night,
                MinSdfgiEnergy,
                MaxSdfgiEnergy);
        }

        return new VolumetricAtmosphereState(
            VolumetricFogEnabled: volumetricFogEnabled,
            VolumetricFogDensity: fogDensity,
            VolumetricFogAlbedoR: albedoR,
            VolumetricFogAlbedoG: albedoG,
            VolumetricFogAlbedoB: albedoB,
            VolumetricFogAnisotropy: anisotropy,
            VolumetricFogLengthMeters: fogLength,
            VolumetricFogSkyAffect: skyAffect,
            VolumetricFogEmissionR: emissionR,
            VolumetricFogEmissionG: emissionG,
            VolumetricFogEmissionB: emissionB,
            VolumetricFogEmissionEnergy: emissionEnergy,
            VolumetricFogGiInject: giInject,
            VolumetricFogAmbientInject: ambientInject,
            VolumetricFogDetailSpread: detailSpread,
            SdfgiEnabled: sdfgiEnabled,
            SdfgiBounceFeedback: sdfgiBounce,
            SdfgiEnergy: sdfgiEnergy,
            SdfgiCascade0DistanceMeters: cascade0Dist,
            SdfgiMaxDistanceMeters: maxDist,
            SdfgiMinCellSizeMeters: minCell);
    }
}
