using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private Vec3 BridgeDamToResolverPos(Vec3 enuPos)
    {
        if (!_globe)
        {
            return enuPos;
        }

        GlobeGeodesy.Geodetic geo = GlobeRender.Datum.ToEllipsoidal(
            GlobeGeodesy.Unproject(
                _heightmap.Meta.Origin.Easting + enuPos.X,
                _heightmap.Meta.Origin.Northing + enuPos.Y,
                enuPos.Z));
        return GlobeGeodesy.ToEcef(geo);
    }

    private void FailBridgeDamTest(string msg)
    {
        _bridgeDamTestDone = true;
        _quitAfterInit = true;
        GD.PushError($"[bridge-dam-test] FAIL: {msg}");
        GetTree().Quit(1);
    }

    private void RunBridgeDamTest()
    {
        _bridgeDamTestDone = true;

        if (_obstacles is not StructureObstacleField field
            || _sessionDestructionState is null
            || _sessionDamageResolver is null)
        {
            FailBridgeDamTest("Obstacle field or destruction state missing.");
            return;
        }

        if (DamConfigCatalog.Active.Count < 7
            || !DamConfigCatalog.TryGet("barrage-de-vezins", out DamConfig vezinsCfg)
            || !DamConfigCatalog.TryGet("mohne-dam", out _))
        {
            FailBridgeDamTest($"DamConfigCatalog incomplete (count={DamConfigCatalog.Active.Count}).");
            return;
        }

        int checkedOverWaterSpans = 0;
        bool verifiedBridgeCollapse = false;
        int collapsedSpanCount = 0;
        int survivingSpanCount = 0;

        // 1. Live bridge seating + multi-section collapse test (Normandy: pegasus-bridge & Orne bridges).
        ulong pegasusKey = 0;
        (double East, double North) pegasusPos = default;
        foreach ((ulong key, (double East, double North) pos) in field.LandmarkPositions)
        {
            if (pos.East is > 6800 and < 7000 && pos.North is > 2650 and < 2850)
            {
                pegasusKey = key;
                pegasusPos = pos;
                break;
            }
        }

        if (pegasusKey != 0)
        {
            Span<ObstacleRadiusHit> hits = new ObstacleRadiusHit[512];
            double pegasusGround = _ground.HeightAt(pegasusPos.East, pegasusPos.North);
            int pegasusCount = field.QueryRadius(new Vec3(pegasusPos.East, pegasusPos.North, pegasusGround), 200.0, hits);

            var spanBoxes = new List<ObstacleBox>();
            for (int i = 0; i < pegasusCount; i++)
            {
                ObstacleBox box = hits[i].Box;
                if (box.BuildingId == pegasusKey && box.IsSegmentedStructure && !box.IsBridgePier && !box.IsUpperPart)
                {
                    spanBoxes.Add(box);
                }
            }

            if (spanBoxes.Count < 2)
            {
                FailBridgeDamTest($"Expected multi-section pegasus-bridge boxes, got {spanBoxes.Count}.");
                return;
            }

            // Also verify generic Caen/Orne cell bridges are cleanly seated above water.
            Span<ObstacleRadiusHit> caenHits = new ObstacleRadiusHit[4096];
            int caenCount = field.QueryRadius(new Vec3(700.0, -3650.0, _ground.HeightAt(700.0, -3650.0)), 2200.0, caenHits);
            var combined = new List<ObstacleBox>(spanBoxes.Count + caenCount);
            combined.AddRange(spanBoxes);
            for (int i = 0; i < caenCount; i++)
            {
                ObstacleBox b = caenHits[i].Box;
                if (b.IsSegmentedStructure && !b.IsDamStructure && !b.IsBridgePier && !b.IsUpperPart)
                {
                    combined.Add(b);
                }
            }

            if (_heightmap is IWaterSurfaceProvider waterProvider)
            {
                foreach (ObstacleBox deck in combined)
                {
                    if (waterProvider.TryGetWaterSurface(deck.CentreEast, deck.CentreNorth, out double waterZ))
                    {
                        checkedOverWaterSpans++;
                        if (deck.TopZ <= waterZ + 0.1)
                        {
                            FailBridgeDamTest(FormattableString.Invariant(
                                $"Submerged over-water bridge span id={deck.BuildingId:X16} at ({deck.CentreEast:F1},{deck.CentreNorth:F1}) topZ={deck.TopZ:F2} waterZ={waterZ:F2}."));
                            return;
                        }
                    }
                }
            }

            bool hasHydrography = _heightmap is CarvedTerrain ct && ct.Waterways is not null;
            if (hasHydrography && checkedOverWaterSpans == 0)
            {
                FailBridgeDamTest("No over-water bridge spans found in bridge seating audit.");
                return;
            }

            // Collapse section 0 on pegasus-bridge while keeping the opposite end standing.
            spanBoxes.Sort((a, b) => a.SectionIndex.CompareTo(b.SectionIndex));
            ObstacleBox targetSpan = spanBoxes[0];
            ObstacleBox farSpan = spanBoxes[^1];
            if (targetSpan.SectionIndex == farSpan.SectionIndex)
            {
                FailBridgeDamTest("Bridge spans collapsed to identical section indices.");
                return;
            }

            double targetMidZ = 0.5 * (targetSpan.BaseZ + targetSpan.TopZ);
            double farMidZ = 0.5 * (farSpan.BaseZ + farSpan.TopZ);
            Vec3 targetPt = new(targetSpan.CentreEast, targetSpan.CentreNorth, targetMidZ);
            Vec3 farPt = new(farSpan.CentreEast, farSpan.CentreNorth, farMidZ);

            if (!field.Intersects(targetPt) || !field.Intersects(farPt))
            {
                FailBridgeDamTest($"Pre-strike bridge collision check failed (targetHit={field.Intersects(targetPt)}, farHit={field.Intersects(farPt)}).");
                return;
            }

            uint detTick = 1u;
            for (int hit = 0; hit < 6; hit++)
            {
                _sessionDamageResolver.ResolveDetonation(
                    BridgeDamToResolverPos(targetPt), 14.0, 140.0, detTick++);
                if (_sessionDestructionState.TryGetSegmentedState(pegasusKey, out SegmentedStructureSnapshot snapNow)
                    && snapNow.StageAt(targetSpan.SectionIndex) == SectionStage.Collapsed)
                {
                    break;
                }
            }

            if (!_sessionDestructionState.TryGetSegmentedState(pegasusKey, out SegmentedStructureSnapshot finalBridgeSnap))
            {
                FailBridgeDamTest("Segmented bridge snapshot missing after detonation.");
                return;
            }

            for (int s = 0; s < finalBridgeSnap.SectionCount; s++)
            {
                if (finalBridgeSnap.StageAt(s) == SectionStage.Collapsed)
                {
                    collapsedSpanCount++;
                }
                else
                {
                    survivingSpanCount++;
                }
            }

            if (finalBridgeSnap.StageAt(targetSpan.SectionIndex) != SectionStage.Collapsed
                || survivingSpanCount == 0)
            {
                FailBridgeDamTest(
                    $"Expected localized bridge collapse on span {targetSpan.SectionIndex}, stageBits=0x{finalBridgeSnap.StageBits:X} collapsed={collapsedSpanCount} surviving={survivingSpanCount}.");
                return;
            }

            bool gapStillSolid = field.Intersects(targetPt);
            bool farStillSolid = field.Intersects(farPt);
            if (gapStillSolid || !farStillSolid)
            {
                FailBridgeDamTest($"Bridge collision gap check failed (gapStillSolid={gapStillSolid}, farStillSolid={farStillSolid}).");
                return;
            }

            verifiedBridgeCollapse = true;
        }

        // 2. Dam hydrology, restored reservoir, breach drawdown & flood wave test.
        bool verifiedLiveDam = false;
        double liveReservoirWaterZ = 0.0;
        double liveDrawdownM = 0.0;
        double livePostFloodZ = 0.0;
        int liveFloodCollapsed = 0;

        if (_damHydrologyRenderer is { ActiveDamCount: > 0 } hydrology)
        {
            List<StructureStreamer.DamLandmarkInfo> dams = _structures.CollectLoadedDams();
            StructureStreamer.DamLandmarkInfo targetDam = default;
            bool foundDam = false;
            foreach (StructureStreamer.DamLandmarkInfo d in dams)
            {
                if (string.Equals(d.Id, "barrage-de-vezins", StringComparison.OrdinalIgnoreCase))
                {
                    targetDam = d;
                    foundDam = true;
                    break;
                }
            }

            if (!foundDam && dams.Count > 0)
            {
                targetDam = dams[0];
                foundDam = true;
            }

            if (!foundDam)
            {
                FailBridgeDamTest("DamHydrologyRenderer reported active dams but CollectLoadedDams was empty.");
                return;
            }

            FloodChannel? channel = hydrology.LookupFloodChannel(targetDam.Key);
            if (channel is null || channel.Sections.Count < 4)
            {
                FailBridgeDamTest($"Missing FloodChannel for dam '{targetDam.Id}'.");
                return;
            }

            FloodCrossSection cs0 = channel.Sections[0];
            double upE = -cs0.DirEast;
            double upN = -cs0.DirNorth;
            bool foundReservoirWater = false;
            for (double dist = 80.0; dist <= 700.0; dist += 40.0)
            {
                double sx = cs0.CenterEast + upE * dist;
                double sy = cs0.CenterNorth + upN * dist;
                if (hydrology.TryGetWaterSurface(sx, sy, out double wz))
                {
                    liveReservoirWaterZ = wz;
                    foundReservoirWater = true;
                    break;
                }
            }

            if (!foundReservoirWater)
            {
                FailBridgeDamTest($"Restored reservoir surface missing upstream of '{targetDam.Id}'.");
                return;
            }

            Span<ObstacleRadiusHit> damHits = new ObstacleRadiusHit[256];
            int hitCount = field.QueryRadius(
                new Vec3(targetDam.Centre.X, targetDam.Centre.Y, liveReservoirWaterZ), 260.0, damHits);
            var damBoxes = new List<ObstacleBox>();
            for (int i = 0; i < hitCount; i++)
            {
                if (damHits[i].Box.BuildingId == targetDam.Key && damHits[i].Box.IsDamStructure && !damHits[i].Box.IsUpperPart)
                {
                    damBoxes.Add(damHits[i].Box);
                }
            }

            if (damBoxes.Count < 2)
            {
                FailBridgeDamTest($"Dam '{targetDam.Id}' yielded only {damBoxes.Count} wall boxes.");
                return;
            }

            damBoxes.Sort((a, b) => a.SectionIndex.CompareTo(b.SectionIndex));
            int midIdx = damBoxes.Count / 2;
            uint tick = 100u;
            for (int pass = 0; pass < 8; pass++)
            {
                for (int b = Math.Max(0, midIdx - 1); b <= Math.Min(damBoxes.Count - 1, midIdx + 1); b++)
                {
                    ObstacleBox box = damBoxes[b];
                    Vec3 detPos = new(box.CentreEast, box.CentreNorth, 0.5 * (box.BaseZ + box.TopZ));
                    _sessionDamageResolver.ResolveDetonation(BridgeDamToResolverPos(detPos), 34.0, 1200.0, tick++);
                }
                if (_sessionDestructionState.IsDamBreached(targetDam.Key, out double bf, out _, out _) && bf >= 0.2)
                {
                    break;
                }
            }

            if (!_sessionDestructionState.IsDamBreached(targetDam.Key, out _, out _, out _))
            {
                FailBridgeDamTest($"Dam '{targetDam.Id}' failed to breach after direct hits.");
                return;
            }

            Span<ActiveDamFlood> floodsBuf = stackalloc ActiveDamFlood[8];
            for (int step = 0; step < 240; step++)
            {
                tick++;
                _sessionDestructionState.StepSegmentedAndFloods(0.5, tick);
                _sessionDestructionState.CopyActiveDamFloods(floodsBuf, out int fCount);
                if (fCount > 0)
                {
                    liveFloodCollapsed += _sessionDamageResolver.StepDamFloodDestruction(
                        floodsBuf[..fCount], hydrology.LookupFloodChannel, 0.5, tick);
                }
            }
            hydrology.Update(0.5, Vector3.Up, Colors.White);

            if (!_sessionDestructionState.IsDamBreached(targetDam.Key, out _, out double ageSec, out double dd))
            {
                FailBridgeDamTest($"Dam '{targetDam.Id}' breach lost after stepping floods.");
                return;
            }

            liveDrawdownM = dd;
            bool downstreamWet = false;
            int probeIdx = Math.Min(3, channel.Sections.Count - 1);
            FloodCrossSection ds = channel.Sections[probeIdx];
            double floodZ = 0.0;
            if (hydrology.TryGetWaterSurface(ds.CenterEast, ds.CenterNorth, out floodZ)
                && floodZ > ds.ThalwegElevationM + 0.5)
            {
                downstreamWet = true;
                livePostFloodZ = floodZ;
            }

            if (liveDrawdownM <= 0.1 || ageSec < 100.0 || !downstreamWet)
            {
                FailBridgeDamTest(FormattableString.Invariant(
                    $"Dam flood propagation check failed: drawdown={liveDrawdownM:F2}m age={ageSec:F1}s dsWet={downstreamWet} floodZ={floodZ:F2} groundZ={ds.ThalwegElevationM:F2}."));
                return;
            }

            verifiedLiveDam = true;
        }
        else
        {
            // Synthetic Vezins valley check when run on a theatre without dams (normandy-1944).
            static double SynthVezinsHeight(double east, double north)
            {
                double cross = Math.Abs(east);
                double floorZ = north >= 0.0 ? 52.0 + north * 0.0008 : Math.Max(18.0, 32.0 + north * 0.002);
                return floorZ + (cross * cross) * 0.0012;
            }

            ReservoirGrid res = ReservoirGrid.BuildContour(vezinsCfg, SynthVezinsHeight, 0.0, 0.0, 0.0, 1.0);
            FloodChannel chan = FloodChannel.TraceValley(vezinsCfg, SynthVezinsHeight, 0.0, 0.0, 0.0, -1.0);
            var synthState = new WorldDestructionState(StructureObstacleBootstrap.LoadDestructionConfig());
            ulong damKey = StructureIdentity.LandmarkKeyBase | 0x40UL;
            ulong dsId = 0x5001UL;
            var dsBox = new ObstacleBox(0.0, -250.0, 0.0, 8.0, 8.0,
                SynthVezinsHeight(0.0, -250.0), SynthVezinsHeight(0.0, -250.0) + 8.0,
                dsId, SynthVezinsHeight(0.0, -250.0) + 6.0,
                DestructionConfig.ArchetypeIndexForName("shed"), ObstacleBoxFlags.Destructible);
            byte damSubtype = (byte)(BridgeObstacles.SubtypeDamOffset + (byte)DamStructureType.Arch);
            ObstacleBoxFlags bayFlags = ObstacleBoxFlags.Destructible
                | ObstacleBoxFlags.SegmentedStructure
                | ObstacleBoxFlags.DamStructure
                | ObstacleBoxFlags.DamArch;
            var bay1 = new ObstacleBox(-20.0, 0.0, 0.0, 15.0, 6.0, 32.0, vezinsCfg.CrestAltitudeM,
                damKey, vezinsCfg.CrestAltitudeM, DestructionConfig.UnknownArchetypeIndex,
                bayFlags, 1, (byte)vezinsCfg.BayCount, damSubtype);
            var bay2 = new ObstacleBox(20.0, 0.0, 0.0, 15.0, 6.0, 32.0, vezinsCfg.CrestAltitudeM,
                damKey, vezinsCfg.CrestAltitudeM, DestructionConfig.UnknownArchetypeIndex,
                bayFlags, 2, (byte)vezinsCfg.BayCount, damSubtype);

            var synthIndex = new ObstacleIndex(new[] { bay1, bay2, dsBox }, 64.0, 0, -1, 0.0, -2000.0)
            {
                DamageReader = synthState,
            };
            var synthResolver = new StructureDamageResolver(synthIndex, synthState);
            for (int hit = 0; hit < 6 && !synthState.IsDamBreached(damKey, out _, out _, out _); hit++)
            {
                synthResolver.ResolveDetonation(new Vec3(-20.0, 0.0, 45.0), 34.0, 1400.0, (uint)(1 + hit * 2));
                synthResolver.ResolveDetonation(new Vec3(20.0, 0.0, 45.0), 34.0, 1400.0, (uint)(2 + hit * 2));
            }
            Span<ActiveDamFlood> sFloods = stackalloc ActiveDamFlood[4];
            for (int step = 0; step < 120; step++)
            {
                uint t = (uint)(10 + step);
                synthState.StepSegmentedAndFloods(0.5, t);
                synthState.CopyActiveDamFloods(sFloods, out int sCount);
                if (sCount > 0)
                {
                    liveFloodCollapsed += synthResolver.StepDamFloodDestruction(
                        sFloods[..sCount], id => id == damKey ? chan : null, 0.5, t);
                }
            }

            if (!res.TryGetWaterLevel(0.0, 200.0, 0.0, out double upZ) || upZ < 57.0)
            {
                FailBridgeDamTest($"Synthetic Vezins reservoir fill failed (upZ={upZ:F2}).");
                return;
            }

            if (!synthState.IsDamBreached(damKey, out _, out _, out double synthDd) || synthDd <= 0.1
                || chan.Sections.Count < 4)
            {
                FailBridgeDamTest($"Synthetic Vezins breach failed (dd={synthDd:F2}).");
                return;
            }

            liveReservoirWaterZ = upZ;
            liveDrawdownM = synthDd;
        }

        GD.Print(FormattableString.Invariant(
            $"[bridge-dam-test] PASS bridgeCheck={verifiedBridgeCollapse} overWaterSpans={checkedOverWaterSpans} collapsed={collapsedSpanCount} surviving={survivingSpanCount} liveDam={verifiedLiveDam} resWaterZ={liveReservoirWaterZ:F2} drawdown={liveDrawdownM:F2} postFloodZ={livePostFloodZ:F2} floodCollapsed={liveFloodCollapsed}"));
        _quitAfterInit = true;
        GetTree().Quit(0);
    }

    private async Task RunBridgeDamVisualProofAsync()
    {
        try
        {
            SetPhysicsProcess(false);
            _headlessFastForward = false;
            _hudVisible = false;
            _aircraft.Visible = false;
            _hud.Visible = false;
            _keyLegend.Visible = false;
            _message.Visible = false;
            _crosshair.Visible = false;
            _cockpitPanel.Visible = false;
            _compassPanel.Visible = false;
            _enginePanel.Visible = false;
            _telemetryGraphPanel.Visible = false;
            _visualCaptionsPanel.Visible = false;

            string outDir = Path.GetFullPath(Path.Combine("..", "build", "bridge_dam_proof"));
            Directory.CreateDirectory(outDir);

            string scene = (_bridgeDamProofScene ?? "vezins").Trim().ToLowerInvariant();
            if (scene == "vezins")
            {
                await CaptureVezinsProofAsync(outDir);
            }
            else if (scene == "bridge")
            {
                await CaptureBridgeProofAsync(outDir);
            }
            else
            {
                GD.PushError($"[bridge-dam-visual-proof] Unknown --proof-scene='{scene}'.");
                _quitAfterInit = true;
                GetTree().Quit(1);
                return;
            }

            GD.Print($"[bridge-dam-visual-proof] DONE scene={scene} out={outDir}");
            _quitAfterInit = true;
            GetTree().Quit(0);
        }
        catch (Exception ex)
        {
            GD.PushError($"[bridge-dam-visual-proof] FAIL: {ex}");
            _quitAfterInit = true;
            GetTree().Quit(1);
        }
    }

    private async Task WaitProofFramesAsync(double focusE, double focusN, double focusZ, int minFrames)
    {
        _sim.State.Position = new Vec3(focusE, focusN, focusZ);
        _viewPosition = _sim.State.Position;
        UpdateRenderOrigin();
        for (int i = 0; i < minFrames || _structures.PendingCount > 0; i++)
        {
            _tick++;
            _terrain.SetFocus(SimBridge.ToGodot(_sim.State.Position));
            _structures.SetFocus(focusE, focusN);
            _structureDamageFx?.SetFocus(focusE, focusN);
            UpdateCamera(PhysicsDt);
            if (_damHydrologyRenderer is not null)
            {
                Vector3 sunDir = _sun is not null ? _sun.GlobalTransform.Basis.Z.Normalized() : new Vector3(0.4f, 0.7f, -0.5f);
                Color sunCol = _sun is not null ? _sun.LightColor : Colors.White;
                _damHydrologyRenderer.Update(0.05, sunDir, sunCol);
            }
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            if (i > 480)
            {
                break;
            }
        }
    }

    private async Task SaveProofScreenshotAsync(string path, Vec3 camEnu, Vec3 targetEnu, float fovDeg = 60.0f)
    {
        _camFovOverride = fovDeg;
        _camPosOverride = SimBridge.ToGodot(camEnu, _renderOrigin);
        _camTargetOverride = SimBridge.ToGodot(targetEnu, _renderOrigin);
        UpdateCamera(PhysicsDt);
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        UpdateCamera(PhysicsDt);
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image img = GetViewport().GetTexture().GetImage();
        Error err = img.SavePng(path);
        if (err != Error.Ok)
        {
            throw new IOException($"SavePng('{path}') failed: {err}");
        }
        GD.Print($"[bridge-dam-visual-proof] saved {path} ({img.GetWidth()}x{img.GetHeight()})");
    }

    private async Task CaptureVezinsProofAsync(string outDir)
    {
        if (_damHydrologyRenderer is null || _obstacles is not StructureObstacleField field
            || _sessionDamageResolver is null || _sessionDestructionState is null)
        {
            throw new InvalidOperationException("World systems not initialized for vezins visual proof.");
        }

        List<StructureStreamer.DamLandmarkInfo> dams = _structures.CollectLoadedDams();
        StructureStreamer.DamLandmarkInfo vezins = default;
        bool found = false;
        foreach (StructureStreamer.DamLandmarkInfo d in dams)
        {
            if (string.Equals(d.Id, "barrage-de-vezins", StringComparison.OrdinalIgnoreCase))
            {
                vezins = d;
                found = true;
                break;
            }
        }
        if (!found)
        {
            throw new InvalidOperationException("barrage-de-vezins not found in loaded dams.");
        }

        FloodChannel? channel = _damHydrologyRenderer.LookupFloodChannel(vezins.Key)
            ?? throw new InvalidOperationException("barrage-de-vezins FloodChannel missing.");
        double wallE = vezins.Centre.X;
        double wallN = vezins.Centre.Y;
        FloodCrossSection cs0 = channel.Sections[0];
        double upE = -cs0.DirEast;
        double upN = -cs0.DirNorth;
        double sideE = -upN;
        double sideN = upE;
        double baseZ = cs0.ThalwegElevationM;
        double crestZ = baseZ + vezins.Height;
        if (DamConfigCatalog.TryGet("barrage-de-vezins", out DamConfig cfg) && cfg.CrestAltitudeM > 1.0)
        {
            crestZ = cfg.CrestAltitudeM;
        }

        await WaitProofFramesAsync(wallE, wallN, crestZ + 120.0, 24);

        // Shot 1: Upstream view showing restored reservoir flush against the intact curved dam wall.
        Vec3 camIntact = new(wallE + upE * 250.0 + sideE * 135.0, wallN + upN * 250.0 + sideN * 135.0, crestZ + 38.0);
        Vec3 tgtIntact = new(wallE, wallN, crestZ - 6.0);
        await SaveProofScreenshotAsync(Path.Combine(outDir, "vezins_reservoir_intact.png"), camIntact, tgtIntact, 56.0f);

        // Breach center bays and step flood 28 s (~4.8 m drawdown) so upper reservoir stays brimming while waterfall & flood surge pour down valley.
        Span<ObstacleRadiusHit> hits = new ObstacleRadiusHit[256];
        int n = field.QueryRadius(new Vec3(wallE, wallN, crestZ - 10.0), 220.0, hits);
        var boxes = new List<ObstacleBox>();
        for (int i = 0; i < n; i++)
        {
            if (hits[i].Box.BuildingId == vezins.Key && hits[i].Box.IsDamStructure && !hits[i].Box.IsUpperPart)
            {
                boxes.Add(hits[i].Box);
            }
        }
        boxes.Sort((a, b) => a.SectionIndex.CompareTo(b.SectionIndex));
        int mid = boxes.Count / 2;
        uint detTick = 10u;
        for (int pass = 0; pass < 8; pass++)
        {
            for (int b = Math.Max(0, mid - 1); b <= Math.Min(boxes.Count - 1, mid + 1); b++)
            {
                ObstacleBox box = boxes[b];
                _sessionDamageResolver.ResolveDetonation(
                    BridgeDamToResolverPos(new Vec3(box.CentreEast, box.CentreNorth, 0.5 * (box.BaseZ + box.TopZ))),
                    32.0, 1200.0, detTick++);
            }
        }

        for (int step = 0; step < 56; step++)
        {
            _sessionDestructionState.StepSegmentedAndFloods(0.5, detTick++);
        }

        await WaitProofFramesAsync(wallE, wallN, crestZ + 120.0, 30);

        // Shot 2: Downstream elevated oblique view looking back at breached notch, waterfall & flood wave.
        Vec3 camBreach = new(wallE - upE * 240.0 - sideE * 135.0, wallN - upN * 240.0 - sideN * 135.0, crestZ + 40.0);
        Vec3 tgtBreach = new(wallE - upE * 40.0, wallN - upN * 40.0, baseZ + 12.0);
        await SaveProofScreenshotAsync(Path.Combine(outDir, "dam_breach_flood.png"), camBreach, tgtBreach, 58.0f);
    }

    private async Task CaptureBridgeProofAsync(string outDir)
    {
        if (_obstacles is not StructureObstacleField field
            || _sessionDamageResolver is null || _sessionDestructionState is null)
        {
            throw new InvalidOperationException("Obstacle field not initialized for bridge visual proof.");
        }

        ulong bridgeKey = 0;
        (double East, double North) bridgePos = default;
        foreach ((ulong key, (double East, double North) pos) in field.LandmarkPositions)
        {
            if (pos.East is > 6800 and < 7000 && pos.North is > 2650 and < 2850)
            {
                bridgeKey = key;
                bridgePos = pos;
                break;
            }
        }
        if (bridgeKey == 0)
        {
            throw new InvalidOperationException("pegasus-bridge not found in loaded theatre.");
        }

        Span<ObstacleRadiusHit> hits = new ObstacleRadiusHit[256];
        double groundZ = _ground.HeightAt(bridgePos.East, bridgePos.North);
        int count = field.QueryRadius(new Vec3(bridgePos.East, bridgePos.North, groundZ), 200.0, hits);
        var spanBoxes = new List<ObstacleBox>();
        for (int i = 0; i < count; i++)
        {
            ObstacleBox b = hits[i].Box;
            if (b.BuildingId == bridgeKey && b.IsSegmentedStructure && !b.IsBridgePier && !b.IsUpperPart)
            {
                spanBoxes.Add(b);
            }
        }
        spanBoxes.Sort((a, b) => a.SectionIndex.CompareTo(b.SectionIndex));
        if (spanBoxes.Count < 2)
        {
            throw new InvalidOperationException($"pegasus-bridge returned {spanBoxes.Count} spans.");
        }

        double sumE = 0.0, sumN = 0.0, sumTopZ = 0.0;
        foreach (ObstacleBox b in spanBoxes)
        {
            sumE += b.CentreEast;
            sumN += b.CentreNorth;
            sumTopZ += b.TopZ;
        }
        double midE = sumE / spanBoxes.Count;
        double midN = sumN / spanBoxes.Count;
        double deckZ = sumTopZ / spanBoxes.Count;

        double axisE = spanBoxes[^1].CentreEast - spanBoxes[0].CentreEast;
        double axisN = spanBoxes[^1].CentreNorth - spanBoxes[0].CentreNorth;
        double axisLen = Math.Max(1.0, Math.Sqrt(axisE * axisE + axisN * axisN));
        axisE /= axisLen;
        axisN /= axisLen;
        double perpE = -axisN;
        double perpN = axisE;

        await WaitProofFramesAsync(midE, midN, deckZ + 120.0, 24);

        // Shot 1: Low-oblique angle showing intact bridge girders/deck clear above Caen Canal water.
        Vec3 camIntact = new(midE + perpE * 36.0 + axisE * 22.0, midN + perpN * 36.0 + axisN * 22.0, deckZ + 10.0);
        Vec3 tgtIntact = new(midE, midN, deckZ - 2.5);
        await SaveProofScreenshotAsync(Path.Combine(outDir, "bridge_seating_intact.png"), camIntact, tgtIntact, 48.0f);

        // Hit middle span so it collapses while an outer span stays standing/damaged.
        ObstacleBox targetSpan = spanBoxes[spanBoxes.Count / 2];
        double hitZ = 0.5 * (targetSpan.BaseZ + targetSpan.TopZ);
        uint tick = 10u;
        for (int hit = 0; hit < 6; hit++)
        {
            _sessionDamageResolver.ResolveDetonation(
                BridgeDamToResolverPos(new Vec3(targetSpan.CentreEast, targetSpan.CentreNorth, hitZ)),
                14.0, 160.0, tick++);
            if (_sessionDestructionState.TryGetSegmentedState(bridgeKey, out SegmentedStructureSnapshot snap)
                && snap.StageAt(targetSpan.SectionIndex) == SectionStage.Collapsed)
            {
                break;
            }
        }

        await WaitProofFramesAsync(midE, midN, deckZ + 120.0, 30);

        // Shot 2: Elevated oblique angle showing collapsed span gap, cantilevered stubs, and standing neighbor spans.
        Vec3 camDamaged = new(midE + perpE * 42.0 - axisE * 24.0, midN + perpN * 42.0 - axisN * 24.0, deckZ + 15.0);
        Vec3 tgtDamaged = new(targetSpan.CentreEast, targetSpan.CentreNorth, deckZ - 2.5);
        await SaveProofScreenshotAsync(Path.Combine(outDir, "bridge_span_collapsed.png"), camDamaged, tgtDamaged, 50.0f);
    }
}
