using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Geographic observer position (WGS84 decimal degrees) used when evaluating
/// active regional scenery zones for single-player or multi-AO servers.
/// </summary>
public readonly record struct ObserverGeoPoint(double LatDeg, double LonDeg);

/// <summary>
/// Metadata descriptor for a native-CRS regional scenery zone ("scenery island")
/// mounted dynamically on the universal round-Earth globe (ADR-0076, Spec 0192).
/// </summary>
public sealed record RegionalZoneDescriptor(
    string Id,
    string DisplayName,
    string Crs,
    double OriginEasting,
    double OriginNorthing,
    double MinLatDeg,
    double MaxLatDeg,
    double MinLonDeg,
    double MaxLonDeg,
    double ActivationRadiusKm = RegionalZoneRegistry.DefaultActivationRadiusKm,
    double DeactivationRadiusKm = RegionalZoneRegistry.DefaultDeactivationRadiusKm,
    string PackSubdir = "",
    bool SupportsStructures = false,
    bool SupportsForests = false,
    bool SupportsWaterways = false,
    bool SupportsDetail30m = false);

/// <summary>
/// Engine-free registry and hysteresis evaluator for native-CRS regional scenery zones.
/// Pure <see cref="double"/> + <see cref="DeterministicMath"/>; zero steady-state allocations.
/// </summary>
public sealed class RegionalZoneRegistry
{
    public const string EuropeZoneId = "europe-1944";
    public const string SolomonsZoneId = "solomons-1942";
    public const string PacificZoneId = "pacific-1942";
    public const double DefaultActivationRadiusKm = 250.0;
    public const double DefaultDeactivationRadiusKm = 300.0;
    private const double EarthMeanRadiusKm = 6371.0088;

    public static readonly RegionalZoneDescriptor EuropeZone = new(
        Id: EuropeZoneId,
        DisplayName: "Europe & North Africa",
        Crs: AirfieldCatalog.EuropeCrs,
        OriginEasting: AirfieldCatalog.DefaultEuropeOriginEasting,
        OriginNorthing: AirfieldCatalog.DefaultEuropeOriginNorthing,
        MinLatDeg: 26.0,
        MaxLatDeg: 64.0,
        MinLonDeg: -14.0,
        MaxLonDeg: 42.0,
        ActivationRadiusKm: DefaultActivationRadiusKm,
        DeactivationRadiusKm: DefaultDeactivationRadiusKm,
        PackSubdir: "europe-geodetic-1944",
        SupportsStructures: true,
        SupportsForests: true,
        SupportsWaterways: true,
        SupportsDetail30m: true);

    public static readonly RegionalZoneDescriptor SolomonsZone = new(
        Id: SolomonsZoneId,
        DisplayName: "Solomon Islands 1942",
        Crs: AirfieldCatalog.SolomonsCrs,
        OriginEasting: AirfieldCatalog.DefaultSolomonsOriginEasting,
        OriginNorthing: AirfieldCatalog.DefaultSolomonsOriginNorthing,
        MinLatDeg: -12.0,
        MaxLatDeg: -5.0,
        MinLonDeg: 154.0,
        MaxLonDeg: 163.0,
        ActivationRadiusKm: DefaultActivationRadiusKm,
        DeactivationRadiusKm: DefaultDeactivationRadiusKm,
        PackSubdir: "solomons-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true,
        SupportsWaterways: false,
        SupportsDetail30m: false);

