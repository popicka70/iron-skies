using System;
using System.Collections.Generic;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Data-driven regional architectural kit parameters (ADR-0043 / Spec 0078).
/// Engine-free pure struct loaded from <c>game/assets/structures/kits/*.json</c>
/// and referenced by each regional palette's <c>"kit"</c> field.
/// </summary>
public struct BuildingKitProfile
{
    public string Id { get; set; }
    public float EaveOverhangM { get; set; }
    public float ParapetHeightM { get; set; }
    public float ChimneyChance { get; set; }
    public float ChimneySpacingM { get; set; }
    public float ChimneyHeightM { get; set; }
    public float ChimneyWidthM { get; set; }
    public float DormerChance { get; set; }
    public float DormerSpacingM { get; set; }
    public float PartyWallChance { get; set; }
    public float PartyWallHeightM { get; set; }
    public float MonitorChance { get; set; }
    public float TerraceCoherence { get; set; }
    public float GroundFloorHeightM { get; set; }
    public float ShopfrontChance { get; set; }
    public float CorniceStrength { get; set; }
    public float ShutterChance { get; set; }
    public float AtticWindowChance { get; set; }
    public float ExtrudedPitchedChance { get; set; }
    public float GlassReflectivity { get; set; }
    public float ResidentialFlatKeepRatio { get; set; }
    public string DefaultPitchedRoof { get; set; }
    public float DefaultPitchDeg { get; set; }

    public static BuildingKitProfile Default => new()
    {
        Id = "default",
        EaveOverhangM = 0.34f,
        ParapetHeightM = 0.52f,
        ChimneyChance = 0.72f,
        ChimneySpacingM = 10.0f,
        ChimneyHeightM = 1.65f,
        ChimneyWidthM = 0.85f,
        DormerChance = 0.32f,
        DormerSpacingM = 4.6f,
        PartyWallChance = 0.45f,
        PartyWallHeightM = 0.40f,
        MonitorChance = 0.68f,
        TerraceCoherence = 0.78f,
        GroundFloorHeightM = 3.3f,
        ShopfrontChance = 0.42f,
        CorniceStrength = 0.60f,
        ShutterChance = 0.25f,
        AtticWindowChance = 0.50f,
        ExtrudedPitchedChance = 0.85f,
        GlassReflectivity = 0.85f,
        ResidentialFlatKeepRatio = 0.06f,
        DefaultPitchedRoof = "hip",
        DefaultPitchDeg = 38.0f,
    };

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    public static BuildingKitProfile ParseJson(string json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            return Default;
        }

