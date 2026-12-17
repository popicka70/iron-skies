using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

public sealed partial class WorldDestructionState
{
    private const int InitialSegmentedCapacity = 64;

    private struct UShort8
    {
        public ushort E0, E1, E2, E3, E4, E5, E6, E7;

        public ushort Get(int i) => i switch
        {
            0 => E0, 1 => E1, 2 => E2, 3 => E3,
            4 => E4, 5 => E5, 6 => E6, 7 => E7,
            _ => 0,
        };

        public void Set(int i, ushort v)
        {
            switch (i)
            {
                case 0: E0 = v; break;
                case 1: E1 = v; break;
                case 2: E2 = v; break;
                case 3: E3 = v; break;
                case 4: E4 = v; break;
                case 5: E5 = v; break;
                case 6: E6 = v; break;
                case 7: E7 = v; break;
            }
        }
    }

    private struct UShort9
    {
        public ushort E0, E1, E2, E3, E4, E5, E6, E7, E8;

        public ushort Get(int i) => i switch
        {
            0 => E0, 1 => E1, 2 => E2, 3 => E3,
            4 => E4, 5 => E5, 6 => E6, 7 => E7,
            8 => E8,
            _ => 0,
        };

        public void Set(int i, ushort v)
        {
            switch (i)
            {
                case 0: E0 = v; break;
                case 1: E1 = v; break;
                case 2: E2 = v; break;
                case 3: E3 = v; break;
                case 4: E4 = v; break;
                case 5: E5 = v; break;
                case 6: E6 = v; break;
                case 7: E7 = v; break;
                case 8: E8 = v; break;
            }
        }
    }

    private struct SegmentedEntry
    {
        public ulong CanonicalId;
        public SegmentedKind Kind;
        public byte SectionCount;
        public ushort StageBits;
        public ushort PierCollapsedMask;
        public byte FireMask;
        public uint Revision;
        public uint FireStartTick;
        public float BreachFraction;
        public float FloodAgeSeconds;
        public float ReservoirDrawdownMeters;
        public float ErosionAccum;
        public UShort8 SectionHp;
        public UShort8 SectionMaxHp;
        public UShort9 PierHp;
        public UShort9 PierMaxHp;

        public SegmentedStructureSnapshot ToSnapshot() => new(
            CanonicalId,
            Kind,
            SectionCount,
            StageBits,
            PierCollapsedMask,
            FireMask,
            Revision,
            BreachFraction,
            FloodAgeSeconds,
            ReservoirDrawdownMeters);
    }

    private struct SegmentedDeltaRecord
    {
        public uint Revision;
        public SegmentedStructureSnapshot Snapshot;
    }

    private readonly Dictionary<ulong, int> _segmentedMap = new(InitialSegmentedCapacity);
    private SegmentedEntry[] _segmented = new SegmentedEntry[InitialSegmentedCapacity];
    private int _segmentedCount;
    private int _segmentedFireCount;
    private ulong[] _sortSegIds = new ulong[InitialSegmentedCapacity];
    private int[] _sortSegIndices = new int[InitialSegmentedCapacity];
    private readonly SegmentedDeltaRecord[] _segDeltaRing = new SegmentedDeltaRecord[DeltaRingCapacity];
    private int _segDeltaHead;
    private int _segDeltaCount;

    public uint SegmentedRevision { get; private set; }

    public event Action<SegmentedStructureSnapshot>? SegmentedMutated;

