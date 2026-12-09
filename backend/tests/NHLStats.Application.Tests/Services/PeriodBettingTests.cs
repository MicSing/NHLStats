using FluentAssertions;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using NHLStats.Application.DTOs;
using NHLStats.Application.Services;
using NHLStats.Domain;
using NHLStats.Domain.Entities;
using NHLStats.Domain.Identity;

namespace NHLStats.Application.Tests.Services;

public class MatchPeriodTimelineTests
{
    private static TimelineEvent E(int order, MatchEventType type, string? subtype = null, bool opp = false, int? userId = null) =>
        new(order, type, subtype, opp, userId);

    [Fact]
    public void Match_without_period_changes_has_no_period_summary()
    {
        var summary = MatchPeriodTimeline.Summarize([E(1, MatchEventType.Goal, userId: 7)]);

        summary.Should().BeNull();
    }

    [Fact]
    public void Events_are_assigned_to_the_period_they_follow()
    {
        var summary = MatchPeriodTimeline.Summarize([
            E(1, MatchEventType.PeriodChange, "P1"),
            E(2, MatchEventType.Goal, userId: 7),
            E(3, MatchEventType.PeriodChange, "P2"),
            E(4, MatchEventType.Penalty, opp: true),
            E(5, MatchEventType.PeriodChange, "P3"),
            E(6, MatchEventType.Penalty, userId: 8),
            E(7, MatchEventType.PeriodChange, "OT"),
            E(8, MatchEventType.Goal, opp: true),
            E(9, MatchEventType.MatchEnd, "OT"),
            E(10, MatchEventType.Goal, userId: 9),
        ])!;

        summary.UserScored(7, MatchPeriod.First).Should().BeTrue();
        summary.TeamScored(isOpponent: false, MatchPeriod.First).Should().BeTrue();
        summary.UserScored(7, MatchPeriod.Second).Should().BeFalse();
        summary.TeamPenalized(isOpponent: true, MatchPeriod.Second).Should().BeTrue();
        summary.UserPenalized(8, MatchPeriod.Third).Should().BeTrue();
        summary.TeamPenalized(isOpponent: false, MatchPeriod.Third).Should().BeTrue();
        summary.TeamScored(isOpponent: true, MatchPeriod.Overtime).Should().BeTrue();
        summary.UserScored(9, MatchPeriod.Overtime).Should().BeFalse("events after the match end don't count");
    }

    [Fact]
    public void Events_before_the_first_period_change_belong_to_the_first_period()
    {
        var summary = MatchPeriodTimeline.Summarize([
            E(1, MatchEventType.Goal, userId: 7),
            E(2, MatchEventType.PeriodChange, "P2"),
        ])!;

        summary.UserScored(7, MatchPeriod.First).Should().BeTrue();
    }
}

public class PeriodBettingTests : IDisposable
{
    private readonly SqliteConnection _connection;
    private readonly NhlStatsDbContext _db;
    private readonly BettingOddsService _oddsService;
    private readonly BetService _betService;

    private readonly Team _hosted;
    private readonly Team _opponent;
    private readonly Season _season;
    private readonly User _jano;
    private readonly User _peter;
    private readonly User _me;
    private readonly RosterPlayer _player;
    private const string MyLogin = "login-me";