        BuildingKitProfile parsed = JsonSerializer.Deserialize<BuildingKitProfile>(json, JsonOptions);
        return Sanitize(in parsed);
    }

    public static BuildingKitProfile Sanitize(in BuildingKitProfile p)
    {
        BuildingKitProfile d = Default;
        return new BuildingKitProfile
        {
            Id = string.IsNullOrWhiteSpace(p.Id) ? d.Id : p.Id,
            EaveOverhangM = p.EaveOverhangM > 0.0f ? System.Math.Clamp(p.EaveOverhangM, 0.05f, 0.70f) : d.EaveOverhangM,
            ParapetHeightM = p.ParapetHeightM > 0.0f ? System.Math.Clamp(p.ParapetHeightM, 0.15f, 1.20f) : d.ParapetHeightM,
            ChimneyChance = System.Math.Clamp(p.ChimneyChance, 0.0f, 1.0f),
            ChimneySpacingM = p.ChimneySpacingM > 1.0f ? System.Math.Clamp(p.ChimneySpacingM, 5.0f, 30.0f) : d.ChimneySpacingM,
            ChimneyHeightM = p.ChimneyHeightM > 0.2f ? System.Math.Clamp(p.ChimneyHeightM, 0.6f, 3.0f) : d.ChimneyHeightM,
            ChimneyWidthM = p.ChimneyWidthM > 0.2f ? System.Math.Clamp(p.ChimneyWidthM, 0.45f, 1.5f) : d.ChimneyWidthM,
            DormerChance = System.Math.Clamp(p.DormerChance, 0.0f, 1.0f),
            DormerSpacingM = p.DormerSpacingM > 1.0f ? System.Math.Clamp(p.DormerSpacingM, 2.8f, 12.0f) : d.DormerSpacingM,
            PartyWallChance = System.Math.Clamp(p.PartyWallChance, 0.0f, 1.0f),
            PartyWallHeightM = p.PartyWallHeightM > 0.05f ? System.Math.Clamp(p.PartyWallHeightM, 0.15f, 0.90f) : d.PartyWallHeightM,
            MonitorChance = System.Math.Clamp(p.MonitorChance, 0.0f, 1.0f),
            TerraceCoherence = System.Math.Clamp(p.TerraceCoherence, 0.0f, 1.0f),
            GroundFloorHeightM = p.GroundFloorHeightM > 1.0f ? System.Math.Clamp(p.GroundFloorHeightM, 2.4f, 5.0f) : d.GroundFloorHeightM,
            ShopfrontChance = System.Math.Clamp(p.ShopfrontChance, 0.0f, 1.0f),
            CorniceStrength = System.Math.Clamp(p.CorniceStrength, 0.0f, 1.0f),
            ShutterChance = System.Math.Clamp(p.ShutterChance, 0.0f, 1.0f),
            AtticWindowChance = System.Math.Clamp(p.AtticWindowChance, 0.0f, 1.0f),
            ExtrudedPitchedChance = System.Math.Clamp(p.ExtrudedPitchedChance, 0.0f, 1.0f),
            GlassReflectivity = p.GlassReflectivity > 0.0f ? System.Math.Clamp(p.GlassReflectivity, 0.2f, 1.0f) : d.GlassReflectivity,
            ResidentialFlatKeepRatio = p.ResidentialFlatKeepRatio > 0.0f
                ? System.Math.Clamp(p.ResidentialFlatKeepRatio, 0.0f, 1.0f)
                : d.ResidentialFlatKeepRatio,
            DefaultPitchedRoof = string.IsNullOrWhiteSpace(p.DefaultPitchedRoof)
                ? d.DefaultPitchedRoof
                : p.DefaultPitchedRoof.Trim().ToLowerInvariant(),
            DefaultPitchDeg = p.DefaultPitchDeg > 5.0f
                ? System.Math.Clamp(p.DefaultPitchDeg, 14.0f, 60.0f)
                : d.DefaultPitchDeg,
        };
    }

    public readonly bool IsNorthAfrica =>
        string.Equals(Id, "north_africa", StringComparison.OrdinalIgnoreCase);

    public readonly StructureCell.Roof ResolveDefaultPitchedRoof() => DefaultPitchedRoof switch
    {
        "gable" => StructureCell.Roof.Gable,
        "mansard" => StructureCell.Roof.Mansard,
        "half_hip" => StructureCell.Roof.HalfHip,
        "flat" => StructureCell.Roof.Flat,
        _ => StructureCell.Roof.Hip,
    };
}

/// <summary>
/// Deterministic runtime roof enrichment on decoded 2 km cells (zero ISST v2 / .pck rebuilds).
/// Upgrades excessive flat roofs on European residential/townhouse/apartment records to
/// historically authentic regional pitched forms while keeping industrial/fort/shed and
/// North African flat roofs intact.
/// </summary>
public static class BuildingRoofEnricher
{
    private const byte ArchHouse = 0;
    private const byte ArchTownhouse = 1;
    private const byte ArchApartment = 2;
    private const byte ArchFarmhouse = 3;
    private const byte ArchChateau = 12;
    private const byte ArchManor = 13;

