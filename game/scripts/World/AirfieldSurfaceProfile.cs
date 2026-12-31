using System;
using System.Collections.Generic;
using System.Text.Json;

namespace IronSkies.Game.World;

/// <summary>
/// Period 1944 airfield runway/apron surfacing types supported by <c>airfield.gdshader</c>.
/// Integer values map directly to the shader's <c>surface_type</c> uniform.
/// </summary>
public enum AirfieldSurfaceType
{
    /// <summary>Poured wartime concrete slabs (~4.5 m grid) with bituminous joints.</summary>
    Concrete = 0,

    /// <summary>Weathered tarred macadam / asphalt paving lanes.</summary>
    Tarmac = 1,

    /// <summary>Rolled/mown grass aerodrome strip with worn wheel tracks.</summary>
    Grass = 2,

    /// <summary>
    /// Interlocking steel matting: Sommerfeld Track / Square-Mesh Track (SMT) and
    /// Pierced Steel Planking (PSP / Marston Mat) laid over graded Normandy earth
    /// (1944 Allied ALGs such as B.3 Sainte-Croix-sur-Mer, B.4 Beny-sur-Mer, B.10 Plumetot).
    /// </summary>
    SommerfeldTrack = 3,

    /// <summary>Sun-baked ochre desert hardpan / graded caliche (North Africa Western Desert LGs).</summary>
    DesertSand = 4,

    /// <summary>Pale Mediterranean crushed limestone / caliche &amp; coral gravel (Malta, Crete, Greece, Sicily).</summary>
    CrushedLimestone = 5,

    /// <summary>Compacted dark loam / gravel earth strip (Soviet Polevoy Aerodrom, Nordic forest strips).</summary>
    CompactedEarth = 6,

    /// <summary>Packed snow and scraped ice winter runway surface (Eastern Front, Finland, Arctic).</summary>
    WinterSnow = 7,
}