    public PeriodBettingTests()
    {
        _connection = new SqliteConnection("DataSource=:memory:");
        _connection.Open();
        _db = new NhlStatsDbContext(new DbContextOptionsBuilder<NhlStatsDbContext>().UseSqlite(_connection).Options);
        _db.Database.EnsureCreated();
        _oddsService = new BettingOddsService(_db);
        _betService = new BetService(_db, new BettingBalanceService(new BettingCalculator(_db)), _oddsService);

        _hosted = new Team { Name = "Hosted", ShortName = "HST" };
        _opponent = new Team { Name = "Opp", ShortName = "OPP" };
        _db.Teams.AddRange(_hosted, _opponent);
        _db.SaveChanges();
        _season = new Season { Name = "S1", HostedTeamId = _hosted.Id, StartedOn = DateTime.UtcNow.AddDays(-60) };
        _jano = new User { Name = "Jano" };
        _peter = new User { Name = "Peter" };
        _me = new User { Name = "Me" };
        _db.Seasons.Add(_season);
        _db.Users.AddRange(_jano, _peter, _me);
        _db.SaveChanges();
        _db.SeasonUsers.AddRange(
            new SeasonUser { SeasonId = _season.Id, UserId = _jano.Id },
            new SeasonUser { SeasonId = _season.Id, UserId = _peter.Id },
            new SeasonUser { SeasonId = _season.Id, UserId = _me.Id });
        _player = new RosterPlayer { FirstName = "A", Surname = "B", TeamId = _hosted.Id };
        _db.RosterPlayers.Add(_player);
        _db.Set<ApplicationUser>().Add(new ApplicationUser { Id = MyLogin, UserName = "me", UserId = _me.Id });
        _db.SaveChanges();
    }

    public void Dispose()
    {
        _db.Dispose();
        _connection.Dispose();
    }

    // ── Seeding ─────────────────────────────────────────────────────────────

    private sealed class Timeline(PeriodBettingTests t, Match match)
    {
        private int _order;
        public Timeline Period(string subtype) => Add(new MatchEvent { EventType = MatchEventType.PeriodChange, EventSubtype = subtype });
        public Timeline TeamGoal(bool opponent) => Add(new MatchEvent { EventType = MatchEventType.Goal, IsOpponent = opponent });
        public Timeline TeamPenalty(bool opponent) => Add(new MatchEvent { EventType = MatchEventType.Penalty, IsOpponent = opponent });

        public Timeline UserGoal(User user)
        {
            var goal = new UserMatchGoal { UserMatchId = t.UserMatchId(match, user), RosterPlayerId = t._player.Id, Count = 1, GoalType = GoalType.Regular };
            t._db.UserMatchGoals.Add(goal);
            t._db.SaveChanges();
            return Add(new MatchEvent { EventType = MatchEventType.Goal, UserMatchGoalId = goal.Id });
        }

        public Timeline UserPenalty(User user)
        {
            var penalty = new UserMatchPenalty { UserMatchId = t.UserMatchId(match, user), RosterPlayerId = t._player.Id, Count = 1 };
            t._db.UserMatchPenalties.Add(penalty);
            t._db.SaveChanges();
            return Add(new MatchEvent { EventType = MatchEventType.Penalty, UserMatchPenaltyId = penalty.Id });
        }

        private Timeline Add(MatchEvent e)
        {
            e.MatchId = match.Id;
            e.OrderIndex = ++_order;
            t._db.MatchEvents.Add(e);
            t._db.SaveChanges();
            return this;
        }
    }

    private int UserMatchId(Match match, User user) =>
        _db.UserMatches.Single(um => um.MatchId == match.Id && um.UserId == user.Id).Id;

    private Match AddMatch(CompletionType completion, DateTime? date, params User[] players)
    {
        var match = new Match
        {
            SeasonId = _season.Id,
            MatchNumber = _db.Matches.Count() + 1,
            HomeTeamId = _hosted.Id,
            AwayTeamId = _opponent.Id,
            HomeScore = 2,
            AwayScore = 1,
            MatchDate = date,
            CompletionType = completion,
        };
        _db.Matches.Add(match);
        _db.SaveChanges();
        foreach (var p in players)
            _db.UserMatches.Add(new UserMatch { MatchId = match.Id, UserId = p.Id, SeasonId = _season.Id });
        _db.SaveChanges();
        return match;
    }

    private Timeline AddTimelineMatch(int daysAgo, params User[] players) =>
        new(this, AddMatch(CompletionType.RegularTime, DateTime.UtcNow.AddDays(-daysAgo), players));

