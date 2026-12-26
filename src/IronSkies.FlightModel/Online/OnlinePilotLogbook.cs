using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>Combat kill category recorded in <see cref="OnlinePilotLogbook"/>.</summary>
public enum PilotKillKind : byte { Air = 0, Ground = 1, Maritime = 2 }

/// <summary>Per-aircraft career or operation breakdown row (zero private identity fields).</summary>
public readonly record struct PilotAircraftStats(
    string AircraftId, int Sorties, int RtbCount, double FlightSeconds,
    int AirKills, int GroundKills, double SupplyKgDelivered)
{
    public double RtbRatePercent => Sorties > 0 ? (100.0 * RtbCount) / Sorties : 0.0;
}

/// <summary>Per-operation stat summary row inside <see cref="PilotLogbookView"/>.</summary>
public sealed record PilotOperationStats(
    string OperationId, int Sorties, int RtbCount, double FlightSeconds,
    int AirKills, int GroundKills, int MaritimeKills, int StrategicHits,
    double SupplyKgDelivered, int SectorsCaptured, int FriendlyFireKills, int Score)
{
    public double RtbRatePercent => Sorties > 0 ? (100.0 * RtbCount) / Sorties : 0.0;
}

/// <summary>
/// Sanitized personal career or operation-filtered pilot view returned by
/// <see cref="OnlinePilotLogbook.BuildPilotView"/>. Never carries raw <c>iss|sub</c> or email.
/// </summary>
public sealed record PilotLogbookView(
    bool HasRecord, bool IsPersistent, string DisplayCallsign, string SquadronTag, string OperationFilter,
    int Sorties, int RtbCount, double RtbRatePercent, double FlightSeconds,
    int AirKills, int GroundKills, int MaritimeKills, int StrategicHits,
    double SupplyKgDelivered, int SectorsCaptured, int FriendlyFireKills, int Score,
    IReadOnlyList<PilotAircraftStats> Aircraft, IReadOnlyList<PilotOperationStats> Operations);

/// <summary>
/// Public leaderboard entry returned by <see cref="OnlinePilotLogbook.BuildLeaderboard"/>.
/// Never contains emails, raw OIDC <c>sub</c> identifiers, or IP addresses.
/// </summary>
public readonly record struct PilotLeaderboardEntry(
    string Callsign, string SquadronTag, int Sorties, int RtbCount,
    int AirKills, int GroundKills, double SupplyKgDelivered, int SectorsCaptured, int Score)
{
    public double RtbRatePercent => Sorties > 0 ? (100.0 * RtbCount) / Sorties : 0.0;
}

/// <summary>Load/recovery summary produced by <see cref="OnlinePilotLogbook.TryLoad"/>.</summary>
public readonly record struct OnlinePilotLogbookLoadReport(
    bool LoadedSnapshot, int SchemaVersionRead, int PilotsLoaded, int WalFramesApplied,
    bool RecoveredFromCorruptWal, long TruncatedWalTailBytes, bool Migrated);

/// <summary>
/// Thread-safe, pure-.NET-10, zero-NuGet OIDC-keyed Pilot &amp; Squadron Logbook (ADR-0062 / ADR-0063 Phase 4 / Spec 0130).
/// Persistent records are keyed strictly by canonical OIDC <c>"{iss}|{sub}"</c> and written via atomic
/// <c>.tmp</c> + <c>Flush(flushToDisk: true)</c> + <c>File.Move(..., overwrite: true)</c> snapshots plus
/// IEEE CRC-32 framed <c>.wal</c> deltas on a coalescing background writer thread. Anonymous/session keys
/// (<c>open</c>/<c>password</c> servers) remain strictly in memory and are never written to disk.
/// Anti-padding policy (ADR-0038): friendly-fire kills never increment kill counters or positive score;
/// they increment <c>FriendlyFireKills</c> and deduct <see cref="FriendlyFirePenalty"/> (<c>-250</c>, negative total allowed).
/// </summary>
public sealed class OnlinePilotLogbook : IDisposable
{
    public const int CurrentSchemaVersion = 1;
    public const int MaxSquadronTagLength = 6;
    public const int MaxCallsignUtf8Bytes = OnlineNetProtocol.MaxCallsignUtf8Bytes;
    public const int MaxIdUtf8Bytes = OnlineNetProtocol.MaxIdUtf8Bytes;
    public const int MaxPilotsPersisted = 100_000;
    public const int MaxOperationsPerPilot = 128;
    public const int MaxAircraftPerPilot = 128;
    public const int MaxSnapshotBytes = 16 * 1024 * 1024;

    public const int AirKillPoints = 100, GroundKillPoints = 50, MaritimeKillPoints = 75;
    public const int StrategicHitPoints = 75, StrategicDestroyBonusPoints = 150, RtbBonusPoints = 50;
    public const int SectorCapturePoints = 150, SupplyDeliveryPointsPerTon = 50, FriendlyFirePenalty = -250;

    private const uint SnapshotMagic = 0x424C5349u, WalFrameMagic = 0x4C41574Cu; // "ISLB" / "LWAL" LE
    private const int SnapshotHeaderBytes = 10, WalFrameHeaderBytes = 11, CrcTrailerBytes = 4;

    private enum WalRecordKind : byte { FullSnapshot = 1, PilotUpsert = 2 }

    private struct StatBlock
    {
        public int Sorties, RtbCount, AirKills, GroundKills, MaritimeKills, StrategicHits, SectorsCaptured, FriendlyFireKills, Score;
        public double FlightSeconds, SupplyKgDelivered;
        public readonly double RtbRatePercent => Sorties > 0 ? (100.0 * RtbCount) / Sorties : 0.0;
        public void AddKill(PilotKillKind kind)
        {
            if (kind == PilotKillKind.Ground) GroundKills++;
            else if (kind == PilotKillKind.Maritime) MaritimeKills++;
            else AirKills++;
        }
    }

    private sealed class AircraftAccumulator
    {
        public required string AircraftId;
        public int Sorties, RtbCount, AirKills, GroundKills;
        public double FlightSeconds, SupplyKgDelivered;
        public PilotAircraftStats ToSnapshot() => new(AircraftId, Sorties, RtbCount, FlightSeconds, AirKills, GroundKills, SupplyKgDelivered);
    }

