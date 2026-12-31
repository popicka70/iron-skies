using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Online;

/// <summary>Live airborne human pilot snapshot fed into <see cref="OnlineActionRadioDirector"/> (0 B).</summary>
public readonly record struct ActionRadioPilotState(
    long PeerId,
    string CoalitionId,
    double Lat,
    double Lon,
    double AltitudeMslM,
    double AltitudeAglM,
    double GroundSpeedMs,
    OnlineAiAircraftClass AircraftClass,
    bool AirborneSpawn);

/// <summary>Live coalition objective/frontline/resupply candidate fed into <see cref="OnlineActionRadioDirector"/> (0 B).</summary>
public readonly record struct ActionRadioObjectiveCandidate(
    string CoalitionId,
    OnlineGciCalloutKind CalloutKind,
    string SectorId,
    double Lat,
    double Lon,
    int Priority);

/// <summary>Per-peer tailored radio action vector emitted by <see cref="OnlineActionRadioDirector"/> (0 B).</summary>
public readonly record struct ActionRadioPeerVector(
    long PeerId,
    string RecipientCoalition,
    OnlineGciBroadcast Broadcast,
    bool IsManualResponse);

/// <summary>
/// Pure engine-free per-player WW2 Operations Room &amp; Ground Control action radio director
/// (Spec 0147 / ADR-0063). Guides airborne pilots to active combat with occasional, pace-tuned,
/// player-relative bearing/distance/altitude callouts without arcade markers or enemy GPS pins:
/// <list type="bullet">
///   <item>Emits one opening vector shortly after takeoff or Air-Gate entry.</item>
///   <item>Emits occasional periodic updates calibrated to <see cref="OnlineMissionPace"/>
///         (suppressed while actively dogfighting within 4.5 km or right after radar GCI).</item>
///   <item>Responds immediately (rate-limited per peer) to manual pilot "Request Vector" calls.</item>
///   <item>Uses intact EWR radar detections at crisp 5°/1 km precision and falls back to coarser
///         WW2 ground-observer spotter reports (15°/5 km within 30 km of friendly sectors/airfields)
///         or coalition objective/frontline vectors so SEAD blind zones remain meaningful while
///         pilots are never stranded in radio silence.</item>
/// </list>
/// Zero heap allocations per tick after construction.
/// </summary>
public sealed class OnlineActionRadioDirector
{
    public const int MaxTrackedPeers = 128;
    public const double MinAirborneAglMeters = 45.0;
    public const double MinAirborneSpeedMs = 45.0;
    public const double ObserverSpotRadiusKm = 32.0;
    public const double MaxActionAirVectorRangeKm = 220.0;
    public const double BomberSelfDefenseWarnKm = 18.0;

    private struct PeerSlot
    {
        public bool Used;
        public long PeerId;
        public string CoalitionId;
        public bool WelcomeSent;
        public double AirborneElapsedS;
        public double SecondsSinceLastRadio;
        public double ManualCooldownRemainingS;
        public bool SeenThisTick;
    }

    private readonly OperationDefinition _operation;
    private readonly ActionRadioCadence _cadence;
    private readonly PeerSlot[] _peers = new PeerSlot[MaxTrackedPeers];
    private readonly GciDetectedRaid[] _raidsScratch = new GciDetectedRaid[16];
    private int _peerCount;

    public OnlineActionRadioDirector(
        OperationDefinition operation,
        double? welcomeDelayOverrideSeconds = null,
        double? periodicIntervalOverrideSeconds = null,
        double? manualCooldownOverrideSeconds = null)
    {
        _operation = operation ?? throw new ArgumentNullException(nameof(operation));
        ActionRadioCadence baseCadence = OnlineMissionModeHelpers.GetActionRadioCadence(operation.EffectiveMissionPace);
        _cadence = baseCadence with
        {
            WelcomeDelaySeconds = welcomeDelayOverrideSeconds is double w && double.IsFinite(w) && w > 0.0
                ? w : baseCadence.WelcomeDelaySeconds,
            PeriodicIntervalSeconds = periodicIntervalOverrideSeconds is double p && double.IsFinite(p) && p > 0.0
                ? p : baseCadence.PeriodicIntervalSeconds,
            ManualRequestCooldownSeconds = manualCooldownOverrideSeconds is double m && double.IsFinite(m) && m >= 0.0
                ? m : baseCadence.ManualRequestCooldownSeconds,
        };
    }