    // 10 completed timeline matches: Jano scores in P1 of the first `janoP1Goals`, the hosted team
    // takes a penalty in P2 of every match, nobody does anything in overtime.
    private void SeedTenTimelineMatches(int janoP1Goals)
    {
        for (int i = 0; i < 10; i++)
        {
            var tl = AddTimelineMatch(daysAgo: i + 1, _jano, _peter).Period("P1");
            if (i < janoP1Goals) tl.UserGoal(_jano);
            tl.Period("P2").TeamPenalty(opponent: false).Period("P3");
        }
    }

    private Match AddUpcoming() => AddMatch(CompletionType.None, DateTime.UtcNow.AddDays(1), _jano, _peter, _me);

    // ── Odds ────────────────────────────────────────────────────────────────

    [Fact]
    public async Task Period_markets_stay_closed_with_fewer_than_10_timeline_matches()
    {
        for (int i = 0; i < 9; i++)
            AddTimelineMatch(i + 1, _jano).Period("P1").UserGoal(_jano);
        // Matches without a timeline don't count towards the threshold.
        for (int i = 0; i < 5; i++)
            AddMatch(CompletionType.RegularTime, DateTime.UtcNow.AddDays(-20 - i), _jano);
        var upcoming = AddUpcoming();

        await _oddsService.RecalculateForMatchAsync(upcoming.Id);

        (await _db.MatchOdds.AnyAsync(o => o.MatchId == upcoming.Id && o.Period != null)).Should().BeFalse();
    }

    [Fact]
    public async Task Period_probabilities_are_the_share_of_matches_with_the_event_in_that_period()
    {
        SeedTenTimelineMatches(janoP1Goals: 5);
        var upcoming = AddUpcoming();

        await _oddsService.RecalculateForMatchAsync(upcoming.Id);

        var rows = await _db.MatchOdds.AsNoTracking().Where(o => o.MatchId == upcoming.Id && o.Period != null).ToListAsync();
        Probability(rows, OddsBetType.UserPeriodGoal, _jano.Id, MatchPeriod.First).Should().Be(0.5m);
        Probability(rows, OddsBetType.UserPeriodGoal, _jano.Id, MatchPeriod.Second).Should().Be(0m);
        Probability(rows, OddsBetType.TeamPeriodGoal, _hosted.Id, MatchPeriod.First).Should().Be(0.5m);
        Probability(rows, OddsBetType.TeamPeriodPenalty, _hosted.Id, MatchPeriod.Second).Should().Be(1m);
        Probability(rows, OddsBetType.TeamPeriodPenalty, _opponent.Id, MatchPeriod.Second).Should().Be(0m);
        Probability(rows, OddsBetType.UserPeriodGoal, _jano.Id, MatchPeriod.Overtime).Should().Be(0m);
    }

    [Fact]
    public async Task Match_odds_list_only_bettable_period_selections()
    {
        SeedTenTimelineMatches(janoP1Goals: 5);
        var upcoming = AddUpcoming();

        var dto = await _oddsService.GetMatchOddsAsync(upcoming.Id);

        dto!.PeriodOdds.Should().ContainSingle(p =>
            p.Market == OddsBetType.UserPeriodGoal && p.TargetId == _jano.Id && p.Period == MatchPeriod.First);
        dto.PeriodOdds.Should().NotContain(p => p.Period == MatchPeriod.Overtime, "nothing ever happened in overtime");
        dto.PeriodOdds.Should().NotContain(p => p.Market == OddsBetType.TeamPeriodPenalty && p.TargetId == _hosted.Id && p.Period == MatchPeriod.Second,
            "a certain event is priced below the minimum odds");
    }

    private static decimal Probability(List<MatchOdds> rows, OddsBetType type, int targetId, int period) =>
        rows.Single(o => o.BetType == type && o.TargetId == targetId && o.Period == period).Probability;

    // ── Placing ─────────────────────────────────────────────────────────────

