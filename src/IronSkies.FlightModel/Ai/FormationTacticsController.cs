using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Zero-allocation deterministic tactical state machine for AI formations (ADR-0031 / Spec 0067).
/// Coordinates cross-over turns, flak evasion, synchronized lead-cue bombing, escort weaves,
/// element detach/rejoin leases, overhead break-to-land spacing, battle-damage stragglers,
/// and typed <see cref="RadioMessageId"/> event emission.
/// </summary>
public sealed class FormationTacticsController
{
    public const double StragglerThrustDragThreshold = 0.85;
    public const double MinBombCueLagSeconds = 0.30;
    public const double MaxBombCueLagSeconds = 0.90;
    public const double MinFlakJinkHeadingRad = 10.0 * DeterministicMath.DegToRad;
    public const double MaxFlakJinkHeadingRad = 30.0 * DeterministicMath.DegToRad;
    public const double MinFlakJinkAltMeters = 80.0;
    public const double MaxFlakJinkAltMeters = 250.0;
    public const double MinFlakHoldSeconds = 12.0;
    public const double MaxFlakHoldSeconds = 22.0;
    public const double FlakBarrageSpreadMultiplier = 1.35;
    public const double JoinUpCompleteErrorMeters = 60.0;
    public const int RadioQueueCapacity = 32;

    private readonly FormationGeometry _geometry;
    private readonly FormationHierarchy _hierarchy;
    private readonly FormationMemberTacticState[] _members;
    private readonly ElementDetachLease[] _leases;
    private readonly FormationRadioEvent[] _radioQueue = new FormationRadioEvent[RadioQueueCapacity];
    private int _radioHead;
    private int _radioCount;

    private FormationTactic _state;
    private FormationTactic _returnState;
    private double _stateElapsedSeconds;
    private double _simTimeSeconds;

    // Cross-over tactical turn
    private double _tacTurnDurationSeconds;
    private double _tacTurnProgress;
    private bool _tacTurnRight;
    private double _tacTurnAngleRad;
    private bool _tacTurnSwappedAtMidpoint;

    // Flak evasion (Spec 0164: deterministic seeded aperiodic WW2 evasion schedule, 12-22 s steps)
    private bool _flakThreatActive;
    private double _flakHeadingAmpRad = 22.0 * DeterministicMath.DegToRad;
    private double _flakAltAmpMeters = 180.0;
    private DeterministicRandom _flakRng;
    private double _flakStepRemainingSeconds;
    private double _flakTargetHeadingRad;
    private double _flakCurrentHeadingRad;
    private double _flakTargetAltOffsetMeters;
    private double _flakCurrentAltOffsetMeters;
    private int _flakLastHeadingSign;
    private int _flakLastAltSign;
    private int _flakStepIndex;

    // Escort weave
    private bool _escortWeaveActive;
    private double _escortWeaveAmpMeters = 220.0;
    private double _escortWeaveAltBiasMeters = 240.0;
    private double _escortWeavePeriodSeconds = 24.0;

    // Bomb run
    private bool _leadBombBayOpen;
    private bool _leadBombCueTriggered;

    // Break to land
    private double _breakIntervalSeconds = 4.0;
    private double _breakRunwayHeadingRad;

    public FormationTacticsController(
        FormationGeometry geometry,
        ulong seed,
        FormationTactic initialState = FormationTactic.Cruise)
    {
        ArgumentNullException.ThrowIfNull(geometry);
        _geometry = geometry;
        _hierarchy = geometry.Hierarchy ?? FormationHierarchy.CreateFlat(geometry.Slots.Length);
        int count = geometry.Slots.Length;
        _members = new FormationMemberTacticState[count];
        _leases = new ElementDetachLease[count];
        _state = initialState;
        _returnState = FormationTactic.Cruise;

        var rng = new DeterministicRandom(seed ^ 0xB03B_C0E1_4711_0067UL);
        _flakRng = new DeterministicRandom(seed ^ 0xF1A4_E7AD_1944_0164UL);
        for (int i = 0; i < count; i++)
        {
            double lag = i == 0
                ? 0.0
                : MinBombCueLagSeconds + rng.NextDouble() * (MaxBombCueLagSeconds - MinBombCueLagSeconds);
            _members[i] = new FormationMemberTacticState
            {
                SideSign = 1,
                BombReleaseLagSeconds = lag,
                BreakDelaySeconds = i * _breakIntervalSeconds,
            };
        }
    }

