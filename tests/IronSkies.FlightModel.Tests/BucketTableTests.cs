using System;
using System.Collections.Generic;
using System.Linq;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class BucketTableTests
{
    private const int Columns = 16;

    /// <summary>The same table as one list per bucket, which is what <see cref="BucketTable{T}"/> replaced.</summary>
    private static (BucketTable<double> Table, List<double>[] Lists) Fill(Random random, int items)
    {
        var lists = Enumerable.Range(0, Columns * Columns).Select(_ => new List<double>()).ToArray();
        BucketTable<double>.Builder builder = BucketTable<double>.Builder.ForThisThread(0);
        for (int i = 0; i < items; i++)
        {
            double item = random.NextDouble();
            int x0 = random.Next(Columns), x1 = random.Next(x0, Columns);
            int y0 = random.Next(Columns), y1 = random.Next(y0, Columns);
            builder.Add(item, x0, x1, y0, y1);
            for (int y = y0; y <= y1; y++)
            {
                for (int x = x0; x <= x1; x++)
                {
                    lists[y * Columns + x].Add(item);
                }
            }
        }

        return (builder.Build(Columns), lists);
    }

    private static void AssertSame(BucketTable<double> table, List<double>[] lists)
    {
        for (int bucket = 0; bucket < lists.Length; bucket++)
        {
            var found = new List<double>();
            foreach (int item in table.ItemsIn(bucket))
            {
                found.Add(table.Items[item]);
            }

            Assert.Equal(lists[bucket], found);
        }
    }

    [Theory]
    [InlineData(1)]
    [InlineData(7)]
    [InlineData(400)]
    public void Build_HoldsTheSameItemsInTheSameOrderAsLists(int items)
    {
        (BucketTable<double> table, List<double>[] lists) = Fill(new Random(items), items);
        AssertSame(table, lists);
    }

    [Fact]
    public void Build_LeavesEarlierTablesAloneWhenTheBuilderIsUsedAgain()
    {
        (BucketTable<double> first, List<double>[] firstLists) = Fill(new Random(1), 200);
        (BucketTable<double> second, List<double>[] secondLists) = Fill(new Random(2), 60);
        AssertSame(first, firstLists);
        AssertSame(second, secondLists);
    }

    [Fact]
    public void ItemsIn_IsEmptyOutsideTheGridAndForATableWithoutItems()
    {
        (BucketTable<double> table, _) = Fill(new Random(3), 20);
        Assert.True(table.ItemsIn(-1).IsEmpty);
        BucketTable<double> empty = BucketTable<double>.Builder.ForThisThread(0).Build(Columns);
        Assert.True(empty.ItemsIn(0).IsEmpty);
        Assert.True(empty.ItemsIn(Columns * Columns - 1).IsEmpty);
    }

    [Fact]
    public void Build_AllocatesThreeArraysAndNothingPerBucket()
    {
        BucketTable<double>.Builder builder = BucketTable<double>.Builder.ForThisThread(1);
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            builder = BucketTable<double>.Builder.ForThisThread(1);
            for (int i = 0; i < 100; i++)
            {
                builder.Add(i, i % Columns, i % Columns, 0, 3);
            }

            builder.Build(Columns);
        });
        int arrays = 100 * sizeof(double) + (Columns * Columns + 2) * sizeof(int) + 400 * sizeof(int);
        Assert.InRange(bytes, arrays, arrays + 3 * 32);
    }
}
