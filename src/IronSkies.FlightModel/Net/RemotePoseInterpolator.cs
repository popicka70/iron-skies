using System.Runtime.CompilerServices;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Evaluated remote aircraft pose for rendering.</summary>
public readonly record struct RemotePose(
    Vec3 Position,
    Quat Orientation,
    double Rpm,
    double Flap,
    double Gear);

/// <summary>
/// Smooth, zero-allocation server-timeline pose interpolator and bounded turn-aware
/// dead-reckoner for 3–30 Hz tiered network updates (both flat ENU and WGS84 ECEF <c>--globe</c>).
/// <para>
/// Buffers incoming authoritative samples in an inline fixed ring ordered by server tick, tracks a
/// monotonic server-to-local playout clock with adaptive cadence and jitter headroom, filters
/// <c>0.5 m</c> wire-lattice stair-stepping within the feasible <c>±0.25 m</c> quantization cell,
/// interpolates via C1 cubic Hermite splines + shortest-arc SLERP, smoothly continues along the
/// aircraft's curved velocity vector across packet jitter/loss gaps, and decays any post-gap
/// residual exponentially so remote aircraft never stall, burst-surge, or snap.
/// </para>
/// </summary>
public struct RemotePoseInterpolator
{
    public const double ServerTickRateHz = 30.0;
    public const double MinIntervalSeconds = 1.0 / ServerTickRateHz;
    public const double MaxIntervalSeconds = 0.6;
    public const double ReentrySnapGapSeconds = 1.5;
    public const double TeleportSnapDistanceMeters = 2_000.0;

    public const double MinJitterMarginSeconds = 0.024;
    public const double MaxJitterMarginSeconds = 0.140;
    public const double FullExtrapolationSeconds = 0.25;
    public const double MaxExtrapolationSeconds = 0.55;
    public const double ErrorDecayTauSeconds = 0.12;
    public const double MaxClockSlewRate = 0.08;
    public const double QuantizationHalfStepMeters = 0.25;

    private const int BufferCapacity = 16;
    private const int BufferMask = BufferCapacity - 1;
    private const double MinVelocityWindowSeconds = 0.14;
    private const double MinTangentWindowSeconds = 0.10;
    private const double HighRateMaxWindowSpanSeconds = 0.145;
    private const double HighRateMaxStepSeconds = 0.075;
    private const double MaxClockErrorBeforeRebaseSeconds = 0.75;
    private const double MaxExtrapolationOrientSeconds = 0.25;
    private const double MaxExtrapolationAngularRateRadPerSec = 2.5;
    private const double MaxExtrapolationTurnArcRad = 0.75;

    private struct Sample
    {
        public uint ServerTick;
        public double ServerTime;
        public Vec3 Position;
        public Quat Orientation;
        public double Rpm;
        public double Flap;
        public double Gear;
    }

    [InlineArray(BufferCapacity)]
    private struct SampleRing
    {
        private Sample _element0;
    }

    private SampleRing _samples;
    private int _head;
    private int _count;

    private uint _lastServerTick;
    private double _lastPushLocalTime;
    private double _estimatedClockOffset;
    private double _measuredCadence;
    private double _measuredJitter;

    private double _anchorLocalTime;
    private double _anchorServerTime;
    private double _clockRateAdjust;
    private double _slewDuration;
    private double _segmentDuration;

    private Vec3 _estimatedVelocity;
    private Vec3 _estimatedBodyRates;
    private bool _hasVelocity;

    private Vec3 _errPos;
    private Quat _errOrient;
    private double _errStartTime;
    private bool _hasError;

    public readonly bool HasSample => _count > 0;
    public readonly uint LastServerTick => _lastServerTick;
    public readonly double SegmentDuration => _segmentDuration;
    public readonly double PlayoutDelaySeconds => _segmentDuration;
    public readonly Vec3 EstimatedVelocity => _estimatedVelocity;
    public readonly Vec3 EstimatedBodyRates => _estimatedBodyRates;

    public readonly bool IsInterpolating(double nowSeconds)
    {
        if (_count < 2)
        {
            return false;
        }

        double renderTime = ComputeRenderServerTime(nowSeconds);
        double oldest = GetSample(0).ServerTime;
        double newest = GetSample(_count - 1).ServerTime;
        return renderTime > oldest && renderTime < newest;
    }

