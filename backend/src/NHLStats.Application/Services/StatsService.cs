using Microsoft.EntityFrameworkCore;
using NHLStats.Application.DTOs;
using NHLStats.Application.Interfaces;
using NHLStats.Domain;
using NHLStats.Domain.Entities;

namespace NHLStats.Application.Services;

public class StatsService : IStatsService
{
    private readonly NhlStatsDbContext _db;
    private readonly ISeasonStatsService _seasonStats;
    private readonly IRosterStatsService _rosterStats;
    private readonly IEarningsService _earnings;
    private readonly IMatchStatsService _matchStats;

    public StatsService(
        NhlStatsDbContext db,
        ISeasonStatsService seasonStats,
        IRosterStatsService rosterStats,
        IEarningsService earnings,
        IMatchStatsService matchStats)
    {
        _db = db;
        _seasonStats = seasonStats;
        _rosterStats = rosterStats;
        _earnings = earnings;
        _matchStats = matchStats;
    }

    public async Task<DashboardDataDto> GetDashboardDataAsync(bool includeNoPointsSeasons = false)
    {
        var allSeasons = await _db.Seasons.AsNoTracking()
            .OrderByDescending(s => s.StartedOn)
            .ToListAsync();

        // Seasons without plus/minus points only hold goals and penalties, so they are left out
        // of the dashboard (per-season and all-time figures alike) unless asked for.
        var excludedSeasonIds = includeNoPointsSeasons
            ? new HashSet<int>()
            : allSeasons.Where(s => !s.PointsEnabled).Select(s => s.Id).ToHashSet();
        bool Included(int seasonId) => !excludedSeasonIds.Contains(seasonId);

        var seasonStats = (await _seasonStats.FetchSeasonPointsStatisticsAsync())
            .Where(s => Included(s.SeasonId)).ToList();
        var earningsBySeason = (await _earnings.GetEarningsBySeasonAsync())
            .Where(s => Included(s.SeasonId)).ToList();
        var rosterScorers = (await _rosterStats.GetAllGoalScorersByUserAsync())
            .Where(s => Included(s.SeasonId)).ToList();
        var rosterPenalized = (await _rosterStats.GetAllPenaltyPlayersByUserAsync())
            .Where(s => Included(s.SeasonId)).ToList();
        var trendData = await _matchStats.GetWeeklyPlusMinusTrendAsync();

        var allTimeStats = await _seasonStats.GetAllTimeStatsAsync(seasonStats);
        var allTimeEarnings = await _earnings.GetAllTimeEarningsAsync(earningsBySeason);
        var allTimePlusMinusTrend = await _matchStats.GetAllTimePlusMinusTrendAsync(excludedSeasonIds);
        var allTimeRosterScorers = await _rosterStats.GetAllTimeRosterScorerAsync(rosterScorers);
        var allTimeRosterPenalized = await _rosterStats.GetAllTimePenaltyPlayersByUserAsync(rosterPenalized);

        var (allTimeBettingBalanceTrend, allTimeBetDeltaTrend) = await GetAllTimeBettingTrendsAsync(excludedSeasonIds);

        var plusMinusTrendBySeason = new List<SeasonPlusMinusTrendDto>();
        var bettingTrendsBySeason = new List<SeasonBettingTrendsDto>();
        foreach (var season in allSeasons.Where(s => Included(s.Id)))
        {
            var weeklyTrend = await _matchStats.BuildWeeklyPeriodsAsync(season.Id);
            plusMinusTrendBySeason.Add(new SeasonPlusMinusTrendDto(season.Id, weeklyTrend));

            var (balance, delta) = await GetWeeklyBettingTrendsAsync(season.Id, weeklyTrend);
            bettingTrendsBySeason.Add(new SeasonBettingTrendsDto(season.Id, balance, delta));
        }

        // The latest season (allSeasons is newest first) is also shown on its own.
        var latestTrends = bettingTrendsBySeason.FirstOrDefault();
        var bettingBalanceTrend = latestTrends?.BettingBalanceTrend ?? Enumerable.Empty<WeeklyBettingBalancePeriodDto>();
        var betDeltaTrend = latestTrends?.BetDeltaTrend ?? Enumerable.Empty<WeeklyBetDeltaPeriodDto>();

        return new DashboardDataDto(
            seasonStats,
            earningsBySeason,
            trendData,
            rosterScorers,
            rosterPenalized,

            allTimeStats,
            allTimeEarnings,
            allTimePlusMinusTrend,
            allTimeRosterScorers,
            allTimeRosterPenalized,

            bettingBalanceTrend,
            allTimeBettingBalanceTrend,
            betDeltaTrend,
            allTimeBetDeltaTrend,

            plusMinusTrendBySeason,
            bettingTrendsBySeason);
    }

