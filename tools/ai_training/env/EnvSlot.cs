using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// One deterministic, self-contained 1v1 combat environment slot.
/// The agent flies a real <see cref="AircraftSimulator"/> through <see cref="Controls"/>
/// and perceives the opponent strictly through <see cref="PilotPerception"/>.
/// Zero heap allocations occur inside <see cref="Step"/> between episode resets.
/// </summary>
public sealed class EnvSlot
{
    private const double MinFloorAltitudeM = 100.0;

    private readonly AircraftDefinition _agentDef;
    private readonly AircraftDefinition _oppDef;
    private readonly AmmunitionCatalogue _ammo;
    private readonly TrainingConfig _config;
    private readonly CloudSlabLineOfSight _cloudLos = new();

    private AircraftSimulator _agentSim = null!;
    private AircraftSimulator _oppSim = null!;
    private DamageTarget _agentTarget = null!;
    private DamageTarget _oppTarget = null!;
    private PilotPerception _agentPerception = null!;
    private PursuitPilot _oppPilot = null!;
    private AirborneTrimResult _agentTrim;
    private double _initialAgentAmmo;
    private double _lastThrottle;
    private double _prevRangeM;
    private double _prevAgentHealth;
    private double _prevOppHealth;
    private ulong _episodeSeed;
    private ulong _episodeHash;
    private int _decisionStep;
    private TrainingScenario _scenario;
    private bool _hasValidReset;

    public EnvSlot(
        AircraftDefinition agentDef,
        AircraftDefinition oppDef,
        AmmunitionCatalogue ammo,
        TrainingConfig config)
    {
        _agentDef = agentDef;
        _oppDef = oppDef;
        _ammo = ammo;
        _config = config;
    }

    public ulong EpisodeHash => _episodeHash;

    public ulong Reset(ulong seed, TrainingScenario scenario, Span<float> obsOut)
    {
        _episodeSeed = seed == 0 ? 0x0036_0001UL : seed;
        _scenario = scenario;
        ResetInternal();
        WriteObservation(obsOut);
        return _episodeHash;
    }

