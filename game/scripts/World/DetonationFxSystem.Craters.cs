using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxCraters = 256;

    private const double CraterRevealStartSec = 0.08;
    private const double CraterRevealEndSec = 0.45;
    private const double CraterEmberDurationSec = 6.0;
    private const double CraterEmberRefreshIntervalSec = 1.0 / 15.0; // 15 Hz post-reveal ember cooling

    private struct CraterRecord
    {
        public bool Active;
        public double EastM;
        public double NorthM;
        public double AltitudeM;
        public double SpawnTimeSec;
        public float DiameterM;
        public float Style; // 1 = SoilPit, 2 = SandBowl, 3 = SnowPit, 4 = ConcreteSpall
        public float Seed;
        public float DepthIntensity;
        public float Opacity;
        public float ScorchScale;
        public float PeakEmberHeat;
        public Vector3 CachedPos;
        public Vector3 CachedEastAxis;
        public Vector3 CachedNorthAxis;
        public Vector3 CachedUpAxis;
        public bool FrameValid;
    }

    private readonly CraterRecord[] _craters = new CraterRecord[MaxCraters];
    private int _craterCount;
    private int _maxCratersBudget = 128; // ADR-0042 High cap
    private bool _cratersDirty;
    private bool _anyCraterRevealing;
    private bool _anyCraterEmbering;
    private double _lastCraterEmberFlushSec = -10.0;
    private long _craterCachedEpoch = long.MinValue;
    private double _craterCachedOriginE = double.NaN;
    private double _craterCachedOriginN = double.NaN;

    private ShaderMaterial? _craterMaterial;
    private MultiMesh? _craterMm;
    private Rid _craterMmRid;
    private MultiMeshInstance3D? _craterNode;
    private float[] _craterBuffer = Array.Empty<float>();

    public int ActiveCraterCount => _craterCount;

    partial void EnsureCraterResources(Aabb bounds)
    {
        _craterMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/detonation_crater.gdshader"),
            RenderPriority = 1,
        };
        int cap = Math.Clamp(_maxCratersBudget, 1, MaxCraters);
        _craterBuffer = new float[cap * FloatsPerInstance];
        _craterMm = CreateMultiMesh(
            cap,
            new BoxMesh { Size = Vector3.One, Material = _craterMaterial },
            bounds);
        _craterMmRid = _craterMm.GetRid();
        _craterNode = CreateMultiMeshNode("DetonationCraters", _craterMm, bounds);
        AddChild(_craterNode);
    }

    private void SetQualityPresetCraters(GraphicsQualityPreset preset)
    {
        _maxCratersBudget = preset switch
        {
            GraphicsQualityPreset.Low => 64,
            GraphicsQualityPreset.Medium => 96,
            GraphicsQualityPreset.High => 128,
            GraphicsQualityPreset.Ultra => 192,
            _ => 128,
        };
        ResizePoolCapacity(_craterMm, ref _craterBuffer, _maxCratersBudget);
        _cratersDirty = _craterCount > 0;
    }

    partial void ResetCraters()
    {
        Array.Clear(_craters);
        _craterCount = 0;
        _cratersDirty = false;
        _anyCraterRevealing = false;
        _anyCraterEmbering = false;
        _lastCraterEmberFlushSec = -10.0;
        _craterCachedEpoch = long.MinValue;
        HidePool(_craterMm, _craterNode);
    }

    private void SpawnCraterForSlot(in DetonationSlot s, RenderOrigin origin, Vector3 cameraPos)
    {
        if (s.Profile.CraterStyle == CraterStyleKind.None || s.Profile.CraterDiameterM <= 0.25) return;

        int idx = AllocateCraterSlot(origin, cameraPos);
        if (!_craters[idx].Active) _craterCount++;

        float apronScale = s.Profile.CraterStyle == CraterStyleKind.ConcreteSpall ? 2.4f : 2.1f;
        float peakEmber = s.Event.EventKind == DetonationEventKind.KineticImpact
            ? 0.0f
            : (s.Profile.CraterStyle == CraterStyleKind.SnowPit ? 0.38f : 1.0f);
        float scorch = s.Event.EventKind == DetonationEventKind.KineticImpact ? 0.35f : 1.0f;

        _craters[idx] = new CraterRecord
        {
            Active = true,
            EastM = s.EastM,
            NorthM = s.NorthM,
            AltitudeM = s.AltitudeM,
            SpawnTimeSec = _fxTime,
            DiameterM = (float)(s.Profile.CraterDiameterM * apronScale),
            Style = (float)s.Profile.CraterStyle,
            Seed = s.Seed,
            DepthIntensity = s.Profile.IsSubterraneanHeave ? 1.0f : (s.Event.IsBuriedOrInterior ? 0.96f : 0.78f),
            Opacity = 0.92f,
            ScorchScale = scorch,
            PeakEmberHeat = peakEmber,
            CachedPos = s.BasePos,
            CachedEastAxis = s.EastAxis,
            CachedNorthAxis = s.NorthAxis,
            CachedUpAxis = s.UpAxis,
            FrameValid = true,
        };
        _cratersDirty = true;
        _anyCraterRevealing = true;
        _anyCraterEmbering = peakEmber > 0.01f;
    }

    private int AllocateCraterSlot(RenderOrigin origin, Vector3 cameraPos)
    {
        int cap = Math.Clamp(_maxCratersBudget, 1, MaxCraters);
        for (int i = 0; i < cap; i++)
        {
            if (!_craters[i].Active) return i;
        }

        double camAbsE = origin.AbsoluteEast(cameraPos.X);
        double camAbsN = origin.AbsoluteNorth(cameraPos.Z);
        int victim = 0;
        double bestEvictScore = double.NegativeInfinity;
        for (int i = 0; i < cap; i++)
        {
            ref readonly CraterRecord c = ref _craters[i];
            double de = c.EastM - camAbsE;
            double dn = c.NorthM - camAbsN;
            double score = Math.Sqrt(de * de + dn * dn) + Math.Max(0.0, _fxTime - c.SpawnTimeSec) * 12.0;
            if (score > bestEvictScore)
            {
                bestEvictScore = score;
                victim = i;
            }
        }
        return victim;
    }

    partial void UpdateCraters(RenderOrigin origin)
    {
        if (_craterCount <= 0 || _craterMm is null || _craterNode is null) return;

        bool originChanged = _craterCachedEpoch != origin.Epoch
            || _craterCachedOriginE != origin.East
            || _craterCachedOriginN != origin.North;
        bool emberTick = _anyCraterEmbering && (_fxTime - _lastCraterEmberFlushSec) >= CraterEmberRefreshIntervalSec;
        if (!_cratersDirty && !_anyCraterRevealing && !emberTick && !originChanged)
        {
            return;
        }

        FlushCraters(origin, originChanged);
    }

    private void FlushCraters(RenderOrigin origin, bool originChanged)
    {
        _cratersDirty = false;
        _lastCraterEmberFlushSec = _fxTime;
        _craterCachedEpoch = origin.Epoch;
        _craterCachedOriginE = origin.East;
        _craterCachedOriginN = origin.North;

        int written = 0;
        bool stillRevealing = false;
        bool stillEmbering = false;
        int cap = Math.Clamp(_maxCratersBudget, 1, MaxCraters);
        for (int i = 0; i < cap; i++)
        {
            ref CraterRecord c = ref _craters[i];
            if (!c.Active) continue;

            if (originChanged || !c.FrameValid)
            {
                ComputeFrame(c.EastM, c.NorthM, c.AltitudeM, origin.East, origin.North,
                    out c.CachedPos, out c.CachedEastAxis, out c.CachedNorthAxis, out c.CachedUpAxis);
                c.FrameValid = true;
            }

            double age = Math.Max(0.0, _fxTime - c.SpawnTimeSec);
            if (age < CraterRevealEndSec + 0.05) stillRevealing = true;
            if (c.PeakEmberHeat > 0.01f && age < CraterEmberDurationSec + 0.15) stillEmbering = true;

            float reveal01;
            if (age <= CraterRevealStartSec) reveal01 = 0.0f;
            else if (age >= CraterRevealEndSec) reveal01 = 1.0f;
            else
            {
                float u = (float)((age - CraterRevealStartSec) / (CraterRevealEndSec - CraterRevealStartSec));
                reveal01 = u * u * (3.0f - 2.0f * u);
            }

            float emberHeat01 = 0.0f;
            if (c.PeakEmberHeat > 0.01f && age < CraterEmberDurationSec)
            {
                float cool = (float)(age / CraterEmberDurationSec);
                emberHeat01 = c.PeakEmberHeat * MathF.Pow(1.0f - cool, 1.65f) * Math.Clamp(reveal01 * 1.4f, 0.25f, 1.0f);
            }

            float boxH = Math.Clamp(c.DiameterM * 0.28f, 2.5f, 5.5f);
            WriteInstance(
                _craterBuffer, ref written, c.CachedPos,
                c.CachedEastAxis * c.DiameterM,
                c.CachedUpAxis * boxH,
                -c.CachedNorthAxis * c.DiameterM,
                reveal01, emberHeat01, 0.0f, c.ScorchScale,
                c.Style, c.Seed, c.DepthIntensity, c.Opacity);
        }

        _anyCraterRevealing = stillRevealing;
        _anyCraterEmbering = stillEmbering;
        CommitPoolFast(_craterMm, _craterMmRid, _craterNode, _craterBuffer, written);
    }

    private void UpdateCraterAtmosphereUniforms(
        Vector3 sunDir, Color sunCol, float sunEn, float sunEnRef, float ambEn,
        float hdrScale, float reduceFlashes, Color skyHor, Color skyTop)
    {
        ApplyAtmosphereContractUniforms(_craterMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: true);
    }
}