    public async Task<SeasonTotalsDto> GetSeasonTotalsAsync(MatchPhase? phase = null)
    {
        var pointStats = await _seasonStats.FetchSeasonPointsStatisticsAsync(phase);
        var goalStats = await _seasonStats.FetchSeasonGoalStatisicsAsync(phase);
        var penaltyStats = await _seasonStats.FetchSeasonPenaltyStatisticsAsync(phase);

        var matchesBySeason = await _db.Matches
            .AsNoTracking()
            .Where(m => !phase.HasValue || m.Phase == phase.Value)
            .Select(m => new { m.Id, m.SeasonId })
            .ToListAsync();

        var gamesPlayedBySeasonAndUser = await CountGamesPlayedAsync(phase);

        var fightCounts = await _db.UserMatchFights
            .AsNoTracking()
            .Where(f => f.UserMatch != null && (!phase.HasValue || (f.UserMatch.Match != null && f.UserMatch.Match.Phase == phase.Value)))
            .GroupBy(f => new { f.UserMatch!.SeasonId, f.UserMatch.UserId, f.Outcome })
            .Select(g => new { g.Key.SeasonId, g.Key.UserId, g.Key.Outcome, Count = g.Count() })
            .ToListAsync();
        var fightsBySeasonUserOutcome = fightCounts.ToDictionary(x => (x.SeasonId, x.UserId, x.Outcome), x => x.Count);

        var seasonIds = pointStats.Select(ps => ps.SeasonId)
            .Union(goalStats.Select(gs => gs.SeasonId))
            .Union(penaltyStats.Select(ps => ps.SeasonId))
            .Union(matchesBySeason.Select(m => m.SeasonId))
            .Distinct();

        var seasons = await _db.Seasons
            .AsNoTracking()
            .Include(s => s.SeasonUsers)
            .Where(s => seasonIds.Contains(s.Id))
            .ToListAsync();

        var earningsBySeasonAndUser = new Dictionary<int, Dictionary<int, BettingBreakdown>>();
        foreach (var season in seasons)
        {
            var matchIds = matchesBySeason
                .Where(m => m.SeasonId == season.Id)
                .Select(m => m.Id)
                .ToList();
            earningsBySeasonAndUser[season.Id] = await _earnings.ComputeEarningsForMatchesAsync(matchIds);
        }

        var seasonalUserData = seasons
            .Select(s =>
            {
                var seasonPointStats = pointStats.FirstOrDefault(ps => ps.SeasonId == s.Id);
                var seasonGoalStats = goalStats.FirstOrDefault(gs => gs.SeasonId == s.Id);
                var seasonPenaltyStats = penaltyStats.FirstOrDefault(ps => ps.SeasonId == s.Id);
                earningsBySeasonAndUser.TryGetValue(s.Id, out var seasonEarnings);

                var userData = s.SeasonUsers.Select(su =>
                {
                    var pointsStat = seasonPointStats?.UserStats.FirstOrDefault(us => us.UserId == su.UserId);
                    var goalStat = seasonGoalStats?.UserStats.FirstOrDefault(us => us.UserId == su.UserId);
                    var penaltyStat = seasonPenaltyStats?.UserStats.FirstOrDefault(us => us.UserId == su.UserId);
                    BettingBreakdown? fin = null;
                    seasonEarnings?.TryGetValue(su.UserId, out fin);

                    return new SeasonUserDataDto(
                        su.UserId,
                        pointsStat?.TotalPlus ?? 0,
                        pointsStat?.TotalMinus ?? 0,
                        goalStat?.TotalGoals ?? 0,
                        penaltyStat?.TotalPenalties ?? 0,
                        fin?.Earnings ?? 0m,
                        fin?.AvailableBalance ?? 0m,
                        gamesPlayedBySeasonAndUser.GetValueOrDefault((s.Id, su.UserId)),
                        fightsBySeasonUserOutcome.GetValueOrDefault((s.Id, su.UserId, FightOutcome.Won)),
                        fightsBySeasonUserOutcome.GetValueOrDefault((s.Id, su.UserId, FightOutcome.Lost)));
                }).ToList();

                return new SeasonalUserDataDto(s.Id, userData);
            })
            .ToList();

        var topRosterPlayers = await _rosterStats.GetTopRosterPlayersAsync();

        return new SeasonTotalsDto(
            seasonalUserData,
            topRosterPlayers);
    }

