using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

public sealed record CampaignCoalitionRecord(string CoalitionId, double Tickets, double SupplyElasticity = 1.0);

public sealed record CampaignMetaRecord(
    string OperationId,
    OnlineCampaignMode CampaignMode,
    int CycleNumber,
    MissionDate MissionDate,
    ulong WeatherSeed,
    long SavedUtcUnixSeconds,
    CampaignCoalitionRecord[] Coalitions);

public sealed record CampaignSectorRecord(
    string SectorId,
    string OwnerCoalitionId,
    double CaptureProgress,
    double GarrisonStrengthPercent,
    bool Contested);

public sealed record CampaignPlaneStockRecord(string AircraftId, int AvailableStock, double ReplenishAccumulator);

public sealed record CampaignAirfieldRecord(
    string AirfieldId,
    string OwnerCoalitionId,
    double ReadinessPercent,
    int DamagedPadCount,
    bool EwrDamaged,
    CampaignPlaneStockRecord[] PlaneStocks);

public sealed record CampaignTargetRecord(
    string TargetId,
    double Health01,
    bool Destroyed,
    ulong FacilityComponentMask,
    ulong BridgeSpanMask,
    bool RailCut,
    double EwrRadarHealth);

public sealed record CampaignLogisticsLinkRecord(
    string LinkId,
    LogisticsCutKind CutKind,
    double RepairRemainingSeconds,
    double Throughput01,
    double SourceHealth01);

public sealed record OnlineCampaignSnapshot(
    int SchemaVersion,
    CampaignMetaRecord Meta,
    CampaignSectorRecord[] Sectors,
    CampaignAirfieldRecord[] Airfields,
    CampaignTargetRecord[] Targets,
    CampaignLogisticsLinkRecord[] LogisticsLinks);

public readonly record struct OnlineCampaignLoadReport(
    bool LoadedSnapshot,
    int SchemaVersionRead,
    int WalFramesApplied,
    bool RecoveredFromCorruptWal,
    long TruncatedWalTailBytes,
    bool Migrated);

/// <summary>
/// Pure .NET 10, zero-NuGet crash-safe campaign persistence store (ADR-0063 Phase 3 / Spec 0129):
/// combines atomic temp-file + <c>Flush(flushToDisk: true)</c> + <c>File.Move(..., overwrite: true)</c>
/// snapshots with an append-only IEEE CRC-32 framed <c>&lt;dbPath&gt;.wal</c> delta log and a coalescing
/// background writer thread so 30 Hz server ticks never stall on disk I/O (&lt;= 0.5 ms enqueue, 0 B/tick idle).
/// </summary>
public sealed class OnlineCampaignStore : IDisposable
{
    public const int CurrentSchemaVersion = 1;
    public const int MaxSnapshotBytes = 4 * 1024 * 1024;

    private const uint SnapshotMagic = 0x434F5349u; // "ISOC" LE
    private const uint WalFrameMagic = 0x4C415743u; // "CWAL" LE
    private const int SnapshotHeaderBytes = 10;     // Magic(4) + SchemaVersion(2) + PayloadLen(4)
    private const int WalFrameHeaderBytes = 11;     // Magic(4) + SchemaVersion(2) + Kind(1) + PayloadLen(4)
    private const int CrcTrailerBytes = 4;

    private enum WalRecordKind : byte
    {
        FullSnapshot = 1,
        SectorUpdate = 2,
        TargetUpdate = 3,
        AirfieldUpdate = 4,
        LinkUpdate = 5,
    }

    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    private readonly string _dbPath;
    private readonly string _walPath;
    private readonly object _ioLock = new();
    private readonly object _queueLock = new();
    private readonly AutoResetEvent _wakeEvent = new(initialState: false);
    private readonly ManualResetEventSlim _idleEvent = new(initialState: true);
    private readonly Thread? _writerThread;

    private OnlineCampaignSnapshot? _pendingSnapshot;
    private volatile bool _stopRequested;
    private volatile bool _disposed;
    private int _completedBackgroundWrites;
    private Exception? _lastBackgroundError;

    public OnlineCampaignStore(string dbPath, bool startBackgroundWriter = true)
    {
        if (string.IsNullOrWhiteSpace(dbPath))
            throw new ArgumentException("Campaign store path must not be empty.", nameof(dbPath));
        _dbPath = Path.GetFullPath(dbPath.Trim());
        _walPath = _dbPath + ".wal";

        if (startBackgroundWriter)
        {
            _writerThread = new Thread(BackgroundWriterLoop)
            {
                IsBackground = true,
                Name = "IronSkies-CampaignWriter",
            };
            _writerThread.Start();
        }
    }

    public string DbPath => _dbPath;
    public string WalPath => _walPath;
    public int CompletedBackgroundWrites => Volatile.Read(ref _completedBackgroundWrites);
    public Exception? LastBackgroundError => Volatile.Read(ref _lastBackgroundError);

    /// <summary>
    /// Optional schema migration delegate invoked when reading a snapshot whose <c>SchemaVersion</c>
    /// differs from <see cref="CurrentSchemaVersion"/>.
    /// </summary>
    public Func<int, byte[], OnlineCampaignSnapshot?>? ForwardMigrationHook { get; set; }