    /// <summary>
    /// Allocates or ensures capacity so runtime bridge/dam damage calls remain zero-allocation.
    /// </summary>
    public bool ApplySegmentedSectionDamage(
        ulong canonicalId,
        SegmentedKind kind,
        byte sectionCount,
        int sectionIndex,
        int damage,
        ushort defaultSectionMaxHp,
        uint currentTick,
        out bool newlyCollapsed,
        out SegmentedStructureSnapshot snapshot)
    {
        newlyCollapsed = false;
        sectionCount = (byte)System.Math.Clamp((int)sectionCount, 1, BridgeGeometry.MaxSections);
        if ((uint)sectionIndex >= sectionCount || damage <= 0 || damage < _config.Segmented.MinBlastDamage)
        {
            TryGetSegmentedState(canonicalId, out snapshot);
            return false;
        }

        int entryIdx = GetOrCreateSegmentedEntry(canonicalId, kind, sectionCount, defaultSectionMaxHp,
            (ushort)_config.Segmented.BridgePierHp);
        ref SegmentedEntry entry = ref _segmented[entryIdx];
        if (entry.Kind != kind && kind != SegmentedKind.Bridge)
        {
            entry.Kind = kind;
        }

        bool mutated = ApplySingleSectionDamageInternal(ref entry, sectionIndex, damage, defaultSectionMaxHp,
            currentTick, allowCascade: true, out newlyCollapsed);
        if (mutated)
        {
            entry.Revision = ++SegmentedRevision;
            snapshot = entry.ToSnapshot();
            RecordSegmentedDelta(in snapshot, entry.Revision);
            SegmentedMutated?.Invoke(snapshot);
            return true;
        }

        snapshot = entry.ToSnapshot();
        return false;
    }

    public bool ApplySegmentedPierDamage(
        ulong canonicalId,
        byte sectionCount,
        int pierIndex,
        int damage,
        ushort defaultSectionMaxHp,
        ushort defaultPierMaxHp,
        uint currentTick,
        out bool newlyCollapsed,
        out SegmentedStructureSnapshot snapshot)
    {
        newlyCollapsed = false;
        sectionCount = (byte)System.Math.Clamp((int)sectionCount, 1, BridgeGeometry.MaxSections);
        if ((uint)pierIndex > sectionCount || damage <= 0 || damage < _config.Segmented.MinBlastDamage)
        {
            TryGetSegmentedState(canonicalId, out snapshot);
            return false;
        }

        int entryIdx = GetOrCreateSegmentedEntry(canonicalId, SegmentedKind.Bridge, sectionCount,
            defaultSectionMaxHp, defaultPierMaxHp);
        ref SegmentedEntry entry = ref _segmented[entryIdx];

        if ((entry.PierCollapsedMask & (1 << pierIndex)) != 0)
        {
            snapshot = entry.ToSnapshot();
            return false;
        }

        ushort maxHp = entry.PierMaxHp.Get(pierIndex);
        if (maxHp == 0)
        {
            maxHp = defaultPierMaxHp > 0 ? defaultPierMaxHp : (ushort)1600;
            entry.PierMaxHp.Set(pierIndex, maxHp);
            entry.PierHp.Set(pierIndex, maxHp);
        }

        ushort prevHp = entry.PierHp.Get(pierIndex);
        ushort newHp = prevHp <= damage ? (ushort)0 : (ushort)(prevHp - damage);
        if (newHp == prevHp)
        {
            snapshot = entry.ToSnapshot();
            return false;
        }

        entry.PierHp.Set(pierIndex, newHp);
        if (newHp == 0)
        {
            newlyCollapsed = true;
            entry.PierCollapsedMask |= (ushort)(1 << pierIndex);
            // Pier collapse cascades collapse to supported adjacent spans.
            if (pierIndex > 0)
            {
                ForceCollapseSection(ref entry, pierIndex - 1, currentTick);
            }

            if (pierIndex < entry.SectionCount)
            {
                ForceCollapseSection(ref entry, pierIndex, currentTick);
            }
        }

        entry.Revision = ++SegmentedRevision;
        snapshot = entry.ToSnapshot();
        RecordSegmentedDelta(in snapshot, entry.Revision);
        SegmentedMutated?.Invoke(snapshot);
        return true;
    }

