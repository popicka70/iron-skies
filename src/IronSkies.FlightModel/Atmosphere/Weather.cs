using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// One named weather preset (spec 0012, extended by spec 0024): a surface wind, a
/// power-law wind-shear profile with altitude, a gradient-wind height above which the
/// wind is constant, a turbulence-intensity profile that is strongest in the boundary
/// layer and fades above it, optional Koschmieder visibility/haze, and optional
/// continental <see cref="WeatherRegion"/> cells for spatially varying European weather.
/// Immutable and allocation-free to evaluate.
///
/// <para><b>Conventions.</b> The wind direction is the meteorological <i>from</i>
/// direction in degrees clockwise from true north (0 = wind from the north, 90 = from
/// the east). The wind vector is the direction the air moves <i>toward</i>, so a
/// direction θ gives an ENU velocity of
/// <c>east = −speed·sin θ</c>, <c>north = −speed·cos θ</c>.</para>
///
/// <para><b>Shear.</b> A Hellmann power law <c>V(h) = V₁₀·(h/10)^α</c> with the
/// exponent α ≈ 1/7 over open terrain (Hellmann exponent; the 1/7 power law is the
/// standard open-terrain value, e.g. in the WMO/ESDU wind-engineering notes). The
/// wind is held constant above <see cref="GradientHeightM"/> (the gradient wind).</para>
///
/// <para><b>Turbulence.</b> An exponential decay from the surface value to a free-air
/// floor, <c>I(h) = floor + (surface − floor)·exp(−h/scale)</c>: strongest in the
/// surface boundary layer and fading with height, the qualitative shape used for the
/// low-altitude turbulence intensity in MIL-HDBK-1797 / MIL-F-8785C (the exact
/// standard curve is a refinement; the exponential is the stated shape here).</para>
///
/// <para><b>Visibility (spec 0015 remaining work 3).</b> An optional meteorological
/// visibility <see cref="VisibilityKm"/> (the distance at which contrast drops to 5 %)
/// and an optional haze-layer top <see cref="HazeTopM"/>. Both are optional: when
/// <see cref="VisibilityKm"/> is <see langword="null"/> the preset carries no visibility
/// data and the game falls back to the altitude-only view-range curve (bit-identical to
/// the pre-spec behaviour). The visibility is visual only — it drives fog density and the
/// far-mesh range, never the simulator. See <see cref="WeatherVisibility"/> for the
/// Koschmieder mapping.</para>
///
/// <para><b>Determinism.</b> <see cref="WindAt"/>, <see cref="TurbulenceAt"/>, and
/// <see cref="SampleAt"/> are deterministic and allocation-free, using
/// <see cref="DeterministicMath"/> exclusively (no <c>System.Math</c> transcendentals,
/// no <c>float</c>, no FMA), so a Linux server and a Windows client agree bit-for-bit.</para>
/// </summary>
public sealed class WeatherPreset
{
    /// <summary>Reference height the surface wind is quoted at (the 10 m standard).</summary>
    public const double ReferenceHeightM = 10.0;

    /// <summary>
    /// Height above ground level (m) for the wind/turbulence profile: the MSL altitude
    /// minus the terrain height at the same (x, y). Both the server and the client call
    /// this with the same <c>IGroundSurface</c> (the <c>AirfieldSurface</c> wrapper), so
    /// for the same position they compute the same AGL and therefore the same wind — the
    /// multiplayer prediction contract (spec 0012 step 7). AGL (not MSL) is used because
    /// the wind is a boundary-layer quantity referenced to the surface (the 10 m wind,
    /// the gradient height AGL); the terrain height source is identical on both sides.
    /// </summary>
    public static double WindAltitudeAgl(double mslAltitude, double groundHeight) =>
        mslAltitude - groundHeight;

