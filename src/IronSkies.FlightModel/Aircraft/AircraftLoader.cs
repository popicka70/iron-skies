using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Loads aircraft definitions from the on-disk format:
/// <c>aircraft.json</c> plus an optional alpha-indexed <c>aero.csv</c>.
/// No engine dependency — the Godot layer reads the files and passes their text in.
/// </summary>
public static class AircraftLoader
{

    /// <summary>Loads from a real directory (tools, tests, dedicated server).</summary>
    public static AircraftDefinition LoadFromDirectory(string directory)
    {
        string jsonPath = Path.Combine(directory, "aircraft.json");
        string json = File.ReadAllText(jsonPath);

        AircraftDto dto = JsonSerializer.Deserialize(json, AircraftJsonContext.Default.AircraftDto)
            ?? throw new InvalidDataException($"{jsonPath}: empty definition");

        string? aeroCsv = null;
        if (!string.IsNullOrWhiteSpace(dto.AeroTable))
        {
            string csvPath = Path.Combine(directory, dto.AeroTable);
            if (!File.Exists(csvPath))
            {
                throw new FileNotFoundException("Aero table not found", csvPath);
            }

            aeroCsv = File.ReadAllText(csvPath);
        }

        string damagePath = Path.Combine(directory, "damage.json");
        return Parse(json, aeroCsv, File.Exists(damagePath) ? File.ReadAllText(damagePath) : null);
    }

