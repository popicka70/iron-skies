using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free runtime palette calibration, flat-roof index resolution, and wall-vs-roof
/// contrast separation (zero edits to regional <c>palettes/*.json</c> files).
/// </summary>
public static class BuildingPaletteResolver
{
    public const int SliceClayTile = 4;
    public const int SliceSlate = 5;
    public const int SliceCorrugated = 6;
    public const int SliceZinc = 8;
    public const int SliceTarGravel = 9;
    public const int SliceBeavertail = 10;

    /// <summary>
    /// Computes calibrated sRGB roof colours (before linearization) so sunlit European
    /// zinc/tin/stone roofs do not wash out to chalk white against light limestone/stucco walls
    /// under top-down physical sky+sun lighting. North Africa terraces remain unchanged.
    /// </summary>
    public static (float R, float G, float B) CalibrateRoofSrgb(
        float r, float g, float b, int materialSlice, bool isNorthAfrica)
    {
        r = System.Math.Clamp(r, 0.0f, 1.0f);
        g = System.Math.Clamp(g, 0.0f, 1.0f);
        b = System.Math.Clamp(b, 0.0f, 1.0f);
        if (isNorthAfrica)
        {
            return (r, g, b);
        }

        float luma = Luma(r, g, b);
        float maxC = MathF.Max(r, MathF.Max(g, b));
        float minC = MathF.Min(r, MathF.Min(g, b));
        float chroma = maxC - minC;

        // Weathered European zinc/lead/galvanised roofs (neutral grey, NOT green copper patina):
        // in midday sun a 0.56-0.64 sRGB roof reflects nearly as bright as cream limestone walls.
        if ((materialSlice == SliceZinc || materialSlice == SliceCorrugated) && chroma < 0.10f && luma > 0.40f)
        {
            float targetLuma = 0.34f + (luma - 0.40f) * 0.22f;
            float scale = targetLuma / MathF.Max(luma, 0.001f);
            r = System.Math.Clamp(r * scale * 0.94f, 0.0f, 1.0f);
            g = System.Math.Clamp(g * scale * 0.99f, 0.0f, 1.0f);
            b = System.Math.Clamp(b * scale * 1.06f, 0.0f, 1.0f);
            return (r, g, b);
        }

        // Other overly bright neutral-grey European roofs (e.g. pale stone slabs / whitewash flats).
        if (chroma < 0.08f && luma > 0.48f)
        {
            float targetLuma = 0.42f + (luma - 0.48f) * 0.28f;
            float scale = targetLuma / MathF.Max(luma, 0.001f);
            return (
                System.Math.Clamp(r * scale, 0.0f, 1.0f),
                System.Math.Clamp(g * scale, 0.0f, 1.0f),
                System.Math.Clamp(b * scale, 0.0f, 1.0f));
        }

        return (r, g, b);
    }

