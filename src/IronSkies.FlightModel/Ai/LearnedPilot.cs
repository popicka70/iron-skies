using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Learned fighter pilot controller backed by a <see cref="PolicyNetwork"/> and optional
/// <see cref="PilotPerception"/> (Spec 0036 Step 5). Outputs <see cref="Controls"/> only,
/// allocates zero heap memory during <see cref="Compute"/>, and is deterministic across runs.
/// </summary>
public sealed class LearnedPilot
{
    private readonly PolicyNetwork _network;
    private readonly double[] _obsScratch;
    private readonly double[] _actScratch;
    private readonly double[] _netScratchA;
    private readonly double[] _netScratchB;
    private readonly double _actionNoiseSigma;
    private readonly TacticalIntentLayer? _tactical;

    private DeterministicRandom _noiseRng;
    private Controls _heldControls;
    private AiDamageResponseState _damageState;
    private double _lastThrottle = 0.85;
    private double _initialAmmo = -1.0;
    private int _ticksUntilEval;

    public LearnedPilot(
        PolicyNetwork network,
        PilotPerception? perception = null,
        int decisionIntervalTicks = AiPilotProfile.DefaultDecisionIntervalTicks,
        double actionNoiseSigma = 0.0,
        ulong noiseSeed = 0x0036_0A15UL,
        TacticalIntentLayer? tactical = null)
    {
        _network = network ?? throw new ArgumentNullException(nameof(network));
        if (network.ObsDim < PolicyObservationBuilder.ObservationDim ||
            network.ActDim < PolicyObservationBuilder.ActionDim)
        {
            throw new ArgumentException(
                $"Policy network dims ({network.ObsDim}->{network.ActDim}) are smaller than required " +
                $"{PolicyObservationBuilder.ObservationDim}->{PolicyObservationBuilder.ActionDim}.",
                nameof(network));
        }

        Perception = perception;
        _tactical = tactical;
        DecisionIntervalTicks = System.Math.Max(1, decisionIntervalTicks);
        _actionNoiseSigma = double.IsFinite(actionNoiseSigma) && actionNoiseSigma > 0.0
            ? actionNoiseSigma
            : 0.0;
        _noiseRng = new DeterministicRandom(noiseSeed);
        _obsScratch = new double[network.ObsDim];
        _actScratch = new double[network.ActDim];
        _netScratchA = new double[network.MaxLayerWidth];
        _netScratchB = new double[network.MaxLayerWidth];
        _heldControls = new Controls(GearDown: 0.0, Radiator: 0.5, Mixture: 0.9);
    }

    public LearnedPilot(
        PolicyNetwork network,
        AiPilotProfile profile,
        PilotPerception? perception = null,
        ulong noiseSeed = 0x0036_0A15UL,
        TacticalIntentLayer? tactical = null)
        : this(
            network,
            perception,
            profile.DecisionIntervalTicks,
            profile.ActionNoiseSigma,
            noiseSeed,
            tactical)
    {
    }

    public PolicyNetwork Network => _network;
    public PilotPerception? Perception { get; }
    public TacticalIntentLayer? Tactical => _tactical;
    public TacticalIntent CurrentIntent => _tactical?.CurrentIntent ?? (Searching ? TacticalIntent.Search : TacticalIntent.Engage);
    public int DecisionIntervalTicks { get; }
    public double ActionNoiseSigma => _actionNoiseSigma;
    public bool FireRequested { get; private set; }
    public bool Searching { get; private set; }
    public double DistanceMeters { get; private set; }
    public bool BailoutRequested => _damageState.BailoutRequested || (_tactical?.BailoutRequested ?? false);
    public byte DesiredFeatherMask => (byte)(_damageState.LatchedFeatherMask | (_tactical?.DesiredFeatherMask ?? 0));

