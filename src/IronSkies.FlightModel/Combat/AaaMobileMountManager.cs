using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Platform source owning a live mobile AAA mount slot (Spec 0163 / ADR-0069 Pillar 3).</summary>
public enum AaaMobilePlatformKind : byte
{
    RoadVehicle = 1,
    TrainCar = 2,
    MaritimeVessel = 3,
}

/// <summary>
/// Preallocated (<c>MaxMobileMounts = 128</c>), engine-free, deterministic, zero-allocation mobile AAA
/// manager driving SPAA (<see cref="GroundVehicleSim"/>), flak trains (<see cref="TrainConsistSim"/>),
/// and armed naval vessels (<see cref="MaritimeVesselSim"/>) through <see cref="AaaLightGunnerModel"/>
/// and the shared <see cref="AaaProjectilePool"/> (Spec 0163 / ADR-0069 Pillar 3).
/// </summary>
public sealed class AaaMobileMountManager
{
    public const int MaxMobileMounts = 128;

    private struct MobileSlot
    {
        public bool Active;
        public bool TouchedThisTick;
        public ulong Key;
        public AaaMobilePlatformKind PlatformKind;
        public ushort EntityTag;
        public byte MountIndex;
        public AaaFaction Faction;
        public AaaSiteZoneKind ZoneKind;
        public AaaEquipmentSpec Spec;
        public AaaBallisticsTable Table;
        public Vec3 Position;
        public Vec3 Velocity;
        public double GroundAltM;
        public double HpRatio01;
        public bool Suppressed;
        public double SeaDisturbanceRad;
        public bool EnforceDeckArc;
        public double DeckArcCenterAzRad;
        public double DeckArcHalfRad;
        public AaaTurretState Turret;
        public AaaLightGunnerState Gunner;
        public double HeavyCooldownSec;
    }

    private readonly MobileSlot[] _slots = new MobileSlot[MaxMobileMounts];
    private readonly AaaCatalog _catalog;
    private int _activeCount;

