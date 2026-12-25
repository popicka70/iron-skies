using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Runtime session-persistence host bridging <see cref="SessionWorldStore"/>,
/// <see cref="WorldDestructionState"/>, weather presets, and celestial time-of-day
/// for both single-player (<c>Main</c>) and authoritative multiplayer (<c>NetworkServer</c>).
/// </summary>
internal sealed class SessionPersistenceHost : IDisposable
{
    private const double JournalFlushIntervalSeconds = 1.0;
    private const double CheckpointIntervalSeconds = 30.0;

    private readonly SessionWorldStore _store;
    private readonly SessionWorldSnapshot _world;
    private readonly DeltaJournalReplayResult _replayResult;
    private readonly bool _hadExistingSession;

    private WorldDestructionState? _attachedDestruction;
    private Func<uint>? _tickProvider;
    private WeatherPreset? _activeWeather;
    private bool _hasTimeOfDay;
    private double _initialUtcHours = 12.0;
    private int _initialDayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear;
    private double _lastLoggedElapsedSec;

    private bool _journalDirty;
    private double _flushTimer;
    private double _checkpointTimer;
    private bool _closed;

    private SessionPersistenceHost(
        SessionWorldStore store,
        SessionWorldSnapshot world,
        DeltaJournalReplayResult replayResult,
        bool hadExistingSession)
    {
        _store = store;
        _world = world;
        _replayResult = replayResult;
        _hadExistingSession = hadExistingSession;
        _hasTimeOfDay = world.Metadata.HasTimeOfDay;
        _initialUtcHours = world.Metadata.UtcHours;
        _initialDayOfYear = world.Metadata.DayOfYear;
    }

    public SessionWorldStore Store => _store;
    public SessionWorldSnapshot World => _world;
    public bool HadExistingSession => _hadExistingSession;
    public bool HasTimeOfDay => _hasTimeOfDay;
    public double InitialUtcHours => _initialUtcHours;
    public int InitialDayOfYear => _initialDayOfYear;

    public static SessionPersistenceHost Open(
        string sessionDbDir,
        string sessionId,
        string theatreId,
        string? restoreFromDir = null,
        int destructionMaxTrackedPerCell = WorldDestructionState.DefaultMaxTrackedPerCell,
        DestructionConfig? destructionConfig = null)
    {
        if (!string.IsNullOrWhiteSpace(restoreFromDir))
        {
            SessionWorldStore.RestoreFrom(restoreFromDir, sessionDbDir);
            GD.Print($"[session-db] restored backup from '{restoreFromDir}' into '{sessionDbDir}'");
        }

        var store = new SessionWorldStore(sessionDbDir);
        bool hadExisting = store.HasManifest;
        SessionWorldSnapshot world = store.LoadOrCreateWorld(
            sessionId,
            theatreId,
            out DeltaJournalReplayResult replay,
            destructionMaxTrackedPerCell,
            destructionConfig);

        if (replay.TruncatedTailBytes > 0)
        {
            GD.PushWarning(
                $"[session-db] repaired {replay.TruncatedTailBytes} truncated tail bytes in deltas.wal " +
                $"(replayed={replay.RecordsReplayed} lastSeq={replay.LastSeq})");
        }

        GD.Print(FormattableString.Invariant(
            $"[session-db] opened dir={store.RootDirectory} existing={hadExisting} session={world.Metadata.SessionId} theatre={world.Metadata.TheatreId} replayed={replay.RecordsReplayed} seq={world.Metadata.JournalLatestSeq} cells={world.Destruction.ActiveCellCount} landmarks={world.Destruction.TrackedLandmarkCount} items={world.PlacedItems.Count} airfields={world.Airfields.Count} sorties={world.Sorties.Count} stateHash={world.ComputeStateHash():X16}"));

        return new SessionPersistenceHost(store, world, replay, hadExisting);
    }