    private async Task<Match> UpcomingWithOddsAsync()
    {
        SeedTenTimelineMatches(janoP1Goals: 5);
        // Some opponent goals and Peter's goals so those markets are bettable too.
        for (int i = 0; i < 4; i++)
            AddTimelineMatch(30 + i, _jano, _peter).Period("P1").TeamGoal(opponent: true).UserGoal(_peter).Period("P2").UserGoal(_jano);
        var upcoming = AddUpcoming();
        await _oddsService.RecalculateForMatchAsync(upcoming.Id);
        return upcoming;
    }

    private Task<PlaceBetResult> PlaceAsync(params CreateBetLegDto[] legs) =>
        _betService.PlaceBetAsync(MyLogin, new CreateBetDto(5m, legs));

    private static CreateBetLegDto UserPeriod(Match m, User u, int period, BetType type = BetType.UserPeriodGoal) =>
        new(m.Id, type, u.Id, null, Period: period);

    private static CreateBetLegDto TeamPeriod(Match m, Team team, int period, BetType type = BetType.TeamPeriodGoal) =>
        new(m.Id, type, null, team.Id, Period: period);

    // Every check before the balance passed — the seeded user simply has no money to bet with.
    private const string PassedValidation = "Insufficient betting balance.";

    [Fact]
    public async Task Different_periods_and_players_can_be_combined()
    {
        var m = await UpcomingWithOddsAsync();

        var result = await PlaceAsync(UserPeriod(m, _jano, 1), UserPeriod(m, _jano, 2), UserPeriod(m, _peter, 1));

        result.Error.Should().Be(PassedValidation);
    }

    [Fact]
    public async Task Player_period_bet_cannot_be_combined_with_the_same_players_whole_match_bet()
    {
        var m = await UpcomingWithOddsAsync();

        var result = await PlaceAsync(UserPeriod(m, _jano, 1), new CreateBetLegDto(m.Id, BetType.UserGoal, _jano.Id, null));

        result.Error.Should().Contain("whole-match");
    }

    [Fact]
    public async Task Player_period_bet_cannot_be_combined_with_the_hosted_team_in_the_same_period()
    {
        var m = await UpcomingWithOddsAsync();

        var result = await PlaceAsync(TeamPeriod(m, _hosted, 1), UserPeriod(m, _jano, 1));

        result.Error.Should().Contain("hosted team");
    }

    [Fact]
    public async Task Same_period_selection_cannot_be_on_a_ticket_twice()
    {
        var m = await UpcomingWithOddsAsync();

        var result = await PlaceAsync(UserPeriod(m, _peter, 1), UserPeriod(m, _peter, 1));

        result.Error.Should().Contain("once");
    }

    [Fact]
    public async Task Period_is_required()
    {
        var m = await UpcomingWithOddsAsync();

        var result = await PlaceAsync(new CreateBetLegDto(m.Id, BetType.UserPeriodGoal, _jano.Id, null));

        result.Error.Should().Contain("period");
    }

    [Fact]
    public async Task Match_participant_can_bet_on_the_hosted_team_but_not_the_opponent()
    {
        var m = await UpcomingWithOddsAsync();

        (await PlaceAsync(TeamPeriod(m, _hosted, 1))).Error.Should().Be(PassedValidation);
        (await PlaceAsync(TeamPeriod(m, _opponent, 1))).Error.Should().Contain("hosted team");
    }

    [Fact]
    public async Task Non_participant_can_bet_on_the_opponent()
    {
        var m = await UpcomingWithOddsAsync();
        _db.UserMatches.Remove(_db.UserMatches.Single(um => um.MatchId == m.Id && um.UserId == _me.Id));
        await _db.SaveChangesAsync();

        (await PlaceAsync(TeamPeriod(m, _opponent, 1))).Error.Should().Be(PassedValidation);
    }

    [Fact]
    public async Task Player_cannot_bet_on_own_period()
    {
        var m = await UpcomingWithOddsAsync();

        (await PlaceAsync(UserPeriod(m, _me, 1))).Error.Should().Contain("yourself");
    }

    // ── Evaluation ──────────────────────────────────────────────────────────