    /// <summary>
    /// Computes pilot <see cref="Controls"/> from full simulator telemetry, weapons, and damage state.
    /// </summary>
    public Controls Compute(
        AircraftSimulator selfSim,
        AircraftState target,
        double dt,
        Vec3? localDisplacement = null,
        Vec3? sunDirection = null,
        ILineOfSightQuery? lineOfSight = null)
    {
        AircraftState selfState = selfSim.State;
        if (_initialAmmo < 0.0)
        {
            _initialAmmo = selfSim.Weapons.TotalAmmo;
        }

        Vec3 toTarget = localDisplacement ?? (target.Position - selfState.Position);
        AiDamageAssessment damage = AiDamageResponse.Assess(selfSim);
        AiDamageResponse.UpdateStateAndActuateFeather(selfSim, in damage, ref _damageState);

        if (damage.PilotKilled)
        {
            _heldControls = Controls.Neutral;
            _lastThrottle = 0.0;
            FireRequested = false;
            return Controls.Neutral;
        }

        UpdatePerception(in selfState, selfSim.Telemetry.LoadFactorG, toTarget, target.VelocityEnu, dt,
            sunDirection, lineOfSight, damage.PilotWounded, selfSim.AirframeDamage.PilotHealth);

        bool tacticalOverride = false;
        PerceivedContact contact = default;
        if (_tactical is not null)
        {
            contact = ResolveContactForTactical(toTarget, target.VelocityEnu - selfState.VelocityEnu);
            tacticalOverride = _tactical.Update(selfSim, in contact, dt);
        }

        if (tacticalOverride)
        {
            _heldControls = _tactical!.ComputeTacticalControls(selfSim, in contact);
            _lastThrottle = _heldControls.Throttle;
            FireRequested = false;
            _ticksUntilEval = 0;
            return _heldControls;
        }

        if (_damageState.BailoutRequested)
        {
            Vec3 homeDir = _tactical?.HomeDirectionEnu ?? (toTarget.LengthSquared > 1.0 ? -toTarget : Vec3.UnitX);
            _heldControls = AiDamageResponse.ComputeDamagedFlightControls(selfSim, in damage, ref _damageState, homeDir);
            _lastThrottle = _heldControls.Throttle;
            FireRequested = false;
            _ticksUntilEval = 0;
            return _heldControls;
        }

        if (_ticksUntilEval <= 0)
        {
            PolicyObservationBuilder.WriteFromSimulator(
                _obsScratch,
                selfSim,
                Perception,
                _lastThrottle,
                _initialAmmo,
                toTarget,
                target.VelocityEnu);
            EvaluatePolicyToControls();
            _ticksUntilEval = DecisionIntervalTicks - 1;
        }
        else
        {
            _ticksUntilEval--;
        }

        if (damage.HasAnyDamage || _damageState.RtbLatched)
        {
            Controls guarded = AiDamageResponse.ApplySafetyAndCountermeasures(selfSim, _heldControls, in damage, ref _damageState);
            _lastThrottle = guarded.Throttle;
            FireRequested = guarded.Fire;
            return guarded;
        }

        return _heldControls;
    }

    /// <summary>
    /// Overload matching <c>PursuitPilot.Compute(...)</c> ergonomics for callers without a
    /// full <see cref="AircraftSimulator"/> handle (assumes intact airframe/weapons).
    /// </summary>
    public Controls Compute(
        AircraftState self,
        AircraftState target,
        double dt,
        Vec3? localDisplacement = null,
        double loadFactorG = 1.0,
        Vec3? sunDirection = null,
        ILineOfSightQuery? lineOfSight = null)
    {
        Vec3 toTarget = localDisplacement ?? (target.Position - self.Position);
        UpdatePerception(in self, loadFactorG, toTarget, target.VelocityEnu, dt,
            sunDirection, lineOfSight);

        if (_tactical is not null)
        {
            PerceivedContact tacContact = ResolveContactForTactical(toTarget, target.VelocityEnu - self.VelocityEnu);
            if (_tactical.Update(in self, self.VelocityEnu.Length, 1.0, 1.0, 0.0, 100, in tacContact, dt))
            {
                _heldControls = _tactical.ComputeTacticalControls(in self, in tacContact);
                _lastThrottle = _heldControls.Throttle;
                FireRequested = false;
                _ticksUntilEval = 0;
                return _heldControls;
            }
        }

        if (_ticksUntilEval <= 0)
        {
            double speed = self.VelocityEnu.Length;
            Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
            double fwdDot = speed > 1e-6 ? forward.Dot(self.VelocityEnu / speed) : 1.0;
            double alphaApprox = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - fwdDot * fwdDot)) * 0.25;
            var approxTelemetry = new FlightTelemetry(
                AlphaRad: alphaApprox,
                BetaRad: 0.0,
                Mach: speed / 340.0,
                LoadFactorG: loadFactorG,
                ThrustN: 0.0,
                DynamicPressurePa: 0.5 * 1.225 * speed * speed,
                SpeedMs: speed,
                DensityKgM3: 1.225,
                OnGround: false,
                BuffetIntensity: 0.0);

