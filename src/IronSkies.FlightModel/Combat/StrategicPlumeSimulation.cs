using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// One physically advected smoke parcel inside a developing strategic fire plume
/// (Spec 0168 / ADR-0037). Stored in local ENU metre offsets from the fire source base so
/// coordinates stay exact across continental distances and <c>--globe</c> tangent frames.
/// </summary>
public struct StrategicSmokeParcel
{
    public bool Active;
    public double OffsetEastM;
    public double OffsetNorthM;
    public double OffsetAltM;
    public double VelEastMs;
    public double VelNorthMs;
    public double VelUpMs;
    public double AgeSec;
    public double LifetimeSec;
    public double BaseRadiusM;
    public double CurrentRadiusM;
    public double Heat01;
    public double OpacityScale;
    public double Seed01;
    public byte KindByte; // 0 = smoke column, 2 = incandescent fireball/surge core
}

/// <summary>
/// Active major strategic fire and developing smoke plume source (oil refinery, ammo depot,
/// fuel depot, fuel/munition train, or mission target).
/// </summary>
public struct StrategicPlumeState
{
    public bool Active;
    public ulong SourceKey;
    public HazardPlumeKind Kind;
    public Vec3 BasePosition;
    public double TargetHeightM;
    public double FireRadiusM;
    public double ElapsedSec;
    public double RemainingSec;
    public double Intensity01;
    public double FireIntensity01;
    public double SurgeTimerSec;
    public double EmitAccumSec;
    public double PeakPlumeAltM;
    public double MaxDownwindDriftM;
    public uint Seed;
    public uint EmitSequence;
    public int LiveParcelCount;
    public int WriteCursor;
    public bool IsDynamic;
    public bool TouchedThisSync;
}

/// <summary>
/// Engine-free, deterministic, zero-allocation Lagrangian developing plume and fire simulator
/// (Spec 0168 / ADR-0037). Models buoyant thermal plume rise from <c>0 m</c> to capping
/// equilibrium (<c>1.2–3.0 km</c>), boundary-layer wind shear with Ekman veering that carries
/// smoke kilometers downwind, turbulent air entrainment expansion, fire surges on BLEVEs and
/// secondary ammo cook-offs, and analytic warm-start for late-joining multiplayer clients.
/// </summary>
public sealed class StrategicPlumeSimulation
{
    public const int MaxPlumes = StrategicHazardResolver.MaxActivePlumes;
    public const int ParcelsPerPlume = 64;
    public const int MaxTotalParcels = MaxPlumes * ParcelsPerPlume;
    public const double MaxVisibilityRangeM = 60_000.0;

    private const double EkmanMaxVeerRad = 12.0 * DeterministicMath.DegToRad;
    private const double MaxStepDtSec = 0.25;

    private readonly StrategicPlumeState[] _plumes = new StrategicPlumeState[MaxPlumes];
    private readonly StrategicSmokeParcel[] _parcels = new StrategicSmokeParcel[MaxTotalParcels];
    private int _activePlumeCount;

    public int ActivePlumeCount => _activePlumeCount;

    public static ulong MakeFacilitySourceKey(uint facilityId, ushort componentIndex) =>
        ((ulong)facilityId << 16) | componentIndex;

    public static ulong MakeDynamicSourceKey(uint categoryTag, ulong entityKey) =>
        0x8000_0000_0000_0000UL | (((ulong)categoryTag & 0xFFFFUL) << 44) | (entityKey & 0x0FFF_FFFF_FFFFUL);

    public void Clear()
    {
        Array.Clear(_plumes);
        Array.Clear(_parcels);
        _activePlumeCount = 0;
    }

    public ref readonly StrategicPlumeState GetPlume(int slot) => ref _plumes[slot];

    public ReadOnlySpan<StrategicSmokeParcel> GetParcels(int slot) =>
        _parcels.AsSpan(slot * ParcelsPerPlume, ParcelsPerPlume);

