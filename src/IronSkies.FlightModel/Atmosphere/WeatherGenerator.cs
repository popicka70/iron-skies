using System.Globalization;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Place and time for which a weather is made.</summary>
public readonly record struct WeatherRequest(double LatDeg, double LonDeg, int DayOfYear, double StartUtcHours)
{
    public int Month => MonthOf(DayOfYear);

    public static int MonthOf(int dayOfYear)
    {
        int month = 1;
        while (month < 12 && dayOfYear > LastDay(month))
        {
            month++;
        }

        return month;
    }

    /// <summary>The 15th of a month as the day of a year without a leap day.</summary>
    public static int MiddleOf(int month) => (month > 1 ? LastDay(month - 1) : 0) + 15;

    private static int LastDay(int month) =>
        month switch { 1 => 31, 2 => 59, 3 => 90, 4 => 120, 5 => 151, 6 => 181, 7 => 212, 8 => 243, 9 => 273, 10 => 304, 11 => 334, _ => 365 };
}

/// <summary>
/// The choice of a generated weather as text, for example
/// <c>situation:squall-line:seed=42:month=6:constant</c>. It stands wherever the name of a preset may stand.
/// </summary>
/// <param name="Situation">Id of a situation, or <see cref="Typical"/>.</param>
/// <param name="Seed">Another seed gives another weather of the same kind.</param>
/// <param name="Constant">True for weather that stays as it is at the start.</param>
/// <param name="Month">1 to 12, or 0 for the month of the flight.</param>
public readonly record struct WeatherCode(string Situation, ulong Seed, bool Constant = false, int Month = 0)
{
    public const string Prefix = "situation:";

    /// <summary>Lets the generator choose what is usual for the month and place.</summary>
    public const string Typical = "typical";

    public static bool IsCode(string? text) => text?.StartsWith(Prefix, StringComparison.Ordinal) == true;

    public static bool TryParse(string? text, out WeatherCode code)
    {
        code = default;
        if (!IsCode(text))
        {
            return false;
        }

        string[] parts = text!.Split(':');
        ulong seed = 1;
        bool constant = false;
        int month = 0;
        for (int i = 2; i < parts.Length; i++)
        {
            if (parts[i] == "constant")
            {
                constant = true;
            }
            else if (parts[i].StartsWith("month=", StringComparison.Ordinal))
            {
                if (!int.TryParse(parts[i].AsSpan(6), NumberStyles.None, CultureInfo.InvariantCulture, out month) || month > 12)
                {
                    return false;
                }
            }
            else if (!parts[i].StartsWith("seed=", StringComparison.Ordinal)
                || !ulong.TryParse(parts[i].AsSpan(5), NumberStyles.None, CultureInfo.InvariantCulture, out seed))
            {
                return false;
            }
        }

        code = new WeatherCode(parts[1].Length == 0 ? Typical : parts[1], seed, constant, month);
        return true;
    }

    public override string ToString() =>
        FormattableString.Invariant($"{Prefix}{Situation}:seed={Seed}")
        + (Month > 0 ? FormattableString.Invariant($":month={Month}") : "") + (Constant ? ":constant" : "");
}

/// <summary>
/// Makes a weather for a month and place from the <see cref="WeatherSituation"/> files (spec 0085). The
/// same request, situation and seed give the same weather everywhere. It takes a few milliseconds and
/// allocates, so it belongs to the start of a flight and not into the frame loop.
/// </summary>
public sealed class WeatherGenerator
{
    /// <summary>How far ahead a day is laid out; afterwards the weather stays as it is.</summary>
    public const double DayHorizonSec = 12 * 3_600.0;

    private const double ShearExponent = 1.0 / 7.0;
    private const double GradientHeightM = 300.0;
    private const double LapseCPerM = WeatherRegion.StandardLapseRateCPerM;
    private const double TypicalDryness = 0.28;  // one minus the average humidity in western Europe
    private const double MinSunElevationDeg = -0.8;
    private static readonly double[] ProfileHeightsM = [0.0, 1_500.0, 3_000.0, 5_500.0, 8_500.0, 11_500.0];

    private readonly WeatherSituation[] _situations;
    private readonly WeatherClimate _climate;

