using System;
using System.IO;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private string? _detonationShowcaseDir;
    private bool _detonationBench;
    private int _showcaseStep;
    private int _showcaseSettleFrames;
    private ulong _showcaseReadyMs;
    private bool _showcaseSpawned;
    private bool _showcaseComplete;
    private bool _showcaseIsNight;
    private int _benchPhase;
    private int _benchFrames;
    private double _benchBaselineGpuSum;
    private double _benchStickGpuSum;
    private double _benchStickGpuMax;
    private int _benchMaxPlumes;
    private int _benchMaxDebris;
    private int _benchMaxShock;
    private int _benchMaxCraters;
    private int _benchMaxLights;
    private int _benchGc0Start;
    private int _benchGc1Start;
    private int _benchGc2Start;
    private Vector3 _showcaseOrigin;
    private double _showcaseGroundE;
    private double _showcaseGroundN;
    private double _showcaseGroundAlt;
    private Vector3 _showcaseCamPos;
    private Vector3 _showcaseCamTarget;
    private float _showcaseCamFov = 54.0f;

    private static readonly (string FileName, int Group, double AgeSec, double Rh, bool Desert, bool TopDown)[] ShowcaseShots =
    {
        ("01_scales_t030.png", 0, 0.30, 0.88, false, false),
        ("02_scales_t120.png", 0, 1.20, 0.88, false, false),
        ("03_scales_t900.png", 0, 9.00, 0.88, false, false),
        ("04_specials_t035.png", 1, 0.35, 0.72, false, false),
        ("05_specials_t550.png", 1, 5.50, 0.72, false, false),
        ("06_mediums_t045.png", 2, 0.45, 0.65, false, false),
        ("07_mediums_t400.png", 2, 4.00, 0.65, false, false),
        ("08_craters_t2600.png", 2, 26.00, 0.65, false, true),
        ("09_wilson_cookie_t008.png", 3, 0.08, 0.94, false, false),
        ("10_dry_desert_cookie_t008.png", 3, 0.08, 0.20, true, false),
    };

    private static readonly (string FileName, int Group, double AgeSec, double Rh, bool Desert, bool TopDown)[] NightShowcaseShots =
    {
        ("11_night_flash_t006.png", 3, 0.06, 0.85, false, false),
        ("12_night_cookie_t045.png", 3, 0.45, 0.85, false, false),
    };

    private void UpdateDetonationShowcase()
    {
        if (_detonationBench)
        {
            UpdateDetonationBench();
            return;
        }
        if (_detonationShowcaseDir is null || _showcaseComplete || _detonationFx is null)
        {
            return;
        }

        // Keep HUD and takeoff banner completely hidden during visual showcase captures.
        _hudVisible = false;
        _message.Visible = false;

        if (_showcaseStep == 0 && !_showcaseSpawned)
        {
            if (LoadingScreen.Instance is { IsBusy: true })
            {
                _showcaseReadyMs = 0;
                return;
            }
            if (_showcaseReadyMs == 0)
            {
                _showcaseReadyMs = Time.GetTicksMsec();
                return;
            }
            // Wait past LoadingScreen's 0.35 s fade-out tween so no splash overlay leaks into captures.
            if (Time.GetTicksMsec() - _showcaseReadyMs < 650 || _showcaseSettleFrames < 6)
            {
                _showcaseSettleFrames++;
                _showcaseIsNight = SkyAtmosphereModel.Current.SunElevationDegrees < -2.0f;
                // Offset east/north of the airfield runway & hangars into clean open terrain.
                _showcaseGroundE = _sim.State.Position.X + 340.0;
                _showcaseGroundN = _sim.State.Position.Y + 620.0;
                _showcaseGroundAlt = _ground.HeightAt(_showcaseGroundE, _showcaseGroundN);
                _showcaseOrigin = SimBridge.ToGodot(
                    new Vec3(_showcaseGroundE, _showcaseGroundN, _showcaseGroundAlt), _renderOrigin);
                _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 65.0f, 290.0f);
                _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 24.0f, 0.0f);
                _camPosOverride = _showcaseCamPos;
                _camTargetOverride = _showcaseCamTarget;
                _camFovOverride = _showcaseCamFov;
                return;
            }
        }

        var shots = _showcaseIsNight ? NightShowcaseShots : ShowcaseShots;
        if (_showcaseStep >= shots.Length)
        {
            _showcaseComplete = true;
            GD.Print($"[detonation-showcase] COMPLETE shots={shots.Length} dir={_detonationShowcaseDir}");
            _quitAfterInit = true;
            GetTree().Quit(0);
            return;
        }

        var shot = shots[_showcaseStep];
        if (!_showcaseSpawned)
        {
            _showcaseSpawned = true;
            _showcaseSettleFrames = 0;
            SetupShowcaseShot(shot.Group, shot.AgeSec, shot.Rh, shot.Desert, shot.TopDown);
            return;
        }

        _camPosOverride = _showcaseCamPos;
        _camTargetOverride = _showcaseCamTarget;
        _camFovOverride = _showcaseCamFov;

        _showcaseSettleFrames++;
        if (_showcaseSettleFrames < 3)
        {
            return;
        }

        Directory.CreateDirectory(_detonationShowcaseDir);
        string outPath = Path.Combine(_detonationShowcaseDir, shot.FileName);
        if (GetViewport().GetTexture()?.GetImage() is { } img)
        {
            if (img.GetWidth() > 1200)
            {
                int newH = (int)Math.Round(img.GetHeight() * (1200.0 / img.GetWidth()));
                img.Resize(1200, newH, Image.Interpolation.Bilinear);
            }
            img.SavePng(outPath);
            GD.Print($"[detonation-showcase] saved {shot.FileName} plumes={_detonationFx.VisiblePlumeCount} debris={_detonationFx.VisibleDebrisCount} shock={_detonationFx.VisibleShockwaveQuads} water={_detonationFx.VisibleWaterQuads} craters={_detonationFx.ActiveCraterCount} lights={_detonationFx.ActiveLightCount}");
        }
        _showcaseStep++;
        _showcaseSpawned = false;
    }

    private void SetupShowcaseShot(int group, double targetAgeSec, double rh, bool desert, bool topDown)
    {
        if (_detonationFx is null) return;
        _detonationFx.ResetAll();
        _detonationFx.BypassClassifierForShowcase = true;
        _detonationFx.ShowcaseHumidityOverride = rh;
        _detonationFx.SetWind(4.5, 255.0); // gentle west-to-east breeze
        var wx = new WorldSurfaceWeatherState(0.0, 0.0, 0.0, 0.0, 1.0, false);
        _detonationFx.SetWeatherState(in wx, rh, desert ? "desert-clear" : "overcast");

        double e = _showcaseGroundE;
        double n = _showcaseGroundN;
        double z = _showcaseGroundAlt;

        // Spawn exact showcase lineups in front of the locked camera.
        if (group == 0)
        {
            // Yield & chemistry progression: sc-50, an-m64-500, sc-500 (Alum), uk-hc-4000.
            EnqueueShowcase("sc-50", e - 150.0, n, z, ImpactMediumKind.SoilGrass);
            EnqueueShowcase("an-m64-500", e - 60.0, n, z, ImpactMediumKind.SoilGrass);
            EnqueueShowcase("sc-500", e + 45.0, n, z, ImpactMediumKind.SoilGrass);
            EnqueueShowcase("uk-hc-4000", e + 195.0, n, z, ImpactMediumKind.SoilGrass);
            _showcaseCamPos = _showcaseOrigin + new Vector3(15.0f, 68.0f, 340.0f);
            _showcaseCamTarget = _showcaseOrigin + new Vector3(20.0f, targetAgeSec > 2.0 ? 52.0f : 26.0f, 0.0f);
            _showcaseCamFov = 58.0f;
        }
        else if (group == 1)
        {
            // Special warheads: SAP buried, thermite SBC, oil M76, full 108-gal drop tank.
            EnqueueShowcase("uk-sap-500", e - 115.0, n, z, ImpactMediumKind.SoilGrass, buried: true);
            EnqueueShowcase("uk-sbc-4lb", e - 35.0, n, z, ImpactMediumKind.SoilGrass);
            EnqueueShowcase("an-m76-500-inc", e + 40.0, n, z, ImpactMediumKind.SoilGrass);
            double tankAlt = _ground.HeightAt(e + 115.0, n);
            _detonationFx.EnqueueEvent(new DetonationEvent(
                new Vec3(e + 115.0, n, tankAlt), 14.0, 0.0,
                WarheadClass.FuelTank, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.SoilGrass,
                0.0, new Vec3(0, 0, -140), false, 331.0, DetonationEventKind.FuelDeflagration));
            _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 38.0f, 200.0f);
            _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 18.0f, 0.0f);
            _showcaseCamFov = 56.0f;
        }
        else if (group == 2)
        {
            // Medium differentiation: Soil, DesertSand, Snow, ConcreteTarmac, Water.
            EnqueueShowcase("an-m64-500", e - 130.0, n, z, ImpactMediumKind.SoilGrass);
            EnqueueShowcase("an-m64-500", e - 65.0, n, z, ImpactMediumKind.DrySand);
            EnqueueShowcase("an-m64-500", e + 0.0, n, z, ImpactMediumKind.Snow);
            EnqueueShowcase("an-m64-500", e + 65.0, n, z, ImpactMediumKind.ConcreteTarmac);
            EnqueueShowcase("an-m64-500", e + 135.0, n, z, ImpactMediumKind.Water);
            if (topDown)
            {
                _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 150.0f, 115.0f);
                _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 0.0f, 0.0f);
                _showcaseCamFov = 58.0f;
            }
            else
            {
                _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 42.0f, 225.0f);
                _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 18.0f, 0.0f);
                _showcaseCamFov = 56.0f;
            }
        }
        else
        {
            // Cookie close-up comparing humid Wilson dome vs arid desert sand ring.
            EnqueueShowcase("uk-hc-4000", e, n, z, desert ? ImpactMediumKind.DrySand : ImpactMediumKind.SoilGrass);
            _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 42.0f, 185.0f);
            _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 22.0f, 0.0f);
            _showcaseCamFov = 55.0f;
        }

        _camPosOverride = _showcaseCamPos;
        _camTargetOverride = _showcaseCamTarget;
        _camFovOverride = _showcaseCamFov;

        // Deterministically advance FX to exact targetAgeSec in 25 ms steps.
        const double stepDt = 0.025;
        int steps = Math.Max(1, (int)Math.Round(targetAgeSec / stepDt));
        for (int i = 0; i < steps; i++)
        {
            _detonationFx.UpdateFx(stepDt, _renderOrigin, _showcaseCamPos);
        }
    }

    private void UpdateDetonationBench()
    {
        if (_showcaseComplete || _detonationFx is null)
        {
            return;
        }

        _hudVisible = false;
        _message.Visible = false;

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
                RenderingServer.ViewportSetMeasureRenderTime(GetViewport().GetViewportRid(), true);
                return;
            }
            _showcaseGroundE = _sim.State.Position.X;
            _showcaseGroundN = _sim.State.Position.Y + 240.0;
            _showcaseGroundAlt = _ground.HeightAt(_showcaseGroundE, _showcaseGroundN);
            _showcaseOrigin = SimBridge.ToGodot(
                new Vec3(_showcaseGroundE, _showcaseGroundN, _showcaseGroundAlt), _renderOrigin);
            _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 72.0f, 260.0f);
            _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 14.0f, 0.0f);
            _camPosOverride = _showcaseCamPos;
            _camTargetOverride = _showcaseCamTarget;
            _camFovOverride = 58.0f;
            _benchFrames++;
            if (Time.GetTicksMsec() - _showcaseReadyMs >= 650 && _benchFrames >= 90)
            {
                _benchPhase = 1;
                _benchFrames = 0;
                _detonationFx.ResetAll();
            }
            return;
        }

        _camPosOverride = _showcaseCamPos;
        _camTargetOverride = _showcaseCamTarget;
        _camFovOverride = 58.0f;

        double gpuMs = RenderingServer.ViewportGetMeasuredRenderTimeGpu(GetViewport().GetViewportRid());
        if (_benchPhase == 1)
        {
            _benchBaselineGpuSum += gpuMs;
            _benchFrames++;
            if (_benchFrames >= 60)
            {
                _benchPhase = 2;
                _benchFrames = 0;
                _benchGc0Start = GC.CollectionCount(0);
                _benchGc1Start = GC.CollectionCount(1);
                _benchGc2Start = GC.CollectionCount(2);
                const int stickCount = 12;
                for (int i = 0; i < stickCount; i++)
                {
                    double xOff = -150.0 + i * (300.0 / (stickCount - 1));
                    double east = _showcaseGroundE + xOff;
                    double north = _showcaseGroundN;
                    EnqueueShowcase("an-m64-500", east, north, 0.0, ImpactMediumKind.SoilGrass);
                }
            }
            return;
        }

        _benchStickGpuSum += gpuMs;
        if (gpuMs > _benchStickGpuMax) _benchStickGpuMax = gpuMs;
        if (_detonationFx.VisiblePlumeCount > _benchMaxPlumes) _benchMaxPlumes = _detonationFx.VisiblePlumeCount;
        if (_detonationFx.VisibleDebrisCount > _benchMaxDebris) _benchMaxDebris = _detonationFx.VisibleDebrisCount;
        if (_detonationFx.VisibleShockwaveQuads > _benchMaxShock) _benchMaxShock = _detonationFx.VisibleShockwaveQuads;
        if (_detonationFx.ActiveCraterCount > _benchMaxCraters) _benchMaxCraters = _detonationFx.ActiveCraterCount;
        if (_detonationFx.ActiveLightCount > _benchMaxLights) _benchMaxLights = _detonationFx.ActiveLightCount;
        _benchFrames++;
        if (_benchFrames >= 90)
        {
            double baseAvg = _benchBaselineGpuSum / 60.0;
            double stickAvg = _benchStickGpuSum / 90.0;
            double delta = stickAvg - baseAvg;
            int gc0 = GC.CollectionCount(0) - _benchGc0Start;
            int gc1 = GC.CollectionCount(1) - _benchGc1Start;
            int gc2 = GC.CollectionCount(2) - _benchGc2Start;
            GD.Print($"[detonation-bench] baseline_gpu_ms={baseAvg:F3} stick12_gpu_ms={stickAvg:F3} stick12_max_gpu_ms={_benchStickGpuMax:F3} delta_gpu_ms={delta:F3} max_plumes={_benchMaxPlumes} max_debris={_benchMaxDebris} max_shock={_benchMaxShock} max_craters={_benchMaxCraters} max_lights={_benchMaxLights} gc0={gc0} gc1={gc1} gc2={gc2}");
            _showcaseComplete = true;
            _quitAfterInit = true;
            GetTree().Quit(0);
        }
    }

    private void EnqueueShowcase(string storeId, double east, double north, double alt, ImpactMediumKind medium, bool buried = false)
    {
        if (_detonationFx is null || !StoreCatalog.Catalogue.TryGetValue(storeId, out StoreDefinition? s))
        {
            return;
        }
        alt = _ground.HeightAt(east, north);
        _detonationFx.EnqueueEvent(new DetonationEvent(
            new Vec3(east, north, alt),
            s.DamageRadiusM,
            s.ExplosiveMassKg,
            s.WarheadClass,
            s.ExplosiveFiller,
            medium,
            s.FuzeDelaySeconds,
            new Vec3(0, 0, -180),
            buried,
            s.FuelCapacityKg,
            DetonationEventKind.Explosive));
    }
}