            PilotVision vision;
            PerceivedContact contact;
            double memorySeconds;
            if (Perception is not null)
            {
                vision = Perception.Vision;
                contact = Perception.Contact;
                memorySeconds = Perception.Profile.MemorySeconds;
            }
            else
            {
                vision = new PilotVision(Acuity: 1.0, FieldOfViewScale: 1.0, Blackout: 0.0, Redout: 0.0);
                contact = new PerceivedContact(
                    Known: true,
                    Visible: true,
                    RelativePosition: toTarget,
                    RelativeVelocity: target.VelocityEnu - self.VelocityEnu,
                    SecondsSinceSeen: 0.0);
                memorySeconds = 12.0;
            }

            PolicyObservationBuilder.Write(
                _obsScratch,
                in self,
                in approxTelemetry,
                _lastThrottle,
                healthNormalized: 1.0,
                ammoNormalized: 1.0,
                engine0Integrity: 1.0,
                wingIntegrityAsymmetry: 0.0,
                in vision,
                in contact,
                memorySeconds);
            EvaluatePolicyToControls();
            _ticksUntilEval = DecisionIntervalTicks - 1;
        }
        else
        {
            _ticksUntilEval--;
        }

        return _heldControls;
    }

    private PerceivedContact ResolveContactForTactical(Vec3 toTarget, Vec3 relVel)
    {
        if (Perception is not null)
        {
            return Perception.Contact;
        }

        return new PerceivedContact(
            Known: true,
            Visible: true,
            RelativePosition: toTarget,
            RelativeVelocity: relVel,
            SecondsSinceSeen: 0.0);
    }

    private void UpdatePerception(
        in AircraftState self,
        double loadFactorG,
        Vec3 toTarget,
        Vec3 targetVelEnu,
        double dt,
        Vec3? sunDirection,
        ILineOfSightQuery? lineOfSight,
        bool pilotWounded = false,
        double pilotHealth01 = 1.0)
    {
        if (Perception is not null)
        {
            Perception.Update(self, loadFactorG, toTarget, targetVelEnu, dt, sunDirection, lineOfSight, pilotWounded, pilotHealth01);
            PerceivedContact contact = Perception.Contact;
            Searching = !contact.Known;
            DistanceMeters = contact.Known ? contact.RelativePosition.Length : double.PositiveInfinity;
        }
        else
        {
            Searching = false;
            DistanceMeters = toTarget.Length;
        }
    }

    private void EvaluatePolicyToControls()
    {
        _network.Evaluate(_obsScratch, _actScratch, _netScratchA, _netScratchB);

        double n0 = 0.0;
        double n1 = 0.0;
        double n2 = 0.0;
        double n3 = 0.0;
        if (_actionNoiseSigma > 0.0)
        {
            // Zero-mean triangular noise with std == _actionNoiseSigma (sqrt(6) * sigma * (u1 + u2 - 1)).
            double scale = _actionNoiseSigma * 2.449489742783178;
            n0 = (_noiseRng.NextDouble() + _noiseRng.NextDouble() - 1.0) * scale;
            n1 = (_noiseRng.NextDouble() + _noiseRng.NextDouble() - 1.0) * scale;
            n2 = (_noiseRng.NextDouble() + _noiseRng.NextDouble() - 1.0) * scale;
            n3 = (_noiseRng.NextDouble() + _noiseRng.NextDouble() - 1.0) * scale;
        }

        double elev = PolicyObservationBuilder.ClampFinite(_actScratch[0] + n0, -1.0, 1.0);
        double ail = PolicyObservationBuilder.ClampFinite(_actScratch[1] + n1, -1.0, 1.0);
        double rud = PolicyObservationBuilder.ClampFinite(_actScratch[2] + n2, -1.0, 1.0);
        double throttle = DeterministicMath.Clamp((PolicyObservationBuilder.ClampFinite(_actScratch[3] + n3, -1.0, 1.0) + 1.0) * 0.5, 0.0, 1.0);
        bool fire = _actScratch[4] > 0.0 && !Searching;

        _lastThrottle = throttle;
        FireRequested = fire;
        _heldControls = new Controls(
            Elevator: elev,
            Aileron: ail,
            Rudder: rud,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            TrimElevator: 0.0,
            TrimAileron: 0.0,
            TrimRudder: 0.0,
            Mixture: 0.9,
            Fire: fire).Clamped();
    }
}