    public readonly bool IsExtrapolating(double nowSeconds)
    {
        if (_count < 2 || !_hasVelocity)
        {
            return false;
        }

        double renderTime = ComputeRenderServerTime(nowSeconds);
        double newest = GetSample(_count - 1).ServerTime;
        ComputeExtrapolationBounds(out _, out double maxDt);
        return renderTime > newest && renderTime < newest + maxDt;
    }

    public void Reset()
    {
        _head = 0;
        _count = 0;
        _lastServerTick = 0;
        _lastPushLocalTime = 0.0;
        _estimatedClockOffset = 0.0;
        _measuredCadence = MinIntervalSeconds;
        _measuredJitter = 0.0;
        _anchorLocalTime = 0.0;
        _anchorServerTime = 0.0;
        _clockRateAdjust = 0.0;
        _slewDuration = 0.0;
        _segmentDuration = MinIntervalSeconds;
        _estimatedVelocity = Vec3.Zero;
        _estimatedBodyRates = Vec3.Zero;
        _hasVelocity = false;
        _errPos = Vec3.Zero;
        _errOrient = Quat.Identity;
        _errStartTime = 0.0;
        _hasError = false;
    }

    /// <summary>
    /// Pushes an authoritative sample at <paramref name="serverTick"/> received at
    /// <paramref name="nowSeconds"/>. Zero heap allocations.
    /// </summary>
    public void PushSample(uint serverTick, double nowSeconds, NetPlayerState state)
    {
        if (_count == 0)
        {
            SnapTo(serverTick, nowSeconds, state);
            return;
        }

        if (serverTick <= _lastServerTick)
        {
            return;
        }

        double elapsed = DeterministicMath.Max(0.0, nowSeconds - _lastPushLocalTime);
        double tickDt = (serverTick - _lastServerTick) * MinIntervalSeconds;
        Sample prevNewest = GetSample(_count - 1);
        Vec3 delta = state.Position - prevNewest.Position;
        if (elapsed > ReentrySnapGapSeconds
            || tickDt > ReentrySnapGapSeconds
            || delta.LengthSquared > TeleportSnapDistanceMeters * TeleportSnapDistanceMeters)
        {
            SnapTo(serverTick, nowSeconds, state);
            return;
        }

        RemotePose before = Evaluate(nowSeconds);
        double curRenderServerTime = ComputeRenderServerTime(nowSeconds);
        int prevCount = _count;
        double prevServerTime = prevNewest.ServerTime;

        double sampleServerTime = serverTick * MinIntervalSeconds;
        AppendSample(new Sample
        {
            ServerTick = serverTick,
            ServerTime = sampleServerTime,
            Position = state.Position,
            Orientation = state.Orientation.Normalized(),
            Rpm = state.Rpm,
            Flap = state.Flap,
            Gear = state.Gear,
        });
        _lastServerTick = serverTick;
        _lastPushLocalTime = nowSeconds;

        // Track the minimum-delay envelope of (serverTime - localTime) so bursty/delayed arrivals
        // never pull the server clock backward, while sustained clock drift relaxes smoothly.
        double rawOffset = sampleServerTime - nowSeconds;
        double jitterSample = 0.0;
        if (rawOffset >= _estimatedClockOffset)
        {
            _estimatedClockOffset = rawOffset;
        }
        else
        {
            jitterSample = DeterministicMath.Clamp(_estimatedClockOffset - rawOffset, 0.0, 0.25);
            double relaxAlpha = DeterministicMath.Clamp(elapsed * 0.5, 0.0, 0.15);
            _estimatedClockOffset += (rawOffset - _estimatedClockOffset) * relaxAlpha;
        }

        double clampedTickDt = DeterministicMath.Clamp(tickDt, MinIntervalSeconds, MaxIntervalSeconds);
        if (prevCount == 1)
        {
            _measuredCadence = clampedTickDt;
            _measuredJitter = 0.0;
        }
        else
        {
            // Fast response on tier promotion (shorter interval); smooth rise on longer interval
            // so a single dropped Tier-0 packet does not balloon playout delay.
            double cadenceAlpha = clampedTickDt < _measuredCadence ? 0.50 : 0.25;
            _measuredCadence += (clampedTickDt - _measuredCadence) * cadenceAlpha;

            double jitterAlpha = jitterSample > _measuredJitter ? 0.35 : 0.05;
            _measuredJitter += (jitterSample - _measuredJitter) * jitterAlpha;
        }

        double jitterMargin = DeterministicMath.Clamp(
            MinJitterMarginSeconds + 1.5 * _measuredJitter,
            MinJitterMarginSeconds,
            MaxJitterMarginSeconds);
        double targetPlayoutDelay = _measuredCadence + jitterMargin;
        _segmentDuration = targetPlayoutDelay;

        if (prevCount == 1)
        {
            // Second sample establishes the peer's cadence: begin gliding smoothly from S0 -> S1
            // at exact 1.0x speed so there is no start hitch or early slowdown.
            _anchorLocalTime = nowSeconds;
            _anchorServerTime = prevServerTime;
            _clockRateAdjust = 0.0;
            _slewDuration = 0.0;
        }
        else
        {
            double oldestServerTime = GetSample(0).ServerTime;
            double targetServerTime = DeterministicMath.Clamp(
                nowSeconds + _estimatedClockOffset - targetPlayoutDelay,
                oldestServerTime,
                sampleServerTime);
            double timeError = targetServerTime - curRenderServerTime;

            if (DeterministicMath.Abs(timeError) > MaxClockErrorBeforeRebaseSeconds)
            {
                _anchorLocalTime = nowSeconds;
                _anchorServerTime = targetServerTime;
                _clockRateAdjust = 0.0;
                _slewDuration = 0.0;
            }
            else if (DeterministicMath.Abs(timeError) > 0.002)
            {
                _anchorLocalTime = nowSeconds;
                _anchorServerTime = curRenderServerTime;
                double desiredRate = DeterministicMath.Clamp(
                    timeError / 0.45, -MaxClockSlewRate, MaxClockSlewRate);
                _clockRateAdjust = desiredRate;
                _slewDuration = DeterministicMath.Clamp(
                    DeterministicMath.Abs(timeError / desiredRate), 0.0, 2.5);
            }
            else
            {
                _anchorLocalTime = nowSeconds;
                _anchorServerTime = curRenderServerTime;
                _clockRateAdjust = 0.0;
                _slewDuration = 0.0;
            }
        }

        UpdateVelocityEstimate(state.Velocity, state.AngularVelocity);

        // Preserve exact C0 continuity across packet arrival, tier shifts, and post-extrapolation
        // recovery by smoothly bleeding any residual pose delta over ErrorDecayTauSeconds.
        RemotePose afterRaw = EvaluateRaw(nowSeconds);
        Vec3 posErr = before.Position - afterRaw.Position;
        Quat oriErr = (afterRaw.Orientation.Conjugate() * before.Orientation).Normalized();
        if (oriErr.W < 0.0)
        {
            oriErr = new Quat(-oriErr.X, -oriErr.Y, -oriErr.Z, -oriErr.W);
        }

        if (posErr.LengthSquared > 1e-10 || oriErr.W < 0.9999999)
        {
            _errPos = posErr;
            _errOrient = oriErr;
            _errStartTime = nowSeconds;
            _hasError = true;
        }
        else
        {
            _errPos = Vec3.Zero;
            _errOrient = Quat.Identity;
            _hasError = false;
        }
    }