    /// <summary>Parses definition text; <paramref name="aeroCsv"/> and <paramref name="damageJson"/> are optional.</summary>
    public static AircraftDefinition Parse(string json, string? aeroCsv = null, string? damageJson = null)
    {
        AircraftDto dto = JsonSerializer.Deserialize(json, AircraftJsonContext.Default.AircraftDto)
            ?? throw new InvalidDataException("Empty aircraft definition");

        AeroTable? table = string.IsNullOrWhiteSpace(aeroCsv) ? null : AeroTable.FromCsv(aeroCsv);
        EnginePowerTable? enginePower = ParsePowerTable(dto.EnginePowerHp, "enginePowerHp");
        SuperchargerGear[]? superchargerGears = ParseGears(dto.SuperchargerGears, "superchargerGears");
        PropellerEfficiencySchedule? propellerSchedule =
            ParseSchedule(dto.PropellerEfficiencySchedule, "propellerEfficiencySchedule");

        GearLeg[] gear;
        if (dto.Gear is { Length: > 0 })
        {
            gear = new GearLeg[dto.Gear.Length];
            for (int i = 0; i < dto.Gear.Length; i++)
            {
                GearDto leg = dto.Gear[i];
                if (leg.Contact is not { Length: 3 })
                {
                    throw new InvalidDataException("gear.contact must be [x, y, z] in metres");
                }

                gear[i] = new GearLeg
                {
                    ContactBody = new Vec3(leg.Contact[0], leg.Contact[1], leg.Contact[2]),
                    SpringNPerMeter = leg.Spring,
                    DampingNsPerMeter = leg.Damping,
                    MaxCompressionMeters = leg.MaxCompression,
                    RollingFriction = leg.RollingFriction,
                    LateralFriction = leg.LateralFriction,
                    Braked = leg.Braked,
                    Role = ParseGearLegRole(leg.Role),
                    IsTailSkid = leg.IsTailSkid,
                    Steerable = leg.Steerable,
                    Retractable = leg.Retractable ?? true,
                    ReboundDampingMultiplier = leg.ReboundDampingMultiplier ?? 1.0,
                    WheelMode = ParseWheelMode(leg.WheelMode),
                    MaxSteerDeg = leg.MaxSteerDeg ?? 0.0,
                    CasterSwivelFriction = leg.CasterSwivelFriction ?? 0.03,
                    Oleo = leg.Oleo is null
                        ? null
                        : new GearOleoSpec
                        {
                            StaticPressureLoadN = leg.Oleo.StaticPressureLoadN ?? 3_500.0,
                            GasSpringExponent = leg.Oleo.GasSpringExponent ?? 1.3,
                            FullStrokeCompressionRatio = leg.Oleo.FullStrokeCompressionRatio ?? 3.2,
                            OrificeCompressionNs2PerM2 = leg.Oleo.OrificeCompressionNs2PerM2 ?? 2_400.0,
                            OrificeReboundNs2PerM2 = leg.Oleo.OrificeReboundNs2PerM2 ?? 0.0,
                            TyreStiffnessNPerM = leg.Oleo.TyreStiffnessNPerM ?? 0.0,
                        },
                };
            }
        }
        else
        {
            gear = AircraftDefinition.DefaultGear();
        }

        bool hasRetractableGear = false;
        for (int i = 0; i < gear.Length; i++)
        {
            if (gear[i].Retractable)
            {
                hasRetractableGear = true;
                break;
            }
        }

        WeaponDefinition[] weapons;
        if (dto.Weapons is { Length: > 0 })
        {
            weapons = new WeaponDefinition[dto.Weapons.Length];
            for (int i = 0; i < dto.Weapons.Length; i++)
            {
                WeaponDto weapon = dto.Weapons[i];
                Vec3 muzzle = weapon.Muzzle is { Length: 3 }
                    ? new Vec3(weapon.Muzzle[0], weapon.Muzzle[1], weapon.Muzzle[2])
                    : new Vec3(1.4, 2.0, -0.05);
                Vec3? chute = null;
                if (weapon.Chute is not null)
                {
                    if (weapon.Chute.Length != 3)
                    {
                        throw new InvalidDataException($"weapons[{i}].chute must be [x, y, z] in metres");
                    }

                    chute = new Vec3(weapon.Chute[0], weapon.Chute[1], weapon.Chute[2]);
                }

                Vec3[]? visualMuzzles = null;
                if (weapon.VisualMuzzles is { Length: > 0 })
                {
                    visualMuzzles = new Vec3[weapon.VisualMuzzles.Length];
                    for (int v = 0; v < weapon.VisualMuzzles.Length; v++)
                    {
                        double[]? row = weapon.VisualMuzzles[v];
                        if (row is not { Length: 3 })
                        {
                            throw new InvalidDataException(
                                $"weapons[{i}].visualMuzzles[{v}] must be [x, y, z] in metres");
                        }

                        visualMuzzles[v] = new Vec3(row[0], row[1], row[2]);
                    }
                }

                weapons[i] = new WeaponDefinition
                {
                    Name = weapon.Name,
                    MuzzleVelocityMs = weapon.MuzzleVelocity,
                    RoundsPerMinute = weapon.Rpm,
                    Ammo = weapon.Ammo,
                    Damage = weapon.Damage,
                    DispersionRad = weapon.Dispersion,
                    ProjectileMassKg = weapon.ProjectileMassKg,
                    RecoilGasFactor = weapon.RecoilGasFactor ?? 1.0,
                    MuzzleOffsetBody = muzzle,
                    Synchronized = weapon.Synchronized,
                    ChuteOffsetBody = chute,
                    VisualMuzzlesBody = visualMuzzles,
                    MuzzleArchetype = string.IsNullOrWhiteSpace(weapon.MuzzleArchetype)
                        ? null
                        : weapon.MuzzleArchetype.Trim(),
                    BeltId = weapon.BeltId,
                    DragFactorM2PerKg = weapon.DragFactorM2PerKg,
                    ConvergenceDistanceM = weapon.ConvergenceDistanceM,
                    Group = string.Equals(weapon.Group, "secondary", StringComparison.OrdinalIgnoreCase)
                        ? WeaponGroup.Secondary
                        : WeaponGroup.Primary,
                };
            }
        }
        else
        {
            weapons = Array.Empty<WeaponDefinition>();
        }

        CoolingType? aircraftCoolingType = string.IsNullOrWhiteSpace(dto.CoolingType)
            ? null
            : EngineDefinition.ParseCoolingType(dto.CoolingType, "coolingType");
        PropGovernorType? aircraftPropGovernorType = string.IsNullOrWhiteSpace(dto.PropGovernorType)
            ? null
            : EngineDefinition.ParsePropGovernorType(dto.PropGovernorType, "propGovernorType");
        FuelType? aircraftFuelType = string.IsNullOrWhiteSpace(dto.FuelType)
            ? null
            : EngineDefinition.ParseFuelType(dto.FuelType, "fuelType");
        ExtinguisherType extinguisherType = AirframeFireModel.ParseExtinguisherType(dto.ExtinguisherType, "extinguisherType");
        AmmoPropellantType ammoPropellantType = AirframeFireModel.ParseAmmoPropellantType(dto.AmmoPropellantType, "ammoPropellantType");
        EngineDefinition[] engines = ParseEngines(
            dto, aircraftCoolingType, aircraftPropGovernorType, aircraftFuelType);
        DamageProfileData? damageProfile = string.IsNullOrWhiteSpace(damageJson)
            ? null
            : AirframeHitboxLayout.ParseProfile(damageJson);
        StructuralArchetype structuralArchetype = damageProfile?.StructuralArchetype
            ?? StructuralArchetypeCurves.ParseArchetype(dto.StructuralArchetype);
        bool davisWingOverride = damageProfile?.DavisWingOverride ?? dto.DavisWingOverride;
        int[]? cableRedundancy = damageProfile?.CableRedundancy ?? dto.CableRedundancy;
        ControlLinkageKind controlLinkageType = damageProfile?.ControlLinkageType
            ?? StructuralArchetypeCurves.ParseLinkageKind(dto.ControlLinkageType);

        var definition = new AircraftDefinition
        {
            Id = Require(dto.Id, "id"),
            DisplayName = Require(dto.DisplayName, "displayName"),
            Era = string.IsNullOrWhiteSpace(dto.Era)
                ? AircraftFactionResolver.ResolveEra(dto.Id)
                : AircraftFactionResolver.ParseEra(dto.Era),
            IsRotary = dto.IsRotary,
            EmptyMassKg = dto.EmptyMassKg,
            FuelMassKg = dto.FuelMassKg,
            FixedPayloadKg = dto.FixedPayloadKg,
            FuelTanks = ParseFuelTanks(dto.FuelTanks),
            IntactFuelMassShift = dto.IntactFuelMassShift ?? true,
            DamageVolumes = damageProfile is { } dp ? dp.Volumes : null,
            DamageSubSystemVolumes = damageProfile is { } dpSub ? dpSub.SubSystemVolumes : null,
            StructuralArchetype = structuralArchetype,
            DavisWingOverride = davisWingOverride,
            CableRedundancy = cableRedundancy,
            ControlLinkageType = controlLinkageType,
            WingAreaM2 = dto.WingAreaM2,
            WingSpanM = dto.WingSpanM,
            MeanChordM = dto.MeanChordM,
            Cl0 = dto.Cl0,
            ClAlphaPerRad = dto.ClAlphaPerRad,
            ClElevatorPerRad = dto.ClElevatorPerRad,
            ClFlapsPerUnit = dto.ClFlapsPerUnit,
            AlphaStallRad = dto.AlphaStallDeg * DeterministicMath.DegToRad,
            StallBlendRad = dto.StallBlendDeg * DeterministicMath.DegToRad,
            Cd0 = dto.Cd0,
            OswaldEfficiency = dto.OswaldEfficiency,
            CdGear = dto.CdGear,
            CdFlapsPerUnit = dto.CdFlapsPerUnit,
            CdRadiator = dto.CdRadiator,
            CyBetaPerRad = dto.CyBetaPerRad,
            CyR = dto.CyR,
            CyP = dto.CyP,
            CyRudderPerRad = dto.CyRudderPerRad,
            Cm0 = dto.Cm0,
            CmAlphaPerRad = dto.CmAlphaPerRad,
            CmElevatorPerRad = dto.CmElevatorPerRad,
            CmQ = dto.CmQ,
            CmAlphaDot = dto.CmAlphaDot,
            CmFlapsPerUnit = dto.CmFlapsPerUnit,
            CmGear = dto.CmGear,
            ClBetaPerRad = dto.ClBetaPerRad,
            ClAileronPerRad = dto.ClAileronPerRad,
            ClP = dto.ClP,
            ClR = dto.ClR,
            ClRPerCl = dto.ClRPerCl,
            ClRudderPerRad = dto.ClRudderPerRad,
            CnBetaPerRad = dto.CnBetaPerRad,
            CnRudderPerRad = dto.CnRudderPerRad,
            CnR = dto.CnR,
            CnP = dto.CnP,
            CnPPerCl = dto.CnPPerCl,
            CnAileronPerRad = dto.CnAileronPerRad,
            CmaWingBody = dto.CmaWingBody,
            CnbFuselage = dto.CnbFuselage,
            FinCount = dto.FinCount,
            AileronStiffeningQPa = dto.AileronStiffeningQPa,
            ElevatorStiffeningQPa = dto.ElevatorStiffeningQPa,
            RudderStiffeningQPa = dto.RudderStiffeningQPa,
            MachControlRolloff = dto.MachControlRolloff,
            WaveDragFactor = dto.WaveDragFactor ?? 20.0,
            CriticalMach = dto.CriticalMach,
            MachTuckFactor = dto.MachTuckFactor,
            VneIasMs = dto.VneIasMs,
            CriticalMachLimit = dto.CriticalMachLimit,
            LimitLoadPositiveG = dto.LimitLoadPositiveG,
            LimitLoadNegativeG = dto.LimitLoadNegativeG,
            VfeFlapsMs = dto.VfeFlapsMs,
            VleGearMs = dto.VleGearMs,
            BuffetStrength = dto.BuffetStrength,
            BuffetOnsetMarginDeg = dto.BuffetOnsetMarginDeg,
            WingDropStrength = dto.WingDropStrength,
            WingDropBias = dto.WingDropBias,
            WingDropBetaScaleDeg = dto.WingDropBetaScaleDeg,
            StallAileronWashout = dto.StallAileronWashout,
            StallElevatorWashout = dto.StallElevatorWashout,
            CnAlphaSpin = dto.CnAlphaSpin,
            IxxKgM2 = dto.IxxKgM2,
            IyyKgM2 = dto.IyyKgM2,
            IzzKgM2 = dto.IzzKgM2,
            MaxStaticThrustN = dto.MaxStaticThrustN,
            FuelBurnKgPerSecondAtFullThrottle = dto.FuelBurnKgPerSecondAtFullThrottle,
            PropellerEfficiency = dto.PropellerEfficiency,
            PropwashLiftFactor = dto.PropwashLiftFactor,
            GroundEffectStrength = dto.GroundEffectStrength,
            IceProtection = dto.IceProtection,
            PropwashTailFactor = dto.PropwashTailFactor,
            PropellerDiameterM = dto.PropellerDiameterM,
            PropellerInertiaKgM2 = dto.PropellerInertiaKgM2,
            PropellerGearRatio = dto.PropellerGearRatio ?? 1.0,
            PFactorStrength = dto.PFactorStrength,
            SlipstreamSwirlFactor = dto.SlipstreamSwirlFactor,
            SlipstreamTorqueRecovery = dto.SlipstreamTorqueRecovery,
            EngineSideCantDeg = dto.EngineSideCantDeg,
            EngineDownThrustDeg = dto.EngineDownThrustDeg,
            FinOffsetDeg = dto.FinOffsetDeg,
            WingWashInDiffDeg = dto.WingWashInDiffDeg,
            FixedAileronTabBias = dto.FixedAileronTabBias,
            FixedRudderTabBias = dto.FixedRudderTabBias,
            FixedElevatorTabBias = dto.FixedElevatorTabBias,
            Rotation = ParseRotation(dto.Rotation, "rotation"),
            Table = table,
            EnginePower = enginePower,
            SuperchargerGears = superchargerGears,
            PropellerEfficiencySchedule = propellerSchedule,
            GearLegs = gear,
            Trim = dto.Trim is null
                ? TrimFit.ElevatorOnly
                : new TrimFit(
                    dto.Trim.Elevator ?? true,
                    dto.Trim.Aileron ?? false,
                    dto.Trim.Rudder ?? false),
            TrimElevatorAuthority = dto.TrimElevatorAuthority ?? 0.30,
            TrimAileronAuthority = dto.TrimAileronAuthority ?? 0.10,
            TrimRudderAuthority = dto.TrimRudderAuthority ?? 0.20,
            FlapTravelSeconds = dto.FlapTravelSeconds,
            GearTravelSeconds = dto.GearTravelSeconds ?? (hasRetractableGear ? 12.0 : 0.0),
            IdleRpm = dto.IdleRpm,
            MaxRpm = dto.MaxRpm,
            RpmLagSeconds = dto.RpmLagSeconds,
            MaxManifoldPressureInHg = dto.MaxManifoldPressureInHg,
            BoostLimitSeconds = dto.BoostLimitSeconds,
            CoolantMaxC = dto.CoolantMaxC,
            OilMaxC = dto.OilMaxC,
            CoolingType = aircraftCoolingType,
            PropGovernorType = aircraftPropGovernorType,
            CoolantCapPressureKpa = dto.CoolantCapPressureKpa ?? 0.0,
            CylinderCount = dto.CylinderCount,
            FuelType = aircraftFuelType,
            ExtinguisherType = extinguisherType,
            ExtinguisherCharges = dto.ExtinguisherCharges ?? 0,
            HasUllageInerting = dto.HasUllageInerting ?? false,
            AmmoPropellantType = ammoPropellantType,
            DeltaDrevesina = dto.DeltaDrevesina ?? false,
            TractorNoseEngineIndices = dto.TractorNoseEngineIndices,
            Takeoff = ParseTakeoffProfile(dto.Takeoff),
            TakeoffPowerW = dto.TakeoffPowerW ?? 0.0,
            TakeoffRpm = dto.TakeoffRpm ?? 0.0,
            TakeoffManifoldPressureInHg = dto.TakeoffManifoldInHg ?? 0.0,
            TakeoffAltitudeLimitM = dto.TakeoffAltitudeLimitM ?? 0.0,
            TakeoffTimeLimitS = dto.TakeoffTimeLimitS ?? 0.0,
            MixtureLeaningEnabled = dto.MixtureLeaningEnabled,
            AutoMixtureControl = dto.AutoMixtureControl,
            BestPowerMixture = dto.BestPowerMixture ?? 0.85,
            BestEconomyMixture = dto.BestEconomyMixture ?? 0.65,
            RichCutoutRatio = dto.RichCutoutRatio ?? 2.4,
            LeanCutoutRatio = dto.LeanCutoutRatio ?? 0.45,
            StructuralHealth = dto.StructuralHealth > 0.0 ? dto.StructuralHealth : 1000.0,
            ConvergenceDistanceM = dto.ConvergenceDistanceM,
            Perception = ParsePerception(dto.Perception),
            Weapons = weapons,
            Engines = engines,
        };

        definition.Validate();
        if (definition.FuelTanks is not null)
            _ = new FuelMassModel(definition);
        return definition;
    }

