using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Zero-allocation send sink for <see cref="DamageSyncScheduler"/>.</summary>
public delegate void DamageSyncPacketSink(
    long recipientPeerId,
    int channel,
    bool reliable,
    ReadOnlySpan<byte> payload);

/// <summary>One damage-emitting aircraft input supplied to <see cref="DamageSyncScheduler.Tick"/>.</summary>
public readonly struct DamageSyncSource
{
    public byte PlayerId { get; init; }
    public Vec3 Position { get; init; }
    public AirframeDamageState State { get; init; }
    public AircraftSimulator? Simulator { get; init; }
}

/// <summary>One receiving client peer supplied to <see cref="DamageSyncScheduler.Tick"/>.</summary>
public readonly struct DamageSyncRecipient
{
    public long PeerId { get; init; }
    public byte PlayerId { get; init; }
    public Vec3 Position { get; init; }
}

/// <summary>
/// Engine-free, deterministic, zero-allocation off-Channel-0 damage sync scheduler (Spec 0160 §1):
/// <list type="bullet">
/// <item>Routes <see cref="NetProtocol.TypeAirframeDamage"/> (29, 44 B) onto Channel 2 reliable,
/// coalesced to &lt;= 1 packet/source/tick, interest-culled &lt;= 15 km with catch-up on join / radius entry.</item>
/// <item>Routes <see cref="DamageExtNetProtocol.TypeAirframeDamageExt"/> (56, &lt;= 28 B) onto Channel 1 unreliable,
/// latest-wins dirty-flagged at self &lt;= 4 Hz, &lt; 3 km 2 Hz, 3–8 km 1 Hz, &gt; 8 km 0 Hz.</item>
/// <item>Enforces 0 damage packets on Channel 0 and &lt;= 1.5 KB/s combined damage traffic per client.</item>
/// </list>
/// </summary>
public sealed class DamageSyncScheduler
{
    public const int MaxRecipients = 64;
    public const int MaxSources = 256;
    public const double CoreInterestRadiusM = 15_000.0;
    public const double ExtNearRadiusM = 3_000.0;
    public const double ExtFarRadiusM = 8_000.0;
    public const double SelfExtIntervalSec = 0.25;  // <= 4 Hz
    public const double NearExtIntervalSec = 0.50;  // <= 2 Hz
    public const double FarExtIntervalSec = 1.00;   // <= 1 Hz
    public const int MaxBytesPerSecondPerPeer = 1500;

    private struct SourceTracker
    {
        public bool Initialized;
        public ushort LastRevision;
        public ulong LastCorePayloadHash;
        public uint CoreWireVersion;
        public NetAirframeDamageExt LastExt;
        public uint SecVer0;
        public uint SecVer1;
        public uint SecVer2;
        public uint SecVer3;
        public uint SecVer4;
    }

    private struct PairTracker
    {
        public bool HasSentCore;
        public uint LastSentCoreVer;
        public double NextExtSendSec;
        public uint SentSecVer0;
        public uint SentSecVer1;
        public uint SentSecVer2;
        public uint SentSecVer3;
        public uint SentSecVer4;
    }

    private struct RecipientSlot
    {
        public bool InUse;
        public long PeerId;
        public byte PlayerId;
        public double BudgetWindowStartSec;
        public int BytesInWindow;
    }

    private readonly SourceTracker[] _sources = new SourceTracker[MaxSources];
    private readonly RecipientSlot[] _slots = new RecipientSlot[MaxRecipients];
    private readonly PairTracker[] _pairs = new PairTracker[MaxRecipients * MaxSources];
    private readonly NetProtocol.NetAirframeDamage _coreScratch = new();
    private readonly byte[] _corePacketScratch = new byte[NetProtocol.AirframeDamageSize];
    private readonly byte[] _extPacketScratch = new byte[DamageExtNetProtocol.AirframeDamageExtMaxSize];