    /// <summary>
    /// Synchronizes facility plume anchors from <see cref="StrategicHazardResolver"/> or
    /// multiplayer <c>HazardNetProtocol</c> state into the Lagrangian simulation without popping
    /// existing clouds. New anchors with <c>ElapsedSeconds &gt; 2.0</c> are analytically
    /// warm-started along the active wind field so late-joining peers see the full developed plume.
    /// </summary>
    public void SyncAnchors(
        ReadOnlySpan<StrategicPlumeAnchor> anchors,
        double windEastMs,
        double windNorthMs)
    {
        for (int i = 0; i < MaxPlumes; i++)
        {
            if (_plumes[i].Active && !_plumes[i].IsDynamic)
            {
                _plumes[i].TouchedThisSync = false;
            }
        }

        for (int a = 0; a < anchors.Length; a++)
        {
            ref readonly StrategicPlumeAnchor anchor = ref anchors[a];
            if (anchor.TargetHeightM <= 1.0 || anchor.Intensity01 <= 0.0)
            {
                continue;
            }

            ulong key = MakeFacilitySourceKey(anchor.FacilityId, anchor.ComponentIndex);
            int slot = FindSlotByKey(key);
            if (slot >= 0)
            {
                ref StrategicPlumeState st = ref _plumes[slot];
                st.BasePosition = anchor.Position;
                st.Kind = anchor.Kind;
                st.TargetHeightM = DeterministicMath.Clamp(anchor.TargetHeightM, 180.0, 3400.0);
                st.FireRadiusM = DeterministicMath.Clamp(anchor.FireRadiusM, 6.0, 40.0);
                st.RemainingSec = DeterministicMath.Max(0.0, anchor.RemainingSeconds);
                st.Intensity01 = DeterministicMath.Clamp(anchor.Intensity01, 0.0, 1.0);
                st.TouchedThisSync = true;
                continue;
            }

            slot = AllocateSlot(anchor.Intensity01);
            if (slot < 0)
            {
                continue;
            }

            InitializeSlot(
                slot,
                key,
                anchor.Kind,
                anchor.Position,
                anchor.TargetHeightM,
                anchor.FireRadiusM,
                anchor.RemainingSeconds,
                anchor.Intensity01,
                anchor.Seed,
                isDynamic: false);

            if (anchor.ElapsedSeconds > 2.0)
            {
                WarmStartSlot(slot, anchor.ElapsedSeconds, windEastMs, windNorthMs);
            }
            else
            {
                // Spawn the initial ignition head immediately so frame 0 begins rising from 0 m.
                EmitParcel(slot, windEastMs, windNorthMs, isFireSurge: anchor.Kind != HazardPlumeKind.WhiteSteam);
            }
        }

        // Sources removed from anchors stop burning cleanly while already-emitted smoke drifts out.
        for (int i = 0; i < MaxPlumes; i++)
        {
            if (_plumes[i].Active && !_plumes[i].IsDynamic && !_plumes[i].TouchedThisSync)
            {
                _plumes[i].RemainingSec = 0.0;
                _plumes[i].Intensity01 = 0.0;
            }
        }
    }