    /// <summary>
    /// Counts finished matches each user took part in per season. Users are
    /// pre-registered to every match of the season, so scheduled (None) and
    /// still-running (InProgress) matches are not games played. Legacy aggregated entries
    /// contribute their MatchesPlayed, except for the Playoff filter (they predate
    /// match-level phase tracking and represent regular-season play only).
    /// </summary>
    private async Task<Dictionary<(int SeasonId, int UserId), int>> CountGamesPlayedAsync(MatchPhase? phase)
    {
        var matchCounts = await _db.UserMatches
            .AsNoTracking()
            .Where(um => um.Match != null
                      && um.Match.CompletionType != CompletionType.None
                      && um.Match.CompletionType != CompletionType.InProgress)
            .Where(um => !phase.HasValue || um.Match!.Phase == phase.Value)
            .GroupBy(um => new { um.SeasonId, um.UserId })
            .Select(g => new { g.Key.SeasonId, g.Key.UserId, Count = g.Select(um => um.MatchId).Distinct().Count() })
            .ToListAsync();

        var result = matchCounts.ToDictionary(x => (x.SeasonId, x.UserId), x => x.Count);

        if (phase != MatchPhase.Playoff)
        {
            var aggregated = await _db.UserSeasonAggregatedData
                .AsNoTracking()
                .Select(a => new { a.SeasonId, a.UserId, a.MatchesPlayed })
                .ToListAsync();
            foreach (var a in aggregated)
                result[(a.SeasonId, a.UserId)] = result.GetValueOrDefault((a.SeasonId, a.UserId)) + a.MatchesPlayed;
        }

        return result;
    }

    // ─── Betting balance / delta trends (private — only used by GetDashboardDataAsync) ──

