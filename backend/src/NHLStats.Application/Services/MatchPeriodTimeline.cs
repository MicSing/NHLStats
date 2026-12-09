using Microsoft.EntityFrameworkCore;
using NHLStats.Domain;
using NHLStats.Domain.Entities;

namespace NHLStats.Application.Services;

/// <summary>One timeline event as needed to split a match into periods.</summary>
public sealed record TimelineEvent(int OrderIndex, MatchEventType EventType, string? EventSubtype, bool IsOpponent, int? UserId);

/// <summary>
/// Who scored and who took a penalty in which period of one match (see <see cref="MatchPeriod"/>).
/// "Hosted" is the season's hosted team (events with IsOpponent == false, including AI goals and
/// penalties nobody is credited with); "opponent" is the other side.
/// </summary>
public sealed class MatchPeriodSummary
{
    private readonly HashSet<(int UserId, int Period)> _userGoals = [];
    private readonly HashSet<(int UserId, int Period)> _userPenalties = [];
    private readonly HashSet<(bool IsOpponent, int Period)> _teamGoals = [];
    private readonly HashSet<(bool IsOpponent, int Period)> _teamPenalties = [];

    public bool UserScored(int userId, int period) => _userGoals.Contains((userId, period));
    public bool UserPenalized(int userId, int period) => _userPenalties.Contains((userId, period));
    public bool TeamScored(bool isOpponent, int period) => _teamGoals.Contains((isOpponent, period));
    public bool TeamPenalized(bool isOpponent, int period) => _teamPenalties.Contains((isOpponent, period));

    internal void Add(TimelineEvent e, int period)
    {
        if (e.EventType == MatchEventType.Goal)
        {
            _teamGoals.Add((e.IsOpponent, period));
            if (!e.IsOpponent && e.UserId.HasValue) _userGoals.Add((e.UserId.Value, period));
        }
        else if (e.EventType == MatchEventType.Penalty)
        {
            _teamPenalties.Add((e.IsOpponent, period));
            if (!e.IsOpponent && e.UserId.HasValue) _userPenalties.Add((e.UserId.Value, period));
        }
    }
}

public static class MatchPeriodTimeline
{
    /// <summary>
    /// Splits one match's events into periods. Events before the first PeriodChange belong to the
    /// first period; each PeriodChange starts the period its subtype names; the shootout and the
    /// match end close the timeline. Returns null when the match has no PeriodChange at all — it was
    /// not recorded period by period, so it says nothing about periods.
    /// </summary>
    public static MatchPeriodSummary? Summarize(IEnumerable<TimelineEvent> events)
    {
        var ordered = events.OrderBy(e => e.OrderIndex).ToList();
        if (!ordered.Any(e => e.EventType == MatchEventType.PeriodChange)) return null;

        var summary = new MatchPeriodSummary();
        int? period = MatchPeriod.First;
        foreach (var e in ordered)
        {
            switch (e.EventType)
            {
                case MatchEventType.PeriodChange:
                    period = MatchPeriod.FromSubtype(e.EventSubtype);
                    break;
                case MatchEventType.MatchEnd:
                    period = null;
                    break;
                case MatchEventType.Goal or MatchEventType.Penalty when period.HasValue:
                    summary.Add(e, period.Value);
                    break;
            }
        }
        return summary;
    }

    /// <summary>Period summaries of the given matches, keyed by match id; matches without a period timeline are left out.</summary>
    public static async Task<Dictionary<int, MatchPeriodSummary>> LoadAsync(NhlStatsDbContext db, IReadOnlyCollection<int> matchIds)
    {
        if (matchIds.Count == 0) return [];

        var rows = await db.MatchEvents
            .AsNoTracking()
            .Where(e => matchIds.Contains(e.MatchId)
                        && (e.EventType == MatchEventType.Goal
                            || e.EventType == MatchEventType.Penalty
                            || e.EventType == MatchEventType.PeriodChange
                            || e.EventType == MatchEventType.MatchEnd))
            .Select(e => new
            {
                e.MatchId,
                e.OrderIndex,
                e.EventType,
                e.EventSubtype,
                e.IsOpponent,
                GoalUserId = e.UserMatchGoal != null ? (int?)e.UserMatchGoal.UserMatch!.UserId : null,
                PenaltyUserId = e.UserMatchPenalty != null ? (int?)e.UserMatchPenalty.UserMatch!.UserId : null,
            })
            .ToListAsync();

        var result = new Dictionary<int, MatchPeriodSummary>();
        foreach (var group in rows.GroupBy(r => r.MatchId))
        {
            var summary = Summarize(group.Select(r => new TimelineEvent(
                r.OrderIndex, r.EventType, r.EventSubtype, r.IsOpponent, r.GoalUserId ?? r.PenaltyUserId)));
            if (summary != null) result[group.Key] = summary;
        }
        return result;
    }
}