    public WeatherPreset(
        string name,
        double surfaceWindSpeedMs,
        double surfaceWindDirectionDeg,
        double shearExponent,
        double gradientHeightM,
        double surfaceTurbulence,
        double turbulenceScaleHeightM,
        double turbulenceFloor,
        double? visibilityKm = null,
        double? hazeTopM = null,
        string? season = null,
        string? displayName = null,
        string? summary = null,
        double surfaceTemperatureOffsetC = 0.0,
        double? freezingLevelMslM = null,
        CloudLayerSpec[]? cloudLayers = null,
        PrecipitationKind? precipitationKind = null,
        double precipitationIntensity = 0.0,
        double thunderstormActivity = 0.0,
        WeatherRegion[]? regions = null,
        int? month = null,
        WeatherPresetScope scope = WeatherPresetScope.Any,
        WeatherProfile? profile = null,
        WeatherTimeline? timeline = null,
        RegionalWeatherDynamics dynamics = default)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            throw new ArgumentException("A weather preset needs a name.", nameof(name));
        }

        if (month is not null && (month.Value < 1 || month.Value > 12))
        {
            throw new ArgumentOutOfRangeException(
                nameof(month), "Weather preset month must be null or in [1, 12].");
        }

        WeatherRegion.ValidateAtmosphericParameters(
            surfaceWindSpeedMs,
            surfaceWindDirectionDeg,
            shearExponent,
            gradientHeightM,
            surfaceTurbulence,
            turbulenceScaleHeightM,
            turbulenceFloor,
            visibilityKm,
            hazeTopM,
            surfaceTemperatureOffsetC,
            freezingLevelMslM,
            precipitationKind,
            precipitationIntensity,
            thunderstormActivity);

        if (timeline is not null && regions is { Length: > 0 })
        {
            throw new ArgumentException("A weather preset has regions or a timeline, not both.", nameof(timeline));
        }

        dynamics.Validate();
        if (timeline is not null && dynamics.IsActive)
        {
            throw new ArgumentException("A weather preset has a timeline or regional dynamics, not both.", nameof(dynamics));
        }

        string trimmedName = name.Trim();
        Name = trimmedName;
        DisplayName = string.IsNullOrWhiteSpace(displayName) ? trimmedName : displayName.Trim();
        Summary = string.IsNullOrWhiteSpace(summary) ? null : summary.Trim();
        SurfaceWindSpeedMs = surfaceWindSpeedMs;
        SurfaceWindDirectionDeg = WeatherRegion.NormalizeDirection(surfaceWindDirectionDeg);
        ShearExponent = shearExponent;
        GradientHeightM = gradientHeightM;
        SurfaceTurbulence = surfaceTurbulence;
        TurbulenceScaleHeightM = turbulenceScaleHeightM;
        TurbulenceFloor = turbulenceFloor;
        VisibilityKm = visibilityKm;
        HazeTopM = hazeTopM;
        Season = string.IsNullOrWhiteSpace(season) ? null : season.Trim();
        Month = month;
        Scope = scope;
        Profile = profile;
        Timeline = timeline;
        Dynamics = dynamics;
        SurfaceTemperatureOffsetC = surfaceTemperatureOffsetC;
        FreezingLevelMslM = freezingLevelMslM;
        ExplicitPrecipitationKind = precipitationKind;
        PrecipitationIntensity = precipitationIntensity;
        ThunderstormActivity = thunderstormActivity;

        RegionalMap = new RegionalWeatherMap(
            SurfaceWindSpeedMs,
            SurfaceWindDirectionDeg,
            ShearExponent,
            GradientHeightM,
            SurfaceTurbulence,
            TurbulenceScaleHeightM,
            TurbulenceFloor,
            VisibilityKm,
            HazeTopM,
            SurfaceTemperatureOffsetC,
            FreezingLevelMslM,
            cloudLayers,
            ExplicitPrecipitationKind,
            PrecipitationIntensity,
            ThunderstormActivity,
            regions,
            profile: Profile,
            dynamics: Dynamics);
    }

    public string Name { get; }
    public string DisplayName { get; }
    public string? Summary { get; }

    /// <summary>
    /// Optional temperature, humidity and wind over height (schema version 3), or
    /// <see langword="null"/>. The simulation does not use it yet: that starts together with
    /// network version 2, so that server and client keep calculating the same wind (spec 0082).
    /// </summary>
    public WeatherProfile? Profile { get; }

    /// <summary>Mean wind speed at <see cref="ReferenceHeightM"/> AGL (m/s).</summary>
    public double SurfaceWindSpeedMs { get; }

    /// <summary>Meteorological <i>from</i> direction, degrees clockwise from true north.</summary>
    public double SurfaceWindDirectionDeg { get; }

    /// <summary>Hellmann wind-shear exponent (1/7 ≈ 0.143 over open terrain).</summary>
    public double ShearExponent { get; }

    /// <summary>Height above which the mean wind is constant (the gradient wind), m AGL.</summary>
    public double GradientHeightM { get; }

    /// <summary>Turbulence intensity at the surface, 0 (smooth) … 1 (severe).</summary>
    public double SurfaceTurbulence { get; }

    /// <summary>e-folding height of the turbulence decay with altitude, m AGL.</summary>
    public double TurbulenceScaleHeightM { get; }

    /// <summary>Turbulence intensity above the boundary layer (the free-air floor).</summary>
    public double TurbulenceFloor { get; }

    /// <summary>
    /// Meteorological visibility (km): the distance at which the apparent contrast of a
    /// black target drops to 5 % (Koschmieder). <see langword="null"/> when the preset
    /// carries no visibility data — the game then uses the altitude-only view-range curve
    /// (bit-identical to the pre-spec behaviour). Visual only; never fed to the simulator.
    /// </summary>
    public double? VisibilityKm { get; }

    /// <summary>Optional haze-layer top (m AGL): below it the extinction is the surface value, above
    /// it the haze thins exponentially (see <see cref="WeatherVisibility"/>).
    /// <see langword="null"/> when not set (no haze thinning).
    /// </summary>
    public double? HazeTopM { get; }

    /// <summary>Optional visual season name (<c>summer</c>/<c>autumn</c>/<c>winter</c>); <see langword="null"/> when absent.</summary>
    public string? Season { get; }

    /// <summary>Optional calendar month (<c>1</c> = January … <c>12</c> = December); <see langword="null"/> when unspecified.</summary>
    public int? Month { get; }

    /// <summary>Geographic applicability (<see cref="WeatherPresetScope.Local"/>, <see cref="WeatherPresetScope.Continental"/>, or <see cref="WeatherPresetScope.Any"/>).</summary>
    public WeatherPresetScope Scope { get; }

    /// <summary>Baseline surface temperature offset relative to ISA sea level (°C).</summary>
    public double SurfaceTemperatureOffsetC { get; }

    /// <summary>Optional explicit freezing level (m MSL); <see langword="null"/> derives from ISA + offset.</summary>
    public double? FreezingLevelMslM { get; }

    public double EffectiveFreezingLevelMslM =>
        FreezingLevelMslM ?? Profile?.FreezingLevelMslM
        ?? WeatherRegion.DeriveFreezingLevelMslM(SurfaceTemperatureOffsetC);

    public IReadOnlyList<CloudLayerSpec> CloudLayers => RegionalMap.BaselineCloudLayers;

    /// <summary>
    /// Explicit baseline precipitation phase override, or <see langword="null"/> when
    /// auto-resolved from altitude vs freezing level.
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

    /// <summary>Regional weather cells blended on top of the baseline preset.</summary>
    public IReadOnlyList<WeatherRegion> Regions => RegionalMap.Regions;
    public IReadOnlyList<SynopticSystem> SynopticSystems => RegionalMap.SynopticSystems;

    public double SamplePressureHpa(double latDeg, double lonDeg, double simTimeSec = 0.0) =>
        Timeline is null
            ? RegionalMap.SamplePressureHpa(latDeg, lonDeg, simTimeSec)
            : SynopticFieldModel.EstimateLegacyPressureHpa(
                SampleAt(latDeg, lonDeg, WeatherMapPreviewModel.PreviewSampleAltM, simTimeSec));

    /// <summary>True when the preset carries one or more spatial <see cref="WeatherRegion"/> cells.</summary>
    public bool HasRegions => RegionalMap.Regions.Count > 0;

    /// <summary>
    /// Change over time (spec 0085), or <see langword="null"/>. The other values of the preset then
    /// describe the start; only <see cref="SampleAt"/> follows the change.
    /// </summary>
    public WeatherTimeline? Timeline { get; }

    /// <summary>
    /// Continuous regional advection and diurnal/intensity evolution (spec 0117), or
    /// <see cref="RegionalWeatherDynamics.None"/> for static fixed presets.
    /// </summary>
    public RegionalWeatherDynamics Dynamics { get; }

    /// <summary>
    /// True when the weather depends on place or time, so that only <see cref="SampleAt"/> gives the
    /// right answer and not the fixed values of the preset.
    /// </summary>
    public bool Varies => HasRegions || Timeline is not null || Dynamics.IsActive;

    public RegionalWeatherMap RegionalMap { get; }

    /// <summary>
    /// Mean wind velocity in the ENU frame (m/s) at the given height above ground level.
    /// The direction is constant with height (no Ekman veer); the speed follows the
    /// Hellmann power law up to <see cref="GradientHeightM"/> and is constant above it.
    /// </summary>
    public Vec3 WindAt(double altitudeAglMeters) =>
        WeatherRegion.EvaluateWindAt(
            SurfaceWindSpeedMs,
            SurfaceWindDirectionDeg,
            ShearExponent,
            GradientHeightM,
            altitudeAglMeters);

    /// <summary>Wind at a height, from <see cref="Profile"/> where the preset has one.</summary>
    public Vec3 WindAt(double altitudeAglMeters, double altitudeMslMeters) =>
        Profile is { } profile
            ? profile.BlendWind(WindAt(altitudeAglMeters), altitudeAglMeters, altitudeMslMeters, GradientHeightM)
            : WindAt(altitudeAglMeters);

    /// <summary>
    /// Turbulence intensity (0 … 1) at the given height above ground level: the surface
    /// value decaying exponentially to <see cref="TurbulenceFloor"/> with scale height
    /// <see cref="TurbulenceScaleHeightM"/>.
    /// </summary>
    public double TurbulenceAt(double altitudeAglMeters) =>
        WeatherRegion.EvaluateTurbulenceAt(
            SurfaceTurbulence,
            TurbulenceScaleHeightM,
            TurbulenceFloor,
            altitudeAglMeters);

    /// <summary>
    /// Samples the continental weather field at (<paramref name="latDeg"/>,
    /// <paramref name="lonDeg"/>, <paramref name="altM"/>) and simulation time
    /// <paramref name="simTimeSec"/>. Deterministic and zero-allocation.
    /// </summary>
    public WeatherSample SampleAt(
        double latDeg,
        double lonDeg,
        double altM,
        double simTimeSec,
        double groundHeightM = 0.0) =>
        Timeline is { } timeline
            ? timeline.SampleAt(latDeg, lonDeg, altM, simTimeSec, groundHeightM)
            : RegionalMap.SampleAt(latDeg, lonDeg, altM, simTimeSec, groundHeightM);
}