    public bool ApplySegmentedWireChunk(
        uint segmentedRev,
        bool isFullSnapshot,
        ReadOnlySpan<SegmentedStructureSnapshot> entries)
    {
        if (segmentedRev == 0 || segmentedRev <= SegmentedRevision)
        {
            return false;
        }

        if (isFullSnapshot)
        {
            _segmentedMap.Clear();
            _segmentedCount = 0;
            _segmentedFireCount = 0;
            _segDeltaHead = 0;
            _segDeltaCount = 0;
        }

        for (int i = 0; i < entries.Length; i++)
        {
            SegmentedStructureSnapshot s = entries[i];
            int idx = GetOrCreateSegmentedEntry(
                s.CanonicalId,
                s.Kind,
                s.SectionCount,
                (ushort)1800,
                (ushort)_config.Segmented.BridgePierHp);
            ref SegmentedEntry entry = ref _segmented[idx];
            byte prevFire = entry.FireMask;
            entry.Kind = s.Kind;
            entry.SectionCount = s.SectionCount;
            entry.StageBits = s.StageBits;
            entry.PierCollapsedMask = s.PierCollapsedMask;
            entry.FireMask = s.FireMask;
            entry.BreachFraction = s.BreachFraction;
            entry.FloodAgeSeconds = s.FloodAgeSeconds;
            entry.ReservoirDrawdownMeters = s.ReservoirDrawdownMeters;
            entry.Revision = segmentedRev;

            if (prevFire == 0 && entry.FireMask != 0)
            {
                _segmentedFireCount++;
            }
            else if (prevFire != 0 && entry.FireMask == 0)
            {
                _segmentedFireCount--;
            }

            SegmentedStructureSnapshot updated = entry.ToSnapshot();
            RecordSegmentedDelta(in updated, segmentedRev);
            SegmentedMutated?.Invoke(updated);
        }

        SegmentedRevision = segmentedRev;
        return true;
    }

    public bool TryGetSegmentedDeltasSince(
        uint fromRev,
        Span<SegmentedStructureSnapshot> destination,
        out int count)
    {
        count = 0;
        if (fromRev == 0 || fromRev >= SegmentedRevision || _segDeltaCount == 0)
        {
            return false;
        }

        if (_segDeltaCount == DeltaRingCapacity)
        {
            int oldestPos = (_segDeltaHead - _segDeltaCount + DeltaRingCapacity) % DeltaRingCapacity;
            if (fromRev < _segDeltaRing[oldestPos].Revision - 1)
            {
                return false;
            }
        }

        for (int n = 0; n < _segDeltaCount; n++)
        {
            int pos = (_segDeltaHead - _segDeltaCount + n + DeltaRingCapacity) % DeltaRingCapacity;
            ref readonly SegmentedDeltaRecord rec = ref _segDeltaRing[pos];
            if (rec.Revision <= fromRev)
            {
                continue;
            }

            int replaceIdx = -1;
            for (int k = 0; k < count; k++)
            {
                if (destination[k].CanonicalId == rec.Snapshot.CanonicalId)
                {
                    replaceIdx = k;
                    break;
                }
            }

            if (replaceIdx >= 0)
            {
                destination[replaceIdx] = rec.Snapshot;
            }
            else
            {
                if (count >= destination.Length)
                {
                    return false;
                }

                destination[count++] = rec.Snapshot;
            }
        }

        return count > 0;
    }

    private void RecordSegmentedDelta(in SegmentedStructureSnapshot snapshot, uint rev)
    {
        _segDeltaRing[_segDeltaHead] = new SegmentedDeltaRecord
        {
            Revision = rev,
            Snapshot = snapshot,
        };
        _segDeltaHead = (_segDeltaHead + 1) % DeltaRingCapacity;
        if (_segDeltaCount < DeltaRingCapacity)
        {
            _segDeltaCount++;
        }
    }

