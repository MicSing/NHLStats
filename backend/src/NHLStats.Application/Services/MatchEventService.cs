using Microsoft.EntityFrameworkCore;
using NHLStats.Application.DTOs;
using NHLStats.Application.Interfaces;
using NHLStats.Domain;
using NHLStats.Domain.Entities;

namespace NHLStats.Application.Services;

public class MatchEventService : IMatchEventService
{
    private readonly NhlStatsDbContext _db;
    private readonly IUserMatchService _userMatchService;
    private readonly IBetService _betService;
    private readonly IMatchService _matchService;

    public MatchEventService(
        NhlStatsDbContext db,
        IUserMatchService userMatchService,
        IBetService betService,
        IMatchService matchService)
    {
        _db = db;
        _userMatchService = userMatchService;
        _betService = betService;
        _matchService = matchService;
    }

    private static MatchEventDto ToDto(MatchEvent e, IReadOnlyList<MatchEventAssistDto>? assists = null)
    {
        var goal = e.UserMatchGoal;
        var penalty = e.UserMatchPenalty;
        var point = e.UserMatchPoint;
        var fight = e.UserMatchFight;

        string? playerName = null;
        int? rosterPlayerId = null;
        int? userMatchId = null;
        string? userName = null;
        string? pointReasonName = null;
        PointType? pointType = null;
        GoalType? goalType = null;

        if (goal != null)
        {
            rosterPlayerId = goal.RosterPlayerId;
            playerName = $"{goal.RosterPlayer?.FirstName} {goal.RosterPlayer?.Surname}".Trim();
            userMatchId = goal.UserMatchId;
            userName = goal.UserMatch?.User?.Name;
            goalType = goal.GoalType;
        }
        else if (penalty != null)
        {
            rosterPlayerId = penalty.RosterPlayerId;
            playerName = $"{penalty.RosterPlayer?.FirstName} {penalty.RosterPlayer?.Surname}".Trim();
            userMatchId = penalty.UserMatchId;
            userName = penalty.UserMatch?.User?.Name;
        }
        else if (point != null)
        {
            userMatchId = point.UserMatchId;
            userName = point.UserMatch?.User?.Name;
            pointReasonName = point.PointReason?.Name;
            pointType = point.PointReason?.PointType;
        }
        else if (fight != null)
        {
            rosterPlayerId = fight.RosterPlayerId;
            playerName = fight.RosterPlayer == null ? null : $"{fight.RosterPlayer.FirstName} {fight.RosterPlayer.Surname}".Trim();
            userMatchId = fight.UserMatchId;
            userName = fight.UserMatch?.User?.Name;
        }

        // Our goal that no user scored is a computer-controlled (AI) teammate's goal.
        var isAi = !e.IsOpponent && goal == null
            && e.EventType is MatchEventType.Goal or MatchEventType.ShootoutGoal;
        if (isAi && e.AiRosterPlayer != null)
        {
            rosterPlayerId = e.AiRosterPlayerId;
            playerName = $"{e.AiRosterPlayer.FirstName} {e.AiRosterPlayer.Surname}".Trim();
        }

        return new MatchEventDto(
            e.Id,
            e.MatchId,
            e.OrderIndex,
            e.EventType,
            e.IsOpponent,
            e.EventSubtype,
            e.UserMatchGoalId,
            e.UserMatchPenaltyId,
            e.UserMatchPointId,
            rosterPlayerId,
            playerName,
            userMatchId,
            userName,
            pointReasonName,
            pointType,
            goalType,
            e.CreatedAt,
            e.Period,
            e.GameClock,
            isAi,
            assists ?? [],
            e.UserMatchFightId,
            fight?.Outcome);
    }