    public ActionRadioCadence Cadence => _cadence;

    public void Reset()
    {
        Array.Clear(_peers, 0, _peers.Length);
        _peerCount = 0;
    }

    public void RemovePeer(long peerId)
    {
        for (int i = 0; i < _peerCount; i++)
        {
            if (_peers[i].Used && _peers[i].PeerId == peerId)
            {
                _peers[i] = _peers[_peerCount - 1];
                _peers[_peerCount - 1] = default;
                _peerCount--;
                return;
            }
        }
    }

    /// <summary>
    /// Resets per-peer radio timers after a coalition radar GCI vector was already delivered,
    /// preventing redundant back-to-back chatter.
    /// </summary>
    public void NotifyCoalitionRadioDelivered(string coalitionId)
    {
        if (string.IsNullOrWhiteSpace(coalitionId)) return;
        for (int i = 0; i < _peerCount; i++)
        {
            if (_peers[i].Used
                && string.Equals(_peers[i].CoalitionId, coalitionId, StringComparison.OrdinalIgnoreCase))
            {
                _peers[i].SecondsSinceLastRadio = 0.0;
                if (_peers[i].AirborneElapsedS > 1.0)
                    _peers[i].WelcomeSent = true;
            }
        }
    }

    /// <summary>
    /// Advances per-peer guidance timers and writes occasional welcome/periodic player-relative
    /// action vectors into <paramref name="outVectors"/> (0 B/tick).
    /// </summary>
    public int Step(
        double dt,
        ReadOnlySpan<ActionRadioPilotState> pilots,
        ReadOnlySpan<GciAircraftContact> allContacts,
        ReadOnlySpan<ActionRadioObjectiveCandidate> objectives,
        OnlineGciDirector? gciDirector,
        Span<ActionRadioPeerVector> outVectors)
    {
        double safeDt = double.IsFinite(dt) && dt > 0.0 ? dt : 0.0;
        for (int i = 0; i < _peerCount; i++) _peers[i].SeenThisTick = false;

        int emitted = 0;
        for (int i = 0; i < pilots.Length; i++)
        {
            ref readonly ActionRadioPilotState pilot = ref pilots[i];
            if (pilot.PeerId <= 0 || string.IsNullOrWhiteSpace(pilot.CoalitionId)) continue;

            int slotIdx = FindOrAddPeer(pilot.PeerId, pilot.CoalitionId);
            if (slotIdx < 0) continue;

            ref PeerSlot slot = ref _peers[slotIdx];
            slot.SeenThisTick = true;
            slot.CoalitionId = pilot.CoalitionId;
            if (safeDt > 0.0 && slot.ManualCooldownRemainingS > 0.0)
                slot.ManualCooldownRemainingS = DeterministicMath.Max(0.0, slot.ManualCooldownRemainingS - safeDt);

            bool isAirborne = pilot.AirborneSpawn
                || pilot.AltitudeAglM >= MinAirborneAglMeters
                || pilot.GroundSpeedMs >= MinAirborneSpeedMs;
            if (!isAirborne)
            {
                slot.AirborneElapsedS = 0.0;
                continue;
            }

            slot.AirborneElapsedS += safeDt;
            slot.SecondsSinceLastRadio += safeDt;

            bool dueWelcome = !slot.WelcomeSent && slot.AirborneElapsedS >= _cadence.WelcomeDelaySeconds;
            bool duePeriodic = slot.WelcomeSent && slot.SecondsSinceLastRadio >= _cadence.PeriodicIntervalSeconds;
            if ((!dueWelcome && !duePeriodic) || emitted >= outVectors.Length)
                continue;

            // Never interrupt a pilot who is already inside visual dogfight range (except welcome vector).
            if (!dueWelcome && IsEngagedInVisualCombat(in pilot, allContacts, _cadence.CombatSilenceRadiusMeters))
                continue;

            if (TryBuildBestVectorForPilot(in pilot, allContacts, objectives, gciDirector, out OnlineGciBroadcast broadcast))
            {
                outVectors[emitted++] = new ActionRadioPeerVector(
                    pilot.PeerId, pilot.CoalitionId, broadcast, IsManualResponse: false);
                slot.WelcomeSent = true;
                slot.SecondsSinceLastRadio = 0.0;
            }
        }

        // Compact disconnected/landed-removed peers.
        for (int i = _peerCount - 1; i >= 0; i--)
        {
            if (!_peers[i].SeenThisTick)
            {
                _peers[i] = _peers[_peerCount - 1];
                _peers[_peerCount - 1] = default;
                _peerCount--;
            }
        }

        return emitted;
    }

