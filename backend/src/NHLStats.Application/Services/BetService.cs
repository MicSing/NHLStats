using Microsoft.EntityFrameworkCore;
using NHLStats.Application.Caching;
using NHLStats.Application.DTOs;
using NHLStats.Application.Interfaces;
using NHLStats.Domain;
using NHLStats.Domain.Entities;
using NHLStats.Domain.Identity;

namespace NHLStats.Application.Services;

public class BetService : IBetService
{
    private readonly NhlStatsDbContext _db;
    private readonly IBettingBalanceService _balanceService;
    private readonly IBettingOddsService _oddsService;
    private readonly IStatsCache? _cache;

    public BetService(NhlStatsDbContext db, IBettingBalanceService balanceService, IBettingOddsService oddsService, IStatsCache? cache = null)
    {
        _db = db;
        _balanceService = balanceService;
        _oddsService = oddsService;
        _cache = cache;
    }

    private static string MakeShortId(Guid id) => "B-" + id.ToString("N").Substring(0, 6).ToUpperInvariant();

    private async Task<string> ResolveNameAsync(string loginId)
    {
        var user = await _db.Set<ApplicationUser>()
            .AsNoTracking()
            .Include(u => u.User)
            .FirstOrDefaultAsync(u => u.Id == loginId);
        return user?.User?.Name ?? user?.UserName ?? loginId;
    }

    private async Task<Dictionary<string, string>> ResolveNamesAsync(IEnumerable<string> loginIds)
    {
        var ids = loginIds.Distinct().ToList();
        var users = await _db.Set<ApplicationUser>()
            .AsNoTracking()
            .Include(u => u.User)
            .Where(u => ids.Contains(u.Id))
            .ToListAsync();
        return users.ToDictionary(u => u.Id, u => u.User?.Name ?? u.UserName ?? u.Id);
    }

    private static string DescribeShutoutLeg(BetLeg l, bool hostedSideWins)
    {
        var hostedTeamId = l.Match?.Season?.HostedTeamId;
        string? hostedName = hostedTeamId == l.Match?.HomeTeamId ? l.Match?.HomeTeam?.Name
            : hostedTeamId == l.Match?.AwayTeamId ? l.Match?.AwayTeam?.Name
            : null;
        string? opponentName = hostedTeamId == l.Match?.HomeTeamId ? l.Match?.AwayTeam?.Name
            : hostedTeamId == l.Match?.AwayTeamId ? l.Match?.HomeTeam?.Name
            : null;
        if (hostedName == null || opponentName == null)
            return hostedSideWins ? "Hosted Team Shutout Win" : "Opponent Shutout Win";

        var (winner, shutOut) = hostedSideWins ? (hostedName, opponentName) : (opponentName, hostedName);
        return $"{winner} win, {shutOut} score 0";
    }

    private static BetDto ToDto(Bet bet, IEnumerable<BetLeg> legs, string createdByName)
    {
        var legDtos = legs
            .OrderBy(l => l.Id)
            .Select(l => new BetLegDto(
                l.Id,
                l.MatchId,
                l.Match?.MatchNumber ?? 0,
                l.Match?.SeasonId ?? 0,
                l.Match?.HomeTeam?.Name,
                l.Match?.AwayTeam?.Name,
                l.BetType,
                l.UserId,
                l.TeamId,
                l.BetType == BetType.TeamDraw ? "Draw"
                    : l.BetType == BetType.MatchTotalGoals ? $"{l.Occasions}+ Goals"
                    : l.BetType == BetType.HostedShutoutWin ? DescribeShutoutLeg(l, hostedSideWins: true)
                    : l.BetType == BetType.OpponentShutoutWin ? DescribeShutoutLeg(l, hostedSideWins: false)
                    : (l.BetType == BetType.TeamWin || l.BetType == BetType.TeamWinOrDraw || IsTeamPeriodBetType(l.BetType)) ? l.Team?.Name : l.User?.Name,
                l.Odds,
                l.Occasions,
                l.Status,
                l.EvaluatedOn,
                Period: l.Period))
            .ToList();

        return new BetDto(
            bet.Id,
            MakeShortId(bet.Id),
            bet.CreatedBy,
            createdByName,
            bet.Stake,
            bet.TotalOdds,
            bet.Status,
            bet.Status == BetStatus.Won ? BettingConstants.GrossPayout(bet.Stake, bet.TotalOdds) : null,
            bet.CreatedOn,
            bet.UpdatedOn,
            bet.EvaluatedOn,
            legDtos);
    }

    private IQueryable<Bet> BetsWithLegsQuery(string loginId) =>
        _db.Bets
            .AsNoTracking()
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
                    .ThenInclude(m => m!.HomeTeam)
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
                    .ThenInclude(m => m!.AwayTeam)
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
                    .ThenInclude(m => m!.Season)
            .Include(b => b.Legs)
                .ThenInclude(l => l.User)
            .Include(b => b.Legs)
                .ThenInclude(l => l.Team)
            .Where(b => b.CreatedBy == loginId);

    public async Task<IReadOnlyList<BetDto>> GetActiveAsync(string loginId)
    {
        var bets = await BetsWithLegsQuery(loginId)
            .Where(b => b.Status == BetStatus.Pending)
            .OrderByDescending(b => b.CreatedOn)
            .ToListAsync();
        var name = await ResolveNameAsync(loginId);
        return bets.Select(b => ToDto(b, b.Legs, name)).ToList();
    }

    public async Task<IReadOnlyList<BetDto>> GetHistoryAsync(string loginId, int? seasonId)
    {
        var query = BetsWithLegsQuery(loginId)
            .Where(b => b.Status != BetStatus.Pending);
        if (seasonId.HasValue)
        {
            query = query.Where(b => b.Legs.Any(l => l.Match!.SeasonId == seasonId.Value));
        }
        var bets = await query.OrderByDescending(b => b.CreatedOn).ToListAsync();
        var name = await ResolveNameAsync(loginId);
        return bets.Select(b => ToDto(b, b.Legs, name)).ToList();
    }

    private static BetLegDto AnonymizeLeg(BetLegDto leg) => new BetLegDto(
        leg.Id,
        MatchId: leg.MatchId,
        MatchNumber: leg.MatchNumber,
        SeasonId: leg.SeasonId,
        HomeTeamName: leg.HomeTeamName,
        AwayTeamName: leg.AwayTeamName,
        BetType: default,
        UserId: null,
        TeamId: null,
        TargetName: null,
        Odds: 0,
        Occasions: 1,
        leg.Status,
        leg.EvaluatedOn,
        IsAnonymized: true);

