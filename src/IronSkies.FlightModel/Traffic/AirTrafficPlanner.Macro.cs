using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

public sealed partial class AirTrafficPlanner
{
    private int SpawnTrainingFlightsForAirfield(
        WorldTrafficDirector director,
        int afIdx,
        TrafficFaction faction,
        double groundZ,
        bool playerOnGroundHere,
        int remainingBudget,
        ref ulong rng)
    {
        if (remainingBudget <= 0 || _planCount >= MaxPlans || director.ActorCount >= director.MaxActors)
        {
            return 0;
        }

        ref readonly AirfieldPlacementSpec af = ref _airfields[afIdx];
        int count = (af.Tier == 1 && remainingBudget >= 2 && (NextRng(ref rng) % 100UL) < 55UL) ? 2 : 1;
        int spawned = 0;

        for (int n = 0; n < count && _planCount < MaxPlans && director.ActorCount < director.MaxActors; n++)
        {
            int rwyIdx = (playerOnGroundHere && af.RunwayCount > 1) ? 1 : (n % af.RunwayCount);
            AirfieldRunwayPlacement rwy = af.GetRunway(rwyIdx);
            if (!TryPickArchetype(faction, rwy.LengthMeters, wantTraining: true, ref rng, out AirTrafficArchetype arch))
            {
                continue;
            }

            bool rightHand = (afIdx & 1) == 1 && rwyIdx > 0;
            bool touchAndGo = (NextRng(ref rng) % 100UL) < 70UL;

            // Stagger circuit phase; never start on runway if player spawned on this runway.
            int phaseRoll = (int)(NextRng(ref rng) % 5UL);
            AirTrafficPhase startPhase;
            if (playerOnGroundHere && rwyIdx == 0)
            {
                startPhase = phaseRoll < 3 ? AirTrafficPhase.Downwind : AirTrafficPhase.PatternEntry;
            }
            else
            {
                startPhase = phaseRoll switch
                {
                    0 => AirTrafficPhase.Downwind,
                    1 => AirTrafficPhase.Base,
                    2 => AirTrafficPhase.PatternEntry,
                    3 => AirTrafficPhase.InitialClimb,
                    _ => AirTrafficPhase.Turnaround,
                };
            }

            double altOffset = n * 45.0;
            var rwyRef = new AirRunwayRef(afIdx, rwyIdx, rightHand);
            ulong actorId = BaseAirActorId + (ulong)_planCount + 1UL;
            var plan = new AirTrafficPlanRecord
            {
                ActorId = actorId,
                ArchetypeId = arch.ArchetypeId,
                Faction = faction,
                MissionKind = AirTrafficMissionKind.TrainingCircuit,
                Phase = startPhase,
                Departure = rwyRef,
                Arrival = rwyRef,
                GroundElevationDepM = groundZ,
                GroundElevationArrM = groundZ,
                CruiseAltitudeMsl = groundZ + PatternAglMeters + altOffset,
                PatternAltitudeMsl = groundZ + PatternAglMeters + altOffset,
                CruiseSpeedMs = arch.CruiseSpeedMs * 0.85,
                ApproachSpeedMs = arch.ApproachSpeedMs,
                ClimbRateMs = arch.ClimbRateMs,
                TurnaroundDurationSec = 25.0 + (NextRng(ref rng) % 20UL),
                TouchAndGo = touchAndGo,
            };

            InitializeMacroPositionForPhase(ref plan, in rwy, ref rng);

            var rec = new TrafficActorRecord
            {
                ActorId = actorId,
                RouteId = (uint)afIdx,
                ArchetypeId = arch.ArchetypeId,
                EastMeters = plan.EastM,
                NorthMeters = plan.NorthM,
                AltitudeMeters = (int)DeterministicMath.Floor(plan.AltitudeM + 0.5),
                SpeedCmS = (int)DeterministicMath.Floor(plan.SpeedMs * 100.0 + 0.5),
                Domain = TrafficDomain.Air,
                Faction = faction,
                AliveMask = 1,
            };
            plan.DirectorIndex = director.RegisterActor(in rec, routeLengthMeters: 10_000.0, headingRad: plan.HeadingRad, externalMacro: true);
            _plans[_planCount++] = plan;
            spawned++;
        }

        return spawned;
    }

