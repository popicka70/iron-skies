using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Shared altitude- and weather-driven view-range logic (spec 0015 + spec 0024 Phase 3)
/// used by both the single-player <c>Main</c> and the multiplayer <c>MultiplayerMain</c>
/// client.
///
/// <para>It owns the small amount of per-frame state (the current outer range, fog band,
/// the update counter and the 0.5 s tick timer) and the two altitude curves, and it drives
/// the three things that must agree between the two clients: the far-mesh outer radius
/// (<see cref="TerrainWorld.SetViewRange"/>), the camera far plane and the depth-fog /
/// haze band. Regional <see cref="WeatherSample"/> inputs modulate visibility and low fog
/// banks smoothly without causing chunk/mesh pops or altering the <c>calm</c> baseline.</para>
/// </summary>
public sealed class ViewRangeController
{
    // 120 km is beyond the fog horizon and keeps the far/near ratio at ~2.4e6
    // with the 0.05 m cockpit near plane. A 6,000 km far plane (the old
    // heightmap half-extent times three) gave a 1.2e8 ratio, which degenerated
    // the light culler's float frustum planes (`create_frustum_points`) and
    // blanked the cockpit view.
    public const float MaxViewDistance = 120_000.0f;

    private const double TickSeconds = 0.5;
    private const double ChangeThresholdMeters = 750.0;
    private const double FogEndThresholdMeters = 150.0;
    private const double FogBeginThresholdMeters = 80.0;

    private readonly Godot.Environment _environment;
    private readonly Camera3D _camera;
    private readonly TerrainWorld _terrain;
    private readonly Func<double> _aglProvider;
    private readonly Func<WeatherPreset?> _presetProvider;
    private readonly Func<WeatherSample?>? _sampleProvider;
    private readonly bool _legacyFar;

    private double _outerMeters = TerrainWorld.DefaultViewRangeMeters;
    private double _fogBegin = TerrainWorld.DefaultViewRangeMeters * 0.55;
    private double _fogEnd = TerrainWorld.DefaultViewRangeMeters;
    private double _fogDensity = 1.0;
    private double _agl = double.NaN;
    private double _timer;
    private int _updates;

    public ViewRangeController(
        Godot.Environment environment,
        Camera3D camera,
        TerrainWorld terrain,
        Func<double> aglProvider,
        Func<WeatherPreset?> presetProvider,
        bool legacyFar = false,
        Func<WeatherSample?>? sampleProvider = null)
    {
        _environment = environment;
        _camera = camera;
        _terrain = terrain;
        _aglProvider = aglProvider;
        _presetProvider = presetProvider;
        _sampleProvider = sampleProvider;
        _legacyFar = legacyFar;
    }

    /// <summary>Current outer range in metres (the far-mesh radius and far-edge fog end).</summary>
    public double OuterMeters => _outerMeters;

    /// <summary>Last height above ground the range was computed at (metres).</summary>
    public double Agl => _agl;

    /// <summary>Number of range changes applied (drives the log cadence).</summary>
    public int Updates => _updates;

    /// <summary>
    /// Advances the 0.5 s tick and recomputes the range when it elapses. Call once per
    /// physics frame from the owner's <c>_PhysicsProcess</c>.
    /// </summary>
    public void Tick(double delta)
    {
        _timer += delta;
        if (_timer >= TickSeconds)
        {
            _timer = 0.0;
            UpdateViewRange();
        }
    }

    /// <summary>
    /// Visible range by altitude above ground (spec 0015): 100 km at ≤500 m AGL,
    /// 125 km at 3,000 m, 150 km at 6,000 m and above, linear between.
    /// </summary>
    public static double ViewRangeForAltitude(double aglMeters)
    {
        if (aglMeters <= 500.0)
        {
            return 100_000.0;
        }

        if (aglMeters >= 6_000.0)
        {
            return 150_000.0;
        }

        if (aglMeters <= 3_000.0)
        {
            return 100_000.0 + (aglMeters - 500.0) / 2_500.0 * 25_000.0;
        }

        return 125_000.0 + (aglMeters - 3_000.0) / 3_000.0 * 25_000.0;
    }