    public WeatherGenerator(IEnumerable<WeatherSituation> situations, WeatherClimate climate)
    {
        ArgumentNullException.ThrowIfNull(situations);
        ArgumentNullException.ThrowIfNull(climate);
        _climate = climate;
        _situations = [.. situations.OrderBy(s => s.Id, StringComparer.Ordinal)];
        for (int i = 0; i < _situations.Length; i++)
        {
            if (_situations[i].Id == WeatherCode.Typical || (i > 0 && _situations[i].Id == _situations[i - 1].Id))
            {
                throw new ArgumentException($"The situation id '{_situations[i].Id}' is reserved or used twice.", nameof(situations));
            }
        }
    }

    public IReadOnlyList<WeatherSituation> Situations => _situations;
    public WeatherClimate Climate => _climate;

    /// <summary>
    /// Whether a situation can exist in a month at a place at all, for example snow needs cold air.
    /// It may still be rare there, see <see cref="Weights"/>.
    /// </summary>
    public bool IsPossible(WeatherSituation situation, in ClimateNormal normal) =>
        TryTemperature(situation, normal.SeaLevelTempC, out _);

    /// <summary>
    /// Chance of every situation, in the order of <see cref="Situations"/>. The files say how common each
    /// one is; the chances are then shifted just as far as needed for the average cloud cover, days with
    /// rain or snow and thunderstorm days of the place and month.
    /// </summary>
    public double[] Weights(in ClimateNormal normal, int month)
    {
        int n = _situations.Length;
        var prior = new double[n];
        for (int i = 0; i < n; i++)
        {
            WeatherSituation s = _situations[i];
            double zone = s.Zones.Count == 0 ? 1.0
                : s.Zones.TryGetValue(normal.Zone, out double here) ? here
                : s.Zones.GetValueOrDefault("*", 0.0);
            prior[i] = IsPossible(s, in normal) ? s.Months[month - 1] * zone : 0.0;
        }

        // The least change of the chances that meets the averages multiplies each by exp(λ·properties).
        // Newton steps find λ; the small spring keeps it finite where an average cannot be reached.
        ReadOnlySpan<double> target =
        [
            normal.CloudCover, normal.WetDays, DeterministicMath.Clamp(normal.StormDays, 0.003, 0.5),
        ];
        const double spring = 2e-3;
        Span<double> lambda = stackalloc double[3];
        Span<double> mean = stackalloc double[3];
        Span<double> h = stackalloc double[12];
        lambda.Clear();
        var weights = new double[n];
        for (int round = 0; round < 60; round++)
        {
            double sum = Tilt(prior, lambda, weights);
            if (sum <= 0.0)
            {
                return weights;
            }

            mean.Clear();
            h.Clear();
            for (int i = 0; i < n; i++)
            {
                for (int a = 0; a < 3; a++)
                {
                    mean[a] += weights[i] * Property(_situations[i], a);
                }
            }

            for (int i = 0; i < n; i++)
            {
                for (int a = 0; a < 3; a++)
                {
                    for (int b = 0; b < 3; b++)
                    {
                        h[a * 4 + b] += weights[i] * (Property(_situations[i], a) - mean[a]) * (Property(_situations[i], b) - mean[b]);
                    }
                }
            }

            for (int a = 0; a < 3; a++)
            {
                h[a * 4 + a] += spring;
                h[a * 4 + 3] = target[a] - mean[a] - spring * lambda[a];
            }

            Solve3(h);
            for (int a = 0; a < 3; a++)
            {
                lambda[a] += DeterministicMath.Clamp(h[a * 4 + 3], -1.5, 1.5);
            }
        }

        Tilt(prior, lambda, weights);
        return weights;
    }