    /// <summary>
    /// Selects up to 3 authentic flat-roof palette indices for a region's palette based on its
    /// explicit PBR roof material slices and roof colours (replacing the old Normandy-only {0,1,5}
    /// hardcode which picked red clay tiles on 33 of 40 palettes).
    /// </summary>
    public static int[] ResolveFlatRoofIndices(
        float[][] roofs,
        int[] roofMaterialTable,
        bool isNorthAfrica)
    {
        if (roofs.Length == 0)
        {
            return new[] { 0 };
        }

        var scored = new List<(int Priority, float TieBreak, int Index)>(roofs.Length);
        for (int i = 0; i < roofs.Length; i++)
        {
            float[] c = roofs[i];
            if (c.Length < 3)
            {
                continue;
            }

            int slice = i < roofMaterialTable.Length ? roofMaterialTable[i] : SliceSlate;
            (float r, float g, float b) = CalibrateRoofSrgb(c[0], c[1], c[2], slice, isNorthAfrica);
            float luma = Luma(r, g, b);
            float chroma = MathF.Max(r, MathF.Max(g, b)) - MathF.Min(r, MathF.Min(g, b));

            if (isNorthAfrica)
            {
                if (slice == SliceTarGravel)
                {
                    scored.Add((0, -luma, i));
                }
                continue;
            }

            // Never assign curved clay/beaver-tail tile colours to a flat tar/slate roof deck.
            if (slice == SliceClayTile || slice == SliceBeavertail)
            {
                continue;
            }

            if (slice == SliceTarGravel)
            {
                scored.Add((0, luma, i));
            }
            else if (slice == SliceSlate && luma <= 0.44f && chroma <= 0.11f)
            {
                scored.Add((1, luma, i));
            }
            else if ((slice == SliceZinc || slice == SliceCorrugated) && luma <= 0.45f && chroma <= 0.10f)
            {
                scored.Add((2, luma, i));
            }
            else if (luma <= 0.40f && chroma <= 0.10f)
            {
                scored.Add((3, luma, i));
            }
        }

        if (scored.Count == 0)
        {
            // Fallback: pick the least-red, darkest roof available in the palette.
            for (int i = 0; i < roofs.Length; i++)
            {
                float[] c = roofs[i];
                if (c.Length < 3) continue;
                float redness = MathF.Max(0.0f, c[0] - c[2]);
                scored.Add((4, redness * 2.0f + Luma(c[0], c[1], c[2]), i));
            }
        }

        scored.Sort(static (a, b) =>
        {
            int cmp = a.Priority.CompareTo(b.Priority);
            if (cmp != 0) return cmp;
            cmp = a.TieBreak.CompareTo(b.TieBreak);
            return cmp != 0 ? cmp : a.Index.CompareTo(b.Index);
        });

        int take = System.Math.Min(3, scored.Count);
        var result = new int[take];
        for (int i = 0; i < take; i++)
        {
            result[i] = scored[i].Index;
        }
        return result;
    }

    /// <summary>
    /// Selects regional pitched-roof palette indices (clay tile, beaver-tail, slate, weathered zinc —
    /// never tarred-felt flat decks) used when a residential/courtyard building upgraded from Flat
    /// to a pitched roof would otherwise inherit a black tarred-felt roof index.
    /// </summary>
    public static int[] ResolvePitchedRoofIndices(
        float[][] roofs,
        int[] roofMaterialTable,
        bool isNorthAfrica)
    {
        if (roofs.Length == 0)
        {
            return new[] { 0 };
        }

        var scored = new List<(int Priority, int Index)>(roofs.Length);
        for (int i = 0; i < roofs.Length; i++)
        {
            if (roofs[i].Length < 3) continue;
            int slice = i < roofMaterialTable.Length ? roofMaterialTable[i] : SliceSlate;
            if (!isNorthAfrica && slice == SliceTarGravel) continue;
            int prio = slice is SliceClayTile or SliceBeavertail ? 0
                : slice == SliceSlate ? 1
                : slice == SliceZinc ? 2
                : 3;
            scored.Add((prio, i));
        }

        if (scored.Count == 0)
        {
            return new[] { 0 };
        }

        scored.Sort(static (a, b) =>
        {
            int cmp = a.Priority.CompareTo(b.Priority);
            return cmp != 0 ? cmp : a.Index.CompareTo(b.Index);
        });

        int take = System.Math.Min(4, scored.Count);
        var result = new int[take];
        for (int i = 0; i < take; i++)
        {
            result[i] = scored[i].Index;
        }
        return result;
    }

