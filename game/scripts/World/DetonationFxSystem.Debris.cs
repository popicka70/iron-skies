using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxDebris = 768;

    private struct DebrisParticle
    {
        public bool Active;
        public int SlotIndex;
        public Vector3 LocalPos; // tangent frame (X=East, Y=Up, Z=North)
        public Vector3 LocalVel;
        public Vector3 TailLocalPos;
        public float Age;
        public float Lifetime;
        public float Width;
        public float Drag;
        public float MaxWhipLen;
        public float TrailLagSec;
        public float Kind; // 0 = dust/clod whip, 1 = hot metal spark, 2 = thermite/incendiary flare
        public float Seed;
        public float Opacity;
        public float ColorR;
        public float ColorG;
        public float ColorB;
        public bool Landed;
    }

    private readonly DebrisParticle[] _debris = new DebrisParticle[MaxDebris];
    private int _debrisCursor;
    private int _maxDebrisBudget = MaxDebris;

    private ShaderMaterial? _debrisMaterial;
    private MultiMesh? _debrisMm;
    private MultiMeshInstance3D? _debrisNode;
    private float[] _debrisBuffer = Array.Empty<float>();

    public int VisibleDebrisCount { get; private set; }

    partial void EnsureDebrisResources(Aabb bounds)
    {
        _debrisMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/detonation_debris.gdshader"),
            RenderPriority = 3,
        };
        _debrisBuffer = new float[MaxDebris * FloatsPerInstance];
        _debrisMm = CreateMultiMesh(
            MaxDebris,
            new QuadMesh { Size = Vector2.One, Material = _debrisMaterial },
            bounds);
        _debrisNode = CreateMultiMeshNode("DetonationDebris", _debrisMm, bounds);
        AddChild(_debrisNode);
    }

    partial void SetQualityPresetDebris(GraphicsQualityPreset preset)
    {
        _maxDebrisBudget = preset switch
        {
            GraphicsQualityPreset.Low => 224,
            GraphicsQualityPreset.Medium => 448,
            _ => MaxDebris,
        };
    }

    partial void ResetDebris()
    {
        Array.Clear(_debris);
        _debrisCursor = 0;
        VisibleDebrisCount = 0;
        if (_debrisMm is not null) _debrisMm.VisibleInstanceCount = 0;
        if (_debrisNode is not null) _debrisNode.Visible = false;
    }

    partial void SpawnDebrisBurst(int slotIdx, in DetonationSlot s, float distM)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (p.IsWater || p.DebrisCountBase <= 0)
        {
            return;
        }

        float lodScale = distM > 3500.0f ? 0.35f : (distM > 1500.0f ? 0.65f : 1.0f);
        int count = Math.Max(4, (int)MathF.Round(p.DebrisCountBase * lodScale));
        if (_maxDebrisBudget <= 224) count = Math.Max(4, count / 2);

        float coneMin = (float)(p.EjectaConeMinDeg * Math.PI / 180.0);
        float coneMax = (float)(p.EjectaConeMaxDeg * Math.PI / 180.0);
        float yieldPow = MathF.Pow((float)Math.Max(p.CubeRootYield, 0.7), 0.48f);

        // Optional grazing forward bias for HE rockets.
        float biasE = 0.0f;
        float biasN = 0.0f;
        if (s.Event.Warhead == WarheadClass.RocketHe)
        {
            float vx = (float)s.Event.ImpactVelocity.X;
            float vy = (float)s.Event.ImpactVelocity.Y;
            float hLen = MathF.Sqrt(vx * vx + vy * vy);
            if (hLen > 5.0f)
            {
                biasE = (vx / hLen) * 14.0f;
                biasN = (vy / hLen) * 14.0f;
            }
        }

        // Primary ballistic clod / masonry / timber / snow debris with soft feathery dust whips.
        int clodCount = p.IsThermite ? count / 4 : count;
        float spreadR = Math.Max(1.8f, (float)p.PlumeCapRadiusM * 0.24f);
        float clodYieldScale = Math.Clamp(yieldPow * 0.85f, 0.72f, 1.50f);
        for (int i = 0; i < clodCount; i++)
        {
            float az = NextFloat() * Mathf.Tau;
            float elev = Mathf.Lerp(coneMin, coneMax, NextFloat());
            float cosE = MathF.Cos(elev);
            // Skew speeds so dense lower lobes billow outward while only a few fast clods spear higher.
            float speedSample = MathF.Pow(NextFloat(), 1.35f);
            float spd = (11.0f + speedSample * 30.0f) * clodYieldScale;
            if (s.Event.IsBuriedOrInterior) spd *= 1.22f;
            var vel = new Vector3(
                MathF.Cos(az) * cosE * spd + biasE,
                MathF.Sin(elev) * spd,
                MathF.Sin(az) * cosE * spd + biasN);
            float rOff = spreadR * (0.35f + NextFloat() * 0.95f);
            var startPos = new Vector3(MathF.Cos(az) * rOff, 0.5f + NextFloat() * 2.6f, MathF.Sin(az) * rOff);
            float shade = 0.76f + NextFloat() * 0.38f;
            PushDebris(
                slotIdx, startPos, vel,
                lifetime: 1.6f + NextFloat() * 2.4f + yieldPow * 0.35f,
                width: (0.95f + NextFloat() * 1.40f) * Math.Clamp(yieldPow, 0.68f, 1.65f),
                drag: 0.48f + NextFloat() * 0.42f,
                maxWhipLen: (4.5f + NextFloat() * 8.5f) * Math.Clamp(yieldPow, 0.65f, 1.45f),
                trailLagSec: 0.18f + NextFloat() * 0.16f,
                kind: 0.0f,
                opacity: 0.40f + NextFloat() * 0.24f,
                (float)p.DustLit.R * shade,
                (float)p.DustLit.G * shade,
                (float)p.DustLit.B * shade);
        }

        // Secondary hot metal sparks / aluminized streamers / thermite incendiary shower.
        bool wantSparks = p.HasIncendiarySparks || p.HasAluminizedStreaks
            || s.Event.Medium == ImpactMediumKind.ConcreteTarmac
            || s.Event.Warhead == WarheadClass.IncendiaryOil;
        if (!wantSparks)
        {
            return;
        }

        int sparkCount = p.IsThermite
            ? count
            : Math.Max(4, count / (p.HasAluminizedStreaks ? 2 : 3));
        for (int i = 0; i < sparkCount; i++)
        {
            float az = NextFloat() * Mathf.Tau;
            float elev = p.IsThermite
                ? (0.28f + NextFloat() * 1.05f)
                : Mathf.Lerp(coneMin * 0.7f, coneMax, NextFloat());
            float cosE = MathF.Cos(elev);
            float spd = (p.IsThermite ? 18.0f + NextFloat() * 34.0f : 38.0f + NextFloat() * 75.0f) * yieldPow;
            var vel = new Vector3(
                MathF.Cos(az) * cosE * spd + biasE,
                MathF.Sin(elev) * spd,
                MathF.Sin(az) * cosE * spd + biasN);
            var startPos = new Vector3(MathF.Cos(az) * 0.7f, 0.8f + NextFloat() * 1.2f, MathF.Sin(az) * 0.7f);
            bool whiteHot = p.IsThermite || p.HasAluminizedStreaks;
            PushDebris(
                slotIdx, startPos, vel,
                lifetime: p.IsThermite ? (2.2f + NextFloat() * 2.4f) : (0.55f + NextFloat() * 1.15f),
                width: p.IsThermite ? 0.36f : 0.24f,
                drag: p.IsThermite ? 0.65f : 0.48f,
                maxWhipLen: p.IsThermite ? 5.5f : 9.5f,
                trailLagSec: 0.12f + NextFloat() * 0.08f,
                kind: p.IsThermite ? 2.0f : 1.0f,
                opacity: 0.95f,
                whiteHot ? 1.0f : 1.0f,
                whiteHot ? 0.95f : 0.68f,
                whiteHot ? 0.82f : 0.26f);
        }
    }

    private void PushDebris(
        int slotIdx,
        Vector3 localPos,
        Vector3 localVel,
        float lifetime,
        float width,
        float drag,
        float maxWhipLen,
        float trailLagSec,
        float kind,
        float opacity,
        float r,
        float g,
        float b)
    {
        int idx = _debrisCursor;
        _debrisCursor = (_debrisCursor + 1) % _maxDebrisBudget;
        _debris[idx] = new DebrisParticle
        {
            Active = true,
            SlotIndex = slotIdx,
            LocalPos = localPos,
            LocalVel = localVel,
            TailLocalPos = localPos,
            Age = 0.0f,
            Lifetime = lifetime,
            Width = width,
            Drag = drag,
            MaxWhipLen = maxWhipLen,
            TrailLagSec = trailLagSec,
            Kind = kind,
            Seed = NextFloat(),
            Opacity = opacity,
            ColorR = r,
            ColorG = g,
            ColorB = b,
            Landed = false,
        };
    }

    partial void UpdateDebris(float dt, float sunElev)
    {
        if (_debrisMm is null || _debrisNode is null)
        {
            return;
        }

        int visible = 0;
        for (int i = 0; i < _debris.Length; i++)
        {
            ref DebrisParticle d = ref _debris[i];
            if (!d.Active) continue;

            d.Age += dt;
            int slotIdx = d.SlotIndex;
            if (d.Age >= d.Lifetime || (uint)slotIdx >= (uint)_maxSlotsBudget || !_slots[slotIdx].Active)
            {
                d.Active = false;
                continue;
            }

            if (dt > 0.0f)
            {
                if (!d.Landed)
                {
                    float damp = MathF.Exp(-d.Drag * dt);
                    d.LocalVel *= damp;
                    d.LocalVel.Y -= 9.81f * dt;
                    d.LocalPos += d.LocalVel * dt;
                    if (d.LocalPos.Y <= 0.1f)
                    {
                        d.LocalPos.Y = 0.1f;
                        d.LocalVel = Vector3.Zero;
                        d.Landed = true;
                        d.Age = Math.Max(d.Age, d.Lifetime - 0.45f);
                    }
                }

                // Trailing dust whip smoothly lags behind the chunk head.
                Vector3 desiredTail = d.Landed
                    ? d.LocalPos - new Vector3(0.0f, 0.0f, 0.0f)
                    : d.LocalPos - d.LocalVel * d.TrailLagSec;
                Vector3 deltaTail = d.LocalPos - desiredTail;
                float whipLen = deltaTail.Length();
                if (whipLen > d.MaxWhipLen && whipLen > 1e-4f)
                {
                    desiredTail = d.LocalPos - deltaTail * (d.MaxWhipLen / whipLen);
                }
                float tailLerp = Math.Clamp(dt * (d.Landed ? 5.0f : 9.0f), 0.0f, 1.0f);
                d.TailLocalPos = d.TailLocalPos.Lerp(desiredTail, tailLerp);
                if (d.TailLocalPos.Y < 0.05f) d.TailLocalPos.Y = 0.05f;
            }

            ref readonly DetonationSlot s = ref _slots[slotIdx];
            Vector3 headW = s.BasePos + s.EastAxis * d.LocalPos.X + s.UpAxis * d.LocalPos.Y + s.NorthAxis * d.LocalPos.Z;
            Vector3 tailW = s.BasePos + s.EastAxis * d.TailLocalPos.X + s.UpAxis * d.TailLocalPos.Y + s.NorthAxis * d.TailLocalPos.Z;
            Vector3 whipVec = headW - tailW;
            if (whipVec.LengthSquared() < 0.04f)
            {
                whipVec = s.UpAxis * 0.25f;
            }

            Vector3 midW = (headW + tailW) * 0.5f;
            float normAge = Math.Clamp(d.Age / d.Lifetime, 0.0f, 1.0f);
            if (visible < MaxDebris)
            {
                WriteInstance(
                    _debrisBuffer, ref visible, midW,
                    new Vector3(d.Width, 0.0f, 0.0f),
                    whipVec,
                    new Vector3(0.0f, 0.0f, 1.0f),
                    d.ColorR, d.ColorG, d.ColorB, 1.0f,
                    normAge, d.Kind, d.Seed, d.Opacity);
            }
        }

        VisibleDebrisCount = visible;
        CommitPool(_debrisMm, _debrisNode, _debrisBuffer, visible);
    }

    partial void UpdateDebrisSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop)
    {
        if (_debrisMaterial is null) return;
        _debrisMaterial.SetShaderParameter(SunDirParam, sunDir);
        _debrisMaterial.SetShaderParameter(SunColorParam, sunCol);
        _debrisMaterial.SetShaderParameter(SunEnergyParam, sunEn);
        _debrisMaterial.SetShaderParameter(SkyHorizonParam, skyHor);
        _debrisMaterial.SetShaderParameter(SkyTopParam, skyTop);
    }
}
