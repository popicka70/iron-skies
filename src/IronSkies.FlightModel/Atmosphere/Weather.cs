using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// One named weather preset (spec 0012): a surface wind, a power-law wind-shear
/// profile with altitude, a gradient-wind height above which the wind is constant,
/// and a turbulence-intensity profile that is strongest in the boundary layer and
/// fades above it. Immutable and allocation-free to evaluate.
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
/// <para><b>Determinism.</b> <see cref="WindAt"/> and <see cref="TurbulenceAt"/> are
/// evaluated once per tick in the game layer (not in the 240 Hz
/// <c>AircraftSimulator.Step</c>); the resulting double is stored on the simulator as
/// <c>WindVelocityEnu</c> / <c>TurbulenceIntensity</c>. Every call is deterministic and
/// allocation-free: the power law uses <see cref="DeterministicMath.Pow"/> and the
/// turbulence decay uses <see cref="DeterministicMath.Exp"/>, both project-owned
/// polynomial implementations (no <c>System.Math</c> transcendentals, no FMA), so a
/// Linux server and a Windows client compute the same wind from the same preset. The
/// simulation step itself stays free of transcendentals.</para>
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
        string? season = null)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            throw new ArgumentException("A weather preset needs a name.", nameof(name));
        }

        if (surfaceWindSpeedMs < 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(surfaceWindSpeedMs),
                "Surface wind speed must be non-negative.");
        }

        if (shearExponent < 0.0 || shearExponent > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(shearExponent),
                "Shear exponent must be in [0, 1] (the Hellmann 1/7 ≈ 0.143 is typical).");
        }

        if (gradientHeightM <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(gradientHeightM),
                "Gradient height must be positive.");
        }

        if (surfaceTurbulence < 0.0 || surfaceTurbulence > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(surfaceTurbulence),
                "Surface turbulence must be in [0, 1].");
        }

        if (turbulenceScaleHeightM <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(turbulenceScaleHeightM),
                "Turbulence scale height must be positive.");
        }

        if (turbulenceFloor < 0.0 || turbulenceFloor > 1.0)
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
            && (double.IsNaN(visibilityKm.Value) || double.IsInfinity(visibilityKm.Value)
                || visibilityKm.Value <= 0.0))
        {
            throw new ArgumentOutOfRangeException(nameof(visibilityKm),
                "Visibility must be finite and positive (kilometres).");
        }

        if (hazeTopM is not null
            && (double.IsNaN(hazeTopM.Value) || double.IsInfinity(hazeTopM.Value)
                || hazeTopM.Value <= 0.0))
        {
            throw new ArgumentOutOfRangeException(nameof(hazeTopM),
                "Haze top must be finite and positive (metres AGL).");
        }

        Name = name;
        SurfaceWindSpeedMs = surfaceWindSpeedMs;
        SurfaceWindDirectionDeg = NormalizeDirection(surfaceWindDirectionDeg);
        ShearExponent = shearExponent;
        GradientHeightM = gradientHeightM;
        SurfaceTurbulence = surfaceTurbulence;
        TurbulenceScaleHeightM = turbulenceScaleHeightM;
        TurbulenceFloor = turbulenceFloor;
        VisibilityKm = visibilityKm;
        HazeTopM = hazeTopM;
        Season = string.IsNullOrWhiteSpace(season) ? null : season.Trim();
    }

    public string Name { get; }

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

    /// <summary>
    /// Mean wind velocity in the ENU frame (m/s) at the given height above ground level.
    /// The direction is constant with height (no Ekman veer); the speed follows the
    /// Hellmann power law up to <see cref="GradientHeightM"/> and is constant above it.
    /// </summary>
    public Vec3 WindAt(double altitudeAglMeters)
    {
        if (SurfaceWindSpeedMs <= 0.0)
        {
            return Vec3.Zero;
        }

        double height = altitudeAglMeters > 0.0 ? altitudeAglMeters : 0.0;
        double effective = height < GradientHeightM ? height : GradientHeightM;
        double speed = SurfaceWindSpeedMs
            * DeterministicMath.Pow(effective / ReferenceHeightM, ShearExponent);

        double directionRad = SurfaceWindDirectionDeg * DeterministicMath.DegToRad;
        double east = -speed * DeterministicMath.Sin(directionRad);
        double north = -speed * DeterministicMath.Cos(directionRad);
        return new Vec3(east, north, 0.0);
    }

    /// <summary>
    /// Turbulence intensity (0 … 1) at the given height above ground level: the surface
    /// value decaying exponentially to <see cref="TurbulenceFloor"/> with scale height
    /// <see cref="TurbulenceScaleHeightM"/>.
    /// </summary>
    public double TurbulenceAt(double altitudeAglMeters)
    {
        if (SurfaceTurbulence <= 0.0 && TurbulenceFloor <= 0.0)
        {
            return 0.0;
        }

        double height = altitudeAglMeters > 0.0 ? altitudeAglMeters : 0.0;
        double decay = DeterministicMath.Exp(-height / TurbulenceScaleHeightM);
        double value = TurbulenceFloor + (SurfaceTurbulence - TurbulenceFloor) * decay;
        return DeterministicMath.Clamp(value, 0.0, 1.0);
    }

    private static double NormalizeDirection(double degrees)
    {
        double normalized = degrees % 360.0;
        return normalized < 0.0 ? normalized + 360.0 : normalized;
    }
}

