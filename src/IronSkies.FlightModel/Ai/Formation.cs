using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Owns a formation's slot assignment, route leader, succession and collision avoidance.
/// Scratch buffers and pilots are allocated at construction so <see cref="Compute"/> is
/// allocation-free.
/// </summary>
public sealed class Formation
{
    private const double TrackSampleSeconds = 0.25;
    private const int TrackCapacity = 1200;

    private readonly FormationGeometry _geometry;
    private readonly FormationLeaderPilot _leaderPilot;
    private readonly FormationSlotPilot[] _slotPilots;
    private readonly int[] _slotIndices;
    private readonly bool[] _active;
    private readonly FormationSlot[] _adjustedSlots;
    private readonly double[] _avoidRight;
    private readonly double[] _avoidBack;
    private readonly double[] _avoidDown;
    private readonly FormationSlot[] _successionStartSlots;
    private readonly bool _isStream;
    private readonly Vec3[] _trackPositions;
    private readonly Vec3[] _trackVelocities;
    private readonly double _stationRecoveryGain;
    private readonly double _recoveryClearanceMeters;
    private readonly IFlightNavigation? _navigation;
    private readonly Vec3[] _avoidancePositions;
    private readonly double[] _slotBanks;
    private FormationTacticsController? _tactics;
    private FormationHumanVariance? _variance;
    private int _trackHead;
    private double _trackSampleAccumulator;
    private double _trackLeaderGapMeters;
    private double _trackNewLeaderMeters;
    private bool _trackInitialized;
    private double _successionSecondsRemaining;
    private double _successionProgress;
    private double _stationRecoverySecondsRemaining;

    public Formation(
        FormationGeometry geometry,
        FormationRouteWaypoint[] route,
        double waypointPassRadiusMeters = 300.0,
        double turnLookAheadScale = 1.0,
        double leaderBankLimitRad = 20.0 * DeterministicMath.DegToRad,
        double slotAileronGain = 3.5,
        double stationRecoveryGain = 1.0,
        double recoveryClearanceMeters = 0.0,
        IFlightNavigation? navigation = null,
        bool controlFlightPathAngle = false)
    {
        ArgumentNullException.ThrowIfNull(geometry);
        _geometry = geometry;
        _navigation = navigation;
        _avoidancePositions = navigation is null ? Array.Empty<Vec3>() : new Vec3[geometry.Slots.Length];
        _slotBanks = new double[geometry.Slots.Length];
        _leaderPilot = new FormationLeaderPilot(
            route,
            bankLimitRad: leaderBankLimitRad,
            waypointPassRadiusMeters: waypointPassRadiusMeters,
            turnLookAheadScale: turnLookAheadScale,
            navigation: navigation,
            controlFlightPathAngle: controlFlightPathAngle);
        _slotPilots = new FormationSlotPilot[geometry.Slots.Length];
        _slotIndices = new int[geometry.Slots.Length];
        _active = new bool[geometry.Slots.Length];
        _adjustedSlots = new FormationSlot[geometry.Slots.Length];
        _avoidRight = new double[geometry.Slots.Length];
        _avoidBack = new double[geometry.Slots.Length];
        _avoidDown = new double[geometry.Slots.Length];
        _successionStartSlots = new FormationSlot[geometry.Slots.Length];
        _isStream = string.Equals(
            geometry.Id, "stream", StringComparison.OrdinalIgnoreCase);
        _trackPositions = _isStream ? new Vec3[TrackCapacity] : Array.Empty<Vec3>();
        _trackVelocities = _isStream ? new Vec3[TrackCapacity] : Array.Empty<Vec3>();
        if (!double.IsFinite(stationRecoveryGain)
            || stationRecoveryGain < 1.0
            || stationRecoveryGain > 2.0
            || !double.IsFinite(recoveryClearanceMeters)
            || recoveryClearanceMeters < 0.0
            || recoveryClearanceMeters > 100.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(stationRecoveryGain),
                "Recovery gain must be in [1, 2] and clearance in [0, 100] m.");
        }