    /// <summary>
    /// Registers or refreshes a dynamic major fire source (destroyed fuel train tank car,
    /// exploding ammo wagon, fuel tanker truck, or scripted mission depot).
    /// </summary>
    public int UpsertDynamicSource(
        ulong sourceKey,
        HazardPlumeKind kind,
        Vec3 position,
        double targetHeightM,
        double fireRadiusM,
        double durationSec,
        double intensity01,
        uint seed,
        double windEastMs,
        double windNorthMs,
        double initialElapsedSec = 0.0)
    {
        int slot = FindSlotByKey(sourceKey);
        if (slot >= 0)
        {
            ref StrategicPlumeState st = ref _plumes[slot];
            st.BasePosition = position;
            st.Kind = kind;
            st.TargetHeightM = DeterministicMath.Clamp(targetHeightM, 180.0, 3400.0);
            st.FireRadiusM = DeterministicMath.Clamp(fireRadiusM, 6.0, 40.0);
            st.RemainingSec = DeterministicMath.Max(st.RemainingSec, durationSec);
            st.Intensity01 = DeterministicMath.Clamp(DeterministicMath.Max(st.Intensity01, intensity01), 0.0, 1.0);
            st.SurgeTimerSec = DeterministicMath.Max(st.SurgeTimerSec, 2.8);
            st.IsDynamic = true;
            EmitParcel(slot, windEastMs, windNorthMs, isFireSurge: true);
            return slot;
        }

        slot = AllocateSlot(intensity01);
        if (slot < 0)
        {
            return -1;
        }

        InitializeSlot(
            slot,
            sourceKey,
            kind,
            position,
            targetHeightM,
            fireRadiusM,
            durationSec,
            intensity01,
            seed,
            isDynamic: true);
        _plumes[slot].SurgeTimerSec = 3.2;

        if (initialElapsedSec > 2.0)
        {
            WarmStartSlot(slot, initialElapsedSec, windEastMs, windNorthMs);
        }
        else
        {
            EmitParcel(slot, windEastMs, windNorthMs, isFireSurge: kind != HazardPlumeKind.WhiteSteam);
        }

        return slot;
    }

    /// <summary>
    /// Updates an existing dynamic plume's base position and intensity without emitting an extra surge
    /// parcel — used for drifting/maneuvering burning ships (ADR-0075).
    /// </summary>
    public bool UpdateDynamicSourcePosition(ulong sourceKey, in Vec3 position, double intensity01, bool active)
    {
        int slot = FindSlotByKey(sourceKey);
        if (slot < 0)
        {
            return false;
        }

        ref StrategicPlumeState st = ref _plumes[slot];
        st.BasePosition = position;
        if (!active)
        {
            st.RemainingSec = 0.0;
            st.Intensity01 = 0.0;
            return true;
        }

        st.Intensity01 = DeterministicMath.Clamp(intensity01, 0.0, 1.0);
        if (st.RemainingSec < 30.0)
        {
            st.RemainingSec = 30.0;
        }

        return true;
    }

    /// <summary>
    /// Injects a secondary explosion / BLEVE thermal fireball pulse into an existing plume slot,
    /// boosting base flames and launching glowing soot-wrapped embers up the rising smoke stem.
    /// </summary>
    public void NotifyFireSurge(ulong sourceKey, double windEastMs, double windNorthMs, double strength01 = 1.0)
    {
        int slot = FindSlotByKey(sourceKey);
        if (slot < 0)
        {
            return;
        }

        double s = DeterministicMath.Clamp(strength01, 0.2, 1.5);
        _plumes[slot].SurgeTimerSec = DeterministicMath.Max(_plumes[slot].SurgeTimerSec, 2.5 + 2.5 * s);
        EmitParcel(slot, windEastMs, windNorthMs, isFireSurge: true);
    }

    /// <summary>Advances every active fire source and Lagrangian smoke parcel (zero allocations).</summary>
    public void Step(double dtSeconds, double windEastMs, double windNorthMs)
    {
        if (!double.IsFinite(dtSeconds) || dtSeconds <= 0.0)
        {
            return;
        }

        double wE = double.IsFinite(windEastMs) ? DeterministicMath.Clamp(windEastMs, -45.0, 45.0) : 0.0;
        double wN = double.IsFinite(windNorthMs) ? DeterministicMath.Clamp(windNorthMs, -45.0, 45.0) : 0.0;

        // Substep large deltas cleanly so long-frame hitches or warm-start steps remain numerically smooth.
        double remaining = DeterministicMath.Min(dtSeconds, 2.0);
        while (remaining > 1e-6)
        {
            double stepDt = remaining > MaxStepDtSec ? MaxStepDtSec : remaining;
            remaining -= stepDt;
            StepCore(stepDt, wE, wN);
        }
    }

