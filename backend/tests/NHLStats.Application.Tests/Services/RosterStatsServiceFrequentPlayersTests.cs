using FluentAssertions;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using NHLStats.Application.Services;
using NHLStats.Domain;
using NHLStats.Domain.Entities;
using Xunit;
using Match = NHLStats.Domain.Entities.Match;

namespace NHLStats.Application.Tests.Services;

public class RosterStatsServiceFrequentPlayersTests : IDisposable
{
    private readonly SqliteConnection _connection;
    private readonly NhlStatsDbContext _db;
    private readonly RosterStatsService _service;
    private Team _team = null!;
    private int _matchNumber;

    public RosterStatsServiceFrequentPlayersTests()
    {
        _connection = new SqliteConnection("DataSource=:memory:");
        _connection.Open();
        var options = new DbContextOptionsBuilder<NhlStatsDbContext>()
            .UseSqlite(_connection)
            .Options;
        _db = new NhlStatsDbContext(options);
        _db.Database.EnsureCreated();
        _service = new RosterStatsService(_db);
    }

    public void Dispose()
    {
        _db.Dispose();
        _connection.Dispose();
    }

    private async Task<Season> AddSeasonAsync(string name, int? parentSeasonId = null)
    {
        _team ??= _db.Teams.Add(new Team { Name = "Frequent Team", ShortName = "FRQ" }).Entity;
        var season = new Season { Name = name, StartedOn = DateTime.UtcNow, ParentSeasonId = parentSeasonId };
        _db.Seasons.Add(season);
        await _db.SaveChangesAsync();
        return season;
    }

    private async Task<User> AddUserAsync(string name)
    {
        var user = new User { Name = name };
        _db.Users.Add(user);
        await _db.SaveChangesAsync();
        return user;
    }

    private async Task<RosterPlayer> AddPlayerAsync(string firstName, string surname)
    {
        var player = new RosterPlayer { FirstName = firstName, Surname = surname, TeamId = _team.Id };
        _db.RosterPlayers.Add(player);
        await _db.SaveChangesAsync();
        return player;
    }

    private async Task<UserMatch> AddUserMatchAsync(Season season, User user)
    {
        var match = new Match
        {
            SeasonId = season.Id,
            MatchNumber = ++_matchNumber,
            HomeTeamId = _team.Id,
            AwayTeamId = _team.Id,
            MatchDate = DateTime.UtcNow,
        };
        _db.Matches.Add(match);
        await _db.SaveChangesAsync();
        var um = new UserMatch { MatchId = match.Id, UserId = user.Id, SeasonId = season.Id };
        _db.UserMatches.Add(um);
        await _db.SaveChangesAsync();
        return um;
    }

    private async Task AddGoalAsync(UserMatch um, RosterPlayer player, int count = 1, GoalType type = GoalType.Regular)
    {
        _db.UserMatchGoals.Add(new UserMatchGoal { UserMatchId = um.Id, RosterPlayerId = player.Id, Count = count, GoalType = type });
        await _db.SaveChangesAsync();
    }

    private async Task AddPenaltyAsync(UserMatch um, RosterPlayer player, int count = 1)
    {
        _db.UserMatchPenalties.Add(new UserMatchPenalty { UserMatchId = um.Id, RosterPlayerId = player.Id, Count = count });
        await _db.SaveChangesAsync();
    }

    private async Task AddFightAsync(UserMatch um, RosterPlayer? player, FightOutcome outcome = FightOutcome.Won)
    {
        _db.UserMatchFights.Add(new UserMatchFight { UserMatchId = um.Id, RosterPlayerId = player?.Id, Outcome = outcome });
        await _db.SaveChangesAsync();
    }

    [Fact]
    public async Task GetFrequentPlayersByUserAsync_CountsEachFightOnce_WhateverTheOutcome()
    {
        var season = await AddSeasonAsync("Fights");
        var alice = await AddUserAsync("Alice");
        var lucic = await AddPlayerAsync("Milan", "Lucic");
        var marchand = await AddPlayerAsync("Brad", "Marchand");

        var um = await AddUserMatchAsync(season, alice);
        await AddFightAsync(um, lucic, FightOutcome.Won);
        await AddFightAsync(um, lucic, FightOutcome.Lost);
        await AddPenaltyAsync(um, lucic);
        await AddGoalAsync(um, marchand, 2);
        await AddFightAsync(um, null);

        var result = (await _service.GetFrequentPlayersByUserAsync(season.Id)).Single();

        result.Players.Select(p => (p.RosterPlayerId, p.Count))
            .Should().Equal((lucic.Id, 3), (marchand.Id, 2));
    }

