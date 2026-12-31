using System;
using System.Globalization;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Online;

/// <summary>
/// Structured GCI callout identifier encoded into <see cref="OnlineGciVectorPacket.RadioMessageId"/>
/// (Spec 0128 Wave B1/B2 contract; mapped to <c>RadioMessageId</c> on the client).
/// </summary>
public enum OnlineGciCalloutKind : byte
{
    None = 0,
    BanditVector = 1,
    BomberRaid = 2,
    RadarLost = 3,
    TaskAssigned = 4,
    ActionVector = 5,
    StrikeVector = 6,
    SupplyVector = 7,
    PatrolVector = 8,
}

/// <summary>Coarse raid contact-size category derived from clustered enemy aircraft count.</summary>
public enum GciRaidSize : byte
{
    Unknown = 0,
    Single = 1,
    Flight = 2,
    LargeFormation = 3,
}

/// <summary>Live coalition early-warning / fire-control radar site snapshot fed into <see cref="OnlineGciDirector"/>.</summary>
public readonly record struct AaaRadarSiteState(
    int SiteId,
    string Coalition,
    double Lat,
    double Lon,
    double ElevationM,
    double MaxRangeKm,
    bool Alive,
    string SectorId);

/// <summary>Live airborne aircraft contact (human or AI) evaluated against coalition EWR coverage.</summary>
public readonly record struct GciAircraftContact(
    long ContactId,
    string Coalition,
    double Lat,
    double Lon,
    double AltitudeMslM,
    double AltitudeAglM,
    double HeadingDeg,
    double GroundSpeedMs,
    bool IsBomber);

/// <summary>Detected enemy raid cluster computed for a specific defending coalition.</summary>
public readonly record struct GciDetectedRaid(
    string ViewerCoalition,
    OnlineGciCalloutKind CalloutKind,
    ushort BearingDeg,
    ushort RangeKm,
    byte AltitudeAngels,
    byte HeadingOctant,
    byte ContactSize,
    GciRaidSize RaidSize,
    string SectorId,
    int RadarSiteId,
    bool HasBombers,
    double CentroidLat = 0.0,
    double CentroidLon = 0.0,
    bool HasCentroid = false);

/// <summary>
/// Coalition-scoped GCI vector emission produced by <see cref="OnlineGciDirector.Step"/> (0 B/tick).
/// Call <see cref="ToPacket"/> only when encoding over ENet (<see cref="OnlineNetProtocol.TypeGciVector"/> = 51).
/// </summary>
public readonly record struct OnlineGciBroadcast(
    string RecipientCoalition,
    OnlineGciCalloutKind CalloutKind,
    ushort BearingDeg,
    ushort RangeKm,
    byte AltitudeAngels,
    byte HeadingOctant,
    byte ContactSize,
    GciRaidSize RaidSize,
    string SectorId,
    int RadarSiteId,
    double CentroidLat = 0.0,
    double CentroidLon = 0.0,
    bool HasCentroid = false)
{
    public OnlineGciVectorPacket ToPacket() => new(
        (uint)(byte)CalloutKind, BearingDeg, RangeKm, AltitudeAngels, HeadingOctant, ContactSize, SectorId, RadarSiteId);

    /// <summary>
    /// Recomputes bearing and range relative to an individual airborne pilot's current coordinates
    /// while preserving all raid metadata (Spec 0147, 0 B).
    /// </summary>
    public OnlineGciBroadcast ForPlayerPosition(double playerLat, double playerLon, int bearingStepDeg = 10, int rangeStepKm = 1)
    {
        if (!HasCentroid) return this;
        OnlineGciDirector.ComputePlayerRelativeBearingAndRange(
            playerLat, playerLon, CentroidLat, CentroidLon, bearingStepDeg, rangeStepKm, out ushort brg, out ushort rng);
        return this with { BearingDeg = brg, RangeKm = rng };
    }
}

/// <summary>
/// Authentic radar-coupled Ground Controlled Intercept (GCI) director (Spec 0128 / ADR-0063).
/// Evaluates Earth-curvature radio horizon and radar range against intact coalition EWR sites,
/// enforces immediate SEAD blind zones with <see cref="OnlineGciCalloutKind.RadarLost"/> alerts,
/// clusters enemy aircraft within 8 km into coarse raids, and rate-limits coalition-isolated
/// broadcasts (25–40 s) with strictly zero heap allocations per tick.
/// </summary>
public sealed class OnlineGciDirector
{
    public const double RadioHorizonConstant = 4.12;
    public const double MinEffectiveHeightM = 10.0;
    public const double RaidClusterRadiusKm = 8.0;
    public const double MetersPerThousandFeet = 304.8;
    public const double DefaultMinBroadcastIntervalSeconds = 25.0;
    public const double DefaultMaxBroadcastIntervalSeconds = 40.0;
    public const double MinAirborneAglMeters = 5.0;
    public const double MinAirborneSpeedMs = 25.0;

