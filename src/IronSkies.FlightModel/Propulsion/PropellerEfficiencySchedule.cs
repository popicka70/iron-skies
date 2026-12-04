using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Optional per-engine propeller efficiency schedule <c>η(J)</c> over the advance ratio
/// <c>J = V / (n·D)</c> (V airspeed, n propeller rev/s, D diameter) for a constant-speed
/// propeller, with linear interpolation and clamping outside the table (spec 0012).
///
/// A real propeller's efficiency is not constant: it is zero at the static condition
/// (J = 0), rises to a peak near the design advance ratio, and falls again toward the
/// windmill. A single constant <see cref="Aircraft.EngineDefinition.PropellerEfficiency"/>
/// (default 0.85) is a good compromise at cruise but over-predicts thrust at the low
/// advance ratio of a full-power climb (the Spitfire XIV Griffon climbs at J ≈ 0.62 where
/// the real Rotol five-blade is nearer 0.76), so the model over-predicts the initial climb.
///
/// The schedule is data (rows of <c>[J, eta]</c>), so an aircraft can supply a measured or
/// published curve. Absent the key the engine uses the constant efficiency and the
/// trajectory is byte-identical (every existing golden take-off and trajectory unchanged).
/// The evaluation is allocation-free and deterministic.
/// </summary>
public sealed class PropellerEfficiencySchedule
{
    private readonly double[] _j;
    private readonly double[] _eta;

    /// <param name="advanceRatio">Strictly increasing advance ratios <c>J = V/(n·D)</c> (≥ 2 rows).</param>
    /// <param name="efficiency">Propeller efficiency <c>η</c> at each J, in (0, 1].</param>
    public PropellerEfficiencySchedule(double[] advanceRatio, double[] efficiency)
    {
        ArgumentNullException.ThrowIfNull(advanceRatio);
        ArgumentNullException.ThrowIfNull(efficiency);

        if (advanceRatio.Length < 2 || advanceRatio.Length != efficiency.Length)
        {
            throw new ArgumentException(
                "A propeller efficiency schedule needs matching J/eta arrays with >= 2 rows.");
        }

        for (int i = 0; i < advanceRatio.Length; i++)
        {
            if (!double.IsFinite(advanceRatio[i]) || advanceRatio[i] < 0.0)
            {
                throw new ArgumentException(
                    "Propeller efficiency schedule advance ratios must be finite and >= 0.");
            }

            if (i > 0 && advanceRatio[i] <= advanceRatio[i - 1])
            {
                throw new ArgumentException(
                    "Propeller efficiency schedule advance ratios must be strictly increasing.");
            }

            if (!double.IsFinite(efficiency[i]) || efficiency[i] <= 0.0 || efficiency[i] > 1.0)
            {
                throw new ArgumentException(
                    "Propeller efficiency schedule efficiencies must be in (0, 1].");
            }
        }

        _j = advanceRatio;
        _eta = efficiency;
    }

    /// <summary>
    /// Propeller efficiency <c>η</c> at advance ratio <paramref name="advanceRatio"/>, linearly
    /// interpolated between the table rows and clamped to the end values outside the table.
    /// </summary>
    public double EfficiencyAt(double advanceRatio) =>
        TableInterp.Linear(_j, _eta, advanceRatio);
}