    /// <summary>
    /// Computes meteorological wind at <paramref name="altitudeAglM"/> above the fire source
    /// using a boundary-layer power-law shear profile plus Northern-Hemisphere Ekman veering.
    /// </summary>
    public static void EvaluateWindAtAltitude(
        double surfaceWindEastMs,
        double surfaceWindNorthMs,
        double altitudeAglM,
        out double windEastMs,
        out double windNorthMs)
    {
        double z = DeterministicMath.Clamp(altitudeAglM, 0.0, 3200.0);
        double shear = 1.0 + 0.85 * DeterministicMath.Pow(z * 0.001, 0.42);
        double veerRad = EkmanMaxVeerRad * DeterministicMath.Clamp(z / 2000.0, 0.0, 1.0);
        double cosV = DeterministicMath.Cos(veerRad);
        double sinV = DeterministicMath.Sin(veerRad);

        // Clockwise veering in ENU (+E, +N): East' = E*cos + N*sin, North' = -E*sin + N*cos.
        double veeredE = surfaceWindEastMs * cosV + surfaceWindNorthMs * sinV;
        double veeredN = -surfaceWindEastMs * sinV + surfaceWindNorthMs * cosV;
        windEastMs = veeredE * shear;
        windNorthMs = veeredN * shear;
    }