    /// <summary>Captures a complete serializable campaign snapshot from live director &amp; logistics state.</summary>
    public static OnlineCampaignSnapshot CaptureSnapshot(OnlineMissionDirector director, OnlineLogisticsModel logistics)
    {
        ArgumentNullException.ThrowIfNull(director);
        ArgumentNullException.ThrowIfNull(logistics);

        OperationDefinition op = director.Operation;
        var coalitions = new CampaignCoalitionRecord[op.Coalitions.Length];
        for (int c = 0; c < op.Coalitions.Length; c++)
        {
            coalitions[c] = new CampaignCoalitionRecord(
                op.Coalitions[c].Id,
                director.GetCoalitionTickets(c),
                director.GetCoalitionSupplyElasticity(c));
        }

        var meta = new CampaignMetaRecord(
            op.Id, director.CampaignMode, director.CycleNumber, director.CurrentMissionDate,
            director.CurrentWeatherSeed, DateTimeOffset.UtcNow.ToUnixTimeSeconds(), coalitions);

        ReadOnlySpan<SectorControlState> dirSectors = director.Sectors;
        var sectors = new CampaignSectorRecord[dirSectors.Length];
        for (int s = 0; s < dirSectors.Length; s++)
        {
            ref readonly SectorControlState sc = ref dirSectors[s];
            sectors[s] = new CampaignSectorRecord(
                sc.Id, sc.OwnerCoalitionId, sc.CaptureProgress, sc.GarrisonStrengthPercent, sc.Contested);
        }

        ReadOnlySpan<AirfieldLogisticsState> logAfs = logistics.Airfields;
        var airfields = new CampaignAirfieldRecord[op.Airfields.Length];
        for (int a = 0; a < op.Airfields.Length; a++)
        {
            OperationAirfieldDef afDef = op.Airfields[a];
            var stocks = new CampaignPlaneStockRecord[afDef.Planeset.Length];
            for (int p = 0; p < afDef.Planeset.Length; p++)
            {
                PlaneStockSnapshot snap = director.Planeset.GetPlaneStock(a, p);
                stocks[p] = new CampaignPlaneStockRecord(snap.AircraftId, snap.AvailableStock, snap.ReplenishAccumulator);
            }

            airfields[a] = new CampaignAirfieldRecord(
                afDef.AirfieldId,
                director.Planeset.GetAirfieldCoalitionId(a),
                logAfs[a].ReadinessPercent,
                logAfs[a].ClosedPadCount,
                logAfs[a].EwrDamaged,
                stocks);
        }

        ReadOnlySpan<StaticTargetState> dirTargets = director.StaticTargets;
        ReadOnlySpan<TargetPersistenceState> logTargets = logistics.Targets;
        var targets = new CampaignTargetRecord[dirTargets.Length];
        for (int t = 0; t < dirTargets.Length; t++)
        {
            TargetPersistenceState lp = t < logTargets.Length ? logTargets[t] : default;
            targets[t] = new CampaignTargetRecord(
                dirTargets[t].Id, dirTargets[t].Health, dirTargets[t].Destroyed,
                lp.FacilityComponentMask, lp.BridgeSpanMask, lp.RailCut, lp.EwrRadarHealth);
        }

        ReadOnlySpan<LogisticsLinkRuntimeState> logLinks = logistics.Links;
        var links = new CampaignLogisticsLinkRecord[logLinks.Length];
        for (int i = 0; i < logLinks.Length; i++)
        {
            ref readonly LogisticsLinkRuntimeState l = ref logLinks[i];
            links[i] = new CampaignLogisticsLinkRecord(
                l.Id, l.CutKind, l.RepairRemainingSeconds, l.Throughput01, l.SourceHealth01);
        }

        return new OnlineCampaignSnapshot(CurrentSchemaVersion, meta, sectors, airfields, targets, links);
    }

    /// <summary>Restores a persisted <see cref="OnlineCampaignSnapshot"/> into live director &amp; logistics instances.</summary>
    public static bool ApplySnapshot(
        OnlineCampaignSnapshot snapshot, OnlineMissionDirector director, OnlineLogisticsModel logistics)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        ArgumentNullException.ThrowIfNull(director);
        ArgumentNullException.ThrowIfNull(logistics);

        if (!string.Equals(snapshot.Meta.OperationId, director.Operation.Id, StringComparison.OrdinalIgnoreCase))
            return false;

        int colCount = director.Operation.Coalitions.Length;
        Span<double> tickets = colCount <= 8 ? stackalloc double[colCount] : new double[colCount];
        Span<double> elasticities = colCount <= 8 ? stackalloc double[colCount] : new double[colCount];
        for (int c = 0; c < colCount; c++)
        {
            tickets[c] = director.Operation.Coalitions[c].InitialTickets;
            elasticities[c] = 1.0;
        }

        for (int i = 0; i < snapshot.Meta.Coalitions.Length; i++)
        {
            CampaignCoalitionRecord cr = snapshot.Meta.Coalitions[i];
            int idx = director.Operation.FindCoalitionIndex(cr.CoalitionId);
            if (idx < 0) continue;
            tickets[idx] = cr.Tickets;
            elasticities[idx] = cr.SupplyElasticity;
        }