    public const double ChainHomeDefaultRangeKm = 160.0;
    public const double ChainHomeLowDefaultRangeKm = 95.0;
    public const double FreyaDefaultRangeKm = 120.0;
    public const double WurzburgRieseDefaultRangeKm = 70.0;
    public const double WurzburgDefaultRangeKm = 50.0;
    public const double Scr584DefaultRangeKm = 50.0;

    private const double Wgs84SemiMajorMeters = 6378137.0;
    private const double Wgs84EccentricitySq = 0.0066943799901413165;
    private const int MaxRadars = 128;
    private const int MaxContacts = 128;
    private const int MaxRaidsPerCoalition = 16;

    private struct TrackedRadarSlot
    {
        public bool Used;
        public int SiteId;
        public bool WasAlive;
    }

    private struct CoalitionSlot
    {
        public bool Used;
        public string CoalitionId;
        public double CooldownRemainingS;
        public int DetectedRaidCount;
        public int RaidCursor;
    }

    private readonly OperationDefinition? _operation;
    private readonly double _minIntervalS;
    private readonly double _maxIntervalS;
    private readonly TrackedRadarSlot[] _trackedRadars = new TrackedRadarSlot[MaxRadars];
    private readonly CoalitionSlot[] _coalitions = new CoalitionSlot[OperationDefinition.MaxCoalitions];
    private readonly GciDetectedRaid[] _detectedRaids = new GciDetectedRaid[OperationDefinition.MaxCoalitions * MaxRaidsPerCoalition];

    private readonly bool[] _contactDetected = new bool[MaxContacts];
    private readonly int[] _contactRadarIdx = new int[MaxContacts];
    private readonly double[] _contactDistKm = new double[MaxContacts];
    private readonly bool[] _contactVisited = new bool[MaxContacts];
    private readonly int[] _bfsQueue = new int[MaxContacts];

    private DeterministicRandom _rng;
    private int _trackedRadarCount;
    private int _coalitionCount;

    public OnlineGciDirector(
        OperationDefinition? operation = null,
        double minBroadcastIntervalSeconds = DefaultMinBroadcastIntervalSeconds,
        double maxBroadcastIntervalSeconds = DefaultMaxBroadcastIntervalSeconds,
        ulong seed = 0x0128_6C10UL)
    {
        _operation = operation;
        _minIntervalS = double.IsFinite(minBroadcastIntervalSeconds) && minBroadcastIntervalSeconds > 0.0
            ? minBroadcastIntervalSeconds
            : DefaultMinBroadcastIntervalSeconds;
        _maxIntervalS = double.IsFinite(maxBroadcastIntervalSeconds) && maxBroadcastIntervalSeconds >= _minIntervalS
            ? maxBroadcastIntervalSeconds
            : _minIntervalS;
        _rng = new DeterministicRandom(seed);

        if (operation is not null)
        {
            for (int i = 0; i < operation.Coalitions.Length && i < _coalitions.Length; i++)
            {
                _coalitions[_coalitionCount++] = new CoalitionSlot
                {
                    Used = true,
                    CoalitionId = operation.Coalitions[i].Id,
                    CooldownRemainingS = 0.0,
                    DetectedRaidCount = 0,
                    RaidCursor = 0,
                };
            }
        }
    }

    public double MinBroadcastIntervalSeconds => _minIntervalS;
    public double MaxBroadcastIntervalSeconds => _maxIntervalS;