    public void ResolveWeather(
        WeatherLibrary library,
        Func<string, string?> readOption,
        (double LatDeg, double LonDeg) place,
        out WeatherPreset resolvedPreset,
        out ulong resolvedSeed)
    {
        bool explicitWeatherCli =
            readOption("--weather") is not null
            || readOption("--weather-situation") is not null
            || Array.IndexOf(OS.GetCmdlineUserArgs(), "--weather-dynamic") >= 0
            || readOption("--wind") is not null
            || readOption("--turbulence") is not null
            || readOption("--visibility") is not null
            || readOption("--season") is not null;

        if (!explicitWeatherCli && _hadExistingSession)
        {
            if (_world.RestoredWeatherPreset is not null)
            {
                resolvedPreset = _world.RestoredWeatherPreset;
                resolvedSeed = _world.Metadata.WeatherSeed;
                _activeWeather = resolvedPreset;
                GD.Print(FormattableString.Invariant(
                    $"[session-db] restored weather preset={resolvedPreset.Name} seed=0x{resolvedSeed:X16} regions={resolvedPreset.Regions.Count}"));
                return;
            }

            if (!string.IsNullOrWhiteSpace(_world.Metadata.WeatherPresetId)
                && library.TryResolve(_world.Metadata.WeatherPresetId, out WeatherPreset fromLib))
            {
                resolvedPreset = fromLib;
                resolvedSeed = _world.Metadata.WeatherSeed;
                _activeWeather = resolvedPreset;
                GD.Print(FormattableString.Invariant(
                    $"[session-db] restored weather preset={resolvedPreset.Name} seed=0x{resolvedSeed:X16} (library)"));
                return;
            }
        }

        string name = readOption("--weather") ?? LaunchConfig.Weather;
        ulong freshSeed = WeatherSeed.DefaultSessionSeed;
        if (WeatherSituations.TryMake(readOption, place, out WeatherPreset preset, out ulong cloudSeed, library))
        {
            freshSeed = cloudSeed;
        }
        else if (!library.TryResolve(name, out preset))
        {
            GD.PushError($"Unknown weather preset '{name}'; using calm");
            preset = library.Default;
        }

        resolvedPreset = WeatherPresetDiscovery.ApplyCliOverrides(preset, readOption);
        resolvedSeed = _hadExistingSession && !explicitWeatherCli
            ? _world.Metadata.WeatherSeed
            : freshSeed;
        _activeWeather = resolvedPreset;

        _store.RecordWeatherAndTime(
            _world,
            resolvedPreset,
            resolvedSeed,
            _hasTimeOfDay,
            _initialUtcHours,
            _initialDayOfYear,
            tick: 0);
    }

    public void ResolveTimeOfDay(
        double? cliUtcHours,
        int? cliDayOfYear,
        out double? resolvedUtcHours,
        out int resolvedDayOfYear)
    {
        if (cliUtcHours.HasValue)
        {
            _hasTimeOfDay = true;
            _initialUtcHours = SessionWorldMetadata.SanitizeUtcHours(cliUtcHours.Value);
        }
        else if (_hadExistingSession && _world.Metadata.HasTimeOfDay)
        {
            _hasTimeOfDay = true;
            _initialUtcHours = _world.Metadata.UtcHours;
        }

        if (cliDayOfYear.HasValue)
        {
            _initialDayOfYear = SessionWorldMetadata.SanitizeDayOfYear(cliDayOfYear.Value);
        }
        else if (_hadExistingSession)
        {
            _initialDayOfYear = _world.Metadata.DayOfYear;
        }

        resolvedUtcHours = _hasTimeOfDay ? _initialUtcHours : null;
        resolvedDayOfYear = _initialDayOfYear;

        if (cliUtcHours.HasValue || cliDayOfYear.HasValue)
        {
            _world.Metadata.HasTimeOfDay = _hasTimeOfDay;
            _world.Metadata.UtcHours = _initialUtcHours;
            _world.Metadata.DayOfYear = _initialDayOfYear;
            if (_activeWeather is not null)
            {
                _store.RecordWeatherAndTime(
                    _world,
                    _activeWeather,
                    _world.Metadata.WeatherSeed,
                    _hasTimeOfDay,
                    _initialUtcHours,
                    _initialDayOfYear,
                    tick: 0);
            }
            else
            {
                _store.SaveMetadata(_world.Metadata);
            }
        }
        else if (_hasTimeOfDay)
        {
            GD.Print(FormattableString.Invariant(
                $"[session-db] restored timeOfDay={_initialUtcHours:F4}h dayOfYear={_initialDayOfYear}"));
        }
    }