    public async Task<IReadOnlyList<BetDto>> GetAllBetsAsync(string? currentLoginId)
    {
        // The full ticket list is the same for every viewer (only the masking below differs), and
        // several pages plus every "match completed" push re-request it — so it is cached until
        // the next data change.
        var bets = _cache != null
            ? await _cache.GetOrCreateAsync("bets:all", LoadAllBetsAsync)
            : await LoadAllBetsAsync();

        return bets.Select(dto =>
        {
            if (dto.CreatedBy == currentLoginId) return dto;
            var anonymizedLegs = dto.Legs
                .Select(l => l.EvaluatedOn == null && dto.Status == BetStatus.Pending ? AnonymizeLeg(l) : l)
                .ToList();
            return dto with { Legs = anonymizedLegs };
        }).ToList();
    }

    private async Task<IReadOnlyList<BetDto>> LoadAllBetsAsync()
    {
        var bets = await _db.Bets
            .AsNoTracking()
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
                    .ThenInclude(m => m!.HomeTeam)
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
                    .ThenInclude(m => m!.AwayTeam)
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
                    .ThenInclude(m => m!.Season)
            .Include(b => b.Legs)
                .ThenInclude(l => l.User)
            .Include(b => b.Legs)
                .ThenInclude(l => l.Team)
            .OrderByDescending(b => b.CreatedOn)
            .ToListAsync();
        var names = await ResolveNamesAsync(bets.Select(b => b.CreatedBy));
        return bets.Select(b => ToDto(b, b.Legs, names.GetValueOrDefault(b.CreatedBy, b.CreatedBy))).ToList();
    }

