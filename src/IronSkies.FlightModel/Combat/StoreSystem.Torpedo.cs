using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Reason an aerial torpedo failed to arm, enter cleanly, or reach a target (ADR-0075).</summary>
public enum TorpedoFailureReason : byte
{
    None = 0,
    TooFast = 1,
    TooHigh = 2,
    ExcessivePitch = 3,
    ExcessiveBank = 4,
    ShallowWater = 5,
    DryLand = 6,
    UnarmedImpact = 7,
    RangeExhausted = 8,
}

/// <summary>Zero-allocation snapshot of a live torpedo (in flight or running underwater).</summary>
public readonly record struct ActiveTorpedoSnapshot(
    int SlotIndex,
    string StoreId,
    Vec3 Position,
    Vec3 EnuPosition,
    Vec3 Velocity,
    double HeadingRad,
    double DistanceRunM,
    double DepthM,
    bool InWater,
    bool Armed);

public sealed partial class StoreSystem
{
    private readonly uint[] _detonationDirectVesselId = new uint[MaxEvents];
    private readonly bool[] _detonationHasDirectVesselHit = new bool[MaxEvents];
    private readonly MaritimeSegmentHit[] _detonationDirectVesselHit = new MaritimeSegmentHit[MaxEvents];

    /// <summary>Optional maritime target &amp; water-depth query for torpedoes and direct OBB hits.</summary>
    public IMaritimeStoreTargetQuery? MaritimeTargetQuery { get; set; }

    /// <summary>Most recent torpedo failure reason (drop envelope, shoal, dud, or range exhaustion).</summary>
    public TorpedoFailureReason LastTorpedoFailureReason { get; private set; }