    public long TotalCorePacketsSent { get; private set; }
    public long TotalExtPacketsSent { get; private set; }
    public long TotalBytesSent { get; private set; }

    public int RegisterRecipient(long peerId, byte playerId)
    {
        for (int i = 0; i < MaxRecipients; i++)
        {
            if (_slots[i].InUse && _slots[i].PeerId == peerId)
            {
                _slots[i].PlayerId = playerId;
                return i;
            }
        }

        for (int i = 0; i < MaxRecipients; i++)
        {
            if (!_slots[i].InUse)
            {
                _slots[i] = new RecipientSlot
                {
                    InUse = true,
                    PeerId = peerId,
                    PlayerId = playerId,
                };
                ClearRecipientPairs(i);
                return i;
            }
        }

        return -1;
    }

    public void RemoveRecipient(long peerId)
    {
        for (int i = 0; i < MaxRecipients; i++)
        {
            if (_slots[i].InUse && _slots[i].PeerId == peerId)
            {
                _slots[i] = default;
                ClearRecipientPairs(i);
                return;
            }
        }
    }

    public void ResetSource(byte playerId)
    {
        _sources[playerId] = default;
        for (int r = 0; r < MaxRecipients; r++)
        {
            _pairs[r * MaxSources + playerId] = default;
        }
    }

    /// <summary>Sends immediate catch-up frames (Ch2 reliable core + Ch1 ext) for all damaged sources in range of a newly joined peer.</summary>
    public void SendJoinCatchUp(
        long peerId,
        byte recipientPlayerId,
        Vec3 recipientPosition,
        double nowSec,
        ReadOnlySpan<DamageSyncSource> sources,
        DamageSyncPacketSink sink)
    {
        int slot = RegisterRecipient(peerId, recipientPlayerId);
        if (slot < 0)
        {
            return;
        }

        UpdateSourceSnapshots(sources);
        ref RecipientSlot rec = ref _slots[slot];
        RefreshBudgetWindow(ref rec, nowSec);

        double coreMaxSq = CoreInterestRadiusM * CoreInterestRadiusM;
        double extMaxSq = ExtFarRadiusM * ExtFarRadiusM;
        int pairBase = slot * MaxSources;

        for (int s = 0; s < sources.Length; s++)
        {
            ref readonly DamageSyncSource src = ref sources[s];
            if (src.State.Revision == 0)
            {
                continue;
            }

            bool isSelf = src.PlayerId == recipientPlayerId;
            double distSq = isSelf ? 0.0 : DistanceSq(recipientPosition, src.Position);
            if (!isSelf && distSq > coreMaxSq)
            {
                continue;
            }

            ref PairTracker pair = ref _pairs[pairBase + src.PlayerId];
            ref readonly SourceTracker tracker = ref _sources[src.PlayerId];
            NetProtocol.NetAirframeDamage.PopulateFrom(src.PlayerId, src.State, _coreScratch);
            NetProtocol.EncodeAirframeDamage(_coreScratch, _corePacketScratch);
            sink(peerId, DamageExtNetProtocol.CoreDamageChannel, reliable: true, _corePacketScratch);
            pair.HasSentCore = true;
            pair.LastSentCoreVer = tracker.CoreWireVersion;
            rec.BytesInWindow += NetProtocol.AirframeDamageSize;
            TotalCorePacketsSent++;
            TotalBytesSent += NetProtocol.AirframeDamageSize;

            if (isSelf || distSq <= extMaxSq)
            {
                byte dirtyMask = ComputeDirtySectionMask(in tracker, in pair);
                if (dirtyMask != 0 && rec.BytesInWindow + DamageExtNetProtocol.MeasureAirframeDamageExtSize(dirtyMask) <= MaxBytesPerSecondPerPeer)
                {
                    NetAirframeDamageExt frame = tracker.LastExt;
                    frame.SectionMask = dirtyMask;
                    int written = DamageExtNetProtocol.EncodeAirframeDamageExt(in frame, _extPacketScratch);
                    sink(peerId, DamageExtNetProtocol.ExtDamageChannel, reliable: false, _extPacketScratch.AsSpan(0, written));
                    CommitSentSections(ref pair, in tracker, dirtyMask);
                    double interval = isSelf ? SelfExtIntervalSec : (distSq < ExtNearRadiusM * ExtNearRadiusM ? NearExtIntervalSec : FarExtIntervalSec);
                    pair.NextExtSendSec = nowSec + interval;
                    rec.BytesInWindow += written;
                    TotalExtPacketsSent++;
                    TotalBytesSent += written;
                }
            }
        }
    }