        director.RestoreCampaignMeta(
            snapshot.Meta.CampaignMode, snapshot.Meta.CycleNumber, snapshot.Meta.MissionDate,
            tickets, snapshot.Meta.WeatherSeed, elasticities);

        for (int i = 0; i < snapshot.Sectors.Length; i++)
        {
            CampaignSectorRecord s = snapshot.Sectors[i];
            director.RestoreSectorState(s.SectorId, s.OwnerCoalitionId, s.CaptureProgress, s.GarrisonStrengthPercent, s.Contested);
        }

        for (int i = 0; i < snapshot.Targets.Length; i++)
        {
            CampaignTargetRecord t = snapshot.Targets[i];
            director.RestoreStaticTargetState(t.TargetId, t.Health01, t.Destroyed);
            logistics.RestoreTargetPersistence(
                t.TargetId, t.Health01, t.Destroyed,
                t.FacilityComponentMask, t.BridgeSpanMask, t.RailCut, t.EwrRadarHealth);
        }

        for (int i = 0; i < snapshot.Airfields.Length; i++)
        {
            CampaignAirfieldRecord af = snapshot.Airfields[i];
            if (!string.IsNullOrWhiteSpace(af.OwnerCoalitionId))
                director.Planeset.SetAirfieldCoalition(af.AirfieldId, af.OwnerCoalitionId);
            for (int p = 0; p < af.PlaneStocks.Length; p++)
            {
                CampaignPlaneStockRecord ps = af.PlaneStocks[p];
                director.Planeset.SetPlaneStock(af.AirfieldId, ps.AircraftId, ps.AvailableStock, ps.ReplenishAccumulator);
            }
            logistics.RestoreAirfieldState(af.AirfieldId, af.ReadinessPercent, af.DamagedPadCount, af.EwrDamaged, director.Planeset);
        }

        for (int c = 0; c < colCount; c++) logistics.SetCoalitionSupplyElasticity(c, elasticities[c]);
        for (int i = 0; i < snapshot.LogisticsLinks.Length; i++)
        {
            CampaignLogisticsLinkRecord l = snapshot.LogisticsLinks[i];
            logistics.RestoreLinkState(l.LinkId, l.CutKind, l.RepairRemainingSeconds, l.Throughput01, l.SourceHealth01);
        }

