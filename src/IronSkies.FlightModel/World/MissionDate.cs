using System;
using System.Globalization;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free calendar date (year/month/day) used to evaluate 1940–1945 airfield
/// timespan availability (<see cref="AirfieldSpec.ActiveFrom"/> / <see cref="AirfieldSpec.ActiveTo"/>)
/// and mission era sync with zero heap allocations.
/// </summary>
public readonly record struct MissionDate(int Year, int Month, int Day) : IComparable<MissionDate>
{
    public static readonly MissionDate MinWW2 = new(1940, 1, 1);
    public static readonly MissionDate MaxWW2 = new(1945, 9, 2);

    private static readonly int[] DaysPerMonth = { 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    private static readonly int[] CumulativeDaysBeforeMonth = { 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334 };

    /// <summary>Packed integer <c>YYYYMMDD</c> for branch-free, allocation-free comparison and wire transport.</summary>
    public int Packed => Year * 10_000 + Month * 100 + Day;

    /// <summary>1-based day of year in [1, 366] (365/366 aware for 1940 and 1944 leap years).</summary>
    public int DayOfYear
    {
        get
        {
            if (!IsValid(Year, Month, Day))
            {
                return 1;
            }

            int doy = CumulativeDaysBeforeMonth[Month - 1] + Day;
            if (Month > 2 && IsLeapYear(Year))
            {
                doy++;
            }

            return doy;
        }
    }

    public int CompareTo(MissionDate other) => Packed.CompareTo(other.Packed);

    public static bool operator <(MissionDate left, MissionDate right) => left.Packed < right.Packed;
    public static bool operator <=(MissionDate left, MissionDate right) => left.Packed <= right.Packed;
    public static bool operator >(MissionDate left, MissionDate right) => left.Packed > right.Packed;
    public static bool operator >=(MissionDate left, MissionDate right) => left.Packed >= right.Packed;

    public static bool IsLeapYear(int year) =>
        (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0);

    public static int DaysInMonth(int year, int month)
    {
        if (month < 1 || month > 12)
        {
            return 0;
        }

        if (month == 2 && IsLeapYear(year))
        {
            return 29;
        }

        return DaysPerMonth[month - 1];
    }

    public static bool IsValid(int year, int month, int day) =>
        year >= 1 && year <= 9999
        && month >= 1 && month <= 12
        && day >= 1 && day <= DaysInMonth(year, month);

    /// <summary>
    /// Parses an ISO date (<c>YYYY-MM-DD</c>, <c>YYYY-MM</c>, or <c>YYYY</c>) into a concrete
    /// <see cref="MissionDate"/> (defaulting omitted month/day to 1).
    /// </summary>
    public static bool TryParse(string? text, out MissionDate date) =>
        TryParseRangeBound(text, isUpperBound: false, out date);

    /// <summary>
    /// Parses an ISO date or coarse year/month span bound:
    /// <c>YYYY</c> maps to Jan 1 (<paramref name="isUpperBound"/>=false) or Dec 31 (<paramref name="isUpperBound"/>=true);
    /// <c>YYYY-MM</c> maps to day 1 or the last calendar day of that month.
    /// </summary>
    public static bool TryParseRangeBound(string? text, bool isUpperBound, out MissionDate date)
    {
        date = default;
        if (string.IsNullOrWhiteSpace(text))
        {
            return false;
        }

        ReadOnlySpan<char> span = text.AsSpan().Trim();
        if (span.Length == 4)
        {
            if (!TryParseInt(span, out int year) || !IsValid(year, 1, 1))
            {
                return false;
            }

            date = isUpperBound ? new MissionDate(year, 12, 31) : new MissionDate(year, 1, 1);
            return true;
        }

        if (span.Length == 7 && span[4] == '-')
        {
            if (!TryParseInt(span.Slice(0, 4), out int year)
                || !TryParseInt(span.Slice(5, 2), out int month)
                || month < 1 || month > 12 || year < 1 || year > 9999)
            {
                return false;
            }

            int day = isUpperBound ? DaysInMonth(year, month) : 1;
            date = new MissionDate(year, month, day);
            return true;
        }

        if (span.Length == 10 && span[4] == '-' && span[7] == '-')
        {
            if (!TryParseInt(span.Slice(0, 4), out int year)
                || !TryParseInt(span.Slice(5, 2), out int month)
                || !TryParseInt(span.Slice(8, 2), out int day)
                || !IsValid(year, month, day))
            {
                return false;
            }

            date = new MissionDate(year, month, day);
            return true;
        }

        return false;
    }

    public static bool TryFromPacked(int packed, out MissionDate date)
    {
        if (packed <= 0)
        {
            date = default;
            return false;
        }

        int year = packed / 10_000;
        int month = (packed / 100) % 100;
        int day = packed % 100;
        if (!IsValid(year, month, day))
        {
            date = default;
            return false;
        }

        date = new MissionDate(year, month, day);
        return true;
    }

    public string ToIsoString() =>
        string.Create(CultureInfo.InvariantCulture, $"{Year:D4}-{Month:D2}-{Day:D2}");

    public override string ToString() => ToIsoString();

    private static bool TryParseInt(ReadOnlySpan<char> digits, out int value)
    {
        value = 0;
        if (digits.IsEmpty)
        {
            return false;
        }

        for (int i = 0; i < digits.Length; i++)
        {
            char c = digits[i];
            if (c < '0' || c > '9')
            {
                return false;
            }

            value = value * 10 + (c - '0');
        }

        return true;
    }
}