    private static FuelTank[]? ParseFuelTanks(FuelTankDto[]? rows)
    {
        if (rows is null)
            return null;
        var tanks = new FuelTank[rows.Length];
        for (int i = 0; i < rows.Length; i++)
        {
            FuelTankDto? row = rows[i];
            if (row?.Arm is not { Length: 3 } arm)
                throw new InvalidDataException($"fuelTanks[{i}].arm must be [x, y, z] in metres");
            int zoneIndex = row.ZoneIndex ?? -1;
            if (zoneIndex < -1 || zoneIndex >= AirframeDamageState.MaxFuelZones)
                throw new InvalidDataException($"fuelTanks[{i}].zoneIndex must be 0, 1, or 2");
            bool unprotected = row.Unprotected ?? (row.SelfSealing == false);
            bool selfSealing = row.SelfSealing ?? !unprotected;
            tanks[i] = new FuelTank(
                Require(row.Name, $"fuelTanks[{i}].name"),
                new Vec3(arm[0], arm[1], arm[2]),
                row.CapacityKg,
                row.InitialKg ?? row.CapacityKg,
                row.DrainGroup,
                zoneIndex,
                selfSealing,
                unprotected);
        }
        return tanks;
    }

    private static string Require(string? value, string field) =>
        string.IsNullOrWhiteSpace(value)
            ? throw new InvalidDataException($"Aircraft definition missing '{field}'")
            : value;

