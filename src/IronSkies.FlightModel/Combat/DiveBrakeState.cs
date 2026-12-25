using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Operational phase of wing dive brakes and optional <i>Sturzflugautomatik</i> recovery.</summary>
public enum DiveBrakePhase : byte
{
    Idle = 0,
    DiveArmed = 1,
    PulloutActive = 2,
    Recovered = 3,
}

/// <summary>
/// Deterministic perforated dive-brake actuator and automatic trim-tab pull-out state machine
/// (e.g. Ju 88 A-4 <i>Sturzflugautomatik</i>, ADR-0030). Zero allocations in <see cref="Step"/>.
/// </summary>
public sealed class DiveBrakeState
{
    private const double WarningMarginMeters = 50.0;
    private const double ArmedDivePitchThresholdRad = -20.0 * DeterministicMath.DegToRad;
    private const double RecoveryCompletePitchRad = 5.0 * DeterministicMath.DegToRad;
    private const double MinDeployForAutoPullout = 0.50;

    public bool HasDiveBrakes { get; private set; }
    public double DeployFraction { get; private set; }
    public bool TargetDeployed { get; private set; }
    public double TransitSeconds { get; private set; }
    public double Cd0Increment { get; private set; }
    public bool HasAutoPullout { get; private set; }
    public bool HasDiveSiren { get; private set; }
    public double PulloutG { get; private set; } = 4.2;
    public double DefaultReleaseAglM { get; private set; } = 600.0;
    public double ReleaseAglM { get; private set; } = 600.0;
    public DiveBrakePhase Phase { get; private set; }
    public bool AutoPulloutWarning { get; private set; }

    public bool AutoPulloutActive => Phase == DiveBrakePhase.PulloutActive;

    /// <summary>Current zero-lift parasite drag increment from dive brakes.</summary>
    public double CurrentCd0Increment => HasDiveBrakes ? DeployFraction * Cd0Increment : 0.0;

    public void Configure(DiveBrakeSpec? spec)
    {
        if (spec is null || spec.Cd0Increment <= 0.0)
        {
            HasDiveBrakes = false;
            TransitSeconds = 0.0;
            Cd0Increment = 0.0;
            HasAutoPullout = false;
            HasDiveSiren = false;
            PulloutG = 4.2;
            DefaultReleaseAglM = 600.0;
            ReleaseAglM = 600.0;
            DeployFraction = 0.0;
            TargetDeployed = false;
            Phase = DiveBrakePhase.Idle;
            AutoPulloutWarning = false;
            return;
        }

        HasDiveBrakes = true;
        TransitSeconds = DeterministicMath.Max(0.0, spec.TransitSeconds);
        Cd0Increment = DeterministicMath.Max(0.0, spec.Cd0Increment);
        HasAutoPullout = spec.HasAutoPullout;
        HasDiveSiren = spec.HasDiveSiren;
        PulloutG = DeterministicMath.Clamp(spec.PulloutG, 1.5, 9.0);
        DefaultReleaseAglM = DeterministicMath.Max(0.0, spec.DefaultReleaseAglM);
        ReleaseAglM = DefaultReleaseAglM;
        DeployFraction = 0.0;
        TargetDeployed = false;
        Phase = DiveBrakePhase.Idle;
        AutoPulloutWarning = false;
    }

    public void Reset()
    {
        DeployFraction = 0.0;
        TargetDeployed = false;
        Phase = DiveBrakePhase.Idle;
        AutoPulloutWarning = false;
        ReleaseAglM = DefaultReleaseAglM;
    }

    public void SetTargetDeployed(bool deployed)
    {
        if (!HasDiveBrakes)
        {
            TargetDeployed = false;
            return;
        }

        TargetDeployed = deployed;
        if (deployed && Phase != DiveBrakePhase.PulloutActive)
        {
            Phase = HasAutoPullout ? DiveBrakePhase.DiveArmed : DiveBrakePhase.Idle;
        }
        else if (!deployed && Phase == DiveBrakePhase.DiveArmed)
        {
            Phase = DiveBrakePhase.Idle;
        }
    }