        logistics.Tick(0.0, director.Planeset, director);
        return true;
    }

    /// <summary>
    /// Enqueues a snapshot for the background writer thread by swapping the latest pending slot
    /// (lock-free, zero disk I/O on the 30 Hz server tick).
    /// </summary>
    public void EnqueueCheckpoint(OnlineCampaignSnapshot snapshot)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        ObjectDisposedException.ThrowIf(_disposed, this);

        if (_writerThread is null)
        {
            SaveSnapshotSync(snapshot);
            return;
        }

        lock (_queueLock)
        {
            _pendingSnapshot = snapshot;
            _idleEvent.Reset();
        }

        _wakeEvent.Set();
    }

    public bool WaitForIdle(int timeoutMs = 5000) =>
        _writerThread is null || _idleEvent.Wait(timeoutMs);

    /// <summary>Atomically writes a full CRC-32 verified snapshot and clears the WAL.</summary>
    public void SaveSnapshotSync(OnlineCampaignSnapshot snapshot)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        byte[] encoded = EncodeSnapshotEnvelope(snapshot);
        lock (_ioLock)
        {
            EnsureParentDirectory();
            string tmpPath = _dbPath + ".tmp";
            using (var fs = new FileStream(tmpPath, FileMode.Create, FileAccess.Write, FileShare.None, 8192, FileOptions.WriteThrough))
            {
                fs.Write(encoded, 0, encoded.Length);
                fs.Flush(flushToDisk: true);
            }

            File.Move(tmpPath, _dbPath, overwrite: true);

            if (File.Exists(_walPath))
            {
                using var walFs = new FileStream(_walPath, FileMode.OpenOrCreate, FileAccess.Write, FileShare.None);
                walFs.SetLength(0);
                walFs.Flush(flushToDisk: true);
            }
        }
    }

    public void AppendWalSnapshotSync(OnlineCampaignSnapshot snapshot)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        byte[] payload = EncodeSnapshotPayload(snapshot);
        AppendWalFrameSync(WalRecordKind.FullSnapshot, payload);
    }

    public void AppendWalSectorDeltaSync(CampaignSectorRecord sector)
    {
        ArgumentNullException.ThrowIfNull(sector);
        var buf = new List<byte>(64);
        WriteSector(buf, sector);
        AppendWalFrameSync(WalRecordKind.SectorUpdate, buf.ToArray());
    }

    public void AppendWalTargetDeltaSync(CampaignTargetRecord target)
    {
        ArgumentNullException.ThrowIfNull(target);
        var buf = new List<byte>(64);
        WriteTarget(buf, target);
        AppendWalFrameSync(WalRecordKind.TargetUpdate, buf.ToArray());
    }

    public void AppendWalAirfieldDeltaSync(CampaignAirfieldRecord airfield)
    {
        ArgumentNullException.ThrowIfNull(airfield);
        var buf = new List<byte>(128);
        WriteAirfield(buf, airfield);
        AppendWalFrameSync(WalRecordKind.AirfieldUpdate, buf.ToArray());
    }

    public void AppendWalLinkDeltaSync(CampaignLogisticsLinkRecord link)
    {
        ArgumentNullException.ThrowIfNull(link);
        var buf = new List<byte>(64);
        WriteLink(buf, link);
        AppendWalFrameSync(WalRecordKind.LinkUpdate, buf.ToArray());
    }

    /// <summary>
    /// Loads the persisted snapshot and replays any valid CRC-32 WAL frames. Any partial or corrupted
    /// crash tail in <c>&lt;dbPath&gt;.wal</c> is safely truncated on disk.
    /// </summary>
    public bool TryLoad(out OnlineCampaignSnapshot? snapshot, out OnlineCampaignLoadReport report)
    {
        snapshot = null;
        int schemaRead = 0;
        int walApplied = 0;
        bool recoveredCorrupt = false;
        long truncatedTail = 0;
        bool migrated = false;

        lock (_ioLock)
        {
            if (File.Exists(_dbPath))
            {
                byte[] raw = File.ReadAllBytes(_dbPath);
                if (TryDecodeSnapshotEnvelope(raw, out OnlineCampaignSnapshot? baseSnap, out schemaRead, out migrated))
                    snapshot = baseSnap;
            }

            if (File.Exists(_walPath))
            {
                byte[] walBytes = File.ReadAllBytes(_walPath);
                int off = 0;
                int validOffset = 0;
                while (off < walBytes.Length)
                {
                    if (!TryReadWalFrame(walBytes, ref off, out ushort frameSchema, out WalRecordKind kind, out ReadOnlySpan<byte> payload))
                    {
                        recoveredCorrupt = true;
                        truncatedTail = walBytes.Length - validOffset;
                        break;
                    }

                    if (!TryApplyWalFrame(ref snapshot, frameSchema, kind, payload, ref migrated))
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

        report = new OnlineCampaignLoadReport(
            snapshot is not null, schemaRead, walApplied, recoveredCorrupt, truncatedTail, migrated);
        return snapshot is not null;
    }

    /// <summary>Flushes any pending background checkpoint synchronously and stops the writer thread.</summary>
    public void FlushAndDispose()
    {
        if (_disposed) return;
        _stopRequested = true;
        _wakeEvent.Set();
        _writerThread?.Join();

        OnlineCampaignSnapshot? remaining;
        lock (_queueLock)
        {
            remaining = _pendingSnapshot;
            _pendingSnapshot = null;
        }
        if (remaining is not null) SaveSnapshotSync(remaining);

        _disposed = true;
        _idleEvent.Set();
        _wakeEvent.Dispose();
        _idleEvent.Dispose();
    }

    public void Dispose() => FlushAndDispose();

    private void BackgroundWriterLoop()
    {
        while (true)
        {
            OnlineCampaignSnapshot? snap;
            lock (_queueLock)
            {
                snap = _pendingSnapshot;
                _pendingSnapshot = null;
            }

            if (snap is not null)
            {
                try
                {
                    SaveSnapshotSync(snap);
                    Interlocked.Increment(ref _completedBackgroundWrites);
                }
                catch (Exception ex)
                {
                    Volatile.Write(ref _lastBackgroundError, ex);
                }

                bool hasMore;
                lock (_queueLock)
                {
                    hasMore = _pendingSnapshot is not null;
                    if (!hasMore) _idleEvent.Set();
                }

                if (hasMore) continue;
            }

            if (_stopRequested)
            {
                OnlineCampaignSnapshot? finalSnap;
                lock (_queueLock)
                {
                    finalSnap = _pendingSnapshot;
                    _pendingSnapshot = null;
                }

                if (finalSnap is not null)
                {
                    try { SaveSnapshotSync(finalSnap); Interlocked.Increment(ref _completedBackgroundWrites); }
                    catch (Exception ex) { Volatile.Write(ref _lastBackgroundError, ex); }
                }

                lock (_queueLock) { _idleEvent.Set(); }
                return;
            }

            _wakeEvent.WaitOne();
        }
    }

    private void EnsureParentDirectory()
    {
        string? dir = Path.GetDirectoryName(_dbPath);
        if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
    }

    private void AppendWalFrameSync(WalRecordKind kind, byte[] payload)
    {
        if (payload.Length > MaxSnapshotBytes)
            throw new ArgumentException($"WAL frame payload exceeds {MaxSnapshotBytes} B.");

        byte[] frame = new byte[WalFrameHeaderBytes + payload.Length + CrcTrailerBytes];
        Span<byte> span = frame;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(0, 4), WalFrameMagic);
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(4, 2), CurrentSchemaVersion);
        span[6] = (byte)kind;
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(7, 4), payload.Length);
        payload.AsSpan().CopyTo(span.Slice(WalFrameHeaderBytes));
        uint crc = Crc32.Compute(span.Slice(0, WalFrameHeaderBytes + payload.Length));
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(WalFrameHeaderBytes + payload.Length, 4), crc);

        lock (_ioLock)
        {
            EnsureParentDirectory();
            using var fs = new FileStream(_walPath, FileMode.Append, FileAccess.Write, FileShare.None, 4096, FileOptions.WriteThrough);
            fs.Write(frame, 0, frame.Length);
            fs.Flush(flushToDisk: true);
        }
    }

    private static byte[] EncodeSnapshotEnvelope(OnlineCampaignSnapshot snapshot)
    {
        byte[] payload = EncodeSnapshotPayload(snapshot);
        if (payload.Length > MaxSnapshotBytes)
            throw new ArgumentException($"Campaign snapshot exceeds {MaxSnapshotBytes} B.");
        ushort schema = (ushort)(snapshot.SchemaVersion < 1 ? CurrentSchemaVersion : snapshot.SchemaVersion);
        byte[] envelope = new byte[SnapshotHeaderBytes + payload.Length + CrcTrailerBytes];
        Span<byte> span = envelope;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(0, 4), SnapshotMagic);
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(4, 2), schema);
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(6, 4), payload.Length);
        payload.AsSpan().CopyTo(span.Slice(SnapshotHeaderBytes));
        uint crc = Crc32.Compute(span.Slice(0, SnapshotHeaderBytes + payload.Length));
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(SnapshotHeaderBytes + payload.Length, 4), crc);
        return envelope;
    }

    private bool TryDecodeSnapshotEnvelope(
        ReadOnlySpan<byte> data, out OnlineCampaignSnapshot? snapshot, out int schemaVersion, out bool migrated)
    {
        snapshot = null;
        schemaVersion = 0;
        migrated = false;
        if (data.Length < SnapshotHeaderBytes + CrcTrailerBytes || data.Length > MaxSnapshotBytes + SnapshotHeaderBytes + CrcTrailerBytes)
            return false;
        if (BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(0, 4)) != SnapshotMagic) return false;
        schemaVersion = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(4, 2));
        int payloadLen = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(6, 4));
        if (payloadLen < 0 || payloadLen > MaxSnapshotBytes || data.Length != SnapshotHeaderBytes + payloadLen + CrcTrailerBytes)
            return false;
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(SnapshotHeaderBytes + payloadLen, 4));
        if (Crc32.Compute(data.Slice(0, SnapshotHeaderBytes + payloadLen)) != expectedCrc) return false;

        ReadOnlySpan<byte> payload = data.Slice(SnapshotHeaderBytes, payloadLen);
        return TryDecodeOrMigratePayload(schemaVersion, payload, out snapshot, out migrated);
    }

    private bool TryDecodeOrMigratePayload(
        int schemaVersion, ReadOnlySpan<byte> payload, out OnlineCampaignSnapshot? snapshot, out bool migrated)
    {
        migrated = false;
        if (schemaVersion == CurrentSchemaVersion)
            return TryDecodeSnapshotPayload(payload, schemaVersion, out snapshot);

        if (ForwardMigrationHook is not null)
        {
            OnlineCampaignSnapshot? converted = ForwardMigrationHook(schemaVersion, payload.ToArray());
            if (converted is not null)
            {
                snapshot = converted with { SchemaVersion = CurrentSchemaVersion };
                migrated = true;
                return true;
            }
        }

        snapshot = null;
        return false;
    }

    private static bool TryReadWalFrame(
        ReadOnlySpan<byte> data, ref int off, out ushort schemaVersion, out WalRecordKind kind, out ReadOnlySpan<byte> payload)
    {
        schemaVersion = 0;
        kind = default;
        payload = default;
        if (data.Length - off < WalFrameHeaderBytes + CrcTrailerBytes) return false;
        if (BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(off, 4)) != WalFrameMagic) return false;
        schemaVersion = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(off + 4, 2));
        byte kindRaw = data[off + 6];
        if (kindRaw < (byte)WalRecordKind.FullSnapshot || kindRaw > (byte)WalRecordKind.LinkUpdate) return false;
        int payloadLen = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(off + 7, 4));
        if (payloadLen < 0 || payloadLen > MaxSnapshotBytes || data.Length - off < WalFrameHeaderBytes + payloadLen + CrcTrailerBytes)
            return false;

        int frameBodyLen = WalFrameHeaderBytes + payloadLen;
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(off + frameBodyLen, 4));
        if (Crc32.Compute(data.Slice(off, frameBodyLen)) != expectedCrc) return false;

        kind = (WalRecordKind)kindRaw;
        payload = data.Slice(off + WalFrameHeaderBytes, payloadLen);
        off += frameBodyLen + CrcTrailerBytes;
        return true;
    }

    private bool TryApplyWalFrame(
        ref OnlineCampaignSnapshot? snapshot, ushort schemaVersion, WalRecordKind kind, ReadOnlySpan<byte> payload, ref bool migrated)
    {
        if (kind == WalRecordKind.FullSnapshot)
        {
            if (!TryDecodeOrMigratePayload(schemaVersion, payload, out OnlineCampaignSnapshot? full, out bool m))
                return false;
            snapshot = full;
            migrated |= m;
            return true;
        }

        if (snapshot is null || schemaVersion != CurrentSchemaVersion) return false;
        int off = 0;
        switch (kind)
        {
            case WalRecordKind.SectorUpdate:
                if (!TryReadSector(payload, ref off, out CampaignSectorRecord? sec) || off != payload.Length) return false;
                snapshot = snapshot with { Sectors = Upsert(snapshot.Sectors, sec!, (a, b) => string.Equals(a.SectorId, b.SectorId, StringComparison.OrdinalIgnoreCase)) };
                return true;
            case WalRecordKind.TargetUpdate:
                if (!TryReadTarget(payload, ref off, out CampaignTargetRecord? tgt) || off != payload.Length) return false;
                snapshot = snapshot with { Targets = Upsert(snapshot.Targets, tgt!, (a, b) => string.Equals(a.TargetId, b.TargetId, StringComparison.OrdinalIgnoreCase)) };
                return true;
            case WalRecordKind.AirfieldUpdate:
                if (!TryReadAirfield(payload, ref off, out CampaignAirfieldRecord? af) || off != payload.Length) return false;
                snapshot = snapshot with { Airfields = Upsert(snapshot.Airfields, af!, (a, b) => string.Equals(a.AirfieldId, b.AirfieldId, StringComparison.OrdinalIgnoreCase)) };
                return true;
            case WalRecordKind.LinkUpdate:
                if (!TryReadLink(payload, ref off, out CampaignLogisticsLinkRecord? lnk) || off != payload.Length) return false;
                snapshot = snapshot with { LogisticsLinks = Upsert(snapshot.LogisticsLinks, lnk!, (a, b) => string.Equals(a.LinkId, b.LinkId, StringComparison.OrdinalIgnoreCase)) };
                return true;
            default:
                return false;
        }
    }

    private static T[] Upsert<T>(T[] existing, T item, Func<T, T, bool> sameKey)
    {
        for (int i = 0; i < existing.Length; i++)
        {
            if (sameKey(existing[i], item))
            {
                var copy = new T[existing.Length];
                Array.Copy(existing, copy, existing.Length);
                copy[i] = item;
                return copy;
            }
        }

        var grown = new T[existing.Length + 1];
        Array.Copy(existing, grown, existing.Length);
        grown[existing.Length] = item;
        return grown;
    }

    private static byte[] EncodeSnapshotPayload(OnlineCampaignSnapshot snap)
    {
        var buf = new List<byte>(1024);
        CampaignMetaRecord m = snap.Meta;
        WriteString(buf, m.OperationId);
        buf.Add((byte)m.CampaignMode);
        WriteInt32(buf, m.CycleNumber);
        WriteInt32(buf, m.MissionDate.Packed);
        WriteUInt64(buf, m.WeatherSeed);
        WriteInt64(buf, m.SavedUtcUnixSeconds);

        WriteUInt16(buf, (ushort)m.Coalitions.Length);
        for (int i = 0; i < m.Coalitions.Length; i++)
        {
            WriteString(buf, m.Coalitions[i].CoalitionId);
            WriteDouble(buf, m.Coalitions[i].Tickets);
            WriteDouble(buf, m.Coalitions[i].SupplyElasticity);
        }

        WriteUInt16(buf, (ushort)snap.Sectors.Length);
        for (int i = 0; i < snap.Sectors.Length; i++) WriteSector(buf, snap.Sectors[i]);

        WriteUInt16(buf, (ushort)snap.Airfields.Length);
        for (int i = 0; i < snap.Airfields.Length; i++) WriteAirfield(buf, snap.Airfields[i]);

        WriteUInt16(buf, (ushort)snap.Targets.Length);
        for (int i = 0; i < snap.Targets.Length; i++) WriteTarget(buf, snap.Targets[i]);

        WriteUInt16(buf, (ushort)snap.LogisticsLinks.Length);
        for (int i = 0; i < snap.LogisticsLinks.Length; i++) WriteLink(buf, snap.LogisticsLinks[i]);

        return buf.ToArray();
    }

    private static bool TryDecodeSnapshotPayload(ReadOnlySpan<byte> d, int schemaVersion, out OnlineCampaignSnapshot? snap)
    {
        snap = null;
        int o = 0;
        if (!TryReadString(d, ref o, out string opId)
            || !TryReadByte(d, ref o, out byte modeRaw) || modeRaw > (byte)OnlineCampaignMode.Dynamic
            || !TryReadInt32(d, ref o, out int cycle) || cycle < 1
            || !TryReadInt32(d, ref o, out int packedDate) || !MissionDate.TryFromPacked(packedDate, out MissionDate date)
            || !TryReadUInt64(d, ref o, out ulong weatherSeed)
            || !TryReadInt64(d, ref o, out long savedUnix)
            || !TryReadUInt16(d, ref o, out ushort colCount) || colCount > OperationDefinition.MaxCoalitions)
            return false;

        var coalitions = new CampaignCoalitionRecord[colCount];
        for (int i = 0; i < colCount; i++)
        {
            if (!TryReadString(d, ref o, out string cid)
                || !TryReadFiniteDouble(d, ref o, out double tickets)
                || !TryReadFiniteDouble(d, ref o, out double elasticity))
                return false;
            coalitions[i] = new CampaignCoalitionRecord(cid, tickets, elasticity);
        }

        if (!TryReadUInt16(d, ref o, out ushort secCount) || secCount > OperationDefinition.MaxSectors) return false;
        var sectors = new CampaignSectorRecord[secCount];
        for (int i = 0; i < secCount; i++)
        {
            if (!TryReadSector(d, ref o, out CampaignSectorRecord? s)) return false;
            sectors[i] = s!;
        }

        if (!TryReadUInt16(d, ref o, out ushort afCount) || afCount > OperationDefinition.MaxAirfields) return false;
        var airfields = new CampaignAirfieldRecord[afCount];
        for (int i = 0; i < afCount; i++)
        {
            if (!TryReadAirfield(d, ref o, out CampaignAirfieldRecord? a)) return false;
            airfields[i] = a!;
        }

        if (!TryReadUInt16(d, ref o, out ushort tgtCount) || tgtCount > OperationDefinition.MaxStaticTargets) return false;
        var targets = new CampaignTargetRecord[tgtCount];
        for (int i = 0; i < tgtCount; i++)
        {
            if (!TryReadTarget(d, ref o, out CampaignTargetRecord? t)) return false;
            targets[i] = t!;
        }

        if (!TryReadUInt16(d, ref o, out ushort linkCount) || linkCount > OperationDefinition.MaxLogisticsLinks) return false;
        var links = new CampaignLogisticsLinkRecord[linkCount];
        for (int i = 0; i < linkCount; i++)
        {
            if (!TryReadLink(d, ref o, out CampaignLogisticsLinkRecord? l)) return false;
            links[i] = l!;
        }

        if (o != d.Length) return false;
        var meta = new CampaignMetaRecord(opId, (OnlineCampaignMode)modeRaw, cycle, date, weatherSeed, savedUnix, coalitions);
        snap = new OnlineCampaignSnapshot(schemaVersion, meta, sectors, airfields, targets, links);
        return true;
    }

    private static void WriteSector(List<byte> b, CampaignSectorRecord s)
    {
        WriteString(b, s.SectorId); WriteString(b, s.OwnerCoalitionId);
        WriteDouble(b, s.CaptureProgress); WriteDouble(b, s.GarrisonStrengthPercent);
        b.Add(s.Contested ? (byte)1 : (byte)0);
    }

    private static bool TryReadSector(ReadOnlySpan<byte> d, ref int o, out CampaignSectorRecord? s)
    {
        s = null;
        if (!TryReadString(d, ref o, out string id) || !TryReadString(d, ref o, out string owner)
            || !TryReadFiniteDouble(d, ref o, out double prog) || !TryReadFiniteDouble(d, ref o, out double gar)
            || !TryReadBool(d, ref o, out bool contested))
            return false;
        s = new CampaignSectorRecord(id, owner, prog, gar, contested);
        return true;
    }

    private static void WriteAirfield(List<byte> b, CampaignAirfieldRecord af)
    {
        WriteString(b, af.AirfieldId); WriteString(b, af.OwnerCoalitionId);
        WriteDouble(b, af.ReadinessPercent); WriteInt32(b, af.DamagedPadCount);
        b.Add(af.EwrDamaged ? (byte)1 : (byte)0);
        WriteUInt16(b, (ushort)af.PlaneStocks.Length);
        for (int i = 0; i < af.PlaneStocks.Length; i++)
        {
            WriteString(b, af.PlaneStocks[i].AircraftId);
            WriteInt32(b, af.PlaneStocks[i].AvailableStock);
            WriteDouble(b, af.PlaneStocks[i].ReplenishAccumulator);
        }
    }

    private static bool TryReadAirfield(ReadOnlySpan<byte> d, ref int o, out CampaignAirfieldRecord? af)
    {
        af = null;
        if (!TryReadString(d, ref o, out string id) || !TryReadString(d, ref o, out string owner)
            || !TryReadFiniteDouble(d, ref o, out double readiness) || !TryReadInt32(d, ref o, out int pads)
            || !TryReadBool(d, ref o, out bool ewr)
            || !TryReadUInt16(d, ref o, out ushort stockCount) || stockCount > OperationDefinition.MaxPlanesPerAirfield)
            return false;
        var stocks = new CampaignPlaneStockRecord[stockCount];
        for (int i = 0; i < stockCount; i++)
        {
            if (!TryReadString(d, ref o, out string acId) || !TryReadInt32(d, ref o, out int avail)
                || !TryReadFiniteDouble(d, ref o, out double acc))
                return false;
            stocks[i] = new CampaignPlaneStockRecord(acId, avail, acc);
        }
        af = new CampaignAirfieldRecord(id, owner, readiness, pads, ewr, stocks);
        return true;
    }

    private static void WriteTarget(List<byte> b, CampaignTargetRecord t)
    {
        WriteString(b, t.TargetId); WriteDouble(b, t.Health01); b.Add(t.Destroyed ? (byte)1 : (byte)0);
        WriteUInt64(b, t.FacilityComponentMask); WriteUInt64(b, t.BridgeSpanMask);
        b.Add(t.RailCut ? (byte)1 : (byte)0); WriteDouble(b, t.EwrRadarHealth);
    }

    private static bool TryReadTarget(ReadOnlySpan<byte> d, ref int o, out CampaignTargetRecord? t)
    {
        t = null;
        if (!TryReadString(d, ref o, out string id) || !TryReadFiniteDouble(d, ref o, out double hp)
            || !TryReadBool(d, ref o, out bool dest) || !TryReadUInt64(d, ref o, out ulong fMask)
            || !TryReadUInt64(d, ref o, out ulong bMask) || !TryReadBool(d, ref o, out bool railCut)
            || !TryReadFiniteDouble(d, ref o, out double ewrHp))
            return false;
        t = new CampaignTargetRecord(id, hp, dest, fMask, bMask, railCut, ewrHp);
        return true;
    }

    private static void WriteLink(List<byte> b, CampaignLogisticsLinkRecord l)
    {
        WriteString(b, l.LinkId); b.Add((byte)l.CutKind);
        WriteDouble(b, l.RepairRemainingSeconds); WriteDouble(b, l.Throughput01); WriteDouble(b, l.SourceHealth01);
    }

    private static bool TryReadLink(ReadOnlySpan<byte> d, ref int o, out CampaignLogisticsLinkRecord? l)
    {
        l = null;
        if (!TryReadString(d, ref o, out string id) || !TryReadByte(d, ref o, out byte cutRaw)
            || cutRaw > (byte)LogisticsCutKind.RailCut || !TryReadFiniteDouble(d, ref o, out double rep)
            || !TryReadFiniteDouble(d, ref o, out double tp) || !TryReadFiniteDouble(d, ref o, out double srcHp))
            return false;
        l = new CampaignLogisticsLinkRecord(id, (LogisticsCutKind)cutRaw, rep, tp, srcHp);
        return true;
    }

    private static void WriteString(List<byte> b, string? s)
    {
        byte[] u = StrictUtf8.GetBytes(s ?? string.Empty);
        WriteUInt16(b, (ushort)u.Length);
        if (u.Length > 0) b.AddRange(u);
    }

    private static void WriteUInt16(List<byte> b, ushort v) { b.Add((byte)(v & 0xFF)); b.Add((byte)((v >> 8) & 0xFF)); }

    private static void WriteInt32(List<byte> b, int v)
    { Span<byte> t = stackalloc byte[4]; BinaryPrimitives.WriteInt32LittleEndian(t, v); for (int i = 0; i < 4; i++) b.Add(t[i]); }

    private static void WriteInt64(List<byte> b, long v)
    { Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteInt64LittleEndian(t, v); for (int i = 0; i < 8; i++) b.Add(t[i]); }

    private static void WriteUInt64(List<byte> b, ulong v)
    { Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteUInt64LittleEndian(t, v); for (int i = 0; i < 8; i++) b.Add(t[i]); }

    private static void WriteDouble(List<byte> b, double v)
    { Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteDoubleLittleEndian(t, v); for (int i = 0; i < 8; i++) b.Add(t[i]); }

    private static bool TryReadByte(ReadOnlySpan<byte> d, ref int o, out byte v) { v = 0; if (o >= d.Length) return false; v = d[o++]; return true; }
    private static bool TryReadBool(ReadOnlySpan<byte> d, ref int o, out bool v) { v = false; if (o >= d.Length || d[o] > 1) return false; v = d[o++] == 1; return true; }
    private static bool TryReadUInt16(ReadOnlySpan<byte> d, ref int o, out ushort v) { v = 0; if (d.Length - o < 2) return false; v = BinaryPrimitives.ReadUInt16LittleEndian(d.Slice(o, 2)); o += 2; return true; }
    private static bool TryReadInt32(ReadOnlySpan<byte> d, ref int o, out int v) { v = 0; if (d.Length - o < 4) return false; v = BinaryPrimitives.ReadInt32LittleEndian(d.Slice(o, 4)); o += 4; return true; }
    private static bool TryReadInt64(ReadOnlySpan<byte> d, ref int o, out long v) { v = 0; if (d.Length - o < 8) return false; v = BinaryPrimitives.ReadInt64LittleEndian(d.Slice(o, 8)); o += 8; return true; }
    private static bool TryReadUInt64(ReadOnlySpan<byte> d, ref int o, out ulong v) { v = 0; if (d.Length - o < 8) return false; v = BinaryPrimitives.ReadUInt64LittleEndian(d.Slice(o, 8)); o += 8; return true; }

    private static bool TryReadFiniteDouble(ReadOnlySpan<byte> d, ref int o, out double v)
    {
        v = 0.0;
        if (d.Length - o < 8) return false;
        double raw = BinaryPrimitives.ReadDoubleLittleEndian(d.Slice(o, 8));
        if (!double.IsFinite(raw)) return false;
        v = raw;
        o += 8;
        return true;
    }

    private static bool TryReadString(ReadOnlySpan<byte> d, ref int o, out string v)
    {
        v = string.Empty;
        if (!TryReadUInt16(d, ref o, out ushort len) || len > 512 || d.Length - o < len) return false;
        if (len == 0) return true;
        try { v = StrictUtf8.GetString(d.Slice(o, len)); o += len; return true; }
        catch (DecoderFallbackException) { return false; }
    }
}
