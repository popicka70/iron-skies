using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public static partial class LandmarkKit
{
    private static Color ScorchTint(Color c, bool scorched) =>
        scorched ? new Color(c.R * 0.42f, c.G * 0.39f, c.B * 0.36f, c.A) : c;

    private static bool TryGetSegmented(in Params parameters, out SegmentedStructureSnapshot snap)
    {
        if (parameters.SegmentedDamage is { } reader
            && reader.TryGetSegmentedState(parameters.Key, out snap)
            && (snap.StageBits != 0 || snap.PierCollapsedMask != 0))
        {
            return true;
        }

        snap = default;
        return false;
    }

    private static SectionStage BridgeStageAt(
        bool hasSeg,
        in SegmentedStructureSnapshot snap,
        float fraction,
        int sectionCount)
    {
        if (!hasSeg)
        {
            return SectionStage.Intact;
        }

        int sec = BridgeGeometry.SectionIndexForFraction(fraction, sectionCount);
        return snap.StageAt(sec);
    }

    private static void ResolveDamBayLayout(
        in Params parameters,
        int segmentCount,
        out int bayCount,
        out bool hasSeg,
        out SegmentedStructureSnapshot snap)
    {
        hasSeg = TryGetSegmented(in parameters, out snap);
        if (hasSeg)
        {
            bayCount = snap.SectionCount;
            return;
        }

        if (!string.IsNullOrEmpty(parameters.LandmarkId)
            && DamConfigCatalog.TryGet(parameters.LandmarkId, out DamConfig? cfg))
        {
            bayCount = cfg.BayCount;
            return;
        }

        bayCount = Math.Clamp(segmentCount / 3, 4, BridgeGeometry.MaxSections);
    }

    private static SectionStage DamSegmentStage(
        bool hasSeg,
        in SegmentedStructureSnapshot snap,
        int segmentIndex,
        int segmentCount,
        int bayCount)
    {
        if (!hasSeg || segmentCount <= 0)
        {
            return SectionStage.Intact;
        }

        int bay = BridgeGeometry.SectionIndexForFraction((segmentIndex + 0.5) / segmentCount, bayCount);
        return snap.StageAt(bay);
    }

    private static void EmitBrokenStub(
        Builder b,
        Vector2 anchor,
        Vector2 stubDir,
        Vector2 across,
        float halfWidth,
        float deckY,
        float depth,
        Color tint)
    {
        Vector2 tip = anchor + stubDir * 2.2f;
        float tipY = deckY - 1.4f;
        Vector2 aL = anchor + across * halfWidth, aR = anchor - across * halfWidth;
        Vector2 tL = tip + across * (halfWidth * 0.9f), tR = tip - across * (halfWidth * 0.9f);
        b.Quad(new Vector3(aL.X, deckY, -aL.Y), new Vector3(aR.X, deckY, -aR.Y),
            new Vector3(tR.X, tipY, -tR.Y), new Vector3(tL.X, tipY, -tL.Y),
            Vector2.Zero, new Vector2(1, 0), Vector2.One, new Vector2(0, 1), deckY + 0.5f, tint);
        b.Quad(new Vector3(aL.X, deckY, -aL.Y), new Vector3(tL.X, tipY, -tL.Y),
            new Vector3(tL.X, tipY - depth, -tL.Y), new Vector3(aL.X, deckY - depth, -aL.Y),
            Vector2.Zero, new Vector2(1, 0), Vector2.One, new Vector2(0, 1), deckY + 0.5f, tint);
        b.Quad(new Vector3(tR.X, tipY, -tR.Y), new Vector3(aR.X, deckY, -aR.Y),
            new Vector3(aR.X, deckY - depth, -aR.Y), new Vector3(tR.X, tipY - depth, -tR.Y),
            Vector2.Zero, new Vector2(1, 0), Vector2.One, new Vector2(0, 1), deckY + 0.5f, tint);
    }
}
