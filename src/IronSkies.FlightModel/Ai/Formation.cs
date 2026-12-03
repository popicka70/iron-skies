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
    private double _successionSecondsRemaining;
    private double _successionProgress;

    public Formation(
        FormationGeometry geometry,
        FormationRouteWaypoint[] route,
        double waypointPassRadiusMeters = 300.0,
        double turnLookAheadScale = 1.0)
    {
        ArgumentNullException.ThrowIfNull(geometry);
        _geometry = geometry;
        _leaderPilot = new FormationLeaderPilot(
            route,
            waypointPassRadiusMeters: waypointPassRadiusMeters,
            turnLookAheadScale: turnLookAheadScale);
        _slotPilots = new FormationSlotPilot[geometry.Slots.Length];
        _slotIndices = new int[geometry.Slots.Length];
        _active = new bool[geometry.Slots.Length];
        _adjustedSlots = new FormationSlot[geometry.Slots.Length];
        _avoidRight = new double[geometry.Slots.Length];
        _avoidBack = new double[geometry.Slots.Length];
        _avoidDown = new double[geometry.Slots.Length];
        _successionStartSlots = new FormationSlot[geometry.Slots.Length];
        for (int i = 0; i < geometry.Slots.Length; i++)
        {
            _slotPilots[i] = new FormationSlotPilot();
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
            _successionSecondsRemaining = 30.0;
            _successionProgress = 0.0;
            CaptureSuccessionStartSlots(states);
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
        _successionSecondsRemaining = DeterministicMath.Max(
            0.0,
            _successionSecondsRemaining - dt);
        _successionProgress = _successionSecondsRemaining > 0.0
            ? 1.0 - _successionSecondsRemaining / 30.0
            : 1.0;
        BuildCollisionAdjustedSlots(states);
        double leaderThrottle = controls[LeaderIndex].Throttle;
        double leaderBank = _leaderPilot.DesiredBankRad;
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

            controls[i] = _slotPilots[i].Compute(
                states[i],
                states[LeaderIndex],
                _adjustedSlots[i],
                leaderThrottle,
                leaderBank,
                dt);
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

            Vec3 offset = states[i].Position - states[LeaderIndex].Position;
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

                Vec3 away = states[i].Position - states[j].Position;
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

            _adjustedSlots[i] = new FormationSlot(
                baseSlot.RightMeters + _avoidRight[i],
                baseSlot.BackMeters + _avoidBack[i],
                baseSlot.DownMeters + _avoidDown[i]);
        }

    }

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