    private sealed class OperationAccumulator
    {
        public required string OperationId;
        public StatBlock Stats;
        public readonly Dictionary<string, AircraftAccumulator> Aircraft = new(StringComparer.OrdinalIgnoreCase);
        public PilotOperationStats ToSnapshot() => new(OperationId, Stats.Sorties, Stats.RtbCount, Stats.FlightSeconds,
            Stats.AirKills, Stats.GroundKills, Stats.MaritimeKills, Stats.StrategicHits,
            Stats.SupplyKgDelivered, Stats.SectorsCaptured, Stats.FriendlyFireKills, Stats.Score);
    }

    private sealed class PilotRecord
    {
        public required string AccountKey;
        public string DisplayCallsign = "Pilot", SquadronTag = string.Empty;
        public StatBlock Stats;
        public readonly Dictionary<string, OperationAccumulator> Operations = new(StringComparer.OrdinalIgnoreCase);
        public readonly Dictionary<string, AircraftAccumulator> Aircraft = new(StringComparer.OrdinalIgnoreCase);
    }

    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);
    private readonly string? _dbPath, _walPath;
    private readonly object _stateLock = new(), _ioLock = new(), _queueLock = new();
    private readonly AutoResetEvent? _wakeEvent;
    private readonly ManualResetEventSlim? _idleEvent;
    private readonly Thread? _writerThread;
    private Dictionary<string, PilotRecord> _persistentPilots = new(StringComparer.Ordinal);
    private readonly Dictionary<string, PilotRecord> _sessionPilots = new(StringComparer.Ordinal);
    private byte[]? _pendingSnapshotEnvelope;
    private volatile bool _stopRequested, _disposed;
    private int _completedBackgroundWrites;
    private Exception? _lastBackgroundError;

    public OnlinePilotLogbook(string? storePath = null, bool startBackgroundWriter = true)
    {
        if (string.IsNullOrWhiteSpace(storePath)) return;
        _dbPath = Path.GetFullPath(storePath.Trim());
        _walPath = _dbPath + ".wal";
        if (!startBackgroundWriter) return;
        _wakeEvent = new AutoResetEvent(initialState: false);
        _idleEvent = new ManualResetEventSlim(initialState: true);
        _writerThread = new Thread(BackgroundWriterLoop) { IsBackground = true, Name = "IronSkies-LogbookWriter" };
        _writerThread.Start();
    }

    public string? DbPath => _dbPath;
    public string? WalPath => _walPath;
    public bool HasDiskStore => _dbPath is not null;
    public int CompletedBackgroundWrites => Volatile.Read(ref _completedBackgroundWrites);
    public Exception? LastBackgroundError => Volatile.Read(ref _lastBackgroundError);
    public int PersistentPilotCount { get { lock (_stateLock) { return _persistentPilots.Count; } } }
    public int SessionPilotCount { get { lock (_stateLock) { return _sessionPilots.Count; } } }
    public Func<int, byte[], byte[]?>? ForwardMigrationHook { get; set; }

    public static string DeriveDefaultPath(string campaignDbPath) =>
        string.IsNullOrWhiteSpace(campaignDbPath)
            ? throw new ArgumentException("Campaign DB path must not be empty.", nameof(campaignDbPath))
            : Path.GetFullPath(campaignDbPath.Trim()) + ".logbook";

    public static string MakeAnonymousSessionKey(long peerId) => $"anon:{peerId}";

    /// <summary>Returns true ONLY for canonical OIDC identities (<c>"{iss}|{sub}"</c>).</summary>
    public static bool IsPersistentIdentity(string? accountKey)
    {
        if (string.IsNullOrWhiteSpace(accountKey)) return false;
        string trimmed = accountKey.Trim();
        if (StrictUtf8.GetByteCount(trimmed) > OidcNetProtocol.MaxCanonicalIdUtf8Bytes) return false;
        int sep = trimmed.IndexOf('|');
        if (sep <= 0 || sep >= trimmed.Length - 1) return false;
        if (trimmed.StartsWith("anon:", StringComparison.OrdinalIgnoreCase)
            || trimmed.StartsWith("peer:", StringComparison.OrdinalIgnoreCase))
            return false;
        for (int i = 0; i < trimmed.Length; i++)
            if (char.IsControl(trimmed[i]) || char.IsWhiteSpace(trimmed[i])) return false;
        return true;
    }

    /// <summary>Strictly validates/normalizes a squadron tag (<c>0..6</c> uppercase ASCII <c>[A-Z0-9]</c>).</summary>
    public static bool TrySanitizeSquadronTag(string? raw, out string sanitized)
    {
        sanitized = string.Empty;
        if (string.IsNullOrWhiteSpace(raw)) return true;
        string trimmed = raw.Trim();
        if (trimmed.Length > MaxSquadronTagLength) return false;
        Span<char> chars = stackalloc char[MaxSquadronTagLength];
        for (int i = 0; i < trimmed.Length; i++)
        {
            char c = trimmed[i];
            if (c >= 'a' && c <= 'z') chars[i] = (char)(c - ('a' - 'A'));
            else if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) chars[i] = c;
            else return false;
        }
        sanitized = new string(chars[..trimmed.Length]);
        return true;
    }

    public static string SanitizeSquadronTag(string? raw) =>
        TrySanitizeSquadronTag(raw, out string clean) ? clean : string.Empty;

    public static string SanitizeCallsign(string? raw, string fallback = "Pilot")
    {
        if (string.IsNullOrWhiteSpace(raw)) return fallback;
        string trimmed = raw.Trim();
        var sb = new StringBuilder(trimmed.Length);
        Span<char> pair = stackalloc char[2];
        int bytes = 0;
        for (int i = 0; i < trimmed.Length; i++)
        {
            char ch = trimmed[i];
            if (char.IsControl(ch)) continue;
            if (char.IsHighSurrogate(ch) && i + 1 < trimmed.Length && char.IsLowSurrogate(trimmed[i + 1]))
            {
                pair[0] = ch; pair[1] = trimmed[i + 1];
                int pairBytes = StrictUtf8.GetByteCount(pair);
                if (bytes + pairBytes > MaxCallsignUtf8Bytes) break;
                sb.Append(ch); sb.Append(trimmed[++i]); bytes += pairBytes;
                continue;
            }
            if (char.IsSurrogate(ch)) continue;
            int chBytes = StrictUtf8.GetByteCount(new ReadOnlySpan<char>(in ch));
            if (bytes + chBytes > MaxCallsignUtf8Bytes) break;
            sb.Append(ch); bytes += chBytes;
        }
        string clean = sb.ToString().Trim();
        return clean.Length > 0 ? clean : fallback;
    }

    public static OnlinePilotLogbook LoadOrCreate(
        string storePath, out OnlinePilotLogbookLoadReport report, bool startBackgroundWriter = true)
    {
        var lb = new OnlinePilotLogbook(storePath, startBackgroundWriter);
        lb.TryLoad(out report);
        return lb;
    }

    public bool EnsurePilot(string? accountKey, string? displayCallsign)
    {
        if (string.IsNullOrWhiteSpace(accountKey)) return false;
        lock (_stateLock) { GetOrCreatePilotLocked(accountKey.Trim(), displayCallsign); return true; }
    }

    public bool SetSquadronTag(string? accountKey, string? rawTag, out string appliedTag) =>
        SetSquadronTag(accountKey, rawTag, out appliedTag, out _);

    public bool SetSquadronTag(string? accountKey, string? rawTag, out string appliedTag, out string error)
    {
        appliedTag = string.Empty;
        if (string.IsNullOrWhiteSpace(accountKey)) { error = "Account key is empty."; return false; }
        if (!TrySanitizeSquadronTag(rawTag, out string cleanTag))
        {
            error = $"Squadron tag must be 0-{MaxSquadronTagLength} ASCII letters or digits [A-Z0-9].";
            return false;
        }
        lock (_stateLock)
        {
            GetOrCreatePilotLocked(accountKey.Trim(), null).SquadronTag = cleanTag;
            appliedTag = cleanTag;
            error = string.Empty;
            return true;
        }
    }

    public bool RecordSortie(
        string? accountKey, string? displayCallsign, string? operationId, string? aircraftId,
        bool rtb, double flightSeconds, bool awardRtbBonus = true, int extraScore = 0)
    {
        if (string.IsNullOrWhiteSpace(accountKey)) return false;
        double safeS = double.IsFinite(flightSeconds) && flightSeconds > 0.0 ? flightSeconds : 0.0;
        int scoreDelta = (rtb && awardRtbBonus ? RtbBonusPoints : 0) + extraScore;
        string acId = NormalizeId(aircraftId);
        string opId = NormalizeId(operationId);

        lock (_stateLock)
        {
            PilotRecord rec = GetOrCreatePilotLocked(accountKey.Trim(), displayCallsign);
            ApplySortie(ref rec.Stats, rtb, safeS, scoreDelta);
            if (acId.Length > 0) ApplyAircraftSortie(GetOrCreateAircraft(rec.Aircraft, acId), rtb, safeS);
            if (opId.Length > 0)
            {
                OperationAccumulator op = GetOrCreateOperation(rec, opId);
                ApplySortie(ref op.Stats, rtb, safeS, scoreDelta);
                if (acId.Length > 0) ApplyAircraftSortie(GetOrCreateAircraft(op.Aircraft, acId), rtb, safeS);
            }
            return true;
        }
    }

    public int RecordKill(
        string? accountKey, string? displayCallsign, string? operationId, string? aircraftId,
        PilotKillKind kind, bool isFriendlyFire, int pointsOverride = 0)
    {
        if (string.IsNullOrWhiteSpace(accountKey)) return 0;
        int delta = isFriendlyFire
            ? (pointsOverride < 0 ? pointsOverride : FriendlyFirePenalty)
            : (pointsOverride > 0 ? pointsOverride : DefaultKillPoints(kind));
        string acId = NormalizeId(aircraftId), opId = NormalizeId(operationId);
        bool trackAcKill = acId.Length > 0 && kind is PilotKillKind.Air or PilotKillKind.Ground;

        lock (_stateLock)
        {
            PilotRecord rec = GetOrCreatePilotLocked(accountKey.Trim(), displayCallsign);
            if (isFriendlyFire)
            {
                rec.Stats.FriendlyFireKills++; rec.Stats.Score += delta;
                if (opId.Length > 0)
                {
                    OperationAccumulator op = GetOrCreateOperation(rec, opId);
                    op.Stats.FriendlyFireKills++; op.Stats.Score += delta;
                }
                return delta;
            }

            rec.Stats.AddKill(kind); rec.Stats.Score += delta;
            if (trackAcKill) AddAircraftKill(GetOrCreateAircraft(rec.Aircraft, acId), kind);
            if (opId.Length > 0)
            {
                OperationAccumulator op = GetOrCreateOperation(rec, opId);
                op.Stats.AddKill(kind); op.Stats.Score += delta;
                if (trackAcKill) AddAircraftKill(GetOrCreateAircraft(op.Aircraft, acId), kind);
            }
            return delta;
        }
    }

    public int RecordStrategicHit(
        string? accountKey, string? displayCallsign, string? operationId,
        bool destroyed = false, bool isFriendlyFire = false, int pointsOverride = 0)
    {
        if (string.IsNullOrWhiteSpace(accountKey)) return 0;
        int delta = isFriendlyFire
            ? (pointsOverride < 0 ? pointsOverride : FriendlyFirePenalty)
            : (pointsOverride > 0 ? pointsOverride : StrategicHitPoints) + (destroyed ? StrategicDestroyBonusPoints : 0);
        string opId = NormalizeId(operationId);
        lock (_stateLock)
        {
            PilotRecord rec = GetOrCreatePilotLocked(accountKey.Trim(), displayCallsign);
            ApplyStrategicHit(ref rec.Stats, isFriendlyFire, delta);
            if (opId.Length > 0) ApplyStrategicHit(ref GetOrCreateOperation(rec, opId).Stats, isFriendlyFire, delta);
            return delta;
        }
    }

    public int RecordSupplyDelivery(
        string? accountKey, string? displayCallsign, string? operationId, string? aircraftId,
        double supplyKg, int pointsOverride = 0)
    {
        if (string.IsNullOrWhiteSpace(accountKey) || !double.IsFinite(supplyKg) || supplyKg <= 0.0) return 0;
        int pts = pointsOverride > 0 ? pointsOverride : System.Math.Max(10, (int)DeterministicMath.Floor(supplyKg * SupplyDeliveryPointsPerTon / 1000.0 + 0.5));
        string acId = NormalizeId(aircraftId), opId = NormalizeId(operationId);
        lock (_stateLock)
        {
            PilotRecord rec = GetOrCreatePilotLocked(accountKey.Trim(), displayCallsign);
            rec.Stats.SupplyKgDelivered += supplyKg; rec.Stats.Score += pts;
            if (acId.Length > 0) GetOrCreateAircraft(rec.Aircraft, acId).SupplyKgDelivered += supplyKg;
            if (opId.Length > 0)
            {
                OperationAccumulator op = GetOrCreateOperation(rec, opId);
                op.Stats.SupplyKgDelivered += supplyKg; op.Stats.Score += pts;
                if (acId.Length > 0) GetOrCreateAircraft(op.Aircraft, acId).SupplyKgDelivered += supplyKg;
            }
            return pts;
        }
    }

    public int RecordSectorCapture(string? accountKey, string? displayCallsign, string? operationId, int pointsOverride = 0)
    {
        if (string.IsNullOrWhiteSpace(accountKey)) return 0;
        int pts = pointsOverride > 0 ? pointsOverride : SectorCapturePoints;
        string opId = NormalizeId(operationId);
        lock (_stateLock)
        {
            PilotRecord rec = GetOrCreatePilotLocked(accountKey.Trim(), displayCallsign);
            rec.Stats.SectorsCaptured++; rec.Stats.Score += pts;
            if (opId.Length > 0) { OperationAccumulator op = GetOrCreateOperation(rec, opId); op.Stats.SectorsCaptured++; op.Stats.Score += pts; }
            return pts;
        }
    }

    public bool RemoveSessionPilot(string? sessionKey)
    {
        if (string.IsNullOrWhiteSpace(sessionKey)) return false;
        string trimmed = sessionKey.Trim();
        if (IsPersistentIdentity(trimmed)) return false;
        lock (_stateLock) { return _sessionPilots.Remove(trimmed); }
    }

    public void ClearSessionPilots() { lock (_stateLock) { _sessionPilots.Clear(); } }

    public PilotLogbookView BuildPilotView(string? accountKeyOrSessionKey, string? operationFilter = null)
    {
        string filter = NormalizeId(operationFilter);
        if (string.IsNullOrWhiteSpace(accountKeyOrSessionKey)) return EmptyView(false, filter);

        string key = accountKeyOrSessionKey.Trim();
        bool persistent = IsPersistentIdentity(key);
        lock (_stateLock)
        {
            Dictionary<string, PilotRecord> map = persistent ? _persistentPilots : _sessionPilots;
            if (!map.TryGetValue(key, out PilotRecord? rec)) return EmptyView(persistent, filter);
            PilotOperationStats[] ops = BuildSortedOperations(rec.Operations);

            if (filter.Length == 0)
                return BuildViewFromStats(true, persistent, rec.DisplayCallsign, rec.SquadronTag, string.Empty,
                    in rec.Stats, BuildSortedAircraft(rec.Aircraft), ops);

            if (!rec.Operations.TryGetValue(filter, out OperationAccumulator? opAcc))
                return BuildViewFromStats(true, persistent, rec.DisplayCallsign, rec.SquadronTag, filter,
                    default, Array.Empty<PilotAircraftStats>(), ops);

            return BuildViewFromStats(true, persistent, rec.DisplayCallsign, rec.SquadronTag, opAcc.OperationId,
                in opAcc.Stats, BuildSortedAircraft(opAcc.Aircraft), ops);
        }
    }

    public PilotLeaderboardEntry[] BuildLeaderboard(
        int maxEntries = 32, string? operationFilter = null, bool includeSessionPilots = true)
    {
        if (maxEntries <= 0) return Array.Empty<PilotLeaderboardEntry>();
        string filter = NormalizeId(operationFilter);
        var entries = new List<PilotLeaderboardEntry>();
        lock (_stateLock)
        {
            CollectLeaderboardEntries(_persistentPilots.Values, filter, entries);
            if (includeSessionPilots) CollectLeaderboardEntries(_sessionPilots.Values, filter, entries);
        }

        entries.Sort(static (a, b) =>
        {
            int c = b.Score.CompareTo(a.Score); if (c != 0) return c;
            c = b.AirKills.CompareTo(a.AirKills); if (c != 0) return c;
            c = b.SupplyKgDelivered.CompareTo(a.SupplyKgDelivered); if (c != 0) return c;
            c = b.RtbCount.CompareTo(a.RtbCount); if (c != 0) return c;
            c = string.CompareOrdinal(a.Callsign, b.Callsign); if (c != 0) return c;
            c = string.CompareOrdinal(a.SquadronTag, b.SquadronTag);
            return c != 0 ? c : b.Sorties.CompareTo(a.Sorties);
        });

        if (entries.Count > maxEntries) entries.RemoveRange(maxEntries, entries.Count - maxEntries);
        return entries.ToArray();
    }

    public void EnqueueCheckpoint()
    {
        ObjectDisposedException.ThrowIf(_disposed, this);
        if (_dbPath is null) return;
        byte[] envelope = CapturePersistentSnapshotEnvelope();
        if (_writerThread is null) { WriteSnapshotEnvelopeSync(envelope); return; }

        lock (_queueLock)
        {
            if (_stopRequested) return;
            _pendingSnapshotEnvelope = envelope;
            _idleEvent!.Reset();
        }
        _wakeEvent!.Set();
    }

    public bool WaitForIdle(int timeoutMs = 5000) =>
        _writerThread is null || _idleEvent is null || _idleEvent.Wait(timeoutMs);

    public void SaveSnapshotSync()
    {
        ObjectDisposedException.ThrowIf(_disposed, this);
        if (_dbPath is null) return;
        WriteSnapshotEnvelopeSync(CapturePersistentSnapshotEnvelope());
    }

    public bool AppendPilotWalDeltaSync(string? accountKey)
    {
        ObjectDisposedException.ThrowIf(_disposed, this);
        if (_dbPath is null || !IsPersistentIdentity(accountKey)) return false;

        byte[] payload;
        lock (_stateLock)
        {
            if (!_persistentPilots.TryGetValue(accountKey!.Trim(), out PilotRecord? rec)) return false;
            var buf = new List<byte>(256);
            WritePilotRecord(buf, rec);
            payload = buf.ToArray();
        }
        AppendWalFrameSync(WalRecordKind.PilotUpsert, payload);
        return true;
    }

    public bool TryLoad(out OnlinePilotLogbookLoadReport report)
    {
        if (_dbPath is null || _walPath is null) { report = default; return false; }

        bool loadedSnap = false, recoveredCorrupt = false, migrated = false;
        int schemaRead = 0, walApplied = 0;
        long truncatedTail = 0;
        Dictionary<string, PilotRecord>? loaded = null;

        lock (_ioLock)
        {
            if (File.Exists(_dbPath))
            {
                byte[] raw = File.ReadAllBytes(_dbPath);
                if (TryDecodeSnapshotEnvelope(raw, out Dictionary<string, PilotRecord>? snapMap, out schemaRead, out migrated))
                { loaded = snapMap; loadedSnap = true; }
            }

            if (File.Exists(_walPath))
            {
                byte[] walBytes = File.ReadAllBytes(_walPath);
                int off = 0, validOffset = 0;
                while (off < walBytes.Length)
                {
                    if (!TryReadWalFrame(walBytes, ref off, out ushort frameSchema, out WalRecordKind kind, out ReadOnlySpan<byte> payload)
                        || !TryApplyWalFrame(ref loaded, frameSchema, kind, payload, ref migrated))
                    {
                        recoveredCorrupt = true;
                        truncatedTail = walBytes.Length - validOffset;
                        break;
                    }
                    if (schemaRead == 0) schemaRead = frameSchema;
                    walApplied++;
                    validOffset = off;
                }

                if (recoveredCorrupt)
                {
                    using var walFs = new FileStream(_walPath, FileMode.Open, FileAccess.Write, FileShare.None);
                    walFs.SetLength(validOffset);
                    walFs.Flush(flushToDisk: true);
                }
            }
        }

        if (loaded is not null)
        {
            lock (_stateLock) { _persistentPilots = loaded; }
            report = new OnlinePilotLogbookLoadReport(
                loadedSnap || walApplied > 0, schemaRead, loaded.Count, walApplied, recoveredCorrupt, truncatedTail, migrated);
            return true;
        }

        report = new OnlinePilotLogbookLoadReport(false, schemaRead, 0, walApplied, recoveredCorrupt, truncatedTail, migrated);
        return false;
    }

    public void FlushAndDispose()
    {
        if (_disposed) return;
        _stopRequested = true; _wakeEvent?.Set(); _writerThread?.Join();
        byte[]? remaining;
        lock (_queueLock) { remaining = _pendingSnapshotEnvelope; _pendingSnapshotEnvelope = null; }
        if (remaining is not null && _dbPath is not null) WriteSnapshotEnvelopeSync(remaining);
        _disposed = true; _idleEvent?.Set(); _wakeEvent?.Dispose(); _idleEvent?.Dispose();
    }

    public void Dispose() => FlushAndDispose();

    private void BackgroundWriterLoop()
    {
        while (true)
        {
            byte[]? env;
            lock (_queueLock) { env = _pendingSnapshotEnvelope; _pendingSnapshotEnvelope = null; }
            if (env is not null)
            {
                try { WriteSnapshotEnvelopeSync(env); Interlocked.Increment(ref _completedBackgroundWrites); }
                catch (Exception ex) { Volatile.Write(ref _lastBackgroundError, ex); }
                bool hasMore;
                lock (_queueLock) { hasMore = _pendingSnapshotEnvelope is not null; if (!hasMore) _idleEvent!.Set(); }
                if (hasMore) continue;
            }
            if (_stopRequested)
            {
                byte[]? finalEnv;
                lock (_queueLock) { finalEnv = _pendingSnapshotEnvelope; _pendingSnapshotEnvelope = null; }
                if (finalEnv is not null)
                {
                    try { WriteSnapshotEnvelopeSync(finalEnv); Interlocked.Increment(ref _completedBackgroundWrites); }
                    catch (Exception ex) { Volatile.Write(ref _lastBackgroundError, ex); }
                }
                lock (_queueLock) { _idleEvent!.Set(); }
                return;
            }
            _wakeEvent!.WaitOne();
        }
    }

    private byte[] CapturePersistentSnapshotEnvelope()
    {
        byte[] payload;
        lock (_stateLock)
        {
            var buf = new List<byte>(256 + _persistentPilots.Count * 128);
            WriteInt32(buf, _persistentPilots.Count);
            foreach (PilotRecord rec in _persistentPilots.Values) WritePilotRecord(buf, rec);
            payload = buf.ToArray();
        }
        return EncodeSnapshotEnvelope(CurrentSchemaVersion, payload);
    }

    private void WriteSnapshotEnvelopeSync(byte[] encoded)
    {
        lock (_ioLock)
        {
            if (Path.GetDirectoryName(_dbPath!) is { Length: > 0 } dir) Directory.CreateDirectory(dir);
            string tmpPath = _dbPath! + ".tmp";
            using (var fs = new FileStream(tmpPath, FileMode.Create, FileAccess.Write, FileShare.None, 8192, FileOptions.WriteThrough))
            { fs.Write(encoded, 0, encoded.Length); fs.Flush(flushToDisk: true); }
            File.Move(tmpPath, _dbPath!, overwrite: true);
            if (File.Exists(_walPath!))
            { using var walFs = new FileStream(_walPath!, FileMode.OpenOrCreate, FileAccess.Write, FileShare.None); walFs.SetLength(0); walFs.Flush(flushToDisk: true); }
        }
    }

    private void AppendWalFrameSync(WalRecordKind kind, byte[] payload)
    {
        if (payload.Length > MaxSnapshotBytes) throw new ArgumentException($"Logbook WAL frame exceeds {MaxSnapshotBytes} B.");
        byte[] frame = new byte[WalFrameHeaderBytes + payload.Length + CrcTrailerBytes];
        Span<byte> span = frame;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(0, 4), WalFrameMagic);
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(4, 2), CurrentSchemaVersion);
        span[6] = (byte)kind;
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(7, 4), payload.Length);
        payload.AsSpan().CopyTo(span.Slice(WalFrameHeaderBytes));
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(WalFrameHeaderBytes + payload.Length, 4), Crc32.Compute(span.Slice(0, WalFrameHeaderBytes + payload.Length)));
        lock (_ioLock)
        {
            if (Path.GetDirectoryName(_dbPath!) is { Length: > 0 } dir) Directory.CreateDirectory(dir);
            using var fs = new FileStream(_walPath!, FileMode.Append, FileAccess.Write, FileShare.None, 4096, FileOptions.WriteThrough);
            fs.Write(frame, 0, frame.Length); fs.Flush(flushToDisk: true);
        }
    }

    private static byte[] EncodeSnapshotEnvelope(int schemaVersion, byte[] payload)
    {
        if (payload.Length > MaxSnapshotBytes) throw new ArgumentException($"Logbook snapshot exceeds {MaxSnapshotBytes} B.");
        byte[] envelope = new byte[SnapshotHeaderBytes + payload.Length + CrcTrailerBytes];
        Span<byte> span = envelope;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(0, 4), SnapshotMagic);
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(4, 2), (ushort)schemaVersion);
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(6, 4), payload.Length);
        payload.AsSpan().CopyTo(span.Slice(SnapshotHeaderBytes));
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(SnapshotHeaderBytes + payload.Length, 4),
            Crc32.Compute(span.Slice(0, SnapshotHeaderBytes + payload.Length)));
        return envelope;
    }

    private bool TryDecodeSnapshotEnvelope(
        ReadOnlySpan<byte> data, out Dictionary<string, PilotRecord>? pilots, out int schemaVersion, out bool migrated)
    {
        pilots = null; schemaVersion = 0; migrated = false;
        if (data.Length < SnapshotHeaderBytes + CrcTrailerBytes || data.Length > MaxSnapshotBytes + SnapshotHeaderBytes + CrcTrailerBytes)
            return false;
        if (BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(0, 4)) != SnapshotMagic) return false;
        schemaVersion = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(4, 2));
        int payloadLen = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(6, 4));
        if (payloadLen < 0 || payloadLen > MaxSnapshotBytes || data.Length != SnapshotHeaderBytes + payloadLen + CrcTrailerBytes)
            return false;
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(SnapshotHeaderBytes + payloadLen, 4));
        if (Crc32.Compute(data.Slice(0, SnapshotHeaderBytes + payloadLen)) != expectedCrc) return false;
        return TryDecodeOrMigrateSnapshot(schemaVersion, data.Slice(SnapshotHeaderBytes, payloadLen), out pilots, out migrated);
    }

    private bool TryDecodeOrMigrateSnapshot(
        int schemaVersion, ReadOnlySpan<byte> payload, out Dictionary<string, PilotRecord>? pilots, out bool migrated)
    {
        migrated = false;
        if (schemaVersion == CurrentSchemaVersion) return TryDecodeSnapshotPayload(payload, out pilots);
        if (ForwardMigrationHook is not null && ForwardMigrationHook(schemaVersion, payload.ToArray()) is { } converted
            && TryDecodeSnapshotPayload(converted, out pilots))
        { migrated = true; return true; }
        pilots = null;
        return false;
    }

    private static bool TryReadWalFrame(
        ReadOnlySpan<byte> data, ref int off, out ushort schemaVersion, out WalRecordKind kind, out ReadOnlySpan<byte> payload)
    {
        schemaVersion = 0; kind = default; payload = default;
        if (data.Length - off < WalFrameHeaderBytes + CrcTrailerBytes) return false;
        if (BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(off, 4)) != WalFrameMagic) return false;
        schemaVersion = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(off + 4, 2));
        byte kindRaw = data[off + 6];
        if (kindRaw < (byte)WalRecordKind.FullSnapshot || kindRaw > (byte)WalRecordKind.PilotUpsert) return false;
        int payloadLen = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(off + 7, 4));
        if (payloadLen < 0 || payloadLen > MaxSnapshotBytes || data.Length - off < WalFrameHeaderBytes + payloadLen + CrcTrailerBytes)
            return false;
        int bodyLen = WalFrameHeaderBytes + payloadLen;
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(off + bodyLen, 4));
        if (Crc32.Compute(data.Slice(off, bodyLen)) != expectedCrc) return false;
        kind = (WalRecordKind)kindRaw;
        payload = data.Slice(off + WalFrameHeaderBytes, payloadLen);
        off += bodyLen + CrcTrailerBytes;
        return true;
    }

    private bool TryApplyWalFrame(
        ref Dictionary<string, PilotRecord>? loaded, ushort frameSchema, WalRecordKind kind, ReadOnlySpan<byte> payload, ref bool migrated)
    {
        if (kind == WalRecordKind.FullSnapshot)
        {
            if (!TryDecodeOrMigrateSnapshot(frameSchema, payload, out Dictionary<string, PilotRecord>? full, out bool m)) return false;
            loaded = full; migrated |= m;
            return true;
        }
        if (kind != WalRecordKind.PilotUpsert || frameSchema != CurrentSchemaVersion) return false;
        int off = 0;
        if (!TryReadPilotRecord(payload, ref off, out PilotRecord? rec) || off != payload.Length || rec is null
            || !IsPersistentIdentity(rec.AccountKey))
            return false;
        loaded ??= new Dictionary<string, PilotRecord>(StringComparer.Ordinal);
        loaded[rec.AccountKey] = rec;
        return true;
    }

    private static bool TryDecodeSnapshotPayload(ReadOnlySpan<byte> d, out Dictionary<string, PilotRecord>? pilots)
    {
        pilots = null;
        int o = 0;
        if (!TryReadInt32(d, ref o, out int count) || count < 0 || count > MaxPilotsPersisted) return false;
        var map = new Dictionary<string, PilotRecord>(System.Math.Min(count, 4096), StringComparer.Ordinal);
        for (int i = 0; i < count; i++)
        {
            if (!TryReadPilotRecord(d, ref o, out PilotRecord? rec) || rec is null) return false;
            if (IsPersistentIdentity(rec.AccountKey)) map[rec.AccountKey] = rec;
        }
        if (o != d.Length) return false;
        pilots = map;
        return true;
    }

    private static void WriteStatBlock(List<byte> b, in StatBlock s)
    {
        WriteInt32(b, s.Sorties); WriteInt32(b, s.RtbCount); WriteDouble(b, s.FlightSeconds);
        WriteInt32(b, s.AirKills); WriteInt32(b, s.GroundKills); WriteInt32(b, s.MaritimeKills);
        WriteInt32(b, s.StrategicHits); WriteDouble(b, s.SupplyKgDelivered);
        WriteInt32(b, s.SectorsCaptured); WriteInt32(b, s.FriendlyFireKills); WriteInt32(b, s.Score);
    }

    private static bool TryReadStatBlock(ReadOnlySpan<byte> d, ref int o, out StatBlock s)
    {
        s = default;
        if (!TryReadNonNegInt32(d, ref o, out s.Sorties) || !TryReadNonNegInt32(d, ref o, out s.RtbCount)
            || s.RtbCount > s.Sorties || !TryReadNonNegDouble(d, ref o, out s.FlightSeconds)
            || !TryReadNonNegInt32(d, ref o, out s.AirKills) || !TryReadNonNegInt32(d, ref o, out s.GroundKills)
            || !TryReadNonNegInt32(d, ref o, out s.MaritimeKills) || !TryReadNonNegInt32(d, ref o, out s.StrategicHits)
            || !TryReadNonNegDouble(d, ref o, out s.SupplyKgDelivered) || !TryReadNonNegInt32(d, ref o, out s.SectorsCaptured)
            || !TryReadNonNegInt32(d, ref o, out s.FriendlyFireKills) || !TryReadInt32(d, ref o, out s.Score))
            return false;
        return true;
    }

    private static void WritePilotRecord(List<byte> b, PilotRecord r)
    {
        WriteString(b, r.AccountKey); WriteString(b, r.DisplayCallsign); WriteString(b, r.SquadronTag);
        WriteStatBlock(b, in r.Stats);
        WriteAircraftMap(b, r.Aircraft);
        WriteUInt16(b, (ushort)System.Math.Min(r.Operations.Count, MaxOperationsPerPilot));
        int writtenOps = 0;
        foreach (OperationAccumulator op in r.Operations.Values)
        {
            if (writtenOps++ >= MaxOperationsPerPilot) break;
            WriteString(b, op.OperationId);
            WriteStatBlock(b, in op.Stats);
            WriteAircraftMap(b, op.Aircraft);
        }
    }

    private static void WriteAircraftMap(List<byte> b, Dictionary<string, AircraftAccumulator> map)
    {
        WriteUInt16(b, (ushort)System.Math.Min(map.Count, MaxAircraftPerPilot));
        int written = 0;
        foreach (AircraftAccumulator ac in map.Values)
        {
            if (written++ >= MaxAircraftPerPilot) break;
            WriteString(b, ac.AircraftId); WriteInt32(b, ac.Sorties); WriteInt32(b, ac.RtbCount);
            WriteDouble(b, ac.FlightSeconds); WriteInt32(b, ac.AirKills); WriteInt32(b, ac.GroundKills);
            WriteDouble(b, ac.SupplyKgDelivered);
        }
    }

    private static bool TryReadPilotRecord(ReadOnlySpan<byte> d, ref int o, out PilotRecord? rec)
    {
        rec = null;
        if (!TryReadString(d, ref o, OidcNetProtocol.MaxCanonicalIdUtf8Bytes, out string accountKey)
            || !TryReadString(d, ref o, MaxCallsignUtf8Bytes, out string callsign)
            || !TryReadString(d, ref o, MaxSquadronTagLength, out string squadTag)
            || !TryReadStatBlock(d, ref o, out StatBlock stats))
            return false;

        var pilot = new PilotRecord
        { AccountKey = accountKey, DisplayCallsign = SanitizeCallsign(callsign), SquadronTag = SanitizeSquadronTag(squadTag), Stats = stats };
        if (!TryReadAircraftMap(d, ref o, pilot.Aircraft)) return false;
        if (!TryReadUInt16(d, ref o, out ushort opCount) || opCount > MaxOperationsPerPilot) return false;
        for (int i = 0; i < opCount; i++)
        {
            if (!TryReadString(d, ref o, MaxIdUtf8Bytes, out string opId) || opId.Length == 0
                || !TryReadStatBlock(d, ref o, out StatBlock opStats))
                return false;
            var opAcc = new OperationAccumulator { OperationId = opId, Stats = opStats };
            if (!TryReadAircraftMap(d, ref o, opAcc.Aircraft)) return false;
            pilot.Operations[opId] = opAcc;
        }
        rec = pilot;
        return true;
    }

    private static bool TryReadAircraftMap(ReadOnlySpan<byte> d, ref int o, Dictionary<string, AircraftAccumulator> target)
    {
        if (!TryReadUInt16(d, ref o, out ushort count) || count > MaxAircraftPerPilot) return false;
        for (int i = 0; i < count; i++)
        {
            if (!TryReadString(d, ref o, MaxIdUtf8Bytes, out string acId) || acId.Length == 0
                || !TryReadNonNegInt32(d, ref o, out int sorties) || !TryReadNonNegInt32(d, ref o, out int rtb)
                || rtb > sorties || !TryReadNonNegDouble(d, ref o, out double flightS)
                || !TryReadNonNegInt32(d, ref o, out int air) || !TryReadNonNegInt32(d, ref o, out int gnd)
                || !TryReadNonNegDouble(d, ref o, out double supply))
                return false;
            target[acId] = new AircraftAccumulator
            { AircraftId = acId, Sorties = sorties, RtbCount = rtb, FlightSeconds = flightS, AirKills = air, GroundKills = gnd, SupplyKgDelivered = supply };
        }
        return true;
    }

    private PilotRecord GetOrCreatePilotLocked(string trimmedKey, string? displayCallsign)
    {
        Dictionary<string, PilotRecord> map = IsPersistentIdentity(trimmedKey) ? _persistentPilots : _sessionPilots;
        if (!map.TryGetValue(trimmedKey, out PilotRecord? rec))
            map[trimmedKey] = rec = new PilotRecord { AccountKey = trimmedKey, DisplayCallsign = SanitizeCallsign(displayCallsign) };
        else if (!string.IsNullOrWhiteSpace(displayCallsign))
            rec.DisplayCallsign = SanitizeCallsign(displayCallsign, rec.DisplayCallsign);
        return rec;
    }

    private static OperationAccumulator GetOrCreateOperation(PilotRecord rec, string opId) =>
        rec.Operations.TryGetValue(opId, out OperationAccumulator? acc) ? acc : rec.Operations[opId] = new OperationAccumulator { OperationId = opId };

    private static AircraftAccumulator GetOrCreateAircraft(Dictionary<string, AircraftAccumulator> map, string acId) =>
        map.TryGetValue(acId, out AircraftAccumulator? acc) ? acc : map[acId] = new AircraftAccumulator { AircraftId = acId };

    private static void ApplySortie(ref StatBlock s, bool rtb, double flightS, int scoreDelta)
    { s.Sorties++; if (rtb) s.RtbCount++; s.FlightSeconds += flightS; s.Score += scoreDelta; }

    private static void ApplyAircraftSortie(AircraftAccumulator ac, bool rtb, double flightS)
    { ac.Sorties++; if (rtb) ac.RtbCount++; ac.FlightSeconds += flightS; }

    private static void AddAircraftKill(AircraftAccumulator ac, PilotKillKind kind)
    { if (kind == PilotKillKind.Air) ac.AirKills++; else if (kind == PilotKillKind.Ground) ac.GroundKills++; }

    private static void ApplyStrategicHit(ref StatBlock s, bool isFriendlyFire, int delta)
    { if (isFriendlyFire) s.FriendlyFireKills++; else s.StrategicHits++; s.Score += delta; }

    private static void CollectLeaderboardEntries(IEnumerable<PilotRecord> source, string filter, List<PilotLeaderboardEntry> dest)
    {
        foreach (PilotRecord rec in source)
        {
            if (filter.Length == 0)
                dest.Add(ToLeaderboardEntry(rec.DisplayCallsign, rec.SquadronTag, in rec.Stats));
            else if (rec.Operations.TryGetValue(filter, out OperationAccumulator? op))
                dest.Add(ToLeaderboardEntry(rec.DisplayCallsign, rec.SquadronTag, in op.Stats));
        }
    }

    private static PilotLeaderboardEntry ToLeaderboardEntry(string cs, string tag, in StatBlock s) =>
        new(cs, tag, s.Sorties, s.RtbCount, s.AirKills, s.GroundKills, s.SupplyKgDelivered, s.SectorsCaptured, s.Score);

    private static PilotLogbookView BuildViewFromStats(
        bool hasRecord, bool isPersistent, string cs, string tag, string filter,
        in StatBlock s, PilotAircraftStats[] ac, PilotOperationStats[] ops) =>
        new(hasRecord, isPersistent, cs, tag, filter, s.Sorties, s.RtbCount, s.RtbRatePercent, s.FlightSeconds,
            s.AirKills, s.GroundKills, s.MaritimeKills, s.StrategicHits, s.SupplyKgDelivered,
            s.SectorsCaptured, s.FriendlyFireKills, s.Score, ac, ops);

    private static PilotAircraftStats[] BuildSortedAircraft(Dictionary<string, AircraftAccumulator> map)
    {
        if (map.Count == 0) return Array.Empty<PilotAircraftStats>();
        var list = new PilotAircraftStats[map.Count];
        int i = 0;
        foreach (AircraftAccumulator ac in map.Values) list[i++] = ac.ToSnapshot();
        Array.Sort(list, static (a, b) =>
        {
            int c = b.Sorties.CompareTo(a.Sorties); if (c != 0) return c;
            c = b.AirKills.CompareTo(a.AirKills); if (c != 0) return c;
            c = b.FlightSeconds.CompareTo(a.FlightSeconds);
            return c != 0 ? c : string.CompareOrdinal(a.AircraftId, b.AircraftId);
        });
        return list;
    }

    private static PilotOperationStats[] BuildSortedOperations(Dictionary<string, OperationAccumulator> map)
    {
        if (map.Count == 0) return Array.Empty<PilotOperationStats>();
        var list = new PilotOperationStats[map.Count];
        int i = 0;
        foreach (OperationAccumulator op in map.Values) list[i++] = op.ToSnapshot();
        Array.Sort(list, static (a, b) => string.CompareOrdinal(a.OperationId, b.OperationId));
        return list;
    }

    private static PilotLogbookView EmptyView(bool isPersistent, string filter) =>
        BuildViewFromStats(false, isPersistent, string.Empty, string.Empty, filter,
            default, Array.Empty<PilotAircraftStats>(), Array.Empty<PilotOperationStats>());

    private static int DefaultKillPoints(PilotKillKind kind) => kind switch
    { PilotKillKind.Ground => GroundKillPoints, PilotKillKind.Maritime => MaritimeKillPoints, _ => AirKillPoints };

    private static string NormalizeId(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return string.Empty;
        string trimmed = raw.Trim();
        return StrictUtf8.GetByteCount(trimmed) <= MaxIdUtf8Bytes ? trimmed : string.Empty;
    }

    private static void WriteString(List<byte> b, string? s) { byte[] u = StrictUtf8.GetBytes(s ?? string.Empty); WriteUInt16(b, (ushort)u.Length); if (u.Length > 0) b.AddRange(u); }
    private static void WriteUInt16(List<byte> b, ushort v) { b.Add((byte)(v & 0xFF)); b.Add((byte)((v >> 8) & 0xFF)); }
    private static void WriteInt32(List<byte> b, int v) { Span<byte> t = stackalloc byte[4]; BinaryPrimitives.WriteInt32LittleEndian(t, v); for (int i = 0; i < 4; i++) b.Add(t[i]); }
    private static void WriteDouble(List<byte> b, double v) { Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteDoubleLittleEndian(t, v); for (int i = 0; i < 8; i++) b.Add(t[i]); }
    private static bool TryReadUInt16(ReadOnlySpan<byte> d, ref int o, out ushort v) { v = 0; if (d.Length - o < 2) return false; v = BinaryPrimitives.ReadUInt16LittleEndian(d.Slice(o, 2)); o += 2; return true; }
    private static bool TryReadInt32(ReadOnlySpan<byte> d, ref int o, out int v) { v = 0; if (d.Length - o < 4) return false; v = BinaryPrimitives.ReadInt32LittleEndian(d.Slice(o, 4)); o += 4; return true; }
    private static bool TryReadNonNegInt32(ReadOnlySpan<byte> d, ref int o, out int v) => TryReadInt32(d, ref o, out v) && v >= 0;
    private static bool TryReadNonNegDouble(ReadOnlySpan<byte> d, ref int o, out double v) { v = 0.0; if (d.Length - o < 8) return false; double raw = BinaryPrimitives.ReadDoubleLittleEndian(d.Slice(o, 8)); if (!double.IsFinite(raw) || raw < 0.0) return false; v = raw; o += 8; return true; }
    private static bool TryReadString(ReadOnlySpan<byte> d, ref int o, int maxUtf8Bytes, out string v)
    { v = string.Empty; if (!TryReadUInt16(d, ref o, out ushort len) || len > maxUtf8Bytes || d.Length - o < len) return false; if (len == 0) return true; try { v = StrictUtf8.GetString(d.Slice(o, len)); o += len; return true; } catch (DecoderFallbackException) { return false; } }
}
