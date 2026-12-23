using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Precipitation phase at a sampled atmospheric point.</summary>
public enum PrecipitationKind
{
    None = 0,
    Rain = 1,
    Snow = 2,
}

/// <summary>
/// Geographic applicability of a weather preset. Small local theatres (Normandy, NW France)
/// display <see cref="Local"/> uniform presets; the 4,000 km <c>europe-1944</c> theatre
/// exposes <see cref="Continental"/> multi-region synoptic weather maps.
/// </summary>
public enum WeatherPresetScope
{
    Any = 0,
    Local = 1,
    Continental = 2,
}

/// <summary>
/// One cloud deck specification in MSL metres. Value type so spatial sampling
/// stays allocation-free.
/// </summary>
public readonly record struct CloudLayerSpec
{
    public CloudLayerSpec(
        double baseMslM,
        double topMslM,
        double coverage,
        bool isStormCell = false,
        CloudLayerDetail? detail = null)
    {
        if (!double.IsFinite(baseMslM) || baseMslM < 0.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(baseMslM), "Cloud base MSL must be finite and non-negative.");
        }

        if (!double.IsFinite(topMslM) || topMslM < baseMslM)
        {
            throw new ArgumentOutOfRangeException(
                nameof(topMslM), "Cloud top MSL must be finite and >= baseMslM.");
        }

        if (!double.IsFinite(coverage) || coverage < 0.0 || coverage > 1.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(coverage), "Cloud coverage must be finite and in [0, 1].");
        }

        BaseMslM = baseMslM;
        TopMslM = topMslM;
        Coverage = coverage;
        IsStormCell = isStormCell;
        Detail = detail;
    }

    public double BaseMslM { get; }
    public double TopMslM { get; }
    public double Coverage { get; }
    public bool IsStormCell { get; }

    /// <summary>
    /// Cloud type and shape from schema version 3, or <see langword="null"/>. Averaged layers
    /// (<see cref="WeatherSample"/>) and layers received over network version 1 have none.
    /// </summary>
    public CloudLayerDetail? Detail { get; }
    public bool IsActive => Coverage > 0.0;

    internal static void BakeCanonicalBands(
        CloudLayerSpec[] layers,
        out CloudLayerSpec low,
        out CloudLayerSpec mid,
        out CloudLayerSpec high)
    {
        low = default;
        mid = default;
        high = default;

        for (int i = 0; i < layers.Length; i++)
        {
            CloudLayerSpec layer = layers[i];
            if (layer.Coverage <= 0.0)
            {
                continue;
            }

            if (layer.BaseMslM < 2_500.0)
            {
                low = MergeBand(low, layer);
            }
            else if (layer.BaseMslM < 6_000.0)
            {
                mid = MergeBand(mid, layer);
            }
            else
            {
                high = MergeBand(high, layer);
            }
        }
    }

    private static CloudLayerSpec MergeBand(CloudLayerSpec existing, CloudLayerSpec incoming)
    {
        if (existing.Coverage <= 0.0)
        {
            return incoming;
        }

        double baseMsl = DeterministicMath.Min(existing.BaseMslM, incoming.BaseMslM);
        double topMsl = DeterministicMath.Max(existing.TopMslM, incoming.TopMslM);
        double combined = 1.0 - (1.0 - existing.Coverage) * (1.0 - incoming.Coverage);
        combined = DeterministicMath.Clamp(combined, 0.0, 1.0);
        return new CloudLayerSpec(baseMsl, topMsl, combined, existing.IsStormCell || incoming.IsStormCell);
    }
}

/// <summary>
/// One regional meteorological cell, station, or weather front on the WGS84 globe.
/// Within <see cref="InnerRadiusKm"/> the region has full influence; between
/// <see cref="InnerRadiusKm"/> and <see cref="OuterRadiusKm"/> its influence falls
/// off with a smooth cosine curve; beyond <see cref="OuterRadiusKm"/> it is zero.
/// </summary>
public sealed class WeatherRegion
{
    public const double MinTemperatureOffsetC = -80.0;
    public const double MaxTemperatureOffsetC = 60.0;
    internal const double StandardSeaLevelTempC = 15.0;
    internal const double StandardLapseRateCPerM = 0.0065;

    private readonly CloudLayerSpec[] _cloudLayers;

