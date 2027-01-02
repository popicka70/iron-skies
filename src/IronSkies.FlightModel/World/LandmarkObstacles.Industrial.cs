using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

public static partial class LandmarkObstacles
{
    /// <summary>
    /// Engine-free, deterministic conservative obstacle hulls mirroring the specialized
    /// <c>kind = "works"</c> industrial archetypes in <c>LandmarkKit.IndustrialArchetypes.cs</c>
    /// (Spec 0212).
    /// </summary>
    private static bool TryBuildSpecializedIndustrialWorksObstacles(
        List<ObstacleBox> boxes,
        LandmarkDefinition landmark,
        IGroundSurface ground,
        Obb obb,
        double nominalHeight)
    {
        switch (landmark.Style)
        {
            case "refinery":
                RefineryWorksObstacles(boxes, landmark, ground, obb, nominalHeight);
                return true;
            case "synthetic_fuel":
                SyntheticFuelWorksObstacles(boxes, landmark, ground, obb, nominalHeight);
                return true;
            case "aircraft_factory":
                AircraftFactoryWorksObstacles(boxes, landmark, ground, obb, nominalHeight);
                return true;
            case "shipyard":
                ShipyardWorksObstacles(boxes, landmark, ground, obb, nominalHeight);
                return true;
            case "chemical_works":
                ChemicalWorksObstacles(boxes, landmark, ground, obb, nominalHeight);
                return true;
            case "colliery":
                CollieryWorksObstacles(boxes, landmark, ground, obb, nominalHeight);
                return true;
            case "hydro_power":
                HydroPowerWorksObstacles(boxes, landmark, ground, obb, nominalHeight);
                return true;
            default:
                return false;
        }
    }

    private static void RefineryWorksObstacles(
        List<ObstacleBox> boxes, LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double nominalHeight)
    {
        var rng = new SiteRng(landmark.Key ^ 0x524546494E455259UL);
        double halfU = obb.Length * 0.5;
        double halfV = obb.Width * 0.5;
        double tankR = System.Math.Clamp(System.Math.Min(obb.Length, obb.Width) * 0.042, 8.5, 17.5);
        double tankH = System.Math.Clamp(nominalHeight * 0.92, 9.0, 13.5);
        double farmSpreadU = System.Math.Max(halfU * 0.54, tankR * 3.5);
        double farmSpanU = System.Math.Clamp(halfU * 0.62, tankR * 3.2, 240.0);
        double farmSpanV = System.Math.Clamp(halfV * 1.48, tankR * 3.2, 260.0);

        AddTankFarmObstacles(boxes, obb.Centre - obb.U * farmSpreadU, obb.U, obb.V,
            farmSpanU, farmSpanV, tankR, tankH, ground, ref rng);
        AddTankFarmObstacles(boxes, obb.Centre + obb.U * farmSpreadU, obb.U, obb.V,
            farmSpanU, farmSpanV, tankR, tankH, ground, ref rng);

        int batteries = obb.Length >= 550.0 ? 2 : 1;
        for (int bi = 0; bi < batteries; bi++)
        {
            double vOff = batteries == 2 ? (bi == 0 ? -halfV * 0.34 : halfV * 0.34) : 0.0;
            int cols = System.Math.Clamp((int)(obb.Length / 130.0), 3, 6);
            double span = System.Math.Clamp(obb.Length * 0.28, 60.0, 220.0);
            for (int c = 0; c < cols; c++)
            {
                double uOff = cols > 1 ? (-0.5 + c / (cols - 1.0)) * span : 0.0;
                Vector2D pos = obb.Centre + obb.U * uOff + obb.V * vOff;
                double lg = ground.HeightAt(pos.X, pos.Y);
                double colH = 22.0 + (c % 3) * 4.5 + rng.Float() * 3.0;
                double r = 2.2 + (c % 2) * 0.7;
                AddBox(boxes, pos, obb.U, r * 1.45, r * 1.45, lg - ElementFooting, lg + colH);
            }
        }

        Vector2D boilerCentre = obb.Centre + obb.V * (halfV * 0.48);
        var bRing = BoxRing(boilerCentre, obb.U, obb.V, 40.0, 22.5);
        (double bMin, double bMax) = SampleGround(bRing, boilerCentre, ground);
        AddBox(boxes, boilerCentre, obb.U, 40.0, 22.5, bMin - ElementFooting,
            bMax + System.Math.Clamp(nominalHeight, 10.0, 16.0) + 0.5);

        int stackCount = System.Math.Clamp(landmark.Chimneys > 0 ? landmark.Chimneys : 4, 2, 6);
        double stackH = landmark.ChimneyMeters ?? System.Math.Max(nominalHeight + 24.0, 38.0);
        for (int i = 0; i < stackCount; i++)
        {
            double frac = stackCount > 1 ? (-0.5 + i / (stackCount - 1.0)) : 0.0;
            Vector2D sc = obb.Centre + obb.U * (frac * obb.Length * 0.36)
                + obb.V * (halfV * ((i & 1) == 0 ? 0.24 : -0.24));
            double lg = ground.HeightAt(sc.X, sc.Y);
            AddBox(boxes, sc, obb.U, 3.6, 3.6, lg - ElementFooting, lg + stackH + (i % 2) * 4.0 + 1.1);
        }
    }

