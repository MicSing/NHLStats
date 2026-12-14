using NHLStats.Domain.Entities;

namespace NHLStats.Application.DTOs;

public record MatchEventDto(
    int Id,
    int MatchId,
    int OrderIndex,
    MatchEventType EventType,
    bool IsOpponent,
    string? EventSubtype,
    int? UserMatchGoalId,
    int? UserMatchPenaltyId,
    int? UserMatchPointId,
    int? RosterPlayerId,
    string? PlayerName,
    int? UserMatchId,
    string? UserName,
    string? PointReasonName,
    PointType? PointType,
    GoalType? GoalType,
    DateTime CreatedAt,
    int? Period = null,
    string? GameClock = null,
    /// <summary>Our goal that no user scored: by a computer-controlled (AI) teammate (<see cref="PlayerName"/> when known).</summary>
    bool IsAi = false,
    /// <summary>Assists on a goal, users' and AI teammates' (statistics only).</summary>
    IReadOnlyList<MatchEventAssistDto>? Assists = null,
    /// <summary>For a fight: the linked user fight and its outcome.</summary>
    int? UserMatchFightId = null,
    FightOutcome? FightOutcome = null);

/// <param name="IsAi">No user played the assisting player: a computer-controlled teammate.</param>
public record MatchEventAssistDto(int RosterPlayerId, string? PlayerName, int? UserId, string? UserName, bool IsAi);

public record CreateTeamMatchEventDto(
    MatchEventType EventType,
    bool IsOpponent,
    string? EventSubtype = null);

public record ReorderMatchEventsDto(
    List<int> EventIds);