    public async Task<PlaceBetResult> PlaceBetAsync(string loginId, CreateBetDto dto)
    {
        if (dto.Legs == null || dto.Legs.Count == 0)
            return new PlaceBetResult(null, "Ticket must contain at least one leg.");
        if (dto.Stake <= 0)
            return new PlaceBetResult(null, "Bet stake must be greater than 0.");

        var matchIds = dto.Legs.Select(l => l.MatchId).Distinct().ToList();
        var matches = await _db.Matches.AsNoTracking()
            .Where(m => matchIds.Contains(m.Id))
            .ToDictionaryAsync(m => m.Id);
        var pointlessMatchIds = (await _db.Matches.AsNoTracking()
            .Where(m => matchIds.Contains(m.Id) && !m.Season!.PointsEnabled)
            .Select(m => m.Id)
            .ToListAsync()).ToHashSet();

        var appUser = await _db.Set<ApplicationUser>()
            .AsNoTracking()
            .FirstOrDefaultAsync(u => u.Id == loginId);
        var currentUserId = appUser?.UserId;

        var userMatchIds = currentUserId.HasValue
            ? (await _db.UserMatches.AsNoTracking()
                .Where(um => matchIds.Contains(um.MatchId) && um.UserId == currentUserId.Value)
                .Select(um => um.MatchId)
                .ToListAsync()).ToHashSet()
            : new HashSet<int>();

        var hostedTeamByMatch = await _db.Matches.AsNoTracking()
            .Where(m => matchIds.Contains(m.Id))
            .Select(m => new { m.Id, m.Season!.HostedTeamId })
            .ToDictionaryAsync(m => m.Id, m => m.HostedTeamId);

        var legsToInsert = new List<BetLeg>();
        decimal totalOdds = 1m;
        var matchesWithTeamOutcomeLeg = new HashSet<int>();
        var matchesWithGoalTotalLeg = new HashSet<int>();
        var matchesWithPlusPointLeg = new HashSet<int>();
        var matchesWithMinusPointLeg = new HashSet<int>();
        var matchesWithShutoutLeg = new HashSet<int>();
        var matchesWithHostedShutoutLeg = new HashSet<int>();
        var matchesWithOpponentShutoutLeg = new HashSet<int>();
        var matchesWithPlusPointOccasions1Leg = new HashSet<int>();
        var matchesWithMinusPointOccasions1Leg = new HashSet<int>();
        var oddsChanged = new List<OddsChangedLegDto>();

        for (var legIndex = 0; legIndex < dto.Legs.Count; legIndex++)
        {
            var legDto = dto.Legs[legIndex];
            if (!matches.TryGetValue(legDto.MatchId, out var match))
                return new PlaceBetResult(null, $"Match {legDto.MatchId} not found.");
            if (match.CompletionType == CompletionType.InProgress)
                return new PlaceBetResult(null, $"Match {legDto.MatchId} is in progress. Betting is locked.");
            if (match.CompletionType != CompletionType.None)
                return new PlaceBetResult(null, $"Match {legDto.MatchId} is already completed. Betting is closed.");
            if (pointlessMatchIds.Contains(legDto.MatchId))
                return new PlaceBetResult(null, $"Match {legDto.MatchId} belongs to a season without plus/minus points. Betting is closed.");

            var validationError = await ValidateLegPayloadAsync(match, legDto.BetType, legDto.UserId, legDto.TeamId, userMatchIds.Contains(legDto.MatchId), legDto.Period);
            if (validationError != null) return new PlaceBetResult(null, validationError);

            if (userMatchIds.Contains(legDto.MatchId))
            {
                if (legDto.BetType == BetType.TeamDraw ||
                    legDto.BetType == BetType.UserPlusPoint ||
                    legDto.BetType == BetType.UserMinusPoint ||
                    legDto.BetType == BetType.OpponentShutoutWin)
                    return new PlaceBetResult(null, "Match participants can only bet on team win, player goals, penalties, hosted-team period markets and hosted-team shutout.");

                if ((legDto.BetType == BetType.UserGoal || legDto.BetType == BetType.UserPenalty || IsUserPeriodBetType(legDto.BetType))
                    && currentUserId.HasValue && legDto.UserId == currentUserId.Value)
                    return new PlaceBetResult(null, "You cannot bet on yourself.");
            }

            if (legDto.BetType == BetType.TeamWin || legDto.BetType == BetType.TeamWinOrDraw || legDto.BetType == BetType.TeamDraw)
            {
                if (!matchesWithTeamOutcomeLeg.Add(legDto.MatchId))
                    return new PlaceBetResult(null, $"Only one match-result bet (1, X, 1X) is allowed per match in a single ticket.");
                if (matchesWithShutoutLeg.Contains(legDto.MatchId))
                    return new PlaceBetResult(null, "Cannot combine match result and shutout win for the same match in a single ticket.");
            }

            if (legDto.BetType == BetType.MatchTotalGoals)
            {
                if (!matchesWithGoalTotalLeg.Add(legDto.MatchId))
                    return new PlaceBetResult(null, "Only one total-goals bet is allowed per match in a single ticket.");
            }

            if (legDto.BetType == BetType.HostedShutoutWin || legDto.BetType == BetType.OpponentShutoutWin)
            {
                if (!matchesWithShutoutLeg.Add(legDto.MatchId))
                    return new PlaceBetResult(null, "Only one shutout-win bet is allowed per match in a single ticket.");
                if (matchesWithTeamOutcomeLeg.Contains(legDto.MatchId))
                    return new PlaceBetResult(null, "Cannot combine match result and shutout win for the same match in a single ticket.");

                if (legDto.BetType == BetType.HostedShutoutWin)
                {
                    matchesWithHostedShutoutLeg.Add(legDto.MatchId);
                    if (matchesWithPlusPointOccasions1Leg.Contains(legDto.MatchId))
                        return new PlaceBetResult(null, "Cannot combine hosted-team shutout win with a plus-point bet for the same match in a single ticket.");
                }
                else
                {
                    matchesWithOpponentShutoutLeg.Add(legDto.MatchId);
                    if (matchesWithMinusPointOccasions1Leg.Contains(legDto.MatchId))
                        return new PlaceBetResult(null, "Cannot combine opponent shutout win with a minus-point bet for the same match in a single ticket.");
                }
            }

            if (legDto.BetType == BetType.UserPlusPoint)
            {
                if (!matchesWithPlusPointLeg.Add(legDto.MatchId))
                    return new PlaceBetResult(null, "Only one plus-point bet is allowed per match in a single ticket.");
            }

            if (legDto.BetType == BetType.UserMinusPoint)
            {
                if (!matchesWithMinusPointLeg.Add(legDto.MatchId))
                    return new PlaceBetResult(null, "Only one minus-point bet is allowed per match in a single ticket.");
            }

            var periodConflict = FindPeriodConflict(legsToInsert, legDto, hostedTeamByMatch.GetValueOrDefault(legDto.MatchId));
            if (periodConflict != null) return new PlaceBetResult(null, periodConflict);

            var occasions = legDto.BetType == BetType.MatchTotalGoals ? Math.Max(BettingConstants.MinGoalThreshold, legDto.Occasions)
                : IsUserEventBetType(legDto.BetType) ? Math.Max(1, legDto.Occasions)
                : 1;

            if (legDto.BetType == BetType.UserPlusPoint && occasions == 1)
            {
                matchesWithPlusPointOccasions1Leg.Add(legDto.MatchId);
                if (matchesWithHostedShutoutLeg.Contains(legDto.MatchId))
                    return new PlaceBetResult(null, "Cannot combine hosted-team shutout win with a plus-point bet for the same match in a single ticket.");
            }
            if (legDto.BetType == BetType.UserMinusPoint && occasions == 1)
            {
                matchesWithMinusPointOccasions1Leg.Add(legDto.MatchId);
                if (matchesWithOpponentShutoutLeg.Contains(legDto.MatchId))
                    return new PlaceBetResult(null, "Cannot combine opponent shutout win with a minus-point bet for the same match in a single ticket.");
            }

            // Odds are only (re)computed by the background job when a match finishes —
            // placing a bet never triggers recalculation. If nothing has been computed yet
            // for this leg, it's simply not available for betting.
            decimal lockedOdds;
            decimal? lockedProbability;
            if (IsPeriodBetType(legDto.BetType))
            {
                var oddsBetType = BetTypeToOddsBetType(legDto.BetType);
                var targetId = IsTeamPeriodBetType(legDto.BetType) ? legDto.TeamId : legDto.UserId;
                var oddsRow = await _db.MatchOdds.FirstOrDefaultAsync(o =>
                    o.MatchId == legDto.MatchId && o.BetType == oddsBetType && o.TargetId == targetId && o.Period == legDto.Period);
                if (oddsRow == null || oddsRow.Probability < BettingConstants.MinBettableProbability)
                    return new PlaceBetResult(null, "This period selection is not available for betting.");
                lockedOdds = oddsRow.Odds;
                lockedProbability = oddsRow.Probability;
            }
            else if (legDto.BetType == BetType.MatchTotalGoals)
            {
                var oddsRow = await _db.MatchOdds.FirstOrDefaultAsync(o =>
                    o.MatchId == legDto.MatchId && o.BetType == OddsBetType.MatchTotalGoals && o.TargetId == occasions);
                if (oddsRow == null || oddsRow.Probability < BettingConstants.MinBettableProbability || oddsRow.Odds < BettingConstants.MinBettableOdds)
                    return new PlaceBetResult(null, "This total-goals threshold is not available for betting.");
                lockedOdds = oddsRow.Odds;
                lockedProbability = oddsRow.Probability;
            }
            else if (occasions > 1 && IsUserEventBetType(legDto.BetType) && legDto.UserId.HasValue)
            {
                var oddsBetType = BetTypeToOddsBetType(legDto.BetType);
                var occasionsResult = await _oddsService.GetUserEventOddsForOccasionsAsync(legDto.MatchId, oddsBetType, legDto.UserId.Value, occasions);
                if (occasionsResult == null)
                    return new PlaceBetResult(null, "This selection is not available for betting.");
                lockedOdds = occasionsResult.Odds;
                lockedProbability = occasionsResult.Probability;
            }
            else
            {
                var oddsRow = await GetOddsForLegAsync(legDto.MatchId, legDto.BetType, legDto.UserId, legDto.TeamId);
                if (oddsRow != null && oddsRow.Probability < BettingConstants.MinBettableProbability)
                    return new PlaceBetResult(null, "Probability too low — this selection is not available for betting.");
                lockedOdds = oddsRow?.Odds ?? 1.0m;
                lockedProbability = oddsRow?.Probability;
            }

            if (lockedOdds < BettingConstants.MinBettableOdds)
                return new PlaceBetResult(null, "Odds for this bet are too low and cannot be placed.");

            if (legDto.ExpectedOdds is decimal expected && Math.Round(expected, 2) != Math.Round(lockedOdds, 2))
                oddsChanged.Add(new OddsChangedLegDto(legIndex, legDto.MatchId, legDto.BetType, legDto.UserId, legDto.TeamId, occasions, expected, lockedOdds, legDto.Period));
            totalOdds = Math.Floor(totalOdds * lockedOdds * 100m) / 100m;

            legsToInsert.Add(new BetLeg
            {
                MatchId = legDto.MatchId,
                BetType = legDto.BetType,
                UserId = (legDto.BetType == BetType.TeamWin || legDto.BetType == BetType.TeamWinOrDraw || legDto.BetType == BetType.TeamDraw
                          || legDto.BetType == BetType.HostedShutoutWin || legDto.BetType == BetType.OpponentShutoutWin || legDto.BetType == BetType.MatchTotalGoals
                          || IsTeamPeriodBetType(legDto.BetType))
                    ? null : legDto.UserId,
                TeamId = (legDto.BetType == BetType.TeamDraw || legDto.BetType == BetType.HostedShutoutWin
                          || legDto.BetType == BetType.OpponentShutoutWin || legDto.BetType == BetType.MatchTotalGoals
                          || IsUserPeriodBetType(legDto.BetType))
                    ? null : legDto.TeamId,
                Period = IsPeriodBetType(legDto.BetType) ? legDto.Period : null,
                Odds = lockedOdds,
                Probability = lockedProbability,
                Occasions = occasions,
                Status = BetLegStatus.Pending,
                OddsFormulaVersion = BettingConstants.CurrentOddsFormulaVersion
            });
        }

        // Odds moved since the client loaded them (e.g. it missed an OddsUpdated push): don't place
        // the ticket at a price the user never saw — hand back the current odds to confirm again.
        if (oddsChanged.Count > 0)
            return new PlaceBetResult(null, "Odds have changed since the ticket was built.", oddsChanged);

        var balance = await _balanceService.GetBalanceAsync(loginId);
        if (dto.Stake > balance.AvailableBalance)
            return new PlaceBetResult(null, "Insufficient betting balance.");
        if (balance.MaxWinCap > 0 && dto.Stake * totalOdds > balance.MaxWinCap)
            return new PlaceBetResult(null, $"Potential winnings exceed max win cap of {balance.MaxWinCap:F2}€.");

        var bet = new Bet
        {
            Id = Guid.NewGuid(),
            CreatedBy = loginId,
            Stake = dto.Stake,
            TotalOdds = totalOdds,
            Status = BetStatus.Pending,
            CreatedOn = DateTime.UtcNow,
            Legs = legsToInsert
        };

        _db.Bets.Add(bet);
        await _db.SaveChangesAsync();

        var saved = await BetsWithLegsQuery(loginId).FirstAsync(b => b.Id == bet.Id);
        var name = await ResolveNameAsync(loginId);
        return new PlaceBetResult(ToDto(saved, saved.Legs, name), null);
    }