    public void ApplySegmentedClientSnapshot(in SegmentedStructureSnapshot snapshot)
    {
        int idx = GetOrCreateSegmentedEntry(
            snapshot.CanonicalId,
            snapshot.Kind,
            snapshot.SectionCount,
            (ushort)1000,
            (ushort)_config.Segmented.BridgePierHp);
        ref SegmentedEntry entry = ref _segmented[idx];
        byte prevFire = entry.FireMask;
        entry.Kind = snapshot.Kind;
        entry.SectionCount = snapshot.SectionCount;
        entry.StageBits = snapshot.StageBits;
        entry.PierCollapsedMask = snapshot.PierCollapsedMask;
        entry.FireMask = snapshot.FireMask;
        entry.BreachFraction = snapshot.BreachFraction;
        entry.FloodAgeSeconds = snapshot.FloodAgeSeconds;
        entry.ReservoirDrawdownMeters = snapshot.ReservoirDrawdownMeters;
        entry.Revision = ++SegmentedRevision;

        if (prevFire == 0 && entry.FireMask != 0)
        {
            _segmentedFireCount++;
        }
        else if (prevFire != 0 && entry.FireMask == 0)
        {
            _segmentedFireCount--;
        }

        SegmentedMutated?.Invoke(snapshot);
    }

    public int StepSegmentedAndFloods(double dtSeconds, uint currentTick)
    {
        int updates = StepSegmentedFire(currentTick);
        if (_segmentedCount == 0 || dtSeconds <= 0.0)
        {
            return updates;
        }

        for (int i = 0; i < _segmentedCount; i++)
        {
            ref SegmentedEntry entry = ref _segmented[i];
            if (entry.Kind == SegmentedKind.Bridge || entry.BreachFraction <= 0.001f)
            {
                continue;
            }

            entry.FloodAgeSeconds += (float)dtSeconds;
            double drainRateMps = 0.08 + 0.18 * DeterministicMath.Clamp(entry.BreachFraction, 0.0, 1.0);
            double nextDrawdown = entry.FloodAgeSeconds * drainRateMps;
            if (nextDrawdown > 22.0)
            {
                nextDrawdown = 22.0;
            }

            entry.ReservoirDrawdownMeters = (float)nextDrawdown;
            updates++;

            if (_config.Segmented.DamBreachErosionDamagePerSecond > 0.0)
            {
                double erosionRate = _config.Segmented.DamBreachErosionDamagePerSecond
                    * DeterministicMath.Clamp(0.65 + entry.BreachFraction, 0.5, 1.5);
                entry.ErosionAccum += (float)(erosionRate * dtSeconds);
                if (entry.ErosionAccum >= 1.0f)
                {
                    int dmg = (int)DeterministicMath.Floor(entry.ErosionAccum);
                    entry.ErosionAccum -= dmg;
                    ushort prevStages = entry.StageBits;
                    bool anyNewlyCollapsed = false;
                    for (int s = 0; s < entry.SectionCount; s++)
                    {
                        if (ExtractStage(prevStages, s) != SectionStage.Damaged)
                        {
                            continue;
                        }

                        bool bordersBreach = (s > 0 && ExtractStage(prevStages, s - 1) == SectionStage.Collapsed)
                            || (s + 1 < entry.SectionCount && ExtractStage(prevStages, s + 1) == SectionStage.Collapsed);
                        if (!bordersBreach)
                        {
                            continue;
                        }

                        ApplySingleSectionDamageInternal(
                            ref entry, s, dmg, entry.SectionMaxHp.Get(s), currentTick,
                            allowCascade: false, out bool bayCollapsed);
                        if (bayCollapsed)
                        {
                            anyNewlyCollapsed = true;
                        }
                    }

                    if (anyNewlyCollapsed)
                    {
                        entry.Revision = ++SegmentedRevision;
                        SegmentedStructureSnapshot snap = entry.ToSnapshot();
                        RecordSegmentedDelta(in snap, entry.Revision);
                        SegmentedMutated?.Invoke(snap);
                    }
                }
            }
        }

        return updates;
    }

    public bool TryGetSegmentedState(ulong canonicalId, out SegmentedStructureSnapshot snapshot)
    {
        if (_segmentedMap.TryGetValue(canonicalId, out int idx))
        {
            snapshot = _segmented[idx].ToSnapshot();
            return true;
        }

        snapshot = default;
        return false;
    }

    public SectionStage GetSectionStage(ulong canonicalId, int sectionIndex)
    {
        if (_segmentedMap.TryGetValue(canonicalId, out int idx))
        {
            ref SegmentedEntry e = ref _segmented[idx];
            if ((uint)sectionIndex < e.SectionCount)
            {
                int raw = (e.StageBits >> (sectionIndex * 2)) & 0b11;
                return raw >= (int)SectionStage.Collapsed ? SectionStage.Collapsed : (SectionStage)raw;
            }
        }

        return SectionStage.Intact;
    }