/// <summary>
/// A loaded set of <see cref="WeatherPreset"/>s. The game and the dedicated server
/// load the same <c>presets.json</c> (plus optional layered preset files via
/// <see cref="WeatherPresetLoader"/>); the default preset is <c>calm</c>, which leaves
/// the wind and turbulence at zero so the pre-spec trajectory is byte-identical.
/// </summary>
public sealed class WeatherLibrary
{
    private readonly Dictionary<string, WeatherPreset> _byName;

    public WeatherLibrary(WeatherPreset[] presets)
    {
        ArgumentNullException.ThrowIfNull(presets);
        if (presets.Length == 0)
        {
            throw new ArgumentException("At least one weather preset is required.", nameof(presets));
        }

        _byName = new Dictionary<string, WeatherPreset>(presets.Length);
        var list = new WeatherPreset[presets.Length];
        for (int i = 0; i < presets.Length; i++)
        {
            WeatherPreset preset = presets[i];
            if (!_byName.TryAdd(preset.Name, preset))
            {
                throw new InvalidDataException($"Duplicate weather preset name '{preset.Name}'.");
            }

            list[i] = preset;
        }

        Presets = list;
    }

    /// <summary>
    /// Parses a manifest (<c>presets.json</c>) or single-preset JSON string, throwing
    /// <see cref="InvalidDataException"/> if the document is malformed or invalid.
    /// </summary>
    public static WeatherLibrary Load(string json)
    {
        var diagnostics = new List<WeatherLoadDiagnostic>();
        if (!WeatherPresetLoader.TryParsePresets(json, "presets.json", out WeatherPreset[] presets, diagnostics)
            || presets.Length == 0)
        {
            string message = diagnostics.Count > 0
                ? diagnostics[0].Message
                : "presets.json has no presets.";
            throw new InvalidDataException(message);
        }

        for (int i = 0; i < diagnostics.Count; i++)
        {
            if (diagnostics[i].Severity == WeatherDiagnosticSeverity.Error)
            {
                throw new InvalidDataException(diagnostics[i].Message);
            }
        }

        return new WeatherLibrary(presets);
    }