    public async Task<IEnumerable<MatchEventDto>> GetEventsByMatchAsync(int matchId)
    {
        var events = await _db.MatchEvents
            .AsNoTracking()
            .Include(e => e.UserMatchGoal)
                .ThenInclude(g => g!.RosterPlayer)
            .Include(e => e.UserMatchGoal)
                .ThenInclude(g => g!.UserMatch)
                    .ThenInclude(um => um!.User)
            .Include(e => e.UserMatchPenalty)
                .ThenInclude(p => p!.RosterPlayer)
            .Include(e => e.UserMatchPenalty)
                .ThenInclude(p => p!.UserMatch)
                    .ThenInclude(um => um!.User)
            .Include(e => e.UserMatchPoint)
                .ThenInclude(p => p!.PointReason)
            .Include(e => e.UserMatchPoint)
                .ThenInclude(p => p!.UserMatch)
                    .ThenInclude(um => um!.User)
            .Include(e => e.UserMatchFight)
                .ThenInclude(f => f!.RosterPlayer)
            .Include(e => e.UserMatchFight)
                .ThenInclude(f => f!.UserMatch)
                    .ThenInclude(um => um!.User)
            .Include(e => e.AiRosterPlayer)
            .Where(e => e.MatchId == matchId)
            .OrderBy(e => e.OrderIndex)
            .ToListAsync();

        // Assists (statistics only): users' and computer-controlled teammates', grouped by goal event.
        var goalEventIds = events.Where(e => e.UserMatchGoalId.HasValue)
            .ToDictionary(e => e.UserMatchGoalId!.Value, e => e.Id);
        var userAssists = await _db.UserMatchAssists.AsNoTracking()
            .Include(a => a.RosterPlayer)
            .Include(a => a.UserMatch).ThenInclude(um => um!.User)
            .Where(a => a.UserMatch!.MatchId == matchId)
            .ToListAsync();
        var aiAssists = await _db.MatchAiAssists.AsNoTracking()
            .Include(a => a.RosterPlayer)
            .Where(a => a.MatchId == matchId)
            .ToListAsync();

        static string Name(RosterPlayer? r) => $"{r?.FirstName} {r?.Surname}".Trim();
        var assistsByEvent = userAssists
            .Select(a => (
                eventId: a.MatchEventId ?? (a.UserMatchGoalId.HasValue ? goalEventIds.GetValueOrDefault(a.UserMatchGoalId.Value) : (int?)null),
                a.Id, a.CreatedAt,
                dto: new MatchEventAssistDto(a.RosterPlayerId, Name(a.RosterPlayer), a.UserMatch?.UserId, a.UserMatch?.User?.Name, false)))
            .Concat(aiAssists.Select(a => (
                eventId: a.MatchEventId,
                a.Id, a.CreatedAt,
                dto: new MatchEventAssistDto(a.RosterPlayerId, Name(a.RosterPlayer), null, null, true))))
            .Where(x => x.eventId.HasValue)
            .GroupBy(x => x.eventId!.Value)
            .ToDictionary(g => g.Key, g => (IReadOnlyList<MatchEventAssistDto>)g.OrderBy(x => x.CreatedAt).Select(x => x.dto).ToList());

        return events.Select(e => ToDto(e, assistsByEvent.GetValueOrDefault(e.Id)));
    }

    public async Task<(MatchEventDto? result, string? error)> AddEventAsync(int matchId, CreateTeamMatchEventDto dto)
    {
        var match = await _db.Matches
            .Include(m => m.Season)
            .FirstOrDefaultAsync(m => m.Id == matchId);
        if (match == null)
            return (null, $"Match {matchId} not found.");

        // A fight belongs to a user and a player: it is recorded through the user's fights.
        if (dto.EventType == MatchEventType.Fight)
            return (null, "Fights are recorded for a user: POST /api/usermatches/{userMatchId}/fights.");

        var maxOrder = await _db.MatchEvents
            .Where(e => e.MatchId == matchId)
            .Select(e => (int?)e.OrderIndex)
            .MaxAsync() ?? 0;

        var nextOrder = maxOrder + 1;

        var matchEvent = new MatchEvent
        {
            MatchId = matchId,
            OrderIndex = nextOrder,
            EventType = dto.EventType,
            IsOpponent = dto.IsOpponent,
            EventSubtype = dto.EventSubtype,
            CreatedAt = DateTime.UtcNow
        };

        _db.MatchEvents.Add(matchEvent);

        bool hostedIsHome = match.HomeTeamId == match.Season?.HostedTeamId;

        if (dto.EventType == MatchEventType.Goal)
        {
            if (dto.IsOpponent)
            {
                if (hostedIsHome) match.AwayScore++;
                else match.HomeScore++;
            }
            else
            {
                if (hostedIsHome) match.HomeScore++;
                else match.AwayScore++;
            }
        }
        else if (dto.EventType == MatchEventType.PeriodChange)
        {
            if (match.CompletionType == CompletionType.None)
            {
                match.CompletionType = CompletionType.InProgress;
                if (!match.MatchDate.HasValue)
                    match.MatchDate = DateTime.UtcNow;
            }
        }
        else if (dto.EventType == MatchEventType.MatchEnd)
        {
            var targetCompletion = dto.EventSubtype switch
            {
                "OT" => CompletionType.Overtime,
                "SO" => CompletionType.Shootout,
                _ => CompletionType.RegularTime
            };

            match.CompletionType = targetCompletion;
            if (!match.MatchDate.HasValue)
                match.MatchDate = DateTime.UtcNow;

            await _db.SaveChangesAsync();

            await _userMatchService.ApplyMatchEndAutoPointsAsync(
                matchId, match.HomeScore, match.AwayScore,
                match.Season?.HostedTeamId, match.HomeTeamId);
            await _betService.EvaluateMatchBetsAsync(matchId);
            await _matchService.HandleMatchCompletedAsync(matchId);
            return (ToDto(matchEvent), null);
        }

        await _db.SaveChangesAsync();

        return (ToDto(matchEvent), null);
    }

