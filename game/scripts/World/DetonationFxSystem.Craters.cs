using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxCraters = 128;

    private struct CraterRecord
    {
        public bool Active;
        public double EastM;
        public double NorthM;
        public double AltitudeM;
        public float DiameterM;
        public float Style; // 1 = SoilPit, 2 = SandBowl, 3 = SnowPit, 4 = ConcreteSpall
        public float Seed;
        public float DepthIntensity;
        public float Opacity;
    }

    private readonly CraterRecord[] _craters = new CraterRecord[MaxCraters];
    private int _craterCursor;
    private int _craterCount;
    private bool _cratersDirty;
    private long _craterCachedEpoch = long.MinValue;
    private double _craterCachedOriginE = double.NaN;
    private double _craterCachedOriginN = double.NaN;

    private static readonly StringName ParamCloudVolEnabled = new("cloud_vol_enabled");
    private static readonly StringName ParamCloudVolTex = new("cloud_vol_tex");

    private ShaderMaterial? _craterMaterial;
    private Texture2D? _volumetricCloudTex;
    private bool _volumetricCloudActive;
    private MultiMesh? _craterMm;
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
        ApplyCloudOverlayToCraterMaterial();
        _craterBuffer = new float[MaxCraters * FloatsPerInstance];
        _craterMm = CreateMultiMesh(
            MaxCraters,
            new BoxMesh { Size = Vector3.One, Material = _craterMaterial },
            bounds);
        _craterNode = CreateMultiMeshNode("DetonationCraters", _craterMm, bounds);
        AddChild(_craterNode);
    }

    partial void ResetCraters()
    {
        Array.Clear(_craters);
        _craterCursor = 0;
        _craterCount = 0;
        _cratersDirty = false;
        _craterCachedEpoch = long.MinValue;
        if (_craterMm is not null) _craterMm.VisibleInstanceCount = 0;
        if (_craterNode is not null) _craterNode.Visible = false;
    }

    partial void SpawnCraterForSlot(in DetonationSlot s)
    {
        if (s.Profile.CraterStyle == CraterStyleKind.None || s.Profile.CraterDiameterM <= 0.25)
        {
            return;
        }

        int idx = _craterCursor;
        _craterCursor = (_craterCursor + 1) % MaxCraters;
        if (!_craters[idx].Active)
        {
            _craterCount++;
        }

        float apronScale = s.Profile.CraterStyle == CraterStyleKind.ConcreteSpall ? 2.4f : 2.1f;
        _craters[idx] = new CraterRecord
        {
            Active = true,
            EastM = s.EastM,
            NorthM = s.NorthM,
            AltitudeM = s.AltitudeM,
            DiameterM = (float)(s.Profile.CraterDiameterM * apronScale),
            Style = (float)s.Profile.CraterStyle,
            Seed = s.Seed,
            DepthIntensity = s.Event.IsBuriedOrInterior ? 1.0f : 0.78f,
            Opacity = 0.92f,
        };
        _cratersDirty = true;
    }

    partial void UpdateCraters(RenderOrigin origin)
    {
        if (_craterCount <= 0 || _craterMm is null || _craterNode is null)
        {
            return;
        }

        if (!_cratersDirty
            && _craterCachedEpoch == origin.Epoch
            && _craterCachedOriginE == origin.East
            && _craterCachedOriginN == origin.North)
        {
            return;
        }

        FlushCraters(origin);
    }

    private void FlushCraters(RenderOrigin origin)
    {
        _cratersDirty = false;
        _craterCachedEpoch = origin.Epoch;
        _craterCachedOriginE = origin.East;
        _craterCachedOriginN = origin.North;

        int written = 0;
        for (int i = 0; i < MaxCraters; i++)
        {
            ref readonly CraterRecord c = ref _craters[i];
            if (!c.Active) continue;

            ComputeFrame(c.EastM, c.NorthM, c.AltitudeM, origin.East, origin.North,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
            float boxH = Math.Clamp(c.DiameterM * 0.65f, 6.0f, 16.0f);
            WriteInstance(
                _craterBuffer, ref written, pos,
                eastAxis * c.DiameterM,
                upAxis * boxH,
                -northAxis * c.DiameterM,
                1.0f, 1.0f, 1.0f, 1.0f,
                c.Style, c.Seed, c.DepthIntensity, c.Opacity);
        }

        CommitPool(_craterMm, _craterNode, _craterBuffer, written);
    }

    partial void UpdateCraterSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop)
    {
        if (_craterMaterial is null) return;
        _craterMaterial.SetShaderParameter(SunDirParam, sunDir);
        _craterMaterial.SetShaderParameter(SunColorParam, sunCol);
        _craterMaterial.SetShaderParameter(SunEnergyParam, sunEn);
        _craterMaterial.SetShaderParameter(SkyHorizonParam, skyHor);
        _craterMaterial.SetShaderParameter(SkyTopParam, skyTop);
    }

    public void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_volumetricCloudActive == enable && ReferenceEquals(_volumetricCloudTex, cloudTex))
        {
            return;
        }

        _volumetricCloudTex = cloudTex;
        _volumetricCloudActive = enable;
        ApplyCloudOverlayToCraterMaterial();
    }

    private void ApplyCloudOverlayToCraterMaterial()
    {
        if (_craterMaterial is null)
        {
            return;
        }

        _craterMaterial.SetShaderParameter(ParamCloudVolEnabled, _volumetricCloudActive ? 1.0f : 0.0f);
        if (_volumetricCloudActive && _volumetricCloudTex is not null)
        {
            _craterMaterial.SetShaderParameter(ParamCloudVolTex, _volumetricCloudTex);
        }
    }
}