    public bool IsPierCollapsed(ulong canonicalId, int pierIndex)
    {
        if (_segmentedMap.TryGetValue(canonicalId, out int idx))
        {
            ref SegmentedEntry e = ref _segmented[idx];
            return (uint)pierIndex <= e.SectionCount && (e.PierCollapsedMask & (1 << pierIndex)) != 0;
        }

        return false;
    }

    public bool IsDamBreached(
        ulong canonicalId,
        out double breachFraction,
        out double floodAgeSeconds,
        out double reservoirDrawdownMeters)
    {
        if (_segmentedMap.TryGetValue(canonicalId, out int idx))
        {
            ref SegmentedEntry e = ref _segmented[idx];
            if (e.Kind != SegmentedKind.Bridge && e.BreachFraction > 0.001f)
            {
                breachFraction = e.BreachFraction;
                floodAgeSeconds = e.FloodAgeSeconds;
                reservoirDrawdownMeters = e.ReservoirDrawdownMeters;
                return true;
            }
        }

        breachFraction = 0.0;
        floodAgeSeconds = 0.0;
        reservoirDrawdownMeters = 0.0;
        return false;
    }

    public void CopyActiveDamFloods(Span<ActiveDamFlood> destination, out int count)
    {
        count = 0;
        for (int i = 0; i < _segmentedCount && count < destination.Length; i++)
        {
            ref SegmentedEntry e = ref _segmented[i];
            if (e.Kind != SegmentedKind.Bridge && e.BreachFraction > 0.001f)
            {
                destination[count++] = new ActiveDamFlood(
                    e.CanonicalId,
                    e.BreachFraction,
                    e.FloodAgeSeconds,
                    e.ReservoirDrawdownMeters);
            }
        }
    }

    public int SegmentedEntryCount => _segmentedCount;

    public int CopySegmentedSnapshots(Span<SegmentedStructureSnapshot> destination, int startIndex)
    {
        int written = 0;
        for (int i = startIndex; i < _segmentedCount && written < destination.Length; i++)
        {
            destination[written++] = _segmented[i].ToSnapshot();
        }

        return written;
    }

    private int GetOrCreateSegmentedEntry(
        ulong canonicalId,
        SegmentedKind kind,
        byte sectionCount,
        ushort defaultSectionMaxHp,
        ushort defaultPierMaxHp)
    {
        if (_segmentedMap.TryGetValue(canonicalId, out int existing))
        {
            return existing;
        }

        if (_segmentedCount == _segmented.Length)
        {
            Array.Resize(ref _segmented, _segmented.Length * 2);
        }

        int idx = _segmentedCount++;
        ref SegmentedEntry e = ref _segmented[idx];
        e = default;
        e.CanonicalId = canonicalId;
        e.Kind = kind;
        e.SectionCount = sectionCount;
        ushort sMax = defaultSectionMaxHp > 0 ? defaultSectionMaxHp : (ushort)1800;
        ushort pMax = defaultPierMaxHp > 0 ? defaultPierMaxHp : (ushort)1600;
        for (int s = 0; s < sectionCount; s++)
        {
            e.SectionMaxHp.Set(s, sMax);
            e.SectionHp.Set(s, sMax);
        }

        for (int p = 0; p <= sectionCount; p++)
        {
            e.PierMaxHp.Set(p, pMax);
            e.PierHp.Set(p, pMax);
        }

        _segmentedMap[canonicalId] = idx;
        return idx;
    }