/// <summary>
/// Immutable presentation profile for a 1944 airfield (surface type, apron surface,
/// and period-correct marking flags). Pure data; does not affect ground height or physics.
/// </summary>
public sealed record AirfieldSurfaceProfile(
    string Id,
    string Name,
    AirfieldSurfaceType Surface,
    AirfieldSurfaceType ApronSurface,
    bool PaintedCentreline,
    bool ThresholdMarkers)
{
    public static readonly AirfieldSurfaceProfile NormandyAlg = new(
        "normandy-alg",
        "Allied Normandy ALG (Sommerfeld Track / SMT / PSP)",
        AirfieldSurfaceType.SommerfeldTrack,
        AirfieldSurfaceType.SommerfeldTrack,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile RafBomberClassA = new(
        "raf-bomber-class-a",
        "RAF Bomber Command Class A Concrete Station",
        AirfieldSurfaceType.Concrete,
        AirfieldSurfaceType.Concrete,
        PaintedCentreline: true,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile LuftwaffeFliegerhorst = new(
        "luftwaffe-fliegerhorst",
        "Luftwaffe Fliegerhorst (Tarred Macadam / Asphalt)",
        AirfieldSurfaceType.Tarmac,
        AirfieldSurfaceType.Concrete,
        PaintedCentreline: true,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile LuftwaffeFeldflugplatz = new(
        "luftwaffe-feldflugplatz",
        "Forward Grass Strip (Feldflugplatz / Grass ALG)",
        AirfieldSurfaceType.Grass,
        AirfieldSurfaceType.Grass,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile DesertAlg = new(
        "desert-alg",
        "North Africa Desert ALG (Compacted Desert Sand / Hardpan)",
        AirfieldSurfaceType.DesertSand,
        AirfieldSurfaceType.DesertSand,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile RafFighterSector = new(
        "raf-fighter-sector",
        "RAF Fighter Command Sector Station (Grass Strip + Paved Dispersals)",
        AirfieldSurfaceType.Grass,
        AirfieldSurfaceType.Tarmac,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile VvsPermanent = new(
        "vvs-permanent",
        "Soviet VVS Permanent Airfield (Concrete Strip + Compacted Earth)",
        AirfieldSurfaceType.Concrete,
        AirfieldSurfaceType.CompactedEarth,
        PaintedCentreline: true,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile VvsForwardSteppe = new(
        "vvs-forward-steppe",
        "Soviet VVS Polevoy Aerodrom (Compacted Earth / Black Soil)",
        AirfieldSurfaceType.CompactedEarth,
        AirfieldSurfaceType.CompactedEarth,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile RegiaAeronauticaMed = new(
        "regia-aeronautica-med",
        "Mediterranean / Regia Aeronautica Airfield (Crushed Limestone)",
        AirfieldSurfaceType.CrushedLimestone,
        AirfieldSurfaceType.CrushedLimestone,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile NordicForestStrip = new(
        "nordic-forest-strip",
        "Nordic Forest Airbase (Tarmac Strip + Compacted Earth Verges)",
        AirfieldSurfaceType.Tarmac,
        AirfieldSurfaceType.CompactedEarth,
        PaintedCentreline: true,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile AlpineValleyBase = new(
        "alpine-valley-base",
        "Alpine Valley Airfield (Asphalt Strip + Concrete Dispersals)",
        AirfieldSurfaceType.Tarmac,
        AirfieldSurfaceType.Concrete,
        PaintedCentreline: true,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile WinterSnowStrip = new(
        "winter-snow-strip",
        "Winter / Arctic Packed-Snow Strip (Scraped Snow & Ice)",
        AirfieldSurfaceType.WinterSnow,
        AirfieldSurfaceType.WinterSnow,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile PacificCoral = new(
        "pacific-coral",
        "Pacific Island Crushed Coral Strip (Seabees / Forward Coral Airfield)",
        AirfieldSurfaceType.CrushedLimestone,
        AirfieldSurfaceType.SommerfeldTrack,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile PacificPsp = new(
        "pacific-psp",
        "Pacific Island Marston Mat PSP Strip (Henderson Field / Torokina)",
        AirfieldSurfaceType.SommerfeldTrack,
        AirfieldSurfaceType.CrushedLimestone,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile DesertSandDefault = new(
        "desert-sand",
        "Graded Desert Hardpan / Sand Strip",
        AirfieldSurfaceType.DesertSand,
        AirfieldSurfaceType.DesertSand,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile CrushedLimestoneDefault = new(
        "crushed-limestone",
        "Crushed Limestone / Mediterranean Strip",
        AirfieldSurfaceType.CrushedLimestone,
        AirfieldSurfaceType.CrushedLimestone,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile CompactedEarthDefault = new(
        "compacted-earth",
        "Compacted Earth / Forward Field Strip",
        AirfieldSurfaceType.CompactedEarth,
        AirfieldSurfaceType.CompactedEarth,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    public static readonly AirfieldSurfaceProfile WinterSnowDefault = new(
        "winter-snow",
        "Packed Snow / Winter Strip",
        AirfieldSurfaceType.WinterSnow,
        AirfieldSurfaceType.WinterSnow,
        PaintedCentreline: false,
        ThresholdMarkers: true);

    /// <summary>
    /// Parses a surface keyword (case-insensitive) including period aliases
    /// (<c>psp</c>, <c>smt</c>, <c>alg</c>, <c>asphalt</c>, <c>turf</c>).
    /// </summary>
    public static bool TryParseSurface(string? value, out AirfieldSurfaceType surface)
    {
        surface = AirfieldSurfaceType.SommerfeldTrack;
        if (string.IsNullOrWhiteSpace(value))
        {
            return false;
        }

        switch (value.Trim().ToLowerInvariant())
        {
            case "concrete":
            case "slab":
            case "class-a":
                surface = AirfieldSurfaceType.Concrete;
                return true;
            case "tarmac":
            case "asphalt":
            case "macadam":
                surface = AirfieldSurfaceType.Tarmac;
                return true;
            case "grass":
            case "turf":
                surface = AirfieldSurfaceType.Grass;
                return true;
            case "sommerfeld":
            case "sommerfeld-track":
            case "psp":
            case "smt":
            case "marston":
            case "alg":
                surface = AirfieldSurfaceType.SommerfeldTrack;
                return true;
            case "desert":
            case "desert-sand":
            case "sand":
            case "hardpan":
                surface = AirfieldSurfaceType.DesertSand;
                return true;
            case "limestone":
            case "crushed-limestone":
            case "caliche":
            case "coral":
                surface = AirfieldSurfaceType.CrushedLimestone;
                return true;
            case "earth":
            case "earth-strip":
            case "compacted-earth":
            case "dirt":
            case "gravel":
            case "polevoy":
                surface = AirfieldSurfaceType.CompactedEarth;
                return true;
            case "snow":
            case "winter-snow":
            case "ice":
            case "packed-snow":
                surface = AirfieldSurfaceType.WinterSnow;
                return true;
            default:
                return false;
        }
    }

    /// <summary>Default period profile for a bare surface override (e.g. <c>--airfield-surface</c>).</summary>
    public static AirfieldSurfaceProfile ForSurface(AirfieldSurfaceType surface) => surface switch
    {
        AirfieldSurfaceType.Concrete => RafBomberClassA,
        AirfieldSurfaceType.Tarmac => LuftwaffeFliegerhorst,
        AirfieldSurfaceType.Grass => LuftwaffeFeldflugplatz,
        AirfieldSurfaceType.SommerfeldTrack => NormandyAlg,
        AirfieldSurfaceType.DesertSand => DesertSandDefault,
        AirfieldSurfaceType.CrushedLimestone => CrushedLimestoneDefault,
        AirfieldSurfaceType.CompactedEarth => CompactedEarthDefault,
        AirfieldSurfaceType.WinterSnow => WinterSnowDefault,
        _ => NormandyAlg,
    };
}

/// <summary>
/// Engine-free catalog of 1944 airfield surface profiles loaded from
/// <c>game/assets/airfields/airfields.json</c>.
/// </summary>
public sealed class AirfieldProfileLibrary
{
    private readonly Dictionary<string, AirfieldSurfaceProfile> _profiles;
    private readonly Dictionary<string, string> _theatreDefaults;
    private readonly AirfieldSurfaceProfile _defaultProfile;

    public AirfieldProfileLibrary(
        IEnumerable<AirfieldSurfaceProfile> profiles,
        IDictionary<string, string>? theatreDefaults = null,
        string? defaultProfileId = null)
    {
        _profiles = new Dictionary<string, AirfieldSurfaceProfile>(StringComparer.OrdinalIgnoreCase);
        foreach (AirfieldSurfaceProfile profile in profiles)
        {
            _profiles[profile.Id] = profile;
        }

        _theatreDefaults = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        if (theatreDefaults is not null)
        {
            foreach (KeyValuePair<string, string> pair in theatreDefaults)
            {
                _theatreDefaults[pair.Key] = pair.Value;
            }
        }

        if (!string.IsNullOrWhiteSpace(defaultProfileId)
            && _profiles.TryGetValue(defaultProfileId, out AirfieldSurfaceProfile? chosen))
        {
            _defaultProfile = chosen;
        }
        else if (_profiles.TryGetValue(AirfieldSurfaceProfile.NormandyAlg.Id, out AirfieldSurfaceProfile? alg))
        {
            _defaultProfile = alg;
        }
        else
        {
            _defaultProfile = AirfieldSurfaceProfile.NormandyAlg;
        }
    }

    public static AirfieldProfileLibrary Fallback => new(
        new[]
        {
            AirfieldSurfaceProfile.NormandyAlg,
            AirfieldSurfaceProfile.RafBomberClassA,
            AirfieldSurfaceProfile.LuftwaffeFliegerhorst,
            AirfieldSurfaceProfile.LuftwaffeFeldflugplatz,
            AirfieldSurfaceProfile.DesertAlg,
            AirfieldSurfaceProfile.RafFighterSector,
            AirfieldSurfaceProfile.VvsPermanent,
            AirfieldSurfaceProfile.VvsForwardSteppe,
            AirfieldSurfaceProfile.RegiaAeronauticaMed,
            AirfieldSurfaceProfile.NordicForestStrip,
            AirfieldSurfaceProfile.AlpineValleyBase,
            AirfieldSurfaceProfile.WinterSnowStrip,
            AirfieldSurfaceProfile.PacificCoral,
            AirfieldSurfaceProfile.PacificPsp,
        },
        new Dictionary<string, string>
        {
            ["normandy-1944"] = AirfieldSurfaceProfile.NormandyAlg.Id,
            ["france-northwest-1944"] = AirfieldSurfaceProfile.NormandyAlg.Id,
            ["europe-1944"] = AirfieldSurfaceProfile.NormandyAlg.Id,
            ["solomons-1942"] = AirfieldSurfaceProfile.PacificPsp.Id,
        },
        AirfieldSurfaceProfile.NormandyAlg.Id);

    public AirfieldSurfaceProfile Default => _defaultProfile;

    public IReadOnlyCollection<AirfieldSurfaceProfile> Profiles => _profiles.Values;

    public static AirfieldProfileLibrary Load(string json)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;

        string? defaultId = root.TryGetProperty("defaultProfile", out JsonElement defEl)
            ? defEl.GetString()
            : null;

        var theatreDefaults = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        if (root.TryGetProperty("theatreDefaults", out JsonElement tdEl)
            && tdEl.ValueKind == JsonValueKind.Object)
        {
            foreach (JsonProperty prop in tdEl.EnumerateObject())
            {
                if (prop.Value.GetString() is { } target)
                {
                    theatreDefaults[prop.Name] = target;
                }
            }
        }

        var profiles = new List<AirfieldSurfaceProfile>();
        if (root.TryGetProperty("profiles", out JsonElement arr)
            && arr.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement item in arr.EnumerateArray())
            {
                string id = item.GetProperty("id").GetString()
                    ?? throw new JsonException("airfield profile missing id");
                string name = item.TryGetProperty("name", out JsonElement nEl)
                    ? nEl.GetString() ?? id
                    : id;
                string surfaceStr = item.GetProperty("surface").GetString() ?? "";
                if (!AirfieldSurfaceProfile.TryParseSurface(surfaceStr, out AirfieldSurfaceType surface))
                {
                    throw new JsonException($"Unknown airfield surface '{surfaceStr}' in profile '{id}'");
                }

                AirfieldSurfaceType apronSurface = surface;
                if (item.TryGetProperty("apronSurface", out JsonElement aEl)
                    && AirfieldSurfaceProfile.TryParseSurface(aEl.GetString(), out AirfieldSurfaceType parsedApron))
                {
                    apronSurface = parsedApron;
                }

                bool centreline = item.TryGetProperty("paintedCentreline", out JsonElement cEl)
                    && cEl.GetBoolean();
                bool threshold = !item.TryGetProperty("thresholdMarkers", out JsonElement tEl)
                    || tEl.GetBoolean();

                profiles.Add(new AirfieldSurfaceProfile(
                    id, name, surface, apronSurface, centreline, threshold));
            }
        }

        if (profiles.Count == 0)
        {
            throw new JsonException("airfields.json contains no profiles");
        }

        return new AirfieldProfileLibrary(profiles, theatreDefaults, defaultId);
    }

    /// <summary>
    /// Resolves the airfield profile. Precedence:
    /// 1. explicit <paramref name="surfaceOverride"/> (<c>--airfield-surface</c>),
    /// 2. explicit <paramref name="profileOverride"/> (<c>--airfield-profile</c>),
    /// 3. <paramref name="theatreId"/> default in <c>theatreDefaults</c>,
    /// 4. library default (<c>normandy-alg</c>).
    /// </summary>
    public AirfieldSurfaceProfile Resolve(
        string? theatreId,
        string? profileOverride = null,
        string? surfaceOverride = null)
    {
        if (AirfieldSurfaceProfile.TryParseSurface(surfaceOverride, out AirfieldSurfaceType surface))
        {
            return AirfieldSurfaceProfile.ForSurface(surface);
        }

        if (!string.IsNullOrWhiteSpace(profileOverride)
            && _profiles.TryGetValue(profileOverride.Trim(), out AirfieldSurfaceProfile? named))
        {
            return named;
        }

        if (!string.IsNullOrWhiteSpace(theatreId)
            && _theatreDefaults.TryGetValue(theatreId.Trim(), out string? mappedId)
            && _profiles.TryGetValue(mappedId, out AirfieldSurfaceProfile? theatreProfile))
        {
            return theatreProfile;
        }

        return _defaultProfile;
    }
}

/// <summary>
/// Pure distance/mip-aware fade curves mirrored by the PSP/Sommerfeld matting branch of
/// <c>airfield.gdshader</c>. Ensures perforations and per-plank hashes melt smoothly into
/// their analytical area averages before Nyquist aliasing while large-scale bays and wear
/// lanes remain legible at 50 m and 2 km.
/// </summary>
public static class AirfieldPspFadeModel
{
    private static float InvSmoothstep(float edge0, float edge1, float x)
    {
        float t = Math.Clamp((x - edge0) / Math.Max(edge1 - edge0, 1e-6f), 0.0f, 1.0f);
        return 1.0f - t * t * (3.0f - 2.0f * t);
    }

    /// <summary>Perforation and flute detail weight in [0, 1] (fades out by 42 m / 0.075 m footprint).</summary>
    public static float DetailWeight(float maxFootprintMeters, float distanceMeters) =>
        InvSmoothstep(0.018f, 0.075f, maxFootprintMeters)
        * InvSmoothstep(12.0f, 42.0f, distanceMeters);

    /// <summary>Per-plank 0.38 m tonal/rust variation weight in [0, 1] (fades out by 65 m / 0.16 m along-footprint).</summary>
    public static float PlankVariationWeight(float alongFootprintMeters, float distanceMeters) =>
        InvSmoothstep(0.040f, 0.16f, alongFootprintMeters)
        * InvSmoothstep(16.0f, 65.0f, distanceMeters);

    /// <summary>Transverse 3.05 m plank end-seam weight in [0, 1] (fades out by 115 m / 0.45 m across-footprint).</summary>
    public static float CrossSeamWeight(float acrossFootprintMeters, float distanceMeters) =>
        InvSmoothstep(0.10f, 0.45f, acrossFootprintMeters)
        * InvSmoothstep(25.0f, 115.0f, distanceMeters);
}
