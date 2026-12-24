using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Follows the lightning around one observer (spec 0086): which flashes shine now, how bright they are at
/// the observer and when their thunder arrives. No allocation after construction. Not thread-safe.
/// </summary>
public sealed class LightningWatch
{
    /// <summary>Flashes further away are not followed.</summary>
    public const double RangeM = 70_000.0;

    /// <summary>Thunder is seldom heard further away.</summary>
    public const double AudibleM = 25_000.0;

    private const int Capacity = 96;
    private const double KeepSec = AudibleM / LightningStrike.SpeedOfSoundMs + CloudFieldModel.LightningSlotSec;
    private const double BrightnessRangeM = 4_000.0; // estimate: a quarter of the light at 7 km

    private struct Followed
    {
        public LightningStrike Strike;
        public bool Started, Heard;
    }

    private readonly Followed[] _followed = new Followed[Capacity];
    private readonly LightningStrike[] _started = new LightningStrike[Capacity];
    private int _count, _startedCount;
    private long _slot = long.MinValue;
    private CloudFieldModel? _field;

    /// <summary>One soft pulse per flash instead of the flicker of the strokes.</summary>
    public bool Calm { get; set; }

    /// <summary>Light at the observer, 0 to 1.</summary>
    public double LightAtObserver { get; private set; }

    /// <summary>The two flashes that shine most now, with <see cref="FirstLight"/> and <see cref="SecondLight"/>.</summary>
    public LightningStrike First { get; private set; }

    public LightningStrike Second { get; private set; }

    public double FirstLight { get; private set; }

    public double SecondLight { get; private set; }

    /// <summary>Distance of the nearest thunder that arrived with this update, 0 without.</summary>
    public double ThunderDistanceM { get; private set; }

    /// <summary>Flashes that began with this update.</summary>
    public ReadOnlySpan<LightningStrike> Started => _started.AsSpan(0, _startedCount);

    public void Clear()
    {
        (_count, _startedCount, _slot, _field) = (0, 0, long.MinValue, null);
        (LightAtObserver, FirstLight, SecondLight, ThunderDistanceM) = (0.0, 0.0, 0.0, 0.0);
    }

    public void Update(CloudFieldModel? field, Vec3 gridPoint, double timeSec)
    {
        if (field is null || !gridPoint.IsFinite || !(DeterministicMath.Abs(timeSec) < 1e9))
        {
            Clear();
            return;
        }

        long slot = (long)DeterministicMath.Floor(timeSec / CloudFieldModel.LightningSlotSec);
        if (slot != _slot || !ReferenceEquals(field, _field))
        {
            if (slot != _slot + 1 || !ReferenceEquals(field, _field))
            {
                _count = 0; // a jump in time: no thunder of flashes that nobody saw
            }

            (_slot, _field) = (slot, field);
            Forget(timeSec);
            Span<LightningStrike> fresh = stackalloc LightningStrike[24];
            int found = field.LightningIn(slot, gridPoint, RangeM, fresh);
            for (int i = 0; i < found && _count < Capacity; i++)
            {
                _followed[_count++] = new Followed { Strike = fresh[i] };
            }
        }

        (_startedCount, LightAtObserver, FirstLight, SecondLight, ThunderDistanceM) = (0, 0.0, 0.0, 0.0, 0.0);
        double first = 0.0, second = 0.0;
        for (int i = 0; i < _count; i++)
        {
            ref Followed f = ref _followed[i];
            double since = timeSec - f.Strike.TimeSec;
            if (since < 0.0)
            {
                continue;
            }

            if (!f.Started)
            {
                f.Started = true;
                _started[_startedCount++] = f.Strike;
            }

            if (f.Heard && since > LightningStrike.DurationSec)
            {
                continue;
            }

            double distance = f.Strike.DistanceM(gridPoint);
            if (!f.Heard && since * LightningStrike.SpeedOfSoundMs >= distance)
            {
                f.Heard = true;
                if (distance <= AudibleM && (ThunderDistanceM <= 0.0 || distance < ThunderDistanceM))
                {
                    ThunderDistanceM = DeterministicMath.Max(distance, 1.0);
                }
            }

            double light = f.Strike.LightAt(timeSec, Calm);
            if (light <= 0.0)
            {
                continue;
            }

            double near = distance / BrightnessRangeM;
            double seen = light / (1.0 + near * near);
            LightAtObserver += seen;
            if (seen > first)
            {
                (second, Second, SecondLight) = (first, First, FirstLight);
                (first, First, FirstLight) = (seen, f.Strike, light);
            }
            else if (seen > second)
            {
                (second, Second, SecondLight) = (seen, f.Strike, light);
            }
        }

        LightAtObserver = DeterministicMath.Min(LightAtObserver, 1.0);
    }

    private void Forget(double timeSec)
    {
        int kept = 0;
        for (int i = 0; i < _count; i++)
        {
            if (timeSec - _followed[i].Strike.TimeSec < KeepSec)
            {
                _followed[kept++] = _followed[i];
            }
        }

        _count = kept;
    }
}