    public async Task<(bool Success, string? Error)> CancelBetAsync(Guid betId, string loginId)
    {
        var bet = await _db.Bets
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
            .FirstOrDefaultAsync(b => b.Id == betId && b.CreatedBy == loginId);
        if (bet == null) return (false, "Bet not found.");
        if (bet.Status != BetStatus.Pending) return (false, "Only pending bets can be cancelled.");

        foreach (var leg in bet.Legs)
        {
            if (leg.Match == null) continue;
            if (leg.Match.CompletionType == CompletionType.InProgress)
                return (false, "A match in this ticket is in progress. Cannot cancel bet.");
            if (leg.Match.CompletionType != CompletionType.None)
                return (false, "A match in this ticket is already completed. Cannot cancel bet.");
        }

        _db.Bets.Remove(bet);
        await _db.SaveChangesAsync();
        return (true, null);
    }

    public async Task CancelBetsForPlayerInMatchAsync(int matchId, int userId)
    {
        // Fetch all non-cancelled legs for this player in this match.
        // We intentionally do NOT filter by Pending only: if EvaluateMatchBetsAsync ran
        // first (e.g. match was completed before the player was removed), the leg may
        // already be Lost — but it should still be Cancelled and the ticket re-evaluated.
        var legs = await _db.BetLegs
            .Include(l => l.Bet)
                .ThenInclude(b => b!.Legs)
            .Where(l => l.MatchId == matchId && l.UserId == userId
                        && l.Status != BetLegStatus.Cancelled)
            .ToListAsync();

        if (legs.Count == 0) return;

        var now = DateTime.UtcNow;
        foreach (var leg in legs)
        {
            leg.Status = BetLegStatus.Cancelled;
            leg.EvaluatedOn = now;
        }

        // Re-evaluate every affected ticket using the authoritative RollupStatus helper.
        // This handles all combinations: (Pending→Cancelled), (Lost→Cancelled),
        // (Won→Cancelled) and multi-leg tickets where only some legs are cancelled.
        var affectedBets = legs
            .Where(l => l.Bet != null)
            .Select(l => l.Bet!)
            .DistinctBy(b => b.Id)
            .ToList();

        foreach (var bet in affectedBets)
        {
            var newStatus = RollupStatus(bet.Legs);
            if (newStatus != bet.Status)
            {
                bet.Status = newStatus;
                bet.UpdatedOn = now;
                bet.EvaluatedOn = now;
            }
        }

        await _db.SaveChangesAsync();
    }

    public async Task<int> CancelOpenBetsForSeasonAsync(int seasonId)
    {
        // Legs on matches that are not finished yet; a finished match's legs are already settled.
        var legs = await _db.BetLegs
            .Include(l => l.Bet)
                .ThenInclude(b => b!.Legs)
            .Where(l => l.Match!.SeasonId == seasonId
                        && (l.Match.CompletionType == CompletionType.None || l.Match.CompletionType == CompletionType.InProgress)
                        && l.Status == BetLegStatus.Pending)
            .ToListAsync();

        if (legs.Count == 0) return 0;

        var now = DateTime.UtcNow;
        foreach (var leg in legs)
        {
            leg.Status = BetLegStatus.Cancelled;
            leg.EvaluatedOn = now;
        }

        var affectedBets = legs
            .Where(l => l.Bet != null)
            .Select(l => l.Bet!)
            .DistinctBy(b => b.Id)
            .ToList();

        foreach (var bet in affectedBets)
        {
            var newStatus = RollupStatus(bet.Legs);
            if (newStatus != bet.Status)
            {
                bet.Status = newStatus;
                bet.UpdatedOn = now;
                bet.EvaluatedOn = now;
            }
        }

        await _db.SaveChangesAsync();
        return affectedBets.Count;
    }