    private async Task<(IEnumerable<WeeklyBettingBalancePeriodDto> Balance, IEnumerable<WeeklyBetDeltaPeriodDto> Delta)>
        GetWeeklyBettingTrendsAsync(int seasonId, List<PeriodPlusMinusDto> currentWeeks)
    {
        var matchDatesLookup = await _db.Matches
            .AsNoTracking()
            .Where(m => m.SeasonId == seasonId && m.MatchDate != null)
            .ToDictionaryAsync(m => m.Id, m => m.MatchDate!.Value.Date);
        var matchDates = matchDatesLookup.Values.Distinct().OrderBy(d => d).ToList();

        if (matchDates.Count == 0 || currentWeeks.Count == 0)
            return (Enumerable.Empty<WeeklyBettingBalancePeriodDto>(), Enumerable.Empty<WeeklyBetDeltaPeriodDto>());

        var seasonStartDate = await _db.Seasons
            .AsNoTracking()
            .Where(s => s.Id == seasonId)
            .Select(s => s.StartedOn)
            .FirstOrDefaultAsync();

        var positivePointRows = await _db.UserMatchPoints
            .AsNoTracking()
            .Where(p => p.UserMatch != null
                     && p.UserMatch!.SeasonId == seasonId
                     && p.PointReason != null
                     && p.PointReason!.PointType == PointType.Positive)
            .Select(p => new { p.UserMatch!.UserId, p.Amount, p.UserMatch.MatchId })
            .ToListAsync();

        var positiveAmountsByDate = positivePointRows
            .Where(p => matchDatesLookup.ContainsKey(p.MatchId))
            .Select(p => new { p.UserId, p.Amount, Date = matchDatesLookup[p.MatchId] })
            .ToList();

        var negativePointRows = await _db.UserMatchPoints
            .AsNoTracking()
            .Where(p => p.UserMatch != null
                     && p.UserMatch!.SeasonId == seasonId
                     && p.PointReason != null
                     && p.PointReason!.PointType == PointType.Negative)
            .Select(p => new { p.UserMatch!.UserId, p.Amount, p.UserMatch.MatchId })
            .ToListAsync();

        var negativeAmountsByDate = negativePointRows
            .Where(p => matchDatesLookup.ContainsKey(p.MatchId))
            .Select(p => new { p.UserId, p.Amount, Date = matchDatesLookup[p.MatchId] })
            .ToList();

        var aggregatedData = await _db.UserSeasonAggregatedData
            .AsNoTracking()
            .Where(a => a.SeasonId == seasonId)
            .ToListAsync();
        var aggregatedPlusByUser = aggregatedData.ToDictionary(a => a.UserId, a => a.TotalPlus);
        var aggregatedMinusByUser = aggregatedData.ToDictionary(a => a.UserId, a => a.TotalMinus);

        var allBets = await _db.Bets
            .AsNoTracking()
            .Where(b => (b.Status == BetStatus.Won || b.Status == BetStatus.Lost)
                     && b.Legs.Any(l => l.Match != null && l.Match.SeasonId == seasonId))
            .Select(b => new
            {
                b.CreatedBy,
                b.Stake,
                b.TotalOdds,
                b.Status,
                LegMatchDates = b.Legs
                    .Where(l => l.Match != null && l.Match.MatchDate != null)
                    .Select(l => l.Match!.MatchDate)
                    .ToList()
            })
            .ToListAsync();

        var creatorIds = allBets.Select(b => b.CreatedBy).Distinct().ToList();
        var creatorToUserId = await _db.Set<NHLStats.Domain.Identity.ApplicationUser>()
            .AsNoTracking()
            .Where(u => creatorIds.Contains(u.Id) && u.UserId.HasValue)
            .ToDictionaryAsync(u => u.Id, u => u.UserId!.Value);

        var betsResolved = allBets
            .Where(b => creatorToUserId.ContainsKey(b.CreatedBy))
            .Select(b => new
            {
                UserId = creatorToUserId[b.CreatedBy],
                WonProfit = b.Status == BetStatus.Won ? BettingConstants.GrossPayout(b.Stake, b.TotalOdds) - b.Stake : 0m,
                LostStake = b.Status == BetStatus.Lost ? b.Stake : 0m,
                MatchDate = b.LegMatchDates
                    .Where(d => d.HasValue)
                    .Select(d => d!.Value.Date)
                    .DefaultIfEmpty(DateTime.MinValue.Date)
                    .Max()
            })
            .ToList();

        var userMap = new Dictionary<int, string>();
        foreach (var week in currentWeeks)
            foreach (var u in week.Users)
                if (!userMap.ContainsKey(u.UserId))
                    userMap[u.UserId] = u.UserName;

        var missingAggUsers = aggregatedPlusByUser.Keys.Except(userMap.Keys).ToList();
        if (missingAggUsers.Count > 0)
        {
            var aggUserNames = await _db.Users.AsNoTracking()
                .Where(u => missingAggUsers.Contains(u.Id))
                .ToDictionaryAsync(u => u.Id, u => u.Name ?? $"User {u.Id}");
            foreach (var kv in aggUserNames)
                userMap[kv.Key] = kv.Value;
        }

        var userIds = userMap.Keys.ToList();
        var positiveCash = userIds.ToDictionary(id => id, _ => 0m);

        var negativeCash = userIds.ToDictionary(id => id, _ => 0m);

        foreach (var (userId, aggPlus) in aggregatedPlusByUser)
            if (positiveCash.ContainsKey(userId))
                positiveCash[userId] += aggPlus * BettingConstants.AggregatedPositiveValue;

        foreach (var (userId, aggMinus) in aggregatedMinusByUser)
            if (negativeCash.ContainsKey(userId))
                negativeCash[userId] += aggMinus * BettingConstants.AggregatedNegativeValue;

        var balancePeriods = new List<WeeklyBettingBalancePeriodDto>();
        var deltaPeriods = new List<WeeklyBetDeltaPeriodDto>();
        DateTime? previousWeekDate = null;

        for (int i = 0; i < currentWeeks.Count; i++)
        {
            var weekDate = i < matchDates.Count ? matchDates[i] : matchDates.Last();

            foreach (var pt in positiveAmountsByDate.Where(p => p.Date == weekDate))
            {
                if (!positiveCash.ContainsKey(pt.UserId))
                    positiveCash[pt.UserId] = 0m;
                positiveCash[pt.UserId] += pt.Amount;
            }

            foreach (var pt in negativeAmountsByDate.Where(p => p.Date == weekDate))
            {
                if (!negativeCash.ContainsKey(pt.UserId))
                    negativeCash[pt.UserId] = 0m;
                negativeCash[pt.UserId] += pt.Amount;
            }

            var betsUpToWeek = betsResolved
                .Where(b => b.MatchDate <= weekDate)
                .GroupBy(b => b.UserId)
                .ToDictionary(
                    g => g.Key,
                    g => (WonProfit: g.Sum(b => b.WonProfit), LostStake: g.Sum(b => b.LostStake)));

            var balanceUsers = userIds.Select(uid =>
            {
                betsUpToWeek.TryGetValue(uid, out var bet);
                var cash = positiveCash.TryGetValue(uid, out var pc) ? pc : 0m;
                var negCash = negativeCash.TryGetValue(uid, out var nc) ? nc : 0m;
                var betNet = bet.WonProfit - bet.LostStake;
                return new UserWeeklyBettingBalanceDto(uid, userMap[uid], cash + betNet, betNet, cash, -negCash);
            }).ToList();
            balancePeriods.Add(new WeeklyBettingBalancePeriodDto(currentWeeks[i].Label, balanceUsers));

            var rangeStart = previousWeekDate.HasValue ? previousWeekDate.Value.AddDays(1) : DateTime.MinValue.Date;
            var betsInRange = betsResolved
                .Where(b => b.MatchDate >= rangeStart && b.MatchDate <= weekDate)
                .GroupBy(b => b.UserId)
                .ToDictionary(
                    g => g.Key,
                    g => (WonProfit: g.Sum(b => b.WonProfit), LostStake: g.Sum(b => b.LostStake)));

            var deltaUsers = userIds.Select(uid =>
            {
                betsInRange.TryGetValue(uid, out var bet);
                return new UserWeeklyBetDeltaDto(uid, userMap[uid], bet.WonProfit - bet.LostStake);
            }).ToList();
            deltaPeriods.Add(new WeeklyBetDeltaPeriodDto(currentWeeks[i].Label, deltaUsers));

            previousWeekDate = weekDate;
        }

        return (balancePeriods, deltaPeriods);
    }