    private bool RegisterPointToPointFlight(
        WorldTrafficDirector director,
        int depAfIdx,
        int arrAfIdx,
        double depGroundZ,
        double arrGroundZ,
        in AirTrafficArchetype arch,
        bool depIsPlayerGround,
        bool arrIsPlayerGround,
        int ferryIndex,
        ref ulong rng)
    {
        if (_planCount >= MaxPlans || director.ActorCount >= director.MaxActors)
        {
            return false;
        }

        ref readonly AirfieldPlacementSpec dep = ref _airfields[depAfIdx];
        ref readonly AirfieldPlacementSpec arr = ref _airfields[arrAfIdx];
        double dx = arr.CenterEast - dep.CenterEast;
        double dy = arr.CenterNorth - dep.CenterNorth;
        double legDist = DeterministicMath.Sqrt(dx * dx + dy * dy);
        if (legDist < MinFerryLegMeters)
        {
            return false;
        }

        double legHeading = DeterministicMath.Atan2(dx, dy);
        // Hemispherical altitude separation (+150 m eastbound vs westbound) + per-flight stagger.
        double hemiShift = DeterministicMath.Sin(legHeading) >= 0.0 ? 150.0 : 0.0;
        double baseAgl = arch.CruiseAltMinAglM
            + ((ferryIndex % 5) * 0.20) * (arch.CruiseAltMaxAglM - arch.CruiseAltMinAglM);
        double maxGround = DeterministicMath.Max(depGroundZ, arrGroundZ);
        double cruiseMsl = maxGround + baseAgl + hemiShift;

        int depRwyIdx = (depIsPlayerGround && dep.RunwayCount > 1) ? 1 : 0;
        int arrRwyIdx = (arrIsPlayerGround && arr.RunwayCount > 1) ? 1 : 0;

        // Stagger initial phases: ~70% en route cruise, ~12% climbing, ~10% descending/approaching, ~8% turnaround/departure.
        ulong phaseRoll = NextRng(ref rng) % 100UL;
        AirTrafficPhase startPhase;
        double progress;
        if (phaseRoll < 70UL)
        {
            startPhase = AirTrafficPhase.Cruise;
            double frac = 0.12 + 0.72 * ((NextRng(ref rng) % 1000UL) / 1000.0);
            progress = legDist * frac;
        }
        else if (phaseRoll < 82UL)
        {
            startPhase = AirTrafficPhase.InitialClimb;
            progress = 1_500.0 + (NextRng(ref rng) % 4_000UL);
        }
        else if (phaseRoll < 92UL && !arrIsPlayerGround)
        {
            startPhase = AirTrafficPhase.Descent;
            progress = DeterministicMath.Max(legDist * 0.65, legDist - 14_000.0);
        }
        else if (!depIsPlayerGround)
        {
            startPhase = AirTrafficPhase.Turnaround;
            progress = 0.0;
        }
        else
        {
            startPhase = AirTrafficPhase.Cruise;
            progress = legDist * 0.40;
        }

        ulong actorId = BaseAirActorId + (ulong)_planCount + 1UL;
        var plan = new AirTrafficPlanRecord
        {
            ActorId = actorId,
            ArchetypeId = arch.ArchetypeId,
            Faction = arch.Faction,
            MissionKind = AirTrafficMissionKind.PointToPoint,
            Phase = startPhase,
            Departure = new AirRunwayRef(depAfIdx, depRwyIdx, RightHandPattern: false),
            Arrival = new AirRunwayRef(arrAfIdx, arrRwyIdx, RightHandPattern: false),
            GroundElevationDepM = depGroundZ,
            GroundElevationArrM = arrGroundZ,
            CruiseAltitudeMsl = cruiseMsl,
            PatternAltitudeMsl = arrGroundZ + PatternAglMeters,
            CruiseSpeedMs = arch.CruiseSpeedMs,
            ApproachSpeedMs = arch.ApproachSpeedMs,
            ClimbRateMs = arch.ClimbRateMs,
            LegDistanceM = legDist,
            LegProgressM = progress,
            PhaseTimerSec = 0.0,
            TurnaroundDurationSec = 25.0 + (NextRng(ref rng) % 25UL),
            TouchAndGo = false,
        };

        AirfieldRunwayPlacement depRwy = dep.GetRunway(depRwyIdx);
        InitializeMacroPositionForPhase(ref plan, in depRwy, ref rng);

        var rec = new TrafficActorRecord
        {
            ActorId = actorId,
            RouteId = (uint)depAfIdx,
            ArchetypeId = arch.ArchetypeId,
            ProgressMeters = plan.LegProgressM,
            EastMeters = plan.EastM,
            NorthMeters = plan.NorthM,
            AltitudeMeters = (int)DeterministicMath.Floor(plan.AltitudeM + 0.5),
            SpeedCmS = (int)DeterministicMath.Floor(plan.SpeedMs * 100.0 + 0.5),
            Domain = TrafficDomain.Air,
            Faction = arch.Faction,
            AliveMask = 1,
        };
        plan.DirectorIndex = director.RegisterActor(in rec, routeLengthMeters: legDist, headingRad: plan.HeadingRad, externalMacro: true);
        _plans[_planCount++] = plan;
        return true;
    }