    public AaaMobileMountManager(AaaCatalog catalog)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        _catalog = catalog;
    }

    public int ActiveMountCount => _activeCount;

    /// <summary>Reads live turret aim angles for mobile slot <paramref name="slotIndex"/> (0 B alloc).</summary>
    public bool TryGetMountPose(
        int slotIndex,
        out ulong mountKey,
        out Vec3 position,
        out double azRad,
        out double elRad)
    {
        if ((uint)slotIndex < MaxMobileMounts && _slots[slotIndex].Active)
        {
            ref readonly MobileSlot s = ref _slots[slotIndex];
            mountKey = s.Key;
            position = s.Position;
            azRad = s.Turret.CurrentAzimuthRad;
            elRad = s.Turret.CurrentElevationRad;
            return true;
        }

        mountKey = 0UL;
        position = Vec3.Zero;
        azRad = 0.0;
        elRad = 0.0;
        return false;
    }

    /// <summary>
    /// Synchronizes live Tier-0 SPAA, flak train cars, and surfaced armed vessels into preallocated mount
    /// slots and steps their tracking, slewing, and firing into <paramref name="pool"/> with zero allocations.
    /// </summary>
    public void SyncAndStep(
        double dt,
        GroundVehicleCatalog? vehicleCatalog,
        GroundVehicleSim? groundVehicles,
        TrainConsistSim? trains,
        IReadOnlyList<MaritimeVesselSim>? vessels,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        Vec3 surfaceWindEnu,
        IAaaTerrainLosQuery? terrainLos,
        MissionDate missionDate,
        AaaProjectilePool pool,
        ref DeterministicRandom rng,
        Span<AaaFireRecord> fireOut,
        ref int fireCount,
        double fireTempoScale = 1.0)
    {
        if (!double.IsFinite(dt) || dt <= 0.0)
        {
            return;
        }

        for (int i = 0; i < MaxMobileMounts; i++)
        {
            _slots[i].TouchedThisTick = false;
        }

        // 1. Sync Tier-0 SPAA road vehicles (Wirbelwind, M16 Halftrack, etc.).
        if (vehicleCatalog is not null && groundVehicles is not null)
        {
            ReadOnlySpan<GroundVehicleInstance> vehs = groundVehicles.Vehicles;
            for (int i = 0; i < vehs.Length; i++)
            {
                ref readonly GroundVehicleInstance v = ref vehs[i];
                if (!v.Active || v.IsTumbling || v.Damage.FlakDestroyed
                    || v.Damage.Stage is VehicleDamageStage.Burning or VehicleDamageStage.Wrecked)
                {
                    continue;
                }

                VehicleArchetype arch = vehicleCatalog.GetAt(v.ArchetypeIndex);
                if (string.IsNullOrEmpty(arch.AaaMountId))
                {
                    continue;
                }

                double hpRatio = arch.StructuralHp > 0.0
                    ? DeterministicMath.Clamp(v.Damage.StructuralHp / arch.StructuralHp, 0.0, 1.0)
                    : 1.0;
                Vec3 pos = v.WorldPosition + new Vec3(0.0, 0.0, arch.HeightM + 0.45);
                Vec3 vel = new(DeterministicMath.Cos(v.YawRad) * v.SpeedMs, DeterministicMath.Sin(v.YawRad) * v.SpeedMs, 0.0);
                double defaultAz = AaaTurretKinematics.WrapAngleRad(DeterministicMath.HalfPi - v.YawRad);

                UpsertMount(
                    BuildKey(AaaMobilePlatformKind.RoadVehicle, v.EntityId, 0),
                    AaaMobilePlatformKind.RoadVehicle,
                    (ushort)(0x8000u | (v.EntityId & 0x3FFFu)),
                    mountIndex: 0,
                    MapVehicleFaction(arch.Faction),
                    AaaSiteZoneKind.Land,
                    arch.AaaMountId,
                    pos,
                    vel,
                    v.WorldPosition.Z,
                    hpRatio,
                    suppressed: v.Damage.FlakSuppressionS > 0.0,
                    seaDisturbanceRad: v.SpeedMs > 1.0 ? 0.015 : 0.0,
                    defaultAzRad: defaultAz,
                    enforceDeckArc: false,
                    deckArcCenterAzRad: defaultAz,
                    deckArcHalfRad: DeterministicMath.Pi);
            }
        }

        // 2. Sync Tier-0 Flak train cars (flak_flatcar_20mm, armored trains).
        if (vehicleCatalog is not null && trains is not null)
        {
            int consistCount = trains.Count;
            for (int c = 0; c < consistCount; c++)
            {
                TrainConsist consist = trains.GetConsist(c);
                for (int k = 0; k < consist.CarCount; k++)
                {
                    ref readonly RailCarInstance car = ref consist.Cars[k];
                    if (car.InTunnel || car.Derailed || car.Damage.FlakDestroyed
                        || car.Damage.Stage is VehicleDamageStage.Burning or VehicleDamageStage.Wrecked)
                    {
                        continue;
                    }

                    VehicleArchetype arch = vehicleCatalog.GetAt(car.ArchetypeIndex);
                    if (string.IsNullOrEmpty(arch.AaaMountId))
                    {
                        continue;
                    }

                    double hpRatio = arch.StructuralHp > 0.0
                        ? DeterministicMath.Clamp(car.Damage.StructuralHp / arch.StructuralHp, 0.0, 1.0)
                        : 1.0;
                    Vec3 pos = car.WorldPosition + new Vec3(0.0, 0.0, arch.HeightM + 0.40);
                    Vec3 vel = new(DeterministicMath.Cos(car.YawRad) * consist.SpeedMs, DeterministicMath.Sin(car.YawRad) * consist.SpeedMs, 0.0);
                    double defaultAz = AaaTurretKinematics.WrapAngleRad(DeterministicMath.HalfPi - car.YawRad);

                    UpsertMount(
                        BuildKey(AaaMobilePlatformKind.TrainCar, consist.ConsistId, (byte)k),
                        AaaMobilePlatformKind.TrainCar,
                        (ushort)(0xC000u | (consist.ConsistId & 0x1FFFu)),
                        mountIndex: (byte)k,
                        MapVehicleFaction(arch.Faction),
                        AaaSiteZoneKind.Land,
                        arch.AaaMountId,
                        pos,
                        vel,
                        car.WorldPosition.Z,
                        hpRatio,
                        suppressed: car.Damage.FlakSuppressionS > 0.0,
                        seaDisturbanceRad: consist.SpeedMs > 1.0 ? 0.010 : 0.0,
                        defaultAzRad: defaultAz,
                        enforceDeckArc: false,
                        deckArcCenterAzRad: defaultAz,
                        deckArcHalfRad: DeterministicMath.Pi);
                }
            }
        }

        // 3. Sync surfaced armed naval vessels (respecting DeckAaaActive & AaaSuppressedTimerSec).
        if (vessels is not null)
        {
            int vesselCount = vessels.Count;
            for (int vIdx = 0; vIdx < vesselCount; vIdx++)
            {
                MaritimeVesselSim vessel = vessels[vIdx];
                string[] mountIds = vessel.Spec.DeckAaaMountIds;
                if (mountIds.Length == 0 || !vessel.DeckAaaActive)
                {
                    continue;
                }

                double sinH = DeterministicMath.Sin(vessel.HeadingRad);
                double cosH = DeterministicMath.Cos(vessel.HeadingRad);
                Vec3 shipVel = new(sinH * vessel.SpeedMs, cosH * vessel.SpeedMs, 0.0);
                double deckZ = vessel.ElevationM + vessel.Spec.FreeboardM + 2.0;

                // Unstabilized sea-state roll/pitch disturbance (2°–4° on small craft, damped 0.4× on warships >= 1,000 t),
                // plus bridge/superstructure damage and severe list-angle penalties (ADR-0075).
                double rollPitchDeg = DeterministicMath.Sqrt(
                    vessel.RollDeg * vessel.RollDeg + vessel.PitchDeg * vessel.PitchDeg);
                double baseSeaDeg = DeterministicMath.Clamp(rollPitchDeg * 0.65 + 1.2, 1.5, 4.0);
                double seaScale = vessel.Spec.DisplacementTonnes >= 1000.0 ? 0.40 : 1.0;
                double bridgePenaltyRad = (1.0 - vessel.Damage.SuperstructureIntegrity01) * 0.03
                    + (1.0 - vessel.Damage.GetVitalModuleIntegrity01(VesselVitalModule.Bridge)) * 0.05;
                double listPenaltyRad = DeterministicMath.Abs(vessel.Damage.ListRollDeg) * 0.002;
                double seaDisturbRad = baseSeaDeg * seaScale * DeterministicMath.DegToRad
                    + bridgePenaltyRad + listPenaltyRad;

                int count = System.Math.Min(mountIds.Length, MaritimeHitGeometry.MaxDeckAaaMounts);
                for (int m = 0; m < count; m++)
                {
                    if (!vessel.Damage.IsDeckMountOperational(m))
                    {
                        continue;
                    }

                    // Distribute mounts along bow -> midships -> stern to clear ship superstructure arcs.
                    MaritimeHitGeometry.GetDeckMountLocalPos(vessel.Spec, m, out double alongM, out _, out _);
                    Vec3 mountPos = new(
                        vessel.EastM + sinH * alongM,
                        vessel.NorthM + cosH * alongM,
                        deckZ);

                    double arcCenter = alongM >= 0.0
                        ? vessel.HeadingRad
                        : AaaTurretKinematics.WrapAngleRad(vessel.HeadingRad + DeterministicMath.Pi);
                    double arcHalf = 135.0 * DeterministicMath.DegToRad; // ±135° avoids shooting through own bridge/funnel

                    UpsertMount(
                        BuildKey(AaaMobilePlatformKind.MaritimeVessel, vessel.Id, (byte)m),
                        AaaMobilePlatformKind.MaritimeVessel,
                        (ushort)(0xE000u | (vessel.Id & 0x1FFFu)),
                        mountIndex: (byte)m,
                        MapVesselFaction(vessel.EffectiveFaction),
                        AaaSiteZoneKind.Naval,
                        mountIds[m],
                        mountPos,
                        shipVel,
                        vessel.WaterSurfaceM,
                        vessel.Damage.GetDeckMountIntegrity01(m),
                        suppressed: vessel.Damage.IsDeckMountSuppressed(m),
                        seaDisturbanceRad: seaDisturbRad,
                        defaultAzRad: arcCenter,
                        enforceDeckArc: true,
                        deckArcCenterAzRad: arcCenter,
                        deckArcHalfRad: arcHalf);
                }
            }
        }

        // Release inactive / destroyed / suppressed-away platform slots cleanly and step active mounts.
        int alive = 0;
        for (int i = 0; i < MaxMobileMounts; i++)
        {
            ref MobileSlot slot = ref _slots[i];
            if (!slot.Active)
            {
                continue;
            }

            if (!slot.TouchedThisTick)
            {
                slot.Active = false;
                continue;
            }

            alive++;
            if (targets.IsEmpty)
            {
                continue;
            }

            if (slot.Spec.Category == AaaEquipmentCategory.HeavyGun)
            {
                StepMobileHeavyMount(
                    ref slot, dt, targets, sunElevationDeg, cloudSight, surfaceWindEnu,
                    terrainLos, missionDate, pool, ref rng, fireOut, ref fireCount, fireTempoScale);
            }
            else
            {
                int tgtIdx = AaaLightGunnerModel.SelectLightTarget(
                    slot.Position,
                    slot.Faction,
                    slot.Spec,
                    sunElevationDeg,
                    siteHasSearchlightLock: false,
                    cloudSight,
                    terrainLos,
                    slot.Gunner.HasTrack ? slot.Gunner.TrackedAircraftId : 0u,
                    targets);

                bool hasTarget = tgtIdx >= 0;
                uint tgtId = hasTarget ? targets[tgtIdx].AircraftId : 0u;
                Vec3 tgtPos = hasTarget ? targets[tgtIdx].Position : Vec3.Zero;

                AaaLightGunnerModel.StepLightMount(
                    ref slot.Gunner,
                    ref slot.Turret,
                    slot.Spec,
                    slot.Table,
                    slot.Table.DragAreaOver2Mass,
                    slot.EntityTag,
                    slot.MountIndex,
                    slot.Faction,
                    slot.Position,
                    slot.Velocity,
                    slot.GroundAltM,
                    slot.HpRatio01,
                    slot.Suppressed,
                    sectorAlert: false,
                    linkedLightDirector: slot.PlatformKind == AaaMobilePlatformKind.MaritimeVessel
                        && slot.Spec.CaliberMm >= 37.0,
                    slot.SeaDisturbanceRad,
                    sunElevationDeg,
                    hasTarget,
                    tgtId,
                    tgtPos,
                    surfaceWindEnu,
                    dt,
                    pool,
                    ref rng,
                    fireOut,
                    ref fireCount,
                    slot.EnforceDeckArc,
                    slot.DeckArcCenterAzRad,
                    slot.DeckArcHalfRad,
                    fireTempoScale);
            }
        }

        _activeCount = alive;
    }

    private static void StepMobileHeavyMount(
        ref MobileSlot slot,
        double dt,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        Vec3 surfaceWindEnu,
        IAaaTerrainLosQuery? terrainLos,
        MissionDate missionDate,
        AaaProjectilePool pool,
        ref DeterministicRandom rng,
        Span<AaaFireRecord> fireOut,
        ref int fireCount,
        double fireTempoScale = 1.0)
    {
        if (slot.HeavyCooldownSec > 0.0)
        {
            slot.HeavyCooldownSec = DeterministicMath.Max(0.0, slot.HeavyCooldownSec - dt);
        }

        if (slot.Suppressed)
        {
            slot.Turret.SalvoCommitted = false;
            return;
        }

        int idx = AaaBatteryDirector.SelectHeavyTarget(
            slot.Position,
            slot.Faction,
            slot.Spec.EngagementMinRangeM,
            slot.Spec.EngagementMaxRangeM,
            slot.Spec.EngagementMinAltM,
            slot.Spec.EngagementMaxAltM,
            slot.Gunner.HasTrack ? slot.Gunner.TrackedAircraftId : 0u,
            targets);
        if (idx < 0)
        {
            slot.Turret.SalvoCommitted = false;
            return;
        }

        ref readonly AaaAircraftTarget tgt = ref targets[idx];
        Vec3 rel = tgt.Position - slot.Position;
        if (terrainLos is not null && !terrainLos.IsLineClear(slot.Position, tgt.Position))
        {
            return;
        }

        AaaTurretKinematics.ComputeAngles(rel, out double rawAz, out _);
        if (slot.EnforceDeckArc
            && DeterministicMath.Abs(AaaTurretKinematics.WrapAngleRad(rawAz - slot.DeckArcCenterAzRad)) > slot.DeckArcHalfRad)
        {
            return;
        }

        // Naval heavy dual-purpose director: track target position with smooth naval fire control, no raw velocity peek.
        Vec3 obsVel = Vec3.Zero;
        if (slot.Gunner.HasTrack && slot.Gunner.TrackedAircraftId == tgt.AircraftId && slot.Gunner.HasPrevPos)
        {
            Vec3 dv = (tgt.Position - slot.Gunner.PrevTargetPos) * (1.0 / dt);
            double k = 1.0 - DeterministicMath.Exp(-dt / 4.0);
            slot.Gunner.PrevObsVel += (dv - slot.Gunner.PrevObsVel) * k;
            obsVel = slot.Gunner.PrevObsVel;
        }
        else
        {
            slot.Gunner.HasTrack = true;
            slot.Gunner.TrackedAircraftId = tgt.AircraftId;
            slot.Gunner.PrevObsVel = Vec3.Zero;
            slot.Gunner.AcquisitionRemainingSec = 4.0;
        }
        slot.Gunner.PrevTargetPos = tgt.Position;
        slot.Gunner.HasPrevPos = true;

        if (slot.Gunner.AcquisitionRemainingSec > 0.0)
        {
            slot.Gunner.AcquisitionRemainingSec = DeterministicMath.Max(0.0, slot.Gunner.AcquisitionRemainingSec - dt);
        }

        AaaBallisticShotSolution sol = slot.Table.SolveMovingIntercept(
            slot.Position, tgt.Position, obsVel - slot.Velocity, surfaceWindEnu, slot.Spec.DeadTimeSec, out Vec3 aimPt, refineExact: false);
        if (!sol.Valid)
        {
            return;
        }

        AaaTurretKinematics.StepSlew(ref slot.Turret, sol.AzimuthRad, sol.ElevationRad, slot.Spec, 1.0, dt);

        double clampedTempo = double.IsFinite(fireTempoScale) ? DeterministicMath.Clamp(fireTempoScale, 0.0, 2.0) : 1.0;
        if (clampedTempo <= 0.0 || slot.Gunner.AcquisitionRemainingSec > 0.0 || !slot.Turret.LaidToleranceMet || slot.HeavyCooldownSec > 0.0)
        {
            return;
        }

        bool useVt = AaaFuzePolicy.IsVtFuzeAllowed(slot.Spec, missionDate, slot.ZoneKind);
        double fuzeSec = useVt
            ? DeterministicMath.Clamp(sol.TimeOfFlightSec + 2.0, slot.Spec.MinFuzeSec, slot.Spec.MaxFuzeSec)
            : DeterministicMath.Clamp(sol.TimeOfFlightSec + AaaSensorTracker.SampleNormal(slot.Spec.FuzeScatterSec, ref rng), slot.Spec.MinFuzeSec, slot.Spec.MaxFuzeSec);
        bool vtWorks = useVt && rng.NextDouble() < AaaFuzePolicy.VtDefaultReliability;

        double dispRad = (slot.Spec.GunDispersionMil > 0.0 ? slot.Spec.GunDispersionMil : 2.0) * 0.001 + slot.SeaDisturbanceRad * 0.5;
        double az = AaaTurretKinematics.WrapAngleRad(sol.AzimuthRad + AaaSensorTracker.SampleNormal(dispRad, ref rng));
        double el = DeterministicMath.Clamp(sol.ElevationRad + AaaSensorTracker.SampleNormal(dispRad, ref rng), -0.15, 1.48);
        Vec3 launchVel = AaaTurretKinematics.DirectionFromAngles(az, el) * slot.Spec.MuzzleVelocityMs + slot.Velocity;
        byte seed = (byte)(rng.NextUInt64() & 0xFFUL);

        pool.Spawn(
            slot.EntityTag,
            slot.MountIndex,
            slot.Faction,
            useVt ? AaaProjectileKind.HeavyVt : AaaProjectileKind.HeavyTimed,
            slot.Position,
            launchVel,
            aimPt,
            slot.Spec.MuzzleVelocityMs,
            fuzeSec,
            slot.Spec.MinFuzeSec,
            0.0,
            0.0,
            slot.Spec.CaliberMm,
            slot.Spec.ShellMassKg,
            slot.Spec.ExplosiveMassKg,
            slot.Table.DragAreaOver2Mass,
            slot.Spec.DirectDamage,
            slot.GroundAltM,
            vtWorks,
            seed);

        slot.HeavyCooldownSec = (60.0 / DeterministicMath.Max(1.0, slot.Spec.FireRateRpm))
            / DeterministicMath.Max(0.10, clampedTempo);
        if (fireCount < fireOut.Length)
        {
            byte calCode = AaaFireRecord.EncodeCaliberCode(slot.Spec.CaliberMm);
            fireOut[fireCount++] = new AaaFireRecord(
                slot.EntityTag,
                slot.MountIndex,
                AaaFireEventKind.HeavyMuzzleFire,
                slot.Position,
                RadiusCode: calCode >= 3 ? (byte)3 : (byte)2,
                Seed: seed,
                Velocity: launchVel,
                Faction: slot.Faction,
                CaliberCode: calCode);
        }
    }

    private void UpsertMount(
        ulong key,
        AaaMobilePlatformKind kind,
        ushort entityTag,
        byte mountIndex,
        AaaFaction faction,
        AaaSiteZoneKind zoneKind,
        string equipmentId,
        Vec3 position,
        Vec3 velocity,
        double groundAltM,
        double hpRatio01,
        bool suppressed,
        double seaDisturbanceRad,
        double defaultAzRad,
        bool enforceDeckArc,
        double deckArcCenterAzRad,
        double deckArcHalfRad)
    {
        if (!_catalog.TryGetEquipment(equipmentId, out AaaEquipmentSpec? spec) || spec is null)
        {
            return;
        }

        AaaBallisticsTable? table = _catalog.GetBallisticsTable(equipmentId);
        if (table is null)
        {
            return;
        }

        int existing = -1;
        int free = -1;
        for (int i = 0; i < MaxMobileMounts; i++)
        {
            if (_slots[i].Active && _slots[i].Key == key)
            {
                existing = i;
                break;
            }
            if (!_slots[i].Active && free < 0)
            {
                free = i;
            }
        }

        int idx = existing >= 0 ? existing : free;
        if (idx < 0)
        {
            return;
        }

        ref MobileSlot s = ref _slots[idx];
        if (existing < 0)
        {
            s = default;
            s.Active = true;
            s.Key = key;
            s.Turret = new AaaTurretState
            {
                CurrentAzimuthRad = defaultAzRad,
                CurrentElevationRad = 20.0 * DeterministicMath.DegToRad,
                CommandedAzimuthRad = defaultAzRad,
                CommandedElevationRad = 20.0 * DeterministicMath.DegToRad,
            };
        }

        s.TouchedThisTick = true;
        s.PlatformKind = kind;
        s.EntityTag = entityTag;
        s.MountIndex = mountIndex;
        s.Faction = faction;
        s.ZoneKind = zoneKind;
        s.Spec = spec;
        s.Table = table;
        s.Position = position;
        s.Velocity = velocity;
        s.GroundAltM = groundAltM;
        s.HpRatio01 = hpRatio01;
        s.Suppressed = suppressed;
        s.SeaDisturbanceRad = seaDisturbanceRad;
        s.EnforceDeckArc = enforceDeckArc;
        s.DeckArcCenterAzRad = deckArcCenterAzRad;
        s.DeckArcHalfRad = deckArcHalfRad;
    }

    private static ulong BuildKey(AaaMobilePlatformKind kind, uint entityId, byte mountIndex) =>
        ((ulong)kind << 56) | ((ulong)entityId << 8) | mountIndex;

    private static AaaFaction MapVehicleFaction(VehicleFaction f) =>
        f switch
        {
            VehicleFaction.Axis => AaaFaction.Axis,
            VehicleFaction.Allies => AaaFaction.Allied,
            _ => AaaFaction.Neutral,
        };

    private static AaaFaction MapVesselFaction(VesselFaction f) =>
        f switch
        {
            VesselFaction.Axis => AaaFaction.Axis,
            VesselFaction.Allied => AaaFaction.Allied,
            _ => AaaFaction.Neutral,
        };
}
