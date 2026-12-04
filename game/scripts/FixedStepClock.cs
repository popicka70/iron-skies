namespace IronSkies.Game;

/// <summary>
/// Fixed-step accumulator with a pause boundary that preserves fractional time.
/// </summary>
public sealed class FixedStepClock
{
    public bool Paused { get; private set; }
    public double Accumulator { get; private set; }
    public long StepCount { get; private set; }

    public void SetPaused(bool paused)
    {
        Paused = paused;
    }

    public void BeginFrame(double delta, double stepSeconds, bool forceSingleStep)
    {
        if (Paused)
        {
            return;
        }

        if (forceSingleStep)
        {
            Accumulator = stepSeconds;
        }
        else
        {
            Accumulator += delta;
        }
    }

    public void AddDelta(double delta)
    {
        if (!Paused)
        {
            Accumulator += delta;
        }
    }

    public bool TryTakeStep(double stepSeconds)
    {
        if (Paused || Accumulator < stepSeconds)
        {
            return false;
        }

        Accumulator -= stepSeconds;
        StepCount++;
        return true;
    }

    public void Reset(double accumulator = 0.0)
    {
        Accumulator = accumulator;
        StepCount = 0;
        Paused = false;
    }
}