    private void InitializeMacroPositionForPhase(
        ref AirTrafficPlanRecord plan,
        in AirfieldRunwayPlacement depRwy,
        ref ulong rng)
    {
        if (plan.MissionKind == AirTrafficMissionKind.PointToPoint)
        {
            ref readonly AirfieldPlacementSpec dep = ref _airfields[plan.Departure.AirfieldIndex];
            ref readonly AirfieldPlacementSpec arr = ref _airfields[plan.Arrival.AirfieldIndex];
            double dx = arr.CenterEast - dep.CenterEast;
            double dy = arr.CenterNorth - dep.CenterNorth;
            double legDist = DeterministicMath.Max(1.0, DeterministicMath.Sqrt(dx * dx + dy * dy));
            double ux = dx / legDist;
            double uy = dy / legDist;
            double legHdg = DeterministicMath.Atan2(ux, uy);

            if (plan.Phase == AirTrafficPhase.Turnaround || plan.Phase == AirTrafficPhase.Parked)
            {
                // Park on west apron beside departure threshold.
                plan.EastM = depRwy.SpawnEast - depRwy.RightE * 54.0;
                plan.NorthM = depRwy.SpawnNorth - depRwy.RightN * 54.0;
                plan.AltitudeM = plan.GroundElevationDepM + 2.0;
                plan.HeadingRad = depRwy.GridHeadingRad;
                plan.SpeedMs = 0.0;
                plan.PhaseTimerSec = (NextRng(ref rng) % 20UL);
            }
            else if (plan.Phase == AirTrafficPhase.InitialClimb)
            {
                plan.EastM = dep.CenterEast + ux * plan.LegProgressM;
                plan.NorthM = dep.CenterNorth + uy * plan.LegProgressM;
                plan.AltitudeM = DeterministicMath.Min(plan.CruiseAltitudeMsl, plan.GroundElevationDepM + 350.0);
                plan.HeadingRad = legHdg;
                plan.SpeedMs = plan.CruiseSpeedMs * MacroClimbHorizontalSpeedScale;
            }
            else if (plan.Phase == AirTrafficPhase.Descent)
            {
                plan.EastM = dep.CenterEast + ux * plan.LegProgressM;
                plan.NorthM = dep.CenterNorth + uy * plan.LegProgressM;
                double rem = DeterministicMath.Max(0.0, legDist - plan.LegProgressM);
                double frac = DeterministicMath.Clamp(rem / 16_000.0, 0.0, 1.0);
                plan.AltitudeM = plan.PatternAltitudeMsl + (plan.CruiseAltitudeMsl - plan.PatternAltitudeMsl) * frac;
                plan.HeadingRad = legHdg;
                plan.SpeedMs = plan.CruiseSpeedMs * 0.85;
            }
            else
            {
                plan.EastM = dep.CenterEast + ux * plan.LegProgressM;
                plan.NorthM = dep.CenterNorth + uy * plan.LegProgressM;
                plan.AltitudeM = plan.CruiseAltitudeMsl;
                plan.HeadingRad = legHdg;
                plan.SpeedMs = plan.CruiseSpeedMs;
            }

            return;
        }

        // Training circuit initial placement.
        if (plan.Phase == AirTrafficPhase.Turnaround || plan.Phase == AirTrafficPhase.Parked)
        {
            plan.EastM = depRwy.SpawnEast - depRwy.RightE * 54.0;
            plan.NorthM = depRwy.SpawnNorth - depRwy.RightN * 54.0;
            plan.AltitudeM = plan.GroundElevationDepM + 2.0;
            plan.HeadingRad = depRwy.GridHeadingRad;
            plan.SpeedMs = 0.0;
            plan.PhaseTimerSec = (NextRng(ref rng) % 15UL);
            return;
        }

        double side = plan.Arrival.RightHandPattern ? 1.0 : -1.0;
        double halfLen = depRwy.LengthMeters * 0.5;
        double along;
        double across;
        double hdg;
        double agl;
        switch (plan.Phase)
        {
            case AirTrafficPhase.InitialClimb:
                along = halfLen + 450.0;
                across = 0.0;
                hdg = depRwy.GridHeadingRad;
                agl = 150.0;
                break;
            case AirTrafficPhase.PatternEntry:
                along = halfLen + 900.0;
                across = side * PatternAbeamOffsetMeters * 0.55;
                hdg = NormalizeAngle(depRwy.GridHeadingRad + side * (DeterministicMath.Pi * 0.5));
                agl = PatternAglMeters * 0.85;
                break;
            case AirTrafficPhase.Base:
                along = -(halfLen + PatternBaseExtensionMeters);
                across = side * PatternAbeamOffsetMeters * 0.5;
                hdg = NormalizeAngle(depRwy.GridHeadingRad - side * (DeterministicMath.Pi * 0.5));
                agl = 260.0;
                break;
            default:
                // Downwind abeam midpoint
                along = ((NextRng(ref rng) % 1000UL) / 1000.0 - 0.5) * depRwy.LengthMeters;
                across = side * PatternAbeamOffsetMeters;
                hdg = NormalizeAngle(depRwy.GridHeadingRad + DeterministicMath.Pi);
                agl = PatternAglMeters;
                break;
        }

        plan.EastM = depRwy.CenterEast + depRwy.FwdE * along + depRwy.RightE * across;
        plan.NorthM = depRwy.CenterNorth + depRwy.FwdN * along + depRwy.RightN * across;
        plan.AltitudeM = plan.GroundElevationDepM + agl;
        plan.HeadingRad = hdg;
        plan.SpeedMs = plan.CruiseSpeedMs * MacroPatternSpeedScale;
    }

