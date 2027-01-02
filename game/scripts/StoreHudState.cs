using System;
using System.Collections.Generic;
using System.Text;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Per-kind HUD remaining counts for the carried stores (spec 0011 S5b goal 4). It
/// mirrors the <see cref="StoreSystem"/> release order (station order, single/pairs/
/// salvo) so the displayed "STORES 2× AN-M64, 1× 108 gal" line stays in step with the
/// authoritative count. The simulation owns the real release; this is display only.
/// </summary>
public sealed class StoreHudState
{
    private sealed class Entry
    {
        public required string ShortName { get; init; }
        public int Remaining;
    }

    private readonly List<Entry> _entries = new();
    private int[] _station = Array.Empty<int>();
    private LoadoutDefinition? _loadout;

    public bool HasLoadout => _loadout is not null;

    /// <summary>Per-station remaining counts (mirrors the loadout station order).</summary>
    public int[] StationRemaining => _station;

    public int TotalRemaining
    {
        get
        {
            int n = 0;
            for (int i = 0; i < _entries.Count; i++)
            {
                n += _entries[i].Remaining;
            }

            return n;
        }
    }

    /// <summary>Rebuilds the counts from a loadout (null/empty = no stores).</summary>
    public void Build(LoadoutDefinition? loadout)
    {
        _loadout = loadout;
        _entries.Clear();
        _station = loadout is null ? Array.Empty<int>() : new int[loadout.Stations.Length];
        if (loadout is null)
        {
            return;
        }

        for (int i = 0; i < loadout.Stations.Length; i++)
        {
            _station[i] = loadout.Stations[i].Count;
        }

        var index = new Dictionary<string, int>(StringComparer.Ordinal);
        foreach (StoreStation station in loadout.Stations)
        {
            if (index.TryGetValue(station.StoreId, out int at))
            {
                _entries[at].Remaining += station.Count;
            }
            else
            {
                index[station.StoreId] = _entries.Count;
                _entries.Add(new Entry
                {
                    ShortName = ShortName(station.StoreId),
                    Remaining = station.Count,
                });
            }
        }
    }

    /// <summary>Applies one release (single/pairs/salvo, station order) to the counts.</summary>
    public void ApplyRelease()
    {
        if (_loadout is null)
        {
            return;
        }

        if (_loadout.ReleaseMode == ReleaseMode.Salvo)
        {
            for (int i = 0; i < _station.Length; i++)
            {
                _station[i] = 0;
            }
        }
        else
        {
            int toRelease = _loadout.ReleaseMode == ReleaseMode.Pairs ? 2 : 1;
            for (int i = 0; i < _station.Length && toRelease > 0; i++)
            {
                int take = System.Math.Min(toRelease, _station[i]);
                _station[i] -= take;
                toRelease -= take;
            }
        }

        Sync();
    }

    /// <summary>Jettison: every remaining store is gone.</summary>
    public void Clear()
    {
        for (int i = 0; i < _station.Length; i++)
        {
            _station[i] = 0;
        }

        Sync();
    }

    private void Sync()
    {
        for (int e = 0; e < _entries.Count; e++)
        {
            _entries[e].Remaining = 0;
        }

        for (int i = 0; i < _station.Length; i++)
        {
            _entries[IndexFor(_loadout!.Stations[i].StoreId)].Remaining += _station[i];
        }
    }

    private int IndexFor(string storeId)
    {
        for (int i = 0; i < _entries.Count; i++)
        {
            if (_entries[i].ShortName == ShortName(storeId))
            {
                return i;
            }
        }

        return 0;
    }

    /// <summary>Appends the "STORES 2× AN-M64, 1× 108 gal" line (or "STORES empty").</summary>
    public void AppendTo(StringBuilder text)
    {
        if (_loadout is null)
        {
            return;
        }

        text.Append("STORES   ");
        bool any = false;
        for (int i = 0; i < _entries.Count; i++)
        {
            if (_entries[i].Remaining <= 0)
            {
                continue;
            }

            if (any)
            {
                text.Append(", ");
            }

            text.Append(_entries[i].Remaining).Append("× ").Append(_entries[i].ShortName);
            any = true;
        }

        if (!any)
        {
            text.Append("empty");
        }

        text.Append('\n');
    }

    /// <summary>
    /// Synchronizes per-station remaining counts directly from the authoritative
    /// <see cref="StoreSystem"/> (supports <see cref="ReleaseMode.Train"/> intervalometer
    /// sequences and CLI release overrides with zero allocations).
    /// </summary>
    public void SyncFromStoreSystem(StoreSystem stores)
    {
        if (_loadout is null || _station.Length == 0)
        {
            return;
        }

        int count = System.Math.Min(_station.Length, stores.StationCount);
        bool changed = false;
        for (int i = 0; i < count; i++)
        {
            int rem = stores.StationRemainingAt(i);
            if (_station[i] != rem)
            {
                _station[i] = rem;
                changed = true;
            }
        }

        if (changed)
        {
            Sync();
        }
    }

    /// <summary>Short HUD name for a store id (the catalogue display name is too long).</summary>
    private static string ShortName(string id) => id switch
    {
        "an-m57-250" => "AN-M57",
        "an-m64-500" => "AN-M64",
        "an-m65-1000" => "AN-M65",
        "an-m66-2000" => "AN-M66",
        "an-m47-100-inc" => "AN-M47",
        "an-m59-1000-sap" => "AN-M59",
        "an-m76-500-inc" => "AN-M76",
        "an-mk1-1600-ap" => "AN-Mk1",
        "uk-mc-250" => "MC 250",
        "uk-mc-500" => "MC 500",
        "uk-mc-1000" => "MC 1000",
        "uk-sap-500" => "SAP 500",
        "uk-sbc-4lb" => "SBC 4lb",
        "uk-ti-250" => "TI 250",
        "uk-hc-2000" => "HC 2000",
        "uk-hc-4000" => "HC 4000",
        "uk-tallboy-12000" => "Tallboy",
        "sc-50" => "SC 50",
        "sc-250" => "SC 250",
        "sc-500" => "SC 500",
        "sc-1000" => "SC 1000",
        "sc-1800" => "SC 1800",
        "sd-50" => "SD 50",
        "sd-250" => "SD 250",
        "pc-500" => "PC 500",
        "pc-1000" => "PC 1000",
        "ab-250" => "AB 250",
        "rp3-60" => "RP-3",
        "hvar-5in" => "HVAR",
        "r4m-orkan" => "R4M",
        "wgr-21" => "WGr 21",
        "fab-50sv" => "FAB-50",
        "fab-100" => "FAB-100",
        "fab-250sv" => "FAB-250",
        "fab-500sv" => "FAB-500",
        "rs-82" => "RS-82",
        "rs-132" => "RS-132",
        "tank-75us" => "75 gal",
        "tank-108us" => "108 gal",
        "tank-150us" => "150 gal",
        "tank-300l-lw" => "300 L",
        "tank-30imp-slipper" => "30 imp",
        "tank-45imp" => "45 imp",
        "tank-90imp" => "90 imp",
        "tank-90imp-slipper" => "90 imp S",
        "lt-f5b" => "LT F5b",
        "uk-mk12-torp" => "Mk XII",
        "us-mk13-torp" => "Mk 13",
        "vvs-45-36an" => "45-36AN",
        "ijn-type91-mod2" => "Type 91",
        _ => id,
    };
}