    public async Task EvaluateMatchBetsAsync(int matchId)
    {
        var match = await _db.Matches.AsNoTracking().FirstOrDefaultAsync(m => m.Id == matchId);
        if (match == null) return;

        var legs = await _db.BetLegs
            .Include(l => l.Bet)
                .ThenInclude(b => b!.Legs)
            .Where(l => l.MatchId == matchId)
            .ToListAsync();
        if (legs.Count == 0) return;

        bool matchCompleted = match.CompletionType != CompletionType.None
                              && match.CompletionType != CompletionType.InProgress;

        int? anyWinnerId = !matchCompleted ? null
            : match.HomeScore > match.AwayScore ? match.HomeTeamId
            : match.AwayScore > match.HomeScore ? match.AwayTeamId
            : (int?)null;

        int? regulationWinnerId = matchCompleted && match.CompletionType == CompletionType.RegularTime
            ? anyWinnerId
            : null;

        bool isDraw = matchCompleted && match.HomeScore == match.AwayScore;
        bool isOtOrSo = matchCompleted &&
            (match.CompletionType == CompletionType.Overtime ||
             match.CompletionType == CompletionType.Shootout);

        var hostedTeamId = await _db.Seasons.AsNoTracking()
            .Where(s => s.Id == match.SeasonId)
            .Select(s => s.HostedTeamId)
            .FirstOrDefaultAsync();

        bool? hostedShutoutWon = !matchCompleted || hostedTeamId is not int hosted
            ? (bool?)null
            : hosted == match.HomeTeamId
                ? (match.HomeScore > match.AwayScore && match.AwayScore == 0)
                : hosted == match.AwayTeamId
                    ? (match.AwayScore > match.HomeScore && match.HomeScore == 0)
                    : (bool?)null;

        bool? opponentShutoutWon = !matchCompleted || hostedTeamId is not int hostedForOpp
            ? (bool?)null
            : hostedForOpp == match.HomeTeamId
                ? (match.AwayScore > match.HomeScore && match.HomeScore == 0)
                : hostedForOpp == match.AwayTeamId
                    ? (match.HomeScore > match.AwayScore && match.AwayScore == 0)
                    : (bool?)null;

        int totalGoals = match.HomeScore + match.AwayScore;

        // Current roster for this match — used to detect legs whose player
        // was removed from the match and should therefore be cancelled.
        var participantUserIds = (await _db.UserMatches
            .Where(um => um.MatchId == matchId)
            .Select(um => um.UserId)
            .ToListAsync()).ToHashSet();

        var userGoalCounts = await _db.UserMatchGoals
            .Include(g => g.UserMatch)
            .Where(g => g.UserMatch!.MatchId == matchId && g.GoalType != GoalType.Shootout)
            .GroupBy(g => g.UserMatch!.UserId)
            .Select(g => new { UserId = g.Key, Count = g.Sum(x => x.Count) })
            .ToDictionaryAsync(x => x.UserId, x => x.Count);

        var userPenaltyCounts = await _db.UserMatchPenalties
            .Include(p => p.UserMatch)
            .Where(p => p.UserMatch!.MatchId == matchId)
            .GroupBy(p => p.UserMatch!.UserId)
            .Select(g => new { UserId = g.Key, Count = g.Sum(x => x.Count) })
            .ToDictionaryAsync(x => x.UserId, x => x.Count);

        var userPlusPointCounts = await _db.UserMatchPoints
            .Include(p => p.UserMatch)
            .Include(p => p.PointReason)
            .Where(p => p.UserMatch!.MatchId == matchId && p.PointReason!.PointType == PointType.Positive)
            .GroupBy(p => p.UserMatch!.UserId)
            .Select(g => new { UserId = g.Key, Count = g.Count() })
            .ToDictionaryAsync(x => x.UserId, x => x.Count);

        var userMinusPointCounts = await _db.UserMatchPoints
            .Include(p => p.UserMatch)
            .Include(p => p.PointReason)
            .Where(p => p.UserMatch!.MatchId == matchId && p.PointReason!.PointType == PointType.Negative)
            .GroupBy(p => p.UserMatch!.UserId)
            .Select(g => new { UserId = g.Key, Count = g.Count() })
            .ToDictionaryAsync(x => x.UserId, x => x.Count);

        // Period legs are judged from the match timeline; a match that wasn't recorded period by
        // period can't settle them, so they are cancelled instead.
        var periodSummary = matchCompleted && legs.Any(l => IsPeriodBetType(l.BetType))
            ? (await MatchPeriodTimeline.LoadAsync(_db, [matchId])).GetValueOrDefault(matchId)
            : null;

        var now = DateTime.UtcNow;
        var affectedBets = new HashSet<Bet>();

        foreach (var leg in legs)
        {
            if (matchCompleted && IsPeriodBetType(leg.BetType) && periodSummary == null)
            {
                leg.Status = BetLegStatus.Cancelled;
                leg.EvaluatedOn = now;
                if (leg.Bet != null) affectedBets.Add(leg.Bet);
                continue;
            }

            // If this leg targets a specific player and that player is no longer
            // registered for this match, the leg must be cancelled regardless of
            // the match result. This makes re-evaluation a full truth-check that
            // self-heals without needing a separate manual storno step.
            if ((IsUserEventBetType(leg.BetType) || IsUserPeriodBetType(leg.BetType))
                && leg.UserId.HasValue
                && !participantUserIds.Contains(leg.UserId.Value))
            {
                leg.Status = BetLegStatus.Cancelled;
                leg.EvaluatedOn = now;
                if (leg.Bet != null) affectedBets.Add(leg.Bet);
                continue;
            }

            bool? won = leg.BetType switch
            {
                BetType.TeamWin => !matchCompleted || !leg.TeamId.HasValue
                    ? (bool?)null
                    : regulationWinnerId.HasValue && regulationWinnerId.Value == leg.TeamId.Value,
                BetType.TeamWinOrDraw => !matchCompleted || !leg.TeamId.HasValue
                    ? (bool?)null
                    : (anyWinnerId.HasValue && anyWinnerId.Value == leg.TeamId.Value) || isDraw,
                BetType.TeamDraw => !matchCompleted ? (bool?)null : (isDraw || isOtOrSo),
                BetType.UserGoal => leg.UserId.HasValue
                    ? userGoalCounts.GetValueOrDefault(leg.UserId.Value) >= leg.Occasions
                    : (bool?)null,
                BetType.UserPenalty => leg.UserId.HasValue
                    ? userPenaltyCounts.GetValueOrDefault(leg.UserId.Value) >= leg.Occasions
                    : (bool?)null,
                BetType.UserPlusPoint => leg.UserId.HasValue
                    ? userPlusPointCounts.GetValueOrDefault(leg.UserId.Value) >= leg.Occasions
                    : (bool?)null,
                BetType.UserMinusPoint => leg.UserId.HasValue
                    ? userMinusPointCounts.GetValueOrDefault(leg.UserId.Value) >= leg.Occasions
                    : (bool?)null,
                BetType.MatchTotalGoals => !matchCompleted ? (bool?)null : totalGoals >= leg.Occasions,
                BetType.HostedShutoutWin => hostedShutoutWon,
                BetType.OpponentShutoutWin => opponentShutoutWon,
                BetType.UserPeriodGoal => periodSummary == null || !leg.UserId.HasValue || !leg.Period.HasValue
                    ? (bool?)null
                    : periodSummary.UserScored(leg.UserId.Value, leg.Period.Value),
                BetType.UserPeriodPenalty => periodSummary == null || !leg.UserId.HasValue || !leg.Period.HasValue
                    ? (bool?)null
                    : periodSummary.UserPenalized(leg.UserId.Value, leg.Period.Value),
                BetType.TeamPeriodGoal => periodSummary == null || !leg.TeamId.HasValue || !leg.Period.HasValue
                    ? (bool?)null
                    : periodSummary.TeamScored(isOpponent: leg.TeamId != hostedTeamId, leg.Period.Value),
                BetType.TeamPeriodPenalty => periodSummary == null || !leg.TeamId.HasValue || !leg.Period.HasValue
                    ? (bool?)null
                    : periodSummary.TeamPenalized(isOpponent: leg.TeamId != hostedTeamId, leg.Period.Value),
                _ => null
            };

            if (won.HasValue)
            {
                leg.Status = won.Value ? BetLegStatus.Won : BetLegStatus.Lost;
                leg.EvaluatedOn = now;
                if (leg.Bet != null) affectedBets.Add(leg.Bet);
            }
        }

        foreach (var bet in affectedBets)
        {
            var newStatus = RollupStatus(bet.Legs);
            if (newStatus != BetStatus.Pending)
            {
                bet.Status = newStatus;
                bet.EvaluatedOn = now;
                bet.UpdatedOn = now;
            }
        }

        await _db.SaveChangesAsync();
    }