    public void AttachDestructionState(WorldDestructionState target, Func<uint> tickProvider)
    {
        ArgumentNullException.ThrowIfNull(target);
        ArgumentNullException.ThrowIfNull(tickProvider);

        if (_attachedDestruction is not null)
        {
            DetachDestructionHandlers(_attachedDestruction);
        }

        _tickProvider = tickProvider;
        _attachedDestruction = target;

        if (!ReferenceEquals(target, _world.Destruction))
        {
            byte[] bytes = SessionSnapshotCodec.EncodeDestructionSnapshot(_world.Destruction);
            SessionSnapshotCodec.TryDecodeDestructionSnapshot(bytes, target);
        }

        target.BuildingMutated += OnBuildingMutated;
        target.RazedSectorMutated += OnRazedSectorMutated;
        target.LandmarkMutated += OnLandmarkMutated;
    }

    public void RecordPlacedItem(PlacedWorldItem item, uint tick)
    {
        if (_closed) return;
        _store.RecordPlacedItem(_world, item, tick);
        _journalDirty = true;
    }

    public void RemovePlacedItem(ulong itemId, uint tick)
    {
        if (_closed) return;
        _store.RemovePlacedItem(_world, itemId, tick);
        _journalDirty = true;
    }

    public void RecordAirfieldState(AirfieldSessionState state, uint tick)
    {
        if (_closed) return;
        _store.RecordAirfieldState(_world, state, tick);
        _journalDirty = true;
    }

    public void RecordSortie(SortieRecord sortie, uint tick)
    {
        if (_closed) return;
        _store.RecordSortie(_world, sortie, tick);
        _journalDirty = true;
    }

    public void ApplySmokeMutations(WorldDestructionState destructionState, uint tick)
    {
        destructionState.ApplyBuildingDamage(new BuildingDamageRequest
        {
            CellX = 7,
            CellY = 131,
            CanonicalId = 4201UL << 3,
            LocalEastM = 400.0,
            LocalNorthM = 600.0,
            ArchetypeIndex = 1,
            BlastDamage = 550.0,
            BreachVariant = 2,
            Tick = tick,
        });
        destructionState.ApplyLandmarkDamage(
            StructureIdentity.LandmarkKeyBase | 0x00A1B2C3UL,
            "church",
            blastDamage: 1600.0,
            breachVariant: 1,
            tick: tick);
        RecordPlacedItem(new PlacedWorldItem
        {
            ItemId = 9001UL,
            Kind = "beacon",
            Label = "Smoke Beacon Alpha",
            EastM = 512.25,
            NorthM = -256.5,
            AltitudeM = 45.0,
            YawDeg = 135.0,
            OwnerId = 1,
            CreatedTick = tick,
            Flags = 1,
        }, tick);
        RecordAirfieldState(new AirfieldSessionState
        {
            AirfieldId = "normandy-airfield",
            FuelStockKg = 12500.0,
            MunitionsStockKg = 4800.0,
            ReadinessPercent = 92,
            ActiveSorties = 1,
            CompletedSorties = 3,
        }, tick);
        RecordSortie(new SortieRecord
        {
            SortieId = 1001UL,
            PlayerId = 1,
            Callsign = "Smoke-1",
            AircraftId = "spitfire-mk9",
            AirfieldId = "normandy-airfield",
            StartTick = tick,
            EndTick = tick + 120,
            Status = SortieStatus.Landed,
        }, tick);
        _store.Journal.Flush();
    }

    public void Tick(double delta, uint currentTick, double elapsedSimSeconds)
    {
        if (_closed) return;
        _lastLoggedElapsedSec = elapsedSimSeconds;

        _flushTimer += delta;
        if (_journalDirty && _flushTimer >= JournalFlushIntervalSeconds)
        {
            _flushTimer = 0.0;
            _store.Journal.Flush();
            _journalDirty = false;
        }

        _checkpointTimer += delta;
        if (_checkpointTimer >= CheckpointIntervalSeconds)
        {
            _checkpointTimer = 0.0;
            SaveSnapshot(elapsedSimSeconds, currentTick);
        }
    }

