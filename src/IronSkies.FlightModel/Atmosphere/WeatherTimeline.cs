using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>The weather at one moment of a <see cref="WeatherTimeline"/>; without regions of its own.</summary>
public readonly record struct WeatherKey(double TimeSec, WeatherPreset State);

/// <summary>
/// Weather that changes while flying (spec 0085): states at key times with smooth transitions.
/// <para>
/// With a front speed the whole sequence travels over the map. A place that lies further along the way
/// has the same weather later, so the pilot sees the front come and can fly through it.
/// </para>
/// Immutable; the queries do not allocate.
/// </summary>
public sealed class WeatherTimeline
{
    public const int MinKeys = 2;
    public const int MaxKeys = 16;
    public const double MaxTimeSec = 7 * 86_400.0;
    public const double MaxFrontSpeedMs = 40.0;

    private const double MetresPerDegree = RegionalWeatherMap.EarthRadiusKm * 1_000.0 * DeterministicMath.DegToRad;

    private readonly WeatherKey[] _keys;
    private readonly double _secPerDegNorth, _secPerDegEast;

    /// <param name="keys">Two or more states in the order of time.</param>
    /// <param name="frontSpeedMs">0 when the weather changes everywhere at the same time.</param>
    /// <param name="frontTowardDeg">Compass direction in which the weather travels.</param>
    /// <param name="refLatDeg">Latitude where the key times apply without any delay.</param>
    /// <param name="refLonDeg">Longitude of that place.</param>
    public WeatherTimeline(
        ReadOnlySpan<WeatherKey> keys, double frontSpeedMs = 0.0, double frontTowardDeg = 0.0,
        double refLatDeg = 0.0, double refLonDeg = 0.0)
    {
        if (keys.Length is < MinKeys or > MaxKeys)
        {
            throw new ArgumentException($"A timeline needs {MinKeys} to {MaxKeys} keys (got {keys.Length}).", nameof(keys));
        }

        if (!(frontSpeedMs >= 0.0 && frontSpeedMs <= MaxFrontSpeedMs) || !double.IsFinite(frontTowardDeg)
            || !(DeterministicMath.Abs(refLatDeg) <= 85.0) || !(DeterministicMath.Abs(refLonDeg) <= 180.0))
        {
            throw new ArgumentException("The movement of the timeline is outside its limits.");
        }

        _keys = keys.ToArray();
        for (int i = 0; i < _keys.Length; i++)
        {
            WeatherKey key = _keys[i];
            if (key.State is null || key.State.HasRegions || key.State.Timeline is not null)
            {
                throw new ArgumentException($"Timeline key #{i} needs a state without regions and without a timeline.", nameof(keys));
            }

            if (!(DeterministicMath.Abs(key.TimeSec) <= MaxTimeSec) || (i > 0 && key.TimeSec <= _keys[i - 1].TimeSec))
            {
                throw new ArgumentException($"Timeline key #{i}: the times must increase.", nameof(keys));
            }
        }

        FrontSpeedMs = frontSpeedMs;
        FrontTowardDeg = WeatherRegion.NormalizeDirection(frontTowardDeg);
        RefLatDeg = refLatDeg;
        RefLonDeg = refLonDeg;
        if (frontSpeedMs > 0.1)
        {
            double angle = FrontTowardDeg * DeterministicMath.DegToRad;
            _secPerDegNorth = DeterministicMath.Cos(angle) * MetresPerDegree / frontSpeedMs;
            _secPerDegEast = DeterministicMath.Sin(angle) * MetresPerDegree
                * DeterministicMath.Cos(refLatDeg * DeterministicMath.DegToRad) / frontSpeedMs;
        }
    }

    public IReadOnlyList<WeatherKey> Keys => _keys;
    public double FrontSpeedMs { get; }
    public double FrontTowardDeg { get; }
    public double RefLatDeg { get; }
    public double RefLonDeg { get; }

    /// <summary>Time of the sequence at a place: simulation time less the travel time to it.</summary>
    public double LocalTimeSec(double latDeg, double lonDeg, double simTimeSec) =>
        simTimeSec - (latDeg - RefLatDeg) * _secPerDegNorth - (lonDeg - RefLonDeg) * _secPerDegEast;

    /// <summary>
    /// The two keys around a moment at a place; the state is <paramref name="first"/> with the share
    /// 1 − <paramref name="secondShare"/> and <paramref name="second"/> with the rest.
    /// </summary>
    public void Locate(
        double latDeg, double lonDeg, double simTimeSec, out int first, out int second, out double secondShare) =>
        Locate(LocalTimeSec(latDeg, lonDeg, simTimeSec), out first, out second, out secondShare);

    private void Locate(double time, out int first, out int second, out double secondShare)
    {
        int last = _keys.Length - 1;
        if (!(time > _keys[0].TimeSec))
        {
            (first, second, secondShare) = (0, 0, 0.0);
            return;
        }

        if (time >= _keys[last].TimeSec)
        {
            (first, second, secondShare) = (last, last, 0.0);
            return;
        }

        second = 1;
        while (_keys[second].TimeSec < time)
        {
            second++;
        }

        first = second - 1;
        double t = (time - _keys[first].TimeSec) / (_keys[second].TimeSec - _keys[first].TimeSec);
        secondShare = t * t * (3.0 - 2.0 * t); // no sudden change of speed at a key
    }