    /// <summary>True for recognized WW2 EWR / GCI-capable radar equipment IDs in <c>aaa_catalog.json</c> (0 B).</summary>
    public static bool IsEwrEquipmentId(string? equipmentId)
    {
        if (string.IsNullOrWhiteSpace(equipmentId)) return false;
        ReadOnlySpan<char> id = equipmentId.AsSpan().Trim();
        return id.Equals("chain-home", StringComparison.OrdinalIgnoreCase)
            || id.Equals("chain-home-low", StringComparison.OrdinalIgnoreCase)
            || id.Equals("freya", StringComparison.OrdinalIgnoreCase)
            || id.Equals("wurzburg", StringComparison.OrdinalIgnoreCase)
            || id.Equals("wurzburg-riese", StringComparison.OrdinalIgnoreCase)
            || id.Equals("scr-584", StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>Returns the canonical GCI detection range in kilometres for an EWR radar equipment ID (0 B).</summary>
    public static double GetDefaultRadarRangeKm(string? equipmentId)
    {
        if (string.IsNullOrWhiteSpace(equipmentId)) return 0.0;
        ReadOnlySpan<char> id = equipmentId.AsSpan().Trim();
        if (id.Equals("chain-home", StringComparison.OrdinalIgnoreCase)) return ChainHomeDefaultRangeKm;
        if (id.Equals("chain-home-low", StringComparison.OrdinalIgnoreCase)) return ChainHomeLowDefaultRangeKm;
        if (id.Equals("freya", StringComparison.OrdinalIgnoreCase)) return FreyaDefaultRangeKm;
        if (id.Equals("wurzburg-riese", StringComparison.OrdinalIgnoreCase)) return WurzburgRieseDefaultRangeKm;
        if (id.Equals("wurzburg", StringComparison.OrdinalIgnoreCase)) return WurzburgDefaultRangeKm;
        if (id.Equals("scr-584", StringComparison.OrdinalIgnoreCase)) return Scr584DefaultRangeKm;
        return 0.0;
    }

    /// <summary>
    /// Earth-curvature radio horizon in kilometres:
    /// <c>4.12 * (sqrt(max(hRadar, 10)) + sqrt(max(hTargetAgl, 10)))</c> using <see cref="DeterministicMath.Sqrt"/>.
    /// </summary>
    public static double ComputeRadioHorizonKm(double radarElevationM, double targetAltitudeAglM)
    {
        double hRadar = DeterministicMath.Max(double.IsFinite(radarElevationM) ? radarElevationM : 0.0, MinEffectiveHeightM);
        double hTarget = DeterministicMath.Max(double.IsFinite(targetAltitudeAglM) ? targetAltitudeAglM : 0.0, MinEffectiveHeightM);
        return RadioHorizonConstant * (DeterministicMath.Sqrt(hRadar) + DeterministicMath.Sqrt(hTarget));
    }

    /// <summary>Evaluates whether an intact EWR radar detects an enemy airborne contact (range + radio horizon).</summary>
    public static bool CanRadarDetect(
        in AaaRadarSiteState radar, in GciAircraftContact contact, out double distanceKm, out double bearingDeg)
    {
        distanceKm = 0.0;
        bearingDeg = 0.0;
        if (!radar.Alive || radar.MaxRangeKm <= 0.0 || !double.IsFinite(radar.MaxRangeKm)) return false;
        if (string.IsNullOrWhiteSpace(radar.Coalition) || string.IsNullOrWhiteSpace(contact.Coalition)) return false;
        if (string.Equals(radar.Coalition, contact.Coalition, StringComparison.OrdinalIgnoreCase)) return false;
        if (contact.AltitudeAglM < MinAirborneAglMeters && contact.GroundSpeedMs < MinAirborneSpeedMs) return false;

        ComputeBearingAndDistanceMeters(radar.Lat, radar.Lon, contact.Lat, contact.Lon, out bearingDeg, out double distM);
        distanceKm = distM * 0.001;
        if (distanceKm > radar.MaxRangeKm) return false;

        double horizonKm = ComputeRadioHorizonKm(radar.ElevationM, contact.AltitudeAglM);
        return distanceKm <= horizonKm;
    }

    /// <summary>Classifies a clustered raid aircraft count into Single (1), Flight (2–4), or LargeFormation (5+).</summary>
    public static GciRaidSize ClassifyRaidSize(byte contactCount) => contactCount switch
    {
        0 => GciRaidSize.Unknown,
        1 => GciRaidSize.Single,
        <= 4 => GciRaidSize.Flight,
        _ => GciRaidSize.LargeFormation,
    };

    /// <summary>Rounds a true azimuth in degrees to the nearest 10° in [0, 350].</summary>
    public static ushort RoundBearingToNearestTenDegrees(double bearingDeg) =>
        QuantizeBearingDegrees(bearingDeg, 10);

    /// <summary>Rounds a true azimuth in degrees to the nearest step (e.g. 5°, 10°, or 15°) in [0, 360).</summary>
    public static ushort QuantizeBearingDegrees(double bearingDeg, int stepDeg)
    {
        if (!double.IsFinite(bearingDeg)) return 0;
        int step = stepDeg > 0 ? stepDeg : 10;
        double norm = OperationDefinition.NormalizeDegrees(bearingDeg);
        int rounded = ((int)DeterministicMath.Floor((norm + step * 0.5) / step) * step) % 360;
        return (ushort)(rounded < 0 ? rounded + 360 : rounded);
    }

    /// <summary>
    /// Computes player-relative quantized true bearing and distance (km) from pilot to target (0 B).
    /// </summary>
    public static void ComputePlayerRelativeBearingAndRange(
        double fromLat,
        double fromLon,
        double toLat,
        double toLon,
        int bearingStepDeg,
        int rangeStepKm,
        out ushort bearingDeg,
        out ushort rangeKm)
    {
        ComputeBearingAndDistanceMeters(fromLat, fromLon, toLat, toLon, out double rawBrg, out double distM);
        bearingDeg = QuantizeBearingDegrees(rawBrg, bearingStepDeg);
        double km = distM * 0.001;
        int rStep = rangeStepKm > 1 ? rangeStepKm : 1;
        double quantizedKm = DeterministicMath.Floor((km + rStep * 0.5) / rStep) * rStep;
        if (km >= 0.5 && quantizedKm < 1.0) quantizedKm = 1.0;
        rangeKm = (ushort)DeterministicMath.Clamp(quantizedKm, 0.0, 2000.0);
    }

    /// <summary>Converts a true heading in degrees into an 8-way compass octant (0=N, 1=NE, ..., 7=NW).</summary>
    public static byte HeadingToOctant(double headingDeg)
    {
        if (!double.IsFinite(headingDeg)) return 0;
        double norm = OperationDefinition.NormalizeDegrees(headingDeg);
        return (byte)(((int)DeterministicMath.Floor((norm + 22.5) / 45.0)) & 7);
    }

    /// <summary>Converts altitude in metres MSL into angels (1,000 ft increments, clamped to [0, 100]).</summary>
    public static byte AltitudeMetersToAngels(double altitudeMslM)
    {
        if (!double.IsFinite(altitudeMslM) || altitudeMslM <= 0.0) return 0;
        double angels = DeterministicMath.Floor(altitudeMslM / MetersPerThousandFeet + 0.5);
        return (byte)DeterministicMath.Clamp(angels, 0.0, 100.0);
    }

    /// <summary>Deterministic WGS84 local-tangent bearing (deg, 0=N, 90=E) and horizontal distance in metres (0 B).</summary>
    public static void ComputeBearingAndDistanceMeters(
        double lat1Deg, double lon1Deg, double lat2Deg, double lon2Deg,
        out double bearingDeg, out double distanceMeters)
    {
        double meanLatRad = 0.5 * (lat1Deg + lat2Deg) * DeterministicMath.DegToRad;
        double sinLat = DeterministicMath.Sin(meanLatRad);
        double cosLat = DeterministicMath.Cos(meanLatRad);
        double denom = DeterministicMath.Sqrt(1.0 - Wgs84EccentricitySq * sinLat * sinLat);
        double rn = Wgs84SemiMajorMeters / denom;
        double rm = Wgs84SemiMajorMeters * (1.0 - Wgs84EccentricitySq) / (denom * denom * denom);

        double dNorth = (lat2Deg - lat1Deg) * DeterministicMath.DegToRad * rm;
        double dEast = (lon2Deg - lon1Deg) * DeterministicMath.DegToRad * rn * DeterministicMath.Max(1e-6, cosLat);
        distanceMeters = DeterministicMath.Sqrt(dEast * dEast + dNorth * dNorth);
        if (distanceMeters <= 1e-6)
        {
            bearingDeg = 0.0;
            return;
        }

        double rawDeg = DeterministicMath.Atan2(dEast, dNorth) / DeterministicMath.DegToRad;
        bearingDeg = OperationDefinition.NormalizeDegrees(rawDeg);
    }

    /// <summary>Extracts an <see cref="AaaRadarSiteState"/> from a curated <see cref="AaaSiteSpec"/> if it hosts an EWR unit.</summary>
    public static bool TryExtractRadarSiteState(
        AaaSiteSpec site, AaaCatalog catalog, bool alive, double elevationM, string coalitionId, out AaaRadarSiteState state)
    {
        ArgumentNullException.ThrowIfNull(site);
        ArgumentNullException.ThrowIfNull(catalog);
        double bestRangeKm = 0.0;
        for (int u = 0; u < site.Units.Length; u++)
        {
            string eqId = site.Units[u].EquipmentId;
            if (!IsEwrEquipmentId(eqId)) continue;
            double rangeKm = GetDefaultRadarRangeKm(eqId);
            if (rangeKm <= 0.0 && catalog.TryGetEquipment(eqId, out AaaEquipmentSpec? eq) && eq is not null)
                rangeKm = eq.DetectRangeM * 0.001;
            if (rangeKm > bestRangeKm) bestRangeKm = rangeKm;
        }

        if (bestRangeKm <= 0.0)
        {
            state = default;
            return false;
        }

        state = new AaaRadarSiteState(
            site.Id, coalitionId, site.Latitude, site.Longitude, elevationM, bestRangeKm, alive, site.SectorId);
        return true;
    }

    /// <summary>
    /// Extracts live EWR radar states from an <see cref="AaaBatteryModel"/> for all active sites (0 B).
    /// Marks a site alive only while at least one EWR unit at that site is neither destroyed nor suppressed.
    /// </summary>
    public static int ExtractRadarStatesFromBattery(
        AaaCatalog catalog,
        AaaBatteryModel battery,
        ReadOnlySpan<AaaSiteSpec> activeSites,
        ReadOnlySpan<double> siteElevationsM,
        OperationDefinition? operation,
        Span<AaaRadarSiteState> destination)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(battery);

        int written = 0;
        for (int s = 0; s < activeSites.Length && written < destination.Length; s++)
        {
            AaaSiteSpec spec = activeSites[s];
            int batterySiteIdx = battery.FindSiteIndexById(spec.Id);
            double bestAliveRangeKm = 0.0;
            double bestAnyRangeKm = 0.0;
            bool anyEwrAlive = false;

            for (int u = 0; u < spec.Units.Length; u++)
            {
                string eqId = spec.Units[u].EquipmentId;
                if (!IsEwrEquipmentId(eqId)) continue;
                double rangeKm = GetDefaultRadarRangeKm(eqId);
                if (rangeKm > bestAnyRangeKm) bestAnyRangeKm = rangeKm;

                bool unitAlive = batterySiteIdx >= 0
                    && battery.GetUnitState(batterySiteIdx, u) is AaaUnitState.Intact or AaaUnitState.Damaged;
                if (unitAlive)
                {
                    anyEwrAlive = true;
                    if (rangeKm > bestAliveRangeKm) bestAliveRangeKm = rangeKm;
                }
            }

            if (bestAnyRangeKm <= 0.0) continue;
            string coalitionId = ResolveCoalitionId(spec.Faction, operation);
            if (coalitionId.Length == 0) continue;
            double elevM = s < siteElevationsM.Length ? siteElevationsM[s] : 10.0;
            destination[written++] = new AaaRadarSiteState(
                spec.Id, coalitionId, spec.Latitude, spec.Longitude, elevM,
                anyEwrAlive ? bestAliveRangeKm : bestAnyRangeKm, anyEwrAlive, spec.SectorId);
        }

        return written;
    }

    /// <summary>Creates a coalition-scoped GCI task-assignment broadcast matching <see cref="OnlineGciCalloutKind.TaskAssigned"/>.</summary>
    public static OnlineGciBroadcast CreateTaskAssignedBroadcast(
        string recipientCoalition, string sectorId, int radarSiteId = 0) => new(
            recipientCoalition ?? string.Empty,
            OnlineGciCalloutKind.TaskAssigned,
            BearingDeg: 0, RangeKm: 0, AltitudeAngels: 0, HeadingOctant: 0, ContactSize: 0,
            GciRaidSize.Unknown, sectorId ?? string.Empty, radarSiteId < 0 ? 0 : radarSiteId);

    /// <summary>English fallback formatter for server logs or unlocalized clients.</summary>
    public static string FormatEnglishFallback(in OnlineGciBroadcast b) => b.CalloutKind switch
    {
        OnlineGciCalloutKind.BanditVector => string.Create(CultureInfo.InvariantCulture,
            $"GCI: {b.ContactSize} bandit(s) bearing {b.BearingDeg:000}°, range {b.RangeKm} km, angels {b.AltitudeAngels}."),
        OnlineGciCalloutKind.BomberRaid => string.Create(CultureInfo.InvariantCulture,
            $"GCI: Hostile bomber raid ({b.ContactSize}) bearing {b.BearingDeg:000}°, range {b.RangeKm} km, angels {b.AltitudeAngels}."),
        OnlineGciCalloutKind.RadarLost => string.Create(CultureInfo.InvariantCulture,
            $"GCI: Early-warning radar lost in sector {b.SectorId}; coverage degraded."),
        OnlineGciCalloutKind.TaskAssigned => string.Create(CultureInfo.InvariantCulture,
            $"GCI: New mission task assigned in sector {b.SectorId}."),
        OnlineGciCalloutKind.ActionVector => string.Create(CultureInfo.InvariantCulture,
            $"Controller: Action vector — {b.ContactSize} hostile(s) bearing {b.BearingDeg:000}°, {b.RangeKm} km, angels {b.AltitudeAngels} near {b.SectorId}."),
        OnlineGciCalloutKind.StrikeVector => string.Create(CultureInfo.InvariantCulture,
            $"Controller: Strike vector — target bearing {b.BearingDeg:000}°, {b.RangeKm} km in sector {b.SectorId}."),
        OnlineGciCalloutKind.SupplyVector => string.Create(CultureInfo.InvariantCulture,
            $"Controller: Supply vector — steer {b.BearingDeg:000}°, {b.RangeKm} km to {b.SectorId}."),
        OnlineGciCalloutKind.PatrolVector => string.Create(CultureInfo.InvariantCulture,
            $"Controller: Patrol vector — steer {b.BearingDeg:000}°, {b.RangeKm} km toward active combat zone {b.SectorId}."),
        _ => string.Empty,
    };

    /// <summary>
    /// Evaluates EWR radar state transitions (immediate SEAD <see cref="OnlineGciCalloutKind.RadarLost"/>),
    /// scans intact coalition radars against enemy aircraft with radio-horizon &amp; range gating,
    /// clusters detections within 8 km into raids, and emits rate-limited coalition-scoped broadcasts (0 B/tick).
    /// </summary>
    public int Step(
        double dt,
        ReadOnlySpan<AaaRadarSiteState> radars,
        ReadOnlySpan<GciAircraftContact> contacts,
        Span<OnlineGciBroadcast> outBroadcasts)
    {
        double safeDt = double.IsFinite(dt) && dt > 0.0 ? dt : 0.0;
        int emitted = 0;

        // 1. Track radar alive transitions first so SEAD kills immediately emit RadarLost and strip coverage.
        int radarCount = radars.Length > MaxRadars ? MaxRadars : radars.Length;
        for (int r = 0; r < radarCount; r++)
        {
            ref readonly AaaRadarSiteState radar = ref radars[r];
            if (string.IsNullOrWhiteSpace(radar.Coalition)) continue;
            EnsureCoalitionSlot(radar.Coalition);

            int slotIdx = FindOrRegisterTrackedRadar(radar.SiteId, radar.Alive, out bool transitionedToDead);
            if (slotIdx >= 0 && transitionedToDead && emitted < outBroadcasts.Length)
            {
                outBroadcasts[emitted++] = new OnlineGciBroadcast(
                    radar.Coalition,
                    OnlineGciCalloutKind.RadarLost,
                    BearingDeg: 0,
                    RangeKm: 0,
                    AltitudeAngels: 0,
                    HeadingOctant: 0,
                    ContactSize: 0,
                    GciRaidSize.Unknown,
                    radar.SectorId ?? string.Empty,
                    radar.SiteId < 0 ? 0 : radar.SiteId);
            }
        }

        // 2. For each defending coalition, scan intact radars, cluster enemy detections within 8 km, and emit rate-limited vectors.
        int contactCount = contacts.Length > MaxContacts ? MaxContacts : contacts.Length;
        for (int c = 0; c < _coalitionCount; c++)
        {
            ref CoalitionSlot col = ref _coalitions[c];
            if (!col.Used) continue;
            if (safeDt > 0.0 && col.CooldownRemainingS > 0.0)
                col.CooldownRemainingS = DeterministicMath.Max(0.0, col.CooldownRemainingS - safeDt);

            int raidCount = EvaluateCoalitionDetections(c, col.CoalitionId, radars.Slice(0, radarCount), contacts.Slice(0, contactCount));
            col.DetectedRaidCount = raidCount;

            if (raidCount == 0 || col.CooldownRemainingS > 0.0 || emitted >= outBroadcasts.Length)
                continue;

            int baseOffset = c * MaxRaidsPerCoalition;
            int chosen = PickHighestPriorityRaid(baseOffset, raidCount, col.RaidCursor);
            col.RaidCursor = (chosen + 1) % raidCount;
            ref readonly GciDetectedRaid raid = ref _detectedRaids[baseOffset + chosen];

            outBroadcasts[emitted++] = new OnlineGciBroadcast(
                col.CoalitionId,
                raid.CalloutKind,
                raid.BearingDeg,
                raid.RangeKm,
                raid.AltitudeAngels,
                raid.HeadingOctant,
                raid.ContactSize,
                raid.RaidSize,
                raid.SectorId,
                raid.RadarSiteId,
                raid.CentroidLat,
                raid.CentroidLon,
                raid.HasCentroid);
            col.CooldownRemainingS = NextBroadcastInterval();
        }

        return emitted;
    }

    public int GetLastDetectedRaidCount(string? coalitionId)
    {
        int idx = FindCoalitionSlot(coalitionId);
        return idx >= 0 ? _coalitions[idx].DetectedRaidCount : 0;
    }

    public int CopyLastDetectedRaids(string? coalitionId, Span<GciDetectedRaid> destination)
    {
        int idx = FindCoalitionSlot(coalitionId);
        if (idx < 0 || destination.IsEmpty) return 0;
        int count = _coalitions[idx].DetectedRaidCount;
        int n = count < destination.Length ? count : destination.Length;
        int baseOffset = idx * MaxRaidsPerCoalition;
        for (int i = 0; i < n; i++) destination[i] = _detectedRaids[baseOffset + i];
        return n;
    }

    public bool IsRadarKnownAlive(int siteId)
    {
        for (int i = 0; i < _trackedRadarCount; i++)
            if (_trackedRadars[i].Used && _trackedRadars[i].SiteId == siteId)
                return _trackedRadars[i].WasAlive;
        return false;
    }

    public void Reset()
    {
        Array.Clear(_trackedRadars, 0, _trackedRadarCount);
        _trackedRadarCount = 0;
        for (int i = 0; i < _coalitionCount; i++)
        {
            _coalitions[i].CooldownRemainingS = 0.0;
            _coalitions[i].DetectedRaidCount = 0;
            _coalitions[i].RaidCursor = 0;
        }
    }

    private int EvaluateCoalitionDetections(
        int coalitionIndex,
        string coalitionId,
        ReadOnlySpan<AaaRadarSiteState> radars,
        ReadOnlySpan<GciAircraftContact> contacts)
    {
        int detectedAny = 0;
        for (int i = 0; i < contacts.Length; i++)
        {
            _contactDetected[i] = false;
            _contactVisited[i] = false;
            _contactRadarIdx[i] = -1;
            _contactDistKm[i] = double.MaxValue;

            ref readonly GciAircraftContact contact = ref contacts[i];
            if (string.IsNullOrWhiteSpace(contact.Coalition)
                || string.Equals(contact.Coalition, coalitionId, StringComparison.OrdinalIgnoreCase))
                continue;

            for (int r = 0; r < radars.Length; r++)
            {
                ref readonly AaaRadarSiteState radar = ref radars[r];
                if (!radar.Alive || !string.Equals(radar.Coalition, coalitionId, StringComparison.OrdinalIgnoreCase))
                    continue;

                if (CanRadarDetect(in radar, in contact, out double distKm, out _) && distKm < _contactDistKm[i])
                {
                    _contactDetected[i] = true;
                    _contactRadarIdx[i] = r;
                    _contactDistKm[i] = distKm;
                }
            }

            if (_contactDetected[i]) detectedAny++;
        }

        if (detectedAny == 0) return 0;

        int baseOffset = coalitionIndex * MaxRaidsPerCoalition;
        int raidCount = 0;
        double clusterRadiusM = RaidClusterRadiusKm * 1000.0;

        for (int seed = 0; seed < contacts.Length && raidCount < MaxRaidsPerCoalition; seed++)
        {
            if (!_contactDetected[seed] || _contactVisited[seed]) continue;

            int head = 0;
            int tail = 0;
            _contactVisited[seed] = true;
            _bfsQueue[tail++] = seed;

            double sumLat = 0.0, sumLon = 0.0, sumAltMsl = 0.0;
            double sumHdgSin = 0.0, sumHdgCos = 0.0;
            int bestRadarIdx = _contactRadarIdx[seed];
            double bestRadarDistKm = _contactDistKm[seed];
            bool hasBombers = false;

            while (head < tail)
            {
                int cur = _bfsQueue[head++];
                ref readonly GciAircraftContact cCur = ref contacts[cur];
                sumLat += cCur.Lat;
                sumLon += cCur.Lon;
                sumAltMsl += cCur.AltitudeMslM;
                double hRad = OperationDefinition.NormalizeDegrees(cCur.HeadingDeg) * DeterministicMath.DegToRad;
                sumHdgSin += DeterministicMath.Sin(hRad);
                sumHdgCos += DeterministicMath.Cos(hRad);
                if (cCur.IsBomber) hasBombers = true;
                if (_contactDistKm[cur] < bestRadarDistKm)
                {
                    bestRadarDistKm = _contactDistKm[cur];
                    bestRadarIdx = _contactRadarIdx[cur];
                }

                for (int next = 0; next < contacts.Length; next++)
                {
                    if (!_contactDetected[next] || _contactVisited[next]) continue;
                    double sepM = SpawnSlotManager.HorizontalDistanceMeters(cCur.Lat, cCur.Lon, contacts[next].Lat, contacts[next].Lon);
                    if (sepM <= clusterRadiusM)
                    {
                        _contactVisited[next] = true;
                        _bfsQueue[tail++] = next;
                    }
                }
            }

            int memberCount = tail;
            double centroidLat = sumLat / memberCount;
            double centroidLon = sumLon / memberCount;
            double meanAltMsl = sumAltMsl / memberCount;
            double meanHdgDeg = (sumHdgSin * sumHdgSin + sumHdgCos * sumHdgCos) > 1e-12
                ? OperationDefinition.NormalizeDegrees(DeterministicMath.Atan2(sumHdgSin, sumHdgCos) / DeterministicMath.DegToRad)
                : 0.0;

            ref readonly AaaRadarSiteState refRadar = ref radars[bestRadarIdx];
            ComputeBearingAndDistanceMeters(refRadar.Lat, refRadar.Lon, centroidLat, centroidLon, out double brgDeg, out double distM);

            byte clampedSize = (byte)(memberCount > 255 ? 255 : memberCount);
            GciRaidSize raidSize = ClassifyRaidSize(clampedSize);
            OnlineGciCalloutKind calloutKind = hasBombers
                ? OnlineGciCalloutKind.BomberRaid
                : OnlineGciCalloutKind.BanditVector;

            // Spec 0172: tag the raid with the operation sector nearest to the actual enemy centroid,
            // NOT the home sector of the distant EWR radar station that detected it.
            string raidSectorId = ResolveNearestSectorIdForCentroid(centroidLat, centroidLon, refRadar.SectorId ?? string.Empty);

            _detectedRaids[baseOffset + raidCount++] = new GciDetectedRaid(
                coalitionId,
                calloutKind,
                RoundBearingToNearestTenDegrees(brgDeg),
                (ushort)DeterministicMath.Clamp(DeterministicMath.Floor(distM * 0.001 + 0.5), 0.0, 2000.0),
                AltitudeMetersToAngels(meanAltMsl),
                HeadingToOctant(meanHdgDeg),
                clampedSize,
                raidSize,
                raidSectorId,
                refRadar.SiteId < 0 ? 0 : refRadar.SiteId,
                hasBombers,
                centroidLat,
                centroidLon,
                HasCentroid: true);
        }

        return raidCount;
    }

    private string ResolveNearestSectorIdForCentroid(double lat, double lon, string fallbackSectorId)
    {
        if (_operation is null || _operation.Sectors.Length == 0)
            return fallbackSectorId;

        int best = 0;
        double bestDist = double.MaxValue;
        for (int i = 0; i < _operation.Sectors.Length; i++)
        {
            double d = SpawnSlotManager.HorizontalDistanceMeters(lat, lon, _operation.Sectors[i].Lat, _operation.Sectors[i].Lon);
            if (d < bestDist)
            {
                bestDist = d;
                best = i;
            }
        }

        return _operation.Sectors[best].Id;
    }

    private int PickHighestPriorityRaid(int baseOffset, int raidCount, int cursor)
    {
        int bestIdx = cursor % raidCount;
        int bestScore = int.MinValue;
        for (int i = 0; i < raidCount; i++)
        {
            int idx = (cursor + i) % raidCount;
            ref readonly GciDetectedRaid r = ref _detectedRaids[baseOffset + idx];
            int score = (r.HasBombers ? 500 : 0) + r.ContactSize * 20 - r.RangeKm;
            if (score > bestScore) { bestScore = score; bestIdx = idx; }
        }

        return bestIdx;
    }

    private int FindOrRegisterTrackedRadar(int siteId, bool alive, out bool transitionedToDead)
    {
        transitionedToDead = false;
        for (int i = 0; i < _trackedRadarCount; i++)
        {
            if (_trackedRadars[i].Used && _trackedRadars[i].SiteId == siteId)
            {
                if (_trackedRadars[i].WasAlive && !alive) transitionedToDead = true;
                _trackedRadars[i].WasAlive = alive;
                return i;
            }
        }

        if (_trackedRadarCount < _trackedRadars.Length)
        {
            int idx = _trackedRadarCount++;
            _trackedRadars[idx] = new TrackedRadarSlot { Used = true, SiteId = siteId, WasAlive = alive };
            return idx;
        }

        return -1;
    }

    private int FindCoalitionSlot(string? coalitionId)
    {
        if (string.IsNullOrWhiteSpace(coalitionId)) return -1;
        for (int i = 0; i < _coalitionCount; i++)
            if (_coalitions[i].Used && string.Equals(_coalitions[i].CoalitionId, coalitionId, StringComparison.OrdinalIgnoreCase))
                return i;
        return -1;
    }

    private int EnsureCoalitionSlot(string coalitionId)
    {
        int existing = FindCoalitionSlot(coalitionId);
        if (existing >= 0) return existing;
        if (_coalitionCount >= _coalitions.Length) return -1;
        int idx = _coalitionCount++;
        _coalitions[idx] = new CoalitionSlot { Used = true, CoalitionId = coalitionId };
        return idx;
    }

    private double NextBroadcastInterval()
    {
        if (_maxIntervalS <= _minIntervalS) return _minIntervalS;
        return _minIntervalS + _rng.NextDouble() * (_maxIntervalS - _minIntervalS);
    }

    private static string ResolveCoalitionId(AaaFaction faction, OperationDefinition? operation)
    {
        if (faction == AaaFaction.Neutral) return string.Empty;
        string canonical = faction == AaaFaction.Allied ? "allies" : "axis";
        if (operation is null) return canonical;
        int idx = operation.FindCoalitionIndex(canonical);
        if (idx >= 0) return operation.Coalitions[idx].Id;
        if (faction == AaaFaction.Allied)
        {
            idx = operation.FindCoalitionIndex("allied");
            if (idx >= 0) return operation.Coalitions[idx].Id;
        }

        return canonical;
    }
}