    public FormationTactic CurrentState => _state;
    public FormationHierarchy Hierarchy => _hierarchy;
    public double StateElapsedSeconds => _stateElapsedSeconds;
    public bool LeadBombBayOpen => _leadBombBayOpen;
    public bool LeadBombCueTriggered => _leadBombCueTriggered;
    public double TacTurnProgress => _tacTurnProgress;
    public bool FlakThreatActive => _flakThreatActive;
    public bool IsFlakBarrageSpreadActive => _state == FormationTactic.EvadingFlak;
    public double ActiveFlakHoldRemainingSeconds => _state == FormationTactic.EvadingFlak ? _flakStepRemainingSeconds : 0.0;
    public int FlakEvasionStepCount => _flakStepIndex;
    public int RadioEventCount => _radioCount;
    public double BreakRunwayHeadingRad => _breakRunwayHeadingRad;

    public ref readonly FormationMemberTacticState GetMemberState(int memberIndex) => ref _members[memberIndex];

    public bool IsMemberDetached(int memberIndex) => _members[memberIndex].Detached;

    public bool IsMemberStraggler(int memberIndex) => _members[memberIndex].IsStraggler;

    public bool IsMemberExternallyControlled(int memberIndex) => _members[memberIndex].Detached;

    public int ActiveDetachedCount
    {
        get
        {
            int count = 0;
            for (int i = 0; i < _members.Length; i++)
            {
                if (_members[i].Detached)
                {
                    count++;
                }
            }

            return count;
        }
    }

    public void BeginAssembling() => TransitionTo(FormationTactic.Assembling);

    public void BeginIngress() => TransitionTo(FormationTactic.Ingress);

    public void BeginEgress()
    {
        _escortWeaveActive = false;
        EmitRadio(0, RadioMessageId.FlightRtb);
        TransitionTo(FormationTactic.Egress);
    }

    public void BeginBreakToLand(double runwayHeadingRad, double intervalSeconds = 4.0)
    {
        if (intervalSeconds <= 0.0 || !double.IsFinite(intervalSeconds))
        {
            throw new ArgumentOutOfRangeException(nameof(intervalSeconds));
        }

        _escortWeaveActive = false;
        _breakRunwayHeadingRad = runwayHeadingRad;
        _breakIntervalSeconds = intervalSeconds;
        for (int i = 0; i < _members.Length; i++)
        {
            _members[i].BreakDelaySeconds = i * intervalSeconds;
        }

        EmitRadio(0, RadioMessageId.FlightRtb);
        TransitionTo(FormationTactic.BreakToLand);
    }

    public void SetFlakThreat(
        bool active,
        double headingAmpDeg = 22.0,
        double altitudeAmpMeters = 180.0)
    {
        _flakThreatActive = active;
        _flakHeadingAmpRad = DeterministicMath.Clamp(
            headingAmpDeg * DeterministicMath.DegToRad,
            MinFlakJinkHeadingRad,
            MaxFlakJinkHeadingRad);
        _flakAltAmpMeters = DeterministicMath.Clamp(
            altitudeAmpMeters,
            MinFlakJinkAltMeters,
            MaxFlakJinkAltMeters);

        // Inside final BombRun, hold disciplined steady course for bombsight accuracy.
        if (active && _state is FormationTactic.Cruise or FormationTactic.Ingress or FormationTactic.Egress)
        {
            _returnState = _state;
            TransitionTo(FormationTactic.EvadingFlak);
            ScheduleNextAperiodicFlakStep(initial: true);
            EmitRadio(0, _flakTargetHeadingRad >= 0.0 ? RadioMessageId.FlightBreakRight : RadioMessageId.FlightBreakLeft);
        }
        else if (!active && _state == FormationTactic.EvadingFlak)
        {
            _flakTargetHeadingRad = 0.0;
            _flakTargetAltOffsetMeters = 0.0;
            _flakCurrentHeadingRad = 0.0;
            _flakCurrentAltOffsetMeters = 0.0;
            TransitionTo(_returnState);
        }
    }

