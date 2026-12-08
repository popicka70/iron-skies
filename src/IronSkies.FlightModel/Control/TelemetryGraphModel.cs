using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>Time-series channels tracked by <see cref="TelemetryGraphModel"/>.</summary>
public enum TelemetryChannel
{
    AirspeedIasKt = 0,
    VerticalSpeedFpm = 1,
    AoADeg = 2,
    LoadFactorG = 3,
    PitchRateDegPerSec = 4,
    RollRateDegPerSec = 5,
    YawRateDegPerSec = 6,
    FrameTimeMs = 7,
    GcPauseMs = 8,
    ActiveChunks = 9,
}

/// <summary>Per-sample render/streaming timing inputs paired with <see cref="AircraftState"/>.</summary>
public readonly record struct FrameTimingSample(
    double FrameTimeMs,
    int ActiveChunks = 0,
    double GcPauseMs = 0.0);

/// <summary>Summary statistics for one telemetry ring-buffer channel.</summary>
public readonly record struct TelemetrySeriesStats(
    int Count,
    double Current,
    double Min,
    double Max,
    double P95);

/// <summary>Deterministic auto-ranged vertical axis limits for plotting a strip chart.</summary>
public readonly record struct TelemetryAxisRange(double Min, double Max);

/// <summary>
/// Engine-free, allocation-free, deterministic circular buffer and statistics model
/// for live in-engine telemetry strip charts (180 samples at 10 Hz = 18 s window).
/// Uses pure <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public sealed class TelemetryGraphModel
{
    public const int DefaultCapacity = 180;
    public const double SampleRateHz = 10.0;
    public const double WindowSeconds = DefaultCapacity / SampleRateHz;
    public const double FrameBudget60FpsMs = 16.67;
    public const int ChannelCount = 10;

    private const double MsToKnots = 3600.0 / 1852.0;
    private const double MsToFeetPerMinute = 60.0 / 0.3048;
    private const double RadToDeg = 180.0 / DeterministicMath.Pi;

    private const double MinIasKt = 0.0;
    private const double MaxIasKt = 1200.0;
    private const double MinVsFpm = -40000.0;
    private const double MaxVsFpm = 40000.0;
    private const double MinAoaDeg = -90.0;
    private const double MaxAoaDeg = 90.0;
    private const double MinLoadG = -20.0;
    private const double MaxLoadG = 30.0;
    private const double MinRateDegPerSec = -720.0;
    private const double MaxRateDegPerSec = 720.0;
    private const double MinFrameMs = 0.0;
    private const double MaxFrameMs = 2000.0;
    private const double MinChunks = 0.0;
    private const double MaxChunks = 100000.0;

    private readonly double[][] _buffers;
    private readonly double[] _sortScratch;
    private int _head;
    private int _count;

    public TelemetryGraphModel(int capacity = DefaultCapacity)
    {
        if (capacity < 2)
        {
            throw new ArgumentOutOfRangeException(nameof(capacity), "Capacity must be at least 2.");
        }

        Capacity = capacity;
        _buffers = new double[ChannelCount][];
        for (int i = 0; i < ChannelCount; i++)
        {
            _buffers[i] = new double[capacity];
        }

        _sortScratch = new double[capacity];
    }

    public int Capacity { get; }
    public int Count => _count;
    public long TotalSamplesPushed { get; private set; }

    /// <summary>Resets all channels without releasing preallocated arrays.</summary>
    public void Clear()
    {
        _head = 0;
        _count = 0;
        TotalSamplesPushed = 0;
        for (int i = 0; i < ChannelCount; i++)
        {
            Array.Clear(_buffers[i], 0, Capacity);
        }
    }

    /// <summary>
    /// Pushes one sample derived from <see cref="AircraftSimulator"/> state + telemetry
    /// and frame timing without heap allocations.
    /// </summary>
    public void PushSample(AircraftSimulator sim, in FrameTimingSample timing)
    {
        ArgumentNullException.ThrowIfNull(sim);
        PushSample(sim.State, sim.Telemetry, in timing);
    }

    /// <summary>
    /// Pushes one sample from <see cref="AircraftState"/> + <see cref="FrameTimingSample"/>
    /// (deriving ISA dynamic pressure and AoA when <see cref="FlightTelemetry"/> is omitted)
    /// without heap allocations.
    /// </summary>
    public void PushSample(AircraftState state, in FrameTimingSample timing)
    {
        ArgumentNullException.ThrowIfNull(state);

        Vec3 vBody = state.Orientation.InverseRotate(state.VelocityEnu);
        double speedSq = vBody.LengthSquared;
        double speed = DeterministicMath.Sqrt(speedSq);
        double alphaRad = speed > 0.5 ? DeterministicMath.Atan2(vBody.Z, vBody.X) : 0.0;
        double alt = double.IsFinite(state.AltitudeMeters) ? state.AltitudeMeters : 0.0;
        double rho = Isa.Density(alt);
        double qbar = 0.5 * rho * speedSq;

        var derived = new FlightTelemetry(
            AlphaRad: alphaRad,
            BetaRad: 0.0,
            Mach: 0.0,
            LoadFactorG: 1.0,
            ThrustN: 0.0,
            DynamicPressurePa: qbar,
            SpeedMs: speed,
            DensityKgM3: rho,
            OnGround: false,
            BuffetIntensity: 0.0);

        PushSample(state, in derived, in timing);
    }

    /// <summary>
    /// Pushes one sample from <see cref="AircraftState"/>, <see cref="FlightTelemetry"/>,
    /// and <see cref="FrameTimingSample"/> without heap allocations.
    /// </summary>
    public void PushSample(
        AircraftState state,
        in FlightTelemetry telemetry,
        in FrameTimingSample timing)
    {
        ArgumentNullException.ThrowIfNull(state);

        double qbar = double.IsFinite(telemetry.DynamicPressurePa)
            ? DeterministicMath.Max(0.0, telemetry.DynamicPressurePa)
            : 0.0;
        double iasMs = DeterministicMath.Sqrt(2.0 * qbar / Isa.SeaLevelDensityKgM3);
        double iasKt = Sanitize(iasMs * MsToKnots, 0.0, MinIasKt, MaxIasKt);

        double vsFpm = Sanitize(state.VelocityEnu.Z * MsToFeetPerMinute, 0.0, MinVsFpm, MaxVsFpm);
        double aoaDeg = Sanitize(telemetry.AlphaRad * RadToDeg, 0.0, MinAoaDeg, MaxAoaDeg);
        double loadG = Sanitize(telemetry.LoadFactorG, 1.0, MinLoadG, MaxLoadG);

        double rollRate = Sanitize(
            state.AngularVelocityBody.X * RadToDeg, 0.0, MinRateDegPerSec, MaxRateDegPerSec);
        double pitchRate = Sanitize(
            state.AngularVelocityBody.Y * RadToDeg, 0.0, MinRateDegPerSec, MaxRateDegPerSec);
        double yawRate = Sanitize(
            state.AngularVelocityBody.Z * RadToDeg, 0.0, MinRateDegPerSec, MaxRateDegPerSec);

        double frameMs = Sanitize(timing.FrameTimeMs, 0.0, MinFrameMs, MaxFrameMs);
        double gcPauseMs = Sanitize(timing.GcPauseMs, 0.0, MinFrameMs, MaxFrameMs);
        double activeChunks = Sanitize(timing.ActiveChunks, 0.0, MinChunks, MaxChunks);

        int idx = _head;
        _buffers[(int)TelemetryChannel.AirspeedIasKt][idx] = iasKt;
        _buffers[(int)TelemetryChannel.VerticalSpeedFpm][idx] = vsFpm;
        _buffers[(int)TelemetryChannel.AoADeg][idx] = aoaDeg;
        _buffers[(int)TelemetryChannel.LoadFactorG][idx] = loadG;
        _buffers[(int)TelemetryChannel.PitchRateDegPerSec][idx] = pitchRate;
        _buffers[(int)TelemetryChannel.RollRateDegPerSec][idx] = rollRate;
        _buffers[(int)TelemetryChannel.YawRateDegPerSec][idx] = yawRate;
        _buffers[(int)TelemetryChannel.FrameTimeMs][idx] = frameMs;
        _buffers[(int)TelemetryChannel.GcPauseMs][idx] = gcPauseMs;
        _buffers[(int)TelemetryChannel.ActiveChunks][idx] = activeChunks;

        _head = (idx + 1) % Capacity;
        if (_count < Capacity)
        {
            _count++;
        }

        TotalSamplesPushed++;
    }

    /// <summary>
    /// Reads one sample in chronological order (<c>0</c> = oldest retained sample,
    /// <c>Count - 1</c> = newest sample).
    /// </summary>
    public double GetSample(TelemetryChannel channel, int chronologicalIndex)
    {
        if ((uint)chronologicalIndex >= (uint)_count)
        {
            throw new ArgumentOutOfRangeException(nameof(chronologicalIndex));
        }

        double[] buf = _buffers[(int)channel];
        int start = _count < Capacity ? 0 : _head;
        int ringIndex = (start + chronologicalIndex) % Capacity;
        return buf[ringIndex];
    }

    /// <summary>
    /// Copies all retained samples for <paramref name="channel"/> in chronological order
    /// into <paramref name="destination"/> without allocating.
    /// </summary>
    public int CopySamples(TelemetryChannel channel, Span<double> destination)
    {
        int n = _count < destination.Length ? _count : destination.Length;
        if (n <= 0)
        {
            return 0;
        }

        double[] buf = _buffers[(int)channel];
        int start = _count < Capacity ? 0 : _head;
        for (int i = 0; i < n; i++)
        {
            destination[i] = buf[(start + i) % Capacity];
        }

        return n;
    }

    /// <summary>
    /// Computes <c>Current</c>, <c>Min</c>, <c>Max</c>, and <c>P95</c> over the retained
    /// window without allocating.
    /// </summary>
    public TelemetrySeriesStats GetStats(TelemetryChannel channel)
    {
        int n = _count;
        if (n <= 0)
        {
            return new TelemetrySeriesStats(0, 0.0, 0.0, 0.0, 0.0);
        }

        double[] buf = _buffers[(int)channel];
        int newestIndex = (_head - 1 + Capacity) % Capacity;
        double current = buf[newestIndex];

        int start = n < Capacity ? 0 : _head;
        for (int i = 0; i < n; i++)
        {
            _sortScratch[i] = buf[(start + i) % Capacity];
        }

        HeapSort(_sortScratch, n);

        double min = _sortScratch[0];
        double max = _sortScratch[n - 1];
        double pos = 0.95 * (n - 1);
        int lo = (int)DeterministicMath.Floor(pos);
        int hi = lo + 1 < n ? lo + 1 : lo;
        double frac = pos - lo;
        double p95 = DeterministicMath.Lerp(_sortScratch[lo], _sortScratch[hi], frac);

        return new TelemetrySeriesStats(n, current, min, max, p95);
    }

    /// <summary>
    /// Computes deterministic, padded vertical bounds for <paramref name="channel"/>,
    /// ensuring reference lines remain visible and spans never collapse to zero.
    /// </summary>
    public TelemetryAxisRange ComputeAutoRange(TelemetryChannel channel)
    {
        TelemetrySeriesStats stats = GetStats(channel);
        double lo = stats.Count > 0 ? stats.Min : 0.0;
        double hi = stats.Count > 0 ? stats.Max : 0.0;

        switch (channel)
        {
            case TelemetryChannel.AirspeedIasKt:
            {
                double minVal = lo < 40.0 ? 0.0 : FloorToStep(DeterministicMath.Max(0.0, lo - 15.0), 20.0);
                double maxVal = CeilToStep(DeterministicMath.Max(minVal + 80.0, hi + 20.0), 20.0);
                return new TelemetryAxisRange(minVal, maxVal);
            }

            case TelemetryChannel.VerticalSpeedFpm:
            {
                double peak = DeterministicMath.Max(
                    500.0,
                    DeterministicMath.Max(DeterministicMath.Abs(lo), DeterministicMath.Abs(hi)) * 1.15);
                double step = peak <= 1200.0 ? 250.0 : peak <= 3000.0 ? 500.0 : 1000.0;
                double limit = CeilToStep(peak, step);
                return new TelemetryAxisRange(-limit, limit);
            }

            case TelemetryChannel.AoADeg:
            {
                double rawLo = DeterministicMath.Min(-4.0, lo - 1.5);
                double rawHi = DeterministicMath.Max(10.0, hi + 1.5);
                double step = ChooseNiceStep(rawHi - rawLo, 2.0);
                return new TelemetryAxisRange(FloorToStep(rawLo, step), CeilToStep(rawHi, step));
            }

            case TelemetryChannel.LoadFactorG:
            {
                double rawLo = DeterministicMath.Min(0.0, lo - 0.3);
                double rawHi = DeterministicMath.Max(2.5, hi + 0.4);
                double step = (rawHi - rawLo) <= 5.0 ? 0.5 : 1.0;
                return new TelemetryAxisRange(FloorToStep(rawLo, step), CeilToStep(rawHi, step));
            }

            case TelemetryChannel.PitchRateDegPerSec:
            case TelemetryChannel.RollRateDegPerSec:
            case TelemetryChannel.YawRateDegPerSec:
            {
                double peak = DeterministicMath.Max(
                    15.0,
                    DeterministicMath.Max(DeterministicMath.Abs(lo), DeterministicMath.Abs(hi)) * 1.15);
                double step = ChooseNiceStep(peak * 2.0, 5.0);
                double limit = CeilToStep(peak, step);
                return new TelemetryAxisRange(-limit, limit);
            }

            case TelemetryChannel.FrameTimeMs:
            {
                double rawHi = DeterministicMath.Max(25.0, hi * 1.15);
                double step = ChooseNiceStep(rawHi, 5.0);
                return new TelemetryAxisRange(0.0, CeilToStep(rawHi, step));
            }

            case TelemetryChannel.GcPauseMs:
            {
                double rawHi = DeterministicMath.Max(5.0, hi * 1.2);
                double step = ChooseNiceStep(rawHi, 1.0);
                return new TelemetryAxisRange(0.0, CeilToStep(rawHi, step));
            }

            case TelemetryChannel.ActiveChunks:
            {
                double minVal = lo < 50.0 ? 0.0 : FloorToStep(DeterministicMath.Max(0.0, lo - 30.0), 50.0);
                double maxVal = CeilToStep(DeterministicMath.Max(minVal + 100.0, hi + 40.0), 50.0);
                return new TelemetryAxisRange(minVal, maxVal);
            }

            default:
                return new TelemetryAxisRange(0.0, 1.0);
        }
    }

    /// <summary>
    /// Computes a shared symmetric vertical range for Pitch, Roll, and Yaw angular rates.
    /// </summary>
    public TelemetryAxisRange ComputeRatesAutoRange()
    {
        TelemetrySeriesStats p = GetStats(TelemetryChannel.PitchRateDegPerSec);
        TelemetrySeriesStats r = GetStats(TelemetryChannel.RollRateDegPerSec);
        TelemetrySeriesStats y = GetStats(TelemetryChannel.YawRateDegPerSec);

        double peak = 15.0;
        if (p.Count > 0)
        {
            peak = DeterministicMath.Max(peak, DeterministicMath.Abs(p.Min));
            peak = DeterministicMath.Max(peak, DeterministicMath.Abs(p.Max));
        }

        if (r.Count > 0)
        {
            peak = DeterministicMath.Max(peak, DeterministicMath.Abs(r.Min));
            peak = DeterministicMath.Max(peak, DeterministicMath.Abs(r.Max));
        }

        if (y.Count > 0)
        {
            peak = DeterministicMath.Max(peak, DeterministicMath.Abs(y.Min));
            peak = DeterministicMath.Max(peak, DeterministicMath.Abs(y.Max));
        }

        double padded = peak * 1.15;
        double step = ChooseNiceStep(padded * 2.0, 5.0);
        double limit = CeilToStep(padded, step);
        return new TelemetryAxisRange(-limit, limit);
    }

    /// <summary>
    /// Computes a shared vertical millisecond scale covering both frame times and GC pauses
    /// while always keeping the 16.67 ms (60 FPS) budget line inside the plot.
    /// </summary>
    public TelemetryAxisRange ComputeFrameAndGcAutoRange()
    {
        TelemetryAxisRange frame = ComputeAutoRange(TelemetryChannel.FrameTimeMs);
        TelemetryAxisRange gc = ComputeAutoRange(TelemetryChannel.GcPauseMs);
        return new TelemetryAxisRange(0.0, DeterministicMath.Max(frame.Max, gc.Max));
    }

    private static double Sanitize(double value, double nanFallback, double minClamp, double maxClamp)
    {
        if (double.IsNaN(value))
        {
            return DeterministicMath.Clamp(nanFallback, minClamp, maxClamp);
        }

        if (double.IsPositiveInfinity(value))
        {
            return maxClamp;
        }

        if (double.IsNegativeInfinity(value))
        {
            return minClamp;
        }

        return DeterministicMath.Clamp(value, minClamp, maxClamp);
    }

    private static double CeilToStep(double value, double step)
    {
        if (step <= 0.0)
        {
            return value;
        }

        double q = value / step;
        double floored = DeterministicMath.Floor(q);
        double ceiled = floored < q - 1e-9 ? floored + 1.0 : floored;
        return ceiled * step;
    }

    private static double FloorToStep(double value, double step)
    {
        if (step <= 0.0)
        {
            return value;
        }

        return DeterministicMath.Floor(value / step) * step;
    }

    private static double ChooseNiceStep(double span, double minStep)
    {
        double raw = span / 4.0;
        if (raw <= minStep)
        {
            return minStep;
        }

        double mag = 1.0;
        while (mag * 10.0 <= raw)
        {
            mag *= 10.0;
        }

        while (mag > raw && mag > minStep)
        {
            mag *= 0.1;
        }

        double norm = raw / mag;
        double factor = norm <= 1.0 ? 1.0 : norm <= 2.0 ? 2.0 : norm <= 5.0 ? 5.0 : 10.0;
        return DeterministicMath.Max(minStep, factor * mag);
    }

    private static void HeapSort(double[] array, int count)
    {
        for (int i = count / 2 - 1; i >= 0; i--)
        {
            SiftDown(array, i, count);
        }

        for (int end = count - 1; end > 0; end--)
        {
            (array[0], array[end]) = (array[end], array[0]);
            SiftDown(array, 0, end);
        }
    }

    private static void SiftDown(double[] array, int root, int count)
    {
        while (true)
        {
            int left = 2 * root + 1;
            if (left >= count)
            {
                break;
            }

            int swap = left;
            int right = left + 1;
            if (right < count && array[right] > array[left])
            {
                swap = right;
            }

            if (array[root] >= array[swap])
            {
                break;
            }

            (array[root], array[swap]) = (array[swap], array[root]);
            root = swap;
        }
    }
}
