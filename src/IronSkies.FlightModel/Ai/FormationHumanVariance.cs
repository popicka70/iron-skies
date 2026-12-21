using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Seeded, zero-allocation human imperfection layer for AI formation wingmen (ADR-0031 / Spec 0067).
/// Adds skill-scaled reaction lag (0.15–0.45 s), low-frequency station breathing (±2–6 m),
/// and gentle wake-turbulence step bias for trailing aircraft.
/// </summary>
public sealed class FormationHumanVariance
{
    public const double MinReactionLagSeconds = 0.15;
    public const double MaxReactionLagSeconds = 0.45;
    public const double MinBreathingMeters = 2.0;
    public const double MaxBreathingMeters = 6.0;

    // Supports up to 0.45 s delay at 240 Hz (108 samples) with safety margin.
    private const int RingCapacity = 128;

    private readonly int _memberCount;
    private readonly double[] _reactionLagSeconds;
    private readonly double[] _breathingAmplitudeM;
    private readonly double[] _phaseRight;
    private readonly double[] _phaseBack;
    private readonly double[] _phaseDown;
    private readonly double[] _freqRight;
    private readonly double[] _freqBack;
    private readonly double[] _freqDown;
    private readonly Controls[] _delayRing;
    private readonly int[] _ringHead;
    private readonly int[] _ringCount;
    private readonly int[] _delaySamples;
    private double _elapsedSeconds;

    public FormationHumanVariance(
        int memberCount,
        ulong seed,
        AiSkillTier skillTier = AiSkillTier.Average,
        double tickRateHz = 240.0)
    {
        if (memberCount <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(memberCount));
        }

