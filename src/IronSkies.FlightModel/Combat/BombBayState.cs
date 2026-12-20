using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Deterministic bomb-bay door actuator, cavity drag penalty, pitch cue, and
/// safe-release interlock state (ADR-0030). Zero allocations in <see cref="Step"/>.
/// </summary>
public sealed class BombBayState
{
    /// <summary>Door open fraction at or above which internal bay stations may release.</summary>
    public const double ReleaseInterlockThreshold = 0.90;

    public bool HasBay { get; private set; }
    public BombBayStyle Style { get; private set; }
    public double OpenFraction { get; private set; }
    public double TargetOpen { get; private set; }
    public double TransitSeconds { get; private set; }
    public double OpenDragAreaM2 { get; private set; }
    public double PitchMomentCue { get; private set; }

    /// <summary>Current open-bay parasite drag area (m²): <c>OpenFraction * OpenDragAreaM2</c>.</summary>
    public double CurrentDragAreaM2 => HasBay ? OpenFraction * OpenDragAreaM2 : 0.0;

    /// <summary>Current nose-down pitch-moment coefficient cue scaled by open fraction.</summary>
    public double CurrentPitchMomentCue => HasBay ? OpenFraction * PitchMomentCue : 0.0;

    /// <summary>True when there is no bay or doors are open at least <see cref="ReleaseInterlockThreshold"/>.</summary>
    public bool IsOpenForRelease => !HasBay || OpenFraction >= ReleaseInterlockThreshold;

    public void Configure(BombBaySpec? spec)
    {
        if (spec is null || !spec.HasBay)
        {
            HasBay = false;
            Style = BombBayStyle.None;
            TransitSeconds = 0.0;
            OpenDragAreaM2 = 0.0;
            PitchMomentCue = 0.0;
            OpenFraction = 0.0;
            TargetOpen = 0.0;
            return;
        }

        HasBay = true;
        Style = spec.Style;
        TransitSeconds = DeterministicMath.Max(0.0, spec.TransitSeconds);
        OpenDragAreaM2 = DeterministicMath.Max(0.0, spec.OpenDragAreaM2);
        PitchMomentCue = spec.PitchMomentCue;
        OpenFraction = 0.0;
        TargetOpen = 0.0;
    }

    public void Reset()
    {
        OpenFraction = 0.0;
        TargetOpen = 0.0;
    }

    public void SetTargetOpen(bool open)
    {
        if (!HasBay)
        {
            TargetOpen = 0.0;
            return;
        }

        TargetOpen = open ? 1.0 : 0.0;
    }

    public bool Toggle()
    {
        if (!HasBay)
        {
            return false;
        }

        bool open = TargetOpen < 0.5;
        TargetOpen = open ? 1.0 : 0.0;
        return open;
    }

    /// <summary>Immediately snaps both current and target bay position (for tests / promo flags).</summary>
    public void SetOpenImmediate(double fraction)
    {
        if (!HasBay)
        {
            OpenFraction = 0.0;
            TargetOpen = 0.0;
            return;
        }

        double clamped = DeterministicMath.Clamp(fraction, 0.0, 1.0);
        OpenFraction = clamped;
        TargetOpen = clamped;
    }

    public void Step(double dt)
    {
        if (!HasBay || dt <= 0.0)
        {
            return;
        }

        if (TransitSeconds <= 1e-9)
        {
            OpenFraction = TargetOpen;
            return;
        }

        double maxDelta = dt / TransitSeconds;
        double delta = TargetOpen - OpenFraction;
        if (delta > maxDelta)
        {
            OpenFraction += maxDelta;
        }
        else if (delta < -maxDelta)
        {
            OpenFraction -= maxDelta;
        }
        else
        {
            OpenFraction = TargetOpen;
        }

        OpenFraction = DeterministicMath.Clamp(OpenFraction, 0.0, 1.0);
    }
}
