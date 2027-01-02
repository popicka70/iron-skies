using System;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Worker-thread, zero-allocation alpine treeline, krummholz dwarf-pine belt, and steep-slope
/// culling integration for <see cref="ForestStreamer"/> (ADR-0070 / Spec 0167).
/// Applied identically across Near 3D crowns, Near impostors, Mid billboards, and roadside trees
/// while keeping <c>ForestStreamer.cs</c> at zero net line growth.
/// </summary>
public sealed partial class ForestStreamer
{
    private struct AlpineGeoLinearizer
    {
        public bool Valid;
        public bool IsGlobe;
        public double RefE;
        public double RefN;
        public double Lon0;
        public double Lat0;
        public double DLonDE;
        public double DLonDN;
        public double DLatDE;
        public double DLatDN;

        public readonly (double LonDeg, double LatDeg) Resolve(double east, double north)
        {
            double de = east - RefE;
            double dn = north - RefN;
            return (Lon0 + de * DLonDE + dn * DLonDN, Lat0 + de * DLatDE + dn * DLatDN);
        }
    }

    private AlpineGeoLinearizer _nearAlpineGeo;
    private AlpineGeoLinearizer _midAlpineGeo;
    private AlpineGeoLinearizer _roadsideAlpineGeo;

    private bool TryEvaluateAlpineTree(
        ref AlpineGeoLinearizer geo,
        GlobeRender? globe,
        double focusE,
        double focusN,
        double east,
        double north,
        double ground,
        uint treeHash,
        out double lonDeg,
        out double latDeg,
        out AlpineTreeEvaluation evaluation)
    {
        EnsureAlpineGeo(ref geo, globe, focusE, focusN);
        (lonDeg, latDeg) = geo.Resolve(east, north);

        double step = AlpineTreelineModel.DefaultSlopeStepMeters;
        double hEast = _map.HeightAt(east + step, north);
        double hNorth = _map.HeightAt(east, north + step);
        double sinSlope = AlpineTreelineModel.ComputeSinSlopeFrom3Tap(ground, hEast, hNorth, step);

        AlpineTreelineProfile profile = AlpineTreelineModel.ResolveProfile(lonDeg, latDeg);
        evaluation = AlpineTreelineModel.Evaluate(in profile, ground, sinSlope, treeHash);
        return evaluation.Keep;
    }

    private bool ShouldSkipAlpineRoadside(
        GlobeRender? globe,
        double focusE,
        double focusN,
        double east,
        double north,
        double ground)
    {
        EnsureAlpineGeo(ref _roadsideAlpineGeo, globe, focusE, focusN);
        (double lonDeg, double latDeg) = _roadsideAlpineGeo.Resolve(east, north);

        double step = AlpineTreelineModel.DefaultSlopeStepMeters;
        double hEast = _map.HeightAt(east + step, north);
        double hNorth = _map.HeightAt(east, north + step);
        double sinSlope = AlpineTreelineModel.ComputeSinSlopeFrom3Tap(ground, hEast, hNorth, step);

        if (sinSlope > AlpineTreelineModel.FullDensityMaxSlopeSin)
        {
            return true;
        }

        AlpineTreelineProfile profile = AlpineTreelineModel.ResolveProfile(lonDeg, latDeg);
        if (profile.OasisOnlyValleyForest)
        {
            return sinSlope > AlpineTreelineModel.HighAtlasOasisMaxSlopeSin
                || ground > AlpineTreelineModel.HighAtlasOasisMaxElevMeters;
        }

        return ground > profile.TimberlineMeters;
    }