    public async Task<(bool success, string? error)> ReorderEventsAsync(int matchId, List<int> eventIds)
    {
        var events = await _db.MatchEvents
            .Where(e => e.MatchId == matchId)
            .ToListAsync();

        if (events.Count != eventIds.Count || !events.All(e => eventIds.Contains(e.Id)))
            return (false, "Event ID list does not match existing events for this match.");

        var dict = events.ToDictionary(e => e.Id);

        // Step 1: Set temporary negative indices to avoid unique constraint collision
        for (int i = 0; i < eventIds.Count; i++)
        {
            dict[eventIds[i]].OrderIndex = -(i + 1);
        }
        await _db.SaveChangesAsync();

        // Step 2: Set final positive indices
        for (int i = 0; i < eventIds.Count; i++)
        {
            dict[eventIds[i]].OrderIndex = i + 1;
        }
        await _db.SaveChangesAsync();

        return (true, null);
    }

    public async Task<bool> DeleteEventAsync(int matchId, int eventId)
    {
        var evt = await _db.MatchEvents
            .Include(e => e.Match)
                .ThenInclude(m => m!.Season)
            .FirstOrDefaultAsync(e => e.Id == eventId && e.MatchId == matchId);

        if (evt == null) return false;

        var match = evt.Match;
        bool hostedIsHome = match != null && match.HomeTeamId == match.Season?.HostedTeamId;

        bool wasMatchEnd = evt.EventType == MatchEventType.MatchEnd;

        // Clean up linked player entities and adjust scores if needed
        if (evt.UserMatchGoalId.HasValue)
        {
            var goal = await _db.UserMatchGoals.FindAsync(evt.UserMatchGoalId.Value);
            if (goal != null)
            {
                if (goal.GoalType != GoalType.Shootout && match != null)
                {
                    if (hostedIsHome) match.HomeScore = Math.Max(0, match.HomeScore - goal.Count);
                    else match.AwayScore = Math.Max(0, match.AwayScore - goal.Count);
                }
                _db.UserMatchGoals.Remove(goal);
            }
        }
        else if (evt.UserMatchPenaltyId.HasValue)
        {
            var pen = await _db.UserMatchPenalties.FindAsync(evt.UserMatchPenaltyId.Value);
            if (pen != null) _db.UserMatchPenalties.Remove(pen);
        }
        else if (evt.UserMatchPointId.HasValue)
        {
            var pt = await _db.UserMatchPoints.FindAsync(evt.UserMatchPointId.Value);
            if (pt != null) _db.UserMatchPoints.Remove(pt);
        }
        else if (evt.UserMatchFightId.HasValue)
        {
            var fight = await _db.UserMatchFights.FindAsync(evt.UserMatchFightId.Value);
            if (fight != null) _db.UserMatchFights.Remove(fight);
        }
        else if (evt.EventType == MatchEventType.Goal && match != null)
        {
            if (evt.IsOpponent)
            {
                if (hostedIsHome) match.AwayScore = Math.Max(0, match.AwayScore - 1);
                else match.HomeScore = Math.Max(0, match.HomeScore - 1);
            }
            else
            {
                if (hostedIsHome) match.HomeScore = Math.Max(0, match.HomeScore - 1);
                else match.AwayScore = Math.Max(0, match.AwayScore - 1);
            }
        }
        else if (evt.EventType == MatchEventType.MatchEnd && match != null)
        {
            if (evt.EventSubtype == "SO" || match.CompletionType == CompletionType.Shootout)
            {
                var tieScore = Math.Min(match.HomeScore, match.AwayScore);
                match.HomeScore = tieScore;
                match.AwayScore = tieScore;
            }
            match.CompletionType = CompletionType.InProgress;
        }

        // Assists recorded with this goal (through the Collector) go with it.
        _db.UserMatchAssists.RemoveRange(await _db.UserMatchAssists
            .Where(a => a.MatchEventId == evt.Id || (evt.UserMatchGoalId.HasValue && a.UserMatchGoalId == evt.UserMatchGoalId))
            .ToListAsync());
        _db.MatchAiAssists.RemoveRange(await _db.MatchAiAssists.Where(a => a.MatchEventId == evt.Id).ToListAsync());

        _db.MatchEvents.Remove(evt);
        await _db.SaveChangesAsync();

        // Resequence remaining events to be 1..N
        var remaining = await _db.MatchEvents
            .Where(e => e.MatchId == matchId)
            .OrderBy(e => e.OrderIndex)
            .ToListAsync();

        for (int i = 0; i < remaining.Count; i++)
            remaining[i].OrderIndex = -(i + 1);
        await _db.SaveChangesAsync();

        for (int i = 0; i < remaining.Count; i++)
            remaining[i].OrderIndex = i + 1;
        await _db.SaveChangesAsync();

        if (wasMatchEnd)
        {
            await _betService.EvaluateMatchBetsAsync(matchId);
        }

        return true;
    }

