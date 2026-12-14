using System;
using IronSkies.FlightModel.Control;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0038 L8: the automatic frame-rate limit on synthetic frame-time timelines (160 Hz, VSync on).</summary>
public class AutoFrameCapModelTests
{
    private const double Refresh = 159.98;

    [Theory]
    [InlineData(1, 160)]
    [InlineData(2, 80)]
    [InlineData(3, 53)]
    [InlineData(4, 40)]
    [InlineData(0, 0)]
    public void DivisorCapsRoundLikeTheFixedSettings(int divisor, int fps)
    {
        Assert.Equal(fps, AutoFrameCapModel.CapForDivisor(Refresh, divisor));
        if (divisor is >= 1 and <= 3)
        {
            FrameRateCapSetting fixedCap = divisor switch
            {
                1 => FrameRateCapSetting.Refresh,
                2 => FrameRateCapSetting.HalfRefresh,
                _ => FrameRateCapSetting.ThirdRefresh,
            };
            Assert.Equal(DisplayPacingModel.ResolveCapFps(fixedCap, Refresh), fps);
        }
    }

    [Fact]
    public void HoldingTheRefreshRateChangesNothing()
    {
        var game = new SimulatedGame(Refresh);
        game.Run(_ => 4.9, 60.0); // Sofia High: 4.9 ms of GPU work, VSync holds 160 fps
        Assert.Equal(0, game.Model.CapFps);
        Assert.Equal(0, game.Model.Changes);
    }

    [Fact]
    public void NearTheRefreshRateChangesNothing()
    {
        var game = new SimulatedGame(Refresh);
        game.Run(_ => 6.3, 60.0); // ~150 fps: a few repeated refreshes are better than halving to 80
        Assert.Equal(0, game.Model.CapFps);
        Assert.Equal(0, game.Model.Changes);
    }

    [Fact]
    public void SteadyHighOverLondonSettlesOnHalfRefreshOnce()
    {
        var game = new SimulatedGame(Refresh);
        game.Run(_ => 7.05, 60.0); // London High: ~130 fps uncapped
        Assert.Equal(80, game.Model.CapFps);
        Assert.Equal(2, game.Model.Divisor);
        Assert.Equal(1, game.Model.Changes);
        Assert.InRange(game.FirstChangeSeconds, 5.0, 6.5);
    }

    [Fact]
    public void SteadyUltraOverLondonSettlesOnThirdRefresh()
    {
        var game = new SimulatedGame(Refresh);
        game.Run(_ => 17.3, 60.0); // London Ultra: ~55 fps uncapped (mean interval ~18 ms)
        Assert.Equal(53, game.Model.CapFps);
        Assert.Equal(1, game.Model.Changes);
    }

    [Fact]
    public void StormThatArrivesStepsDownToUncappedQuicklyAndStays()
    {
        var game = new SimulatedGame(Refresh);
        // Ultra: clear sky for 20 s (53 fps cap), then the storm (GPU 24 ms, 40 fps would be the next
        // divisor but is below the 45 fps floor), for 40 s.
        game.Run(t => t < 20.0 ? 17.3 : 24.0, 60.0);
        Assert.Equal(0, game.Model.CapFps);
        Assert.Equal(2, game.Model.Changes);
        Assert.Equal(AutoFrameCapReason.Missed, game.Model.Reason);
        Assert.InRange(game.LastChangeSeconds, 21.0, 23.5);
    }

    [Fact]
    public void CityThatPassesStepsDownThenUpSlowly()
    {
        var game = new SimulatedGame(Refresh);
        // High: open country holds 160 (GPU 4.9 ms), a city for 30 s (GPU 7.1 ms, 130 fps), open again.
        game.Run(t => t is >= 10.0 and < 40.0 ? 7.1 : 4.0, 90.0);
        Assert.Equal(0, game.Model.CapFps);
        Assert.Equal(2, game.Model.Changes);
        Assert.Equal(AutoFrameCapReason.Headroom, game.Model.Reason);
        Assert.True(game.MinChangeGapSeconds >= 10.0, $"gap {game.MinChangeGapSeconds:F1} s");
    }

    [Fact]
    public void SingleHitchDoesNotStep()
    {
        var game = new SimulatedGame(Refresh);
        game.Run(_ => 7.05, 20.0);
        Assert.Equal(80, game.Model.CapFps);
        game.Hitch(100.0); // one 100 ms frame (GC / streaming)
        game.Run(_ => 7.05, 20.0);
        Assert.Equal(80, game.Model.CapFps);
        Assert.Equal(1, game.Model.Changes);
    }

