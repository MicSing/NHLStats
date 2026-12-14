using NHLStats.Application.DTOs;

namespace NHLStats.Application.Interfaces;

public interface IRosterStatsService
{
    Task<TopRosterPlayerDto?> GetTopGoalScorerAsync(int seasonId);
    Task<TopRosterPlayerDto?> GetTopPenaltyPlayerAsync(int seasonId);
    Task<IEnumerable<TopRosterPlayerDto>> GetAllGoalScorersAsync(int seasonId);
    Task<IEnumerable<RosterScorerBySeasonDto>> GetAllGoalScorersByUserAsync();
    Task<IEnumerable<TopRosterPlayerDto>> GetAllPenaltyPlayersAsync(int seasonId);
    /// <summary>
    /// For each user, the roster players they recorded most often (goals, penalties and fights combined)
    /// in the season and its parent/playoff seasons, at most <paramref name="limit"/> per user.
    /// </summary>
    Task<IEnumerable<UserFrequentPlayersDto>> GetFrequentPlayersByUserAsync(int seasonId, int limit = 6);
    Task<IEnumerable<RosterPenalizedBySeasonDto>> GetAllPenaltyPlayersByUserAsync();
    Task<IEnumerable<SeasonTopRosterPlayersDto>> GetTopRosterPlayersAsync();
    Task<IEnumerable<AllTimeRosterScorerDto>> GetAllTimeRosterScorerAsync(IEnumerable<RosterScorerBySeasonDto> rosterScorers);
    Task<IEnumerable<AllTimeRosterPenalizedDto>> GetAllTimePenaltyPlayersByUserAsync(IEnumerable<RosterPenalizedBySeasonDto> seasonData);
}
