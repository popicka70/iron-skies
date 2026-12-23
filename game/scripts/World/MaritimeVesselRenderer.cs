using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.Game.World;

/// <summary>
/// Instanced procedural renderer for maritime vessels, deck turrets, Kelvin V-wakes, and oil
/// slicks anchored to <see cref="RenderOrigin"/> (ADR-0006, ADR-0015, ADR-0034).
///
/// Uses per-<see cref="VesselClass"/> <see cref="MultiMeshInstance3D"/> batches capped at
/// <see cref="MaxActiveVessels"/> (ADR-0036 Tier-0 pool) targeting &lt;= 0.5 ms GPU time with
/// zero external downloaded assets and zero per-frame allocations.
/// </summary>
public sealed partial class MaritimeVesselRenderer : Node3D
{
    public const int MaxActiveVessels = 64;
    private const int ClassCount = 7;

    private readonly MultiMeshInstance3D[] _hullNodes = new MultiMeshInstance3D[ClassCount];
    private readonly MultiMesh[] _hullMeshes = new MultiMesh[ClassCount];
    private readonly int[] _hullCounts = new int[ClassCount];

    private MultiMeshInstance3D? _brokenBowNode;
    private MultiMesh? _brokenBowMesh;
    private MultiMeshInstance3D? _brokenSternNode;
    private MultiMesh? _brokenSternMesh;
    private MultiMeshInstance3D? _turretNode;
    private MultiMesh? _turretMesh;
    private MultiMeshInstance3D? _wakeNode;
    private MultiMesh? _wakeMesh;
    private MultiMeshInstance3D? _oilNode;
    private MultiMesh? _oilMesh;

    private struct VesselFxState
    {
        public uint VesselId;
        public bool HullBrokenSeen;
        public bool TurretsIntactSeen;
        public bool TurretsLaunched;
        public float SmokeAccumSec;
        public float FrothAccumSec;
        public uint EmitCounter;
    }

    private readonly VesselFxState[] _fxStates = new VesselFxState[MaxActiveVessels];
    private int _fxStateCount;

    private RenderOrigin? _renderOrigin;
    private bool _initialized;

    internal GlobeRender? Globe { get; set; }
    public EntityDestructionFx? DestructionFx { get; set; }

    public bool IsInitialized => _initialized;

    public void Initialize(RenderOrigin origin)
    {
        _renderOrigin = origin ?? throw new ArgumentNullException(nameof(origin));
        if (_initialized)
        {
            return;
        }

        TopLevel = true;
        GlobalTransform = Transform3D.Identity;

        var sharedBounds = new Aabb(
            new Vector3(-96000.0f, -4000.0f, -96000.0f),
            new Vector3(192000.0f, 8000.0f, 192000.0f));
        _sharedBounds = sharedBounds;
        var hullMaterial = CreateHullMaterial();

        for (int c = 0; c < ClassCount; c++)
        {
            VesselClass vc = (VesselClass)c;
            var mm = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseCustomData = true,
                Mesh = BuildProceduralHullMesh(vc),
                InstanceCount = MaxActiveVessels,
                VisibleInstanceCount = 0,
            };
            var node = new MultiMeshInstance3D
            {
                Name = $"MaritimeHulls_{vc}",
                Multimesh = mm,
                MaterialOverride = hullMaterial,
                CustomAabb = sharedBounds,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
            };
            _hullMeshes[c] = mm;
            _hullNodes[c] = node;
            AddChild(node);
        }