    public void Step(
        ReadOnlySpan<float> actions,
        Span<float> obsOut,
        out float reward,
        out byte terminated,
        out byte truncated,
        out ulong completedEpisodeHash)
    {
        if (!_hasValidReset)
        {
            ResetInternal();
        }

        double elev = SanitizeAction(actions[0]);
        double ail = SanitizeAction(actions[1]);
        double rud = SanitizeAction(actions[2]);
        double throttle = DeterministicMath.Clamp((SanitizeAction(actions[3]) + 1.0) * 0.5, 0.0, 1.0);
        bool fire = actions[4] > 0.0f;
        _lastThrottle = throttle;

        var agentControls = new Controls(
            Elevator: elev,
            Aileron: ail,
            Rudder: rud,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            TrimElevator: _agentTrim.TrimElevator,
            TrimAileron: _agentTrim.TrimAileron,
            TrimRudder: _agentTrim.TrimRudder,
            Mixture: 0.9,
            Fire: fire);

        double maxOverG = 0.0;
        double limitG = _agentDef.LimitLoadPositiveG > 0.0 ? _agentDef.LimitLoadPositiveG : 7.5;
        double negLimitG = _agentDef.LimitLoadNegativeG < 0.0 ? _agentDef.LimitLoadNegativeG : -3.5;

        for (int t = 0; t < TrainingConfig.TicksPerDecision; t++)
        {
            Vec3 toOpp = _oppSim.State.Position - _agentSim.State.Position;
            _agentPerception.Update(
                _agentSim.State,
                _agentSim.Telemetry.LoadFactorG,
                toOpp,
                _oppSim.State.VelocityEnu,
                TrainingConfig.PhysicsDt,
                sunDirection: null,
                lineOfSight: _cloudLos);

            double agentHealthBefore = _agentSim.Health;
            _agentSim.Damage.SetComponents(
                _agentTarget.EngineDamage,
                _agentTarget.ControlDamage,
                _agentTarget.FuelDamage);
            _agentSim.Damage.SetEngineComponents(_agentTarget.EngineDamageByEngine);
            _agentSim.Step(agentControls, TrainingConfig.PhysicsDt);
            SyncHealth(_agentSim, _agentTarget, agentHealthBefore);
            _agentTarget.Position = _agentSim.State.Position;
            _agentTarget.Velocity = _agentSim.State.VelocityEnu;
            _agentTarget.Orientation = _agentSim.State.Orientation;

            Controls oppControls = _oppSim.Destroyed
                ? new Controls(GearDown: 0.0, Mixture: 0.9)
                : _oppPilot.Compute(
                    _oppSim.State,
                    _agentSim.State,
                    TrainingConfig.PhysicsDt,
                    null,
                    _oppSim.Telemetry.LoadFactorG,
                    sunDirection: null,
                    lineOfSight: _cloudLos);

            double oppHealthBefore = _oppSim.Health;
            _oppSim.Damage.SetComponents(
                _oppTarget.EngineDamage,
                _oppTarget.ControlDamage,
                _oppTarget.FuelDamage);
            _oppSim.Damage.SetEngineComponents(_oppTarget.EngineDamageByEngine);
            _oppSim.Step(oppControls, TrainingConfig.PhysicsDt);
            SyncHealth(_oppSim, _oppTarget, oppHealthBefore);
            _oppTarget.Position = _oppSim.State.Position;
            _oppTarget.Velocity = _oppSim.State.VelocityEnu;
            _oppTarget.Orientation = _oppSim.State.Orientation;

            double g = _agentSim.Telemetry.LoadFactorG;
            if (g > limitG)
            {
                maxOverG = DeterministicMath.Max(maxOverG, g - limitG);
            }
            else if (g < negLimitG)
            {
                maxOverG = DeterministicMath.Max(maxOverG, negLimitG - g);
            }
        }

        _decisionStep++;

        bool agentDead = IsTerminalFailure(_agentSim);
        bool oppDead = IsTerminalFailure(_oppSim);
        bool term = agentDead || oppDead;
        bool trunc = !term && _decisionStep >= _config.MaxDecisionSteps;

        reward = (float)ComputeReward(agentDead, oppDead, maxOverG);
        terminated = term ? (byte)1 : (byte)0;
        truncated = trunc ? (byte)1 : (byte)0;

        MixStepHash();
        completedEpisodeHash = _episodeHash;

        if (term || trunc)
        {
            _episodeSeed = EpisodeHashing.SplitMix64(_episodeSeed);
            ResetInternal();
        }

        WriteObservation(obsOut);
    }

