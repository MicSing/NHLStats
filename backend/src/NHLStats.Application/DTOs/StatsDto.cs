using NHLStats.Application.Services;
using NHLStats.Domain.Entities;

namespace NHLStats.Application.DTOs;

// ─── Season stats per user ────────────────────────────────────────────────────

public record UserPointsMetricsDto(
    int UserId,
    int TotalPlus,
    int TotalMinus);

public record SeasonPointsStatsSummaryDto(
    int SeasonId,
    IEnumerable<UserPointsMetricsDto> UserStats);

public record UserGoalsMetricsDto(
    int UserId,
    int TotalGoals);

public record SeasonGoalsStatsSummaryDto(
    int SeasonId,
    IEnumerable<UserGoalsMetricsDto> UserStats);

public record UserPenaltiesMetricsDto(
    int UserId,
    int TotalPenalties);

public record SeasonPenaltiesStatsSummaryDto(
    int SeasonId,
    IEnumerable<UserPenaltiesMetricsDto> UserStats);

// ─── Top roster player (goals / penalties) ────────────────────────────────────

public record TopRosterPlayerDto(
    int RosterPlayerId,
    string FirstName,
    string Surname,
    string? TeamShortName,
    int Count);

/// <summary>A roster player a user records most often (goals + penalties + fights) in a season.</summary>
public record FrequentRosterPlayerDto(
    int RosterPlayerId,
    string FirstName,
    string Surname,
    int Count);

/// <summary>Per-user shortlist of their most frequently recorded roster players.</summary>
public record UserFrequentPlayersDto(
    int UserId,
    IReadOnlyList<FrequentRosterPlayerDto> Players);

public record UserGoalCountDto(int UserId, string UserName, int Count);

public record RosterScorerBySeasonDto(
    int RosterPlayerId,
    int SeasonId,
    string FirstName,
    string Surname,
    int TotalCount,
    IEnumerable<UserGoalCountDto> UserCounts);

public record AllTimeRosterScorerDto(
    int RosterPlayerId,
    string FirstName,
    string Surname,
    int TotalCount,
    IEnumerable<UserGoalCountDto> UserCounts);

public record UserPenaltyCountDto(int UserId, string UserName, int Count);

public record RosterPenalizedBySeasonDto(
    int RosterPlayerId,
    int SeasonId,
    string FirstName,
    string Surname,
    int TotalCount,
    IEnumerable<UserPenaltyCountDto> UserCounts);

public record AllTimeRosterPenalizedDto(
    int RosterPlayerId,
    string FirstName,
    string Surname,
    int TotalCount,
    IEnumerable<UserPenaltyCountDto> UserCounts);

// ─── Weekly match grouping ────────────────────────────────────────────────────

public record WeeklyMatchUserDto(
    int UserId,
    string UserName,
    int TotalPlus,
    int TotalMinus,
    int TotalNeutral,
    int TotalGoals,
    int TotalPenalties,
    BetStatus? BetResult,
    decimal? BetAmount,
    decimal? BetWonAmount,
    BetType? BetType,
    string? BetTargetName,
    int FightsWon = 0,
    int FightsLost = 0);

public record WeeklyMatchDto(
    int MatchId,
    int WeekNumber,
    DateTime MatchDate,
    int HomeTeamId,
    string? HomeTeamName,
    string? HomeTeamShortName,
    int AwayTeamId,
    string? AwayTeamName,
    string? AwayTeamShortName,
    int HomeScore,
    int AwayScore,
    CompletionType CompletionType,
    IEnumerable<WeeklyMatchUserDto> Users);

public record WeekGroupDto(
    int WeekNumber,
    int TotalPlus,
    int TotalMinus,
    int TotalNeutral,
    IEnumerable<WeeklyMatchDto> Matches);

// ─── All-time earnings ────────────────────────────────────────────────────────

public record UserEarningsDto(
    int UserId,
    decimal Earnings);

public record SeasonalUserEarningsDto(
    int SeasonId,
    IEnumerable<UserEarningsDto> UserEarnings);

public record AllTimeEarningsDto(
    IEnumerable<UserEarningsDto> UserEarnings,
    decimal TotalCollected,
    decimal CanBeCollected,
    decimal TotalExpenses);

// ─── Season stats endpoint response ─────────────────────────────────────────

