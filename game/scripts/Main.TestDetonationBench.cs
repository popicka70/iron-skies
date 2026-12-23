using System;
using System.Globalization;
using System.Reflection;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private bool _detonationBench;
    private int _benchPhase;
    private int _benchFrames;
    private long _benchPrevWarmupDraws = -1;
    private int _benchStableDrawFrames;

    // Phase 1: Idle baseline
    private double _benchIdleGpuSum;
    private double _benchIdleCpuSum;
    private double _benchIdleVfxCpuSum;
    private long _benchIdleDrawSum;
    private int _benchIdleGc0, _benchIdleGc1, _benchIdleGc2;

    // Phase 2: Single close-up bomb
    private double _benchSingleGpuSum;
    private double _benchSingleGpuMax;
    private double _benchSingleCpuSum;
    private double _benchSingleVfxCpuSum;
    private long _benchSingleDrawSum;
    private int _benchSingleMaxPlumes;
    private int _benchSingleMaxChunks;
    private int _benchSingleMaxRefract;
    private int _benchSingleGc0, _benchSingleGc1, _benchSingleGc2;

    // Phase 3: 24-bomb B-17 carpet stick + concurrent collapses
    private double _benchStickGpuSum;
    private double _benchStickGpuMax;
    private double _benchStickCpuSum;
    private double _benchStickVfxCpuSum;
    private double _benchStickVfxCpuMax;
    private double _benchStickSteadyVfxSum;
    private double _benchStickSteadyDetSum;
    private double _benchStickSteadyAnimSum;
    private double _benchStickSteadyEntSum;
    private double _benchStickSteadySyncSum;
    private int _benchStickSteadyFrames;
    private long _benchStickDrawSum;
    private long _benchStickDrawMax;
    private int _benchMaxPlumes;
    private int _benchMaxDebris;
    private int _benchMaxChunks;
    private int _benchMaxShockDecals;
    private int _benchMaxShockDomes;
    private int _benchMaxRefract;
    private int _benchMaxCraters;
    private int _benchMaxLights;
    private int _benchMaxCollapses;
    private int _benchMaxEntityFx;
    private int _benchGc0Start;
    private int _benchGc1Start;
    private int _benchGc2Start;

    private void UpdateDetonationBench()
    {
        if (_showcaseComplete || _detonationFx is null)
        {
            return;
        }

        _hudVisible = false;
        _message.Visible = false;

        Rid vpRid = GetViewport().GetViewportRid();
        long drawCalls = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalDrawCallsInFrame);

        if (_benchPhase == 0)
        {
            if (LoadingScreen.Instance is { IsBusy: true })
            {
                _showcaseReadyMs = 0;
                return;
            }
            if (_showcaseReadyMs == 0)
            {
                _showcaseReadyMs = Time.GetTicksMsec();
                RenderingServer.ViewportSetMeasureRenderTime(vpRid, true);
                _showcaseGroundE = _sim.State.Position.X;
                _showcaseGroundN = _sim.State.Position.Y + 240.0;
                _showcaseGroundAlt = _ground.HeightAt(_showcaseGroundE, _showcaseGroundN);
                _detonationShowcaseFocusOverride = new Vec3(_showcaseGroundE, _showcaseGroundN, _showcaseGroundAlt + 72.0);
                _lastFocusUpdateTick = -1;
                UpdateWorldStreamerFocus();
                return;
            }

            _showcaseOrigin = SimBridge.ToGodot(
                new Vec3(_showcaseGroundE, _showcaseGroundN, _showcaseGroundAlt), _renderOrigin);
            _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 72.0f, 260.0f);
            _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 16.0f, 0.0f);
            _camPosOverride = _showcaseCamPos;
            _camTargetOverride = _showcaseCamTarget;
            _camFovOverride = 58.0f;

            _benchFrames++;
            if (_benchPrevWarmupDraws >= 0 && Math.Abs(drawCalls - _benchPrevWarmupDraws) <= 2)
            {
                _benchStableDrawFrames++;
            }
            else
            {
                _benchStableDrawFrames = 0;
            }
            _benchPrevWarmupDraws = drawCalls;

            // Wait for background terrain/structure/forest streaming to stabilize before Phase 1 baseline.
            bool settled = Time.GetTicksMsec() - _showcaseReadyMs >= 1000
                && _benchFrames >= 120
                && (_benchStableDrawFrames >= 25 || _benchFrames >= 300);
            if (settled)
            {
                _benchPhase = 1;
                _benchFrames = 0;
                ResetExplosionsAndDestruction();
                _benchGc0Start = GC.CollectionCount(0);
                _benchGc1Start = GC.CollectionCount(1);
                _benchGc2Start = GC.CollectionCount(2);
            }
            return;
        }

        _camPosOverride = _showcaseCamPos;
        _camTargetOverride = _showcaseCamTarget;
        _camFovOverride = 58.0f;

        double gpuMs = RenderingServer.ViewportGetMeasuredRenderTimeGpu(vpRid);
        double cpuMs = RenderingServer.ViewportGetMeasuredRenderTimeCpu(vpRid);
        double vfxCpuMs = _lastExplosionsVfxCpuMs;

        // Phase 1: Idle baseline (60 frames)
        if (_benchPhase == 1)
        {
            _benchIdleGpuSum += gpuMs;
            _benchIdleCpuSum += cpuMs;
            _benchIdleVfxCpuSum += vfxCpuMs;
            _benchIdleDrawSum += drawCalls;
            _benchFrames++;
            if (_benchFrames >= 60)
            {
                _benchIdleGc0 = GC.CollectionCount(0) - _benchGc0Start;
                _benchIdleGc1 = GC.CollectionCount(1) - _benchGc1Start;
                _benchIdleGc2 = GC.CollectionCount(2) - _benchGc2Start;

                _benchPhase = 2;
                _benchFrames = 0;
                ResetExplosionsAndDestruction();
                _benchGc0Start = GC.CollectionCount(0);
                _benchGc1Start = GC.CollectionCount(1);
                _benchGc2Start = GC.CollectionCount(2);
                EnqueueShowcase("an-m64-500", _showcaseGroundE, _showcaseGroundN, 0.0, ImpactMediumKind.SoilGrass);
            }
            return;
        }

        // Phase 2: Single close-up bomb (60 frames)
        if (_benchPhase == 2)
        {
            _benchSingleGpuSum += gpuMs;
            if (gpuMs > _benchSingleGpuMax) _benchSingleGpuMax = gpuMs;
            _benchSingleCpuSum += cpuMs;
            _benchSingleVfxCpuSum += vfxCpuMs;
            _benchSingleDrawSum += drawCalls;
            if (_detonationFx.VisiblePlumeCount > _benchSingleMaxPlumes) _benchSingleMaxPlumes = _detonationFx.VisiblePlumeCount;
            if (_detonationFx.VisibleChunkCount > _benchSingleMaxChunks) _benchSingleMaxChunks = _detonationFx.VisibleChunkCount;
            if (_detonationFx.VisibleRefractionWaves > _benchSingleMaxRefract) _benchSingleMaxRefract = _detonationFx.VisibleRefractionWaves;
            _benchFrames++;
            if (_benchFrames >= 60)
            {
                _benchSingleGc0 = GC.CollectionCount(0) - _benchGc0Start;
                _benchSingleGc1 = GC.CollectionCount(1) - _benchGc1Start;
                _benchSingleGc2 = GC.CollectionCount(2) - _benchGc2Start;

                _benchPhase = 3;
                _benchFrames = 0;
                ResetExplosionsAndDestruction();
                _benchGc0Start = GC.CollectionCount(0);
                _benchGc1Start = GC.CollectionCount(1);
                _benchGc2Start = GC.CollectionCount(2);
                SpawnBenchCarpetStick24();
            }
            return;
        }

        // Phase 3: 24-bomb B-17 carpet-bombing stick + concurrent collapses (90 frames)
        _benchStickGpuSum += gpuMs;
        if (gpuMs > _benchStickGpuMax) _benchStickGpuMax = gpuMs;
        _benchStickCpuSum += cpuMs;
        _benchStickVfxCpuSum += vfxCpuMs;
        if (vfxCpuMs > _benchStickVfxCpuMax) _benchStickVfxCpuMax = vfxCpuMs;
        if (_benchFrames >= 3)
        {
            _benchStickSteadyVfxSum += vfxCpuMs;
            _benchStickSteadyDetSum += _lastVfxDetCpuMs;
            _benchStickSteadyAnimSum += _lastVfxAnimCpuMs;
            _benchStickSteadyEntSum += _lastVfxEntCpuMs;
            _benchStickSteadySyncSum += _lastVfxSyncCpuMs;
            _benchStickSteadyFrames++;
        }
        _benchStickDrawSum += drawCalls;
        if (drawCalls > _benchStickDrawMax) _benchStickDrawMax = drawCalls;

        if (_detonationFx.VisiblePlumeCount > _benchMaxPlumes) _benchMaxPlumes = _detonationFx.VisiblePlumeCount;
        if (_detonationFx.VisibleDebrisCount > _benchMaxDebris) _benchMaxDebris = _detonationFx.VisibleDebrisCount;
        if (_detonationFx.VisibleChunkCount > _benchMaxChunks) _benchMaxChunks = _detonationFx.VisibleChunkCount;
        if (_detonationFx.VisibleShockwaveDecals > _benchMaxShockDecals) _benchMaxShockDecals = _detonationFx.VisibleShockwaveDecals;
        if (_detonationFx.VisibleShockwaveDomes > _benchMaxShockDomes) _benchMaxShockDomes = _detonationFx.VisibleShockwaveDomes;
        if (_detonationFx.VisibleRefractionWaves > _benchMaxRefract) _benchMaxRefract = _detonationFx.VisibleRefractionWaves;
        if (_detonationFx.ActiveCraterCount > _benchMaxCraters) _benchMaxCraters = _detonationFx.ActiveCraterCount;
        if (_detonationFx.ActiveLightCount > _benchMaxLights) _benchMaxLights = _detonationFx.ActiveLightCount;
        int activeCollapses = _targetDestructionAnimator?.ActiveCollapseCount ?? 0;
        if (activeCollapses > _benchMaxCollapses) _benchMaxCollapses = activeCollapses;
        int activeEntityFx = _entityDestructionFx?.TotalActiveCount ?? 0;
        if (activeEntityFx > _benchMaxEntityFx) _benchMaxEntityFx = activeEntityFx;

        _benchFrames++;
        if (_benchFrames >= 90)
        {
            double idleGpu = _benchIdleGpuSum / 60.0;
            double idleCpu = _benchIdleCpuSum / 60.0;
            double idleVfxCpu = _benchIdleVfxCpuSum / 60.0;
            double idleDraws = _benchIdleDrawSum / 60.0;

            double singleGpu = _benchSingleGpuSum / 60.0;
            double singleDeltaGpu = singleGpu - idleGpu;
            double singleCpu = _benchSingleCpuSum / 60.0;
            double singleVfxCpu = _benchSingleVfxCpuSum / 60.0;
            double singleDraws = _benchSingleDrawSum / 60.0;
            double singleDeltaDraws = singleDraws - idleDraws;

            double stickGpu = _benchStickGpuSum / 90.0;
            double stickDeltaGpu = stickGpu - idleGpu;
            double stickCpu = _benchStickCpuSum / 90.0;
            double stickVfxCpu = _benchStickVfxCpuSum / 90.0;
            double steadyDiv = Math.Max(1, _benchStickSteadyFrames);
            double steadyVfxCpu = _benchStickSteadyVfxSum / steadyDiv;
            double steadyDetMs = _benchStickSteadyDetSum / steadyDiv;
            double steadyAnimMs = _benchStickSteadyAnimSum / steadyDiv;
            double steadyEntMs = _benchStickSteadyEntSum / steadyDiv;
            double steadySyncMs = _benchStickSteadySyncSum / steadyDiv;
            double stickDraws = _benchStickDrawSum / 90.0;
            double stickDeltaDraws = stickDraws - idleDraws;

            int gc0 = GC.CollectionCount(0) - _benchGc0Start;
            int gc1 = GC.CollectionCount(1) - _benchGc1Start;
            int gc2 = GC.CollectionCount(2) - _benchGc2Start;

            Vector2I winSize = GetWindow()?.Size ?? DisplayServer.WindowGetSize();
            Vector2 vpSize = GetViewport().GetVisibleRect().Size;
            string refractMode = _shockwaveSpatialFallback ? "spatial_fallback" : "compute_post_transparent";
            bool refractReady = _shockwaveRefraction?.IsGpuReady ?? false;
            long refractDispatches = ReadRefractionDispatchedFrameCount();

            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"[detonation-bench] mode={refractMode} quality={GameSettings.GraphicsQuality} " +
                $"window={winSize.X}x{winSize.Y} viewport={vpSize.X:F0}x{vpSize.Y:F0} " +
                $"refract_ready={refractReady} refract_dispatches={refractDispatches} " +
                $"atlases=fire:{_detonationFx.HasBakedFireballAtlas},6way:{_detonationFx.HasBakedPlume6WayAtlas},water:{_detonationFx.HasBakedWaterAtlas},crater:{_detonationFx.HasBakedCraterAtlas}"));
            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"[detonation-bench] idle_gpu_ms={idleGpu:F3} idle_cpu_ms={idleCpu:F3} idle_vfx_cpu_ms={idleVfxCpu:F3} idle_draws={idleDraws:F1} idle_gc={_benchIdleGc0}/{_benchIdleGc1}/{_benchIdleGc2}"));
            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"[detonation-bench] single_gpu_ms={singleGpu:F3} single_max_gpu_ms={_benchSingleGpuMax:F3} single_delta_gpu_ms={singleDeltaGpu:F3} " +
                $"single_cpu_ms={singleCpu:F3} single_vfx_cpu_ms={singleVfxCpu:F3} single_draws={singleDraws:F1} single_delta_draws={singleDeltaDraws:F1} " +
                $"single_plumes={_benchSingleMaxPlumes} single_chunks={_benchSingleMaxChunks} single_refract={_benchSingleMaxRefract} single_gc={_benchSingleGc0}/{_benchSingleGc1}/{_benchSingleGc2}"));
            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"[detonation-bench] baseline_gpu_ms={idleGpu:F3} stick24_gpu_ms={stickGpu:F3} stick24_max_gpu_ms={_benchStickGpuMax:F3} delta_gpu_ms={stickDeltaGpu:F3} " +
                $"stick24_cpu_ms={stickCpu:F3} stick24_vfx_cpu_ms={stickVfxCpu:F3} steady_vfx_cpu_ms={steadyVfxCpu:F3} stick24_max_vfx_cpu_ms={_benchStickVfxCpuMax:F3} " +
                $"det_ms={steadyDetMs:F3} anim_ms={steadyAnimMs:F3} ent_ms={steadyEntMs:F3} sync_ms={steadySyncMs:F3} " +
                $"stick24_draws={stickDraws:F1} stick24_max_draws={_benchStickDrawMax} stick24_delta_draws={stickDeltaDraws:F1} " +
                $"max_plumes={_benchMaxPlumes} max_debris={_benchMaxDebris} max_chunks={_benchMaxChunks} " +
                $"max_shock_decals={_benchMaxShockDecals} max_shock_domes={_benchMaxShockDomes} max_refract={_benchMaxRefract} " +
                $"max_craters={_benchMaxCraters} max_lights={_benchMaxLights} max_collapses={_benchMaxCollapses} max_entity_fx={_benchMaxEntityFx} " +
                $"gc0={gc0} gc1={gc1} gc2={gc2}"));

            _showcaseComplete = true;
            _detonationShowcaseFocusOverride = null;
            _quitAfterInit = true;
            GetTree().Quit(0);
        }
    }

    private long ReadRefractionDispatchedFrameCount()
    {
        if (_shockwaveRefraction is null)
        {
            return 0L;
        }
        PropertyInfo? prop = typeof(ShockwaveRefractionCompositorEffect).GetProperty("DispatchedFrameCount");
        if (prop?.GetValue(_shockwaveRefraction) is IConvertible c)
        {
            return c.ToInt64(CultureInfo.InvariantCulture);
        }
        return -1L;
    }

    private void SpawnBenchCarpetStick24()
    {
        const int stickCount = 24;
        for (int i = 0; i < stickCount; i++)
        {
            double xOff = -210.0 + i * (420.0 / (stickCount - 1));
            double yOff = ((i % 3) - 1) * 16.0;
            double east = _showcaseGroundE + xOff;
            double north = _showcaseGroundN + yOff;
            EnqueueShowcase("an-m64-500", east, north, 0.0, ImpactMediumKind.SoilGrass);

            if (_targetDestructionAnimator is not null && i < 16)
            {
                double gAlt = _ground.HeightAt(east, north + 12.0);
                _targetDestructionAnimator.TriggerBuildingCollapse(new BuildingCollapseSpec
                {
                    HandoverId = 5000UL + (ulong)i,
                    TargetKind = (i % 2 == 0) ? CollapseTargetKind.BuildingResidential : CollapseTargetKind.BuildingIndustrial,
                    EastM = east, NorthM = north + 12.0, BaseYM = gAlt,
                    LengthM = 14.0f, WidthM = 10.0f, HeightM = 12.0f, YawRad = i * 0.25f,
                    WallColorLinear = new Color(0.34f, 0.30f, 0.25f), RoofColorLinear = new Color(0.24f, 0.14f, 0.12f),
                    Scorch01 = 0.55f, BlastEastM = east, BlastNorthM = north, EquivalentTntKg = 120.0,
                    Seed = 6000UL + (ulong)i, RenderBodyProxy = true,
                });
            }
        }

        if (_targetDestructionAnimator is not null)
        {
            double bg = _ground.HeightAt(_showcaseGroundE, _showcaseGroundN - 24.0);
            _targetDestructionAnimator.TriggerBridgeSpanCollapse(new BridgeSpanCollapseSpec
            {
                StartEastM = _showcaseGroundE - 30.0, StartNorthM = _showcaseGroundN - 24.0,
                EndEastM = _showcaseGroundE + 30.0, EndNorthM = _showcaseGroundN - 24.0,
                DeckYM = bg + 16.0, SurfaceYM = bg, SurfaceResolved = true, OverWater = true,
                WidthM = 10.0f, ThicknessM = 2.2f, IsMasonry = false,
                BlastEastM = _showcaseGroundE, BlastNorthM = _showcaseGroundN - 24.0,
                EquivalentTntKg = 250.0, Seed = 7001UL,
            });
        }

        if (_entityDestructionFx is not null)
        {
            double eg = _ground.HeightAt(_showcaseGroundE + 35.0, _showcaseGroundN - 15.0);
            _entityDestructionFx.SpawnTankTurretPop(
                _showcaseGroundE + 35.0, _showcaseGroundN - 15.0, eg + 2.0, eg, 0.3, 3.0, -2.0, 14.0, 4.0, 3.5, true, 7002UL);
            _entityDestructionFx.SpawnStrategicFacilityCollapse(
                "storage_tank", StrategicComponentStage.CatastrophicDestroyed,
                _showcaseGroundE - 40.0, _showcaseGroundN - 15.0, eg, 10.0, 12.0, 0.0,
                _showcaseGroundE - 40.0, _showcaseGroundN - 15.0, 900.0, 7003UL);
        }
    }
}
