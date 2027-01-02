using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const int MaxServerTier0Vessels = 48;

    private readonly List<MaritimeVesselSim> _serverMaritimeVessels = new(MaxServerTier0Vessels);
    private readonly Dictionary<uint, MaritimeVesselSim> _serverVesselByActorId = new(MaxServerTier0Vessels);
    private readonly Dictionary<uint, int> _serverVesselLastSeenStep = new(MaxServerTier0Vessels);
    private ServerMaritimeStoreTargetAdapter? _serverMaritimeStoreAdapter;
    private readonly List<uint> _serverStaleVesselIds = new(MaxServerTier0Vessels);

    private sealed class ServerMaritimeStoreTargetAdapter(List<MaritimeVesselSim> vessels) : IMaritimeStoreTargetQuery
    {
        public bool TryIntersectVesselSegment(
            in Vec3 enuP0,
            in Vec3 enuP1,
            out uint vesselId,
            out MaritimeSegmentHit hit)
        {
            vesselId = 0u;
            hit = default;
            double bestT = 2.0;
            bool found = false;
            for (int i = 0; i < vessels.Count; i++)
            {
                MaritimeVesselSim v = vessels[i];
                if (v.State == SubmarineState.Sunk) continue;
                if (MaritimeHitGeometry.TryIntersectSegment(v, enuP0, enuP1, out MaritimeSegmentHit cand) && cand.T < bestT)
                {
                    bestT = cand.T;
                    vesselId = v.Id;
                    hit = cand;
                    found = true;
                }
            }

            return found;
        }

        public bool TrySampleWaterDepth(
            double eastM,
            double northM,
            out double surfaceElevM,
            out double waterDepthM,
            out bool isWater)
        {
            surfaceElevM = 0.0;
            waterDepthM = 60.0;
            isWater = true;
            return true;
        }
    }

    private void SyncServerMaritimeCombatMirror(double dt, int playerCount)
    {
        if (_trafficWorld is null || _lwCatalogs is null)
        {
            return;
        }

        int addedOrUpdated = 0;
        int actorCount = _trafficWorld.ActorCount;
        for (int i = 0; i < actorCount && addedOrUpdated < MaxServerTier0Vessels; i++)
        {
            ref readonly TrafficActorRecord rec = ref _trafficWorld.Director.GetActor(i);
            if (rec.Domain != TrafficDomain.Sea || rec.IsDead)
            {
                continue;
            }

            bool nearPlayer = false;
            for (int p = 0; p < playerCount; p++)
            {
                (double pe, double pn) = _lwTrafficPosScratch[p];
                double dx = rec.EastMeters - pe;
                double dy = rec.NorthMeters - pn;
                if (dx * dx + dy * dy <= 28_000.0 * 28_000.0)
                {
                    nearPlayer = true;
                    break;
                }
            }
            if (!nearPlayer)
            {
                continue;
            }

            uint id32 = (uint)rec.ActorId;
            double heading = _trafficWorld.Director.GetActorHeadingRad(i);
            if (!_serverVesselByActorId.TryGetValue(id32, out MaritimeVesselSim? vessel))
            {
                if (_serverMaritimeVessels.Count >= MaxServerTier0Vessels)
                {
                    continue;
                }

                string specId = rec.Faction == TrafficFaction.Axis
                    ? (rec.ArchetypeId == 2u ? "destroyer" : "vorpostenboot")
                    : (rec.ArchetypeId == 2u ? "destroyer" : "freighter");
                if (!_lwCatalogs.Vessels.TryGetById(specId, out MaritimeVesselSpec spec))
                {
                    continue;
                }

                vessel = new MaritimeVesselSim(id32, spec, rec.EastMeters, rec.NorthMeters, heading, rec.ActorId);
                _serverVesselByActorId[id32] = vessel;
                _serverMaritimeVessels.Add(vessel);
            }

            vessel.RuntimeFaction = rec.Faction switch
            {
                TrafficFaction.Axis => VesselFaction.Axis,
                TrafficFaction.Allies or TrafficFaction.Soviet => VesselFaction.Allied,
                _ => VesselFaction.Neutral,
            };
            _serverVesselLastSeenStep[id32] = (int)_simStep;

            if (vessel.State != SubmarineState.Sunk)
            {
                double dx = rec.EastMeters - vessel.EastM;
                double dy = rec.NorthMeters - vessel.NorthM;
                double distSq = dx * dx + dy * dy;
                if (distSq > 120.0 * 120.0)
                {
                    vessel = new MaritimeVesselSim(id32, vessel.Spec, rec.EastMeters, rec.NorthMeters, heading, rec.ActorId)
                    {
                        RuntimeFaction = vessel.RuntimeFaction,
                    };
                    _serverVesselByActorId[id32] = vessel;
                    int listIdx = _serverMaritimeVessels.FindIndex(v => v.Id == id32);
                    if (listIdx >= 0) _serverMaritimeVessels[listIdx] = vessel;
                }
                else
                {
                    double desiredHdg = distSq > 25.0 ? DeterministicMath.Atan2(dx, dy) : heading;
                    double deltaHdg = desiredHdg - vessel.HeadingRad;
                    deltaHdg -= DeterministicMath.TwoPi * DeterministicMath.Floor(deltaHdg / DeterministicMath.TwoPi + 0.5);
                    double rudder = System.Math.Clamp(deltaHdg * 1.4, -1.0, 1.0);
                    double throttle = rec.SpeedCmS > 10
                        ? System.Math.Clamp((rec.SpeedCmS * 0.01) / System.Math.Max(1.0, vessel.Spec.MaxSpeedMs), 0.0, 1.0)
                        : 0.0;
                    var cmd = new MaritimeControlInput(throttle, rudder);
                    vessel.Step(in cmd, ConstantWaterQuery.OpenOcean, 0.0, 0.0, dt);
                }
            }

            addedOrUpdated++;
        }

        _serverStaleVesselIds.Clear();
        for (int i = 0; i < _serverMaritimeVessels.Count; i++)
        {
            MaritimeVesselSim v = _serverMaritimeVessels[i];
            if (v.State == SubmarineState.Sunk
                || !_serverVesselLastSeenStep.TryGetValue(v.Id, out int lastSeen)
                || (int)_simStep - lastSeen > 2400)
            {
                _serverStaleVesselIds.Add(v.Id);
            }
        }

        for (int i = 0; i < _serverStaleVesselIds.Count; i++)
        {
            uint id = _serverStaleVesselIds[i];
            if (_serverVesselByActorId.Remove(id, out MaritimeVesselSim? rem))
            {
                _serverMaritimeVessels.Remove(rem);
                _serverVesselLastSeenStep.Remove(id);
            }
        }
    }

    private void AttachServerMaritimeStoreQuery(ServerPlayer player)
    {
        _serverMaritimeStoreAdapter ??= new ServerMaritimeStoreTargetAdapter(_serverMaritimeVessels);
        if (!ReferenceEquals(player.Sim.Stores.MaritimeTargetQuery, _serverMaritimeStoreAdapter))
        {
            player.Sim.Stores.MaritimeTargetQuery = _serverMaritimeStoreAdapter;
        }
    }

    private void ApplyServerMaritimeBlast(StoreSystem stores, int detIndex, in DetonationEvent det, long attackerPeerId)
    {
        if (_serverMaritimeVessels.Count == 0 || _trafficWorld is null)
        {
            return;
        }

        Vec3 localPos = det.Position;
        if (IsGlobe)
        {
            if (GlobeOrigin is null
                || !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                    det.Position, GlobeOrigin, GlobeRender.Datum, out localPos))
            {
                return;
            }
        }

        uint skipId = 0u;
        if (stores.TryGetDetonationDirectVesselHit(detIndex, out uint directId, out MaritimeSegmentHit directHit)
            && _serverVesselByActorId.TryGetValue(directId, out MaritimeVesselSim? directVessel))
        {
            skipId = directId;
            VesselWeaponKind kind = det.Warhead == WarheadClass.Torpedo
                ? VesselWeaponKind.Torpedo
                : (det.Warhead == WarheadClass.RocketHe ? VesselWeaponKind.Rocket : VesselWeaponKind.DirectBomb);
            double penMm = MaritimeHitGeometry.EstimateBombArmorPenetrationMm(
                det.ExplosiveKg, det.ExplosiveKg * 2.2, det.ImpactVelocity.Length, det.Warhead);
            var hit = new MaritimeProjectileHit(
                directHit.Zone, kind, penMm, det.ExplosiveKg * 8.0, det.ExplosiveKg, det.Radius,
                IsIncendiary: det.Warhead is WarheadClass.IncendiaryOil or WarheadClass.IncendiaryThermite,
                IsWaterline: directHit.IsWaterline,
                SideSign: directHit.SideSign,
                TargetModule: directHit.Module,
                DeckMountIndex: directHit.DeckMountIndex,
                ImpactObliquityDeg: directHit.ImpactObliquityDeg,
                Warhead: det.Warhead,
                Filler: det.Filler,
                IsBelowWaterline: det.Warhead == WarheadClass.Torpedo || det.Medium == ImpactMediumKind.Water);
            directVessel.ApplyDetailedProjectileHit(in hit);
            SyncServerVesselDamageToTrafficWorld(directVessel, attackerPeerId);
        }

        double reach = det.Medium == ImpactMediumKind.Water
            ? det.Radius * MaritimeDamageModel.MiningShockRadiusMultiplier
            : det.Radius;
        for (int i = 0; i < _serverMaritimeVessels.Count; i++)
        {
            MaritimeVesselSim v = _serverMaritimeVessels[i];
            if (v.Id == skipId || v.State == SubmarineState.Sunk) continue;
            if (!MaritimeHitGeometry.TryEvaluateBlastOnVessel(v, localPos, reach, out MaritimeBlastHit blast)) continue;
            if (blast.IsBelowWaterline || det.Medium == ImpactMediumKind.Water)
            {
                var shock = new MaritimeBlastShock(localPos, det.ExplosiveKg, det.Radius, det.Filler, ImpactMediumKind.Water);
                if (v.ApplyUnderwaterShock(in shock))
                {
                    SyncServerVesselDamageToTrafficWorld(v, attackerPeerId);
                }
            }
        }
    }

    private void SyncServerVesselDamageToTrafficWorld(MaritimeVesselSim vessel, long attackerPeerId)
    {
        if (_trafficWorld is null)
        {
            return;
        }

        if (vessel.State == SubmarineState.Sunk)
        {
            _trafficWorld.ApplyDamageToActor(vessel.Id, 1.0, attackerPeerId);
            SyncTrafficConvoysToTaskGenerator(attackerPeerId);
            return;
        }

        double dmg01 = DeterministicMath.Clamp(
            vessel.Damage.TotalFlood01 * 0.45 + vessel.Damage.FireIntensity01 * 0.25 + (1.0 - vessel.Damage.HullIntegrity01) * 0.35,
            0.0,
            0.95);
        if (dmg01 > 0.02)
        {
            _trafficWorld.ApplyDamageToActor(vessel.Id, dmg01, attackerPeerId);
            SyncTrafficConvoysToTaskGenerator(attackerPeerId);
        }
    }

    private void ForwardServerPlayerGunsToMaritimeVessels(long attackerPeerId, ServerPlayer player)
    {
        if (_serverMaritimeVessels.Count == 0 || player.Sim.Weapons.Projectiles.Count == 0)
        {
            return;
        }

        IReadOnlyList<Projectile> projectiles = player.Sim.Weapons.Projectiles;
        for (int p = 0; p < projectiles.Count; p++)
        {
            Projectile proj = projectiles[p];
            if (!proj.Alive) continue;

            Vec3 segEnd = proj.Position;
            Vec3 segStart = segEnd - proj.Velocity * (1.0 / 240.0);
            if (IsGlobe)
            {
                if (GlobeOrigin is null
                    || !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(segStart, GlobeOrigin, GlobeRender.Datum, out segStart)
                    || !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(segEnd, GlobeOrigin, GlobeRender.Datum, out segEnd))
                {
                    continue;
                }
            }

            double caliberMm = proj.CaliberMm > 0.0 ? proj.CaliberMm : 12.7;
            VesselWeaponKind weaponKind = caliberMm >= 30.0
                ? VesselWeaponKind.HeavyCannon
                : (caliberMm >= 18.0 ? VesselWeaponKind.Cannon20mm : VesselWeaponKind.MachineGun);
            double penMm = proj.PenetrationMmRha > 0.0 ? proj.PenetrationMmRha : caliberMm * 0.9;
            double dmgPts = proj.Damage > 0.0 ? proj.Damage : caliberMm * 1.2;
            bool incendiary = proj.Incendiary;

            for (int v = 0; v < _serverMaritimeVessels.Count; v++)
            {
                MaritimeVesselSim vessel = _serverMaritimeVessels[v];
                if (vessel.State == SubmarineState.Sunk) continue;
                if (!MaritimeHitGeometry.TryIntersectSegment(vessel, segStart, segEnd, out MaritimeSegmentHit hit)) continue;

                var pHit = new MaritimeProjectileHit(
                    hit.Zone, weaponKind, penMm, dmgPts, proj.ExplosiveMassKg,
                    proj.ExplosiveMassKg > 0.0 ? 2.5 : 0.0,
                    IsIncendiary: incendiary, IsWaterline: hit.IsWaterline, SideSign: hit.SideSign,
                    TargetModule: hit.Module, DeckMountIndex: hit.DeckMountIndex,
                    ImpactObliquityDeg: hit.ImpactObliquityDeg, IsBelowWaterline: hit.LocalUpM <= 0.0);
                if (vessel.ApplyDetailedProjectileHit(in pHit).Applied)
                {
                    SyncServerVesselDamageToTrafficWorld(vessel, attackerPeerId);
                }
            }
        }
    }
}