    /// <summary>
    /// Picks the highest-contrast pitched roof index from <paramref name="pitchedIndices"/> against
    /// wall colour <paramref name="wallIndex"/> (never returns black tarred felt on European pitched roofs).
    /// </summary>
    public static int PickContrastingPitchedRoof(
        int wallIndex,
        byte variant,
        int[] pitchedIndices,
        float[][] wallsSrgb,
        float[][] roofsSrgb,
        int[] roofMaterialTable,
        bool isNorthAfrica)
    {
        if (pitchedIndices.Length == 0)
        {
            return 0;
        }

        int fallback = pitchedIndices[variant % pitchedIndices.Length];
        if (isNorthAfrica || wallIndex < 0 || wallIndex >= wallsSrgb.Length || wallsSrgb[wallIndex].Length < 3)
        {
            return fallback;
        }

        float wr = wallsSrgb[wallIndex][0], wg = wallsSrgb[wallIndex][1], wb = wallsSrgb[wallIndex][2];
        int best = fallback;
        float bestScore = -1.0f;
        for (int i = 0; i < pitchedIndices.Length; i++)
        {
            int ci = pitchedIndices[(variant + i) % pitchedIndices.Length];
            if (ci < 0 || ci >= roofsSrgb.Length || roofsSrgb[ci].Length < 3) continue;
            int sl = ci < roofMaterialTable.Length ? roofMaterialTable[ci] : SliceSlate;
            (float cr, float cg, float cb) = CalibrateRoofSrgb(
                roofsSrgb[ci][0], roofsSrgb[ci][1], roofsSrgb[ci][2], sl, false);
            float score = ContrastScore(wr, wg, wb, cr, cg, cb);
            if (!IsSameColorCollision(wr, wg, wb, cr, cg, cb))
            {
                return ci;
            }
            if (score > bestScore)
            {
                bestScore = score;
                best = ci;
            }
        }
        return best;
    }

    /// <summary>
    /// Builds 1-to-1 aligned wall and roof variant arrays for one archetype, resolving same-colour
    /// wall/roof collisions (e.g. red brick walls paired with identical red clay roofs, or grey
    /// stone/stucco walls paired with identical grey roofs) deterministically at palette load time.
    /// </summary>
    public static void BuildContrastedArchetypePairs(
        string archetypeName,
        int[] rawWalls,
        int[] rawRoofs,
        float[][] wallsSrgb,
        float[][] roofsSrgb,
        int[] roofMaterialTable,
        bool isNorthAfrica,
        out int[] alignedWalls,
        out int[] alignedRoofs)
    {
        int n = System.Math.Max(1, System.Math.Max(rawWalls.Length, rawRoofs.Length));
        alignedWalls = new int[n];
        alignedRoofs = new int[n];

        for (int v = 0; v < n; v++)
        {
            int w = rawWalls.Length > 0 ? System.Math.Clamp(rawWalls[v % rawWalls.Length], 0, System.Math.Max(0, wallsSrgb.Length - 1)) : 0;
            int r = rawRoofs.Length > 0 ? System.Math.Clamp(rawRoofs[v % rawRoofs.Length], 0, System.Math.Max(0, roofsSrgb.Length - 1)) : 0;
            alignedWalls[v] = w;
            alignedRoofs[v] = r;
        }

        if (isNorthAfrica || wallsSrgb.Length == 0 || roofsSrgb.Length < 2
            || archetypeName is "fort" or "chimney")
        {
            return;
        }

        bool allowTar = archetypeName is "industrial" or "hangar" or "shed" or "water_tower";

        for (int v = 0; v < n; v++)
        {
            int wIdx = alignedWalls[v];
            int rIdx = alignedRoofs[v];
            if (wIdx >= wallsSrgb.Length || rIdx >= roofsSrgb.Length
                || wallsSrgb[wIdx].Length < 3 || roofsSrgb[rIdx].Length < 3)
            {
                continue;
            }

            float wr = wallsSrgb[wIdx][0], wg = wallsSrgb[wIdx][1], wb = wallsSrgb[wIdx][2];
            int rSlice = rIdx < roofMaterialTable.Length ? roofMaterialTable[rIdx] : SliceSlate;
            (float rr, float rg, float rb) = CalibrateRoofSrgb(
                roofsSrgb[rIdx][0], roofsSrgb[rIdx][1], roofsSrgb[rIdx][2], rSlice, false);

            if (!IsSameColorCollision(wr, wg, wb, rr, rg, rb))
            {
                continue;
            }

            int bestIdx = rIdx;
            float bestScore = ContrastScore(wr, wg, wb, rr, rg, rb);

            // 1. Prefer an existing contrasting roof from this archetype's own regional roof pool.
            bool foundNative = false;
            for (int i = 0; i < rawRoofs.Length; i++)
            {
                int ci = rawRoofs[i];
                if (ci < 0 || ci >= roofsSrgb.Length || roofsSrgb[ci].Length < 3) continue;
                int cSlice = ci < roofMaterialTable.Length ? roofMaterialTable[ci] : SliceSlate;
                if (!allowTar && cSlice == SliceTarGravel) continue;
                (float cr, float cg, float cb) = CalibrateRoofSrgb(
                    roofsSrgb[ci][0], roofsSrgb[ci][1], roofsSrgb[ci][2], cSlice, false);
                float score = ContrastScore(wr, wg, wb, cr, cg, cb);
                if (!IsSameColorCollision(wr, wg, wb, cr, cg, cb) && score > bestScore + 0.03f)
                {
                    bestScore = score;
                    bestIdx = ci;
                    foundNative = true;
                }
            }

            // 2. Only fall back to other regional palette roofs if the archetype's own pool had no non-colliding option.
            if (!foundNative)
            {
                for (int ci = 0; ci < roofsSrgb.Length; ci++)
                {
                    if (roofsSrgb[ci].Length < 3) continue;
                    int cSlice = ci < roofMaterialTable.Length ? roofMaterialTable[ci] : SliceSlate;
                    if (!allowTar && cSlice == SliceTarGravel) continue;
                    (float cr, float cg, float cb) = CalibrateRoofSrgb(
                        roofsSrgb[ci][0], roofsSrgb[ci][1], roofsSrgb[ci][2], cSlice, false);
                    float score = ContrastScore(wr, wg, wb, cr, cg, cb);
                    if (score > bestScore + 0.04f)
                    {
                        bestScore = score;
                        bestIdx = ci;
                    }
                }
            }

            alignedRoofs[v] = bestIdx;
        }
    }