    public static void EnrichRecordRoofs(Span<StructureCell.Record> records, in BuildingKitProfile kit)
    {
        if (records.Length == 0 || kit.IsNorthAfrica || kit.ResidentialFlatKeepRatio >= 0.85f)
        {
            return;
        }

        StructureCell.Roof primary = kit.ResolveDefaultPitchedRoof();
        if (primary == StructureCell.Roof.Flat)
        {
            return;
        }

        float basePitch = kit.DefaultPitchDeg > 5.0f ? kit.DefaultPitchDeg : 38.0f;

        for (int i = 0; i < records.Length; i++)
        {
            ref StructureCell.Record r = ref records[i];
            if (r.Roof != StructureCell.Roof.Flat)
            {
                continue;
            }

            bool residential = r.Archetype is ArchHouse or ArchTownhouse or ArchApartment
                or ArchFarmhouse or ArchChateau or ArchManor;
            if (!residential || r.Width > 28.0f || r.Width < 3.2f || r.Length < 4.0f || r.Eave < 2.8f)
            {
                continue;
            }

            // Key off footprint ID (Id >> 3) so multi-part OBB siblings receive identical roofs.
            ulong fpId = r.Id >> 3;
            if (BuildingRoofFurniturePlanner.Hash01(fpId, 211) < kit.ResidentialFlatKeepRatio)
            {
                continue;
            }

            float shapeRoll = BuildingRoofFurniturePlanner.Hash01(fpId, 223);
            StructureCell.Roof chosen;
            if (r.Width > 16.0f)
            {
                // Wide urban apartment blocks look far cleaner under Hip or Mansard than a huge gable.
                chosen = primary == StructureCell.Roof.Mansard
                    ? (shapeRoll < 0.72f ? StructureCell.Roof.Mansard : StructureCell.Roof.Hip)
                    : (shapeRoll < 0.78f ? StructureCell.Roof.Hip : StructureCell.Roof.Mansard);
            }
            else if (primary == StructureCell.Roof.Mansard)
            {
                chosen = shapeRoll < 0.68f ? StructureCell.Roof.Mansard
                    : shapeRoll < 0.90f ? StructureCell.Roof.Hip
                    : StructureCell.Roof.Gable;
            }
            else if (primary == StructureCell.Roof.Gable)
            {
                chosen = shapeRoll < 0.52f ? StructureCell.Roof.Gable
                    : shapeRoll < 0.86f ? StructureCell.Roof.Hip
                    : StructureCell.Roof.Mansard;
            }
            else
            {
                chosen = shapeRoll < 0.56f ? StructureCell.Roof.Hip
                    : shapeRoll < 0.88f ? StructureCell.Roof.Gable
                    : StructureCell.Roof.Mansard;
            }

            float pitchJitter = (BuildingRoofFurniturePlanner.Hash01(fpId, 227) - 0.5f) * 8.0f;
            float pitch = chosen == StructureCell.Roof.Mansard
                ? System.Math.Clamp(MathF.Max(basePitch, 42.0f) + pitchJitter * 0.5f, 40.0f, 54.0f)
                : System.Math.Clamp(basePitch + pitchJitter, 18.0f, 52.0f);

            r.Roof = chosen;
            r.Pitch = (byte)MathF.Round(pitch);
        }
    }
}

public enum RoofFurnitureKind : byte
{
    Chimney = 0,
    Dormer = 1,
    PartyWall = 2,
    RoofMonitor = 3,
}

/// <summary>
/// One metric rooftop feature placed deterministically for L0a near cells (&lt;= 1.6 km).
/// </summary>
public struct RoofFurniturePlacement
{
    public RoofFurnitureKind Kind;
    public int ParentIndex;      // Record index (or Extruded index if IsExtruded)
    public bool IsExtruded;
    public float EastM;          // cell-relative metres
    public float NorthM;         // cell-relative metres
    public float BaseAboveEaveM; // metres above parent building eave (top of wall)
    public float YawRad;         // radians, long axis from east, CCW
    public float LengthM;
    public float WidthM;
    public float HeightM;
    public byte Archetype;
    public byte Variant;
    public ulong SeedId;
}

/// <summary>
/// Deterministic engine-free planner for metric L0a rooftop silhouettes (chimneys, dormers,
/// terrace party walls, and industrial roof monitors). Never places street-level micro-detail.
/// </summary>
public static class BuildingRoofFurniturePlanner
{
    public const int KindCount = 4;

    // Archetype indices matching StructureCell.Archetypes.
    private const byte ArchHouse = 0;
    private const byte ArchTownhouse = 1;
    private const byte ArchApartment = 2;
    private const byte ArchFarmhouse = 3;
    private const byte ArchBarn = 4;
    private const byte ArchShed = 5;
    private const byte ArchChateau = 12;
    private const byte ArchManor = 13;
    private const byte ArchIndustrial = 15;
    private const byte ArchHangar = 16;
    private const byte ArchStation = 17;