public record SeasonStatsUserDto(
    int UserId,
    int TotalPlus,
    int TotalMinus,
    decimal Earnings,
    decimal BettingBalance);

// ─── All-time earnings summary endpoint response ─────────────────────────────

public record EarningsSummaryUserDto(
    int UserId,
    decimal Earnings,
    int TotalPlus,
    int TotalMinus);

public record EarningsSummaryDto(
    IEnumerable<EarningsSummaryUserDto> UserEarnings,
    decimal TotalCollected,
    decimal TotalExpenses,
    decimal Balance);

// ─── Per-user goals & penalties totals for a season ──────────────────────────

public record UserSeasonTotalsDto(
    int UserId,
    string UserName,
    int TotalGoals,
    int TotalPenalties);

// ─── Plus/minus trend per period (season or week) ───────────────────────────

public record UserPeriodPlusMinusDto(
    int UserId,
    string UserName,
    int TotalPlus,
    int TotalMinus,
    int MatchesPlayed);

public record PeriodPlusMinusDto(
    string Label,
    IEnumerable<UserPeriodPlusMinusDto> Users,
    int TotalPeriodMatches);

// ─── Point-reason breakdown ───────────────────────────────────────────────────

public record PointReasonBreakdownItemDto(
    int PointReasonId,
    string PointReasonName,
    string PointType,
    int TotalCount);

public record UserPointReasonBreakdownDto(
    int UserId,
    string UserName,
    IEnumerable<PointReasonBreakdownItemDto> Items);

// ─── Head-to-head ─────────────────────────────────────────────────────────────

public record HeadToHeadUserResultDto(
    int UserId,
    string UserName,
    int TotalPlus,
    int TotalMinus);

public record HeadToHeadMatchDto(
    int MatchId,
    int SeasonId,
    string SeasonName,
    DateTime MatchDate,
    string HomeTeamName,
    string HomeTeamShortName,
    string AwayTeamName,
    string AwayTeamShortName,
    int HomeScore,
    int AwayScore,
    CompletionType CompletionType,
    IEnumerable<HeadToHeadUserResultDto> UserResults);

// ─── User match history ───────────────────────────────────────────────────────

public record MatchHistoryItemDto(
    DateTime MatchDate,
    string OpponentName,
    string OpponentShortName,
    int HomeScore,
    int AwayScore,
    bool IsHome,
    int TotalPlus,
    int TotalMinus,
    int GoalCount,
    int PenaltyCount);

public record WeekMatchHistoryDto(
    int WeekNumber,
    int TotalPlus,
    int TotalMinus,
    int GoalCount,
    int PenaltyCount,
    IEnumerable<MatchHistoryItemDto> Matches);

public record SeasonMatchHistoryDto(
    int SeasonId,
    string SeasonName,
    int TotalPlus,
    int TotalMinus,
    int GoalCount,
    int PenaltyCount,
    IEnumerable<WeekMatchHistoryDto> Weeks);

// ─── Betting trend charts ─────────────────────────────────────────────────────

// Balance = Bets + PositivePoints (kept for backwards compatibility). The components are
// cumulative € values the dashboard can combine as the user chooses; NegativePoints is ≤ 0.
// Payouts (≥ 0, money the user paid in) is only filled for the all-time trend.
public record UserWeeklyBettingBalanceDto(
    int UserId,
    string UserName,
    decimal Balance,
    decimal Bets = 0m,
    decimal PositivePoints = 0m,
    decimal NegativePoints = 0m,
    decimal Payouts = 0m);
public record WeeklyBettingBalancePeriodDto(string Label, IEnumerable<UserWeeklyBettingBalanceDto> Users);

public record UserWeeklyBetDeltaDto(int UserId, string UserName, decimal Delta);
public record WeeklyBetDeltaPeriodDto(string Label, IEnumerable<UserWeeklyBetDeltaDto> Users);

public record SeasonPlusMinusTrendDto(int SeasonId, IEnumerable<PeriodPlusMinusDto> TrendData);
public record SeasonBettingTrendsDto(
    int SeasonId,
    IEnumerable<WeeklyBettingBalancePeriodDto> BettingBalanceTrend,
    IEnumerable<WeeklyBetDeltaPeriodDto> BetDeltaTrend);

// ─── Consolidated dashboard data ──────────────────────────────────────────────

