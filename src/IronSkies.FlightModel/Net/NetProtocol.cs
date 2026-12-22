using System.Buffers.Binary;
using System.Text;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>One client input frame. Sequence numbers let the server drop stale packets.</summary>
public readonly record struct NetControlFrame(uint Sequence, uint AckTick, Controls Controls);

/// <summary>Wire state for one aircraft.</summary>
public sealed class NetPlayerState
{
    public byte PlayerId;

    /// <summary>0 = Spitfire LF Mk IX, 1 = Bf 109 G-6.</summary>
    public byte AircraftType;
    public double Health;
    public byte EngineDamage;
    public byte ControlDamage;
    public byte FuelDamage;
    public byte Fire;
    public Vec3 Position;
    public Quat Orientation = Quat.Identity;
    public Vec3 Velocity;
    public Vec3 AngularVelocity;
    public double Rpm;
    public double Flap;
    public double Gear;

    /// <summary>
    /// Per-engine state carried only by multi-engine snapshot messages. Empty means
    /// the legacy single-engine message: use <see cref="Rpm"/>.
    /// </summary>
    public double[] EngineRpm = Array.Empty<double>();
    public byte[] EngineDamagePerEngine = Array.Empty<byte>();
    public bool[] EngineFeathered = Array.Empty<bool>();

    /// <summary>
    /// Per-engine flame-out flag (turbojet only, spec 0011 S3). Parallel to
    /// <see cref="EngineFeathered"/>; the two share the per-engine flags byte on the wire
    /// (bit 0 feathered, bit 1 flamed out), so the block size is unchanged and every
    /// piston snapshot is byte-identical.
    /// </summary>
    public bool[] EngineFlamedOut = Array.Empty<bool>();

    public static NetPlayerState FromSimulator(
        byte playerId, AircraftSimulator sim, byte aircraftType = 0)
    {
        int engines = sim.EngineCount;
        var state = new NetPlayerState
        {
            PlayerId = playerId,
            AircraftType = aircraftType,
            Health = sim.Health,
            EngineDamage = DamageByte(sim.Damage.EngineDamage),
            ControlDamage = DamageByte(sim.Damage.ControlDamage),
            FuelDamage = DamageByte(sim.Damage.FuelDamage),
            Fire = DamageByte(sim.Damage.Fire),
            Position = sim.State.Position,
            Orientation = sim.State.Orientation,
            Velocity = sim.State.VelocityEnu,
            AngularVelocity = sim.State.AngularVelocityBody,
            Flap = sim.FlapPosition,
            Gear = sim.GearPosition,
        };

        if (engines <= 1)
        {
            state.Rpm = sim.EngineRpm;
            return state;
        }

        state.EngineRpm = new double[engines];
        state.EngineDamagePerEngine = new byte[engines];
        state.EngineFeathered = new bool[engines];
        state.EngineFlamedOut = new bool[engines];
        double total = 0.0;
        for (int i = 0; i < engines; i++)
        {
            state.EngineRpm[i] = sim.EngineRpmAt(i);
            state.EngineDamagePerEngine[i] = DamageByte(sim.Damage.EngineDamageAt(i));
            state.EngineFeathered[i] = sim.EngineFeatheredAt(i);
            state.EngineFlamedOut[i] = sim.EngineFlamedOutAt(i);
            total += state.EngineRpm[i];
        }

        state.Rpm = total / engines;
        return state;
    }

    private static byte DamageByte(double value) =>
        (byte)System.Math.Round(System.Math.Clamp(value, 0.0, 1.0) * 255.0);
}

/// <summary>A server snapshot of every aircraft.</summary>
public sealed class NetSnapshot
{
    public uint Tick;
    public byte SelfId;
    public Vec3 Anchor;
    public NetPlayerState[] Players = Array.Empty<NetPlayerState>();
}

/// <summary>
/// Wire weather (spec 0012 step 7): the full preset parameters (so the client uses
/// bit-identical doubles, not a name lookup that could differ) plus the per-session
/// turbulence seed. The per-aircraft gust seed is derived from the session seed and the
/// player id on both sides, so the client's predicted gust stream matches the server's.
///
/// <para><b>Visibility (spec 0015 remaining work 3).</b> The optional meteorological
/// visibility and haze-layer top are carried as two extra doubles at the end of the
/// message (NaN = absent). A message without them (the pre-spec layout) still parses —
/// the fields default to <see langword="null"/> and the client uses the altitude-only
/// view-range curve. Visual only; never fed to the simulator.</para>
/// </summary>
public sealed class NetWeather
{
    public string PresetName = "";
    public double SurfaceWindSpeedMs;
    public double SurfaceWindDirectionDeg;
    public double ShearExponent;
    public double GradientHeightM;
    public double SurfaceTurbulence;
    public double TurbulenceScaleHeightM;
    public double TurbulenceFloor;
    public ulong SessionSeed;

    /// <summary>Optional meteorological visibility (km); <see langword="null"/> when absent.</summary>
    public double? VisibilityKm;

    /// <summary>Optional haze-layer top (m AGL); <see langword="null"/> when absent.</summary>
    public double? HazeTopM;

    /// <summary>Rebuilds the immutable <see cref="Atmosphere.WeatherPreset"/> from the wire values.</summary>
    public Atmosphere.WeatherPreset ToPreset() =>
        new(PresetName, SurfaceWindSpeedMs, SurfaceWindDirectionDeg, ShearExponent,
            GradientHeightM, SurfaceTurbulence, TurbulenceScaleHeightM, TurbulenceFloor,
            VisibilityKm, HazeTopM);
}

/// <summary>
/// Full continental regional weather-map wire payload (spec 0024 Phase 2).
/// Carries the baseline preset, metadata, session seed, cloud layers, precipitation
/// parameters, and all <see cref="WeatherRegion"/> cells in full IEEE-754 double
/// precision so any client evaluates bit-identical weather even without the preset
/// JSON file on disk.
/// </summary>
public sealed class NetWeatherMap
{
    public const byte WireVersion = 1;
    public const int MaxCloudLayersPerScope = 64;
    public const int MaxStringBytes = 4096;

    public string PresetName = "";
    public string DisplayName = "";
    public string? Summary;
    public string? Season;
    public ulong SessionSeed;
    public double SurfaceWindSpeedMs;
    public double SurfaceWindDirectionDeg;
    public double ShearExponent;
    public double GradientHeightM;
    public double SurfaceTurbulence;
    public double TurbulenceScaleHeightM;
    public double TurbulenceFloor;
    public double? VisibilityKm;
    public double? HazeTopM;
    public double SurfaceTemperatureOffsetC;
    public double? FreezingLevelMslM;
    public CloudLayerSpec[] CloudLayers = Array.Empty<CloudLayerSpec>();
    public PrecipitationKind? ExplicitPrecipitationKind;
    public double PrecipitationIntensity;
    public double ThunderstormActivity;
    public WeatherRegion[] Regions = Array.Empty<WeatherRegion>();

    /// <summary>Rebuilds the immutable <see cref="Atmosphere.WeatherPreset"/> from the wire values.</summary>
    public Atmosphere.WeatherPreset ToPreset() =>
        new(
            PresetName,
            SurfaceWindSpeedMs,
            SurfaceWindDirectionDeg,
            ShearExponent,
            GradientHeightM,
            SurfaceTurbulence,
            TurbulenceScaleHeightM,
            TurbulenceFloor,
            VisibilityKm,
            HazeTopM,
            Season,
            DisplayName,
            Summary,
            SurfaceTemperatureOffsetC,
            FreezingLevelMslM,
            CloudLayers,
            ExplicitPrecipitationKind,
            PrecipitationIntensity,
            ThunderstormActivity,
            Regions);
}

/// <summary>
/// One defensive-gun fire event (spec 0011 S2b goal 4): the firing aircraft, the mount and
/// the round's muzzle position and direction, so a client can draw the tracer and muzzle
/// flash for a bomber it does not simulate. The gunner AI is server-owned; this is the only
/// new wire message S2b adds, and it leaves every existing layout byte-identical (a new type
/// constant, the <see cref="NetProtocol.TypeInputStores"/> precedent). Full doubles keep the
/// muzzle/direction bit-identical to the server's.
/// </summary>
public sealed class NetGunnerFire
{
    public byte ShooterId;
    public byte MountIndex;
    public Vec3 MuzzlePosition;
    public Vec3 Direction;
}

/// <summary>
/// Little-endian wire format shared by client and server. Inputs and snapshots are
/// unreliable; the welcome is reliable. All values are float32 on the wire and widened
/// back to double in the simulation.
/// </summary>
public static class NetProtocol
{
    public const byte TypeInput = 1;
    public const byte TypeWelcome = 2;
    public const byte TypeSnapshot = 3;
    public const byte TypeSnapshotDelta = 4;
    public const byte TypeAuthRequest = 5;
    public const byte TypeAuthResponse = 6;
    public const byte TypeAuthFailed = 7;
    public const byte TypeJoinRequest = 8;

    /// <summary>Full snapshot with a per-player engine block (multi-engine aircraft).</summary>
    public const byte TypeSnapshotMulti = 9;

    /// <summary>Delta snapshot with a per-player engine block.</summary>
    public const byte TypeSnapshotDeltaMulti = 10;

    /// <summary>
    /// Server → client weather (reliable): the session's weather preset (full
    /// parameters, so the client uses bit-identical doubles) and the per-session
    /// turbulence seed. Sent once after the welcome; the existing welcome/snapshot
    /// layouts are byte-identical (spec 0012 step 7).
    /// </summary>
    public const byte TypeWeather = 11;

    /// <summary>
    /// Client → server input that also carries the store <c>Release</c>/<c>Jettison</c>
    /// buttons (spec 0011 S5 goal 4). The 12 control float32 values are unchanged, so the
    /// message is the type-1 <see cref="TypeInput"/> plus two flag bytes; a new type keeps
    /// every existing 57-byte type-1 packet byte-identical and decodable (the type-9/10
    /// precedent). <see cref="TryDecodeInputStores"/> also accepts a legacy type-1 packet
    /// (release/jettison = false), so an old client and a new server interoperate.
    /// </summary>
    public const byte TypeInputStores = 12;

    /// <summary>
    /// Server → client defensive-gun fire event (spec 0011 S2b goal 4): the firing
    /// aircraft, mount and the round's muzzle position/direction, so a client can draw the
    /// tracer and muzzle flash for a bomber it does not simulate. A new type constant only —
    /// every existing message layout stays byte-identical (the <see cref="TypeInputStores"/>
    /// precedent). The gunner AI is server-owned; this carries the result, not the AI.
    /// </summary>
    public const byte TypeGunnerFire = 13;

    /// <summary>
    /// Client → server input carrying all three trim axes. A new type keeps the legacy
    /// type-1 and type-12 layouts byte-identical; the decoder accepts both older types
    /// with aileron and rudder trim defaulting to zero.
    /// </summary>
    public const byte TypeInputTrim = 14;

