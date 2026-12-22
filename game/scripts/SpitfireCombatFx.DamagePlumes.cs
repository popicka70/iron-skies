using System;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class SpitfireCombatFx : Node3D
{
    private const int MaxFuelZones = AirframeDamageState.MaxFuelZones; // 3: Main, WingL, WingR

    private struct DamageRibbonState
    {
        public TrailSample[] Samples;
        public int Head;
        public int Count;
        public float Accum;
        public float DistU;

        public void Init(int capacity) { Samples = new TrailSample[capacity]; Head = -1; Count = 0; Accum = 0.0f; DistU = 0.0f; }
        public void Reset() { if (Samples is not null) Array.Clear(Samples); Head = -1; Count = 0; Accum = 0.0f; DistU = 0.0f; }
    }

    private readonly DamageRibbonState[] _engineGlycol = new DamageRibbonState[MaxEngines];
    private readonly DamageRibbonState[] _engineOil = new DamageRibbonState[MaxEngines];
    private readonly DamageRibbonState[] _fuelLeaks = new DamageRibbonState[MaxFuelZones];

    private readonly Vector3[] _engineGlycolAnchors = new Vector3[MaxEngines];
    private readonly Vector3[] _engineOilAnchors = new Vector3[MaxEngines];
    private readonly Vector3[] _engineFireAnchors = new Vector3[MaxEngines];
    private readonly Vector3[] _fuelTankAnchors = new Vector3[MaxFuelZones];
    private readonly float[] _fireSourceAccum = new float[MaxEngines + MaxFuelZones];
    private bool _damageAnchorsInit;
    private Vector3 _lastFireCentroidLocal;

    private int InitDamagePoolsAndRibbonBudget()
    {
        for (int e = 0; e < _engineCount; e++)
        {
            _engineGlycol[e].Init(DamageRibbonSamples);
            _engineOil[e].Init(DamageRibbonSamples);
        }
        for (int z = 0; z < MaxFuelZones; z++) _fuelLeaks[z].Init(DamageRibbonSamples);

        // Include Spitfire twin radiators, per-engine glycol/oil, and 3 fuel-leak mist ribbons.
        int glycolRibbons = _isSpitfireMk9 ? 2 : _engineCount;
        int totalRibbons = glycolRibbons + _engineCount + MaxFuelZones;
        return (DamageRibbonSamples - 1) * totalRibbons + totalRibbons;
    }

    private void InitDamageAnchors(AircraftSimulator sim)
    {
        _damageAnchorsInit = true;
        AirframeHitboxLayout layout = sim.HitboxLayout;

        Span<AirframeDamageVisualModel.AnchorSpec> tanks = stackalloc AirframeDamageVisualModel.AnchorSpec[MaxFuelZones];
        int tankCount = AirframeDamageVisualModel.FillTankAnchors(tanks, layout);
        for (int z = 0; z < MaxFuelZones; z++)
        {
            _fuelTankAnchors[z] = z switch
            {
                1 => new Vector3(-MathF.Max(1.1f, _bounds.HalfSpan * 0.25f), _bounds.WingtipY - 0.12f, _bounds.WingtipZ),
                2 => new Vector3(MathF.Max(1.1f, _bounds.HalfSpan * 0.25f), _bounds.WingtipY - 0.12f, _bounds.WingtipZ),
                _ => new Vector3(0.0f, 0.05f, _bounds.MinZ + MathF.Min(2.4f, _bounds.LengthM * 0.28f)),
            };
        }
        for (int i = 0; i < tankCount; i++)
        {
            int z = tanks[i].Index;
            if ((uint)z < MaxFuelZones) _fuelTankAnchors[z] = new Vector3(tanks[i].PositionGodot.X, tanks[i].PositionGodot.Y, tanks[i].PositionGodot.Z);
        }

        Span<AirframeDamageVisualModel.AnchorSpec> engines = stackalloc AirframeDamageVisualModel.AnchorSpec[MaxEngines];
        int engCount = AirframeDamageVisualModel.FillEngineAnchors(engines, layout, _engineCount);
        for (int e = 0; e < _engineCount; e++)
        {
            if (_isSpitfireMk9 && e == 0)
            {
                // Preserve exact measured MH434 Spitfire Mk IX anchors verbatim.
                _engineGlycolAnchors[0] = _stbdRadiatorExit;
                _engineOilAnchors[0] = _engineCowlSmokeOrigin;
                _engineFireAnchors[0] = 0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin);
                continue;
            }
            bool found = false;
            Vector3 baseAnchor = e < _propCount ? _propPositions[e] + new Vector3(0.0f, 0.0f, _isJet ? 2.1f : 1.35f) : _engineCowlSmokeOrigin;
            for (int i = 0; i < engCount; i++)
            {
                if (engines[i].Index == e)
                {
                    baseAnchor = new Vector3(engines[i].PositionGodot.X, engines[i].PositionGodot.Y, engines[i].PositionGodot.Z);
                    found = true;
                    break;
                }
            }
            if (!found && _engineCount == 1)
            {
                _engineGlycolAnchors[0] = _stbdRadiatorExit;
                _engineOilAnchors[0] = _engineCowlSmokeOrigin;
                _engineFireAnchors[0] = 0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin);
            }
            else
            {
                _engineGlycolAnchors[e] = baseAnchor + new Vector3(0.0f, -0.26f, _isJet ? 0.90f : 1.05f);
                _engineOilAnchors[e] = baseAnchor + new Vector3(0.0f, 0.08f, _isJet ? 0.55f : 0.40f);
                _engineFireAnchors[e] = baseAnchor + new Vector3(0.0f, 0.12f, 0.25f);
            }
        }
        _lastFireCentroidLocal = 0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin);
    }

    private void ResetDamagePlumeState()
    {
        Array.Clear(_glycolStbd);
        Array.Clear(_glycolPort);
        Array.Clear(_oilSmoke);
        _glycolHead = -1;
        _glycolCount = 0;
        _oilHead = -1;
        _oilCount = 0;
        for (int e = 0; e < _engineCount; e++) { _engineGlycol[e].Reset(); _engineOil[e].Reset(); }
        for (int z = 0; z < MaxFuelZones; z++) _fuelLeaks[z].Reset();
        _fireAccum = 0.0f;
        Array.Clear(_fireSourceAccum);
        _lastFireCentroidLocal = 0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin);
    }

    private void ShiftDamagePlumeRings(Vector3 shift)
    {
        if (_glycolCount > 0) { ShiftRing(_glycolStbd, shift); ShiftRing(_glycolPort, shift); }
        if (_oilCount > 0) ShiftRing(_oilSmoke, shift);
        for (int e = 0; e < _engineCount; e++)
        {
            if (_engineGlycol[e].Count > 0) ShiftRing(_engineGlycol[e].Samples, shift);
            if (_engineOil[e].Count > 0) ShiftRing(_engineOil[e].Samples, shift);
        }
        for (int z = 0; z < MaxFuelZones; z++)
            if (_fuelLeaks[z].Count > 0) ShiftRing(_fuelLeaks[z].Samples, shift);
    }

    private void UpdateDamagePlumes(
        AircraftSimulator sim, Transform3D aircraftXform, Vector3 aircraftVelWorld, float dt)
    {
        if (!_damageAnchorsInit) InitDamageAnchors(sim);

        DamageModel d = sim.Damage;
        AirframeDamageState airDmg = sim.AirframeDamage;
        double remainingFuelKg = sim.State.FuelKg;
        _lastEngineFireIntensity = 0.0f;

        bool anyRingActive = _glycolCount > 0 || _oilCount > 0;
        for (int e = 0; e < _engineCount && !anyRingActive; e++)
            anyRingActive = _engineGlycol[e].Count > 0 || _engineOil[e].Count > 0;
        for (int z = 0; z < MaxFuelZones && !anyRingActive; z++)
            anyRingActive = _fuelLeaks[z].Count > 0;

        if (!anyRingActive && airDmg.IsIntact
            && d.EngineDamage <= 0.01 && d.StructuralFraction >= 0.99
            && d.Smoke <= 0.01 && d.Fire <= 0.01 && !d.EngineSeized
            && sim.CoolantC < 130.0) return;

        var legacy = SpitfireCombatFxModel.ComputeDamagePlumes(
            d.EngineDamage, d.StructuralFraction, d.FuelDamage,
            d.Smoke, d.Fire, sim.CoolantC, d.EngineSeized, remainingFuelKg);

        Basis airBasis = aircraftXform.Basis;
        float speedMs = (float)Math.Max(sim.Telemetry.SpeedMs, 25.0);
        bool hasExplicitFire = airDmg.MaxFireIntensity() > 0.01 || (airDmg.BurningMask & 0x7Fu) != 0u;
        bool hasPerEngineState = false;
        for (int e = 0; e < _engineCount; e++)
        {
            if (airDmg.EngineIntegrityAt(e) < 0.99 || airDmg.EngineCoolantLevel(e) < 0.99
                || airDmg.EngineOilLevel(e) < 0.99 || airDmg.EngineFireIntensity(e) > 0.01
                || (airDmg.BurningMask & (1u << (3 + e))) != 0u
                || sim.EngineFailedAt(e) || sim.EngineCoolantAt(e) >= 132.0)
            {
                hasPerEngineState = true;
                break;
            }
        }

        float peakFire = 0.0f, fireWeightSum = 0.0f;
        Vector3 fireCentroidSum = Vector3.Zero;

        if (_isSpitfireMk9)
        {
            UpdateLegacySingleEngineRibbons(aircraftXform, speedMs, dt, legacy);
            float eng0Fire = MathF.Max(
                (float)airDmg.EngineFireIntensity(0),
                (airDmg.BurningMask & (1u << 3)) != 0u ? AirframeDamageVisualModel.RemoteBurningFallbackIntensity : 0.0f);
            if (!hasExplicitFire) eng0Fire = MathF.Max(eng0Fire, legacy.EngineFireIntensity);
            if (eng0Fire > 0.02f)
            {
                AccumulateFireSource(0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin), eng0Fire, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                EmitFireTongues(0, aircraftXform, aircraftVelWorld, airBasis, dt, eng0Fire, true, Vector3.Zero);
            }
        }
        else
        {
            for (int e = 0; e < _engineCount; e++)
            {
                double engDmg = 1.0 - airDmg.EngineIntegrityAt(e);
                double fluidLoss = Math.Max(1.0 - airDmg.EngineCoolantLevel(e), 1.0 - airDmg.EngineOilLevel(e));
                double coolC = e < sim.EngineCount ? sim.EngineCoolantAt(e) : sim.CoolantC;
                bool seized = e < sim.EngineCount && sim.EngineFailedAt(e);
                var engPlume = SpitfireCombatFxModel.ComputeDamagePlumes(
                    Math.Max(engDmg, fluidLoss * 0.7), d.StructuralFraction, 0.0, d.Smoke, 0.0, coolC, seized, remainingFuelKg);

                float glycol = engPlume.GlycolIntensity, oil = engPlume.OilSmokeIntensity;
                if (!hasPerEngineState && e == 0)
                {
                    glycol = MathF.Max(glycol, legacy.GlycolIntensity);
                    oil = MathF.Max(oil, legacy.OilSmokeIntensity);
                }

                float engFire = (float)airDmg.EngineFireIntensity(e);
                if (engFire <= 0.01f && (airDmg.BurningMask & (1u << (3 + e))) != 0u)
                    engFire = AirframeDamageVisualModel.RemoteBurningFallbackIntensity;
                if (!hasExplicitFire && e == 0) engFire = MathF.Max(engFire, legacy.EngineFireIntensity);
                if (engFire > 0.05f) oil = MathF.Max(oil, 0.65f * engFire);

                UpdateDamageRibbon(ref _engineGlycol[e], aircraftXform * _engineGlycolAnchors[e], glycol, speedMs, dt, 0.022f, 1.65f, 1.15f, 0.65f);
                UpdateDamageRibbon(ref _engineOil[e], aircraftXform * _engineOilAnchors[e], oil, speedMs, dt, 0.028f, 2.10f, 1.55f, 0.80f);
                if (engFire > 0.02f)
                {
                    AccumulateFireSource(_engineFireAnchors[e], engFire, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                    EmitFireTongues(e, aircraftXform, aircraftVelWorld, airBasis, dt, engFire, false, _engineFireAnchors[e]);
                }
            }
        }

        // Fuel-zone fires (Main=0, WingL=1, WingR=2) and finite-fuel atomized mist ribbons (kind = 4.0f).
        for (int z = 0; z < MaxFuelZones; z++)
        {
            float zoneFire = AirframeDamageVisualModel.ComputeZoneFireIntensity(z, airDmg.BurningMask, airDmg.ZoneFire(z));
            if (zoneFire > 0.02f)
            {
                AccumulateFireSource(_fuelTankAnchors[z], zoneFire, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                EmitFireTongues(MaxEngines + z, aircraftXform, aircraftVelWorld, airBasis, dt, zoneFire, false, _fuelTankAnchors[z]);
            }

            float leakIntensity = airDmg.IsTankActivelyLeaking(z, remainingFuelKg)
                ? SpitfireCombatFxModel.ComputeFuelLeakMistIntensity(airDmg.TankLeakAreaCm2(z), airDmg.TankFuelFraction(z), remainingFuelKg)
                : 0.0f;
            UpdateDamageRibbon(ref _fuelLeaks[z], aircraftXform * _fuelTankAnchors[z], leakIntensity, speedMs, dt, 0.022f, 1.35f, -0.35f, 0.25f);
        }

        _lastEngineFireIntensity = peakFire;
        if (fireWeightSum > 1e-4f) _lastFireCentroidLocal = fireCentroidSum / fireWeightSum;
    }

    private void UpdateLegacySingleEngineRibbons(
        Transform3D aircraftXform, float speedMs, float dt, SpitfireCombatFxModel.DamagePlumeState state)
    {
        const float glycolLifetime = 1.65f;
        bool anyGlycolAlive = _glycolCount > 0 && AgeRing(_glycolStbd, _glycolCount, dt / glycolLifetime, dt, 1.15f, 0.65f);
        if (_glycolCount > 0) AgeRing(_glycolPort, _glycolCount, dt / glycolLifetime, dt, 0.95f, 0.55f);
        if (!anyGlycolAlive && state.GlycolIntensity <= 0.02f) { _glycolCount = 0; _glycolHead = -1; }
        else if ((_glycolSampleAccum += dt) >= 0.022f)
        {
            _glycolSampleAccum = 0.0f;
            _glycolDistU += speedMs * 0.022f;
            _glycolHead = (_glycolHead + 1) % DamageRibbonSamples;
            _glycolStbd[_glycolHead] = new TrailSample { Pos = aircraftXform * _stbdRadiatorExit, Age = 0.0f, Intensity = state.GlycolIntensity, DistU = _glycolDistU, Valid = true };
            _glycolPort[_glycolHead] = new TrailSample { Pos = aircraftXform * _portRadiatorExit, Age = 0.0f, Intensity = state.GlycolIntensity > 0.35f ? state.GlycolIntensity * 0.45f : 0.0f, DistU = _glycolDistU + 7.3f, Valid = true };
            if (_glycolCount < DamageRibbonSamples) _glycolCount++;
        }

        UpdateDamageRibbonSamples(_oilSmoke, ref _oilHead, ref _oilCount, ref _oilSampleAccum, ref _oilDistU,
            aircraftXform * _engineCowlSmokeOrigin, state.OilSmokeIntensity, speedMs, dt, 0.028f, 2.10f, 1.55f, 0.80f);
    }

    private static void UpdateDamageRibbon(
        ref DamageRibbonState ribbon, Vector3 liveWorldPos, float intensity, float speedMs, float dt,
        float interval, float lifetime, float buoyancyY, float swayAmp) =>
        UpdateDamageRibbonSamples(ribbon.Samples, ref ribbon.Head, ref ribbon.Count, ref ribbon.Accum, ref ribbon.DistU,
            liveWorldPos, intensity, speedMs, dt, interval, lifetime, buoyancyY, swayAmp);

    private static void UpdateDamageRibbonSamples(
        TrailSample[] ring, ref int head, ref int count, ref float accum, ref float distU,
        Vector3 liveWorldPos, float intensity, float speedMs, float dt,
        float interval, float lifetime, float buoyancyY, float swayAmp)
    {
        bool anyAlive = count > 0 && AgeRing(ring, count, dt / lifetime, dt, buoyancyY, swayAmp);
        if (!anyAlive && intensity <= 0.02f) { count = 0; head = -1; return; }
        if ((accum += dt) < interval) return;
        accum = 0.0f;
        distU += speedMs * interval;
        head = (head + 1) % DamageRibbonSamples;
        ring[head] = new TrailSample { Pos = liveWorldPos, Age = 0.0f, Intensity = intensity, DistU = distU, Valid = true };
        if (count < DamageRibbonSamples) count++;
    }

    private static void AccumulateFireSource(
        Vector3 localAnchor, float intensity, ref float peakFire, ref float weightSum, ref Vector3 centroidSum)
    {
        if (intensity > peakFire) peakFire = intensity;
        weightSum += intensity;
        centroidSum += localAnchor * intensity;
    }

    private void EmitFireTongues(
        int sourceIdx, Transform3D aircraftXform, Vector3 aircraftVelWorld, Basis airBasis,
        float dt, float intensity, bool useSpitfireTwin, Vector3 localOrigin)
    {
        _fireSourceAccum[sourceIdx] += dt * Mathf.Lerp(18.0f, 36.0f, intensity);
        int count = Math.Min((int)_fireSourceAccum[sourceIdx], 3);
        _fireSourceAccum[sourceIdx] -= count;
        for (int i = 0; i < count; i++)
        {
            Vector3 origin = useSpitfireTwin ? ((i & 1) == 0 ? _engineFirePortOrigin : _engineFireStbdOrigin) : localOrigin;
            origin += new Vector3((NextFloat() - 0.5f) * 0.16f, (NextFloat() - 0.5f) * 0.12f, (NextFloat() - 0.5f) * 0.30f);
            Vector3 puffVel = aircraftVelWorld * 0.78f + airBasis * new Vector3((NextFloat() - 0.5f) * 1.2f, 0.35f + NextFloat() * 0.6f, 2.8f);
            SpawnPlume(aircraftXform * origin, puffVel, 0.22f + NextFloat() * 0.12f,
                (0.38f + 0.26f * intensity) * _damageWidthScale, (1.05f + 0.65f * intensity) * _damageWidthScale,
                kind: 3.0f, opacity: 0.78f + 0.22f * intensity);
        }
    }

    private void UploadDamageRibbons(Transform3D aircraftXform, ref int segCount)
    {
        if (_isSpitfireMk9)
        {
            if (_glycolCount >= 2 && _glycolHead >= 0)
            {
                AppendLiveTip(_glycolStbd, _glycolHead, aircraftXform * _stbdRadiatorExit, 2.0f, 0.36f * _damageWidthScale, 2.95f * _damageWidthScale, ref segCount);
                AppendRibbon(_glycolStbd, _glycolHead, _glycolCount, DamageRibbonSamples, 2.0f, 0.36f * _damageWidthScale, 2.95f * _damageWidthScale, ref segCount);
                AppendLiveTip(_glycolPort, _glycolHead, aircraftXform * _portRadiatorExit, 2.0f, 0.22f * _damageWidthScale, 1.85f * _damageWidthScale, ref segCount);
                AppendRibbon(_glycolPort, _glycolHead, _glycolCount, DamageRibbonSamples, 2.0f, 0.22f * _damageWidthScale, 1.85f * _damageWidthScale, ref segCount);
            }
            if (_oilCount >= 2 && _oilHead >= 0)
            {
                AppendLiveTip(_oilSmoke, _oilHead, aircraftXform * _engineCowlSmokeOrigin, 3.0f, 0.42f * _damageWidthScale, 3.60f * _damageWidthScale, ref segCount);
                AppendRibbon(_oilSmoke, _oilHead, _oilCount, DamageRibbonSamples, 3.0f, 0.42f * _damageWidthScale, 3.60f * _damageWidthScale, ref segCount);
            }
        }
        else
        {
            for (int e = 0; e < _engineCount; e++)
            {
                if (_engineGlycol[e].Count >= 2 && _engineGlycol[e].Head >= 0)
                {
                    AppendLiveTip(_engineGlycol[e].Samples, _engineGlycol[e].Head, aircraftXform * _engineGlycolAnchors[e], 2.0f, 0.34f * _damageWidthScale, 2.75f * _damageWidthScale, ref segCount);
                    AppendRibbon(_engineGlycol[e].Samples, _engineGlycol[e].Head, _engineGlycol[e].Count, DamageRibbonSamples, 2.0f, 0.34f * _damageWidthScale, 2.75f * _damageWidthScale, ref segCount);
                }
                if (_engineOil[e].Count >= 2 && _engineOil[e].Head >= 0)
                {
                    AppendLiveTip(_engineOil[e].Samples, _engineOil[e].Head, aircraftXform * _engineOilAnchors[e], 3.0f, 0.40f * _damageWidthScale, 3.45f * _damageWidthScale, ref segCount);
                    AppendRibbon(_engineOil[e].Samples, _engineOil[e].Head, _engineOil[e].Count, DamageRibbonSamples, 3.0f, 0.40f * _damageWidthScale, 3.45f * _damageWidthScale, ref segCount);
                }
            }
        }

        float fStart = 0.14f * _damageWidthScale, fEnd = 1.05f * _damageWidthScale;
        for (int z = 0; z < MaxFuelZones; z++)
        {
            if (_fuelLeaks[z].Count >= 2 && _fuelLeaks[z].Head >= 0)
            {
                AppendLiveTip(_fuelLeaks[z].Samples, _fuelLeaks[z].Head, aircraftXform * _fuelTankAnchors[z], 4.0f, fStart, fEnd, ref segCount);
                AppendRibbon(_fuelLeaks[z].Samples, _fuelLeaks[z].Head, _fuelLeaks[z].Count, DamageRibbonSamples, 4.0f, fStart, fEnd, ref segCount);
            }
        }
    }
}
