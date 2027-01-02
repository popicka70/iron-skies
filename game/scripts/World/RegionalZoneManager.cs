using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

internal readonly record struct RegionalZoneInstallState(
    RegionalZoneDescriptor Zone,
    bool GeodeticPackInstalled,
    bool StructuresInstalled,
    bool ForestsInstalled)
{
    internal bool IsAnyInstalled => GeodeticPackInstalled || StructuresInstalled || ForestsInstalled;
}

/// <summary>
/// Manages dynamic proximity-based mount/unmount lifecycle state for installed native-CRS
/// regional scenery zones on the universal <c>earth-globe</c> theatre (ADR-0076, Spec 0192).
/// Transforms native zone CRS coordinates to WGS84 ECEF without re-baking regional packs.
/// </summary>
internal sealed class RegionalZoneManager
{
    private readonly Func<RegionalZoneDescriptor, RegionalZoneInstallState> _probeInstalled;
    private readonly List<RegionalZoneDescriptor> _installedZones = new();
    private readonly List<RegionalZoneDescriptor> _activeZones = new();
    private bool[] _installedFlags;
    private bool[] _candidateActiveFlags;
    private bool[] _activeFlags;

    internal RegionalZoneRegistry Registry { get; }
    internal IReadOnlyList<RegionalZoneDescriptor> InstalledZones => _installedZones;
    internal IReadOnlyList<RegionalZoneDescriptor> ActiveZones => _activeZones;

    internal event Action<RegionalZoneDescriptor>? ZoneActivated;
    internal event Action<RegionalZoneDescriptor>? ZoneDeactivated;

    internal RegionalZoneManager(
        RegionalZoneRegistry? registry = null,
        Func<RegionalZoneDescriptor, RegionalZoneInstallState>? probeInstalled = null)
    {
        Registry = registry ?? RegionalZoneRegistry.Default;
        _probeInstalled = probeInstalled ?? ProbeLocalInstallState;
        int count = Registry.Count;
        _installedFlags = new bool[count];
        _candidateActiveFlags = new bool[count];
        _activeFlags = new bool[count];
        RefreshInstalledZones();
    }

    internal static RegionalZoneInstallState ProbeLocalInstallState(RegionalZoneDescriptor zone)
    {
        bool geodetic = !string.IsNullOrEmpty(zone.PackSubdir)
            && (FileAccess.FileExists($"user://terrain/{zone.PackSubdir}/catalog.json")
                || FileAccess.FileExists($"res://assets/terrain/{zone.PackSubdir}/catalog.json"));

        bool structures = zone.SupportsStructures
            && (FileAccess.FileExists($"res://assets/terrain/{zone.Id}/structures/manifest.json")
                || (string.Equals(zone.Id, RegionalZoneRegistry.EuropeZoneId, StringComparison.OrdinalIgnoreCase)
                    && FileAccess.FileExists("res://assets/terrain/normandy-1944/structures/manifest.json")));

        bool forests = zone.SupportsForests
            && (FileAccess.FileExists($"res://assets/terrain/{zone.Id}/forests/manifest.json")
                || (string.Equals(zone.Id, RegionalZoneRegistry.EuropeZoneId, StringComparison.OrdinalIgnoreCase)
                    && FileAccess.FileExists("res://assets/terrain/normandy-1944/forests/manifest.json")));

        return new RegionalZoneInstallState(zone, geodetic, structures, forests);
    }

    internal static IReadOnlyList<RegionalZoneDescriptor> DetectInstalledZones(
        RegionalZoneRegistry? registry = null)
    {
        RegionalZoneRegistry reg = registry ?? RegionalZoneRegistry.Default;
        var result = new List<RegionalZoneDescriptor>(reg.Count);
        for (int i = 0; i < reg.Count; i++)
        {
            RegionalZoneDescriptor zone = reg.GetAt(i);
            if (ProbeLocalInstallState(zone).IsAnyInstalled)
            {
                result.Add(zone);
            }
        }

        return result;
    }

    internal void RefreshInstalledZones()
    {
        EnsureBufferSizes();
        _installedZones.Clear();
        bool activeChanged = false;
        for (int i = 0; i < Registry.Count; i++)
        {
            RegionalZoneDescriptor zone = Registry.GetAt(i);
            bool installed = _probeInstalled(zone).IsAnyInstalled;
            _installedFlags[i] = installed;
            if (installed)
            {
                _installedZones.Add(zone);
            }
            else if (_activeFlags[i])
            {
                _activeFlags[i] = false;
                activeChanged = true;
                ZoneDeactivated?.Invoke(zone);
            }
        }

        if (activeChanged)
        {
            RebuildActiveZoneList();
        }
    }

    internal bool IsZoneInstalled(string? zoneId)
    {
        int index = IndexOfZone(zoneId);
        return index >= 0 && _installedFlags[index];
    }

    internal bool IsZoneActive(string? zoneId)
    {
        int index = IndexOfZone(zoneId);
        return index >= 0 && _activeFlags[index];
    }

    /// <summary>Updates active zones for one observer using registry hysteresis (0 B steady-state).</summary>
    internal void UpdateObservers(double observerLatDeg, double observerLonDeg)
    {
        EnsureBufferSizes();
        Registry.EvaluateActiveZones(observerLatDeg, observerLonDeg, _candidateActiveFlags);
        ApplyCandidateTransitions();
    }

