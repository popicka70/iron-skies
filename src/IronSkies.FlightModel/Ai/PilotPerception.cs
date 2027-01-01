using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>Optional line-of-sight test (clouds, terrain). Engine-free; the game supplies it.</summary>
public interface ILineOfSightQuery
{
    /// <summary>True when nothing opaque lies between the observer and
    /// <paramref name="observerPosition"/> + <paramref name="displacement"/>.</summary>
    bool IsClear(Vec3 observerPosition, Vec3 displacement);
}

/// <summary>
/// What a pilot believes about one contact. Vectors are relative to the observer, in the
/// observer's local ENU frame. <see cref="Known"/> false means the pilot has no idea where
/// the contact is; <see cref="Visible"/> false with <see cref="Known"/> true means a
/// remembered, dead-reckoned estimate.
/// </summary>
public readonly record struct PerceivedContact(
    bool Known,
    bool Visible,
    Vec3 RelativePosition,
    Vec3 RelativeVelocity,
    double SecondsSinceSeen);

/// <summary>Current visual capability from G physiology: <see cref="Acuity"/> scales spotting
/// (0 = blacked out), <see cref="FieldOfViewScale"/> narrows the view (tunnel vision).</summary>
public readonly record struct PilotVision(double Acuity, double FieldOfViewScale, double Blackout, double Redout);

/// <summary>
/// Human-like senses for an AI pilot (spec 0036 step 2): view limits and blind sectors,
/// range-dependent spotting, sun glare, optional cloud/terrain occlusion, memory with
/// dead reckoning, slowly wandering estimation errors, reaction delay and the same G
/// physiology as the player (<see cref="PilotGPhysiology"/>).
/// <para>
/// Deterministic: all randomness comes from a seeded <see cref="DeterministicRandom"/> that
/// advances by exactly 25 draws per <see cref="Update"/>, whatever the branch taken.
/// Zero allocation after construction.
/// </para>
/// </summary>
public sealed class PilotPerception
{
    /// <summary>The game's physics tick (240 Hz); sizes the reaction-delay buffer.</summary>
    public const double DefaultTickSeconds = 1.0 / 240.0;

    private const int NoiseChannels = 6;
    private const double MinAcuityToSee = 0.02;
    private const double TimeEpsilon = 1e-9;
    private const double VelocityNoiseFloorMs = 1.0;

    private readonly Snapshot[] _history;
    private readonly double[] _noise = new double[NoiseChannels];
    private DeterministicRandom _random;
    private readonly ulong _seed;
    private PilotGPhysiology _physiology;
    private double _noiseDt = double.NaN;
    private double _noiseRho;
    private double _noiseDrive;

    private int _head;
    private int _count;
    private double _time;
    private bool _known;
    private bool _inSight;
    private double _lastSeenTime;
    private Vec3 _estimatedPosition;
    private Vec3 _estimatedVelocity;

    /// <summary>Creates perception for one pilot.</summary>
    /// <param name="profile">Skill limits; <see cref="PerceptionProfile.Average"/> when null.</param>
    /// <param name="seed">Random seed; give every AI pilot its own.</param>
    /// <param name="tickSeconds">Expected update interval. Updating faster than this shortens the
    /// effective reaction delay (the buffer then holds less history).</param>
    public PilotPerception(PerceptionProfile? profile = null, ulong seed = 0x5EED_0036UL,
        double tickSeconds = DefaultTickSeconds)
    {
        Profile = profile ?? PerceptionProfile.Average;
        Profile.Validate();
        if (!double.IsFinite(tickSeconds) || tickSeconds <= 0.0 || tickSeconds > 0.5)
        {
            throw new ArgumentOutOfRangeException(nameof(tickSeconds), "Tick must be in (0, 0.5] s.");
        }

        _seed = seed;
        _random = new DeterministicRandom(seed);
        _history = new Snapshot[(int)(Profile.ReactionSeconds / tickSeconds) + 3];
    }

    /// <summary>The pilot's limits.</summary>
    public PerceptionProfile Profile { get; }

    /// <summary>What the pilot acts on: the belief from <see cref="PerceptionProfile.ReactionSeconds"/> ago.</summary>
    public PerceivedContact Contact { get; private set; }

    /// <summary>The pilot's undelayed belief this tick (diagnostics and tests).</summary>
    public PerceivedContact Current { get; private set; }

    /// <summary>Current visual capability.</summary>
    public PilotVision Vision { get; private set; } = new(1.0, 1.0, 0.0, 0.0);

    /// <summary>Positive-G retinal perfusion deficit in <c>[0, 1]</c>.</summary>
    public double PositiveDeficit => _physiology.PositiveDeficit;

    /// <summary>Negative-G capillary congestion in <c>[0, 1]</c>.</summary>
    public double NegativeCongestion => _physiology.NegativeCongestion;