    private static void SyntheticFuelWorksObstacles(
        List<ObstacleBox> boxes, LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double nominalHeight)
    {
        var rng = new SiteRng(landmark.Key ^ 0x53594E4655454C01UL);
        double halfU = obb.Length * 0.5;
        double halfV = obb.Width * 0.5;

        int towerCount = System.Math.Clamp((int)(obb.Length / 150.0), 3, 7);
        double towerSpan = System.Math.Clamp(obb.Length * 0.60, 100.0, 520.0);
        for (int i = 0; i < towerCount; i++)
        {
            double frac = towerCount > 1 ? (-0.5 + i / (towerCount - 1.0)) : 0.0;
            Vector2D tc = obb.Centre + obb.U * (frac * towerSpan) - obb.V * (halfV * 0.44);
            double lg = ground.HeightAt(tc.X, tc.Y);
            AddBox(boxes, tc, obb.U, 14.0, 14.0, lg - ElementFooting, lg + 38.0 + (i % 2) * 4.0);
        }

        int hallCount = System.Math.Clamp((int)(obb.Length / 210.0), 2, 5);
        double hallPitch = (obb.Length * 0.68) / hallCount;
        double hallHalfU = System.Math.Clamp(hallPitch * 0.38, 22.0, 88.0);
        double hallHalfV = System.Math.Clamp(halfV * 0.22, 16.0, 44.0);
        for (int i = 0; i < hallCount; i++)
        {
            double uPos = -obb.Length * 0.34 + hallPitch * (i + 0.5);
            Vector2D hc = obb.Centre + obb.U * uPos;
            var ring = BoxRing(hc, obb.U, obb.V, hallHalfU, hallHalfV);
            (double gMin, double gMax) = SampleGround(ring, hc, ground);
            double eave = gMax + System.Math.Clamp(nominalHeight + 4.0, 16.0, 24.0);
            AddBox(boxes, hc, obb.U, hallHalfU, hallHalfV, gMin - ElementFooting, eave + 3.8, eave);
        }

        int holderCount = obb.Length >= 600.0 ? 3 : 2;
        for (int i = 0; i < holderCount; i++)
        {
            double uOff = (-0.5 + i / System.Math.Max(holderCount - 1.0, 1.0)) * obb.Length * 0.42;
            Vector2D gc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.50);
            double lg = ground.HeightAt(gc.X, gc.Y);
            AddBox(boxes, gc, obb.U, 18.7, 18.7, lg - ElementFooting, lg + 32.0);
        }

        AddTankFarmObstacles(boxes, obb.Centre + obb.U * (halfU * 0.64) + obb.V * (halfV * 0.25),
            obb.U, obb.V, System.Math.Clamp(halfU * 0.52, 55.0, 210.0), System.Math.Clamp(halfV * 0.85, 55.0, 180.0),
            12.5, 11.5, ground, ref rng);

