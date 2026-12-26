using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Online;

/// <summary>Structured reason returned when a transport airfield resupply completion is rejected.</summary>
public enum TransportResupplyRejectReason : byte
{
    None = 0,
    NotTransportAircraft = 1,
    NotCargoLoadout = 2,
    LandingNotVerified = 3,
    UnknownAirfield = 4,
    WrongCoalition = 5,
    AirfieldAlreadyFull = 6,
}

/// <summary>Outcome returned by <see cref="OnlineTransportModel.TryCompleteAirfieldResupply"/>.</summary>
public readonly record struct AirfieldResupplyResult(
    bool Succeeded,
    TransportResupplyRejectReason RejectReason,
    string AirfieldId,
    double ReadinessBefore,
    double ReadinessAfter,
    int PadsReopened,
    bool EwrRepaired,
    int ScarcePlanesReplenished,
    int ScoreAwarded);

/// <summary>Structured reason returned when a paratroop stick drop fails drop-envelope or sector validation.</summary>
public enum ParatroopDropRejectReason : byte
{
    None = 0,
    NotTransportAircraft = 1,
    NotParatroopLoadout = 2,
    InvalidCoalition = 3,
    AltitudeTooLow = 4,
    AltitudeTooHigh = 5,
    AirspeedTooHigh = 6,
    OutsideSector = 7,
    FriendlySector = 8,
    GarrisonTooStrong = 9,
    DropPoolFull = 10,
}

/// <summary>Immediate validation outcome returned by <see cref="OnlineTransportModel.TryDropParatroops"/>.</summary>
public readonly record struct ParatroopDropResult(
    bool Accepted,
    ParatroopDropRejectReason RejectReason,
    int DropId,
    string SectorId,
    int SectorIndex,
    int TrooperCount,
    double DescentRemainingSeconds,
    double CaptureShiftPercent);

/// <summary>One in-flight descending paratroop stick held in a preallocated pool (0 B/tick).</summary>
public struct ActiveParatroopDrop
{
    public bool Active;
    public int DropId;
    public long PeerId;
    public int CoalitionIndex;
    public string CoalitionId;
    public int SectorIndex;
    public string SectorId;
    public double Lat, Lon, ReleaseAltAglM;
    public int TrooperCount;
    public double DescentRemainingSeconds;
    public double CaptureShiftPercent;
}

/// <summary>Event emitted when a descending paratroop stick reaches the ground and shifts sector control.</summary>
public readonly record struct ParatroopTouchdownEvent(
    int DropId,
    long PeerId,
    string CoalitionId,
    string SectorId,
    int SectorIndex,
    double NewCaptureProgress,
    bool SectorFlipped,
    int FlippedAirfieldCount);

/// <summary>
/// Authoritative engine-free transport sortie model for <c>c47</c> and <c>ju52-3m</c>
/// airfield resupply and paratroop airborne sector capture (ADR-0063 Phase 3 / Spec 0129).
/// <see cref="Tick"/> executes with strictly zero heap allocations.
/// </summary>
public sealed class OnlineTransportModel
{
    public const string CargoLoadoutId = "supply-cargo";
    public const string ParatroopLoadoutId = "paratroop-stick";
    public const int DefaultParatroopStickSize = 14;
    public const int MaxActiveDrops = 64;
    public const int MaxTouchdownEvents = 32;

    public const double ResupplyReadinessBonusPercent = 25.0;
    public const int ResupplyScarcePlaneBonus = 2;
    public const int ResupplyPilotScorePoints = 150;

    public const double MinParatroopDropAltitudeAglM = 180.0;
    public const double MaxParatroopDropAltitudeAglM = 900.0;
    public const double MaxParatroopDropIasKmh = 240.0;
    public const double MaxParatroopDropIasMs = MaxParatroopDropIasKmh / 3.6;
    public const double MaxParatroopSectorGarrisonPercent = 35.0;
    public const double DefaultChuteDescentSeconds = 25.0;
    public const double DefaultStickCaptureShiftPercent = 40.0;
    public const int ParatroopDropScorePoints = 120;
    public const int SectorCaptureBonusPoints = 250;