    private static EnginePowerTable? ParsePowerTable(double[][]? rows, string field)
    {
        if (rows is not { Length: > 0 })
        {
            return null;
        }

        var altitudes = new double[rows.Length];
        var horsepower = new double[rows.Length];
        for (int i = 0; i < rows.Length; i++)
        {
            if (rows[i].Length < 2)
            {
                throw new InvalidDataException($"{field} rows must be [altitude_m, hp]");
            }

            altitudes[i] = rows[i][0];
            horsepower[i] = rows[i][1];
        }

        return new EnginePowerTable(altitudes, horsepower);
    }

    private static SuperchargerGear[]? ParseGears(SuperchargerGearDto[]? rows, string field)
    {
        if (rows is not { Length: > 0 })
        {
            return null;
        }

        var gears = new SuperchargerGear[rows.Length];
        for (int i = 0; i < rows.Length; i++)
        {
            SuperchargerGearDto row = rows[i];
            EnginePowerTable? table = row.PowerCurve is null
                ? null
                : ParsePowerTable(row.PowerCurve, $"{field}[{i}].powerCurve");
            gears[i] = new SuperchargerGear
            {
                RatedPowerW = (row.RatedPowerHp ?? 0.0) * EnginePowerTable.WattsPerHorsepower,
                FullThrottleHeightM = row.FullThrottleHeightM ?? 0.0,
                DecayExponent = row.DecayExponent ?? 1.0,
                PowerTable = table,
                ChangeoverAltitudeM = row.ChangeoverAltitudeM ?? 0.0,
            };
        }

        return gears;
    }

    private static WheelMode ParseWheelMode(string? mode) => mode?.Trim().ToLowerInvariant() switch
    {
        "steered" => WheelMode.Steered,
        "castering" => WheelMode.Castering,
        "lockable" => WheelMode.Lockable,
        _ => WheelMode.Legacy,
    };

    private static GearLegRole ParseGearLegRole(string? role) => role?.Trim().ToLowerInvariant() switch
    {
        null or "" or "auto" => GearLegRole.Auto,
        "main" => GearLegRole.Main,
        "tail" => GearLegRole.Tail,
        "nose" => GearLegRole.Nose,
        _ => throw new InvalidDataException(
            $"gear.role must be 'auto', 'main', 'tail', or 'nose' (got '{role}')."),
    };

    private static PropellerEfficiencySchedule? ParseSchedule(double[][]? rows, string field)
    {
        if (rows is not { Length: > 0 })
        {
            return null;
        }

        var advanceRatio = new double[rows.Length];
        var efficiency = new double[rows.Length];
        for (int i = 0; i < rows.Length; i++)
        {
            if (rows[i].Length < 2)
            {
                throw new InvalidDataException($"{field} rows must be [J, eta]");
            }

            advanceRatio[i] = rows[i][0];
            efficiency[i] = rows[i][1];
        }

        return new PropellerEfficiencySchedule(advanceRatio, efficiency);
    }