    private void AdvanceMacroPlan(ref AirTrafficPlanRecord plan, double dt)
    {
        if ((uint)plan.Departure.AirfieldIndex >= (uint)_airfields.Length
            || (uint)plan.Arrival.AirfieldIndex >= (uint)_airfields.Length)
        {
            return;
        }

        ref readonly AirfieldPlacementSpec depAf = ref _airfields[plan.Departure.AirfieldIndex];
        ref readonly AirfieldPlacementSpec arrAf = ref _airfields[plan.Arrival.AirfieldIndex];
        AirfieldRunwayPlacement depRwy = depAf.GetRunway(plan.Departure.RunwayIndex);
        AirfieldRunwayPlacement arrRwy = arrAf.GetRunway(plan.Arrival.RunwayIndex);

        plan.PhaseTimerSec += dt;

        switch (plan.Phase)
        {
            case AirTrafficPhase.Parked:
            case AirTrafficPhase.Turnaround:
                plan.SpeedMs = 0.0;
                if (plan.PhaseTimerSec >= plan.TurnaroundDurationSec)
                {
                    if (!IsRunwayOccupied(plan.Departure.AirfieldIndex, plan.Departure.RunwayIndex, plan.ActorId, _simTimeSec))
                    {
                        plan.Phase = AirTrafficPhase.TakeoffRoll;
                        plan.PhaseTimerSec = 0.0;
                        plan.EastM = depRwy.SpawnEast;
                        plan.NorthM = depRwy.SpawnNorth;
                        plan.AltitudeM = plan.GroundElevationDepM + 1.5;
                        plan.HeadingRad = depRwy.GridHeadingRad;
                        plan.SpeedMs = 15.0;
                        plan.LegProgressM = 0.0;
                    }
                }
                break;

            case AirTrafficPhase.TakeoffRoll:
                plan.SpeedMs = DeterministicMath.Min(plan.ApproachSpeedMs * 1.15, plan.SpeedMs + 2.8 * dt);
                plan.EastM += depRwy.FwdE * plan.SpeedMs * dt;
                plan.NorthM += depRwy.FwdN * plan.SpeedMs * dt;
                plan.HeadingRad = depRwy.GridHeadingRad;
                if (plan.PhaseTimerSec >= 18.0 || plan.SpeedMs >= plan.ApproachSpeedMs * 1.05)
                {
                    plan.Phase = AirTrafficPhase.InitialClimb;
                    plan.PhaseTimerSec = 0.0;
                }
                break;

            case AirTrafficPhase.InitialClimb:
                if (plan.MissionKind == AirTrafficMissionKind.TrainingCircuit)
                {
                    ComputePatternWaypoint(in arrRwy, plan.Arrival.RightHandPattern, plan.GroundElevationArrM, AirTrafficPhase.InitialClimb,
                        out double wpE, out double wpN, out double wpAlt);
                    if (MoveMacroToward(ref plan, wpE, wpN, wpAlt, plan.CruiseSpeedMs * MacroClimbHorizontalSpeedScale, plan.ClimbRateMs, dt, 220.0))
                    {
                        plan.Phase = AirTrafficPhase.PatternEntry;
                        plan.PhaseTimerSec = 0.0;
                    }
                }
                else
                {
                    double climbTargetAlt = DeterministicMath.Min(plan.CruiseAltitudeMsl, plan.GroundElevationDepM + 600.0);
                    double dx = arrAf.CenterEast - plan.EastM;
                    double dy = arrAf.CenterNorth - plan.NorthM;
                    double dist = DeterministicMath.Sqrt(dx * dx + dy * dy);
                    double spd = plan.CruiseSpeedMs * MacroClimbHorizontalSpeedScale;
                    if (dist > 1.0)
                    {
                        plan.HeadingRad = DeterministicMath.Atan2(dx, dy);
                        plan.EastM += (dx / dist) * spd * dt;
                        plan.NorthM += (dy / dist) * spd * dt;
                        plan.LegProgressM = DeterministicMath.Min(plan.LegDistanceM, plan.LegProgressM + spd * dt);
                    }
                    plan.SpeedMs = spd;
                    plan.AltitudeM = MoveToward(plan.AltitudeM, climbTargetAlt, plan.ClimbRateMs * dt);
                    if (plan.AltitudeM >= climbTargetAlt - 5.0 || plan.PhaseTimerSec >= 75.0)
                    {
                        plan.Phase = AirTrafficPhase.Cruise;
                        plan.PhaseTimerSec = 0.0;
                    }
                }
                break;

            case AirTrafficPhase.Cruise:
            {
                ComputePatternWaypoint(in arrRwy, plan.Arrival.RightHandPattern, plan.GroundElevationArrM, AirTrafficPhase.PatternEntry,
                    out double destE, out double destN, out _);
                double dx = destE - plan.EastM;
                double dy = destN - plan.NorthM;
                double rem = DeterministicMath.Sqrt(dx * dx + dy * dy);
                if (rem <= 14_000.0)
                {
                    plan.Phase = AirTrafficPhase.Descent;
                    plan.PhaseTimerSec = 0.0;
                    break;
                }

                double step = plan.CruiseSpeedMs * dt;
                plan.HeadingRad = DeterministicMath.Atan2(dx, dy);
                plan.EastM += (dx / rem) * step;
                plan.NorthM += (dy / rem) * step;
                plan.AltitudeM = MoveToward(plan.AltitudeM, plan.CruiseAltitudeMsl, plan.ClimbRateMs * dt);
                plan.SpeedMs = plan.CruiseSpeedMs;
                plan.LegProgressM = DeterministicMath.Clamp(plan.LegDistanceM - rem, 0.0, plan.LegDistanceM);
                break;
            }

            case AirTrafficPhase.Descent:
            {
                ComputePatternWaypoint(in arrRwy, plan.Arrival.RightHandPattern, plan.GroundElevationArrM, AirTrafficPhase.PatternEntry,
                    out double wpE, out double wpN, out double wpAlt);
                if (MoveMacroToward(ref plan, wpE, wpN, wpAlt, plan.CruiseSpeedMs * 0.85, plan.ClimbRateMs * 1.1, dt, 450.0))
                {
                    plan.Phase = AirTrafficPhase.Downwind;
                    plan.PhaseTimerSec = 0.0;
                }
                break;
            }

            case AirTrafficPhase.PatternEntry:
            {
                ComputePatternWaypoint(in arrRwy, plan.Arrival.RightHandPattern, plan.GroundElevationArrM, AirTrafficPhase.PatternEntry,
                    out double wpE, out double wpN, out double wpAlt);
                if (MoveMacroToward(ref plan, wpE, wpN, wpAlt, plan.CruiseSpeedMs * MacroPatternSpeedScale, plan.ClimbRateMs, dt, 260.0))
                {
                    plan.Phase = AirTrafficPhase.Downwind;
                    plan.PhaseTimerSec = 0.0;
                }
                break;
            }

            case AirTrafficPhase.Downwind:
            {
                ComputePatternWaypoint(in arrRwy, plan.Arrival.RightHandPattern, plan.GroundElevationArrM, AirTrafficPhase.Downwind,
                    out double wpE, out double wpN, out double wpAlt);
                if (MoveMacroToward(ref plan, wpE, wpN, wpAlt, plan.CruiseSpeedMs * MacroPatternSpeedScale, plan.ClimbRateMs, dt, 260.0))
                {
                    plan.Phase = AirTrafficPhase.Base;
                    plan.PhaseTimerSec = 0.0;
                }
                break;
            }

            case AirTrafficPhase.Base:
            {
                ComputePatternWaypoint(in arrRwy, plan.Arrival.RightHandPattern, plan.GroundElevationArrM, AirTrafficPhase.Base,
                    out double wpE, out double wpN, out double wpAlt);
                if (MoveMacroToward(ref plan, wpE, wpN, wpAlt, plan.ApproachSpeedMs * 1.12, plan.ClimbRateMs, dt, 260.0))
                {
                    plan.Phase = AirTrafficPhase.FinalApproach;
                    plan.PhaseTimerSec = 0.0;
                }
                break;
            }

            case AirTrafficPhase.FinalApproach:
            case AirTrafficPhase.Flare:
            {
                ComputePatternWaypoint(in arrRwy, plan.Arrival.RightHandPattern, plan.GroundElevationArrM, AirTrafficPhase.FinalApproach,
                    out double tdzE, out double tdzN, out double tdzAlt);
                if (MoveMacroToward(ref plan, tdzE, tdzN, tdzAlt + 2.0, plan.ApproachSpeedMs, 4.5, dt, 180.0))
                {
                    plan.Phase = AirTrafficPhase.Rollout;
                    plan.PhaseTimerSec = 0.0;
                }
                break;
            }

            case AirTrafficPhase.Rollout:
                if (plan.TouchAndGo)
                {
                    plan.Phase = AirTrafficPhase.TakeoffRoll;
                    plan.PhaseTimerSec = 8.0;
                    break;
                }
                plan.SpeedMs = DeterministicMath.Max(4.0, plan.SpeedMs - 3.0 * dt);
                plan.EastM += arrRwy.FwdE * plan.SpeedMs * dt;
                plan.NorthM += arrRwy.FwdN * plan.SpeedMs * dt;
                plan.AltitudeM = plan.GroundElevationArrM + 1.5;
                if (plan.PhaseTimerSec >= 12.0 || plan.SpeedMs <= 5.0)
                {
                    plan.Phase = AirTrafficPhase.VacateRunway;
                    plan.PhaseTimerSec = 0.0;
                }
                break;

            case AirTrafficPhase.VacateRunway:
                if (plan.PhaseTimerSec >= 8.0)
                {
                    CompleteArrivalAndSwapLeg(ref plan);
                }
                break;
        }
    }