    /// <summary>
    /// Client → server input carrying all three trim axes, differential wheel brakes
    /// (<c>BrakeLeft</c>, <c>BrakeRight</c>), and store flags (spec 0023 phase 5).
    /// A new type keeps legacy types 1, 12, and 14 byte-identical; the decoder accepts
    /// all older input types with differential brakes defaulting to zero.
    /// </summary>
    public const byte TypeInputBrakes = 15;

    /// <summary>
    /// Server → client full regional weather-map preset (spec 0024 Phase 2, reliable).
    /// Carries complete baseline + regional cells + clouds + precipitation + session seed
    /// in full doubles. Uses type 25 to avoid colliding with types 1..14 here, 15..17 in
    /// <see cref="GlobeNetProtocol"/>, and 18..24 in <see cref="DestructionNetProtocol"/>.
    /// Legacy <see cref="TypeWeather"/> (11) stays unchanged for older clients.
    /// </summary>
    public const byte TypeWeatherMap = 25;

    /// <summary>
    /// Client → server optional callsign identity (reliable, Channel 0, sent only when
    /// configured). Additive type 26 leaves all legacy types 1..25 byte-identical.
    /// </summary>
    public const byte TypeCallsign = 26;

    /// <summary>
    /// Server → client operator notice / kick-ban reason text (reliable, Channel 0).
    /// Additive type 27 leaves all legacy types 1..25 byte-identical.
    /// </summary>
    public const byte TypeServerNotice = 27;

    /// <summary>
    /// Server → client session celestial time-of-day (reliable, Channel 0).
    /// Additive type 28 leaves all legacy types 1..27 byte-identical.
    /// </summary>
    public const byte TypeSessionTime = 28;

    /// <summary>
    /// Server → client event-driven 32-part structural damage & systems delta (reliable, Channel 0).
    /// Fixed 44 bytes (&lt;= 45 B ADR-0020 wire budget). Leaves types 1..28 byte-identical.
    /// </summary>
    public const byte TypeAirframeDamage = 29;
    public const int AirframeDamageSize = 44;

    public const byte AuthFailWrongPassword = 1;
    public const byte AuthFailBanned = 6;
    public const byte AuthFailNotWhitelisted = 7;
    public const byte AuthFailKicked = 8;
    public const int MaxServerNoticeUtf8Bytes = 255;

    private const int GunnerFireSize = 1 + 1 + 1 + 3 * 8 + 3 * 8;

    private const int InputSize = 1 + 4 + 4 + 12 * 4;
    private const int PlayerStateSize = 1 + 1 + 4 + 4 + 3 * 4 + 4 * 4 + 3 * 4 + 3 * 4 + 3 * 4;
    private const int WelcomeHeader = 1 + 1;

    // Compact snapshot: quantised pose, smallest-three quaternion, scaled health/RPM.
    private const int SnapshotHeader = 1 + 4 + 1 + 1 + 12;
    private const int CompactPlayerSize = 1 + 1 + 2 + 4 + 6 + 7 + 2 + 1 + 1;
    private const int SelfExtraSize = 6 + 3;
    private const double PositionScale = 2.0;      // 0.5 m
    private const double VelocityScale = 20.0;     // 0.05 m/s
    private const double RateScale = 20.0;         // 0.05 rad/s