    /// <summary>Forgets everything and restarts the random stream (new sortie).</summary>
    public void Reset()
    {
        _random = new DeterministicRandom(_seed);
        _physiology.Reset();
        System.Array.Clear(_noise);
        _head = 0;
        _count = 0;
        _time = 0.0;
        _known = false;
        _inSight = false;
        _lastSeenTime = 0.0;
        _estimatedPosition = Vec3.Zero;
        _estimatedVelocity = Vec3.Zero;
        Contact = default;
        Current = default;
        Vision = new PilotVision(1.0, 1.0, 0.0, 0.0);
    }

    /// <summary>Advances the senses by one tick.</summary>
    /// <param name="self">The observer's state (its own attitude is felt, not seen).</param>
    /// <param name="loadFactorG">Normal load factor Nz on the pilot (+1 in level flight).</param>
    /// <param name="targetDisplacement">True target position minus observer position, observer's ENU.</param>
    /// <param name="targetVelocity">True target velocity, observer's ENU.</param>
    /// <param name="dt">Tick length in seconds.</param>
    /// <param name="sunDirection">Unit vector toward the sun (ENU), or null for no glare.</param>
    /// <param name="lineOfSight">Cloud/terrain occlusion, or null for a clear sky.</param>
    public void Update(AircraftState self, double loadFactorG, Vec3 targetDisplacement,
        Vec3 targetVelocity, double dt, Vec3? sunDirection = null, ILineOfSightQuery? lineOfSight = null,
        bool pilotWounded = false, double pilotHealth01 = 1.0)
    {
        if (!double.IsFinite(dt) || dt <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(dt), "Tick duration must be positive.");
        }

        _time += dt;
        UpdateVision(loadFactorG, dt, pilotWounded, pilotHealth01);
        UpdateNoise(dt);
        double spotDraw = _random.NextDouble();

        double range = targetDisplacement.Length;
        bool geometricallyVisible = IsVisible(self, targetDisplacement, range, sunDirection, lineOfSight,
            out bool behindWingLine);

        if (!geometricallyVisible || !double.IsFinite(range))
        {
            _inSight = false;
        }
        else if (!_inSight && range <= Profile.MaxDetectionRangeM)
        {
            double falloff = range <= Profile.CertainDetectionRangeM
                ? 1.0
                : Profile.CertainDetectionRangeM * Profile.CertainDetectionRangeM / (range * range);
            double rate = Profile.DetectionRatePerSecond * Vision.Acuity * falloff
                * (behindWingLine ? Profile.RearHemisphereDetectionScale : 1.0)
                * (_known ? Profile.ReacquireDetectionScale : 1.0);
            double probability = 1.0 - DeterministicMath.Exp(-rate * dt);
            _inSight = spotDraw < probability;
        }

        if (_inSight)
        {
            _known = true;
            _lastSeenTime = _time;
            Estimate(self, targetDisplacement, targetVelocity, range);
        }
        else if (_known)
        {
            _estimatedPosition += _estimatedVelocity * dt;
            if (_time - _lastSeenTime > Profile.MemorySeconds)
            {
                _known = false;
            }
        }

