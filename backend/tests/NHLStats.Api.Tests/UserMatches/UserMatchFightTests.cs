using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using FluentAssertions;

namespace NHLStats.Api.Tests;

/// <summary>Fights recorded in a match: a player, a user and the outcome, written as a match event.</summary>
public class UserMatchFightTests : ApiTestBase
{
    public UserMatchFightTests(CustomWebApplicationFactory factory) : base(factory) { }

    private record Setup(HttpClient Client, int SeasonId, int MatchId, int UserMatchId, int RosterPlayerId);

    private async Task<Setup> SetupAsync(string name)
    {
        var client = await CreateAuthenticatedClientAsync();

        var seasonResp = await client.PostAsJsonAsync("/api/seasons", new { name, startedOn = "2024-01-01T00:00:00" });
        seasonResp.EnsureSuccessStatusCode();
        var seasonId = (await seasonResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var userResp = await client.PostAsJsonAsync("/api/users", new { name = $"{name} User" });
        userResp.EnsureSuccessStatusCode();
        var userId = (await userResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
        (await client.PostAsync($"/api/seasons/{seasonId}/users/{userId}", null)).EnsureSuccessStatusCode();

        var matchResp = await client.PostAsJsonAsync($"/api/seasons/{seasonId}/matches", new { homeTeamId = 1, awayTeamId = 2 });
        matchResp.EnsureSuccessStatusCode();
        var matchId = (await matchResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var playerResp = await client.PostAsJsonAsync($"/api/seasons/{seasonId}/roster",
            new { firstName = "Tom", surname = $"Wilson {name}", position = "RW", teamId = 1 });
        playerResp.EnsureSuccessStatusCode();
        var rosterPlayerId = (await playerResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var umResp = await client.PostAsJsonAsync($"/api/seasons/{seasonId}/matches/{matchId}/usermatches", new { userId });
        umResp.EnsureSuccessStatusCode();
        var umId = (await umResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        return new Setup(client, seasonId, matchId, umId, rosterPlayerId);
    }

    private static async Task<List<JsonElement>> GetEventsAsync(HttpClient client, int matchId) =>
        (await client.GetFromJsonAsync<JsonElement>($"/api/matches/{matchId}/events")).EnumerateArray().ToList();

    [Fact]
    public async Task AddFight_won_returns_201_and_writes_a_fight_event_with_player_user_and_outcome()
    {
        var s = await SetupAsync("Fight Won");

        var resp = await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Won" });

        resp.StatusCode.Should().Be(HttpStatusCode.Created);
        var body = await resp.Content.ReadFromJsonAsync<JsonElement>();
        body.GetProperty("rosterPlayerId").GetInt32().Should().Be(s.RosterPlayerId);
        body.GetProperty("outcome").GetString().Should().Be("Won");
        body.GetProperty("playerSurname").GetString().Should().Be("Wilson Fight Won");

        var evt = (await GetEventsAsync(s.Client, s.MatchId)).Single();
        evt.GetProperty("eventType").GetString().Should().Be("Fight");
        evt.GetProperty("isOpponent").GetBoolean().Should().BeFalse();
        evt.GetProperty("fightOutcome").GetString().Should().Be("Won");
        evt.GetProperty("userMatchFightId").GetInt32().Should().Be(body.GetProperty("id").GetInt32());
        evt.GetProperty("rosterPlayerId").GetInt32().Should().Be(s.RosterPlayerId);
        evt.GetProperty("playerName").GetString().Should().Be("Tom Wilson Fight Won");
        evt.GetProperty("userMatchId").GetInt32().Should().Be(s.UserMatchId);
        evt.GetProperty("userName").GetString().Should().Be("Fight Won User");
    }

    [Fact]
    public async Task AddFight_does_not_change_the_score()
    {
        var s = await SetupAsync("Fight Score");

        (await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Lost" })).EnsureSuccessStatusCode();

        var match = await s.Client.GetFromJsonAsync<JsonElement>($"/api/seasons/{s.SeasonId}/matches/{s.MatchId}");
        match.GetProperty("homeScore").GetInt32().Should().Be(0);
        match.GetProperty("awayScore").GetInt32().Should().Be(0);
    }

    [Fact]
    public async Task GetFights_and_details_return_the_users_fights()
    {
        var s = await SetupAsync("Fight List");
        (await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Won" })).EnsureSuccessStatusCode();
        (await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Lost" })).EnsureSuccessStatusCode();

        var fights = (await s.Client.GetFromJsonAsync<JsonElement>($"/api/usermatches/{s.UserMatchId}/fights"))
            .EnumerateArray().Select(f => f.GetProperty("outcome").GetString()).ToList();
        fights.Should().Equal("Won", "Lost");

        var details = (await s.Client.GetFromJsonAsync<JsonElement>(
            $"/api/seasons/{s.SeasonId}/matches/{s.MatchId}/usermatches/details")).EnumerateArray().Single();
        details.GetProperty("fights").GetArrayLength().Should().Be(2);
    }

    [Fact]
    public async Task AddFight_with_player_from_another_season_returns_400()
    {
        var s = await SetupAsync("Fight Wrong Season");
        var other = await SetupAsync("Fight Other Season");

        var resp = await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = other.RosterPlayerId, outcome = "Won" });

        resp.StatusCode.Should().Be(HttpStatusCode.BadRequest);
    }

    [Fact]
    public async Task AddFight_for_unknown_usermatch_returns_400()
    {
        var s = await SetupAsync("Fight Unknown UM");

        var resp = await s.Client.PostAsJsonAsync("/api/usermatches/999999/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Won" });

        resp.StatusCode.Should().Be(HttpStatusCode.BadRequest);
    }

    [Fact]
    public async Task AddFight_unauthenticated_returns_401()
    {
        var resp = await Factory.CreateClient().PostAsJsonAsync("/api/usermatches/1/fights",
            new { rosterPlayerId = 1, outcome = "Won" });

        resp.StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task DeleteFight_removes_the_fight_and_its_event()
    {
        var s = await SetupAsync("Fight Delete");
        var add = await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Won" });
        var fightId = (await add.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var resp = await s.Client.DeleteAsync($"/api/usermatches/{s.UserMatchId}/fights/{fightId}");

        resp.StatusCode.Should().Be(HttpStatusCode.NoContent);
        (await GetEventsAsync(s.Client, s.MatchId)).Should().BeEmpty();
        (await s.Client.GetFromJsonAsync<JsonElement>($"/api/usermatches/{s.UserMatchId}/fights"))
            .GetArrayLength().Should().Be(0);
    }

    [Fact]
    public async Task DeleteFight_of_another_usermatch_returns_404()
    {
        var s = await SetupAsync("Fight Delete Wrong UM");
        var add = await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Won" });
        var fightId = (await add.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var resp = await s.Client.DeleteAsync($"/api/usermatches/999999/fights/{fightId}");

        resp.StatusCode.Should().Be(HttpStatusCode.NotFound);
    }

    [Fact]
    public async Task Deleting_the_fight_event_removes_the_fight()
    {
        var s = await SetupAsync("Fight Event Delete");
        (await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Lost" })).EnsureSuccessStatusCode();
        var eventId = (await GetEventsAsync(s.Client, s.MatchId)).Single().GetProperty("id").GetInt32();

        var resp = await s.Client.DeleteAsync($"/api/matches/{s.MatchId}/events/{eventId}");

        resp.IsSuccessStatusCode.Should().BeTrue();
        (await s.Client.GetFromJsonAsync<JsonElement>($"/api/usermatches/{s.UserMatchId}/fights"))
            .GetArrayLength().Should().Be(0);
    }

    [Fact]
    public async Task Deleting_the_usermatch_removes_its_fight_events()
    {
        var s = await SetupAsync("Fight UM Delete");
        (await s.Client.PostAsJsonAsync($"/api/usermatches/{s.UserMatchId}/fights",
            new { rosterPlayerId = s.RosterPlayerId, outcome = "Won" })).EnsureSuccessStatusCode();

        var resp = await s.Client.DeleteAsync($"/api/usermatches/{s.UserMatchId}");

        resp.StatusCode.Should().Be(HttpStatusCode.NoContent);
        (await GetEventsAsync(s.Client, s.MatchId)).Should().BeEmpty();
    }
}