    /// <summary>
    /// Computes deterministic roof height matching <c>StructureKit.RoofHeight</c> in engine-free code.
    /// </summary>
    public static float ComputeRoofHeight(StructureCell.Roof roof, float length, float width, float pitchDegrees)
    {
        float tan = MathF.Tan(System.Math.Clamp(pitchDegrees, 0.0f, 80.0f) * (MathF.PI / 180.0f));
        return roof switch
        {
            StructureCell.Roof.Flat => 0.0f,
            StructureCell.Roof.Gable or StructureCell.Roof.Hip or StructureCell.Roof.HalfHip =>
                MathF.Min(width * 0.5f * tan, MathF.Min(width * 0.9f, 14.0f)),
            StructureCell.Roof.Mansard => MathF.Min(width * 0.5f * tan * 0.85f, 9.0f),
            StructureCell.Roof.Pyramid => MathF.Min(MathF.Min(length, width) * 0.5f * tan, 12.0f),
            StructureCell.Roof.Spire => System.Math.Clamp(MathF.Max(length, width) * 2.4f, 6.0f, 60.0f),
            StructureCell.Roof.Shed => MathF.Min(width * tan, width * 0.4f),
            StructureCell.Roof.Sawtooth => MathF.Min(length * 0.25f * tan, 4.0f),
            StructureCell.Roof.Barrel => MathF.Min(width * 0.32f, 14.0f),
            _ => 0.0f,
        };
    }

