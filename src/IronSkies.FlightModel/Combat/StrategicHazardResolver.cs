using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Damage/hazard lifecycle stage for one strategic facility component (ADR-0037).</summary>
public enum StrategicComponentStage : byte
{
    Intact = 0,
    Breached = 1,
    BurningOrVenting = 2,
    CookOffPending = 3,
    CatastrophicDestroyed = 4,
}

/// <summary>Replicated kind of secondary strategic hazard detonation or collapse.</summary>
public enum StrategicCascadeKind : byte
{
    PrimarySympathetic = 0,
    SecondaryCookOff = 1,
    BleveFireball = 2,
    ThermalIgnition = 3,
    StructuralCollapse = 4,
    SteamRupture = 5,
}

/// <summary>Secondary blast feedback emitted for adjacent buildings, rails, vehicles, and AAA.</summary>
public readonly record struct StrategicBlastImpulse(
    uint FacilityId,
    ushort ComponentIndex,
    StrategicCascadeKind Kind,
    Vec3 Position,
    double RadiusM,
    double EquivalentTntKg,
    uint Seed);

/// <summary>Overpressure/shrapnel/turbulence hazard applied to a low-flying aircraft near a blast.</summary>
public readonly record struct StrategicAircraftBlastHazard(
    int AircraftIndex,
    double ScaledDistanceZ,
    double OverpressureKpa,
    double NormalizedAirframeDamage,
    double TurbulenceImpulseMs,
    Vec3 BlastPosition);

/// <summary>Compact cascade record for <c>TypeStrategicCascadeEvent = 40</c> wire replication.</summary>
public readonly record struct StrategicCascadeRecord(
    uint FacilityId,
    ushort ComponentIndex,
    StrategicCascadeKind Kind,
    double EquivalentTntKg,
    Vec3 Position,
    bool IsPrimary,
    bool TriggersBleve,
    uint Seed,
    double DurationSec);

/// <summary>Towering smoke beacon slot fed to <c>StrategicPlumeRenderer</c> (capped &lt;= 32).</summary>
public readonly record struct StrategicPlumeAnchor(
    uint FacilityId,
    ushort ComponentIndex,
    HazardPlumeKind Kind,
    Vec3 Position,
    double TargetHeightM,
    double RemainingSeconds,
    double Intensity01,
    uint Seed,
    double ElapsedSeconds = 0.0,
    double FireRadiusM = 14.0);

/// <summary>
/// Standalone zero-allocation strategic hazard and cascade resolver paired alongside
/// <see cref="StructureDamageResolver"/> (Spec 0066 / ADR-0037). Leaves <c>ISST</c> v2,
/// <c>WorldDestructionState</c>, and civilian bombs-and-rockets-only rules completely untouched.
/// Enforces <see cref="MaxPendingCascades"/> = 256 and hard <see cref="MaxCascadeDepth"/> = 4.
/// </summary>
public sealed class StrategicHazardResolver
{
    public const int MaxPendingCascades = 256;
    public const int MaxCascadeDepth = 4;
    public const int MaxActivePlumes = 32;
    public const int MaxDetonationOutputs = 64;
    public const int MaxCascadeOutputs = 64;
    public const int MaxBlastImpulseOutputs = 64;

    private struct RuntimeComponent
    {
        public HazardPropertyProfile Profile;
        public uint FacilityId;
        public ushort ComponentIndex;
        public Vec3 Position;
        public double RadiusM;
        public double HeightM;
        public double OutputWeight;
        public double Integrity01;
        public double ThermalHeat01;
        public double FireTimerSec;
        public double FireElapsedSec;
        public double BleveCountdownSec;
        public bool BleveScheduled;
        public StrategicComponentStage Stage;
        public byte CascadeDepth;
        public ushort Revision;
        public bool Dirty;
        public uint Seed;
    }

    private struct RuntimeFacility
    {
        public uint FacilityId;
        public int ComponentOffset;
        public int ComponentCount;
        public double TotalWeight;
        public double OutputMultiplier;
    }

    private struct PendingCascade
    {
        public bool Active;
        public int ComponentFlatIndex;
        public StrategicCascadeKind Kind;
        public double TimeRemainingSec;
        public double EquivalentTntKg;
        public byte Depth;
        public bool IsPrimary;
        public uint Seed;
    }

    private readonly RuntimeFacility[] _facilities;
    private readonly RuntimeComponent[] _components;
    private readonly PendingCascade[] _queue = new PendingCascade[MaxPendingCascades];
    private readonly DetonationEvent[] _detonations = new DetonationEvent[MaxDetonationOutputs];
    private readonly StrategicBlastImpulse[] _impulses = new StrategicBlastImpulse[MaxBlastImpulseOutputs];
    private readonly StrategicCascadeRecord[] _cascades = new StrategicCascadeRecord[MaxCascadeOutputs];
    private readonly StrategicPlumeAnchor[] _plumes = new StrategicPlumeAnchor[MaxActivePlumes];

