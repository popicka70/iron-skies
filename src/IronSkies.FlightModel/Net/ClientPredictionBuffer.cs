using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Online;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// One predicted client input frame stored in <see cref="ClientPredictionBuffer"/> for
/// sequence-acknowledged authoritative reconciliation (ADR-0066 Pillar 2).
/// </summary>
public readonly struct PredictedFrameEntry
{
    public uint Sequence { get; init; }
    public Controls Controls { get; init; }
    public long SimTick { get; init; }
    public int SubSteps { get; init; }
    public Vec3 Position { get; init; }
    public Vec3 Velocity { get; init; }
    public Quat Orientation { get; init; }
    public Vec3 AngularVelocity { get; init; }
    public double SentTimeSeconds { get; init; }
}

/// <summary>
/// Engine-free, zero-allocation 128-entry ring buffer (~4.27 s at 30 Hz input cadence) of
/// unacknowledged client inputs and their predicted poses (ADR-0066 Pillar 2).
/// </summary>
public sealed class ClientPredictionBuffer
{
    public const int Capacity = 128;
    private const int CapacityMask = Capacity - 1;

    private readonly PredictedFrameEntry[] _entries = new PredictedFrameEntry[Capacity];
    private readonly bool[] _occupied = new bool[Capacity];
    private uint _lastRecordedSequence;
    private uint _lastAcknowledgedSequence;
    private int _count;

    public int Count => _count;
    public uint LastRecordedSequence => _lastRecordedSequence;
    public uint LastAcknowledgedSequence => _lastAcknowledgedSequence;

    public void Clear()
    {
        Array.Clear(_occupied);
        Array.Clear(_entries);
        _lastRecordedSequence = 0;
        _lastAcknowledgedSequence = 0;
        _count = 0;
    }

    public void Record(in PredictedFrameEntry entry)
    {
        if (entry.Sequence == 0)
        {
            return;
        }

        int slot = (int)(entry.Sequence & CapacityMask);
        if (!_occupied[slot])
        {
            _count++;
        }

        _entries[slot] = entry;
        _occupied[slot] = true;
        if (entry.Sequence > _lastRecordedSequence)
        {
            _lastRecordedSequence = entry.Sequence;
        }
    }

    public bool TryGet(uint sequence, out PredictedFrameEntry entry)
    {
        if (sequence == 0)
        {
            entry = default;
            return false;
        }

        int slot = (int)(sequence & CapacityMask);
        if (_occupied[slot] && _entries[slot].Sequence == sequence)
        {
            entry = _entries[slot];
            return true;
        }

        entry = default;
        return false;
    }

    public bool TryUpdatePose(
        uint sequence, Vec3 position, Vec3 velocity, Quat orientation, Vec3 angularVelocity)
    {
        if (sequence == 0)
        {
            return false;
        }

        int slot = (int)(sequence & CapacityMask);
        if (!_occupied[slot] || _entries[slot].Sequence != sequence)
        {
            return false;
        }

        PredictedFrameEntry cur = _entries[slot];
        _entries[slot] = new PredictedFrameEntry
        {
            Sequence = cur.Sequence,
            Controls = cur.Controls,
            SimTick = cur.SimTick,
            SubSteps = cur.SubSteps,
            Position = position,
            Velocity = velocity,
            Orientation = orientation,
            AngularVelocity = angularVelocity,
            SentTimeSeconds = cur.SentTimeSeconds,
        };
        return true;
    }

    public void AcknowledgeUpTo(uint ackSequence)
    {
        if (ackSequence == 0)
        {
            return;
        }

        if (ackSequence > _lastAcknowledgedSequence)
        {
            _lastAcknowledgedSequence = ackSequence;
        }

        for (int i = 0; i < Capacity; i++)
        {
            if (_occupied[i] && _entries[i].Sequence <= ackSequence)
            {
                _occupied[i] = false;
                _entries[i] = default;
                _count--;
            }
        }
    }

    /// <summary>
    /// Copies all buffered entries with <c>Sequence &gt; afterSequence</c> into
    /// <paramref name="destination"/> in ascending sequence order (zero heap allocations).
    /// </summary>
    public int CopyUnacknowledged(uint afterSequence, Span<PredictedFrameEntry> destination)
    {
        if (_lastRecordedSequence <= afterSequence || destination.IsEmpty)
        {
            return 0;
        }

        uint start = afterSequence + 1;
        uint minWindow = _lastRecordedSequence >= Capacity
            ? _lastRecordedSequence - Capacity + 1
            : 1u;
        if (start < minWindow)
        {
            start = minWindow;
        }

        int written = 0;
        for (uint seq = start; seq <= _lastRecordedSequence && written < destination.Length; seq++)
        {
            int slot = (int)(seq & CapacityMask);
            if (_occupied[slot] && _entries[slot].Sequence == seq)
            {
                destination[written++] = _entries[slot];
            }
        }

        return written;
    }
}

