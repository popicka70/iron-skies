using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Groups structure-bundle entries by grid key (spec 0010 P7 follow-up).
/// Ownership moved from the 2 km cell / 8 km block to the object, so two
/// regions may list the same key with disjoint contents; the catalog keeps a
/// list per key instead of one winning entry. Engine-free so the merge rule has
/// a plain unit test (the renderer and the obstacle field both use it).
/// </summary>
public static class StructureBundleCatalog
{
    /// <summary>Group entries by key, preserving the input order within a key.</summary>
    public static Dictionary<long, List<T>> Group<T>(
        IEnumerable<KeyValuePair<long, T>> entries)
    {
        var catalog = new Dictionary<long, List<T>>();
        foreach (KeyValuePair<long, T> entry in entries)
        {
            if (!catalog.TryGetValue(entry.Key, out List<T>? list))
            {
                list = new List<T>(1);
                catalog.Add(entry.Key, list);
            }

            list.Add(entry.Value);
        }

        return catalog;
    }

    /// <summary>Number of keys claimed by more than one region.</summary>
    public static int SharedKeys<T>(IReadOnlyDictionary<long, List<T>> catalog)
    {
        int shared = 0;
        foreach (List<T> list in catalog.Values)
        {
            if (list.Count > 1)
            {
                shared++;
            }
        }

        return shared;
    }
}
