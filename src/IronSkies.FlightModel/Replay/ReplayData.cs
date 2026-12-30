using System;
using System.IO;
using System.Text;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Replay;

/// <summary>
/// Per-engine control state for one replay frame. Absent engine frames mean the
/// single-control layout; present frames add one block per aircraft engine.
/// </summary>
public readonly record struct EngineControlFrame(
    double Throttle,
    double Mixture,
    bool Feathered,
    bool Failed);

/// <summary>Weather at the aircraft in one step. Recordings before version 8 hold only wind and turbulence.</summary>
public readonly record struct GlobeReplayInput(
    Vec3 Wind, double Turbulence, IcingConditions Icing = default, RunwayCondition? Runway = null);

/// <summary>Exact initial Cartesian state, including the unrounded body axes.</summary>
public sealed record GlobeReplayFrame(
    string Frame, string VerticalDatum, string GeoidSha256, string TerrainIdentity, long OriginEpoch,
    Vec3 Position, Vec3 Velocity, Vec3 Forward, Vec3 Right, Vec3 Down,
    bool RadialGravity, double Gear, double Flap, string Loadout)
{
    public const string Ecef = "WGS84/ECEF";
    public const string Egm2008 = "EGM2008";
}

/// <summary>
/// A recorded solo flight: initial aircraft state, fixed timestep and one controls
/// snapshot per simulation step. AI aircraft and combat damage are intentionally not
/// part of this first replay format.
/// </summary>
public sealed class ReplayData
{
    public required string AircraftId { get; init; }
    public required AircraftState InitialState { get; init; }
    public double InitialHealth { get; init; } = 1000.0;
    public double Dt { get; init; } = 1.0 / 240.0;
    public required Controls[] Frames { get; init; }

    /// <summary>
    /// Optional per-engine frames, parallel to <see cref="Frames"/>. Legacy flat
    /// recordings without them are v3; flat recordings with them are v4.
    /// </summary>
    public EngineControlFrame[][]? EngineFrames { get; init; }

    public GlobeReplayFrame? Globe { get; init; }
    public GlobeReplayInput[]? GlobeInputs { get; init; }

    /// <summary>
    /// Weather message (<see cref="Net.WeatherNetProtocol"/>) with preset, seed and version. The flight
    /// starts at weather time 0. Null in recordings from before version 7.
    /// </summary>
    public byte[]? Weather { get; init; }

    /// <summary>Null in recordings from before version 8; a globe flight has its own in <see cref="Globe"/>.</summary>
    public ReplayStart? Start { get; init; }
}

/// <summary>Setup of the aircraft at the start of a flat flight.</summary>
public readonly record struct ReplayStart(double Gear, double Flap, string Loadout);

/// <summary>Binary replay codec. Little-endian, one versioned stream.</summary>
public static class ReplayCodec
{
    private static ReadOnlySpan<byte> Magic => "ISRP"u8;
    private const byte Version1 = 1;
    private const byte Version2 = 2;
    private const byte Version3 = 3;
    private const byte Version4 = 4;
    private const byte Version5 = 5;
    private const byte Version6 = 6;
    private const byte Version7 = 7;
    private const byte Version8 = 8; // start setup; releases in flat flights; icing and runway in globe inputs
    private const byte Version9 = 9; // aircraft systems controls (fuel selector, shutoff, boost pump, engine extinguisher; Spec 0160)
    private const int MaxWeatherBytes = 1024 * 1024;
    private const int GlobeControlsSize = 12 * sizeof(double) + 4 + 4 * sizeof(double);

