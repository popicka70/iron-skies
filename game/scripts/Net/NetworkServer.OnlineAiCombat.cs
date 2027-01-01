using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Server-authoritative 6-DOF AI combat aircraft simulation (slots <c>65..127</c>),
/// formation flight &amp; tactics, learned/perceived pursuit with <see cref="WeatherCloudLineOfSight"/>,
/// defensive bomber gunners, bomb release/detonation, mutual human/AI hitboxes, and
/// snapshot replication for ADR-0063 Phase 2 (Spec 0128).
/// </summary>
public sealed partial class NetworkServer
{
    private const string DefaultFighterPolicyPath = "res://assets/ai/policies/fighter_v1.ispn";
    private const string FormationsCatalogPath = "res://assets/ai/formations.json";
    private const double AiEngageRadiusMeters = 12_000.0;
    private const double AiDeadDespawnSeconds = 5.0;
    private const double AiMaxLifetimeSeconds = 2400.0;
    private const double AiWaypointPassRadiusMeters = 1800.0;
    private const double AiBombBayOpenDistanceMeters = 5500.0;

    private sealed class OnlineAiAircraft
    {
        public required byte Id { get; init; }
        public required byte AircraftType { get; init; }
        public required AircraftDefinition Definition { get; init; }
        public required AircraftSimulator Sim { get; init; }
        public GlobeFlight? Globe;
        public required OnlineAiRole Role { get; init; }
        public required string CoalitionId { get; init; }
        public required int CoalitionIndex { get; init; }
        public required uint FlightId { get; init; }
        public required uint TaskId { get; init; }
        public required int FormationMemberIndex { get; init; }
        public Controls Controls = new(GearDown: 0.0, Throttle: 0.75, Mixture: 0.9);
        public readonly PoseHistory Poses = new(512);
        public readonly Dictionary<byte, DamageTarget> Targets = new();
        public readonly ServerHealthLedger HealthLedger = new();
        public GunnerSystem? Gunner;
        public int[] LastAmmo = Array.Empty<int>();
        public double PrevHealth;
        public byte PrevFire;
        public ushort LastBroadcastDamageRev;
        public int PrevFallingCount;
        public bool PendingPriorityEvent;
        public double DeadSeconds;
        public double AgeSeconds;
        public bool BombsReleased;
        public bool KillAttributed;
        public LearnedPilot? LearnedPilot;
        public PursuitPilot? PursuitPilot;
        public BomberPilot NavPilot = new();
        public OnlineAiWaypoint[] Waypoints = Array.Empty<OnlineAiWaypoint>();
        public int WaypointCount;
        public int WaypointIndex;
        public double LoiterSeconds;
        public byte ActiveEnemyId;
        public bool ActiveEnemyIsHuman;
        public bool Faulted;
    }

    private sealed class OnlineAiFlight
    {
        public required uint FlightId { get; init; }
        public required uint TaskId { get; init; }
        public required uint PairedTaskId { get; init; }
        public required OnlineAiRole Role { get; init; }
        public required string CoalitionId { get; init; }
        public required int InitialCount { get; init; }
        public double TargetLat { get; init; }
        public double TargetLon { get; init; }
        public double RouteTotalMeters { get; init; }
        public bool BombRunTriggered;
        public bool BombCueTriggered;
        public bool BombsDelivered;
        public Formation? Formation;
        public FormationTacticsController? Tactics;
        public AircraftState[]? StatesScratch;
        public AircraftState[]? TacticsStatesScratch;
        public bool[]? DestroyedScratch;
        public Controls[]? ControlsScratch;
        public double[]? MarginScratch;
        public required OnlineAiAircraft?[] Members;
    }

    private readonly List<OnlineAiAircraft> _onlineAiAircraft = new(MaxAiCombatSlots);
    private readonly Dictionary<byte, OnlineAiAircraft> _onlineAiById = new(MaxAiCombatSlots);
    private readonly List<OnlineAiFlight> _onlineAiFlights = new(16);
    private readonly OnlineAiWaypoint[] _planWaypointsScratch = new OnlineAiWaypoint[OnlineAiScaler.MaxWaypointsPerPlan];
    private readonly List<int> _aiDespawnIndicesScratch = new(8);
    private readonly double[][] _aiEngineDmgScratchByCount =
    [
        Array.Empty<double>(), Array.Empty<double>(), new double[2], new double[3], new double[4],
    ];

    private PolicyNetwork? _cachedFighterPolicy;
    private double _lastAiFaultLogSeconds = double.NegativeInfinity;
    private bool _fighterPolicyLoadAttempted;
    private FormationCatalog? _cachedFormationCatalog;
    private bool _formationCatalogLoadAttempted;
    private GlobeNetworkGround? _aiSharedGlobeGround;
    private GlobeNavigation? _aiGlobeNav;
    private uint _nextAiFlightId = 1u;
    private byte _nextAiSlotCandidate = FirstAiCombatSlotId;
    private Vec3 _cachedAiSunDir = new(0.0, -0.5, 0.866);
    private bool _aiCombatResourcesLogged;

    private void ResetOnlineAiCombatState()
    {
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            CleanupAiFromHumanTargets(_onlineAiAircraft[i].Id);
            _relevanceScheduler.ResetPeer(_onlineAiAircraft[i].Id);
        }