    private (Bet bet, Dictionary<string, BetLeg> legs) SeedPendingBet(Match m, params (string Key, BetType Type, int? UserId, int? TeamId, int Period)[] legs)
    {
        var map = legs.ToDictionary(l => l.Key, l => new BetLeg
        {
            MatchId = m.Id, BetType = l.Type, UserId = l.UserId, TeamId = l.TeamId, Period = l.Period, Odds = 2m,
        });
        var bet = new Bet { Id = Guid.NewGuid(), CreatedBy = MyLogin, Stake = 1m, TotalOdds = 2m, CreatedOn = DateTime.UtcNow, Legs = map.Values.ToList() };
        _db.Bets.Add(bet);
        _db.SaveChanges();
        return (bet, map);
    }

    [Fact]
    public async Task Period_legs_are_settled_from_the_match_timeline()
    {
        var m = AddTimelineMatch(1, _jano, _peter)
            .Period("P1").UserGoal(_jano).TeamPenalty(opponent: true)
            .Period("P2").UserPenalty(_peter)
            .Period("P3")
            .Period("OT").TeamGoal(opponent: false);
        var match = _db.Matches.OrderByDescending(x => x.Id).First();
        var (_, legs) = SeedPendingBet(match,
            ("janoP1", BetType.UserPeriodGoal, _jano.Id, null, 1),
            ("janoP2", BetType.UserPeriodGoal, _jano.Id, null, 2),
            ("peterPenP2", BetType.UserPeriodPenalty, _peter.Id, null, 2),
            ("oppPenP1", BetType.TeamPeriodPenalty, null, _opponent.Id, 1),
            ("hostedPenP1", BetType.TeamPeriodPenalty, null, _hosted.Id, 1),
            ("hostedGoalOT", BetType.TeamPeriodGoal, null, _hosted.Id, 4),
            ("oppGoalP3", BetType.TeamPeriodGoal, null, _opponent.Id, 3));

        await _betService.EvaluateMatchBetsAsync(match.Id);

        Status(legs["janoP1"]).Should().Be(BetLegStatus.Won);
        Status(legs["janoP2"]).Should().Be(BetLegStatus.Lost);
        Status(legs["peterPenP2"]).Should().Be(BetLegStatus.Won);
        Status(legs["oppPenP1"]).Should().Be(BetLegStatus.Won);
        Status(legs["hostedPenP1"]).Should().Be(BetLegStatus.Lost);
        Status(legs["hostedGoalOT"]).Should().Be(BetLegStatus.Won);
        Status(legs["oppGoalP3"]).Should().Be(BetLegStatus.Lost);
    }

    [Fact]
    public async Task Period_legs_are_cancelled_when_the_match_has_no_timeline()
    {
        var match = AddMatch(CompletionType.RegularTime, DateTime.UtcNow, _jano);
        var (bet, legs) = SeedPendingBet(match, ("janoP1", BetType.UserPeriodGoal, _jano.Id, null, 1));

        await _betService.EvaluateMatchBetsAsync(match.Id);

        Status(legs["janoP1"]).Should().Be(BetLegStatus.Cancelled);
        (await _db.Bets.AsNoTracking().SingleAsync(b => b.Id == bet.Id)).Status.Should().Be(BetStatus.Cancelled);
    }

    [Fact]
    public async Task Player_period_leg_is_cancelled_when_the_player_is_not_in_the_match()
    {
        AddTimelineMatch(1, _peter).Period("P1").UserGoal(_peter);
        var match = _db.Matches.OrderByDescending(x => x.Id).First();
        var (_, legs) = SeedPendingBet(match, ("janoP1", BetType.UserPeriodGoal, _jano.Id, null, 1));

        await _betService.EvaluateMatchBetsAsync(match.Id);

        Status(legs["janoP1"]).Should().Be(BetLegStatus.Cancelled);
    }

    private BetLegStatus Status(BetLeg leg) => _db.BetLegs.AsNoTracking().Single(l => l.Id == leg.Id).Status;
}
