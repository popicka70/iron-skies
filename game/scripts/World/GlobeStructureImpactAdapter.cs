using System;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>
/// Thin <see cref="IStructureImpactHandler"/> adapter for <c>--globe</c> multiplayer
/// (spec 0022 D3.3, ADR-0016). Maps WGS84 ECEF bomb/rocket impact segments and
/// detonation coordinates once into theatre-local UTM/orthometric metres via
/// <see cref="GlobeGeodesy"/> and <see cref="GlobeDatum"/> before delegating to the
/// engine-free <see cref="StructureDamageResolver"/>.
/// </summary>
internal sealed class GlobeStructureImpactAdapter : IStructureImpactHandler
{
    private readonly IStructureImpactHandler _inner;
    private readonly TerrainOrigin _origin;
    private readonly GlobeDatum _datum;

    internal GlobeStructureImpactAdapter(
        IStructureImpactHandler inner,
        TerrainOrigin origin,
        GlobeDatum? datum = null)
    {
        ArgumentNullException.ThrowIfNull(inner);
        _inner = inner;
        _origin = origin;
        _datum = datum ?? GlobeRender.Datum;
    }

    internal static bool TryEcefToTheatreLocal(
        Vec3 ecef,
        TerrainOrigin origin,
        GlobeDatum datum,
        out Vec3 theatreLocal)
    {
        if (!double.IsFinite(ecef.X) || !double.IsFinite(ecef.Y) || !double.IsFinite(ecef.Z)
            || (ecef.X == 0.0 && ecef.Y == 0.0 && ecef.Z == 0.0))
        {
            theatreLocal = default;
            return false;
        }

        try
        {
            Geodetic geo = FromEcef(ecef);
            Utm utm = Project(geo);
            double msl = datum.OrthometricHeight(geo);
            theatreLocal = new Vec3(
                utm.East - origin.Easting,
                utm.North - origin.Northing,
                msl);
            return true;
        }
        catch (ArgumentOutOfRangeException)
        {
            theatreLocal = default;
            return false;
        }
    }

    public bool TrySegmentHit(Vec3 from, Vec3 to, out double t, out Vec3 contactPoint)
    {
        if (!TryEcefToTheatreLocal(from, _origin, _datum, out Vec3 fromLocal)
            || !TryEcefToTheatreLocal(to, _origin, _datum, out Vec3 toLocal))
        {
            t = 0.0;
            contactPoint = default;
            return false;
        }

        if (!_inner.TrySegmentHit(fromLocal, toLocal, out t, out _))
        {
            contactPoint = default;
            return false;
        }

        // Map contact point back along the ECEF segment so StoreSystem detonates in ECEF.
        contactPoint = new Vec3(
            from.X + (to.X - from.X) * t,
            from.Y + (to.Y - from.Y) * t,
            from.Z + (to.Z - from.Z) * t);
        return true;
    }

    public void OnDetonation(Vec3 position, double damageRadiusM, double explosiveMassKg)
    {
        if (!TryEcefToTheatreLocal(position, _origin, _datum, out Vec3 localPos))
        {
            return;
        }

        _inner.OnDetonation(localPos, damageRadiusM, explosiveMassKg);
    }
}
