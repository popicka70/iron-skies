using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class DetonationAudioSynthTests
{
    [Fact]
    public void SpeedOfSoundDelay_MatchesDistanceOver343()
    {
        var synth = new DetonationAudioSynth();
        var evt = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.65);

        double delay = synth.Trigger(in evt, in profile, new Vec3(686.0, 0.0, 0.0), Vec3.UnitX);
        Assert.InRange(delay, 1.98, 2.02);

        // Before arrival (~1.9 s) output is strictly silent.
        float peakEarly = 0.0f;
        for (int i = 0; i < (int)(DetonationAudioSynth.Rate * 1.9); i++)
        {
            synth.Next(out float l, out float r);
            peakEarly = System.Math.Max(peakEarly, System.Math.Max(System.Math.Abs(l), System.Math.Abs(r)));
        }
        Assert.Equal(0.0f, peakEarly);

        // Immediately after arrival (2.0..2.5 s) output is non-zero, finite, and panned right.
        float sumL = 0.0f, sumR = 0.0f;
        for (int i = 0; i < (int)(DetonationAudioSynth.Rate * 0.5); i++)
        {
            synth.Next(out float l, out float r);
            Assert.True(float.IsFinite(l) && float.IsFinite(r));
            sumL += l * l;
            sumR += r * r;
        }
        Assert.True(sumR > 0.01f);
        Assert.True(sumR > sumL * 4.0f, "Expected sound panned strongly to the right");
    }

    [Fact]
    public void Next_AllocatesZeroBytesAndTerminatesCleanly()
    {
        var synth = new DetonationAudioSynth();
        var evt = new DetonationEvent(Vec3.Zero, 22.0, 204.0, WarheadClass.MediumCapacity, ExplosiveFillerKind.Amatol, ImpactMediumKind.Water);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.8);
        synth.Trigger(in evt, in profile, new Vec3(50.0, 0.0, 0.0), Vec3.UnitX);
        synth.Next(out _, out _);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < DetonationAudioSynth.Rate * 6; i++)
        {
            synth.Next(out float l, out float r);
            Assert.True(System.Math.Abs(l) <= 1.0f && System.Math.Abs(r) <= 1.0f);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, after - before);
        Assert.False(synth.IsActive);
    }

    [Fact]
    public void FarEventBeyondMaxRange_IsCulled()
    {
        var synth = new DetonationAudioSynth();
        var evt = new DetonationEvent(Vec3.Zero, 15.0, 68.0);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.65);
        double delay = synth.Trigger(in evt, in profile, new Vec3(15_000.0, 0.0, 0.0), Vec3.UnitX);
        Assert.True(delay < 0.0);
        Assert.False(synth.IsActive);
    }
}
