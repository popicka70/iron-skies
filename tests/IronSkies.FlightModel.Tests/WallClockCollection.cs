using System.Reflection;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Tests with a time limit need the CPU to themselves. The collection runs them after the parallel tests; the
/// category of the same name lets tools/run_gates.sh run them alone, after all other checks (check "timing").
/// Beside other tests they measure the other load, and also code that .NET has not optimised yet.
/// </summary>
[CollectionDefinition(Name, DisableParallelization = true)]
public sealed class WallClockCollection
{
    public const string Name = "WallClock";
}

public sealed class WallClockCollectionTests
{
    /// <summary>Files that print a time but do not limit it.</summary>
    private static readonly string[] OnlyPrintATime = ["GroundWaterTests.cs", "NetRelevanceSchedulerTests.cs"];

    [Fact]
    public void EveryTestFileWithAStopwatchIsInTheCollection()
    {
        string[] unmarked = Directory.EnumerateFiles(SourceDirectory(), "*Tests.cs", SearchOption.AllDirectories)
            .Where(path => !OnlyPrintATime.Contains(Path.GetFileName(path)))
            .Where(path => File.ReadAllText(path) is var text && text.Contains("Stopwatch", StringComparison.Ordinal)
                && !text.Contains("[Collection(WallClockCollection.Name)]", StringComparison.Ordinal))
            .Select(path => Path.GetFileName(path))
            .ToArray();

        Assert.True(unmarked.Length == 0, "Mark the class with [Collection(WallClockCollection.Name)] and "
            + "[Trait(\"Category\", WallClockCollection.Name)]: " + string.Join(", ", unmarked));
    }

    [Fact]
    public void CollectionAndCategoryAreUsedTogether()
    {
        foreach (Type type in typeof(WallClockCollectionTests).Assembly.GetTypes())
        {
            bool inCollection = Has(type, typeof(CollectionAttribute), WallClockCollection.Name);
            bool inCategory = Has(type, typeof(TraitAttribute), "Category", WallClockCollection.Name);
            Assert.True(inCollection == inCategory, $"{type.Name}: collection {inCollection}, category {inCategory}");
        }
    }

    private static bool Has(Type type, Type attribute, params string[] arguments) =>
        type.GetCustomAttributesData().Any(data => data.AttributeType == attribute
            && data.ConstructorArguments.Select(argument => argument.Value as string).SequenceEqual(arguments));

    private static string SourceDirectory()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            if (File.Exists(Path.Combine(dir.FullName, "IronSkies.FlightModel.Tests.csproj")))
            {
                return dir.FullName;
            }
        }

        throw new DirectoryNotFoundException("IronSkies.FlightModel.Tests.csproj not found above the test assembly");
    }
}
