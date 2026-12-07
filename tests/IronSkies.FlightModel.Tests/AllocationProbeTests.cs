namespace IronSkies.FlightModel.Tests;

public class AllocationProbeTests
{
    private static object? _sink;

    [Fact]
    public void ReportsRealAllocations()
    {
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 100; i++)
            {
                _sink = new byte[64];
            }
        });

        Assert.True(allocated >= 100 * 64, $"allocated {allocated} B");
    }

    [Fact]
    public void ReportsZeroForAllocationFreeBody()
    {
        double sum = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                sum += System.Math.Sqrt(i);
            }
        });

        Assert.Equal(0, allocated);
        Assert.True(sum > 0.0);
    }

    [Fact]
    public void BeforeAttemptSetup_IsExcludedFromMeasuredAllocations()
    {
        int setups = 0;
        int runs = 0;
        double sum = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                setups++;
                _sink = new byte[4096];
            },
            body: () =>
            {
                runs++;
                if (runs == 1)
                {
                    _sink = new byte[128];
                }

                for (int i = 0; i < 1_000; i++)
                {
                    sum += System.Math.Sqrt(i);
                }
            });

        Assert.Equal(2, setups);
        Assert.Equal(2, runs);
        Assert.Equal(0, allocated);
        Assert.True(sum > 0.0);
    }
}