    public void BeginEscortWeave(
        double lateralAmplitudeMeters = 220.0,
        double altitudeBiasMeters = 240.0,
        double periodSeconds = 24.0)
    {
        _escortWeaveActive = true;
        _escortWeaveAmpMeters = DeterministicMath.Clamp(lateralAmplitudeMeters, 120.0, 350.0);
        _escortWeaveAltBiasMeters = DeterministicMath.Clamp(altitudeBiasMeters, 150.0, 350.0);
        _escortWeavePeriodSeconds = DeterministicMath.Max(periodSeconds, 8.0);
        TransitionTo(FormationTactic.EscortWeave);
    }

    public void TriggerTacTurn(double turnAngleRad, bool turnRight, double durationSeconds = 8.0)
    {
        if (durationSeconds <= 0.0 || !double.IsFinite(durationSeconds))
        {
            throw new ArgumentOutOfRangeException(nameof(durationSeconds));
        }

        if (_state != FormationTactic.TacTurn)
        {
            _returnState = _state;
        }

        _tacTurnAngleRad = DeterministicMath.Abs(turnAngleRad);
        _tacTurnRight = turnRight;
        _tacTurnDurationSeconds = durationSeconds;
        _tacTurnProgress = 0.0;
        _tacTurnSwappedAtMidpoint = false;
        EmitRadio(0, turnRight ? RadioMessageId.FlightBreakRight : RadioMessageId.FlightBreakLeft);
        TransitionTo(FormationTactic.TacTurn);
    }

    public void TriggerBombRun(bool openBays = true)
    {
        _leadBombBayOpen = openBays;
        _leadBombCueTriggered = false;
        for (int i = 0; i < _members.Length; i++)
        {
            _members[i].BombBayOpen = openBays && !_members[i].IsStraggler && !_members[i].Detached;
            _members[i].BombCuePending = false;
            _members[i].BombReleaseReady = false;
            _members[i].BombReleased = false;
            _members[i].BombCueElapsedSeconds = 0.0;
        }

        TransitionTo(FormationTactic.BombRun);
    }

    public void TriggerLeadBombCue()
    {
        if (_state != FormationTactic.BombRun)
        {
            return;
        }

        _leadBombCueTriggered = true;
        _leadBombBayOpen = true;
        _members[0].BombBayOpen = true;
        _members[0].BombReleaseReady = true;
        EmitRadio(0, RadioMessageId.FlightBombsAway);

        for (int i = 1; i < _members.Length; i++)
        {
            if (_members[i].Detached || _members[i].IsStraggler)
            {
                continue;
            }

            _members[i].BombBayOpen = true;
            _members[i].BombCuePending = true;
            _members[i].BombCueElapsedSeconds = 0.0;
            _members[i].BombReleaseReady = false;
        }
    }

    public void MarkBombReleased(int memberIndex)
    {
        if ((uint)memberIndex >= (uint)_members.Length)
        {
            return;
        }

        _members[memberIndex].BombReleaseReady = false;
        _members[memberIndex].BombReleased = true;
        _members[memberIndex].BombCuePending = false;
    }

    public void CompleteBombRun()
    {
        _leadBombBayOpen = false;
        _leadBombCueTriggered = false;
        for (int i = 0; i < _members.Length; i++)
        {
            _members[i].BombBayOpen = false;
            _members[i].BombCuePending = false;
            _members[i].BombReleaseReady = false;
        }

        BeginEgress();
    }