    public static readonly RegionalZoneDescriptor SingaporeZone = new(
        Id: "singapore-1942",
        DisplayName: "Singapore & Johor 1942",
        Crs: "EPSG:32648",
        OriginEasting: 368722.413,
        OriginNorthing: 149247.692,
        MinLatDeg: 0.9,
        MaxLatDeg: 1.8,
        MinLonDeg: 103.4,
        MaxLonDeg: 104.6,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor ManilaZone = new(
        Id: "manila-1942",
        DisplayName: "Manila Bay & Clark 1942",
        Crs: "EPSG:32651",
        OriginEasting: 263105.982,
        OriginNorthing: 1626299.610,
        MinLatDeg: 13.9,
        MaxLatDeg: 15.6,
        MinLonDeg: 119.9,
        MaxLonDeg: 121.6,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor LeyteZone = new(
        Id: "leyte-1942",
        DisplayName: "Leyte Gulf 1942",
        Crs: "EPSG:32651",
        OriginEasting: 718529.113,
        OriginNorthing: 1216707.409,
        MinLatDeg: 10.4,
        MaxLatDeg: 11.6,
        MinLonDeg: 124.4,
        MaxLonDeg: 125.6,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor RabaulZone = new(
        Id: "rabaul-1942",
        DisplayName: "Rabaul & New Britain 1942",
        Crs: "EPSG:32756",
        OriginEasting: 400121.995,
        OriginNorthing: 9530180.525,
        MinLatDeg: -4.7,
        MaxLatDeg: -3.8,
        MinLonDeg: 151.4,
        MaxLonDeg: 152.6,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor PortMoresbyZone = new(
        Id: "port-moresby-1942",
        DisplayName: "Port Moresby 1942",
        Crs: "EPSG:32755",
        OriginEasting: 521954.999,
        OriginNorthing: 8955390.169,
        MinLatDeg: -10.0,
        MaxLatDeg: -8.9,
        MinLonDeg: 146.8,
        MaxLonDeg: 147.8,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor GuamMarianasZone = new(
        Id: "guam-marianas-1942",
        DisplayName: "Guam & Marianas 1942",
        Crs: "EPSG:32655",
        OriginEasting: 305843.180,
        OriginNorthing: 1581658.710,
        MinLatDeg: 13.1,
        MaxLatDeg: 15.5,
        MinLonDeg: 144.4,
        MaxLonDeg: 146.0,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor IwoJimaZone = new(
        Id: "iwo-jima-1942",
        DisplayName: "Iwo Jima 1942",
        Crs: "EPSG:32654",
        OriginEasting: 532348.478,
        OriginNorthing: 2740625.682,
        MinLatDeg: 24.5,
        MaxLatDeg: 25.0,
        MinLonDeg: 141.0,
        MaxLonDeg: 141.6,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor MidwayZone = new(
        Id: "midway-1942",
        DisplayName: "Midway Atoll 1942",
        Crs: "EPSG:32601",
        OriginEasting: 462709.972,
        OriginNorthing: 3120523.957,
        MinLatDeg: 28.0,
        MaxLatDeg: 28.5,
        MinLonDeg: -177.6,
        MaxLonDeg: -177.1,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    public static readonly RegionalZoneDescriptor PearlHarborZone = new(
        Id: "pearl-harbor-1942",
        DisplayName: "Pearl Harbor & Oahu 1942",
        Crs: "EPSG:32604",
        OriginEasting: 605690.520,
        OriginNorthing: 2372295.749,
        MinLatDeg: 21.1,
        MaxLatDeg: 21.9,
        MinLonDeg: -158.5,
        MaxLonDeg: -157.5,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    private static RegionalZoneDescriptor PacificHub(
        string id,
        string displayName,
        string crs,
        double originEasting,
        double originNorthing,
        double minLatDeg,
        double maxLatDeg,
        double minLonDeg,
        double maxLonDeg) => new(
        Id: id,
        DisplayName: displayName,
        Crs: crs,
        OriginEasting: originEasting,
        OriginNorthing: originNorthing,
        MinLatDeg: minLatDeg,
        MaxLatDeg: maxLatDeg,
        MinLonDeg: minLonDeg,
        MaxLonDeg: maxLonDeg,
        ActivationRadiusKm: 180.0,
        DeactivationRadiusKm: 220.0,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: true,
        SupportsForests: true);

    private static readonly RegionalZoneDescriptor[] ExtendedPacificZones =
    [
        PacificHub("okinawa-1942", "Okinawa & Ryukyus 1942", "EPSG:32652", 378263.701, 2915020.388, 26.0, 27.0, 127.2, 128.4),
        PacificHub("surabaya-1942", "Surabaya & Madura Strait 1942", "EPSG:32749", 692122.163, 9201564.059, -7.55, -6.9, 112.4, 113.15),
        PacificHub("batavia-1942", "Batavia & West Java 1942", "EPSG:32748", 704716.786, 9319859.896, -6.45, -5.9, 106.5, 107.2),
        PacificHub("balikpapan-1942", "Balikpapan & Makassar Strait 1942", "EPSG:32750", 487762.733, 9859626.350, -1.7, -0.8, 116.4, 117.4),
        PacificHub("kota-bharu-1942", "Kota Bharu & North Malaya 1942", "EPSG:32648", 200070.050, 682759.584, 5.6, 6.6, 101.7, 102.9),
        PacificHub("kuantan-1942", "Kuantan & East Malaya 1942", "EPSG:32648", 301215.964, 418014.415, 3.3, 4.3, 102.6, 103.8),
        PacificHub("cebu-1942", "Cebu & Central Visayas 1942", "EPSG:32651", 599633.588, 1142040.706, 9.8, 10.9, 123.3, 124.35),
        PacificHub("mindanao-1942", "Mindanao (Davao & Del Monte) 1942", "EPSG:32651", 748158.759, 857317.457, 6.6, 8.9, 124.3, 126.2),
        PacificHub("palawan-1942", "Palawan & Puerto Princesa 1942", "EPSG:32650", 693068.276, 1077167.980, 9.2, 10.3, 118.2, 119.3),
        PacificHub("lae-1942", "Lae & Huon Gulf 1942", "EPSG:32755", 500000.000, 9256098.529, -7.3, -6.2, 146.4, 147.6),
        PacificHub("dobodura-1942", "Dobodura & Buna-Gona 1942", "EPSG:32755", 649593.731, 9031410.956, -9.2, -8.2, 147.85, 148.9),
        PacificHub("milne-bay-1942", "Milne Bay 1942", "EPSG:32756", 207561.858, 8859092.335, -10.8, -9.8, 149.8, 150.9),
        PacificHub("kavieng-1942", "Kavieng & New Ireland 1942", "EPSG:32756", 256493.742, 9714620.984, -3.1, -2.1, 150.3, 151.3),
        PacificHub("peleliu-1942", "Peleliu & Palau 1942", "EPSG:32653", 414950.208, 773818.516, 6.8, 7.8, 133.9, 134.8),
        PacificHub("truk-1942", "Truk Lagoon (Chuuk) 1942", "EPSG:32656", 371989.168, 821451.906, 7.0, 7.8, 151.4, 152.3),
        PacificHub("eniwetok-1942", "Eniwetok Atoll 1942", "EPSG:32658", 208560.327, 1254909.771, 11.1, 11.8, 161.9, 162.6),
        PacificHub("kwajalein-1942", "Kwajalein Atoll 1942", "EPSG:32658", 800401.550, 964982.002, 8.5, 9.5, 166.7, 167.9),
        PacificHub("tarawa-1942", "Tarawa Atoll 1942", "EPSG:32659", 716967.587, 150408.802, 1.1, 1.7, 172.6, 173.4),
        PacificHub("wake-1942", "Wake Atoll 1942", "EPSG:32658", 672337.587, 2132623.844, 19.1, 19.5, 166.4, 166.9),
        PacificHub("kauai-1942", "Kauai & Niihau 1942", "EPSG:32604", 443235.868, 2435142.831, 21.8, 22.3, -160.1, -159.2),
        PacificHub("maui-1942", "Maui & Molokai 1942", "EPSG:32604", 767341.836, 2313220.358, 20.5, 21.3, -157.3, -155.95),
        PacificHub("hawaii-big-island-1942", "Hawaii Big Island 1942", "EPSG:32605", 243206.240, 2182350.353, 18.8, 20.3, -156.1, -154.7),
    ];

    public static readonly RegionalZoneDescriptor PacificZone = new(
        Id: PacificZoneId,
        DisplayName: "Pacific Theatre 1942",
        Crs: AirfieldCatalog.Wgs84Crs,
        OriginEasting: 0.0,
        OriginNorthing: 0.0,
        MinLatDeg: -14.0,
        MaxLatDeg: 29.0,
        MinLonDeg: 99.0,
        MaxLonDeg: -153.0,
        ActivationRadiusKm: DefaultActivationRadiusKm,
        DeactivationRadiusKm: DefaultDeactivationRadiusKm,
        PackSubdir: "pacific-geodetic-1942",
        SupportsStructures: false,
        SupportsForests: false,
        SupportsWaterways: false,
        SupportsDetail30m: false);

    public static RegionalZoneRegistry Default { get; } = CreateDefault();

    private readonly List<RegionalZoneDescriptor> _zones = new();
    private RegionalZoneDescriptor[] _zoneArray = Array.Empty<RegionalZoneDescriptor>();

    public int Count => _zoneArray.Length;
    public IReadOnlyList<RegionalZoneDescriptor> Zones => _zoneArray;

    public static RegionalZoneRegistry CreateDefault()
    {
        var registry = new RegionalZoneRegistry();
        registry.Register(EuropeZone);
        registry.Register(SolomonsZone);
        registry.Register(SingaporeZone);
        registry.Register(ManilaZone);
        registry.Register(LeyteZone);
        registry.Register(RabaulZone);
        registry.Register(PortMoresbyZone);
        registry.Register(GuamMarianasZone);
        registry.Register(IwoJimaZone);
        registry.Register(MidwayZone);
        registry.Register(PearlHarborZone);
        for (int i = 0; i < ExtendedPacificZones.Length; i++)
        {
            registry.Register(ExtendedPacificZones[i]);
        }

        registry.Register(PacificZone);
        return registry;
    }

    public RegionalZoneDescriptor GetAt(int index) => _zoneArray[index];

    public bool TryGetZone(string? id, out RegionalZoneDescriptor? zone)
    {
        if (!string.IsNullOrWhiteSpace(id))
        {
            RegionalZoneDescriptor[] zones = _zoneArray;
            for (int i = 0; i < zones.Length; i++)
            {
                if (string.Equals(zones[i].Id, id, StringComparison.OrdinalIgnoreCase))
                {
                    zone = zones[i];
                    return true;
                }
            }
        }

        zone = null;
        return false;
    }

    public void Register(RegionalZoneDescriptor zone)
    {
        ArgumentNullException.ThrowIfNull(zone);
        if (string.IsNullOrWhiteSpace(zone.Id))
        {
            throw new ArgumentException("Regional zone id must not be empty.", nameof(zone));
        }

        if (string.IsNullOrWhiteSpace(zone.Crs))
        {
            throw new ArgumentException($"Regional zone '{zone.Id}' must declare a CRS.", nameof(zone));
        }

        if (!double.IsFinite(zone.MinLatDeg) || !double.IsFinite(zone.MaxLatDeg)
            || zone.MinLatDeg < -90.0 || zone.MaxLatDeg > 90.0 || zone.MinLatDeg > zone.MaxLatDeg)
        {
            throw new ArgumentOutOfRangeException(nameof(zone), $"Invalid latitude bounds for zone '{zone.Id}'.");
        }

        if (!double.IsFinite(zone.MinLonDeg) || !double.IsFinite(zone.MaxLonDeg))
        {
            throw new ArgumentOutOfRangeException(nameof(zone), $"Invalid longitude bounds for zone '{zone.Id}'.");
        }

        if (!double.IsFinite(zone.ActivationRadiusKm) || zone.ActivationRadiusKm < 0.0
            || !double.IsFinite(zone.DeactivationRadiusKm) || zone.DeactivationRadiusKm < zone.ActivationRadiusKm)
        {
            throw new ArgumentOutOfRangeException(
                nameof(zone),
                $"Zone '{zone.Id}' must satisfy 0 <= ActivationRadiusKm <= DeactivationRadiusKm.");
        }

        int existingIndex = -1;
        for (int i = 0; i < _zones.Count; i++)
        {
            if (string.Equals(_zones[i].Id, zone.Id, StringComparison.OrdinalIgnoreCase))
            {
                existingIndex = i;
                break;
            }
        }

        if (existingIndex >= 0)
        {
            _zones[existingIndex] = zone;
        }
        else
        {
            _zones.Add(zone);
        }

        _zoneArray = _zones.ToArray();
    }

    /// <summary>Wraps any finite longitude in degrees into <c>[-180, 180)</c>.</summary>
    public static double WrapLonDeg(double lonDeg)
    {
        double wrapped = lonDeg - 360.0 * DeterministicMath.Floor((lonDeg + 180.0) / 360.0);
        return wrapped >= 180.0 ? wrapped - 360.0 : wrapped;
    }

    /// <summary>Great-circle spherical distance between two WGS84 lat/lon points in km.</summary>
    public static double GreatCircleDistanceKm(
        double lat1Deg, double lon1Deg, double lat2Deg, double lon2Deg)
    {
        double lat1Rad = DeterministicMath.Clamp(lat1Deg, -90.0, 90.0) * DeterministicMath.DegToRad;
        double lat2Rad = DeterministicMath.Clamp(lat2Deg, -90.0, 90.0) * DeterministicMath.DegToRad;
        double dLonRad = WrapLonDeg(lon2Deg - lon1Deg) * DeterministicMath.DegToRad;
        return GreatCircleDistanceKmRad(lat1Rad, lat2Rad, dLonRad);
    }

    /// <summary>
    /// Antimeridian-safe shortest spherical distance (km) from an observer to the
    /// lat/lon envelope of <paramref name="zone"/>. Returns <c>0</c> inside the envelope.
    /// Zones with <c>MinLonDeg &gt; MaxLonDeg</c> are treated as crossing ±180°.
    /// </summary>
    public static double DistanceToZoneKm(RegionalZoneDescriptor zone, double latDeg, double lonDeg)
    {
        if (!double.IsFinite(latDeg) || !double.IsFinite(lonDeg))
        {
            return double.PositiveInfinity;
        }

        double obsLatDeg = DeterministicMath.Clamp(latDeg, -90.0, 90.0);
        double obsLonDeg = WrapLonDeg(lonDeg);
        bool fullLonSpan = zone.MaxLonDeg - zone.MinLonDeg >= 360.0;
        double minLon = WrapLonDeg(zone.MinLonDeg);
        double maxLon = WrapLonDeg(zone.MaxLonDeg);
        bool lonInside = fullLonSpan
            || (minLon <= maxLon
                ? (obsLonDeg >= minLon && obsLonDeg <= maxLon)
                : (obsLonDeg >= minLon || obsLonDeg <= maxLon));

        if (lonInside && obsLatDeg >= zone.MinLatDeg && obsLatDeg <= zone.MaxLatDeg)
        {
            return 0.0;
        }

        double obsLatRad = obsLatDeg * DeterministicMath.DegToRad;
        double minLatRad = zone.MinLatDeg * DeterministicMath.DegToRad;
        double maxLatRad = zone.MaxLatDeg * DeterministicMath.DegToRad;
        double bestKm = double.PositiveInfinity;

        if (lonInside)
        {
            double clampedLatRad = DeterministicMath.Clamp(obsLatRad, minLatRad, maxLatRad);
            bestKm = GreatCircleDistanceKmRad(obsLatRad, clampedLatRad, 0.0);
        }

        if (!fullLonSpan)
        {
            double sinObsLat = DeterministicMath.Sin(obsLatRad);
            double cosObsLat = DeterministicMath.Cos(obsLatRad);
            double dMinLon = DistanceToMeridianArcKm(
                obsLatRad, obsLonDeg, sinObsLat, cosObsLat, minLon, minLatRad, maxLatRad);
            double dMaxLon = DistanceToMeridianArcKm(
                obsLatRad, obsLonDeg, sinObsLat, cosObsLat, maxLon, minLatRad, maxLatRad);
            bestKm = DeterministicMath.Min(bestKm, DeterministicMath.Min(dMinLon, dMaxLon));
        }

        return bestKm;
    }

    public int EvaluateActiveZones(
        double observerLatDeg,
        double observerLonDeg,
        Span<bool> activeInOut) =>
        EvaluateActiveZones(observerLatDeg, observerLonDeg, activeInOut, activeInOut);

    public int EvaluateActiveZones(
        double observerLatDeg,
        double observerLonDeg,
        ReadOnlySpan<bool> currentlyActive,
        Span<bool> nextActive)
    {
        RegionalZoneDescriptor[] zones = _zoneArray;
        EnsureCapacity(zones.Length, currentlyActive.Length, nextActive.Length);

        int activeCount = 0;
        for (int i = 0; i < zones.Length; i++)
        {
            RegionalZoneDescriptor zone = zones[i];
            double distKm = DistanceToZoneKm(zone, observerLatDeg, observerLonDeg);
            double thresholdKm = currentlyActive[i] ? zone.DeactivationRadiusKm : zone.ActivationRadiusKm;
            bool isActive = distKm <= thresholdKm;
            nextActive[i] = isActive;
            if (isActive)
            {
                activeCount++;
            }
        }

        return activeCount;
    }

    public int EvaluateActiveZones(
        ReadOnlySpan<ObserverGeoPoint> observers,
        Span<bool> activeInOut) =>
        EvaluateActiveZones(observers, activeInOut, activeInOut);

    public int EvaluateActiveZones(
        ReadOnlySpan<ObserverGeoPoint> observers,
        ReadOnlySpan<bool> currentlyActive,
        Span<bool> nextActive)
    {
        RegionalZoneDescriptor[] zones = _zoneArray;
        EnsureCapacity(zones.Length, currentlyActive.Length, nextActive.Length);

        int activeCount = 0;
        for (int i = 0; i < zones.Length; i++)
        {
            RegionalZoneDescriptor zone = zones[i];
            double minDistKm = double.PositiveInfinity;
            for (int o = 0; o < observers.Length; o++)
            {
                ObserverGeoPoint obs = observers[o];
                double distKm = DistanceToZoneKm(zone, obs.LatDeg, obs.LonDeg);
                if (distKm < minDistKm)
                {
                    minDistKm = distKm;
                    if (minDistKm <= 0.0)
                    {
                        break;
                    }
                }
            }

            double thresholdKm = currentlyActive[i] ? zone.DeactivationRadiusKm : zone.ActivationRadiusKm;
            bool isActive = minDistKm <= thresholdKm;
            nextActive[i] = isActive;
            if (isActive)
            {
                activeCount++;
            }
        }

        return activeCount;
    }

    private static void EnsureCapacity(int zoneCount, int currentLen, int nextLen)
    {
        if (currentLen < zoneCount)
        {
            throw new ArgumentException($"currentlyActive span length {currentLen} < zone count {zoneCount}.");
        }

        if (nextLen < zoneCount)
        {
            throw new ArgumentException($"nextActive span length {nextLen} < zone count {zoneCount}.");
        }
    }

    private static double DistanceToMeridianArcKm(
        double obsLatRad,
        double obsLonDeg,
        double sinObsLat,
        double cosObsLat,
        double edgeLonDeg,
        double minLatRad,
        double maxLatRad)
    {
        double dLonRad = WrapLonDeg(obsLonDeg - edgeLonDeg) * DeterministicMath.DegToRad;
        double cosDLon = DeterministicMath.Cos(dLonRad);
        if (cosDLon > 0.0)
        {
            double optLatRad = DeterministicMath.Clamp(
                DeterministicMath.Atan2(sinObsLat, cosObsLat * cosDLon), minLatRad, maxLatRad);
            return GreatCircleDistanceKmRad(obsLatRad, optLatRad, dLonRad);
        }

        double dMin = GreatCircleDistanceKmRad(obsLatRad, minLatRad, dLonRad);
        double dMax = GreatCircleDistanceKmRad(obsLatRad, maxLatRad, dLonRad);
        return DeterministicMath.Min(dMin, dMax);
    }

    private static double GreatCircleDistanceKmRad(double lat1Rad, double lat2Rad, double dLonRad)
    {
        double sinHalfDLat = DeterministicMath.Sin((lat2Rad - lat1Rad) * 0.5);
        double sinHalfDLon = DeterministicMath.Sin(dLonRad * 0.5);
        double h = sinHalfDLat * sinHalfDLat
            + DeterministicMath.Cos(lat1Rad) * DeterministicMath.Cos(lat2Rad) * sinHalfDLon * sinHalfDLon;
        double clampedH = DeterministicMath.Clamp(h, 0.0, 1.0);
        return 2.0 * EarthMeanRadiusKm * DeterministicMath.Asin(DeterministicMath.Sqrt(clampedH));
    }
}