    /// <summary>
    /// Computes an immediate player-relative action vector for an on-demand pilot radio call
    /// (<c>RequestVector</c>), respecting per-peer spam rate limiting (0 B).
    /// </summary>
    public bool TryRequestImmediateVector(
        in ActionRadioPilotState pilot,
        ReadOnlySpan<GciAircraftContact> allContacts,
        ReadOnlySpan<ActionRadioObjectiveCandidate> objectives,
        OnlineGciDirector? gciDirector,
        out ActionRadioPeerVector result,
        out double cooldownRemainingSeconds)
    {
        result = default;
        cooldownRemainingSeconds = 0.0;
        if (pilot.PeerId <= 0 || string.IsNullOrWhiteSpace(pilot.CoalitionId)) return false;

        int slotIdx = FindOrAddPeer(pilot.PeerId, pilot.CoalitionId);
        if (slotIdx < 0) return false;

        ref PeerSlot slot = ref _peers[slotIdx];
        slot.CoalitionId = pilot.CoalitionId;
        if (slot.ManualCooldownRemainingS > 0.01)
        {
            cooldownRemainingSeconds = slot.ManualCooldownRemainingS;
            return false;
        }

        if (!TryBuildBestVectorForPilot(in pilot, allContacts, objectives, gciDirector, out OnlineGciBroadcast broadcast))
            return false;

        slot.WelcomeSent = true;
        slot.SecondsSinceLastRadio = 0.0;
        slot.ManualCooldownRemainingS = _cadence.ManualRequestCooldownSeconds;
        result = new ActionRadioPeerVector(pilot.PeerId, pilot.CoalitionId, broadcast, IsManualResponse: true);
        return true;
    }

    private bool TryBuildBestVectorForPilot(
        in ActionRadioPilotState pilot,
        ReadOnlySpan<GciAircraftContact> allContacts,
        ReadOnlySpan<ActionRadioObjectiveCandidate> objectives,
        OnlineGciDirector? gciDirector,
        out OnlineGciBroadcast broadcast)
    {
        broadcast = default;
        bool isTransport = pilot.AircraftClass == OnlineAiAircraftClass.Transport;
        bool isBomberOrAttacker = pilot.AircraftClass is OnlineAiAircraftClass.HeavyBomber
            or OnlineAiAircraftClass.MediumBomber
            or OnlineAiAircraftClass.AttackerOrDiveBomber;

        // 1. Transports prioritize resupply airfields & softened paratroop drop zones.
        if (isTransport)
        {
            if (TryPickBestObjective(in pilot, objectives, OnlineGciCalloutKind.SupplyVector, out broadcast))
                return true;
            if (TryPickBestObjective(in pilot, objectives, OnlineGciCalloutKind.StrikeVector, out broadcast))
                return true;
            return TryPickNearestContestedSector(in pilot, OnlineGciCalloutKind.PatrolVector, out broadcast);
        }

        // 2. Bombers & ground attackers: warn if hostile fighters close in (< 18 km), otherwise vector to strike target.
        if (isBomberOrAttacker)
        {
            if (TryPickHostileAirVector(in pilot, allContacts, gciDirector, maxRangeKm: BomberSelfDefenseWarnKm, bombersFirst: false, out broadcast))
                return true;
            if (TryPickBestObjective(in pilot, objectives, OnlineGciCalloutKind.StrikeVector, out broadcast))
                return true;
            if (TryPickHostileAirVector(in pilot, allContacts, gciDirector, maxRangeKm: MaxActionAirVectorRangeKm, bombersFirst: false, out broadcast))
                return true;
            return TryPickNearestContestedSector(in pilot, OnlineGciCalloutKind.StrikeVector, out broadcast);
        }

        // 3. Fighters & interceptors: hostile bomber raids -> nearest hostile aircraft -> active combat task -> contested frontline.
        if (TryPickHostileAirVector(in pilot, allContacts, gciDirector, maxRangeKm: MaxActionAirVectorRangeKm, bombersFirst: true, out broadcast))
            return true;
        if (TryPickBestObjective(in pilot, objectives, OnlineGciCalloutKind.PatrolVector, out broadcast))
            return true;
        if (TryPickBestObjective(in pilot, objectives, OnlineGciCalloutKind.StrikeVector, out broadcast))
            return true;
        return TryPickNearestContestedSector(in pilot, OnlineGciCalloutKind.PatrolVector, out broadcast);
    }