    /// <summary>
    /// Detaches all active non-leader members of <paramref name="elementId"/> under a bounded
    /// time/range lease so they may switch to PursuitPilot or LearnedPilot.
    /// </summary>
    public int TryDetachElement(
        int elementId,
        double leaseDurationSeconds,
        double maxRangeMeters,
        double threatBearingRad,
        ReadOnlySpan<bool> active,
        int leaderIndex)
    {
        if (leaseDurationSeconds <= 0.0 || maxRangeMeters <= 0.0)
        {
            return 0;
        }

        int detachedNow = 0;
        int firstMember = -1;
        for (int i = 0; i < _members.Length; i++)
        {
            if (i == leaderIndex || (uint)i >= (uint)active.Length || !active[i])
            {
                continue;
            }

            if (_members[i].IsStraggler || _hierarchy.ElementIdOf(i) != elementId)
            {
                continue;
            }

            if (!_members[i].Detached)
            {
                _members[i].Detached = true;
                detachedNow++;
                if (firstMember < 0)
                {
                    firstMember = i;
                }
            }
        }

        if (detachedNow > 0)
        {
            if ((uint)elementId < (uint)_leases.Length)
            {
                _leases[elementId] = new ElementDetachLease
                {
                    ElementId = elementId,
                    Active = true,
                    StartTimeSeconds = _simTimeSeconds,
                    LeaseDurationSeconds = leaseDurationSeconds,
                    MaxRangeMeters = maxRangeMeters,
                    ThreatBearingRad = threatBearingRad,
                };
            }

            EmitRadio(firstMember, RadioMessageId.FlightEngaging);
            if (_state is FormationTactic.Cruise or FormationTactic.Ingress or FormationTactic.EscortWeave)
            {
                _returnState = _state;
                TransitionTo(FormationTactic.EngagedSplit);
            }
        }

        return detachedNow;
    }

    public void RecordLeaderSuccession(int newLeaderIndex) =>
        EmitRadio(newLeaderIndex, RadioMessageId.FlightFormUp);

    public bool TryDequeueRadioEvent(out FormationRadioEvent evt)
    {
        if (_radioCount == 0)
        {
            evt = default;
            return false;
        }

        int oldest = (_radioHead - _radioCount + RadioQueueCapacity) % RadioQueueCapacity;
        evt = _radioQueue[oldest];
        _radioCount--;
        return true;
    }

