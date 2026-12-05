using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Shared altitude- and weather-driven view-range logic (spec 0015) used by both the
/// single-player <c>Main</c> and the multiplayer <c>MultiplayerMain</c> client.
///
/// <para>It owns the small amount of per-frame state (the current outer range, the
/// update counter and the 0.5 s tick timer) and the two altitude curves, and it drives
/// the three things that must agree between the two clients: the far-mesh outer radius
/// (<see cref="TerrainWorld.SetViewRange"/>), the camera far plane and the depth-fog /
/// haze band. The single-player behaviour is bit-identical to the pre-extraction code:
/// the same <c>[view]</c> log line and the same numbers for calm / stormy / 6,000 m.</para>
///
/// <para>The caller supplies the current height above ground (or <see cref="double.NaN"/>
/// when the local simulator does not exist yet) and the current weather preset (or
/// <see cref="null"/> before the multiplayer weather message lands). An absent preset
/// keeps the altitude-only curve, so the pre-spec behaviour is unchanged.</para>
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

    private readonly Godot.Environment _environment;
    private readonly Camera3D _camera;
    private readonly TerrainWorld _terrain;
    private readonly Func<double> _aglProvider;
    private readonly Func<WeatherPreset?> _presetProvider;
    private readonly bool _legacyFar;

    private double _outerMeters = TerrainWorld.DefaultViewRangeMeters;
    private double _agl = double.NaN;
    private double _timer;
    private int _updates;

    public ViewRangeController(
        Godot.Environment environment,
        Camera3D camera,
        TerrainWorld terrain,
        Func<double> aglProvider,
        Func<WeatherPreset?> presetProvider,
        bool legacyFar = false)
    {
        _environment = environment;
        _camera = camera;
        _terrain = terrain;
        _aglProvider = aglProvider;
        _presetProvider = presetProvider;
        _legacyFar = legacyFar;
    }

    /// <summary>Current outer range in metres (the far-mesh radius and fog end).</summary>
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
    /// 125 km at 3,000 m, 150 km at 6,000 m and above, linear between. The low
    /// band is deliberately 100 km rather than the brief's illustrative 40 km:
    /// the Zugspitze is 92 km from Munich and the owner's request is to see it
    /// from low level too; denser low-altitude haze keeps the near field the same.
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
    /// altitude. Used only when the preset carries a visibility; the pre-spec
    /// <see cref="ViewRangeForAltitude"/> (100–150 km) is used when it does not, so an
    /// absent visibility key is bit-identical to the pre-spec behaviour.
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
    /// Recomputes the outer range, far plane and fog from the current AGL and preset.
    /// <paramref name="force"/> applies the change even when the outer range moved less
    /// than <see cref="ChangeThresholdMeters"/> (used once at spawn / on the weather
    /// message so the <c>[view]</c> line is logged immediately).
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

        // The outer band and the fog come from the preset visibility when it is set
        // (spec 0015 remaining work 3); without it the altitude-only curve is used
        // (bit-identical to the pre-spec behaviour). The visibility is visual only.
        WeatherPreset? preset = _presetProvider();
        double outer;
        double sigma = double.NaN;
        double effectiveVisibilityKm = double.NaN;
        if (preset?.VisibilityKm is double visibilityKm)
        {
            // Koschmieder extinction at the camera AGL, thinned above the haze top.
            sigma = WeatherVisibility.ExtinctionAtAgl(
                visibilityKm, preset.HazeTopM, agl);
            effectiveVisibilityKm =
                WeatherVisibility.KoschmiederConstant / sigma / 1000.0;
            // Render 1.5x the effective visibility (a smooth fade past the 5 % contrast
            // distance), capped by the clear-weather altitude range and the 200 km far-mesh
            // limit, and never below the near-mesh minimum.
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
            // At 8 km the sea tangent is beyond the normal weather/LOD cap.
            outer = FarTerrainLod.HorizonProbeRadiusMeters;
            _environment.FogEnabled = false;
        }

        if (!force && Math.Abs(outer - _outerMeters) < ChangeThresholdMeters)
        {
            return;
        }

        _outerMeters = outer;
        _agl = agl;
        _terrain.SetViewRange(outer);
        _camera.Far = Mathf.Max(MaxViewDistance, (float)outer + 15_000.0f);
        if (!_legacyFar)
        {
            if (!double.IsNaN(sigma))
            {
                // Koschmieder fog: clear to a quarter of the range, then ramping to the
                // Koschmieder opacity over the rest so the far-mesh edge is hidden. The
                // 0.9 floor keeps the edge >= 90 % hazed even in clear air at altitude.
                double begin = outer * 0.25;
                double density = 1.0 - DeterministicMath.Exp(-sigma * (outer - begin));
                _environment.FogDepthBegin = (float)begin;
                _environment.FogDepthEnd = (float)outer;
                _environment.FogDepthCurve = 2.0f;
                _environment.FogDensity =
                    (float)DeterministicMath.Clamp(density, 0.9, 1.0);
            }
            else
            {
                // No visibility data: today's altitude-curve fog (bit-identical).
                _environment.FogDepthBegin = (float)(outer * 0.55);
                _environment.FogDepthEnd = (float)outer;
                _environment.FogDepthCurve = 2.0f;
                _environment.FogDensity = 1.0f;
            }
        }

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