    private void StepCore(double dt, double windEastMs, double windNorthMs)
    {
        int activeCount = 0;
        double windSpeedSurf = DeterministicMath.Sqrt(windEastMs * windEastMs + windNorthMs * windNorthMs);

        for (int s = 0; s < MaxPlumes; s++)
        {
            ref StrategicPlumeState st = ref _plumes[s];
            if (!st.Active)
            {
                continue;
            }

            st.ElapsedSec += dt;
            if (st.IsDynamic && st.RemainingSec > 0.0)
            {
                st.RemainingSec = DeterministicMath.Max(0.0, st.RemainingSec - dt);
                if (st.RemainingSec <= 0.0)
                {
                    st.Intensity01 = 0.0;
                }
                else if (st.RemainingSec < 60.0)
                {
                    st.Intensity01 = DeterministicMath.Clamp(st.RemainingSec / 60.0, 0.12, 1.0);
                }
            }

            if (st.SurgeTimerSec > 0.0)
            {
                st.SurgeTimerSec = DeterministicMath.Max(0.0, st.SurgeTimerSec - dt);
            }

            bool burning = st.RemainingSec > 0.0 && st.Intensity01 > 0.02;
            double kindle = SmoothStep(0.0, 1.8, st.ElapsedSec);
            double surgeBoost = st.SurgeTimerSec > 0.0
                ? 0.42 * DeterministicMath.Clamp(st.SurgeTimerSec / 3.0, 0.0, 1.0)
                : 0.0;
            double baseFireMult = st.Kind switch
            {
                HazardPlumeKind.OilyBlack => 1.05,
                HazardPlumeKind.ChemicalAmber => 0.85,
                HazardPlumeKind.GreyCordite => 0.72,
                _ => 0.0,
            };
            st.FireIntensity01 = burning
                ? DeterministicMath.Clamp((st.Intensity01 * kindle * baseFireMult) + surgeBoost, 0.0, 1.45)
                : 0.0;

            if (burning)
            {
                double emitInterval = ComputeEmitInterval(st.ElapsedSec, st.TargetHeightM, windSpeedSurf);
                st.EmitAccumSec += dt;
                int guard = 0;
                while (st.EmitAccumSec >= emitInterval && guard < 4)
                {
                    st.EmitAccumSec -= emitInterval;
                    EmitParcel(s, windEastMs, windNorthMs, isFireSurge: false);
                    guard++;
                }
            }

            // Advect every active parcel in this plume's ring.
            int baseIdx = s * ParcelsPerPlume;
            int live = 0;
            double maxAlt = 0.0;
            double maxDriftSq = 0.0;
            double eqHeight = st.TargetHeightM * (0.68 + 0.26 * DeterministicMath.Max(0.35, st.Intensity01));
            double baseUpdraft = ComputeBaseUpdraft(st.Kind, st.TargetHeightM);
            double maxRadius = DeterministicMath.Clamp(st.TargetHeightM * 0.21, 185.0, 460.0);

            for (int k = 0; k < ParcelsPerPlume; k++)
            {
                ref StrategicSmokeParcel p = ref _parcels[baseIdx + k];
                if (!p.Active)
                {
                    continue;
                }

                p.AgeSec += dt;
                if (p.AgeSec >= p.LifetimeSec)
                {
                    p.Active = false;
                    continue;
                }

                double ageFrac = p.AgeSec / p.LifetimeSec;
                double hFrac = eqHeight > 1.0 ? (p.OffsetAltM / eqHeight) : 1.0;

                // Buoyant vertical velocity stays strong in the hot stem and flattens cleanly into the inversion aloft.
                double targetUp;
                if (hFrac < 1.0)
                {
                    double rem = DeterministicMath.Clamp(1.0 - hFrac, 0.0, 1.0);
                    double surgeLift = p.KindByte == 2 ? 1.32 : 1.0;
                    targetUp = baseUpdraft * DeterministicMath.Pow(rem, 1.38) * surgeLift + 0.85;
                }
                else
                {
                    // Restoring buoyancy above the capping inversion bends the smoke into a long horizontal banner.
                    targetUp = DeterministicMath.Max(-2.5, (1.0 - hFrac) * 6.5);
                }

                double upRelax = DeterministicMath.Min(1.0, dt * 1.25);
                p.VelUpMs += (targetUp - p.VelUpMs) * upRelax;

                // Hot buoyant stem rises steeply near the fire throat, then curves smoothly downwind as it cools and entrains air.
                EvaluateWindAtAltitude(windEastMs, windNorthMs, p.OffsetAltM, out double wAltE, out double wAltN);
                double windCoupling = 0.14 + 0.86 * SmoothStep(45.0, 540.0, p.OffsetAltM);
                double horizRelax = DeterministicMath.Min(1.0, dt * (0.38 + 1.05 * windCoupling));
                p.VelEastMs += (wAltE * windCoupling - p.VelEastMs) * horizRelax;
                p.VelNorthMs += (wAltN * windCoupling - p.VelNorthMs) * horizRelax;

                // Multi-harmonic 3D billowing turbulence produces rolling cauliflower lobes visible from 20+ km.
                double turbPhase = p.Seed01 * DeterministicMath.TwoPi + p.AgeSec * 0.34;
                double turbAmp = (4.2 + 0.115 * p.CurrentRadiusM) * (0.35 + 0.65 * SmoothStep(0.0, 10.0, p.AgeSec));
                double turbE = (DeterministicMath.Cos(turbPhase) + 0.45 * DeterministicMath.Sin(turbPhase * 1.91 + 0.7)) * turbAmp;
                double turbN = (DeterministicMath.Sin(turbPhase * 1.17 + 1.3) + 0.45 * DeterministicMath.Cos(turbPhase * 1.73 - 0.5)) * turbAmp;
                double turbZ = DeterministicMath.Sin(turbPhase * 0.83 + 2.7) * turbAmp * 0.42;

                p.OffsetEastM += (p.VelEastMs + turbE) * dt;
                p.OffsetNorthM += (p.VelNorthMs + turbN) * dt;
                p.OffsetAltM = DeterministicMath.Max(2.0, p.OffsetAltM + (p.VelUpMs + turbZ) * dt);

                // Morton-Taylor-Turner turbulent air entrainment radius expansion.
                double entRadius = p.BaseRadiusM * (1.0 + 0.82 * DeterministicMath.Sqrt(p.AgeSec))
                    + 0.115 * p.OffsetAltM;
                p.CurrentRadiusM = DeterministicMath.Clamp(entRadius, p.BaseRadiusM, maxRadius);

                // Thermal underglow cools as the parcel lifts above the burning oil/ammo pit.
                double heightGlow = 1.0 - SmoothStep(15.0, DeterministicMath.Max(140.0, st.FireRadiusM * 14.0), p.OffsetAltM);
                p.Heat01 = heightGlow * (1.0 - ageFrac * 0.5) * DeterministicMath.Clamp(st.FireIntensity01, 0.0, 1.3);

                if (p.OffsetAltM > maxAlt) maxAlt = p.OffsetAltM;
                double driftSq = p.OffsetEastM * p.OffsetEastM + p.OffsetNorthM * p.OffsetNorthM;
                if (driftSq > maxDriftSq) maxDriftSq = driftSq;
                live++;
            }

            st.LiveParcelCount = live;
            st.PeakPlumeAltM = maxAlt;
            st.MaxDownwindDriftM = DeterministicMath.Sqrt(maxDriftSq);

            if (!burning && live == 0)
            {
                st.Active = false;
                continue;
            }

            activeCount++;
        }

        _activePlumeCount = activeCount;
    }