    /// <summary>
    /// Advances the tactical state machine one deterministic step with zero heap allocations.
    /// </summary>
    public void Tick(
        double dt,
        ReadOnlySpan<AircraftState> states,
        ReadOnlySpan<bool> active,
        int leaderIndex,
        ReadOnlySpan<double> thrustDragMarginRatio,
        double meanSlotErrorMeters = 0.0,
        bool threatCleared = false,
        bool bingoFuel = false)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            return;
        }

        _simTimeSeconds += dt;
        _stateElapsedSeconds += dt;

        UpdateStragglers(states, active, leaderIndex, thrustDragMarginRatio);

        switch (_state)
        {
            case FormationTactic.Assembling:
                if (meanSlotErrorMeters <= JoinUpCompleteErrorMeters || _stateElapsedSeconds >= 120.0)
                {
                    TransitionTo(FormationTactic.Ingress);
                }
                break;

            case FormationTactic.TacTurn:
                _tacTurnProgress = DeterministicMath.Clamp(
                    _stateElapsedSeconds / _tacTurnDurationSeconds, 0.0, 1.0);
                if (_geometry.IsCrossOverCapable
                    && !_tacTurnSwappedAtMidpoint
                    && _tacTurnProgress >= 0.5)
                {
                    _tacTurnSwappedAtMidpoint = true;
                    for (int i = 1; i < _members.Length; i++)
                    {
                        if (!_members[i].Detached && !_members[i].IsStraggler)
                        {
                            _members[i].SideSign = -_members[i].SideSign;
                        }
                    }
                }

                if (_tacTurnProgress >= 1.0)
                {
                    TransitionTo(_returnState);
                }
                break;

            case FormationTactic.BombRun:
                for (int i = 1; i < _members.Length; i++)
                {
                    if (!_members[i].BombCuePending || _members[i].BombReleased)
                    {
                        continue;
                    }

                    _members[i].BombCueElapsedSeconds += dt;
                    if (_members[i].BombCueElapsedSeconds >= _members[i].BombReleaseLagSeconds)
                    {
                        _members[i].BombCuePending = false;
                        _members[i].BombReleaseReady = true;
                        EmitRadio(i, RadioMessageId.FlightBombsAway);
                    }
                }
                break;

            case FormationTactic.EvadingFlak:
                StepAperiodicFlakEvasion(dt);
                break;

            case FormationTactic.EngagedSplit:
                UpdateDetachLeases(states, active, leaderIndex, threatCleared, bingoFuel);
                break;

            case FormationTactic.Reforming:
                if (meanSlotErrorMeters <= JoinUpCompleteErrorMeters || _stateElapsedSeconds >= 45.0)
                {
                    TransitionTo(_escortWeaveActive ? FormationTactic.EscortWeave : _returnState);
                }
                break;
        }
    }

    /// <summary>
    /// Computes the active aperiodic WW2 flak-evasion heading offset (radians, held for 12–22 s steps).
    /// Returns strictly <c>0.0</c> during <see cref="FormationTactic.BombRun"/> so bombsight tracking
    /// remains undisturbed (Spec 0164 / ADR-0069).
    /// </summary>
    public double ComputeFlakHeadingJinkRad()
    {
        if (_state != FormationTactic.EvadingFlak)
        {
            return 0.0;
        }

        return DeterministicMath.Clamp(_flakCurrentHeadingRad, -_flakHeadingAmpRad, _flakHeadingAmpRad);
    }

    /// <summary>
    /// Computes the active aperiodic WW2 flak-evasion altitude offset (metres, positive = climb).
    /// Returns strictly <c>0.0</c> during <see cref="FormationTactic.BombRun"/>.
    /// </summary>
    public double ComputeFlakAltitudeOffsetMeters()
    {
        if (_state != FormationTactic.EvadingFlak)
        {
            return 0.0;
        }

        return DeterministicMath.Clamp(_flakCurrentAltOffsetMeters, -_flakAltAmpMeters, _flakAltAmpMeters);
    }

    private void StepAperiodicFlakEvasion(double dt)
    {
        if (_flakStepRemainingSeconds <= 0.0)
        {
            ScheduleNextAperiodicFlakStep(initial: false);
        }
        else
        {
            _flakStepRemainingSeconds -= dt;
            if (_flakStepRemainingSeconds <= 0.0)
            {
                ScheduleNextAperiodicFlakStep(initial: false);
            }
        }

        // Smooth heavy-bomber bank-in (~10 deg/s) and climb/descent (~14 m/s) to the discrete step.
        double maxHdgDelta = (10.0 * DeterministicMath.DegToRad) * dt;
        double dH = _flakTargetHeadingRad - _flakCurrentHeadingRad;
        _flakCurrentHeadingRad += DeterministicMath.Clamp(dH, -maxHdgDelta, maxHdgDelta);

        double maxAltDelta = 14.0 * dt;
        double dA = _flakTargetAltOffsetMeters - _flakCurrentAltOffsetMeters;
        _flakCurrentAltOffsetMeters += DeterministicMath.Clamp(dA, -maxAltDelta, maxAltDelta);
    }

    private void ScheduleNextAperiodicFlakStep(bool initial)
    {
        _flakStepIndex++;
        _flakStepRemainingSeconds = MinFlakHoldSeconds + _flakRng.NextDouble() * (MaxFlakHoldSeconds - MinFlakHoldSeconds);

        // Pick a discrete magnitude in [0.68..1.00] * _flakHeadingAmpRad (~15-30 deg when amp >= 22 deg),
        // never reversing symmetrically back onto the prior course (asymmetric magnitude + biased non-periodic turns).
        double minMag = DeterministicMath.Max(MinFlakJinkHeadingRad * 0.75, _flakHeadingAmpRad * 0.68);
        double magRad = minMag + _flakRng.NextDouble() * DeterministicMath.Max(0.0, _flakHeadingAmpRad - minMag);

        int sign;
        if (initial || _flakLastHeadingSign == 0)
        {
            sign = (_flakRng.NextUInt64() & 1UL) == 0UL ? 1 : -1;
        }
        else
        {
            // 35% chance to step further / change magnitude in same hemisphere; 65% switch side with distinct amplitude
            // so the track breaks director velocity solutions without oscillating symmetrically onto a predictable line.
            sign = _flakRng.NextDouble() < 0.35 ? _flakLastHeadingSign : -_flakLastHeadingSign;
            if (sign != _flakLastHeadingSign && DeterministicMath.Abs(magRad - DeterministicMath.Abs(_flakTargetHeadingRad)) < 2.0 * DeterministicMath.DegToRad)
            {
                magRad = DeterministicMath.Clamp(magRad * (0.76 + _flakRng.NextDouble() * 0.24), minMag, _flakHeadingAmpRad);
            }
        }
        _flakLastHeadingSign = sign;
        _flakTargetHeadingRad = sign * magRad;

        double minAlt = DeterministicMath.Min(_flakAltAmpMeters, DeterministicMath.Max(MinFlakJinkAltMeters, _flakAltAmpMeters * 0.56));
        double altMag = minAlt + _flakRng.NextDouble() * DeterministicMath.Max(0.0, _flakAltAmpMeters - minAlt);
        int altSign = (initial || _flakLastAltSign == 0)
            ? ((_flakRng.NextUInt64() & 1UL) == 0UL ? 1 : -1)
            : (_flakRng.NextDouble() < 0.30 ? _flakLastAltSign : -_flakLastAltSign);
        _flakLastAltSign = altSign;
        _flakTargetAltOffsetMeters = altSign * altMag;
    }

    /// <summary>
    /// Modifies a member's base slot offset for the current tactical state (cross-over turn,
    /// flak jinks, escort weave, break-to-land spacing). Zero heap allocations.
    /// </summary>
    public FormationSlot ApplySlotModifier(
        int memberIndex,
        FormationSlot baseSlot,
        out bool externallyControlled,
        out bool isStraggler)
    {
        externallyControlled = _members[memberIndex].Detached;
        isStraggler = _members[memberIndex].IsStraggler;
        if (memberIndex == 0 || externallyControlled || isStraggler)
        {
            return baseSlot;
        }

        double right = baseSlot.RightMeters * _members[memberIndex].SideSign;
        double back = baseSlot.BackMeters;
        double down = baseSlot.DownMeters;

        if (_state == FormationTactic.TacTurn && _geometry.IsCrossOverCapable && _tacTurnAngleRad > 0.0)
        {
            // During the cross-over window, vertically stagger opposing sides slightly for clean crossing.
            double crossLift = _geometry.MinimumSeparationMeters
                * 0.8
                * DeterministicMath.Sin(_tacTurnProgress * DeterministicMath.Pi);
            down += (memberIndex & 1) == 0 ? -crossLift : crossLift;
            if (_tacTurnRight)
            {
                back += 5.0 * DeterministicMath.Sin(_tacTurnProgress * DeterministicMath.Pi);
            }
        }
        else if (_state == FormationTactic.EvadingFlak)
        {
            // Widen horizontal & vertical combat-box slot spacing by +35% under detected barrage fire
            // and apply the deterministic aperiodic altitude step (Spec 0164).
            right *= FlakBarrageSpreadMultiplier;
            down = down * FlakBarrageSpreadMultiplier - ComputeFlakAltitudeOffsetMeters();
        }
        else if (_state == FormationTactic.EscortWeave || _escortWeaveActive)
        {
            double omega = DeterministicMath.TwoPi / _escortWeavePeriodSeconds;
            double weaveSide = _escortWeaveAmpMeters * DeterministicMath.Sin(_simTimeSeconds * omega + memberIndex * 0.35);
            right += weaveSide;
            down -= _escortWeaveAltBiasMeters;
        }
        else if (_state == FormationTactic.BreakToLand)
        {
            double spacingAlong = _members[memberIndex].BreakDelaySeconds * 45.0;
            double turnOut = DeterministicMath.Clamp(
                (_stateElapsedSeconds - _members[memberIndex].BreakDelaySeconds) * 25.0,
                0.0,
                400.0);
            back += spacingAlong;
            right += turnOut;
        }

        return new FormationSlot(right, back, down);
    }

    private void UpdateStragglers(
        ReadOnlySpan<AircraftState> states,
        ReadOnlySpan<bool> active,
        int leaderIndex,
        ReadOnlySpan<double> thrustDragMarginRatio)
    {
        if (thrustDragMarginRatio.IsEmpty)
        {
            return;
        }

        for (int i = 0; i < _members.Length; i++)
        {
            if ((uint)i >= (uint)active.Length || !active[i] || (uint)i >= (uint)thrustDragMarginRatio.Length)
            {
                continue;
            }

            if (!_members[i].IsStraggler && thrustDragMarginRatio[i] < StragglerThrustDragThreshold)
            {
                _members[i].IsStraggler = true;
                _members[i].BombBayOpen = false;
                _members[i].BombCuePending = false;
                _members[i].BombReleaseReady = false;

                double egressHeading = 0.0;
                if ((uint)i < (uint)states.Length)
                {
                    Vec3 fwd = states[i].Orientation.Rotate(Vec3.UnitX);
                    egressHeading = DeterministicMath.Atan2(fwd.X, fwd.Y);
                }

                _members[i].EgressHeadingRad = egressHeading;
                EmitRadio(i, RadioMessageId.PilotMayday);
            }
        }

        _ = leaderIndex;
    }

    private void UpdateDetachLeases(
        ReadOnlySpan<AircraftState> states,
        ReadOnlySpan<bool> active,
        int leaderIndex,
        bool threatCleared,
        bool bingoFuel)
    {
        bool anyStillDetached = false;
        Vec3 leaderPos = (uint)leaderIndex < (uint)states.Length ? states[leaderIndex].Position : Vec3.Zero;

        for (int e = 0; e < _leases.Length; e++)
        {
            if (!_leases[e].Active)
            {
                continue;
            }

            double elapsed = _simTimeSeconds - _leases[e].StartTimeSeconds;
            bool expired = threatCleared || bingoFuel || elapsed >= _leases[e].LeaseDurationSeconds;

            if (!expired && (uint)leaderIndex < (uint)states.Length)
            {
                double maxRangeSq = _leases[e].MaxRangeMeters * _leases[e].MaxRangeMeters;
                for (int i = 0; i < _members.Length; i++)
                {
                    if (_members[i].Detached
                        && _hierarchy.ElementIdOf(i) == _leases[e].ElementId
                        && (uint)i < (uint)active.Length
                        && active[i]
                        && (uint)i < (uint)states.Length)
                    {
                        Vec3 delta = states[i].Position - leaderPos;
                        if (delta.LengthSquared > maxRangeSq)
                        {
                            expired = true;
                            break;
                        }
                    }
                }
            }

            if (expired)
            {
                _leases[e].Active = false;
                int rejoinMember = -1;
                for (int i = 0; i < _members.Length; i++)
                {
                    if (_members[i].Detached && _hierarchy.ElementIdOf(i) == _leases[e].ElementId)
                    {
                        _members[i].Detached = false;
                        if (rejoinMember < 0)
                        {
                            rejoinMember = i;
                        }
                    }
                }

                if (rejoinMember >= 0)
                {
                    EmitRadio(rejoinMember, RadioMessageId.FlightFormUp);
                }
            }
            else
            {
                anyStillDetached = true;
            }
        }

        if (!anyStillDetached)
        {
            TransitionTo(FormationTactic.Reforming);
        }
    }

    private void TransitionTo(FormationTactic next)
    {
        if (_state != next)
        {
            _state = next;
            _stateElapsedSeconds = 0.0;
        }
    }

    private void EmitRadio(int memberIndex, RadioMessageId messageId)
    {
        _radioQueue[_radioHead] = new FormationRadioEvent(_simTimeSeconds, memberIndex, messageId);
        _radioHead = (_radioHead + 1) % RadioQueueCapacity;
        if (_radioCount < RadioQueueCapacity)
        {
            _radioCount++;
        }
    }
}