        _brokenBowMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            Mesh = BuildBrokenHullHalfMesh(isBow: true),
            InstanceCount = MaxActiveVessels,
            VisibleInstanceCount = 0,
        };
        _brokenBowNode = new MultiMeshInstance3D
        {
            Name = "MaritimeBrokenBowHalves",
            Multimesh = _brokenBowMesh,
            MaterialOverride = hullMaterial,
            CustomAabb = sharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        AddChild(_brokenBowNode);

        _brokenSternMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            Mesh = BuildBrokenHullHalfMesh(isBow: false),
            InstanceCount = MaxActiveVessels,
            VisibleInstanceCount = 0,
        };
        _brokenSternNode = new MultiMeshInstance3D
        {
            Name = "MaritimeBrokenSternHalves",
            Multimesh = _brokenSternMesh,
            MaterialOverride = hullMaterial,
            CustomAabb = sharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        AddChild(_brokenSternNode);

        _turretMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = false,
            Mesh = BuildProceduralTurretMesh(),
            InstanceCount = MaxActiveVessels * 3,
            VisibleInstanceCount = 0,
        };
        _turretNode = new MultiMeshInstance3D
        {
            Name = "MaritimeTurrets",
            Multimesh = _turretMesh,
            MaterialOverride = CreateTurretMaterial(),
            CustomAabb = sharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(_turretNode);

        _wakeMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            Mesh = BuildProceduralWakeQuad(),
            InstanceCount = MaxActiveVessels,
            VisibleInstanceCount = 0,
        };
        _wakeNode = new MultiMeshInstance3D
        {
            Name = "MaritimeWakes",
            Multimesh = _wakeMesh,
            MaterialOverride = CreateWakeMaterial(),
            CustomAabb = sharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(_wakeNode);

        _oilMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            Mesh = BuildProceduralOilDisk(),
            InstanceCount = MaxActiveVessels,
            VisibleInstanceCount = 0,
        };
        _oilNode = new MultiMeshInstance3D
        {
            Name = "MaritimeOilSlicks",
            Multimesh = _oilMesh,
            MaterialOverride = CreateOilMaterial(),
            CustomAabb = sharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(_oilNode);

        _initialized = true;
    }

    /// <summary>
    /// Prewarms authored GLB <see cref="MultiMeshInstance3D"/> batches before flight
    /// (e.g. before <c>Main.CompactHeapForFlight()</c>) to eliminate mid-flight load hitches.
    /// </summary>
    public int PrewarmModelBatches(IEnumerable<string> modelPaths)
    {
        if (!_initialized || modelPaths is null)
        {
            return 0;
        }

        int warmed = 0;
        foreach (string path in modelPaths)
        {
            if (string.IsNullOrEmpty(path))
            {
                continue;
            }

            if (GetOrCreateModelBatch(path) is not null)
            {
                warmed++;
            }
        }

        return warmed;
    }

    /// <summary>
    /// Updates all per-archetype <see cref="MultiMesh"/> transforms relative to the current
    /// <see cref="RenderOrigin"/> cell. Zero heap allocations per frame.
    /// </summary>
    public void SyncVessels(IReadOnlyList<MaritimeVesselSim> vessels, float interpAlpha = 1.0f, float dtSec = 1.0f / 60.0f)
    {
        if (!_initialized || _renderOrigin is null)
        {
            return;
        }

        double originEast = _renderOrigin.East;
        double originNorth = _renderOrigin.North;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originEast, originNorth).Basis : null;
        float stepDt = Math.Clamp(dtSec, 0.001f, 0.1f);
        double clampedAlpha = Math.Clamp(interpAlpha, 0.0, 1.0);

        for (int c = 0; c < ClassCount; c++)
        {
            _hullCounts[c] = 0;
        }

        for (int m = 0; m < _activeModelBatches.Count; m++)
        {
            _activeModelBatches[m].Count = 0;
        }

        int brokenCount = 0;
        int turretCount = 0;
        int wakeCount = 0;
        int oilCount = 0;

        int total = Math.Min(vessels.Count, MaxActiveVessels);
        for (int i = 0; i < total; i++)
        {
            MaritimeVesselSim vessel = vessels[i];
            MaritimeVesselSpec spec = vessel.Spec;
            vessel.GetInterpolatedPose(
                interpAlpha,
                out double eastM, out double northM, out double elevM, out double depthM,
                out double headingRad, out double rollDeg, out double pitchDeg);

            double renderElevM = elevM;
            double renderPitchDeg = pitchDeg;
            if (spec.IsSubmarine && vessel.State == SubmarineState.CrashDiving && pitchDeg < -0.5)
            {
                // Ramp visual dive angle smoothly with depth and lower the midships pivot so the stern
                // and propellers stay in the sea instead of levering dry out of the water like a seesaw.
                double diveRamp = Math.Clamp(depthM / 4.2, 0.22, 1.0);
                renderPitchDeg = pitchDeg * diveRamp;
                double pitchSin = Math.Sin(Math.Abs(renderPitchDeg) * (Math.PI / 180.0));
                double surfaceFactor = Math.Clamp(1.0 - depthM / 14.0, 0.0, 1.0);
                renderElevM -= spec.LengthM * 0.26 * pitchSin * surfaceFactor;
            }

            // Shallow-water grounded Sunk wrecks stay visible until superstructure/upturned keel drops below WaterSurfaceM - 1.0 m.
            if (vessel.State == SubmarineState.Sunk && IsFullySubmerged(spec, renderElevM, vessel.WaterSurfaceM, rollDeg, renderPitchDeg))
            {
                continue;
            }

            ComputeLocalFrame(
                eastM, northM, renderElevM,
                originEast, originNorth, globeAnchor,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

            // Local tangent frame matches Godot ENU (+X east, +Y up, -Z north) on both flat and --globe worlds.
            var tangentBasis = new Basis(eastAxis, upAxis, -northAxis);
            // Model forward is -Z in Godot; heading 0 is North (-Z), clockwise yaw is -Y.
            float yawRad = (float)(-headingRad);
            Basis basis = tangentBasis * ComputeVesselBasis(headingRad, renderPitchDeg, rollDeg);
            float fire = (float)vessel.Damage.FireIntensity01;
            float flood = (float)vessel.Damage.TotalFlood01;
            float factionTint = spec.Faction switch
            {
                VesselFaction.Axis => 0.15f,
                VesselFaction.Allied => 0.55f,
                _ => 0.90f,
            };

            ref VesselFxState fx = ref GetOrCreateFxState(vessel.Id);
            if (vessel.IsHullBroken && !fx.HullBrokenSeen)
            {
                fx.HullBrokenSeen = true;
                if (vessel.BreakFoldRad < 0.22)
                {
                    bool isTanker = spec.VesselClass == VesselClass.Merchant && vessel.Damage.OilSlickIgnited;
                    DestructionFx?.SpawnMaritimeHullBreak(
                        eastM, northM, renderElevM, vessel.WaterSurfaceM,
                        headingRad, spec.LengthM, spec.BeamM, isTanker, vessel.Id * 0x9E37_79B9UL,
                        spawnHullHalves: false);
                }
            }

            if (spec.DeckAaaMountIds.Length > 0)
            {
                if (vessel.Damage.DeckArmamentIntegrity01 > 0.05)
                {
                    fx.TurretsIntactSeen = true;
                }
                else if (fx.TurretsIntactSeen && !fx.TurretsLaunched)
                {
                    fx.TurretsLaunched = true;
                    DestructionFx?.SpawnMaritimeDeckTurretLaunch(
                        eastM, northM, Math.Max(renderElevM + spec.FreeboardM, vessel.WaterSurfaceM + 1.0),
                        vessel.WaterSurfaceM, headingRad, vessel.Id * 0x517C_C1B7UL);
                }
            }

            // Active oily fire smoke driven by FireSmokeIntensity01 even on non-catastrophic hits.
            double fireSmoke = vessel.FireSmokeIntensity01;
            if (fireSmoke > 0.05 && DestructionFx is not null)
            {
                fx.SmokeAccumSec += stepDt;
                float interval = Mathf.Lerp(0.36f, 0.14f, (float)fireSmoke);
                if (fx.SmokeAccumSec >= interval)
                {
                    fx.SmokeAccumSec = 0.0f;
                    fx.EmitCounter++;
                    double smokeAlt = Math.Max(renderElevM + spec.FreeboardM * 0.9, vessel.WaterSurfaceM + 0.6);
                    DestructionFx.SpawnMaritimeFireSmoke(
                        eastM, northM, smokeAlt, (float)fireSmoke, spec.BeamM,
                        ((ulong)vessel.Id << 32) ^ fx.EmitCounter);
                }
            }

            // Submerging deck waterline steam & froth collar during active sinking.
            if (vessel.State == SubmarineState.Sinking
                && renderElevM + spec.FreeboardM >= vessel.WaterSurfaceM - 2.5
                && DestructionFx is not null)
            {
                fx.FrothAccumSec += stepDt;
                if (fx.FrothAccumSec >= 0.34f)
                {
                    fx.FrothAccumSec = 0.0f;
                    fx.EmitCounter++;
                    DestructionFx.SpawnMaritimeWaterlineFroth(
                        eastM, northM, vessel.WaterSurfaceM, spec.LengthM, spec.BeamM,
                        ((ulong)vessel.Id << 32) ^ (fx.EmitCounter + 0xF00DU));
                }
            }

            bool usedAuthoredModel = false;
            if (vessel.IsHullBroken && _brokenBowMesh is not null && _brokenSternMesh is not null && brokenCount < MaxActiveVessels)
            {
                double breakFold = vessel.PrevBreakFoldRad + (vessel.BreakFoldRad - vessel.PrevBreakFoldRad) * clampedAlpha;
                float foldRad = (float)Math.Clamp(breakFold, 0.0, 0.85);
                Vector3 scaleVec = new((float)spec.BeamM, (float)(spec.FreeboardM + spec.DraftM), (float)spec.LengthM);
                Vector3 hingeDroop = -upAxis * (float)(spec.LengthM * 0.10 * Math.Sin(foldRad));
                Vector3 keelAxis = basis.Z.Normalized();
                float splitGap = (float)(spec.LengthM * (0.018 + 0.042 * Math.Sin(foldRad)));
                Vector3 bowPos = pos + hingeDroop - keelAxis * splitGap;
                Vector3 sternPos = pos + hingeDroop + keelAxis * splitGap;

                Basis bowBasis = (basis * Basis.FromEuler(new Vector3(foldRad, 0.0f, 0.0f))).ScaledLocal(scaleVec);
                Basis sternBasis = (basis * Basis.FromEuler(new Vector3(-foldRad, 0.0f, 0.0f))).ScaledLocal(scaleVec);
                Color breakData = new(factionTint, Math.Max(flood, 0.72f), Math.Max(fire, 0.45f), 1.0f);

                _brokenBowMesh.SetInstanceTransform(brokenCount, new Transform3D(bowBasis, bowPos));
                _brokenBowMesh.SetInstanceCustomData(brokenCount, breakData);
                _brokenSternMesh.SetInstanceTransform(brokenCount, new Transform3D(sternBasis, sternPos));
                _brokenSternMesh.SetInstanceCustomData(brokenCount, breakData);
                brokenCount++;
            }
            else
            {
                if (!string.IsNullOrEmpty(spec.ModelPath))
                {
                    ModelBatch? batch = GetOrCreateModelBatch(spec.ModelPath);
                    if (batch is not null && batch.Count < MaxActiveVessels)
                    {
                        var modelTransform = new Transform3D(basis, pos);
                        batch.MeshBatch.SetInstanceTransform(batch.Count, modelTransform);
                        batch.MeshBatch.SetInstanceCustomData(batch.Count, new Color(factionTint, flood, fire, 1.0f));
                        batch.Count++;
                        usedAuthoredModel = true;
                    }
                }

                if (!usedAuthoredModel)
                {
                    int classIdx = (int)spec.VesselClass;
                    int slot = _hullCounts[classIdx];
                    if (slot < MaxActiveVessels)
                    {
                        var scaledBasis = basis.ScaledLocal(new Vector3(
                            (float)spec.BeamM,
                            (float)(spec.FreeboardM + spec.DraftM),
                            (float)spec.LengthM));
                        var hullTransform = new Transform3D(scaledBasis, pos);
                        _hullMeshes[classIdx].SetInstanceTransform(slot, hullTransform);
                        _hullMeshes[classIdx].SetInstanceCustomData(slot, new Color(factionTint, flood, fire, 1.0f));
                        _hullCounts[classIdx] = slot + 1;
                    }
                }
            }

            // Embarked naval AAA turret placeholders when surfaced, intact, and not sunk/broken.
            int aaaCount = Math.Min(spec.DeckAaaMountIds.Length, 3);
            if (!usedAuthoredModel && !vessel.IsHullBroken && vessel.State != SubmarineState.Sunk
                && aaaCount > 0 && vessel.State != SubmarineState.Submerged && depthM < 2.0
                && vessel.Damage.DeckArmamentIntegrity01 > 0.05 && _turretMesh is not null)
            {
                for (int t = 0; t < aaaCount && turretCount < MaxActiveVessels * 3; t++)
                {
                    float zOff = (t - (aaaCount - 1) * 0.5f) * (float)(spec.LengthM * 0.22);
                    Vector3 turretLocal = new(0.0f, (float)spec.FreeboardM * 0.85f, zOff);
                    Vector3 turretWorld = pos + basis * turretLocal;
                    float turretScale = Math.Clamp((float)spec.BeamM * 0.22f, 1.0f, 3.2f);
                    var tBasis = basis.ScaledLocal(new Vector3(turretScale, turretScale, turretScale));
                    _turretMesh.SetInstanceTransform(turretCount++, new Transform3D(tBasis, turretWorld));
                }
            }

            // Analytical Kelvin V-wake quad rendered flush to curved water surface; suppressed when moored/stationary/sunk.
            WakeParams wake = vessel.Wake;
            bool movingWake = vessel.State != SubmarineState.Sunk && Math.Abs(vessel.SpeedMs) >= 0.25 && wake.Intensity01 > 0.01;
            if ((movingWake || (vessel.State != SubmarineState.Sunk && (wake.BallastVentFoam || wake.RisingBubbles)))
                && _wakeMesh is not null && wakeCount < MaxActiveVessels)
            {
                // Start UV.y=0 right behind the bow stem (-0.46 L) so the Kelvin V-wake stays crisp and lacy astern.
                float wakeLen = Math.Max((float)spec.LengthM * 2.2f, (float)wake.LengthM * 1.5f);
                float wakeWidth = (float)(spec.BeamM * 1.35 + wakeLen * 0.48);
                Basis wakeOrient = tangentBasis * Basis.FromEuler(new Vector3(0.0f, yawRad, 0.0f));
                Basis wakeBasis = wakeOrient.ScaledLocal(new Vector3(wakeWidth, 1.0f, wakeLen));
                Vector3 waterPos = pos + upAxis * (float)(vessel.WaterSurfaceM + 0.35 - renderElevM);
                float bowToCenter = wakeLen * 0.5f - (float)spec.LengthM * 0.46f;
                Vector3 wakeCenter = waterPos + wakeOrient.Z * bowToCenter;
                _wakeMesh.SetInstanceTransform(wakeCount, new Transform3D(wakeBasis, wakeCenter));
                _wakeMesh.SetInstanceCustomData(wakeCount, new Color(
                    (float)wake.Intensity01,
                    (float)Math.Clamp(wake.FroudeNumber, 0.0, 2.0) * 0.5f,
                    wake.BallastVentFoam ? 1.0f : 0.0f,
                    wake.RisingBubbles ? 1.0f : 0.0f));
                wakeCount++;
            }

            // Slowly spreading surface oil slick (dark sheen or burning patch) tangent to curved water surface.
            if (vessel.Damage.OilSlickActive && vessel.Damage.OilSlickRadiusM > 1.0
                && _oilMesh is not null && oilCount < MaxActiveVessels)
            {
                float diam = (float)vessel.Damage.OilSlickRadiusM * 2.0f;
                Basis oilBasis = tangentBasis.ScaledLocal(new Vector3(diam, 1.0f, diam));
                Vector3 oilPos = pos + upAxis * (float)(vessel.WaterSurfaceM + 0.04 - renderElevM);
                _oilMesh.SetInstanceTransform(oilCount, new Transform3D(oilBasis, oilPos));
                _oilMesh.SetInstanceCustomData(oilCount, new Color(
                    vessel.Damage.OilSlickIgnited ? 1.0f : 0.0f,
                    (float)Math.Clamp(vessel.Damage.OilSlickRadiusM / 140.0, 0.0, 1.0),
                    0.0f,
                    1.0f));
                oilCount++;
            }
        }

        for (int c = 0; c < ClassCount; c++)
        {
            _hullMeshes[c].VisibleInstanceCount = _hullCounts[c];
        }

        for (int m = 0; m < _activeModelBatches.Count; m++)
        {
            ModelBatch batch = _activeModelBatches[m];
            batch.MeshBatch.VisibleInstanceCount = batch.Count;
        }

        if (_brokenBowMesh is not null && _brokenBowNode is not null)
        {
            _brokenBowMesh.VisibleInstanceCount = brokenCount;
            _brokenBowNode.Visible = brokenCount > 0;
        }

        if (_brokenSternMesh is not null && _brokenSternNode is not null)
        {
            _brokenSternMesh.VisibleInstanceCount = brokenCount;
            _brokenSternNode.Visible = brokenCount > 0;
        }

        if (_turretMesh is not null)
        {
            _turretMesh.VisibleInstanceCount = turretCount;
        }

        if (_wakeMesh is not null)
        {
            _wakeMesh.VisibleInstanceCount = wakeCount;
        }

        if (_oilMesh is not null)
        {
            _oilMesh.VisibleInstanceCount = oilCount;
        }
    }

    /// <summary>
    /// Returns true only once a <c>Sunk</c> vessel's superstructure and upturned keel have dropped
    /// more than 1.0 m below <paramref name="waterSurfaceM"/>, keeping shallow-water grounded wrecks visible.
    /// </summary>
    internal static bool IsFullySubmerged(
        MaritimeVesselSpec spec, double renderElevM, double waterSurfaceM, double rollDeg, double pitchDeg)
    {
        double rollAbs = Math.Abs(rollDeg) * (Math.PI / 180.0);
        double pitchAbs = Math.Abs(pitchDeg) * (Math.PI / 180.0);
        double uprightReach = spec.FreeboardM + Math.Max(2.0, (spec.FreeboardM + spec.DraftM) * 0.55);
        double capsizedReach = spec.DraftM + spec.BeamM * 0.45;
        double cosR = Math.Cos(rollAbs);
        double sinR = Math.Sin(rollAbs);
        double verticalReach = Math.Max(
            uprightReach * Math.Max(0.0, cosR) + spec.BeamM * 0.5 * sinR,
            capsizedReach * Math.Max(0.0, -cosR) + spec.BeamM * 0.5 * sinR)
            + spec.LengthM * 0.35 * Math.Sin(pitchAbs);
        return renderElevM + verticalReach < waterSurfaceM - 1.0;
    }

    private ref VesselFxState GetOrCreateFxState(uint vesselId)
    {
        for (int i = 0; i < _fxStateCount; i++)
        {
            if (_fxStates[i].VesselId == vesselId) return ref _fxStates[i];
        }

        int slot = _fxStateCount < _fxStates.Length ? _fxStateCount++ : (int)(vesselId % (uint)_fxStates.Length);
        _fxStates[slot] = new VesselFxState { VesselId = vesselId };
        return ref _fxStates[slot];
    }

    private static ArrayMesh BuildBrokenHullHalfMesh(bool isBow)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        const float topY = 0.45f;
        const float botY = -0.45f;
        const float hw = 0.50f;
        if (isBow)
        {
            // Bow half spans z in [-0.50, 0.0] with jagged midships bulkhead fracture at z = 0.
            AddBox(st, new Vector3(0.0f, (topY + botY) * 0.5f, -0.14f), new Vector3(hw * 2.0f, topY - botY, 0.28f));
            AddBowWedge(st, hw, botY, topY, -0.28f, -0.50f);
            AddBox(st, new Vector3(0.0f, topY + 0.26f, -0.11f), new Vector3(0.56f, 0.52f, 0.18f));
            AddBox(st, new Vector3(-0.18f, topY + 0.06f, -0.02f), new Vector3(0.28f, 0.36f, 0.06f));
        }
        else
        {
            // Stern half spans z in [0.0, +0.50] with jagged midships bulkhead & aft deckhouse/funnel.
            AddBox(st, new Vector3(0.0f, (topY + botY) * 0.5f, 0.25f), new Vector3(hw * 2.0f, topY - botY, 0.50f));
            AddBox(st, new Vector3(0.0f, topY + 0.28f, 0.20f), new Vector3(0.62f, 0.56f, 0.22f));
            AddBox(st, new Vector3(0.0f, topY + 0.48f, 0.10f), new Vector3(0.22f, 0.42f, 0.14f));
            AddBox(st, new Vector3(0.16f, topY + 0.05f, 0.02f), new Vector3(0.30f, 0.34f, 0.06f));
        }
        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildProceduralHullMesh(VesselClass vc)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        bool isSub = vc == VesselClass.Submarine;
        bool isWideMerchant = vc is VesselClass.Merchant or VesselClass.InlandCraft;
        float topY = isSub ? 0.35f : 0.45f;
        float botY = -0.45f;
        float hw = isSub ? 0.38f : 0.50f;
        float bowZ = -0.50f;
        float shoulderZ = isWideMerchant ? -0.32f : -0.22f;
        float sternZ = 0.50f;

        // Low-poly original hull block + bow wedge + superstructure deckhouse (ADR-0015).
        AddBox(st, new Vector3(0.0f, (topY + botY) * 0.5f, (shoulderZ + sternZ) * 0.5f),
            new Vector3(hw * 2.0f, topY - botY, sternZ - shoulderZ));
        AddBowWedge(st, hw, botY, topY, shoulderZ, bowZ);

        if (isSub)
        {
            // Conning tower sail.
            AddBox(st, new Vector3(0.0f, topY + 0.22f, -0.04f), new Vector3(0.28f, 0.44f, 0.22f));
        }
        else if (vc is VesselClass.Combatant or VesselClass.PatrolEscort)
        {
            AddBox(st, new Vector3(0.0f, topY + 0.28f, -0.08f), new Vector3(0.55f, 0.56f, 0.24f));
            AddBox(st, new Vector3(0.0f, topY + 0.36f, 0.14f), new Vector3(0.24f, 0.48f, 0.14f));
        }
        else if (vc == VesselClass.Merchant)
        {
            AddBox(st, new Vector3(0.0f, topY + 0.30f, 0.16f), new Vector3(0.68f, 0.60f, 0.26f));
        }
        else
        {
            AddBox(st, new Vector3(0.0f, topY + 0.20f, 0.08f), new Vector3(0.52f, 0.40f, 0.24f));
        }

        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildProceduralTurretMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, 0.25f, 0.0f), new Vector3(0.8f, 0.5f, 0.9f));
        AddBox(st, new Vector3(0.0f, 0.32f, -0.85f), new Vector3(0.16f, 0.14f, 1.1f));
        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildProceduralWakeQuad()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        var p0 = new Vector3(-0.5f, 0.0f, -0.5f);
        var p1 = new Vector3(0.5f, 0.0f, -0.5f);
        var p2 = new Vector3(0.5f, 0.0f, 0.5f);
        var p3 = new Vector3(-0.5f, 0.0f, 0.5f);
        EmitTri(st, p0, p1, p2, new Vector2(0, 0), new Vector2(1, 0), new Vector2(1, 1));
        EmitTri(st, p0, p2, p3, new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 1));
        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildProceduralOilDisk()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        const int segs = 12;
        var center = Vector3.Zero;
        for (int i = 0; i < segs; i++)
        {
            double a0 = i * (Math.PI * 2.0 / segs);
            double a1 = (i + 1) * (Math.PI * 2.0 / segs);
            var p0 = new Vector3((float)Math.Cos(a0) * 0.5f, 0.0f, (float)Math.Sin(a0) * 0.5f);
            var p1 = new Vector3((float)Math.Cos(a1) * 0.5f, 0.0f, (float)Math.Sin(a1) * 0.5f);
            EmitTri(st, center, p1, p0, new Vector2(0.5f, 0.5f),
                new Vector2(0.5f + p1.X, 0.5f + p1.Z), new Vector2(0.5f + p0.X, 0.5f + p0.Z));
        }

        st.GenerateNormals();
        return st.Commit();
    }

    private static void AddBowWedge(SurfaceTool st, float hw, float botY, float topY, float shoulderZ, float bowZ)
    {
        var bl = new Vector3(-hw, botY, shoulderZ);
        var br = new Vector3(hw, botY, shoulderZ);
        var tl = new Vector3(-hw, topY, shoulderZ);
        var tr = new Vector3(hw, topY, shoulderZ);
        var bt = new Vector3(0.0f, botY, bowZ);
        var tt = new Vector3(0.0f, topY, bowZ);
        // Godot 4 Vulkan front faces are clockwise (inward cross product).
        EmitTri(st, tl, tt, tr, Vector2.Zero, Vector2.Down, Vector2.Right);
        EmitTri(st, bl, br, bt, Vector2.Zero, Vector2.Right, Vector2.Down);
        EmitQuad(st, bl, bt, tt, tl);
        EmitQuad(st, br, tr, tt, bt);
    }

    private static void AddBox(SurfaceTool st, Vector3 c, Vector3 s)
    {
        float hx = s.X * 0.5f, hy = s.Y * 0.5f, hz = s.Z * 0.5f;
        var p000 = c + new Vector3(-hx, -hy, -hz);
        var p100 = c + new Vector3(hx, -hy, -hz);
        var p110 = c + new Vector3(hx, hy, -hz);
        var p010 = c + new Vector3(-hx, hy, -hz);
        var p001 = c + new Vector3(-hx, -hy, hz);
        var p101 = c + new Vector3(hx, -hy, hz);
        var p111 = c + new Vector3(hx, hy, hz);
        var p011 = c + new Vector3(-hx, hy, hz);
        EmitQuad(st, p011, p010, p110, p111); // top (+Y)
        EmitQuad(st, p000, p001, p101, p100); // bottom (-Y)
        EmitQuad(st, p001, p011, p111, p101); // stern (+Z)
        EmitQuad(st, p100, p110, p010, p000); // bow (-Z)
        EmitQuad(st, p101, p111, p110, p100); // right (+X)
        EmitQuad(st, p000, p010, p011, p001); // left (-X)
    }

    private static void EmitQuad(SurfaceTool st, Vector3 a, Vector3 b, Vector3 c, Vector3 d)
    {
        EmitTri(st, a, b, c, Vector2.Zero, Vector2.Right, Vector2.One);
        EmitTri(st, a, c, d, Vector2.Zero, Vector2.One, Vector2.Down);
    }

    private static void EmitTri(
        SurfaceTool st, Vector3 a, Vector3 b, Vector3 c, Vector2 ua, Vector2 ub, Vector2 uc)
    {
        st.SetUV(ua);
        st.AddVertex(a);
        st.SetUV(ub);
        st.AddVertex(b);
        st.SetUV(uc);
        st.AddVertex(c);
    }

    private static ShaderMaterial CreateHullMaterial() => new()
    {
        Shader = new Shader
        {
            Code = """
shader_type spatial;
render_mode cull_back, depth_draw_opaque;
varying vec4 v_data;
varying vec3 v_nrm;
varying vec3 v_pos;
float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}
float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
        u.y);
}
void vertex() {
    v_data = INSTANCE_CUSTOM;
    v_nrm = NORMAL;
    v_pos = VERTEX;
}
void fragment() {
    vec3 axis_hull = vec3(0.24, 0.27, 0.30);
    vec3 allied_hull = vec3(0.28, 0.31, 0.33);
    vec3 neutral_hull = vec3(0.26, 0.22, 0.19);
    vec3 base_col = v_data.r < 0.35 ? axis_hull : (v_data.r < 0.75 ? allied_hull : neutral_hull);
    float deck = clamp(v_nrm.y, 0.0, 1.0);
    base_col = mix(base_col, base_col * 1.35 + vec3(0.05, 0.04, 0.03), deck * 0.55);
    vec2 p_macro = v_pos.xz * vec2(6.5, 11.0);
    float n_macro = vnoise(p_macro) * 0.65 + vnoise(p_macro * 2.4 + vec2(3.1, 7.3)) * 0.35;
    float n_flicker = vnoise(p_macro * 3.2 + vec2(TIME * 0.7, -TIME * 0.9));
    float mid_mask = exp(-pow(v_pos.z / 0.28, 2.0));
    float soot_patch = smoothstep(0.28, 0.78, n_macro * 0.72 + mid_mask * 0.35);
    float scorch = clamp((v_data.g * 0.45 + v_data.b * 0.72) * mix(0.24, 0.95, soot_patch), 0.0, 0.88);
    float burn_field = n_macro * 0.58 + n_flicker * 0.42;
    float burn_zone = smoothstep(0.46, 0.76, burn_field * (0.45 + 0.70 * mid_mask));
    float hot_core = smoothstep(0.68, 0.90, burn_field * (0.50 + 0.65 * mid_mask));
    float deck_fire = v_data.b * smoothstep(0.35, 0.9, deck) * burn_zone;
    vec3 ember_col = mix(vec3(0.75, 0.14, 0.02), vec3(1.85, 0.58, 0.09), hot_core);
    ALBEDO = mix(base_col, vec3(0.05, 0.045, 0.04), scorch);
    ROUGHNESS = mix(0.72, 0.92, scorch);
    METALLIC = mix(0.35, 0.08, scorch);
    EMISSION = ember_col * deck_fire * (0.65 + 0.35 * n_flicker);
}
""",
        },
    };

    private static StandardMaterial3D CreateTurretMaterial() => new()
    {
        AlbedoColor = new Color(0.16f, 0.17f, 0.18f),
        Roughness = 0.68f,
        Metallic = 0.55f,
    };

    private static ShaderMaterial CreateWakeMaterial() => new()
    {
        // Render after transparent water_plane.gdshader (RenderPriority = 0) so origin-distance sorting never hides wakes.
        RenderPriority = 2,
        Shader = new Shader
        {
            Code = """
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded;
varying vec4 v_wake;
void vertex() { v_wake = INSTANCE_CUSTOM; }
void fragment() {
    float x = abs(UV.x - 0.5) * 2.0;
    float y = clamp(UV.y, 0.0, 1.0);
    float strength = clamp(sqrt(max(v_wake.r, 0.0)) * 1.25, 0.0, 1.0);
    float scroll = y * 24.0 - TIME * (3.2 + v_wake.g * 3.8);
    float lacy = 0.62 + 0.38 * sin(scroll + x * 12.0) * (0.55 + 0.45 * cos(y * 17.0 - TIME * 2.3 + x * 19.0));
    float arm_center = 0.04 + y * 0.82;
    float arm_width = mix(0.048, 0.082, y);
    float arm = exp(-pow((x - arm_center) / arm_width, 2.0));
    float arm2 = exp(-pow((x - arm_center * 0.62) / (arm_width * 0.85), 2.0)) * 0.42;
    float prop_env = smoothstep(0.18, 0.34, y) * pow(max(1.0 - y, 1e-4), 0.65);
    float prop_core = exp(-pow(x / mix(0.075, 0.24, y), 2.0)) * prop_env;
    float bow_collar = exp(-pow((y - 0.08) / 0.14, 2.0)) * exp(-pow((x - 0.06) / 0.05, 2.0));
    float fade = smoothstep(0.0, 0.05, y) * smoothstep(1.0, 0.88, y) * pow(max(1.0 - y, 1e-4), 0.55);
    float foam = (arm * 0.80 + arm2 * 0.38 + prop_core * 0.74 + bow_collar * 0.68) * lacy * fade * strength;
    float vent_edge = smoothstep(0.0, 0.14, y) * smoothstep(1.0, 0.78, y) * smoothstep(1.0, 0.45, x);
    float vent_froth = 0.52 + 0.48 * sin(y * 38.0 - TIME * 4.5 + x * 18.0) * cos(y * 23.0 + TIME * 3.1 - x * 27.0);
    float vent = v_wake.b * exp(-pow((y - 0.26) * 8.5, 2.0)) * exp(-x * x * 42.0) * vent_edge * vent_froth;
    float bubbles = v_wake.a * exp(-pow((y - 0.22) * 7.5, 2.0)) * exp(-x * x * 50.0) * vent_edge * vent_froth;
    float alpha = clamp(foam + vent * 0.82 + bubbles * 0.62, 0.0, 0.76);
    ALBEDO = vec3(0.92, 0.95, 0.98);
    ALPHA = alpha;
}
""",
        },
    };

    /// <summary>
    /// Computes the local-tangent render frame at theatre-local ENU (<paramref name="eastM"/>,
    /// <paramref name="northM"/>, <paramref name="altM"/>) matching <c>AaaSiteRenderer.ComputeLocalFrame</c>.
    /// </summary>
    internal static void ComputeLocalFrame(
        GlobeRender? globe,
        double eastM, double northM, double altM,
        double originE, double originN, GlobeGeodesy.Frame? globeAnchor,
        out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis)
    {
        if (globe is not null && globeAnchor is { } anchor)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            pos = SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * altM));
            eastAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.East));
            northAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.North));
            upAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.Up));
            return;
        }

        pos = new Vector3((float)(eastM - originE), (float)altM, (float)(originN - northM));
        eastAxis = Vector3.Right;
        northAxis = Vector3.Forward;
        upAxis = Vector3.Up;
    }

    private void ComputeLocalFrame(
        double eastM, double northM, double altM,
        double originE, double originN, GlobeGeodesy.Frame? globeAnchor,
        out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis) =>
        ComputeLocalFrame(Globe, eastM, northM, altM, originE, originN, globeAnchor,
            out pos, out eastAxis, out northAxis, out upAxis);

    internal static Transform3D ComputeVesselWorldTransform(
        GlobeRender? globe,
        double eastM, double northM, double elevationM,
        double headingRad, double pitchDeg, double rollDeg,
        double originE, double originN)
    {
        GlobeGeodesy.Frame? anchor = globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        ComputeLocalFrame(globe, eastM, northM, elevationM, originE, originN, anchor,
            out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
        var tangentBasis = new Basis(eastAxis, upAxis, -northAxis);
        return new Transform3D(tangentBasis * ComputeVesselBasis(headingRad, pitchDeg, rollDeg), pos);
    }

    /// <summary>
    /// Computes vessel world rotation in Godot right-handed space (+X east/starboard, +Y up, -Z north/bow).
    /// Heading 0 faces North (-Z) with clockwise yaw (-Y). Positive <paramref name="pitchDeg"/> raises the
    /// bow (+X rotation tilts -Z toward +Y). Positive <paramref name="rollDeg"/> is starboard list
    /// (starboard +X drops toward -Y), which requires negative Z rotation (-rollRad) because RotZ(+theta)
    /// lifts +X upward (port list).
    /// </summary>
    internal static Basis ComputeVesselBasis(double headingRad, double pitchDeg, double rollDeg)
    {
        float yawRad = (float)(-headingRad);
        float pitchRad = (float)(pitchDeg * (Math.PI / 180.0));
        float rollRad = (float)(rollDeg * (Math.PI / 180.0));
        return Basis.FromEuler(new Vector3(pitchRad, yawRad, -rollRad));
    }

    private static ShaderMaterial CreateOilMaterial() => new()
    {
        // Render after transparent water_plane.gdshader (RenderPriority = 0) and below wakes (RenderPriority = 2).
        RenderPriority = 1,
        Shader = new Shader
        {
            Code = """
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded;
varying vec4 v_oil;
void vertex() { v_oil = INSTANCE_CUSTOM; }
void fragment() {
    vec2 p = UV - vec2(0.5);
    float r = length(p) * 2.0;
    float edge = clamp(1.0 - smoothstep(0.55, 1.0, r), 0.0, 1.0);
    vec3 oil_col = vec3(0.03, 0.035, 0.045);
    vec3 fire_col = vec3(1.4, 0.45, 0.08);
    float core = v_oil.r * clamp(1.0 - r * 1.4, 0.0, 1.0);
    ALBEDO = mix(oil_col, fire_col, core);
    ALPHA = edge * (0.48 + core * 0.35);
}
""",
        },
    };
}