    /// <summary>
    /// Runs one coalesced server damage-sync tick across all <paramref name="sources"/> and <paramref name="recipients"/>
    /// with zero heap allocations.
    /// </summary>
    public void Tick(
        double nowSec,
        ReadOnlySpan<DamageSyncSource> sources,
        ReadOnlySpan<DamageSyncRecipient> recipients,
        DamageSyncPacketSink sink)
    {
        if (sources.Length == 0 || recipients.Length == 0)
        {
            return;
        }

        UpdateSourceSnapshots(sources);

        double coreMaxSq = CoreInterestRadiusM * CoreInterestRadiusM;
        double extNearSq = ExtNearRadiusM * ExtNearRadiusM;
        double extFarSq = ExtFarRadiusM * ExtFarRadiusM;

        for (int r = 0; r < recipients.Length; r++)
        {
            ref readonly DamageSyncRecipient recipient = ref recipients[r];
            int slot = RegisterRecipient(recipient.PeerId, recipient.PlayerId);
            if (slot < 0)
            {
                continue;
            }

            ref RecipientSlot rec = ref _slots[slot];
            RefreshBudgetWindow(ref rec, nowSec);
            int pairBase = slot * MaxSources;

            // Pass 0: Self first, Pass 1: other sources within 15 km (coalesced <= 1 packet/source/tick).
            for (int pass = 0; pass < 2; pass++)
            {
                for (int s = 0; s < sources.Length; s++)
                {
                    ref readonly DamageSyncSource src = ref sources[s];
                    bool isSelf = src.PlayerId == recipient.PlayerId;
                    if ((pass == 0) != isSelf)
                    {
                        continue;
                    }

                    double distSq = isSelf ? 0.0 : DistanceSq(recipient.Position, src.Position);
                    ref PairTracker pair = ref _pairs[pairBase + src.PlayerId];

                    if (!isSelf && distSq > coreMaxSq)
                    {
                        pair.HasSentCore = false;
                        ResetPairExtVersions(ref pair);
                        continue;
                    }

                    ref readonly SourceTracker tracker = ref _sources[src.PlayerId];
                    bool needCore = (!pair.HasSentCore && tracker.CoreWireVersion != 0)
                        || (pair.HasSentCore && pair.LastSentCoreVer != tracker.CoreWireVersion);
                    if (needCore)
                    {
                        bool allowCore = rec.BytesInWindow + NetProtocol.AirframeDamageSize <= MaxBytesPerSecondPerPeer
                            || (isSelf && rec.BytesInWindow < MaxBytesPerSecondPerPeer);
                        if (allowCore)
                        {
                            NetProtocol.NetAirframeDamage.PopulateFrom(src.PlayerId, src.State, _coreScratch);
                            NetProtocol.EncodeAirframeDamage(_coreScratch, _corePacketScratch);
                            sink(recipient.PeerId, DamageExtNetProtocol.CoreDamageChannel, reliable: true, _corePacketScratch);
                            pair.HasSentCore = true;
                            pair.LastSentCoreVer = tracker.CoreWireVersion;
                            rec.BytesInWindow += NetProtocol.AirframeDamageSize;
                            TotalCorePacketsSent++;
                            TotalBytesSent += NetProtocol.AirframeDamageSize;
                        }
                    }

                    if (!isSelf && distSq > extFarSq)
                    {
                        ResetPairExtVersions(ref pair);
                        continue;
                    }

                    byte dirtyMask = ComputeDirtySectionMask(in tracker, in pair);
                    if (dirtyMask == 0 || nowSec < pair.NextExtSendSec)
                    {
                        continue;
                    }

                    int extLen = DamageExtNetProtocol.MeasureAirframeDamageExtSize(dirtyMask);
                    if (rec.BytesInWindow + extLen > MaxBytesPerSecondPerPeer)
                    {
                        continue;
                    }

                    NetAirframeDamageExt extFrame = tracker.LastExt;
                    extFrame.SectionMask = dirtyMask;
                    int written = DamageExtNetProtocol.EncodeAirframeDamageExt(in extFrame, _extPacketScratch);
                    sink(recipient.PeerId, DamageExtNetProtocol.ExtDamageChannel, reliable: false, _extPacketScratch.AsSpan(0, written));
                    CommitSentSections(ref pair, in tracker, dirtyMask);
                    double interval = isSelf
                        ? SelfExtIntervalSec
                        : (distSq < extNearSq ? NearExtIntervalSec : FarExtIntervalSec);
                    pair.NextExtSendSec = nowSec + interval;
                    rec.BytesInWindow += written;
                    TotalExtPacketsSent++;
                    TotalBytesSent += written;
                }
            }
        }
    }