    [Fact]
    public async Task GetFrequentPlayersByUserAsync_IncludesUserWithOnlyFights()
    {
        var season = await AddSeasonAsync("Only fights");
        var bob = await AddUserAsync("Bob");
        var reaves = await AddPlayerAsync("Ryan", "Reaves");

        await AddFightAsync(await AddUserMatchAsync(season, bob), reaves);

        var result = (await _service.GetFrequentPlayersByUserAsync(season.Id)).Single();

        result.UserId.Should().Be(bob.Id);
        result.Players.Should().ContainSingle(p => p.RosterPlayerId == reaves.Id && p.Count == 1);
    }

    [Fact]
    public async Task GetFrequentPlayersByUserAsync_WhenSeasonHasNoEntries_ReturnsEmpty()
    {
        var season = await AddSeasonAsync("Empty");

        var result = await _service.GetFrequentPlayersByUserAsync(season.Id);

        result.Should().BeEmpty();
    }

    [Fact]
    public async Task GetFrequentPlayersByUserAsync_CombinesGoalsAndPenaltiesPerUser_OrderedByCount()
    {
        var season = await AddSeasonAsync("Regular");
        var alice = await AddUserAsync("Alice");
        var bob = await AddUserAsync("Bob");
        var mcdavid = await AddPlayerAsync("Connor", "McDavid");
        var draisaitl = await AddPlayerAsync("Leon", "Draisaitl");
        var hyman = await AddPlayerAsync("Zach", "Hyman");

        var aliceM1 = await AddUserMatchAsync(season, alice);
        var aliceM2 = await AddUserMatchAsync(season, alice);
        await AddGoalAsync(aliceM1, draisaitl);
        await AddGoalAsync(aliceM2, mcdavid, 2);
        await AddPenaltyAsync(aliceM2, mcdavid);
        await AddGoalAsync(aliceM1, hyman, 1, GoalType.Shootout);
        await AddPenaltyAsync(aliceM2, hyman);

        var bobM1 = await AddUserMatchAsync(season, bob);
        await AddPenaltyAsync(bobM1, hyman);

        var result = (await _service.GetFrequentPlayersByUserAsync(season.Id)).ToList();

        result.Should().HaveCount(2);
        var aliceEntry = result.Single(r => r.UserId == alice.Id);
        aliceEntry.Players.Select(p => p.RosterPlayerId)
            .Should().ContainInOrder(mcdavid.Id, hyman.Id, draisaitl.Id);
        aliceEntry.Players.First().Count.Should().Be(3);
        aliceEntry.Players.First().Surname.Should().Be("McDavid");
        result.Single(r => r.UserId == bob.Id).Players.Should().ContainSingle(p => p.RosterPlayerId == hyman.Id);
    }

    [Fact]
    public async Task GetFrequentPlayersByUserAsync_ReturnsAtMostLimitPlayersPerUser()
    {
        var season = await AddSeasonAsync("Limit");
        var alice = await AddUserAsync("Alice");
        var um = await AddUserMatchAsync(season, alice);
        for (var i = 1; i <= 8; i++)
        {
            var player = await AddPlayerAsync($"P{i}", $"Player{i}");
            await AddGoalAsync(um, player, i);
        }

        var result = (await _service.GetFrequentPlayersByUserAsync(season.Id)).Single();

        result.Players.Should().HaveCount(6);
        result.Players.Select(p => p.Count).Should().Equal(8, 7, 6, 5, 4, 3);
    }

    [Fact]
    public async Task GetFrequentPlayersByUserAsync_IgnoresOtherSeasons_ButIncludesPlayoffAndParentSeason()
    {
        var oldSeason = await AddSeasonAsync("Old");
        var season = await AddSeasonAsync("Current");
        var playoffs = await AddSeasonAsync("Current Playoffs", season.Id);
        var alice = await AddUserAsync("Alice");
        var oldFavourite = await AddPlayerAsync("Old", "Favourite");
        var regular = await AddPlayerAsync("Regular", "Scorer");
        var playoff = await AddPlayerAsync("Playoff", "Scorer");

        await AddGoalAsync(await AddUserMatchAsync(oldSeason, alice), oldFavourite, 10);
        await AddGoalAsync(await AddUserMatchAsync(season, alice), regular, 2);
        await AddGoalAsync(await AddUserMatchAsync(playoffs, alice), playoff, 1);

        var fromPlayoffs = (await _service.GetFrequentPlayersByUserAsync(playoffs.Id)).Single();
        var fromRegular = (await _service.GetFrequentPlayersByUserAsync(season.Id)).Single();

        fromPlayoffs.Players.Select(p => p.RosterPlayerId).Should().Equal(regular.Id, playoff.Id);
        fromRegular.Players.Select(p => p.RosterPlayerId).Should().Equal(regular.Id, playoff.Id);
    }
}