    public static void PlanForRecord(
        int recordIndex,
        in StructureCell.Record record,
        in RecordClusterInfo cluster,
        in BuildingKitProfile kit,
        List<RoofFurniturePlacement> output)
    {
        if (record.Length < 4.5f || record.Width < 3.5f || record.Eave < 2.8f)
        {
            return;
        }

        if (record.Roof is StructureCell.Roof.Spire or StructureCell.Roof.Pyramid)
        {
            return;
        }

        byte arch = record.Archetype;
        byte variant = cluster.CanonicalVariant;
        float roofH = ComputeRoofHeight(record.Roof, record.Length, record.Width, record.Pitch);
        float cos = MathF.Cos(record.Yaw);
        float sin = MathF.Sin(record.Yaw);

        bool isResidential = arch is ArchHouse or ArchTownhouse or ArchApartment or ArchFarmhouse or ArchChateau or ArchManor;
        bool isIndustrial = arch is ArchIndustrial or ArchHangar or ArchStation;

        // 1. Industrial / large flat-roof monitors & skylight bays.
        if ((isIndustrial || record.Roof == StructureCell.Roof.Flat)
            && record.Roof is StructureCell.Roof.Flat or StructureCell.Roof.Shed or StructureCell.Roof.Gable
            && record.Length >= 13.0f && record.Width >= 8.5f)
        {
            float roll = Hash01(record.Id, 11);
            if (roll < kit.MonitorChance)
            {
                bool flatDeck = record.Roof == StructureCell.Roof.Flat;
                int count = System.Math.Clamp((int)MathF.Floor(record.Length / 15.0f), 1, 3);
                float spanLen = System.Math.Clamp(record.Length * 0.62f / count, 4.0f, 14.0f);
                float monW = System.Math.Clamp(record.Width * 0.30f, 2.2f, 5.2f);
                float monH = flatDeck ? 1.55f : 1.15f;
                float baseAbove = flatDeck ? 0.08f : MathF.Max(roofH - 0.55f, 0.2f);
                for (int i = 0; i < count; i++)
                {
                    float t = count == 1 ? 0.0f : (-0.30f + 0.60f * (i / (float)(count - 1)));
                    float localX = t * record.Length;
                    output.Add(new RoofFurniturePlacement
                    {
                        Kind = RoofFurnitureKind.RoofMonitor,
                        ParentIndex = recordIndex,
                        IsExtruded = false,
                        EastM = record.East + localX * cos,
                        NorthM = record.North + localX * sin,
                        BaseAboveEaveM = baseAbove,
                        YawRad = record.Yaw,
                        LengthM = spanLen,
                        WidthM = monW,
                        HeightM = monH,
                        Archetype = arch,
                        Variant = variant,
                        SeedId = record.Id ^ ((ulong)(i + 1) * 0x517CC1B7UL),
                    });
                }
            }
        }

        if (!isResidential)
        {
            return;
        }

        // 2. Chimneys along ridge/party-wall lines (never stretched by building scale).
        bool pitched = record.Roof is StructureCell.Roof.Gable or StructureCell.Roof.Hip
            or StructureCell.Roof.HalfHip or StructureCell.Roof.Mansard;
        if (pitched || record.Roof == StructureCell.Roof.Flat)
        {
            float chimRoll = Hash01(record.Id, 23);
            if (chimRoll < kit.ChimneyChance)
            {
                int count = System.Math.Clamp((int)MathF.Round(record.Length / MathF.Max(kit.ChimneySpacingM, 6.0f)), 1, 4);
                // Keep hipped/mansard chimneys clear of the sloped hip ends.
                float endMargin = record.Roof is StructureCell.Roof.Hip or StructureCell.Roof.Mansard
                    ? MathF.Min(record.Width * 0.42f, record.Length * 0.32f)
                    : MathF.Min(1.6f, record.Length * 0.22f);
                float usableLen = MathF.Max(0.0f, record.Length - 2.0f * endMargin);
                float lateralSign = Hash01(record.Id, 29) < 0.5f ? -1.0f : 1.0f;
                float lateralOffset = record.Roof == StructureCell.Roof.Flat
                    ? lateralSign * record.Width * 0.30f
                    : lateralSign * MathF.Min(record.Width * 0.14f, 1.1f);

                for (int i = 0; i < count; i++)
                {
                    float frac = count == 1
                        ? (Hash01(record.Id, 31) - 0.5f) * 0.45f
                        : (-0.5f + i / (float)(count - 1));
                    float localX = frac * usableLen;
                    float localZ = lateralOffset;
                    float cw = kit.ChimneyWidthM * (0.85f + 0.30f * Hash01(record.Id, 41 + i));
                    float cl = cw * (cluster.IsTerraceMember ? 1.45f : 1.15f);
                    // Seat base deep enough into the slope to avoid floating, top clears ridge cleanly.
                    float slopeDrop = record.Roof == StructureCell.Roof.Flat
                        ? 0.0f
                        : MathF.Min(MathF.Abs(localZ) / MathF.Max(record.Width * 0.5f, 0.5f), 0.7f) * roofH;
                    float seatBase = MathF.Max(0.0f, roofH - slopeDrop - 0.55f);
                    float targetTop = roofH + kit.ChimneyHeightM * (0.72f + 0.42f * Hash01(record.Id, 53 + i));
                    float ch = System.Math.Clamp(targetTop - seatBase, 0.9f, 3.8f);

                    output.Add(new RoofFurniturePlacement
                    {
                        Kind = RoofFurnitureKind.Chimney,
                        ParentIndex = recordIndex,
                        IsExtruded = false,
                        EastM = record.East + localX * cos - localZ * sin,
                        NorthM = record.North + localX * sin + localZ * cos,
                        BaseAboveEaveM = seatBase,
                        YawRad = record.Yaw,
                        LengthM = cl,
                        WidthM = cw,
                        HeightM = ch,
                        Archetype = arch,
                        Variant = variant,
                        SeedId = record.Id ^ ((ulong)(i + 17) * 0x9E3779B9UL),
                    });
                }
            }
        }

        // 3. Dormers on mansard and steep urban gable/hip roofs (Paris, Caen, Prague, Munich).
        bool dormerEligible = (record.Roof == StructureCell.Roof.Mansard && roofH >= 1.6f)
            || (record.Roof is StructureCell.Roof.Gable or StructureCell.Roof.Hip or StructureCell.Roof.HalfHip
                && record.Pitch >= 32 && roofH >= 2.0f);
        if (dormerEligible && record.Length >= 7.5f && record.Width >= 5.2f && record.Eave >= 4.6f)
        {
            float dormerRoll = Hash01(record.Id, 67);
            float chance = record.Roof == StructureCell.Roof.Mansard
                ? MathF.Min(1.0f, kit.DormerChance * 1.35f)
                : kit.DormerChance * 0.70f;
            if (dormerRoll < chance)
            {
                float insetEnd = record.Roof == StructureCell.Roof.Gable ? 1.8f : MathF.Min(record.Width * 0.48f, record.Length * 0.34f);
                float usable = record.Length - 2.0f * insetEnd;
                if (usable >= 2.2f)
                {
                    int perSide = System.Math.Clamp((int)MathF.Floor(usable / kit.DormerSpacingM) + 1, 1, 5);
                    float dormW = 1.45f;
                    float dormD = 1.65f;
                    float dormH = System.Math.Clamp(roofH * 0.44f, 1.15f, 1.85f);
                    float slopeFrac = record.Roof == StructureCell.Roof.Mansard ? 0.34f : 0.30f;
                    float zDist = record.Width * 0.5f * (1.0f - slopeFrac);
                    float baseAbove = roofH * (record.Roof == StructureCell.Roof.Mansard ? 0.14f : 0.22f);

                    for (int side = -1; side <= 1; side += 2)
                    {
                        float localZ = side * zDist;
                        // Dormer faces outward along +Z (side > 0) or -Z (side < 0).
                        float dormYaw = record.Yaw + (side > 0 ? 0.0f : MathF.PI);
                        for (int i = 0; i < perSide; i++)
                        {
                            float frac = perSide == 1 ? 0.0f : (-0.5f + i / (float)(perSide - 1));
                            float localX = frac * usable;
                            output.Add(new RoofFurniturePlacement
                            {
                                Kind = RoofFurnitureKind.Dormer,
                                ParentIndex = recordIndex,
                                IsExtruded = false,
                                EastM = record.East + localX * cos - localZ * sin,
                                NorthM = record.North + localX * sin + localZ * cos,
                                BaseAboveEaveM = baseAbove,
                                YawRad = dormYaw,
                                LengthM = dormW,
                                WidthM = dormD,
                                HeightM = dormH,
                                Archetype = arch,
                                Variant = variant,
                                SeedId = record.Id ^ ((ulong)((side + 2) * 31 + i) * 0xBF58476DUL),
                            });
                        }
                    }
                }
            }
        }

        // 4. Raised brick/stone party-wall parapets between terraced neighbours or long terrace bays.
        if (record.Roof is StructureCell.Roof.Gable or StructureCell.Roof.Mansard
            && roofH >= 1.2f && kit.PartyWallChance > 0.01f)
        {
            bool emitEnds = cluster.HasLeftNeighbor || cluster.HasRightNeighbor;
            bool longTerraceBar = arch is ArchTownhouse or ArchApartment && record.Length >= 16.0f && record.Width <= 13.0f;
            if ((emitEnds || longTerraceBar) && Hash01(record.Id, 83) < kit.PartyWallChance)
            {
                float wallThickness = 0.42f;
                float wallSpan = record.Width * 0.96f;
                float wallH = roofH + kit.PartyWallHeightM;

                if (cluster.HasRightNeighbor)
                {
                    float localX = record.Length * 0.5f;
                    output.Add(new RoofFurniturePlacement
                    {
                        Kind = RoofFurnitureKind.PartyWall,
                        ParentIndex = recordIndex,
                        IsExtruded = false,
                        EastM = record.East + localX * cos,
                        NorthM = record.North + localX * sin,
                        BaseAboveEaveM = -0.05f,
                        YawRad = record.Yaw,
                        LengthM = wallThickness,
                        WidthM = wallSpan,
                        HeightM = wallH,
                        Archetype = arch,
                        Variant = variant,
                        SeedId = record.Id ^ 0xA5A5A5A5UL,
                    });
                }

                if (longTerraceBar)
                {
                    int dividers = System.Math.Clamp((int)MathF.Floor(record.Length / 7.5f) - 1, 1, 4);
                    for (int i = 1; i <= dividers; i++)
                    {
                        float localX = (-0.5f + i / (float)(dividers + 1)) * record.Length;
                        output.Add(new RoofFurniturePlacement
                        {
                            Kind = RoofFurnitureKind.PartyWall,
                            ParentIndex = recordIndex,
                            IsExtruded = false,
                            EastM = record.East + localX * cos,
                            NorthM = record.North + localX * sin,
                            BaseAboveEaveM = -0.05f,
                            YawRad = record.Yaw,
                            LengthM = wallThickness,
                            WidthM = wallSpan,
                            HeightM = wallH,
                            Archetype = arch,
                            Variant = variant,
                            SeedId = record.Id ^ ((ulong)i * 0xD6E8FEB8UL),
                        });
                    }
                }
            }
        }
    }

