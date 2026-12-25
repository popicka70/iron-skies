namespace IronSkies.FlightModel.World;

/// <summary>
/// Canonical building identity helpers for world structures (spec 0022 D1.1,
/// <c>docs/research/destructible-buildings/README.md</c> §3.1).
///
/// <para>Offline bundles carry three 64-bit ID families:</para>
/// <list type="bullet">
///   <item>
///     <description>
///       <b>OSM generic buildings</b> (instanced boxes and extruded meshes, bit 63 = 0):
///       <c>record.Id = (fp_id &lt;&lt; 3) | part</c> (<c>part</c> in 0..2),
///       <c>mesh.Id = fp_id &lt;&lt; 3</c>. Stripping the low 3 part bits maps every
///       part of a multi-box building — and any extruded fallback of the same footprint —
///       to one canonical whole-building ID, eliminating cross-host cross-host vs local fit drift.
///     </description>
///   </item>
///   <item>
///     <description>
///       <b>Generated church towers</b> (bit 63 = 0, low 3 bits = 7):
///       <c>(fp_id &lt;&lt; 3) | 7</c>. Kept distinct from their nave so spires can collapse
///       or survive independently in both L0/L1 cells and L2 8 km blocks.
///     </description>
///   </item>
///   <item>
///     <description>
///       <b>Procedural fill</b> (<see cref="StructureCell.FlagProcedural"/>, bit 63 = 1):
///       always single-box; returned unchanged. Note that ~1/8 of procedural IDs begin with
///       top nibble <c>0xF</c>, so named landmarks must never share the same map as cell records.
///     </description>
///   </item>
///   <item>
///     <description>
///       <b>Named landmarks</b> (<c>landmarks.json</c>):
///       <c>0xF000_0000_0000_0000 | crc32("region:slug")</c>. Stored in their own separate
///       key space; never mixed into 2 km cell record tables. Note that
///       <see cref="StructureCell.FlagLandmark"/> on a cell record marks a prominent generic
///       OSM building (church, castle, etc.) and still follows the OSM canonical ID rules.
///     </description>
///   </item>
/// </list>
/// </summary>
public static class StructureIdentity
{
    /// <summary>Low 3 bits storing the box-decomposition part index (0..2) or tower tag (7).</summary>
    public const ulong PartMask = 7UL;

    /// <summary>Low 3-bit tag used by generated <c>church_tower</c> records in cells and L2 blocks.</summary>
    public const ulong ChurchTowerPart = 7UL;

    /// <summary>Bit 63 set on all P9 procedural-fill records (<see cref="StructureCell.FlagProcedural"/>).</summary>
    public const ulong ProceduralBit = 1UL << 63;

    /// <summary>High 32-bit prefix of named landmark keys in <c>landmarks.json</c>.</summary>
    public const ulong LandmarkKeyBase = 0xF000_0000_0000_0000UL;

    /// <summary>Mask covering the fixed high 32 bits of a named landmark key.</summary>
    public const ulong LandmarkKeyHighMask = 0xFFFF_FFFF_0000_0000UL;

    /// <summary>
    /// Maps a raw 2 km cell record or extruded mesh ID plus its record flags to the
    /// canonical whole-building ID used by <see cref="WorldDestructionState"/> and wire sync.
    /// </summary>
    public static ulong CanonicalId(ulong rawId, byte flags)
    {
        if ((flags & StructureCell.FlagProcedural) != 0)
        {
            return rawId;
        }

        if ((rawId & PartMask) == ChurchTowerPart)
        {
            return rawId;
        }

        return rawId & ~PartMask;
    }

    /// <summary>Canonical whole-building ID for an instanced cell record.</summary>
    public static ulong CanonicalId(in StructureCell.Record record) =>
        CanonicalId(record.Id, record.Flags);

    /// <summary>Canonical whole-building ID for an extruded cell mesh.</summary>
    public static ulong CanonicalId(StructureCell.Mesh mesh) =>
        CanonicalId(mesh.Id, mesh.Flags);

    /// <summary>True when a canonical cell ID belongs to the P9 procedural-fill namespace (bit 63 set).</summary>
    public static bool IsProcedural(ulong canonicalId) =>
        (canonicalId & ProceduralBit) != 0;

    /// <summary>
    /// True when a canonical cell ID is a generated <c>church_tower</c> (<c>(fp_id &lt;&lt; 3) | 7</c>).
    /// Checks bit 63 = 0 so procedural-fill IDs whose random low 3 bits equal 7 are never misclassified.
    /// </summary>
    public static bool IsChurchTower(ulong canonicalId) =>
        (canonicalId & ProceduralBit) == 0 && (canonicalId & PartMask) == ChurchTowerPart;

    /// <summary>
    /// True when a key has the <c>landmarks.json</c> prefix (<c>0xF000_0000_xxxx_xxxx</c>).
    /// Intended for validating keys in the separate landmark namespace, not for distinguishing
    /// landmarks from procedural fill in a combined map.
    /// </summary>
    public static bool IsLandmarkKey(ulong key) =>
        (key & LandmarkKeyHighMask) == LandmarkKeyBase;

    /// <summary>Extracts the OSM footprint ID (<c>rawId &gt;&gt; 3</c>) from a non-procedural canonical ID.</summary>
    public static ulong OsmFootprintId(ulong canonicalOsmId) =>
        canonicalOsmId >> 3;

    /// <summary>
    /// Packs a non-procedural canonical OSM ID into <c>(fp_id &lt;&lt; 1) | isTower</c>
    /// for compact delta-varint wire encoding (Phase 3).
    /// </summary>
    public static ulong CompactOsmId(ulong canonicalOsmId) =>
        ((canonicalOsmId >> 3) << 1) | ((canonicalOsmId & PartMask) == ChurchTowerPart ? 1UL : 0UL);

    /// <summary>Inverse of <see cref="CompactOsmId"/>.</summary>
    public static ulong ExpandOsmId(ulong compactOsmId) =>
        ((compactOsmId >> 1) << 3) | ((compactOsmId & 1UL) != 0 ? ChurchTowerPart : 0UL);

    /// <summary>
    /// Packs 2 km cell coordinates into a 64-bit key, matching <see cref="StructureObstacleField"/>
    /// and preserving lexicographic <c>(cellX, cellY)</c> ordering.
    /// </summary>
    public static long PackCellKey(int cellX, int cellY) =>
        ((long)cellX << 32) | (uint)cellY;

    /// <summary>Unpacks a cell key produced by <see cref="PackCellKey"/>.</summary>
    public static void UnpackCellKey(long cellKey, out int cellX, out int cellY)
    {
        cellX = (int)(cellKey >> 32);
        cellY = (int)cellKey;
    }
}