    private void CompleteArrivalAndSwapLeg(ref AirTrafficPlanRecord plan)
    {
        if (plan.MissionKind == AirTrafficMissionKind.PointToPoint)
        {
            // Reverse leg for continuous authentic shuttle/ferry traffic.
            AirRunwayRef oldDep = plan.Departure;
            double oldDepZ = plan.GroundElevationDepM;
            plan.Departure = plan.Arrival;
            plan.GroundElevationDepM = plan.GroundElevationArrM;
            plan.Arrival = oldDep;
            plan.GroundElevationArrM = oldDepZ;
            plan.PatternAltitudeMsl = plan.GroundElevationArrM + PatternAglMeters;
        }

        AirfieldRunwayPlacement nextDep = _airfields[plan.Departure.AirfieldIndex].GetRunway(plan.Departure.RunwayIndex);
        plan.EastM = nextDep.SpawnEast - nextDep.RightE * 54.0;
        plan.NorthM = nextDep.SpawnNorth - nextDep.RightN * 54.0;
        plan.AltitudeM = plan.GroundElevationDepM + 2.0;
        plan.HeadingRad = nextDep.GridHeadingRad;
        plan.SpeedMs = 0.0;
        plan.LegProgressM = 0.0;
        plan.Phase = AirTrafficPhase.Turnaround;
        plan.PhaseTimerSec = 0.0;
    }