    private bool TryPickHostileAirVector(
        in ActionRadioPilotState pilot,
        ReadOnlySpan<GciAircraftContact> allContacts,
        OnlineGciDirector? gciDirector,
        double maxRangeKm,
        bool bombersFirst,
        out OnlineGciBroadcast broadcast)
    {
        broadcast = default;

        // 3a. First check intact friendly EWR radar detections (full accuracy: 5 deg, 1 km).
        if (gciDirector is not null)
        {
            int raidCount = gciDirector.CopyLastDetectedRaids(pilot.CoalitionId, _raidsScratch);
            int bestRaidIdx = -1;
            double bestScore = double.NegativeInfinity;
            for (int i = 0; i < raidCount; i++)
            {
                ref readonly GciDetectedRaid raid = ref _raidsScratch[i];
                if (!raid.HasCentroid) continue;
                double distKm = SpawnSlotManager.HorizontalDistanceMeters(pilot.Lat, pilot.Lon, raid.CentroidLat, raid.CentroidLon) * 0.001;
                if (distKm > maxRangeKm) continue;
                double score = (bombersFirst && raid.HasBombers ? 400.0 : 0.0) + raid.ContactSize * 12.0 - distKm * 1.6;
                if (score > bestScore) { bestScore = score; bestRaidIdx = i; }
            }

            if (bestRaidIdx >= 0)
            {
                ref readonly GciDetectedRaid r = ref _raidsScratch[bestRaidIdx];
                OnlineGciDirector.ComputePlayerRelativeBearingAndRange(
                    pilot.Lat, pilot.Lon, r.CentroidLat, r.CentroidLon, 5, 1, out ushort brg, out ushort rng);
                string sectorId = ResolveNearestSectorId(r.CentroidLat, r.CentroidLon, r.SectorId, keepAirfieldId: false);
                broadcast = new OnlineGciBroadcast(
                    pilot.CoalitionId,
                    r.HasBombers ? OnlineGciCalloutKind.BomberRaid : OnlineGciCalloutKind.ActionVector,
                    brg, rng, r.AltitudeAngels, r.HeadingOctant, r.ContactSize, r.RaidSize,
                    sectorId, r.RadarSiteId, r.CentroidLat, r.CentroidLon, HasCentroid: true);
                return true;
            }
        }

        // 3b. Fallback: WW2 ground observer / frontline spotter network (coarser 15 deg / 5 km quantization,
        // limited to contacts near friendly sectors, airfields, or contested frontlines so SEAD radar blind zones matter).
        int bestIdx = -1;
        double bestSpotScore = double.NegativeInfinity;
        for (int i = 0; i < allContacts.Length; i++)
        {
            ref readonly GciAircraftContact c = ref allContacts[i];
            if (string.IsNullOrWhiteSpace(c.Coalition)
                || string.Equals(c.Coalition, pilot.CoalitionId, StringComparison.OrdinalIgnoreCase))
                continue;
            if (c.AltitudeAglM < OnlineGciDirector.MinAirborneAglMeters && c.GroundSpeedMs < OnlineGciDirector.MinAirborneSpeedMs)
                continue;

            double distKm = SpawnSlotManager.HorizontalDistanceMeters(pilot.Lat, pilot.Lon, c.Lat, c.Lon) * 0.001;
            if (distKm > maxRangeKm) continue;
            if (!IsWithinFriendlyObserverCoverage(pilot.CoalitionId, c.Lat, c.Lon)) continue;

            double score = (bombersFirst && c.IsBomber ? 360.0 : 0.0) - distKm * 1.5;
            if (score > bestSpotScore) { bestSpotScore = score; bestIdx = i; }
        }

        if (bestIdx < 0) return false;

        ref readonly GciAircraftContact target = ref allContacts[bestIdx];
        int nearbyCount = 1;
        bool anyBomber = target.IsBomber;
        for (int j = 0; j < allContacts.Length; j++)
        {
            if (j == bestIdx) continue;
            ref readonly GciAircraftContact o = ref allContacts[j];
            if (!string.Equals(o.Coalition, target.Coalition, StringComparison.OrdinalIgnoreCase)) continue;
            if (SpawnSlotManager.HorizontalDistanceMeters(target.Lat, target.Lon, o.Lat, o.Lon) <= 8000.0)
            {
                nearbyCount++;
                if (o.IsBomber) anyBomber = true;
            }
        }

        byte size = (byte)(nearbyCount > 255 ? 255 : nearbyCount);
        OnlineGciDirector.ComputePlayerRelativeBearingAndRange(
            pilot.Lat, pilot.Lon, target.Lat, target.Lon, 15, 5, out ushort obsBrg, out ushort obsRng);
        string sec = ResolveNearestSectorId(target.Lat, target.Lon, string.Empty, keepAirfieldId: false);
        broadcast = new OnlineGciBroadcast(
            pilot.CoalitionId,
            anyBomber ? OnlineGciCalloutKind.BomberRaid : OnlineGciCalloutKind.ActionVector,
            obsBrg, obsRng,
            OnlineGciDirector.AltitudeMetersToAngels(target.AltitudeMslM),
            OnlineGciDirector.HeadingToOctant(target.HeadingDeg),
            size,
            OnlineGciDirector.ClassifyRaidSize(size),
            sec,
            RadarSiteId: 0,
            target.Lat,
            target.Lon,
            HasCentroid: true);
        return true;
    }