    private void ResetInternal()
    {
        var rng = new DeterministicRandom(_episodeSeed);
        double baseAlt = 2500.0 + rng.NextDouble() * 1500.0;
        double baseSpeed = 125.0 + rng.NextDouble() * 25.0;

        AircraftState agentState;
        AircraftState oppState;
        double oppHeading;
        switch (_scenario)
        {
            case TrainingScenario.Pursuit:
            {
                double dist = 450.0 + rng.NextDouble() * 350.0;
                double lateral = (rng.NextDouble() - 0.5) * 180.0;
                double altDelta = (rng.NextDouble() - 0.5) * 120.0;
                oppHeading = (rng.NextDouble() - 0.5) * 0.35;
                agentState = AircraftState.CreateAirborne(_agentDef, baseAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_oppDef, baseAlt + altDelta, baseSpeed * 0.94,
                    oppHeading, lateral, dist);
                break;
            }
            case TrainingScenario.DefensiveBreak:
            {
                double dist = 350.0 + rng.NextDouble() * 250.0;
                double lateral = (rng.NextDouble() - 0.5) * 120.0;
                oppHeading = (rng.NextDouble() - 0.5) * 0.25;
                agentState = AircraftState.CreateAirborne(_agentDef, baseAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_oppDef, baseAlt + 120.0, baseSpeed + 15.0,
                    oppHeading, lateral, -dist);
                break;
            }
            case TrainingScenario.EnergyRecovery:
            {
                double lowSpeed = 72.0 + rng.NextDouble() * 18.0;
                oppHeading = DeterministicMath.Pi;
                agentState = AircraftState.CreateAirborne(_agentDef, baseAlt, lowSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_oppDef, baseAlt + 400.0, 130.0,
                    oppHeading, (rng.NextDouble() - 0.5) * 400.0, 1800.0);
                break;
            }
            case TrainingScenario.DamagedFlight:
            {
                oppHeading = DeterministicMath.Pi * 0.75;
                agentState = AircraftState.CreateAirborne(_agentDef, baseAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_oppDef, baseAlt + 100.0, baseSpeed * 0.95,
                    oppHeading, 400.0, 1400.0);
                break;
            }
            default: // NeutralMerge
            {
                double offsetE = (rng.NextDouble() - 0.5) * 600.0;
                double distN = 1400.0 + rng.NextDouble() * 800.0;
                oppHeading = DeterministicMath.Pi;
                agentState = AircraftState.CreateAirborne(_agentDef, baseAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_oppDef, baseAlt + (rng.NextDouble() - 0.5) * 250.0,
                    baseSpeed, oppHeading, offsetE, distN);
                break;
            }
        }

        ulong simSeed = EpisodeHashing.SplitMix64(_episodeSeed ^ 0xA1B2C3D4UL);
        _agentSim = new AircraftSimulator(
            _agentDef, agentState, FlatGround.Instance, simSeed, ammoCatalogue: _ammo);
        _oppSim = new AircraftSimulator(
            _oppDef, oppState, FlatGround.Instance, simSeed ^ 0x55AA55AAUL, ammoCatalogue: _ammo);

        _agentTrim = AirborneSpawnTrimmer.SolveAndSettle(
            _agentSim, 0.0, agentState.VelocityEnu.Length, 0.0, 0.0, 0.0);
        _ = AirborneSpawnTrimmer.SolveAndSettle(
            _oppSim, oppHeading, oppState.VelocityEnu.Length, 0.0, 0.0, 0.0);

        if (_scenario == TrainingScenario.EnergyRecovery)
        {
            Quat bankTilt = Quat.FromAxisAngle(Vec3.UnitX, (rng.NextDouble() - 0.5) * 1.4)
                * Quat.FromAxisAngle(Vec3.UnitY, 0.25);
            _agentSim.ReframePose(_agentSim.State.Position, _agentSim.State.VelocityEnu, bankTilt);
        }

        _agentTarget = CreateTarget(_agentSim);
        _oppTarget = CreateTarget(_oppSim);
        _agentSim.AddTarget(_oppTarget);
        _oppSim.AddTarget(_agentTarget);

        if (_scenario == TrainingScenario.DamagedFlight)
        {
            InjectRandomAirframeDamage(ref rng);
        }

        PerceptionProfile agentProfile = PerceptionProfile.Average.ApplyCanopy(_agentDef.Perception);
        _agentPerception = new PilotPerception(agentProfile, seed: _episodeSeed ^ 0x1111_0036UL);
        _oppPilot = _config.OpponentPerceives
            ? new PursuitPilot(new PilotPerception(
                PerceptionProfile.Average.ApplyCanopy(_oppDef.Perception),
                seed: _episodeSeed ^ 0x2222_0036UL))
            : new PursuitPilot();

        _cloudLos.UpdateLayers(default, default, default, false);

        // Prime perception on tick 0 so observation is populated immediately if visible.
        Vec3 toOpp = _oppSim.State.Position - _agentSim.State.Position;
        _agentPerception.Update(
            _agentSim.State,
            _agentSim.Telemetry.LoadFactorG,
            toOpp,
            _oppSim.State.VelocityEnu,
            TrainingConfig.PhysicsDt,
            sunDirection: null,
            lineOfSight: _cloudLos);

        _initialAgentAmmo = _agentSim.Weapons.TotalAmmo;
        _lastThrottle = _agentTrim.Throttle;
        _prevRangeM = toOpp.Length;
        _prevAgentHealth = _agentSim.Health;
        _prevOppHealth = _oppSim.Health;
        _decisionStep = 0;
        _episodeHash = EpisodeHashing.MixUInt64(EpisodeHashing.FnvOffsetBasis, _episodeSeed);
        MixStepHash();
        _hasValidReset = true;
    }