    private static EngineDefinition[] ParseEngines(
        AircraftDto dto,
        CoolingType? aircraftCoolingType,
        PropGovernorType? aircraftPropGovernorType,
        FuelType? aircraftFuelType)
    {
        if (dto.Engines is null)
        {
            return Array.Empty<EngineDefinition>();
        }

        if (dto.Engines.Length == 0)
        {
            throw new InvalidDataException("engines must contain at least one engine");
        }

        var engines = new EngineDefinition[dto.Engines.Length];
        for (int i = 0; i < dto.Engines.Length; i++)
        {
            EngineDto engine = dto.Engines[i]
                ?? throw new InvalidDataException($"engines[{i}] must not be null");

            if (engine.PositionM is not { Length: 3 } position)
            {
                throw new InvalidDataException($"engines[{i}].positionM must be [x, y, z]");
            }

            Vec3 axis = Vec3.UnitX;
            if (engine.ThrustAxis is { Length: 3 } thrustAxis)
            {
                axis = new Vec3(thrustAxis[0], thrustAxis[1], thrustAxis[2]);
                if (!axis.IsFinite || axis.LengthSquared < 0.5)
                {
                    throw new InvalidDataException(
                        $"engines[{i}].thrustAxis must be a non-zero finite vector");
                }

                axis = axis.NormalizedOrZero();
            }

            axis = AircraftDefinition.ApplyThrustCant(
                axis, dto.EngineSideCantDeg, dto.EngineDownThrustDeg);

            EngineRotation rotation = ParseRotation(engine.Rotation, $"engines[{i}].rotation");
            string engineType = string.IsNullOrWhiteSpace(engine.Type) ? "piston" : engine.Type;
            bool isJet = string.Equals(engineType, "jet", StringComparison.OrdinalIgnoreCase);
            bool isRocket = string.Equals(engineType, "rocket", StringComparison.OrdinalIgnoreCase);
            double coolantMaxC = engine.CoolantMaxC ?? dto.CoolantMaxC;
            CoolingType coolingType = !string.IsNullOrWhiteSpace(engine.CoolingType)
                ? EngineDefinition.ParseCoolingType(engine.CoolingType, $"engines[{i}].coolingType")
                : aircraftCoolingType ?? (isJet
                    ? CoolingType.AxialJet
                    : isRocket
                        ? CoolingType.Rocket
                        : coolantMaxC >= 180.0 ? CoolingType.AirRadial : CoolingType.Liquid);
            PropGovernorType propGovernorType = !string.IsNullOrWhiteSpace(engine.PropGovernorType)
                ? EngineDefinition.ParsePropGovernorType(engine.PropGovernorType, $"engines[{i}].propGovernorType")
                : aircraftPropGovernorType ?? (isJet || isRocket
                    ? PropGovernorType.None
                    : PropGovernorType.CounterweightHydraulic);
            FuelType fuelType = !string.IsNullOrWhiteSpace(engine.FuelType)
                ? EngineDefinition.ParseFuelType(engine.FuelType, $"engines[{i}].fuelType")
                : aircraftFuelType ?? (isJet
                    ? FuelType.J2Kerosene
                    : isRocket
                        ? FuelType.HypergolicRocket
                        : FuelType.Avgas100);
            bool tractorNose = engine.TractorNoseEngine
                ?? (dto.TractorNoseEngineIndices is not null
                    ? Array.IndexOf(dto.TractorNoseEngineIndices, i) >= 0
                    : (!isJet && !isRocket && dto.Engines.Length == 1 && position[0] >= 0.0 && DeterministicMath.Abs(position[1]) < 0.35));

            engines[i] = new EngineDefinition
            {
                Id = string.IsNullOrWhiteSpace(engine.Id) ? $"engine-{i + 1}" : engine.Id,
                Type = engineType,
                IsRotary = engine.IsRotary ?? dto.IsRotary,
                CoolingType = coolingType,
                PropGovernorType = propGovernorType,
                CoolantCapPressureKpa = engine.CoolantCapPressureKpa ?? dto.CoolantCapPressureKpa ?? 0.0,
                CylinderCount = engine.CylinderCount ?? dto.CylinderCount ?? (isJet || isRocket ? 0 : 12),
                FuelType = fuelType,
                TractorNoseEngine = tractorNose,
                PositionBody = new Vec3(position[0], position[1], position[2]),
                ThrustAxisBody = axis,
                Rotation = rotation,
                PropellerDiameterM = engine.PropellerDiameterM ?? 0.0,
                PropellerInertiaKgM2 = engine.PropellerInertiaKgM2 ?? 0.0,
                PropellerGearRatio = engine.PropellerGearRatio ?? dto.PropellerGearRatio ?? 1.0,
                PFactorStrength = engine.PFactorStrength ?? dto.PFactorStrength,
                SlipstreamSwirlFactor = engine.SlipstreamSwirlFactor ?? dto.SlipstreamSwirlFactor,
                SlipstreamTorqueRecovery = engine.SlipstreamTorqueRecovery ?? dto.SlipstreamTorqueRecovery,
                MaxStaticThrustN = engine.MaxStaticThrustN ?? dto.MaxStaticThrustN,
                FuelBurnKgPerSecondAtFullThrottle =
                    engine.FuelBurnKgPerSecondAtFullThrottle
                    ?? dto.FuelBurnKgPerSecondAtFullThrottle,
                PropellerEfficiency = engine.PropellerEfficiency ?? dto.PropellerEfficiency,
                JetThrustAltitudeExponent = engine.JetThrustAltitudeExponent ?? 1.0,
                JetThrustAltitudeCurvature = engine.JetThrustAltitudeCurvature ?? 0.0,
                JetRamThrustSlope = engine.JetRamThrustSlope ?? 0.5,
                JetFlameoutThrottleRatePerSec =
                    engine.JetFlameoutThrottleRatePerSec ?? 0.1,
                RocketMinThrustFraction = engine.RocketMinThrustFraction ?? 0.09,
                RocketCutoffThrottle = engine.RocketCutoffThrottle ?? 0.04,
                RocketVacuumThrustGain = engine.RocketVacuumThrustGain ?? 0.08,
                RocketLagSeconds = engine.RocketLagSeconds ?? 0.5,
                IdleRpm = engine.IdleRpm ?? dto.IdleRpm,
                MaxRpm = engine.MaxRpm ?? dto.MaxRpm,
                RpmLagSeconds = engine.RpmLagSeconds ?? dto.RpmLagSeconds,
                MaxManifoldPressureInHg =
                    engine.MaxManifoldPressureInHg ?? dto.MaxManifoldPressureInHg,
                BoostLimitSeconds = engine.BoostLimitSeconds ?? dto.BoostLimitSeconds,
                CoolantMaxC = coolantMaxC,
                OilMaxC = engine.OilMaxC ?? dto.OilMaxC,
                EnginePower = engine.EnginePowerHp is null
                    ? ParsePowerTable(dto.EnginePowerHp, "enginePowerHp")
                    : ParsePowerTable(engine.EnginePowerHp, $"engines[{i}].enginePowerHp"),
                SuperchargerGears = engine.SuperchargerGears is null
                    ? ParseGears(dto.SuperchargerGears, "superchargerGears")
                    : ParseGears(engine.SuperchargerGears, $"engines[{i}].superchargerGears"),
                PropellerEfficiencySchedule = engine.PropellerEfficiencySchedule is null
                    ? ParseSchedule(dto.PropellerEfficiencySchedule, "propellerEfficiencySchedule")
                    : ParseSchedule(
                        engine.PropellerEfficiencySchedule,
                        $"engines[{i}].propellerEfficiencySchedule"),
                TakeoffPowerW = engine.TakeoffPowerW ?? dto.TakeoffPowerW ?? 0.0,
                TakeoffRpm = engine.TakeoffRpm ?? dto.TakeoffRpm ?? 0.0,
                TakeoffManifoldPressureInHg =
                    engine.TakeoffManifoldInHg
                    ?? dto.TakeoffManifoldInHg
                    ?? 0.0,
                TakeoffAltitudeLimitM =
                    engine.TakeoffAltitudeLimitM ?? dto.TakeoffAltitudeLimitM ?? 0.0,
                TakeoffTimeLimitS =
                    engine.TakeoffTimeLimitS ?? dto.TakeoffTimeLimitS ?? 0.0,
                MixtureLeaningEnabled =
                    engine.MixtureLeaningEnabled ?? dto.MixtureLeaningEnabled,
                AutoMixtureControl =
                    engine.AutoMixtureControl ?? dto.AutoMixtureControl,
                BestPowerMixture =
                    engine.BestPowerMixture ?? dto.BestPowerMixture ?? 0.85,
                BestEconomyMixture =
                    engine.BestEconomyMixture ?? dto.BestEconomyMixture ?? 0.65,
                RichCutoutRatio =
                    engine.RichCutoutRatio ?? dto.RichCutoutRatio ?? 2.4,
                LeanCutoutRatio =
                    engine.LeanCutoutRatio ?? dto.LeanCutoutRatio ?? 0.45,
            };
        }

        return engines;
    }

