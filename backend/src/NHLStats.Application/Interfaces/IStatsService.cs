using NHLStats.Application.DTOs;
using NHLStats.Domain.Entities;

namespace NHLStats.Application.Interfaces;

public interface IStatsService
{
    /// <param name="includeNoPointsSeasons">Whether seasons without plus/minus points are included.</param>
    Task<DashboardDataDto> GetDashboardDataAsync(bool includeNoPointsSeasons = false);
    Task<SeasonTotalsDto> GetSeasonTotalsAsync(MatchPhase? phase = null);
}
