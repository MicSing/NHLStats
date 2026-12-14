using NHLStats.Domain.Entities;

namespace NHLStats.Application.DTOs;

public record UserMatchDto(
    int Id,
    int UserId,
    string? UserName,
    int? MatchId,
    int SeasonId);

public record CreateUserMatchDto(
    int UserId);

// ─── Aggregated data ──────────────────────────────────────────────────────────────────

public record AggregatedSeasonDataDto(
    int Id,
    int UserId,
    int SeasonId,
    int TotalPlus,
    int TotalMinus,
    int MatchesPlayed);

public record CreateAggregatedSeasonDataDto(
    int UserId,
    int SeasonId,
    int TotalPlus,
    int TotalMinus,
    int MatchesPlayed);

public record UpdateAggregatedSeasonDataDto(
    int UserId,
    int SeasonId,
    int TotalPlus,
    int TotalMinus,
    int MatchesPlayed);


// ─── Points ──────────────────────────────────────────────────────────────────

public record UserMatchPointDto(
    int Id,
    int UserMatchId,
    int PointReasonId,
    string? PointReasonName,
    string PointType,
    int Count,
    decimal Amount,
    DateTime? CreatedOn);

public record CreateUserMatchPointDto(
    int PointReasonId,
    int Count,
    decimal? Amount = null);

public record UpdateUserMatchPointDto(
    int PointReasonId,
    int Count,
    decimal? Amount = null);

// ─── Goals ───────────────────────────────────────────────────────────────────

public record UserMatchGoalDto(
    int Id,
    int UserMatchId,
    int RosterPlayerId,
    string? PlayerFirstName,
    string? PlayerSurname,
    int Count,
    GoalType GoalType);

public record CreateUserMatchGoalDto(
    int RosterPlayerId,
    int Count,
    GoalType GoalType = GoalType.Regular);

public record UpdateUserMatchGoalDto(
    int RosterPlayerId,
    int Count,
    GoalType GoalType = GoalType.Regular);

// ─── Penalties ────────────────────────────────────────────────────────────────

public record UserMatchPenaltyDto(
    int Id,
    int UserMatchId,
    int RosterPlayerId,
    string? PlayerFirstName,
    string? PlayerSurname,
    int Count);

public record CreateUserMatchPenaltyDto(
    int RosterPlayerId,
    int Count);

public record UpdateUserMatchPenaltyDto(
    int RosterPlayerId,
    int Count);

// ─── Fights ───────────────────────────────────────────────────────────────────

public record UserMatchFightDto(
    int Id,
    int UserMatchId,
    int? RosterPlayerId,
    string? PlayerFirstName,
    string? PlayerSurname,
    FightOutcome Outcome);

public record CreateUserMatchFightDto(
    int RosterPlayerId,
    FightOutcome Outcome);

// ─── Points Management (Admin) ────────────────────────────────────────────────

public record PointListItemDto(
    int Id,
    int UserMatchId,
    string? UserName,
    int MatchNumber,
    string? SeasonName,
    string? PointReasonName,
    string PointType,
    int Count,
    decimal Amount,
    DateTime? CreatedOn);

public record BulkUpdatePointItemDto(int Id, decimal Amount);

public record BulkUpdatePointsDto(IReadOnlyList<BulkUpdatePointItemDto> Items);

/// <summary>A user's match entry together with its points, goals, penalties and fights.</summary>
public record UserMatchDetailsDto(
    UserMatchDto UserMatch,
    IEnumerable<UserMatchPointDto> Points,
    IEnumerable<UserMatchGoalDto> Goals,
    IEnumerable<UserMatchPenaltyDto> Penalties,
    IEnumerable<UserMatchFightDto> Fights);
