using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Aerodynamic PD bombing-run autopilot (C-1, K 4ü, Patin PDS, LevelHold, and RAF
/// VirtualPilotPdi ~0.8 s human talk-on lag). Commands real control deflections and trim
/// bias — never kinematic rails — and disengages immediately on manual stick/rudder input
/// past <see cref="ManualBreakoutThreshold"/>. Zero allocations in <see cref="Step"/>.
/// </summary>
public sealed class BombingAutopilot
{
    public const double ManualBreakoutThreshold = 0.15;
    public const double VirtualPilotLagTauSeconds = 0.80;

    private double _filteredHeadingErr;
    private double _filteredHeadingErrRate;
    private double _altIntegral;

    public bool Engaged { get; private set; }
    public BombingAutopilotMode Mode { get; private set; }
    public double TargetAltitudeM { get; private set; }
    public double TargetHeadingRad { get; private set; }
    public bool DisengagedByBreakout { get; private set; }

    public void Engage(BombingAutopilotMode mode, double targetAltitudeM, double targetHeadingRad)
    {
        if (mode == BombingAutopilotMode.None)
        {
            Disengage();
            return;
        }

        Engaged = true;
        Mode = mode;
        TargetAltitudeM = targetAltitudeM;
        TargetHeadingRad = WrapAngle(targetHeadingRad);
        DisengagedByBreakout = false;
        _filteredHeadingErr = 0.0;
        _filteredHeadingErrRate = 0.0;
        _altIntegral = 0.0;
    }

    public void Disengage()
    {
        Engaged = false;
        Mode = BombingAutopilotMode.None;
        _filteredHeadingErr = 0.0;
        _filteredHeadingErrRate = 0.0;
        _altIntegral = 0.0;
    }

    public void AdjustCourse(double deltaRad)
    {
        if (double.IsFinite(deltaRad))
        {
            TargetHeadingRad = WrapAngle(TargetHeadingRad + deltaRad);
        }
    }

    /// <summary>
    /// Computes aerodynamic control commands for the current tick, or disengages immediately
    /// if the pilot moves stick or rudder beyond <see cref="ManualBreakoutThreshold"/>.
    /// </summary>
    public Controls Step(
        AircraftState state,
        in Controls manualControls,
        double headingOrPdiErrorRad,
        double dt,
        bool useExternalHeadingError = false,
        double courseKnobOffsetRad = 0.0)
    {
        if (!Engaged || Mode == BombingAutopilotMode.None)
        {
            return manualControls;
        }

        // Breakout safety invariant: any deliberate stick/rudder input returns full manual control.
        if (DeterministicMath.Abs(manualControls.Aileron) > ManualBreakoutThreshold
            || DeterministicMath.Abs(manualControls.Elevator) > ManualBreakoutThreshold
            || DeterministicMath.Abs(manualControls.Rudder) > ManualBreakoutThreshold)
        {
            Disengage();
            DisengagedByBreakout = true;
            return manualControls;
        }

        Vec3 forward = state.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = state.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -state.Orientation.Rotate(Vec3.UnitZ);

        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(
            forward.Z,
            DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        double rawHeadingErr = useExternalHeadingError
            ? WrapAngle(headingOrPdiErrorRad + courseKnobOffsetRad)
            : WrapAngle(TargetHeadingRad + courseKnobOffsetRad - heading);

        double maxBankRad;
        double bankKp;
        double bankKd;
        double pitchKp;
        double pitchKd;
        double rudderKp;
        double altKp;
        double vzKd;
        double effectiveHeadingErr = rawHeadingErr;

        switch (Mode)
        {
            case BombingAutopilotMode.VirtualPilotPdi:
                // Lightly damped second-order human talk-on response (~0.8 s lag).
                if (dt > 0.0)
                {
                    const double omegaN = 1.0 / VirtualPilotLagTauSeconds;
                    const double zeta = 0.72;
                    double accel = omegaN * omegaN * (rawHeadingErr - _filteredHeadingErr)
                        - 2.0 * zeta * omegaN * _filteredHeadingErrRate;
                    _filteredHeadingErrRate += accel * dt;
                    _filteredHeadingErr += _filteredHeadingErrRate * dt;
                }
                effectiveHeadingErr = _filteredHeadingErr;
                maxBankRad = 12.0 * DeterministicMath.DegToRad;
                bankKp = 1.25;
                bankKd = 0.38;
                pitchKp = 2.0;
                pitchKd = 0.55;
                rudderKp = 0.16;
                altKp = 0.0040;
                vzKd = 0.012;
                break;

            case BombingAutopilotMode.PatinPds:
                // High-speed 3-axis autopilot (Ju 88 A-4 / Ar 234 B-2): tight pitch/roll damping.
                maxBankRad = 14.0 * DeterministicMath.DegToRad;
                bankKp = 2.1;
                bankKd = 0.55;
                pitchKp = 2.8;
                pitchKd = 0.85;
                rudderKp = 0.25;
                altKp = 0.0045;
                vzKd = 0.018;
                break;

            case BombingAutopilotMode.KurssteuerungK4u:
                maxBankRad = 12.0 * DeterministicMath.DegToRad;
                bankKp = 1.7;
                bankKd = 0.45;
                pitchKp = 2.4;
                pitchKd = 0.70;
                rudderKp = 0.20;
                altKp = 0.0040;
                vzKd = 0.015;
                break;

            case BombingAutopilotMode.C1:
                maxBankRad = 12.0 * DeterministicMath.DegToRad;
                bankKp = 1.85;
                bankKd = 0.48;
                pitchKp = 2.5;
                pitchKd = 0.75;
                rudderKp = 0.22;
                altKp = 0.0042;
                vzKd = 0.016;
                break;

            default: // LevelHold
                effectiveHeadingErr = Mode == BombingAutopilotMode.LevelHold && !useExternalHeadingError
                    ? rawHeadingErr
                    : effectiveHeadingErr;
                maxBankRad = 10.0 * DeterministicMath.DegToRad;
                bankKp = 1.5;
                bankKd = 0.42;
                pitchKp = 2.2;
                pitchKd = 0.65;
                rudderKp = 0.16;
                altKp = 0.0038;
                vzKd = 0.014;
                break;
        }

        double desiredBank = DeterministicMath.Clamp(effectiveHeadingErr * 1.4, -maxBankRad, maxBankRad);
        double aileron = DeterministicMath.Clamp(
            (desiredBank - bank) * bankKp - state.AngularVelocityBody.X * bankKd,
            -1.0,
            1.0);

        double altError = TargetAltitudeM - state.Position.Z;
        if (dt > 0.0 && DeterministicMath.Abs(altError) < 250.0)
        {
            _altIntegral = DeterministicMath.Clamp(_altIntegral + altError * dt * 0.00018, -0.05, 0.05);
        }

        double desiredPitch = DeterministicMath.Clamp(
            altError * altKp - state.VelocityEnu.Z * vzKd + _altIntegral,
            -6.0 * DeterministicMath.DegToRad,
            6.0 * DeterministicMath.DegToRad);
        double elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * pitchKp - state.AngularVelocityBody.Y * pitchKd,
            -1.0,
            1.0);

        double rudder = DeterministicMath.Clamp(
            effectiveHeadingErr * rudderKp - state.AngularVelocityBody.Z * 0.45,
            -0.6,
            0.6);

        // Gently bleed trim bias so control surfaces stay centered during long straight runs.
        double trimElev = DeterministicMath.Clamp(manualControls.TrimElevator + elevator * 0.08 * dt, -1.0, 1.0);

        return manualControls with
        {
            Elevator = elevator,
            Aileron = aileron,
            Rudder = rudder,
            TrimElevator = trimElev,
        };
    }

    private static double WrapAngle(double angle)
    {
        while (angle > DeterministicMath.Pi)
        {
            angle -= DeterministicMath.TwoPi;
        }

        while (angle < -DeterministicMath.Pi)
        {
            angle += DeterministicMath.TwoPi;
        }

        return angle;
    }
}