        if (!double.IsFinite(tickRateHz) || tickRateHz <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(tickRateHz));
        }

        _memberCount = memberCount;
        _reactionLagSeconds = new double[memberCount];
        _breathingAmplitudeM = new double[memberCount];
        _phaseRight = new double[memberCount];
        _phaseBack = new double[memberCount];
        _phaseDown = new double[memberCount];
        _freqRight = new double[memberCount];
        _freqBack = new double[memberCount];
        _freqDown = new double[memberCount];
        _delayRing = new Controls[memberCount * RingCapacity];
        _ringHead = new int[memberCount];
        _ringCount = new int[memberCount];
        _delaySamples = new int[memberCount];

        var rng = new DeterministicRandom(seed ^ 0x51A7_B0A7_F02E_1337UL);
        (double lagMin, double lagMax, double ampBase) = skillTier switch
        {
            AiSkillTier.Veteran => (0.15, 0.22, 2.0),
            AiSkillTier.Novice => (0.36, 0.45, 6.0),
            _ => (0.24, 0.34, 4.0),
        };

        for (int i = 0; i < memberCount; i++)
        {
            double lag = lagMin + rng.NextDouble() * (lagMax - lagMin);
            lag = DeterministicMath.Clamp(lag, MinReactionLagSeconds, MaxReactionLagSeconds);
            _reactionLagSeconds[i] = lag;
            int samples = (int)DeterministicMath.Floor(lag * tickRateHz + 0.5);
            _delaySamples[i] = samples < 1 ? 1 : (samples > RingCapacity - 1 ? RingCapacity - 1 : samples);

            double ampJitter = 0.85 + rng.NextDouble() * 0.30;
            _breathingAmplitudeM[i] = DeterministicMath.Clamp(
                ampBase * ampJitter, MinBreathingMeters, MaxBreathingMeters);

            _phaseRight[i] = rng.NextDouble() * DeterministicMath.TwoPi;
            _phaseBack[i] = rng.NextDouble() * DeterministicMath.TwoPi;
            _phaseDown[i] = rng.NextDouble() * DeterministicMath.TwoPi;
            // Low-frequency human drift periods ~10..28 seconds.
            _freqRight[i] = 0.22 + rng.NextDouble() * 0.30;
            _freqBack[i] = 0.18 + rng.NextDouble() * 0.25;
            _freqDown[i] = 0.25 + rng.NextDouble() * 0.32;
        }
    }

    public int MemberCount => _memberCount;

    public double ReactionLagFor(int memberIndex) => _reactionLagSeconds[memberIndex];

    public double BreathingAmplitudeFor(int memberIndex) => _breathingAmplitudeM[memberIndex];

    public void Advance(double dt)
    {
        if (dt > 0.0 && double.IsFinite(dt))
        {
            _elapsedSeconds += dt;
        }
    }

    /// <summary>
    /// Returns the smooth low-frequency station-breathing offset (metres) for a member.
    /// Leader slot zero returns zero offset.
    /// </summary>
    public FormationSlot SampleBreathingOffset(int memberIndex, bool isLeader)
    {
        if (isLeader || (uint)memberIndex >= (uint)_memberCount)
        {
            return default;
        }

        double amp = _breathingAmplitudeM[memberIndex];
        double r = amp * DeterministicMath.Sin(_elapsedSeconds * _freqRight[memberIndex] + _phaseRight[memberIndex]);
        double b = amp * 0.8 * DeterministicMath.Sin(_elapsedSeconds * _freqBack[memberIndex] + _phaseBack[memberIndex]);
        double d = amp * 0.5 * DeterministicMath.Sin(_elapsedSeconds * _freqDown[memberIndex] + _phaseDown[memberIndex]);
        return new FormationSlot(r, b, d);
    }

    /// <summary>
    /// Computes gentle wake-turbulence step bias for trailing aircraft positioned behind
    /// another slot inside its slipstream cone. Keeps trailing aircraft cleanly offset.
    /// </summary>
    public static FormationSlot ComputeWakeStepBias(
        int memberIndex,
        ReadOnlySpan<FormationSlot> baseSlots,
        ReadOnlySpan<bool> active,
        double wingSpanMeters)
    {
        if ((uint)memberIndex >= (uint)baseSlots.Length || wingSpanMeters <= 0.0)
        {
            return default;
        }

        FormationSlot self = baseSlots[memberIndex];
        double wakeHalfWidth = wingSpanMeters * 1.1;
        double wakeHalfHeight = wingSpanMeters * 0.35;
        double downBias = 0.0;
        double rightBias = 0.0;

        for (int other = 0; other < baseSlots.Length; other++)
        {
            if (other == memberIndex || (uint)other >= (uint)active.Length || !active[other])
            {
                continue;
            }

            FormationSlot lead = baseSlots[other];
            double behind = self.BackMeters - lead.BackMeters;
            if (behind <= 10.0 || behind > wingSpanMeters * 18.0)
            {
                continue;
            }

            double dRight = self.RightMeters - lead.RightMeters;
            double dDown = self.DownMeters - lead.DownMeters;
            if (DeterministicMath.Abs(dRight) <= wakeHalfWidth
                && DeterministicMath.Abs(dDown) <= wakeHalfHeight)
            {
                double proximity = 1.0 - behind / (wingSpanMeters * 18.0);
                // Step slightly below the wake core (positive DownMeters) with gentle lateral bias.
                downBias += wingSpanMeters * 0.25 * (0.5 + 0.5 * proximity);
                double sideSign = dRight >= 0.0 ? 1.0 : -1.0;
                rightBias += sideSign * wingSpanMeters * 0.12 * (0.5 + 0.5 * proximity);
            }
        }

        return new FormationSlot(rightBias, 0.0, downBias);
    }

    /// <summary>
    /// Buffers raw pilot controls in the member's seeded reaction-lag ring queue and returns
    /// the delayed command. Zero heap allocations.
    /// </summary>
    public Controls ApplyReactionLag(int memberIndex, Controls commanded)
    {
        if ((uint)memberIndex >= (uint)_memberCount)
        {
            return commanded;
        }

        int baseIndex = memberIndex * RingCapacity;
        int head = _ringHead[memberIndex];
        _delayRing[baseIndex + head] = commanded;
        _ringHead[memberIndex] = (head + 1) & (RingCapacity - 1);

        int count = _ringCount[memberIndex];
        int delay = _delaySamples[memberIndex];
        if (count < RingCapacity)
        {
            count++;
            _ringCount[memberIndex] = count;
        }

        if (count <= delay)
        {
            // Seed early ticks cleanly from the oldest available command.
            return _delayRing[baseIndex];
        }

        int readIndex = (head - delay) & (RingCapacity - 1);
        return _delayRing[baseIndex + readIndex];
    }

    public void ResetMember(int memberIndex)
    {
        if ((uint)memberIndex >= (uint)_memberCount)
        {
            return;
        }

        _ringHead[memberIndex] = 0;
        _ringCount[memberIndex] = 0;
    }
}
