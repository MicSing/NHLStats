namespace NHLStats.Domain.Entities;

/// <summary>
/// The periods a match timeline is split into by its <see cref="MatchEventType.PeriodChange"/>
/// events, as used by the period betting markets. Overtime is its own period (4); the shootout
/// is not a period — shootout goals are a separate event type and never count.
/// </summary>
public static class MatchPeriod
{
    public const int First = 1;
    public const int Second = 2;
    public const int Third = 3;
    public const int Overtime = 4;

    public static readonly IReadOnlyList<int> All = [First, Second, Third, Overtime];

    public static bool IsValid(int? period) => period is >= First and <= Overtime;

    /// <summary>Maps a PeriodChange event's subtype ("P1", "P2", "P3", "OT", "SO") to a period, or null.</summary>
    public static int? FromSubtype(string? subtype) => subtype switch
    {
        "P1" => First,
        "P2" => Second,
        "P3" => Third,
        "OT" => Overtime,
        _ => null,
    };
}