    public static byte[] Encode(ReplayData replay)
    {
        bool hasEngines = replay.EngineFrames is { Length: > 0 };
        if (hasEngines && replay.EngineFrames!.Length != replay.Frames.Length)
        {
            throw new ArgumentException("EngineFrames must be parallel to Frames.");
        }
        if (replay.Globe is { } globe && (!ValidGlobe(globe)
            || replay.GlobeInputs?.Length != replay.Frames.Length))
            throw new ArgumentException("Globe replays require valid metadata and parallel globe inputs.");
        if (replay.Globe is null && replay.GlobeInputs is not null)
            throw new ArgumentException("Globe inputs require globe metadata.");

        bool hasBrakes = false;
        bool hasSystems = false;
        for (int i = 0; i < replay.Frames.Length; i++)
        {
            Controls fc = replay.Frames[i];
            if (fc.BrakeLeft != 0.0 || fc.BrakeRight != 0.0)
            {
                hasBrakes = true;
            }
            if (fc.FuelSelector != FuelSelectorMode.All
                || fc.FuelShutoffMask != 0
                || fc.BoostPumpMask != Controls.BoostPumpAllOn
                || fc.EngineExtinguishMask != 0)
            {
                hasSystems = true;
            }
        }

        byte version = hasSystems
            ? Version9
            : replay.Weather is not null
            ? Version8
            : hasBrakes ? Version6
            : replay.Globe is not null ? Version5 : hasEngines ? Version4 : Version3;

        using var stream = new MemoryStream();
        using var writer = new BinaryWriter(stream, Encoding.UTF8, leaveOpen: true);
        writer.Write(Magic);
        writer.Write(version);
        writer.Write(replay.AircraftId);
        writer.Write(replay.Dt);
        writer.Write(replay.InitialHealth);
        WriteState(writer, replay.InitialState);
        if (version >= Version7)
        {
            if (replay.Weather is { Length: > 0 } weatherBytes)
            {
                writer.Write(weatherBytes.Length);
                writer.Write(weatherBytes);
            }
            else
            {
                writer.Write(0);
            }
        }
        if (version >= Version8)
        {
            writer.Write(replay.Start is not null);
            if (replay.Start is { } start)
            {
                writer.Write(start.Gear);
                writer.Write(start.Flap);
                writer.Write(start.Loadout);
            }
        }
        if (version >= Version6)
        {
            writer.Write(replay.Globe is not null);
            if (replay.Globe is { } globeFrame6)
            {
                WriteGlobe(writer, globeFrame6);
            }
            writer.Write(hasEngines);
        }
        else if (replay.Globe is { } globeFrame)
        {
            WriteGlobe(writer, globeFrame);
            writer.Write(hasEngines);
        }
        writer.Write(replay.Frames.Length);
        for (int frame = 0; frame < replay.Frames.Length; frame++)
        {
            Controls c = replay.Frames[frame];
            writer.Write(c.Elevator);
            writer.Write(c.Aileron);
            writer.Write(c.Rudder);
            writer.Write(c.Throttle);
            writer.Write(c.Flaps);
            writer.Write(c.GearDown);
            writer.Write(c.Radiator);
            writer.Write(c.Brake);
            writer.Write(c.TrimElevator);
            writer.Write(c.TrimAileron);
            writer.Write(c.TrimRudder);
            writer.Write(c.Mixture);
            writer.Write(c.Fire);
            writer.Write(c.Extinguish);
            if (version >= Version6)
            {
                writer.Write(c.BrakeLeft);
                writer.Write(c.BrakeRight);
            }
            if (version >= Version8 || replay.GlobeInputs is not null)
            {
                writer.Write(c.Release);
                writer.Write(c.Jettison);
            }
            if (version >= Version9)
            {
                writer.Write((byte)c.FuelSelector);
                writer.Write(c.FuelShutoffMask);
                writer.Write(c.BoostPumpMask);
                writer.Write(c.EngineExtinguishMask);
            }
            if (replay.GlobeInputs is { } inputs)
            {
                WriteVector(writer, inputs[frame].Wind);
                writer.Write(inputs[frame].Turbulence);
                if (version >= Version8)
                {
                    IcingConditions icing = inputs[frame].Icing;
                    RunwayCondition runway = inputs[frame].Runway ?? RunwayCondition.Dry;
                    writer.Write(icing.LiquidWaterGm3);
                    writer.Write(icing.DropDiameterUm);
                    writer.Write(icing.TemperatureC);
                    writer.Write(runway.Braking);
                    writer.Write(runway.AddedRolling);
                }
            }

            if (!hasEngines)
            {
                continue;
            }

            EngineControlFrame[] engines = replay.EngineFrames![frame];
            if (engines.Length > 255)
            {
                throw new ArgumentException("At most 255 engines per replay frame.");
            }

            writer.Write((byte)engines.Length);
            foreach (EngineControlFrame engine in engines)
            {
                writer.Write(engine.Throttle);
                writer.Write(engine.Mixture);
                writer.Write(engine.Feathered);
                writer.Write(engine.Failed);
            }
        }

        writer.Flush();
        return stream.ToArray();
    }

