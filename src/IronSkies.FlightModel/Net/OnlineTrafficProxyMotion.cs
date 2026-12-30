using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Engine-free, deterministic, zero-allocation dead-reckoning and residual-error convergence
/// helper for ENet Channel 3 (<see cref="TrafficWorld"/>) online traffic proxies.
/// <para>
/// Advances both the authoritative target and rendered position along the proxy's velocity vector
/// so steady-state lag is zero, bridges the full <see cref="EntityInterestScheduler.FarAirIntervalSeconds"/>
/// (<c>2.0 s</c>) + jitter/loss window for ambient air proxies without freezing, and smoothly bleeds
/// small quantization/latency corrections without snapping.
/// </para>
/// </summary>
public static class OnlineTrafficProxyMotion
{
    /// <summary>Full-speed dead-reckoning window for Channel 3 air proxies (covers 2.0 s FarAir + 1 drop).</summary>
    public const double AirFullExtrapolationSeconds = 3.5;

    /// <summary>Ceiling where unrefreshed Channel 3 air proxies finish easing smoothly to a halt.</summary>
    public const double AirMaxExtrapolationSeconds = 4.5;

    /// <summary>Full-speed dead-reckoning window for Road/Rail/Sea proxies (covers 0.67 s mid-range + 1 drop).</summary>
    public const double SurfaceFullExtrapolationSeconds = 1.5;

    /// <summary>Ceiling where unrefreshed Road/Rail/Sea proxies finish easing smoothly to a halt.</summary>
    public const double SurfaceMaxExtrapolationSeconds = 2.2;

    /// <summary>Residual position error convergence time constant for air proxies (seconds).</summary>
    public const double AirErrorTauSeconds = 0.25;

    /// <summary>Residual position error convergence time constant for surface/maritime proxies (seconds).</summary>
    public const double SurfaceErrorTauSeconds = 0.18;

    /// <summary>Heading slew time constant (seconds) smoothing 1.4-deg HeadingByte quantization steps.</summary>
    public const double HeadingSlewTauSeconds = 0.15;

    /// <summary>Heading delta threshold above which a spawn batch represents a corridor turnaround.</summary>
    public const double TurnaroundHeadingRadThreshold = 0.75;

    /// <summary>
    /// Computes the smooth velocity scale factor in <c>[0, 1]</c> for a proxy at
    /// <paramref name="ageSinceDeltaSeconds"/>: <c>1.0</c> across the full-speed window,
    /// linearly ramping to <c>0.0</c> at the domain ceiling.
    /// </summary>
    public static double VelocityScaleForAge(TrafficDomain domain, double ageSinceDeltaSeconds)
    {
        double fullSec = domain == TrafficDomain.Air
            ? AirFullExtrapolationSeconds
            : SurfaceFullExtrapolationSeconds;
        double maxSec = domain == TrafficDomain.Air
            ? AirMaxExtrapolationSeconds
            : SurfaceMaxExtrapolationSeconds;

        if (ageSinceDeltaSeconds <= fullSec)
        {
            return 1.0;
        }

        if (ageSinceDeltaSeconds >= maxSec)
        {
            return 0.0;
        }

        return (maxSec - ageSinceDeltaSeconds) / (maxSec - fullSec);
    }

    /// <summary>
    /// Computes the effective dead-reckoned lead time (seconds) for progress-anchored Road/Rail
    /// proxies, integrating <see cref="VelocityScaleForAge"/> with C1 continuity.
    /// </summary>
    public static double EffectiveLeadSeconds(TrafficDomain domain, double ageSinceDeltaSeconds)
    {
        if (ageSinceDeltaSeconds <= 0.0)
        {
            return 0.0;
        }

        double fullSec = domain == TrafficDomain.Air
            ? AirFullExtrapolationSeconds
            : SurfaceFullExtrapolationSeconds;
        double maxSec = domain == TrafficDomain.Air
            ? AirMaxExtrapolationSeconds
            : SurfaceMaxExtrapolationSeconds;

        if (ageSinceDeltaSeconds <= fullSec)
        {
            return ageSinceDeltaSeconds;
        }

        double ramp = maxSec - fullSec;
        if (ageSinceDeltaSeconds < maxSec)
        {
            double w = (ageSinceDeltaSeconds - fullSec) / ramp;
            return fullSec + ramp * (w - 0.5 * w * w);
        }

        return fullSec + 0.5 * ramp;
    }