    /// <summary>
    /// Makes the weather, ready to use on both sides of the network. Throws <see cref="ArgumentException"/>
    /// with a readable reason for an unknown situation or one that is impossible at the place and month.
    /// </summary>
    public WeatherPreset Generate(WeatherCode code, WeatherRequest request)
    {
        if (code.Month > 0 && code.Month != request.Month)
        {
            request = request with { DayOfYear = WeatherRequest.MiddleOf(code.Month) };
        }

        int month = request.Month;
        ClimateNormal normal = _climate.At(request.LatDeg, request.LonDeg, month);
        WeatherSituation situation = Choose(code, in normal, month);
        var draw = new Draw(code.Seed, situation.Id);
        if (!TryTemperature(situation, normal.SeaLevelTempC, out WeatherRange warmer))
        {
            throw new ArgumentException(FormattableString.Invariant(
                $"The situation '{situation.Id}' needs a freezing level between {situation.FreezingLevelM.Min:F0} and {situation.FreezingLevelM.Max:F0} m, which this place does not have in month {month}."));
        }

        var name = (code with { Situation = situation.Id, Month = month }).ToString();
        double warmerC = warmer.At(draw["temperature"]);
        var states = new WeatherPreset[situation.Steps.Length];
        for (int i = 0; i < states.Length; i++)
        {
            states[i] = BuildState(situation, situation.Steps[i], in normal, month, warmerC, in draw, name);
            if (WeatherRules.FirstProblem(states[i]) is { } problem)
            {
                throw new ArgumentException($"The situation '{situation.Id}', step {i + 1}: {problem}");
            }
        }

        WeatherKey[] keys = situation.Clock == WeatherClock.Front
            ? FrontKeys(situation, states, in draw)
            : DayKeys(situation, states, in request);
        if (keys.Length < WeatherTimeline.MinKeys)
        {
            return WeatherNetProtocol.Canonical(Named(keys[0].State, name, situation.DisplayName, timeline: null));
        }

        double frontMs = situation.FrontSpeedKmh.At(draw["frontSpeed"]) / 3.6;
        double fromDeg = states[0].Profile!.SampleAt(3_000.0) is { } aloft
            ? DeterministicMath.Atan2(-aloft.WindVelocityEnu.X, -aloft.WindVelocityEnu.Y) / DeterministicMath.DegToRad
            : 0.0;
        var timeline = new WeatherTimeline(keys, frontMs, fromDeg + 180.0, request.LatDeg, request.LonDeg);
        WeatherPreset start = timeline.StateAt(0.0, name, situation.DisplayName);
        return WeatherNetProtocol.Canonical(
            code.Constant ? start : Named(start, name, situation.DisplayName, timeline));
    }

    /// <summary>A seed for the shapes of the clouds that belongs to the seed of the weather.</summary>
    public static ulong CloudSeed(WeatherCode code) => new Draw(code.Seed, "clouds").Hash("session");

    private WeatherSituation Choose(WeatherCode code, in ClimateNormal normal, int month)
    {
        if (code.Situation != WeatherCode.Typical)
        {
            return _situations.FirstOrDefault(s => s.Id == code.Situation)
                ?? throw new ArgumentException($"Unknown weather situation '{code.Situation}'.");
        }

        double[] weights = Weights(in normal, month);
        double left = new Draw(code.Seed, WeatherCode.Typical)["choice"];
        int last = -1;
        for (int i = 0; i < weights.Length; i++)
        {
            if (weights[i] <= 0.0)
            {
                continue;
            }

            last = i;
            left -= weights[i];
            if (left < 0.0)
            {
                break;
            }
        }

        return last >= 0 ? _situations[last] : throw new ArgumentException("No weather situation is possible here.");
    }

    // The part of the temperature range whose freezing level the situation accepts.
    private static bool TryTemperature(WeatherSituation situation, double seaLevelC, out WeatherRange range)
    {
        double min = situation.TemperatureC.Min, max = situation.TemperatureC.Max;
        if (situation.FreezingLevelM.Min > 0.0)
        {
            min = DeterministicMath.Max(min, situation.FreezingLevelM.Min * LapseCPerM - seaLevelC);
        }

        if (situation.FreezingLevelM.Max < 9_000.0)
        {
            max = DeterministicMath.Min(max, situation.FreezingLevelM.Max * LapseCPerM - seaLevelC);
        }

        range = new WeatherRange(min, max);
        return min <= max;
    }