    private bool TryPickBestObjective(
        in ActionRadioPilotState pilot,
        ReadOnlySpan<ActionRadioObjectiveCandidate> objectives,
        OnlineGciCalloutKind desiredKind,
        out OnlineGciBroadcast broadcast)
    {
        broadcast = default;
        int bestIdx = -1;
        double bestScore = double.NegativeInfinity;
        for (int i = 0; i < objectives.Length; i++)
        {
            ref readonly ActionRadioObjectiveCandidate obj = ref objectives[i];
            if (obj.CalloutKind != desiredKind) continue;
            if (!string.Equals(obj.CoalitionId, pilot.CoalitionId, StringComparison.OrdinalIgnoreCase)) continue;

            double distKm = SpawnSlotManager.HorizontalDistanceMeters(pilot.Lat, pilot.Lon, obj.Lat, obj.Lon) * 0.001;
            double score = obj.Priority * 100.0 - distKm;
            if (score > bestScore) { bestScore = score; bestIdx = i; }
        }

        if (bestIdx < 0) return false;
        ref readonly ActionRadioObjectiveCandidate picked = ref objectives[bestIdx];
        OnlineGciDirector.ComputePlayerRelativeBearingAndRange(
            pilot.Lat, pilot.Lon, picked.Lat, picked.Lon, 5, 1, out ushort brg, out ushort rng);
        string sectorId = ResolveNearestSectorId(
            picked.Lat, picked.Lon, picked.SectorId,
            keepAirfieldId: desiredKind == OnlineGciCalloutKind.SupplyVector);
        broadcast = new OnlineGciBroadcast(
            pilot.CoalitionId,
            desiredKind,
            brg, rng, AltitudeAngels: 0, HeadingOctant: 0, ContactSize: 0, GciRaidSize.Unknown,
            sectorId, RadarSiteId: 0, picked.Lat, picked.Lon, HasCentroid: true);
        return true;
    }