    private int _pendingCount;
    private int _queueWriteCursor;
    private int _detonationCount;
    private int _impulseCount;
    private int _cascadeCount;
    private int _plumeCount;
    private DeterministicRandom _rng;

    public StrategicHazardResolver(
        ReadOnlySpan<StrategicFacilitySpec> facilities,
        ReadOnlySpan<Vec3> facilityWorldPositions,
        HazardPropertyCatalog hazards,
        ulong seed = 0x572A_0066_1944_0001UL)
    {
        ArgumentNullException.ThrowIfNull(hazards);
        if (facilities.Length != facilityWorldPositions.Length)
        {
            throw new ArgumentException("facilities and facilityWorldPositions lengths must match.");
        }

        _rng = new DeterministicRandom(seed);
        _facilities = new RuntimeFacility[facilities.Length];

        int totalComp = 0;
        for (int i = 0; i < facilities.Length; i++)
        {
            totalComp += facilities[i].Components.Length;
        }

        _components = new RuntimeComponent[totalComp];
        int cursor = 0;
        for (int f = 0; f < facilities.Length; f++)
        {
            StrategicFacilitySpec fac = facilities[f];
            Vec3 origin = facilityWorldPositions[f];
            double totalWeight = 0.0;

            for (int c = 0; c < fac.Components.Length; c++)
            {
                StrategicComponentSpec cs = fac.Components[c];
                if (!hazards.TryGetProfile(cs.ProfileId, out HazardPropertyProfile? profile) || profile is null)
                {
                    throw new InvalidOperationException($"Unknown hazard profile '{cs.ProfileId}'.");
                }

                double w = cs.OutputWeight > 0.0 ? cs.OutputWeight : profile.BaseOutputWeight;
                totalWeight += w;
                _components[cursor++] = new RuntimeComponent
                {
                    Profile = profile,
                    FacilityId = fac.Id,
                    ComponentIndex = (ushort)c,
                    Position = new Vec3(origin.X + cs.OffsetEastM, origin.Y + cs.OffsetNorthM, origin.Z),
                    RadiusM = cs.RadiusM,
                    HeightM = cs.HeightM,
                    OutputWeight = w,
                    Integrity01 = 1.0,
                    ThermalHeat01 = 0.0,
                    FireTimerSec = 0.0,
                    FireElapsedSec = 0.0,
                    BleveCountdownSec = 0.0,
                    BleveScheduled = false,
                    Stage = StrategicComponentStage.Intact,
                    CascadeDepth = 0,
                    Revision = 1,
                    Dirty = false,
                    Seed = (uint)(_rng.NextUInt64() & 0xFFFF_FFFFUL),
                };
            }

            _facilities[f] = new RuntimeFacility
            {
                FacilityId = fac.Id,
                ComponentOffset = cursor - fac.Components.Length,
                ComponentCount = fac.Components.Length,
                TotalWeight = totalWeight > 0.0 ? totalWeight : 1.0,
                OutputMultiplier = 1.0,
            };
        }
    }

    public int FacilityCount => _facilities.Length;
    public int ComponentCount => _components.Length;
    public int PendingCascadeCount => _pendingCount;
    public int DroppedCascadeCount { get; private set; }
    public int ActivePlumeCount => _plumeCount;

    public int FindFacilityIndex(uint facilityId)
    {
        for (int i = 0; i < _facilities.Length; i++)
        {
            if (_facilities[i].FacilityId == facilityId)
            {
                return i;
            }
        }

        return -1;
    }

    public double GetFacilityOutputMultiplier(int facilityIndex) => _facilities[facilityIndex].OutputMultiplier;

    public StrategicComponentStage GetComponentStage(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].Stage;

    public double GetComponentIntegrity(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].Integrity01;

    public double GetComponentThermalHeat(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].ThermalHeat01;

    public double GetComponentFireTimer(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].FireTimerSec;

    public double GetComponentFireElapsed(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].FireElapsedSec;

    public uint GetFacilityId(int facilityIndex) => _facilities[facilityIndex].FacilityId;

    public int GetFacilityComponentCount(int facilityIndex) => _facilities[facilityIndex].ComponentCount;

    public Vec3 GetComponentPosition(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].Position;

    public double GetComponentRadius(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].RadiusM;

    public double GetComponentHeight(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].HeightM;