    /// <summary>
    /// Clear-weather altitude range (spec 0015 remaining work 1): 100 km at ≤500 m AGL
    /// rising to 200 km at 6,000 m, so a clear preset can render distant mountains at
    /// altitude.
    /// </summary>
    public static double ClearViewRangeForAltitude(double aglMeters)
    {
        if (aglMeters <= 500.0)
        {
            return 100_000.0;
        }

        if (aglMeters >= 6_000.0)
        {
            return 200_000.0;
        }

        return 100_000.0 + (aglMeters - 500.0) / 5_500.0 * 100_000.0;
    }

    /// <summary>
    /// Recomputes the outer range, far plane and fog from the current AGL, regional
    /// sample, and preset. <paramref name="force"/> applies the change even when the
    /// outer range moved less than <see cref="ChangeThresholdMeters"/>.
    /// </summary>
    public void UpdateViewRange(bool force = false)
    {
        if (_legacyFar)
        {
            return;
        }

        double rawAgl = _aglProvider();
        if (double.IsNaN(rawAgl))
        {
            return;
        }

        double agl = Math.Max(0.0, rawAgl);

        WeatherPreset? preset = _presetProvider();
        WeatherSample? sample = _sampleProvider?.Invoke();
        double? visibilityKm = sample is { VisibilityKm: double sVis }
            ? sVis
            : preset?.VisibilityKm;
        double? hazeTopAglM = null;
        double aboveCloudClearBlend = 0.0;
        if (sample is { } s)
        {
            double groundM = s.AltitudeMslM - s.AltitudeAglM;
            double? capMsl = s.FogTopMslM;
            if (capMsl is null && s.HighestCloudTopMslM > 0.0)
            {
                capMsl = s.LowCloud.TopMslM > 0.0
                    ? s.LowCloud.TopMslM
                    : s.HighestCloudTopMslM;
            }

            if (capMsl is double effectiveCapMsl)
            {
                hazeTopAglM = Math.Max(0.0, effectiveCapMsl - groundM);
            }

            // Spec 0028: When climbing above the sub-cloud deck, restore clear free-air
            // visibility around the horizon (150-200 km) while the 3D cloud tops themselves
            // naturally obscure or break views of the ground below.
            if (s.HighestCloudTopMslM > 0.0)
            {
                double deckCapMsl = s.LowCloud.TopMslM > 0.0
                    ? s.LowCloud.TopMslM
                    : s.HighestCloudTopMslM;
                if (s.AltitudeMslM > deckCapMsl)
                {
                    aboveCloudClearBlend = WeatherVisualParams.SmoothStep(
                        50.0, 750.0, s.AltitudeMslM - deckCapMsl);
                }
            }
        }
        else
        {
            hazeTopAglM = preset?.HazeTopM;
        }

        double outer;
        double sigma = double.NaN;
        double effectiveVisibilityKm = double.NaN;
        if (visibilityKm is double visKm)
        {
            sigma = WeatherVisibility.ExtinctionAtAgl(visKm, hazeTopAglM, agl);
            if (aboveCloudClearBlend > 1e-6)
            {
                double freeAirSigma = WeatherVisibility.ExtinctionPerMeter(150.0);
                double targetSigma = DeterministicMath.Min(sigma, freeAirSigma);
                sigma = DeterministicMath.Lerp(sigma, targetSigma, aboveCloudClearBlend);
            }

            effectiveVisibilityKm =
                WeatherVisibility.KoschmiederConstant / sigma / 1000.0;
            double clearRange = ClearViewRangeForAltitude(agl);
            double visRange = 1.5 * effectiveVisibilityKm * 1000.0;
            outer = DeterministicMath.Clamp(
                DeterministicMath.Min(clearRange, visRange),
                FarTerrainLod.MinOuterRadiusMeters, FarTerrainLod.MaxOuterRadiusMeters);
        }
        else
        {
            outer = ViewRangeForAltitude(agl);
        }

        if (_terrain.Globe?.ShowHorizon == true)
        {
            outer = FarTerrainLod.HorizonProbeRadiusMeters;
            _environment.FogEnabled = false;
        }

        ComputeFogBand(
            outer, sigma, effectiveVisibilityKm,
            out double fogBegin, out double fogEnd,
            out float fogCurve, out double fogDensity,
            out float fogSkyAffect, out float fogAerialPerspective);

        bool rangeChanged = force || Math.Abs(outer - _outerMeters) >= ChangeThresholdMeters;
        bool fogChanged = rangeChanged
            || Math.Abs(fogEnd - _fogEnd) >= FogEndThresholdMeters
            || Math.Abs(fogBegin - _fogBegin) >= FogBeginThresholdMeters
            || Math.Abs(fogDensity - _fogDensity) >= 0.01;

        if (!rangeChanged && !fogChanged)
        {
            return;
        }

        _agl = agl;
        if (rangeChanged)
        {
            _outerMeters = outer;
            _terrain.SetViewRange(outer);
            _camera.Far = Mathf.Max(MaxViewDistance, (float)outer + 15_000.0f);
        }

        if (!_legacyFar && fogChanged)
        {
            _fogBegin = fogBegin;
            _fogEnd = fogEnd;
            _fogDensity = fogDensity;
            _environment.FogDepthBegin = (float)fogBegin;
            _environment.FogDepthEnd = (float)fogEnd;
            _environment.FogDepthCurve = fogCurve;
            _environment.FogDensity = (float)fogDensity;
            _environment.FogSkyAffect = fogSkyAffect;
            _environment.FogAerialPerspective = fogAerialPerspective;
            _terrain.SetSeaFogParameters(
                fogBegin, fogEnd, fogCurve, fogDensity, fogSkyAffect, fogAerialPerspective);
        }

        if (rangeChanged)
        {
            _updates++;
            if (force || _updates <= 2 || _updates % 5 == 0)
            {
                string visibility = double.IsNaN(effectiveVisibilityKm)
                    ? "alt"
                    : $"{effectiveVisibilityKm:0}";
                string fog = double.IsNaN(sigma) ? "alt" : $"{_environment.FogDensity:0.00}";
                GD.Print($"[view] preset={preset?.Name ?? "none"} visibility={visibility} km "
                         + $"fog={fog} outer={outer / 1000.0:0.0} km agl={agl:0}");
            }
        }
    }