    public WeatherRegion(
        string name,
        double latDeg,
        double lonDeg,
        double innerRadiusKm,
        double outerRadiusKm,
        double surfaceWindSpeedMs,
        double surfaceWindDirectionDeg,
        double shearExponent = 1.0 / 7.0,
        double gradientHeightM = 300.0,
        double surfaceTurbulence = 0.0,
        double turbulenceScaleHeightM = 150.0,
        double turbulenceFloor = 0.0,
        double? visibilityKm = null,
        double? fogTopMslM = null,
        double surfaceTemperatureOffsetC = 0.0,
        double? freezingLevelMslM = null,
        CloudLayerSpec[]? cloudLayers = null,
        PrecipitationKind? precipitationKind = null,
        double precipitationIntensity = 0.0,
        double thunderstormActivity = 0.0,
        double weight = 1.0,
        WeatherProfile? profile = null)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            throw new ArgumentException("A weather region needs a name.", nameof(name));
        }

        if (!double.IsFinite(latDeg) || latDeg < -90.0 || latDeg > 90.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(latDeg), "Latitude must be finite and in [-90, 90] degrees.");
        }

        if (!double.IsFinite(lonDeg) || lonDeg < -180.0 || lonDeg > 180.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(lonDeg), "Longitude must be finite and in [-180, 180] degrees.");
        }

        if (!double.IsFinite(innerRadiusKm) || innerRadiusKm < 0.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(innerRadiusKm), "Inner radius must be finite and >= 0 km.");
        }

        if (!double.IsFinite(outerRadiusKm) || outerRadiusKm <= 0.0 || outerRadiusKm < innerRadiusKm)
        {
            throw new ArgumentOutOfRangeException(
                nameof(outerRadiusKm), "Outer radius must be finite, > 0 km, and >= innerRadiusKm.");
        }

        if (!double.IsFinite(weight) || weight <= 0.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(weight), "Region weight must be finite and > 0.");
        }

        ValidateAtmosphericParameters(
            surfaceWindSpeedMs,
            surfaceWindDirectionDeg,
            shearExponent,
            gradientHeightM,
            surfaceTurbulence,
            turbulenceScaleHeightM,
            turbulenceFloor,
            visibilityKm,
            fogTopMslM,
            surfaceTemperatureOffsetC,
            freezingLevelMslM,
            precipitationKind,
            precipitationIntensity,
            thunderstormActivity);

        Name = name.Trim();
        LatDeg = latDeg;
        LonDeg = lonDeg;
        InnerRadiusKm = innerRadiusKm;
        OuterRadiusKm = outerRadiusKm;
        Weight = weight;
        SurfaceWindSpeedMs = surfaceWindSpeedMs;
        SurfaceWindDirectionDeg = NormalizeDirection(surfaceWindDirectionDeg);
        ShearExponent = shearExponent;
        GradientHeightM = gradientHeightM;
        SurfaceTurbulence = surfaceTurbulence;
        TurbulenceScaleHeightM = turbulenceScaleHeightM;
        TurbulenceFloor = turbulenceFloor;
        VisibilityKm = visibilityKm;
        FogTopMslM = fogTopMslM;
        SurfaceTemperatureOffsetC = surfaceTemperatureOffsetC;
        FreezingLevelMslM = freezingLevelMslM;
        ExplicitPrecipitationKind = precipitationKind;
        PrecipitationIntensity = precipitationIntensity;
        ThunderstormActivity = thunderstormActivity;
        Profile = profile;

        _cloudLayers = CopyAndValidateCloudLayers(cloudLayers);
        CloudLayerSpec.BakeCanonicalBands(_cloudLayers, out CloudLayerSpec low, out CloudLayerSpec mid, out CloudLayerSpec high);
        LowCloud = low;
        MidCloud = mid;
        HighCloud = high;
    }

    public string Name { get; }
    public double LatDeg { get; }
    public double LonDeg { get; }
    public double InnerRadiusKm { get; }
    public double OuterRadiusKm { get; }
    public double Weight { get; }
    public double SurfaceWindSpeedMs { get; }
    public double SurfaceWindDirectionDeg { get; }
    public double ShearExponent { get; }
    public double GradientHeightM { get; }
    public double SurfaceTurbulence { get; }
    public double TurbulenceScaleHeightM { get; }
    public double TurbulenceFloor { get; }
    public double? VisibilityKm { get; }
    public double? FogTopMslM { get; }
    public double SurfaceTemperatureOffsetC { get; }
    public double? FreezingLevelMslM { get; }
    public IReadOnlyList<CloudLayerSpec> CloudLayers => _cloudLayers;

    /// <summary>Optional measured profile (schema version 3); see <see cref="WeatherPreset.Profile"/>.</summary>
    public WeatherProfile? Profile { get; }

    /// <summary>
    /// Explicit precipitation phase override, or <see langword="null"/> when auto-resolved
    /// from altitude vs <see cref="EffectiveFreezingLevelMslM"/>.
    /// </summary>
    public PrecipitationKind? ExplicitPrecipitationKind { get; }

    public PrecipitationKind PrecipitationKind =>
        PrecipitationIntensity <= 0.0
            ? PrecipitationKind.None
            : ExplicitPrecipitationKind ?? (EffectiveFreezingLevelMslM <= 0.0
                ? PrecipitationKind.Snow
                : PrecipitationKind.Rain);

    public bool AutoResolvePrecipitationPhase =>
        ExplicitPrecipitationKind is null && PrecipitationIntensity > 0.0;

    public double PrecipitationIntensity { get; }
    public double ThunderstormActivity { get; }

    internal CloudLayerSpec LowCloud { get; }
    internal CloudLayerSpec MidCloud { get; }
    internal CloudLayerSpec HighCloud { get; }

    public double EffectiveFreezingLevelMslM =>
        FreezingLevelMslM ?? Profile?.FreezingLevelMslM ?? DeriveFreezingLevelMslM(SurfaceTemperatureOffsetC);

    public Vec3 WindAt(double altitudeAglMeters) =>
        EvaluateWindAt(
            SurfaceWindSpeedMs,
            SurfaceWindDirectionDeg,
            ShearExponent,
            GradientHeightM,
            altitudeAglMeters);

    /// <summary>Wind at a height, from the profile where the region has one.</summary>
    public Vec3 WindAt(double altitudeAglMeters, double altitudeMslMeters) =>
        Profile is { } profile
            ? profile.BlendWind(WindAt(altitudeAglMeters), altitudeAglMeters, altitudeMslMeters, GradientHeightM)
            : WindAt(altitudeAglMeters);

    public double TurbulenceAt(double altitudeAglMeters) =>
        EvaluateTurbulenceAt(
            SurfaceTurbulence,
            TurbulenceScaleHeightM,
            TurbulenceFloor,
            altitudeAglMeters);

    /// <summary>
    /// Cosine spatial falloff factor in [0, 1] at a great-circle distance <paramref name="distanceKm"/>.
    /// </summary>
    public double FalloffAtDistanceKm(double distanceKm)
    {
        if (distanceKm <= InnerRadiusKm)
        {
            return 1.0;
        }

        if (distanceKm >= OuterRadiusKm)
        {
            return 0.0;
        }

        double span = OuterRadiusKm - InnerRadiusKm;
        double t = (distanceKm - InnerRadiusKm) / span;
        return 0.5 * (1.0 + DeterministicMath.Cos(DeterministicMath.Pi * t));
    }

    internal static double DeriveFreezingLevelMslM(double surfaceTemperatureOffsetC)
    {
        double m = (StandardSeaLevelTempC + surfaceTemperatureOffsetC) / StandardLapseRateCPerM;
        return m > 0.0 ? m : 0.0;
    }

    internal static double NormalizeDirection(double degrees)
    {
        double normalized = degrees % 360.0;
        return normalized < 0.0 ? normalized + 360.0 : normalized;
    }

    public static Vec3 EvaluateWindAt(
        double surfaceWindSpeedMs,
        double surfaceWindDirectionDeg,
        double shearExponent,
        double gradientHeightM,
        double altitudeAglMeters)
    {
        if (surfaceWindSpeedMs <= 0.0)
        {
            return Vec3.Zero;
        }

        double height = altitudeAglMeters > 0.0 ? altitudeAglMeters : 0.0;
        double effective = height < gradientHeightM ? height : gradientHeightM;
        double speed = surfaceWindSpeedMs
            * DeterministicMath.Pow(effective / WeatherPreset.ReferenceHeightM, shearExponent);

        double directionRad = surfaceWindDirectionDeg * DeterministicMath.DegToRad;
        double east = -speed * DeterministicMath.Sin(directionRad);
        double north = -speed * DeterministicMath.Cos(directionRad);
        return new Vec3(east, north, 0.0);
    }

    internal static double EvaluateTurbulenceAt(
        double surfaceTurbulence,
        double turbulenceScaleHeightM,
        double turbulenceFloor,
        double altitudeAglMeters)
    {
        if (surfaceTurbulence <= 0.0 && turbulenceFloor <= 0.0)
        {
            return 0.0;
        }

        double height = altitudeAglMeters > 0.0 ? altitudeAglMeters : 0.0;
        double decay = DeterministicMath.Exp(-height / turbulenceScaleHeightM);
        double value = turbulenceFloor + (surfaceTurbulence - turbulenceFloor) * decay;
        return DeterministicMath.Clamp(value, 0.0, 1.0);
    }

    internal static CloudLayerSpec[] CopyAndValidateCloudLayers(CloudLayerSpec[]? cloudLayers)
    {
        if (cloudLayers is null || cloudLayers.Length == 0)
        {
            return Array.Empty<CloudLayerSpec>();
        }

        var copy = new CloudLayerSpec[cloudLayers.Length];
        for (int i = 0; i < cloudLayers.Length; i++)
        {
            CloudLayerSpec c = cloudLayers[i];
            if (!double.IsFinite(c.BaseMslM) || c.BaseMslM < 0.0)
            {
                throw new ArgumentOutOfRangeException(
                    nameof(cloudLayers), $"Cloud layer #{i} baseMslM must be finite and >= 0.");
            }

            if (!double.IsFinite(c.TopMslM) || c.TopMslM < c.BaseMslM)
            {
                throw new ArgumentOutOfRangeException(
                    nameof(cloudLayers), $"Cloud layer #{i} topMslM must be finite and >= baseMslM.");
            }

            if (!double.IsFinite(c.Coverage) || c.Coverage < 0.0 || c.Coverage > 1.0)
            {
                throw new ArgumentOutOfRangeException(
                    nameof(cloudLayers), $"Cloud layer #{i} coverage must be finite and in [0, 1].");
            }

            copy[i] = c;
        }

        return copy;
    }

    internal static void ValidateAtmosphericParameters(
        double surfaceWindSpeedMs,
        double surfaceWindDirectionDeg,
        double shearExponent,
        double gradientHeightM,
        double surfaceTurbulence,
        double turbulenceScaleHeightM,
        double turbulenceFloor,
        double? visibilityKm,
        double? fogTopM,
        double surfaceTemperatureOffsetC,
        double? freezingLevelMslM,
        PrecipitationKind? precipitationKind,
        double precipitationIntensity,
        double thunderstormActivity)
    {
        if (!double.IsFinite(surfaceWindSpeedMs) || surfaceWindSpeedMs < 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(surfaceWindSpeedMs),
                "Surface wind speed must be finite and non-negative.");
        }

        if (!double.IsFinite(surfaceWindDirectionDeg))
        {
            throw new ArgumentOutOfRangeException(nameof(surfaceWindDirectionDeg),
                "Surface wind direction must be finite.");
        }

        if (!double.IsFinite(shearExponent) || shearExponent < 0.0 || shearExponent > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(shearExponent),
                "Shear exponent must be in [0, 1] (the Hellmann 1/7 ≈ 0.143 is typical).");
        }

        if (!double.IsFinite(gradientHeightM) || gradientHeightM <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(gradientHeightM),
                "Gradient height must be finite and positive.");
        }

        if (!double.IsFinite(surfaceTurbulence) || surfaceTurbulence < 0.0 || surfaceTurbulence > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(surfaceTurbulence),
                "Surface turbulence must be in [0, 1].");
        }

        if (!double.IsFinite(turbulenceScaleHeightM) || turbulenceScaleHeightM <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(turbulenceScaleHeightM),
                "Turbulence scale height must be finite and positive.");
        }

        if (!double.IsFinite(turbulenceFloor) || turbulenceFloor < 0.0 || turbulenceFloor > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(turbulenceFloor),
                "Turbulence floor must be in [0, 1].");
        }

        if (turbulenceFloor > surfaceTurbulence)
        {
            throw new ArgumentOutOfRangeException(nameof(turbulenceFloor),
                "Turbulence floor must not exceed the surface turbulence.");
        }

        if (visibilityKm is not null
            && (!double.IsFinite(visibilityKm.Value) || visibilityKm.Value <= 0.0))
        {
            throw new ArgumentOutOfRangeException(nameof(visibilityKm),
                "Visibility must be finite and positive (kilometres).");
        }

        if (fogTopM is not null
            && (!double.IsFinite(fogTopM.Value) || fogTopM.Value <= 0.0))
        {
            throw new ArgumentOutOfRangeException(nameof(fogTopM),
                "Fog/haze top must be finite and positive (metres).");
        }

        if (!double.IsFinite(surfaceTemperatureOffsetC)
            || surfaceTemperatureOffsetC < MinTemperatureOffsetC
            || surfaceTemperatureOffsetC > MaxTemperatureOffsetC)
        {
            throw new ArgumentOutOfRangeException(nameof(surfaceTemperatureOffsetC),
                $"Surface temperature offset must be finite and in [{MinTemperatureOffsetC}, {MaxTemperatureOffsetC}] C.");
        }

        if (freezingLevelMslM is not null
            && (!double.IsFinite(freezingLevelMslM.Value) || freezingLevelMslM.Value < 0.0))
        {
            throw new ArgumentOutOfRangeException(nameof(freezingLevelMslM),
                "Freezing level MSL must be finite and non-negative.");
        }

        if (!double.IsFinite(precipitationIntensity)
            || precipitationIntensity < 0.0
            || precipitationIntensity > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(precipitationIntensity),
                "Precipitation intensity must be finite and in [0, 1].");
        }

        if (precipitationKind == PrecipitationKind.None && precipitationIntensity > 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(precipitationKind),
                "Precipitation intensity > 0 cannot specify PrecipitationKind.None.");
        }

        if (!double.IsFinite(thunderstormActivity)
            || thunderstormActivity < 0.0
            || thunderstormActivity > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(thunderstormActivity),
                "Thunderstorm activity must be finite and in [0, 1].");
        }
    }
}

