using System;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Universal-globe regional scenery zone adapter for <see cref="ForestStreamer"/> (ADR-0078, Spec 0209).
/// Converts universal tangent coordinates into the active zone's native UTM metres for tile lookup
/// and places MultiMesh buffers directly in ECEF via <see cref="GlobeRender.PlaceAtUnit"/>.
/// </summary>
public sealed partial class ForestStreamer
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

    private GlobeGeodesy.Unit? ZoneOrGlobeUnit(double east, double north)
    {
        if (Globe is not { } globe)
        {
            return null;
        }

        return ActiveZone is { } zone
            ? globe.ZoneUnitAt(zone, east, north)
            : globe.UnitAt(east, north);
    }

    private GlobeGeodesy.Frame ZoneOrGlobeSurface(GlobeRender globe, double east, double north) =>
        ActiveZone is { } zone
            ? globe.ZoneSurfaceAt(zone, east, north)
            : globe.SurfaceAt(east, north);

    private GlobeGeodesy.Frame ZoneOrGlobeSurface(
        GlobeRender globe, double east, double north, out Vector2 geographicUv) =>
        ActiveZone is { } zone
            ? globe.ZoneSurfaceAt(zone, east, north, out geographicUv)
            : globe.SurfaceAt(east, north, out geographicUv);

    private void PlaceLayerOnGlobe(GlobeRender globe, ForestLayer layer, int buffer, double east, double north)
    {
        if (ActiveZone is { } zone)
        {
            globe.PlaceAtUnit(layer.Nodes[buffer], globe.ZoneUnitAt(zone, east, north), east, north, exactMesh: true);
        }
        else
        {
            globe.Place(layer.Nodes[buffer], east, north, exactMesh: true);
        }
    }
}