    public static void PlanForExtrudedMesh(
        int meshIndex,
        StructureCell.Mesh mesh,
        in BuildingKitProfile kit,
        List<RoofFurniturePlacement> output)
    {
        if (mesh.Points.Length < 6 || mesh.RingSizes.Length == 0 || mesh.Eave < 3.0f)
        {
            return;
        }

        if (ExtrudedRoofBuilder.ShouldUsePitchedRoof(mesh, in kit))
        {
            PlanChimneysForPitchedExtrudedMesh(meshIndex, mesh, in kit, output);
            return;
        }

        int outer = System.Math.Min(mesh.RingSizes[0], mesh.Points.Length / 2);
        if (outer < 3)
        {
            return;
        }

        // Compute principal axis via covariance of outer ring vertices (fast O(outer)).
        double meanE = 0.0, meanN = 0.0;
        for (int i = 0; i < outer; i++)
        {
            meanE += mesh.Points[i * 2];
            meanN += mesh.Points[i * 2 + 1];
        }
        meanE /= outer;
        meanN /= outer;

        double sxx = 0.0, syy = 0.0, sxy = 0.0;
        for (int i = 0; i < outer; i++)
        {
            double dx = mesh.Points[i * 2] - meanE;
            double dy = mesh.Points[i * 2 + 1] - meanN;
            sxx += dx * dx;
            syy += dy * dy;
            sxy += dx * dy;
        }
        float yaw = 0.5f * MathF.Atan2((float)(2.0 * sxy), (float)(sxx - syy));
        float cos = MathF.Cos(yaw);
        float sin = MathF.Sin(yaw);

        float minU = float.MaxValue, maxU = float.MinValue;
        float minV = float.MaxValue, maxV = float.MinValue;
        for (int i = 0; i < outer; i++)
        {
            float dx = (float)(mesh.Points[i * 2] - meanE);
            float dy = (float)(mesh.Points[i * 2 + 1] - meanN);
            float u = dx * cos + dy * sin;
            float v = -dx * sin + dy * cos;
            if (u < minU) minU = u;
            if (u > maxU) maxU = u;
            if (v < minV) minV = v;
            if (v > maxV) maxV = v;
        }

        float obbLen = maxU - minU;
        float obbWid = maxV - minV;
        if (obbLen < 16.0f || obbWid < 10.0f)
        {
            return;
        }

        if (Hash01(mesh.Id, 173) >= System.Math.Max(kit.MonitorChance, 0.72f))
        {
            return;
        }

        // Skip placing on courtyard rings where the centroid sits inside a hole.
        if (mesh.RingSizes.Length > 1)
        {
            return;
        }

        int count = System.Math.Clamp((int)MathF.Floor(obbLen / 18.0f), 1, 3);
        float monLen = System.Math.Clamp(obbLen * 0.56f / count, 5.0f, 16.0f);
        float monWid = System.Math.Clamp(obbWid * 0.28f, 2.8f, 6.0f);
        float cU = 0.5f * (minU + maxU);
        float cV = 0.5f * (minV + maxV);

        for (int i = 0; i < count; i++)
        {
            float t = count == 1 ? 0.0f : (-0.28f + 0.56f * (i / (float)(count - 1)));
            float u = cU + t * obbLen;
            float v = cV;
            output.Add(new RoofFurniturePlacement
            {
                Kind = RoofFurnitureKind.RoofMonitor,
                ParentIndex = meshIndex,
                IsExtruded = true,
                EastM = (float)meanE + u * cos - v * sin,
                NorthM = (float)meanN + u * sin + v * cos,
                BaseAboveEaveM = 0.08f,
                YawRad = yaw,
                LengthM = monLen,
                WidthM = monWid,
                HeightM = 1.65f,
                Archetype = mesh.Archetype,
                Variant = mesh.Variant,
                SeedId = mesh.Id ^ ((ulong)(i + 71) * 0x517CC1B7UL),
            });
        }
    }