    public bool Toggle()
    {
        if (!HasDiveBrakes)
        {
            return false;
        }

        bool next = !TargetDeployed;
        SetTargetDeployed(next);
        return next;
    }

    public void SetDeployImmediate(double fraction)
    {
        if (!HasDiveBrakes)
        {
            DeployFraction = 0.0;
            TargetDeployed = false;
            return;
        }

        double clamped = DeterministicMath.Clamp(fraction, 0.0, 1.0);
        DeployFraction = clamped;
        TargetDeployed = clamped >= 0.5;
        if (TargetDeployed && HasAutoPullout && Phase == DiveBrakePhase.Idle)
        {
            Phase = DiveBrakePhase.DiveArmed;
        }
        else if (!TargetDeployed && Phase == DiveBrakePhase.DiveArmed)
        {
            Phase = DiveBrakePhase.Idle;
        }
    }

    public void SetReleaseAglM(double aglM)
    {
        if (double.IsFinite(aglM))
        {
            ReleaseAglM = DeterministicMath.Clamp(aglM, 150.0, 5000.0);
        }
    }

    /// <summary>Initiates automatic recovery immediately after bomb release during a dive.</summary>
    public void TriggerReleasePullout()
    {
        if (!HasDiveBrakes || !HasAutoPullout)
        {
            return;
        }

        if (DeployFraction >= MinDeployForAutoPullout || TargetDeployed)
        {
            Phase = DiveBrakePhase.PulloutActive;
            TargetDeployed = false;
        }
    }

    /// <summary>
    /// Advances brake deployment and automatic pull-out trim bias.
    /// <paramref name="autoElevatorBias"/> is positive nose-up in <c>[0, 0.9]</c> when pulling out.
    /// </summary>
    public void Step(
        double dt,
        double aglM,
        double pitchRad,
        double loadFactorG,
        double pitchRateRadPerSec,
        bool manualOverride,
        out double autoElevatorBias)
    {
        autoElevatorBias = 0.0;
        AutoPulloutWarning = false;
        if (!HasDiveBrakes || dt <= 0.0)
        {
            return;
        }

        if (manualOverride && Phase == DiveBrakePhase.PulloutActive)
        {
            Phase = DiveBrakePhase.Idle;
        }

        if (HasAutoPullout && !manualOverride)
        {
            if (Phase == DiveBrakePhase.DiveArmed
                && DeployFraction >= MinDeployForAutoPullout
                && pitchRad < ArmedDivePitchThresholdRad)
            {
                if (aglM <= ReleaseAglM)
                {
                    Phase = DiveBrakePhase.PulloutActive;
                    TargetDeployed = false;
                }
                else if (aglM <= ReleaseAglM + WarningMarginMeters)
                {
                    AutoPulloutWarning = true;
                }
            }
            else if (Phase == DiveBrakePhase.Recovered && TargetDeployed && aglM > ReleaseAglM + WarningMarginMeters)
            {
                Phase = DiveBrakePhase.DiveArmed;
            }
        }

        if (Phase == DiveBrakePhase.PulloutActive)
        {
            TargetDeployed = false;
            if (pitchRad >= RecoveryCompletePitchRad)
            {
                Phase = DiveBrakePhase.Recovered;
            }
            else
            {
                // Trim-tab regulated positive load factor toward PulloutG (e.g. 4.2 g on Ju 88 A-4).
                double gError = PulloutG - loadFactorG;
                autoElevatorBias = DeterministicMath.Clamp(
                    0.32 + gError * 0.14 - pitchRateRadPerSec * 0.45,
                    0.0,
                    0.90);
            }
        }

        double target = TargetDeployed ? 1.0 : 0.0;
        if (TransitSeconds <= 1e-9)
        {
            DeployFraction = target;
            return;
        }

        double maxDelta = dt / TransitSeconds;
        double delta = target - DeployFraction;
        if (delta > maxDelta)
        {
            DeployFraction += maxDelta;
        }
        else if (delta < -maxDelta)
        {
            DeployFraction -= maxDelta;
        }
        else
        {
            DeployFraction = target;
        }

        DeployFraction = DeterministicMath.Clamp(DeployFraction, 0.0, 1.0);
    }
}