    private static EngineRotation ParseRotation(string? rotation, string field) =>
        rotation?.ToLowerInvariant() switch
        {
            null or "" or "none" => EngineRotation.None,
            "cw" or "clockwise" => EngineRotation.Clockwise,
            "ccw" or "counter-clockwise" or "counterclockwise" =>
                EngineRotation.CounterClockwise,
            _ => throw new InvalidDataException(
                $"{field} must be 'cw', 'ccw' or 'none'"),
        };

    private static TakeoffProfile ParseTakeoffProfile(TakeoffDto? dto)
    {
        if (dto is null)
        {
            return new TakeoffProfile();
        }

        double rotateSpeed = dto.RotateSpeedMs ?? 45.0;
        double? pitchTarget = dto.TakeoffPitchDeg is { } pitchDegrees
            ? pitchDegrees * DeterministicMath.DegToRad
            : null;
        double flaps = dto.TakeoffFlaps ?? 0.0;
        double throttleRamp = dto.ThrottleRampSeconds ?? 4.0;
        if (!double.IsFinite(rotateSpeed) || rotateSpeed <= 0.0)
        {
            throw new InvalidDataException("takeoff.rotateSpeedMs must be positive");
        }

        if (pitchTarget is not null
            && (!double.IsFinite(pitchTarget.Value)
                || pitchTarget.Value <= 0.0
                || pitchTarget.Value >= 30.0 * DeterministicMath.DegToRad))
        {
            throw new InvalidDataException("takeoff.takeoffPitchDeg must be in (0, 30)");
        }

        if (!double.IsFinite(flaps) || flaps < 0.0 || flaps > 1.0)
        {
            throw new InvalidDataException("takeoff.takeoffFlaps must be in [0, 1]");
        }

        if (!double.IsFinite(throttleRamp) || throttleRamp <= 0.0 || throttleRamp > 30.0)
        {
            throw new InvalidDataException(
                "takeoff.throttleRampSeconds must be in (0, 30]");
        }

        return new TakeoffProfile
        {
            RotateSpeedMs = rotateSpeed,
            PitchTargetRad = pitchTarget,
            Flaps = flaps,
            ThrottleRampSeconds = throttleRamp,
            DirectRotation = dto.DirectRotation,
        };
    }

    private static CanopyVisibility? ParsePerception(PerceptionDto? dto)
    {
        if (dto is null)
        {
            return null;
        }

        if (dto.RearBlindHalfAngleDeg is { } rear
            && (!double.IsFinite(rear) || rear < 0.0 || rear >= 90.0))
        {
            throw new InvalidDataException(
                "perception.rearBlindHalfAngleDeg must be finite and in [0, 90)");
        }

        if (dto.DownwardLimitForwardDeg is { } fwd
            && (!double.IsFinite(fwd) || fwd < 0.0 || fwd > 90.0))
        {
            throw new InvalidDataException(
                "perception.downwardLimitForwardDeg must be finite and in [0, 90]");
        }

        if (dto.DownwardLimitSideDeg is { } side
            && (!double.IsFinite(side) || side < 0.0 || side > 90.0))
        {
            throw new InvalidDataException(
                "perception.downwardLimitSideDeg must be finite and in [0, 90]");
        }

        return new CanopyVisibility(
            dto.RearBlindHalfAngleDeg,
            dto.DownwardLimitForwardDeg,
            dto.DownwardLimitSideDeg);
    }
}

internal sealed class AircraftDto
{
    public string? Id { get; init; }
    public string? DisplayName { get; init; }
    public string? AeroTable { get; init; }

    public double EmptyMassKg { get; init; } = 3000.0;
    public double FuelMassKg { get; init; } = 400.0;
    public double FixedPayloadKg { get; init; }
    public FuelTankDto[]? FuelTanks { get; init; }
    public bool? IntactFuelMassShift { get; init; }
    public double WingAreaM2 { get; init; } = 22.5;
    public double WingSpanM { get; init; } = 11.2;
    public double MeanChordM { get; init; } = 2.0;

    public double Cl0 { get; init; } = 0.15;
    public double ClAlphaPerRad { get; init; } = 5.0;
    public double ClElevatorPerRad { get; init; } = 0.35;
    public double ClFlapsPerUnit { get; init; } = 0.55;
    public double AlphaStallDeg { get; init; } = 16.0;
    public double StallBlendDeg { get; init; } = 3.0;       // degrees in JSON

    public double Cd0 { get; init; } = 0.021;
    public double OswaldEfficiency { get; init; } = 0.80;
    public double CdGear { get; init; } = 0.020;
    public double CdFlapsPerUnit { get; init; } = 0.030;
    public double CdRadiator { get; init; } = 0.004;
    public double CyBetaPerRad { get; init; } = 0.30;
    public double CyR { get; init; }
    public double CyP { get; init; }
    public double CyRudderPerRad { get; init; }