        int stacks = System.Math.Clamp(landmark.Chimneys > 0 ? landmark.Chimneys : 5, 3, 8);
        double stackH = landmark.ChimneyMeters ?? 78.0;
        for (int i = 0; i < stacks; i++)
        {
            double frac = stacks > 1 ? (-0.5 + i / (stacks - 1.0)) : 0.0;
            Vector2D sc = obb.Centre + obb.U * (frac * obb.Length * 0.56) - obb.V * (halfV * 0.14);
            double lg = ground.HeightAt(sc.X, sc.Y);
            AddBox(boxes, sc, obb.U, 3.6, 3.6, lg - ElementFooting, lg + stackH + (i % 2) * 8.0 + 1.1);
        }
    }

    private static void AircraftFactoryWorksObstacles(
        List<ObstacleBox> boxes, LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double nominalHeight)
    {
        double halfU = obb.Length * 0.5;
        double halfV = obb.Width * 0.5;

        int hangars = System.Math.Clamp((int)(obb.Length / 150.0), 2, 5);
        double hPitch = (obb.Length * 0.82) / hangars;
        double hHalfU = System.Math.Clamp(hPitch * 0.40, 24.0, 70.0);
        double hHalfV = System.Math.Clamp(halfV * 0.34, 18.0, 44.0);
        for (int i = 0; i < hangars; i++)
        {
            double uOff = -obb.Length * 0.41 + hPitch * (i + 0.5);
            Vector2D hc = obb.Centre + obb.U * uOff - obb.V * (halfV * 0.30);
            var ring = BoxRing(hc, obb.U, obb.V, hHalfU, hHalfV);
            (double gMin, double gMax) = SampleGround(ring, hc, ground);
            double eave = gMax + System.Math.Clamp(nominalHeight, 10.0, 15.0);
            AddBox(boxes, hc, obb.U, hHalfU, hHalfV, gMin - ElementFooting, eave + 5.5, eave);
        }

        int shops = System.Math.Clamp((int)(obb.Length / 180.0), 2, 4);
        double sPitch = (obb.Length * 0.78) / shops;
        double sHalfU = System.Math.Clamp(sPitch * 0.42, 26.0, 82.0);
        double sHalfV = System.Math.Clamp(halfV * 0.32, 20.0, 48.0);
        for (int i = 0; i < shops; i++)
        {
            double uOff = -obb.Length * 0.39 + sPitch * (i + 0.5);
            Vector2D sc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.42);
            var ring = BoxRing(sc, obb.U, obb.V, sHalfU, sHalfV);
            (double gMin, double gMax) = SampleGround(ring, sc, ground);
            double eave = gMax + System.Math.Clamp(nominalHeight * 0.85, 9.0, 13.0);
            AddBox(boxes, sc, obb.U, sHalfU, sHalfV, gMin - ElementFooting, eave + 3.6, eave);
        }

        int stacks = System.Math.Clamp(landmark.Chimneys > 0 ? landmark.Chimneys : 2, 2, 4);
        double stackH = landmark.ChimneyMeters ?? 48.0;
        for (int i = 0; i < stacks; i++)
        {
            Vector2D sc = obb.Centre + obb.U * ((i - (stacks - 1) * 0.5) * 26.0) + obb.V * (halfV * 0.06);
            double lg = ground.HeightAt(sc.X, sc.Y);
            AddBox(boxes, sc, obb.U, 3.6, 3.6, lg - ElementFooting, lg + stackH + (i & 1) * 5.0 + 1.1);
        }

        Vector2D wt = obb.Centre + obb.U * (halfU * 0.72) + obb.V * (halfV * 0.12);
        double wtg = ground.HeightAt(wt.X, wt.Y);
        AddBox(boxes, wt, obb.U, 6.2, 6.2, wtg - ElementFooting, wtg + 30.0);
    }

    private static void ShipyardWorksObstacles(
        List<ObstacleBox> boxes, LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double nominalHeight)
    {
        double halfU = obb.Length * 0.5;
        double halfV = obb.Width * 0.5;

        int ways = System.Math.Clamp((int)(obb.Length / 110.0), 2, 6);
        int cranes = System.Math.Clamp(ways + 1, 3, 8);
        for (int i = 0; i < cranes; i++)
        {
            double uOff = -obb.Length * 0.38 + (obb.Length * 0.76) * i / System.Math.Max(cranes - 1.0, 1.0);
            double vSign = (i & 1) == 0 ? -0.22 : -0.52;
            Vector2D cc = obb.Centre + obb.U * uOff + obb.V * (halfV * vSign);
            double lg = ground.HeightAt(cc.X, cc.Y);
            double ch = 36.0 + (i % 3) * 4.0;
            AddBox(boxes, cc, obb.U, 4.5, 14.0, lg - ElementFooting, lg + ch + 1.4);
        }

        int halls = System.Math.Clamp((int)(obb.Length / 190.0), 2, 4);
        double hPitch = (obb.Length * 0.80) / halls;
        double hHalfU = System.Math.Clamp(hPitch * 0.42, 28.0, 88.0);
        double hHalfV = System.Math.Clamp(halfV * 0.24, 16.0, 38.0);
        for (int i = 0; i < halls; i++)
        {
            double uOff = -obb.Length * 0.40 + hPitch * (i + 0.5);
            Vector2D hc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.42);
            var ring = BoxRing(hc, obb.U, obb.V, hHalfU, hHalfV);
            (double gMin, double gMax) = SampleGround(ring, hc, ground);
            double eave = gMax + System.Math.Clamp(nominalHeight, 12.0, 18.0);
            AddBox(boxes, hc, obb.U, hHalfU, hHalfV, gMin - ElementFooting, eave + 4.2, eave);
        }

        double stackH = landmark.ChimneyMeters ?? 52.0;
        for (int i = 0; i < 2; i++)
        {
            Vector2D sc = obb.Centre + obb.U * ((i == 0 ? -0.35 : 0.35) * halfU) + obb.V * (halfV * 0.65);
            double lg = ground.HeightAt(sc.X, sc.Y);
            AddBox(boxes, sc, obb.U, 3.6, 3.6, lg - ElementFooting, lg + stackH + 1.1);
        }
    }

    private static void ChemicalWorksObstacles(
        List<ObstacleBox> boxes, LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double nominalHeight)
    {
        var rng = new SiteRng(landmark.Key ^ 0x4348454D574F524BUL);
        double halfU = obb.Length * 0.5;
        double halfV = obb.Width * 0.5;

        int count = System.Math.Clamp((int)(obb.Length / 160.0), 2, 5);
        double pitch = (obb.Length * 0.72) / count;
        double hHalfU = System.Math.Clamp(pitch * 0.38, 20.0, 68.0);
        double hHalfV = System.Math.Clamp(halfV * 0.28, 16.0, 40.0);
        for (int i = 0; i < count; i++)
        {
            double uOff = -obb.Length * 0.36 + pitch * (i + 0.5);
            Vector2D hc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.12);
            var ring = BoxRing(hc, obb.U, obb.V, hHalfU, hHalfV);
            (double gMin, double gMax) = SampleGround(ring, hc, ground);
            double eave = gMax + System.Math.Clamp(nominalHeight + (i % 2) * 3.0, 12.0, 22.0);
            AddBox(boxes, hc, obb.U, hHalfU, hHalfV, gMin - ElementFooting, eave + 3.2, eave);
        }

        int towers = obb.Length >= 420.0 ? 3 : 2;
        for (int i = 0; i < towers; i++)
        {
            double uOff = (-0.5 + i / System.Math.Max(towers - 1.0, 1.0)) * obb.Length * 0.48;
            Vector2D tc = obb.Centre + obb.U * uOff - obb.V * (halfV * 0.52);
            double lg = ground.HeightAt(tc.X, tc.Y);
            AddBox(boxes, tc, obb.U, 12.5, 12.5, lg - ElementFooting, lg + 34.0);
        }

        AddTankFarmObstacles(boxes, obb.Centre + obb.U * (halfU * 0.62) - obb.V * (halfV * 0.15),
            obb.U, obb.V, System.Math.Clamp(halfU * 0.42, 45.0, 140.0), System.Math.Clamp(halfV * 0.72, 45.0, 130.0),
            9.5, 10.5, ground, ref rng);

        int stacks = System.Math.Clamp(landmark.Chimneys > 0 ? landmark.Chimneys : 4, 2, 6);
        double stackH = landmark.ChimneyMeters ?? 62.0;
        for (int i = 0; i < stacks; i++)
        {
            double frac = stacks > 1 ? (-0.5 + i / (stacks - 1.0)) : 0.0;
            Vector2D sc = obb.Centre + obb.U * (frac * obb.Length * 0.45) - obb.V * (halfV * 0.16);
            double lg = ground.HeightAt(sc.X, sc.Y);
            AddBox(boxes, sc, obb.U, 3.6, 3.6, lg - ElementFooting, lg + stackH + (i % 2) * 5.0 + 1.1);
        }
    }

    private static void CollieryWorksObstacles(
        List<ObstacleBox> boxes, LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double nominalHeight)
    {
        double halfU = obb.Length * 0.5;
        double halfV = obb.Width * 0.5;

        Vector2D h1 = obb.Centre - obb.U * (halfU * 0.24);
        double lg1 = ground.HeightAt(h1.X, h1.Y);
        AddBox(boxes, h1, obb.U, 9.0, 6.0, lg1 - ElementFooting, lg1 + 42.0);

        Vector2D h2 = obb.Centre + obb.U * (halfU * 0.12);
        double lg2 = ground.HeightAt(h2.X, h2.Y);
        AddBox(boxes, h2, obb.U, 9.0, 6.0, lg2 - ElementFooting, lg2 + 36.0);

        Vector2D wc = obb.Centre + obb.U * (halfU * 0.42);
        double wHalfU = System.Math.Clamp(halfU * 0.24, 22.0, 65.0);
        double wHalfV = System.Math.Clamp(halfV * 0.34, 16.0, 38.0);
        var wRing = BoxRing(wc, obb.U, obb.V, wHalfU, wHalfV);
        (double gMin, double gMax) = SampleGround(wRing, wc, ground);
        AddBox(boxes, wc, obb.U, wHalfU, wHalfV, gMin - ElementFooting,
            gMax + System.Math.Clamp(nominalHeight + 4.0, 16.0, 24.0) + 0.5);

        Vector2D ct = obb.Centre + obb.U * (halfU * 0.42) - obb.V * (halfV * 0.48);
        double ctg = ground.HeightAt(ct.X, ct.Y);
        AddBox(boxes, ct, obb.U, 12.0, 12.0, ctg - ElementFooting, ctg + 32.0);

        Vector2D sc = obb.Centre - obb.U * (halfU * 0.08) + obb.V * (halfV * 0.36);
        double scg = ground.HeightAt(sc.X, sc.Y);
        AddBox(boxes, sc, obb.U, 3.6, 3.6, scg - ElementFooting, scg + (landmark.ChimneyMeters ?? 58.0) + 1.1);
    }

    private static void HydroPowerWorksObstacles(
        List<ObstacleBox> boxes, LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double nominalHeight)
    {
        double halfU = obb.Length * 0.5;
        double halfV = obb.Width * 0.5;
        double pHalfU = System.Math.Clamp(halfU * 0.84, 30.0, 220.0);
        double pHalfV = System.Math.Clamp(halfV * 0.36, 14.0, 36.0);
        var ring = BoxRing(obb.Centre, obb.U, obb.V, pHalfU, pHalfV);
        (double gMin, double gMax) = SampleGround(ring, obb.Centre, ground);
        double eave = gMax + System.Math.Clamp(nominalHeight, 16.0, 34.0);
        AddBox(boxes, obb.Centre, obb.U, pHalfU, pHalfV, gMin - ElementFooting, eave + 0.5, eave);
    }

    private static void AddTankFarmObstacles(
        List<ObstacleBox> boxes, Vector2D centre, Vector2D u, Vector2D v,
        double spanU, double spanV, double tankR, double tankH,
        IGroundSurface ground, ref SiteRng rng)
    {
        double pitch = tankR * 2.65;
        int nx = System.Math.Clamp((int)(spanU / pitch), 2, 5);
        int ny = System.Math.Clamp((int)(spanV / pitch), 2, 4);
        for (int ix = 0; ix < nx; ix++)
        {
            for (int iy = 0; iy < ny; iy++)
            {
                double du = (ix - (nx - 1) * 0.5) * pitch;
                double dv = (iy - (ny - 1) * 0.5) * pitch;
                Vector2D tc = centre + u * du + v * dv;
                double lg = ground.HeightAt(tc.X, tc.Y);
                double h = tankH * (0.90 + rng.Float() * 0.18) + tankR * 0.14;
                AddBox(boxes, tc, u, tankR, tankR, lg - ElementFooting, lg + h);
            }
        }
    }
}