    /// <summary>
    /// Resets every bet leg tied to this match back to Pending (clearing its evaluated outcome),
    /// then re-rolls up every affected ticket via the authoritative RollupStatus helper — a bet
    /// only reverts to Pending if none of its other legs (from other matches) are Lost/Cancelled.
    /// Used when an admin resets a match's stats/score back to not-played.
    /// </summary>
    public async Task ResetMatchBetsAsync(int matchId)
    {
        var legs = await _db.BetLegs
            .Include(l => l.Bet)
                .ThenInclude(b => b!.Legs)
            .Where(l => l.MatchId == matchId)
            .ToListAsync();
        if (legs.Count == 0) return;

        var now = DateTime.UtcNow;
        var affectedBets = new HashSet<Bet>();
        foreach (var leg in legs)
        {
            leg.Status = BetLegStatus.Pending;
            leg.EvaluatedOn = null;
            if (leg.Bet != null) affectedBets.Add(leg.Bet);
        }

        foreach (var bet in affectedBets)
        {
            var newStatus = RollupStatus(bet.Legs);
            if (newStatus != bet.Status)
            {
                bet.Status = newStatus;
                bet.UpdatedOn = now;
                bet.EvaluatedOn = newStatus == BetStatus.Pending ? null : now;
            }
        }

        await _db.SaveChangesAsync();
    }

    /// <summary>
    /// Recalculates TotalOdds for Won bets whose legs are not actually independent, so the
    /// naive "multiply every leg's odds" math overstated the payout:
    ///  - 2+ same-type plus/minus-point legs stacked on the same match (now capped at 1 per
    ///    match per type at placement time), and
    ///  - a shutout-win leg paired with a same-match plus/minus-point leg at Occasions == 1,
    ///    which the match-completion auto-point rule (see docs/adr/0003) guarantees together.
    /// Each offending match's redundant legs collapse to their single highest odds (using
    /// union-find so a match hit by both rules at once — e.g. a shutout leg plus two legacy
    /// same-type point legs — collapses to ONE group, not two multiplied-together groups);
    /// all other legs are untouched. Pure function of leg data — safe to re-run at any time
    /// (see docs/adr/0002, docs/adr/0003).
    /// </summary>
    public async Task<int> RecalculateCorrelatedLegOddsAsync()
    {
        var wonBets = await _db.Bets
            .Include(b => b.Legs)
            .Where(b => b.Status == BetStatus.Won)
            .ToListAsync();

        int recalculated = 0;
        foreach (var bet in wonBets)
        {
            var newTotalOdds = RecomputeCollapsedTotalOdds(bet.Legs);
            if (newTotalOdds != bet.TotalOdds)
            {
                bet.TotalOdds = newTotalOdds;
                recalculated++;
            }
        }

        if (recalculated > 0)
            await _db.SaveChangesAsync();

        return recalculated;
    }

    /// <summary>
    /// One-time bootstrap: recovers BetLeg.Probability for every leg that predates that field
    /// (Probability == null), by inverting its currently-stored Odds under its own
    /// OddsFormulaVersion via OddsFormula.Invert. Covers every leg regardless of Bet.Status —
    /// Pending and Cancelled legs get their base probability on record too, not just
    /// already-evaluated ones, so nothing is left needing this later.
    ///
    /// Meant to run once per environment (called from Program.cs on startup, after migrations),
    /// but is naturally idempotent and cheap to re-run: only legs still missing Probability are
    /// touched, so once every leg has been backfilled this is a no-op query. A leg whose Odds
    /// can't be safely inverted (e.g. below 1.0) is left with Probability still null; downstream
    /// consumers (RecalculateHistoricalTicketOddsAsync) simply skip such legs rather than fail.
    /// </summary>
    public async Task<int> BackfillLegacyProbabilitiesAsync()
    {
        var legs = await _db.BetLegs
            .Include(l => l.Match)
                .ThenInclude(m => m!.Season)
            .Where(l => l.Probability == null)
            .ToListAsync();

        int backfilled = 0;
        foreach (var leg in legs)
        {
            if (!OddsFormulaTiers.TryFromDecimal(leg.OddsFormulaVersion, out var tier)) continue; // unknown version — nothing safe to invert

            var hostedTeamId = leg.Match?.Season?.HostedTeamId;
            var isHostedTeamLeg = leg.BetType == BetType.TeamWin && leg.TeamId.HasValue && leg.TeamId == hostedTeamId;
            var margin = OddsFormula.MarginFor(tier, leg.BetType, leg.Occasions, isHostedTeamLeg, leg.MatchId);
            var probability = OddsFormula.Invert(tier, margin, leg.Odds);
            if (!probability.HasValue) continue; // can't safely recover — leave null, retried on the next startup

            leg.Probability = probability;
            backfilled++;
        }

        if (backfilled > 0)
            await _db.SaveChangesAsync();

        return backfilled;
    }

