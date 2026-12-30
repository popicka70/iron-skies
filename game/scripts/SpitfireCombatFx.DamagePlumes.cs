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
    private readonly float[] _oilMistAccum = new float[MaxEngines];
    private readonly float[] _extinguisherAccum = new float[MaxEngines];
    private bool _damageAnchorsInit;
    private bool _hasRemotePrevOrigin;
    private Vector3 _remotePrevOrigin;
    private Vector3 _lastFireCentroidLocal;

    public bool HasActiveDamagePlumes
    {
        get
        {
            if (_anyPlumesActive || _glycolCount > 0 || _oilCount > 0)
            {
                return true;
            }
            for (int e = 0; e < _engineCount; e++)
            {
                if (_engineGlycol[e].Count > 0 || _engineOil[e].Count > 0)
                {
                    return true;
                }
            }
            for (int z = 0; z < MaxFuelZones; z++)
            {
                if (_fuelLeaks[z].Count > 0)
                {
                    return true;
                }
            }
            return false;
        }
    }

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

    private void InitDamageAnchors(AircraftSimulator sim) =>
        InitDamageAnchorsFromLayout(sim.HitboxLayout);

    private void InitDamageAnchorsFromLayout(AirframeHitboxLayout? layout)
    {
        _damageAnchorsInit = true;

        Span<AirframeDamageVisualModel.AnchorSpec> tanks = stackalloc AirframeDamageVisualModel.AnchorSpec[MaxFuelZones];
        int tankCount = layout is not null ? AirframeDamageVisualModel.FillTankAnchors(tanks, layout) : 0;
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
        int engCount = layout is not null ? AirframeDamageVisualModel.FillEngineAnchors(engines, layout, _engineCount) : 0;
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
        Array.Clear(_oilMistAccum);
        Array.Clear(_extinguisherAccum);
        _hasRemotePrevOrigin = false;
        _lastFireCentroidLocal = 0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin);
    }

    /// <summary>
    /// Drives cooling-correct damage ribbons, pressurized oil mist, continuous unlatched fire tongues,
    /// fuel-leak mist, and CO2/Graviner extinguisher discharge puffs for a remote multiplayer aircraft
    /// from its replicated <see cref="AirframeDamageState"/> (0 B/frame, Spec 0160).
    /// </summary>
    public void UpdateRemoteDamagePlumes(
        AircraftDefinition definition,
        AirframeDamageState airDmg,
        Transform3D aircraftXform,
        Vector3 aircraftVelWorld,
        double speedMsRaw,
        double delta,
        AirframeHitboxLayout? hitboxLayout = null,
        double legacyEngineDamage = 0.0,
        double legacyStructuralFraction = 1.0,
        double legacyFire = 0.0)
    {
        if (delta <= 0.0 || !double.IsFinite(delta))
        {
            return;
        }

        byte extActiveMask = airDmg.EngineExtinguisherActiveMask;
        bool anyActive = HasActiveDamagePlumes;
        if (!anyActive && airDmg.IsIntact && extActiveMask == 0
            && legacyEngineDamage <= 0.01 && legacyStructuralFraction >= 0.99 && legacyFire <= 0.01)
        {
            return;
        }

        if (!_damageAnchorsInit)
        {
            if (!_isSpitfireMk9 && !_boundsResolvedFromModel)
            {
                _bounds = FleetCombatFxModel.AirframeFxBounds.FromDimensions(
                    definition.WingSpanM, definition.MeanChordM, definition.FuselageLengthM);
                float meanChord = double.IsFinite(definition.MeanChordM) && definition.MeanChordM > 0.5
                    ? (float)definition.MeanChordM
                    : 2.4f;
                ApplyAnchorsFromBounds(meanChord);
            }
            InitDamageAnchorsFromLayout(hitboxLayout);
        }

        float dt = (float)Math.Min(delta, 0.1);
        _fxTimeSec += dt;
        SyncRemoteFloatingOrigin(aircraftXform.Origin);
        UpdateSunUniforms();

        _lastEngineFireIntensity = 0.0f;
        var legacy = SpitfireCombatFxModel.ComputeDamagePlumes(
            legacyEngineDamage, legacyStructuralFraction, fuelDamage: 0.0,
            smoke: 0.0, fire: legacyFire, coolantC: 75.0, engineSeized: false, remainingFuelKg: 100.0);

        Basis airBasis = aircraftXform.Basis;
        float speedMs = (float)Math.Max(double.IsFinite(speedMsRaw) ? speedMsRaw : aircraftVelWorld.Length(), 25.0);
        bool useLegacyFireFallback = airDmg.IsIntact;
        bool hasPerEngineState = !airDmg.IsIntact || extActiveMask != 0;

        float peakFire = 0.0f, peakZoneFire = 0.0f, fireWeightSum = 0.0f;
        Vector3 fireCentroidSum = Vector3.Zero;

        for (int z = 0; z < MaxFuelZones; z++)
        {
            float zoneFire = AirframeDamageVisualModel.ComputeContinuousZoneFireIntensity(z, airDmg.ZoneFire(z));
            if (zoneFire > peakZoneFire) peakZoneFire = zoneFire;
            if (zoneFire > 0.02f)
            {
                AccumulateFireSource(_fuelTankAnchors[z], zoneFire, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                EmitFireTongues(MaxEngines + z, aircraftXform, aircraftVelWorld, airBasis, dt, zoneFire, false, _fuelTankAnchors[z]);
            }

            float leakIntensity = 0.0f;
            if (airDmg.TankLeakAreaCm2(z) > 0.0 && airDmg.TankFuelFraction(z) > 0.0)
            {
                leakIntensity = SpitfireCombatFxModel.ComputeFuelLeakMistIntensity(
                    airDmg.TankLeakAreaCm2(z), airDmg.TankFuelFraction(z), 100.0) * 0.62f;
            }
            else if ((airDmg.BurningMask & (1u << (8 + z))) != 0u && airDmg.TankFuelFraction(z) > 0.0)
            {
                leakIntensity = 0.42f;
            }
            UpdateDamageRibbon(ref _fuelLeaks[z], aircraftXform * _fuelTankAnchors[z], leakIntensity, speedMs, dt, 0.022f, 1.25f, -0.35f, 0.22f);
        }

        EngineDefinition[] units = definition.EngineUnits;
        if (_isSpitfireMk9)
        {
            CoolingType coolType0 = units.Length > 0 ? units[0].CoolingType : airDmg.EngineCoolingTypeAt(0);
            bool seized0 = airDmg.EngineIntegrityAt(0) <= 0.05
                || (coolType0 != CoolingType.Rocket && airDmg.EngineOilLevel(0) <= 0.01);
            bool ext0 = (extActiveMask & 1) != 0;
            var plume0 = AirframeDamageVisualModel.ComputeEnginePlumes(
                coolType0, airDmg.EngineIntegrityAt(0),
                airDmg.EngineCoolantLevel(0), airDmg.EngineCoolantLeakRateAt(0),
                airDmg.EngineOilLevel(0), airDmg.EngineOilLeakRateAt(0),
                75.0, seized0, airDmg.EngineFireIntensity(0), peakZoneFire, ext0,
                !hasPerEngineState ? legacy.GlycolIntensity : 0.0f,
                !hasPerEngineState ? legacy.OilSmokeIntensity : 0.0f,
                legacy.EngineFireIntensity, useLegacyFireFallback);

            var spitPlume = new SpitfireCombatFxModel.DamagePlumeState(
                plume0.GlycolSteamIntensity, plume0.OilSmokeIntensity, plume0.FireIntensity, seized0);
            UpdateLegacySingleEngineRibbons(aircraftXform, speedMs, dt, spitPlume);
            if (plume0.OilMistIntensity > 0.02f)
            {
                EmitOilMistPuffs(0, aircraftXform, aircraftVelWorld, airBasis, dt, plume0.OilMistIntensity, _engineCowlSmokeOrigin);
            }
            if (plume0.ExtinguisherPuffIntensity > 0.02f)
            {
                EmitExtinguisherPuffs(0, aircraftXform, aircraftVelWorld, airBasis, dt, plume0.ExtinguisherPuffIntensity, _engineCowlSmokeOrigin);
            }
            if (plume0.FireIntensity > 0.02f)
            {
                AccumulateFireSource(0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin), plume0.FireIntensity, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                EmitFireTongues(0, aircraftXform, aircraftVelWorld, airBasis, dt, plume0.FireIntensity, true, Vector3.Zero);
            }
        }
        else
        {
            for (int e = 0; e < _engineCount; e++)
            {
                CoolingType coolType = e < units.Length ? units[e].CoolingType : airDmg.EngineCoolingTypeAt(e);
                bool seized = airDmg.EngineIntegrityAt(e) <= 0.05
                    || (coolType != CoolingType.Rocket && airDmg.EngineOilLevel(e) <= 0.01);
                bool extActive = (extActiveMask & (1 << e)) != 0;
                bool applyLegacy = !hasPerEngineState && e == 0;
                var plume = AirframeDamageVisualModel.ComputeEnginePlumes(
                    coolType, airDmg.EngineIntegrityAt(e),
                    airDmg.EngineCoolantLevel(e), airDmg.EngineCoolantLeakRateAt(e),
                    airDmg.EngineOilLevel(e), airDmg.EngineOilLeakRateAt(e),
                    75.0, seized, airDmg.EngineFireIntensity(e), e == 0 ? peakZoneFire : 0.0, extActive,
                    applyLegacy ? legacy.GlycolIntensity : 0.0f,
                    applyLegacy ? legacy.OilSmokeIntensity : 0.0f,
                    e == 0 ? legacy.EngineFireIntensity : 0.0f,
                    useLegacyFireFallback && e == 0);

                UpdateDamageRibbon(ref _engineGlycol[e], aircraftXform * _engineGlycolAnchors[e], plume.GlycolSteamIntensity, speedMs, dt, 0.022f, 1.65f, 1.15f, 0.65f);
                UpdateDamageRibbon(ref _engineOil[e], aircraftXform * _engineOilAnchors[e], plume.OilSmokeIntensity, speedMs, dt, 0.028f, 2.10f, 1.55f, 0.80f);
                if (plume.OilMistIntensity > 0.02f)
                {
                    EmitOilMistPuffs(e, aircraftXform, aircraftVelWorld, airBasis, dt, plume.OilMistIntensity, _engineOilAnchors[e]);
                }
                if (plume.ExtinguisherPuffIntensity > 0.02f)
                {
                    EmitExtinguisherPuffs(e, aircraftXform, aircraftVelWorld, airBasis, dt, plume.ExtinguisherPuffIntensity, _engineOilAnchors[e]);
                }
                if (plume.FireIntensity > 0.02f)
                {
                    AccumulateFireSource(_engineFireAnchors[e], plume.FireIntensity, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                    EmitFireTongues(e, aircraftXform, aircraftVelWorld, airBasis, dt, plume.FireIntensity, false, _engineFireAnchors[e]);
                }
            }
        }

        _lastEngineFireIntensity = peakFire;
        if (fireWeightSum > 1e-4f) _lastFireCentroidLocal = fireCentroidSum / fireWeightSum;
        UpdateCombatLight();
        UploadRibbons(aircraftXform);
        UploadPlumes(dt);
    }

    private void SyncRemoteFloatingOrigin(Vector3 currentOrigin)
    {
        if (!_hasRemotePrevOrigin)
        {
            _hasRemotePrevOrigin = true;
            _remotePrevOrigin = currentOrigin;
            return;
        }

        Vector3 delta = currentOrigin - _remotePrevOrigin;
        _remotePrevOrigin = currentOrigin;
        float distSq = delta.LengthSquared();
        if (distSq <= 250_000.0f)
        {
            return;
        }

        if (distSq <= 40_000_000.0f)
        {
            ShiftDamagePlumeRings(delta);
            if (_anyPlumesActive)
            {
                for (int i = 0; i < MaxPlumes; i++)
                {
                    if (_plumes[i].Active) _plumes[i].Pos += delta;
                }
            }
        }
        else
        {
            ResetDamagePlumeState();
            Array.Clear(_plumes);
            _anyPlumesActive = false;
        }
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
            && airDmg.EngineExtinguisherActiveMask == 0
            && d.EngineDamage <= 0.01 && d.StructuralFraction >= 0.99
            && d.Smoke <= 0.01 && d.Fire <= 0.01 && !d.EngineSeized
            && sim.CoolantC < 130.0) return;

        var legacy = SpitfireCombatFxModel.ComputeDamagePlumes(
            d.EngineDamage, d.StructuralFraction, d.FuelDamage,
            d.Smoke, d.Fire, sim.CoolantC, d.EngineSeized, remainingFuelKg);

        Basis airBasis = aircraftXform.Basis;
        float speedMs = (float)Math.Max(sim.Telemetry.SpeedMs, 25.0);
        byte extActiveMask = airDmg.EngineExtinguisherActiveMask;
        bool useLegacyFireFallback = airDmg.IsIntact;
        bool hasPerEngineState = !airDmg.IsIntact || extActiveMask != 0;
        for (int e = 0; e < _engineCount && !hasPerEngineState; e++)
        {
            if (airDmg.EngineIntegrityAt(e) < 0.99 || airDmg.EngineCoolantLevel(e) < 0.99
                || airDmg.EngineOilLevel(e) < 0.99 || airDmg.EngineFireIntensity(e) > 0.005
                || airDmg.EngineCoolantLeakRateAt(e) > 1e-5 || airDmg.EngineOilLeakRateAt(e) > 1e-5
                || sim.EngineFailedAt(e) || sim.EngineCoolantAt(e) >= 132.0)
            {
                hasPerEngineState = true;
            }
        }

        float peakFire = 0.0f, peakZoneFire = 0.0f, fireWeightSum = 0.0f;
        Vector3 fireCentroidSum = Vector3.Zero;

        // Fuel-zone fires (Main=0, WingL=1, WingR=2) driven by continuous intensity and atomized mist ribbons (kind = 4.0f).
        for (int z = 0; z < MaxFuelZones; z++)
        {
            float zoneFire = AirframeDamageVisualModel.ComputeContinuousZoneFireIntensity(z, airDmg.ZoneFire(z));
            if (zoneFire > peakZoneFire) peakZoneFire = zoneFire;
            if (zoneFire > 0.02f)
            {
                AccumulateFireSource(_fuelTankAnchors[z], zoneFire, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                EmitFireTongues(MaxEngines + z, aircraftXform, aircraftVelWorld, airBasis, dt, zoneFire, false, _fuelTankAnchors[z]);
            }

            float leakIntensity = 0.0f;
            if (airDmg.IsTankActivelyLeaking(z, remainingFuelKg))
            {
                leakIntensity = SpitfireCombatFxModel.ComputeFuelLeakMistIntensity(
                    airDmg.TankLeakAreaCm2(z), airDmg.TankFuelFraction(z), remainingFuelKg) * 0.62f;
            }
            else if (remainingFuelKg > 0.0 && (airDmg.BurningMask & (1u << (8 + z))) != 0u)
            {
                leakIntensity = 0.42f;
            }
            UpdateDamageRibbon(ref _fuelLeaks[z], aircraftXform * _fuelTankAnchors[z], leakIntensity, speedMs, dt, 0.022f, 1.25f, -0.35f, 0.22f);
        }

        if (_isSpitfireMk9)
        {
            CoolingType coolType0 = sim.Definition.EngineUnits.Length > 0
                ? sim.Definition.EngineUnits[0].CoolingType
                : airDmg.EngineCoolingTypeAt(0);
            double cool0C = sim.EngineCount > 0 ? sim.EngineCoolantAt(0) : sim.CoolantC;
            bool seized0 = d.EngineSeized || (sim.EngineCount > 0 && sim.EngineFailedAt(0));
            bool ext0 = (extActiveMask & 1) != 0;
            var plume0 = AirframeDamageVisualModel.ComputeEnginePlumes(
                coolType0, airDmg.EngineIntegrityAt(0),
                airDmg.EngineCoolantLevel(0), airDmg.EngineCoolantLeakRateAt(0),
                airDmg.EngineOilLevel(0), airDmg.EngineOilLeakRateAt(0),
                cool0C, seized0, airDmg.EngineFireIntensity(0), peakZoneFire, ext0,
                legacy.GlycolIntensity, legacy.OilSmokeIntensity, legacy.EngineFireIntensity, useLegacyFireFallback);

            var spitPlume = new SpitfireCombatFxModel.DamagePlumeState(
                plume0.GlycolSteamIntensity, plume0.OilSmokeIntensity, plume0.FireIntensity, seized0);
            UpdateLegacySingleEngineRibbons(aircraftXform, speedMs, dt, spitPlume);
            if (plume0.OilMistIntensity > 0.02f)
            {
                EmitOilMistPuffs(0, aircraftXform, aircraftVelWorld, airBasis, dt, plume0.OilMistIntensity, _engineCowlSmokeOrigin);
            }
            if (plume0.ExtinguisherPuffIntensity > 0.02f)
            {
                EmitExtinguisherPuffs(0, aircraftXform, aircraftVelWorld, airBasis, dt, plume0.ExtinguisherPuffIntensity, _engineCowlSmokeOrigin);
            }
            if (plume0.FireIntensity > 0.02f)
            {
                AccumulateFireSource(0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin), plume0.FireIntensity, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                EmitFireTongues(0, aircraftXform, aircraftVelWorld, airBasis, dt, plume0.FireIntensity, true, Vector3.Zero);
            }
        }
        else
        {
            EngineDefinition[] units = sim.Definition.EngineUnits;
            for (int e = 0; e < _engineCount; e++)
            {
                CoolingType coolType = e < units.Length ? units[e].CoolingType : airDmg.EngineCoolingTypeAt(e);
                double coolC = e < sim.EngineCount ? sim.EngineCoolantAt(e) : sim.CoolantC;
                bool seized = e < sim.EngineCount && sim.EngineFailedAt(e);
                bool extActive = (extActiveMask & (1 << e)) != 0;
                bool applyLegacy = !hasPerEngineState && e == 0;
                var plume = AirframeDamageVisualModel.ComputeEnginePlumes(
                    coolType, airDmg.EngineIntegrityAt(e),
                    airDmg.EngineCoolantLevel(e), airDmg.EngineCoolantLeakRateAt(e),
                    airDmg.EngineOilLevel(e), airDmg.EngineOilLeakRateAt(e),
                    coolC, seized, airDmg.EngineFireIntensity(e), e == 0 ? peakZoneFire : 0.0, extActive,
                    applyLegacy ? legacy.GlycolIntensity : 0.0f,
                    applyLegacy ? legacy.OilSmokeIntensity : 0.0f,
                    e == 0 ? legacy.EngineFireIntensity : 0.0f,
                    useLegacyFireFallback && e == 0);

                UpdateDamageRibbon(ref _engineGlycol[e], aircraftXform * _engineGlycolAnchors[e], plume.GlycolSteamIntensity, speedMs, dt, 0.022f, 1.65f, 1.15f, 0.65f);
                UpdateDamageRibbon(ref _engineOil[e], aircraftXform * _engineOilAnchors[e], plume.OilSmokeIntensity, speedMs, dt, 0.028f, 2.10f, 1.55f, 0.80f);
                if (plume.OilMistIntensity > 0.02f)
                {
                    EmitOilMistPuffs(e, aircraftXform, aircraftVelWorld, airBasis, dt, plume.OilMistIntensity, _engineOilAnchors[e]);
                }
                if (plume.ExtinguisherPuffIntensity > 0.02f)
                {
                    EmitExtinguisherPuffs(e, aircraftXform, aircraftVelWorld, airBasis, dt, plume.ExtinguisherPuffIntensity, _engineOilAnchors[e]);
                }
                if (plume.FireIntensity > 0.02f)
                {
                    AccumulateFireSource(_engineFireAnchors[e], plume.FireIntensity, ref peakFire, ref fireWeightSum, ref fireCentroidSum);
                    EmitFireTongues(e, aircraftXform, aircraftVelWorld, airBasis, dt, plume.FireIntensity, false, _engineFireAnchors[e]);
                }
            }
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
        _fireSourceAccum[sourceIdx] += dt * Mathf.Lerp(70.0f, 110.0f, intensity);
        int count = Math.Min((int)_fireSourceAccum[sourceIdx], 5);
        _fireSourceAccum[sourceIdx] -= count;
        float stepBack = MathF.Min(dt, 0.06f);
        for (int i = 0; i < count; i++)
        {
            Vector3 origin = useSpitfireTwin ? ((i & 1) == 0 ? _engineFirePortOrigin : _engineFireStbdOrigin) : localOrigin;
            origin += new Vector3((NextFloat() - 0.5f) * 0.10f, (NextFloat() - 0.5f) * 0.08f, (NextFloat() - 0.5f) * 0.18f);
            float velFactor = 0.93f + NextFloat() * 0.03f;
            float aftJet = 1.1f + NextFloat() * 0.7f;
            Vector3 puffVel = aircraftVelWorld * velFactor + airBasis * new Vector3((NextFloat() - 0.5f) * 0.65f, 0.20f + NextFloat() * 0.35f, aftJet);
            float frac = count > 1 ? (i + NextFloat() * 0.35f) / count : 0.0f;
            Vector3 relDrift = -(1.0f - velFactor) * aircraftVelWorld + airBasis * new Vector3(0.0f, 0.0f, aftJet);
            SpawnPlume(aircraftXform * origin + relDrift * (frac * stepBack), puffVel, 0.11f + NextFloat() * 0.07f,
                (0.24f + 0.14f * intensity) * _damageWidthScale, (0.38f + 0.17f * intensity) * _damageWidthScale,
                kind: 3.0f, opacity: 0.78f + 0.22f * intensity);
        }
    }

    private void EmitOilMistPuffs(
        int engineIndex, Transform3D aircraftXform, Vector3 aircraftVelWorld, Basis airBasis,
        float dt, float intensity, Vector3 localOrigin)
    {
        _oilMistAccum[engineIndex] += dt * Mathf.Lerp(26.0f, 54.0f, intensity);
        int count = Math.Min((int)_oilMistAccum[engineIndex], 3);
        _oilMistAccum[engineIndex] -= count;
        for (int i = 0; i < count; i++)
        {
            Vector3 origin = localOrigin + new Vector3((NextFloat() - 0.5f) * 0.20f, (NextFloat() - 0.5f) * 0.16f, (NextFloat() - 0.5f) * 0.22f);
            Vector3 puffVel = aircraftVelWorld * (0.86f + NextFloat() * 0.05f)
                + airBasis * new Vector3((NextFloat() - 0.5f) * 1.15f, -0.15f + (NextFloat() - 0.5f) * 0.65f, 2.2f + NextFloat() * 1.4f);
            SpawnPlume(aircraftXform * origin, puffVel, 0.22f + NextFloat() * 0.16f,
                (0.20f + 0.14f * intensity) * _damageWidthScale, (0.62f + 0.36f * intensity) * _damageWidthScale,
                kind: 1.0f, opacity: 0.42f + 0.38f * intensity);
        }
    }

    private void EmitExtinguisherPuffs(
        int engineIndex, Transform3D aircraftXform, Vector3 aircraftVelWorld, Basis airBasis,
        float dt, float intensity, Vector3 localOrigin)
    {
        _extinguisherAccum[engineIndex] += dt * Mathf.Lerp(45.0f, 75.0f, intensity);
        int count = Math.Min((int)_extinguisherAccum[engineIndex], 4);
        _extinguisherAccum[engineIndex] -= count;
        for (int i = 0; i < count; i++)
        {
            float side = (i & 1) == 0 ? -0.34f : 0.34f;
            Vector3 origin = localOrigin + new Vector3(side + (NextFloat() - 0.5f) * 0.14f, (NextFloat() - 0.5f) * 0.18f, 0.18f + NextFloat() * 0.25f);
            Vector3 puffVel = aircraftVelWorld * (0.82f + NextFloat() * 0.06f)
                + airBasis * new Vector3(side * 2.4f + (NextFloat() - 0.5f) * 1.4f, 0.15f + (NextFloat() - 0.5f) * 0.9f, 3.4f + NextFloat() * 2.0f);
            SpawnPlume(aircraftXform * origin, puffVel, 0.24f + NextFloat() * 0.18f,
                0.28f * _damageWidthScale, 1.15f * _damageWidthScale,
                kind: 0.0f, opacity: 0.72f + 0.20f * intensity);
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
                AppendLiveTip(_oilSmoke, _oilHead, aircraftXform * _engineCowlSmokeOrigin, 3.0f, 0.48f * _damageWidthScale, 3.85f * _damageWidthScale, ref segCount);
                AppendRibbon(_oilSmoke, _oilHead, _oilCount, DamageRibbonSamples, 3.0f, 0.48f * _damageWidthScale, 3.85f * _damageWidthScale, ref segCount);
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
                    AppendLiveTip(_engineOil[e].Samples, _engineOil[e].Head, aircraftXform * _engineOilAnchors[e], 3.0f, 0.46f * _damageWidthScale, 3.70f * _damageWidthScale, ref segCount);
                    AppendRibbon(_engineOil[e].Samples, _engineOil[e].Head, _engineOil[e].Count, DamageRibbonSamples, 3.0f, 0.46f * _damageWidthScale, 3.70f * _damageWidthScale, ref segCount);
                }
            }
        }

        float fStart = 0.10f * _damageWidthScale, fEnd = 0.68f * _damageWidthScale;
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
