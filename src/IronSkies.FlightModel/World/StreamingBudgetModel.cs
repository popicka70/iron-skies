using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Per-frame pending queue depths across world streaming subsystems.
/// </summary>
public readonly record struct StreamingQueueDepths(
    int PendingChunks = 0,
    int PendingStructures = 0,
    int PendingForests = 0,
    int PendingWater = 0,
    int PendingOrtho = 0);

/// <summary>
/// Deterministic summary of a continuous world-streaming traversal run.
/// </summary>
public readonly record struct TraversalSummary(
    long FrameCount,
    double TotalDistanceMeters,
    double TotalDistanceKm,
    double DurationSeconds,
    double TotalFrameMs,
    double MinMs,
    double MeanMs,
    double P50Ms,
    double P95Ms,
    double P99Ms,
    double MaxMs,
    double EffectiveFps,
    int Hitches16Ms,
    int Hitches33Ms,
    int Hitches50Ms,
    int PeakPendingChunks,
    int PeakPendingStructures,
    int PeakPendingForests,
    int PeakPendingWater,
    int PeakPendingOrtho,
    bool Passed)
{
    public static TraversalSummary Empty => new(
        FrameCount: 0,
        TotalDistanceMeters: 0.0,
        TotalDistanceKm: 0.0,
        DurationSeconds: 0.0,
        TotalFrameMs: 0.0,
        MinMs: 0.0,
        MeanMs: 0.0,
        P50Ms: 0.0,
        P95Ms: 0.0,
        P99Ms: 0.0,
        MaxMs: 0.0,
        EffectiveFps: 0.0,
        Hitches16Ms: 0,
        Hitches33Ms: 0,
        Hitches50Ms: 0,
        PeakPendingChunks: 0,
        PeakPendingStructures: 0,
        PeakPendingForests: 0,
        PeakPendingWater: 0,
        PeakPendingOrtho: 0,
        Passed: false);
}