    public static bool TryDecode(byte[] data, out ReplayData? replay)
    {
        replay = null;
        try
        {
            using var stream = new MemoryStream(data, writable: false);
            using var reader = new BinaryReader(stream, Encoding.UTF8, leaveOpen: true);
            Span<byte> magic = stackalloc byte[4];
            if (reader.Read(magic) != 4 || !magic.SequenceEqual(Magic))
            {
                return false;
            }

            byte version = reader.ReadByte();
            if (version is < Version1 or > Version9)
            {
                return false;
            }

            string aircraftId = reader.ReadString();
            double dt = reader.ReadDouble();
            double health = reader.ReadDouble();
            AircraftState state = ReadState(reader);
            GlobeReplayFrame? globe = null;
            byte[]? weather = null;
            if (version >= Version7)
            {
                int weatherLength = reader.ReadInt32();
                if (weatherLength == 0 && version >= Version9)
                {
                    weather = null;
                }
                else if (weatherLength is <= 0 or > MaxWeatherBytes)
                {
                    return false;
                }
                else
                {
                    weather = reader.ReadBytes(weatherLength);
                    if (weather.Length != weatherLength)
                    {
                        return false;
                    }
                }
            }

            ReplayStart? start = null;
            if (version >= Version8 && reader.ReadBoolean())
            {
                var setup = new ReplayStart(reader.ReadDouble(), reader.ReadDouble(), reader.ReadString());
                if (setup.Gear is not (>= 0.0 and <= 1.0) || setup.Flap is not (>= 0.0 and <= 1.0))
                {
                    return false;
                }

                start = setup;
            }

            bool engineData;
            if (version >= Version6)
            {
                bool hasGlobe = reader.ReadBoolean();
                globe = hasGlobe ? ReadGlobe(reader) : null;
                engineData = reader.ReadBoolean();
            }
            else
            {
                globe = version == Version5 ? ReadGlobe(reader) : null;
                engineData = globe is not null ? reader.ReadBoolean()
                    : version == Version2 || version == Version4;
            }
            int count = reader.ReadInt32();
            if (string.IsNullOrWhiteSpace(aircraftId) || dt <= 0.0
                || !double.IsFinite(dt) || !double.IsFinite(health)
                || count < 0 || count > 10_000_000 || count > data.Length / 16)
            {
                return false;
            }
            if (globe is not null && (!ValidGlobe(globe) || !state.IsFinite
                || count > (stream.Length - stream.Position) / GlobeControlsSize))
                return false;

            var frames = new Controls[count];
            GlobeReplayInput[]? globeInputs = globe is null ? null : new GlobeReplayInput[count];
            EngineControlFrame[][]? engineFrames = engineData
                ? new EngineControlFrame[count][]
                : null;
            for (int i = 0; i < count; i++)
            {
                double elevator = reader.ReadDouble();
                double aileron = reader.ReadDouble();
                double rudder = reader.ReadDouble();
                double throttle = reader.ReadDouble();
                double flaps = reader.ReadDouble();
                double gearDown = reader.ReadDouble();
                double radiator = reader.ReadDouble();
                double brake = reader.ReadDouble();
                double trimElevator = reader.ReadDouble();
                double trimAileron = reader.ReadDouble();
                double trimRudder = reader.ReadDouble();
                double mixture = reader.ReadDouble();
                bool fire = reader.ReadBoolean();
                bool extinguish = reader.ReadBoolean();
                double brakeLeft = version >= Version6 ? reader.ReadDouble() : 0.0;
                double brakeRight = version >= Version6 ? reader.ReadDouble() : 0.0;
                if (!double.IsFinite(brakeLeft) || !double.IsFinite(brakeRight))
                {
                    return false;
                }

                frames[i] = new Controls(
                    Elevator: elevator,
                    Aileron: aileron,
                    Rudder: rudder,
                    Throttle: throttle,
                    Flaps: flaps,
                    GearDown: gearDown,
                    Radiator: radiator,
                    Brake: brake,
                    TrimElevator: trimElevator,
                    TrimAileron: trimAileron,
                    TrimRudder: trimRudder,
                    Mixture: mixture,
                    Fire: fire,
                    Extinguish: extinguish,
                    BrakeLeft: brakeLeft,
                    BrakeRight: brakeRight);

                if (version >= Version8 || globeInputs is not null)
                {
                    frames[i] = frames[i] with { Release = reader.ReadBoolean(), Jettison = reader.ReadBoolean() };
                }
                if (version >= Version9)
                {
                    byte selRaw = reader.ReadByte();
                    if (selRaw > (byte)FuelSelectorMode.Crossfeed)
                    {
                        return false;
                    }
                    byte shutoffMask = reader.ReadByte();
                    byte boostMask = reader.ReadByte();
                    byte extMask = reader.ReadByte();
                    frames[i] = frames[i] with
                    {
                        FuelSelector = (FuelSelectorMode)selRaw,
                        FuelShutoffMask = (byte)(shutoffMask & 0x0F),
                        BoostPumpMask = (byte)(boostMask & 0x07),
                        EngineExtinguishMask = (byte)(extMask & 0x0F),
                    };
                }

                if (globeInputs is not null)
                {
                    Vec3 wind = ReadVector(reader);
                    double turbulence = reader.ReadDouble();
                    if (!Finite(wind) || !double.IsFinite(turbulence) || turbulence < 0)
                        return false;
                    IcingConditions icing = default;
                    RunwayCondition? runway = null;
                    if (version >= Version8)
                    {
                        icing = new IcingConditions(reader.ReadDouble(), reader.ReadDouble(), reader.ReadDouble());
                        var grip = new RunwayCondition(reader.ReadDouble(), reader.ReadDouble());
                        runway = grip;
                        if (!double.IsFinite(icing.LiquidWaterGm3 + icing.DropDiameterUm + icing.TemperatureC)
                            || grip.Braking is not (>= 0.0 and <= 1.0) || grip.AddedRolling is not (>= 0.0 and <= 1.0))
                        {
                            return false;
                        }
                    }

                    globeInputs[i] = new(wind, turbulence, icing, runway);
                }

                if (engineFrames is null)
                {
                    continue;
                }

                int engines = reader.ReadByte();
                if (engines > 64)
                {
                    return false;
                }

                engineFrames[i] = new EngineControlFrame[engines];
                for (int e = 0; e < engines; e++)
                {
                    engineFrames[i][e] = new EngineControlFrame(
                        Throttle: reader.ReadDouble(),
                        Mixture: reader.ReadDouble(),
                        Feathered: reader.ReadBoolean(),
                        Failed: reader.ReadBoolean());
                }
            }

            replay = new ReplayData
            {
                AircraftId = aircraftId,
                Dt = dt,
                InitialHealth = health,
                InitialState = state,
                Frames = frames,
                EngineFrames = engineFrames,
                Globe = globe,
                GlobeInputs = globeInputs,
                Weather = weather,
                Start = start,
            };
            if ((globe is not null || version >= Version6) && stream.Position != stream.Length)
            {
                replay = null;
                return false;
            }
            return true;
        }
        catch (Exception error) when (error is IOException or ArgumentException or FormatException)
        {
            return false;
        }
    }