    public IReadOnlyList<WeatherPreset> Presets { get; }

    /// <summary>The <c>calm</c> preset (zero wind and turbulence); the default.</summary>
    public WeatherPreset Default => Resolve("calm");

    public WeatherPreset Resolve(string name) =>
        _byName.TryGetValue(name, out WeatherPreset? preset)
            ? preset
            : throw new InvalidDataException($"Unknown weather preset '{name}'.");

    public bool TryResolve(string name, out WeatherPreset preset) =>
        _byName.TryGetValue(name, out preset!);
}

/// <summary>
/// Per-session turbulence seed and the per-aircraft seed derivation shared by the
/// server and the client, so a client's predicted aircraft uses the same gust stream
/// as the server's authoritative copy (spec 0012 multiplayer + turbulence).
/// </summary>
public static class WeatherSeed
{
    /// <summary>Default session seed; the server may override it per launch.</summary>
    public const ulong DefaultSessionSeed = 0x5EED5EED5EED5EEDUL;

    /// <summary>
    /// Derives the per-aircraft random seed from the session seed and the player id.
    /// Both the server (for its authoritative copy) and the client (for its predicted
    /// copy) call this with the same session seed and player id, so the seeded gust
    /// stream is identical and prediction does not drift.
    /// </summary>
    public static ulong DeriveAircraftSeed(ulong sessionSeed, int playerId) =>
        sessionSeed ^ (0x9E3779B97F4A7C15UL * (ulong)(playerId + 1));
}