/// <summary>Action chosen by <see cref="LocalReconciliationPolicy"/> when a server snapshot lands.</summary>
public enum ReconciliationAction : byte
{
    None = 0,
    DeadbandIgnore = 1,
    ReplayAndSmooth = 2,
    LegacySmooth = 3,
    HardSnap = 4,
}

/// <summary>
/// Handling for snapshots that arrive with <c>AckInputSequence == 0</c> from a modern ADR-0066
/// server before the client's first input packet has been processed.
/// </summary>
public enum PreInputReconciliationAction : byte
{
    Normal = 0,
    AdoptAuthoritativePose = 1,
    WaitForFirstAck = 2,
}

/// <summary>
/// Pure, deterministic reconciliation decision thresholds and pose-error math (ADR-0066 Pillar 2).
/// </summary>
public static class LocalReconciliationPolicy
{
    public const double DeadbandPositionMeters = 0.25;
    public const double DeadbandAngleRad = 0.5 * DeterministicMath.DegToRad;
    public const double HardSnapPositionMeters = 30.0;
    public const int MaxReplaySubStepsPerSnapshot = 64;
    public const double SmoothingTauSeconds = 0.12;
    public const double LegacyOneWayLatencyFallbackSeconds = 0.035;
    public const double MaxOneWayLatencySeconds = 0.25;

    /// <summary>
    /// Resolves the initial internal fuel and airframe mass (excluding attached external stores,
    /// which <see cref="AircraftSimulator"/> adds on construction) so Online Operations clients
    /// match the server's exact <c>FuelFraction</c>, total weight, and tank CoG arm on spawn.
    /// </summary>
    public static void ResolveInitialFuelAndMass(
        AircraftDefinition definition,
        bool isOnlineOpsSession,
        double requestedFuelFraction,
        out double fuelKg,
        out double massKg)
    {
        ArgumentNullException.ThrowIfNull(definition);
        if (!isOnlineOpsSession)
        {
            fuelKg = definition.FuelMassKg;
            massKg = definition.MassKg;
            return;
        }

        double safeFraction = double.IsFinite(requestedFuelFraction) ? requestedFuelFraction : 1.0;
        double clamped = DeterministicMath.Clamp(
            safeFraction,
            OnlineMissionDirector.MinFuelFraction,
            OnlineMissionDirector.MaxFuelFraction);
        fuelKg = definition.FuelMassKg * clamped;
        massKg = definition.ZeroFuelMassKg + fuelKg;
    }

    /// <summary>
    /// Distinguishes genuine legacy servers (<c>hasHighPrecisionSelfPose == false</c>) from modern
    /// servers that simply have not yet received the client's first input packet (<c>ack == 0</c>)
    /// while the client finished loading spawn visuals.
    /// </summary>
    public static PreInputReconciliationAction ClassifyPreInputSnapshot(
        uint ackInputSequence,
        bool hasHighPrecisionSelfPose,
        uint lastProcessedAckSequence,
        int bufferedPredictionCount)
    {
        if (ackInputSequence != 0 || !hasHighPrecisionSelfPose || lastProcessedAckSequence != 0)
        {
            return PreInputReconciliationAction.Normal;
        }

        return bufferedPredictionCount == 0
            ? PreInputReconciliationAction.AdoptAuthoritativePose
            : PreInputReconciliationAction.WaitForFirstAck;
    }

    public static ReconciliationAction Evaluate(
        Vec3 predictedPosition,
        Quat predictedOrientation,
        Vec3 authoritativePosition,
        Quat authoritativeOrientation,
        bool hasAcknowledgedHistory,
        out double positionErrorMeters,
        out double angleErrorRad)
    {
        positionErrorMeters = (authoritativePosition - predictedPosition).Length;
        angleErrorRad = ComputeAngleRad(predictedOrientation, authoritativeOrientation);

        if (!double.IsFinite(positionErrorMeters) || !double.IsFinite(angleErrorRad)
            || positionErrorMeters > HardSnapPositionMeters)
        {
            return ReconciliationAction.HardSnap;
        }

        if (positionErrorMeters < DeadbandPositionMeters && angleErrorRad < DeadbandAngleRad)
        {
            return ReconciliationAction.DeadbandIgnore;
        }

        return hasAcknowledgedHistory
            ? ReconciliationAction.ReplayAndSmooth
            : ReconciliationAction.LegacySmooth;
    }

    public static Vec3 ForwardProjectLegacyPose(Vec3 serverPosition, Vec3 serverVelocity, double oneWayLatencySeconds)
    {
        double clampedLat = double.IsFinite(oneWayLatencySeconds)
            ? DeterministicMath.Clamp(oneWayLatencySeconds, 0.0, MaxOneWayLatencySeconds)
            : LegacyOneWayLatencyFallbackSeconds;
        return serverPosition + serverVelocity * clampedLat;
    }

