using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    private const double DivePulloutReleasePitchRad = -15.0 * DeterministicMath.DegToRad;
    private const double ManualDiveOverrideElevator = 0.45;

    private BombingSpec? _bombingSpec;
    private readonly BombBayState _bombBay = new();
    private readonly DiveBrakeState _diveBrakes = new();
    private readonly BombingAutopilot _bombingAutopilot = new();
    private bool _bombingConfigured;
    private bool _autoReleaseEnabled;
    private int _prevRemainingStores;
    private double _lastStepLoadFactorG = 1.0;

    /// <summary>Loaded per-aircraft bombing specification (null preserves exact pre-0061 behaviour).</summary>
    public BombingSpec? BombingSpec => _bombingSpec;

    /// <summary>Animated bomb-bay door actuator, cavity drag, and interlock state.</summary>
    public BombBayState BombBay => _bombBay;

    /// <summary>Wing dive-brake actuator and automatic pull-out state (e.g. Ju 88 A-4).</summary>
    public DiveBrakeState DiveBrakes => _diveBrakes;

    /// <summary>Aerodynamic bombing-run autopilot (C-1 / K 4ü / Patin PDS / VirtualPilotPdi).</summary>
    public BombingAutopilot BombingAutopilotState => _bombingAutopilot;

    /// <summary>True when optical auto-release contact mode is armed.</summary>
    public bool AutoReleaseEnabled
    {
        get => _autoReleaseEnabled;
        set => _autoReleaseEnabled = value;
    }

    /// <summary>True while automatic dive pull-out recovery is actively commanding nose-up trim.</summary>
    public bool IsAutoPulloutActive => _diveBrakes.AutoPulloutActive;

    /// <summary>
    /// Attaches an optional <see cref="Combat.BombingSpec"/> loaded from <c>bombing.json</c>.
    /// Passing <see langword="null"/> restores exact pre-0061 behaviour (no bay drag or interlock).
    /// </summary>
    public void ConfigureBombing(BombingSpec? spec)
    {
        _bombingSpec = spec;
        _bombingConfigured = spec is not null;
        _bombBay.Configure(spec?.BombBay);
        _diveBrakes.Configure(spec?.DiveBrakes);
        _bombingAutopilot.Disengage();
        _stores.ConfigureBombBay(spec?.HasBombBay == true);
        _stores.SetBayOpenFraction(_bombBay.OpenFraction);
        _stores.SetFuzeMode(spec?.DefaultFuze ?? BombFuzeMode.Auto);
        _autoReleaseEnabled = false;
        _prevRemainingStores = _stores.RemainingStores;
        _lastStepLoadFactorG = 1.0;
    }

    private Controls StepBombingPreStep(Controls c, double dt)
    {
        if (!_bombingConfigured)
        {
            return c;
        }

        if (_stores.HasPendingInternalJettison && _bombBay.HasBay)
        {
            _bombBay.SetTargetOpen(true);
        }

        _bombBay.Step(dt);
        _stores.SetBayOpenFraction(_bombBay.OpenFraction);

        double aglM = HeightAboveSurface(State.Position);
        Vec3 forward = State.Orientation.Rotate(Vec3.UnitX);
        double pitchRad = DeterministicMath.Atan2(
            forward.Z,
            DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        bool manualOverride = DeterministicMath.Abs(c.Elevator) > ManualDiveOverrideElevator;

        _diveBrakes.Step(
            dt,
            aglM,
            pitchRad,
            _lastStepLoadFactorG,
            State.AngularVelocityBody.Y,
            manualOverride,
            out double pulloutElevatorBias);

        if (_diveBrakes.AutoPulloutActive)
        {
            if (_bombingAutopilot.Engaged)
            {
                _bombingAutopilot.Disengage();
            }

            c = c with { Elevator = DeterministicMath.Clamp(pulloutElevatorBias, -1.0, 1.0) };
        }
        else if (_bombingAutopilot.Engaged)
        {
            c = _bombingAutopilot.Step(State, in c, headingOrPdiErrorRad: 0.0, dt: dt, useExternalHeadingError: false);
        }

        _prevRemainingStores = _stores.RemainingStores;
        return c;
    }

    private void StepBombingPostStep(double loadFactorG)
    {
        if (!_bombingConfigured)
        {
            return;
        }

        _lastStepLoadFactorG = loadFactorG;
        if (_stores.RemainingStores < _prevRemainingStores
            && _diveBrakes.HasAutoPullout
            && _diveBrakes.HasDiveBrakes)
        {
            Vec3 forward = State.Orientation.Rotate(Vec3.UnitX);
            double pitchRad = DeterministicMath.Atan2(
                forward.Z,
                DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
            if (pitchRad < DivePulloutReleasePitchRad)
            {
                _diveBrakes.TriggerReleasePullout();
            }
        }
    }

    private double BombingExtraDragArea() =>
        _bombingConfigured
            ? _bombBay.CurrentDragAreaM2 + Definition.WingAreaM2 * _diveBrakes.CurrentCd0Increment
            : 0.0;

    private double BombingExtraPitchMoment(double qbar) =>
        _bombingConfigured && _bombBay.CurrentPitchMomentCue != 0.0
            ? _bombBay.CurrentPitchMomentCue * qbar * Definition.WingAreaM2 * Definition.MeanChordM
            : 0.0;
}