    /// <summary>
    /// Reprices every leg not already on <paramref name="targetVersion"/>, of every
    /// already-evaluated (Won/Lost) ticket, to that formula version via OddsFormula — stamping
    /// each repriced leg with it — then recomputes TotalOdds from the repriced legs (reusing the
    /// same redundancy-collapsing math as RecalculateCorrelatedLegOddsAsync). Pending tickets are
    /// untouched — their odds lock in at placement time same as always — and Cancelled tickets
    /// don't pay out, so there's nothing to correct there either.
    ///
    /// Purely a repricing operation — it never invents a probability. A leg's Odds are only ever
    /// touched here if BetLeg.Probability is already on record for it, via a leg placed since that
    /// field existed, or via BackfillLegacyProbabilitiesAsync having filled it in first. A leg
    /// still missing Probability is left exactly as it was, not silently guessed at.
    ///
    /// Safe to re-run: a leg already on targetVersion is skipped.
    /// </summary>
    public async Task<int> RecalculateHistoricalTicketOddsAsync(decimal targetVersion = BettingConstants.CurrentOddsFormulaVersion)
    {
        if (!OddsFormulaTiers.TryFromDecimal(targetVersion, out var targetTier))
            throw new ArgumentOutOfRangeException(nameof(targetVersion), targetVersion, "Unknown odds formula version.");

        var bets = await _db.Bets
            .Include(b => b.Legs)
                .ThenInclude(l => l.Match)
                    .ThenInclude(m => m!.Season)
            .Where(b => b.Status == BetStatus.Won || b.Status == BetStatus.Lost)
            .Where(b => b.Legs.Any(l => l.OddsFormulaVersion != targetVersion && l.Probability != null))
            .ToListAsync();

        int updated = 0;
        foreach (var bet in bets)
        {
            bool changed = false;
            foreach (var leg in bet.Legs)
            {
                if (leg.OddsFormulaVersion == targetVersion) continue;
                if (leg.Probability is not { } probability) continue; // no base probability on record — nothing safe to reprice from

                var hostedTeamId = leg.Match?.Season?.HostedTeamId;
                var isHostedTeamLeg = leg.BetType == BetType.TeamWin && leg.TeamId.HasValue && leg.TeamId == hostedTeamId;
                var targetMargin = OddsFormula.MarginFor(targetTier, leg.BetType, leg.Occasions, isHostedTeamLeg, leg.MatchId);
                leg.Odds = OddsFormula.Compute(targetTier, probability, targetMargin);
                leg.OddsFormulaVersion = targetVersion;
                changed = true;
            }

            if (changed)
            {
                bet.TotalOdds = RecomputeCollapsedTotalOdds(bet.Legs);
                updated++;
            }
        }

        if (updated > 0)
            await _db.SaveChangesAsync();

        return updated;
    }

    private static decimal RecomputeCollapsedTotalOdds(IEnumerable<BetLeg> legs)
    {
        var legList = legs.ToList();
        var groups = BuildRedundancyGroups(legList);
        var groupedLegIds = groups.SelectMany(g => g.Select(l => l.Id)).ToHashSet();

        var collapsedFactor = groups.Aggregate(1m, (acc, g) =>
            Math.Floor(acc * g.Max(l => l.Odds) * 100m) / 100m);

        var otherLegsFactor = legList
            .Where(l => !groupedLegIds.Contains(l.Id))
            .Aggregate(1m, (acc, l) => Math.Floor(acc * l.Odds * 100m) / 100m);

        return Math.Floor(otherLegsFactor * collapsedFactor * 100m) / 100m;
    }

    /// <summary>
    /// Groups (size &gt;= 2) of legs on the same bet that are policy-redundant with each other,
    /// via union-find over two edge kinds within each match:
    ///  (1) same-BetType edges for UserPlusPoint/UserMinusPoint — ANY 2+ same-type legs on one
    ///      match are redundant, unconditional on Occasions.
    ///  (2) shutout-correlation edges: HostedShutoutWin &lt;-&gt; each UserPlusPoint leg with
    ///      Occasions == 1 on that match; OpponentShutoutWin &lt;-&gt; each UserMinusPoint leg with
    ///      Occasions == 1 on that match (see docs/adr/0003).
    /// Union-find (rather than two independent passes) is required so a match hit by both rule
    /// kinds at once collapses into a single group instead of being double-collapsed and still
    /// overstating TotalOdds.
    /// </summary>
    private static List<List<BetLeg>> BuildRedundancyGroups(List<BetLeg> legList)
    {
        var parent = legList.ToDictionary(l => l.Id, l => l.Id);
        int Find(int x) => parent[x] == x ? x : (parent[x] = Find(parent[x]));
        void Union(int a, int b)
        {
            var ra = Find(a);
            var rb = Find(b);
            if (ra != rb) parent[ra] = rb;
        }

        foreach (var matchGroup in legList.GroupBy(l => l.MatchId))
        {
            var matchLegs = matchGroup.ToList();

            foreach (var betType in new[] { BetType.UserPlusPoint, BetType.UserMinusPoint })
            {
                var sameType = matchLegs.Where(l => l.BetType == betType).ToList();
                for (int i = 1; i < sameType.Count; i++) Union(sameType[0].Id, sameType[i].Id);
            }

            var hostedShutout = matchLegs.FirstOrDefault(l => l.BetType == BetType.HostedShutoutWin);
            if (hostedShutout != null)
            {
                foreach (var plusLeg in matchLegs.Where(l => l.BetType == BetType.UserPlusPoint && l.Occasions == 1))
                    Union(hostedShutout.Id, plusLeg.Id);
            }

            var opponentShutout = matchLegs.FirstOrDefault(l => l.BetType == BetType.OpponentShutoutWin);
            if (opponentShutout != null)
            {
                foreach (var minusLeg in matchLegs.Where(l => l.BetType == BetType.UserMinusPoint && l.Occasions == 1))
                    Union(opponentShutout.Id, minusLeg.Id);
            }
        }

        var byId = legList.ToDictionary(l => l.Id);
        return byId.Keys
            .GroupBy(Find)
            .Where(g => g.Count() >= 2)
            .Select(g => g.Select(id => byId[id]).ToList())
            .ToList();
    }

    private static BetStatus RollupStatus(IEnumerable<BetLeg> legs)
    {
        var list = legs.ToList();
        if (list.Any(l => l.Status == BetLegStatus.Cancelled)) return BetStatus.Cancelled;
        if (list.Any(l => l.Status == BetLegStatus.Lost)) return BetStatus.Lost;
        if (list.All(l => l.Status == BetLegStatus.Won)) return BetStatus.Won;
        return BetStatus.Pending;
    }