    [Fact]
    public void LongStallRestartsUncappedAndSettlesAgain()
    {
        var game = new SimulatedGame(Refresh);
        game.Run(_ => 7.05, 10.0);
        Assert.Equal(80, game.Model.CapFps);
        game.Hitch(600.0); // spawn hand-off / respawn
        Assert.Equal(0, game.Model.CapFps);
        Assert.Equal(AutoFrameCapReason.Reset, game.Model.Reason);
        game.Run(_ => 7.05, 10.0);
        Assert.Equal(80, game.Model.CapFps);
    }

    [Fact]
    public void MissedDivisorIsNotPickedAgainWhileBlocked()
    {
        var game = new SimulatedGame(Refresh);
        // Ultra at the edge: 53 fps holds, then a heavier stretch misses it, then the load returns to the
        // edge. The missed divisor stays blocked for 30 s instead of oscillating.
        game.Run(t => t < 15.0 ? 17.3 : t < 25.0 ? 20.0 : 17.3, 40.0);
        Assert.Equal(2, game.Model.Changes);
        Assert.Equal(0, game.Model.CapFps);
        game.Run(_ => 17.3, 20.0);
        Assert.Equal(53, game.Model.CapFps); // block expired (30 s after the miss at ~17 s)
        Assert.InRange(game.LastChangeSeconds, 46.0, 52.0);
        Assert.Equal(3, game.Model.Changes);
    }

    [Fact]
    public void InactiveOrUnknownRefreshNeverCaps()
    {
        var model = new AutoFrameCapModel();
        model.Configure(Refresh, true, active: false); // fullscreen (variable refresh) or setting not auto
        for (int i = 0; i < 6000; i++)
        {
            Assert.False(model.Push(7.7, 7.05));
        }

        Assert.Equal(0, model.CapFps);
        model.Configure(0.0, true, active: true);
        for (int i = 0; i < 6000; i++)
        {
            Assert.False(model.Push(7.7, 7.05));
        }

        Assert.Equal(0, model.CapFps);
    }

    [Fact]
    public void VsyncOffMayCapAtTheRefreshRateItself()
    {
        var model = new AutoFrameCapModel();
        model.Configure(Refresh, vsyncPacesRefresh: false, active: true);
        for (int i = 0; i < 190 * 10; i++)
        {
            model.Push(5.2, 4.9); // Sofia High, VSync off: 190 fps
        }

        Assert.Equal(160, model.CapFps);
        Assert.Equal(1, model.Divisor);
    }

    /// <summary>
    /// A game whose frame takes max(GPU work, cap period), with VSync holding at most the refresh rate and
    /// a CPU-side spread of ±1 ms around the mean; the GPU time it reports under a cap is the work itself.
    /// </summary>
    private sealed class SimulatedGame
    {
        private readonly double _refreshMs;
        private readonly Random _rng = new(11);
        private double _t;
        private double _lastChange = double.NaN;
        private int _sign = 1;

        public SimulatedGame(double refreshHz)
        {
            _refreshMs = 1000.0 / refreshHz;
            Model.Configure(refreshHz, true, true);
        }

        public AutoFrameCapModel Model { get; } = new();
        public double FirstChangeSeconds { get; private set; } = double.NaN;
        public double LastChangeSeconds { get; private set; } = double.NaN;
        public double MinChangeGapSeconds { get; private set; } = double.PositiveInfinity;

        public void Run(Func<double, double> gpuWorkMs, double seconds)
        {
            double end = _t + seconds;
            while (_t < end)
            {
                double work = gpuWorkMs(_t);
                // Uncapped GPU-bound frames alternate around the work (+5 % present overhead, as measured).
                double floor = Model.CapFps > 0 ? 1000.0 / Model.CapFps : _refreshMs;
                double mean = System.Math.Max(work * 1.05, floor);
                double jitter = _rng.NextDouble() * (Model.CapFps > 0 && work * 1.05 < floor ? 0.8 : 2.0);
                _sign = -_sign;
                Push(mean + _sign * jitter, work);
            }
        }

        public void Hitch(double ms) => Push(ms, ms);

        private void Push(double interval, double gpu)
        {
            _t += interval / 1000.0;
            if (Model.Push(interval, gpu))
            {
                if (double.IsNaN(FirstChangeSeconds))
                {
                    FirstChangeSeconds = _t;
                }

                if (!double.IsNaN(_lastChange))
                {
                    MinChangeGapSeconds = System.Math.Min(MinChangeGapSeconds, _t - _lastChange);
                }

                _lastChange = _t;
                LastChangeSeconds = _t;
            }
        }
    }
}