    private void InjectRandomAirframeDamage(ref DeterministicRandom rng)
    {
        int mode = (int)(rng.NextUInt64() % 3UL);
        if (mode == 0)
        {
            AirframePartId wing = (rng.NextUInt64() & 1UL) == 0UL ? AirframePartId.WingOuterL : AirframePartId.WingOuterR;
            _agentSim.AirframeDamage.DamagePart(wing, 0.45 + rng.NextDouble() * 0.45);
        }
        else if (mode == 1)
        {
            AirframePartId surf = (rng.NextUInt64() & 1UL) == 0UL ? AirframePartId.AileronL : AirframePartId.AileronR;
            _agentSim.AirframeDamage.JamPart(surf, (rng.NextDouble() - 0.5) * 0.4);
        }
        else
        {
            _agentSim.AirframeDamage.DamagePart(AirframePartId.Engine0, 0.35 + rng.NextDouble() * 0.35);
        }

        double frac = 0.55 + rng.NextDouble() * 0.30;
        _agentSim.Health = _agentDef.StructuralHealth * frac;
        _agentTarget.Health = _agentSim.Health;
    }

    private double ComputeReward(bool agentDead, bool oppDead, double maxOverG)
    {
        double r = 0.005; // survival step

        Vec3 toOpp = _oppSim.State.Position - _agentSim.State.Position;
        double range = toOpp.Length;
        Vec3 fwd = _agentSim.State.Orientation.Rotate(Vec3.UnitX);
        double align = range > 1e-6 ? fwd.Dot(toOpp / range) : 0.0;

        r += 0.02 * DeterministicMath.Max(0.0, align);
        r += DeterministicMath.Clamp((_prevRangeM - range) * 0.001, -0.05, 0.05);
        _prevRangeM = range;

        double oppDmg = DeterministicMath.Max(0.0, _prevOppHealth - _oppSim.Health);
        double agentDmg = DeterministicMath.Max(0.0, _prevAgentHealth - _agentSim.Health);
        _prevOppHealth = _oppSim.Health;
        _prevAgentHealth = _agentSim.Health;

        r += oppDmg * 0.02;
        r -= agentDmg * 0.02;

        if (maxOverG > 0.0)
        {
            r -= 0.05 * maxOverG;
        }

        if (_agentSim.State.Position.Z < 300.0)
        {
            r -= 0.05;
        }

        if (oppDead)
        {
            r += 10.0;
        }

        if (agentDead)
        {
            r -= 10.0;
        }

        return r;
    }