    private void InitializeSlot(
        int slot,
        ulong sourceKey,
        HazardPlumeKind kind,
        Vec3 position,
        double targetHeightM,
        double fireRadiusM,
        double remainingSec,
        double intensity01,
        uint seed,
        bool isDynamic)
    {
        int baseIdx = slot * ParcelsPerPlume;
        for (int k = 0; k < ParcelsPerPlume; k++)
        {
            _parcels[baseIdx + k] = default;
        }

        _plumes[slot] = new StrategicPlumeState
        {
            Active = true,
            SourceKey = sourceKey,
            Kind = kind,
            BasePosition = position,
            TargetHeightM = DeterministicMath.Clamp(targetHeightM, 180.0, 3400.0),
            FireRadiusM = DeterministicMath.Clamp(fireRadiusM, 6.0, 40.0),
            ElapsedSec = 0.0,
            RemainingSec = DeterministicMath.Max(0.0, remainingSec),
            Intensity01 = DeterministicMath.Clamp(intensity01, 0.0, 1.0),
            FireIntensity01 = kind == HazardPlumeKind.WhiteSteam ? 0.0 : DeterministicMath.Clamp(intensity01, 0.25, 1.0),
            SurgeTimerSec = 2.0,
            EmitAccumSec = 0.0,
            PeakPlumeAltM = 0.0,
            MaxDownwindDriftM = 0.0,
            Seed = seed == 0u ? (uint)(sourceKey ^ (sourceKey >> 32)) | 1u : seed,
            EmitSequence = 0u,
            LiveParcelCount = 0,
            WriteCursor = 0,
            IsDynamic = isDynamic,
            TouchedThisSync = true,
        };
        _activePlumeCount++;
    }

    private void WarmStartSlot(int slot, double elapsedSec, double windEastMs, double windNorthMs)
    {
        double clamped = DeterministicMath.Clamp(elapsedSec, 0.0, 240.0);
        const double warmStep = 2.0;
        double t = 0.0;
        while (t < clamped)
        {
            double stepDt = (clamped - t) < warmStep ? (clamped - t) : warmStep;
            StepSingleSlotWarmStart(slot, stepDt, windEastMs, windNorthMs);
            t += stepDt;
        }
    }

