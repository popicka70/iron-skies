using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Universal-globe regional scenery zone adapter for <see cref="StructureStreamer"/> (ADR-0078, Spec 0209).
/// Converts universal tangent coordinates into the active zone's native UTM metres for cell/block
/// streaming and places cell/block/landmark nodes in WGS84 ECEF via <see cref="GlobeRender.PlaceAtUnit"/>.
/// </summary>
public sealed partial class StructureStreamer
{
    internal RegionalZoneDescriptor? ActiveZone { get; set; }
    internal RegionalZoneAirfieldClearance? ZoneAirfieldClearance { get; set; }

    internal bool ToZoneFocus(double east, double north, out double zoneEast, out double zoneNorth)
    {
        if (ActiveZone is { } zone && Globe is { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe)
        {
            if (uGlobe.Anchor.TryUnproject(east, north, out _, out double latRad, out double lonRad)
                && GlobeGeodesy.TryProjectRegionalZone(
                    new GlobeGeodesy.Geodetic(latRad, lonRad, 0.0),
                    GlobeGeodesy.ProjectionForCrs(zone.Crs),
                    out GlobeGeodesy.Utm utm))
            {
                zoneEast = utm.East - zone.OriginEasting;
                zoneNorth = utm.North - zone.OriginNorthing;
                return true;
            }

            zoneEast = double.NaN;
            zoneNorth = double.NaN;
            return false;
        }

        zoneEast = east;
        zoneNorth = north;
        return true;
    }

    internal bool IsClearOfAirfield(double zoneEast, double zoneNorth, double marginMeters = 0.0) =>
        ZoneAirfieldClearance is { } clearance
            ? clearance.IsInClearZone(zoneEast, zoneNorth, marginMeters)
            : Airfield.IsInClearZone(zoneEast, zoneNorth, marginMeters);

    private GlobeGeodesy.Unit? UnitOnGlobe(double east, double north)
    {
        if (Globe is not { } globe)
        {
            return null;
        }

        return ActiveZone is { } zone
            ? globe.ZoneUnitAt(zone, east, north)
            : globe.UnitAt(east, north);
    }

    private void PlaceOnGlobe(Godot.Node3D node, double east, double north, double lift = 0.0,
        Godot.Basis? modelBasis = null)
    {
        if (Globe is not { } globe)
        {
            return;
        }

        if (ActiveZone is { } zone)
        {
            globe.PlaceAtUnit(node, globe.ZoneUnitAt(zone, east, north), east, north, lift, modelBasis: modelBasis);
        }
        else
        {
            globe.Place(node, east, north, lift, modelBasis: modelBasis);
        }
    }

    private Vec3 GridPositionOnGlobe(GlobeRender globe, Godot.Vector3 renderPos) =>
        ActiveZone is { } zone
            ? globe.ZoneGridPosition(zone, renderPos)
            : globe.GridPosition(renderPos);

    private Godot.Vector3 PositionOnGlobe(GlobeRender globe, Vec3 zoneLocal) =>
        ActiveZone is { } zone
            ? globe.ZonePosition(zone, zoneLocal)
            : globe.Position(zoneLocal);

    private void ProjectOnGlobe(GlobeRender globe, double east, double north, GlobeGeodesy.Frame anchor,
        Span<Godot.Vector3> vertices, Span<Godot.Vector3> normals = default, double scale = 1.0)
    {
        if (ActiveZone is { } zone)
        {
            globe.ProjectZoneMesh(zone, east, north, anchor, vertices, normals, scale);
        }
        else
        {
            globe.ProjectMesh(east, north, anchor, vertices, normals, scale);
        }
    }
}