    /// <summary>The weather at a place and moment.</summary>
    internal WeatherSample SampleAt(
        double latDeg, double lonDeg, double altMslM, double simTimeSec, double groundHeightM)
    {
        Locate(latDeg, lonDeg, simTimeSec, out int first, out int second, out double share);
        WeatherSample a = _keys[first].State.SampleAt(latDeg, lonDeg, altMslM, simTimeSec, groundHeightM);
        if (share <= 0.0)
        {
            return a;
        }

        WeatherSample b = _keys[second].State.SampleAt(latDeg, lonDeg, altMslM, simTimeSec, groundHeightM);
        return RegionalWeatherMap.Mix(in a, in b, share);
    }

    /// <summary>
    /// The state at one moment as a preset without a timeline, for constant weather and for the values
    /// that a preset shows before the flight. Allocates.
    /// </summary>
    public WeatherPreset StateAt(double timeSec, string name, string? displayName = null, string? summary = null)
    {
        Locate(timeSec, out int first, out int second, out double t);
        WeatherPreset a = _keys[first].State, b = _keys[second].State;
        double Mix(double x, double y) => x + (y - x) * t;
        double? MixOptional(double? x, double? y) => x is { } p && y is { } q ? Mix(p, q) : t < 0.5 ? x : y;
        Vec3 wind = a.WindAt(WeatherPreset.ReferenceHeightM) * (1.0 - t) + b.WindAt(WeatherPreset.ReferenceHeightM) * t;
        double? visibility = a.VisibilityKm is { } va && b.VisibilityKm is { } vb
            ? 1.0 / Mix(1.0 / va, 1.0 / vb) // haze mixes, not distance
            : t < 0.5 ? a.VisibilityKm : b.VisibilityKm;
        return new WeatherPreset(
            name, wind.Length,
            wind.Length > 1e-6 ? DeterministicMath.Atan2(-wind.X, -wind.Y) / DeterministicMath.DegToRad : a.SurfaceWindDirectionDeg,
            a.ShearExponent, Mix(a.GradientHeightM, b.GradientHeightM),
            Mix(a.SurfaceTurbulence, b.SurfaceTurbulence), Mix(a.TurbulenceScaleHeightM, b.TurbulenceScaleHeightM),
            Mix(a.TurbulenceFloor, b.TurbulenceFloor), visibility, MixOptional(a.HazeTopM, b.HazeTopM),
            a.Season, displayName, summary, Mix(a.SurfaceTemperatureOffsetC, b.SurfaceTemperatureOffsetC),
            MixOptional(a.FreezingLevelMslM, b.FreezingLevelMslM), MixLayers(a.CloudLayers, b.CloudLayers, t),
            t < 0.5 ? a.ExplicitPrecipitationKind : b.ExplicitPrecipitationKind,
            Mix(a.PrecipitationIntensity, b.PrecipitationIntensity),
            Mix(a.ThunderstormActivity, b.ThunderstormActivity), regions: null, a.Month, a.Scope,
            t < 0.5 ? a.Profile : b.Profile);
    }

    /// <summary>
    /// Share of a layer while one state of the sky changes to the next. Between two closed layers the new
    /// one grows below the old one before that goes; if both were half there, the sky would open.
    /// </summary>
    internal static double FadeShare(double cover, double share)
    {
        double closed = DeterministicMath.Clamp((cover - 0.7) / 0.2, 0.0, 1.0);
        return share + (DeterministicMath.Min(1.0, 2.0 * share) - share) * closed;
    }

    // Layers of the same type become one; the others appear or fade with their own cover.
    private static CloudLayerSpec[] MixLayers(IReadOnlyList<CloudLayerSpec> from, IReadOnlyList<CloudLayerSpec> to, double t)
    {
        var result = new List<CloudLayerSpec>();
        var used = new bool[to.Count];
        foreach (CloudLayerSpec a in from)
        {
            int match = -1;
            for (int i = 0; i < to.Count && match < 0; i++)
            {
                match = !used[i] && to[i].Detail?.Type == a.Detail?.Type && to[i].IsStormCell == a.IsStormCell ? i : -1;
            }

            if (match < 0)
            {
                result.Add(WithCover(in a, a.Coverage * FadeShare(a.Coverage, 1.0 - t)));
                continue;
            }

            used[match] = true;
            CloudLayerSpec b = to[match];
            result.Add(new CloudLayerSpec(
                a.BaseMslM + (b.BaseMslM - a.BaseMslM) * t, a.TopMslM + (b.TopMslM - a.TopMslM) * t,
                DeterministicMath.Min(
                    DeterministicMath.Max(a.Coverage, b.Coverage),
                    a.Coverage * FadeShare(a.Coverage, 1.0 - t) + b.Coverage * FadeShare(b.Coverage, t)), a.IsStormCell, t < 0.5 ? a.Detail : b.Detail));
        }

        for (int i = 0; i < to.Count; i++)
        {
            if (!used[i])
            {
                CloudLayerSpec added = to[i];
                result.Add(WithCover(in added, added.Coverage * FadeShare(added.Coverage, t)));
            }
        }

        return [.. result.Where(l => l.Coverage > 0.004).OrderBy(l => l.BaseMslM)];
    }

    private static CloudLayerSpec WithCover(in CloudLayerSpec layer, double cover) =>
        new(layer.BaseMslM, layer.TopMslM, cover, layer.IsStormCell, layer.Detail);
}
