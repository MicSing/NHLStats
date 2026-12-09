using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using FluentAssertions;

namespace NHLStats.Api.Tests;

/// <summary>
/// Own class (own database) so the total "to collect" only covers the users created here.
/// </summary>
public class FinancialStatsCreditTests : ApiTestBase
{
    public FinancialStatsCreditTests(CustomWebApplicationFactory factory) : base(factory) { }

    [Fact]
    public async Task Total_to_collect_counts_a_user_in_credit_as_zero()
    {
        var client = await CreateAuthenticatedClientAsync();
        var seasonResp = await client.PostAsJsonAsync("/api/seasons", new
        {
            name = "Credit Season",
            startedOn = "2024-01-01T00:00:00",
            hostedTeamId = 1
        });
        seasonResp.EnsureSuccessStatusCode();
        var seasonId = (await seasonResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        // Aggregated minus points are 0.50 € each.
        var inCredit = await CreateUserWithDuesAsync(client, seasonId, "In Credit", totalMinus: 20); // 10.00 € dues
        var owing = await CreateUserWithDuesAsync(client, seasonId, "Owing", totalMinus: 25);        // 12.50 € dues

        // Overpay by 1 € → −1.00 € to collect, i.e. 1 € credit.
        var payoutResp = await client.PostAsJsonAsync($"/api/seasons/{seasonId}/payouts", new
        {
            userId = inCredit,
            amount = 11.00m,
            paidOn = "2024-03-01T00:00:00"
        });
        payoutResp.EnsureSuccessStatusCode();

        var resp = await client.GetAsync("/api/stats/financial-stats");
        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        var body = await resp.Content.ReadFromJsonAsync<JsonElement>();

        var users = body.GetProperty("financesByUser").EnumerateArray()
            .ToDictionary(u => u.GetProperty("userId").GetInt32(), u => u.GetProperty("canBeCollected").GetDecimal());
        users[inCredit].Should().Be(-1.00m, "the user's own row still shows the credit");
        users[owing].Should().Be(12.50m);

        body.GetProperty("canBeCollected").GetDecimal().Should().Be(12.50m, "credit is not money to collect from others");
    }

    private static async Task<int> CreateUserWithDuesAsync(HttpClient client, int seasonId, string name, int totalMinus)
    {
        var userResp = await client.PostAsJsonAsync("/api/users", new { name });
        userResp.EnsureSuccessStatusCode();
        var userId = (await userResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        (await client.PostAsync($"/api/seasons/{seasonId}/users/{userId}", null)).EnsureSuccessStatusCode();

        var aggResp = await client.PostAsJsonAsync($"/api/users/{userId}/seasons/{seasonId}/aggregated-data", new
        {
            userId,
            seasonId,
            totalPlus = 0,
            totalMinus,
            matchesPlayed = 1
        });
        aggResp.EnsureSuccessStatusCode();
        return userId;
    }
}
