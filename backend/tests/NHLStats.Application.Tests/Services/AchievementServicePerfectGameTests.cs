using FluentAssertions;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using NHLStats.Application.Services;
using NHLStats.Domain;
using NHLStats.Domain.Entities;
using NHLStats.Domain.Identity;
using Xunit;

namespace NHLStats.Application.Tests.Services;

public class AchievementServicePerfectGameTests : IDisposable
{
    private const string Login = "perfect-login";

    private readonly SqliteConnection _connection;
    private readonly NhlStatsDbContext _db;
    private readonly AchievementService _service;

    public AchievementServicePerfectGameTests()
    {
        _connection = new SqliteConnection("DataSource=:memory:");
        _connection.Open();
        var options = new DbContextOptionsBuilder<NhlStatsDbContext>()
            .UseSqlite(_connection)
            .Options;
        _db = new NhlStatsDbContext(options);
        _db.Database.EnsureCreated();
        _service = new AchievementService(_db);
    }

    public void Dispose()
    {
        _db.Dispose();
        _connection.Dispose();
    }

    /// <summary>
    /// Seeds one completed match where the user scored, had no penalty, no minus and a won bet,
    /// plus the given fight outcomes. Returns the user's id.
    /// </summary>
    private async Task<int> SeedPerfectMatchAsync(params FightOutcome[] fights)
    {
        var home = new Team { Name = "Home", ShortName = "HOM" };
        var away = new Team { Name = "Away", ShortName = "AWY" };
        _db.Teams.AddRange(home, away);
        var season = new Season { Name = "Season 1", Status = SeasonStatus.Complete, StartedOn = new DateTime(2025, 1, 1) };
        _db.Seasons.Add(season);
        var user = new User { Name = "Player" };
        _db.Users.Add(user);
        await _db.SaveChangesAsync();

        var player = new RosterPlayer { FirstName = "A", Surname = "B", Position = "C", TeamId = home.Id };
        _db.RosterPlayers.Add(player);
        var match = new Match
        {
            SeasonId = season.Id, HomeTeamId = home.Id, AwayTeamId = away.Id,
            MatchDate = new DateTime(2025, 1, 1), MatchNumber = 1, CompletionType = CompletionType.RegularTime
        };
        _db.Matches.Add(match);
        await _db.SaveChangesAsync();

        var um = new UserMatch { UserId = user.Id, MatchId = match.Id, SeasonId = season.Id };
        _db.UserMatches.Add(um);
        await _db.SaveChangesAsync();

        _db.UserMatchGoals.Add(new UserMatchGoal { UserMatchId = um.Id, RosterPlayerId = player.Id, Count = 1, GoalType = GoalType.Regular });
        foreach (var outcome in fights)
            _db.UserMatchFights.Add(new UserMatchFight { UserMatchId = um.Id, RosterPlayerId = player.Id, Outcome = outcome });

        _db.Set<ApplicationUser>().Add(new ApplicationUser { Id = Login, UserName = "perfect", UserId = user.Id });
        var bet = new Bet { Id = Guid.NewGuid(), CreatedBy = Login, Stake = 1, TotalOdds = 2, Status = BetStatus.Won, CreatedOn = new DateTime(2025, 1, 1) };
        _db.Bets.Add(bet);
        _db.BetLegs.Add(new BetLeg { BetId = bet.Id, MatchId = match.Id, BetType = BetType.TeamWin, TeamId = home.Id, Odds = 2 });
        await _db.SaveChangesAsync();

        return user.Id;
    }

    private async Task<bool> EarnedAsync(int userId) =>
        (await _service.GetUserAchievementsAsync(userId))
            .Achievements.First(a => a.Id == "the_perfect_game").Earned;

    [Fact]
    public async Task PerfectGame_IsEarned_WhenUserWonAFightAndLostNone()
    {
        var userId = await SeedPerfectMatchAsync(FightOutcome.Won);
        (await EarnedAsync(userId)).Should().BeTrue();
    }

    [Fact]
    public async Task PerfectGame_IsNotEarned_WithoutAFight()
    {
        var userId = await SeedPerfectMatchAsync();
        (await EarnedAsync(userId)).Should().BeFalse();
    }

    [Fact]
    public async Task PerfectGame_IsNotEarned_WhenUserAlsoLostAFight()
    {
        var userId = await SeedPerfectMatchAsync(FightOutcome.Won, FightOutcome.Lost);
        (await EarnedAsync(userId)).Should().BeFalse();
    }
}