    private void WriteObservation(Span<float> obs)
    {
        AircraftState s = _agentSim.State;
        FlightTelemetry tm = _agentSim.Telemetry;
        Vec3 fwd = s.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = s.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -s.Orientation.Rotate(Vec3.UnitZ);

        obs[0] = (float)ClampFinite(tm.SpeedMs / 250.0, 0.0, 2.5);
        obs[1] = (float)ClampFinite(s.Position.Z / 10_000.0, 0.0, 2.0);
        obs[2] = (float)ClampFinite(s.VelocityEnu.Z / 50.0, -3.0, 3.0);
        obs[3] = (float)ClampFinite(tm.AlphaRad / 0.35, -3.0, 3.0);
        obs[4] = (float)ClampFinite(tm.BetaRad / 0.35, -3.0, 3.0);
        obs[5] = (float)ClampFinite((tm.LoadFactorG - 1.0) / 8.0, -2.0, 3.0);
        obs[6] = (float)ClampFinite(s.AngularVelocityBody.X / 4.0, -3.0, 3.0);
        obs[7] = (float)ClampFinite(s.AngularVelocityBody.Y / 2.0, -3.0, 3.0);
        obs[8] = (float)ClampFinite(s.AngularVelocityBody.Z / 2.0, -3.0, 3.0);
        obs[9] = (float)ClampFinite(fwd.Z, -1.0, 1.0);
        obs[10] = (float)ClampFinite(right.Z, -1.0, 1.0);
        obs[11] = (float)ClampFinite(-up.Z, -1.0, 1.0);
        obs[12] = (float)ClampFinite(_lastThrottle, 0.0, 1.0);
        obs[13] = (float)ClampFinite(_agentSim.Health / DeterministicMath.Max(1.0, _agentDef.StructuralHealth), 0.0, 1.0);
        obs[14] = _initialAgentAmmo > 0.0
            ? (float)ClampFinite(_agentSim.Weapons.TotalAmmo / _initialAgentAmmo, 0.0, 1.0)
            : 0.0f;
        obs[15] = (float)ClampFinite(_agentSim.AirframeDamage.EngineIntegrityAt(0), 0.0, 1.0);

        double leftWing = 0.5 * (_agentSim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL)
            + _agentSim.AirframeDamage.GetIntegrity(AirframePartId.WingOuterL));
        double rightWing = 0.5 * (_agentSim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerR)
            + _agentSim.AirframeDamage.GetIntegrity(AirframePartId.WingOuterR));
        obs[16] = (float)ClampFinite(0.5 * (leftWing - rightWing), -1.0, 1.0);
        obs[17] = (float)ClampFinite(tm.BuffetIntensity, 0.0, 2.0);

        PilotVision vis = _agentPerception.Vision;
        obs[18] = (float)ClampFinite(vis.Acuity, 0.0, 1.0);
        obs[19] = (float)ClampFinite(vis.FieldOfViewScale, 0.0, 1.0);
        obs[20] = (float)ClampFinite(vis.Blackout, 0.0, 1.0);
        obs[21] = (float)ClampFinite(vis.Redout, 0.0, 1.0);

        PerceivedContact contact = _agentPerception.Contact;
        if (!contact.Known)
        {
            obs.Slice(22, 10).Clear();
            return;
        }

        double range = contact.RelativePosition.Length;
        Vec3 relDirBody = range > 1e-6
            ? s.Orientation.InverseRotate(contact.RelativePosition / range)
            : Vec3.UnitX;
        Vec3 relVelBody = s.Orientation.InverseRotate(contact.RelativeVelocity);
        double memDenom = DeterministicMath.Max(1.0, _agentPerception.Profile.MemorySeconds);

        obs[22] = 1.0f;
        obs[23] = contact.Visible ? 1.0f : 0.0f;
        obs[24] = (float)ClampFinite(relDirBody.X, -1.0, 1.0);
        obs[25] = (float)ClampFinite(relDirBody.Y, -1.0, 1.0);
        obs[26] = (float)ClampFinite(relDirBody.Z, -1.0, 1.0);
        obs[27] = (float)ClampFinite(range / 4000.0, 0.0, 1.0);
        obs[28] = (float)ClampFinite(relVelBody.X / 200.0, -1.0, 1.0);
        obs[29] = (float)ClampFinite(relVelBody.Y / 200.0, -1.0, 1.0);
        obs[30] = (float)ClampFinite(relVelBody.Z / 200.0, -1.0, 1.0);
        obs[31] = (float)ClampFinite(contact.SecondsSinceSeen / memDenom, 0.0, 1.0);
    }

    private void MixStepHash()
    {
        ulong h = _episodeHash;
        h = EpisodeHashing.MixUInt64(h, _agentSim.State.StateHash());
        h = EpisodeHashing.MixUInt64(h, _oppSim.State.StateHash());
        h = EpisodeHashing.MixDouble(h, _agentSim.Health);
        h = EpisodeHashing.MixDouble(h, _oppSim.Health);
        h = EpisodeHashing.MixUInt64(h, (ulong)_agentSim.Weapons.TotalAmmo);
        _episodeHash = h;
    }

    private static bool IsTerminalFailure(AircraftSimulator sim) =>
        sim.Crashed || sim.Destroyed || sim.AirframeDamage.IsDestroyed || !sim.State.IsFinite
        || sim.State.Position.Z < MinFloorAltitudeM;

    private static DamageTarget CreateTarget(AircraftSimulator sim) => new()
    {
        Position = sim.State.Position,
        Velocity = sim.State.VelocityEnu,
        Orientation = sim.State.Orientation,
        Radius = 6.0,
        MaxHealth = sim.Definition.StructuralHealth,
        Health = sim.Definition.StructuralHealth,
        Static = false,
        AirframeDamage = sim.AirframeDamage,
        HitboxLayout = sim.HitboxLayout,
    };

    private static void SyncHealth(AircraftSimulator sim, DamageTarget target, double healthBeforeStep)
    {
        double simDamage = DeterministicMath.Max(0.0, healthBeforeStep - sim.Health);
        target.Health = DeterministicMath.Clamp(
            target.Health - simDamage - sim.Damage.StructuralBurnPerSecond * TrainingConfig.PhysicsDt,
            0.0,
            target.MaxHealth);
        sim.Health = target.Health;
    }

    private static double SanitizeAction(float a) =>
        float.IsFinite(a) ? DeterministicMath.Clamp(a, -1.0, 1.0) : 0.0;

    private static double ClampFinite(double x, double min, double max) =>
        double.IsFinite(x) ? DeterministicMath.Clamp(x, min, max) : 0.0;
}