    public double Cm0 { get; init; } = 0.02;
    public double CmAlphaPerRad { get; init; } = -0.60;
    public double CmElevatorPerRad { get; init; } = 0.35;
    public double CmQ { get; init; } = -12.0;
    public double CmAlphaDot { get; init; }
    public double CmFlapsPerUnit { get; init; }
    public double CmGear { get; init; }
    public double ClBetaPerRad { get; init; } = -0.08;
    public double ClAileronPerRad { get; init; } = 0.045;
    public double ClP { get; init; } = -0.80;
    public double ClR { get; init; }
    public double ClRPerCl { get; init; }
    public double ClRudderPerRad { get; init; }
    public double CnBetaPerRad { get; init; } = 0.12;
    public double CnRudderPerRad { get; init; } = 0.05;
    public double CnR { get; init; } = -0.15;
    public double CnP { get; init; }
    public double CnPPerCl { get; init; }
    public double CnAileronPerRad { get; init; }
    public double? CmaWingBody { get; init; }
    public double? CnbFuselage { get; init; }
    public int FinCount { get; init; }
    public string? StructuralArchetype { get; init; }
    public bool DavisWingOverride { get; init; }
    public int[]? CableRedundancy { get; init; }
    public string? ControlLinkageType { get; init; }
    public double AileronStiffeningQPa { get; init; }
    public double ElevatorStiffeningQPa { get; init; }
    public double RudderStiffeningQPa { get; init; }
    public double MachControlRolloff { get; init; }

    public double? WaveDragFactor { get; init; }
    public double CriticalMach { get; init; }
    public double MachTuckFactor { get; init; }
    public double VneIasMs { get; init; }
    public double CriticalMachLimit { get; init; }
    public double LimitLoadPositiveG { get; init; }
    public double LimitLoadNegativeG { get; init; }
    public double VfeFlapsMs { get; init; }
    public double VleGearMs { get; init; }
    public double BuffetStrength { get; init; }
    public double BuffetOnsetMarginDeg { get; init; }
    public double WingDropStrength { get; init; }
    public double WingDropBias { get; init; }
    public double WingDropBetaScaleDeg { get; init; }
    public double StallAileronWashout { get; init; }
    public double StallElevatorWashout { get; init; }
    public double CnAlphaSpin { get; init; }

    public double IxxKgM2 { get; init; } = 1200.0;
    public double IyyKgM2 { get; init; } = 2200.0;
    public double IzzKgM2 { get; init; } = 3200.0;

    public double MaxStaticThrustN { get; init; } = 8000.0;
    public double FuelBurnKgPerSecondAtFullThrottle { get; init; } = 0.05;
    public double PropellerEfficiency { get; init; } = 0.85;

    public double PropwashLiftFactor { get; init; }
    public double GroundEffectStrength { get; init; }
    public IceProtection IceProtection { get; init; }
    public double PropwashTailFactor { get; init; }
    public double PropellerDiameterM { get; init; }
    public double PropellerInertiaKgM2 { get; init; }
    public double? PropellerGearRatio { get; init; }
    public double PFactorStrength { get; init; }
    public double SlipstreamSwirlFactor { get; init; }
    public double SlipstreamTorqueRecovery { get; init; }
    public double EngineSideCantDeg { get; init; }
    public double EngineDownThrustDeg { get; init; }
    public double FinOffsetDeg { get; init; }
    public double WingWashInDiffDeg { get; init; }
    public double FixedAileronTabBias { get; init; }
    public double FixedRudderTabBias { get; init; }
    public double FixedElevatorTabBias { get; init; }
    public string? Rotation { get; init; }