    public static byte[] EncodeInput(in NetControlFrame frame)
    {
        byte[] data = new byte[InputSize];
        Span<byte> span = data;
        span[0] = TypeInput;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(1), frame.Sequence);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(5), frame.AckTick);

        int offset = 9;
        Controls c = frame.Controls;
        Write(span, ref offset, c.Elevator);
        Write(span, ref offset, c.Aileron);
        Write(span, ref offset, c.Rudder);
        Write(span, ref offset, c.Throttle);
        Write(span, ref offset, c.Flaps);
        Write(span, ref offset, c.GearDown);
        Write(span, ref offset, c.Brake);
        Write(span, ref offset, c.Radiator);
        Write(span, ref offset, c.TrimElevator);
        Write(span, ref offset, c.Mixture);
        Write(span, ref offset, c.Fire ? 1.0 : 0.0);
        Write(span, ref offset, c.Extinguish ? 1.0 : 0.0);
        return data;
    }

    public static bool TryDecodeInput(byte[] data, out NetControlFrame frame)
    {
        frame = default;
        if (data.Length < InputSize || data[0] != TypeInput)
        {
            return false;
        }

        Span<byte> span = data;
        uint sequence = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(1));
        uint ackTick = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(5));
        int offset = 9;
        var c = new Controls(
            Elevator: Read(span, ref offset),
            Aileron: Read(span, ref offset),
            Rudder: Read(span, ref offset),
            Throttle: Read(span, ref offset),
            Flaps: Read(span, ref offset),
            GearDown: Read(span, ref offset),
            Brake: Read(span, ref offset),
            Radiator: Read(span, ref offset),
            TrimElevator: Read(span, ref offset),
            Mixture: Read(span, ref offset),
            Fire: Read(span, ref offset) > 0.5,
            Extinguish: Read(span, ref offset) > 0.5);

        if (!double.IsFinite(c.Elevator) || !double.IsFinite(c.Aileron)
            || !double.IsFinite(c.Rudder) || !double.IsFinite(c.Throttle)
            || !double.IsFinite(c.Flaps) || !double.IsFinite(c.GearDown)
            || !double.IsFinite(c.Brake) || !double.IsFinite(c.Radiator)
            || !double.IsFinite(c.TrimElevator) || !double.IsFinite(c.Mixture))
        {
            // A client must never be able to poison the authoritative state with NaNs.
            return false;
        }

        frame = new NetControlFrame(sequence, ackTick, c.Clamped());
        return true;
    }

    private const int InputStoresSize = 1 + 4 + 4 + 12 * 4 + 2;

    /// <summary>
    /// Encodes a type-12 input frame: the 12 control float32 values (identical to
    /// <see cref="TypeInput"/>) plus the <c>Release</c> and <c>Jettison</c> flag bytes
    /// (spec 0011 S5 goal 4). The type-1 layout is untouched.
    /// </summary>
    public static byte[] EncodeInputStores(in NetControlFrame frame)
    {
        byte[] data = new byte[InputStoresSize];
        Span<byte> span = data;
        span[0] = TypeInputStores;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(1), frame.Sequence);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(5), frame.AckTick);

        int offset = 9;
        Controls c = frame.Controls;
        Write(span, ref offset, c.Elevator);
        Write(span, ref offset, c.Aileron);
        Write(span, ref offset, c.Rudder);
        Write(span, ref offset, c.Throttle);
        Write(span, ref offset, c.Flaps);
        Write(span, ref offset, c.GearDown);
        Write(span, ref offset, c.Brake);
        Write(span, ref offset, c.Radiator);
        Write(span, ref offset, c.TrimElevator);
        Write(span, ref offset, c.Mixture);
        Write(span, ref offset, c.Fire ? 1.0 : 0.0);
        Write(span, ref offset, c.Extinguish ? 1.0 : 0.0);
        span[offset++] = c.Release ? (byte)1 : (byte)0;
        span[offset++] = c.Jettison ? (byte)1 : (byte)0;
        return data;
    }

    /// <summary>
    /// Decodes a type-12 input frame, or falls back to a legacy type-1 frame (release and
    /// jettison default to false) so an old client stays decodable (spec 0011 S5 goal 4).
    /// </summary>
    public static bool TryDecodeInputStores(byte[] data, out NetControlFrame frame)
    {
        frame = default;
        if (data.Length < InputStoresSize || data[0] != TypeInputStores)
        {
            return TryDecodeInput(data, out frame);
        }

        Span<byte> span = data;
        uint sequence = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(1));
        uint ackTick = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(5));
        int offset = 9;
        var c = new Controls(
            Elevator: Read(span, ref offset),
            Aileron: Read(span, ref offset),
            Rudder: Read(span, ref offset),
            Throttle: Read(span, ref offset),
            Flaps: Read(span, ref offset),
            GearDown: Read(span, ref offset),
            Brake: Read(span, ref offset),
            Radiator: Read(span, ref offset),
            TrimElevator: Read(span, ref offset),
            Mixture: Read(span, ref offset),
            Fire: Read(span, ref offset) > 0.5,
            Extinguish: Read(span, ref offset) > 0.5,
            Release: span[offset] != 0,
            Jettison: span[offset + 1] != 0);

        if (!double.IsFinite(c.Elevator) || !double.IsFinite(c.Aileron)
            || !double.IsFinite(c.Rudder) || !double.IsFinite(c.Throttle)
            || !double.IsFinite(c.Flaps) || !double.IsFinite(c.GearDown)
            || !double.IsFinite(c.Brake) || !double.IsFinite(c.Radiator)
            || !double.IsFinite(c.TrimElevator) || !double.IsFinite(c.Mixture))
        {
            return false;
        }

        frame = new NetControlFrame(sequence, ackTick, c.Clamped());
        return true;
    }

    private const int InputTrimSize = 1 + 4 + 4 + 14 * 4 + 2;

    /// <summary>
    /// Encodes all three trim axes and store flags. Type 14 leaves both older input
    /// layouts unchanged.
    /// </summary>
    public static byte[] EncodeInputTrim(in NetControlFrame frame)
    {
        byte[] data = new byte[InputTrimSize];
        Span<byte> span = data;
        span[0] = TypeInputTrim;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(1), frame.Sequence);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(5), frame.AckTick);

        int offset = 9;
        Controls c = frame.Controls;
        Write(span, ref offset, c.Elevator);
        Write(span, ref offset, c.Aileron);
        Write(span, ref offset, c.Rudder);
        Write(span, ref offset, c.Throttle);
        Write(span, ref offset, c.Flaps);
        Write(span, ref offset, c.GearDown);
        Write(span, ref offset, c.Brake);
        Write(span, ref offset, c.Radiator);
        Write(span, ref offset, c.TrimElevator);
        Write(span, ref offset, c.TrimAileron);
        Write(span, ref offset, c.TrimRudder);
        Write(span, ref offset, c.Mixture);
        Write(span, ref offset, c.Fire ? 1.0 : 0.0);
        Write(span, ref offset, c.Extinguish ? 1.0 : 0.0);
        span[offset++] = c.Release ? (byte)1 : (byte)0;
        span[offset] = c.Jettison ? (byte)1 : (byte)0;
        return data;
    }

    /// <summary>
    /// Decodes type 14, or a legacy type-1/type-12 input whose aileron and rudder trim
    /// defaults to zero.
    /// </summary>
    public static bool TryDecodeInputTrim(byte[] data, out NetControlFrame frame)
    {
        frame = default;
        if (data.Length != InputTrimSize || data[0] != TypeInputTrim)
        {
            return TryDecodeInputStores(data, out frame);
        }

        Span<byte> span = data;
        uint sequence = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(1));
        uint ackTick = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(5));
        int offset = 9;
        var c = new Controls(
            Elevator: Read(span, ref offset),
            Aileron: Read(span, ref offset),
            Rudder: Read(span, ref offset),
            Throttle: Read(span, ref offset),
            Flaps: Read(span, ref offset),
            GearDown: Read(span, ref offset),
            Brake: Read(span, ref offset),
            Radiator: Read(span, ref offset),
            TrimElevator: Read(span, ref offset),
            TrimAileron: Read(span, ref offset),
            TrimRudder: Read(span, ref offset),
            Mixture: Read(span, ref offset),
            Fire: Read(span, ref offset) > 0.5,
            Extinguish: Read(span, ref offset) > 0.5,
            Release: span[offset] != 0,
            Jettison: span[offset + 1] != 0);

        if (!double.IsFinite(c.Elevator) || !double.IsFinite(c.Aileron)
            || !double.IsFinite(c.Rudder) || !double.IsFinite(c.Throttle)
            || !double.IsFinite(c.Flaps) || !double.IsFinite(c.GearDown)
            || !double.IsFinite(c.Brake) || !double.IsFinite(c.Radiator)
            || !double.IsFinite(c.TrimElevator) || !double.IsFinite(c.TrimAileron)
            || !double.IsFinite(c.TrimRudder) || !double.IsFinite(c.Mixture))
        {
            return false;
        }

        frame = new NetControlFrame(sequence, ackTick, c.Clamped());
        return true;
    }

    private const int InputBrakesSize = 1 + 4 + 4 + 16 * 4 + 2;

    /// <summary>
    /// Encodes all three trim axes, differential wheel brakes (<c>BrakeLeft</c>,
    /// <c>BrakeRight</c>), and store flags. Type 15 leaves older input layouts
    /// (types 1, 12, and 14) byte-identical.
    /// </summary>
    public static byte[] EncodeInputBrakes(in NetControlFrame frame)
    {
        byte[] data = new byte[InputBrakesSize];
        Span<byte> span = data;
        span[0] = TypeInputBrakes;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(1), frame.Sequence);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(5), frame.AckTick);

        int offset = 9;
        Controls c = frame.Controls;
        Write(span, ref offset, c.Elevator);
        Write(span, ref offset, c.Aileron);
        Write(span, ref offset, c.Rudder);
        Write(span, ref offset, c.Throttle);
        Write(span, ref offset, c.Flaps);
        Write(span, ref offset, c.GearDown);
        Write(span, ref offset, c.Brake);
        Write(span, ref offset, c.Radiator);
        Write(span, ref offset, c.TrimElevator);
        Write(span, ref offset, c.TrimAileron);
        Write(span, ref offset, c.TrimRudder);
        Write(span, ref offset, c.Mixture);
        Write(span, ref offset, c.Fire ? 1.0 : 0.0);
        Write(span, ref offset, c.Extinguish ? 1.0 : 0.0);
        Write(span, ref offset, c.BrakeLeft);
        Write(span, ref offset, c.BrakeRight);
        span[offset++] = c.Release ? (byte)1 : (byte)0;
        span[offset] = c.Jettison ? (byte)1 : (byte)0;
        return data;
    }

    /// <summary>
    /// Decodes type 15, or falls back to legacy type 14 / 12 / 1 input whose
    /// differential brakes default to zero.
    /// </summary>
    public static bool TryDecodeInputBrakes(byte[] data, out NetControlFrame frame)
    {
        frame = default;
        if (data.Length != InputBrakesSize || data[0] != TypeInputBrakes)
        {
            return TryDecodeInputTrim(data, out frame);
        }

        Span<byte> span = data;
        uint sequence = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(1));
        uint ackTick = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(5));
        int offset = 9;
        var c = new Controls(
            Elevator: Read(span, ref offset),
            Aileron: Read(span, ref offset),
            Rudder: Read(span, ref offset),
            Throttle: Read(span, ref offset),
            Flaps: Read(span, ref offset),
            GearDown: Read(span, ref offset),
            Brake: Read(span, ref offset),
            Radiator: Read(span, ref offset),
            TrimElevator: Read(span, ref offset),
            TrimAileron: Read(span, ref offset),
            TrimRudder: Read(span, ref offset),
            Mixture: Read(span, ref offset),
            Fire: Read(span, ref offset) > 0.5,
            Extinguish: Read(span, ref offset) > 0.5,
            BrakeLeft: Read(span, ref offset),
            BrakeRight: Read(span, ref offset),
            Release: span[offset] != 0,
            Jettison: span[offset + 1] != 0);

        if (!double.IsFinite(c.Elevator) || !double.IsFinite(c.Aileron)
            || !double.IsFinite(c.Rudder) || !double.IsFinite(c.Throttle)
            || !double.IsFinite(c.Flaps) || !double.IsFinite(c.GearDown)
            || !double.IsFinite(c.Brake) || !double.IsFinite(c.Radiator)
            || !double.IsFinite(c.TrimElevator) || !double.IsFinite(c.TrimAileron)
            || !double.IsFinite(c.TrimRudder) || !double.IsFinite(c.Mixture)
            || !double.IsFinite(c.BrakeLeft) || !double.IsFinite(c.BrakeRight))
        {
            return false;
        }

        frame = new NetControlFrame(sequence, ackTick, c.Clamped());
        return true;
    }

    public static byte[] EncodeJoinRequest(byte aircraftType)
    {
        return new[] { TypeJoinRequest, aircraftType };
    }

    public static bool TryDecodeJoinRequest(byte[] data, out byte aircraftType)
    {
        aircraftType = 0;
        if (data.Length != 2 || data[0] != TypeJoinRequest)
        {
            return false;
        }

        aircraftType = data[1];
        return true;
    }

    /// <summary>Encodes one defensive-gun fire event (spec 0011 S2b goal 4), full doubles.</summary>
    public static byte[] EncodeGunnerFire(in NetGunnerFire fire)
    {
        byte[] data = new byte[GunnerFireSize];
        Span<byte> span = data;
        span[0] = TypeGunnerFire;
        span[1] = fire.ShooterId;
        span[2] = fire.MountIndex;
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(3), fire.MuzzlePosition.X);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(11), fire.MuzzlePosition.Y);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(19), fire.MuzzlePosition.Z);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(27), fire.Direction.X);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(35), fire.Direction.Y);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(43), fire.Direction.Z);
        return data;
    }

    public static bool TryDecodeGunnerFire(byte[] data, out NetGunnerFire fire)
    {
        fire = new NetGunnerFire();
        if (data.Length != GunnerFireSize || data[0] != TypeGunnerFire)
        {
            return false;
        }

        Span<byte> span = data;
        fire.ShooterId = span[1];
        fire.MountIndex = span[2];
        fire.MuzzlePosition = new Vec3(
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(3)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(11)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(19)));
        fire.Direction = new Vec3(
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(27)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(35)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(43)));
        return true;
    }

    public static byte[] EncodeAuthRequest(byte[] salt)
    {
        if (salt.Length != NetAuth.SaltSize)
        {
            throw new ArgumentException("Unexpected salt length.", nameof(salt));
        }

        byte[] data = new byte[1 + NetAuth.SaltSize];
        data[0] = TypeAuthRequest;
        salt.CopyTo(data, 1);
        return data;
    }

    public static bool TryDecodeAuthRequest(byte[] data, out byte[] salt)
    {
        salt = Array.Empty<byte>();
        if (data.Length != 1 + NetAuth.SaltSize || data[0] != TypeAuthRequest)
        {
            return false;
        }

        salt = data.AsSpan(1, NetAuth.SaltSize).ToArray();
        return true;
    }

    public static byte[] EncodeAuthResponse(byte[] hash)
    {
        if (hash.Length != NetAuth.HashSize)
        {
            throw new ArgumentException("Unexpected hash length.", nameof(hash));
        }

        byte[] data = new byte[1 + NetAuth.HashSize];
        data[0] = TypeAuthResponse;
        hash.CopyTo(data, 1);
        return data;
    }

    public static bool TryDecodeAuthResponse(byte[] data, out byte[] hash)
    {
        hash = Array.Empty<byte>();
        if (data.Length != 1 + NetAuth.HashSize || data[0] != TypeAuthResponse)
        {
            return false;
        }

        hash = data.AsSpan(1, NetAuth.HashSize).ToArray();
        return true;
    }

    public static byte[] EncodeAuthFailed(byte reason)
    {
        return new[] { TypeAuthFailed, reason };
    }

    public static bool TryDecodeAuthFailed(byte[] data, out byte reason)
    {
        reason = 0;
        if (data.Length != 2 || data[0] != TypeAuthFailed)
        {
            return false;
        }

        reason = data[1];
        return true;
    }

    public static byte[] EncodeCallsign(string callsign)
    {
        if (!NetAccessControl.TryNormalizeCallsign(callsign, out string normalized))
        {
            throw new ArgumentException("Callsign must be 1..64 UTF-8 bytes without control characters.",
                nameof(callsign));
        }

        byte[] utf8 = Encoding.UTF8.GetBytes(normalized);
        byte[] data = new byte[2 + utf8.Length];
        data[0] = TypeCallsign;
        data[1] = (byte)utf8.Length;
        utf8.CopyTo(data, 2);
        return data;
    }

    public static bool TryDecodeCallsign(byte[] data, out string callsign)
    {
        callsign = string.Empty;
        if (data.Length < 3 || data[0] != TypeCallsign)
        {
            return false;
        }

        int len = data[1];
        if (len < 1 || len > NetAccessControl.MaxCallsignUtf8Bytes || data.Length != 2 + len)
        {
            return false;
        }

        string raw = Encoding.UTF8.GetString(data, 2, len);
        if (!NetAccessControl.TryNormalizeCallsign(raw, out string normalized))
        {
            return false;
        }

        callsign = normalized;
        return true;
    }

    public static byte[] EncodeServerNotice(string message)
    {
        if (string.IsNullOrWhiteSpace(message))
        {
            throw new ArgumentException("Notice message cannot be empty.", nameof(message));
        }

        string trimmed = message.Trim();
        byte[] utf8 = Encoding.UTF8.GetBytes(trimmed);
        int len = System.Math.Min(utf8.Length, MaxServerNoticeUtf8Bytes);
        if (len < utf8.Length && (utf8[len] & 0b1100_0000) == 0b1000_0000)
        {
            // Back out of a split multi-byte UTF-8 sequence (continuation bytes + lead byte).
            while (len > 0 && (utf8[len - 1] & 0b1100_0000) == 0b1000_0000)
            {
                len--;
            }

            if (len > 0)
            {
                len--;
            }
        }

        if (len == 0)
        {
            throw new ArgumentException("Notice message cannot be empty.", nameof(message));
        }

        byte[] data = new byte[2 + len];
        data[0] = TypeServerNotice;
        data[1] = (byte)len;
        Array.Copy(utf8, 0, data, 2, len);
        return data;
    }

    public static bool TryDecodeServerNotice(byte[] data, out string message)
    {
        message = string.Empty;
        if (data.Length < 3 || data[0] != TypeServerNotice)
        {
            return false;
        }

        int len = data[1];
        if (len < 1 || data.Length != 2 + len)
        {
            return false;
        }

        message = Encoding.UTF8.GetString(data, 2, len);
        return true;
    }

    // Weather (spec 0012 step 7): one reliable message after the welcome. The full
    // preset is sent as 7 doubles (bit-exact) plus the per-session seed, so the client
    // reconstructs the identical preset and the identical per-aircraft gust seed.
    // Spec 0015 remaining work 3 appends the optional visibility + haze-top as two more
    // doubles (NaN = absent); the length check keeps the pre-spec layout decodable.
    private const int WeatherDoubleCount = 7;
    private const int WeatherFixedSize = 1 + 1 + WeatherDoubleCount * 8 + 8;
    private const int WeatherExtraDoubleCount = 2;
    private const int WeatherExtraSize = WeatherExtraDoubleCount * 8;

    public static byte[] EncodeWeather(WeatherPreset preset, ulong sessionSeed)
    {
        ArgumentNullException.ThrowIfNull(preset);
        byte[] nameBytes = Encoding.UTF8.GetBytes(preset.Name);
        if (nameBytes.Length == 0 || nameBytes.Length > 255)
        {
            throw new ArgumentException("Weather preset name must be 1..255 UTF-8 bytes.",
                nameof(preset));
        }

        byte[] data = new byte[WeatherFixedSize + WeatherExtraSize + nameBytes.Length];
        Span<byte> span = data;
        span[0] = TypeWeather;
        span[1] = (byte)nameBytes.Length;
        nameBytes.CopyTo(span.Slice(2));
        int offset = 2 + nameBytes.Length;
        WriteDouble(span, ref offset, preset.SurfaceWindSpeedMs);
        WriteDouble(span, ref offset, preset.SurfaceWindDirectionDeg);
        WriteDouble(span, ref offset, preset.ShearExponent);
        WriteDouble(span, ref offset, preset.GradientHeightM);
        WriteDouble(span, ref offset, preset.SurfaceTurbulence);
        WriteDouble(span, ref offset, preset.TurbulenceScaleHeightM);
        WriteDouble(span, ref offset, preset.TurbulenceFloor);
        BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(offset), sessionSeed);
        offset += 8;
        // Optional visibility + haze-top (NaN = absent). The pre-spec layout (no extra
        // doubles) is still accepted by TryDecodeWeather.
        WriteDouble(span, ref offset, preset.VisibilityKm ?? double.NaN);
        WriteDouble(span, ref offset, preset.HazeTopM ?? double.NaN);
        return data;
    }

    public static bool TryDecodeWeather(byte[] data, out NetWeather weather)
    {
        weather = new NetWeather();
        if (data.Length < WeatherFixedSize || data[0] != TypeWeather)
        {
            return false;
        }

        int nameLength = data[1];
        int fixedSize = WeatherFixedSize + nameLength;
        if (nameLength == 0
            || (data.Length != fixedSize && data.Length != fixedSize + WeatherExtraSize))
        {
            return false;
        }

        weather.PresetName = Encoding.UTF8.GetString(data, 2, nameLength);
        int offset = 2 + nameLength;
        weather.SurfaceWindSpeedMs = ReadDouble(data, ref offset);
        weather.SurfaceWindDirectionDeg = ReadDouble(data, ref offset);
        weather.ShearExponent = ReadDouble(data, ref offset);
        weather.GradientHeightM = ReadDouble(data, ref offset);
        weather.SurfaceTurbulence = ReadDouble(data, ref offset);
        weather.TurbulenceScaleHeightM = ReadDouble(data, ref offset);
        weather.TurbulenceFloor = ReadDouble(data, ref offset);
        weather.SessionSeed = BinaryPrimitives.ReadUInt64LittleEndian(data.AsSpan(offset));
        offset += 8;

        if (data.Length == fixedSize + WeatherExtraSize)
        {
            weather.VisibilityKm = ReadNullableDouble(data, ref offset);
            weather.HazeTopM = ReadNullableDouble(data, ref offset);
        }

        return true;
    }

    // Full regional weather-map wire encoding (spec 0024 Phase 2).
    private const int WeatherMapMinHeaderSize = 1 + 1 + 8 + 4 * 2 + 13 * 8 + 1 + 2 + 1;
    private const byte WirePrecipNull = 255;

    public static byte[] EncodeWeatherMap(WeatherPreset preset, ulong sessionSeed)
    {
        ArgumentNullException.ThrowIfNull(preset);

        byte[] nameBytes = EncodeCheckedUtf8(preset.Name, requireNonEmpty: true, nameof(preset));
        byte[] displayBytes = EncodeCheckedUtf8(preset.DisplayName, requireNonEmpty: false, nameof(preset));
        byte[]? summaryBytes = preset.Summary is null
            ? null
            : EncodeCheckedUtf8(preset.Summary, requireNonEmpty: false, nameof(preset));
        byte[]? seasonBytes = preset.Season is null
            ? null
            : EncodeCheckedUtf8(preset.Season, requireNonEmpty: false, nameof(preset));

        if (preset.CloudLayers.Count > NetWeatherMap.MaxCloudLayersPerScope)
        {
            throw new ArgumentException(
                $"Baseline cloud layers exceed {NetWeatherMap.MaxCloudLayersPerScope}.", nameof(preset));
        }

        if (preset.Regions.Count > RegionalWeatherMap.MaxRegions)
        {
            throw new ArgumentException(
                $"Regions exceed {RegionalWeatherMap.MaxRegions}.", nameof(preset));
        }

        var regionNameBytes = new byte[preset.Regions.Count][];
        int totalSize = 1 + 1 + 8
            + 2 + nameBytes.Length
            + 2 + displayBytes.Length
            + 2 + (summaryBytes?.Length ?? 0)
            + 2 + (seasonBytes?.Length ?? 0)
            + 13 * 8 + 1 + 2 + preset.CloudLayers.Count * (3 * 8 + 1)
            + 1;

        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion region = preset.Regions[i];
            if (region.CloudLayers.Count > NetWeatherMap.MaxCloudLayersPerScope)
            {
                throw new ArgumentException(
                    $"Region '{region.Name}' cloud layers exceed {NetWeatherMap.MaxCloudLayersPerScope}.",
                    nameof(preset));
            }

            byte[] rName = EncodeCheckedUtf8(region.Name, requireNonEmpty: true, nameof(preset));
            regionNameBytes[i] = rName;
            totalSize += 2 + rName.Length
                + 18 * 8 + 1 + 2 + region.CloudLayers.Count * (3 * 8 + 1);
        }

        byte[] data = new byte[totalSize];
        Span<byte> span = data;
        int offset = 0;

        span[offset++] = TypeWeatherMap;
        span[offset++] = NetWeatherMap.WireVersion;
        BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(offset), sessionSeed);
        offset += 8;

        WriteUtf8String(span, ref offset, nameBytes);
        WriteUtf8String(span, ref offset, displayBytes);
        WriteNullableUtf8String(span, ref offset, summaryBytes);
        WriteNullableUtf8String(span, ref offset, seasonBytes);

        WriteDouble(span, ref offset, preset.SurfaceWindSpeedMs);
        WriteDouble(span, ref offset, preset.SurfaceWindDirectionDeg);
        WriteDouble(span, ref offset, preset.ShearExponent);
        WriteDouble(span, ref offset, preset.GradientHeightM);
        WriteDouble(span, ref offset, preset.SurfaceTurbulence);
        WriteDouble(span, ref offset, preset.TurbulenceScaleHeightM);
        WriteDouble(span, ref offset, preset.TurbulenceFloor);
        WriteDouble(span, ref offset, preset.VisibilityKm ?? double.NaN);
        WriteDouble(span, ref offset, preset.HazeTopM ?? double.NaN);
        WriteDouble(span, ref offset, preset.SurfaceTemperatureOffsetC);
        WriteDouble(span, ref offset, preset.FreezingLevelMslM ?? double.NaN);
        WriteDouble(span, ref offset, preset.PrecipitationIntensity);
        WriteDouble(span, ref offset, preset.ThunderstormActivity);
        span[offset++] = EncodeNullablePrecipitation(preset.ExplicitPrecipitationKind);
        WriteCloudLayers(span, ref offset, preset.CloudLayers);

        span[offset++] = (byte)preset.Regions.Count;
        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion region = preset.Regions[i];
            WriteUtf8String(span, ref offset, regionNameBytes[i]);
            WriteDouble(span, ref offset, region.LatDeg);
            WriteDouble(span, ref offset, region.LonDeg);
            WriteDouble(span, ref offset, region.InnerRadiusKm);
            WriteDouble(span, ref offset, region.OuterRadiusKm);
            WriteDouble(span, ref offset, region.Weight);
            WriteDouble(span, ref offset, region.SurfaceWindSpeedMs);
            WriteDouble(span, ref offset, region.SurfaceWindDirectionDeg);
            WriteDouble(span, ref offset, region.ShearExponent);
            WriteDouble(span, ref offset, region.GradientHeightM);
            WriteDouble(span, ref offset, region.SurfaceTurbulence);
            WriteDouble(span, ref offset, region.TurbulenceScaleHeightM);
            WriteDouble(span, ref offset, region.TurbulenceFloor);
            WriteDouble(span, ref offset, region.VisibilityKm ?? double.NaN);
            WriteDouble(span, ref offset, region.FogTopMslM ?? double.NaN);
            WriteDouble(span, ref offset, region.SurfaceTemperatureOffsetC);
            WriteDouble(span, ref offset, region.FreezingLevelMslM ?? double.NaN);
            WriteDouble(span, ref offset, region.PrecipitationIntensity);
            WriteDouble(span, ref offset, region.ThunderstormActivity);
            span[offset++] = EncodeNullablePrecipitation(region.ExplicitPrecipitationKind);
            WriteCloudLayers(span, ref offset, region.CloudLayers);
        }

        return data;
    }

    public static bool TryDecodeWeatherMap(byte[]? data, out NetWeatherMap weatherMap)
    {
        weatherMap = new NetWeatherMap();
        if (data is null || data.Length < WeatherMapMinHeaderSize)
        {
            return false;
        }

        if (data[0] != TypeWeatherMap || data[1] != NetWeatherMap.WireVersion)
        {
            return false;
        }

        int offset = 2;
        if (!TryReadUInt64(data, ref offset, out ulong sessionSeed)
            || !TryReadUtf8String(data, ref offset, requireNonEmpty: true, out string presetName)
            || !TryReadUtf8String(data, ref offset, requireNonEmpty: false, out string displayName)
            || !TryReadNullableUtf8String(data, ref offset, out string? summary)
            || !TryReadNullableUtf8String(data, ref offset, out string? season)
            || !TryReadDoubleChecked(data, ref offset, out double baseWindSpeed)
            || !TryReadDoubleChecked(data, ref offset, out double baseWindDir)
            || !TryReadDoubleChecked(data, ref offset, out double baseShear)
            || !TryReadDoubleChecked(data, ref offset, out double baseGradientH)
            || !TryReadDoubleChecked(data, ref offset, out double baseSurfaceTurb)
            || !TryReadDoubleChecked(data, ref offset, out double baseTurbScaleH)
            || !TryReadDoubleChecked(data, ref offset, out double baseTurbFloor)
            || !TryReadNullableDoubleChecked(data, ref offset, out double? baseVisKm)
            || !TryReadNullableDoubleChecked(data, ref offset, out double? baseHazeTopM)
            || !TryReadDoubleChecked(data, ref offset, out double baseTempOffsetC)
            || !TryReadNullableDoubleChecked(data, ref offset, out double? baseFreezingLevel)
            || !TryReadDoubleChecked(data, ref offset, out double basePrecipIntensity)
            || !TryReadDoubleChecked(data, ref offset, out double baseThunderstorm)
            || !TryReadNullablePrecipitation(data, ref offset, out PrecipitationKind? basePrecipKind)
            || !TryReadCloudLayers(data, ref offset, out CloudLayerSpec[] baseCloudLayers)
            || !TryReadByte(data, ref offset, out byte regionCount)
            || regionCount > RegionalWeatherMap.MaxRegions)
        {
            return false;
        }

        var regions = regionCount == 0
            ? Array.Empty<WeatherRegion>()
            : new WeatherRegion[regionCount];

        for (int i = 0; i < regionCount; i++)
        {
            if (!TryReadUtf8String(data, ref offset, requireNonEmpty: true, out string regionName)
                || !TryReadDoubleChecked(data, ref offset, out double latDeg)
                || !TryReadDoubleChecked(data, ref offset, out double lonDeg)
                || !TryReadDoubleChecked(data, ref offset, out double innerRadiusKm)
                || !TryReadDoubleChecked(data, ref offset, out double outerRadiusKm)
                || !TryReadDoubleChecked(data, ref offset, out double weight)
                || !TryReadDoubleChecked(data, ref offset, out double windSpeed)
                || !TryReadDoubleChecked(data, ref offset, out double windDir)
                || !TryReadDoubleChecked(data, ref offset, out double shear)
                || !TryReadDoubleChecked(data, ref offset, out double gradientH)
                || !TryReadDoubleChecked(data, ref offset, out double surfaceTurb)
                || !TryReadDoubleChecked(data, ref offset, out double turbScaleH)
                || !TryReadDoubleChecked(data, ref offset, out double turbFloor)
                || !TryReadNullableDoubleChecked(data, ref offset, out double? visKm)
                || !TryReadNullableDoubleChecked(data, ref offset, out double? fogTopMslM)
                || !TryReadDoubleChecked(data, ref offset, out double tempOffsetC)
                || !TryReadNullableDoubleChecked(data, ref offset, out double? freezingLevel)
                || !TryReadDoubleChecked(data, ref offset, out double precipIntensity)
                || !TryReadDoubleChecked(data, ref offset, out double thunderstorm)
                || !TryReadNullablePrecipitation(data, ref offset, out PrecipitationKind? precipKind)
                || !TryReadCloudLayers(data, ref offset, out CloudLayerSpec[] cloudLayers))
            {
                return false;
            }

            try
            {
                regions[i] = new WeatherRegion(
                    regionName,
                    latDeg,
                    lonDeg,
                    innerRadiusKm,
                    outerRadiusKm,
                    windSpeed,
                    windDir,
                    shear,
                    gradientH,
                    surfaceTurb,
                    turbScaleH,
                    turbFloor,
                    visKm,
                    fogTopMslM,
                    tempOffsetC,
                    freezingLevel,
                    cloudLayers,
                    precipKind,
                    precipIntensity,
                    thunderstorm,
                    weight);
            }
            catch (ArgumentException)
            {
                return false;
            }
        }

        if (offset != data.Length)
        {
            return false;
        }

        weatherMap.PresetName = presetName;
        weatherMap.DisplayName = displayName;
        weatherMap.Summary = summary;
        weatherMap.Season = season;
        weatherMap.SessionSeed = sessionSeed;
        weatherMap.SurfaceWindSpeedMs = baseWindSpeed;
        weatherMap.SurfaceWindDirectionDeg = baseWindDir;
        weatherMap.ShearExponent = baseShear;
        weatherMap.GradientHeightM = baseGradientH;
        weatherMap.SurfaceTurbulence = baseSurfaceTurb;
        weatherMap.TurbulenceScaleHeightM = baseTurbScaleH;
        weatherMap.TurbulenceFloor = baseTurbFloor;
        weatherMap.VisibilityKm = baseVisKm;
        weatherMap.HazeTopM = baseHazeTopM;
        weatherMap.SurfaceTemperatureOffsetC = baseTempOffsetC;
        weatherMap.FreezingLevelMslM = baseFreezingLevel;
        weatherMap.CloudLayers = baseCloudLayers;
        weatherMap.ExplicitPrecipitationKind = basePrecipKind;
        weatherMap.PrecipitationIntensity = basePrecipIntensity;
        weatherMap.ThunderstormActivity = baseThunderstorm;
        weatherMap.Regions = regions;

        try
        {
            _ = weatherMap.ToPreset();
            return true;
        }
        catch (ArgumentException)
        {
            weatherMap = new NetWeatherMap();
            return false;
        }
    }

    private static byte[] EncodeCheckedUtf8(string value, bool requireNonEmpty, string paramName)
    {
        byte[] bytes = Encoding.UTF8.GetBytes(value);
        if (requireNonEmpty && bytes.Length == 0)
        {
            throw new ArgumentException("UTF-8 string must not be empty.", paramName);
        }

        if (bytes.Length > NetWeatherMap.MaxStringBytes)
        {
            throw new ArgumentException(
                $"UTF-8 string exceeds maximum {NetWeatherMap.MaxStringBytes} bytes.", paramName);
        }

        return bytes;
    }

    private static void WriteUtf8String(Span<byte> span, ref int offset, byte[] bytes)
    {
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(offset), (ushort)bytes.Length);
        offset += 2;
        bytes.CopyTo(span.Slice(offset));
        offset += bytes.Length;
    }

    private static void WriteNullableUtf8String(Span<byte> span, ref int offset, byte[]? bytes)
    {
        if (bytes is null)
        {
            BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(offset), ushort.MaxValue);
            offset += 2;
            return;
        }

        WriteUtf8String(span, ref offset, bytes);
    }

    private static byte EncodeNullablePrecipitation(PrecipitationKind? kind) =>
        kind is null ? WirePrecipNull : (byte)kind.Value;

    private static void WriteCloudLayers(
        Span<byte> span, ref int offset, IReadOnlyList<CloudLayerSpec> layers)
    {
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(offset), (ushort)layers.Count);
        offset += 2;
        for (int i = 0; i < layers.Count; i++)
        {
            CloudLayerSpec layer = layers[i];
            WriteDouble(span, ref offset, layer.BaseMslM);
            WriteDouble(span, ref offset, layer.TopMslM);
            WriteDouble(span, ref offset, layer.Coverage);
            span[offset++] = layer.IsStormCell ? (byte)1 : (byte)0;
        }
    }

    private static bool TryReadByte(byte[] data, ref int offset, out byte value)
    {
        if (offset >= data.Length)
        {
            value = 0;
            return false;
        }

        value = data[offset++];
        return true;
    }

    private static bool TryReadUInt16(byte[] data, ref int offset, out ushort value)
    {
        if (offset + 2 > data.Length)
        {
            value = 0;
            return false;
        }

        value = BinaryPrimitives.ReadUInt16LittleEndian(data.AsSpan(offset, 2));
        offset += 2;
        return true;
    }

    private static bool TryReadUInt64(byte[] data, ref int offset, out ulong value)
    {
        if (offset + 8 > data.Length)
        {
            value = 0;
            return false;
        }

        value = BinaryPrimitives.ReadUInt64LittleEndian(data.AsSpan(offset, 8));
        offset += 8;
        return true;
    }

    private static bool TryReadDoubleChecked(byte[] data, ref int offset, out double value)
    {
        if (offset + 8 > data.Length)
        {
            value = 0.0;
            return false;
        }

        value = BinaryPrimitives.ReadDoubleLittleEndian(data.AsSpan(offset, 8));
        offset += 8;
        return true;
    }

    private static bool TryReadNullableDoubleChecked(byte[] data, ref int offset, out double? value)
    {
        if (!TryReadDoubleChecked(data, ref offset, out double raw))
        {
            value = null;
            return false;
        }

        value = double.IsNaN(raw) ? null : raw;
        return true;
    }

    private static bool TryReadUtf8String(
        byte[] data, ref int offset, bool requireNonEmpty, out string value)
    {
        value = "";
        if (!TryReadUInt16(data, ref offset, out ushort length)
            || length > NetWeatherMap.MaxStringBytes
            || offset + length > data.Length)
        {
            return false;
        }

        if (requireNonEmpty && length == 0)
        {
            return false;
        }

        value = Encoding.UTF8.GetString(data, offset, length);
        offset += length;
        return true;
    }

    private static bool TryReadNullableUtf8String(byte[] data, ref int offset, out string? value)
    {
        value = null;
        if (!TryReadUInt16(data, ref offset, out ushort length))
        {
            return false;
        }

        if (length == ushort.MaxValue)
        {
            return true;
        }

        if (length > NetWeatherMap.MaxStringBytes || offset + length > data.Length)
        {
            return false;
        }

        value = Encoding.UTF8.GetString(data, offset, length);
        offset += length;
        return true;
    }

    private static bool TryReadNullablePrecipitation(
        byte[] data, ref int offset, out PrecipitationKind? kind)
    {
        kind = null;
        if (!TryReadByte(data, ref offset, out byte raw))
        {
            return false;
        }

        if (raw == WirePrecipNull)
        {
            return true;
        }

        if (raw > (byte)PrecipitationKind.Snow)
        {
            return false;
        }

        kind = (PrecipitationKind)raw;
        return true;
    }

    private static bool TryReadCloudLayers(
        byte[] data, ref int offset, out CloudLayerSpec[] layers)
    {
        layers = Array.Empty<CloudLayerSpec>();
        if (!TryReadUInt16(data, ref offset, out ushort count)
            || count > NetWeatherMap.MaxCloudLayersPerScope)
        {
            return false;
        }

        if (count == 0)
        {
            return true;
        }

        int needed = count * (3 * 8 + 1);
        if (offset + needed > data.Length)
        {
            return false;
        }

        layers = new CloudLayerSpec[count];
        for (int i = 0; i < count; i++)
        {
            double baseMsl = ReadDouble(data, ref offset);
            double topMsl = ReadDouble(data, ref offset);
            double coverage = ReadDouble(data, ref offset);
            byte stormByte = data[offset++];
            if (stormByte > 1)
            {
                return false;
            }

            try
            {
                layers[i] = new CloudLayerSpec(baseMsl, topMsl, coverage, stormByte == 1);
            }
            catch (ArgumentException)
            {
                return false;
            }
        }

        return true;
    }

    private static double? ReadNullableDouble(byte[] data, ref int offset)
    {
        double value = ReadDouble(data, ref offset);
        return double.IsNaN(value) ? null : value;
    }

    private static void WriteDouble(Span<byte> span, ref int offset, double value)
    {
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(offset), value);
        offset += 8;
    }

    private static double ReadDouble(byte[] data, ref int offset)
    {
        double value = BinaryPrimitives.ReadDoubleLittleEndian(data.AsSpan(offset));
        offset += 8;
        return value;
    }

    // Delta snapshots: fields are omitted when unchanged relative to the acked snapshot.
    private const byte MaskHealth = 1;
    private const byte MaskPosition = 2;
    private const byte MaskOrientation = 4;
    private const byte MaskRpm = 8;
    private const byte MaskFlap = 16;
    private const byte MaskGear = 32;
    private const byte MaskSelfVelocity = 64;
    private const byte MaskSelfAngular = 128;
    private const int DeltaHeader = 1 + 4 + 1 + 4 + 1 + 12;
    private const int DeltaPlayerMaxSize =
        3 + 4 + 2 + 6 + 7 + 2 + 1 + 1 + 6 + 3;

    public static byte[] EncodeSnapshotDelta(NetSnapshot current, NetSnapshot baseline)
    {
        if (current.Players.Length > 255)
        {
            throw new ArgumentException("At most 255 players per snapshot.");
        }

        var previous = new Dictionary<byte, NetPlayerState>(baseline.Players.Length);
        foreach (NetPlayerState player in baseline.Players)
        {
            previous[player.PlayerId] = player;
        }

        byte[] data = new byte[
            DeltaHeader + current.Players.Length * DeltaPlayerMaxSize];
        Span<byte> span = data;
        bool multi = HasMultiEngine(current);
        if (multi)
        {
            int extra = 0;
            foreach (NetPlayerState player in current.Players)
            {
                int size = EngineBlockSize(player);
                if (size > extra)
                {
                    extra = size;
                }
            }

            data = new byte[DeltaHeader
                + current.Players.Length * (DeltaPlayerMaxSize + extra)];
            span = data;
        }

        span[0] = multi ? TypeSnapshotDeltaMulti : TypeSnapshotDelta;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(1), current.Tick);
        span[5] = current.SelfId;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(6), baseline.Tick);
        span[10] = (byte)current.Players.Length;
        WriteFloat(span, 11, (float)current.Anchor.X);
        WriteFloat(span, 15, (float)current.Anchor.Y);
        WriteFloat(span, 19, (float)current.Anchor.Z);

        int offset = DeltaHeader;
        foreach (NetPlayerState player in current.Players)
        {
            byte mask = 0;
            if (previous.TryGetValue(player.PlayerId, out NetPlayerState? old))
            {
                if (System.Math.Abs(old.Health - player.Health) > 0.5) mask |= MaskHealth;
                if (!Near(old.Position, player.Position, 0.25)) mask |= MaskPosition;
                if (!Near(old.Orientation, player.Orientation, 1e-4)) mask |= MaskOrientation;
                if (System.Math.Abs(old.Rpm - player.Rpm) > 0.5) mask |= MaskRpm;
                if (System.Math.Abs(old.Flap - player.Flap) > 1.0 / 512.0) mask |= MaskFlap;
                if (System.Math.Abs(old.Gear - player.Gear) > 1.0 / 512.0) mask |= MaskGear;
                if (player.PlayerId == current.SelfId)
                {
                    if (!Near(old.Velocity, player.Velocity, 0.03)) mask |= MaskSelfVelocity;
                    if (!Near(old.AngularVelocity, player.AngularVelocity, 0.03)) mask |= MaskSelfAngular;
                }
            }
            else
            {
                mask = MaskHealth | MaskPosition | MaskOrientation | MaskRpm
                    | MaskFlap | MaskGear;
                if (player.PlayerId == current.SelfId)
                {
                    mask |= MaskSelfVelocity | MaskSelfAngular;
                }
            }

            span[offset++] = player.PlayerId;
            span[offset++] = mask;
            if (!previous.ContainsKey(player.PlayerId))
            {
                span[offset++] = player.AircraftType;
            }

            span[offset++] = player.EngineDamage;
            span[offset++] = player.ControlDamage;
            span[offset++] = player.FuelDamage;
            span[offset++] = player.Fire;
            if ((mask & MaskHealth) != 0) WriteUShort(span, ref offset, player.Health);
            if ((mask & MaskPosition) != 0)
            {
                WriteShort(span, ref offset, player.Position.X - current.Anchor.X, PositionScale);
                WriteShort(span, ref offset, player.Position.Y - current.Anchor.Y, PositionScale);
                WriteShort(span, ref offset, player.Position.Z - current.Anchor.Z, PositionScale);
            }

            if ((mask & MaskOrientation) != 0) WriteQuat(span, ref offset, player.Orientation);
            if ((mask & MaskRpm) != 0) WriteUShort(span, ref offset, player.Rpm);
            if ((mask & MaskFlap) != 0) span[offset++] = ToByte(player.Flap);
            if ((mask & MaskGear) != 0) span[offset++] = ToByte(player.Gear);
            if ((mask & MaskSelfVelocity) != 0)
            {
                WriteShort(span, ref offset, player.Velocity.X, VelocityScale);
                WriteShort(span, ref offset, player.Velocity.Y, VelocityScale);
                WriteShort(span, ref offset, player.Velocity.Z, VelocityScale);
            }

            if ((mask & MaskSelfAngular) != 0)
            {
                WriteSByte(span, ref offset, player.AngularVelocity.X, RateScale);
                WriteSByte(span, ref offset, player.AngularVelocity.Y, RateScale);
                WriteSByte(span, ref offset, player.AngularVelocity.Z, RateScale);
            }

            if (multi)
            {
                WriteEngineBlock(span, ref offset, player);
            }
        }

        if (offset != data.Length)
        {
            Array.Resize(ref data, offset);
        }

        return data;
    }

    public static bool TryReadDeltaBaseline(byte[] data, out uint baselineTick)
    {
        baselineTick = 0;
        if (data.Length < DeltaHeader
            || (data[0] != TypeSnapshotDelta && data[0] != TypeSnapshotDeltaMulti))
        {
            return false;
        }

        baselineTick = BinaryPrimitives.ReadUInt32LittleEndian(data.AsSpan(6));
        return true;
    }

    public static bool TryDecodeSnapshotDelta(
        byte[] data, NetSnapshot baseline, out NetSnapshot current)
    {
        current = new NetSnapshot();
        if (data.Length < DeltaHeader
            || (data[0] != TypeSnapshotDelta && data[0] != TypeSnapshotDeltaMulti))
        {
            return false;
        }

        bool multi = data[0] == TypeSnapshotDeltaMulti;
        Span<byte> span = data;
        uint tick = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(1));
        byte selfId = span[5];
        uint baselineTick = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(6));
        if (baseline.Tick != baselineTick)
        {
            return false;
        }

        int count = span[10];
        var anchor = new Vec3(
            BinaryPrimitives.ReadSingleLittleEndian(span.Slice(11)),
            BinaryPrimitives.ReadSingleLittleEndian(span.Slice(15)),
            BinaryPrimitives.ReadSingleLittleEndian(span.Slice(19)));

        var previous = new Dictionary<byte, NetPlayerState>(baseline.Players.Length);
        foreach (NetPlayerState player in baseline.Players)
        {
            previous[player.PlayerId] = player;
        }

        var players = new NetPlayerState[count];
        int offset = DeltaHeader;
        for (int i = 0; i < count; i++)
        {
            if (offset + 2 > span.Length)
            {
                return false;
            }

            byte playerId = span[offset++];
            byte mask = span[offset++];
            previous.TryGetValue(playerId, out NetPlayerState? old);
            if (old is null && mask == 0)
            {
                return false;
            }

            byte aircraftType = old?.AircraftType ?? 0;
            if (old is null)
            {
                if (offset + 1 > span.Length)
                {
                    return false;
                }

                aircraftType = span[offset++];
            }

            if (offset + 4 > span.Length)
            {
                return false;
            }

            var state = new NetPlayerState
            {
                PlayerId = playerId,
                AircraftType = aircraftType,
                EngineDamage = span[offset++],
                ControlDamage = span[offset++],
                FuelDamage = span[offset++],
                Fire = span[offset++],
                Health = old?.Health ?? 0.0,
                Position = old?.Position ?? Vec3.Zero,
                Orientation = old?.Orientation ?? Quat.Identity,
                Velocity = old?.Velocity ?? Vec3.Zero,
                AngularVelocity = old?.AngularVelocity ?? Vec3.Zero,
                Rpm = old?.Rpm ?? 0.0,
                Flap = old?.Flap ?? 0.0,
                Gear = old?.Gear ?? 0.0,
            };

            if ((mask & MaskHealth) != 0 && offset + 2 <= span.Length)
            {
                state.Health = ReadUShort(span, ref offset);
            }

            if ((mask & MaskPosition) != 0 && offset + 6 <= span.Length)
            {
                state.Position = new Vec3(
                    anchor.X + ReadShortRaw(span, ref offset) / PositionScale,
                    anchor.Y + ReadShortRaw(span, ref offset) / PositionScale,
                    anchor.Z + ReadShortRaw(span, ref offset) / PositionScale);
            }

            if ((mask & MaskOrientation) != 0 && offset + 7 <= span.Length)
            {
                state.Orientation = ReadQuat(span, ref offset);
            }

            if ((mask & MaskRpm) != 0 && offset + 2 <= span.Length)
            {
                state.Rpm = ReadUShort(span, ref offset);
            }

            if ((mask & MaskFlap) != 0 && offset < span.Length) state.Flap = span[offset++] / 255.0;
            if ((mask & MaskGear) != 0 && offset < span.Length) state.Gear = span[offset++] / 255.0;
            if ((mask & MaskSelfVelocity) != 0 && offset + 6 <= span.Length)
            {
                state.Velocity = new Vec3(
                    ReadShort(span, ref offset, VelocityScale),
                    ReadShort(span, ref offset, VelocityScale),
                    ReadShort(span, ref offset, VelocityScale));
            }

            if ((mask & MaskSelfAngular) != 0 && offset + 3 <= span.Length)
            {
                state.AngularVelocity = new Vec3(
                    ReadSByte(span, ref offset, RateScale),
                    ReadSByte(span, ref offset, RateScale),
                    ReadSByte(span, ref offset, RateScale));
            }

            if (multi && !TryReadEngineBlock(span, ref offset, state))
            {
                return false;
            }

            players[i] = state;
        }

        current = new NetSnapshot
        {
            Tick = tick,
            SelfId = selfId,
            Anchor = anchor,
            Players = players,
        };
        return true;
    }

    private static bool Near(Vec3 a, Vec3 b, double epsilon) =>
        System.Math.Abs(a.X - b.X) <= epsilon
        && System.Math.Abs(a.Y - b.Y) <= epsilon
        && System.Math.Abs(a.Z - b.Z) <= epsilon;

    private static bool Near(Quat a, Quat b, double epsilon) =>
        System.Math.Abs(a.X - b.X) <= epsilon
        && System.Math.Abs(a.Y - b.Y) <= epsilon
        && System.Math.Abs(a.Z - b.Z) <= epsilon
        && System.Math.Abs(a.W - b.W) <= epsilon;

    public static byte[] EncodeWelcome(byte playerId, NetPlayerState state)
    {
        byte[] data = new byte[WelcomeHeader + PlayerStateSize];
        Span<byte> span = data;
        span[0] = TypeWelcome;
        span[1] = playerId;
        int offset = 2;
        WritePlayerState(span, ref offset, state);
        return data;
    }

    public static bool TryDecodeWelcome(byte[] data, out byte playerId, out NetPlayerState state)
    {
        playerId = 0;
        state = new NetPlayerState();
        if (data.Length < WelcomeHeader + PlayerStateSize || data[0] != TypeWelcome)
        {
            return false;
        }

        Span<byte> span = data;
        playerId = span[1];
        int offset = 2;
        return TryReadPlayerState(span, ref offset, state);
    }

    public static byte[] EncodeSnapshot(NetSnapshot snapshot)
    {
        if (snapshot.Players.Length > 255)
        {
            throw new ArgumentException("At most 255 players per snapshot.");
        }

        int size = SnapshotHeader;
        bool multi = HasMultiEngine(snapshot);
        foreach (NetPlayerState player in snapshot.Players)
        {
            size += CompactPlayerSize;
            if (multi)
            {
                size += EngineBlockSize(player);
            }

            if (player.PlayerId == snapshot.SelfId)
            {
                size += SelfExtraSize;
            }
        }

        byte[] data = new byte[size];
        Span<byte> span = data;
        span[0] = multi ? TypeSnapshotMulti : TypeSnapshot;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(1), snapshot.Tick);
        span[5] = (byte)snapshot.Players.Length;
        span[6] = snapshot.SelfId;
        WriteFloat(span, 7, (float)snapshot.Anchor.X);
        WriteFloat(span, 11, (float)snapshot.Anchor.Y);
        WriteFloat(span, 15, (float)snapshot.Anchor.Z);

        int offset = SnapshotHeader;
        foreach (NetPlayerState player in snapshot.Players)
        {
            WriteCompactPlayer(span, ref offset, player, snapshot.Anchor);
            if (multi)
            {
                WriteEngineBlock(span, ref offset, player);
            }

            if (player.PlayerId == snapshot.SelfId)
            {
                WriteShort(span, ref offset, player.Velocity.X, VelocityScale);
                WriteShort(span, ref offset, player.Velocity.Y, VelocityScale);
                WriteShort(span, ref offset, player.Velocity.Z, VelocityScale);
                WriteSByte(span, ref offset, player.AngularVelocity.X, RateScale);
                WriteSByte(span, ref offset, player.AngularVelocity.Y, RateScale);
                WriteSByte(span, ref offset, player.AngularVelocity.Z, RateScale);
            }
        }

        return data;
    }

    public static bool TryDecodeSnapshot(byte[] data, out NetSnapshot snapshot)
    {
        snapshot = new NetSnapshot();
        if (data.Length < SnapshotHeader
            || (data[0] != TypeSnapshot && data[0] != TypeSnapshotMulti))
        {
            return false;
        }

        bool multi = data[0] == TypeSnapshotMulti;
        Span<byte> span = data;
        uint tick = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(1));
        int count = span[5];
        byte selfId = span[6];
        double anchorX = BinaryPrimitives.ReadSingleLittleEndian(span.Slice(7));
        double anchorY = BinaryPrimitives.ReadSingleLittleEndian(span.Slice(11));
        double anchorZ = BinaryPrimitives.ReadSingleLittleEndian(span.Slice(15));
        var anchor = new Vec3(anchorX, anchorY, anchorZ);

        var players = new NetPlayerState[count];
        int offset = SnapshotHeader;
        for (int i = 0; i < count; i++)
        {
            if (!TryReadCompactPlayer(span, ref offset, anchor, out NetPlayerState state))
            {
                return false;
            }

            if (multi && !TryReadEngineBlock(span, ref offset, state))
            {
                return false;
            }

            if (state.PlayerId == selfId)
            {
                if (offset + SelfExtraSize > span.Length)
                {
                    return false;
                }

                state.Velocity = new Vec3(
                    ReadShort(span, ref offset, VelocityScale),
                    ReadShort(span, ref offset, VelocityScale),
                    ReadShort(span, ref offset, VelocityScale));
                state.AngularVelocity = new Vec3(
                    ReadSByte(span, ref offset, RateScale),
                    ReadSByte(span, ref offset, RateScale),
                    ReadSByte(span, ref offset, RateScale));
            }

            players[i] = state;
        }

        snapshot = new NetSnapshot
        {
            Tick = tick,
            SelfId = selfId,
            Anchor = anchor,
            Players = players,
        };
        return true;
    }

    private static void WriteCompactPlayer(
        Span<byte> span, ref int offset, NetPlayerState state, Vec3 anchor)
    {
        span[offset++] = state.PlayerId;
        span[offset++] = state.AircraftType;
        WriteUShort(span, ref offset, state.Health);
        span[offset++] = state.EngineDamage;
        span[offset++] = state.ControlDamage;
        span[offset++] = state.FuelDamage;
        span[offset++] = state.Fire;
        WriteShort(span, ref offset, state.Position.X - anchor.X, PositionScale);
        WriteShort(span, ref offset, state.Position.Y - anchor.Y, PositionScale);
        WriteShort(span, ref offset, state.Position.Z - anchor.Z, PositionScale);
        WriteQuat(span, ref offset, state.Orientation);
        WriteUShort(span, ref offset, state.Rpm);
        span[offset++] = ToByte(state.Flap);
        span[offset++] = ToByte(state.Gear);
    }

    private static bool TryReadCompactPlayer(
        Span<byte> span, ref int offset, Vec3 anchor, out NetPlayerState state)
    {
        state = new NetPlayerState();
        if (offset + CompactPlayerSize > span.Length)
        {
            return false;
        }

        state.PlayerId = span[offset++];
        state.AircraftType = span[offset++];
        state.Health = ReadUShort(span, ref offset);
        state.EngineDamage = span[offset++];
        state.ControlDamage = span[offset++];
        state.FuelDamage = span[offset++];
        state.Fire = span[offset++];
        state.Position = new Vec3(
            anchor.X + ReadShortRaw(span, ref offset) / PositionScale,
            anchor.Y + ReadShortRaw(span, ref offset) / PositionScale,
            anchor.Z + ReadShortRaw(span, ref offset) / PositionScale);
        state.Orientation = ReadQuat(span, ref offset);
        state.Rpm = ReadUShort(span, ref offset);
        state.Flap = span[offset++] / 255.0;
        state.Gear = span[offset++] / 255.0;
        return true;
    }

    private static bool HasMultiEngine(NetSnapshot snapshot)
    {
        foreach (NetPlayerState player in snapshot.Players)
        {
            if (player.EngineRpm.Length > 1
                || player.EngineDamagePerEngine.Length > 1
                || player.EngineFeathered.Length > 1
                || player.EngineFlamedOut.Length > 1)
            {
                return true;
            }
        }

        return false;
    }

    private static int EngineBlockSize(NetPlayerState state) =>
        1 + state.EngineRpm.Length * 4;

    private static void WriteEngineBlock(
        Span<byte> span, ref int offset, NetPlayerState state)
    {
        int count = state.EngineRpm.Length;
        if (count > 255)
        {
            throw new ArgumentException("At most 255 engines per player.");
        }

        span[offset++] = (byte)count;
        for (int i = 0; i < count; i++)
        {
            WriteUShort(span, ref offset, state.EngineRpm[i]);
            span[offset++] = i < state.EngineDamagePerEngine.Length
                ? state.EngineDamagePerEngine[i]
                : (byte)0;
            // Flags byte: bit 0 feathered, bit 1 flamed out (turbojet, spec 0011 S3).
            byte flags = 0;
            if (i < state.EngineFeathered.Length && state.EngineFeathered[i]) flags |= 0x1;
            if (i < state.EngineFlamedOut.Length && state.EngineFlamedOut[i]) flags |= 0x2;
            span[offset++] = flags;
        }
    }

    private static bool TryReadEngineBlock(
        Span<byte> span, ref int offset, NetPlayerState state)
    {
        if (offset >= span.Length)
        {
            return false;
        }

        int count = span[offset++];
        if (offset + count * 4 > span.Length)
        {
            return false;
        }

        state.EngineRpm = new double[count];
        state.EngineDamagePerEngine = new byte[count];
        state.EngineFeathered = new bool[count];
        state.EngineFlamedOut = new bool[count];
        for (int i = 0; i < count; i++)
        {
            state.EngineRpm[i] = ReadUShort(span, ref offset);
            state.EngineDamagePerEngine[i] = span[offset++];
            byte flags = span[offset++];
            state.EngineFeathered[i] = (flags & 0x1) != 0;
            state.EngineFlamedOut[i] = (flags & 0x2) != 0;
        }

        if (count > 0)
        {
            double total = 0.0;
            for (int i = 0; i < count; i++)
            {
                total += state.EngineRpm[i];
            }

            state.Rpm = total / count;
        }

        return true;
    }

    private static void WriteQuat(Span<byte> span, ref int offset, Quat q)
    {
        Quat n = q.Normalized();
        double ax = System.Math.Abs(n.X), ay = System.Math.Abs(n.Y), az = System.Math.Abs(n.Z), aw = System.Math.Abs(n.W);
        int largest = 0;
        double max = ax;
        if (ay > max) { max = ay; largest = 1; }
        if (az > max) { max = az; largest = 2; }
        if (aw > max) { largest = 3; }

        double sign = largest switch
        {
            0 => n.X, 1 => n.Y, 2 => n.Z, _ => n.W,
        } < 0 ? -1.0 : 1.0;

        double[] c = { n.X * sign, n.Y * sign, n.Z * sign, n.W * sign };
        span[offset++] = (byte)largest;
        for (int i = 0; i < 4; i++)
        {
            if (i == largest)
            {
                continue;
            }

            int v = (int)System.Math.Round(c[i] * 32767.0);
            v = System.Math.Clamp(v, short.MinValue, short.MaxValue);
            BinaryPrimitives.WriteInt16LittleEndian(span.Slice(offset), (short)v);
            offset += 2;
        }
    }

    private static Quat ReadQuat(Span<byte> span, ref int offset)
    {
        int largest = span[offset++];
        double[] c = new double[4];
        for (int i = 0; i < 4; i++)
        {
            if (i == largest)
            {
                continue;
            }

            c[i] = BinaryPrimitives.ReadInt16LittleEndian(span.Slice(offset)) / 32767.0;
            offset += 2;
        }

        double sum = 0.0;
        for (int i = 0; i < 4; i++)
        {
            if (i != largest)
            {
                sum += c[i] * c[i];
            }
        }

        c[largest] = System.Math.Sqrt(System.Math.Max(0.0, 1.0 - sum));
        return new Quat(c[0], c[1], c[2], c[3]).Normalized();
    }

    private static void WriteFloat(Span<byte> span, int offset, float value) =>
        BinaryPrimitives.WriteSingleLittleEndian(span.Slice(offset), value);

    private static void WriteUShort(Span<byte> span, ref int offset, double value)
    {
        int v = (int)System.Math.Round(value);
        v = System.Math.Clamp(v, 0, ushort.MaxValue);
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(offset), (ushort)v);
        offset += 2;
    }

    private static double ReadUShort(Span<byte> span, ref int offset)
    {
        double value = BinaryPrimitives.ReadUInt16LittleEndian(span.Slice(offset));
        offset += 2;
        return value;
    }

    private static void WriteShort(Span<byte> span, ref int offset, double value, double scale)
    {
        int v = (int)System.Math.Round(value * scale);
        v = System.Math.Clamp(v, short.MinValue, short.MaxValue);
        BinaryPrimitives.WriteInt16LittleEndian(span.Slice(offset), (short)v);
        offset += 2;
    }

    private static double ReadShort(Span<byte> span, ref int offset, double scale)
    {
        double value = BinaryPrimitives.ReadInt16LittleEndian(span.Slice(offset)) / scale;
        offset += 2;
        return value;
    }

    private static double ReadShortRaw(Span<byte> span, ref int offset)
    {
        double value = BinaryPrimitives.ReadInt16LittleEndian(span.Slice(offset));
        offset += 2;
        return value;
    }

    private static void WriteSByte(Span<byte> span, ref int offset, double value, double scale)
    {
        int v = (int)System.Math.Round(value * scale);
        v = System.Math.Clamp(v, sbyte.MinValue, sbyte.MaxValue);
        span[offset++] = (byte)(sbyte)v;
    }

    private static double ReadSByte(Span<byte> span, ref int offset, double scale)
    {
        double value = (sbyte)span[offset++] / scale;
        return value;
    }

    private static byte ToByte(double value)
    {
        int v = (int)System.Math.Round(System.Math.Clamp(value, 0.0, 1.0) * 255.0);
        return (byte)v;
    }

    private static void WritePlayerState(Span<byte> span, ref int offset, NetPlayerState state)
    {
        span[offset++] = state.PlayerId;
        span[offset++] = state.AircraftType;
        Write(span, ref offset, state.Health);
        span[offset++] = state.EngineDamage;
        span[offset++] = state.ControlDamage;
        span[offset++] = state.FuelDamage;
        span[offset++] = state.Fire;
        Write(span, ref offset, state.Position.X);
        Write(span, ref offset, state.Position.Y);
        Write(span, ref offset, state.Position.Z);
        Write(span, ref offset, state.Orientation.X);
        Write(span, ref offset, state.Orientation.Y);
        Write(span, ref offset, state.Orientation.Z);
        Write(span, ref offset, state.Orientation.W);
        Write(span, ref offset, state.Velocity.X);
        Write(span, ref offset, state.Velocity.Y);
        Write(span, ref offset, state.Velocity.Z);
        Write(span, ref offset, state.AngularVelocity.X);
        Write(span, ref offset, state.AngularVelocity.Y);
        Write(span, ref offset, state.AngularVelocity.Z);
        Write(span, ref offset, state.Rpm);
        Write(span, ref offset, state.Flap);
        Write(span, ref offset, state.Gear);
    }

    private static bool TryReadPlayerState(Span<byte> span, ref int offset, NetPlayerState state)
    {
        if (offset + PlayerStateSize > span.Length)
        {
            return false;
        }

        state.PlayerId = span[offset++];
        state.AircraftType = span[offset++];
        state.Health = Read(span, ref offset);
        state.EngineDamage = span[offset++];
        state.ControlDamage = span[offset++];
        state.FuelDamage = span[offset++];
        state.Fire = span[offset++];
        double px = Read(span, ref offset);
        double py = Read(span, ref offset);
        double pz = Read(span, ref offset);
        state.Position = new Vec3(px, py, pz);
        double qx = Read(span, ref offset);
        double qy = Read(span, ref offset);
        double qz = Read(span, ref offset);
        double qw = Read(span, ref offset);
        state.Orientation = new Quat(qx, qy, qz, qw).Normalized();
        double vx = Read(span, ref offset);
        double vy = Read(span, ref offset);
        double vz = Read(span, ref offset);
        state.Velocity = new Vec3(vx, vy, vz);
        double wx = Read(span, ref offset);
        double wy = Read(span, ref offset);
        double wz = Read(span, ref offset);
        state.AngularVelocity = new Vec3(wx, wy, wz);
        state.Rpm = Read(span, ref offset);
        state.Flap = Read(span, ref offset);
        state.Gear = Read(span, ref offset);
        return true;
    }

    private static void Write(Span<byte> span, ref int offset, double value)
    {
        BinaryPrimitives.WriteSingleLittleEndian(span.Slice(offset), (float)value);
        offset += 4;
    }

    private static double Read(Span<byte> span, ref int offset)
    {
        double value = BinaryPrimitives.ReadSingleLittleEndian(span.Slice(offset));
        offset += 4;
        return value;
    }

    public readonly record struct NetSessionTime(
        bool HasTimeOfDay,
        double UtcHours,
        int DayOfYear,
        int MissionDatePacked = 0);

    private const int LegacySessionTimeSize = 1 + 1 + 8 + 4;
    private const int SessionTimeSize = LegacySessionTimeSize + 4;

    public static byte[] EncodeSessionTime(in NetSessionTime sessionTime)
    {
        byte[] data = new byte[SessionTimeSize];
        Span<byte> span = data;
        span[0] = TypeSessionTime;
        span[1] = sessionTime.HasTimeOfDay ? (byte)1 : (byte)0;
        double cleanHours = IronSkies.FlightModel.World.SessionWorldMetadata.SanitizeUtcHours(sessionTime.UtcHours);
        int cleanDay = IronSkies.FlightModel.World.SessionWorldMetadata.SanitizeDayOfYear(sessionTime.DayOfYear);
        int cleanDate = IronSkies.FlightModel.World.MissionDate.TryFromPacked(sessionTime.MissionDatePacked, out var parsed)
            ? parsed.Packed
            : 0;
        int offset = 2;
        WriteDouble(span, ref offset, cleanHours);
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(offset), cleanDay);
        offset += 4;
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(offset), cleanDate);
        return data;
    }

    public static bool TryDecodeSessionTime(byte[]? data, out NetSessionTime sessionTime)
    {
        sessionTime = default;
        if (data is null
            || (data.Length != LegacySessionTimeSize && data.Length != SessionTimeSize)
            || data[0] != TypeSessionTime)
        {
            return false;
        }

        bool hasTime = data[1] != 0;
        int offset = 2;
        double rawHours = ReadDouble(data, ref offset);
        if (!double.IsFinite(rawHours))
        {
            return false;
        }

        int rawDay = BinaryPrimitives.ReadInt32LittleEndian(data.AsSpan(offset));
        offset += 4;
        int missionDatePacked = 0;
        if (data.Length == SessionTimeSize)
        {
            int rawDate = BinaryPrimitives.ReadInt32LittleEndian(data.AsSpan(offset));
            if (IronSkies.FlightModel.World.MissionDate.TryFromPacked(rawDate, out var parsed))
            {
                missionDatePacked = parsed.Packed;
            }
        }

        sessionTime = new NetSessionTime(
            hasTime,
            IronSkies.FlightModel.World.SessionWorldMetadata.SanitizeUtcHours(rawHours),
            IronSkies.FlightModel.World.SessionWorldMetadata.SanitizeDayOfYear(rawDay),
            missionDatePacked);
        return true;
    }

    /// <summary>Fixed 44-byte event-driven 32-part airframe damage frame (ADR-0020, spec 0071).</summary>
    public sealed class NetAirframeDamage
    {
        public byte PlayerId;
        public ushort Revision;
        public uint DetachedMask;
        public uint JammedMask;
        public uint FreeFloatingMask;
        public uint BurningMask;
        public byte Pilot;
        public byte OverstressByte;
        public ushort EquipmentFailureMask;
        public readonly byte[] PartNibbles16 = new byte[16];
        public readonly byte[] EngineFluidBytes4 = new byte[4];

        public static NetAirframeDamage PopulateFrom(byte playerId, AirframeDamageState state, NetAirframeDamage? reuse = null)
        {
            NetAirframeDamage frame = reuse ?? new NetAirframeDamage();
            frame.PlayerId = playerId;
            frame.Revision = state.Revision;
            frame.DetachedMask = state.DetachedMask;
            frame.JammedMask = state.JammedMask;
            frame.FreeFloatingMask = state.FreeFloatingMask;
            frame.BurningMask = state.BurningMask;
            frame.EquipmentFailureMask = (ushort)state.EquipmentFailures;
            frame.Pilot = (byte)state.Pilot;
            frame.OverstressByte = (byte)System.Math.Clamp(System.Math.Round(state.OverstressFraction * 255.0), 0.0, 255.0);
            state.CopyPartNibbles(frame.PartNibbles16);
            state.PackEngineFluidBytes(frame.EngineFluidBytes4);
            return frame;
        }

        public void ApplyTo(AirframeDamageState state) => state.ApplyWireState(
            DetachedMask, JammedMask, FreeFloatingMask, BurningMask,
            (PilotCondition)System.Math.Clamp((int)Pilot, 0, (int)PilotCondition.Killed),
            OverstressByte / 255.0, PartNibbles16, EngineFluidBytes4,
            (EquipmentFailureFlags)EquipmentFailureMask);
    }

    public static void EncodeAirframeDamage(NetAirframeDamage frame, Span<byte> dest)
    {
        if (dest.Length < AirframeDamageSize)
            throw new ArgumentException($"Destination span must be at least {AirframeDamageSize} bytes.", nameof(dest));
        dest[0] = TypeAirframeDamage;
        dest[1] = frame.PlayerId;
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(2), frame.Revision);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(4), frame.DetachedMask);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(8), frame.JammedMask);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(12), frame.FreeFloatingMask);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(16), frame.BurningMask);
        dest[20] = frame.Pilot;
        dest[21] = frame.OverstressByte;
        frame.PartNibbles16.AsSpan(0, 16).CopyTo(dest.Slice(22, 16));
        frame.EngineFluidBytes4.AsSpan(0, 4).CopyTo(dest.Slice(38, 4));
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(42), frame.EquipmentFailureMask);
    }

    public static byte[] EncodeAirframeDamage(NetAirframeDamage frame)
    {
        byte[] data = new byte[AirframeDamageSize];
        EncodeAirframeDamage(frame, data);
        return data;
    }

    public static bool TryDecodeAirframeDamage(ReadOnlySpan<byte> data, NetAirframeDamage target)
    {
        if (data.Length != AirframeDamageSize || data[0] != TypeAirframeDamage) return false;
        target.PlayerId = data[1];
        target.Revision = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(2));
        target.DetachedMask = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(4));
        target.JammedMask = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(8));
        target.FreeFloatingMask = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(12));
        target.BurningMask = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(16));
        target.Pilot = data[20];
        target.OverstressByte = data[21];
        data.Slice(22, 16).CopyTo(target.PartNibbles16);
        data.Slice(38, 4).CopyTo(target.EngineFluidBytes4);
        target.EquipmentFailureMask = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(42));
        return true;
    }

    public static bool TryDecodeAirframeDamage(byte[]? data, out NetAirframeDamage frame)
    {
        if (data is null || data.Length != AirframeDamageSize || data[0] != TypeAirframeDamage) { frame = null!; return false; }
        frame = new NetAirframeDamage();
        return TryDecodeAirframeDamage(data.AsSpan(), frame);
    }
}