    /// <summary>
    /// Applies the exact same <see cref="AlpineTreelineModel"/> slope/elevation/krummholz filter
    /// to far-ring <c>forest_pages</c> canopy textures on the canopy worker thread, eliminating
    /// dark-green canopy blotches on steep cliffs and treeless summits (0 B steady-state).
    /// </summary>
    private void ApplyAlpineCanopyMask(ForestTile tile, byte[] data)
    {
        if (_map is null || data.Length < CanopyPixels * CanopyPixels * 2)
        {
            return;
        }

        double tileEast = tile.X * (double)TileMeters;
        double tileNorth = tile.Y * (double)TileMeters;
        double centerE = tileEast + TileMeters * 0.5;
        double centerN = tileNorth + TileMeters * 0.5;

        AlpineGeoLinearizer geo = default;
        EnsureAlpineGeo(ref geo, Globe, centerE, centerN);

        // Evaluate on 2x2 texel (32 m) blocks skipping completely uncovered blocks in O(1).
        const int blockStep = 2;
        const double pxMeters = MidCell;
        const double slopeStep = AlpineTreelineModel.DefaultSlopeStepMeters;

        for (int py = 0; py < CanopyPixels; py += blockStep)
        {
            int row0 = py * CanopyPixels;
            int row1 = (py + 1) * CanopyPixels;
            double north = tileNorth + (py + 1.0) * pxMeters;

            for (int px = 0; px < CanopyPixels; px += blockStep)
            {
                int i00 = (row0 + px) * 2;
                int i10 = (row0 + px + 1) * 2;
                int i01 = (row1 + px) * 2;
                int i11 = (row1 + px + 1) * 2;

                if (data[i00] == 0 && data[i10] == 0 && data[i01] == 0 && data[i11] == 0)
                {
                    continue;
                }

                double east = tileEast + (px + 1.0) * pxMeters;
                double h = _map.HeightAt(east, north);
                double hE = _map.HeightAt(east + slopeStep, north);
                double hN = _map.HeightAt(east, north + slopeStep);
                double sinSlope = AlpineTreelineModel.ComputeSinSlopeFrom3Tap(h, hE, hN, slopeStep);

                (double lonDeg, double latDeg) = geo.Resolve(east, north);
                AlpineTreelineProfile profile = AlpineTreelineModel.ResolveProfile(lonDeg, latDeg);
                uint hash = Hash(tile.X, tile.Y, px, py, 0, 29);
                AlpineTreeEvaluation eval = AlpineTreelineModel.Evaluate(in profile, h, sinSlope, hash);

                double covScale = eval.DensityFactor;
                if (covScale >= 0.995 && eval.ConiferBias <= 0.05)
                {
                    continue;
                }

                if (covScale <= 0.01)
                {
                    data[i00] = 0; data[i00 + 1] = 0;
                    data[i10] = 0; data[i10 + 1] = 0;
                    data[i01] = 0; data[i01 + 1] = 0;
                    data[i11] = 0; data[i11 + 1] = 0;
                    continue;
                }

                // Scale coverage smoothly and shift krummholz belt toward dark evergreen conifer share.
                ScaleCanopyTexel(data, i00, covScale, eval.ConiferBias);
                ScaleCanopyTexel(data, i10, covScale, eval.ConiferBias);
                ScaleCanopyTexel(data, i01, covScale, eval.ConiferBias);
                ScaleCanopyTexel(data, i11, covScale, eval.ConiferBias);
            }
        }
    }

    private static void ScaleCanopyTexel(byte[] data, int idx, double covScale, double coniferBias)
    {
        byte cov = data[idx];
        if (cov == 0)
        {
            return;
        }

        int newCov = Math.Clamp((int)Math.Round(cov * covScale), 0, 255);
        data[idx] = (byte)newCov;
        if (newCov == 0)
        {
            data[idx + 1] = 0;
            return;
        }

        double curConiferShare = Math.Clamp(data[idx + 1] / (double)cov, 0.0, 1.0);
        double boostedShare = curConiferShare + (1.0 - curConiferShare) * coniferBias;
        data[idx + 1] = (byte)Math.Clamp((int)Math.Round(newCov * boostedShare), 0, 255);
    }

    private void EnsureAlpineGeo(
        ref AlpineGeoLinearizer geo,
        GlobeRender? globe,
        double focusE,
        double focusN)
    {
        bool isGlobe = globe is not null;
        if (geo.Valid && geo.IsGlobe == isGlobe
            && Math.Abs(geo.RefE - focusE) < 1.0
            && Math.Abs(geo.RefN - focusN) < 1.0)
        {
            return;
        }

        const double delta = 2000.0;
        (double lon0, double lat0) = ResolveExactLonLat(globe, focusE, focusN);
        (double lonE, double latE) = ResolveExactLonLat(globe, focusE + delta, focusN);
        (double lonN, double latN) = ResolveExactLonLat(globe, focusE, focusN + delta);

        geo = new AlpineGeoLinearizer
        {
            Valid = true,
            IsGlobe = isGlobe,
            RefE = focusE,
            RefN = focusN,
            Lon0 = lon0,
            Lat0 = lat0,
            DLonDE = (lonE - lon0) / delta,
            DLonDN = (lonN - lon0) / delta,
            DLatDE = (latE - lat0) / delta,
            DLatDN = (latN - lat0) / delta,
        };
    }

    private (double LonDeg, double LatDeg) ResolveExactLonLat(
        GlobeRender? globe, double east, double north)
    {
        if (globe is not null)
        {
            ZoneOrGlobeSurface(globe, east, north, out Vector2 geoUv);
            return (geoUv.X, -geoUv.Y);
        }

        try
        {
            TerrainOrigin origin = _map.Meta.Origin;
            GlobeGeodesy.Geodetic p = GlobeGeodesy.Unproject(origin.Easting + east, origin.Northing + north);
            return (p.Longitude / GlobeGeodesy.Degrees, p.Latitude / GlobeGeodesy.Degrees);
        }
        catch
        {
            return ForestSpeciesCatalog.ApproxLonLatFromLocalMeters(east, north);
        }
    }
}