    private static WeatherPreset BuildState(
        WeatherSituation situation, SituationStep step, in ClimateNormal normal, int month, double warmerC,
        in Draw draw, string name)
    {
        double seaLevelC = normal.SeaLevelTempC + warmerC + step.TemperatureC;
        double windMs = DeterministicMath.Clamp(
            DeterministicMath.Max(normal.WindSpeedMs, 1.5) * situation.WindFactor.At(draw["wind"]) * step.WindFactor, 0.0, 25.0);
        double fromDeg = WeatherRegion.NormalizeDirection(step.VeerDeg
            + (situation.WindFromDeg?.At(draw["windFrom"]) ?? normal.WindFromDeg + 120.0 * (draw["windFrom"] - 0.5)));
        double storm = step.Storm.At(draw["storm"]);
        double turbulence = step.Turbulence.At(draw["turbulence"]);

        // Dry air has to rise further before its water condenses.
        double dryness = DeterministicMath.Clamp((1.0 - normal.Humidity) / TypicalDryness, 0.8, 1.6);
        double groundM = DeterministicMath.Clamp(normal.ElevationM, 0.0, 700.0);
        var layers = new List<CloudLayerSpec>();
        foreach (SituationLayer layer in step.Layers)
        {
            double cover = layer.Cover.At(draw[layer.Id + ".cover"]);
            if (cover < 0.01)
            {
                continue;
            }

            bool heap = layer.Type is CloudType.CumulusHumilis or CloudType.CumulusStreets or CloudType.CumulusMediocris
                or CloudType.CumulusCongestus or CloudType.Cumulonimbus or CloudType.CumulonimbusIncus;
            double depth = layer.DepthM.At(draw[layer.Id + ".depth"]);
            double bottom = layer.BaseM.At(draw[layer.Id + ".base"]) * (heap ? dryness : 1.0);
            double lift = bottom < CloudTypeClassifier.MidBandBaseM ? groundM : 0.0;
            double top = DeterministicMath.Min(bottom + lift + depth, 14_000.0);

            // Fog lies on the ground, so it fills the low places up to its top.
            bottom = layer.Type == CloudType.Fog ? 0.0 : bottom + lift;
            layers.Add(new CloudLayerSpec(
                bottom, top, cover, CloudTypes.IsStorm(layer.Type),
                new CloudLayerDetail(layer.Type, layer.Density?.At(draw[layer.Id + ".density"]))));
        }

        WeatherProfile profile = BuildProfile(situation, layers, seaLevelC, windMs, fromDeg, groundM, month, in draw);
        return new WeatherPreset(
            name, windMs, fromDeg, ShearExponent, GradientHeightM, turbulence,
            turbulenceScaleHeightM: 400.0,
            turbulenceFloor: DeterministicMath.Min(turbulence, 0.01 + 0.1 * storm),
            step.VisibilityKm.At(draw["visibility"]),
            situation.HazeTopM?.At(draw["hazeTop"]) ?? 1_200.0 + 1_200.0 * draw["hazeTop"],
            month is 12 or 1 or 2 ? "winter" : month is >= 9 and <= 11 ? "autumn" : "summer",
            displayName: null, summary: null, seaLevelC - 15.0, profile.FreezingLevelMslM,
            [.. layers.OrderBy(l => l.BaseMslM)], precipitationKind: null,
            step.Rain.At(draw["rain"]), storm, regions: null, month, WeatherPresetScope.Any, profile);
    }

    private static WeatherProfile BuildProfile(
        WeatherSituation situation, List<CloudLayerSpec> layers, double seaLevelC, double windMs, double fromDeg,
        double groundM, int month, in Draw draw)
    {
        double jet = situation.JetMs.At(draw["jet"]) * (month is 11 or 12 or 1 or 2 or 3 ? 1.2 : 1.0);
        double turn = 10.0 + 30.0 * draw["windTurn"];
        double inversionM = situation.InversionM is { } h ? h.At(draw["inversion"]) + groundM : 0.0;
        double inversionC = inversionM > 0.0 ? situation.InversionC.At(draw["inversionC"]) : 0.0;
        var heights = new List<double>(ProfileHeightsM);
        if (inversionM > 0.0)
        {
            heights.RemoveAll(z => DeterministicMath.Abs(z - inversionM) < 400.0 && z > 0.0);
            heights.Add(inversionM);
            heights.Add(inversionM + 250.0);
            heights.Sort();
        }

        var levels = new WeatherProfileLevel[heights.Count];
        for (int i = 0; i < levels.Length; i++)
        {
            double z = heights[i];
            // The warm air above an inversion becomes normal again at 5,500 m.
            double extra = z > inversionM ? inversionC * DeterministicMath.Clamp((5_500.0 - z) / (5_500.0 - inversionM), 0.0, 1.0) : 0.0;
            double temperature = DeterministicMath.Max(seaLevelC - LapseCPerM * z + extra, -62.0);
            double share = z <= 1_500.0 ? 0.35 : z <= 3_000.0 ? 0.5 : z <= 5_500.0 ? 0.75 : z <= 8_500.0 ? 1.0 : 0.85;
            double speed = z <= 0.0 ? windMs : DeterministicMath.Max(jet * share, windMs * (z < 6_000.0 ? 1.7 : 1.0));
            double humidity = z <= 0.0 ? 70.0 : z < 4_000.0 ? 55.0 : 35.0;
            foreach (CloudLayerSpec layer in layers)
            {
                if (layer.Coverage > 0.2 && z >= layer.BaseMslM - 500.0 && z <= layer.TopMslM + 500.0)
                {
                    humidity = DeterministicMath.Max(humidity, 75.0 + 25.0 * layer.Coverage);
                }
            }

            levels[i] = new WeatherProfileLevel(
                z, temperature, humidity, speed,
                WeatherRegion.NormalizeDirection(fromDeg + turn * DeterministicMath.Clamp(z / 3_000.0, 0.0, 1.0)));
        }

        return new WeatherProfile(levels);
    }