    private static Vec3 ReadVector(BinaryReader reader) =>
        new(reader.ReadDouble(), reader.ReadDouble(), reader.ReadDouble());

    private static void WriteVector(BinaryWriter writer, Vec3 v)
    {
        writer.Write(v.X);
        writer.Write(v.Y);
        writer.Write(v.Z);
    }

    private static GlobeReplayFrame ReadGlobe(BinaryReader reader) => new(
        reader.ReadString(), reader.ReadString(), reader.ReadString(), reader.ReadString(),
        reader.ReadInt64(), ReadVector(reader), ReadVector(reader), ReadVector(reader),
        ReadVector(reader), ReadVector(reader), reader.ReadBoolean(),
        reader.ReadDouble(), reader.ReadDouble(), reader.ReadString());

    private static void WriteGlobe(BinaryWriter writer, GlobeReplayFrame globe)
    {
        writer.Write(globe.Frame);
        writer.Write(globe.VerticalDatum);
        writer.Write(globe.GeoidSha256);
        writer.Write(globe.TerrainIdentity);
        writer.Write(globe.OriginEpoch);
        WriteVector(writer, globe.Position);
        WriteVector(writer, globe.Velocity);
        WriteVector(writer, globe.Forward);
        WriteVector(writer, globe.Right);
        WriteVector(writer, globe.Down);
        writer.Write(globe.RadialGravity);
        writer.Write(globe.Gear);
        writer.Write(globe.Flap);
        writer.Write(globe.Loadout);
    }