    /// <summary>Evaluates the smooth remote pose at <paramref name="nowSeconds"/>. Zero allocations.</summary>
    public readonly RemotePose Evaluate(double nowSeconds)
    {
        if (_count == 0)
        {
            return new RemotePose(Vec3.Zero, Quat.Identity, 0.0, 0.0, 0.0);
        }

        RemotePose raw = EvaluateRaw(nowSeconds);
        if (!_hasError)
        {
            return raw;
        }

        double errDt = DeterministicMath.Max(0.0, nowSeconds - _errStartTime);
        double decay = DeterministicMath.Exp(-errDt / ErrorDecayTauSeconds);
        if (decay < 1e-4)
        {
            return raw;
        }

        Vec3 pos = raw.Position + _errPos * decay;
        Quat ori = (raw.Orientation * RenderPoseModel.Slerp(Quat.Identity, _errOrient, decay)).Normalized();
        return new RemotePose(pos, ori, raw.Rpm, raw.Flap, raw.Gear);
    }

    private readonly RemotePose EvaluateRaw(double nowSeconds)
    {
        if (_count == 1)
        {
            Sample only = GetSample(0);
            if (_hasVelocity && _estimatedVelocity.LengthSquared > 1e-4)
            {
                double extraDt = DeterministicMath.Max(0.0, nowSeconds - _anchorLocalTime);
                return ExtrapolateFrom(in only, only.Position, extraDt);
            }

            return new RemotePose(only.Position, only.Orientation, only.Rpm, only.Flap, only.Gear);
        }

        double renderTime = ComputeRenderServerTime(nowSeconds);
        Sample oldest = GetSample(0);
        if (renderTime <= oldest.ServerTime)
        {
            return new RemotePose(oldest.Position, oldest.Orientation, oldest.Rpm, oldest.Flap, oldest.Gear);
        }

        Sample newest = GetSample(_count - 1);
        if (renderTime >= newest.ServerTime)
        {
            Vec3 newestPos = GetSmoothedPosition(_count - 1);
            return ExtrapolateFrom(in newest, newestPos, renderTime - newest.ServerTime);
        }

        // Locate bracketing pair [a, a + 1] inside the chronological ring (<= 16 entries).
        int a = 0;
        for (int i = _count - 2; i >= 0; i--)
        {
            if (GetSample(i).ServerTime <= renderTime)
            {
                a = i;
                break;
            }
        }

        int b = a + 1;
        Sample sa = GetSample(a);
        Sample sb = GetSample(b);
        double segDt = sb.ServerTime - sa.ServerTime;
        double u = segDt > 1e-9
            ? DeterministicMath.Clamp((renderTime - sa.ServerTime) / segDt, 0.0, 1.0)
            : 1.0;

        Vec3 pA = GetSmoothedPosition(a);
        Vec3 pB = GetSmoothedPosition(b);
        Vec3 segDelta = pB - pA;

        Vec3 pos;
        if (_count == 2 || segDt <= 1e-9)
        {
            pos = pA + segDelta * u;
        }
        else
        {
            Vec3 chordVel = segDelta / segDt;
            double chordSpeedSq = chordVel.LengthSquared;
            if (chordSpeedSq < 0.04)
            {
                // Stationary / parked aircraft: exact linear blend with zero Hermite wobble.
                pos = pA + segDelta * u;
            }
            else
            {
                double chordSpeed = DeterministicMath.Sqrt(chordSpeedSq);
                Vec3 vA = ClampTangentForSegment(EstimateSampleTangent(a), chordVel, chordSpeed);
                Vec3 vB = ClampTangentForSegment(EstimateSampleTangent(b), chordVel, chordSpeed);

                // Difference-form cubic Hermite keeps full double precision in WGS84 ECEF (~6.37e6 m).
                double u2 = u * u;
                double u3 = u2 * u;
                double h01 = 3.0 * u2 - 2.0 * u3;
                double h10 = u3 - 2.0 * u2 + u;
                double h11 = u3 - u2;
                pos = pA + segDelta * h01 + vA * (segDt * h10) + vB * (segDt * h11);
            }
        }

        return new RemotePose(
            pos,
            RenderPoseModel.Slerp(sa.Orientation, sb.Orientation, u),
            DeterministicMath.Lerp(sa.Rpm, sb.Rpm, u),
            DeterministicMath.Lerp(sa.Flap, sb.Flap, u),
            DeterministicMath.Lerp(sa.Gear, sb.Gear, u));
    }

