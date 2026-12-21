using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Tactical doctrine role metadata loaded from <c>formations.json</c> v2 (ADR-0031 / Spec 0067).
/// </summary>
public enum FormationRole : byte
{
    Unspecified = 0,
    Fighter = 1,
    HeavyBomber = 2,
    MediumBomber = 3,
    DiveBomber = 4,
    Transport = 5,
    Escort = 6,
}

/// <summary>
/// Immutable static command tree over formation slots (max depth 4: Group -> Squadron ->
/// Flight/Staffel -> Element/Rotte -> Wingman). Precomputes ancestor hops so cascade-damped
/// feed-forward runs in O(1) with zero per-tick allocations.
/// </summary>
public sealed class FormationHierarchy
{
    public const int MaxDepth = 4;
    public const double FirstAncestorWeight = 0.70;
    public const double SecondAncestorWeight = 0.30;

    private readonly int[] _parentSlot;
    private readonly byte[] _depth;
    private readonly int[] _ancestor1;
    private readonly int[] _ancestor2;
    private readonly int[] _elementId;

    public FormationHierarchy(int[] parentSlot)
    {
        if (parentSlot is not { Length: > 0 })
        {
            throw new ArgumentException("parentSlot must be non-empty.", nameof(parentSlot));
        }

        if (parentSlot[0] != -1)
        {
            throw new InvalidDataException("parentSlot[0] must be -1 (root leader).");
        }

        int n = parentSlot.Length;
        _parentSlot = new int[n];
        _depth = new byte[n];
        _ancestor1 = new int[n];
        _ancestor2 = new int[n];
        _elementId = new int[n];

        _parentSlot[0] = -1;
        _depth[0] = 0;
        _ancestor1[0] = -1;
        _ancestor2[0] = -1;
        _elementId[0] = 0;

        int maxObserved = 0;
        for (int i = 1; i < n; i++)
        {
            int p = parentSlot[i];
            if (p < 0 || p >= i)
            {
                throw new InvalidDataException(
                    $"parentSlot[{i}]={p} must satisfy 0 <= parent < {i} to keep the tree acyclic.");
            }

            int depth = _depth[p] + 1;
            if (depth > MaxDepth)
            {
                throw new InvalidDataException(
                    $"parentSlot[{i}] exceeds maximum hierarchy depth {MaxDepth} (got {depth}).");
            }

            _parentSlot[i] = p;
            _depth[i] = (byte)depth;
            _ancestor1[i] = p;
            _ancestor2[i] = _parentSlot[p];
            // Element ID groups wingmen under their immediate flight/element leader.
            _elementId[i] = depth == 1 ? i : _elementId[p];

            if (depth > maxObserved)
            {
                maxObserved = depth;
            }
        }

        MaxObservedDepth = maxObserved;
    }

    public int SlotCount => _parentSlot.Length;
    public int MaxObservedDepth { get; }

    /// <summary>Creates a flat single-leader tree (backward-compatible v1 fallback).</summary>
    public static FormationHierarchy CreateFlat(int slotCount)
    {
        if (slotCount <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(slotCount));
        }

        var parents = new int[slotCount];
        parents[0] = -1;
        return new FormationHierarchy(parents);
    }

    public int ParentOf(int slot) => _parentSlot[slot];
    public byte DepthOf(int slot) => _depth[slot];
    public int Ancestor1Of(int slot) => _ancestor1[slot];
    public int Ancestor2Of(int slot) => _ancestor2[slot];
    public int ElementIdOf(int slot) => _elementId[slot];

    /// <summary>
    /// Computes cascade-damped bank/turn-rate feed-forward bounded to at most 2 ancestor hops,
    /// eliminating outer-wing throttle whip-crack on large formations.
    /// </summary>
    public double ComputeDampedBankFeedForward(int slot, ReadOnlySpan<double> desiredBanksRad)
    {
        if ((uint)slot >= (uint)_parentSlot.Length)
        {
            return 0.0;
        }

        int a1 = _ancestor1[slot];
        if (a1 < 0)
        {
            return 0.0;
        }

        double bank1 = (uint)a1 < (uint)desiredBanksRad.Length ? desiredBanksRad[a1] : 0.0;
        int a2 = _ancestor2[slot];
        if (a2 < 0 || (uint)a2 >= (uint)desiredBanksRad.Length)
        {
            return bank1;
        }

        double bank2 = desiredBanksRad[a2];
        return bank1 * FirstAncestorWeight + bank2 * SecondAncestorWeight;
    }

    /// <summary>
    /// Computes cascade-damped desired velocity feed-forward bounded to at most 2 ancestor hops.
    /// </summary>
    public Vec3 ComputeDampedVelocityFeedForward(int slot, ReadOnlySpan<Vec3> memberVelocities)
    {
        if ((uint)slot >= (uint)_parentSlot.Length)
        {
            return Vec3.Zero;
        }

        int a1 = _ancestor1[slot];
        if (a1 < 0)
        {
            return Vec3.Zero;
        }

        Vec3 v1 = (uint)a1 < (uint)memberVelocities.Length ? memberVelocities[a1] : Vec3.Zero;
        int a2 = _ancestor2[slot];
        if (a2 < 0 || (uint)a2 >= (uint)memberVelocities.Length)
        {
            return v1;
        }

        Vec3 v2 = memberVelocities[a2];
        return v1 * FirstAncestorWeight + v2 * SecondAncestorWeight;
    }

    /// <summary>
    /// Returns the immediate active reference member (local element leader if alive, else nearest
    /// surviving ancestor up to root leader). Allocation-free.
    /// </summary>
    public int ResolveActiveParentMember(int slot, int fallbackLeaderIndex, ReadOnlySpan<bool> activeBySlot)
    {
        int cursor = _parentSlot[slot];
        while (cursor >= 0)
        {
            if ((uint)cursor < (uint)activeBySlot.Length && activeBySlot[cursor])
            {
                return cursor;
            }

            cursor = _parentSlot[cursor];
        }

        return fallbackLeaderIndex;
    }

    /// <summary>Computes the local slot offset relative to the slot's direct parent.</summary>
    public FormationSlot RelativeOffsetFromParent(int slot, ReadOnlySpan<FormationSlot> slots)
    {
        int parent = _parentSlot[slot];
        if (parent < 0)
        {
            return default;
        }

        FormationSlot child = slots[slot];
        FormationSlot p = slots[parent];
        return new FormationSlot(
            child.RightMeters - p.RightMeters,
            child.BackMeters - p.BackMeters,
            child.DownMeters - p.DownMeters);
    }

    /// <summary>Fills <paramref name="destination"/> with all slot indices belonging to <paramref name="elementId"/>.</summary>
    public int CopyElementMembers(int elementId, Span<int> destination)
    {
        int written = 0;
        for (int i = 0; i < _elementId.Length && written < destination.Length; i++)
        {
            if (_elementId[i] == elementId)
            {
                destination[written++] = i;
            }
        }

        return written;
    }

    /// <summary>Copies the internal parent array into a caller buffer.</summary>
    public int[] CloneParentSlots()
    {
        var copy = new int[_parentSlot.Length];
        Array.Copy(_parentSlot, copy, _parentSlot.Length);
        return copy;
    }
}