    public double[][]? EnginePowerHp { get; init; }
    public SuperchargerGearDto[]? SuperchargerGears { get; init; }
    public double[][]? PropellerEfficiencySchedule { get; init; }
    public GearDto[]? Gear { get; init; }
    public TrimDto? Trim { get; init; }
    public double? TrimElevatorAuthority { get; init; }
    public double? TrimAileronAuthority { get; init; }
    public double? TrimRudderAuthority { get; init; }
    public double FlapTravelSeconds { get; init; } = 8.0;
    public double? GearTravelSeconds { get; init; }
    public double IdleRpm { get; init; } = 700.0;
    public double MaxRpm { get; init; } = 3000.0;
    public double RpmLagSeconds { get; init; } = 1.0;
    public double MaxManifoldPressureInHg { get; init; } = 67.0;
    public double BoostLimitSeconds { get; init; } = 300.0;
    public double CoolantMaxC { get; init; } = 135.0;
    public double OilMaxC { get; init; } = 95.0;
    public string? CoolingType { get; init; }
    public bool IsRotary { get; init; }
    public string? Era { get; init; }
    public string? PropGovernorType { get; init; }
    public double? CoolantCapPressureKpa { get; init; }
    public int? CylinderCount { get; init; }
    public string? FuelType { get; init; }
    public string? ExtinguisherType { get; init; }
    public int? ExtinguisherCharges { get; init; }
    public bool? HasUllageInerting { get; init; }
    public string? AmmoPropellantType { get; init; }
    public bool? DeltaDrevesina { get; init; }
    public int[]? TractorNoseEngineIndices { get; init; }
    public double? TakeoffPowerW { get; init; }
    public double? TakeoffRpm { get; init; }
    public double? TakeoffManifoldInHg { get; init; }
    public double? TakeoffAltitudeLimitM { get; init; }
    public double? TakeoffTimeLimitS { get; init; }
    public bool MixtureLeaningEnabled { get; init; }
    public bool AutoMixtureControl { get; init; }
    public double? BestPowerMixture { get; init; }
    public double? BestEconomyMixture { get; init; }
    public double? RichCutoutRatio { get; init; }
    public double? LeanCutoutRatio { get; init; }
    public TakeoffDto? Takeoff { get; init; }
    public double StructuralHealth { get; init; } = 1000.0;
    public double ConvergenceDistanceM { get; init; }
    public PerceptionDto? Perception { get; init; }
    public WeaponDto[]? Weapons { get; init; }
    public EngineDto[]? Engines { get; init; }
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class PerceptionDto
{
    public double? RearBlindHalfAngleDeg { get; init; }
    public double? DownwardLimitForwardDeg { get; init; }
    public double? DownwardLimitSideDeg { get; init; }
}

internal sealed class FuelTankDto
{
    public string? Name { get; init; }
    public double[]? Arm { get; init; }
    public double CapacityKg { get; init; }
    public double? InitialKg { get; init; }
    public int DrainGroup { get; init; }
    public int? ZoneIndex { get; init; }
    public bool? SelfSealing { get; init; }
    public bool? Unprotected { get; init; }
}

internal sealed class TakeoffDto
{
    public double? RotateSpeedMs { get; init; }
    public double? TakeoffPitchDeg { get; init; }
    public double? TakeoffFlaps { get; init; }
    public double? ThrottleRampSeconds { get; init; }
    public bool DirectRotation { get; init; }
}

internal sealed class TrimDto
{
    public bool? Elevator { get; init; }
    public bool? Aileron { get; init; }
    public bool? Rudder { get; init; }
}

/// <summary>
/// Optional per-engine installation. Every value is nullable so an omitted key
/// inherits the aircraft-level propulsion value; unknown keys are rejected.
/// </summary>
[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class EngineDto
{
    public string? Id { get; init; }
    public string? Type { get; init; }
    public bool? IsRotary { get; init; }
    public string? CoolingType { get; init; }
    public string? PropGovernorType { get; init; }
    public double? CoolantCapPressureKpa { get; init; }
    public int? CylinderCount { get; init; }
    public string? FuelType { get; init; }
    public bool? TractorNoseEngine { get; init; }
    public double[]? PositionM { get; init; }
    public double[]? ThrustAxis { get; init; }
    public string? Rotation { get; init; }
    public double? PropellerDiameterM { get; init; }
    public double? PropellerInertiaKgM2 { get; init; }
    public double? PropellerGearRatio { get; init; }
    public double? PFactorStrength { get; init; }
    public double? SlipstreamSwirlFactor { get; init; }
    public double? SlipstreamTorqueRecovery { get; init; }
    public double[][]? EnginePowerHp { get; init; }
    public SuperchargerGearDto[]? SuperchargerGears { get; init; }
    public double[][]? PropellerEfficiencySchedule { get; init; }
    public double? MaxStaticThrustN { get; init; }
    public double? FuelBurnKgPerSecondAtFullThrottle { get; init; }
    public double? PropellerEfficiency { get; init; }
    public double? JetThrustAltitudeExponent { get; init; }
    public double? JetThrustAltitudeCurvature { get; init; }
    public double? JetRamThrustSlope { get; init; }
    public double? JetFlameoutThrottleRatePerSec { get; init; }
    public double? RocketMinThrustFraction { get; init; }
    public double? RocketCutoffThrottle { get; init; }
    public double? RocketVacuumThrustGain { get; init; }
    public double? RocketLagSeconds { get; init; }
    public double? IdleRpm { get; init; }
    public double? MaxRpm { get; init; }
    public double? RpmLagSeconds { get; init; }
    public double? MaxManifoldPressureInHg { get; init; }
    public double? BoostLimitSeconds { get; init; }
    public double? CoolantMaxC { get; init; }
    public double? OilMaxC { get; init; }
    public double? TakeoffPowerW { get; init; }
    public double? TakeoffRpm { get; init; }
    public double? TakeoffManifoldInHg { get; init; }
    public double? TakeoffAltitudeLimitM { get; init; }
    public double? TakeoffTimeLimitS { get; init; }
    public bool? MixtureLeaningEnabled { get; init; }
    public bool? AutoMixtureControl { get; init; }
    public double? BestPowerMixture { get; init; }
    public double? BestEconomyMixture { get; init; }
    public double? RichCutoutRatio { get; init; }
    public double? LeanCutoutRatio { get; init; }
}

internal sealed class SuperchargerGearDto
{
    public double? RatedPowerHp { get; init; }
    public double? FullThrottleHeightM { get; init; }
    public double? DecayExponent { get; init; }
    public double[][]? PowerCurve { get; init; }
    public double? ChangeoverAltitudeM { get; init; }
}

internal sealed class WeaponDto
{
    public string Name { get; init; } = "gun";
    public double MuzzleVelocity { get; init; } = 860.0;
    public double Rpm { get; init; } = 600.0;
    public int Ammo { get; init; } = 120;
    public double Damage { get; init; } = 10.0;
    public double Dispersion { get; init; } = 0.003;
    public double ProjectileMassKg { get; init; }
    public double? RecoilGasFactor { get; init; }
    public double[]? Muzzle { get; init; }
    public bool Synchronized { get; init; }
    public double[]? Chute { get; init; }
    public double[][]? VisualMuzzles { get; init; }
    public string? MuzzleArchetype { get; init; }
    public string? BeltId { get; init; }
    public double DragFactorM2PerKg { get; init; }
    public double ConvergenceDistanceM { get; init; }
    public string? Group { get; init; }
}

internal sealed class GearOleoDto
{
    public double? StaticPressureLoadN { get; init; }
    public double? GasSpringExponent { get; init; }
    public double? FullStrokeCompressionRatio { get; init; }
    public double? OrificeCompressionNs2PerM2 { get; init; }
    public double? OrificeReboundNs2PerM2 { get; init; }
    public double? TyreStiffnessNPerM { get; init; }
}

internal sealed class GearDto
{
    public double[]? Contact { get; init; }
    public double Spring { get; init; } = 85_000.0;
    public double Damping { get; init; } = 8_000.0;
    public double MaxCompression { get; init; } = 0.30;
    public double RollingFriction { get; init; } = 0.03;
    public double LateralFriction { get; init; } = 0.90;
    public bool Braked { get; init; } = true;
    public string? Role { get; init; }
    public bool IsTailSkid { get; init; }
    public bool Steerable { get; init; }
    public bool? Retractable { get; init; }
    public double? ReboundDampingMultiplier { get; init; }
    public string? WheelMode { get; init; }
    public double? MaxSteerDeg { get; init; }
    public double? CasterSwivelFriction { get; init; }
    public GearOleoDto? Oleo { get; init; }
}

[JsonSourceGenerationOptions(
    PropertyNameCaseInsensitive = true,
    ReadCommentHandling = JsonCommentHandling.Skip,
    AllowTrailingCommas = true)]
[JsonSerializable(typeof(AircraftDto))]
internal partial class AircraftJsonContext : JsonSerializerContext
{
}