    private readonly RemotePose ExtrapolateFrom(in Sample newest, Vec3 basePosition, double extraDt)
    {
        if (extraDt <= 1e-9 || !_hasVelocity || _estimatedVelocity.LengthSquared < 1e-6)
        {
            return new RemotePose(basePosition, newest.Orientation, newest.Rpm, newest.Flap, newest.Gear);
        }

        ComputeExtrapolationBounds(out double fullDt, out double maxDt);

        double effDt;
        if (extraDt <= fullDt)
        {
            effDt = extraDt;
        }
        else if (extraDt < maxDt)
        {
            double ramp = maxDt - fullDt;
            double w = (extraDt - fullDt) / ramp;
            effDt = fullDt + ramp * (w - 0.5 * w * w);
        }
        else
        {
            effDt = fullDt + 0.5 * (maxDt - fullDt);
        }

        Vec3 clampedOmegaBody = ClampMagnitude(_estimatedBodyRates, MaxExtrapolationAngularRateRadPerSec);
        Vec3 omegaWorld = newest.Orientation.Rotate(clampedOmegaBody);
        double omegaMag = omegaWorld.Length;
        Vec3 disp;
        if (omegaMag > 1e-4)
        {
            double turnAngle = DeterministicMath.Min(omegaMag * effDt, MaxExtrapolationTurnArcRad);
            Vec3 axis = omegaWorld / omegaMag;
            Quat halfArc = Quat.FromAxisAngle(axis, 0.5 * turnAngle);
            double chordFactor = 2.0 * DeterministicMath.Sin(0.5 * turnAngle) / turnAngle;
            disp = halfArc.Rotate(_estimatedVelocity) * (effDt * chordFactor);
        }
        else
        {
            disp = _estimatedVelocity * effDt;
        }

        double orientDt = DeterministicMath.Min(effDt, MaxExtrapolationOrientSeconds);
        Quat ori = Quat.Integrate(newest.Orientation, clampedOmegaBody, orientDt);
        return new RemotePose(basePosition + disp, ori, newest.Rpm, newest.Flap, newest.Gear);
    }