/// <summary>
/// Allocation-free meteorological sample evaluated at a geodetic position, altitude,
/// and simulation time.
/// </summary>
public readonly record struct WeatherSample(
    double LatitudeDeg,
    double LongitudeDeg,
    double AltitudeMslM,
    double AltitudeAglM,
    Vec3 WindVelocityEnu,
    double WindSpeedMs,
    double WindDirectionDeg,
    double TurbulenceIntensity,
    double? VisibilityKm,
    double? FogTopMslM,
    double SurfaceTemperatureOffsetC,
    double TemperatureK,
    double FreezingLevelMslM,
    CloudLayerSpec LowCloud,
    CloudLayerSpec MidCloud,
    CloudLayerSpec HighCloud,
    double TotalCloudCoverage,
    double LowestCloudBaseMslM,
    double HighestCloudTopMslM,
    bool HasStormCell,
    PrecipitationKind PrecipitationKind,
    double PrecipitationIntensity,
    double RainIntensity,
    double SnowIntensity,
    double ThunderstormActivity,
    double LightningIntensity,
    int ActiveRegionCount)
{
    public bool HasClouds => TotalCloudCoverage > 0.0;

    public int CloudLayerCount =>
        (LowCloud.IsActive ? 1 : 0)
        + (MidCloud.IsActive ? 1 : 0)
        + (HighCloud.IsActive ? 1 : 0);

    public CloudLayerSpec GetCloudLayer(int index)
    {
        if (index < 0)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        int cursor = index;
        if (LowCloud.IsActive)
        {
            if (cursor == 0)
            {
                return LowCloud;
            }

            cursor--;
        }

        if (MidCloud.IsActive)
        {
            if (cursor == 0)
            {
                return MidCloud;
            }

            cursor--;
        }

        if (HighCloud.IsActive && cursor == 0)
        {
            return HighCloud;
        }

        throw new ArgumentOutOfRangeException(nameof(index));
    }

    public double? EffectiveVisibilityKm()
    {
        if (VisibilityKm is null)
        {
            return null;
        }

        double? hazeTopAgl = FogTopMslM is null
            ? null
            : FogTopMslM.Value - (AltitudeMslM - AltitudeAglM);
        if (hazeTopAgl is not null && hazeTopAgl.Value <= 0.0)
        {
            // Above a surface-hugging fog layer: thin exponentially from ground level.
            hazeTopAgl = 0.0;
        }

        return WeatherVisibility.EffectiveVisibilityKm(
            VisibilityKm.Value,
            hazeTopAgl,
            AltitudeAglM > 0.0 ? AltitudeAglM : 0.0);
    }
}
