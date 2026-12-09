using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using FluentAssertions;

namespace NHLStats.Api.Tests;

/// <summary>
/// Own class (own database): the payout made here would shrink the max win cap for every other
/// test sharing the admin user.
/// </summary>
public class BettingLimitsApiTests : ApiTestBase
{
    public BettingLimitsApiTests(CustomWebApplicationFactory factory) : base(factory) { }

    [Fact]
    public async Task Betting_is_blocked_once_nothing_is_left_to_collect()
    {
        var client = await CreateAuthenticatedClientAsync();
        var seasonResp = await client.PostAsJsonAsync("/api/seasons", new
        {
            name = "Limits Season",
            startedOn = "2024-01-01T00:00:00",
            hostedTeamId = 1
        });
        seasonResp.EnsureSuccessStatusCode();
        var seasonId = (await seasonResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
        var matchId = await CreateFutureMatchAsync(client, seasonId);
        await SeedHostedTeamHistoryAsync(client, seasonId);
        var userId = await SeedBettingBalanceAsync(client, seasonId);

        var before = await GetBalanceAsync(client);
        before.availableBalance.Should().BeGreaterThan(0);
        before.maxWinCap.Should().BeGreaterThan(0);

        // Something left to win → a small ticket goes through.
        (await PlaceAsync(client, matchId)).StatusCode.Should().Be(HttpStatusCode.Created);
        var afterBet = await GetBalanceAsync(client);
        afterBet.maxWinCap.Should().BeLessThan(before.maxWinCap, "a pending ticket reserves its potential return");

        // Pay one euro more than is left to collect → "to collect" goes negative, as in the reported case.
        var payoutResp = await client.PostAsJsonAsync($"/api/seasons/{seasonId}/payouts", new
        {
            userId,
            amount = afterBet.maxWinCap + 1m,
            paidOn = "2024-03-01T00:00:00"
        });
        payoutResp.EnsureSuccessStatusCode();

        var blocked = await GetBalanceAsync(client);
        blocked.availableBalance.Should().BeGreaterThan(0);
        blocked.maxWinCap.Should().Be(0m, "−1 € to collect, but the cap never goes below 0");

        var resp = await PlaceAsync(client, matchId);
        resp.StatusCode.Should().Be(HttpStatusCode.BadRequest);
        var body = await resp.Content.ReadFromJsonAsync<JsonElement>();
        body.GetProperty("error").GetString().Should().Contain("Nothing left to win");
    }

    private static async Task<HttpResponseMessage> PlaceAsync(HttpClient client, int matchId) =>
        await client.PostAsJsonAsync("/api/betting/bets", new
        {
            stake = 0.1,
            legs = new[] { new { matchId, betType = "TeamWin", teamId = 1 } }
        });

    private static async Task<(decimal availableBalance, decimal maxWinCap)> GetBalanceAsync(HttpClient client)
    {
        var resp = await client.GetAsync("/api/betting/balance");
        resp.EnsureSuccessStatusCode();
        var body = await resp.Content.ReadFromJsonAsync<JsonElement>();
        return (body.GetProperty("availableBalance").GetDecimal(), body.GetProperty("maxWinCap").GetDecimal());
    }

    private static async Task<int> CreateFutureMatchAsync(HttpClient client, int seasonId)
    {
        var createResp = await client.PostAsJsonAsync($"/api/seasons/{seasonId}/matches", new { homeTeamId = 1, awayTeamId = 2 });
        createResp.EnsureSuccessStatusCode();
        var matchId = (await createResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var updateResp = await client.PutAsJsonAsync($"/api/seasons/{seasonId}/matches/{matchId}", new
        {
            homeTeamId = 1,
            awayTeamId = 2,
            homeScore = 0,
            awayScore = 0,
            matchDate = DateTime.UtcNow.AddDays(1).ToString("O"),
            completionType = 0
        });
        updateResp.EnsureSuccessStatusCode();
        return matchId;
    }
}
