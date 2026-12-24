using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>Tells the generated farmland of the terrain shader where airfields are (spec 0077).</summary>
public sealed partial class TerrainWorld
{
    private const int MaxFieldGaps = 12;
    private const double FieldGapReach = 13_000.0;

    private readonly Vector4[] _fieldGaps = new Vector4[MaxFieldGaps];
    private readonly List<int> _fieldGapScratch = new(32);
    private int[] _fieldGapDedup = Array.Empty<int>();
    private int _fieldGapEpoch;
    private AirfieldSpatialIndex? _fieldGapIndex;
    private double _fieldGapEast = double.NaN, _fieldGapNorth, _fieldGapOriginE, _fieldGapOriginN;

    private void ApplyFieldGaps()
    {
        double east = _focus.X, north = -_focus.Z;
        double originE = _renderOrigin?.East ?? 0.0, originN = _renderOrigin?.North ?? 0.0;
        AirfieldSpatialIndex index = Airfield.RegisteredSpatialIndex;
        if (_material is null || (index == _fieldGapIndex && originE == _fieldGapOriginE && originN == _fieldGapOriginN
            && Math.Abs(east - _fieldGapEast) < 1000.0 && Math.Abs(north - _fieldGapNorth) < 1000.0))
        {
            return;
        }

        (_fieldGapIndex, _fieldGapEast, _fieldGapNorth, _fieldGapOriginE, _fieldGapOriginN) = (index, east, north, originE, originN);
        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        if (_fieldGapDedup.Length < airfields.Length)
        {
            _fieldGapDedup = new int[airfields.Length];
            _fieldGapEpoch = 0;
        }

        index.QueryFlatRadius(east, north, FieldGapReach, _fieldGapScratch, _fieldGapDedup, ref _fieldGapEpoch);
        int count = 0;
        foreach (int i in _fieldGapScratch)
        {
            ref readonly AirfieldPlacementSpec a = ref airfields[i];
            double e = a.CenterEast - east, n = a.CenterNorth - north;
            if (count < MaxFieldGaps && e * e + n * n < FieldGapReach * FieldGapReach)
            {
                double half = a.LengthMeters * 0.5;
                _fieldGaps[count++] = new Vector4(
                    (float)(a.CenterEast - a.FwdE * half - originE), (float)-(a.CenterNorth - a.FwdN * half - originN),
                    (float)(a.CenterEast + a.FwdE * half - originE), (float)-(a.CenterNorth + a.FwdN * half - originN));
            }
        }

        SetTerrainParameter("field_gap_count", count);
        if (count > 0)
        {
            SetTerrainParameter("field_gaps", _fieldGaps);
        }
    }
}
