using System;
using System.Collections.Generic;
using System.Text;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    public const string MaritimePortsPath = "res://assets/traffic/maritime_ports.json";
    private const double MaritimeZoneSeedRadiusM = 300_000.0;
    private const double MaritimeZoneReseedDistM = 150_000.0;
    private const double SharedMaritimeOriginEastM = 691506.364;
    private const double SharedMaritimeOriginNorthM = 5455241.9;
    private static readonly MissionDate BismarckSunkDate = new(1941, 5, 27);

    private MaritimePortCatalog? _maritimePorts;
    private MissionDate _maritimeMissionDate = new(1944, 6, 20);
    private bool _maritimeIsContinental = true;
    private bool _maritimeZoneSeeded;
    private double _maritimeZoneCenterE;
    private double _maritimeZoneCenterN;
    private double _maritimeOriginDeltaE;
    private double _maritimeOriginDeltaN;
    private ulong _maritimeNextCruiseId = 1000UL;
    private int _maritimeSeededCruisingCount;
    private int _maritimeSeededDockedCount;

    /// <summary>
    /// Loads <c>game/assets/traffic/maritime_ports.json</c> via <see cref="Godot.FileAccess"/>
    /// (compatible with dev runs and exported <c>.pck</c> archives).
    /// </summary>
    internal static MaritimePortCatalog LoadMaritimePortsCatalog()
    {
        if (!FileAccess.FileExists(MaritimePortsPath))
        {
            return MaritimePortCatalog.Empty;
        }

        string text = FileAccess.GetFileAsString(MaritimePortsPath);
        if (string.IsNullOrEmpty(text))
        {
            byte[] bytes = FileAccess.GetFileAsBytes(MaritimePortsPath);
            if (bytes.Length == 0)
            {
                return MaritimePortCatalog.Empty;
            }

            text = Encoding.UTF8.GetString(bytes);
        }

        return MaritimePortCatalog.ParseJson(text);
    }

    internal void ResetLivingWorldMaritimeZone()
    {
        if (IsStagedMaritimeShowcase())
        {
            return;
        }

        for (int s = _vessels.Count - 1; s >= 0; s--)
        {
            DemoteMaritimeVesselSlot(s);
        }

        _maritimeActorCount = 0;
        _maritimeSeededCruisingCount = 0;
        _maritimeSeededDockedCount = 0;
        _maritimeZoneSeeded = false;
        _maritimeBubbleInitialized = false;
        _maritimeBubbleSyncAccumSec = 0.0;
        _maritimeLastOriginEpoch = -1;
        Array.Fill(_vesselToMetaIndex, -1);
    }

    internal void GetLivingWorldMaritimeCounts(
        out int seededCruising,
        out int seededDocked,
        out int activeCruising,
        out int activeDocked,
        out int activeSubmarines)
    {
        seededCruising = _maritimeSeededCruisingCount;
        seededDocked = _maritimeSeededDockedCount;
        activeCruising = 0;
        activeDocked = 0;
        activeSubmarines = 0;
        for (int s = 0; s < _vessels.Count; s++)
        {
            if (_vessels[s].State == SubmarineState.Sunk)
            {
                continue;
            }

            int mIdx = _vesselToMetaIndex[s];
            if (mIdx >= 0 && _maritimeActors[mIdx].IsDocked)
            {
                activeDocked++;
            }
            else
            {
                activeCruising++;
                if (_vessels[s].Spec.IsSubmarine)
                {
                    activeSubmarines++;
                }
            }
        }
    }

    private void SeedMaritimeTrafficActors(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        bool isContinental)
    {
        _maritimeMissionDate = date;
        _maritimeIsContinental = isContinental;
        _maritimePorts ??= LoadMaritimePortsCatalog();
        _maritimeOriginDeltaE = SharedMaritimeOriginEastM - _heightmap.Meta.Origin.Easting;
        _maritimeOriginDeltaN = SharedMaritimeOriginNorthM - _heightmap.Meta.Origin.Northing;
        _maritimeZoneSeeded = false;
        _maritimeSeededCruisingCount = 0;
        _maritimeSeededDockedCount = 0;

        // Main.Bootstrap runs BuildLivingWorld before --spawn-lat/--spawn-lon resolves;
        // defer 300 km seeding until _sim exists (first SyncLivingWorldMaritimeBubble).
        if (_sim is not null)
        {
            Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
            EnsureLivingWorldMaritimeSeeded(focus.X, focus.Y);
        }
    }

    /// <summary>
    /// Lazily seeds cruising lanes, military patrols, submarine zones, and docked harbour berths
    /// within 300 km of the player's resolved spawn focus (re-seeding cleanly on &gt; 150 km jumps).
    /// </summary>
    internal void EnsureLivingWorldMaritimeSeeded(double focusEastM, double focusNorthM)
    {
        if (_trafficDirector is null || _lwCatalogs is null || GameSettings.TrafficDensity == TrafficDensityPreset.Off
            || TheatreCatalog.IsGlobeNativeTheatre(TheatreCatalog.Resolve(_theatreRequest)))
        {
            return;
        }

        if (_maritimeZoneSeeded)
        {
            double de = focusEastM - _maritimeZoneCenterE;
            double dn = focusNorthM - _maritimeZoneCenterN;
            if (de * de + dn * dn < MaritimeZoneReseedDistM * MaritimeZoneReseedDistM)
            {
                return;
            }

            // Re-scope around distant teleport/showcase destination without breaking existing director indices.
            for (int s = _vessels.Count - 1; s >= 0; s--)
            {
                DemoteMaritimeVesselSlot(s);
            }

            _maritimeActorCount = 0;
            _maritimeSeededCruisingCount = 0;
            _maritimeSeededDockedCount = 0;
            Array.Fill(_vesselToMetaIndex, -1);
        }

        _maritimeZoneSeeded = true;
        _maritimeZoneCenterE = focusEastM;
        _maritimeZoneCenterN = focusNorthM;
        _maritimePorts ??= LoadMaritimePortsCatalog();
        _maritimeOriginDeltaE = SharedMaritimeOriginEastM - _heightmap.Meta.Origin.Easting;
        _maritimeOriginDeltaN = SharedMaritimeOriginNorthM - _heightmap.Meta.Origin.Northing;

        bool rebasedOrigin = DeterministicMath.Abs(_maritimeOriginDeltaE) > 1.0
            || DeterministicMath.Abs(_maritimeOriginDeltaN) > 1.0;
        double queryCenterE = focusEastM - _maritimeOriginDeltaE;
        double queryCenterN = focusNorthM - _maritimeOriginDeltaN;
        double seedRadiusM = _maritimeIsContinental
            ? MaritimeZoneSeedRadiusM
            : DeterministicMath.Min(MaritimeZoneSeedRadiusM, LivingWorldActiveRadiusM);
        double seedRadiusSq = seedRadiusM * seedRadiusM;

        LivingWorldCatalogs catalogs = _lwCatalogs;
        MissionDate date = _maritimeMissionDate;
        var nav = new GlobeNavigation(_heightmap.Meta.Origin);
        GetMaritimeSeedingCaps(GameSettings.TrafficDensity, out int maxSeededCruising, out int maxSeededDocked);

        var prewarmPaths = new HashSet<string>(StringComparer.Ordinal);

        // 1. Collect and sort active lanes intersecting the 300 km spawn zone (closest first).
        int laneCount = catalogs.MaritimeLanes.LaneCount;
        var candidateLanes = new List<(int LaneIndex, double DistSq)>(laneCount);
        for (int i = 0; i < laneCount; i++)
        {
            if (!catalogs.MaritimeLanes.IsLaneActive(i, date))
            {
                continue;
            }

            if (catalogs.MaritimeLanes.LaneLengthMeters(i) <= 1.0)
            {
                continue;
            }

            double minDistSq = catalogs.MaritimeLanes.MinDistanceSqToPoint(i, queryCenterE, queryCenterN);
            if (minDistSq <= seedRadiusSq)
            {
                candidateLanes.Add((i, minDistSq));
            }
        }

        candidateLanes.Sort(static (a, b) => a.DistSq.CompareTo(b.DistSq));

        for (int c = 0; c < candidateLanes.Count; c++)
        {
            if (_maritimeSeededCruisingCount >= maxSeededCruising
                || _maritimeActorCount >= MaxMaritimeActors
                || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 4)
            {
                break;
            }

            int laneIdx = candidateLanes[c].LaneIndex;
            ref readonly MaritimeLane lane = ref catalogs.MaritimeLanes.GetLane(laneIdx);
            double laneLen = catalogs.MaritimeLanes.LaneLengthMeters(laneIdx);
            int vesselCount = catalogs.MaritimeLanes.GetLaneVesselCount(laneIdx);
            string[] laneVesselIds = catalogs.MaritimeLanes.GetLaneVesselIds(laneIdx);
            bool isLoop = catalogs.MaritimeLanes.IsLaneLooping(laneIdx);
            int chWidth = catalogs.MaritimeLanes.GetWaypoint((int)lane.WaypointStart).ChannelWidthMeters;
            double maxLat = System.Math.Clamp(chWidth * 0.18, 0.0, 450.0);

            catalogs.MaritimeLanes.SampleLanePosition(
                laneIdx, laneLen * 0.5, reverse: false,
                out double midE, out double midN, out _, out _);
            TrafficFaction resolvedFaction = ResolveMaritimeFaction(
                catalogs, date, nav, midE + _maritimeOriginDeltaE, midN + _maritimeOriginDeltaN,
                lane.DefaultFaction, catalogs.MaritimeLanes.IsLaneFactionOverride(laneIdx));

            string fallbackId = lane.Kind switch
            {
                MaritimeLaneKind.UBoatPatrol => resolvedFaction == TrafficFaction.Axis ? "type-viic-uboat" : "rn-s-class-sub",
                MaritimeLaneKind.RiverBarge => "river-barge",
                MaritimeLaneKind.NavalPatrol => resolvedFaction == TrafficFaction.Axis ? "vorpostenboot" : ((lane.LaneId & 1) == 1 ? "destroyer" : "corvette"),
                _ => "freighter",
            };

            bool isConvoy = lane.Kind == MaritimeLaneKind.CoastalConvoy
                && catalogs.MaritimeLanes.GetLanePatrolKind(laneIdx) != MaritimePatrolKind.FishingCircuit
                && vesselCount >= 3;
            if (isConvoy)
            {
                SeedConvoyLaneActors(
                    catalogs, laneIdx, in lane, resolvedFaction, date, laneLen, vesselCount, laneVesselIds,
                    fallbackId, chWidth, seedRadiusM, queryCenterE, queryCenterN, rebasedOrigin,
                    maxSeededCruising, prewarmPaths);
                continue;
            }

            double maxPatrolLen = 80.0;
            for (int k = 0; k < vesselCount; k++)
            {
                string rawP = laneVesselIds.Length > 0 ? laneVesselIds[k % laneVesselIds.Length] : fallbackId;
                string pId = ResolveFactionDateVesselId(rawP, resolvedFaction, date, catalogs.Vessels);
                if (catalogs.Vessels.TryGetById(pId, out MaritimeVesselSpec pSpec) && pSpec.LengthM > maxPatrolLen)
                {
                    maxPatrolLen = pSpec.LengthM;
                }
            }
            double lineAheadM = MaritimeConvoyFormation.ComputePatrolLineAheadSpacingM(maxPatrolLen);

            for (int k = 0; k < vesselCount; k++)
            {
                if (_maritimeSeededCruisingCount >= maxSeededCruising
                    || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 1
                    || _maritimeActorCount >= MaxMaritimeActors)
                {
                    break;
                }

                double evenSpan = isLoop ? laneLen * (k / (double)vesselCount) : laneLen * ((k + 0.5) / vesselCount);
                double spacedSpan = isLoop
                    ? (k * lineAheadM) % System.Math.Max(1.0, laneLen)
                    : System.Math.Clamp(laneLen * 0.5 + (k - (vesselCount - 1) * 0.5) * lineAheadM, 200.0, System.Math.Max(200.0, laneLen - 200.0));
                double progress = vesselCount > 1 && laneLen / vesselCount < lineAheadM ? spacedSpan : evenSpan;
                bool reverse = !isLoop && (k & 1) == 1;
                double lateral = vesselCount > 1
                    ? ((k & 1) == 0 ? maxLat : -maxLat) * (0.5 + 0.5 * ((k / 2) % 2))
                    : 0.0;

                catalogs.MaritimeLanes.SampleLanePosition(
                    laneIdx, progress, reverse,
                    out double eastM, out double northM, out double courseRad, out double maxSpeedMs);

                if (!WithinRadius(eastM, northM, queryCenterE, queryCenterN, seedRadiusM))
                {
                    continue;
                }

                string rawId = laneVesselIds.Length > 0 ? laneVesselIds[k % laneVesselIds.Length] : fallbackId;
                string vesselId = ResolveFactionDateVesselId(rawId, resolvedFaction, date, catalogs.Vessels);
                if (!catalogs.Vessels.TryGetById(vesselId, out MaritimeVesselSpec spec))
                {
                    continue;
                }

                if (!string.IsNullOrEmpty(spec.ModelPath))
                {
                    prewarmPaths.Add(spec.ModelPath);
                }

                RegisterCruisingMaritimeActor(
                    laneIdx, resolvedFaction, laneLen, spec, progress, lateral, reverse,
                    eastM + _maritimeOriginDeltaE, northM + _maritimeOriginDeltaN,
                    courseRad, maxSpeedMs, isConvoy: false, externalMacro: rebasedOrigin);
                _maritimeSeededCruisingCount++;
            }
        }

        // 2. Collect and sort active docked/anchored harbour berths within 300 km (closest first).
        int berthCount = catalogs.MaritimeBerths.Count;
        var candidateBerths = new List<(int BerthIndex, double DistSq)>(berthCount);
        for (int b = 0; b < berthCount; b++)
        {
            if (!catalogs.MaritimeBerths.IsBerthActive(b, date))
            {
                continue;
            }

            ref readonly MaritimeBerth berth = ref catalogs.MaritimeBerths.GetBerth(b);
            double de = berth.EastMeters - queryCenterE;
            double dn = berth.NorthMeters - queryCenterN;
            double dSq = de * de + dn * dn;
            if (dSq <= seedRadiusSq)
            {
                candidateBerths.Add((b, dSq));
            }
        }

        candidateBerths.Sort(static (a, b) => a.DistSq.CompareTo(b.DistSq));

        for (int c = 0; c < candidateBerths.Count; c++)
        {
            if (_maritimeSeededDockedCount >= maxSeededDocked
                || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 1
                || _maritimeActorCount >= MaxMaritimeActors)
            {
                break;
            }

            int b = candidateBerths[c].BerthIndex;
            ref readonly MaritimeBerth berth = ref catalogs.MaritimeBerths.GetBerth(b);
            double localE = berth.EastMeters + _maritimeOriginDeltaE;
            double localN = berth.NorthMeters + _maritimeOriginDeltaN;
            bool portOverride = IsBerthPortFactionOverridden(berth.EastMeters, berth.NorthMeters);
            TrafficFaction resolvedFaction = ResolveMaritimeFaction(
                catalogs, date, nav, localE, localN, berth.Faction, portOverride);

            string vesselId = ResolveFactionDateVesselId(berth.VesselId, resolvedFaction, date, catalogs.Vessels);
            if (!catalogs.Vessels.TryGetById(vesselId, out MaritimeVesselSpec spec))
            {
                continue;
            }

            if (!string.IsNullOrEmpty(spec.ModelPath))
            {
                prewarmPaths.Add(spec.ModelPath);
            }

            ulong actorId = 50_000UL + berth.BerthId;
            int existingDir = _trafficDirector.GetActorIndexById(actorId);
            int dirIdx;
            if (existingDir >= 0)
            {
                if (_trafficDirector.GetActor(existingDir).IsDead)
                {
                    continue;
                }

                dirIdx = existingDir;
                _trafficDirector.TrySetActorPose(dirIdx, localE, localN, 0, berth.HeadingRad, 0);
            }
            else
            {
                var rec = new TrafficActorRecord
                {
                    ActorId = actorId,
                    RouteId = uint.MaxValue,
                    ArchetypeId = 2u,
                    EastMeters = localE,
                    NorthMeters = localN,
                    AltitudeMeters = 0,
                    SpeedCmS = 0,
                    Domain = TrafficDomain.Sea,
                    Faction = resolvedFaction,
                    AliveMask = 1,
                };
                dirIdx = _trafficDirector.RegisterActor(in rec, routeLengthMeters: 0.0, headingRad: berth.HeadingRad, externalMacro: true);
            }

            _maritimeActors[_maritimeActorCount++] = new MaritimeActorMeta
            {
                ActorId = actorId,
                DirectorIndex = dirIdx,
                LaneIndex = -1,
                BerthIndex = b,
                Faction = resolvedFaction,
                Spec = spec,
                LateralOffsetMeters = 0.0,
                TargetSpeedMs = 0.0,
                IsDocked = true,
                Promoted = false,
                VesselSlot = -1,
                Follower = new MaritimeRouteFollowerState
                {
                    LaneIndex = -1,
                    IsDocked = true,
                },
            };
            _maritimeSeededDockedCount++;
        }

        if (_maritimeVesselRenderer is not null && prewarmPaths.Count > 0)
        {
            _maritimeVesselRenderer.PrewarmModelBatches(prewarmPaths);
        }

        GD.Print($"[living-world] maritime 300km seeded focus=({focusEastM:F0},{focusNorthM:F0}) " +
                 $"date={date} lanes={candidateLanes.Count} cruising={_maritimeSeededCruisingCount} " +
                 $"docked={_maritimeSeededDockedCount} ports={_maritimePorts.Count}");
    }

    private bool IsBerthPortFactionOverridden(double sharedEastM, double sharedNorthM)
    {
        if (_maritimePorts is null || _maritimePorts.Count == 0)
        {
            return false;
        }

        int idx = _maritimePorts.FindNearestPort(sharedEastM, sharedNorthM, 25_000.0, _maritimeMissionDate, out _);
        return idx >= 0 && _maritimePorts.GetPort(idx).FactionOverride;
    }

    private static TrafficFaction ResolveMaritimeFaction(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        GlobeNavigation nav,
        double localEastM,
        double localNorthM,
        TrafficFaction fallbackFaction,
        bool factionOverride)
    {
        if (factionOverride || fallbackFaction == TrafficFaction.Neutral)
        {
            return fallbackFaction;
        }

        GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(localEastM, localNorthM, 0.0));
        double latDeg = geo.Latitude * (180.0 / System.Math.PI);
        double lonDeg = geo.Longitude * (180.0 / System.Math.PI);
        TrafficFaction resolved = catalogs.Frontlines.ResolveFaction(date, lonDeg, latDeg);
        return resolved != TrafficFaction.Neutral ? resolved : fallbackFaction;
    }

    /// <summary>
    /// Remaps warship/submarine IDs to match the resolved <see cref="TrafficFaction"/> and
    /// <see cref="MissionDate"/> (e.g., never spawning KMS Bismarck after 1941-05-27).
    /// </summary>
    internal static string ResolveFactionDateVesselId(
        string requestedId,
        TrafficFaction faction,
        MissionDate date,
        MaritimeVesselCatalog catalog)
    {
        string id = requestedId;
        if (string.Equals(id, "battleship-bismarck", StringComparison.Ordinal) && date > BismarckSunkDate)
        {
            id = "cruiser-admiral-scheer";
        }

        if (!catalog.TryGetById(id, out MaritimeVesselSpec spec))
        {
            return requestedId;
        }

        bool wantAxis = faction == TrafficFaction.Axis;
        bool wantAllied = faction is TrafficFaction.Allies or TrafficFaction.Soviet;
        if (wantAxis && spec.Faction == VesselFaction.Allied)
        {
            id = spec.VesselClass switch
            {
                VesselClass.Combatant => spec.LengthM > 150.0 ? "cruiser-admiral-scheer" : "vorpostenboot",
                VesselClass.FastAttack => "e-boat",
                VesselClass.Submarine => "type-viic-uboat",
                _ => id,
            };
        }
        else if (wantAllied && spec.Faction == VesselFaction.Axis)
        {
            id = spec.VesselClass switch
            {
                VesselClass.Combatant => spec.LengthM > 150.0 ? "hms-revenge" : "destroyer",
                VesselClass.PatrolEscort => "corvette",
                VesselClass.FastAttack => "torpedo-boat",
                VesselClass.Submarine => "rn-s-class-sub",
                _ => id,
            };
        }

        if (catalog.TryGetById(id, out MaritimeVesselSpec resolvedSpec) && resolvedSpec.IsActiveOn(date))
        {
            return id;
        }

        return resolvedSpec?.VesselClass switch
        {
            VesselClass.Submarine => wantAxis ? "type-viic-uboat" : "rn-s-class-sub",
            VesselClass.Combatant => wantAxis ? "cruiser-admiral-scheer" : "destroyer",
            VesselClass.FastAttack => wantAxis ? "e-boat" : "torpedo-boat",
            _ => "freighter",
        };
    }

    private static void GetMaritimeSeedingCaps(
        TrafficDensityPreset density,
        out int maxCruising,
        out int maxDocked)
    {
        switch (density)
        {
            case TrafficDensityPreset.Off:
                maxCruising = 0;
                maxDocked = 0;
                break;
            case TrafficDensityPreset.Low:
                maxCruising = 72;
                maxDocked = 48;
                break;
            case TrafficDensityPreset.High:
                maxCruising = 220;
                maxDocked = 140;
                break;
            default:
                maxCruising = 150;
                maxDocked = 96;
                break;
        }
    }

    internal static void GetMaritimeTier0Budgets(
        TrafficDensityPreset density,
        out int totalCap,
        out int reservedCruising,
        out int reservedDocked)
    {
        switch (density)
        {
            case TrafficDensityPreset.Off:
                totalCap = 0;
                reservedCruising = 0;
                reservedDocked = 0;
                break;
            case TrafficDensityPreset.Low:
                totalCap = 20;
                reservedCruising = 13;
                reservedDocked = 7;
                break;
            case TrafficDensityPreset.High:
                totalCap = MaritimeVesselRenderer.MaxActiveVessels;
                reservedCruising = 40;
                reservedDocked = 24;
                break;
            default:
                totalCap = 48;
                reservedCruising = 30;
                reservedDocked = 18;
                break;
        }
    }
}