public record DashboardDataDto(
    IEnumerable<SeasonPointsStatsSummaryDto> SeasonStats,
    IEnumerable<SeasonalUserEarningsDto> EarningsBySeason,
    IEnumerable<PeriodPlusMinusDto> TrendData,
    IEnumerable<RosterScorerBySeasonDto> RosterScorers,
    IEnumerable<RosterPenalizedBySeasonDto> RosterPenalized,

    IEnumerable<UserPointsMetricsDto> AllTimeStats,
    AllTimeEarningsDto AllTimeEarnings,
    IEnumerable<PeriodPlusMinusDto> AllTimePlusMinusTrend,
    IEnumerable<AllTimeRosterScorerDto> AllTimeRosterScorers,
    IEnumerable<AllTimeRosterPenalizedDto> AllTimeRosterPenalized,

    IEnumerable<WeeklyBettingBalancePeriodDto> BettingBalanceTrend,
    IEnumerable<WeeklyBettingBalancePeriodDto> AllTimeBettingBalanceTrend,
    IEnumerable<WeeklyBetDeltaPeriodDto> BetDeltaTrend,
    IEnumerable<WeeklyBetDeltaPeriodDto> AllTimeBetDeltaTrend,

    IEnumerable<SeasonPlusMinusTrendDto> PlusMinusTrendBySeason,
    IEnumerable<SeasonBettingTrendsDto> BettingTrendsBySeason);

// --- Consolidated Season data ─────────────────────────────────────────────────

public record SeasonUserDataDto(
    int UserId,
    int TotalPlus,
    int TotalMinus,
    int TotalGoals,
    int TotalPenalties,
    decimal Earnings,
    decimal BettingBalance,
    int GamesPlayed,
    int FightsWon = 0,
    int FightsLost = 0);

public record SeasonalUserDataDto(
    int SeasonId,
    IEnumerable<SeasonUserDataDto> UsersData);

public record PlayerTopStatsDto(
    string Name,
    int Count);

public record SeasonTopRosterPlayersDto(
    int SeasonId,
    PlayerTopStatsDto? TopScorer,
    PlayerTopStatsDto? TopPenalty,
    PlayerTopStatsDto? TopPpScorer,
    PlayerTopStatsDto? TopShScorer
);

public record SeasonTotalsDto(
    // Table data (user's total plus, minus, goals, penalties, earnings)
    IEnumerable<SeasonalUserDataDto> UsersData,
    // Top scorers and penalized, SH and PP goal scorers players for the season
    IEnumerable<SeasonTopRosterPlayersDto> TopRosterPlayers);

// ─── Consolidated Finances stats ───────────────────────────────────────────────────

public record UserFinancialStatsDto(
    int UserId,
    int TotalPluses,
    int TotalMinuses,
    decimal Collected,
    decimal TotalEarnings,
    decimal CanBeCollected,
    decimal BettingBalance,
    decimal Stakes,
    decimal BetWins,
    decimal BetLosses,
    decimal NegativeCash);

public record FinancialStatsDto(
    decimal TotalCollected,
    decimal TotalExpenses,
    decimal CanBeCollected,
    decimal TotalEarnings,
    IEnumerable<ExpenseDto> Expenses,
    IEnumerable<UserFinancialStatsDto> FinancesByUser);

// ─── Achievement system ───────────────────────────────────────────────────────

public record AchievementOccurrenceDto(
    int?      MatchId,
    DateTime? OccurredOn,
    int?      WeekNumber,
    int?      SeasonId,
    string?   SeasonName,
    string?   RosterPlayerName,
    int?      Value,
    int?      MatchNumber = null
);

public record AchievementResultDto(
    string                                Id,
    bool                                  Earned,
    int                                   Level,
    int                                   Count,
    int                                   CurrentLevelAt,
    int?                                  NextLevelAt,
    IEnumerable<AchievementOccurrenceDto> Occurrences
);

public record UserAchievementsDto(
    IEnumerable<AchievementResultDto> Achievements
);

/// <summary>Which users have earned a given achievement (level ≥ 1).</summary>
public record AchievementHolderDto(
    string           Id,
    IEnumerable<int> HolderUserIds
);

public record AchievementHoldersDto(
    IEnumerable<AchievementHolderDto> Achievements
);