    private static void PlanChimneysForPitchedExtrudedMesh(
        int meshIndex,
        StructureCell.Mesh mesh,
        in BuildingKitProfile kit,
        List<RoofFurniturePlacement> output)
    {
        if (kit.ChimneyChance < 0.15f || mesh.Eave < 4.0f)
        {
            return;
        }

        if (Hash01(mesh.Id, 181) >= kit.ChimneyChance)
        {
            return;
        }

        int totalPts = mesh.Points.Length / 2;
        int outer = System.Math.Min(mesh.RingSizes[0], totalPts);
        if (outer < 3)
        {
            return;
        }

        double signed2 = 0.0;
        for (int i = 0; i < outer; i++)
        {
            int a = i * 2;
            int b = ((i + 1) % outer) * 2;
            signed2 += (double)mesh.Points[a] * mesh.Points[b + 1]
                - (double)mesh.Points[b] * mesh.Points[a + 1];
        }
        if (System.Math.Abs(signed2) < 25.0)
        {
            return;
        }

        float inwardSign = signed2 > 0.0 ? 1.0f : -1.0f;
        float pitchDeg = kit.DefaultPitchDeg > 5.0f ? kit.DefaultPitchDeg : 38.0f;
        float pitchTan = MathF.Tan(System.Math.Clamp(pitchDeg, 18.0f, 52.0f) * (MathF.PI / 180.0f));
        float stepIn = 3.2f;
        int emitted = 0;
        const int maxChimneys = 3;

        for (int i = 0; i < outer && emitted < maxChimneys; i++)
        {
            int a = i * 2;
            int b = ((i + 1) % outer) * 2;
            float ax = mesh.Points[a], ay = mesh.Points[a + 1];
            float bx = mesh.Points[b], by = mesh.Points[b + 1];
            float dx = bx - ax, dy = by - ay;
            float edgeLen = MathF.Sqrt(dx * dx + dy * dy);
            if (edgeLen < 11.0f)
            {
                continue;
            }

            if (Hash01(mesh.Id, 193 + i) > 0.58f)
            {
                continue;
            }

            // Step inward from edge midpoint along inward normal to land near wing ridge.
            float nx = (-dy / edgeLen) * inwardSign;
            float ny = (dx / edgeLen) * inwardSign;
            float t = 0.35f + 0.30f * Hash01(mesh.Id, 201 + i);
            float cx = ax + dx * t + nx * stepIn;
            float cy = ay + dy * t + ny * stepIn;

            if (!IsPointInsideMeshFootprint(mesh, totalPts, cx, cy))
            {
                continue;
            }

            float cw = kit.ChimneyWidthM * (0.90f + 0.25f * Hash01(mesh.Id, 207 + i));
            float cl = cw * 1.35f;
            float ridgeH = System.Math.Clamp(stepIn * pitchTan, 1.0f, 4.2f);
            float seatBase = MathF.Max(0.25f, ridgeH - 0.85f);
            float ch = System.Math.Clamp(kit.ChimneyHeightM + 0.75f, 1.4f, 3.4f);
            output.Add(new RoofFurniturePlacement
            {
                Kind = RoofFurnitureKind.Chimney,
                ParentIndex = meshIndex,
                IsExtruded = true,
                EastM = cx,
                NorthM = cy,
                BaseAboveEaveM = seatBase,
                YawRad = MathF.Atan2(dy, dx),
                LengthM = cl,
                WidthM = cw,
                HeightM = ch,
                Archetype = mesh.Archetype,
                Variant = mesh.Variant,
                SeedId = mesh.Id ^ ((ulong)(i + 113) * 0x9E3779B9UL),
            });
            emitted++;
        }
    }

