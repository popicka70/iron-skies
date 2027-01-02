using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private RegionalZoneDescriptor? _mountedSceneryZone;
    private RegionalZoneAirfieldClearance? _mountedZoneClearance;
    private RegionalZoneTerrainAdapter? _mountedZoneTerrain;

    private RegionalZoneDescriptor? SelectBestSceneryZone(double latDeg, double lonDeg)
    {
        if (_regionalZoneManager is null)
        {
            return null;
        }

        RegionalZoneDescriptor? best = null;
        double bestDist = double.PositiveInfinity;
        IReadOnlyList<RegionalZoneDescriptor> active = _regionalZoneManager.ActiveZones;
        for (int i = 0; i < active.Count; i++)
        {
            RegionalZoneDescriptor zone = active[i];
            // Skip the generic WGS84 Pacific DEM envelope; concrete UTM zones carry forests/structures.
            if (string.Equals(zone.Id, RegionalZoneRegistry.PacificZoneId, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            RegionalZoneInstallState state = RegionalZoneManager.ProbeLocalInstallState(zone);
            if (!state.ForestsInstalled && !state.StructuresInstalled)
            {
                continue;
            }

            double d = RegionalZoneRegistry.DistanceToZoneKm(zone, latDeg, lonDeg);
            if (d < bestDist)
            {
                bestDist = d;
                best = zone;
            }
        }

        return best;
    }

    private void SyncUniversalSceneryZone(double latDeg, double lonDeg, bool immediate)
    {
        if (_renderOrigin.Globe is not { Mode: GlobeCoordinateMode.UniversalTangent } universalGlobe
            || _universalGlobeTerrain is null
            || _worldRoot is null)
        {
            return;
        }

        RegionalZoneDescriptor? desired = SelectBestSceneryZone(latDeg, lonDeg);
        if (desired is null && _mountedSceneryZone is null)
        {
            return;
        }

        if (desired is not null
            && _mountedSceneryZone is not null
            && string.Equals(desired.Id, _mountedSceneryZone.Id, StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        MountUniversalSceneryZone(desired, universalGlobe, immediate);
    }

    private void MountUniversalSceneryZone(
        RegionalZoneDescriptor? zone,
        GlobeRender universalGlobe,
        bool immediate)
    {
        if (_worldRoot is null || _universalGlobeTerrain is null)
        {
            return;
        }

        _mountedSceneryZone = zone;
        if (zone is null)
        {
            _mountedZoneClearance = null;
            _mountedZoneTerrain = null;
            RebuildEmptyUniversalScenery(universalGlobe);
            GD.Print("[regional-zone] unmounted scenery zone (open globe terrain only)");
            return;
        }

        RegionalZoneInstallState state = RegionalZoneManager.ProbeLocalInstallState(zone);
        var zoneTerrain = new RegionalZoneTerrainAdapter(
            zone, _universalGlobeTerrain, _universalAirfieldSurface, () => universalGlobe.Anchor);
        var clearance = RegionalZoneAirfieldClearance.BuildForZone(zone, _universalGlobalAirfields);
        _mountedZoneTerrain = zoneTerrain;
        _mountedZoneClearance = clearance;

        bool wantStructures = state.StructuresInstalled && !HasUserFlag("--no-structures");
        bool wantForests = state.ForestsInstalled && !HasUserFlag("--no-forests");

        if (_structures is not null && IsInstanceValid(_structures))
        {
            _worldRoot.RemoveChild(_structures);
            _structures.QueueFree();
        }

        _structures = new StructureStreamer
        {
            Name = "Structures",
            Globe = universalGlobe,
            ActiveZone = zone,
            ZoneAirfieldClearance = clearance,
        };
        _worldRoot.AddChild(_structures);
        if (wantStructures)
        {
            string[]? regionFilter = string.Equals(zone.Id, RegionalZoneRegistry.EuropeZoneId, StringComparison.OrdinalIgnoreCase)
                ? null
                : new[] { zone.Id };
            bool excludePacificFromEurope = regionFilter is null;
            _structures.Build(
                zoneTerrain,
                allowedRegionIds: regionFilter,
                excludedRegionIds: excludePacificFromEurope ? BuildNonEuropeStructureZoneIds() : null);
        }

        if (_forests is not null && IsInstanceValid(_forests))
        {
            _worldRoot.RemoveChild(_forests);
            _forests.QueueFree();
        }

        _forests = new ForestStreamer
        {
            Name = "Forests",
            Globe = universalGlobe,
            ActiveZone = zone,
            ZoneAirfieldClearance = clearance,
        };
        _worldRoot.AddChild(_forests);
        string forestRoot = $"res://assets/terrain/{zone.Id}";
        bool hasZoneForest = FileAccess.FileExists($"{forestRoot}/forests/manifest.json");
        _forests.Build(
            zoneTerrain,
            forestRoot,
            enabled: wantForests && hasZoneForest,
            roadsideEnabled: wantStructures && !HasUserFlag("--no-roadside-trees"),
            waterMask: null,
            shadowsEnabled: !HasUserFlag("--no-tree-shadows"));

        _groundClutter?.SetScenerySources(_structures, _forests);
        GD.Print(FormattableString.Invariant(
            $"[regional-zone] mounted scenery zone={zone.Id} crs={zone.Crs} structures={wantStructures} forests={wantForests && hasZoneForest} airfields={clearance.AirfieldCount}"));

        if (immediate && _sim is not null)
        {
            _forests.Prewarm(_sim.State.Position.X, _sim.State.Position.Y, _sim.State.Position.Z);
            _structures.SetFocus(_sim.State.Position.X, _sim.State.Position.Y, immediate: true, immediateBlockRadius: 10_500.0);
        }
    }

    private void RebuildEmptyUniversalScenery(GlobeRender universalGlobe)
    {
        if (_worldRoot is null)
        {
            return;
        }

        if (_structures is not null && IsInstanceValid(_structures))
        {
            _worldRoot.RemoveChild(_structures);
            _structures.QueueFree();
        }

        _structures = new StructureStreamer { Name = "Structures", Globe = universalGlobe };
        _worldRoot.AddChild(_structures);

        if (_forests is not null && IsInstanceValid(_forests))
        {
            _worldRoot.RemoveChild(_forests);
            _forests.QueueFree();
        }

        _forests = new ForestStreamer { Name = "Forests", Globe = universalGlobe };
        _forests.Build(_heightmap, _terrainDirectory, enabled: false, roadsideEnabled: false, waterMask: null, shadowsEnabled: false);
        _worldRoot.AddChild(_forests);
        _groundClutter?.SetScenerySources(_structures, _forests);
    }

    private static HashSet<string> BuildNonEuropeStructureZoneIds()
    {
        var ids = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        RegionalZoneRegistry reg = RegionalZoneRegistry.Default;
        for (int i = 0; i < reg.Count; i++)
        {
            string id = reg.GetAt(i).Id;
            if (!string.Equals(id, RegionalZoneRegistry.EuropeZoneId, StringComparison.OrdinalIgnoreCase))
            {
                ids.Add(id);
            }
        }

        return ids;
    }
}
