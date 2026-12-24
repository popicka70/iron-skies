using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Koschmieder visibility mapping (spec 0015 remaining work 3, spec 0012 step 7
/// follow-up). The meteorological visibility <c>V</c> is the distance at which the
/// apparent contrast of a black target drops to 5 %; Koschmieder's law gives the
/// extinction coefficient <c>σ = −ln(0.05) / V = 3.912 / V</c> (with <c>V</c> in the
/// same length unit as <c>σ⁻¹</c>). This is the standard meteorological definition of
/// visibility (Koschmieder 1924; the 5 % contrast threshold is the WMO convention).
///
/// <para><b>Haze layer.</b> Haze is a surface-boundary-layer phenomenon: the extinction
/// is roughly constant below a haze/inversion top (typically 1,500–2,500 m AGL) and
/// thins exponentially above it with a scale height (default <see cref="DefaultHazeScaleHeightM"/>),
/// so the effective visibility grows with altitude. This is why a clear day at 6,000 m
/// can see a mountain 200 km away that is invisible from the surface.</para>
///
/// <para><b>Determinism / purity.</b> Every method is pure and allocation-free. The
/// result is <i>visual only</i> (fog density and far-mesh range); it is never fed to the
/// simulator, so it does not affect the deterministic flight model. The game layer and
/// the multiplayer client both evaluate it from the same preset doubles, so both sides
/// derive the same visibility.</para>
/// </summary>
public static class WeatherVisibility
{
    /// <summary>Koschmieder constant <c>−ln(0.05) ≈ 3.912</c> (5 % contrast threshold).</summary>
    public const double KoschmiederConstant = 3.912;

    /// <summary>
    /// Default haze scale height (m AGL): the haze thins by a factor <c>e</c> per scale
    /// height above the haze top. 1,500 m is a representative boundary-layer haze depth
    /// (the 1,500–2,500 m haze/inversion-top range lies within a few e-folds of the
    /// surface value).
    /// </summary>
    public const double DefaultHazeScaleHeightM = 1_500.0;

    /// <summary>
    /// Air that is worse than this visibility holds murk below an inversion: fog, smoke, moist haze. It ends
    /// within a few hundred metres, and above it the view is wide (spec 0086). An estimate.
    /// </summary>
    public const double BackgroundVisibilityKm = 25.0;

    /// <summary>The murk thins by e over this height above the haze top (estimate).</summary>
    public const double MurkScaleHeightM = 180.0;

    /// <summary>Extinction at a height above the haze top as a share of the value below it.</summary>
    public static double ShareAboveHaze(double visibilityKm, double aboveTopM, double scaleHeightM)
    {
        if (aboveTopM <= 0.0)
        {
            return 1.0;
        }

        double background = DeterministicMath.Min(1.0, visibilityKm / BackgroundVisibilityKm);
        return background * DeterministicMath.Exp(-aboveTopM / scaleHeightM)
            + (1.0 - background) * DeterministicMath.Exp(-aboveTopM / MurkScaleHeightM);
    }

    /// <summary>
    /// Koschmieder extinction coefficient (per metre) for a visibility in kilometres:
    /// <c>σ = 3.912 / (V·1000)</c>.
    /// </summary>
    public static double ExtinctionPerMeter(double visibilityKm) =>
        KoschmiederConstant / (visibilityKm * 1_000.0);

    /// <summary>
    /// Effective extinction (per metre) at the given height above ground level: the
    /// surface Koschmieder <c>σ</c>, thinned exponentially above
    /// <paramref name="hazeTopM"/> with <paramref name="scaleHeightM"/>. Below the haze
    /// top (or when no haze top is set) the surface <c>σ</c> applies unchanged.
    /// </summary>
    public static double ExtinctionAtAgl(
        double visibilityKm,
        double? hazeTopM,
        double agl,
        double scaleHeightM = DefaultHazeScaleHeightM)
    {
        double sigma0 = ExtinctionPerMeter(visibilityKm);
        if (hazeTopM is null || agl <= hazeTopM.Value)
        {
            return sigma0;
        }

        return sigma0 * ShareAboveHaze(visibilityKm, agl - hazeTopM.Value, scaleHeightM);
    }

    /// <summary>
    /// Effective visibility (km) at the given AGL after the haze thinning: the surface
    /// visibility divided by the thinning factor, so it grows above the haze top. At or
    /// below the haze top it equals the surface visibility.
    /// </summary>
    public static double EffectiveVisibilityKm(
        double visibilityKm,
        double? hazeTopM,
        double agl,
        double scaleHeightM = DefaultHazeScaleHeightM)
    {
        double sigma = ExtinctionAtAgl(visibilityKm, hazeTopM, agl, scaleHeightM);
        return KoschmiederConstant / sigma / 1_000.0;
    }
}