    public static double ComputeAngleRad(Quat a, Quat b)
    {
        Quat an = a.Normalized();
        Quat bn = b.Normalized();
        double dot = System.Math.Abs(an.X * bn.X + an.Y * bn.Y + an.Z * bn.Z + an.W * bn.W);
        dot = DeterministicMath.Clamp(dot, 0.0, 1.0);
        return 2.0 * DeterministicMath.Acos(dot);
    }

    /// <summary>Strips one-shot weapon/store/extinguisher triggers before replaying physics controls on a rewind.</summary>
    public static Controls StripCombatSideEffects(in Controls controls) =>
        controls with { Fire = false, Release = false, Jettison = false, Extinguish = false, EngineExtinguishMask = 0 };
}

/// <summary>
/// Render-space visual error smoother decaying reconciliation deltas exponentially
/// (<c>tau = 0.12 s</c>) so cockpit and horizon rendering stays C0-continuous without
/// injecting 30 Hz snaps into physics state (ADR-0066 Pillar 2, 0 B/frame).
/// </summary>
public struct RenderPoseErrorSmoother
{
    private const double PositionEpsilonSq = 1e-8;
    private const double OrientationDotEpsilon = 1e-7;

    public Vec3 PositionOffset;
    public Quat OrientationOffset;

    public readonly bool HasActiveOffset =>
        PositionOffset.LengthSquared > PositionEpsilonSq
        || System.Math.Abs(1.0 - System.Math.Abs(OrientationOffset.W)) > OrientationDotEpsilon;

    public void Reset()
    {
        PositionOffset = Vec3.Zero;
        OrientationOffset = Quat.Identity;
    }

    /// <summary>
    /// Captures the delta between the pre-correction visually rendered pose and the new
    /// post-correction physics pose so the rendered aircraft does not jump on the correction frame.
    /// </summary>
    public void CaptureCorrection(
        Vec3 oldVisualPosition,
        Quat oldVisualOrientation,
        Vec3 newPhysicsPosition,
        Quat newPhysicsOrientation)
    {
        Vec3 deltaPos = oldVisualPosition - newPhysicsPosition;
        double lenSq = deltaPos.LengthSquared;
        double maxSq = LocalReconciliationPolicy.HardSnapPositionMeters * LocalReconciliationPolicy.HardSnapPositionMeters;
        if (!double.IsFinite(lenSq) || lenSq > maxSq)
        {
            Reset();
            return;
        }

        Quat oldNorm = oldVisualOrientation.Normalized();
        Quat newNorm = newPhysicsOrientation.Normalized();
        Quat invNew = new Quat(-newNorm.X, -newNorm.Y, -newNorm.Z, newNorm.W);
        Quat deltaOri = (oldNorm * invNew).Normalized();
        if (deltaOri.W < 0.0)
        {
            deltaOri = new Quat(-deltaOri.X, -deltaOri.Y, -deltaOri.Z, -deltaOri.W);
        }

        PositionOffset = deltaPos;
        OrientationOffset = deltaOri;
    }

    public void Decay(double dtSeconds, double tauSeconds = LocalReconciliationPolicy.SmoothingTauSeconds)
    {
        if (!double.IsFinite(dtSeconds) || dtSeconds <= 0.0)
        {
            return;
        }

        if (OrientationOffset.W == 0.0 && OrientationOffset.X == 0.0
            && OrientationOffset.Y == 0.0 && OrientationOffset.Z == 0.0)
        {
            OrientationOffset = Quat.Identity;
        }

        if (!HasActiveOffset)
        {
            Reset();
            return;
        }

        double safeTau = double.IsFinite(tauSeconds) && tauSeconds > 1e-4
            ? tauSeconds
            : LocalReconciliationPolicy.SmoothingTauSeconds;
        double factor = DeterministicMath.Exp(-dtSeconds / safeTau);
        PositionOffset *= factor;
        OrientationOffset = Quat.Nlerp(Quat.Identity, OrientationOffset, factor);
        if (!HasActiveOffset)
        {
            Reset();
        }
    }

    public readonly void Apply(
        Vec3 physicsPosition, Quat physicsOrientation, out Vec3 smoothedPosition, out Quat smoothedOrientation)
    {
        if (!HasActiveOffset)
        {
            smoothedPosition = physicsPosition;
            smoothedOrientation = physicsOrientation;
            return;
        }

        smoothedPosition = physicsPosition + PositionOffset;
        Quat oriOffset = OrientationOffset.W == 0.0 && OrientationOffset.X == 0.0
            && OrientationOffset.Y == 0.0 && OrientationOffset.Z == 0.0
            ? Quat.Identity
            : OrientationOffset;
        smoothedOrientation = (oriOffset * physicsOrientation).Normalized();
    }
}