    public async Task<(MatchDto? match, string? error)> EndShootoutAsync(int matchId)
    {
        var match = await _db.Matches
            .Include(m => m.Season)
            .Include(m => m.HomeTeam)
            .Include(m => m.AwayTeam)
            .FirstOrDefaultAsync(m => m.Id == matchId);

        if (match == null)
            return (null, $"Match {matchId} not found.");

        var events = await _db.MatchEvents
            .Where(e => e.MatchId == matchId)
            .ToListAsync();

        var ourSoGoals = events.Count(e => e.EventType == MatchEventType.ShootoutGoal && !e.IsOpponent);
        var oppSoGoals = events.Count(e => e.EventType == MatchEventType.ShootoutGoal && e.IsOpponent);

        if (ourSoGoals == oppSoGoals)
            return (null, "Shootout cannot end in a tie. Record a decisive shootout goal first.");

        bool hostedIsHome = match.HomeTeamId == match.Season?.HostedTeamId;

        if (ourSoGoals > oppSoGoals)
        {
            if (hostedIsHome) match.HomeScore++;
            else match.AwayScore++;
        }
        else
        {
            if (hostedIsHome) match.AwayScore++;
            else match.HomeScore++;
        }

        var maxOrder = events.Select(e => (int?)e.OrderIndex).Max() ?? 0;
        _db.MatchEvents.Add(new MatchEvent
        {
            MatchId = matchId,
            OrderIndex = maxOrder + 1,
            EventType = MatchEventType.MatchEnd,
            EventSubtype = "SO",
            CreatedAt = DateTime.UtcNow
        });

        match.CompletionType = CompletionType.Shootout;
        if (!match.MatchDate.HasValue)
            match.MatchDate = DateTime.UtcNow;

        await _db.SaveChangesAsync();

        await _userMatchService.ApplyMatchEndAutoPointsAsync(
            matchId, match.HomeScore, match.AwayScore,
            match.Season?.HostedTeamId, match.HomeTeamId);
        await _betService.EvaluateMatchBetsAsync(matchId);
        await _matchService.HandleMatchCompletedAsync(matchId);

        var matchDto = new MatchDto(
            match.Id,
            match.SeasonId,
            match.MatchNumber,
            match.HomeTeamId,
            match.HomeTeam?.Name,
            match.HomeTeam?.ShortName,
            match.AwayTeamId,
            match.AwayTeam?.Name,
            match.AwayTeam?.ShortName,
            match.HomeScore,
            match.AwayScore,
            match.MatchDate,
            match.CompletionType,
            match.Phase,
            match.PlayoffRound);

        return (matchDto, null);
    }
}