    private static bool MoveMacroToward(
        ref AirTrafficPlanRecord plan,
        double targetE,
        double targetN,
        double targetAlt,
        double speedMs,
        double maxClimbRateMs,
        double dt,
        double captureRadiusM)
    {
        double dx = targetE - plan.EastM;
        double dy = targetN - plan.NorthM;
        double dist = DeterministicMath.Sqrt(dx * dx + dy * dy);
        plan.SpeedMs = speedMs;
        plan.AltitudeM = MoveToward(plan.AltitudeM, targetAlt, maxClimbRateMs * dt);

        if (dist <= captureRadiusM)
        {
            return true;
        }

        double step = DeterministicMath.Min(dist, speedMs * dt);
        plan.HeadingRad = DeterministicMath.Atan2(dx, dy);
        plan.EastM += (dx / dist) * step;
        plan.NorthM += (dy / dist) * step;
        return dist - step <= captureRadiusM;
    }

    private static int PickCompatibleDestination(
        List<int> nearby,
        List<TrafficFaction> nearbyFactions,
        AirfieldPlacementSpec[] airfields,
        int depSlot,
        TrafficFaction faction,
        ref ulong rng)
    {
        ref readonly AirfieldPlacementSpec dep = ref airfields[nearby[depSlot]];
        int bestSlot = -1;
        int matchCount = 0;

        for (int i = 0; i < nearby.Count; i++)
        {
            if (i == depSlot || nearbyFactions[i] != faction)
            {
                continue;
            }

            ref readonly AirfieldPlacementSpec cand = ref airfields[nearby[i]];
            double dx = cand.CenterEast - dep.CenterEast;
            double dy = cand.CenterNorth - dep.CenterNorth;
            double dSq = dx * dx + dy * dy;
            if (dSq < MinFerryLegMeters * MinFerryLegMeters || dSq > MaxFerryLegMeters * MaxFerryLegMeters)
            {
                continue;
            }

            matchCount++;
            // Deterministic reservoir sampling (zero allocation).
            if (NextRng(ref rng) % (ulong)matchCount == 0UL)
            {
                bestSlot = i;
            }
        }

        return bestSlot;
    }