        _onlineAiAircraft.Clear();
        _onlineAiById.Clear();
        _onlineAiFlights.Clear();
        _aiDespawnIndicesScratch.Clear();
        _nextAiFlightId = 1u;
        _nextAiSlotCandidate = FirstAiCombatSlotId;
    }

    private OnlineAiSlotCounts CountActiveOnlineAiSlots()
    {
        int cap = 0, bombers = 0, escorts = 0, recon = 0;
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (ai.Sim.Destroyed) continue;
            switch (ai.Role)
            {
                case OnlineAiRole.CapFighter: cap++; break;
                case OnlineAiRole.BomberRaid:
                case OnlineAiRole.GroundAttack: bombers++; break;
                case OnlineAiRole.EscortFighter: escorts++; break;
                case OnlineAiRole.Recon: recon++; break;
            }
        }
        return new OnlineAiSlotCounts(cap, bombers, escorts, recon);
    }

    private void DespawnIdleCapOverBudget(int maxCapAllowed)
    {
        int activeCap = 0;
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
            if (!_onlineAiAircraft[i].Sim.Destroyed && _onlineAiAircraft[i].Role == OnlineAiRole.CapFighter) activeCap++;

        for (int i = _onlineAiAircraft.Count - 1; i >= 0 && activeCap > maxCapAllowed; i--)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (ai.Role != OnlineAiRole.CapFighter || ai.ActiveEnemyId != 0) continue;
            RemoveOnlineAiAt(i);
            activeCap--;
        }
    }

    private int CountActiveCoalitionRole(string coalitionId, OnlineAiRole role)
    {
        int n = 0;
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (!ai.Sim.Destroyed && ai.Role == role
                && string.Equals(ai.CoalitionId, coalitionId, StringComparison.OrdinalIgnoreCase)) n++;
        }
        return n;
    }

    private void SpawnOnlineAiFlight(
        OnlineAiRole role, string coalitionId, double targetLat, double targetLon,
        int requestedSize, uint taskId, uint pairedTaskId)
    {
        if (_onlineAiScaler is null || _onlineDirector is null) return;
        int size = System.Math.Min(requestedSize, MaxAiCombatSlots - _onlineAiAircraft.Count);
        if (size <= 0) return;

        if (!_onlineAiScaler.TryBuildFlightPlanInto(
                role, coalitionId, targetLat, targetLon, size, taskId,
                _planWaypointsScratch, out OnlineAiFlightPlanHeader hdr, out int wpCount, _onlineDirector.Planeset)
            || !TryFindAircraftType(hdr.AircraftId, out byte aircraftType))
        {
            return;
        }

        AircraftDefinition def = _definitions[aircraftType];
        int colIdx = _onlineDirector.Operation.FindCoalitionIndex(hdr.CoalitionId);
        if (colIdx < 0) return;

        EnsureAiSharedWorldHelpers();
        PolicyNetwork? policy = GetOrLoadFighterPolicy();
        FormationCatalog? formCatalog = GetOrLoadFormationCatalog();
        TerrainOrigin origin = GlobeOrigin ?? DefaultWeatherOrigin;
        IGroundSurface ground = _aiSharedGlobeGround?.Surface ?? _map;
        IGroundSurface airborneGround = _aiSharedGlobeGround?.AirborneSurface ?? _map;

        int flightSize = System.Math.Min(hdr.FlightSize, MaxAiCombatSlots - _onlineAiAircraft.Count);
        if (flightSize <= 0) return;

        uint flightId = _nextAiFlightId++;
        FormationGeometry? geometry = BuildFormationGeometryForRole(formCatalog, role, hdr.CoalitionId, flightSize, def.WingSpanM, flightId);
        Formation? formation = null;
        FormationTacticsController? tactics = null;
        if (geometry is not null && flightSize >= 2)
        {
            FormationRouteWaypoint[] route = BuildFormationRoute(origin, _planWaypointsScratch.AsSpan(0, wpCount));
            FormationTypeProfile profile = formCatalog?.TypeProfileFor(def.Id) ?? FormationTypeProfile.Defaults;
            double bankLimitRad = System.Math.Min(profile.LeaderBankLimitDeg, role == OnlineAiRole.BomberRaid ? 12.0 : 18.0)
                * DeterministicMath.DegToRad;
            formation = new Formation(
                geometry, route, waypointPassRadiusMeters: AiWaypointPassRadiusMeters,
                leaderBankLimitRad: bankLimitRad, slotAileronGain: profile.SlotAileronGain,
                stationRecoveryGain: profile.StationRecoveryGain, recoveryClearanceMeters: profile.RecoveryClearanceMeters,
                navigation: IsGlobe ? _aiGlobeNav : null, controlFlightPathAngle: IsGlobe);
            tactics = new FormationTacticsController(geometry, 0x0128_F000UL ^ flightId, FormationTactic.Ingress);
            if (role == OnlineAiRole.EscortFighter) tactics.BeginEscortWeave();
            formation.AttachTactics(tactics);
        }

        OnlineAiWaypoint[] wpCopy = new OnlineAiWaypoint[wpCount];
        for (int w = 0; w < wpCount; w++) wpCopy[w] = _planWaypointsScratch[w];

        GlobeGeodesy.Utm spawnUtm = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(hdr.SpawnLat, hdr.SpawnLon));
        double baseEast = spawnUtm.East - origin.Easting;
        double baseNorth = spawnUtm.North - origin.Northing;
        double baseGridHdg = hdr.SpawnHeadingDeg * DeterministicMath.DegToRad - spawnUtm.Convergence;
        double fwdE = DeterministicMath.Sin(baseGridHdg), fwdN = DeterministicMath.Cos(baseGridHdg);
        double rightE = fwdN, rightN = -fwdE;
        double routeDistM = SpawnSlotManager.HorizontalDistanceMeters(hdr.SpawnLat, hdr.SpawnLon, targetLat, targetLon);

        AircraftState[]? statesScratch = null;
        if (formation is not null)
        {
            statesScratch = new AircraftState[flightSize];
            for (int s = 0; s < flightSize; s++) statesScratch[s] = new AircraftState();
        }

        var flight = new OnlineAiFlight
        {
            FlightId = flightId, TaskId = taskId, PairedTaskId = pairedTaskId, Role = role,
            CoalitionId = hdr.CoalitionId, InitialCount = flightSize,
            TargetLat = targetLat, TargetLon = targetLon,
            RouteTotalMeters = DeterministicMath.Max(1000.0, routeDistM),
            Formation = formation, Tactics = tactics,
            StatesScratch = statesScratch,
            TacticsStatesScratch = formation is not null ? new AircraftState[flightSize] : null,
            DestroyedScratch = formation is not null ? new bool[flightSize] : null,
            ControlsScratch = formation is not null ? new Controls[flightSize] : null,
            MarginScratch = formation is not null ? new double[flightSize] : null,
            Members = new OnlineAiAircraft?[flightSize],
        };

        LoadoutDefinition? loadout = !string.IsNullOrWhiteSpace(hdr.LoadoutName)
            ? StoreCatalog.Find(def.Id, hdr.LoadoutName) : null;

        int spawnedCount = 0;
        for (int m = 0; m < flightSize; m++)
        {
            byte aiId = AllocateAiSlotId();
            if (aiId == 0) break;

            FormationSlot slot = geometry is not null && m < geometry.Slots.Length
                ? geometry.Slots[m] : new FormationSlot(m * 75.0, m * 95.0, m * 15.0);
            double e = baseEast + rightE * slot.RightMeters - fwdE * slot.BackMeters;
            double n = baseNorth + rightN * slot.RightMeters - fwdN * slot.BackMeters;
            double minClearAgl = _onlineDirector.MissionProfile == OnlineMissionProfile.BlitzWaveDefense ? 350.0 : 500.0;
            double altM = DeterministicMath.Max(ground.HeightAt(e, n) + minClearAgl, hdr.SpawnAltitudeM - slot.DownMeters);
            double spd = DeterministicMath.Clamp(hdr.SpawnAirspeedMs, 75.0, 210.0);

            AircraftState state = AircraftState.CreateAirborne(def, altM, spd, baseGridHdg, e, n);
            GlobeFlight? globeFlight = IsGlobe && GlobeOrigin is not null
                ? new GlobeFlight(GlobeOrigin, airborneGround, state, def, airborne: true) : null;
            ulong seed = WeatherSeed.DeriveAircraftSeed(_weatherSeed, aiId) ^ ((ulong)flightId << 16);
            var sim = new AircraftSimulator(
                def, state, globeFlight ?? _map, seed, SimBridge.ObstaclesFor(_obstacles, globeFlight),
                loadout: loadout, storeCatalogue: StoreCatalog.Catalogue, ammoCatalogue: AmmoCatalog.Catalogue);
            sim.Stores.StructureImpactHandler = _impactHandler;
            sim.ConfigureBombing(StoreCatalog.LoadBombingSpec(def.Id));
            sim.SetGearAndFlaps(0.0, 0.0);
            if ((role == OnlineAiRole.BomberRaid || role == OnlineAiRole.GroundAttack) && sim.Stores.RemainingStores > 0)
                sim.Stores.ConfigureReleaseOverride(ReleaseMode.Salvo, 0.25);

            AiPilotProfile aiProfile = AiPilotProfile.Create((AiPilotPersonality)((flightId + (uint)m) % 4u), AiSkillTier.Average, def.Perception);
            var perception = new PilotPerception(aiProfile.Perception, seed: 0x0128_0000UL ^ seed);
            bool usesFighterAi = role is OnlineAiRole.CapFighter or OnlineAiRole.EscortFighter;
            var ai = new OnlineAiAircraft
            {
                Id = aiId, AircraftType = aircraftType, Definition = def, Sim = sim, Globe = globeFlight,
                Role = role, CoalitionId = hdr.CoalitionId, CoalitionIndex = colIdx, FlightId = flightId,
                TaskId = taskId, FormationMemberIndex = m, Gunner = CreateGunner(def, seed ^ 0x6044UL),
                PrevHealth = sim.Health, PrevFallingCount = sim.Stores.FallingCount, PendingPriorityEvent = true,
                LearnedPilot = usesFighterAi && policy is not null
                    ? new LearnedPilot(policy, aiProfile, perception, noiseSeed: seed ^ 0xA1E1UL) : null,
                PursuitPilot = usesFighterAi ? new PursuitPilot(perception) : null,
                Waypoints = wpCopy, WaypointCount = wpCount,
            };

            _relevanceScheduler.ResetPeer(aiId);
            _onlineAiAircraft.Add(ai);
            _onlineAiById[aiId] = ai;
            flight.Members[m] = ai;
            spawnedCount++;
            SyncMutualTargetsForNewAi(ai);
        }

        if (spawnedCount > 0)
        {
            _onlineAiFlights.Add(flight);
            GD.Print(FormattableString.Invariant(
                $"[online-ai] spawned flight={flightId} role={role} coalition={hdr.CoalitionId} ac={def.Id} count={spawnedCount} task={taskId} policy={(policy is not null)} formation={(formation is not null)}"));
        }
    }

    private void PreStepOnlineAi(float dt)
    {
        if (_onlineAiAircraft.Count == 0) return;

        UpdateCachedAiSunDirection();
        AiCloudSight();

        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (ai.Sim.Destroyed) continue;
            EnsureAiMutualTargetsWithHumans(ai);
            ApplyWeather(ai.Sim, _aiSharedGlobeGround?.AirborneSurface ?? _map, ai.Globe);
            ApplyAiIncomingComponentDamage(ai);
            SelectNearestEnemyForAi(ai);
        }

        for (int f = 0; f < _onlineAiFlights.Count; f++) UpdateFlightTactics(dt, _onlineAiFlights[f]);
    }

    private void StepOnlineAiSubstep(long simStepIndex)
    {
        if (_onlineAiAircraft.Count == 0) return;

        if ((simStepIndex % GlobeNavigation.FormationControlTicks) == 0)
        {
            double formDt = SimFixedStepSeconds * GlobeNavigation.FormationControlTicks;
            for (int f = 0; f < _onlineAiFlights.Count; f++) StepFlightFormationGuidance(_onlineAiFlights[f], formDt);
        }

        WeatherCloudLineOfSight cloudSight = AiCloudSight();
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (ai.Faulted) continue;

            try
            {
                ai.Poses.Add(simStepIndex, AiPosition(ai));
                UpdateAiOutboundTargetPoses(ai);

                Controls ctrl = ComputeAiSubstepControls(ai, cloudSight);
                ai.Controls = ctrl;

                double hpBefore = ai.Sim.Health;
                if (ai.Globe is { } flight) flight.Step(ai.Sim, ctrl, SimFixedStepSeconds);
                else ai.Sim.Step(ctrl, SimFixedStepSeconds);

                ai.HealthLedger.RecordStepLoss(hpBefore, ai.Sim.Health);
                if (ctrl.Fire || ctrl.Release) ai.PendingPriorityEvent = true;

                StoreSystem stores = ai.Sim.Stores;
                int detCount = stores.DetonationCount;
                if (detCount > 0 || stores.FallingCount != ai.PrevFallingCount)
                {
                    ai.PendingPriorityEvent = true;
                    ai.PrevFallingCount = stores.FallingCount;
                }
                for (int d = 0; d < detCount; d++) BroadcastOnlineAiDetonation(ai, stores.DetonationAt(d));
                for (int fx = 0; fx < stores.ImpactFxCount; fx++) BroadcastOnlineAiDetonation(ai, stores.ImpactFxAt(fx));
                if (ai.Gunner is { } gunner && !ai.Sim.Destroyed) StepServerAiGunner(ai, gunner);
            }
            catch (Exception ex)
            {
                ai.Faulted = true;
                double nowSec = Time.GetTicksMsec() * 0.001;
                if (nowSec - _lastAiFaultLogSeconds >= 5.0)
                {
                    _lastAiFaultLogSeconds = nowSec;
                    GD.PushError($"[online-ai] substep fault on slot={ai.Id} ac={ai.Definition.Id}; despawning AI: {ex.GetType().Name}: {ex.Message}");
                }
            }
        }
    }

    private void PostStepOnlineAi(float dt)
    {
        if (_onlineAiAircraft.Count == 0) return;

        _aiDespawnIndicesScratch.Clear();
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            ai.AgeSeconds += dt;

            double totalDamage = SumDamageOnAi(ai, out long topHumanAttackerPeerId);
            double ledgerHealth = ai.HealthLedger.ComposeHealth(
                ai.Definition.StructuralHealth, totalDamage, ai.Sim.Damage.StructuralBurnPerSecond, dt);
            ai.Sim.Health = !ai.Sim.AirframeDamage.IsIntact
                ? System.Math.Min(ledgerHealth, ai.Sim.AirframeDamage.DerivedHealthFraction() * ai.Definition.StructuralHealth)
                : ledgerHealth;

            byte fireByte = (byte)System.Math.Round(System.Math.Clamp(ai.Sim.Damage.Fire, 0.0, 1.0) * 255.0);
            if (ai.Sim.Health < ai.PrevHealth - 0.5 || fireByte > ai.PrevFire) ai.PendingPriorityEvent = true;
            ai.PrevHealth = ai.Sim.Health;
            ai.PrevFire = fireByte;

            if (ai.Faulted || !ai.Sim.State.IsFinite) { _aiDespawnIndicesScratch.Add(i); continue; }
            if (ai.Sim.Destroyed)
            {
                if (!ai.KillAttributed) { ai.KillAttributed = true; AttributeOnlineAiKill(ai, topHumanAttackerPeerId); }
                ai.DeadSeconds += dt;
                if (ai.DeadSeconds >= AiDeadDespawnSeconds) _aiDespawnIndicesScratch.Add(i);
                continue;
            }
            if (ai.AgeSeconds >= AiMaxLifetimeSeconds || IsAiRouteCompletedAtRtb(ai)) _aiDespawnIndicesScratch.Add(i);
        }

        for (int d = _aiDespawnIndicesScratch.Count - 1; d >= 0; d--) RemoveOnlineAiAt(_aiDespawnIndicesScratch[d]);

        for (int f = _onlineAiFlights.Count - 1; f >= 0; f--)
        {
            OnlineAiFlight flight = _onlineAiFlights[f];
            int alive = 0, remaining = 0;
            OnlineAiAircraft? lead = null;
            for (int m = 0; m < flight.Members.Length; m++)
            {
                OnlineAiAircraft? member = flight.Members[m];
                if (member is null) continue;
                if (!_onlineAiById.ContainsKey(member.Id)) { flight.Members[m] = null; continue; }
                remaining++;
                if (!member.Sim.Destroyed) { alive++; lead ??= member; }
            }

            if ((flight.Role == OnlineAiRole.BomberRaid || flight.Role == OnlineAiRole.GroundAttack)
                && flight.TaskId != 0u && _onlineTaskGenerator is not null)
            {
                double progress01 = 0.0;
                if (lead is not null)
                {
                    GetAiGeodetic(lead, out double lat, out double lon);
                    double distToTarget = SpawnSlotManager.HorizontalDistanceMeters(lat, lon, flight.TargetLat, flight.TargetLon);
                    progress01 = DeterministicMath.Clamp(1.0 - distToTarget / flight.RouteTotalMeters, 0.0, 1.0);
                }
                if (flight.BombsDelivered || alive == 0 || (_tick % 30u) == 0u)
                    _onlineTaskGenerator.ReportBomberRaidProgress(flight.TaskId, flight.InitialCount, alive, progress01, flight.BombsDelivered);
            }

            if (remaining == 0) _onlineAiFlights.RemoveAt(f);
        }
    }

    private void UpdateOnlineAiTargetPose(ServerPlayer shooter, byte victimId, DamageTarget target, long simStepIndex)
    {
        if (!_onlineAiById.TryGetValue(victimId, out OnlineAiAircraft? ai)) return;
        ai.Globe?.PublishTarget(target);
        target.Position = shooter.LagSteps > 0 && ai.Poses.TryGet(simStepIndex - shooter.LagSteps, out Vec3 historical)
            ? historical : AiPosition(ai);
        if (ai.Globe is null) target.Orientation = ai.Sim.State.Orientation;
    }

    private void AccumulateOnlineAiComponentDamage(
        byte humanVictimId, ref double engine, ref double control, ref double fuel, double[] engineByEngine)
    {
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            if (_onlineAiAircraft[i].Targets.TryGetValue(humanVictimId, out DamageTarget? hit))
            {
                engine += hit.EngineDamage;
                control += hit.ControlDamage;
                fuel += hit.FuelDamage;
                for (int e = 0; e < engineByEngine.Length && e < hit.EngineDamageByEngine.Length; e++)
                    engineByEngine[e] += hit.EngineDamageByEngine[e];
            }
        }
    }

    private double SumOnlineAiDamageOnHuman(byte humanVictimId)
    {
        double dmg = 0.0;
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
            if (_onlineAiAircraft[i].Targets.TryGetValue(humanVictimId, out DamageTarget? hit))
                dmg += hit.MaxHealth - hit.Health;
        return dmg;
    }

    private bool HasOnlineAiDamagedHuman(byte humanVictimId) => SumOnlineAiDamageOnHuman(humanVictimId) > 1.0;

    private int AppendOnlineAiBroadcastCandidates(int humanCount)
    {
        int idx = humanCount;
        for (int i = 0; i < _onlineAiAircraft.Count && idx < MaxBroadcastEntities; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            _playerStatesScratch[idx] = AiPlayerState(ai);
            _relevanceInputs[idx] = new NetPeerRelevanceInput
            {
                PlayerId = ai.Id, Position = AiPosition(ai), PriorityEvent = ai.PendingPriorityEvent,
            };
            idx++;
        }
        return idx;
    }

    private void AppendOnlineAiGlobeEntities(Vec3 anchor, List<NetGlobeEntity> entities)
    {
        double maxDistSq = RelevanceMeters * RelevanceMeters;
        for (int i = 0; i < _onlineAiAircraft.Count && entities.Count < GlobeNetProtocol.MaxEntities; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            StoreSystem stores = ai.Sim.Stores;
            int count = stores.FallingCount;
            for (int s = 0; s < count && entities.Count < GlobeNetProtocol.MaxEntities; s++)
            {
                Vec3 pos = stores.FallingPositionAt(s);
                if ((pos - anchor).LengthSquared <= maxDistSq)
                    entities.Add(new NetGlobeEntity(NetGlobeEntityKind.Store, ai.Id, pos, stores.FallingVelocityAt(s)));
            }
        }
    }

    private static Vec3 AiPosition(OnlineAiAircraft ai) => ai.Globe?.PositionEcef ?? ai.Sim.State.Position;

    private static NetPlayerState AiPlayerState(OnlineAiAircraft ai)
    {
        NetPlayerState state = NetPlayerState.FromSimulator(ai.Id, ai.Sim, ai.AircraftType);
        state.WeaponsFiring = ai.Controls.Fire && ai.Sim.Health > 0.0 && ai.Sim.Weapons.TotalAmmo > 0;
        if (ai.Globe is { } flight)
        {
            state.Position = GlobeNetProtocol.QuantizePosition(flight.PositionEcef);
            state.Velocity = flight.VelocityEcef;
            state.Orientation = flight.OrientationEcef;
        }
        return state;
    }

    private void GetAiGeodetic(OnlineAiAircraft ai, out double latDeg, out double lonDeg)
    {
        if (ai.Globe is { } flight)
        {
            latDeg = flight.GeodeticPosition.Latitude / GlobeGeodesy.Degrees;
            lonDeg = flight.GeodeticPosition.Longitude / GlobeGeodesy.Degrees;
            return;
        }
        WeatherPresetDiscovery.LocalToGeodetic(
            GlobeOrigin ?? DefaultWeatherOrigin, ai.Sim.State.Position.X, ai.Sim.State.Position.Y, out latDeg, out lonDeg);
    }

    private void EnsureAiSharedWorldHelpers()
    {
        if (IsGlobe && GlobeOrigin is not null)
        {
            _ = GetOrCreateSharedGlobeGround();
            _aiGlobeNav ??= new GlobeNavigation(GlobeOrigin);
        }
    }

    private byte AllocateAiSlotId()
    {
        int span = LastAiCombatSlotId - FirstAiCombatSlotId + 1;
        for (int i = 0; i < span; i++)
        {
            byte candidate = (byte)(FirstAiCombatSlotId + ((_nextAiSlotCandidate - FirstAiCombatSlotId + i) % span));
            if (!_onlineAiById.ContainsKey(candidate))
            {
                _nextAiSlotCandidate = (byte)(FirstAiCombatSlotId + ((candidate - FirstAiCombatSlotId + 1) % span));
                return candidate;
            }
        }
        return 0;
    }

    private void SyncMutualTargetsForNewAi(OnlineAiAircraft ai)
    {
        EnsureAiMutualTargetsWithHumans(ai);
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft other = _onlineAiAircraft[i];
            if (other.Id == ai.Id || other.CoalitionIndex == ai.CoalitionIndex) continue;
            AttachAiTargetToAi(ai, other);
            AttachAiTargetToAi(other, ai);
        }
    }

    private void EnsureAiMutualTargetsWithHumans(OnlineAiAircraft ai)
    {
        if (_onlineDirector is null) return;
        foreach ((long peerId, ServerPlayer human) in _players)
        {
            int humanCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(peerId);
            if (humanCol >= 0 && humanCol == ai.CoalitionIndex)
            {
                if (ai.Targets.Remove(human.Id, out DamageTarget? staleAiTarget))
                {
                    staleAiTarget.Health = 0.0;
                    ai.Sim.RemoveTarget(staleAiTarget);
                    ai.Gunner?.RemoveTarget(staleAiTarget);
                }
                if (human.Targets.Remove(ai.Id, out DamageTarget? staleHumanTarget))
                {
                    staleHumanTarget.Health = 0.0;
                    human.Sim.RemoveTarget(staleHumanTarget);
                    human.Gunner?.RemoveTarget(staleHumanTarget);
                }
                if (ai.ActiveEnemyIsHuman && ai.ActiveEnemyId == human.Id)
                {
                    ai.ActiveEnemyId = 0;
                    ai.ActiveEnemyIsHuman = false;
                }
                continue;
            }

            if (!human.Targets.ContainsKey(ai.Id))
            {
                DamageTarget humanViewOfAi = CreateDamageTarget(AiPosition(ai), ai.Definition, ai.Sim);
                human.Targets[ai.Id] = humanViewOfAi;
                human.Sim.AddTarget(humanViewOfAi);
                human.Gunner?.AddTarget(humanViewOfAi);
            }

            if (!ai.Targets.TryGetValue(human.Id, out DamageTarget? aiViewOfHuman))
            {
                aiViewOfHuman = CreateDamageTarget(Position(human), human.Definition, human.Sim);
                ai.Targets[human.Id] = aiViewOfHuman;
                ai.Sim.AddTarget(aiViewOfHuman);
                ai.Gunner?.AddTarget(aiViewOfHuman);
            }
            else if (!ReferenceEquals(aiViewOfHuman.AirframeDamage, human.Sim.AirframeDamage))
            {
                aiViewOfHuman.Reset();
                aiViewOfHuman.AirframeDamage = human.Sim.AirframeDamage;
                aiViewOfHuman.HitboxLayout = human.Sim.HitboxLayout;
                aiViewOfHuman.Stores = human.Sim.Stores;
            }
        }
    }

    private static void AttachAiTargetToAi(OnlineAiAircraft owner, OnlineAiAircraft victim)
    {
        if (owner.Targets.ContainsKey(victim.Id)) return;
        DamageTarget target = CreateDamageTarget(AiPosition(victim), victim.Definition, victim.Sim);
        owner.Targets[victim.Id] = target;
        owner.Sim.AddTarget(target);
        owner.Gunner?.AddTarget(target);
    }

    private static DamageTarget CreateDamageTarget(Vec3 pos, AircraftDefinition def, AircraftSimulator sim)
    {
        var target = new DamageTarget
        {
            Position = pos, Radius = 6.0, MaxHealth = def.StructuralHealth, Health = def.StructuralHealth,
            Static = false, AirframeDamage = sim.AirframeDamage, HitboxLayout = sim.HitboxLayout, Stores = sim.Stores,
        };
        if (def.EngineCount > 1) target.ConfigureEngines(def.EngineUnits);
        return target;
    }

    private void CleanupAiFromHumanTargets(byte aiId)
    {
        foreach (ServerPlayer human in _players.Values)
        {
            if (human.Targets.Remove(aiId, out DamageTarget? t))
            {
                t.Health = 0.0;
                human.Sim.RemoveTarget(t);
                human.Gunner?.RemoveTarget(t);
            }
        }
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft other = _onlineAiAircraft[i];
            if (other.Targets.Remove(aiId, out DamageTarget? t))
            {
                t.Health = 0.0;
                other.Sim.RemoveTarget(t);
                other.Gunner?.RemoveTarget(t);
            }
        }
    }

    private void CleanupHumanFromOnlineAiTargets(byte humanId)
    {
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (ai.Targets.Remove(humanId, out DamageTarget? t))
            {
                t.Health = 0.0;
                ai.Sim.RemoveTarget(t);
                ai.Gunner?.RemoveTarget(t);
            }
            if (ai.ActiveEnemyIsHuman && ai.ActiveEnemyId == humanId)
            {
                ai.ActiveEnemyId = 0;
                ai.ActiveEnemyIsHuman = false;
            }
        }
    }

    private void RemoveOnlineAiAt(int index)
    {
        OnlineAiAircraft ai = _onlineAiAircraft[index];
        _onlineAiAircraft.RemoveAt(index);
        _onlineAiById.Remove(ai.Id);
        CleanupAiFromHumanTargets(ai.Id);
        _relevanceScheduler.ResetPeer(ai.Id);
    }

    private void UpdateCachedAiSunDirection()
    {
        double utc = _onlineDirector is not null ? _onlineDirector.CurrentUtcHour : (_timeOfDayUtcHours ?? 12.0);
        int day = _onlineDirector is not null ? _onlineDirector.Operation.MissionDate.DayOfYear : _dayOfYear;
        double lat = _onlineDirector is not null ? _onlineDirector.Operation.AoBounds.CenterLat : 49.3;
        double lon = _onlineDirector is not null ? _onlineDirector.Operation.AoBounds.CenterLon : -0.5;
        CelestialBodyState sun = CelestialEphemeris.Evaluate(utc, lat, lon, day);
        _cachedAiSunDir = new Vec3(sun.SunDirX, sun.SunDirY, sun.SunDirZ);
    }

    private void ApplyAiIncomingComponentDamage(OnlineAiAircraft victim)
    {
        double engine = 0.0, control = 0.0, fuel = 0.0;
        int engineCount = System.Math.Clamp(victim.Definition.EngineCount, 1, 4);
        double[] engBuf = engineCount > 1 ? _aiEngineDmgScratchByCount[engineCount] : Array.Empty<double>();
        if (engBuf.Length > 0) Array.Clear(engBuf);

        foreach (ServerPlayer attacker in _players.Values)
            if (attacker.Targets.TryGetValue(victim.Id, out DamageTarget? hit))
                AccumulateTargetComponents(hit, ref engine, ref control, ref fuel, engBuf);

        for (int i = 0; i < _onlineAiAircraft.Count; i++)
            if (_onlineAiAircraft[i].Targets.TryGetValue(victim.Id, out DamageTarget? hit))
                AccumulateTargetComponents(hit, ref engine, ref control, ref fuel, engBuf);

        if (victim.Sim.AirframeDamage.IsIntact)
        {
            victim.Sim.Damage.SetComponents(engine, control, fuel);
            if (engBuf.Length > 0) victim.Sim.Damage.SetEngineComponents(engBuf);
        }
    }

    private static void AccumulateTargetComponents(
        DamageTarget hit, ref double engine, ref double control, ref double fuel, double[] engBuf)
    {
        engine += hit.EngineDamage;
        control += hit.ControlDamage;
        fuel += hit.FuelDamage;
        for (int e = 0; e < engBuf.Length && e < hit.EngineDamageByEngine.Length; e++)
            engBuf[e] += hit.EngineDamageByEngine[e];
    }

    private void SelectNearestEnemyForAi(OnlineAiAircraft ai)
    {
        ai.ActiveEnemyId = 0;
        ai.ActiveEnemyIsHuman = false;
        if (ai.Role is OnlineAiRole.BomberRaid or OnlineAiRole.GroundAttack or OnlineAiRole.Recon || _onlineDirector is null) return;

        Vec3 myPos = AiPosition(ai);
        double engageRadiusM = ActiveAiEngageRadiusMeters;
        double bestDistSq = engageRadiusM * engageRadiusM;
        foreach ((long peerId, ServerPlayer human) in _players)
        {
            if (human.Sim.Destroyed || human.Sim.Health <= 0.0) continue;
            int humanCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(peerId);
            if (humanCol == ai.CoalitionIndex) continue;
            if (IsHumanProtectedOnFriendlyAirfield(human, humanCol)) continue;
            double dSq = (Position(human) - myPos).LengthSquared;
            if (dSq < bestDistSq) { bestDistSq = dSq; ai.ActiveEnemyId = human.Id; ai.ActiveEnemyIsHuman = true; }
        }

        for (int j = 0; j < _onlineAiAircraft.Count; j++)
        {
            OnlineAiAircraft other = _onlineAiAircraft[j];
            if (other.Id == ai.Id || other.CoalitionIndex == ai.CoalitionIndex || other.Sim.Destroyed) continue;
            double dSq = (AiPosition(other) - myPos).LengthSquared;
            if (dSq < bestDistSq) { bestDistSq = dSq; ai.ActiveEnemyId = other.Id; ai.ActiveEnemyIsHuman = false; }
        }
    }

    private void UpdateFlightTactics(float dt, OnlineAiFlight flight)
    {
        bool isStrikeRole = flight.Role is OnlineAiRole.BomberRaid or OnlineAiRole.GroundAttack;
        if (flight.Formation is null || flight.Tactics is null || flight.TacticsStatesScratch is null
            || flight.DestroyedScratch is null || flight.MarginScratch is null)
        {
            // Solo bomber / ground-attack flights still trigger ordnance release over target.
            if (!isStrikeRole || flight.BombsDelivered) return;
            OnlineAiAircraft? soloLead = null;
            for (int i = 0; i < flight.Members.Length; i++)
                if (flight.Members[i] is { } m && !m.Sim.Destroyed) { soloLead = m; break; }
            if (soloLead is null) return;
            GetAiGeodetic(soloLead, out double sLat, out double sLon);
            double sDist = SpawnSlotManager.HorizontalDistanceMeters(sLat, sLon, flight.TargetLat, flight.TargetLon);
            if (!flight.BombRunTriggered && sDist <= AiBombBayOpenDistanceMeters)
            {
                flight.BombRunTriggered = true;
                if (soloLead.Sim.BombBay.HasBay) soloLead.Sim.BombBay.SetTargetOpen(true);
            }
            double sAgl = DeterministicMath.Max(150.0, ComputeAiAglMeters(soloLead));
            double sSpd = DeterministicMath.Max(60.0, soloLead.Sim.State.VelocityEnu.Length);
            double sLead = DeterministicMath.Clamp(sSpd * DeterministicMath.Sqrt(2.0 * sAgl / 9.80665), 300.0, 3200.0);
            if (flight.BombRunTriggered && sDist <= sLead)
            {
                flight.BombCueTriggered = true;
                soloLead.BombsReleased = true;
                flight.BombsDelivered = true;
            }
            return;
        }

        int mCount = flight.Formation.MemberCount;
        OnlineAiAircraft? lead = null;
        for (int i = 0; i < mCount; i++)
        {
            OnlineAiAircraft? member = i < flight.Members.Length ? flight.Members[i] : null;
            if (member is not null && !member.Sim.Destroyed)
            {
                flight.TacticsStatesScratch[i] = member.Sim.State;
                flight.DestroyedScratch[i] = false;
                flight.MarginScratch[i] = 1.0;
                lead ??= member;
            }
            else
            {
                flight.TacticsStatesScratch[i] = flight.StatesScratch is not null ? flight.StatesScratch[i] : new AircraftState();
                flight.DestroyedScratch[i] = true;
                flight.MarginScratch[i] = 1.0;
            }
        }

        flight.Tactics.Tick(dt, flight.TacticsStatesScratch, flight.DestroyedScratch, flight.Formation.LeaderIndex, flight.MarginScratch);
        if (!isStrikeRole || lead is null || flight.BombsDelivered) return;

        GetAiGeodetic(lead, out double lat, out double lon);
        double distToTarget = SpawnSlotManager.HorizontalDistanceMeters(lat, lon, flight.TargetLat, flight.TargetLon);
        if (!flight.BombRunTriggered && distToTarget <= AiBombBayOpenDistanceMeters)
        {
            flight.BombRunTriggered = true;
            flight.Tactics.TriggerBombRun(openBays: true);
            for (int i = 0; i < mCount; i++)
            {
                OnlineAiAircraft? b = i < flight.Members.Length ? flight.Members[i] : null;
                if (b is not null && !b.Sim.Destroyed && b.Sim.BombBay.HasBay) b.Sim.BombBay.SetTargetOpen(true);
            }
        }

        double agl = DeterministicMath.Max(150.0, ComputeAiAglMeters(lead));
        double speed = DeterministicMath.Max(60.0, lead.Sim.State.VelocityEnu.Length);
        double dropLeadM = DeterministicMath.Clamp(speed * DeterministicMath.Sqrt(2.0 * agl / 9.80665), 300.0, 3200.0);
        if (flight.BombRunTriggered && !flight.BombCueTriggered && distToTarget <= dropLeadM)
        {
            flight.BombCueTriggered = true;
            flight.Tactics.TriggerLeadBombCue();
        }

        if (flight.BombCueTriggered)
        {
            bool allReleased = true;
            for (int i = 0; i < mCount; i++)
            {
                OnlineAiAircraft? bomber = i < flight.Members.Length ? flight.Members[i] : null;
                if (bomber is null || bomber.Sim.Destroyed || bomber.BombsReleased) continue;
                ref readonly FormationMemberTacticState st = ref flight.Tactics.GetMemberState(i);
                if (st.BombReleaseReady) { bomber.BombsReleased = true; flight.Tactics.MarkBombReleased(i); flight.BombsDelivered = true; }
                else allReleased = false;
            }
            if (allReleased) flight.Tactics.CompleteBombRun();
        }
    }

    private double ComputeAiAglMeters(OnlineAiAircraft ai)
    {
        if (ai.Globe is { } globe) return globe.HeightAboveGround;
        IGroundSurface ground = _aiSharedGlobeGround?.Surface ?? _map;
        return ai.Sim.State.Position.Z - ground.HeightAt(ai.Sim.State.Position.X, ai.Sim.State.Position.Y);
    }

    private void StepFlightFormationGuidance(OnlineAiFlight flight, double dt)
    {
        if (flight.Formation is null || flight.StatesScratch is null
            || flight.DestroyedScratch is null || flight.ControlsScratch is null) return;

        int mCount = flight.Formation.MemberCount;
        for (int i = 0; i < mCount; i++)
        {
            OnlineAiAircraft? m = i < flight.Members.Length ? flight.Members[i] : null;
            if (m is not null && !m.Sim.Destroyed)
            {
                if (m.Globe is { } gf) gf.CopyNavigationState(m.Sim.State, flight.StatesScratch[i]);
                else flight.StatesScratch[i] = m.Sim.State;
                flight.DestroyedScratch[i] = false;
            }
            else flight.DestroyedScratch[i] = true;
        }
        flight.Formation.Compute(flight.StatesScratch, flight.DestroyedScratch, flight.ControlsScratch, dt);
    }

    private Controls ComputeAiSubstepControls(OnlineAiAircraft ai, WeatherCloudLineOfSight cloudSight)
    {
        if (ai.Sim.Destroyed) return new Controls(GearDown: 0.0, Mixture: 0.9);

        if (ai.ActiveEnemyId != 0 && TryResolveEnemyTarget(ai, out AircraftState? enemyState, out Vec3 enemyWorldPos) && enemyState is not null)
        {
            Vec3? localDisp = ai.Globe?.GridDirectionTo(enemyWorldPos);
            if (ai.LearnedPilot is not null)
                return ai.LearnedPilot.Compute(ai.Sim, enemyState, SimFixedStepSeconds, localDisp, _cachedAiSunDir, cloudSight);
            if (ai.PursuitPilot is not null)
                return ai.PursuitPilot.Compute(ai.Sim, enemyState, SimFixedStepSeconds, localDisp, _cachedAiSunDir, cloudSight);
        }

        OnlineAiFlight? flight = FindAiFlight(ai.FlightId);
        if (flight?.Formation is not null && flight.ControlsScratch is not null
            && ai.FormationMemberIndex < flight.ControlsScratch.Length)
        {
            Controls formCtrl = flight.ControlsScratch[ai.FormationMemberIndex];
            if ((ai.Role == OnlineAiRole.BomberRaid || ai.Role == OnlineAiRole.GroundAttack)
                && ai.BombsReleased && ai.Sim.Stores.RemainingStores > 0)
                formCtrl = formCtrl with { Release = (_simStep & 15) == 0 };
            return formCtrl;
        }

        Controls soloCtrl = ComputeSoloWaypointControls(ai);
        if ((ai.Role == OnlineAiRole.BomberRaid || ai.Role == OnlineAiRole.GroundAttack)
            && ai.BombsReleased && ai.Sim.Stores.RemainingStores > 0)
        {
            soloCtrl = soloCtrl with { Release = (_simStep & 15) == 0 };
        }
        return soloCtrl;
    }

    private Controls ComputeSoloWaypointControls(OnlineAiAircraft ai)
    {
        if (ai.WaypointCount <= 0) return new Controls(GearDown: 0.0, Throttle: 0.72, Mixture: 0.9);
        int wpIdx = System.Math.Clamp(ai.WaypointIndex, 0, ai.WaypointCount - 1);
        OnlineAiWaypoint wp = ai.Waypoints[wpIdx];
        GetAiGeodetic(ai, out double curLat, out double curLon);
        if (SpawnSlotManager.HorizontalDistanceMeters(curLat, curLon, wp.Lat, wp.Lon) <= AiWaypointPassRadiusMeters)
        {
            if (wp.LoiterSeconds > 0.0 && ai.LoiterSeconds < wp.LoiterSeconds) ai.LoiterSeconds += SimFixedStepSeconds;
            else if (ai.WaypointIndex + 1 < ai.WaypointCount) { ai.WaypointIndex++; ai.LoiterSeconds = 0.0; wp = ai.Waypoints[ai.WaypointIndex]; }
        }

        if (ai.Globe is { } gf)
        {
            var geodetic = GlobeGeodesy.Geodetic.FromDegrees(wp.Lat, wp.Lon, wp.AltitudeM);
            return ai.NavPilot.Compute(ai.Sim, GlobeNavigation.Encode(geodetic), SimFixedStepSeconds, gf.GridNavigationTo(geodetic));
        }

        TerrainOrigin origin = GlobeOrigin ?? DefaultWeatherOrigin;
        GlobeGeodesy.Utm utm = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(wp.Lat, wp.Lon));
        return ai.NavPilot.Compute(ai.Sim, new Vec3(utm.East - origin.Easting, utm.North - origin.Northing, wp.AltitudeM), SimFixedStepSeconds);
    }

    private bool TryResolveEnemyTarget(OnlineAiAircraft ai, out AircraftState? state, out Vec3 worldPos)
    {
        if (ai.ActiveEnemyIsHuman && _playersById.TryGetValue(ai.ActiveEnemyId, out ServerPlayer? human) && !human.Sim.Destroyed)
        { state = human.Sim.State; worldPos = Position(human); return true; }
        if (!ai.ActiveEnemyIsHuman && _onlineAiById.TryGetValue(ai.ActiveEnemyId, out OnlineAiAircraft? other) && !other.Sim.Destroyed)
        { state = other.Sim.State; worldPos = AiPosition(other); return true; }
        state = null; worldPos = Vec3.Zero; return false;
    }

    private void UpdateAiOutboundTargetPoses(OnlineAiAircraft ai)
    {
        foreach ((byte victimId, DamageTarget target) in ai.Targets)
        {
            if (_playersById.TryGetValue(victimId, out ServerPlayer? human))
            {
                human.Globe?.PublishTarget(target);
                target.Position = Position(human);
                if (human.Globe is null) target.Orientation = human.Sim.State.Orientation;
            }
            else if (_onlineAiById.TryGetValue(victimId, out OnlineAiAircraft? other))
            {
                other.Globe?.PublishTarget(target);
                target.Position = AiPosition(other);
                if (other.Globe is null) target.Orientation = other.Sim.State.Orientation;
            }
            else
            {
                target.Health = 0.0;
            }
        }
    }

    private void StepServerAiGunner(OnlineAiAircraft ai, GunnerSystem gunner)
    {
        FlightTelemetry tel = ai.Sim.Telemetry;
        gunner.SetFlightEnvironment(tel.DynamicPressurePa, tel.SpeedMs, tel.LoadFactorG);
        gunner.SetCloudSight(AiCloudSight(), ai.Sim.State.Position);
        gunner.GearPosition = ai.Sim.GearPosition;
        if (ai.Globe is { } globe) globe.StepGunner(gunner, ai.Sim.State, SimFixedStepSeconds);
        else gunner.Step(ai.Sim.State.Orientation, ai.Sim.State.Position, ai.Sim.State.VelocityEnu, _map, SimFixedStepSeconds);
        SendOnlineAiGunnerFire(ai, gunner);
    }

    private void SendOnlineAiGunnerFire(OnlineAiAircraft ai, GunnerSystem gunner)
    {
        if (ai.LastAmmo.Length != gunner.MountCount)
        {
            ai.LastAmmo = new int[gunner.MountCount];
            for (int m = 0; m < gunner.MountCount; m++) ai.LastAmmo[m] = gunner.MountAmmo(m);
            return;
        }

        Vec3 basePos = ai.Globe?.PositionEcef ?? ai.Sim.State.Position;
        Quat baseOri = ai.Globe?.OrientationEcef ?? ai.Sim.State.Orientation;
        for (int m = 0; m < gunner.MountCount; m++)
        {
            int ammo = gunner.MountAmmo(m);
            if (ammo >= ai.LastAmmo[m]) continue;

            ai.PendingPriorityEvent = true;
            int firedCount = gunner.MountFiredCount(m);
            int barrelIdx = firedCount > 0 ? ((firedCount - 1) % System.Math.Max(1, gunner.MountGunCount(m))) : 0;
            Vec3 muzzle = basePos + baseOri.Rotate(gunner.MountBarrelMuzzleBody(m, barrelIdx));
            Vec3 direction = baseOri.Rotate(gunner.MountAimDirBody(m)).NormalizedOrZero();
            GunMountDefinition mountDef = gunner.MountDefinition(m);
            var fire = new NetGunnerFire
            {
                ShooterId = ai.Id, MountIndex = (byte)m, MuzzlePosition = muzzle, Direction = direction,
                CaliberMm = MuzzleFlashVisualModel.InferCaliberMm(mountDef.Gun),
                TracerColor = ResolveMountFiredTracerColor(mountDef.Gun, firedCount),
            };
            BroadcastGunnerFire(in fire, basePos, humanShooterId: 0);
        }

        for (int m = 0; m < gunner.MountCount; m++) ai.LastAmmo[m] = gunner.MountAmmo(m);
    }

    private void BroadcastOnlineAiDetonation(OnlineAiAircraft ai, DetonationEvent det)
    {
        double localE = det.Position.X, localN = det.Position.Y;
        if (IsGlobe)
        {
            if (GlobeOrigin is null || !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                    det.Position, GlobeOrigin, GlobeRender.Datum, out Vec3 local)) return;
            localE = local.X; localN = local.Y;
        }
        var wire = NetStructureDetonation.FromEvent(in det, IsGlobe);
        _destructionScheduler.BroadcastDetonation(in wire, localE, localN, SendDestructionPacket);
        ForwardLivingWorldDetonation(in det, attackerPeerId: 0);
        OnOnlineOpsDetonation(attackerPeerId: 0, in det, localE, localN);
    }

    private double SumDamageOnAi(OnlineAiAircraft victim, out long topHumanAttackerPeerId)
    {
        double total = 0.0, bestHumanDmg = 1.0;
        topHumanAttackerPeerId = 0;
        foreach ((long peerId, ServerPlayer human) in _players)
        {
            if (human.Targets.TryGetValue(victim.Id, out DamageTarget? t))
            {
                double dealt = t.MaxHealth - t.Health;
                total += dealt;
                if (dealt > bestHumanDmg) { bestHumanDmg = dealt; topHumanAttackerPeerId = peerId; }
            }
        }
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
            if (_onlineAiAircraft[i].Targets.TryGetValue(victim.Id, out DamageTarget? t))
                total += t.MaxHealth - t.Health;
        return total;
    }

    private void AttributeOnlineAiKill(OnlineAiAircraft victim, long killerHumanPeerId)
    {
        if (_onlineDirector is null || killerHumanPeerId == 0) return;
        int killerCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(killerHumanPeerId);
        bool sameSide = killerCol >= 0 && killerCol == victim.CoalitionIndex;
        _onlineDirector.RecordAiAirKill(killerHumanPeerId, victim.CoalitionIndex, -(long)victim.Id);
        if (!sameSide && _onlineTaskGenerator is not null)
        {
            GetAiGeodetic(victim, out double lat, out double lon);
            _onlineTaskGenerator.RecordCapAirKill(_onlineDirector.Planeset.GetPeerCoalitionId(killerHumanPeerId), lat, lon);
            _onlineTasksDirty = true;
        }
        GD.Print(FormattableString.Invariant(
            $"[online-ai] ai_killed id={victim.Id} role={victim.Role} coalition={victim.CoalitionId} killerPeer={killerHumanPeerId} friendlyFire={sameSide}"));
    }

    private bool IsAiRouteCompletedAtRtb(OnlineAiAircraft ai) =>
        (FindAiFlight(ai.FlightId)?.Formation is { RouteComplete: true })
        || (ai.WaypointCount > 0 && ai.WaypointIndex >= ai.WaypointCount - 1 && ai.AgeSeconds > 120.0);

    private OnlineAiFlight? FindAiFlight(uint flightId)
    {
        for (int i = 0; i < _onlineAiFlights.Count; i++)
            if (_onlineAiFlights[i].FlightId == flightId) return _onlineAiFlights[i];
        return null;
    }
}