    private readonly void ComputeExtrapolationBounds(out double fullDt, out double maxDt)
    {
        double turnRate = _estimatedBodyRates.Length;
        double turnScale = turnRate > 0.8
            ? DeterministicMath.Clamp(0.8 / turnRate, 0.25, 1.0)
            : 1.0;
        fullDt = FullExtrapolationSeconds * turnScale;
        maxDt = MaxExtrapolationSeconds * turnScale;
    }

    private readonly double ComputeRenderServerTime(double nowSeconds)
    {
        double elapsed = DeterministicMath.Max(0.0, nowSeconds - _anchorLocalTime);
        double slewElapsed = DeterministicMath.Min(elapsed, _slewDuration);
        return _anchorServerTime + elapsed + _clockRateAdjust * slewElapsed;
    }

    /// <summary>
    /// Removes <c>0.5 m</c> wire-lattice stair-stepping at high update rates (Tier 0, 30 Hz) by
    /// fitting a local linear trend across up to 5 nearby samples (including one-sided fits at the
    /// newest endpoint) and projecting strictly within the feasible <c>±0.25 m</c> quantization
    /// cell. Exact zero bias on straight motion; bypassed at lower rates (Tier 1/2) where step
    /// size dwarfs lattice error.
    /// </summary>
    private readonly Vec3 GetSmoothedPosition(int logicalIdx)
    {
        Sample center = GetSample(logicalIdx);
        if (_count < 3)
        {
            return center.Position;
        }

        double tCenter = center.ServerTime;
        Vec3 pCenter = center.Position;

        int lo = logicalIdx;
        int hi = logicalIdx;
        // Expand symmetrically up to 5 high-rate samples (<= 0.145 s total span, <= 0.075 s/step).
        for (int expand = 0; expand < 4 && (hi - lo + 1) < 5; expand++)
        {
            bool canLeft = lo > 0
                && (GetSample(lo).ServerTime - GetSample(lo - 1).ServerTime) <= HighRateMaxStepSeconds
                && (GetSample(hi).ServerTime - GetSample(lo - 1).ServerTime) <= HighRateMaxWindowSpanSeconds;
            bool canRight = hi < _count - 1
                && (GetSample(hi + 1).ServerTime - GetSample(hi).ServerTime) <= HighRateMaxStepSeconds
                && (GetSample(hi + 1).ServerTime - GetSample(lo).ServerTime) <= HighRateMaxWindowSpanSeconds;

            if (!canLeft && !canRight)
            {
                break;
            }

            if (canLeft && canRight)
            {
                // Prefer balancing left/right around logicalIdx.
                if ((logicalIdx - lo) <= (hi - logicalIdx))
                {
                    lo--;
                }
                else
                {
                    hi++;
                }
            }
            else if (canLeft)
            {
                lo--;
            }
            else
            {
                hi++;
            }
        }

        int n = hi - lo + 1;
        if (n < 3)
        {
            return pCenter;
        }

        double sumT = 0.0;
        double sumT2 = 0.0;
        Vec3 sumP = Vec3.Zero;
        Vec3 sumTP = Vec3.Zero;
        for (int k = lo; k <= hi; k++)
        {
            Sample sk = GetSample(k);
            double dt = sk.ServerTime - tCenter;
            Vec3 dp = sk.Position - pCenter;
            sumT += dt;
            sumT2 += dt * dt;
            sumP += dp;
            sumTP += dp * dt;
        }

        double denom = n * sumT2 - sumT * sumT;
        if (denom < 1e-12)
        {
            return pCenter;
        }

        Vec3 fitDelta = (sumP * sumT2 - sumTP * sumT) / denom;
        return new Vec3(
            pCenter.X + DeterministicMath.Clamp(fitDelta.X, -QuantizationHalfStepMeters, QuantizationHalfStepMeters),
            pCenter.Y + DeterministicMath.Clamp(fitDelta.Y, -QuantizationHalfStepMeters, QuantizationHalfStepMeters),
            pCenter.Z + DeterministicMath.Clamp(fitDelta.Z, -QuantizationHalfStepMeters, QuantizationHalfStepMeters));
    }