    public static bool IsSameColorCollision(
        float wr, float wg, float wb, float rr, float rg, float rb)
    {
        float drgb = MathF.Sqrt((wr - rr) * (wr - rr) + (wg - rg) * (wg - rg) + (wb - rb) * (wb - rb));
        if (drgb < 0.21f)
        {
            return true;
        }

        // Top-down roofs receive ~1.25x higher sky+sun irradiance than vertical walls, so a roof
        // with similar hue and slightly lower albedo renders nearly identical in brightness & hue.
        float wl = Luma(wr, wg, wb);
        float rl = Luma(rr, rg, rb);
        float dlLit = MathF.Abs(wl - rl * 1.25f);
        float dchrom = ChromaticityDistance(wr, wg, wb, wl, rr, rg, rb, rl);
        return dchrom < 0.18f && dlLit < 0.11f;
    }

    private static float ContrastScore(
        float wr, float wg, float wb, float rr, float rg, float rb)
    {
        float drgb = MathF.Sqrt((wr - rr) * (wr - rr) + (wg - rg) * (wg - rg) + (wb - rb) * (wb - rb));
        float wl = Luma(wr, wg, wb);
        float rl = Luma(rr, rg, rb);
        float dlLit = MathF.Abs(wl - rl * 1.25f);
        float dchrom = ChromaticityDistance(wr, wg, wb, wl, rr, rg, rb, rl);
        return drgb + 0.55f * dchrom + 0.30f * dlLit;
    }

    private static float ChromaticityDistance(
        float wr, float wg, float wb, float wl,
        float rr, float rg, float rb, float rl)
    {
        float invW = 1.0f / MathF.Max(wl, 0.06f);
        float invR = 1.0f / MathF.Max(rl, 0.06f);
        float dx = wr * invW - rr * invR;
        float dy = wg * invW - rg * invR;
        float dz = wb * invW - rb * invR;
        return MathF.Sqrt(dx * dx + dy * dy + dz * dz);
    }

    private static float Luma(float r, float g, float b) => 0.299f * r + 0.587f * g + 0.114f * b;
}