    private static void ComputeFogBand(
        double outer,
        double sigma,
        double effectiveVisibilityKm,
        out double fogBegin,
        out double fogEnd,
        out float fogCurve,
        out double fogDensity,
        out float fogSkyAffect,
        out float fogAerialPerspective)
    {
        if (double.IsNaN(sigma))
        {
            fogBegin = outer * 0.55;
            fogEnd = outer;
            fogCurve = 2.0f;
            fogDensity = 1.0;
            fogSkyAffect = 0.30f;
            fogAerialPerspective = 0.65f;
            return;
        }

        // Preserve calm/breezy/gusty/stormy (>= 9 km visibility) bit-identically.
        if (effectiveVisibilityKm >= 8.5)
        {
            fogBegin = outer * 0.25;
            fogEnd = outer;
            fogCurve = 2.0f;
            double clearDensity = 1.0 - DeterministicMath.Exp(-sigma * (outer - fogBegin));
            fogDensity = DeterministicMath.Clamp(clearDensity, 0.9, 1.0);
            fogSkyAffect = 0.30f;
            fogAerialPerspective = 0.65f;
            return;
        }

        // Dense fog bank / heavy storm / whiteout (< 8.5 km): pull the depth-fog band inward
        // to match the true meteorological visibility V instead of the 30 km min mesh radius.
        double bankWeight = 1.0 - WeatherVisualParams.SmoothStep(1.2, 8.5, effectiveVisibilityKm);
        double visScale = effectiveVisibilityKm < 4.0 ? 1.5 : 2.1;
        double visEnd = DeterministicMath.Clamp(visScale * effectiveVisibilityKm * 1000.0, 500.0, outer);
        fogEnd = visEnd + (outer - visEnd) * (1.0 - bankWeight);
        fogBegin = fogEnd * (0.25 - 0.16 * bankWeight);
        fogCurve = (float)(2.0 - 0.70 * bankWeight);
        double bankDensity = 1.0 - DeterministicMath.Exp(-sigma * (fogEnd - fogBegin));
        fogDensity = DeterministicMath.Clamp(bankDensity, 0.92, 1.0);
        fogSkyAffect = (float)(0.30 + 0.46 * bankWeight);
        fogAerialPerspective = (float)(0.65 - 0.35 * bankWeight);
    }
}