    private readonly Vec3 EstimateSampleTangent(int logicalIdx)
    {
        if (logicalIdx == _count - 1 && _hasVelocity)
        {
            return _estimatedVelocity;
        }

        double tI = GetSample(logicalIdx).ServerTime;
        Vec3 pI = GetSmoothedPosition(logicalIdx);

        int lo = logicalIdx;
        while (lo > 0 && (tI - GetSample(lo).ServerTime) < MinTangentWindowSeconds)
        {
            lo--;
        }

        int hi = logicalIdx;
        while (hi < _count - 1 && (GetSample(hi).ServerTime - tI) < MinTangentWindowSeconds)
        {
            hi++;
        }

        if (lo < logicalIdx && hi > logicalIdx)
        {
            double dt1 = tI - GetSample(lo).ServerTime;
            double dt2 = GetSample(hi).ServerTime - tI;
            Vec3 v1 = (pI - GetSmoothedPosition(lo)) / dt1;
            Vec3 v2 = (GetSmoothedPosition(hi) - pI) / dt2;
            return (v1 * dt2 + v2 * dt1) / (dt1 + dt2);
        }

        if (hi > logicalIdx)
        {
            double dt = GetSample(hi).ServerTime - tI;
            return (GetSmoothedPosition(hi) - pI) / dt;
        }

        if (lo < logicalIdx)
        {
            double dt = tI - GetSample(lo).ServerTime;
            return (pI - GetSmoothedPosition(lo)) / dt;
        }

        return Vec3.Zero;
    }

    private void UpdateVelocityEstimate(Vec3 wireVelocity, Vec3 wireAngularVelocity)
    {
        if (wireVelocity.LengthSquared > 1e-4)
        {
            _estimatedVelocity = wireVelocity;
            _estimatedBodyRates = wireAngularVelocity;
            _hasVelocity = true;
            return;
        }

        if (_count < 2)
        {
            _estimatedVelocity = Vec3.Zero;
            _estimatedBodyRates = Vec3.Zero;
            _hasVelocity = false;
            return;
        }

        int endIdx = _count - 1;
        Sample end = GetSample(endIdx);

        int startIdx = endIdx - 1;
        while (startIdx > 0 && (end.ServerTime - GetSample(startIdx).ServerTime) < MinVelocityWindowSeconds)
        {
            startIdx--;
        }

        Sample start = GetSample(startIdx);
        double dt = end.ServerTime - start.ServerTime;
        if (dt <= 1e-9)
        {
            return;
        }

        Vec3 pStart = GetSmoothedPosition(startIdx);
        Vec3 pEnd = GetSmoothedPosition(endIdx);
        Vec3 avgVel = (pEnd - pStart) / dt;

        Quat relBody = (start.Orientation.Conjugate() * end.Orientation).Normalized();
        Vec3 omegaBody = QuatToRotationVector(relBody) / dt;

        // Rotate chord velocity from interval midpoint to endpoint by half the interval's world
        // rotation so curved turns exit along their true tangent instead of shooting sideways.
        Vec3 exitVel = avgVel;
        if (avgVel.LengthSquared > 25.0)
        {
            Quat relWorld = (end.Orientation * start.Orientation.Conjugate()).Normalized();
            if (relWorld.W < 0.0)
            {
                relWorld = new Quat(-relWorld.X, -relWorld.Y, -relWorld.Z, -relWorld.W);
            }

            double turnAngle = 2.0 * DeterministicMath.Acos(DeterministicMath.Clamp(relWorld.W, -1.0, 1.0));
            if (turnAngle > 1e-4 && turnAngle <= DeterministicMath.HalfPi + 0.25)
            {
                Quat halfTurn = RenderPoseModel.Slerp(Quat.Identity, relWorld, 0.5);
                exitVel = halfTurn.Rotate(avgVel);
            }
        }

        _estimatedVelocity = exitVel;
        _estimatedBodyRates = omegaBody;
        _hasVelocity = true;
    }

