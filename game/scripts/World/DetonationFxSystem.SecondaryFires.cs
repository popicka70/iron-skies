using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class DetonationFxSystem
{
    public const int MaxSecondaryFires = 32;

    private struct SecondaryFireSlot
    {
        public bool Active;
        public double EastM;
        public double NorthM;
        public double AltitudeM;
        public double Age;
        public double KindleDelaySec;
        public double BurnDurationSec;
        public float FireScale;
        public bool IsOilPool;
        public float Seed;
        public float EmitAccum;
        public int AnchorSlotIdx;
    }

    private readonly SecondaryFireSlot[] _secondaryFires = new SecondaryFireSlot[MaxSecondaryFires];
    private int _secondaryFireCursor;
    private int _secondaryFireCount;

    public int ActiveSecondaryFireCount => _secondaryFireCount;

    partial void EnsureSecondaryFireResources(Aabb bounds)
    {
        // Reuses _plumeMm / _flashMm pools — zero extra draw calls or shaders!
    }

    partial void ResetSecondaryFires()
    {
        Array.Clear(_secondaryFires);
        _secondaryFireCursor = 0;
        _secondaryFireCount = 0;
    }

    partial void MaybeSpawnSecondaryFire(in DetonationSlot s)
    {
        if (s.Profile.IsWater || s.Event.EventKind == DetonationEventKind.KineticImpact)
        {
            return;
        }

        // Urban building fires are managed authoritatively by WorldDestructionState / StructureDamageFx.
        if (s.Event.Medium == ImpactMediumKind.UrbanStructure)
        {
            return;
        }

        double rain = _surfaceWeather.Wetness > 0.05 ? _surfaceWeather.Wetness : 0.0;
        SecondaryFireDecision decision = SurfaceFlammabilityModel.Evaluate(
            s.Event.Warhead,
            s.Event.Filler,
            s.Event.Medium,
            _surfaceWeather.Wetness,
            rain,
            _surfaceWeather.SnowCover,
            s.Event.FuelMassKg);
        if (!decision.CanIgnite)
        {
            return;
        }

        int idx = _secondaryFireCursor;
        _secondaryFireCursor = (_secondaryFireCursor + 1) % MaxSecondaryFires;
        if (!_secondaryFires[idx].Active)
        {
            _secondaryFireCount++;
        }

        _secondaryFires[idx] = new SecondaryFireSlot
        {
            Active = true,
            EastM = s.EastM,
            NorthM = s.NorthM,
            AltitudeM = s.AltitudeM,
            Age = 0.0,
            KindleDelaySec = decision.KindleDelaySeconds,
            BurnDurationSec = decision.BurnDurationSeconds,
            FireScale = (float)decision.FireScale,
            IsOilPool = decision.IsOilFuelPool,
            Seed = s.Seed,
            EmitAccum = 0.0f,
            AnchorSlotIdx = -1,
        };
    }

    partial void UpdateSecondaryFires(float dt, float sunElev, RenderOrigin origin)
    {
        if (_flashMm is null || _flashNode is null)
        {
            return;
        }
        if (_secondaryFireCount <= 0)
        {
            if (_flashNode.Visible)
            {
                _flashMm.VisibleInstanceCount = 0;
                _flashNode.Visible = false;
            }
            return;
        }

        int alive = 0;
        int flashWritten = VisibleFlashCount;
        int plumeWritten = VisiblePlumeCount;
        for (int i = 0; i < MaxSecondaryFires; i++)
        {
            ref SecondaryFireSlot sf = ref _secondaryFires[i];
            if (!sf.Active) continue;

            sf.Age += dt;
            double totalLife = sf.KindleDelaySec + sf.BurnDurationSec;
            if (sf.Age >= totalLife)
            {
                sf.Active = false;
                continue;
            }
            alive++;

            ComputeFrame(sf.EastM, sf.NorthM, sf.AltitudeM, origin.East, origin.North,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

            float kindle = (float)SurfaceFlammabilityModel.ComputeKindlingRamp(sf.Age, sf.KindleDelaySec);
            float burnRemain = sf.Age > sf.KindleDelaySec
                ? (float)Math.Clamp(1.0 - (sf.Age - sf.KindleDelaySec) / Math.Max(sf.BurnDurationSec, 1.0), 0.0, 1.0)
                : 1.0f;
            float intensity = kindle * MathF.Min(1.0f, burnRemain * 3.0f);

            // Render low oil-pool or woodland flames via existing _flashMm pool.
            if (intensity > 0.08f && flashWritten < MaxCoreFlashQuads)
            {
                float w = (sf.IsOilPool ? 6.5f : 5.2f) * sf.FireScale * (0.45f + 0.55f * intensity);
                float h = (sf.IsOilPool ? 4.8f : 7.5f) * sf.FireScale * (0.40f + 0.60f * intensity);
                WriteInstance(
                    _flashBuffer, ref flashWritten,
                    pos + upAxis * (h * 0.42f),
                    eastAxis * w, upAxis * h, northAxis * w,
                    1.0f, sf.IsOilPool ? 0.58f : 0.65f, 0.18f, 1.0f,
                    0.0f, h / Math.Max(w, 0.5f), sf.Seed, Math.Clamp(intensity * 1.1f, 0.0f, 1.2f));
            }

            // Emit pitch-black oil smoke or grey-brown forest smoke directly into _plumeBuffer.
            int puffs = sf.IsOilPool ? 6 : 4;
            float baseScale = (sf.IsOilPool ? 4.2f : 5.5f) * sf.FireScale;
            float riseH = (sf.IsOilPool ? 38.0f : 52.0f) * sf.FireScale;
            for (int k = 0; k < puffs && plumeWritten < MaxPlumes; k++)
            {
                float frac = (float)(((sf.Age * (sf.IsOilPool ? 0.28 : 0.19)) + sf.Seed + k / (float)puffs) % 1.0);
                float drift = frac * riseH * 0.42f;
                Vector3 pPos = pos
                    + eastAxis * (_windEastMs * frac * 6.5f + MathF.Sin(sf.Seed * 19.0f + k * 2.1f + (float)sf.Age) * (1.4f + frac * 4.0f))
                    + northAxis * (_windNorthMs * frac * 6.5f + MathF.Cos(sf.Seed * 13.0f + k * 1.7f + (float)sf.Age) * (1.4f + frac * 4.0f))
                    + upAxis * (1.8f + frac * riseH + drift * 0.1f);
                float sc = baseScale * Mathf.Lerp(0.75f, 2.35f, MathF.Pow(frac, 0.6f));
                float r = sf.IsOilPool ? 0.045f : 0.20f;
                float g = sf.IsOilPool ? 0.044f : 0.18f;
                float b = sf.IsOilPool ? 0.048f : 0.16f;
                float op = (0.35f + 0.50f * intensity) * MathF.Sin(frac * Mathf.Pi);
                WriteInstance(
                    _plumeBuffer, ref plumeWritten, pPos,
                    new Vector3(sc, 0.0f, 0.0f), new Vector3(0.0f, sc, 0.0f), new Vector3(0.0f, 0.0f, sc),
                    r, g, b, (1.0f - frac) * intensity * 0.45f,
                    frac, 0.0f, (sf.Seed + k * 0.17f) % 1.0f, op);
            }
        }

        _secondaryFireCount = alive;
        if (flashWritten > VisibleFlashCount || _flashNode.Visible)
        {
            VisibleFlashCount = flashWritten;
            CommitPool(_flashMm, _flashNode, _flashBuffer, flashWritten);
        }
        if (plumeWritten > VisiblePlumeCount)
        {
            VisiblePlumeCount = plumeWritten;
            CommitPool(_plumeMm, _plumeNode, _plumeBuffer, plumeWritten);
        }
    }
}
