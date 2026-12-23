using System;
using System.IO;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private enum ShowcaseSiteKind : byte
    {
        None = 0,
        Open = 1,
        Water = 2,
        Forest = 3,
    }

    private string? _detonationShowcaseDir;
    private Vec3? _detonationShowcaseFocusOverride;
    private int _showcaseStep;
    private int _showcaseSettleFrames;
    private int _showcaseSiteSettleFrames;
    private ShowcaseSiteKind _showcaseActiveSite;
    private bool _showcaseSitesResolved;
    private ulong _showcaseReadyMs;
    private bool _showcaseSpawned;
    private bool _showcaseComplete;
    private bool _showcaseIsNight;
    private Vector3 _showcaseOrigin;
    private double _showcaseGroundE;
    private double _showcaseGroundN;
    private double _showcaseGroundAlt;
    private double _showcaseOpenE, _showcaseOpenN, _showcaseOpenAlt;
    private double _showcaseWaterE, _showcaseWaterN, _showcaseWaterAlt;
    private double _showcaseForestE, _showcaseForestN, _showcaseForestAlt;
    private Vector3 _showcaseCamPos;
    private Vector3 _showcaseCamTarget;
    private float _showcaseCamFov = 54.0f;

    private readonly record struct ShowcaseShotSpec(
        string FileName,
        int Group,
        double AgeSec,
        double Rh,
        bool Desert,
        bool TopDown,
        float SunElevDeg,
        ShowcaseSiteKind Site);

    private static readonly ShowcaseShotSpec[] ShowcaseShots =
    {
        // (a) Animated shockwave progression (optical refraction + 3D Mach-stem/Wilson dome + rolling ground scour)
        new("01_shockwave_t006.png", 0, 0.06, 0.92, false, false, 38.0f, ShowcaseSiteKind.Open),
        new("02_shockwave_t025.png", 0, 0.25, 0.92, false, false, 38.0f, ShowcaseSiteKind.Open),
        new("03_shockwave_t065.png", 0, 0.65, 0.92, false, false, 38.0f, ShowcaseSiteKind.Open),
        new("04_shockwave_t135.png", 0, 1.35, 0.92, false, false, 38.0f, ShowcaseSiteKind.Open),

        // (b) 6-way pyroclastic fireball/plume & blast bounce across yields at midday, dusk, and true night
        new("05_yields_midday_t045.png", 1, 0.45, 0.84, false, false, 38.0f, ShowcaseSiteKind.Open),
        new("06_yields_dusk_t060.png", 1, 0.60, 0.80, false, false, 5.5f, ShowcaseSiteKind.Open),
        new("07_yields_night_t035.png", 1, 0.35, 0.84, false, false, -18.0f, ShowcaseSiteKind.Open),
        new("08_specials_flak_t045.png", 2, 0.45, 0.72, false, false, 36.0f, ShowcaseSiteKind.Open),

        // (c) 3D lathed water spires + droplet curtains + foam rings over REAL sea water; POM craters & dusk embers
        new("09_water_spire_t065.png", 3, 0.65, 0.86, false, false, 38.0f, ShowcaseSiteKind.Water),
        new("10_water_curtain_t240.png", 3, 2.40, 0.86, false, false, 38.0f, ShowcaseSiteKind.Water),
        new("11_craters_pom_t1600.png", 4, 16.00, 0.65, false, true, 38.0f, ShowcaseSiteKind.Open),
        new("12_craters_embers_dusk_t320.png", 4, 3.20, 0.65, false, false, 3.0f, ShowcaseSiteKind.Open),

        // (d) Animated destruction across all 7 target classes
        new("13_destruct_buildings_t095.png", 5, 0.95, 0.72, false, false, 36.0f, ShowcaseSiteKind.Open),
        new("14_destruct_bridge_dam_t110.png", 6, 1.10, 0.80, false, false, 36.0f, ShowcaseSiteKind.Water),
        new("15_destruct_vehicles_rail_t090.png", 7, 0.90, 0.72, false, false, 36.0f, ShowcaseSiteKind.Open),
        new("16_destruct_maritime_t120.png", 8, 1.20, 0.84, false, false, 34.0f, ShowcaseSiteKind.Water),
        new("17_destruct_aaa_balloon_t110.png", 9, 1.10, 0.72, false, false, 34.0f, ShowcaseSiteKind.Open),
        new("18_destruct_strategic_bleve_t085.png", 10, 0.85, 0.74, false, false, 10.0f, ShowcaseSiteKind.Open),
        new("19_destruct_forest_blast_t075.png", 11, 0.75, 0.76, false, false, 36.0f, ShowcaseSiteKind.Forest),

        // (e) 24-bomb B-17 staggered intervalometer carpet-bombing stick
        new("20_carpet_stick24_t160.png", 12, 2.25, 0.82, false, false, 32.0f, ShowcaseSiteKind.Open),
    };

    private static readonly ShowcaseShotSpec[] NightShowcaseShots =
    {
        new("01_night_shockwave_t006.png", 0, 0.06, 0.85, false, false, -18.0f, ShowcaseSiteKind.Open),
        new("02_night_yields_t045.png", 1, 0.45, 0.85, false, false, -18.0f, ShowcaseSiteKind.Open),
        new("03_night_embers_t320.png", 4, 3.20, 0.85, false, false, -18.0f, ShowcaseSiteKind.Open),
        new("04_night_bleve_t085.png", 10, 0.85, 0.85, false, false, -18.0f, ShowcaseSiteKind.Open),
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

        _hudVisible = false;
        _message.Visible = false;

        if (!_showcaseSitesResolved)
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
            ulong elapsedMs = Time.GetTicksMsec() - _showcaseReadyMs;
            bool forestsReady = _forests is not { Enabled: true }
                || (_forests.ResidentTiles > 0 && _forests.PendingCount == 0)
                || elapsedMs >= 4500;
            if (elapsedMs < 650 || _showcaseSettleFrames < 10 || !forestsReady)
            {
                _showcaseSettleFrames++;
                _showcaseIsNight = SkyAtmosphereModel.Current.SunElevationDegrees < -2.0f;
                return;
            }

            ResolveShowcaseSites();
            _showcaseSitesResolved = true;
            _showcaseSettleFrames = 0;
            _showcaseSiteSettleFrames = 0;
            _showcaseActiveSite = ShowcaseSiteKind.None;
        }

        ShowcaseShotSpec[] shots = _showcaseIsNight ? NightShowcaseShots : ShowcaseShots;
        if (_showcaseStep >= shots.Length)
        {
            _showcaseComplete = true;
            _detonationShowcaseFocusOverride = null;
            GD.Print($"[detonation-showcase] COMPLETE shots={shots.Length} dir={_detonationShowcaseDir}");
            _quitAfterInit = true;
            GetTree().Quit(0);
            return;
        }

        ShowcaseShotSpec shot = shots[_showcaseStep];
        if (_showcaseActiveSite != shot.Site)
        {
            SwitchShowcaseSite(shot.Site);
            _showcaseSiteSettleFrames = 0;
            _showcaseSpawned = false;
            return;
        }

        // Wait for terrain/forest/structure streamers to settle after relocating to a new site.
        bool siteForestSettled = _showcaseActiveSite != ShowcaseSiteKind.Forest
            || _forests is not { Enabled: true }
            || _forests.PendingCount == 0
            || _showcaseSiteSettleFrames >= 90;
        if (_showcaseSiteSettleFrames < 32 || !siteForestSettled)
        {
            _showcaseSiteSettleFrames++;
            _camPosOverride = _showcaseCamPos;
            _camTargetOverride = _showcaseCamTarget;
            _camFovOverride = _showcaseCamFov;
            return;
        }

        if (!_showcaseSpawned)
        {
            _showcaseSpawned = true;
            _showcaseSettleFrames = 0;
            SetupShowcaseShot(in shot);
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
            GD.Print(
                $"[detonation-showcase] saved {shot.FileName} site={shot.Site} " +
                $"plumes={_detonationFx.VisiblePlumeCount} debris={_detonationFx.VisibleDebrisCount} " +
                $"chunks={_detonationFx.VisibleChunkCount} shock_decals={_detonationFx.VisibleShockwaveDecals} " +
                $"shock_domes={_detonationFx.VisibleShockwaveDomes} refract={_detonationFx.VisibleRefractionWaves} " +
                $"water={_detonationFx.VisibleWaterQuads} craters={_detonationFx.ActiveCraterCount} " +
                $"lights={_detonationFx.ActiveLightCount} collapses={_targetDestructionAnimator?.ActiveCollapseCount ?? 0} " +
                $"entity_fx={_entityDestructionFx?.TotalActiveCount ?? 0}");
        }
        _showcaseStep++;
        _showcaseSpawned = false;
    }

    private void ResolveShowcaseSites()
    {
        double baseE = _sim.State.Position.X;
        double baseN = _sim.State.Position.Y;
        var navWater = new NavigableWaterQuery(_heightmap, _waterMask);

        // 1. Open canopy-free, non-water ground site across the FULL south camera corridor (dn=-420..+60, dx=-230..+230).
        _showcaseOpenE = baseE + 340.0;
        _showcaseOpenN = baseN + 620.0;
        if (TryFindOpenShowcaseSite(navWater, baseE, baseN, out double oe, out double on))
        {
            _showcaseOpenE = oe;
            _showcaseOpenN = on;
        }
        _showcaseOpenAlt = _ground.HeightAt(_showcaseOpenE, _showcaseOpenN);

        // 2. Real open sea/river water site (English Channel in Normandy via NavigableWaterQuery).
        _showcaseWaterE = _showcaseOpenE;
        _showcaseWaterN = _showcaseOpenN;
        _showcaseWaterAlt = _showcaseOpenAlt;
        if (TryFindWaterShowcaseSite(navWater, baseE, baseN, out double we, out double wn, out double wz))
        {
            _showcaseWaterE = we;
            _showcaseWaterN = wn;
            _showcaseWaterAlt = wz;
        }

        // 3. Real dense Normandy forest patch (_forests.CanopyHeightAt > 4.0 m with clear south camera sightline).
        _showcaseForestE = _showcaseOpenE;
        _showcaseForestN = _showcaseOpenN;
        if (TryFindForestShowcaseSite(navWater, baseE, baseN, out double fe, out double fn))
        {
            _showcaseForestE = fe;
            _showcaseForestN = fn;
        }
        _showcaseForestAlt = _ground.HeightAt(_showcaseForestE, _showcaseForestN);

        GD.Print(
            $"[detonation-showcase] sites open=({_showcaseOpenE:F0},{_showcaseOpenN:F0},{_showcaseOpenAlt:F1}) " +
            $"water=({_showcaseWaterE:F0},{_showcaseWaterN:F0},{_showcaseWaterAlt:F1}) " +
            $"forest=({_showcaseForestE:F0},{_showcaseForestN:F0},{_showcaseForestAlt:F1}) " +
            $"forestTiles={_forests?.ResidentTiles ?? 0}");
    }

    private static bool IsShowcaseWaterPoint(NavigableWaterQuery navWater, double eastM, double northM, out double surfaceAltM, out double clearanceM, out bool isInland)
    {
        navWater.SampleWater(eastM, northM, out WaterSample sample);
        surfaceAltM = sample.SurfaceElevationM;
        clearanceM = sample.ShoreClearanceM;
        isInland = sample.IsInlandWaterway;
        return sample.IsWater;
    }

    private bool TryFindOpenShowcaseSite(NavigableWaterQuery navWater, double baseE, double baseN, out double bestE, out double bestN)
    {
        bestE = baseE + 340.0;
        bestN = baseN + 620.0;
        double halfExt = Math.Max(4000.0, _heightmap.HalfExtent - 1500.0);
        double bestScore = double.MaxValue;
        bool found = false;

        // Scan around spawn in 160 m grid steps so we find a wide, tree-free pasture covering the entire south camera corridor.
        for (double dnOff = -2800.0; dnOff <= 2800.0; dnOff += 160.0)
        {
            for (double deOff = -2800.0; deOff <= 2800.0; deOff += 160.0)
            {
                double e = baseE + deOff;
                double n = baseN + dnOff;
                if (Math.Abs(e) > halfExt || Math.Abs(n) > halfExt) continue;
                if (Airfield.IsInClearZone(e, n)) continue;

                bool clear = true;
                double minH = double.MaxValue;
                double maxH = double.MinValue;
                // Check full yield lineup width (±230 m) AND full south camera sightline corridor (dn = -420..+60).
                for (double dn = -420.0; dn <= 60.0 && clear; dn += 30.0)
                {
                    double halfW = dn < -120.0 ? 150.0 : 230.0;
                    for (double dx = -halfW; dx <= halfW && clear; dx += 35.0)
                    {
                        double pe = e + dx;
                        double pn = n + dn;
                        if (IsShowcaseWaterPoint(navWater, pe, pn, out _, out _, out _)) { clear = false; break; }
                        if (_forests is { Enabled: true } && _forests.CanopyHeightAt(pe, pn) > 0.15)
                        {
                            clear = false;
                            break;
                        }
                        if (Math.Abs(dx) <= 180.0 && dn >= -60.0 && dn <= 30.0)
                        {
                            double h = _ground.HeightAt(pe, pn);
                            if (h < minH) minH = h;
                            if (h > maxH) maxH = h;
                        }
                    }
                }
                if (!clear) continue;

                double relief = maxH - minH;
                double dist = Math.Sqrt(deOff * deOff + dnOff * dnOff);
                double score = relief * 35.0 + dist * 0.15;
                if (score < bestScore)
                {
                    bestScore = score;
                    bestE = e;
                    bestN = n;
                    found = true;
                }
            }
        }
        return found;
    }

    private bool TryFindWaterShowcaseSite(NavigableWaterQuery navWater, double baseE, double baseN, out double bestE, out double bestN, out double bestAlt)
    {
        bestE = baseE;
        bestN = baseN;
        bestAlt = 0.0;
        double halfExt = Math.Max(4000.0, _heightmap.HalfExtent - 1000.0);
        double bestDistSq = double.MaxValue;
        bool found = false;

        double step = Math.Clamp(halfExt / 40.0, 250.0, 600.0);
        for (double n = -halfExt; n <= halfExt; n += step)
        {
            for (double e = -halfExt; e <= halfExt; e += step)
            {
                if (!IsShowcaseWaterPoint(navWater, e, n, out double wz, out double clearance, out bool isInland)) continue;
                if (isInland || clearance < 160.0) continue;

                // Ensure the entire south camera corridor (+250 m south = n - 250) and target span (±110 m) are open sea water.
                bool wideSea =
                    IsShowcaseWaterPoint(navWater, e - 110.0, n, out _, out _, out _)
                    && IsShowcaseWaterPoint(navWater, e + 110.0, n, out _, out _, out _)
                    && IsShowcaseWaterPoint(navWater, e, n - 260.0, out _, out _, out _)
                    && IsShowcaseWaterPoint(navWater, e, n + 140.0, out _, out _, out _);
                if (!wideSea) continue;

                double dSq = (e - baseE) * (e - baseE) + (n - baseN) * (n - baseN);
                if (dSq < bestDistSq)
                {
                    bestDistSq = dSq;
                    bestE = e;
                    bestN = n;
                    bestAlt = wz;
                    found = true;
                }
            }
        }
        return found;
    }

    private bool TryFindForestShowcaseSite(NavigableWaterQuery navWater, double baseE, double baseN, out double bestE, out double bestN)
    {
        bestE = baseE;
        bestN = baseN;
        if (_forests is not { Enabled: true })
        {
            return false;
        }

        double halfExt = Math.Max(4000.0, _heightmap.HalfExtent - 1500.0);
        double bestDistSq = double.MaxValue;
        bool found = false;

        // Pass 1: dense Normandy tree grove with clear south camera sightline (camera at n - 88 m).
        for (double dnOff = -3600.0; dnOff <= 3600.0; dnOff += 40.0)
        {
            for (double deOff = -3600.0; deOff <= 3600.0; deOff += 40.0)
            {
                double e = baseE + deOff;
                double n = baseN + dnOff;
                if (Math.Abs(e) > halfExt || Math.Abs(n) > halfExt) continue;
                if (IsShowcaseWaterPoint(navWater, e, n, out _, out _, out _)) continue;

                if (_forests.CanopyHeightAt(e, n) > 4.0
                    && _forests.CanopyHeightAt(e - 18.0, n + 12.0) > 4.0
                    && _forests.CanopyHeightAt(e + 18.0, n + 12.0) > 4.0
                    && _forests.CanopyHeightAt(e, n + 26.0) > 4.0
                    && _forests.CanopyHeightAt(e, n - 45.0) < 0.5
                    && _forests.CanopyHeightAt(e, n - 75.0) < 0.5
                    && _forests.CanopyHeightAt(e, n - 95.0) < 0.5
                    && _forests.CanopyHeightAt(e - 20.0, n - 75.0) < 0.5
                    && _forests.CanopyHeightAt(e + 20.0, n - 75.0) < 0.5)
                {
                    double dSq = deOff * deOff + dnOff * dnOff;
                    if (dSq < bestDistSq)
                    {
                        bestDistSq = dSq;
                        bestE = e;
                        bestN = n;
                        found = true;
                    }
                }
            }
        }
        if (found) return true;

        // Pass 2 fallback: any dense canopy patch near spawn with open camera position at n - 85 m.
        for (double dnOff = -4500.0; dnOff <= 4500.0; dnOff += 50.0)
        {
            for (double deOff = -4500.0; deOff <= 4500.0; deOff += 50.0)
            {
                double e = baseE + deOff;
                double n = baseN + dnOff;
                if (Math.Abs(e) > halfExt || Math.Abs(n) > halfExt) continue;
                if (_forests.CanopyHeightAt(e, n) > 3.5 && _forests.CanopyHeightAt(e, n - 85.0) < 1.5)
                {
                    double dSq = deOff * deOff + dnOff * dnOff;
                    if (dSq < bestDistSq)
                    {
                        bestDistSq = dSq;
                        bestE = e;
                        bestN = n;
                        found = true;
                    }
                }
            }
        }
        return found;
    }

    private void SwitchShowcaseSite(ShowcaseSiteKind site)
    {
        _showcaseActiveSite = site;
        switch (site)
        {
            case ShowcaseSiteKind.Water:
                _showcaseGroundE = _showcaseWaterE;
                _showcaseGroundN = _showcaseWaterN;
                _showcaseGroundAlt = _showcaseWaterAlt;
                break;
            case ShowcaseSiteKind.Forest:
                _showcaseGroundE = _showcaseForestE;
                _showcaseGroundN = _showcaseForestN;
                _showcaseGroundAlt = _showcaseForestAlt;
                break;
            default:
                _showcaseGroundE = _showcaseOpenE;
                _showcaseGroundN = _showcaseOpenN;
                _showcaseGroundAlt = _showcaseOpenAlt;
                break;
        }

        _detonationShowcaseFocusOverride = new Vec3(_showcaseGroundE, _showcaseGroundN, _showcaseGroundAlt + 80.0);
        _lastFocusUpdateTick = -1;
        UpdateWorldStreamerFocus();
        _showcaseOrigin = SimBridge.ToGodot(
            new Vec3(_showcaseGroundE, _showcaseGroundN, _showcaseGroundAlt), _renderOrigin);
        _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 55.0f, 200.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 20.0f, 0.0f);
        _showcaseCamFov = 55.0f;
        _camPosOverride = _showcaseCamPos;
        _camTargetOverride = _showcaseCamTarget;
        _camFovOverride = _showcaseCamFov;
        _targetDestructionAnimator?.Update(0.0, _showcaseCamPos, _renderOrigin);
    }

    private void ApplyShowcaseSunElevation(float sunElevationDeg)
    {
        SkyAtmosphereState atmo = SkyAtmosphereModel.Evaluate(sunElevationDeg);
        float lightPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(sunElevationDeg);
        _sunElevationDeg = sunElevationDeg;

        Vector3 sunDir;
        Vector3 moonDir;
        if (sunElevationDeg >= 0.0f)
        {
            if (_sun is not null)
            {
                _sun.RotationDegrees = new Vector3(-lightPitch, -35.0f, 0.0f);
                sunDir = _sun.Transform.Basis.Z.Normalized();
            }
            else
            {
                sunDir = new Vector3(-0.426f, 0.669f, 0.609f);
            }
            moonDir = new Vector3(0.350f, 0.410f, -0.842f);
            atmo = PhysicalAtmosphere.Begin(in atmo, sunDir, moonDir);
            SkyAtmosphereApplier.PublishCurrent(atmo, sunDir);
        }
        else
        {
            (double sx, double sy, double sz) = CelestialEphemeris.DirectionFromAzimuthElevation(215.0, sunElevationDeg);
            sunDir = new Vector3((float)sx, (float)sy, (float)sz);
            (double mx, double my, double mz) = CelestialEphemeris.DirectionFromAzimuthElevation(215.0, lightPitch);
            moonDir = new Vector3((float)mx, (float)my, (float)mz);
            atmo = PhysicalAtmosphere.Begin(in atmo, sunDir, moonDir);
            SkyAtmosphereApplier.PublishCurrent(atmo, sunDir, moonDir, atmo.MoonIllumination, 0.0f);
        }

        _atmosphere = atmo;
        if (_environment is not null)
        {
            _environment.AmbientLightColor = SkyAtmosphereApplier.ToColor(SkyAtmosphereModel.ComputeAmbientLightColor(in atmo));
            _environment.AmbientLightEnergy = SkyAtmosphereModel.ComputeAmbientLightEnergy(in atmo);
            _environment.AmbientLightSkyContribution = atmo.AmbientSkyContribution;
            _environment.FogLightColor = SkyAtmosphereApplier.ToColor(atmo.FogLightColor);
            if (_environment.Sky?.SkyMaterial is ShaderMaterial)
            {
                SkyAtmosphereApplier.EnsureAndApplySkyMaterial(_environment.Sky.SkyMaterial, atmo, _globe);
            }
        }
        if (_sun is not null && _moon is not null)
        {
            SkyAtmosphereApplier.ApplyCelestialLights(
                _sun, _moon, atmo, sunDir, moonDir,
                useExactSunDirection: sunElevationDeg < 0.0f,
                useExactMoonDirection: sunElevationDeg < 0.0f);
        }
        _hasCachedExplosionsAtmo = false;
        SyncExplosionsAndDestructionEnvironment();
    }

    private void SetupShowcaseShot(in ShowcaseShotSpec shot)
    {
        if (_detonationFx is null) return;
        ResetExplosionsAndDestruction();
        ApplyShowcaseSunElevation(shot.SunElevDeg);

        _detonationFx.BypassClassifierForShowcase = true;
        _detonationFx.ShowcaseHumidityOverride = shot.Rh;
        // Blow smoke cleanly north behind the dusk crater ember pits in Group 4 non-topDown shots.
        bool clearEmberWind = shot.Group == 4 && !shot.TopDown;
        double windSpd = clearEmberWind ? 16.0 : 4.5;
        double windFromDeg = clearEmberWind ? 180.0 : 255.0;
        _detonationFx.SetWind(windSpd, windFromDeg);
        _targetDestructionAnimator?.SetWind(windSpd, windFromDeg);
        var wx = new WorldSurfaceWeatherState(0.0, 0.0, 0.0, 0.0, 1.0, false);
        _detonationFx.SetWeatherState(in wx, shot.Rh, shot.Desert ? "desert-clear" : "overcast");

        double e = _showcaseGroundE;
        double n = _showcaseGroundN;
        double z = _showcaseGroundAlt;
        _showcaseOrigin = SimBridge.ToGodot(new Vec3(e, n, z), _renderOrigin);

        if (shot.Group == 12)
        {
            RunStaggeredCarpetStick24(e, n, shot.AgeSec);
            return;
        }

        switch (shot.Group)
        {
            case 0:
                // (a) Animated shockwave progression on Cookie 4,000 lb HC
                EnqueueShowcase("uk-hc-4000", e, n, z, shot.Desert ? ImpactMediumKind.DrySand : ImpactMediumKind.SoilGrass);
                _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 36.0f, 190.0f);
                _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 22.0f, 0.0f);
                _showcaseCamFov = 56.0f;
                break;

            case 1:
                // (b) Yield progression on verified open ground (zero foreground trees)
                EnqueueShowcase("sc-50", e - 195.0, n, z, ImpactMediumKind.SoilGrass);
                EnqueueShowcase("an-m64-500", e - 105.0, n, z, ImpactMediumKind.SoilGrass);
                EnqueueShowcase("sc-1000", e - 10.0, n, z, ImpactMediumKind.SoilGrass);
                EnqueueShowcase("uk-hc-4000", e + 95.0, n, z, ImpactMediumKind.SoilGrass);
                EnqueueShowcase("uk-tallboy-12000", e + 215.0, n, z, ImpactMediumKind.SoilGrass, buried: true);
                _showcaseCamPos = _showcaseOrigin + new Vector3(10.0f, 68.0f, 385.0f);
                _showcaseCamTarget = _showcaseOrigin + new Vector3(10.0f, 30.0f, 0.0f);
                _showcaseCamFov = 58.0f;
                break;

            case 2:
                // Specials: incendiary, fuel drop tank, Tallboy buried heave, elevated flak airburst
                EnqueueShowcase("an-m76-500-inc", e - 120.0, n, z, ImpactMediumKind.SoilGrass);
                double tankAlt = _ground.HeightAt(e - 40.0, n);
                _detonationFx.EnqueueEvent(new DetonationEvent(
                    new Vec3(e - 40.0, n, tankAlt), 14.0, 0.0,
                    WarheadClass.FuelTank, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.SoilGrass,
                    0.0, new Vec3(0, 0, -140), false, 331.0, DetonationEventKind.FuelDeflagration));
                EnqueueShowcase("uk-tallboy-12000", e + 42.0, n, z, ImpactMediumKind.SoilGrass, buried: true);
                double flakGround = _ground.HeightAt(e + 120.0, n);
                _detonationFx.EnqueueEvent(new DetonationEvent(
                    new Vec3(e + 120.0, n, flakGround + 42.0), 24.0, 8.0,
                    WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.Air,
                    EventKind: DetonationEventKind.Explosive));
                _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 42.0f, 232.0f);
                _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 24.0f, 0.0f);
                _showcaseCamFov = 56.0f;
                break;

            case 3:
                // (c1) 3D lathed water spires + droplet curtains + foam rings over REAL sea water
                EnqueueShowcase("an-m64-500", e - 44.0, n, z, ImpactMediumKind.Water, explicitAlt: z);
                EnqueueShowcase("sc-1000", e + 44.0, n, z, ImpactMediumKind.Water, explicitAlt: z);
                if (shot.AgeSec > 1.5)
                {
                    _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 52.0f, 235.0f);
                    _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 38.0f, 0.0f);
                    _showcaseCamFov = 58.0f;
                }
                else
                {
                    _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 36.0f, 185.0f);
                    _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 26.0f, 0.0f);
                    _showcaseCamFov = 56.0f;
                }
                break;

            case 4:
                // (c2) Close-up POM craters & cooling late-dusk embers across Soil, Sand, Snow, Concrete
                EnqueueShowcase("an-m64-500", e - 30.0, n, z, ImpactMediumKind.SoilGrass);
                EnqueueShowcase("an-m64-500", e - 10.0, n, z, ImpactMediumKind.DrySand);
                EnqueueShowcase("an-m64-500", e + 10.0, n, z, ImpactMediumKind.Snow);
                EnqueueShowcase("an-m64-500", e + 30.0, n, z, ImpactMediumKind.ConcreteTarmac);
                if (shot.TopDown)
                {
                    _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 36.0f, 34.0f);
                    _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, -1.0f, 0.0f);
                    _showcaseCamFov = 54.0f;
                }
                else
                {
                    _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 24.0f, 40.0f);
                    _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 0.0f, 0.0f);
                    _showcaseCamFov = 52.0f;
                }
                break;

            case 5:
                SetupShowcaseBuildingsCollapse(e, n);
                break;

            case 6:
                SetupShowcaseBridgeAndDamCollapse(e, n, z);
                break;

            case 7:
                SetupShowcaseVehiclesAndRail(e, n);
                break;

            case 8:
                SetupShowcaseMaritimeDestruction(e, n, z);
                break;

            case 9:
                SetupShowcaseAaaAndBalloon(e, n);
                break;

            case 10:
                SetupShowcaseStrategicBleve(e, n);
                break;

            default:
                SetupShowcaseForestBlast(e, n);
                break;
        }

        _camPosOverride = _showcaseCamPos;
        _camTargetOverride = _showcaseCamTarget;
        _camFovOverride = _showcaseCamFov;

        const double stepDt = 0.025;
        int steps = Math.Max(1, (int)Math.Round(shot.AgeSec / stepDt));
        for (int i = 0; i < steps; i++)
        {
            _detonationFx.UpdateFx(stepDt, _renderOrigin, _showcaseCamPos);
            SyncBlastLightsToWorldRenderers();
            _targetDestructionAnimator?.Update(stepDt, _showcaseCamPos, _renderOrigin);
            _entityDestructionFx?.Update(stepDt, _showcaseCamPos);
            UpdateForestBlastResponseFromShockBus(stepDt);
        }
    }

    private void RunStaggeredCarpetStick24(double e, double n, double totalDurationSec)
    {
        const int stickCount = 24;
        const double intervalSec = 0.085;
        const double stepDt = 0.025;

        _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 88.0f, 355.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 34.0f, 0.0f);
        _showcaseCamFov = 60.0f;
        _camPosOverride = _showcaseCamPos;
        _camTargetOverride = _showcaseCamTarget;
        _camFovOverride = _showcaseCamFov;
        _targetDestructionAnimator?.Update(0.0, _showcaseCamPos, _renderOrigin);

        int nextBomb = 0;
        int steps = Math.Max(1, (int)Math.Round(totalDurationSec / stepDt));
        for (int s = 0; s < steps; s++)
        {
            double simT = s * stepDt;
            while (nextBomb < stickCount && simT >= nextBomb * intervalSec)
            {
                int i = nextBomb++;
                double xOff = -210.0 + i * (420.0 / (stickCount - 1));
                double yOff = ((i % 3) - 1) * 16.0;
                EnqueueShowcase("an-m64-500", e + xOff, n + yOff, 0.0, ImpactMediumKind.SoilGrass);
                if (_targetDestructionAnimator is not null && (i % 3 == 0))
                {
                    double bg = _ground.HeightAt(e + xOff, n + yOff + 14.0);
                    _targetDestructionAnimator.TriggerBuildingCollapse(new BuildingCollapseSpec
                    {
                        HandoverId = 2000UL + (ulong)i,
                        TargetKind = (i % 2 == 0) ? CollapseTargetKind.BuildingResidential : CollapseTargetKind.BuildingIndustrial,
                        EastM = e + xOff, NorthM = n + yOff + 14.0, BaseYM = bg,
                        LengthM = 14.0f, WidthM = 10.0f, HeightM = 12.0f, YawRad = i * 0.3f,
                        WallColorLinear = new Color(0.34f, 0.30f, 0.25f), RoofColorLinear = new Color(0.24f, 0.14f, 0.12f),
                        Scorch01 = 0.55f, BlastEastM = e + xOff, BlastNorthM = n + yOff, EquivalentTntKg = 120.0,
                        Seed = 3000UL + (ulong)i, RenderBodyProxy = true,
                    });
                }
            }

            _detonationFx!.UpdateFx(stepDt, _renderOrigin, _showcaseCamPos);
            SyncBlastLightsToWorldRenderers();
            _targetDestructionAnimator?.Update(stepDt, _showcaseCamPos, _renderOrigin);
            _entityDestructionFx?.Update(stepDt, _showcaseCamPos);
            UpdateForestBlastResponseFromShockBus(stepDt);
        }
    }

    private void SetupShowcaseBuildingsCollapse(double e, double n)
    {
        _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 28.0f, 102.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 12.0f, 0.0f);
        _showcaseCamFov = 54.0f;
        _targetDestructionAnimator?.Update(0.0, _showcaseCamPos, _renderOrigin);

        EnqueueShowcase("an-m64-500", e, n + 14.0, 0.0, ImpactMediumKind.UrbanStructure);
        if (_targetDestructionAnimator is not null)
        {
            double g1 = _ground.HeightAt(e - 26.0, n);
            double g2 = _ground.HeightAt(e, n - 4.0);
            double g3 = _ground.HeightAt(e + 28.0, n);
            _targetDestructionAnimator.TriggerBuildingCollapse(new BuildingCollapseSpec
            {
                HandoverId = 1001, TargetKind = CollapseTargetKind.BuildingResidential,
                EastM = e - 26.0, NorthM = n, BaseYM = g1,
                LengthM = 16.0f, WidthM = 12.0f, HeightM = 14.0f, YawRad = 0.25f,
                WallColorLinear = new Color(0.36f, 0.31f, 0.26f), RoofColorLinear = new Color(0.28f, 0.14f, 0.11f),
                Scorch01 = 0.55f, BlastEastM = e, BlastNorthM = n + 14.0, EquivalentTntKg = 120.0, Seed = 101UL,
                RenderBodyProxy = true,
            });
            _targetDestructionAnimator.TriggerBuildingCollapse(new BuildingCollapseSpec
            {
                HandoverId = 1002, TargetKind = CollapseTargetKind.BuildingIndustrial,
                EastM = e, NorthM = n - 4.0, BaseYM = g2,
                LengthM = 24.0f, WidthM = 14.0f, HeightM = 11.0f, YawRad = -0.15f,
                WallColorLinear = new Color(0.30f, 0.27f, 0.25f), RoofColorLinear = new Color(0.18f, 0.19f, 0.21f),
                Scorch01 = 0.60f, BlastEastM = e, BlastNorthM = n + 14.0, EquivalentTntKg = 180.0, Seed = 202UL,
                RenderBodyProxy = true,
            });
            _targetDestructionAnimator.TriggerBuildingCollapse(new BuildingCollapseSpec
            {
                HandoverId = 1003, TargetKind = CollapseTargetKind.Landmark,
                EastM = e + 28.0, NorthM = n, BaseYM = g3,
                LengthM = 10.0f, WidthM = 10.0f, HeightM = 34.0f, YawRad = 0.0f,
                WallColorLinear = new Color(0.42f, 0.39f, 0.33f), RoofColorLinear = new Color(0.14f, 0.17f, 0.19f),
                Scorch01 = 0.50f, BlastEastM = e, BlastNorthM = n + 14.0, EquivalentTntKg = 240.0, Seed = 303UL,
                RenderBodyProxy = true,
            });
        }
    }

    private void SetupShowcaseBridgeAndDamCollapse(double e, double n, double waterZ)
    {
        _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 30.0f, 122.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(2.0f, 12.0f, 0.0f);
        _showcaseCamFov = 55.0f;
        _targetDestructionAnimator?.Update(0.0, _showcaseCamPos, _renderOrigin);

        EnqueueShowcase("sc-50", e - 28.0, n + 10.0, waterZ + 12.0, ImpactMediumKind.ConcreteTarmac, explicitAlt: waterZ + 12.0);
        EnqueueShowcase("an-m64-500", e + 30.0, n + 10.0, waterZ, ImpactMediumKind.Water, explicitAlt: waterZ);
        if (_targetDestructionAnimator is not null)
        {
            _targetDestructionAnimator.TriggerBridgeSpanCollapse(new BridgeSpanCollapseSpec
            {
                StartEastM = e - 56.0, StartNorthM = n, EndEastM = e - 2.0, EndNorthM = n,
                DeckYM = waterZ + 16.0, SurfaceYM = waterZ, SurfaceResolved = true, OverWater = true,
                WidthM = 10.0f, ThicknessM = 2.4f, IsMasonry = false,
                BlastEastM = e - 28.0, BlastNorthM = n + 6.0, EquivalentTntKg = 250.0, Seed = 404UL,
            });
            _targetDestructionAnimator.TriggerDamBreachCollapse(new DamBreachCollapseSpec
            {
                BayCenterEastM = e + 30.0, BayCenterNorthM = n,
                CrestYM = waterZ + 26.0, RiverbedYM = waterZ, HydraulicHeadM = 22.0,
                BayWidthM = 24.0f, WallThicknessM = 7.0f,
                DownstreamDirEast = 0.0, DownstreamDirNorth = -1.0,
                IsHydrostaticErosion = false, Seed = 505UL,
                ConcreteColorLinear = new Color(0.42f, 0.41f, 0.38f),
            });
        }
    }

    private void SetupShowcaseVehiclesAndRail(double e, double n)
    {
        double gTank = _ground.HeightAt(e - 14.0, n);
        double gRail = _ground.HeightAt(e + 14.0, n);
        EnqueueShowcase("sc-50", e - 14.0, n + 12.0, gTank, ImpactMediumKind.SoilGrass);
        EnqueueShowcase("sc-50", e + 14.0, n + 12.0, gRail, ImpactMediumKind.SoilGrass);
        _entityDestructionFx?.SpawnTankTurretPop(
            e - 14.0, n, gTank + 2.2, gTank, 0.4, 3.0, -1.5, 13.5, 4.2, 3.8, isAxis: true, seed: 606UL);
        _entityDestructionFx?.SpawnRailCutBurst(
            e + 14.0, n, gRail, 1.0, 0.0, 14.0, seed: 707UL);
        _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 15.0f, 58.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 6.0f, 0.0f);
        _showcaseCamFov = 52.0f;
    }

    private void SetupShowcaseMaritimeDestruction(double e, double n, double waterZ)
    {
        EnqueueShowcase("an-m64-500", e, n + 12.0, waterZ, ImpactMediumKind.Water, explicitAlt: waterZ);
        _entityDestructionFx?.SpawnMaritimeHullBreak(
            e, n, waterZ, waterZ, 0.35, 92.0, 14.0, isTankerOrBleve: true, seed: 808UL);
        _entityDestructionFx?.SpawnMaritimeWaterlineFroth(e, n, waterZ, 92.0, 14.0, seed: 809UL);
        _entityDestructionFx?.SpawnMaritimeFireSmoke(e - 10.0, n, waterZ + 4.0, 0.92f, 14.0, seed: 810UL);
        _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 26.0f, 108.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 12.0f, 0.0f);
        _showcaseCamFov = 54.0f;
    }

    private void SetupShowcaseAaaAndBalloon(double e, double n)
    {
        double gBal = _ground.HeightAt(e - 18.0, n);
        double gRad = _ground.HeightAt(e + 16.0, n);
        EnqueueShowcase("sc-50", e + 16.0, n + 14.0, gRad, ImpactMediumKind.SoilGrass);
        _entityDestructionFx?.SpawnBarrageBalloonDestruction(
            e - 18.0, n, gBal + 42.0, gBal, 0.3, 1.2, seed: 909UL);
        _entityDestructionFx?.SpawnAaaUnitDestruction(
            AaaEquipmentCategory.FireControlRadar, e + 16.0, n, gRad, gRad, 0.5, 1.3, e + 16.0, n + 14.0, seed: 910UL);
        _entityDestructionFx?.SpawnAaaUnitDestruction(
            AaaEquipmentCategory.Searchlight, e + 28.0, n - 4.0, gRad, gRad, 0.2, 1.2, e + 16.0, n + 14.0, seed: 911UL);
        _showcaseCamPos = _showcaseOrigin + new Vector3(2.0f, 28.0f, 94.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 20.0f, 0.0f);
        _showcaseCamFov = 54.0f;
    }

    private void SetupShowcaseStrategicBleve(double e, double n)
    {
        double gTank = _ground.HeightAt(e - 24.0, n);
        double gTower = _ground.HeightAt(e + 6.0, n);
        double gHall = _ground.HeightAt(e + 34.0, n);
        _detonationFx?.EnqueueEvent(new DetonationEvent(
            new Vec3(e - 24.0, n + 14.0, gTank + 4.0), 42.0, 900.0,
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.UrbanStructure,
            0.0, Vec3.Zero, false, 2400.0, DetonationEventKind.FuelDeflagration));
        _entityDestructionFx?.SpawnStrategicFacilityCollapse(
            "storage_tank", StrategicComponentStage.CatastrophicDestroyed,
            e - 24.0, n, gTank, 11.0, 12.0, 0.0, e - 24.0, n + 14.0, 1200.0, seed: 1010UL);
        _entityDestructionFx?.SpawnStrategicFacilityCollapse(
            "cracking_tower", StrategicComponentStage.CatastrophicDestroyed,
            e + 6.0, n, gTower, 5.0, 28.0, 0.2, e - 24.0, n + 14.0, 1200.0, seed: 1011UL);
        _entityDestructionFx?.SpawnStrategicFacilityCollapse(
            "factory_hall", StrategicComponentStage.CatastrophicDestroyed,
            e + 34.0, n, gHall, 14.0, 10.0, 0.0, e - 24.0, n + 14.0, 1200.0, seed: 1012UL);
        _showcaseCamPos = _showcaseOrigin + new Vector3(4.0f, 32.0f, 124.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(4.0f, 20.0f, 0.0f);
        _showcaseCamFov = 55.0f;
    }

    private void SetupShowcaseForestBlast(double e, double n)
    {
        double gFor = _ground.HeightAt(e, n);
        EnqueueShowcase("sc-1000", e, n, gFor, ImpactMediumKind.ForestWoodland);
        _forests?.PushForestBlastWave(e, n, gFor, 550.0, 180.0, 1111UL);
        _forests?.RecordForestBlastScar(e, n, gFor, 550.0, seed: 1112UL);
        _entityDestructionFx?.SpawnForestBlastBurst(e, n, gFor, 28.0, 0.95f, seed: 1113UL);
        _showcaseCamPos = _showcaseOrigin + new Vector3(0.0f, 26.0f, 88.0f);
        _showcaseCamTarget = _showcaseOrigin + new Vector3(0.0f, 10.0f, -12.0f);
        _showcaseCamFov = 55.0f;
    }

    private void EnqueueShowcase(
        string storeId,
        double east,
        double north,
        double alt,
        ImpactMediumKind medium,
        bool buried = false,
        double? explicitAlt = null)
    {
        if (_detonationFx is null || !StoreCatalog.Catalogue.TryGetValue(storeId, out StoreDefinition? s))
        {
            return;
        }
        alt = explicitAlt ?? _ground.HeightAt(east, north);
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