internal sealed class WeatherFileDto
{
    public int? Version { get; init; }
    public WeatherPresetDto[]? Presets { get; init; }
}

internal sealed class WeatherPresetDto
{
    public int? Version { get; init; }
    public string? Name { get; init; }
    public string? DisplayName { get; init; }
    public string? Summary { get; init; }
    public double? SurfaceWindSpeedMs { get; init; }
    public double? SurfaceWindDirectionDeg { get; init; }
    public double? ShearExponent { get; init; }
    public double? GradientHeightM { get; init; }
    public double? SurfaceTurbulence { get; init; }
    public double? TurbulenceScaleHeightM { get; init; }
    public double? TurbulenceFloor { get; init; }

    /// <summary>Optional meteorological visibility (km); absent → <see langword="null"/>.</summary>
    public double? VisibilityKm { get; init; }

    /// <summary>Optional haze-layer top (m AGL); absent → <see langword="null"/>.</summary>
    public double? HazeTopM { get; init; }

    /// <summary>Optional fog/haze top alias when <see cref="HazeTopM"/> is omitted.</summary>
    public double? FogTopMslM { get; init; }

    /// <summary>Optional visual season name; absent → <see langword="null"/>.</summary>
    public string? Season { get; init; }

    /// <summary>Optional calendar month (1..12); absent → <see langword="null"/>.</summary>
    public int? Month { get; init; }

    /// <summary>Optional geographic scope (<c>"local"</c>, <c>"continental"</c>, or <c>"any"</c>).</summary>
    public string? Scope { get; init; }

    public double? SurfaceTemperatureOffsetC { get; init; }
    public double? FreezingLevelMslM { get; init; }
    public CloudLayerDto[]? CloudLayers { get; init; }
    public WeatherProfileLevelDto[]? Profile { get; init; }
    public string? PrecipitationKind { get; init; }
    public double? PrecipitationIntensity { get; init; }
    public double? ThunderstormActivity { get; init; }
    public WeatherRegionDto[]? Regions { get; init; }
}

internal sealed class WeatherRegionDto
{
    public string? Name { get; init; }
    public double? LatDeg { get; init; }
    public double? LonDeg { get; init; }
    public double? InnerRadiusKm { get; init; }
    public double? OuterRadiusKm { get; init; }
    public double? Weight { get; init; }
    public double? SurfaceWindSpeedMs { get; init; }
    public double? SurfaceWindDirectionDeg { get; init; }
    public double? ShearExponent { get; init; }
    public double? GradientHeightM { get; init; }
    public double? SurfaceTurbulence { get; init; }
    public double? TurbulenceScaleHeightM { get; init; }
    public double? TurbulenceFloor { get; init; }
    public double? VisibilityKm { get; init; }
    public double? FogTopMslM { get; init; }
    public double? SurfaceTemperatureOffsetC { get; init; }
    public double? FreezingLevelMslM { get; init; }
    public CloudLayerDto[]? CloudLayers { get; init; }
    public WeatherProfileLevelDto[]? Profile { get; init; }
    public string? PrecipitationKind { get; init; }
    public double? PrecipitationIntensity { get; init; }
    public double? ThunderstormActivity { get; init; }
}

internal sealed class CloudLayerDto
{
    public double? BaseMslM { get; init; }
    public double? TopMslM { get; init; }
    public double? Coverage { get; init; }
    public bool? IsStormCell { get; init; }

    // Schema version 3.
    public string? Type { get; init; }
    public double? Density { get; init; }
    public double? BaseVariationM { get; init; }
    public double? TopVariationM { get; init; }
    public double? CellSizeKm { get; init; }
    public double? AlignmentDeg { get; init; }
}

/// <summary>One profile level of schema version 3; every field is required.</summary>
internal sealed class WeatherProfileLevelDto
{
    public double? HeightMslM { get; init; }
    public double? TemperatureC { get; init; }
    public double? HumidityPercent { get; init; }
    public double? WindSpeedMs { get; init; }
    public double? WindDirectionDeg { get; init; }
}

[JsonSerializable(typeof(WeatherFileDto))]
[JsonSerializable(typeof(WeatherPresetDto))]
[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
internal partial class WeatherJsonContext : JsonSerializerContext;