    private async Task<(IEnumerable<WeeklyBettingBalancePeriodDto> Balance, IEnumerable<WeeklyBetDeltaPeriodDto> Delta)>
        GetAllTimeBettingTrendsAsync(IReadOnlySet<int> excludedSeasonIds)
    {
        var allSeasons = await _db.Seasons
            .AsNoTracking()
            .Include(s => s.SeasonUsers)
            .OrderBy(s => s.StartedOn)
            .ToListAsync();

        if (allSeasons.Count == 0)
            return (Enumerable.Empty<WeeklyBettingBalancePeriodDto>(), Enumerable.Empty<WeeklyBetDeltaPeriodDto>());

        var positivePointsBySeason = (await _db.UserMatchPoints
            .AsNoTracking()
            .Where(p => p.UserMatch != null
                     && p.PointReason != null
                     && p.PointReason!.PointType == PointType.Positive)
            .Select(p => new { p.UserMatch!.UserId, p.Amount, p.UserMatch.SeasonId })
            .ToListAsync())
            .GroupBy(p => p.SeasonId)
            .ToDictionary(g => g.Key, g => g.ToList());

        var negativePointsBySeason = (await _db.UserMatchPoints
            .AsNoTracking()
            .Where(p => p.UserMatch != null
                     && p.PointReason != null
                     && p.PointReason!.PointType == PointType.Negative)
            .Select(p => new { p.UserMatch!.UserId, p.Amount, p.UserMatch.SeasonId })
            .ToListAsync())
            .GroupBy(p => p.SeasonId)
            .ToDictionary(g => g.Key, g => g.ToList());

        var aggDataBySeason = (await _db.UserSeasonAggregatedData
            .AsNoTracking()
            .ToListAsync())
            .GroupBy(a => a.SeasonId)
            .ToDictionary(g => g.Key, g => g.ToList());

        var payoutsBySeason = (await _db.UserPayouts
            .AsNoTracking()
            .Select(p => new { p.UserId, p.SeasonId, p.Amount })
            .ToListAsync())
            .GroupBy(p => p.SeasonId)
            .ToDictionary(g => g.Key, g => g.ToList());

        var allBets = await _db.Bets
            .AsNoTracking()
            .Where(b => (b.Status == BetStatus.Won || b.Status == BetStatus.Lost)
                     && b.Legs.Any(l => l.Match != null))
            .Select(b => new
            {
                b.CreatedBy,
                b.Stake,
                b.TotalOdds,
                b.Status,
                SeasonIds = b.Legs
                    .Where(l => l.Match != null)
                    .Select(l => l.Match!.SeasonId)
                    .ToList()
            })
            .ToListAsync();

        var creatorIds = allBets.Select(b => b.CreatedBy).Distinct().ToList();
        var creatorToUserId = await _db.Set<NHLStats.Domain.Identity.ApplicationUser>()
            .AsNoTracking()
            .Where(u => creatorIds.Contains(u.Id) && u.UserId.HasValue)
            .ToDictionaryAsync(u => u.Id, u => u.UserId!.Value);

        var betsResolved = allBets
            .Where(b => creatorToUserId.ContainsKey(b.CreatedBy))
            .Select(b => new
            {
                UserId = creatorToUserId[b.CreatedBy],
                WonProfit = b.Status == BetStatus.Won ? BettingConstants.GrossPayout(b.Stake, b.TotalOdds) - b.Stake : 0m,
                LostStake = b.Status == BetStatus.Lost ? b.Stake : 0m,
                SeasonId = b.SeasonIds.FirstOrDefault()
            })
            .ToList();

        var userNames = await _db.Users.AsNoTracking()
            .ToDictionaryAsync(u => u.Id, u => u.Name ?? $"User {u.Id}");

        var allUserIds = allSeasons
            .SelectMany(s => s.SeasonUsers)
            .Select(su => su.UserId)
            .Distinct()
            .ToHashSet();

        var positiveCash = allUserIds.ToDictionary(id => id, _ => 0m);
        var negativeCash = allUserIds.ToDictionary(id => id, _ => 0m);
        var payoutCash = allUserIds.ToDictionary(id => id, _ => 0m);
        var balancePeriods = new List<WeeklyBettingBalancePeriodDto>();
        var deltaPeriods = new List<WeeklyBetDeltaPeriodDto>();
        var processedSeasonIds = new HashSet<int>();

        foreach (var season in allSeasons)
        {
            processedSeasonIds.Add(season.Id);

            if (aggDataBySeason.TryGetValue(season.Id, out var aggList))
                foreach (var agg in aggList)
                {
                    positiveCash.TryAdd(agg.UserId, 0m);
                    positiveCash[agg.UserId] += agg.TotalPlus * BettingConstants.AggregatedPositiveValue;
                    negativeCash.TryAdd(agg.UserId, 0m);
                    negativeCash[agg.UserId] += agg.TotalMinus * BettingConstants.AggregatedNegativeValue;
                }

            if (positivePointsBySeason.TryGetValue(season.Id, out var pointsList))
                foreach (var pt in pointsList)
                {
                    positiveCash.TryAdd(pt.UserId, 0m);
                    positiveCash[pt.UserId] += pt.Amount;
                }

            if (negativePointsBySeason.TryGetValue(season.Id, out var negativeList))
                foreach (var pt in negativeList)
                {
                    negativeCash.TryAdd(pt.UserId, 0m);
                    negativeCash[pt.UserId] += pt.Amount;
                }

            if (payoutsBySeason.TryGetValue(season.Id, out var payoutList))
                foreach (var payout in payoutList)
                {
                    payoutCash.TryAdd(payout.UserId, 0m);
                    payoutCash[payout.UserId] += payout.Amount;
                }

            var betsUpToSeason = betsResolved
                .Where(b => processedSeasonIds.Contains(b.SeasonId))
                .GroupBy(b => b.UserId)
                .ToDictionary(
                    g => g.Key,
                    g => (WonProfit: g.Sum(b => b.WonProfit), LostStake: g.Sum(b => b.LostStake)));

            // Excluded seasons still feed the running balance, they just get no period of their own.
            if (excludedSeasonIds.Contains(season.Id))
                continue;

            var currentUserIds = allUserIds.ToList();

            var balanceUsers = currentUserIds.Select(uid =>
            {
                betsUpToSeason.TryGetValue(uid, out var bet);
                var cash = positiveCash.TryGetValue(uid, out var pc) ? pc : 0m;
                var negCash = negativeCash.TryGetValue(uid, out var nc) ? nc : 0m;
                var paid = payoutCash.TryGetValue(uid, out var pp) ? pp : 0m;
                var name = userNames.TryGetValue(uid, out var n) ? n : $"User {uid}";
                var betNet = bet.WonProfit - bet.LostStake;
                return new UserWeeklyBettingBalanceDto(uid, name, cash + betNet, betNet, cash, -negCash, paid);
            }).ToList();
            balancePeriods.Add(new WeeklyBettingBalancePeriodDto(season.Name, balanceUsers));

            var betsInRange = betsResolved
                .Where(b => b.SeasonId == season.Id)
                .GroupBy(b => b.UserId)
                .ToDictionary(
                    g => g.Key,
                    g => (WonProfit: g.Sum(b => b.WonProfit), LostStake: g.Sum(b => b.LostStake)));

            var deltaUsers = currentUserIds.Select(uid =>
            {
                betsInRange.TryGetValue(uid, out var bet);
                var name = userNames.TryGetValue(uid, out var n) ? n : $"User {uid}";
                return new UserWeeklyBetDeltaDto(uid, name, bet.WonProfit - bet.LostStake);
            }).ToList();
            deltaPeriods.Add(new WeeklyBetDeltaPeriodDto(season.Name, deltaUsers));
        }

        return (balancePeriods, deltaPeriods);
    }
}