        _stationRecoveryGain = stationRecoveryGain;
        _recoveryClearanceMeters = recoveryClearanceMeters;
        for (int i = 0; i < geometry.Slots.Length; i++)
        {
            _slotPilots[i] = new FormationSlotPilot(
                aileronGain: slotAileronGain, navigation: navigation);
            _slotIndices[i] = i;
            _active[i] = true;
        }
    }

    public int MemberCount => _geometry.Slots.Length;
    public double MinimumSeparationMeters => _geometry.MinimumSeparationMeters;
    public int LeaderIndex { get; private set; }
    public bool RouteComplete => _leaderPilot.RouteComplete;
    public int RouteWaypointIndex => _leaderPilot.WaypointIndex;
    public double LeaderDesiredBankRad => _leaderPilot.DesiredBankRad;
    public double SuccessionSecondsRemaining => _successionSecondsRemaining;
    public FormationTacticsController? Tactics => _tactics;
    public FormationHumanVariance? HumanVariance => _variance;

    /// <summary>
    /// Attaches optional ADR-0031 tactical state machine and human-like station variance.
    /// Leave unattached for bit-exact Spec 0013 legacy baseline behavior.
    /// </summary>
    public void AttachTactics(
        FormationTacticsController? tactics,
        FormationHumanVariance? variance = null)
    {
        _tactics = tactics;
        _variance = variance;
    }

    /// <summary>Returns the compacted slot index assigned to a member, or -1 if destroyed.</summary>
    public int SlotIndexFor(int memberIndex) =>
        _active[memberIndex] ? _slotIndices[memberIndex] : -1;

    /// <summary>Returns the collision-adjusted slot currently assigned to a member.</summary>
    public FormationSlot AdjustedSlotFor(int memberIndex) => _adjustedSlots[memberIndex];

    /// <summary>Returns the current 3-D station error for a live member.</summary>
    public double StationErrorFor(int memberIndex) =>
        memberIndex == LeaderIndex || !_active[memberIndex]
            ? 0.0
            : _slotPilots[memberIndex].StationErrorMeters;

    /// <summary>
    /// Fills pilot controls for every member. Destroyed members receive neutral controls.
    /// All state, destruction flags and output buffers are caller-owned.
    /// </summary>
    public void Compute(
        AircraftState[] states,
        bool[] destroyed,
        Controls[] controls,
        double dt)
    {
        if (states.Length != MemberCount
            || destroyed.Length != MemberCount
            || controls.Length != MemberCount)
        {
            throw new ArgumentException(
                "State, destruction and control arrays must match the formation member count.");
        }

        if (LeaderIndex < 0)
        {
            for (int i = 0; i < MemberCount; i++)
            {
                controls[i] = Controls.Neutral;
            }

            return;
        }

        for (int i = 0; i < MemberCount; i++)
        {
            _active[i] = !destroyed[i];
        }

        if (destroyed[LeaderIndex])
        {
            LeaderIndex = FirstActiveMember();
            if (_isStream && LeaderIndex >= 0)
            {
                _trackLeaderGapMeters = _geometry.Slots[
                    _slotIndices[LeaderIndex]].BackMeters;
                _trackNewLeaderMeters = 0.0;
            }

            _successionSecondsRemaining = 30.0;
            _stationRecoverySecondsRemaining = 60.0;
            _successionProgress = 0.0;
            CaptureSuccessionStartSlots(states);
            if (_tactics is not null && LeaderIndex >= 0)
            {
                _tactics.RecordLeaderSuccession(LeaderIndex);
            }
        }

        if (LeaderIndex < 0)
        {
            for (int i = 0; i < MemberCount; i++)
            {
                controls[i] = Controls.Neutral;
            }

            return;
        }

        AssignCompactedSlots();

        double leaderSpeedScale = _successionSecondsRemaining > 0.0
            ? 0.80
            : 1.0;
        controls[LeaderIndex] = _leaderPilot.Compute(
            states[LeaderIndex],
            dt,
            leaderSpeedScale);
        UpdateLeaderTrack(states[LeaderIndex], dt);
        _successionSecondsRemaining = DeterministicMath.Max(
            0.0,
            _successionSecondsRemaining - dt);
        _successionProgress = _successionSecondsRemaining > 0.0
            ? 1.0 - _successionSecondsRemaining / 30.0
            : 1.0;
        _stationRecoverySecondsRemaining = DeterministicMath.Max(
            0.0,
            _stationRecoverySecondsRemaining - dt);
        BuildCollisionAdjustedSlots(states);
        _variance?.Advance(dt);
        double leaderThrottle = controls[LeaderIndex].Throttle;
        double leaderBank = _leaderPilot.DesiredBankRad + (_tactics?.ComputeFlakHeadingJinkRad() ?? 0.0);
        _slotBanks[_slotIndices[LeaderIndex]] = leaderBank;
        double stationCorrectionScale = _stationRecoverySecondsRemaining > 0.0
            ? _stationRecoveryGain
            : 1.0;
        FormationHierarchy? hierarchy = _tactics is not null ? _geometry.Hierarchy : null;
        for (int i = 0; i < MemberCount; i++)
        {
            if (!_active[i])
            {
                controls[i] = Controls.Neutral;
                continue;
            }

            if (i == LeaderIndex)
            {
                continue;
            }

            if (_tactics is not null)
            {
                ref readonly FormationMemberTacticState memberTactic = ref _tactics.GetMemberState(i);
                if (memberTactic.Detached)
                {
                    // Detached element yields control exclusively to PursuitPilot / LearnedPilot.
                    continue;
                }

                if (memberTactic.IsStraggler)
                {
                    controls[i] = new Controls(
                        Elevator: 0.0,
                        Aileron: 0.0,
                        Rudder: 0.0,
                        Throttle: 0.65,
                        Flaps: 0.0,
                        GearDown: 0.0,
                        Radiator: 0.8,
                        Mixture: 0.9,
                        Fire: false);
                    continue;
                }
            }

            FormationSlot targetSlot = _adjustedSlots[i];
            if (_variance is not null)
            {
                FormationSlot breathing = _variance.SampleBreathingOffset(i, isLeader: false);
                FormationSlot wake = FormationHumanVariance.ComputeWakeStepBias(
                    i, _geometry.Slots, _active, _geometry.ReferenceWingSpanMeters);
                targetSlot = new FormationSlot(
                    targetSlot.RightMeters + breathing.RightMeters + wake.RightMeters,
                    targetSlot.BackMeters + breathing.BackMeters + wake.BackMeters,
                    targetSlot.DownMeters + breathing.DownMeters + wake.DownMeters);
            }

            if (_isStream)
            {
                StreamTarget(
                    targetSlot,
                    out Vec3 targetPosition,
                    out Vec3 targetVelocity);
                if (_successionSecondsRemaining > 0.0)
                {
                    Vec3 leaderForward = states[LeaderIndex]
                        .Orientation.Rotate(Vec3.UnitX);
                    Vec3 leaderRight = states[LeaderIndex]
                        .Orientation.Rotate(Vec3.UnitY);
                    Vec3 leaderDown = states[LeaderIndex]
                        .Orientation.Rotate(Vec3.UnitZ);
                    Vec3 leaderPosition = states[LeaderIndex].Position;
                    Vec3 framePosition = _navigation is null
                        ? leaderPosition + leaderRight * targetSlot.RightMeters
                            - leaderForward * targetSlot.BackMeters + leaderDown * targetSlot.DownMeters
                        : _navigation.Offset(leaderPosition, leaderRight * targetSlot.RightMeters
                            - leaderForward * targetSlot.BackMeters + leaderDown * targetSlot.DownMeters);
                    double blend = SmoothStep(_successionProgress);
                    Vec3 leaderVelocity = states[LeaderIndex].VelocityEnu;
                    if (_navigation is null)
                    {
                        targetPosition = framePosition * (1.0 - blend) + targetPosition * blend;
                        targetVelocity = leaderVelocity * (1.0 - blend) + targetVelocity * blend;
                    }
                    else
                    {
                        Vec3 blended = _navigation.Offset(framePosition, Difference(framePosition, targetPosition) * blend);
                        targetVelocity = _navigation.Transport(leaderPosition, blended, leaderVelocity) * (1.0 - blend)
                            + _navigation.Transport(targetPosition, blended, targetVelocity) * blend;
                        targetPosition = blended;
                    }
                }

                Controls computed = _slotPilots[i].ComputeTrack(
                    states[i],
                    targetPosition,
                    targetVelocity,
                    leaderThrottle,
                    dt,
                    stationCorrectionScale);
                controls[i] = _variance is not null ? _variance.ApplyReactionLag(i, computed) : computed;
            }
            else
            {
                double bankFeedForward = hierarchy is not null
                    ? hierarchy.ComputeDampedBankFeedForward(_slotIndices[i], _slotBanks)
                    : leaderBank;
                Controls computed = _slotPilots[i].Compute(
                    states[i],
                    states[LeaderIndex],
                    targetSlot,
                    leaderThrottle,
                    bankFeedForward,
                    dt,
                    stationCorrectionScale);
                _slotBanks[_slotIndices[i]] = _slotPilots[i].DesiredBankRad;
                controls[i] = _variance is not null ? _variance.ApplyReactionLag(i, computed) : computed;
            }
        }

    }

    private int FirstActiveMember()
    {
        for (int i = 0; i < MemberCount; i++)
        {
            if (_active[i])
            {
                return i;
            }
        }

        return -1;
    }

    private void AssignCompactedSlots()
    {
        int groupSize = _geometry.CloseUpGroupSize;
        for (int groupStart = 0; groupStart < MemberCount; groupStart += groupSize)
        {
            int slot = groupStart;
            int groupEnd = groupStart + groupSize < MemberCount
                ? groupStart + groupSize
                : MemberCount;
            for (int i = groupStart; i < groupEnd; i++)
            {
                if (_active[i])
                {
                    if (i == LeaderIndex)
                    {
                        if (_slotIndices[i] != 0)
                        {
                            _slotPilots[i].Reset();
                            _slotIndices[i] = 0;
                        }

                        continue;
                    }

                    int assignedSlot = CloseUpSlotFor(
                        i,
                        groupStart,
                        groupEnd);
                    if (_slotIndices[i] != assignedSlot)
                    {
                        _slotPilots[i].Reset();
                        _slotIndices[i] = assignedSlot;
                    }
                }
                else
                {
                    _slotIndices[i] = -1;
                }
            }
        }
    }

    private int CloseUpSlotFor(int member, int groupStart, int groupEnd)
    {
        FormationSlot memberSlot = _geometry.Slots[member];
        if (_isStream && groupStart == 0)
        {
            int streamRank = 1;
            for (int i = groupStart; i < member; i++)
            {
                if (_active[i] && i != LeaderIndex)
                {
                    streamRank++;
                }
            }

            return streamRank < groupEnd
                ? streamRank
                : groupEnd - 1;
        }

        int activeRank = 0;
        for (int i = groupStart; i < groupEnd; i++)
        {
            if (_active[i]
                && i != LeaderIndex
                && SameLane(_geometry.Slots[i], memberSlot)
                && ComesBefore(_geometry.Slots[i], memberSlot))
            {
                activeRank++;
            }
        }

        if (SameLane(_geometry.Slots[LeaderIndex], memberSlot)
            && groupStart == 0)
        {
            activeRank++;
        }

        int laneRank = 0;
        for (int slot = groupStart; slot < groupEnd; slot++)
        {
            if (SameLane(_geometry.Slots[slot], memberSlot)
                && laneRank++ == activeRank)
            {
                return slot;
            }
        }

        return member;
    }

    private void UpdateLeaderTrack(AircraftState leader, double dt)
    {
        if (!_isStream)
        {
            return;
        }

        if (!_trackInitialized)
        {
            Vec3 speed = leader.VelocityEnu;
            for (int i = 0; i < TrackCapacity; i++)
            {
                double age = (TrackCapacity - 1 - i) * TrackSampleSeconds;
                _trackPositions[i] = _navigation?.Offset(leader.Position, -speed * age)
                    ?? (leader.Position - speed * age);
                _trackVelocities[i] = _navigation?.Transport(leader.Position, _trackPositions[i], speed) ?? speed;
            }

            _trackHead = TrackCapacity - 1;
            _trackInitialized = true;
            _trackSampleAccumulator = 0.0;
            return;
        }

        _trackSampleAccumulator += dt;
        if (_trackLeaderGapMeters > 0.0)
        {
            _trackNewLeaderMeters += leader.VelocityEnu.Length * dt;
        }

        if (_trackSampleAccumulator < TrackSampleSeconds)
        {
            return;
        }

        _trackSampleAccumulator -= TrackSampleSeconds;
        _trackHead++;
        if (_trackHead >= TrackCapacity)
        {
            _trackHead = 0;
        }

        _trackPositions[_trackHead] = leader.Position;
        _trackVelocities[_trackHead] = leader.VelocityEnu;
    }

    private void StreamTarget(
        FormationSlot slot,
        out Vec3 position,
        out Vec3 velocity)
    {
        double remaining = DeterministicMath.Max(slot.BackMeters, 0.0);
        if (remaining > _trackNewLeaderMeters
            && _trackLeaderGapMeters > 0.0)
        {
            remaining += _trackLeaderGapMeters;
        }

        int newer = _trackHead;
        int older = TrackIndex(newer - 1);
        double fraction = 0.0;
        for (int sample = 0; sample < TrackCapacity - 1; sample++)
        {
            Vec3 segment = Difference(_trackPositions[older], _trackPositions[newer]);
            double length = segment.Length;
            if (length >= remaining && length > 1e-6)
            {
                fraction = remaining / length;
                break;
            }

            remaining -= length;
            newer = older;
            older = TrackIndex(older - 1);
        }

        Vec3 trackPosition;
        if (_navigation is null)
        {
            trackPosition = _trackPositions[newer] * (1.0 - fraction) + _trackPositions[older] * fraction;
            velocity = _trackVelocities[newer] * (1.0 - fraction) + _trackVelocities[older] * fraction;
        }
        else
        {
            Vec3 first = _trackPositions[newer], second = _trackPositions[older];
            trackPosition = _navigation.Offset(first, Difference(first, second) * fraction);
            velocity = _navigation.Transport(first, trackPosition, _trackVelocities[newer]) * (1.0 - fraction)
                + _navigation.Transport(second, trackPosition, _trackVelocities[older]) * fraction;
        }
        double horizontalSpeed = DeterministicMath.Sqrt(
            velocity.X * velocity.X + velocity.Y * velocity.Y);
        Vec3 forward = horizontalSpeed > 1e-6
            ? new Vec3(velocity.X / horizontalSpeed, velocity.Y / horizontalSpeed, 0.0)
            : Vec3.UnitY;
        Vec3 right = new Vec3(forward.Y, -forward.X, 0.0);
        position = _navigation?.Offset(trackPosition, right * slot.RightMeters + new Vec3(0, 0, slot.DownMeters))
            ?? (trackPosition + right * slot.RightMeters + new Vec3(0.0, 0.0, slot.DownMeters));
        if (_navigation is not null)
            velocity = _navigation.Transport(trackPosition, position, velocity);
    }

    private static int TrackIndex(int index)
    {
        int wrapped = index % TrackCapacity;
        return wrapped < 0 ? wrapped + TrackCapacity : wrapped;
    }

    private bool SameLane(FormationSlot first, FormationSlot second) =>
        DeterministicMath.Abs(first.RightMeters - second.RightMeters) <= 1e-6;

    private static bool ComesBefore(FormationSlot first, FormationSlot second) =>
        first.BackMeters < second.BackMeters - 1e-6
        || DeterministicMath.Abs(first.BackMeters - second.BackMeters) <= 1e-6
            && first.DownMeters < second.DownMeters - 1e-6;

    private void CaptureSuccessionStartSlots(AircraftState[] states)
    {
        if (LeaderIndex < 0)
        {
            return;
        }

        Vec3 leaderRight = states[LeaderIndex].Orientation.Rotate(Vec3.UnitY);
        Vec3 leaderForward = states[LeaderIndex].Orientation.Rotate(Vec3.UnitX);
        Vec3 leaderDown = states[LeaderIndex].Orientation.Rotate(Vec3.UnitZ);
        for (int i = 0; i < MemberCount; i++)
        {
            if (!_active[i])
            {
                continue;
            }

            Vec3 offset = Difference(states[LeaderIndex].Position, states[i].Position);
            _successionStartSlots[i] = new FormationSlot(
                offset.Dot(leaderRight),
                -offset.Dot(leaderForward),
                offset.Dot(leaderDown));
        }
    }

    private void BuildCollisionAdjustedSlots(AircraftState[] states)
    {
        Array.Clear(_avoidRight);
        Array.Clear(_avoidBack);
        Array.Clear(_avoidDown);

        Vec3 leaderRight = states[LeaderIndex].Orientation.Rotate(Vec3.UnitY);
        Vec3 leaderForward = states[LeaderIndex].Orientation.Rotate(Vec3.UnitX);
        Vec3 leaderDown = states[LeaderIndex].Orientation.Rotate(Vec3.UnitZ);

        if (_navigation is not null)
        {
            Vec3 leaderPosition = states[LeaderIndex].Position;
            for (int i = 0; i < MemberCount; i++)
                if (_active[i])
                    _avoidancePositions[i] = Difference(leaderPosition, states[i].Position);
        }
        for (int i = 0; i < MemberCount; i++)
        {
            if (!_active[i])
            {
                continue;
            }

            for (int j = i + 1; j < MemberCount; j++)
            {
                if (!_active[j])
                {
                    continue;
                }

                Vec3 away = _navigation is null
                    ? states[i].Position - states[j].Position
                    : _avoidancePositions[i] - _avoidancePositions[j];
                double distanceSquared = away.LengthSquared;
                double minimum = _geometry.MinimumSeparationMeters;
                double guardedMinimum = minimum * 2.0;
                if (distanceSquared >= guardedMinimum * guardedMinimum)
                {
                    continue;
                }

                double distance = DeterministicMath.Sqrt(distanceSquared);
                Vec3 direction = distance > 1e-6
                    ? away / distance
                    : leaderRight;
                double push = guardedMinimum - distance + 1.0;
                if (i == LeaderIndex)
                {
                    AddAvoidance(
                        j, -direction, push, leaderRight, leaderForward, leaderDown);
                    _avoidDown[j] -= push;
                }
                else if (j == LeaderIndex)
                {
                    AddAvoidance(i, direction, push, leaderRight, leaderForward, leaderDown);
                    _avoidDown[i] -= push;
                }
                else
                {
                    AddAvoidance(
                        i, direction, push * 0.5, leaderRight, leaderForward, leaderDown);
                    AddAvoidance(
                        j, -direction, push * 0.5, leaderRight, leaderForward, leaderDown);
                    _avoidDown[i] -= push * 0.75;
                    _avoidDown[j] += push * 0.75;
                }
            }
        }

        for (int i = 0; i < MemberCount; i++)
        {
            if (!_active[i])
            {
                _adjustedSlots[i] = default;
                continue;
            }

            FormationSlot baseSlot = _geometry.Slots[_slotIndices[i]];
            if (_tactics is not null && i != LeaderIndex)
            {
                baseSlot = _tactics.ApplySlotModifier(i, baseSlot, out _, out _);
            }

            if (_successionProgress < 1.0 && i != LeaderIndex)
            {
                FormationSlot startSlot = _successionStartSlots[i];
                double blend = SmoothStep(_successionProgress);
                double lift = _geometry.MinimumSeparationMeters
                    * DeterministicMath.Sin(_successionProgress * DeterministicMath.Pi);
                baseSlot = new FormationSlot(
                    DeterministicMath.Lerp(startSlot.RightMeters, baseSlot.RightMeters, blend),
                    DeterministicMath.Lerp(startSlot.BackMeters, baseSlot.BackMeters, blend),
                    DeterministicMath.Lerp(startSlot.DownMeters, baseSlot.DownMeters, blend)
                        - lift);
            }

            if (_stationRecoverySecondsRemaining > 0.0
                && _recoveryClearanceMeters > 0.0
                && i != LeaderIndex)
            {
                double clearanceFade = DeterministicMath.Min(
                    1.0,
                    _stationRecoverySecondsRemaining / 10.0);
                double direction = (i & 1) == 0 ? -1.0 : 1.0;
                baseSlot = new FormationSlot(
                    baseSlot.RightMeters,
                    baseSlot.BackMeters,
                    baseSlot.DownMeters
                        + direction
                            * _recoveryClearanceMeters
                            * clearanceFade);
            }

            _adjustedSlots[i] = new FormationSlot(
                baseSlot.RightMeters + _avoidRight[i],
                baseSlot.BackMeters + _avoidBack[i],
                baseSlot.DownMeters + _avoidDown[i]);
        }

    }

    private Vec3 Difference(Vec3 from, Vec3 to) => _navigation?.Displacement(from, to) ?? (to - from);

    private static double SmoothStep(double value)
    {
        double clamped = DeterministicMath.Clamp(value, 0.0, 1.0);
        return clamped * clamped * (3.0 - 2.0 * clamped);
    }

    private void AddAvoidance(
        int member,
        Vec3 direction,
        double distance,
        Vec3 leaderRight,
        Vec3 leaderForward,
        Vec3 leaderDown)
    {
        _avoidRight[member] += direction.Dot(leaderRight) * distance;
        _avoidBack[member] -= direction.Dot(leaderForward) * distance;
        _avoidDown[member] += direction.Dot(leaderDown) * distance;
    }

}