    private static bool TryPickArchetype(
        TrafficFaction faction,
        double minRunwayMeters,
        bool wantTraining,
        ref ulong rng,
        out AirTrafficArchetype chosen)
    {
        chosen = default;
        int matches = 0;
        for (int i = 0; i < Roster.Length; i++)
        {
            ref readonly AirTrafficArchetype a = ref Roster[i];
            if (a.Faction != faction || a.MinRunwayLengthM > minRunwayMeters)
            {
                continue;
            }

            if (wantTraining && !a.SuitableForTraining)
            {
                continue;
            }

            if (!wantTraining && !a.SuitableForFerry)
            {
                continue;
            }

            matches++;
            if (NextRng(ref rng) % (ulong)matches == 0UL)
            {
                chosen = a;
            }
        }

        return matches > 0;
    }

    private void ExpireReservations(double nowSec)
    {
        for (int i = 0; i < _reservations.Length; i++)
        {
            if (_reservations[i].Active && _reservations[i].ExpiresAtSec <= nowSec)
            {
                _reservations[i].Active = false;
            }
        }
    }

    private static double MoveToward(double current, double target, double maxDelta)
    {
        double diff = target - current;
        if (diff > maxDelta) return current + maxDelta;
        if (diff < -maxDelta) return current - maxDelta;
        return target;
    }

    private static double NormalizeAngle(double angle)
    {
        while (angle > DeterministicMath.Pi) angle -= DeterministicMath.TwoPi;
        while (angle < -DeterministicMath.Pi) angle += DeterministicMath.TwoPi;
        return angle;
    }

    private static ulong NextRng(ref ulong state)
    {
        state += 0x9E3779B97F4A7C15UL;
        return Mix64(state);
    }

    private static ulong Mix64(ulong z)
    {
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
        return z ^ (z >> 31);
    }
}