        Current = _known
            ? new PerceivedContact(true, _inSight, _estimatedPosition, _estimatedVelocity, _time - _lastSeenTime)
            : default;
        Push(Current);
        Contact = Delayed();
    }

    private void UpdateVision(double loadFactorG, double dt, bool pilotWounded, double pilotHealth01)
    {
        double safeG = PilotGPhysiology.SanitizeG(
            PilotGPhysiology.SanitizeG(loadFactorG) - Profile.GToleranceOffsetG);
        double clampedHealth = double.IsFinite(pilotHealth01)
            ? DeterministicMath.Clamp(pilotHealth01, 0.0, 1.0)
            : 1.0;
        _physiology.Step(safeG, PilotGPhysiology.SanitizeStep(dt), pilotWounded, clampedHealth);

        // Same cascade as the player's overlay (PilotGVisionModel).
        double deficit = _physiology.PositiveDeficit;
        double blackout = PilotGPhysiology.SmoothStep(0.34, 0.98, deficit);
        double tunnel = PilotGPhysiology.SmoothStep(0.10, 0.88, deficit);
        double redout = _physiology.NegativeCongestion;
        double woundDim = pilotWounded && clampedHealth < 0.999
            ? DeterministicMath.Clamp((1.0 - clampedHealth) * 0.45, 0.0, 0.55)
            : 0.0;
        Vision = new PilotVision(
            Acuity: (1.0 - blackout) * (1.0 - 0.8 * redout) * (1.0 - woundDim),
            FieldOfViewScale: (1.0 - 0.85 * tunnel) * (1.0 - 0.35 * woundDim),
            Blackout: blackout,
            Redout: redout);
    }

    private void UpdateNoise(double dt)
    {
        // First-order Gauss–Markov per channel, unit variance; scaled where used.
        if (dt != _noiseDt)
        {
            _noiseDt = dt;
            _noiseRho = DeterministicMath.Exp(-dt / Profile.NoiseCorrelationSeconds);
            _noiseDrive = DeterministicMath.Sqrt(1.0 - _noiseRho * _noiseRho);
        }

        for (int i = 0; i < NoiseChannels; i++)
        {
            _noise[i] = _noiseRho * _noise[i] + _noiseDrive * Gaussian();
        }
    }

    private double Gaussian()
    {
        // Irwin–Hall (4 uniforms): mean 0, variance 1, no transcendental calls.
        double sum = _random.NextDouble() + _random.NextDouble() + _random.NextDouble() + _random.NextDouble();
        return (sum - 2.0) * 1.7320508075688772;
    }

    private bool IsVisible(AircraftState self, Vec3 displacement, double range, Vec3? sun,
        ILineOfSightQuery? lineOfSight, out bool behindWingLine)
    {
        behindWingLine = false;
        if (range > Profile.MaxTrackingRangeM || Vision.Acuity < MinAcuityToSee)
        {
            return false;
        }

        if (range < 1e-6)
        {
            return true;
        }

        Vec3 dirEnu = displacement / range;
        Vec3 body = self.Orientation.InverseRotate(dirEnu); // X forward, Y right, Z down
        behindWingLine = body.X < 0.0;

        double fromNose = DeterministicMath.Acos(DeterministicMath.Clamp(body.X, -1.0, 1.0));
        if (fromNose > DeterministicMath.Pi * Vision.FieldOfViewScale)
        {
            return false; // tunnel vision
        }

        if (DeterministicMath.Pi - fromNose < Profile.RearBlindHalfAngleRad)
        {
            return false; // tail, armour plate, headrest
        }

        double depression = DeterministicMath.Asin(DeterministicMath.Clamp(body.Z, -1.0, 1.0));
        if (depression > 0.0)
        {
            double horizontal = DeterministicMath.Sqrt(body.X * body.X + body.Y * body.Y);
            double lateral = body.X <= 0.0 || horizontal < 1e-9 ? 1.0 : DeterministicMath.Abs(body.Y) / horizontal;
            double limit = DeterministicMath.Lerp(Profile.DownwardLimitForwardRad, Profile.DownwardLimitSideRad, lateral);
            if (depression > limit)
            {
                return false; // nose and wings
            }
        }

        if (sun is { } s && Profile.SunGlareHalfAngleRad > 0.0)
        {
            double cos = DeterministicMath.Clamp(dirEnu.Dot(s.NormalizedOrZero()), -1.0, 1.0);
            if (DeterministicMath.Acos(cos) < Profile.SunGlareHalfAngleRad)
            {
                return false; // out of the sun
            }
        }

        return lineOfSight is null || lineOfSight.IsClear(self.Position, displacement);
    }

    private void Estimate(AircraftState self, Vec3 displacement, Vec3 targetVelocity, double range)
    {
        Vec3 relativeVelocity = targetVelocity - self.VelocityEnu;
        double velocitySigma = Profile.VelocityNoiseFraction * relativeVelocity.Length + VelocityNoiseFloorMs;
        _estimatedVelocity = relativeVelocity
            + new Vec3(_noise[3], _noise[4], _noise[5]) * velocitySigma;

        if (range < 1e-6)
        {
            _estimatedPosition = displacement;
            return;
        }

        Vec3 dir = displacement / range;
        Vec3 e1 = Vec3.Cross(dir, Vec3.UnitZ);
        e1 = e1.LengthSquared < 1e-12 ? Vec3.UnitX : e1.NormalizedOrZero();
        Vec3 e2 = Vec3.Cross(e1, dir);
        Vec3 perceivedDir = (dir + e1 * (_noise[0] * Profile.AngularNoiseRad)
            + e2 * (_noise[1] * Profile.AngularNoiseRad)).NormalizedOrZero();
        double perceivedRange = range * DeterministicMath.Max(0.2, 1.0 + _noise[2] * Profile.RangeNoiseFraction);
        _estimatedPosition = perceivedDir * perceivedRange;
    }

    private void Push(PerceivedContact contact)
    {
        _history[_head] = new Snapshot(_time, contact);
        _head = (_head + 1) % _history.Length;
        if (_count < _history.Length)
        {
            _count++;
        }
    }

    private PerceivedContact Delayed()
    {
        // Newest snapshot at least ReactionSeconds old. Snapshots are time-ordered and the
        // buffer holds just over the delay, so scanning from the oldest ends in ~2 steps.
        double cutoff = _time - Profile.ReactionSeconds + TimeEpsilon;
        int oldest = (_head - _count + _history.Length) % _history.Length;
        int found = -1;
        for (int i = 0; i < _count; i++)
        {
            int index = (oldest + i) % _history.Length;
            if (_history[index].Time > cutoff)
            {
                break;
            }

            found = index;
        }

        if (found < 0)
        {
            if (_count < _history.Length)
            {
                return default; // not yet perceived anything
            }

            found = oldest; // updating faster than the buffer was sized for
        }

        PerceivedContact c = _history[found].Contact;
        return c.Known ? c with { SecondsSinceSeen = c.SecondsSinceSeen + (_time - _history[found].Time) } : c;
    }

    private readonly record struct Snapshot(double Time, PerceivedContact Contact);
}