    private static bool IsPointInsideMeshFootprint(StructureCell.Mesh mesh, int totalPts, float px, float py)
    {
        int ringStart = 0;
        for (int r = 0; r < mesh.RingSizes.Length; r++)
        {
            int count = mesh.RingSizes[r];
            if (count < 3 || ringStart + count > totalPts)
            {
                ringStart += count;
                continue;
            }

            bool inside = PointInRing(mesh.Points, ringStart, count, px, py);
            if (r == 0 && !inside)
            {
                return false;
            }
            if (r > 0 && inside)
            {
                return false;
            }

            ringStart += count;
        }

        return true;
    }

    private static bool PointInRing(float[] pts, int start, int count, float px, float py)
    {
        bool inside = false;
        for (int i = 0, j = count - 1; i < count; j = i++)
        {
            float xi = pts[(start + i) * 2], yi = pts[(start + i) * 2 + 1];
            float xj = pts[(start + j) * 2], yj = pts[(start + j) * 2 + 1];
            if (((yi > py) != (yj > py)) && (px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-9f) + xi))
            {
                inside = !inside;
            }
        }
        return inside;
    }

    public static float Hash01(ulong id, int salt)
    {
        ulong h = id ^ ((ulong)(uint)salt * 0x9E3779B97F4A7C15UL);
        h ^= h >> 30;
        h *= 0xBF58476D1CE4E5B9UL;
        h ^= h >> 27;
        h *= 0x94D049BB133111EBUL;
        h ^= h >> 31;
        return (h & 0xFFFFFFUL) * (1.0f / 16777215.0f);
    }
}