    /// <summary>Updates active zones for multiple observers/server AOs (0 B steady-state).</summary>
    internal void UpdateObservers(ReadOnlySpan<ObserverGeoPoint> observers)
    {
        EnsureBufferSizes();
        Registry.EvaluateActiveZones(observers, _candidateActiveFlags);
        ApplyCandidateTransitions();
    }

    internal void UnmountAll()
    {
        EnsureBufferSizes();
        bool changed = false;
        for (int i = 0; i < Registry.Count; i++)
        {
            _candidateActiveFlags[i] = false;
            if (_activeFlags[i])
            {
                _activeFlags[i] = false;
                changed = true;
                ZoneDeactivated?.Invoke(Registry.GetAt(i));
            }
        }

        if (changed)
        {
            _activeZones.Clear();
        }
    }

    /// <summary>
    /// Transforms native zone CRS coordinates <c>(zoneEast, zoneNorth, heightMeters)</c>
    /// through <c>zone CRS -&gt; WGS84 -&gt; ECEF</c>. When <paramref name="datum"/> is supplied,
    /// orthometric MSL height is shifted by the EGM2008 geoid undulation.
    /// </summary>
    internal static Vec3 ZoneCrsToEcef(
        RegionalZoneDescriptor zone,
        double zoneEast,
        double zoneNorth,
        double heightMeters = 0.0,
        GlobeDatum? datum = null)
    {
        if (!TryZoneCrsToEcef(zone, zoneEast, zoneNorth, heightMeters, out Vec3 ecef, datum))
        {
            throw new ArgumentOutOfRangeException(
                nameof(zoneEast),
                $"Coordinates ({zoneEast}, {zoneNorth}) are outside supported {zone.Crs} bounds for zone '{zone.Id}'.");
        }

        return ecef;
    }

    /// <summary>
    /// Transforms zone-local origin-relative coordinates <c>(localEast, localNorth, heightMeters)</c>
    /// into WGS84 ECEF via the zone's native CRS and origin.
    /// </summary>
    internal static Vec3 ZoneLocalToEcef(
        RegionalZoneDescriptor zone,
        double localEast,
        double localNorth,
        double heightMeters = 0.0,
        GlobeDatum? datum = null) =>
        ZoneCrsToEcef(
            zone,
            zone.OriginEasting + localEast,
            zone.OriginNorthing + localNorth,
            heightMeters,
            datum);

    internal static bool TryZoneCrsToEcef(
        RegionalZoneDescriptor zone,
        double zoneEast,
        double zoneNorth,
        double heightMeters,
        out Vec3 ecef,
        GlobeDatum? datum = null)
    {
        if (!double.IsFinite(zoneEast) || !double.IsFinite(zoneNorth) || !double.IsFinite(heightMeters))
        {
            ecef = default;
            return false;
        }

        GlobeGeodesy.Projection projection = GlobeGeodesy.ProjectionForCrs(zone.Crs);
        if (!GlobeGeodesy.TryUnproject(zoneEast, zoneNorth, projection, out GlobeGeodesy.Geodetic geo, heightMeters))
        {
            ecef = default;
            return false;
        }

        if (datum is not null && datum.TryUndulation(geo.Latitude, geo.Longitude, out double undulation, renderEdge: true))
        {
            geo = geo with { Height = geo.Height + undulation };
        }

        ecef = GlobeGeodesy.ToEcef(geo);
        return true;
    }

    private void ApplyCandidateTransitions()
    {
        int count = Registry.Count;
        bool changed = false;
        for (int i = 0; i < count; i++)
        {
            bool wantActive = _installedFlags[i] && _candidateActiveFlags[i];
            if (wantActive == _activeFlags[i])
            {
                continue;
            }

            _activeFlags[i] = wantActive;
            changed = true;
            RegionalZoneDescriptor zone = Registry.GetAt(i);
            if (wantActive)
            {
                ZoneActivated?.Invoke(zone);
            }
            else
            {
                ZoneDeactivated?.Invoke(zone);
            }
        }

        if (changed)
        {
            RebuildActiveZoneList();
        }
    }

    private void RebuildActiveZoneList()
    {
        _activeZones.Clear();
        for (int i = 0; i < Registry.Count; i++)
        {
            if (_activeFlags[i])
            {
                _activeZones.Add(Registry.GetAt(i));
            }
        }
    }

    private void EnsureBufferSizes()
    {
        int count = Registry.Count;
        if (_installedFlags.Length == count)
        {
            return;
        }

        Array.Resize(ref _installedFlags, count);
        Array.Resize(ref _candidateActiveFlags, count);
        Array.Resize(ref _activeFlags, count);
    }

    private int IndexOfZone(string? zoneId)
    {
        if (string.IsNullOrWhiteSpace(zoneId))
        {
            return -1;
        }

        for (int i = 0; i < Registry.Count; i++)
        {
            if (string.Equals(Registry.GetAt(i).Id, zoneId, StringComparison.OrdinalIgnoreCase))
            {
                return i;
            }
        }

        return -1;
    }
}