    private static WeatherKey[] FrontKeys(WeatherSituation situation, WeatherPreset[] states, in Draw draw)
    {
        double passageMin = situation.PassageMin.At(draw["passage"]);
        var keys = new WeatherKey[states.Length];
        for (int i = 0; i < keys.Length; i++)
        {
            keys[i] = new WeatherKey((situation.Steps[i].At + passageMin) * 60.0, states[i]);
        }

        return keys;
    }

    private static WeatherKey[] DayKeys(WeatherSituation situation, WeatherPreset[] states, in WeatherRequest request)
    {
        SunTimes(in request, out double riseUtc, out double setUtc);
        double day = setUtc - riseUtc;
        var all = new List<WeatherKey>();
        for (int d = -1; d <= 1; d++)
        {
            for (int i = 0; i < states.Length; i++)
            {
                double at = situation.Steps[i].At;
                double utc = at < 0.0 ? riseUtc + at * (24.0 - day)
                    : at <= 1.0 ? riseUtc + at * day
                    : setUtc + (at - 1.0) * (24.0 - day);
                all.Add(new WeatherKey((utc + 24.0 * d - request.StartUtcHours) * 3_600.0, states[i]));
            }
        }

        all.Sort((a, b) => a.TimeSec.CompareTo(b.TimeSec));
        int first = 0;
        while (first + 1 < all.Count && all[first + 1].TimeSec <= 0.0)
        {
            first++;
        }

        int end = first + 1;
        while (end < all.Count && all[end - 1].TimeSec < DayHorizonSec && end - first < WeatherTimeline.MaxKeys)
        {
            end++;
        }

        // Two keys at the same moment happen only where a day has no length.
        var keys = new List<WeatherKey>(end - first);
        for (int i = first; i < end; i++)
        {
            if (keys.Count == 0 || all[i].TimeSec > keys[^1].TimeSec + 60.0)
            {
                keys.Add(all[i]);
            }
        }

        return [.. keys];
    }

    /// <summary>Sunrise and sunset in UTC hours; sunset is always later and may lie after 24.</summary>
    private static void SunTimes(in WeatherRequest request, out double riseUtc, out double setUtc)
    {
        double noon = 12.0 - request.LonDeg / 15.0;
        double half = 0.0;
        const double step = 1.0 / 12.0;
        while (half < 11.0 && CelestialEphemeris.Evaluate(
            noon + half + step, request.LatDeg, request.LonDeg, request.DayOfYear).SolarElevationDeg > MinSunElevationDeg)
        {
            half += step;
        }

        half = DeterministicMath.Max(half, 1.0); // polar night: a short twilight takes the place of the day
        (riseUtc, setUtc) = (noon - half, noon + half);
    }

    private static WeatherPreset Named(WeatherPreset p, string name, string displayName, WeatherTimeline? timeline) => new(
        name, p.SurfaceWindSpeedMs, p.SurfaceWindDirectionDeg, p.ShearExponent, p.GradientHeightM,
        p.SurfaceTurbulence, p.TurbulenceScaleHeightM, p.TurbulenceFloor, p.VisibilityKm, p.HazeTopM, p.Season,
        displayName, p.Summary, p.SurfaceTemperatureOffsetC, p.FreezingLevelMslM, [.. p.CloudLayers],
        p.ExplicitPrecipitationKind, p.PrecipitationIntensity, p.ThunderstormActivity, regions: null, p.Month, p.Scope,
        p.Profile, timeline);