/// <summary>
/// A loaded set of <see cref="WeatherPreset"/>s. The game and the dedicated server
/// load the same <c>presets.json</c>; the default preset is <c>calm</c>, which leaves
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

    /// <summary>Parses the <c>presets.json</c> text (the same file the game ships).</summary>
    public static WeatherLibrary Load(string json)
    {
        WeatherFileDto? file = JsonSerializer.Deserialize(
            json, WeatherJsonContext.Default.WeatherFileDto);
        if (file?.Presets is null || file.Presets.Length == 0)
        {
            throw new InvalidDataException("presets.json has no presets.");
        }

        var presets = new WeatherPreset[file.Presets.Length];
        for (int i = 0; i < file.Presets.Length; i++)
        {
            WeatherPresetDto dto = file.Presets[i];
            if (string.IsNullOrWhiteSpace(dto.Name))
            {
                throw new InvalidDataException($"presets.json preset #{i} has no name.");
            }

            presets[i] = new WeatherPreset(
                dto.Name,
                dto.SurfaceWindSpeedMs,
                dto.SurfaceWindDirectionDeg,
                dto.ShearExponent,
                dto.GradientHeightM,
                dto.SurfaceTurbulence,
                dto.TurbulenceScaleHeightM,
                dto.TurbulenceFloor,
                dto.VisibilityKm,
                dto.HazeTopM,
                dto.Season);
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
    public int Version { get; init; }
    public WeatherPresetDto[]? Presets { get; init; }
}

internal sealed class WeatherPresetDto
{
    public string? Name { get; init; }
    public double SurfaceWindSpeedMs { get; init; }
    public double SurfaceWindDirectionDeg { get; init; }
    public double ShearExponent { get; init; }
    public double GradientHeightM { get; init; }
    public double SurfaceTurbulence { get; init; }
    public double TurbulenceScaleHeightM { get; init; }
    public double TurbulenceFloor { get; init; }

    /// <summary>Optional meteorological visibility (km); absent → <see langword="null"/>.</summary>
    public double? VisibilityKm { get; init; }

    /// <summary>Optional haze-layer top (m AGL); absent → <see langword="null"/>.</summary>
    public double? HazeTopM { get; init; }

    /// <summary>Optional visual season name; absent → <see langword="null"/>.</summary>
    public string? Season { get; init; }
}

[JsonSerializable(typeof(WeatherFileDto))]
[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
internal partial class WeatherJsonContext : JsonSerializerContext;