    private void StepSingleSlotWarmStart(int slot, double dt, double windEastMs, double windNorthMs)
    {
        ref StrategicPlumeState st = ref _plumes[slot];
        double windSpeedSurf = DeterministicMath.Sqrt(windEastMs * windEastMs + windNorthMs * windNorthMs);
        st.ElapsedSec += dt;
        double emitInterval = ComputeEmitInterval(st.ElapsedSec, st.TargetHeightM, windSpeedSurf);
        st.EmitAccumSec += dt;
        int guard = 0;
        while (st.EmitAccumSec >= emitInterval && guard < 4)
        {
            st.EmitAccumSec -= emitInterval;
            EmitParcel(slot, windEastMs, windNorthMs, isFireSurge: false);
            guard++;
        }

        int baseIdx = slot * ParcelsPerPlume;
        int live = 0;
        double maxAlt = 0.0;
        double maxDriftSq = 0.0;
        double eqHeight = st.TargetHeightM * (0.74 + 0.26 * DeterministicMath.Max(0.35, st.Intensity01));
        double baseUpdraft = ComputeBaseUpdraft(st.Kind, st.TargetHeightM);
        double maxRadius = DeterministicMath.Clamp(st.TargetHeightM * 0.16, 155.0, 380.0);

        for (int k = 0; k < ParcelsPerPlume; k++)
        {
            ref StrategicSmokeParcel p = ref _parcels[baseIdx + k];
            if (!p.Active) continue;
            p.AgeSec += dt;
            if (p.AgeSec >= p.LifetimeSec) { p.Active = false; continue; }

            double hFrac = eqHeight > 1.0 ? (p.OffsetAltM / eqHeight) : 1.0;
            double targetUp = hFrac < 1.0
                ? baseUpdraft * DeterministicMath.Pow(DeterministicMath.Clamp(1.0 - hFrac, 0.0, 1.0), 1.18) + 0.85
                : DeterministicMath.Max(-2.2, (1.0 - hFrac) * 6.0);
            p.VelUpMs += (targetUp - p.VelUpMs) * DeterministicMath.Min(1.0, dt * 0.9);
            EvaluateWindAtAltitude(windEastMs, windNorthMs, p.OffsetAltM, out double wAltE, out double wAltN);
            double windCoupling = 0.28 + 0.72 * SmoothStep(0.0, 140.0, p.OffsetAltM);
            p.VelEastMs = wAltE * windCoupling;
            p.VelNorthMs = wAltN * windCoupling;
            p.OffsetEastM += p.VelEastMs * dt;
            p.OffsetNorthM += p.VelNorthMs * dt;
            p.OffsetAltM = DeterministicMath.Max(2.0, p.OffsetAltM + p.VelUpMs * dt);
            p.CurrentRadiusM = DeterministicMath.Clamp(
                p.BaseRadiusM * (1.0 + 0.68 * DeterministicMath.Sqrt(p.AgeSec)) + 0.095 * p.OffsetAltM,
                p.BaseRadiusM,
                maxRadius);
            p.Heat01 = (1.0 - SmoothStep(15.0, DeterministicMath.Max(140.0, st.FireRadiusM * 14.0), p.OffsetAltM)) * st.Intensity01;

            if (p.OffsetAltM > maxAlt) maxAlt = p.OffsetAltM;
            double driftSq = p.OffsetEastM * p.OffsetEastM + p.OffsetNorthM * p.OffsetNorthM;
            if (driftSq > maxDriftSq) maxDriftSq = driftSq;
            live++;
        }

        st.LiveParcelCount = live;
        st.PeakPlumeAltM = maxAlt;
        st.MaxDownwindDriftM = DeterministicMath.Sqrt(maxDriftSq);
    }

