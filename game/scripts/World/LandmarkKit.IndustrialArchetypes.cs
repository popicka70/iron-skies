using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public static partial class LandmarkKit
{
    /// <summary>
    /// Specialized aerial-recognizable industrial landmark styles for <c>kind = "works"</c>
    /// (Spec 0212). Each archetype composes distinct vertical silhouettes (bunded tank farms,
    /// hyperbolic cooling towers, distillation columns, bowstring hangars, shipyard gantry
    /// cranes, pithead winding frames, hydro penstocks) so complexes read clearly from
    /// 300 m–5 km altitude even before an authored GLB replaces the site.
    /// </summary>
    private static bool TryBuildSpecializedIndustrialWorks(
        Builder b,
        Obb obb,
        float nominalHeight,
        string style,
        in Params parameters,
        Color palette,
        bool coarse,
        GroundHeight ground,
        Color brick,
        Color brickWindows,
        Color brickPilaster,
        Color roof,
        Color roofDark,
        Color steel,
        Color platform,
        Color glazing)
    {
        switch (style)
        {
            case "refinery":
                BuildRefineryWorks(b, obb, nominalHeight, parameters, coarse, ground,
                    brick, brickWindows, brickPilaster, roofDark, steel, platform, glazing);
                return true;
            case "synthetic_fuel":
                BuildSyntheticFuelWorks(b, obb, nominalHeight, parameters, coarse, ground,
                    brick, brickWindows, brickPilaster, roof, roofDark, steel, platform, glazing);
                return true;
            case "aircraft_factory":
                BuildAircraftFactoryWorks(b, obb, nominalHeight, parameters, coarse, ground,
                    brick, brickWindows, brickPilaster, roof, roofDark, steel, platform, glazing);
                return true;
            case "shipyard":
                BuildShipyardWorks(b, obb, nominalHeight, parameters, coarse, ground,
                    brick, brickWindows, brickPilaster, roof, roofDark, steel, platform, glazing);
                return true;
            case "chemical_works":
                BuildChemicalWorks(b, obb, nominalHeight, parameters, coarse, ground,
                    brick, brickWindows, brickPilaster, roof, roofDark, steel, platform, glazing);
                return true;
            case "colliery":
                BuildCollieryWorks(b, obb, nominalHeight, parameters, coarse, ground,
                    brick, brickWindows, brickPilaster, roofDark, steel, platform, glazing);
                return true;
            case "hydro_power":
                BuildHydroPowerWorks(b, obb, nominalHeight, parameters, coarse, ground,
                    brick, brickWindows, brickPilaster, roofDark, steel, platform, glazing);
                return true;
            default:
                return false;
        }
    }

    // ------------------------------------------------------------- refinery

    private static void BuildRefineryWorks(
        Builder b, Obb obb, float nominalHeight, in Params parameters, bool coarse,
        GroundHeight ground, Color brick, Color brickWindows, Color brickPilaster,
        Color roofDark, Color steel, Color platform, Color glazing)
    {
        var rng = new SiteRng(parameters.Key ^ 0x524546494E455259UL);
        float halfU = obb.Length * 0.5f;
        float halfV = obb.Width * 0.5f;
        float tankR = Math.Clamp(Math.Min(obb.Length, obb.Width) * 0.042f, 8.5f, 17.5f);
        float tankH = Math.Clamp(nominalHeight * 0.92f, 9.0f, 13.5f);

        // Two or three earth-bunded tank farms flanking the central process core.
        b.Begin("tank_farms");
        float farmSpreadU = Math.Max(halfU * 0.54f, tankR * 3.5f);
        float farmSpanU = Math.Clamp(halfU * 0.62f, tankR * 3.2f, 240.0f);
        float farmSpanV = Math.Clamp(halfV * 1.48f, tankR * 3.2f, 260.0f);
        BuildBundedTankFarm(b, obb.Centre - obb.U * farmSpreadU, obb.U, obb.V,
            farmSpanU, farmSpanV, tankR, tankH, coarse, ground, steel, platform, glazing, ref rng);
        BuildBundedTankFarm(b, obb.Centre + obb.U * farmSpreadU, obb.U, obb.V,
            farmSpanU, farmSpanV, tankR, tankH, coarse, ground, steel, platform, glazing, ref rng);

        // Central distillation & cracking core: columns, condenser drums, pipe bridges.
        b.Begin("distillation");
        int batteries = obb.Length >= 550.0f ? 2 : 1;
        for (int bi = 0; bi < batteries; bi++)
        {
            float vOff = batteries == 2 ? (bi == 0 ? -halfV * 0.34f : halfV * 0.34f) : 0.0f;
            int cols = Math.Clamp((int)(obb.Length / 130.0f), 3, 6);
            float span = Math.Clamp(obb.Length * 0.28f, 60.0f, 220.0f);
            for (int c = 0; c < cols; c++)
            {
                float uOff = cols > 1 ? (-0.5f + c / (cols - 1.0f)) * span : 0.0f;
                Vector2 pos = obb.Centre + obb.U * uOff + obb.V * vOff;
                float g = ground(pos.X, pos.Y);
                float colH = 22.0f + (c % 3) * 4.5f + rng.Float() * 3.0f;
                DistillationColumn(b, pos, 2.2f + (c % 2) * 0.7f, colH, coarse, g, steel, platform, glazing);
            }

            if (!coarse)
            {
                Vector2 pA = obb.Centre - obb.U * (farmSpreadU * 0.65f) + obb.V * vOff;
                Vector2 pB = obb.Centre + obb.U * (farmSpreadU * 0.65f) + obb.V * vOff;
                float gA = ground(pA.X, pA.Y);
                float gB = ground(pB.X, pB.Y);
                b.Beam(pA, pB, gA + 5.5f, gB + 5.5f, 2.2f, 1.4f, steel);
            }
        }

        // Boiler / pump house + tall tapered brick stacks.
        Vector2 boilerCentre = obb.Centre + obb.V * (halfV * 0.48f);
        BuildPowerHouse(b, boilerCentre, obb.U, obb.V, coarse, ground,
            Math.Clamp(nominalHeight, 10.0f, 16.0f), brick, brickWindows, brickPilaster, roofDark);

        b.Begin("chimneys");
        int stackCount = Math.Clamp(parameters.Chimneys > 0 ? parameters.Chimneys : 4, 2, 6);
        float stackH = parameters.ChimneyMeters ?? Math.Max(nominalHeight + 24.0f, 38.0f);
        for (int i = 0; i < stackCount; i++)
        {
            float frac = stackCount > 1 ? (-0.5f + i / (stackCount - 1.0f)) : 0.0f;
            Vector2 sc = obb.Centre + obb.U * (frac * obb.Length * 0.36f)
                + obb.V * (halfV * ((i & 1) == 0 ? 0.24f : -0.24f));
            float lg = ground(sc.X, sc.Y);
            StackChimney(b, sc, lg, lg + stackH + (i % 2) * 4.0f, coarse, brick, glazing);
        }
    }

    // -------------------------------------------------------- synthetic_fuel

    private static void BuildSyntheticFuelWorks(
        Builder b, Obb obb, float nominalHeight, in Params parameters, bool coarse,
        GroundHeight ground, Color brick, Color brickWindows, Color brickPilaster,
        Color roof, Color roofDark, Color steel, Color platform, Color glazing)
    {
        var rng = new SiteRng(parameters.Key ^ 0x53594E4655454C01UL);
        float halfU = obb.Length * 0.5f;
        float halfV = obb.Width * 0.5f;

        // Signature row of hyperbolic cooling towers (unmistakable aerial cue of Leuna/Brüx/Pölitz).
        b.Begin("cooling_towers");
        int towerCount = Math.Clamp((int)(obb.Length / 150.0f), 3, 7);
        float towerSpan = Math.Clamp(obb.Length * 0.60f, 100.0f, 520.0f);
        for (int i = 0; i < towerCount; i++)
        {
            float frac = towerCount > 1 ? (-0.5f + i / (towerCount - 1.0f)) : 0.0f;
            Vector2 tc = obb.Centre + obb.U * (frac * towerSpan) - obb.V * (halfV * 0.44f);
            CoolingTower(b, tc, 14.0f, 38.0f + (i % 2) * 4.0f, coarse, ground, platform, steel);
        }

        // High-pressure hydrogenation stalls & monumental compressor halls along the spine.
        b.Begin("stalls");
        int hallCount = Math.Clamp((int)(obb.Length / 210.0f), 2, 5);
        float hallPitch = (obb.Length * 0.68f) / hallCount;
        float hallHalfU = Math.Clamp(hallPitch * 0.38f, 22.0f, 88.0f);
        float hallHalfV = Math.Clamp(halfV * 0.22f, 16.0f, 44.0f);
        for (int i = 0; i < hallCount; i++)
        {
            float uPos = -obb.Length * 0.34f + hallPitch * (i + 0.5f);
            Vector2 hc = obb.Centre + obb.U * uPos;
            Vector2[] ring = BoxRing(hc, obb.U, obb.V, hallHalfU, hallHalfV);
            (float gMin, float gMax) = SampleGround(ring, hc, ground);
            float eave = gMax + Math.Clamp(nominalHeight + 4.0f, 16.0f, 24.0f);
            if (coarse)
            {
                b.Body(ring, gMin - ElementFooting, eave, eave + 0.5f, brick, cap: false);
                b.Cap(ring, eave, eave - 0.1f, roofDark);
            }
            else
            {
                IndustrialShell(b, hc, obb.U, obb.V, hallHalfU, hallHalfV,
                    gMin - ElementFooting, eave, brickWindows, brick, brickPilaster);
                b.HippedRoof(hc, obb.U, obb.V, hallHalfU, hallHalfV, eave, 3.8f, roof, hip: false);
            }
        }

        // Giant gasometers + dispersed aviation-fuel tank farm on the opposite flank.
        b.Begin("gasometers");
        int holderCount = obb.Length >= 600.0f ? 3 : 2;
        for (int i = 0; i < holderCount; i++)
        {
            float uOff = (-0.5f + i / Math.Max(holderCount - 1.0f, 1.0f)) * obb.Length * 0.42f;
            Vector2 gc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.50f);
            GasHolder(b, gc, 18.0f, 32.0f, coarse, platform, steel, ground);
        }

        b.Begin("tank_farms");
        BuildBundedTankFarm(b, obb.Centre + obb.U * (halfU * 0.64f) + obb.V * (halfV * 0.25f),
            obb.U, obb.V, Math.Clamp(halfU * 0.52f, 55.0f, 210.0f), Math.Clamp(halfV * 0.85f, 55.0f, 180.0f),
            12.5f, 11.5f, coarse, ground, steel, platform, glazing, ref rng);

        // Soaring power-plant chimneys (70-105 m).
        b.Begin("chimneys");
        int stacks = Math.Clamp(parameters.Chimneys > 0 ? parameters.Chimneys : 5, 3, 8);
        float stackH = parameters.ChimneyMeters ?? 78.0f;
        for (int i = 0; i < stacks; i++)
        {
            float frac = stacks > 1 ? (-0.5f + i / (stacks - 1.0f)) : 0.0f;
            Vector2 sc = obb.Centre + obb.U * (frac * obb.Length * 0.56f) - obb.V * (halfV * 0.14f);
            float lg = ground(sc.X, sc.Y);
            StackChimney(b, sc, lg, lg + stackH + (i % 2) * 8.0f, coarse, brick, glazing);
        }
    }

    // ------------------------------------------------------ aircraft_factory

    private static void BuildAircraftFactoryWorks(
        Builder b, Obb obb, float nominalHeight, in Params parameters, bool coarse,
        GroundHeight ground, Color brick, Color brickWindows, Color brickPilaster,
        Color roof, Color roofDark, Color steel, Color platform, Color glazing)
    {
        float halfU = obb.Length * 0.5f;
        float halfV = obb.Width * 0.5f;

        // Wide-span bowstring-roof assembly hangars along the apron flank (-V).
        b.Begin("hangars");
        int hangars = Math.Clamp((int)(obb.Length / 150.0f), 2, 5);
        float hPitch = (obb.Length * 0.82f) / hangars;
        float hHalfU = Math.Clamp(hPitch * 0.40f, 24.0f, 70.0f);
        float hHalfV = Math.Clamp(halfV * 0.34f, 18.0f, 44.0f);
        for (int i = 0; i < hangars; i++)
        {
            float uOff = -obb.Length * 0.41f + hPitch * (i + 0.5f);
            Vector2 hc = obb.Centre + obb.U * uOff - obb.V * (halfV * 0.30f);
            BowstringHangar(b, hc, obb.U, obb.V, hHalfU, hHalfV,
                Math.Clamp(nominalHeight, 10.0f, 15.0f), 5.5f, coarse, ground,
                brick, brickWindows, brickPilaster, roofDark, glazing);
        }

        // North-light sawtooth fabrication halls behind the hangars (+V).
        b.Begin("sawtooth_shops");
        int shops = Math.Clamp((int)(obb.Length / 180.0f), 2, 4);
        float sPitch = (obb.Length * 0.78f) / shops;
        float sHalfU = Math.Clamp(sPitch * 0.42f, 26.0f, 82.0f);
        float sHalfV = Math.Clamp(halfV * 0.32f, 20.0f, 48.0f);
        for (int i = 0; i < shops; i++)
        {
            float uOff = -obb.Length * 0.39f + sPitch * (i + 0.5f);
            Vector2 sc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.42f);
            Vector2[] ring = BoxRing(sc, obb.U, obb.V, sHalfU, sHalfV);
            (float gMin, float gMax) = SampleGround(ring, sc, ground);
            float eave = gMax + Math.Clamp(nominalHeight * 0.85f, 9.0f, 13.0f);
            if (coarse)
            {
                b.Body(ring, gMin - ElementFooting, eave, eave + 0.5f, brick, cap: false);
                b.Cap(ring, eave, eave - 0.1f, roof);
            }
            else
            {
                IndustrialShell(b, sc, obb.U, obb.V, sHalfU, sHalfV,
                    gMin - ElementFooting, eave, brickWindows, brick, brickPilaster);
                int teeth = Math.Clamp((int)(sHalfV * 2.0f / 11.0f), 4, 8);
                Sawtooth(b, sc, obb.U, obb.V, sHalfU, sHalfV, eave, 3.6f, teeth, roof, glazing);
            }
        }

        // Twin boiler smokestacks + elevated industrial water tower.
        b.Begin("chimneys");
        int stacks = Math.Clamp(parameters.Chimneys > 0 ? parameters.Chimneys : 2, 2, 4);
        float stackH = parameters.ChimneyMeters ?? 48.0f;
        for (int i = 0; i < stacks; i++)
        {
            Vector2 sc = obb.Centre + obb.U * ((i - (stacks - 1) * 0.5f) * 26.0f) + obb.V * (halfV * 0.06f);
            float lg = ground(sc.X, sc.Y);
            StackChimney(b, sc, lg, lg + stackH + (i & 1) * 5.0f, coarse, brick, glazing);
        }

        Vector2 wt = obb.Centre + obb.U * (halfU * 0.72f) + obb.V * (halfV * 0.12f);
        float wtg = ground(wt.X, wt.Y);
        b.Frustum(wt, 3.2f, 2.4f, coarse ? 6 : 10, wtg - ElementFooting, wtg + 22.0f, steel);
        b.Frustum(wt, 6.2f, 6.2f, coarse ? 8 : 14, wtg + 22.0f, wtg + 30.0f, platform, cap: true);
    }

    // -------------------------------------------------------------- shipyard

    private static void BuildShipyardWorks(
        Builder b, Obb obb, float nominalHeight, in Params parameters, bool coarse,
        GroundHeight ground, Color brick, Color brickWindows, Color brickPilaster,
        Color roof, Color roofDark, Color steel, Color platform, Color glazing)
    {
        float halfU = obb.Length * 0.5f;
        float halfV = obb.Width * 0.5f;
        // Dark weathered wet concrete & riveted hull steel for slipways and ships.
        Color quayDark = roofDark.Lerp(platform, 0.35f);
        Color hullSteel = glazing.Lerp(roofDark, 0.55f);

        // Building slipways & drydock piers anchored deep below waterline (-V flank).
        b.Begin("slipways");
        int ways = Math.Clamp((int)(obb.Length / 115.0f), 2, 5);
        float wPitch = (obb.Length * 0.76f) / ways;
        float quayHalfU = Math.Clamp(wPitch * 0.14f, 5.5f, 13.0f);
        float quayHalfV = Math.Clamp(halfV * 0.34f, 28.0f, 82.0f);
        for (int i = 0; i <= ways; i++)
        {
            float uOff = -obb.Length * 0.38f + wPitch * i;
            Vector2 qc = obb.Centre + obb.U * uOff - obb.V * (halfV * 0.28f);
            Vector2[] ring = BoxRing(qc, obb.U, obb.V, quayHalfU, quayHalfV);
            (float gMin, float gMax) = SampleGround(ring, qc, ground);
            float quayTop = Math.Max(gMax + 2.2f, 3.2f);
            b.Body(ring, Math.Min(gMin, 0.0f) - 14.0f, quayTop, quayTop + 0.4f, quayDark, cap: true);
        }

        // Steel ship hulls under construction + overhead slipway gantry frames between piers.
        b.Begin("cranes");
        for (int i = 0; i < ways; i++)
        {
            float uMid = -obb.Length * 0.38f + wPitch * (i + 0.5f);
            Vector2 sc = obb.Centre + obb.U * uMid - obb.V * (halfV * 0.28f);
            float lg = Math.Max(ground(sc.X, sc.Y), 0.5f);
            // Riveted steel ship hull cradle resting on the slipway ramp.
            float hullHalfU = Math.Clamp(wPitch * 0.18f, 6.0f, 13.0f);
            float hullHalfV = quayHalfV * 0.78f;
            Vector2[] hullRing = BoxRing(sc, obb.U, obb.V, hullHalfU, hullHalfV);
            b.Body(hullRing, lg - 10.0f, lg + 9.5f, lg + 10.2f, hullSteel, cap: true);
            if (!coarse)
            {
                // Narrow superstructure / keel block along the hull spine.
                Vector2[] deckRing = BoxRing(sc + obb.V * (hullHalfV * 0.15f), obb.U, obb.V,
                    hullHalfU * 0.52f, hullHalfV * 0.36f);
                b.Body(deckRing, lg + 9.5f, lg + 14.0f, lg + 14.4f, brick, cap: true);
                // Twin dark steel overhead portal gantry trusses spanning the slipway!
                for (int g = -1; g <= 1; g += 2)
                {
                    Vector2 gc = sc + obb.V * (g * hullHalfV * 0.48f);
                    float gx = Math.Max(ground(gc.X, gc.Y), 0.5f);
                    Vector2 left = gc - obb.U * (wPitch * 0.46f);
                    Vector2 right = gc + obb.U * (wPitch * 0.46f);
                    b.TaperedBox(left, obb.U, obb.V, 1.8f, gx - 6.0f, left, 1.2f, gx + 32.0f, glazing);
                    b.TaperedBox(right, obb.U, obb.V, 1.8f, gx - 6.0f, right, 1.2f, gx + 32.0f, glazing);
                    b.Beam(left, right, gx + 31.0f, gx + 31.0f, 2.2f, 2.4f, glazing);
                }
            }
        }

        // Slender dark-steel hammerhead cranes on alternating quay piers.
        for (int i = 0; i <= ways; i += 2)
        {
            float uOff = -obb.Length * 0.38f + wPitch * i;
            Vector2 cc = obb.Centre + obb.U * uOff - obb.V * (halfV * 0.24f);
            GantryCrane(b, cc, obb.U, obb.V, 38.0f + (i % 3) * 4.0f, 28.0f, coarse, ground, glazing, roofDark);
        }

        // Long plater, boiler & fitting-out halls behind the slipways (+V).
        b.Begin("sheds");
        int halls = Math.Clamp((int)(obb.Length / 190.0f), 2, 4);
        float hPitch = (obb.Length * 0.80f) / halls;
        float hHalfU = Math.Clamp(hPitch * 0.42f, 28.0f, 88.0f);
        float hHalfV = Math.Clamp(halfV * 0.24f, 16.0f, 38.0f);
        for (int i = 0; i < halls; i++)
        {
            float uOff = -obb.Length * 0.40f + hPitch * (i + 0.5f);
            Vector2 hc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.42f);
            Vector2[] ring = BoxRing(hc, obb.U, obb.V, hHalfU, hHalfV);
            (float gMin, float gMax) = SampleGround(ring, hc, ground);
            float eave = gMax + Math.Clamp(nominalHeight, 12.0f, 18.0f);
            if (coarse)
            {
                b.Body(ring, gMin - ElementFooting, eave, eave + 0.5f, brick, cap: false);
                b.Cap(ring, eave, eave - 0.1f, roofDark);
            }
            else
            {
                IndustrialShell(b, hc, obb.U, obb.V, hHalfU, hHalfV,
                    gMin - ElementFooting, eave, brickWindows, brick, brickPilaster);
                b.HippedRoof(hc, obb.U, obb.V, hHalfU, hHalfV, eave, 4.2f, roof, hip: false);
            }
        }

        b.Begin("chimneys");
        float stackH = parameters.ChimneyMeters ?? 52.0f;
        for (int i = 0; i < 2; i++)
        {
            Vector2 sc = obb.Centre + obb.U * ((i == 0 ? -0.35f : 0.35f) * halfU) + obb.V * (halfV * 0.65f);
            float lg = ground(sc.X, sc.Y);
            StackChimney(b, sc, lg, lg + stackH, coarse, brick, glazing);
        }
    }

    // -------------------------------------------------------- chemical_works

    private static void BuildChemicalWorks(
        Builder b, Obb obb, float nominalHeight, in Params parameters, bool coarse,
        GroundHeight ground, Color brick, Color brickWindows, Color brickPilaster,
        Color roof, Color roofDark, Color steel, Color platform, Color glazing)
    {
        var rng = new SiteRng(parameters.Key ^ 0x4348454D574F524BUL);
        float halfU = obb.Length * 0.5f;
        float halfV = obb.Width * 0.5f;

        // Reactor & synthesis halls across the center.
        b.Begin("halls");
        int count = Math.Clamp((int)(obb.Length / 160.0f), 2, 5);
        float pitch = (obb.Length * 0.72f) / count;
        float hHalfU = Math.Clamp(pitch * 0.38f, 20.0f, 68.0f);
        float hHalfV = Math.Clamp(halfV * 0.28f, 16.0f, 40.0f);
        for (int i = 0; i < count; i++)
        {
            float uOff = -obb.Length * 0.36f + pitch * (i + 0.5f);
            Vector2 hc = obb.Centre + obb.U * uOff + obb.V * (halfV * 0.12f);
            Vector2[] ring = BoxRing(hc, obb.U, obb.V, hHalfU, hHalfV);
            (float gMin, float gMax) = SampleGround(ring, hc, ground);
            float eave = gMax + Math.Clamp(nominalHeight + (i % 2) * 3.0f, 12.0f, 22.0f);
            if (coarse)
            {
                b.Body(ring, gMin - ElementFooting, eave, eave + 0.5f, brick, cap: false);
                b.Cap(ring, eave, eave - 0.1f, roofDark);
            }
            else
            {
                IndustrialShell(b, hc, obb.U, obb.V, hHalfU, hHalfV,
                    gMin - ElementFooting, eave, brickWindows, brick, brickPilaster);
                b.HippedRoof(hc, obb.U, obb.V, hHalfU, hHalfV, eave, 3.2f, roof, hip: false);
            }
        }

        // Cooling towers & tall chemical storage silos.
        b.Begin("cooling_towers");
        int towers = obb.Length >= 420.0f ? 3 : 2;
        for (int i = 0; i < towers; i++)
        {
            float uOff = (-0.5f + i / Math.Max(towers - 1.0f, 1.0f)) * obb.Length * 0.48f;
            Vector2 tc = obb.Centre + obb.U * uOff - obb.V * (halfV * 0.52f);
            CoolingTower(b, tc, 12.5f, 34.0f, coarse, ground, platform, steel);
        }

        b.Begin("silos");
        for (int i = 0; i < 6; i++)
        {
            Vector2 sc = obb.Centre + obb.U * ((-0.35f + i * 0.14f) * obb.Length) + obb.V * (halfV * 0.62f);
            float lg = ground(sc.X, sc.Y);
            DistillationColumn(b, sc, 4.2f, 22.0f + (i % 3) * 4.0f, coarse, lg, platform, steel, glazing);
        }

        BuildBundedTankFarm(b, obb.Centre + obb.U * (halfU * 0.62f) - obb.V * (halfV * 0.15f),
            obb.U, obb.V, Math.Clamp(halfU * 0.42f, 45.0f, 140.0f), Math.Clamp(halfV * 0.72f, 45.0f, 130.0f),
            9.5f, 10.5f, coarse, ground, steel, platform, glazing, ref rng);

        b.Begin("chimneys");
        int stacks = Math.Clamp(parameters.Chimneys > 0 ? parameters.Chimneys : 4, 2, 6);
        float stackH = parameters.ChimneyMeters ?? 62.0f;
        for (int i = 0; i < stacks; i++)
        {
            float frac = stacks > 1 ? (-0.5f + i / (stacks - 1.0f)) : 0.0f;
            Vector2 sc = obb.Centre + obb.U * (frac * obb.Length * 0.45f) - obb.V * (halfV * 0.16f);
            float lg = ground(sc.X, sc.Y);
            StackChimney(b, sc, lg, lg + stackH + (i % 2) * 5.0f, coarse, brick, glazing);
        }
    }

    // -------------------------------------------------------------- colliery

    private static void BuildCollieryWorks(
        Builder b, Obb obb, float nominalHeight, in Params parameters, bool coarse,
        GroundHeight ground, Color brick, Color brickWindows, Color brickPilaster,
        Color roofDark, Color steel, Color platform, Color glazing)
    {
        float halfU = obb.Length * 0.5f;
        float halfV = obb.Width * 0.5f;

        // Twin signature pithead winding towers (Doppelbock / A-frame silhouettes).
        b.Begin("headframes");
        PitheadWindingTower(b, obb.Centre - obb.U * (halfU * 0.24f), obb.U, obb.V, 42.0f, coarse, ground, steel, glazing);
        PitheadWindingTower(b, obb.Centre + obb.U * (halfU * 0.12f), obb.U, obb.V, 36.0f, coarse, ground, steel, glazing);

        // Washery & screening hall + inclined coal conveyor bridge.
        b.Begin("washery");
        Vector2 wc = obb.Centre + obb.U * (halfU * 0.42f);
        float wHalfU = Math.Clamp(halfU * 0.24f, 22.0f, 65.0f);
        float wHalfV = Math.Clamp(halfV * 0.34f, 16.0f, 38.0f);
        Vector2[] wRing = BoxRing(wc, obb.U, obb.V, wHalfU, wHalfV);
        (float gMin, float gMax) = SampleGround(wRing, wc, ground);
        float eave = gMax + Math.Clamp(nominalHeight + 4.0f, 16.0f, 24.0f);
        if (coarse)
        {
            b.Body(wRing, gMin - ElementFooting, eave, eave + 0.5f, brick, cap: false);
        }
        else
        {
            IndustrialShell(b, wc, obb.U, obb.V, wHalfU, wHalfV,
                gMin - ElementFooting, eave, brickWindows, brick, brickPilaster);
            Vector2 pA = obb.Centre - obb.U * (halfU * 0.20f);
            Vector2 pB = wc - obb.U * wHalfU;
            b.Beam(pA, pB, ground(pA.X, pA.Y) + 12.0f, eave - 2.0f, 4.5f, 3.8f, steel);
        }
        b.Cap(wRing, eave, eave - 0.1f, roofDark);

        // Coke battery + cooling tower + tall stack.
        BuildCokeBattery(b, obb.Centre - obb.U * (halfU * 0.45f) + obb.V * (halfV * 0.42f),
            obb.U, obb.V, coarse, ground, brick, brickWindows, brickPilaster, roofDark, glazing);
        CoolingTower(b, obb.Centre + obb.U * (halfU * 0.42f) - obb.V * (halfV * 0.48f),
            12.0f, 32.0f, coarse, ground, platform, steel);

        b.Begin("chimneys");
        float stackH = parameters.ChimneyMeters ?? 58.0f;
        Vector2 sc = obb.Centre - obb.U * (halfU * 0.08f) + obb.V * (halfV * 0.36f);
        float lg = ground(sc.X, sc.Y);
        StackChimney(b, sc, lg, lg + stackH, coarse, brick, glazing);
    }

    // ----------------------------------------------------------- hydro_power

    private static void BuildHydroPowerWorks(
        Builder b, Obb obb, float nominalHeight, in Params parameters, bool coarse,
        GroundHeight ground, Color brick, Color brickWindows, Color brickPilaster,
        Color roofDark, Color steel, Color platform, Color glazing)
    {
        float halfU = obb.Length * 0.5f;
        float halfV = obb.Width * 0.5f;

        // Monumental hydro turbine house seated relative to centre grade (never stretched to cliff crest!).
        b.Begin("powerhouse");
        float pHalfU = Math.Clamp(halfU * 0.62f, 24.0f, 62.0f);
        float pHalfV = Math.Clamp(halfV * 0.20f, 10.0f, 18.0f);
        Vector2[] ring = BoxRing(obb.Centre, obb.U, obb.V, pHalfU, pHalfV);
        float gMid = ground(obb.Centre.X, obb.Centre.Y);
        float eave = gMid + Math.Clamp(nominalHeight, 14.0f, 24.0f);
        float baseY = gMid - 22.0f;
        if (coarse)
        {
            b.Body(ring, baseY, eave, eave + 0.5f, platform, cap: false);
        }
        else
        {
            IndustrialShell(b, obb.Centre, obb.U, obb.V, pHalfU, pHalfV,
                baseY, eave, brickWindows, platform, brickPilaster);
        }
        b.Cap(ring, eave, eave - 0.1f, roofDark);

        // Automatically detect the steepest uphill flank across +/-V (or +/-U) so penstocks
        // always descend down the real mountain slope into the turbine house.
        float gPosV = ground((obb.Centre + obb.V * (halfV * 1.1f)).X, (obb.Centre + obb.V * (halfV * 1.1f)).Y);
        float gNegV = ground((obb.Centre - obb.V * (halfV * 1.1f)).X, (obb.Centre - obb.V * (halfV * 1.1f)).Y);
        Vector2 uphill = gPosV >= gNegV ? obb.V : -obb.V;
        b.Begin("penstocks");
        int pipes = Math.Clamp((int)(pHalfU * 2.0f / 11.0f), 6, 11);
        float slopeRun = Math.Max(halfV * 1.65f, 140.0f);
        for (int i = 0; i < pipes; i++)
        {
            float uOff = pipes > 1 ? (-0.78f + 1.56f * i / (pipes - 1.0f)) * pHalfU : 0.0f;
            Vector2 low = obb.Centre + obb.U * uOff + uphill * (pHalfV * 0.85f);
            Vector2 mid = obb.Centre + obb.U * uOff + uphill * (slopeRun * 0.52f);
            Vector2 high = obb.Centre + obb.U * uOff + uphill * slopeRun;
            float zLow = gMid + 5.0f;
            float zMid = Math.Max(ground(mid.X, mid.Y) + 2.2f, zLow + 18.0f);
            float zHigh = Math.Max(ground(high.X, high.Y) + 2.2f, zMid + 22.0f);
            b.Beam(low, mid, zLow, zMid, 2.2f, 2.2f, glazing);
            b.Beam(mid, high, zMid, zHigh, 2.2f, 2.2f, glazing);
        }
        // Uphill valve house anchoring the penstock crest.
        Vector2 vh = obb.Centre + uphill * (slopeRun + 8.0f);
        float vhg = ground(vh.X, vh.Y);
        Vector2[] vRing = BoxRing(vh, obb.U, obb.V, pHalfU * 0.85f, 8.0f);
        b.Body(vRing, vhg - 12.0f, vhg + 9.0f, vhg + 9.4f, platform, cap: true);

        // Outdoor transformer switchyard portals on the opposite flank.
        if (!coarse)
        {
            b.Begin("switchyard");
            for (int i = 0; i < 4; i++)
            {
                float uOff = (-0.6f + 0.4f * i) * pHalfU;
                Vector2 sw = obb.Centre + obb.U * uOff - uphill * (pHalfV + 14.0f);
                float lg = ground(sw.X, sw.Y);
                b.TaperedBox(sw - obb.U * 8.0f, obb.U, obb.V, 0.7f, lg - 0.5f, sw - obb.U * 8.0f, 0.45f, lg + 13.0f, steel);
                b.TaperedBox(sw + obb.U * 8.0f, obb.U, obb.V, 0.7f, lg - 0.5f, sw + obb.U * 8.0f, 0.45f, lg + 13.0f, steel);
                b.Beam(sw - obb.U * 8.5f, sw + obb.U * 8.5f, lg + 12.2f, lg + 12.2f, 0.8f, 0.8f, glazing);
            }
        }
    }

    // --------------------------------------------------- reusable primitives

    private static void BuildBundedTankFarm(
        Builder b, Vector2 centre, Vector2 u, Vector2 v, float spanU, float spanV,
        float tankR, float tankH, bool coarse, GroundHeight ground,
        Color steel, Color platform, Color glazing, ref SiteRng rng)
    {
        float pitch = tankR * 2.65f;
        int nx = Math.Clamp((int)(spanU / pitch), 2, 5);
        int ny = Math.Clamp((int)(spanV / pitch), 2, 4);
        float halfU = ((nx - 1) * pitch) * 0.5f + tankR + 6.5f;
        float halfV = ((ny - 1) * pitch) * 0.5f + tankR + 6.5f;

        // Sloped earth containment dyke enclosing the tank farm.
        Vector2[] corners = BoxRing(centre, u, v, halfU, halfV);
        for (int i = 0; i < 4; i++)
        {
            Vector2 a = corners[i], c = corners[(i + 1) % 4];
            float ga = ground(a.X, a.Y);
            float gc = ground(c.X, c.Y);
            b.Beam(a, c, ga + 1.2f, gc + 1.2f, 4.4f, 2.8f, platform);
        }

        int sides = coarse ? 8 : 16;
        for (int ix = 0; ix < nx; ix++)
        {
            for (int iy = 0; iy < ny; iy++)
            {
                float du = (ix - (nx - 1) * 0.5f) * pitch;
                float dv = (iy - (ny - 1) * 0.5f) * pitch;
                Vector2 tc = centre + u * du + v * dv;
                float lg = ground(tc.X, tc.Y);
                float h = tankH * (0.90f + rng.Float() * 0.18f);
                Color body = ((ix + 2 * iy) % 3 == 0) ? platform : steel;
                b.Frustum(tc, tankR, tankR, sides, lg - ElementFooting, lg + h, body, cap: coarse);
                if (!coarse)
                {
                    b.ConeRoof(tc, tankR * 1.01f, lg + h, tankR * 0.14f, sides, glazing);
                }
            }
        }
    }

    private static void DistillationColumn(
        Builder b, Vector2 centre, float radius, float height, bool coarse,
        float localGround, Color steel, Color platform, Color glazing)
    {
        int sides = coarse ? 6 : 12;
        b.Frustum(centre, radius * 1.35f, radius * 1.25f, sides, localGround - ElementFooting, localGround + 3.0f, platform);
        b.Frustum(centre, radius, radius * 0.92f, sides, localGround + 3.0f, localGround + height, steel, cap: true);
        if (!coarse)
        {
            b.Frustum(centre, radius * 1.45f, radius * 1.45f, sides, localGround + height * 0.45f, localGround + height * 0.48f, glazing, cap: true);
            b.Frustum(centre, radius * 1.40f, radius * 1.40f, sides, localGround + height * 0.78f, localGround + height * 0.81f, glazing, cap: true);
        }
    }

    private static void CoolingTower(
        Builder b, Vector2 centre, float baseRadius, float height, bool coarse,
        GroundHeight ground, Color concrete, Color dark)
    {
        int sides = coarse ? 8 : 16;
        float lg = ground(centre.X, centre.Y);
        float waistR = baseRadius * 0.62f;
        float topR = baseRadius * 0.74f;
        float waistY = lg + height * 0.68f;
        b.Frustum(centre, baseRadius, waistR, sides, lg - ElementFooting, waistY, concrete);
        b.Frustum(centre, waistR, topR, sides, waistY, lg + height, concrete);
        b.Cap(Circle(centre, topR * 0.94f, sides), lg + height - 0.6f, lg + height - 0.2f, dark);
    }

    private static void BowstringHangar(
        Builder b, Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
        float wallHeight, float archRise, bool coarse, GroundHeight ground,
        Color brick, Color brickWindows, Color brickPilaster, Color roofDark, Color glazing)
    {
        Vector2[] ring = BoxRing(centre, u, v, halfU, halfV);
        (float gMin, float gMax) = SampleGround(ring, centre, ground);
        float baseY = gMin - ElementFooting;
        float eave = gMax + wallHeight;
        if (coarse)
        {
            b.Body(ring, baseY, eave, eave + 0.5f, brick, cap: false);
            b.HippedRoof(centre, u, v, halfU, halfV, eave, archRise, roofDark, hip: false);
            return;
        }

        IndustrialShell(b, centre, u, v, halfU, halfV, baseY, eave, brickWindows, brick, brickPilaster);
        // Segmented barrel-vault roof (5 strips across V).
        const int segs = 5;
        for (int s = 0; s < segs; s++)
        {
            float a0 = Mathf.Pi * s / segs;
            float a1 = Mathf.Pi * (s + 1) / segs;
            float v0 = -Mathf.Cos(a0) * halfV;
            float v1 = -Mathf.Cos(a1) * halfV;
            float y0 = eave + Mathf.Sin(a0) * archRise;
            float y1 = eave + Mathf.Sin(a1) * archRise;
            Vector2 p0 = centre - u * halfU + v * v0;
            Vector2 p1 = centre + u * halfU + v * v0;
            Vector2 p2 = centre + u * halfU + v * v1;
            Vector2 p3 = centre - u * halfU + v * v1;
            b.Quad(P(p0, y0), P(p1, y0), P(p2, y1), P(p3, y1),
                new Vector2(0.0f, y0), new Vector2(halfU * 2.0f, y0),
                new Vector2(halfU * 2.0f, y1), new Vector2(0.0f, y1), eave, roofDark);
        }

        // Dark recessed hangar doors on the apron face (-V).
        Vector2 dA = centre - u * (halfU * 0.72f) - v * (halfV + 0.08f);
        Vector2 dB = centre + u * (halfU * 0.72f) - v * (halfV + 0.08f);
        b.Quad(P(dA, gMax + 0.4f), P(dB, gMax + 0.4f), P(dB, eave - 1.5f), P(dA, eave - 1.5f),
            new Vector2(0.0f, 0.0f), new Vector2(halfU * 1.44f, 0.0f),
            new Vector2(halfU * 1.44f, wallHeight), new Vector2(0.0f, wallHeight), eave + 0.5f, glazing);
    }

    private static void GantryCrane(
        Builder b, Vector2 centre, Vector2 u, Vector2 v, float height, float jibLength,
        bool coarse, GroundHeight ground, Color steel, Color dark)
    {
        float lg = Math.Max(ground(centre.X, centre.Y), 0.5f);
        b.TaperedBox(centre, u, v, 2.6f, lg - 10.0f, centre, 1.4f, lg + height, steel);
        Vector2 tipA = centre - v * (jibLength * 0.65f);
        Vector2 tipB = centre + v * (jibLength * 0.35f);
        b.Beam(tipA, tipB, lg + height, lg + height, 2.0f, 1.8f, dark);
        if (!coarse)
        {
            b.TaperedBox(centre + v * (jibLength * 0.30f), u, v, 2.6f, lg + height - 2.2f,
                centre + v * (jibLength * 0.30f), 2.6f, lg + height + 1.2f, dark);
        }
    }

    private static void PitheadWindingTower(
        Builder b, Vector2 centre, Vector2 u, Vector2 v, float height,
        bool coarse, GroundHeight ground, Color steel, Color dark)
    {
        float lg = ground(centre.X, centre.Y);
        // Twin splayed A-frame legs rising to the winding wheelhouse crown.
        b.TaperedBox(centre - u * 7.0f, u, v, 2.4f, lg - ElementFooting, centre - u * 2.2f, 1.4f, lg + height * 0.86f, steel);
        b.TaperedBox(centre + u * 7.0f, u, v, 2.4f, lg - ElementFooting, centre + u * 2.2f, 1.4f, lg + height * 0.86f, steel);
        b.TaperedBox(centre, u, v, 5.2f, lg + height * 0.82f, centre, 5.6f, lg + height, dark);
        if (!coarse)
        {
            b.Beam(centre - u * 16.0f, centre - u * 2.5f, lg + 1.0f, lg + height * 0.82f, 1.8f, 1.8f, steel);
            b.Beam(centre + u * 16.0f, centre + u * 2.5f, lg + 1.0f, lg + height * 0.82f, 1.8f, 1.8f, steel);
        }
    }

    /// <summary>Triplet of domed Cowper hot-blast stoves flanking a steelworks blast furnace.</summary>
    private static void CowperStoveTriplet(
        Builder b, Vector2 furnaceCentre, Vector2 u, Vector2 v, bool coarse,
        GroundHeight ground, Color steel, Color platform)
    {
        int sides = coarse ? 6 : 12;
        for (int i = -1; i <= 1; i++)
        {
            Vector2 sc = furnaceCentre + u * (i * 8.2f) + v * 16.0f;
            float lg = ground(sc.X, sc.Y);
            b.Frustum(sc, 3.3f, 3.2f, sides, lg - ElementFooting, lg + 26.0f, steel, cap: coarse);
            if (!coarse)
            {
                b.Frustum(sc, 3.2f, 1.4f, sides, lg + 26.0f, lg + 28.5f, platform, cap: true);
            }
        }
    }
}