    private bool ApplySingleSectionDamageInternal(
        ref SegmentedEntry entry,
        int sectionIndex,
        int damage,
        ushort fallbackMaxHp,
        uint currentTick,
        bool allowCascade,
        out bool newlyCollapsed)
    {
        newlyCollapsed = false;
        ushort maxHp = entry.SectionMaxHp.Get(sectionIndex);
        if (maxHp == 0)
        {
            maxHp = fallbackMaxHp > 0 ? fallbackMaxHp : (ushort)1800;
            entry.SectionMaxHp.Set(sectionIndex, maxHp);
            entry.SectionHp.Set(sectionIndex, maxHp);
        }

        ushort prevHp = entry.SectionHp.Get(sectionIndex);
        ushort newHp = prevHp <= damage ? (ushort)0 : (ushort)(prevHp - damage);
        if (newHp == prevHp)
        {
            return false;
        }

        entry.SectionHp.Set(sectionIndex, newHp);
        SectionStage prevStage = ExtractStage(entry.StageBits, sectionIndex);
        SectionStage nextStage = ComputeSectionStage(newHp, maxHp);
        if (nextStage < prevStage)
        {
            nextStage = prevStage;
        }

        entry.StageBits = SetStage(entry.StageBits, sectionIndex, nextStage);

        if (nextStage >= SectionStage.Damaged && (entry.FireMask & (1 << sectionIndex)) == 0)
        {
            bool wasZero = entry.FireMask == 0;
            entry.FireMask |= (byte)(1 << sectionIndex);
            entry.FireStartTick = currentTick;
            if (wasZero)
            {
                _segmentedFireCount++;
            }
        }

        if (prevStage != SectionStage.Collapsed && nextStage == SectionStage.Collapsed)
        {
            newlyCollapsed = true;
            RecomputeDamBreachFraction(ref entry);

            if (allowCascade && entry.Kind == SegmentedKind.DamArch)
            {
                int cascadeDmg = (int)DeterministicMath.Floor(maxHp * _config.Segmented.ArchDamFlankCascadeRatio + 0.5);
                if (cascadeDmg > 0)
                {
                    if (sectionIndex > 0)
                    {
                        ApplySingleSectionDamageInternal(ref entry, sectionIndex - 1, cascadeDmg,
                            fallbackMaxHp, currentTick, allowCascade: false, out _);
                    }

                    if (sectionIndex + 1 < entry.SectionCount)
                    {
                        ApplySingleSectionDamageInternal(ref entry, sectionIndex + 1, cascadeDmg,
                            fallbackMaxHp, currentTick, allowCascade: false, out _);
                    }
                }
            }
        }

        return true;
    }

    private void ForceCollapseSection(ref SegmentedEntry entry, int sectionIndex, uint currentTick)
    {
        if ((uint)sectionIndex >= entry.SectionCount)
        {
            return;
        }

        SectionStage prevStage = ExtractStage(entry.StageBits, sectionIndex);
        entry.SectionHp.Set(sectionIndex, 0);
        entry.StageBits = SetStage(entry.StageBits, sectionIndex, SectionStage.Collapsed);
        if (prevStage != SectionStage.Collapsed)
        {
            if (entry.FireMask == 0)
            {
                _segmentedFireCount++;
            }
            entry.FireMask |= (byte)(1 << sectionIndex);
            entry.FireStartTick = currentTick;
            RecomputeDamBreachFraction(ref entry);
        }
    }

    private SectionStage ComputeSectionStage(ushort hp, ushort maxHp)
    {
        if (hp == 0 || maxHp == 0)
        {
            return SectionStage.Collapsed;
        }

        if ((double)hp * 100.0 <= maxHp * _config.Segmented.DamagedThresholdPercent)
        {
            return SectionStage.Damaged;
        }

        return SectionStage.Intact;
    }

    private static void RecomputeDamBreachFraction(ref SegmentedEntry entry)
    {
        if (entry.Kind == SegmentedKind.Bridge)
        {
            entry.BreachFraction = 0.0f;
            return;
        }

        int collapsed = 0;
        int adjacentMaxRun = 0;
        int run = 0;
        for (int i = 0; i < entry.SectionCount; i++)
        {
            if (ExtractStage(entry.StageBits, i) == SectionStage.Collapsed)
            {
                collapsed++;
                run++;
                if (run > adjacentMaxRun)
                {
                    adjacentMaxRun = run;
                }
            }
            else
            {
                run = 0;
            }
        }

        if (collapsed == 0)
        {
            entry.BreachFraction = 0.0f;
            return;
        }

        double frac = (double)collapsed / entry.SectionCount;
        if (entry.Kind == SegmentedKind.DamArch && adjacentMaxRun >= 2)
        {
            frac = DeterministicMath.Min(1.0, frac + 0.12);
        }

        entry.BreachFraction = (float)frac;
    }