    private void EmitParcel(int slot, double windEastMs, double windNorthMs, bool isFireSurge)
    {
        ref StrategicPlumeState st = ref _plumes[slot];
        int baseIdx = slot * ParcelsPerPlume;
        int idx = baseIdx + st.WriteCursor;
        st.WriteCursor = (st.WriteCursor + 1) % ParcelsPerPlume;

        uint seq = ++st.EmitSequence;
        uint h = Hash(st.Seed ^ (seq * 0x9E37_79B9u));
        double r01 = (h & 0xFFFFu) * (1.0 / 65536.0);
        double r02 = ((h >> 16) & 0xFFFFu) * (1.0 / 65536.0);
        uint h2 = Hash(h ^ 0x85EB_CA6Bu);
        double r03 = (h2 & 0xFFFFu) * (1.0 / 65536.0);

        double angle = r01 * DeterministicMath.TwoPi;
        double jitterR = st.FireRadiusM * (0.15 + 0.55 * r02);
        double baseRad = DeterministicMath.Clamp(st.FireRadiusM * (1.25 + 0.45 * r03), 13.0, 38.0);
        double updraft = ComputeBaseUpdraft(st.Kind, st.TargetHeightM) * (0.88 + 0.28 * r03);
        double lifetime = isFireSurge
            ? (16.0 + 14.0 * r02)
            : DeterministicMath.Clamp(160.0 + st.TargetHeightM * 0.085 + 65.0 * r02, 180.0, 390.0);

        _parcels[idx] = new StrategicSmokeParcel
        {
            Active = true,
            OffsetEastM = DeterministicMath.Cos(angle) * jitterR,
            OffsetNorthM = DeterministicMath.Sin(angle) * jitterR,
            OffsetAltM = DeterministicMath.Max(3.0, st.FireRadiusM * 0.35 + r03 * 6.0),
            VelEastMs = windEastMs * 0.25 + DeterministicMath.Cos(angle) * 2.4,
            VelNorthMs = windNorthMs * 0.25 + DeterministicMath.Sin(angle) * 2.4,
            VelUpMs = isFireSurge ? updraft * 1.25 : updraft,
            AgeSec = 0.0,
            LifetimeSec = lifetime,
            BaseRadiusM = isFireSurge ? baseRad * 1.15 : baseRad,
            CurrentRadiusM = isFireSurge ? baseRad * 1.15 : baseRad,
            Heat01 = st.Kind == HazardPlumeKind.WhiteSteam ? 0.0 : DeterministicMath.Clamp(st.FireIntensity01, 0.4, 1.3),
            OpacityScale = 0.84 + 0.20 * r02,
            Seed01 = r01,
            KindByte = isFireSurge ? (byte)2 : (byte)0,
        };

        if (st.LiveParcelCount < ParcelsPerPlume)
        {
            st.LiveParcelCount++;
        }
    }

    private int FindSlotByKey(ulong sourceKey)
    {
        for (int i = 0; i < MaxPlumes; i++)
        {
            if (_plumes[i].Active && _plumes[i].SourceKey == sourceKey)
            {
                return i;
            }
        }

        return -1;
    }

    private int AllocateSlot(double incomingIntensity)
    {
        for (int i = 0; i < MaxPlumes; i++)
        {
            if (!_plumes[i].Active)
            {
                return i;
            }
        }

        // Evict weakest/dying plume if full.
        int worst = -1;
        double worstScore = incomingIntensity;
        for (int i = 0; i < MaxPlumes; i++)
        {
            double score = _plumes[i].RemainingSec > 0.0 ? _plumes[i].Intensity01 : -1.0;
            if (score < worstScore)
            {
                worstScore = score;
                worst = i;
            }
        }

        if (worst >= 0 && _activePlumeCount > 0)
        {
            _activePlumeCount--;
        }
        return worst;
    }

    private static double ComputeBaseUpdraft(HazardPlumeKind kind, double targetHeightM) => kind switch
    {
        HazardPlumeKind.OilyBlack => 36.0 + 0.0075 * targetHeightM,
        HazardPlumeKind.GreyCordite => 33.0 + 0.0068 * targetHeightM,
        HazardPlumeKind.ChemicalAmber => 30.0 + 0.0060 * targetHeightM,
        _ => 22.0 + 0.0040 * targetHeightM,
    };

    private static double ComputeEmitInterval(double elapsedSec, double targetHeightM, double windSpeedMs)
    {
        // Rapid dense emission during the opening 20 s of plume rise, then smoothly widening so the
        // 64-parcel ring spans 3-6+ km downwind continuously without gaps.
        double baseMature = DeterministicMath.Clamp(2.8 + targetHeightM * 0.00055 - windSpeedMs * 0.04, 1.8, 3.8);
        if (elapsedSec < 16.0)
        {
            return 0.48;
        }
        if (elapsedSec < 70.0)
        {
            double t = (elapsedSec - 16.0) / 54.0;
            return 0.48 + (baseMature - 0.48) * t;
        }
        return baseMature;
    }

    private static double SmoothStep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0) return x >= edge1 ? 1.0 : 0.0;
        double t = DeterministicMath.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    private static uint Hash(uint x)
    {
        x ^= x >> 16;
        x *= 0x7FEB_352Du;
        x ^= x >> 15;
        x *= 0x846C_A68Bu;
        x ^= x >> 16;
        return x;
    }
}