    private bool TryPickNearestContestedSector(
        in ActionRadioPilotState pilot,
        OnlineGciCalloutKind kind,
        out OnlineGciBroadcast broadcast)
    {
        broadcast = default;
        if (_operation.Sectors.Length == 0) return false;

        int bestIdx = -1;
        double bestDistM = double.MaxValue;
        for (int pass = 0; pass < 2 && bestIdx < 0; pass++)
        {
            for (int i = 0; i < _operation.Sectors.Length; i++)
            {
                OperationSectorDef s = _operation.Sectors[i];
                if (pass == 0 && !s.Contested) continue;
                double d = SpawnSlotManager.HorizontalDistanceMeters(pilot.Lat, pilot.Lon, s.Lat, s.Lon);
                if (d < bestDistM) { bestDistM = d; bestIdx = i; }
            }
        }

        if (bestIdx < 0) return false;
        OperationSectorDef chosen = _operation.Sectors[bestIdx];
        OnlineGciDirector.ComputePlayerRelativeBearingAndRange(
            pilot.Lat, pilot.Lon, chosen.Lat, chosen.Lon, 5, 1, out ushort brg, out ushort rng);
        broadcast = new OnlineGciBroadcast(
            pilot.CoalitionId,
            kind,
            brg, rng, AltitudeAngels: 0, HeadingOctant: 0, ContactSize: 0, GciRaidSize.Unknown,
            chosen.Id, RadarSiteId: 0, chosen.Lat, chosen.Lon, HasCentroid: true);
        return true;
    }

    private bool IsWithinFriendlyObserverCoverage(string coalitionId, double lat, double lon)
    {
        double maxM = ObserverSpotRadiusKm * 1000.0;
        for (int i = 0; i < _operation.Sectors.Length; i++)
        {
            OperationSectorDef s = _operation.Sectors[i];
            bool watched = s.Contested || string.Equals(s.Owner, coalitionId, StringComparison.OrdinalIgnoreCase);
            if (!watched) continue;
            double radiusM = DeterministicMath.Max(maxM, s.RadiusKm * 1000.0 + 12_000.0);
            if (SpawnSlotManager.HorizontalDistanceMeters(lat, lon, s.Lat, s.Lon) <= radiusM)
                return true;
        }

        for (int i = 0; i < _operation.StaticTargets.Length; i++)
        {
            OperationStaticTargetDef t = _operation.StaticTargets[i];
            if (!string.Equals(t.Coalition, coalitionId, StringComparison.OrdinalIgnoreCase)) continue;
            if (SpawnSlotManager.HorizontalDistanceMeters(lat, lon, t.Lat, t.Lon) <= maxM)
                return true;
        }

        return false;
    }

    private string ResolveNearestSectorId(double lat, double lon, string preferredSectorId, bool keepAirfieldId)
    {
        if (keepAirfieldId && !string.IsNullOrWhiteSpace(preferredSectorId)
            && _operation.FindAirfieldIndex(preferredSectorId) >= 0)
            return preferredSectorId;
        if (_operation.Sectors.Length == 0) return preferredSectorId ?? string.Empty;

        int best = 0;
        double bestDist = double.MaxValue;
        for (int i = 0; i < _operation.Sectors.Length; i++)
        {
            double d = SpawnSlotManager.HorizontalDistanceMeters(lat, lon, _operation.Sectors[i].Lat, _operation.Sectors[i].Lon);
            if (d < bestDist) { bestDist = d; best = i; }
        }

        return _operation.Sectors[best].Id;
    }

    private static bool IsEngagedInVisualCombat(
        in ActionRadioPilotState pilot,
        ReadOnlySpan<GciAircraftContact> contacts,
        double silenceRadiusM)
    {
        for (int i = 0; i < contacts.Length; i++)
        {
            ref readonly GciAircraftContact c = ref contacts[i];
            if (string.IsNullOrWhiteSpace(c.Coalition)
                || string.Equals(c.Coalition, pilot.CoalitionId, StringComparison.OrdinalIgnoreCase))
                continue;
            if (SpawnSlotManager.HorizontalDistanceMeters(pilot.Lat, pilot.Lon, c.Lat, c.Lon) <= silenceRadiusM)
                return true;
        }

        return false;
    }

    private int FindOrAddPeer(long peerId, string coalitionId)
    {
        for (int i = 0; i < _peerCount; i++)
        {
            if (_peers[i].Used && _peers[i].PeerId == peerId) return i;
        }

        if (_peerCount >= _peers.Length) return -1;
        int idx = _peerCount++;
        _peers[idx] = new PeerSlot
        {
            Used = true,
            PeerId = peerId,
            CoalitionId = coalitionId,
            WelcomeSent = false,
            AirborneElapsedS = 0.0,
            SecondsSinceLastRadio = 0.0,
            ManualCooldownRemainingS = 0.0,
            SeenThisTick = true,
        };
        return idx;
    }
}