    private readonly ActiveParatroopDrop[] _activeDrops = new ActiveParatroopDrop[MaxActiveDrops];
    private readonly ParatroopTouchdownEvent[] _touchdownEvents = new ParatroopTouchdownEvent[MaxTouchdownEvents];
    private readonly double _descentSeconds;
    private readonly double _stickCaptureShiftPercent;
    private int _nextDropId = 1;
    private int _touchdownEventCount;

    public OnlineTransportModel(
        double chuteDescentSeconds = DefaultChuteDescentSeconds,
        double stickCaptureShiftPercent = DefaultStickCaptureShiftPercent)
    {
        _descentSeconds = double.IsFinite(chuteDescentSeconds) && chuteDescentSeconds > 0.0
            ? DeterministicMath.Clamp(chuteDescentSeconds, 1.0, 120.0)
            : DefaultChuteDescentSeconds;
        _stickCaptureShiftPercent = double.IsFinite(stickCaptureShiftPercent) && stickCaptureShiftPercent > 0.0
            ? DeterministicMath.Clamp(stickCaptureShiftPercent, 5.0, 100.0)
            : DefaultStickCaptureShiftPercent;
    }

    public double ChuteDescentSeconds => _descentSeconds;
    public double StickCaptureShiftPercent => _stickCaptureShiftPercent;
    public int TotalResupplySorties { get; private set; }
    public int TotalParatroopDrops { get; private set; }
    public int TotalSectorsCapturedByParatroops { get; private set; }
    public int TouchdownEventCount => _touchdownEventCount;
    public ParatroopTouchdownEvent TouchdownEventAt(int index) => _touchdownEvents[index];
    public ReadOnlySpan<ActiveParatroopDrop> ActiveDropSlots => _activeDrops;

    public int ActiveDropCount
    {
        get
        {
            int count = 0;
            for (int i = 0; i < _activeDrops.Length; i++)
                if (_activeDrops[i].Active) count++;
            return count;
        }
    }