    private void UpdateSourceSnapshots(ReadOnlySpan<DamageSyncSource> sources)
    {
        for (int s = 0; s < sources.Length; s++)
        {
            ref readonly DamageSyncSource src = ref sources[s];
            ref SourceTracker tr = ref _sources[src.PlayerId];
            NetAirframeDamageExt cur = NetAirframeDamageExt.PopulateFrom(
                src.PlayerId, src.State, src.Simulator, DamageExtNetProtocol.AllSectionsMask);

            ushort curRev = src.State.Revision;
            ulong coreHash = tr.LastCorePayloadHash;
            bool corePayloadEvaluated = !tr.Initialized || curRev != tr.LastRevision;
            if (corePayloadEvaluated)
            {
                NetProtocol.NetAirframeDamage.PopulateFrom(src.PlayerId, src.State, _coreScratch);
                NetProtocol.EncodeAirframeDamage(_coreScratch, _corePacketScratch);
                coreHash = HashCorePayload(_corePacketScratch.AsSpan(4, NetProtocol.AirframeDamageSize - 4));
            }

            if (!tr.Initialized)
            {
                tr.Initialized = true;
                tr.LastRevision = curRev;
                tr.LastCorePayloadHash = coreHash;
                tr.CoreWireVersion = curRev != 0 ? 1u : 0u;
                tr.LastExt = cur;
                if (curRev != 0 || !src.State.IsIntact)
                {
                    tr.SecVer0 = 1;
                    tr.SecVer1 = 1;
                    tr.SecVer2 = 1;
                    tr.SecVer3 = 1;
                    tr.SecVer4 = 1;
                }
                continue;
            }

            if (curRev == 0 && tr.LastRevision != 0)
            {
                // Respawned factory-new airframe: force core (Revision==0) + ext reset sync.
                tr.LastRevision = 0;
                tr.LastCorePayloadHash = coreHash;
                tr.CoreWireVersion++;
                tr.LastExt = cur;
                tr.SecVer0++;
                tr.SecVer1++;
                tr.SecVer2++;
                tr.SecVer3++;
                tr.SecVer4++;
                continue;
            }

            if (corePayloadEvaluated && coreHash != tr.LastCorePayloadHash)
            {
                tr.LastCorePayloadHash = coreHash;
                tr.CoreWireVersion++;
            }

            byte stateDirty = src.State.ConsumeExtDirtySectionMask();
            if (!cur.SectionEquals(0, in tr.LastExt) || (stateDirty & DamageExtNetProtocol.SectionJammedControls) != 0) tr.SecVer0++;
            if (!cur.SectionEquals(1, in tr.LastExt) || (stateDirty & DamageExtNetProtocol.SectionWearAndLeaks) != 0) tr.SecVer1++;
            if (!cur.SectionEquals(2, in tr.LastExt) || (stateDirty & DamageExtNetProtocol.SectionFireAndAgent) != 0) tr.SecVer2++;
            if (!cur.SectionEquals(3, in tr.LastExt) || (stateDirty & DamageExtNetProtocol.SectionSparAndCabin) != 0) tr.SecVer3++;
            if (!cur.SectionEquals(4, in tr.LastExt) || (stateDirty & DamageExtNetProtocol.SectionTanksCylsExt) != 0) tr.SecVer4++;
            tr.LastRevision = curRev;
            tr.LastExt = cur;
        }
    }

