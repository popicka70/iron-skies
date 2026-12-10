using System;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class SortieDebriefTests
{
    private static SortieFrameInput MakeFrame(
        double dt = 1.0 / 60.0,
        double groundSpeedMs = 120.0,
        double iasMs = 115.0,
        double altitudeM = 1500.0,
        double loadFactorG = 1.0,
        double verticalSpeedMs = 0.0,
        bool onGround = false,
        bool airframeLost = false,
        bool missionComplete = false,
        int fighters = 0,
        int bombers = 0,
        int targets = 0,
        int roundsFired = 0,
        int roundsHit = 0,
        int ordnanceReleased = 0) => new(
            DeltaSeconds: dt,
            GroundSpeedMs: groundSpeedMs,
            IndicatedAirspeedMs: iasMs,
            AltitudeMeters: altitudeM,
            LoadFactorG: loadFactorG,
            VerticalSpeedMs: verticalSpeedMs,
            OnGround: onGround,
            AirframeLost: airframeLost,
            MissionComplete: missionComplete,
            EnemyFightersDowned: fighters,
            BombersDowned: bombers,
            StrikeTargetsDestroyed: targets,
            RoundsFired: roundsFired,
            RoundsHit: roundsHit,
            OrdnanceReleased: ordnanceReleased);

    [Fact]
    public void FreshModel_HasCleanZeroInitialSnapshot()
    {
        var model = new SortieDebriefModel();
        SortieDebriefSnapshot snap = model.Evaluate();

        Assert.Equal(0.0, snap.DurationSeconds);
        Assert.Equal(0, snap.DurationMinutes);
        Assert.Equal(0, snap.DurationRemainderSeconds);
        Assert.Equal(0.0, snap.DistanceKm);
        Assert.Equal(0.0, snap.PeakIasKmh);
        Assert.Equal(0.0, snap.PeakIasKt);
        Assert.Equal(0.0, snap.PeakAltitudeM);
        Assert.Equal(0.0, snap.PeakPositiveG);
        Assert.Equal(0.0, snap.PeakNegativeG);
        Assert.Equal(0, snap.EnemyFightersDowned);
        Assert.Equal(0, snap.BombersDowned);
        Assert.Equal(0, snap.StrikeTargetsDestroyed);
        Assert.Equal(0, snap.TotalKills);
        Assert.Equal(0, snap.RoundsFired);
        Assert.Equal(0, snap.RoundsHit);
        Assert.Equal(0.0, snap.HitAccuracyPercent);
        Assert.Equal(0, snap.OrdnanceReleased);
        Assert.False(snap.HasTouchdown);
        Assert.Equal(0.0, snap.TouchdownSinkRateMs);
        Assert.Equal(TouchdownGrade.None, snap.TouchdownGrade);
        Assert.Equal(SortieOutcome.Airborne, snap.Outcome);
    }

    [Fact]
    public void PeakEnvelopeAndDistanceTracking_AreExact()
    {
        var model = new SortieDebriefModel();

        // 10 s at 100 m/s = 1.0 km, IAS 100 m/s (360 km/h), alt 1200 m, +2.5 G
        model.Step(MakeFrame(dt: 10.0, groundSpeedMs: 100.0, iasMs: 100.0, altitudeM: 1200.0, loadFactorG: 2.5));
        // 5 s dive at 200 m/s = +1.0 km, peak IAS 175 m/s (630 km/h), alt 4200 m, +6.2 G
        model.Step(MakeFrame(dt: 5.0, groundSpeedMs: 200.0, iasMs: 175.0, altitudeM: 4200.0, loadFactorG: 6.2));
        // 15 s push-over at 150 m/s = +2.25 km, lower IAS/alt, negative -1.8 G
        model.Step(MakeFrame(dt: 15.0, groundSpeedMs: 150.0, iasMs: 110.0, altitudeM: 2100.0, loadFactorG: -1.8));
        // 35 s cruise at 100 m/s = +3.5 km, +1.0 G
        model.Step(MakeFrame(dt: 35.0, groundSpeedMs: 100.0, iasMs: 95.0, altitudeM: 1800.0, loadFactorG: 1.0));

        SortieDebriefSnapshot snap = model.Evaluate();

        Assert.Equal(65.0, snap.DurationSeconds, precision: 6);
        Assert.Equal(1, snap.DurationMinutes);
        Assert.Equal(5, snap.DurationRemainderSeconds);
        Assert.Equal(7.75, snap.DistanceKm, precision: 6);
        Assert.Equal(175.0 * SortieDebriefModel.KmhPerMs, snap.PeakIasKmh, precision: 6);
        Assert.Equal(175.0 * SortieDebriefModel.KnotsPerMs, snap.PeakIasKt, precision: 6);
        Assert.Equal(4200.0, snap.PeakAltitudeM, precision: 6);
        Assert.Equal(6.2, snap.PeakPositiveG, precision: 6);
        Assert.Equal(-1.8, snap.PeakNegativeG, precision: 6);
        Assert.Equal(SortieOutcome.Airborne, snap.Outcome);

        Span<char> buf = stackalloc char[8];
        int len = SortieDebriefModel.FormatDuration(snap.DurationSeconds, buf);
        Assert.Equal("01:05", new string(buf[..len]));
    }

    [Fact]
    public void CombatTallyAndSafeAccuracyMath_HandleZeroAndOverrunSafely()
    {
        Assert.Equal(0.0, SortieDebriefModel.ComputeHitAccuracyPercent(0, 0));
        Assert.Equal(0.0, SortieDebriefModel.ComputeHitAccuracyPercent(0, 12));
        Assert.Equal(0.0, SortieDebriefModel.ComputeHitAccuracyPercent(-5, 10));
        Assert.Equal(0.0, SortieDebriefModel.ComputeHitAccuracyPercent(100, -3));
        Assert.Equal(25.0, SortieDebriefModel.ComputeHitAccuracyPercent(400, 100), precision: 6);
        Assert.Equal(100.0, SortieDebriefModel.ComputeHitAccuracyPercent(50, 75), precision: 6);

        var model = new SortieDebriefModel();
        model.Step(MakeFrame(fighters: 0, bombers: 0, targets: 0, roundsFired: 0, roundsHit: 0, ordnanceReleased: 0));
        Assert.Equal(0.0, model.Evaluate().HitAccuracyPercent);

        model.Step(MakeFrame(fighters: 2, bombers: 1, targets: 3, roundsFired: 250, roundsHit: 75, ordnanceReleased: 2));
        SortieDebriefSnapshot snap = model.Evaluate();

        Assert.Equal(2, snap.EnemyFightersDowned);
        Assert.Equal(1, snap.BombersDowned);
        Assert.Equal(3, snap.StrikeTargetsDestroyed);
        Assert.Equal(6, snap.TotalKills);
        Assert.Equal(250, snap.RoundsFired);
        Assert.Equal(75, snap.RoundsHit);
        Assert.Equal(30.0, snap.HitAccuracyPercent, precision: 6);
        Assert.Equal(2, snap.OrdnanceReleased);
    }

    [Theory]
    [InlineData(0.0, TouchdownGrade.Smooth)]
    [InlineData(0.9, TouchdownGrade.Smooth)]
    [InlineData(1.79, TouchdownGrade.Smooth)]
    [InlineData(1.8, TouchdownGrade.Firm)]
    [InlineData(2.5, TouchdownGrade.Firm)]
    [InlineData(3.2, TouchdownGrade.Firm)]
    [InlineData(3.21, TouchdownGrade.Hard)]
    [InlineData(7.5, TouchdownGrade.Hard)]
    [InlineData(double.NaN, TouchdownGrade.None)]
    [InlineData(double.PositiveInfinity, TouchdownGrade.None)]
    public void GradeTouchdown_MatchesExactThresholds(double sinkMs, TouchdownGrade expected)
    {
        Assert.Equal(expected, SortieDebriefModel.GradeTouchdown(sinkMs));
    }

    [Fact]
    public void TouchdownDetection_IgnoresInitialGroundRollAndGradesPostFlightLanding()
    {
        var model = new SortieDebriefModel();

        // Starting on runway before liftoff must NOT register a touchdown or Landed outcome.
        model.Step(MakeFrame(dt: 1.0, onGround: true, verticalSpeedMs: 0.0));
        model.Step(MakeFrame(dt: 1.0, onGround: true, verticalSpeedMs: -0.2));
        SortieDebriefSnapshot beforeTakeoff = model.Evaluate();
        Assert.False(beforeTakeoff.HasTouchdown);
        Assert.Equal(TouchdownGrade.None, beforeTakeoff.TouchdownGrade);
        Assert.Equal(SortieOutcome.Airborne, beforeTakeoff.Outcome);

        // Liftoff and flight, then smooth approach at -1.2 m/s sink.
        model.Step(MakeFrame(dt: 5.0, onGround: false, altitudeM: 600.0, verticalSpeedMs: 5.0));
        model.Step(MakeFrame(dt: 2.0, onGround: false, altitudeM: 5.0, verticalSpeedMs: -1.2));

        // Wheel contact (even if gear reaction zeros Z velocity on contact frame, airborne sink is captured).
        model.Step(MakeFrame(dt: 0.5, onGround: true, altitudeM: 1.0, verticalSpeedMs: 0.0));
        SortieDebriefSnapshot landed = model.Evaluate();
        Assert.True(landed.HasTouchdown);
        Assert.Equal(1.2, landed.TouchdownSinkRateMs, precision: 6);
        Assert.Equal(TouchdownGrade.Smooth, landed.TouchdownGrade);
        Assert.Equal(SortieOutcome.Landed, landed.Outcome);

        // Touch-and-go followed by a firm landing (2.6 m/s).
        model.Step(MakeFrame(dt: 2.0, onGround: false, altitudeM: 80.0, verticalSpeedMs: -2.6));
        model.Step(MakeFrame(dt: 0.5, onGround: true, altitudeM: 1.0, verticalSpeedMs: -2.6));
        SortieDebriefSnapshot firm = model.Evaluate();
        Assert.Equal(2.6, firm.TouchdownSinkRateMs, precision: 6);
        Assert.Equal(TouchdownGrade.Firm, firm.TouchdownGrade);

        // Touch-and-go followed by a hard landing (4.1 m/s).
        model.Step(MakeFrame(dt: 2.0, onGround: false, altitudeM: 80.0, verticalSpeedMs: -4.1));
        model.Step(MakeFrame(dt: 0.5, onGround: true, altitudeM: 1.0, verticalSpeedMs: -3.5));
        SortieDebriefSnapshot hard = model.Evaluate();
        Assert.Equal(4.1, hard.TouchdownSinkRateMs, precision: 6);
        Assert.Equal(TouchdownGrade.Hard, hard.TouchdownGrade);
    }

    [Fact]
    public void OutcomePriority_MissionAccomplishedAndAirframeLost()
    {
        var model = new SortieDebriefModel();
        model.Step(MakeFrame(dt: 10.0, onGround: false, missionComplete: true));
        Assert.Equal(SortieOutcome.MissionAccomplished, model.Evaluate().Outcome);

        // Airframe loss takes precedence and freezes duration/distance accumulation.
        model.Step(MakeFrame(dt: 5.0, groundSpeedMs: 120.0, onGround: true, airframeLost: true, missionComplete: true));
        SortieDebriefSnapshot atLoss = model.Evaluate();
        Assert.Equal(SortieOutcome.AirframeLost, atLoss.Outcome);
        double durationAtLoss = atLoss.DurationSeconds;
        double distAtLoss = atLoss.DistanceKm;

        model.Step(MakeFrame(dt: 30.0, groundSpeedMs: 120.0, onGround: true, airframeLost: true));
        SortieDebriefSnapshot afterLoss = model.Evaluate();
        Assert.Equal(SortieOutcome.AirframeLost, afterLoss.Outcome);
        Assert.Equal(durationAtLoss, afterLoss.DurationSeconds, precision: 6);
        Assert.Equal(distAtLoss, afterLoss.DistanceKm, precision: 6);
    }

    [Fact]
    public void NonFiniteInputs_AreSanitizedWithoutPoisoningState()
    {
        var model = new SortieDebriefModel();

        model.Step(MakeFrame(
            dt: double.NaN,
            groundSpeedMs: double.PositiveInfinity,
            iasMs: double.NegativeInfinity,
            altitudeM: double.NaN,
            loadFactorG: double.NaN,
            verticalSpeedMs: double.NaN,
            fighters: -3,
            bombers: -1,
            targets: -2,
            roundsFired: -10,
            roundsHit: -4,
            ordnanceReleased: -2));

        SortieDebriefSnapshot clean = model.Evaluate();
        Assert.Equal(0.0, clean.DurationSeconds);
        Assert.Equal(0.0, clean.DistanceKm);
        Assert.Equal(0.0, clean.PeakIasKmh);
        Assert.Equal(0.0, clean.PeakAltitudeM);
        Assert.Equal(0.0, clean.PeakPositiveG);
        Assert.Equal(0.0, clean.PeakNegativeG);
        Assert.Equal(0, clean.EnemyFightersDowned);
        Assert.Equal(0, clean.RoundsFired);
        Assert.Equal(0.0, clean.HitAccuracyPercent);

        // Valid flight followed by NaN/Infinity burst must preserve valid peaks.
        model.Step(MakeFrame(dt: 10.0, groundSpeedMs: 100.0, iasMs: 130.0, altitudeM: 2500.0, loadFactorG: 4.5));
        model.Step(MakeFrame(
            dt: double.PositiveInfinity,
            groundSpeedMs: double.NaN,
            iasMs: double.NaN,
            altitudeM: double.NegativeInfinity,
            loadFactorG: double.PositiveInfinity,
            verticalSpeedMs: double.NegativeInfinity));

        SortieDebriefSnapshot afterPoison = model.Evaluate();
        Assert.True(double.IsFinite(afterPoison.DurationSeconds));
        Assert.True(double.IsFinite(afterPoison.DistanceKm));
        Assert.True(double.IsFinite(afterPoison.PeakIasKmh));
        Assert.True(double.IsFinite(afterPoison.PeakAltitudeM));
        Assert.True(double.IsFinite(afterPoison.PeakPositiveG));
        Assert.True(double.IsFinite(afterPoison.PeakNegativeG));
        Assert.Equal(10.0, afterPoison.DurationSeconds, precision: 6);
        Assert.Equal(1.0, afterPoison.DistanceKm, precision: 6);
        Assert.Equal(130.0 * SortieDebriefModel.KmhPerMs, afterPoison.PeakIasKmh, precision: 6);
        Assert.Equal(2500.0, afterPoison.PeakAltitudeM, precision: 6);
        Assert.Equal(4.5, afterPoison.PeakPositiveG, precision: 6);
    }

    [Fact]
    public void Reset_RestoresBitIdenticalFreshState()
    {
        var model = new SortieDebriefModel();
        model.Step(MakeFrame(dt: 40.0, groundSpeedMs: 140.0, iasMs: 150.0, altitudeM: 3200.0,
            loadFactorG: 5.1, verticalSpeedMs: -2.0, onGround: false, fighters: 2, roundsFired: 100, roundsHit: 40));
        model.Step(MakeFrame(dt: 1.0, onGround: true, verticalSpeedMs: -2.0, missionComplete: true));

        Assert.True(model.Evaluate().HasTouchdown);
        Assert.Equal(SortieOutcome.MissionAccomplished, model.Evaluate().Outcome);

        model.Reset();
        SortieDebriefSnapshot resetSnap = model.Evaluate();
        SortieDebriefSnapshot freshSnap = new SortieDebriefModel().Evaluate();
        Assert.Equal(freshSnap, resetSnap);
    }

    [Fact]
    public void RepeatedIdenticalRuns_AreBitDeterministic()
    {
        static SortieDebriefSnapshot RunSortie()
        {
            var model = new SortieDebriefModel();
            for (int i = 0; i < 600; i++)
            {
                bool onGround = i < 30 || i >= 570;
                double vs = i == 569 ? -1.45 : (onGround ? 0.0 : 2.5);
                double g = 1.0 + (i % 90 == 0 ? 4.2 : (i % 137 == 0 ? -2.1 : 0.0));
                model.Step(MakeFrame(
                    dt: 1.0 / 60.0,
                    groundSpeedMs: onGround ? 20.0 : 145.0,
                    iasMs: onGround ? 20.0 : 140.0 + (i % 25),
                    altitudeM: onGround ? 45.0 : 1200.0 + i * 2.0,
                    loadFactorG: g,
                    verticalSpeedMs: vs,
                    onGround: onGround,
                    missionComplete: i >= 550,
                    fighters: i >= 200 ? 2 : 0,
                    bombers: i >= 350 ? 1 : 0,
                    targets: i >= 450 ? 1 : 0,
                    roundsFired: i >= 180 ? 310 : 0,
                    roundsHit: i >= 180 ? 84 : 0,
                    ordnanceReleased: i >= 420 ? 2 : 0));
            }

            return model.Evaluate();
        }

        SortieDebriefSnapshot runA = RunSortie();
        SortieDebriefSnapshot runB = RunSortie();
        Assert.Equal(runA, runB);
    }

    [Fact]
    public void PerFrameTrackingAndSnapshotEvaluation_AllocateZeroBytes()
    {
        var model = new SortieDebriefModel();
        SortieFrameInput input = MakeFrame(
            dt: 1.0 / 60.0,
            groundSpeedMs: 135.0,
            iasMs: 130.0,
            altitudeM: 2100.0,
            loadFactorG: 2.2,
            verticalSpeedMs: -0.5,
            onGround: false,
            fighters: 1,
            roundsFired: 120,
            roundsHit: 36,
            ordnanceReleased: 1);
        Span<char> durBuf = stackalloc char[8];

        // Warm up JIT.
        for (int i = 0; i < 64; i++)
        {
            model.Step(in input);
            SortieDebriefSnapshot warm = model.Evaluate();
            _ = SortieDebriefModel.FormatDuration(warm.DurationSeconds, durBuf);
        }

        model.Reset();

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<char> localBuf = stackalloc char[8];
            for (int i = 0; i < 1_000; i++)
            {
                model.Step(in input);
                SortieDebriefSnapshot snap = model.Evaluate();
                _ = SortieDebriefModel.FormatDuration(snap.DurationSeconds, localBuf);
            }
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void DemoModeParsingAndSnapshots_AreValidAndDeterministic()
    {
        Assert.Equal(SortieDebriefDemoMode.Combat, SortieDebriefModel.ParseDemoMode("combat"));
        Assert.Equal(SortieDebriefDemoMode.Landing, SortieDebriefModel.ParseDemoMode("landing"));
        Assert.Equal(SortieDebriefDemoMode.CzechLocale, SortieDebriefModel.ParseDemoMode("cs-locale"));
        Assert.Equal(SortieDebriefDemoMode.None, SortieDebriefModel.ParseDemoMode(null));
        Assert.Equal(SortieDebriefDemoMode.None, SortieDebriefModel.ParseDemoMode("unknown"));

        Assert.Equal("cs", SortieDebriefModel.DemoLocaleOverride(SortieDebriefDemoMode.CzechLocale));
        Assert.Null(SortieDebriefModel.DemoLocaleOverride(SortieDebriefDemoMode.Combat));

        SortieDebriefSnapshot combat = SortieDebriefModel.CreateDemoSnapshot(SortieDebriefDemoMode.Combat);
        Assert.Equal(SortieOutcome.MissionAccomplished, combat.Outcome);
        Assert.True(combat.TotalKills > 0);
        Assert.True(combat.HitAccuracyPercent > 0.0 && combat.HitAccuracyPercent <= 100.0);

        SortieDebriefSnapshot landing = SortieDebriefModel.CreateDemoSnapshot(SortieDebriefDemoMode.Landing);
        Assert.Equal(SortieOutcome.Landed, landing.Outcome);
        Assert.Equal(TouchdownGrade.Smooth, landing.TouchdownGrade);
        Assert.Equal(0.0, landing.HitAccuracyPercent);
    }

    [Fact]
    public void AllDebriefAndPauseMenuLocaleKeys_ExistAcrossAllFiveLanguages()
    {
        string localeDir = System.IO.Path.Combine(AppContext.BaseDirectory, "locale");
        IronSkies.FlightModel.Control.LocalizationCatalog catalog =
            IronSkies.FlightModel.Control.LocalizationCatalog.LoadFromSources(
                new[] { IronSkies.FlightModel.Control.LocalizationSource.FromDirectory(localeDir) });

        Assert.False(catalog.HasErrors);
        Assert.Empty(catalog.Diagnostics);

        string[] debriefKeys =
        {
            "pause.sortie_debrief",
            "debrief.header_stamp",
            "debrief.title",
            "debrief.aircraft_line",
            "debrief.section.flight",
            "debrief.section.combat",
            "debrief.section.landing",
            "debrief.metric.duration",
            "debrief.metric.distance",
            "debrief.metric.peak_ias",
            "debrief.metric.peak_altitude",
            "debrief.metric.peak_g",
            "debrief.metric.fighters_downed",
            "debrief.metric.bombers_downed",
            "debrief.metric.strike_targets",
            "debrief.metric.gunnery",
            "debrief.metric.accuracy",
            "debrief.metric.ordnance",
            "debrief.metric.touchdown_grade",
            "debrief.metric.touchdown_sink",
            "debrief.unit.km",
            "debrief.unit.ias",
            "debrief.unit.meters",
            "debrief.unit.g_range",
            "debrief.unit.hits_fired",
            "debrief.unit.percent",
            "debrief.unit.sink_ms",
            "debrief.unit.na",
            "debrief.touchdown.none",
            "debrief.touchdown.smooth",
            "debrief.touchdown.firm",
            "debrief.touchdown.hard",
            "debrief.outcome.airborne",
            "debrief.outcome.landed",
            "debrief.outcome.mission_accomplished",
            "debrief.outcome.airframe_lost",
            "debrief.close",
            "debrief.hint",
        };

        foreach (string code in new[] { "cs", "de", "fr", "pl", "en" })
        {
            Assert.True(catalog.SetLanguage(code));
            Assert.Equal(code, catalog.ActiveLanguage);
            foreach (string key in debriefKeys)
            {
                Assert.True(catalog.ContainsKey(key), $"Missing '{key}' in '{code}'");
                string value = catalog.Translate(key);
                Assert.False(string.IsNullOrWhiteSpace(value), $"Blank '{key}' in '{code}'");
                Assert.NotEqual(key, value);
            }

            foreach (SortieOutcome outcome in Enum.GetValues<SortieOutcome>())
            {
                string k = SortieDebriefModel.OutcomeLocaleKey(outcome);
                Assert.NotEqual(k, catalog.Translate(k));
            }

            foreach (TouchdownGrade grade in Enum.GetValues<TouchdownGrade>())
            {
                string k = SortieDebriefModel.TouchdownGradeLocaleKey(grade);
                Assert.NotEqual(k, catalog.Translate(k));
            }
        }
    }
}