    /// <summary>
    /// Sweeps a projectile segment against all active strategic facility components and applies
    /// cannon/MG incendiary damage to the first intersected component whose profile permits it
    /// (<c>AllowCannonIncendiary</c>, <c>&gt;= 12.7 mm</c>; bunkers and civil buildings unaffected).
    /// Zero allocations.
    /// </summary>
    public bool TryApplyWeaponSegmentHit(
        Vec3 segStartEnu,
        Vec3 segEndEnu,
        double caliberMm,
        bool isIncendiary,
        double rawDamage,
        double penetrationMmRha,
        out uint hitFacilityId,
        out int hitComponentIndex)
    {
        hitFacilityId = 0;
        hitComponentIndex = -1;
        if (caliberMm < 12.7 || !isIncendiary || rawDamage <= 0.0)
        {
            return false;
        }

        Vec3 d = segEndEnu - segStartEnu;
        double segLenSq = d.LengthSquared;
        if (segLenSq <= 1e-9)
        {
            return false;
        }

        double bestT = 2.0;
        int bestFac = -1;
        int bestFlat = -1;

        for (int f = 0; f < _facilities.Length; f++)
        {
            ref readonly RuntimeFacility fac = ref _facilities[f];
            for (int c = 0; c < fac.ComponentCount; c++)
            {
                int flat = fac.ComponentOffset + c;
                ref readonly RuntimeComponent comp = ref _components[flat];
                if (comp.Stage == StrategicComponentStage.CatastrophicDestroyed || !comp.Profile.AllowCannonIncendiary)
                {
                    continue;
                }

                // Vertical cylinder approximation centered on component footprint.
                Vec3 rel = comp.Position - segStartEnu;
                double t = DeterministicMath.Clamp(
                    (rel.X * d.X + rel.Y * d.Y + (rel.Z + comp.HeightM * 0.5) * d.Z) / segLenSq,
                    0.0,
                    1.0);
                double px = segStartEnu.X + d.X * t;
                double py = segStartEnu.Y + d.Y * t;
                double pz = segStartEnu.Z + d.Z * t;
                double dx = px - comp.Position.X;
                double dy = py - comp.Position.Y;
                double rad = DeterministicMath.Max(4.0, comp.RadiusM);
                if (dx * dx + dy * dy > rad * rad)
                {
                    continue;
                }

                if (pz < comp.Position.Z - 2.0 || pz > comp.Position.Z + comp.HeightM + 2.5)
                {
                    continue;
                }

                if (t < bestT)
                {
                    bestT = t;
                    bestFac = f;
                    bestFlat = flat;
                }
            }
        }

        if (bestFlat < 0)
        {
            return false;
        }

        ref RuntimeComponent hit = ref _components[bestFlat];
        double eff = HazardPropertyCatalog.EvaluateWeaponEffectiveness(
            hit.Profile, isCannonOrMg: true, caliberMm, isIncendiary, penetrationMmRha, 0.0, out bool ignite);
        if (eff <= 0.0)
        {
            return false;
        }

        ApplyDamageCore(ref hit, bestFac, rawDamage * eff, ignite, cascadeDepth: 0);
        hitFacilityId = hit.FacilityId;
        hitComponentIndex = hit.ComponentIndex;
        return true;
    }

    public bool IsComponentDirty(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].Dirty;

    public void ClearComponentDirty(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].Dirty = false;

    public bool IsComponentBlevePending(int facilityIndex, int componentIndex) =>
        _components[_facilities[facilityIndex].ComponentOffset + componentIndex].BleveScheduled;

    /// <summary>
    /// Applies cannon/MG fire against a strategic component. Respects <c>AllowCannonIncendiary</c>
    /// and ignores non-incendiary or sub-12.7 mm rounds.
    /// </summary>
    public bool ApplyCannonHit(
        uint facilityId,
        int componentIndex,
        double caliberMm,
        bool isIncendiary,
        double rawDamage,
        double penetrationMmRha)
    {
        if (!TryGetFlatIndex(facilityId, componentIndex, out int flatIdx, out int facIdx))
        {
            return false;
        }

        ref RuntimeComponent comp = ref _components[flatIdx];
        double eff = HazardPropertyCatalog.EvaluateWeaponEffectiveness(
            comp.Profile, isCannonOrMg: true, caliberMm, isIncendiary, penetrationMmRha, 0.0, out bool ignite);
        if (eff <= 0.0)
        {
            return false;
        }

        ApplyDamageCore(ref comp, facIdx, rawDamage * eff, ignite, cascadeDepth: 0);
        return true;
    }