    private static double Property(WeatherSituation s, int index) =>
        index switch { 0 => s.MeanCover, 1 => s.IsWet ? 1.0 : 0.0, _ => s.IsStormy ? 1.0 : 0.0 };

    private double Tilt(double[] prior, ReadOnlySpan<double> lambda, double[] weights)
    {
        double sum = 0.0;
        for (int i = 0; i < weights.Length; i++)
        {
            WeatherSituation s = _situations[i];
            weights[i] = prior[i] <= 0.0 ? 0.0 : prior[i] * DeterministicMath.Exp(DeterministicMath.Clamp(
                lambda[0] * Property(s, 0) + lambda[1] * Property(s, 1) + lambda[2] * Property(s, 2), -40.0, 40.0));
            sum += weights[i];
        }

        for (int i = 0; i < weights.Length && sum > 0.0; i++)
        {
            weights[i] /= sum;
        }

        return sum;
    }

    // Three rows of three coefficients and the right side, which becomes the solution.
    private static void Solve3(Span<double> m)
    {
        for (int c = 0; c < 3; c++)
        {
            double inv = 1.0 / m[c * 4 + c]; // the spring keeps the matrix positive definite
            for (int k = 0; k < 4; k++)
            {
                m[c * 4 + k] *= inv;
            }

            for (int r = 0; r < 3; r++)
            {
                double f = r == c ? 0.0 : m[r * 4 + c];
                for (int k = 0; k < 4 && f != 0.0; k++)
                {
                    m[r * 4 + k] -= f * m[c * 4 + k];
                }
            }
        }
    }

    /// <summary>
    /// Random numbers by name. The same name gives the same number in every step, so a layer that starts
    /// low within its range stays low; and a new field in a file does not change the others.
    /// </summary>
    private readonly struct Draw(ulong seed, string scope)
    {
        private readonly ulong _seed = Mix(seed ^ Text(scope));

        public double this[string name] => (Hash(name) >> 11) * (1.0 / 9_007_199_254_740_992.0);

        public ulong Hash(string name) => Mix(_seed + Text(name));

        private static ulong Text(string text)
        {
            ulong hash = 14695981039346656037UL;
            foreach (char c in text)
            {
                hash = unchecked((hash ^ c) * 1099511628211UL);
            }

            return hash;
        }

        private static ulong Mix(ulong z)
        {
            z = unchecked(z + 0x9E3779B97F4A7C15UL);
            z = unchecked((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL);
            z = unchecked((z ^ (z >> 27)) * 0x94D049BB133111EBUL);
            return z ^ (z >> 31);
        }
    }
}

/// <summary>Combinations that do not exist in nature.</summary>
public static class WeatherRules
{
    private const double MaxFogWindMs = 6.5;

    /// <summary>The first rule that a state breaks, or <see langword="null"/>.</summary>
    public static string? FirstProblem(WeatherPreset state)
    {
        ArgumentNullException.ThrowIfNull(state);
        double rain = state.PrecipitationIntensity, mostRain = state.ThunderstormActivity > 0.05 ? 1.0 : 0.0;
        bool fog = false;
        foreach (CloudLayerSpec layer in state.CloudLayers)
        {
            CloudType? type = layer.Detail?.Type;
            mostRain = DeterministicMath.Max(mostRain, type is null ? 1.0 : MostRain(type.Value));
            fog |= type == CloudType.Fog && layer.Coverage > 0.3;
        }

        return rain > mostRain
                ? FormattableString.Invariant($"rain or snow of {rain:F2} needs a cloud that can bring it")
            : fog && state.SurfaceWindSpeedMs > MaxFogWindMs
                ? FormattableString.Invariant($"a wind of {state.SurfaceWindSpeedMs:F1} m/s would blow the fog away")
            : state.ThunderstormActivity > 0.45 && state.EffectiveFreezingLevelMslM < 1_200.0
                ? "strong thunderstorms need warmer air"
            : null;
    }

    private static double MostRain(CloudType type) => type switch
    {
        CloudType.Nimbostratus or CloudType.CumulusCongestus or CloudType.Cumulonimbus or CloudType.CumulonimbusIncus => 1.0,
        CloudType.Stratus => 0.3,
        CloudType.Altostratus or CloudType.Stratocumulus or CloudType.StratocumulusRolls => 0.15,
        CloudType.Fog => 0.1,
        _ => 0.0,
    };
}