    public static bool IsTransportAircraft(string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId)) return false;
        string trimmed = aircraftId.Trim();
        return string.Equals(trimmed, "c47", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "ju52-3m", StringComparison.OrdinalIgnoreCase);
    }

    public static bool IsCargoLoadout(string? loadoutName) =>
        !string.IsNullOrWhiteSpace(loadoutName)
        && string.Equals(loadoutName.Trim(), CargoLoadoutId, StringComparison.OrdinalIgnoreCase);

    public static bool IsParatroopLoadout(string? loadoutName) =>
        !string.IsNullOrWhiteSpace(loadoutName)
        && string.Equals(loadoutName.Trim(), ParatroopLoadoutId, StringComparison.OrdinalIgnoreCase);

    /// <summary>
    /// Completes a cargo transport airfield resupply upon a verified friendly landing: immediately
    /// restores +25% readiness, repairs damaged pads and EWR status, replenishes scarce planes (+2 per
    /// limited type up to max), and credits pilot/coalition score.
    /// </summary>
    public bool TryCompleteAirfieldResupply(
        string coalition,
        string airfieldId,
        string aircraftId,
        string loadoutName,
        bool verifiedFriendlyLanding,
        OnlineLogisticsModel logistics,
        CoalitionPlaneset planeset,
        OnlineMissionDirector director,
        out AirfieldResupplyResult result,
        long peerId = 0)
    {
        ArgumentNullException.ThrowIfNull(logistics);
        ArgumentNullException.ThrowIfNull(planeset);
        ArgumentNullException.ThrowIfNull(director);

        string safeAf = airfieldId ?? string.Empty;
        if (!IsTransportAircraft(aircraftId))
        {
            result = new(false, TransportResupplyRejectReason.NotTransportAircraft, safeAf, 0.0, 0.0, 0, false, 0, 0);
            return false;
        }

        if (!IsCargoLoadout(loadoutName))
        {
            result = new(false, TransportResupplyRejectReason.NotCargoLoadout, safeAf, 0.0, 0.0, 0, false, 0, 0);
            return false;
        }

        if (!verifiedFriendlyLanding)
        {
            result = new(false, TransportResupplyRejectReason.LandingNotVerified, safeAf, 0.0, 0.0, 0, false, 0, 0);
            return false;
        }

        int afIdx = director.Operation.FindAirfieldIndex(airfieldId);
        if (afIdx < 0)
        {
            result = new(false, TransportResupplyRejectReason.UnknownAirfield, safeAf, 0.0, 0.0, 0, false, 0, 0);
            return false;
        }

        int colIdx = director.Operation.FindCoalitionIndex(coalition);
        if (colIdx < 0 || planeset.GetAirfieldCoalitionIndex(afIdx) != colIdx)
        {
            result = new(false, TransportResupplyRejectReason.WrongCoalition,
                director.Operation.Airfields[afIdx].AirfieldId,
                logistics.Airfields[afIdx].ReadinessPercent, logistics.Airfields[afIdx].ReadinessPercent, 0, false, 0, 0);
            return false;
        }

        ref readonly AirfieldLogisticsState afState = ref logistics.Airfields[afIdx];
        bool needsWork = afState.ReadinessPercent < 99.999
            || afState.EwrDamaged
            || afState.ClosedPadCount > 0
            || planeset.HasScarcePlaneDeficit(afIdx);
        if (!needsWork)
        {
            result = new(false, TransportResupplyRejectReason.AirfieldAlreadyFull, afState.AirfieldId,
                afState.ReadinessPercent, afState.ReadinessPercent, 0, false, 0, 0);
            return false;
        }

        logistics.ApplyAirfieldResupply(
            afState.AirfieldId,
            ResupplyReadinessBonusPercent,
            ResupplyScarcePlaneBonus,
            repairEwr: true,
            planeset,
            out double before,
            out double after,
            out int padsReopened,
            out bool ewrRepaired,
            out int scarceAdded);

        int awarded = director.RecordTransportCredit(peerId, coalition, ResupplyPilotScorePoints);
        TotalResupplySorties++;
        result = new AirfieldResupplyResult(
            true, TransportResupplyRejectReason.None, afState.AirfieldId,
            before, after, padsReopened, ewrRepaired, scarceAdded, awarded);
        return true;
    }

    /// <summary>
    /// Validates a paratroop stick release (180..900 m AGL, IAS &lt;= 240 km/h, inside an enemy or
    /// neutral sector softened to &lt;= 35% garrison) and spawns a deterministic descending drop record.
    /// </summary>
    public bool TryDropParatroops(
        long peerId,
        string coalition,
        string aircraftId,
        string loadoutName,
        double lat,
        double lon,
        double altAglM,
        double iasMs,
        OnlineMissionDirector director,
        OnlineLogisticsModel logistics,
        out ParatroopDropResult result,
        int trooperCount = DefaultParatroopStickSize)
    {
        ArgumentNullException.ThrowIfNull(director);
        ArgumentNullException.ThrowIfNull(logistics);

        if (!IsTransportAircraft(aircraftId))
        {
            result = new(false, ParatroopDropRejectReason.NotTransportAircraft, 0, string.Empty, -1, 0, 0.0, 0.0);
            return false;
        }

        if (!IsParatroopLoadout(loadoutName))
        {
            result = new(false, ParatroopDropRejectReason.NotParatroopLoadout, 0, string.Empty, -1, 0, 0.0, 0.0);
            return false;
        }

        int colIdx = director.Operation.FindCoalitionIndex(coalition);
        if (colIdx < 0)
        {
            result = new(false, ParatroopDropRejectReason.InvalidCoalition, 0, string.Empty, -1, 0, 0.0, 0.0);
            return false;
        }

        if (!double.IsFinite(altAglM) || altAglM < MinParatroopDropAltitudeAglM)
        {
            result = new(false, ParatroopDropRejectReason.AltitudeTooLow, 0, string.Empty, -1, 0, 0.0, 0.0);
            return false;
        }

        if (altAglM > MaxParatroopDropAltitudeAglM)
        {
            result = new(false, ParatroopDropRejectReason.AltitudeTooHigh, 0, string.Empty, -1, 0, 0.0, 0.0);
            return false;
        }

        if (!double.IsFinite(iasMs) || iasMs < 0.0 || iasMs > MaxParatroopDropIasMs + 1e-6)
        {
            result = new(false, ParatroopDropRejectReason.AirspeedTooHigh, 0, string.Empty, -1, 0, 0.0, 0.0);
            return false;
        }

        int sectorIdx = director.FindSectorAtPosition(lat, lon);
        if (sectorIdx < 0)
        {
            result = new(false, ParatroopDropRejectReason.OutsideSector, 0, string.Empty, -1, 0, 0.0, 0.0);
            return false;
        }

        ref readonly SectorControlState sector = ref director.Sectors[sectorIdx];
        if (sector.OwnerCoalitionIndex == colIdx)
        {
            result = new(false, ParatroopDropRejectReason.FriendlySector, 0, sector.Id, sectorIdx, 0, 0.0, 0.0);
            return false;
        }

        if (sector.GarrisonStrengthPercent > MaxParatroopSectorGarrisonPercent + 1e-9)
        {
            result = new(false, ParatroopDropRejectReason.GarrisonTooStrong, 0, sector.Id, sectorIdx, 0, 0.0, 0.0);
            return false;
        }

        int slotIdx = FindFreeDropSlot();
        if (slotIdx < 0)
        {
            result = new(false, ParatroopDropRejectReason.DropPoolFull, 0, sector.Id, sectorIdx, 0, 0.0, 0.0);
            return false;
        }

        int clampedTroopers = trooperCount < 1 ? DefaultParatroopStickSize : (trooperCount > 64 ? 64 : trooperCount);
        int dropId = _nextDropId++;
        string canonicalCol = director.Operation.Coalitions[colIdx].Id;

        _activeDrops[slotIdx] = new ActiveParatroopDrop
        {
            Active = true,
            DropId = dropId,
            PeerId = peerId,
            CoalitionIndex = colIdx,
            CoalitionId = canonicalCol,
            SectorIndex = sectorIdx,
            SectorId = sector.Id,
            Lat = lat,
            Lon = lon,
            ReleaseAltAglM = altAglM,
            TrooperCount = clampedTroopers,
            DescentRemainingSeconds = _descentSeconds,
            CaptureShiftPercent = _stickCaptureShiftPercent,
        };

        TotalParatroopDrops++;
        logistics.MarkDirty();
        result = new ParatroopDropResult(
            true, ParatroopDropRejectReason.None, dropId, sector.Id, sectorIdx,
            clampedTroopers, _descentSeconds, _stickCaptureShiftPercent);
        return true;
    }

    /// <summary>Advances descending paratroop sticks and resolves touchdowns / sector flips (0 B/tick).</summary>
    public void Tick(double dt, OnlineMissionDirector director, OnlineLogisticsModel? logistics = null)
    {
        ArgumentNullException.ThrowIfNull(director);
        _touchdownEventCount = 0;
        if (dt <= 0.0 || !double.IsFinite(dt)) return;

        for (int i = 0; i < _activeDrops.Length; i++)
        {
            ref ActiveParatroopDrop drop = ref _activeDrops[i];
            if (!drop.Active) continue;

            drop.DescentRemainingSeconds -= dt;
            if (drop.DescentRemainingSeconds > 0.0) continue;

            ResolveTouchdown(ref drop, director, logistics);
            drop.Active = false;
        }
    }

    /// <summary>Drains touchdown events from the most recent <see cref="Tick"/> into <paramref name="destination"/> (0 allocations).</summary>
    public int DrainTouchdownEvents(Span<ParatroopTouchdownEvent> destination)
    {
        int n = _touchdownEventCount < destination.Length ? _touchdownEventCount : destination.Length;
        for (int i = 0; i < n; i++) destination[i] = _touchdownEvents[i];
        int rem = _touchdownEventCount - n;
        for (int i = 0; i < rem; i++) _touchdownEvents[i] = _touchdownEvents[n + i];
        _touchdownEventCount = rem;
        return n;
    }

    /// <summary>Returns the number of active descending paratroop sticks over <paramref name="sectorIndex"/> (0 allocations).</summary>
    public int GetActiveChuteCount(int sectorIndex)
    {
        int count = 0;
        for (int i = 0; i < _activeDrops.Length; i++)
            if (_activeDrops[i].Active && _activeDrops[i].SectorIndex == sectorIndex) count++;
        return count;
    }

    public int GetActiveChuteCount(string sectorId)
    {
        if (string.IsNullOrWhiteSpace(sectorId)) return 0;
        int count = 0;
        for (int i = 0; i < _activeDrops.Length; i++)
            if (_activeDrops[i].Active && string.Equals(_activeDrops[i].SectorId, sectorId, StringComparison.OrdinalIgnoreCase))
                count++;
        return count;
    }

    public bool IsSectorParatroopDroppable(OnlineMissionDirector director, int sectorIndex)
    {
        ArgumentNullException.ThrowIfNull(director);
        ReadOnlySpan<SectorControlState> sectors = director.Sectors;
        if (sectorIndex < 0 || sectorIndex >= sectors.Length) return false;
        return sectors[sectorIndex].GarrisonStrengthPercent <= MaxParatroopSectorGarrisonPercent + 1e-9;
    }

    private void ResolveTouchdown(
        ref ActiveParatroopDrop drop, OnlineMissionDirector director, OnlineLogisticsModel? logistics)
    {
        ReadOnlySpan<SectorControlState> sectors = director.Sectors;
        if (drop.SectorIndex < 0 || drop.SectorIndex >= sectors.Length) return;

        ref readonly SectorControlState sector = ref sectors[drop.SectorIndex];
        bool flipped = false;
        int flippedAirfields = 0;
        double newProgress;

        if (sector.OwnerCoalitionIndex < 0)
        {
            double next = sector.CaptureProgress + drop.CaptureShiftPercent;
            if (next >= 100.0)
            {
                flipped = director.CaptureSector(
                    sector.Id, drop.CoalitionId, out flippedAirfields,
                    captureProgress: 100.0, postCaptureGarrisonPercent: 60.0, contested: true);
                newProgress = 100.0;
            }
            else
            {
                director.SetSectorState(sector.Id, string.Empty, next, contested: true);
                newProgress = next;
            }
        }
        else if (sector.OwnerCoalitionIndex != drop.CoalitionIndex)
        {
            double rem = sector.CaptureProgress - drop.CaptureShiftPercent;
            if (rem <= 0.0)
            {
                double postProgress = DeterministicMath.Clamp(-rem + 40.0, 40.0, 100.0);
                flipped = director.CaptureSector(
                    sector.Id, drop.CoalitionId, out flippedAirfields,
                    captureProgress: postProgress, postCaptureGarrisonPercent: 60.0, contested: true);
                newProgress = postProgress;
            }
            else
            {
                director.SetSectorState(sector.Id, sector.OwnerCoalitionId, rem, contested: true);
                newProgress = rem;
            }
        }
        else
        {
            newProgress = DeterministicMath.Clamp(sector.CaptureProgress + drop.CaptureShiftPercent, 0.0, 100.0);
            director.SetSectorState(sector.Id, sector.OwnerCoalitionId, newProgress, contested: newProgress < 100.0);
        }

        if (flipped)
        {
            TotalSectorsCapturedByParatroops++;
            director.RecordTransportCredit(drop.PeerId, drop.CoalitionId, SectorCaptureBonusPoints);
        }
        else
        {
            director.RecordTransportCredit(drop.PeerId, drop.CoalitionId, ParatroopDropScorePoints);
        }

        logistics?.MarkDirty();
        if (_touchdownEventCount < MaxTouchdownEvents)
        {
            _touchdownEvents[_touchdownEventCount++] = new ParatroopTouchdownEvent(
                drop.DropId, drop.PeerId, drop.CoalitionId, drop.SectorId, drop.SectorIndex,
                newProgress, flipped, flippedAirfields);
        }
    }

    private int FindFreeDropSlot()
    {
        for (int i = 0; i < _activeDrops.Length; i++)
            if (!_activeDrops[i].Active) return i;
        return -1;
    }
}
