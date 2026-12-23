using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxActiveShockwaves = 16;
    public const int MaxRecentEpicenters = 16;

    /// <summary>Live expanding Friedlander/Sedov–Taylor blast front (Spec 0088 Phase 1 Step 6, 0 B).</summary>
    public struct ActiveShockwave
    {
        public bool Active;
        public uint SequenceId;
        public double WorldPosE;
        public double WorldPosN;
        public double WorldPosY;
        public Vector3 RenderOriginPos;
        public double SpawnTimeSec;
        public double ElapsedSec;
        public double DurationSec;
        public double EquivalentTntKg;
        public float FrontRadiusM;
        public float PrevFrontRadiusM;
        public float MaxRadiusM;
        public float PeakOverpressureKpa;
        public ImpactMediumKind Medium;
        public float Seed;
        public bool BuffetDeliveredToPlayer;
    }

    /// <summary>Recent detonation epicenter retained for wave-synchronized target collapse &amp; forest whip.</summary>
    public struct DetonationEpicenter
    {
        public bool Active;
        public uint SequenceId;
        public double WorldPosE;
        public double WorldPosN;
        public double WorldPosY;
        public Vector3 RenderOriginPos;
        public double SpawnTimeSec;
        public double EquivalentTntKg;
        public float DamageRadiusM;
        public float FrontRadiusM;
        public float MaxRadiusM;
        public float PeakOverpressureKpa;
        public ImpactMediumKind Medium;
        public WarheadClass Warhead;
        public DetonationEventKind EventKind;
        public float Seed;
    }

    private const double EpicenterRetentionSec = 8.0;
    private const double MinActiveWaveOverpressureKpa = 0.28;

    private readonly ActiveShockwave[] _activeShockwaves = new ActiveShockwave[MaxActiveShockwaves];
    private int _activeShockwaveCount;
    private readonly DetonationEpicenter[] _recentEpicenters = new DetonationEpicenter[MaxRecentEpicenters];
    private int _recentEpicenterCount;
    private int _epicenterRingCursor;
    private uint _shockBusSequence;
    private long _shockBusCachedEpoch = long.MinValue;
    private double _shockBusCachedOriginE = double.NaN;
    private double _shockBusCachedOriginN = double.NaN;

    public ReadOnlySpan<ActiveShockwave> ActiveShockwaves => _activeShockwaves.AsSpan(0, _activeShockwaveCount);
    public ReadOnlySpan<DetonationEpicenter> RecentEpicenters => _recentEpicenters.AsSpan(0, _recentEpicenterCount);
    public int ActiveShockwaveCount => _activeShockwaveCount;
    public int RecentEpicenterCount => _recentEpicenterCount;
    public double CurrentFxTimeSec => _fxTime;

    public event Action<ActiveShockwave>? ShockwaveSpawned;
    public event Action<DetonationEpicenter>? EpicenterRecorded;

    private void ResetShockBus()
    {
        Array.Clear(_activeShockwaves);
        _activeShockwaveCount = 0;
        Array.Clear(_recentEpicenters);
        _recentEpicenterCount = 0;
        _epicenterRingCursor = 0;
        _shockBusCachedEpoch = long.MinValue;
        _shockBusCachedOriginE = double.NaN;
        _shockBusCachedOriginN = double.NaN;
    }

    private void RegisterShockBusDetonation(in DetonationSlot s)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (s.Event.EventKind == DetonationEventKind.KineticImpact) return;

        uint seq = unchecked(++_shockBusSequence);
        if (seq == 0) seq = unchecked(++_shockBusSequence);

        double tntKg = p.EquivalentTntKg;
        if (tntKg <= 0.0 && p.ShockwaveScourRadiusM > 0.5)
        {
            tntKg = Math.Max(1.0, p.CubeRootYield * p.CubeRootYield * p.CubeRootYield * 0.25);
        }

        float maxWaveRadius = tntKg > 0.0
            ? (float)Math.Clamp(Math.Max(p.ShockwaveScourRadiusM * 3.4, 150.0 + 82.0 * Math.Max(p.CubeRootYield, 1.0)), 120.0, 2400.0)
            : (float)Math.Max(p.ShockwaveScourRadiusM, 18.0);
        float dmgRadius = (float)Math.Max(s.Event.Radius, Math.Max(p.ShockwaveScourRadiusM, Math.Max(p.FireballDiameterM * 1.5, 12.0)));

        int epiIdx = AllocateEpicenterSlot();
        var epicenter = new DetonationEpicenter
        {
            Active = true,
            SequenceId = seq,
            WorldPosE = s.EastM,
            WorldPosN = s.NorthM,
            WorldPosY = s.AltitudeM,
            RenderOriginPos = s.BasePos,
            SpawnTimeSec = _fxTime,
            EquivalentTntKg = tntKg,
            DamageRadiusM = dmgRadius,
            FrontRadiusM = 0.0f,
            MaxRadiusM = maxWaveRadius,
            PeakOverpressureKpa = tntKg > 0.0 ? (float)DetonationFxModel.ComputeOverpressureKpa(Math.Max(1.5, p.FireballDiameterM * 0.35), tntKg) : 0.0f,
            Medium = s.Event.Medium,
            Warhead = s.Event.Warhead,
            EventKind = s.Event.EventKind,
            Seed = s.Seed,
        };
        _recentEpicenters[epiIdx] = epicenter;
        if (epiIdx >= _recentEpicenterCount) _recentEpicenterCount = epiIdx + 1;
        EpicenterRecorded?.Invoke(epicenter);

        if (tntKg <= 0.0 && p.ShockwaveScourRadiusM <= 0.5) return;

        double maxDurSec = Math.Clamp(DetonationFxModel.ComputeShockArrivalSec(maxWaveRadius, tntKg), Math.Max(p.ShockwaveDurationSec, 0.45), 7.5);
        int waveIdx = AllocateShockwaveSlot();
        var wave = new ActiveShockwave
        {
            Active = true,
            SequenceId = seq,
            WorldPosE = s.EastM,
            WorldPosN = s.NorthM,
            WorldPosY = s.AltitudeM,
            RenderOriginPos = s.BasePos,
            SpawnTimeSec = _fxTime,
            ElapsedSec = 0.0,
            DurationSec = maxDurSec,
            EquivalentTntKg = tntKg,
            FrontRadiusM = 0.5f,
            PrevFrontRadiusM = 0.0f,
            MaxRadiusM = maxWaveRadius,
            PeakOverpressureKpa = (float)DetonationFxModel.ComputeOverpressureKpa(1.5, tntKg),
            Medium = s.Event.Medium,
            Seed = s.Seed,
            BuffetDeliveredToPlayer = false,
        };
        _activeShockwaves[waveIdx] = wave;
        if (waveIdx >= _activeShockwaveCount) _activeShockwaveCount = waveIdx + 1;
        ShockwaveSpawned?.Invoke(wave);
    }

    private void UpdateShockBus(float dt, RenderOrigin origin, Vector3 cameraPos)
    {
        bool originChanged = _shockBusCachedEpoch != origin.Epoch
            || _shockBusCachedOriginE != origin.East
            || _shockBusCachedOriginN != origin.North;
        if (originChanged)
        {
            _shockBusCachedEpoch = origin.Epoch;
            _shockBusCachedOriginE = origin.East;
            _shockBusCachedOriginN = origin.North;
        }

        int writeWave = 0;
        for (int i = 0; i < _activeShockwaveCount; i++)
        {
            ActiveShockwave w = _activeShockwaves[i];
            if (!w.Active) continue;

            w.ElapsedSec += dt;
            w.PrevFrontRadiusM = w.FrontRadiusM;
            w.FrontRadiusM = MathF.Max(w.PrevFrontRadiusM, (float)DetonationFxModel.ComputeFreeAirShockRadiusAt(w.ElapsedSec, w.EquivalentTntKg));
            w.PeakOverpressureKpa = (float)DetonationFxModel.ComputeOverpressureKpa(Math.Max(1.0, w.FrontRadiusM), w.EquivalentTntKg);

            if (w.ElapsedSec >= w.DurationSec || w.FrontRadiusM >= w.MaxRadiusM
                || (w.ElapsedSec > 0.35 && w.PeakOverpressureKpa < MinActiveWaveOverpressureKpa))
            {
                continue;
            }

            if (originChanged)
            {
                ComputeFrame(w.WorldPosE, w.WorldPosN, w.WorldPosY, origin.East, origin.North,
                    out w.RenderOriginPos, out _, out _, out _);
            }

            if (!w.BuffetDeliveredToPlayer)
            {
                Vector3 toCam = cameraPos - w.RenderOriginPos;
                float distM = toCam.Length();
                if (distM <= Math.Max(w.MaxRadiusM, 140.0f) && w.FrontRadiusM >= Math.Max(distM - 4.0f, 0.0f))
                {
                    w.BuffetDeliveredToPlayer = true;
                    float opKpa = (float)DetonationFxModel.ComputeOverpressureKpa(Math.Max(2.0, distM), w.EquivalentTntKg);
                    float jolt = ComputeJoltFromOverpressure(opKpa);
                    if (jolt > 0.02f)
                    {
                        Vector3 away = distM > 1e-3f ? (toCam / distM) : Vector3.Up;
                        float strength = Math.Clamp(jolt * 1.8f, 0.0f, 1.8f);
                        LastBlastImpulseLocal = away * strength + Vector3.Up * (strength * 0.35f);
                        LastBlastImpulseAgeSec = 0.0;
                    }
                }
            }

            _activeShockwaves[writeWave++] = w;
        }
        for (int i = writeWave; i < _activeShockwaveCount; i++) _activeShockwaves[i] = default;
        _activeShockwaveCount = writeWave;

        int writeEpi = 0;
        for (int i = 0; i < _recentEpicenterCount; i++)
        {
            DetonationEpicenter e = _recentEpicenters[i];
            if (!e.Active) continue;
            double age = _fxTime - e.SpawnTimeSec;
            if (age > EpicenterRetentionSec) continue;

            e.FrontRadiusM = e.EquivalentTntKg > 0.0
                ? (float)DetonationFxModel.ComputeFreeAirShockRadiusAt(age, e.EquivalentTntKg)
                : e.MaxRadiusM;
            e.PeakOverpressureKpa = e.EquivalentTntKg > 0.0
                ? (float)DetonationFxModel.ComputeOverpressureKpa(Math.Max(1.0, e.FrontRadiusM), e.EquivalentTntKg)
                : 0.0f;
            if (originChanged)
            {
                ComputeFrame(e.WorldPosE, e.WorldPosN, e.WorldPosY, origin.East, origin.North,
                    out e.RenderOriginPos, out _, out _, out _);
            }
            _recentEpicenters[writeEpi++] = e;
        }
        for (int i = writeEpi; i < _recentEpicenterCount; i++) _recentEpicenters[i] = default;
        _recentEpicenterCount = writeEpi;
        if (_epicenterRingCursor >= MaxRecentEpicenters) _epicenterRingCursor = 0;
    }

    /// <summary>
    /// Evaluates aerodynamic blast shockwave buffet at <paramref name="aircraftRenderPos"/> strictly
    /// at wave-front arrival (0 B). Callers MUST gate camera jolt on <c>GameSettings.CockpitCameraShakeEnabled</c>.
    /// </summary>
    public bool EvaluateAircraftShockBuffet(
        Vector3 aircraftRenderPos,
        out Vector3 impulseDir,
        out float overpressureKpa,
        out float joltStrength01)
    {
        impulseDir = Vector3.Zero;
        overpressureKpa = 0.0f;
        joltStrength01 = 0.0f;
        if (_activeShockwaveCount <= 0) return false;

        Vector3 accumDir = Vector3.Zero;
        float totalKpa = 0.0f;
        for (int i = 0; i < _activeShockwaveCount; i++)
        {
            ref readonly ActiveShockwave w = ref _activeShockwaves[i];
            if (!w.Active) continue;

            Vector3 delta = aircraftRenderPos - w.RenderOriginPos;
            float distM = delta.Length();
            if (distM > w.MaxRadiusM + 25.0f) continue;

            float shellHalfM = Math.Clamp(w.FrontRadiusM * 0.14f, 6.0f, 42.0f);
            bool crossed = w.PrevFrontRadiusM <= distM && w.FrontRadiusM >= distM;
            float behind = w.FrontRadiusM - distM;
            float env;
            if (crossed)
            {
                env = 1.0f;
            }
            else if (behind >= 0.0f && behind <= shellHalfM * 2.0f)
            {
                float u = behind / (shellHalfM * 2.0f);
                env = (1.0f - u) * MathF.Exp(-u * 1.8f);
            }
            else if (behind < 0.0f && -behind <= shellHalfM * 0.35f)
            {
                env = (1.0f - (-behind / (shellHalfM * 0.35f))) * 0.45f;
            }
            else
            {
                continue;
            }

            float op = (float)DetonationFxModel.ComputeOverpressureKpa(Math.Max(2.0, distM), w.EquivalentTntKg) * env;
            if (op < 0.35f) continue;

            Vector3 dir = distM > 1e-3f ? (delta / distM) : Vector3.Up;
            accumDir += dir * op;
            totalKpa += op;
        }

        if (totalKpa <= 0.35f) return false;
        impulseDir = accumDir.LengthSquared() > 1e-6f ? accumDir.Normalized() : Vector3.Up;
        overpressureKpa = totalKpa;
        joltStrength01 = ComputeJoltFromOverpressure(totalKpa);
        return joltStrength01 > 0.01f;
    }

    /// <summary>Finds the best matching recent epicenter near a damaged target (default 2.5 s, 2.5 R).</summary>
    public bool TryFindRecentEpicenter(
        double targetEastM, double targetNorthM, double maxAgeSec, double radiusMultiplier,
        out DetonationEpicenter epicenter)
    {
        epicenter = default;
        if (_recentEpicenterCount <= 0) return false;

        double bestScore = double.NegativeInfinity;
        int bestIdx = -1;
        double mult = Math.Max(0.5, radiusMultiplier);
        for (int i = 0; i < _recentEpicenterCount; i++)
        {
            ref readonly DetonationEpicenter e = ref _recentEpicenters[i];
            if (!e.Active) continue;
            double age = _fxTime - e.SpawnTimeSec;
            if (age < -0.05 || age > maxAgeSec) continue;

            double de = targetEastM - e.WorldPosE;
            double dn = targetNorthM - e.WorldPosN;
            double distSq = de * de + dn * dn;
            double effR = Math.Max(e.DamageRadiusM, 24.0) * mult;
            if (distSq > effR * effR) continue;

            double score = Math.Max(1.0, e.EquivalentTntKg) / (Math.Sqrt(distSq) + 8.0) - age * 2.5;
            if (score > bestScore)
            {
                bestScore = score;
                bestIdx = i;
            }
        }

        if (bestIdx < 0) return false;
        epicenter = _recentEpicenters[bestIdx];
        return true;
    }

    /// <summary>Returns true once the shock front from <paramref name="epicenter"/> reaches the target.</summary>
    public bool HasShockFrontArrived(
        in DetonationEpicenter epicenter, double targetEastM, double targetNorthM, double targetAltM,
        out double arrivalDelayRemainingSec)
    {
        double de = targetEastM - epicenter.WorldPosE;
        double dn = targetNorthM - epicenter.WorldPosN;
        double dy = targetAltM - epicenter.WorldPosY;
        double arrivalSec = DetonationFxModel.ComputeShockArrivalSec(Math.Sqrt(de * de + dn * dn + dy * dy), epicenter.EquivalentTntKg);
        double elapsed = Math.Max(0.0, _fxTime - epicenter.SpawnTimeSec);
        arrivalDelayRemainingSec = Math.Max(0.0, arrivalSec - elapsed);
        return elapsed >= arrivalSec;
    }

    /// <summary>Samples the strongest active shock front sweeping over <paramref name="pointRenderPos"/> (0 B).</summary>
    public bool TrySampleShockFrontAt(
        Vector3 pointRenderPos, out Vector3 radialDir, out float overpressureKpa,
        out float frontProgress01, out uint waveSeqId)
    {
        radialDir = Vector3.Zero;
        overpressureKpa = 0.0f;
        frontProgress01 = 0.0f;
        waveSeqId = 0;
        if (_activeShockwaveCount <= 0) return false;

        float bestOp = 0.0f;
        for (int i = 0; i < _activeShockwaveCount; i++)
        {
            ref readonly ActiveShockwave w = ref _activeShockwaves[i];
            if (!w.Active) continue;

            Vector3 delta = pointRenderPos - w.RenderOriginPos;
            float distM = delta.Length();
            float shellW = Math.Clamp(w.FrontRadiusM * 0.18f, 6.0f, 45.0f);
            float behind = w.FrontRadiusM - distM;
            if (behind < -shellW * 0.25f || behind > shellW * 2.0f) continue;

            float op = (float)DetonationFxModel.ComputeOverpressureKpa(Math.Max(1.5, distM), w.EquivalentTntKg);
            if (op > bestOp)
            {
                bestOp = op;
                radialDir = distM > 1e-3f ? (delta / distM) : Vector3.Right;
                overpressureKpa = op;
                frontProgress01 = Math.Clamp(w.FrontRadiusM / Math.Max(w.MaxRadiusM, 1.0f), 0.0f, 1.0f);
                waveSeqId = w.SequenceId;
            }
        }
        return bestOp > 0.35f;
    }

    private int AllocateShockwaveSlot()
    {
        if (_activeShockwaveCount < MaxActiveShockwaves) return _activeShockwaveCount;
        int victim = 0;
        float lowestScore = float.MaxValue;
        for (int i = 0; i < MaxActiveShockwaves; i++)
        {
            ref readonly ActiveShockwave w = ref _activeShockwaves[i];
            float score = w.PeakOverpressureKpa / (float)(1.0 + w.ElapsedSec * 2.0);
            if (score < lowestScore)
            {
                lowestScore = score;
                victim = i;
            }
        }
        return victim;
    }

    private int AllocateEpicenterSlot()
    {
        if (_recentEpicenterCount < MaxRecentEpicenters) return _recentEpicenterCount;
        int idx = _epicenterRingCursor;
        _epicenterRingCursor = (_epicenterRingCursor + 1) % MaxRecentEpicenters;
        return idx;
    }

    private static float ComputeJoltFromOverpressure(float overpressureKpa)
    {
        if (overpressureKpa <= 0.4f) return 0.0f;
        return Math.Clamp(MathF.Log(1.0f + overpressureKpa * 0.14f) / MathF.Log(1.0f + 80.0f * 0.14f), 0.0f, 1.0f);
    }
}