    /// <summary>
    /// Applies a bomb or rocket impact against a strategic component, enforcing
    /// <c>MinPenetrationMm</c> / <c>MinEffectiveExplosiveKg</c> on hardened bunkers/pens.
    /// </summary>
    public bool ApplyOrdnanceHit(
        uint facilityId,
        int componentIndex,
        double rawDamage,
        double penetrationMmRha,
        double effectiveExplosiveKg)
    {
        if (!TryGetFlatIndex(facilityId, componentIndex, out int flatIdx, out int facIdx))
        {
            return false;
        }

        ref RuntimeComponent comp = ref _components[flatIdx];
        double eff = HazardPropertyCatalog.EvaluateWeaponEffectiveness(
            comp.Profile, isCannonOrMg: false, 0.0, isIncendiary: false, penetrationMmRha, effectiveExplosiveKg, out bool ignite);
        if (eff <= 0.0)
        {
            return false;
        }

        ApplyDamageCore(ref comp, facIdx, rawDamage * eff, ignite, cascadeDepth: 0);
        return true;
    }

    /// <summary>
    /// Explicitly enqueues a cascade event, enforcing hard <see cref="MaxCascadeDepth"/> = 4 and
    /// <see cref="MaxPendingCascades"/> = 256. Exposed for deterministic chain/cap verification.
    /// </summary>
    public bool TryEnqueueCascade(
        uint facilityId,
        int componentIndex,
        StrategicCascadeKind kind,
        double delaySec,
        double equivalentTntKg,
        int cascadeDepth,
        bool isPrimary)
    {
        if (!TryGetFlatIndex(facilityId, componentIndex, out int flatIdx, out _))
        {
            return false;
        }

        return EnqueueCascadeInternal(flatIdx, kind, delaySec, equivalentTntKg, cascadeDepth, isPrimary);
    }

    /// <summary>
    /// Advances burning timers, thermal radiation spread (2.5 × radius modulated by
    /// <see cref="SurfaceFlammabilityModel"/>), delayed BLEVEs (20–90 s), and queued sympathetic
    /// cook-offs with zero heap allocations.
    /// </summary>
    public void Step(
        double dt,
        double surfaceWetness01,
        double rainIntensity01,
        double snowCover01,
        ReadOnlySpan<Vec3> aircraftPositions,
        Span<StrategicAircraftBlastHazard> aircraftHazards,
        out int aircraftHazardCount)
    {
        aircraftHazardCount = 0;
        if (!double.IsFinite(dt) || dt <= 0.0)
        {
            return;
        }

        // Reuse Spec 0057 weather gating curve (hydrocarbon oil burns even when damp unless torrential rain).
        SecondaryFireDecision wxEval = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose,
            ExplosiveFillerKind.Tnt,
            ImpactMediumKind.UrbanStructure,
            surfaceWetness01,
            rainIntensity01,
            snowCover01);
        double weatherAtten = wxEval.CanIgnite
            ? DeterministicMath.Clamp(wxEval.IgnitionChanceMultiplier, 0.15, 1.0)
            : 0.15;

        // 1. Advance active fires, BLEVE countdowns, and thermal radiation spread inside each complex.
        for (int f = 0; f < _facilities.Length; f++)
        {
            ref RuntimeFacility fac = ref _facilities[f];
            bool anyBurning = false;

            for (int c = 0; c < fac.ComponentCount; c++)
            {
                int flatIdx = fac.ComponentOffset + c;
                ref RuntimeComponent src = ref _components[flatIdx];

                if (src.FireTimerSec > 0.0)
                {
                    src.FireTimerSec = DeterministicMath.Max(0.0, src.FireTimerSec - dt);
                    src.FireElapsedSec += dt;
                    anyBurning = true;
                }

                if (src.BleveScheduled && src.Stage != StrategicComponentStage.CatastrophicDestroyed)
                {
                    src.BleveCountdownSec -= dt;
                    if (src.BleveCountdownSec <= 0.0)
                    {
                        src.BleveScheduled = false;
                        EnqueueCascadeInternal(
                            flatIdx,
                            StrategicCascadeKind.BleveFireball,
                            delaySec: 0.0,
                            src.Profile.BleveTntKg,
                            src.CascadeDepth + 1,
                            isPrimary: true);
                    }
                }

                if (src.Stage != StrategicComponentStage.BurningOrVenting || src.Profile.ThermalRadiusMultiplier <= 0.0)
                {
                    continue;
                }

                double maxHeatDist = src.RadiusM * src.Profile.ThermalRadiusMultiplier;
                for (int k = 0; k < fac.ComponentCount; k++)
                {
                    if (k == c)
                    {
                        continue;
                    }

                    int dstFlat = fac.ComponentOffset + k;
                    ref RuntimeComponent dst = ref _components[dstFlat];
                    if (dst.Stage != StrategicComponentStage.Intact && dst.Stage != StrategicComponentStage.Breached)
                    {
                        continue;
                    }

                    double d = (dst.Position - src.Position).Length;
                    if (d > maxHeatDist || maxHeatDist <= 0.0)
                    {
                        continue;
                    }

                    double falloff = 1.0 - d / maxHeatDist;
                    double flux = src.Profile.ThermalFluxRate * falloff * falloff * weatherAtten;
                    dst.ThermalHeat01 = DeterministicMath.Clamp(dst.ThermalHeat01 + flux * dt, 0.0, 1.0);
                    if (dst.ThermalHeat01 >= 1.0)
                    {
                        TriggerThermalIgnition(ref dst, dstFlat, f, src.CascadeDepth + 1);
                    }
                }
            }

            if (anyBurning)
            {
                RecomputeOutputMultiplier(ref fac);
            }
        }

