using NHLStats.Domain.Entities;

namespace NHLStats.Application.DTOs;

// ─── Context the Collector downloads before a match ──────────────────────────

public record IngestMatchSummaryDto(
    int Id,
    int SeasonId,
    string? SeasonName,
    int MatchNumber,
    int HomeTeamId,
    string? HomeTeamShortName,
    int AwayTeamId,
    string? AwayTeamShortName,
    int HomeScore,
    int AwayScore,
    CompletionType CompletionType,
    DateTime? MatchDate);

public record IngestUserDto(
    int UserId,
    string Name,
    SeasonUserPosition? Position,
    string? Color = null);

public record IngestRosterPlayerDto(
    int RosterPlayerId,
    string FirstName,
    string Surname,
    string? Position);

public record IngestMatchContextDto(
    IngestMatchSummaryDto Match,
    int? HostedTeamId,
    bool HostedIsHome,
    IReadOnlyList<IngestUserDto> Users,
    IReadOnlyList<IngestRosterPlayerDto> Roster);

// ─── Event proposals ─────────────────────────────────────────────────────────

/// <summary>
/// An assist on a goal by a roster player. <paramref name="UserId"/> is the user who played them;
/// null means a computer-controlled (AI) teammate (statistics only, no user is credited).
/// </summary>
public record IngestAssistDto(int? UserId, int RosterPlayerId);

public record IngestEventDto(
    string ClientEventId,
    MatchEventType EventType,
    bool IsOpponent = false,
    string? EventSubtype = null,
    GoalType? GoalType = null,
    int? UserId = null,
    int? RosterPlayerId = null,
    List<IngestAssistDto>? Assists = null,
    FightOutcome? FightOutcome = null,
    int? Period = null,
    string? GameClock = null,
    string? Strength = null,
    ProposalConfidence Confidence = ProposalConfidence.Low,
    string? Note = null,
    string? MediaRef = null,
    DateTime? OccurredAt = null);

/// <param name="Apply">
/// Live mode: write the events right away, as if an admin confirmed them (they can still be edited in
/// the match detail). False (the Collector's --test mode) keeps them as proposals waiting for review.
/// </param>
public record IngestEventBatchDto(List<IngestEventDto> Events, bool Apply = false);

public record IngestEventResultDto(
    string ClientEventId,
    int? ProposalId,
    bool Duplicate,
    string? Error,
    /// <summary>The event was written (apply mode). False with <see cref="ApplyError"/>: it stays a proposal.</summary>
    bool Applied = false,
    string? ApplyError = null);

/// <param name="IsAi">No user played the assisting player: a computer-controlled teammate.</param>
public record ProposalAssistDto(int? UserId, string? UserName, int RosterPlayerId, string? PlayerName, bool IsAi = false);

public record MatchEventProposalDto(
    int Id,
    int MatchId,
    string ClientEventId,
    string? ApiKeyName,
    MatchEventType EventType,
    bool IsOpponent,
    string? EventSubtype,
    GoalType? GoalType,
    int? UserId,
    string? UserName,
    int? RosterPlayerId,
    string? PlayerName,
    IReadOnlyList<ProposalAssistDto> Assists,
    FightOutcome? FightOutcome,
    int? Period,
    string? GameClock,
    string? Strength,
    ProposalConfidence Confidence,
    string? Note,
    string? MediaRef,
    DateTime? OccurredAt,
    ProposalStatus Status,
    int? MatchEventId,
    DateTime CreatedAt,
    DateTime? ResolvedAt);

/// <summary>
/// Optional corrections an admin applies while confirming. A null field keeps the proposed value;
/// set <see cref="ClearUser"/> to confirm a goal/penalty as unattributed (a computer-controlled player); with
/// <see cref="RosterPlayerId"/> a goal is kept as that AI teammate's goal.
/// </summary>
public record ConfirmProposalDto(
    int? UserId = null,
    int? RosterPlayerId = null,
    bool? IsOpponent = null,
    GoalType? GoalType = null,
    string? EventSubtype = null,
    bool ClearUser = false,
    /// <summary>Replaces the proposed assists when set (an empty list removes them).</summary>
    List<IngestAssistDto>? Assists = null,
    FightOutcome? FightOutcome = null);

// ─── Statistics recorded through the Collector (no money) ────────────────────

public record UserCollectorStatsDto(
    int UserId,
    string UserName,
    int Goals,
    int Assists,
    int Points,
    int FightsWon,
    int FightsLost,
    int FightsDraw);