    private static SectionStage ExtractStage(ushort stageBits, int sectionIndex)
    {
        int raw = (stageBits >> (sectionIndex * 2)) & 0b11;
        return raw >= (int)SectionStage.Collapsed ? SectionStage.Collapsed : (SectionStage)raw;
    }

    private static ushort SetStage(ushort stageBits, int sectionIndex, SectionStage stage)
    {
        int shift = sectionIndex * 2;
        int mask = ~(0b11 << shift);
        return (ushort)((stageBits & mask) | (((int)stage & 0b11) << shift));
    }

    private void ResetSegmented()
    {
        _segmentedMap.Clear();
        _segmentedCount = 0;
        _segmentedFireCount = 0;
        _segDeltaHead = 0;
        _segDeltaCount = 0;
        SegmentedRevision = 0;
    }

    private int StepSegmentedFire(uint currentTick)
    {
        if (_segmentedFireCount == 0)
        {
            return 0;
        }

        int extinguished = 0;
        for (int i = 0; i < _segmentedCount; i++)
        {
            ref SegmentedEntry entry = ref _segmented[i];
            if (entry.FireMask == 0 || currentTick < entry.FireStartTick)
            {
                continue;
            }

            if (currentTick - entry.FireStartTick >= _totalBurnTicks)
            {
                entry.FireMask = 0;
                _segmentedFireCount--;
                entry.Revision = ++SegmentedRevision;
                SegmentedStructureSnapshot updated = entry.ToSnapshot();
                RecordSegmentedDelta(in updated, entry.Revision);
                SegmentedMutated?.Invoke(updated);
                extinguished++;
            }
        }

        return extinguished;
    }

    private ulong HashSegmentedWireState(ulong hash)
    {
        hash = MixU32(hash, SegmentedRevision);
        hash = MixU32(hash, (uint)_segmentedCount);
        if (_segmentedCount > 0)
        {
            EnsureSortSegmentedCapacity(_segmentedCount);
            for (int i = 0; i < _segmentedCount; i++)
            {
                _sortSegIds[i] = _segmented[i].CanonicalId;
                _sortSegIndices[i] = i;
            }

            if (_segmentedCount > 1)
            {
                HeapsortUnsigned(_sortSegIds, _sortSegIndices, _segmentedCount);
            }

            for (int i = 0; i < _segmentedCount; i++)
            {
                ref SegmentedEntry e = ref _segmented[_sortSegIndices[i]];
                hash = MixU64(hash, e.CanonicalId);
                hash = MixU32(hash, ((uint)e.Kind << 24) | ((uint)e.SectionCount << 16) | e.StageBits);
                hash = MixU32(hash, ((uint)e.PierCollapsedMask << 8) | e.FireMask);
                hash = MixU32(hash, (uint)BitConverter.SingleToInt32Bits(e.BreachFraction));
            }
        }

        return hash;
    }

    private ulong HashSegmentedState(ulong hash)
    {
        hash = HashSegmentedWireState(hash);
        for (int i = 0; i < _segmentedCount; i++)
        {
            ref SegmentedEntry e = ref _segmented[_sortSegIndices[i]];
            for (int s = 0; s < e.SectionCount; s++)
            {
                hash = MixU32(hash, e.SectionHp.Get(s));
            }
        }

        return hash;
    }

    private void EnsureSortSegmentedCapacity(int needed)
    {
        if (_sortSegIds.Length < needed)
        {
            int cap = System.Math.Max(needed, _sortSegIds.Length * 2);
            _sortSegIds = new ulong[cap];
            _sortSegIndices = new int[cap];
        }
    }
}