    private async Task<string?> ValidateLegPayloadAsync(Match match, BetType betType, int? userId, int? teamId, bool isUserInMatch, int? period)
    {
        if (IsPeriodBetType(betType) && !MatchPeriod.IsValid(period))
            return "A valid period (1-3, 4 = overtime) is required for period bet types.";

        if (betType == BetType.TeamDraw || betType == BetType.HostedShutoutWin || betType == BetType.OpponentShutoutWin)
            return null;

        if (betType == BetType.MatchTotalGoals)
        {
            var completedCount = await _db.Matches.AsNoTracking()
                .Where(m => m.SeasonId == match.SeasonId
                            && m.CompletionType != CompletionType.None
                            && m.CompletionType != CompletionType.InProgress)
                .CountAsync();
            if (completedCount < 10)
                return "At least 10 completed matches are required before betting on total goals.";
            return null;
        }

        if (betType == BetType.TeamWin || betType == BetType.TeamWinOrDraw || IsTeamPeriodBetType(betType))
        {
            if (!teamId.HasValue) return "TeamId is required for team-based bet type.";
            if (teamId.Value != match.HomeTeamId && teamId.Value != match.AwayTeamId)
                return "TeamId must be one of the match teams.";
            if (isUserInMatch)
            {
                var season = await _db.Seasons.AsNoTracking().FirstOrDefaultAsync(s => s.Id == match.SeasonId);
                if (season?.HostedTeamId == null || teamId.Value != season.HostedTeamId)
                    return "You can only bet on the season's hosted team.";
            }
            return null;
        }

        if (!userId.HasValue) return "UserId is required for user-based bet types.";
        var userExists = await _db.Users.AnyAsync(u => u.Id == userId.Value);
        if (!userExists) return "User not found.";
        return null;
    }

    private async Task<MatchOdds?> GetOddsForLegAsync(int matchId, BetType betType, int? userId, int? teamId)
    {
        var oddsBetType = betType switch
        {
            BetType.TeamWin           => OddsBetType.TeamWin,
            BetType.TeamWinOrDraw     => OddsBetType.TeamWinOrDraw,
            BetType.TeamDraw          => OddsBetType.Draw,
            BetType.UserGoal          => OddsBetType.UserGoal,
            BetType.UserPenalty       => OddsBetType.UserPenalty,
            BetType.UserPlusPoint     => OddsBetType.UserPlusPoint,
            BetType.UserMinusPoint    => OddsBetType.UserMinusPoint,
            BetType.HostedShutoutWin  => OddsBetType.HostedShutoutWin,
            BetType.OpponentShutoutWin => OddsBetType.OpponentShutoutWin,
            _ => OddsBetType.TeamWin
        };
        var targetId = (betType == BetType.TeamWin || betType == BetType.TeamWinOrDraw) ? teamId
            : (betType == BetType.TeamDraw || betType == BetType.HostedShutoutWin || betType == BetType.OpponentShutoutWin) ? (int?)null
            : userId;

        return await _db.MatchOdds
            .FirstOrDefaultAsync(o => o.MatchId == matchId && o.BetType == oddsBetType && (targetId == null ? o.TargetId == null : o.TargetId == targetId));
    }

    private static bool IsUserPeriodBetType(BetType betType) =>
        betType is BetType.UserPeriodGoal or BetType.UserPeriodPenalty;

    private static bool IsTeamPeriodBetType(BetType betType) =>
        betType is BetType.TeamPeriodGoal or BetType.TeamPeriodPenalty;

    private static bool IsPeriodBetType(BetType betType) => IsUserPeriodBetType(betType) || IsTeamPeriodBetType(betType);

    /// <summary>
    /// Period legs that would be (near) implied by another leg of the same match on the ticket are
    /// refused, so a ticket can't stack the same outcome twice:
    ///  - the same period selection twice,
    ///  - a player's period goal/penalty with that player's whole-match goal/penalty,
    ///  - a player's period goal/penalty with the hosted team's goal/penalty in that same period.
    /// Different periods and different players combine freely.
    /// </summary>
    private static string? FindPeriodConflict(IEnumerable<BetLeg> placed, CreateBetLegDto leg, int? hostedTeamId)
    {
        static (BetType Whole, BetType UserPeriod, BetType TeamPeriod)? Family(BetType t) => t switch
        {
            BetType.UserGoal or BetType.UserPeriodGoal or BetType.TeamPeriodGoal =>
                (BetType.UserGoal, BetType.UserPeriodGoal, BetType.TeamPeriodGoal),
            BetType.UserPenalty or BetType.UserPeriodPenalty or BetType.TeamPeriodPenalty =>
                (BetType.UserPenalty, BetType.UserPeriodPenalty, BetType.TeamPeriodPenalty),
            _ => null,
        };

        if (Family(leg.BetType) is not { } family) return null;

        foreach (var other in placed.Where(l => l.MatchId == leg.MatchId))
        {
            if (Family(other.BetType) != family) continue;

            bool sameSelection = IsPeriodBetType(leg.BetType) && other.BetType == leg.BetType && other.Period == leg.Period
                                 && (IsTeamPeriodBetType(leg.BetType) ? other.TeamId == leg.TeamId : other.UserId == leg.UserId);
            if (sameSelection)
                return "The same period selection can only be on a ticket once.";

            bool userPeriodVsWhole =
                (leg.BetType == family.UserPeriod && other.BetType == family.Whole && other.UserId == leg.UserId)
                || (leg.BetType == family.Whole && other.BetType == family.UserPeriod && other.UserId == leg.UserId);
            if (userPeriodVsWhole)
                return "Cannot combine a player's period bet with the same player's whole-match bet in a single ticket.";

            bool userPeriodVsHostedPeriod =
                (leg.BetType == family.UserPeriod && other.BetType == family.TeamPeriod
                    && other.TeamId == hostedTeamId && other.Period == leg.Period)
                || (leg.BetType == family.TeamPeriod && other.BetType == family.UserPeriod
                    && leg.TeamId == hostedTeamId && other.Period == leg.Period);
            if (userPeriodVsHostedPeriod)
                return "Cannot combine a player's period bet with the hosted team's bet on the same period in a single ticket.";
        }

        return null;
    }

    private static bool IsUserEventBetType(BetType betType) =>
        betType is BetType.UserGoal or BetType.UserPenalty or BetType.UserPlusPoint or BetType.UserMinusPoint;

    private static OddsBetType BetTypeToOddsBetType(BetType betType) => betType switch
    {
        BetType.UserGoal       => OddsBetType.UserGoal,
        BetType.UserPenalty    => OddsBetType.UserPenalty,
        BetType.UserPlusPoint  => OddsBetType.UserPlusPoint,
        BetType.UserMinusPoint => OddsBetType.UserMinusPoint,
        BetType.TeamWin        => OddsBetType.TeamWin,
        BetType.TeamWinOrDraw  => OddsBetType.TeamWinOrDraw,
        BetType.UserPeriodGoal    => OddsBetType.UserPeriodGoal,
        BetType.UserPeriodPenalty => OddsBetType.UserPeriodPenalty,
        BetType.TeamPeriodGoal    => OddsBetType.TeamPeriodGoal,
        BetType.TeamPeriodPenalty => OddsBetType.TeamPeriodPenalty,
        _                      => OddsBetType.Draw
    };
}