    private static ulong HashCorePayload(ReadOnlySpan<byte> payload40)
    {
        ulong h = 0xCBF29CE484222325UL;
        for (int i = 0; i < payload40.Length; i++)
        {
            h ^= payload40[i];
            h *= 0x100000001B3UL;
        }
        return h;
    }

    private static byte ComputeDirtySectionMask(in SourceTracker tr, in PairTracker pair)
    {
        byte mask = 0;
        if (tr.SecVer0 != pair.SentSecVer0) mask |= DamageExtNetProtocol.SectionJammedControls;
        if (tr.SecVer1 != pair.SentSecVer1) mask |= DamageExtNetProtocol.SectionWearAndLeaks;
        if (tr.SecVer2 != pair.SentSecVer2) mask |= DamageExtNetProtocol.SectionFireAndAgent;
        if (tr.SecVer3 != pair.SentSecVer3) mask |= DamageExtNetProtocol.SectionSparAndCabin;
        if (tr.SecVer4 != pair.SentSecVer4) mask |= DamageExtNetProtocol.SectionTanksCylsExt;
        return mask;
    }

    private static void CommitSentSections(ref PairTracker pair, in SourceTracker tr, byte mask)
    {
        if ((mask & DamageExtNetProtocol.SectionJammedControls) != 0) pair.SentSecVer0 = tr.SecVer0;
        if ((mask & DamageExtNetProtocol.SectionWearAndLeaks) != 0) pair.SentSecVer1 = tr.SecVer1;
        if ((mask & DamageExtNetProtocol.SectionFireAndAgent) != 0) pair.SentSecVer2 = tr.SecVer2;
        if ((mask & DamageExtNetProtocol.SectionSparAndCabin) != 0) pair.SentSecVer3 = tr.SecVer3;
        if ((mask & DamageExtNetProtocol.SectionTanksCylsExt) != 0) pair.SentSecVer4 = tr.SecVer4;
    }

    private static void ResetPairExtVersions(ref PairTracker pair)
    {
        pair.SentSecVer0 = 0;
        pair.SentSecVer1 = 0;
        pair.SentSecVer2 = 0;
        pair.SentSecVer3 = 0;
        pair.SentSecVer4 = 0;
    }

    private void ClearRecipientPairs(int slot)
    {
        int start = slot * MaxSources;
        Array.Clear(_pairs, start, MaxSources);
    }

    private static void RefreshBudgetWindow(ref RecipientSlot rec, double nowSec)
    {
        if (nowSec - rec.BudgetWindowStartSec >= 1.0 || nowSec < rec.BudgetWindowStartSec)
        {
            rec.BudgetWindowStartSec = nowSec;
            rec.BytesInWindow = 0;
        }
    }

    private static double DistanceSq(Vec3 a, Vec3 b)
    {
        double dx = a.X - b.X;
        double dy = a.Y - b.Y;
        double dz = a.Z - b.Z;
        return dx * dx + dy * dy + dz * dz;
    }
}