    /// <summary>True when at least one station still carries an aerial torpedo.</summary>
    public bool HasRemainingTorpedoes
    {
        get
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                if (_stations[i].Remaining > 0 && _stations[i].Store.IsTorpedo)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>Count of active torpedoes currently in air or running underwater.</summary>
    public int ActiveTorpedoCount
    {
        get
        {
            int count = 0;
            for (int i = 0; i < MaxFallingStores; i++)
            {
                if (_pool[i].Active && _pool[i].Store.IsTorpedo)
                {
                    count++;
                }
            }

            return count;
        }
    }

    /// <summary>Copies the <paramref name="index"/>-th active torpedo snapshot without allocating.</summary>
    public bool TryGetActiveTorpedo(int index, out ActiveTorpedoSnapshot snapshot)
    {
        int seen = 0;
        for (int i = 0; i < MaxFallingStores; i++)
        {
            FallingStore store = _pool[i];
            if (!store.Active || !store.Store.IsTorpedo)
            {
                continue;
            }

            if (seen == index)
            {
                snapshot = new ActiveTorpedoSnapshot(
                    i,
                    store.Store.Id,
                    store.Position,
                    store.TorpedoInWater ? store.TorpedoEnuPosition : store.Position,
                    store.Velocity,
                    store.TorpedoHeadingRad,
                    store.TorpedoRunDistanceM,
                    store.TorpedoDepthM,
                    store.TorpedoInWater,
                    store.TorpedoArmedInWater);
                return true;
            }

            seen++;
        }

        snapshot = default;
        return false;
    }

    /// <summary>Reads the direct 3D vessel OBB hit attached to detonation <paramref name="detonationIndex"/>.</summary>
    public bool TryGetDetonationDirectVesselHit(int detonationIndex, out uint vesselId, out MaritimeSegmentHit hit)
    {
        if ((uint)detonationIndex >= (uint)_eventCount || !_detonationHasDirectVesselHit[detonationIndex])
        {
            vesselId = 0u;
            hit = default;
            return false;
        }

        vesselId = _detonationDirectVesselId[detonationIndex];
        hit = _detonationDirectVesselHit[detonationIndex];
        return true;
    }

    /// <summary>Validates aircraft release parameters against historical torpedo drop envelope limits.</summary>
    public static (bool InEnvelope, TorpedoFailureReason Reason) EvaluateTorpedoDropEnvelope(
        StoreDefinition def,
        double iasMs,
        double aglM,
        double pitchDeg,
        double rollDeg)
    {
        if (!def.IsTorpedo)
        {
            return (true, TorpedoFailureReason.None);
        }

        if (def.TorpedoMaxDropSpeedMs > 0.0 && iasMs > def.TorpedoMaxDropSpeedMs)
        {
            return (false, TorpedoFailureReason.TooFast);
        }

        if (def.TorpedoMaxDropAltitudeM > 0.0 && aglM > def.TorpedoMaxDropAltitudeM)
        {
            return (false, TorpedoFailureReason.TooHigh);
        }

        double maxPitch = def.TorpedoMaxEntryPitchDeg > 0.0 ? def.TorpedoMaxEntryPitchDeg : 22.0;
        if (DeterministicMath.Abs(pitchDeg) > maxPitch)
        {
            return (false, TorpedoFailureReason.ExcessivePitch);
        }

        double maxBank = def.TorpedoMaxDropBankDeg > 0.0 ? def.TorpedoMaxDropBankDeg : 25.0;
        if (DeterministicMath.Abs(rollDeg) > maxBank)
        {
            return (false, TorpedoFailureReason.ExcessiveBank);
        }

        return (true, TorpedoFailureReason.None);
    }

    private void InitializeTorpedoSlot(
        FallingStore slot,
        StoreDefinition def,
        Quat orientation,
        Vec3 position,
        Vec3 velocity,
        IGroundSurface ground,
        ICombatFrame? frame)
    {
        slot.TorpedoInWater = false;
        slot.TorpedoArmedInWater = false;
        slot.TorpedoRunDistanceM = 0.0;
        slot.TorpedoDepthM = 0.0;
        slot.TorpedoSurfaceElevM = 0.0;
        slot.TorpedoHeadingRad = 0.0;
        slot.TorpedoDropIasMs = 0.0;
        slot.TorpedoDropAglM = 0.0;
        slot.TorpedoDropPitchDeg = 0.0;
        slot.TorpedoDropRollDeg = 0.0;
        slot.TorpedoEnuPosition = Vec3.Zero;
        slot.DirectVesselId = 0u;
        slot.HasDirectVesselHit = false;
        slot.DirectVesselHit = default;

        if (!def.IsTorpedo)
        {
            return;
        }

        Vec3 fwd = orientation.Rotate(Vec3.UnitX);
        Vec3 right = orientation.Rotate(Vec3.UnitY);
        double pitchDeg = DeterministicMath.Asin(DeterministicMath.Clamp(fwd.Z, -1.0, 1.0)) * (180.0 / DeterministicMath.Pi);
        double rollDeg = DeterministicMath.Asin(DeterministicMath.Clamp(-right.Z, -1.0, 1.0)) * (180.0 / DeterministicMath.Pi);

        double aglM;
        if (frame is not null && frame.TryWorldToLocalEnu(slot.Position, out Vec3 enuPos))
        {
            aglM = DeterministicMath.Max(0.0, enuPos.Z - ground.HeightAt(enuPos.X, enuPos.Y));
        }
        else
        {
            aglM = DeterministicMath.Max(0.0, position.Z - ground.HeightAt(position.X, position.Y));
        }

        slot.TorpedoDropIasMs = velocity.Length;
        slot.TorpedoDropAglM = aglM;
        slot.TorpedoDropPitchDeg = pitchDeg;
        slot.TorpedoDropRollDeg = rollDeg;
        slot.TorpedoHeadingRad = DeterministicMath.Atan2(velocity.X, velocity.Y);
    }

    private void ClearDirectVesselEventRing()
    {
        for (int i = 0; i < MaxEvents; i++)
        {
            _detonationHasDirectVesselHit[i] = false;
            _detonationDirectVesselId[i] = 0u;
        }
    }

    private void RecordDirectVesselForDetonation(int eventIndex, FallingStore store)
    {
        if ((uint)eventIndex >= (uint)MaxEvents)
        {
            return;
        }

        _detonationHasDirectVesselHit[eventIndex] = store.HasDirectVesselHit;
        _detonationDirectVesselId[eventIndex] = store.DirectVesselId;
        _detonationDirectVesselHit[eventIndex] = store.DirectVesselHit;
    }

    private bool TryHandleTorpedoSplash(
        FallingStore store,
        in Vec3 contact,
        ImpactMediumKind medium,
        ICombatFrame? frame)
    {
        if (!store.Store.IsTorpedo)
        {
            return false;
        }

        if (medium != ImpactMediumKind.Water)
        {
            LastTorpedoFailureReason = TorpedoFailureReason.DryLand;
            EmitImpactFx(new DetonationEvent(
                contact, 4.0, 0.0, store.Store.WarheadClass, store.Store.ExplosiveFiller, medium,
                0.0, store.Velocity, false, 0.0, DetonationEventKind.KineticImpact));
            store.Active = false;
            return true;
        }

        (bool inEnvelope, TorpedoFailureReason reason) = EvaluateTorpedoDropEnvelope(
            store.Store,
            store.TorpedoDropIasMs,
            store.TorpedoDropAglM,
            store.TorpedoDropPitchDeg,
            store.TorpedoDropRollDeg);
        if (!inEnvelope)
        {
            LastTorpedoFailureReason = reason;
            EmitImpactFx(new DetonationEvent(
                contact, 5.0, 0.0, store.Store.WarheadClass, store.Store.ExplosiveFiller, ImpactMediumKind.Water,
                0.0, store.Velocity, false, 0.0, DetonationEventKind.KineticImpact));
            store.Active = false;
            return true;
        }

        Vec3 enu = contact;
        if (frame is not null)
        {
            frame.TryWorldToLocalEnu(contact, out enu);
        }

        double surfaceElev = enu.Z;
        if (MaritimeTargetQuery is { } mq
            && mq.TrySampleWaterDepth(enu.X, enu.Y, out double sampSurf, out double waterDepth, out bool isWater))
        {
            if (!isWater)
            {
                LastTorpedoFailureReason = TorpedoFailureReason.DryLand;
                store.Active = false;
                return true;
            }

            if (waterDepth < store.Store.TorpedoRunDepthM + 2.0)
            {
                LastTorpedoFailureReason = TorpedoFailureReason.ShallowWater;
                EmitImpactFx(new DetonationEvent(
                    contact, 4.0, 0.0, store.Store.WarheadClass, store.Store.ExplosiveFiller, ImpactMediumKind.Water,
                    0.0, store.Velocity, false, 0.0, DetonationEventKind.KineticImpact));
                store.Active = false;
                return true;
            }

            surfaceElev = sampSurf;
        }

        Vec3 velEnu = frame is not null ? frame.ToLocalVector(store.Velocity) : store.Velocity;
        double hdg = (velEnu.X * velEnu.X + velEnu.Y * velEnu.Y) > 1.0
            ? DeterministicMath.Atan2(velEnu.X, velEnu.Y)
            : store.TorpedoHeadingRad;

        store.TorpedoInWater = true;
        store.TorpedoArmedInWater = store.Store.TorpedoArmingDistanceM <= 0.0;
        store.TorpedoRunDistanceM = 0.0;
        store.TorpedoDepthM = 0.5;
        store.TorpedoSurfaceElevM = surfaceElev;
        store.TorpedoHeadingRad = hdg;
        store.TorpedoEnuPosition = enu;
        store.Position = contact;
        store.Velocity = new Vec3(
            DeterministicMath.Sin(hdg) * store.Store.TorpedoRunSpeedMs,
            DeterministicMath.Cos(hdg) * store.Store.TorpedoRunSpeedMs,
            0.0);
        store.ImpactMedium = ImpactMediumKind.Water;
        EmitImpactFx(new DetonationEvent(
            contact, 6.0, 0.0, store.Store.WarheadClass, store.Store.ExplosiveFiller, ImpactMediumKind.Water,
            0.0, store.Velocity, false, 0.0, DetonationEventKind.KineticImpact));
        return true;
    }

    private void StepTorpedoInWater(FallingStore store, double dt, ICombatFrame? frame)
    {
        double speed = store.Store.TorpedoRunSpeedMs;
        double targetDepth = store.Store.TorpedoRunDepthM;
        double prevDepth = store.TorpedoDepthM;
        double depthStep = (targetDepth - prevDepth) * DeterministicMath.Clamp(dt * 1.4, 0.0, 1.0);
        if (prevDepth < targetDepth && depthStep < 0.0) depthStep = 0.0;
        store.TorpedoDepthM = DeterministicMath.Clamp(prevDepth + depthStep, 0.5, targetDepth + 2.0);

        double sinH = DeterministicMath.Sin(store.TorpedoHeadingRad);
        double cosH = DeterministicMath.Cos(store.TorpedoHeadingRad);
        Vec3 prevEnu = store.TorpedoEnuPosition;
        double advance = speed * dt;
        Vec3 nextEnu = new(
            prevEnu.X + sinH * advance,
            prevEnu.Y + cosH * advance,
            store.TorpedoSurfaceElevM - store.TorpedoDepthM);

        store.TorpedoRunDistanceM += advance;
        if (!store.TorpedoArmedInWater && store.TorpedoRunDistanceM >= store.Store.TorpedoArmingDistanceM)
        {
            store.TorpedoArmedInWater = true;
        }

        if (MaritimeTargetQuery is { } mq)
        {
            if (mq.TrySampleWaterDepth(nextEnu.X, nextEnu.Y, out double surf, out double depth, out bool isWater))
            {
                if (!isWater)
                {
                    LastTorpedoFailureReason = TorpedoFailureReason.DryLand;
                    store.Active = false;
                    return;
                }

                if (depth < store.TorpedoDepthM + 0.5)
                {
                    LastTorpedoFailureReason = TorpedoFailureReason.ShallowWater;
                    store.Active = false;
                    return;
                }

                store.TorpedoSurfaceElevM = surf;
                nextEnu = new Vec3(nextEnu.X, nextEnu.Y, surf - store.TorpedoDepthM);
            }

            double proxR = store.Store.TorpedoProximityRadiusM;
            bool hitVessel = mq.TryIntersectVesselSegment(prevEnu, nextEnu, out uint vesselId, out MaritimeSegmentHit hit);
            if (!hitVessel && proxR > 0.0)
            {
                // Magnetic influence pistol: detonate cleanly beneath shallow-draft hulls (e.g. destroyers).
                Vec3 proxP0 = new(prevEnu.X, prevEnu.Y, prevEnu.Z + proxR);
                Vec3 proxP1 = new(nextEnu.X, nextEnu.Y, nextEnu.Z + proxR);
                hitVessel = mq.TryIntersectVesselSegment(proxP0, proxP1, out vesselId, out hit);
            }

            if (hitVessel)
            {
                Vec3 worldHit = frame is not null && frame.TryLocalEnuToWorld(hit.WorldHitPos, out Vec3 wHit) ? wHit : hit.WorldHitPos;
                if (!store.TorpedoArmedInWater)
                {
                    LastTorpedoFailureReason = TorpedoFailureReason.UnarmedImpact;
                    EmitImpactFx(new DetonationEvent(
                        worldHit, 4.0, 0.0, store.Store.WarheadClass, store.Store.ExplosiveFiller,
                        ImpactMediumKind.Water, 0.0, store.Velocity, false, 0.0, DetonationEventKind.KineticImpact));
                    store.Active = false;
                    return;
                }

                store.TorpedoEnuPosition = hit.WorldHitPos;
                store.Position = worldHit;
                store.ImpactMedium = ImpactMediumKind.Water;
                store.ImpactVelocity = store.Velocity;
                store.DirectVesselId = vesselId;
                store.HasDirectVesselHit = true;
                store.DirectVesselHit = hit with { IsWaterline = true };
                Detonate(store, worldHit);
                store.Active = false;
                return;
            }
        }

        store.TorpedoEnuPosition = nextEnu;
        store.Position = frame is not null && frame.TryLocalEnuToWorld(nextEnu, out Vec3 wNext) ? wNext : nextEnu;
        store.Velocity = new Vec3(sinH * speed, cosH * speed, 0.0);

        if (store.TorpedoRunDistanceM >= store.Store.TorpedoMaxRangeM)
        {
            LastTorpedoFailureReason = TorpedoFailureReason.RangeExhausted;
            store.Active = false;
        }
    }

    private ImpactMediumKind ClassifyGroundMedium(Vec3 contact, IGroundSurface ground, ICombatFrame? frame)
    {
        double eastM = contact.X;
        double northM = contact.Y;
        if (frame is not null)
        {
            frame.TryWorldToHorizontal(contact, out eastM, out northM);
        }

        if (frame is not null && frame.TrySampleSurfaceMaterial(contact, out GroundSurfaceKind frameSurface))
        {
            ImpactMediumKind mapped = MapSurfaceKind(frameSurface);
            if (mapped != ImpactMediumKind.SoilGrass)
            {
                return mapped;
            }
        }
        else if (frame is null && ground is ISurfaceMaterialQuery matQuery)
        {
            ImpactMediumKind mapped = MapSurfaceKind(matQuery.SurfaceAt(eastM, northM).Kind);
            if (mapped != ImpactMediumKind.SoilGrass)
            {
                return mapped;
            }
        }

        if (ForestCanopyQuery is not null && ForestCanopyQuery.CanopyHeightAt(eastM, northM) > 1.5)
        {
            return ImpactMediumKind.ForestWoodland;
        }

        return ImpactMediumKind.SoilGrass;
    }

    private static ImpactMediumKind MapSurfaceKind(GroundSurfaceKind surface) => surface switch
    {
        GroundSurfaceKind.Water => ImpactMediumKind.Water,
        GroundSurfaceKind.Concrete or GroundSurfaceKind.Tarmac or GroundSurfaceKind.SommerfeldTrack or GroundSurfaceKind.CrushedLimestone
            => ImpactMediumKind.ConcreteTarmac,
        GroundSurfaceKind.DesertSand => ImpactMediumKind.DrySand,
        GroundSurfaceKind.WinterSnow => ImpactMediumKind.Snow,
        GroundSurfaceKind.Mud => ImpactMediumKind.Mud,
        _ => ImpactMediumKind.SoilGrass,
    };

    private bool TryCheckDirectVesselHit(
        FallingStore store,
        in Vec3 prevPos,
        in Vec3 currPos,
        ICombatFrame? frame,
        out uint vesselId,
        out MaritimeSegmentHit hit)
    {
        vesselId = 0u;
        hit = default;
        if (store.Inert || store.Store.IsTorpedo || MaritimeTargetQuery is not { } mq)
        {
            return false;
        }

        Vec3 enuP0 = prevPos;
        Vec3 enuP1 = currPos;
        if (frame is not null)
        {
            frame.TryWorldToLocalEnu(prevPos, out enuP0);
            frame.TryWorldToLocalEnu(currPos, out enuP1);
        }

        if (!mq.TryIntersectVesselSegment(enuP0, enuP1, out vesselId, out hit))
        {
            return false;
        }

        return true;
    }
}