    private static bool Finite(Vec3 v) =>
        double.IsFinite(v.X) && double.IsFinite(v.Y) && double.IsFinite(v.Z);

    private static bool ValidGlobe(GlobeReplayFrame globe) =>
        globe.Frame == GlobeReplayFrame.Ecef && globe.VerticalDatum == GlobeReplayFrame.Egm2008
        && globe.GeoidSha256.Length == 64 && System.Linq.Enumerable.All(globe.GeoidSha256, Uri.IsHexDigit)
        && globe.TerrainIdentity.Length > 0 && globe.OriginEpoch >= 0
        && Finite(globe.Position) && globe.Position.Length is > 6_000_000 and < 7_000_000
        && Finite(globe.Velocity) && Unit(globe.Forward) && Unit(globe.Right) && Unit(globe.Down)
        && Vec3.Cross(globe.Forward, globe.Right).Dot(globe.Down) > 0.999
        && globe.Gear is >= 0 and <= 1 && globe.Flap is >= 0 and <= 1;

    private static bool Unit(Vec3 v) => Finite(v) && v.LengthSquared is > 0.999 and < 1.001;

    private static void WriteState(BinaryWriter writer, AircraftState state)
    {
        writer.Write(state.Position.X);
        writer.Write(state.Position.Y);
        writer.Write(state.Position.Z);
        writer.Write(state.VelocityEnu.X);
        writer.Write(state.VelocityEnu.Y);
        writer.Write(state.VelocityEnu.Z);
        writer.Write(state.Orientation.X);
        writer.Write(state.Orientation.Y);
        writer.Write(state.Orientation.Z);
        writer.Write(state.Orientation.W);
        writer.Write(state.AngularVelocityBody.X);
        writer.Write(state.AngularVelocityBody.Y);
        writer.Write(state.AngularVelocityBody.Z);
        writer.Write(state.MassKg);
        writer.Write(state.FuelKg);
    }

    private static AircraftState ReadState(BinaryReader reader) => new()
    {
        Position = new Vec3(reader.ReadDouble(), reader.ReadDouble(), reader.ReadDouble()),
        VelocityEnu = new Vec3(reader.ReadDouble(), reader.ReadDouble(), reader.ReadDouble()),
        Orientation = new Quat(
            reader.ReadDouble(), reader.ReadDouble(), reader.ReadDouble(), reader.ReadDouble()),
        AngularVelocityBody = new Vec3(
            reader.ReadDouble(), reader.ReadDouble(), reader.ReadDouble()),
        MassKg = reader.ReadDouble(),
        FuelKg = reader.ReadDouble(),
    };
}
