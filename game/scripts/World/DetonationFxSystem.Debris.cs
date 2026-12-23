using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxDebris = 1536;

    private struct DebrisParticle
    {
        public int SlotIndex;
        public float Lx, Ly, Lz;
        public float Vx, Vy, Vz;
        public float Tx, Ty, Tz;
        public float Age;
        public float InvLifetime;
        public float Width;
        public float Drag;
        public float MaxWhipLen;
        public float TrailLagSec;
        public float Kind; // 0 = dust/clod whip, 1 = hot metal spark, 2 = thermite/incendiary flare
        public float Seed;
        public float Opacity;
        public float ColorR, ColorG, ColorB;
        public bool IsAirburst;
        public bool Landed;
    }

    private readonly DebrisParticle[] _debris = new DebrisParticle[MaxDebris];
    private int _activeDebrisCount;
    private int _debrisEvictCursor;
    private int _maxDebrisBudget = 1024; // ADR-0042 High cap

    private ShaderMaterial? _debrisMaterial;
    private MultiMesh? _debrisMm;
    private Rid _debrisMmRid;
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
        int cap = Math.Clamp(_maxDebrisBudget, 1, MaxDebris);
        _debrisBuffer = new float[cap * FloatsPerInstance];
        _debrisMm = CreateMultiMesh(cap, new QuadMesh { Size = Vector2.One, Material = _debrisMaterial }, bounds);
        _debrisMmRid = _debrisMm.GetRid();
        _debrisNode = CreateMultiMeshNode("DetonationDebris", _debrisMm, bounds);
        AddChild(_debrisNode);
    }

    partial void SetQualityPresetDebris(GraphicsQualityPreset preset)
    {
        _maxDebrisBudget = preset switch
        {
            GraphicsQualityPreset.Low => 256,
            GraphicsQualityPreset.Medium => 512,
            GraphicsQualityPreset.High => 1024,
            GraphicsQualityPreset.Ultra => MaxDebris,
            _ => 1024,
        };
        ResizePoolCapacity(_debrisMm, ref _debrisBuffer, _maxDebrisBudget);
        if (_activeDebrisCount > _maxDebrisBudget) _activeDebrisCount = _maxDebrisBudget;
        SetQualityPresetChunks(preset);
    }

    partial void ResetDebris()
    {
        _activeDebrisCount = 0;
        _debrisEvictCursor = 0;
        VisibleDebrisCount = 0;
        HidePool(_debrisMm, _debrisNode);
    }

    partial void SpawnDebrisBurst(int slotIdx, in DetonationSlot s, float distM)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (p.IsWater || p.DebrisCountBase <= 0) return;

        SpawnChunksBurst(slotIdx, in s, distM);

        float lodScale = ComputeStickDensityScale(distM);
        float presetScale = _maxDebrisBudget / 1024.0f;
        int count = Math.Max(4, (int)MathF.Round(p.DebrisCountBase * lodScale * Math.Clamp(presetScale, 0.35f, 1.35f)));

        float coneMin = (float)(p.EjectaConeMinDeg * Math.PI / 180.0);
        float coneMax = (float)(p.EjectaConeMaxDeg * Math.PI / 180.0);
        float yieldPow = MathF.Pow((float)Math.Max(p.CubeRootYield, 0.7), 0.48f);

        float biasE = 0.0f;
        float biasN = 0.0f;
        if (s.Event.Warhead == WarheadClass.RocketHe)
        {
            float vx = (float)s.Event.ImpactVelocity.X;
            float vy = (float)s.Event.ImpactVelocity.Y;
            float hLen = MathF.Sqrt(vx * vx + vy * vy);
            if (hLen > 5.0f) { biasE = (vx / hLen) * 14.0f; biasN = (vy / hLen) * 14.0f; }
        }

        int clodCount = p.IsAirburst ? count / 4 : (p.IsThermite ? count / 4 : count);
        float spreadR = p.IsAirburst ? 1.0f : Math.Max(1.8f, (float)p.PlumeCapRadiusM * 0.24f);
        float clodYieldScale = Math.Clamp(yieldPow * 0.85f, 0.72f, 1.55f);
        for (int i = 0; i < clodCount; i++)
        {
            (float sinA, float cosA) = FastSinCos(NextFloat() * Mathf.Tau);
            (float sinE, float cosE) = FastSinCos(Mathf.Lerp(coneMin, coneMax, NextFloat()));
            float speedSample = MathF.Pow(NextFloat(), 1.35f);
            float spd = (11.0f + speedSample * 30.0f) * clodYieldScale;
            if (p.IsSubterraneanHeave) spd *= 1.34f;
            else if (s.Event.IsBuriedOrInterior) spd *= 1.22f;
            float rOff = spreadR * (0.35f + NextFloat() * 0.95f);
            float shade = 0.72f + NextFloat() * 0.34f;
            PushDebris(
                slotIdx,
                cosA * rOff, p.IsAirburst ? ((NextFloat() - 0.5f) * 1.4f) : (0.5f + NextFloat() * 2.6f), sinA * rOff,
                cosA * cosE * spd + biasE, sinE * spd, sinA * cosE * spd + biasN,
                lifetime: 1.6f + NextFloat() * 2.4f + yieldPow * 0.35f,
                width: (0.90f + NextFloat() * 1.30f) * Math.Clamp(yieldPow, 0.68f, 1.60f),
                drag: 0.48f + NextFloat() * 0.42f,
                maxWhipLen: (4.5f + NextFloat() * 8.5f) * Math.Clamp(yieldPow, 0.65f, 1.45f),
                trailLagSec: 0.18f + NextFloat() * 0.16f,
                kind: 0.0f, opacity: 0.42f + NextFloat() * 0.24f,
                (float)p.DustLit.R * shade, (float)p.DustLit.G * shade, (float)p.DustLit.B * shade,
                p.IsAirburst);
        }

        bool wantSparks = p.HasIncendiarySparks || p.HasAluminizedStreaks || p.IsAirburst
            || s.Event.Medium == ImpactMediumKind.ConcreteTarmac || s.Event.Warhead == WarheadClass.IncendiaryOil;
        if (!wantSparks) return;

        int sparkCount = p.IsThermite || p.IsAirburst ? count : Math.Max(4, count / (p.HasAluminizedStreaks ? 2 : 3));
        for (int i = 0; i < sparkCount; i++)
        {
            (float sinA, float cosA) = FastSinCos(NextFloat() * Mathf.Tau);
            float elev = p.IsAirburst ? (-1.15f + NextFloat() * 2.30f)
                : (p.IsThermite ? (0.28f + NextFloat() * 1.05f) : Mathf.Lerp(coneMin * 0.7f, coneMax, NextFloat()));
            (float sinE, float cosE) = FastSinCos(elev);
            float spd = (p.IsThermite ? 18.0f + NextFloat() * 34.0f : 38.0f + NextFloat() * 75.0f) * yieldPow;
            bool whiteHot = p.IsThermite || p.HasAluminizedStreaks;
            PushDebris(
                slotIdx,
                cosA * 0.7f, p.IsAirburst ? ((NextFloat() - 0.5f) * 1.0f) : (0.8f + NextFloat() * 1.2f), sinA * 0.7f,
                cosA * cosE * spd + biasE, sinE * spd, sinA * cosE * spd + biasN,
                lifetime: p.IsThermite ? (2.2f + NextFloat() * 2.4f) : (0.55f + NextFloat() * 1.15f),
                width: p.IsThermite ? 0.36f : 0.24f,
                drag: p.IsThermite ? 0.65f : 0.48f,
                maxWhipLen: p.IsThermite ? 5.5f : 9.5f,
                trailLagSec: 0.12f + NextFloat() * 0.08f,
                kind: p.IsThermite ? 2.0f : 1.0f, opacity: 0.95f,
                1.0f, whiteHot ? 0.95f : 0.68f, whiteHot ? 0.82f : 0.26f,
                p.IsAirburst);
        }
    }

    private void PushDebris(
        int slotIdx, float lx, float ly, float lz, float vx, float vy, float vz,
        float lifetime, float width, float drag, float maxWhipLen, float trailLagSec,
        float kind, float opacity, float r, float g, float b, bool isAirburst)
    {
        int cap = Math.Clamp(_maxDebrisBudget, 1, MaxDebris);
        int idx;
        if (_activeDebrisCount < cap) idx = _activeDebrisCount++;
        else { idx = _debrisEvictCursor % cap; _debrisEvictCursor = (idx + 1) % cap; }

        _debris[idx] = new DebrisParticle
        {
            SlotIndex = slotIdx,
            Lx = lx, Ly = ly, Lz = lz,
            Vx = vx, Vy = vy, Vz = vz,
            Tx = lx, Ty = ly, Tz = lz,
            Age = 0.0f, InvLifetime = 1.0f / (lifetime > 0.1f ? lifetime : 0.1f),
            Width = width, Drag = drag, MaxWhipLen = maxWhipLen, TrailLagSec = trailLagSec,
            Kind = kind, Seed = NextFloat(), Opacity = opacity,
            ColorR = r, ColorG = g, ColorB = b,
            IsAirburst = isAirburst, Landed = false,
        };
    }

    partial void UpdateDebris(float dt, float sunElev)
    {
        if (_debrisMm is null || _debrisNode is null) return;
        if (_activeDebrisCount <= 0)
        {
            VisibleDebrisCount = 0;
            HidePool(_debrisMm, _debrisNode);
            return;
        }

        bool flatWorld = Globe is null;
        float[] buf = _debrisBuffer;
        int visible = 0;
        int cap = Math.Clamp(_maxDebrisBudget, 1, MaxDebris);
        float tLerpAir = dt * 9.0f; if (tLerpAir > 1.0f) tLerpAir = 1.0f;
        float tLerpLand = dt * 5.0f; if (tLerpLand > 1.0f) tLerpLand = 1.0f;

        for (int i = _activeDebrisCount - 1; i >= 0; i--)
        {
            ref DebrisParticle d = ref _debris[i];
            d.Age += dt;
            float normAge = d.Age * d.InvLifetime;
            int slotIdx = d.SlotIndex;
            if (normAge >= 1.0f || (uint)slotIdx >= (uint)_maxSlotsBudget || !_slots[slotIdx].Active)
            {
                _debris[i] = _debris[--_activeDebrisCount];
                continue;
            }

            if (dt > 0.0f)
            {
                if (!d.Landed)
                {
                    float damp = 1.0f / (1.0f + d.Drag * dt);
                    d.Vx *= damp;
                    d.Vy = d.Vy * damp - 9.81f * dt;
                    d.Vz *= damp;
                    d.Lx += d.Vx * dt;
                    d.Ly += d.Vy * dt;
                    d.Lz += d.Vz * dt;
                    if (!d.IsAirburst && d.Ly <= 0.1f)
                    {
                        d.Ly = 0.1f;
                        d.Vx = 0.0f; d.Vy = 0.0f; d.Vz = 0.0f;
                        d.Landed = true;
                        float endAge = (1.0f / d.InvLifetime) - 0.45f;
                        if (d.Age < endAge) d.Age = endAge;
                    }
                }

                float desX = d.Landed ? d.Lx : (d.Lx - d.Vx * d.TrailLagSec);
                float desY = d.Landed ? d.Ly : (d.Ly - d.Vy * d.TrailLagSec);
                float desZ = d.Landed ? d.Lz : (d.Lz - d.Vz * d.TrailLagSec);
                float dx = d.Lx - desX;
                float dy = d.Ly - desY;
                float dz = d.Lz - desZ;
                float lenSq = dx * dx + dy * dy + dz * dz;
                if (lenSq > d.MaxWhipLen * d.MaxWhipLen)
                {
                    float sc = d.MaxWhipLen / MathF.Sqrt(lenSq);
                    desX = d.Lx - dx * sc; desY = d.Ly - dy * sc; desZ = d.Lz - dz * sc;
                }
                float tl = d.Landed ? tLerpLand : tLerpAir;
                d.Tx += (desX - d.Tx) * tl;
                d.Ty += (desY - d.Ty) * tl;
                d.Tz += (desZ - d.Tz) * tl;
                if (!d.IsAirburst && d.Ty < 0.05f) d.Ty = 0.05f;
            }

            if (visible < cap)
            {
                ref readonly DetonationSlot s = ref _slots[slotIdx];
                float hx, hy, hz, tx, ty, tz;
                if (flatWorld)
                {
                    hx = s.BasePos.X + d.Lx; hy = s.BasePos.Y + d.Ly; hz = s.BasePos.Z - d.Lz;
                    tx = s.BasePos.X + d.Tx; ty = s.BasePos.Y + d.Ty; tz = s.BasePos.Z - d.Tz;
                }
                else
                {
                    hx = s.BasePos.X + s.EastAxis.X * d.Lx + s.UpAxis.X * d.Ly + s.NorthAxis.X * d.Lz;
                    hy = s.BasePos.Y + s.EastAxis.Y * d.Lx + s.UpAxis.Y * d.Ly + s.NorthAxis.Y * d.Lz;
                    hz = s.BasePos.Z + s.EastAxis.Z * d.Lx + s.UpAxis.Z * d.Ly + s.NorthAxis.Z * d.Lz;
                    tx = s.BasePos.X + s.EastAxis.X * d.Tx + s.UpAxis.X * d.Ty + s.NorthAxis.X * d.Tz;
                    ty = s.BasePos.Y + s.EastAxis.Y * d.Tx + s.UpAxis.Y * d.Ty + s.NorthAxis.Y * d.Tz;
                    tz = s.BasePos.Z + s.EastAxis.Z * d.Tx + s.UpAxis.Z * d.Ty + s.NorthAxis.Z * d.Tz;
                }

                float wx = hx - tx, wy = hy - ty, wz = hz - tz;
                if (wx * wx + wy * wy + wz * wz < 0.04f)
                {
                    wx = s.UpAxis.X * 0.25f; wy = s.UpAxis.Y * 0.25f; wz = s.UpAxis.Z * 0.25f;
                }

                int o = visible * FloatsPerInstance;
                buf[o + 0] = d.Width; buf[o + 1] = wx; buf[o + 2] = 0.0f; buf[o + 3] = (hx + tx) * 0.5f;
                buf[o + 4] = 0.0f;    buf[o + 5] = wy; buf[o + 6] = 0.0f; buf[o + 7] = (hy + ty) * 0.5f;
                buf[o + 8] = 0.0f;    buf[o + 9] = wz; buf[o + 10] = 1.0f; buf[o + 11] = (hz + tz) * 0.5f;
                buf[o + 12] = d.ColorR; buf[o + 13] = d.ColorG; buf[o + 14] = d.ColorB; buf[o + 15] = 1.0f;
                buf[o + 16] = normAge;  buf[o + 17] = d.Kind;   buf[o + 18] = d.Seed;   buf[o + 19] = d.Opacity;
                visible++;
            }
        }

        VisibleDebrisCount = visible;
        CommitPoolFast(_debrisMm, _debrisMmRid, _debrisNode, _debrisBuffer, visible);
    }

    private void UpdateDebrisAtmosphereUniforms(
        Vector3 sunDir, Color sunCol, float sunEn, float sunEnRef, float ambEn,
        float hdrScale, float reduceFlashes, Color skyHor, Color skyTop)
    {
        ApplyAtmosphereContractUniforms(_debrisMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: true);
        ApplyAtmosphereContractUniforms(_chunkMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, reduceFlashes, skyHor, skyTop, hasEmissiveControls: true);
    }
}