        // 2. Process queued sympathetic explosions, secondary cook-offs, and BLEVE ruptures.
        for (int i = 0; i < MaxPendingCascades; i++)
        {
            ref PendingCascade evt = ref _queue[i];
            if (!evt.Active)
            {
                continue;
            }

            evt.TimeRemainingSec -= dt;
            if (evt.TimeRemainingSec > 0.0)
            {
                continue;
            }

            evt.Active = false;
            _pendingCount--;
            ExecuteCascadeEvent(in evt, aircraftPositions, aircraftHazards, ref aircraftHazardCount);
        }

        // 3. Rebuild capped <= 32 towering strategic plume slots.
        RefreshPlumes();
    }

    public int DrainDetonations(Span<DetonationEvent> destination)
    {
        int n = _detonationCount < destination.Length ? _detonationCount : destination.Length;
        for (int i = 0; i < n; i++) destination[i] = _detonations[i];
        _detonationCount = 0;
        return n;
    }

    public int DrainBlastImpulses(Span<StrategicBlastImpulse> destination)
    {
        int n = _impulseCount < destination.Length ? _impulseCount : destination.Length;
        for (int i = 0; i < n; i++) destination[i] = _impulses[i];
        _impulseCount = 0;
        return n;
    }

    public int DrainCascadeRecords(Span<StrategicCascadeRecord> destination)
    {
        int n = _cascadeCount < destination.Length ? _cascadeCount : destination.Length;
        for (int i = 0; i < n; i++) destination[i] = _cascades[i];
        _cascadeCount = 0;
        return n;
    }

    public ReadOnlySpan<StrategicPlumeAnchor> ActivePlumes => _plumes.AsSpan(0, _plumeCount);

    private void ApplyDamageCore(ref RuntimeComponent comp, int facilityIndex, double damage, bool canIgnite, int cascadeDepth)
    {
        if (comp.Stage == StrategicComponentStage.CatastrophicDestroyed || damage <= 0.0)
        {
            return;
        }

        StrategicComponentStage prev = comp.Stage;
        double delta = damage / comp.Profile.MaxHp;
        comp.Integrity01 = DeterministicMath.Clamp(comp.Integrity01 - delta, 0.0, 1.0);
        comp.CascadeDepth = (byte)DeterministicMath.Clamp(cascadeDepth, 0, MaxCascadeDepth);

        if (comp.Integrity01 <= 0.0)
        {
            OnComponentBreachedOrDestroyed(ref comp, facilityIndex, forceDestroyed: true, cascadeDepth);
        }
        else if (comp.Integrity01 <= 0.72)
        {
            if (comp.Stage == StrategicComponentStage.Intact)
            {
                comp.Stage = StrategicComponentStage.Breached;
            }

            if (canIgnite && comp.Profile.PlumeKind != HazardPlumeKind.WhiteSteam)
            {
                if (comp.Profile.HasAmmoCascade)
                {
                    ScheduleAmmoCascade(ref comp, GetFlatIndex(facilityIndex, comp.ComponentIndex), cascadeDepth + 1);
                }
                else
                {
                    TriggerThermalIgnition(ref comp, GetFlatIndex(facilityIndex, comp.ComponentIndex), facilityIndex, cascadeDepth);
                }
            }
            else if (comp.Profile.PlumeKind == HazardPlumeKind.WhiteSteam)
            {
                comp.Stage = StrategicComponentStage.BurningOrVenting;
                comp.FireTimerSec = comp.Profile.PlumeDurationSec;
            }
        }

        if (comp.Stage != prev)
        {
            comp.Revision++;
            comp.Dirty = true;
            RecomputeOutputMultiplier(ref _facilities[facilityIndex]);
        }
    }

    private void OnComponentBreachedOrDestroyed(ref RuntimeComponent comp, int facilityIndex, bool forceDestroyed, int cascadeDepth)
    {
        int flatIdx = GetFlatIndex(facilityIndex, comp.ComponentIndex);
        if (comp.Profile.HasAmmoCascade)
        {
            ScheduleAmmoCascade(ref comp, flatIdx, cascadeDepth + 1);
            if (forceDestroyed)
            {
                comp.Stage = StrategicComponentStage.CookOffPending;
            }
        }
        else if (comp.Profile.HasBleve)
        {
            TriggerThermalIgnition(ref comp, flatIdx, facilityIndex, cascadeDepth);
        }
        else if (comp.Profile.PlumeKind == HazardPlumeKind.WhiteSteam)
        {
            comp.Stage = StrategicComponentStage.CatastrophicDestroyed;
            comp.FireTimerSec = comp.Profile.PlumeDurationSec;
            EnqueueCascadeInternal(flatIdx, StrategicCascadeKind.SteamRupture, 0.0, 220.0, cascadeDepth + 1, isPrimary: true);
        }
        else
        {
            comp.Stage = StrategicComponentStage.CatastrophicDestroyed;
            comp.FireTimerSec = comp.Profile.PlumeDurationSec * 0.5;
            EnqueueCascadeInternal(flatIdx, StrategicCascadeKind.StructuralCollapse, 0.0, 0.0, cascadeDepth + 1, isPrimary: false);
        }

        comp.Revision++;
        comp.Dirty = true;
        RecomputeOutputMultiplier(ref _facilities[facilityIndex]);
    }

    private void TriggerThermalIgnition(ref RuntimeComponent comp, int flatIdx, int facilityIndex, int nextDepth)
    {
        if (comp.Stage is StrategicComponentStage.BurningOrVenting or StrategicComponentStage.CatastrophicDestroyed)
        {
            return;
        }

        comp.Stage = StrategicComponentStage.BurningOrVenting;
        comp.ThermalHeat01 = 1.0;
        comp.FireTimerSec = comp.Profile.PlumeDurationSec;
        comp.CascadeDepth = (byte)DeterministicMath.Clamp(nextDepth, 0, MaxCascadeDepth);
        comp.Revision++;
        comp.Dirty = true;

        if (comp.Profile.HasBleve && !comp.BleveScheduled)
        {
            double span = comp.Profile.BleveDelayMaxSec - comp.Profile.BleveDelayMinSec;
            double delay = comp.Profile.BleveDelayMinSec + span * _rng.NextDouble();
            comp.BleveCountdownSec = DeterministicMath.Clamp(delay, 20.0, 90.0);
            comp.BleveScheduled = true;
        }

        EmitCascadeRecord(comp.FacilityId, comp.ComponentIndex, StrategicCascadeKind.ThermalIgnition, 0.0, comp.Position, false, comp.BleveScheduled, comp.Seed, comp.FireTimerSec);
        RecomputeOutputMultiplier(ref _facilities[facilityIndex]);
    }

    private void ScheduleAmmoCascade(ref RuntimeComponent comp, int flatIdx, int nextDepth)
    {
        if (comp.Stage is StrategicComponentStage.CookOffPending or StrategicComponentStage.CatastrophicDestroyed)
        {
            return;
        }

        comp.Stage = StrategicComponentStage.CookOffPending;
        comp.FireTimerSec = comp.Profile.PlumeDurationSec;
        double primarySpan = comp.Profile.PrimaryTntKgMax - comp.Profile.PrimaryTntKgMin;
        double primaryTnt = comp.Profile.PrimaryTntKgMin + primarySpan * _rng.NextDouble();

        EnqueueCascadeInternal(flatIdx, StrategicCascadeKind.PrimarySympathetic, 0.25, primaryTnt, nextDepth, isPrimary: true);

        int countSpan = comp.Profile.SecondaryCookOffCountMax - comp.Profile.SecondaryCookOffCountMin;
        int cookOffCount = comp.Profile.SecondaryCookOffCountMin
            + (countSpan > 0 ? (int)(_rng.NextUInt64() % (ulong)(countSpan + 1)) : 0);
        double winSpan = comp.Profile.CookOffWindowMaxSec - comp.Profile.CookOffWindowMinSec;

        for (int i = 0; i < cookOffCount; i++)
        {
            double delay = comp.Profile.CookOffWindowMinSec + winSpan * _rng.NextDouble();
            double smallTnt = 25.0 + 210.0 * _rng.NextDouble();
            EnqueueCascadeInternal(flatIdx, StrategicCascadeKind.SecondaryCookOff, delay, smallTnt, nextDepth, isPrimary: false);
        }
    }

    private bool EnqueueCascadeInternal(
        int componentFlatIndex,
        StrategicCascadeKind kind,
        double delaySec,
        double equivalentTntKg,
        int depth,
        bool isPrimary)
    {
        if (depth > MaxCascadeDepth)
        {
            DroppedCascadeCount++;
            return false;
        }

        if (_pendingCount >= MaxPendingCascades)
        {
            DroppedCascadeCount++;
            return false;
        }

        for (int probe = 0; probe < MaxPendingCascades; probe++)
        {
            int idx = (_queueWriteCursor + probe) % MaxPendingCascades;
            if (!_queue[idx].Active)
            {
                _queue[idx] = new PendingCascade
                {
                    Active = true,
                    ComponentFlatIndex = componentFlatIndex,
                    Kind = kind,
                    TimeRemainingSec = delaySec < 0.0 ? 0.0 : delaySec,
                    EquivalentTntKg = equivalentTntKg < 0.0 ? 0.0 : equivalentTntKg,
                    Depth = (byte)depth,
                    IsPrimary = isPrimary,
                    Seed = (uint)(_rng.NextUInt64() & 0xFFFF_FFFFUL),
                };
                _queueWriteCursor = (idx + 1) % MaxPendingCascades;
                _pendingCount++;
                return true;
            }
        }

        DroppedCascadeCount++;
        return false;
    }

    private void ExecuteCascadeEvent(
        in PendingCascade evt,
        ReadOnlySpan<Vec3> aircraftPositions,
        Span<StrategicAircraftBlastHazard> aircraftHazards,
        ref int aircraftHazardCount)
    {
        ref RuntimeComponent comp = ref _components[evt.ComponentFlatIndex];
        double blastRadius = evt.EquivalentTntKg > 0.0
            ? DeterministicMath.Clamp(8.0 * DeterministicMath.Pow(evt.EquivalentTntKg, 1.0 / 3.0), 12.0, 260.0)
            : comp.RadiusM * 1.5;

        if (evt.IsPrimary || evt.Kind == StrategicCascadeKind.BleveFireball)
        {
            comp.Stage = StrategicComponentStage.CatastrophicDestroyed;
            comp.Integrity01 = 0.0;
            comp.FireTimerSec = DeterministicMath.Max(comp.FireTimerSec, comp.Profile.PlumeDurationSec);
            comp.Revision++;
            comp.Dirty = true;

            int facIdx = FindFacilityIndex(comp.FacilityId);
            if (facIdx >= 0)
            {
                RecomputeOutputMultiplier(ref _facilities[facIdx]);
            }
        }

        if (evt.EquivalentTntKg > 0.0)
        {
            bool isBleve = evt.Kind == StrategicCascadeKind.BleveFireball;
            double fuelMassKg = isBleve
                ? DeterministicMath.Clamp(evt.EquivalentTntKg * 2.5, 450.0, 6500.0)
                : 0.0;

            EmitDetonation(new DetonationEvent(
                comp.Position,
                blastRadius,
                evt.EquivalentTntKg,
                isBleve ? WarheadClass.IncendiaryOil : WarheadClass.HighCapacity,
                isBleve ? ExplosiveFillerKind.HydrocarbonFuel : ExplosiveFillerKind.Tnt,
                ImpactMediumKind.UrbanStructure,
                FuelMassKg: fuelMassKg,
                EventKind: isBleve
                    ? DetonationEventKind.FuelDeflagration
                    : DetonationEventKind.Explosive));

            EmitBlastImpulse(new StrategicBlastImpulse(
                comp.FacilityId, comp.ComponentIndex, evt.Kind, comp.Position, blastRadius, evt.EquivalentTntKg, evt.Seed));

            double cbrtW = DeterministicMath.Pow(evt.EquivalentTntKg, 1.0 / 3.0);
            for (int a = 0; a < aircraftPositions.Length && aircraftHazardCount < aircraftHazards.Length; a++)
            {
                double dist = (aircraftPositions[a] - comp.Position).Length;
                if (dist > blastRadius * 2.2)
                {
                    continue;
                }

                double z = DeterministicMath.Max(0.25, dist / cbrtW);
                double overpressureKpa = DeterministicMath.Clamp(850.0 / (z * z * z) + 80.0 / z, 0.0, 2500.0);
                double dmg = DeterministicMath.Clamp(overpressureKpa / 260.0, 0.0, 1.0);
                double turb = DeterministicMath.Clamp(overpressureKpa * 0.14, 0.0, 28.0);
                aircraftHazards[aircraftHazardCount++] = new StrategicAircraftBlastHazard(
                    a, z, overpressureKpa, dmg, turb, comp.Position);
            }
        }

        EmitCascadeRecord(
            comp.FacilityId,
            comp.ComponentIndex,
            evt.Kind,
            evt.EquivalentTntKg,
            comp.Position,
            evt.IsPrimary,
            evt.Kind == StrategicCascadeKind.BleveFireball,
            evt.Seed,
            comp.FireTimerSec);

        // Sympathetic shock propagation to neighbouring components inside the same complex.
        if (evt.IsPrimary && evt.EquivalentTntKg >= 150.0)
        {
            int facIdx = FindFacilityIndex(comp.FacilityId);
            if (facIdx >= 0)
            {
                ref RuntimeFacility fac = ref _facilities[facIdx];
                for (int k = 0; k < fac.ComponentCount; k++)
                {
                    int otherFlat = fac.ComponentOffset + k;
                    if (otherFlat == evt.ComponentFlatIndex)
                    {
                        continue;
                    }

                    ref RuntimeComponent other = ref _components[otherFlat];
                    if (other.Stage == StrategicComponentStage.CatastrophicDestroyed)
                    {
                        continue;
                    }

                    double dist = (other.Position - comp.Position).Length;
                    double sympDmg = StructureDamageResolver.ComputeBlastDamage(dist, blastRadius, evt.EquivalentTntKg);
                    if (sympDmg > 0.0)
                    {
                        ApplyDamageCore(ref other, facIdx, sympDmg, canIgnite: true, evt.Depth + 1);
                    }
                }
            }
        }
    }

    private void RefreshPlumes()
    {
        _plumeCount = 0;
        for (int i = 0; i < _components.Length && _plumeCount < MaxActivePlumes; i++)
        {
            ref readonly RuntimeComponent comp = ref _components[i];
            if (comp.FireTimerSec <= 0.0 || comp.Profile.PlumeHeightM <= 0.0)
            {
                continue;
            }

            double intensity = comp.Profile.PlumeDurationSec > 1.0
                ? DeterministicMath.Clamp(comp.FireTimerSec / (comp.Profile.PlumeDurationSec * 0.35), 0.15, 1.0)
                : 1.0;
            _plumes[_plumeCount++] = new StrategicPlumeAnchor(
                comp.FacilityId,
                comp.ComponentIndex,
                comp.Profile.PlumeKind,
                comp.Position,
                comp.Profile.PlumeHeightM,
                comp.FireTimerSec,
                intensity,
                comp.Seed,
                comp.FireElapsedSec,
                DeterministicMath.Max(8.0, comp.RadiusM));
        }
    }

    private void RecomputeOutputMultiplier(ref RuntimeFacility fac)
    {
        double surviving = 0.0;
        for (int i = 0; i < fac.ComponentCount; i++)
        {
            ref readonly RuntimeComponent c = ref _components[fac.ComponentOffset + i];
            double mult = c.Stage switch
            {
                StrategicComponentStage.Intact => 1.0,
                StrategicComponentStage.Breached => 0.5,
                _ => 0.0,
            };
            surviving += c.OutputWeight * mult;
        }

        fac.OutputMultiplier = DeterministicMath.Clamp(surviving / fac.TotalWeight, 0.0, 1.0);
    }

    private bool TryGetFlatIndex(uint facilityId, int componentIndex, out int flatIndex, out int facilityIndex)
    {
        facilityIndex = FindFacilityIndex(facilityId);
        if (facilityIndex < 0)
        {
            flatIndex = -1;
            return false;
        }

        ref readonly RuntimeFacility fac = ref _facilities[facilityIndex];
        if ((uint)componentIndex >= (uint)fac.ComponentCount)
        {
            flatIndex = -1;
            return false;
        }

        flatIndex = fac.ComponentOffset + componentIndex;
        return true;
    }

    private int GetFlatIndex(int facilityIndex, int componentIndex) =>
        _facilities[facilityIndex].ComponentOffset + componentIndex;

    private void EmitDetonation(in DetonationEvent evt)
    {
        if (_detonationCount < MaxDetonationOutputs)
        {
            _detonations[_detonationCount++] = evt;
        }
    }

    private void EmitBlastImpulse(in StrategicBlastImpulse evt)
    {
        if (_impulseCount < MaxBlastImpulseOutputs)
        {
            _impulses[_impulseCount++] = evt;
        }
    }

    private void EmitCascadeRecord(
        uint facilityId,
        ushort componentIndex,
        StrategicCascadeKind kind,
        double tntKg,
        Vec3 pos,
        bool isPrimary,
        bool triggersBleve,
        uint seed,
        double durationSec)
    {
        if (_cascadeCount < MaxCascadeOutputs)
        {
            _cascades[_cascadeCount++] = new StrategicCascadeRecord(
                facilityId, componentIndex, kind, tntKg, pos, isPrimary, triggersBleve, seed, durationSec);
        }
    }
}