    private void SnapTo(uint serverTick, double nowSeconds, NetPlayerState state)
    {
        double serverTime = serverTick * MinIntervalSeconds;
        _head = 0;
        _count = 1;
        _samples[0] = new Sample
        {
            ServerTick = serverTick,
            ServerTime = serverTime,
            Position = state.Position,
            Orientation = state.Orientation.Normalized(),
            Rpm = state.Rpm,
            Flap = state.Flap,
            Gear = state.Gear,
        };

        _lastServerTick = serverTick;
        _lastPushLocalTime = nowSeconds;
        _estimatedClockOffset = serverTime - nowSeconds;
        _measuredCadence = MinIntervalSeconds;
        _measuredJitter = 0.0;
        _anchorLocalTime = nowSeconds;
        _anchorServerTime = serverTime;
        _clockRateAdjust = 0.0;
        _slewDuration = 0.0;
        _segmentDuration = MinIntervalSeconds;

        _errPos = Vec3.Zero;
        _errOrient = Quat.Identity;
        _errStartTime = nowSeconds;
        _hasError = false;

        if (state.Velocity.LengthSquared > 1e-4)
        {
            _estimatedVelocity = state.Velocity;
            _estimatedBodyRates = state.AngularVelocity;
            _hasVelocity = true;
        }
        else
        {
            _estimatedVelocity = Vec3.Zero;
            _estimatedBodyRates = Vec3.Zero;
            _hasVelocity = false;
        }
    }

    private void AppendSample(in Sample sample)
    {
        if (_count < BufferCapacity)
        {
            int idx = (_head + _count) & BufferMask;
            _samples[idx] = sample;
            _count++;
        }
        else
        {
            _samples[_head] = sample;
            _head = (_head + 1) & BufferMask;
        }
    }

    private readonly Sample GetSample(int logicalIdx) =>
        _samples[(_head + logicalIdx) & BufferMask];

    private static Vec3 ClampTangentForSegment(Vec3 tangent, Vec3 chordVel, double chordSpeed)
    {
        double maxSpeed = chordSpeed * 1.5;
        double magSq = tangent.LengthSquared;
        if (magSq > maxSpeed * maxSpeed)
        {
            tangent *= maxSpeed / DeterministicMath.Sqrt(magSq);
        }

        if (tangent.Dot(chordVel) < 0.0)
        {
            return chordVel;
        }

        return tangent;
    }

    private static Vec3 QuatToRotationVector(Quat q)
    {
        if (q.W < 0.0)
        {
            q = new Quat(-q.X, -q.Y, -q.Z, -q.W);
        }

        double sinHalfSq = q.X * q.X + q.Y * q.Y + q.Z * q.Z;
        if (sinHalfSq <= 1e-12)
        {
            return new Vec3(q.X * 2.0, q.Y * 2.0, q.Z * 2.0);
        }

        double sinHalf = DeterministicMath.Sqrt(sinHalfSq);
        double angle = 2.0 * DeterministicMath.Atan2(sinHalf, q.W);
        double scale = angle / sinHalf;
        return new Vec3(q.X * scale, q.Y * scale, q.Z * scale);
    }

    private static Vec3 ClampMagnitude(Vec3 v, double maxMag)
    {
        double magSq = v.LengthSquared;
        if (magSq <= maxMag * maxMag)
        {
            return v;
        }

        return v * (maxMag / DeterministicMath.Sqrt(magSq));
    }
}