    /// <summary>
    /// Advances a single traffic proxy smoothly by <paramref name="dt"/> along its velocity vector
    /// while converging residual target error exponentially. Zero heap allocations.
    /// </summary>
    public static void Step(
        TrafficDomain domain,
        bool moving,
        double speedMs,
        double headingRad,
        double dt,
        double anchorEastM,
        double anchorNorthM,
        ref double ageSinceDeltaSeconds,
        ref double targetEastM,
        ref double targetNorthM,
        double targetAltitudeM,
        ref double eastM,
        ref double northM,
        ref double altitudeM,
        ref double visualHeadingRad)
    {
        if (dt <= 0.0)
        {
            return;
        }

        double prevAge = ageSinceDeltaSeconds;
        ageSinceDeltaSeconds += dt;

        if (moving && speedMs > 0.05)
        {
            double dirE = DeterministicMath.Sin(headingRad);
            double dirN = DeterministicMath.Cos(headingRad);
            double prevLead = EffectiveLeadSeconds(domain, prevAge);
            double nextLead = EffectiveLeadSeconds(domain, ageSinceDeltaSeconds);
            double stepDistM = speedMs * (nextLead - prevLead);

            if (domain is TrafficDomain.Road or TrafficDomain.Rail)
            {
                double leadM = speedMs * nextLead;
                targetEastM = anchorEastM + dirE * leadM;
                targetNorthM = anchorNorthM + dirN * leadM;
            }
            else if (stepDistM > 0.0)
            {
                targetEastM += dirE * stepDistM;
                targetNorthM += dirN * stepDistM;
            }

            if (stepDistM > 0.0)
            {
                eastM += dirE * stepDistM;
                northM += dirN * stepDistM;
            }
        }

        double tau = domain == TrafficDomain.Air ? AirErrorTauSeconds : SurfaceErrorTauSeconds;
        double blend = 1.0 - DeterministicMath.Exp(-dt / tau);
        eastM += (targetEastM - eastM) * blend;
        northM += (targetNorthM - northM) * blend;
        altitudeM += (targetAltitudeM - altitudeM) * blend;

        double headingBlend = 1.0 - DeterministicMath.Exp(-dt / HeadingSlewTauSeconds);
        double dHdg = WrapSignedRadians(headingRad - visualHeadingRad);
        visualHeadingRad = NormalizeHeadingRadians(visualHeadingRad + dHdg * headingBlend);
    }

    /// <summary>
    /// Returns true when a repeated spawn entry should hard-snap the rendered proxy (corridor
    /// turnaround or large jump) rather than converging smoothly (pre-ack spawn repeat).
    /// </summary>
    public static bool ShouldSnapOnSpawnRepeat(
        double currentEastM,
        double currentNorthM,
        double currentHeadingRad,
        double newEastM,
        double newNorthM,
        double newHeadingRad,
        double snapDistanceMeters = 800.0)
    {
        double dx = newEastM - currentEastM;
        double dy = newNorthM - currentNorthM;
        if (dx * dx + dy * dy > snapDistanceMeters * snapDistanceMeters)
        {
            return true;
        }

        return DeterministicMath.Abs(WrapSignedRadians(newHeadingRad - currentHeadingRad))
            > TurnaroundHeadingRadThreshold;
    }

    private static double WrapSignedRadians(double rad)
    {
        double w = rad - DeterministicMath.TwoPi * DeterministicMath.Floor((rad + DeterministicMath.Pi) / DeterministicMath.TwoPi);
        return w <= -DeterministicMath.Pi ? w + DeterministicMath.TwoPi : w;
    }

    private static double NormalizeHeadingRadians(double rad)
    {
        double n = rad - DeterministicMath.TwoPi * DeterministicMath.Floor(rad / DeterministicMath.TwoPi);
        return n < 0.0 ? n + DeterministicMath.TwoPi : (n >= DeterministicMath.TwoPi ? 0.0 : n);
    }
}