    public void FlushAndClose(double elapsedSimSeconds, uint currentTick, string? backupDestination = null)
    {
        if (_closed) return;
        _closed = true;

        if (_attachedDestruction is not null)
        {
            DetachDestructionHandlers(_attachedDestruction);
        }

        double effectiveElapsed = elapsedSimSeconds > _lastLoggedElapsedSec
            ? elapsedSimSeconds
            : _lastLoggedElapsedSec;
        SaveSnapshot(effectiveElapsed, currentTick);

        if (!string.IsNullOrWhiteSpace(backupDestination))
        {
            BackupManifest manifest = _store.BackupTo(backupDestination);
            GD.Print(FormattableString.Invariant(
                $"[session-db] backup written dest={backupDestination} files={manifest.Files.Count}"));
        }

        GD.Print(FormattableString.Invariant(
            $"[session-db] saved dir={_store.RootDirectory} seq={_world.Metadata.JournalLatestSeq} cells={_world.Destruction.ActiveCellCount} landmarks={_world.Destruction.TrackedLandmarkCount} items={_world.PlacedItems.Count} airfields={_world.Airfields.Count} sorties={_world.Sorties.Count} weather={_world.Metadata.WeatherPresetId} hasTime={_world.Metadata.HasTimeOfDay} utc={_world.Metadata.UtcHours:F6} day={_world.Metadata.DayOfYear} destructionHash={_world.Destruction.StateHash():X16} wireHash={_world.Destruction.WireStateHash():X16} stateHash={_world.ComputeStateHash():X16}"));

        _store.Dispose();
    }

    private void SaveSnapshot(double elapsedSimSeconds, uint currentTick)
    {
        if (_attachedDestruction is not null && !ReferenceEquals(_attachedDestruction, _world.Destruction))
        {
            byte[] bytes = SessionSnapshotCodec.EncodeDestructionSnapshot(_attachedDestruction);
            SessionSnapshotCodec.TryDecodeDestructionSnapshot(bytes, _world.Destruction);
        }

        if (_hasTimeOfDay)
        {
            (double utc, int day) = SessionWorldMetadata.AdvanceCelestialTime(
                _initialUtcHours, _initialDayOfYear, elapsedSimSeconds);
            _world.Metadata.HasTimeOfDay = true;
            _world.Metadata.UtcHours = utc;
            _world.Metadata.DayOfYear = day;
        }

        _store.SaveCheckpoint(_world, _activeWeather, currentTick);
        _journalDirty = false;
    }

    private void OnBuildingMutated(
        int cellX,
        int cellY,
        ulong canonicalId,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        byte subSector,
        uint revision,
        uint fireStartTick)
    {
        if (_closed) return;
        uint tick = _tickProvider?.Invoke() ?? 0u;
        _store.Journal.AppendBuildingDamage(
            tick, cellX, cellY, canonicalId, hp, maxHp, flags, subSector, revision, fireStartTick);
        _journalDirty = true;
    }

    private void OnRazedSectorMutated(int cellX, int cellY, uint revision, in RazedSectorMask razedMask)
    {
        if (_closed) return;
        uint tick = _tickProvider?.Invoke() ?? 0u;
        _store.Journal.AppendRazedSector(tick, cellX, cellY, revision, in razedMask);
        _journalDirty = true;
    }

    private void OnLandmarkMutated(
        ulong landmarkKey,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        uint landmarkRevision,
        uint fireStartTick)
    {
        if (_closed) return;
        uint tick = _tickProvider?.Invoke() ?? 0u;
        _store.Journal.AppendLandmarkDamage(
            tick, landmarkKey, hp, maxHp, flags, landmarkRevision, fireStartTick);
        _journalDirty = true;
    }

    private void DetachDestructionHandlers(WorldDestructionState target)
    {
        target.BuildingMutated -= OnBuildingMutated;
        target.RazedSectorMutated -= OnRazedSectorMutated;
        target.LandmarkMutated -= OnLandmarkMutated;
    }

    public void Dispose()
    {
        FlushAndClose(_lastLoggedElapsedSec, _tickProvider?.Invoke() ?? 0u);
    }
}
