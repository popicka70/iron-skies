using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Thread-safe <see cref="ITerrainSource"/> adapter presenting the universal globe's
/// <see cref="GeodeticTerrain"/> (plus graded universal airfields) in a mounted regional
/// scenery zone's native UTM local metres (ADR-0078, Spec 0209).
/// </summary>
internal sealed class RegionalZoneTerrainAdapter : ITerrainSource
{
    private readonly RegionalZoneDescriptor _zone;
    private readonly GlobeGeodesy.Projection _projection;
    private readonly GeodeticTerrain _geodetic;
    private readonly AirfieldSurface? _universalAirfields;
    private readonly Func<GlobeTangentAnchor> _anchorProvider;
    private readonly TerrainLayer[] _emptyLayers = Array.Empty<TerrainLayer>();

    public TerrainMeta Meta { get; }
    public int Width => 0;
    public int Height => 0;
    public double Spacing => 90.0;
    public double HalfExtent { get; }
    public IReadOnlyList<TerrainLayer> Layers => _emptyLayers;
    internal RegionalZoneDescriptor Zone => _zone;

    internal RegionalZoneTerrainAdapter(
        RegionalZoneDescriptor zone,
        GeodeticTerrain geodetic,
        AirfieldSurface? universalAirfields,
        Func<GlobeTangentAnchor> anchorProvider)
    {
        _zone = zone;
        _projection = GlobeGeodesy.ProjectionForCrs(zone.Crs);
        _geodetic = geodetic;
        _universalAirfields = universalAirfields;
        _anchorProvider = anchorProvider;
        HalfExtent = string.Equals(zone.Id, RegionalZoneRegistry.EuropeZoneId, StringComparison.OrdinalIgnoreCase)
            ? 2_500_000.0
            : string.Equals(zone.Id, RegionalZoneRegistry.SolomonsZoneId, StringComparison.OrdinalIgnoreCase)
                ? 650_000.0
                : 250_000.0;
        Meta = new TerrainMeta
        {
            Id = zone.Id,
            Name = zone.DisplayName,
            Crs = zone.Crs,
            Origin = new TerrainOrigin
            {
                Easting = zone.OriginEasting,
                Northing = zone.OriginNorthing,
            },
            HalfExtentMeters = HalfExtent,
        };
    }

    public double HeightAt(double zoneLocalEast, double zoneLocalNorth)
    {
        if (!GlobeGeodesy.TryUnprojectRegionalZone(
                _zone.OriginEasting + zoneLocalEast,
                _zone.OriginNorthing + zoneLocalNorth,
                _projection,
                out GlobeGeodesy.Geodetic geo))
        {
            return 0.0;
        }

        if (_universalAirfields is { } airfields
            && _anchorProvider().TryProjectGeodetic(geo.Latitude, geo.Longitude, out double tx, out double ty)
            && airfields.SpatialIndex.IsInAnyClearZone(tx, ty, 30.0))
        {
            return airfields.HeightAt(tx, ty);
        }

        return _geodetic.HeightAtLatLon(
            geo.Latitude * GlobeTangentAnchor.RadToDeg,
            geo.Longitude * GlobeTangentAnchor.RadToDeg,
            GeodeticTerrain.Fine);
    }
}

/// <summary>
/// Thread-safe, zone-local airfield clear-zone index projected from the global WW2 airfield
/// catalog into a mounted regional zone's native UTM coordinates (ADR-0078, Spec 0209).
/// </summary>
internal sealed class RegionalZoneAirfieldClearance
{
    private readonly AirfieldSpatialIndex _index;
    internal int AirfieldCount { get; }

    private RegionalZoneAirfieldClearance(AirfieldSpatialIndex index, int count)
    {
        _index = index;
        AirfieldCount = count;
    }

    internal static RegionalZoneAirfieldClearance BuildForZone(
        RegionalZoneDescriptor zone,
        ReadOnlySpan<AirfieldPlacementSpec> globalAirfields,
        double marginKm = 250.0)
    {
        var proj = GlobeGeodesy.ProjectionForCrs(zone.Crs);
        var projected = new List<AirfieldPlacementSpec>(64);

        for (int i = 0; i < globalAirfields.Length; i++)
        {
            ref readonly AirfieldPlacementSpec g = ref globalAirfields[i];
            if (RegionalZoneRegistry.DistanceToZoneKm(zone, g.Latitude, g.Longitude) > marginKm)
            {
                continue;
            }

            var geo = GlobeGeodesy.Geodetic.FromDegrees(g.Latitude, g.Longitude);
            if (!GlobeGeodesy.TryProjectRegionalZone(geo, proj, out GlobeGeodesy.Utm u))
            {
                continue;
            }

            double ce = u.East - zone.OriginEasting;
            double cn = u.North - zone.OriginNorthing;
            double hdgRad = g.TrueHeadingDeg * GlobeGeodesy.Degrees - u.Convergence;
            double fwdE = Math.Sin(hdgRad);
            double fwdN = Math.Cos(hdgRad);
            double rightE = Math.Cos(hdgRad);
            double rightN = -Math.Sin(hdgRad);
            double halfL = g.LengthMeters * 0.5;
            double halfW = g.WidthMeters * 0.5;
            double clearHalfL = halfL + Airfield.ClearCorridorEnds;
            double clearHalfW = Airfield.ClearCorridorHalfWidth;
            double stripHalfL = halfL + 22.0;
            double stripHalfW = halfW + 22.0;

            projected.Add(g with
            {
                CenterEast = ce,
                CenterNorth = cn,
                GridHeadingRad = hdgRad,
                FwdE = fwdE,
                FwdN = fwdN,
                RightE = rightE,
                RightN = rightN,
                ClearBoundingHalfEast = Math.Abs(fwdE) * clearHalfL + Math.Abs(rightE) * clearHalfW,
                ClearBoundingHalfNorth = Math.Abs(fwdN) * clearHalfL + Math.Abs(rightN) * clearHalfW,
                StripBoundingHalfEast = Math.Abs(fwdE) * stripHalfL + Math.Abs(rightE) * stripHalfW,
                StripBoundingHalfNorth = Math.Abs(fwdN) * stripHalfL + Math.Abs(rightN) * stripHalfW,
            });
        }

        return new RegionalZoneAirfieldClearance(
            new AirfieldSpatialIndex(projected.ToArray()),
            projected.Count);
    }

    internal bool IsInClearZone(double zoneLocalEast, double zoneLocalNorth, double marginMeters = 0.0) =>
        _index.IsInAnyClearZone(zoneLocalEast, zoneLocalNorth, marginMeters);
}
