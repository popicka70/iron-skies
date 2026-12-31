using System;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Bounded fixed-timestep accumulator for authoritative server ticks and client physics
/// prediction. Consumes step budget before stepping so an exception or frame stall can
/// never accumulate multi-second debt and play back accelerated catch-up bursts.
/// Zero allocations.
/// </summary>
public static class NetStepClock
{
    /// <summary>
    /// Adds clamped <paramref name="deltaSeconds"/> to <paramref name="accumulator"/>,
    /// consumes up to <paramref name="maxStepsPerFrame"/> fixed steps of length
    /// <paramref name="stepSeconds"/>, and drops any excess backlog beyond one partial step.
    /// </summary>
    public static int ConsumeStepBudget(
        ref double accumulator,
        double deltaSeconds,
        double stepSeconds,
        int maxStepsPerFrame)
    {
        if (!double.IsFinite(stepSeconds) || stepSeconds <= 0.0 || maxStepsPerFrame <= 0)
        {
            return 0;
        }

        if (!double.IsFinite(accumulator) || accumulator < 0.0)
        {
            accumulator = 0.0;
        }

        double maxWindow = stepSeconds * maxStepsPerFrame;
        if (double.IsFinite(deltaSeconds) && deltaSeconds > 0.0)
        {
            double clampedDelta = deltaSeconds > maxWindow ? maxWindow : deltaSeconds;
            accumulator += clampedDelta;
            if (accumulator > maxWindow)
            {
                accumulator = maxWindow;
            }
        }

        int steps = 0;
        while (accumulator >= stepSeconds && steps < maxStepsPerFrame)
        {
            accumulator -= stepSeconds;
            steps++;
        }

        // Never carry multi-frame fast-forward debt into subsequent frames after a stall.
        if (accumulator >= stepSeconds)
        {
            accumulator = 0.0;
        }

        return steps;
    }
}