/// <summary>
/// Engine-free, allocation-free, deterministic frame-time and streaming-queue
/// telemetry collector for continuous 40 km traversal benchmarks.
/// Uses pure <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public sealed class StreamingBudgetModel
{
    public const int DefaultCapacity = 65_536;
    public const double DefaultTargetDistanceMeters = 40_000.0;
    public const double Hitch16MsThreshold = 16.67;
    public const double Hitch33MsThreshold = 33.33;
    public const double Hitch50MsThreshold = 50.0;
    public const double DefaultMaxP95Ms = 16.67;
    public const double DefaultMinEffectiveFps = 60.0;

    private readonly double[] _samples;
    private readonly double[] _sorted;
    private int _writeIndex;
    private int _windowCount;
    private long _frameCount;
    private double _totalFrameMs;
    private double _totalDistanceMeters;
    private double _durationSeconds;
    private double _minMs;
    private double _maxMs;
    private int _hitches16Ms;
    private int _hitches33Ms;
    private int _hitches50Ms;
    private int _peakPendingChunks;
    private int _peakPendingStructures;
    private int _peakPendingForests;
    private int _peakPendingWater;
    private int _peakPendingOrtho;
    private bool _hasLastPosition;
    private double _lastEastMeters;
    private double _lastNorthMeters;

    public StreamingBudgetModel(int capacity = DefaultCapacity)
    {
        int validCapacity = capacity < 2 ? 2 : capacity;
        _samples = new double[validCapacity];
        _sorted = new double[validCapacity];
        Reset();
    }

    public int Capacity => _samples.Length;
    public long FrameCount => _frameCount;
    public int WindowCount => _windowCount;
    public double TotalDistanceMeters => _totalDistanceMeters;
    public double TotalDistanceKm => _totalDistanceMeters * 0.001;
    public double DurationSeconds => _durationSeconds;
    public int Hitches16Ms => _hitches16Ms;
    public int Hitches33Ms => _hitches33Ms;
    public int Hitches50Ms => _hitches50Ms;
    public int PeakPendingChunks => _peakPendingChunks;
    public int PeakPendingStructures => _peakPendingStructures;
    public int PeakPendingForests => _peakPendingForests;
    public int PeakPendingWater => _peakPendingWater;
    public int PeakPendingOrtho => _peakPendingOrtho;

    /// <summary>Resets all accumulated counters without reallocating sample buffers.</summary>
    public void Reset()
    {
        _writeIndex = 0;
        _windowCount = 0;
        _frameCount = 0;
        _totalFrameMs = 0.0;
        _totalDistanceMeters = 0.0;
        _durationSeconds = 0.0;
        _minMs = 0.0;
        _maxMs = 0.0;
        _hitches16Ms = 0;
        _hitches33Ms = 0;
        _hitches50Ms = 0;
        _peakPendingChunks = 0;
        _peakPendingStructures = 0;
        _peakPendingForests = 0;
        _peakPendingWater = 0;
        _peakPendingOrtho = 0;
        _hasLastPosition = false;
        _lastEastMeters = 0.0;
        _lastNorthMeters = 0.0;
    }

    /// <summary>
    /// Records one frame sample using an explicit step distance (metres) without heap allocations.
    /// </summary>
    public bool RecordSample(
        double frameTimeMs,
        double stepDistanceMeters,
        double stepDurationSeconds,
        in StreamingQueueDepths queues)
    {
        if (!double.IsFinite(frameTimeMs) || frameTimeMs < 0.0)
        {
            return false;
        }

        double safeDistance = double.IsFinite(stepDistanceMeters) && stepDistanceMeters > 0.0
            ? stepDistanceMeters
            : 0.0;
        double safeDuration = double.IsFinite(stepDurationSeconds) && stepDurationSeconds > 0.0
            ? stepDurationSeconds
            : 0.0;

        _samples[_writeIndex] = frameTimeMs;
        _writeIndex = (_writeIndex + 1) % _samples.Length;
        if (_windowCount < _samples.Length)
        {
            _windowCount++;
        }

        _frameCount++;
        _totalFrameMs += frameTimeMs;
        _totalDistanceMeters += safeDistance;
        _durationSeconds += safeDuration;

        if (_frameCount == 1)
        {
            _minMs = frameTimeMs;
            _maxMs = frameTimeMs;
        }
        else
        {
            _minMs = DeterministicMath.Min(_minMs, frameTimeMs);
            _maxMs = DeterministicMath.Max(_maxMs, frameTimeMs);
        }

        if (frameTimeMs > Hitch16MsThreshold)
        {
            _hitches16Ms++;
        }

        if (frameTimeMs > Hitch33MsThreshold)
        {
            _hitches33Ms++;
        }

        if (frameTimeMs > Hitch50MsThreshold)
        {
            _hitches50Ms++;
        }

        if (queues.PendingChunks > _peakPendingChunks)
        {
            _peakPendingChunks = queues.PendingChunks;
        }

        if (queues.PendingStructures > _peakPendingStructures)
        {
            _peakPendingStructures = queues.PendingStructures;
        }

        if (queues.PendingForests > _peakPendingForests)
        {
            _peakPendingForests = queues.PendingForests;
        }

        if (queues.PendingWater > _peakPendingWater)
        {
            _peakPendingWater = queues.PendingWater;
        }

        if (queues.PendingOrtho > _peakPendingOrtho)
        {
            _peakPendingOrtho = queues.PendingOrtho;
        }

        return true;
    }

    /// <summary>
    /// Records one frame sample integrating planar distance from sequential east/north positions
    /// without heap allocations.
    /// </summary>
    public bool RecordPositionSample(
        double frameTimeMs,
        double eastMeters,
        double northMeters,
        double stepDurationSeconds,
        in StreamingQueueDepths queues)
    {
        if (!double.IsFinite(frameTimeMs) || frameTimeMs < 0.0)
        {
            return false;
        }

        double stepDistance = 0.0;
        if (double.IsFinite(eastMeters) && double.IsFinite(northMeters))
        {
            if (_hasLastPosition)
            {
                double de = eastMeters - _lastEastMeters;
                double dn = northMeters - _lastNorthMeters;
                stepDistance = DeterministicMath.Sqrt(de * de + dn * dn);
            }

            _lastEastMeters = eastMeters;
            _lastNorthMeters = northMeters;
            _hasLastPosition = true;
        }

        return RecordSample(frameTimeMs, stepDistance, stepDurationSeconds, in queues);
    }

    /// <summary>
    /// Evaluates deterministic traversal pass criteria against measured summary values.
    /// </summary>
    public static bool EvaluateAcceptance(
        long frameCount,
        double totalDistanceMeters,
        double p95Ms,
        double effectiveFps,
        double targetDistanceMeters = DefaultTargetDistanceMeters,
        double maxP95Ms = DefaultMaxP95Ms,
        double minEffectiveFps = DefaultMinEffectiveFps) =>
        frameCount > 0
        && double.IsFinite(totalDistanceMeters)
        && totalDistanceMeters >= targetDistanceMeters
        && double.IsFinite(p95Ms)
        && p95Ms <= maxP95Ms
        && double.IsFinite(effectiveFps)
        && effectiveFps >= minEffectiveFps;

    /// <summary>
    /// Computes deterministic summary statistics and pass/fail verdict over recorded samples.
    /// </summary>
    public TraversalSummary ComputeSummary(
        double targetDistanceMeters = DefaultTargetDistanceMeters,
        double maxP95Ms = DefaultMaxP95Ms,
        double minEffectiveFps = DefaultMinEffectiveFps)
    {
        if (_frameCount == 0 || _windowCount == 0)
        {
            return TraversalSummary.Empty;
        }

        for (int i = 0; i < _windowCount; i++)
        {
            _sorted[i] = _samples[i];
        }

        Span<double> slice = _sorted.AsSpan(0, _windowCount);
        HeapSort(slice);

        double meanMs = _totalFrameMs / _frameCount;
        double p50Ms = PercentileSorted(slice, 0.50);
        double p95Ms = PercentileSorted(slice, 0.95);
        double p99Ms = PercentileSorted(slice, 0.99);
        double effectiveFps = _totalFrameMs > 0.0 ? (_frameCount * 1000.0) / _totalFrameMs : 0.0;
        bool passed = EvaluateAcceptance(
            _frameCount,
            _totalDistanceMeters,
            p95Ms,
            effectiveFps,
            targetDistanceMeters,
            maxP95Ms,
            minEffectiveFps);

        return new TraversalSummary(
            FrameCount: _frameCount,
            TotalDistanceMeters: _totalDistanceMeters,
            TotalDistanceKm: _totalDistanceMeters * 0.001,
            DurationSeconds: _durationSeconds,
            TotalFrameMs: _totalFrameMs,
            MinMs: _minMs,
            MeanMs: meanMs,
            P50Ms: p50Ms,
            P95Ms: p95Ms,
            P99Ms: p99Ms,
            MaxMs: _maxMs,
            EffectiveFps: effectiveFps,
            Hitches16Ms: _hitches16Ms,
            Hitches33Ms: _hitches33Ms,
            Hitches50Ms: _hitches50Ms,
            PeakPendingChunks: _peakPendingChunks,
            PeakPendingStructures: _peakPendingStructures,
            PeakPendingForests: _peakPendingForests,
            PeakPendingWater: _peakPendingWater,
            PeakPendingOrtho: _peakPendingOrtho,
            Passed: passed);
    }

    private static double PercentileSorted(ReadOnlySpan<double> sorted, double quantile)
    {
        int n = sorted.Length;
        if (n == 1)
        {
            return sorted[0];
        }

        double q = DeterministicMath.Clamp(quantile, 0.0, 1.0);
        double rank = q * (n - 1);
        int lo = (int)DeterministicMath.Floor(rank);
        int hi = lo + 1;
        if (hi >= n)
        {
            return sorted[n - 1];
        }

        double frac = rank - lo;
        return DeterministicMath.Lerp(sorted[lo], sorted[hi], frac);
    }

    private static void HeapSort(Span<double> values)
    {
        int n = values.Length;
        for (int i = n / 2 - 1; i >= 0; i--)
        {
            SiftDown(values, i, n);
        }

        for (int end = n - 1; end > 0; end--)
        {
            double temp = values[0];
            values[0] = values[end];
            values[end] = temp;
            SiftDown(values, 0, end);
        }
    }

    private static void SiftDown(Span<double> values, int root, int count)
    {
        int current = root;
        while (true)
        {
            int left = current * 2 + 1;
            if (left >= count)
            {
                break;
            }

            int largest = current;
            if (values[left] > values[largest])
            {
                largest = left;
            }

            int right = left + 1;
            if (right < count && values[right] > values[largest])
            {
                largest = right;
            }

            if (largest == current)
            {
                break;
            }

            double temp = values[current];
            values[current] = values[largest];
            values[largest] = temp;
            current = largest;
        }
    }
}
