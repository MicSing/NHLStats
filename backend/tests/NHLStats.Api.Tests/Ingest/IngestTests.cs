using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using FluentAssertions;
using Xunit;

namespace NHLStats.Api.Tests;

public class IngestTests : ApiTestBase
{
    public IngestTests(CustomWebApplicationFactory factory) : base(factory) { }

    // ── helpers ──────────────────────────────────────────────────────────────

    private async Task<(int id, string key)> CreateApiKeyAsync(HttpClient admin, string name = "Collector PC")
    {
        var resp = await admin.PostAsJsonAsync("/api/admin/api-keys", new { name });
        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        var body = await resp.Content.ReadFromJsonAsync<JsonElement>();
        return (body.GetProperty("apiKey").GetProperty("id").GetInt32(), body.GetProperty("key").GetString()!);
    }

    private HttpClient CreateKeyClient(string key)
    {
        var client = Factory.CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", key);
        return client;
    }

    private record Setup(int SeasonId, int MatchId, int UserId, int RosterPlayerId);

    private async Task<Setup> CreateMatchSetupAsync(HttpClient admin, string seasonName)
    {
        var seasonResp = await admin.PostAsJsonAsync("/api/seasons", new { name = seasonName, startedOn = "2024-01-01T00:00:00", hostedTeamId = 1 });
        seasonResp.EnsureSuccessStatusCode();
        var seasonId = (await seasonResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var userResp = await admin.PostAsJsonAsync("/api/users", new { name = $"{seasonName} Player" });
        userResp.EnsureSuccessStatusCode();
        var userId = (await userResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
        (await admin.PostAsJsonAsync($"/api/seasons/{seasonId}/users/{userId}", new { position = "C" })).EnsureSuccessStatusCode();

        var rosterResp = await admin.PostAsJsonAsync($"/api/seasons/{seasonId}/roster", new { firstName = "Nathan", surname = "MacKinnon", position = "C", teamId = 1 });
        rosterResp.EnsureSuccessStatusCode();
        var rosterPlayerId = (await rosterResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();

        var matchResp = await admin.PostAsJsonAsync($"/api/seasons/{seasonId}/matches", new { homeTeamId = 1, awayTeamId = 2 });
        matchResp.EnsureSuccessStatusCode();
        var matchId = (await matchResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
        (await admin.PostAsync($"/api/seasons/{seasonId}/matches/{matchId}/usermatches/initialize", null)).EnsureSuccessStatusCode();

        return new Setup(seasonId, matchId, userId, rosterPlayerId);
    }

    private static async Task<JsonElement> SubmitAsync(HttpClient keyClient, int matchId, params object[] events)
    {
        var resp = await keyClient.PostAsJsonAsync($"/api/ingest/matches/{matchId}/events", new { events });
        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        return (await resp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("results");
    }

    private async Task<JsonElement> GetMatchAsync(HttpClient admin, Setup s) =>
        await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/matches/{s.MatchId}")).Content.ReadFromJsonAsync<JsonElement>();

    // ── authentication ───────────────────────────────────────────────────────

    [Fact]
    public async Task Ingest_without_key_returns_401()
    {
        var resp = await Factory.CreateClient().GetAsync("/api/ingest/whoami");
        resp.StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task Ingest_with_wrong_key_returns_401()
    {
        var resp = await CreateKeyClient("nhls_not-a-real-key").GetAsync("/api/ingest/whoami");
        resp.StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task Valid_key_is_accepted_and_revoked_key_is_rejected()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var (id, key) = await CreateApiKeyAsync(admin, "Revoke me");
        key.Should().StartWith("nhls_");

        var keyClient = CreateKeyClient(key);
        var ok = await keyClient.GetAsync("/api/ingest/whoami");
        ok.StatusCode.Should().Be(HttpStatusCode.OK);
        (await ok.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("name").GetString().Should().Be("Revoke me");

        (await admin.DeleteAsync($"/api/admin/api-keys/{id}")).StatusCode.Should().Be(HttpStatusCode.NoContent);
        (await keyClient.GetAsync("/api/ingest/whoami")).StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task Api_key_cannot_call_admin_endpoints()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var (_, key) = await CreateApiKeyAsync(admin);
        var resp = await CreateKeyClient(key).GetAsync("/api/admin/api-keys");
        resp.StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task Admin_jwt_cannot_call_ingest_endpoints()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var resp = await admin.GetAsync("/api/ingest/whoami");
        resp.StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task Key_list_never_exposes_plaintext_or_hash()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var (_, key) = await CreateApiKeyAsync(admin, "Listed");
        var raw = await (await admin.GetAsync("/api/admin/api-keys")).Content.ReadAsStringAsync();
        raw.Should().Contain("Listed");
        raw.Should().NotContain(key);
        raw.Should().NotContain("keyHash");
    }

    // ── context ──────────────────────────────────────────────────────────────

    [Fact]
    public async Task Context_returns_users_with_positions_and_hosted_roster()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Context Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);

        var resp = await keyClient.GetAsync($"/api/ingest/matches/{s.MatchId}/context");
        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        var ctx = await resp.Content.ReadFromJsonAsync<JsonElement>();
        ctx.GetProperty("hostedIsHome").GetBoolean().Should().BeTrue();
        var user = ctx.GetProperty("users").EnumerateArray().Single(u => u.GetProperty("userId").GetInt32() == s.UserId);
        user.GetProperty("position").GetString().Should().Be("C");
        ctx.GetProperty("roster").EnumerateArray().Should().Contain(r => r.GetProperty("rosterPlayerId").GetInt32() == s.RosterPlayerId);

        var open = await (await keyClient.GetAsync("/api/ingest/matches")).Content.ReadFromJsonAsync<JsonElement>();
        open.EnumerateArray().Should().Contain(m => m.GetProperty("id").GetInt32() == s.MatchId);

        (await keyClient.GetAsync("/api/ingest/matches/999999/context")).StatusCode.Should().Be(HttpStatusCode.NotFound);
    }

    // ── next match ───────────────────────────────────────────────────────────

    private static async Task<int> CreateMatchAsync(HttpClient admin, int seasonId, int homeTeamId, int awayTeamId)
    {
        var resp = await admin.PostAsJsonAsync($"/api/seasons/{seasonId}/matches", new { homeTeamId, awayTeamId });
        resp.EnsureSuccessStatusCode();
        return (await resp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
    }

    /// <summary>Open matches created by other tests share the database: exclude them so only ours count.</summary>
    private static async Task<string> OthersAsync(HttpClient keyClient, params int[] ours)
    {
        var open = await (await keyClient.GetAsync("/api/ingest/matches")).Content.ReadFromJsonAsync<JsonElement>();
        return string.Join(",", open.EnumerateArray().Select(m => m.GetProperty("id").GetInt32()).Where(id => !ours.Contains(id)));
    }

    [Fact]
    public async Task Next_match_is_the_open_match_with_the_lowest_number_and_skips_excluded_ones()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Next Match Season");
        var second = await CreateMatchAsync(admin, s.SeasonId, 1, 3);
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);
        var others = await OthersAsync(keyClient, s.MatchId, second);

        var resp = await keyClient.GetAsync($"/api/ingest/matches/next?exclude={others}");
        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        var next = await resp.Content.ReadFromJsonAsync<JsonElement>();
        next.GetProperty("id").GetInt32().Should().Be(s.MatchId);
        next.GetProperty("homeTeamShortName").GetString().Should().Be("ANA");
        next.GetProperty("awayTeamShortName").GetString().Should().Be("ARI");

        var afterFirst = await (await keyClient.GetAsync($"/api/ingest/matches/next?exclude={others},{s.MatchId}"))
            .Content.ReadFromJsonAsync<JsonElement>();
        afterFirst.GetProperty("id").GetInt32().Should().Be(second);

        (await keyClient.GetAsync($"/api/ingest/matches/next?exclude={others},{s.MatchId},{second}"))
            .StatusCode.Should().Be(HttpStatusCode.NotFound);
    }

    [Fact]
    public async Task Next_match_prefers_a_match_already_in_progress()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Next InProgress Season");
        var second = await CreateMatchAsync(admin, s.SeasonId, 1, 4);
        (await admin.PutAsJsonAsync($"/api/seasons/{s.SeasonId}/matches/{second}", new
        {
            homeTeamId = 1, awayTeamId = 4, homeScore = 0, awayScore = 0, matchDate = (string?)null,
            completionType = 4 // InProgress
        })).EnsureSuccessStatusCode();
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);
        var others = await OthersAsync(keyClient, s.MatchId, second);

        var next = await (await keyClient.GetAsync($"/api/ingest/matches/next?exclude={others}"))
            .Content.ReadFromJsonAsync<JsonElement>();
        next.GetProperty("id").GetInt32().Should().Be(second);
    }

    // ── submitting proposals ─────────────────────────────────────────────────

    [Fact]
    public async Task Proposal_does_not_change_score_or_events_until_confirmed()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Proposal Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "evt-1", eventType = "Goal", isOpponent = true, period = 1, gameClock = "12:34", confidence = "High" });
        results[0].GetProperty("proposalId").GetInt32().Should().BePositive();
        results[0].GetProperty("duplicate").GetBoolean().Should().BeFalse();

        var match = await GetMatchAsync(admin, s);
        match.GetProperty("awayScore").GetInt32().Should().Be(0);
        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events.GetArrayLength().Should().Be(0);

        var proposals = await (await admin.GetAsync($"/api/matches/{s.MatchId}/proposals?status=Proposed")).Content.ReadFromJsonAsync<JsonElement>();
        proposals.GetArrayLength().Should().Be(1);
        proposals[0].GetProperty("gameClock").GetString().Should().Be("12:34");
        proposals[0].GetProperty("apiKeyName").GetString().Should().Be("Collector PC");
    }

    [Fact]
    public async Task Resubmitting_same_client_event_id_is_idempotent()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Idempotent Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);

        var first = await SubmitAsync(keyClient, s.MatchId, new { clientEventId = "dup-1", eventType = "Penalty", isOpponent = true });
        var second = await SubmitAsync(keyClient, s.MatchId,
            new { clientEventId = "dup-1", eventType = "Penalty", isOpponent = true },
            new { clientEventId = "dup-2", eventType = "Penalty", isOpponent = true },
            new { clientEventId = "dup-2", eventType = "Penalty", isOpponent = true });

        second[0].GetProperty("duplicate").GetBoolean().Should().BeTrue();
        second[0].GetProperty("proposalId").GetInt32().Should().Be(first[0].GetProperty("proposalId").GetInt32());
        second[1].GetProperty("duplicate").GetBoolean().Should().BeFalse();
        second[2].GetProperty("duplicate").GetBoolean().Should().BeTrue();

        var proposals = await (await admin.GetAsync($"/api/matches/{s.MatchId}/proposals")).Content.ReadFromJsonAsync<JsonElement>();
        proposals.GetArrayLength().Should().Be(2);
    }

    [Fact]
    public async Task Invalid_events_are_reported_per_event_without_failing_the_batch()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Validation Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "", eventType = "Goal" },
            new { clientEventId = "bad-user", eventType = "Goal", userId = 999999, rosterPlayerId = s.RosterPlayerId },
            new { clientEventId = "bad-player", eventType = "Goal", userId = s.UserId, rosterPlayerId = 999999 },
            new { clientEventId = "point", eventType = "Point" },
            new { clientEventId = "good", eventType = "PeriodChange", eventSubtype = "P1" });

        results[0].GetProperty("error").GetString().Should().NotBeNullOrEmpty();
        results[1].GetProperty("error").GetString().Should().Contain("User");
        results[2].GetProperty("error").GetString().Should().Contain("RosterPlayer");
        results[3].GetProperty("error").GetString().Should().NotBeNullOrEmpty();
        results[4].GetProperty("error").ValueKind.Should().Be(JsonValueKind.Null);
        results[4].GetProperty("proposalId").GetInt32().Should().BePositive();
    }

    [Fact]
    public async Task Submitting_to_unknown_match_returns_404()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var (_, key) = await CreateApiKeyAsync(admin);
        var resp = await CreateKeyClient(key).PostAsJsonAsync("/api/ingest/matches/999999/events",
            new { events = new[] { new { clientEventId = "x", eventType = "Goal" } } });
        resp.StatusCode.Should().Be(HttpStatusCode.NotFound);
    }

    // ── direct write (live mode) ─────────────────────────────────────────────

    [Fact]
    public async Task Apply_batch_writes_events_right_away_as_confirmed()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Apply Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var resp = await CreateKeyClient(key).PostAsJsonAsync($"/api/ingest/matches/{s.MatchId}/events", new
        {
            apply = true,
            events = new object[]
            {
                new { clientEventId = "a1", eventType = "Goal", userId = s.UserId, rosterPlayerId = s.RosterPlayerId, period = 1, gameClock = "03:21", confidence = "High" },
                new { clientEventId = "a2", eventType = "Goal", isOpponent = true, period = 1, gameClock = "07:00" },
            }
        });
        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        var results = (await resp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("results");
        results.EnumerateArray().Should().OnlyContain(r => r.GetProperty("applied").GetBoolean());

        var match = await GetMatchAsync(admin, s);
        match.GetProperty("homeScore").GetInt32().Should().Be(1);
        match.GetProperty("awayScore").GetInt32().Should().Be(1);

        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events.EnumerateArray().Should().Contain(e => e.GetProperty("gameClock").GetString() == "03:21");

        var proposals = await (await admin.GetAsync($"/api/matches/{s.MatchId}/proposals")).Content.ReadFromJsonAsync<JsonElement>();
        proposals.EnumerateArray().Should().OnlyContain(p => p.GetProperty("status").GetString() == "Confirmed");
    }

    [Fact]
    public async Task Apply_resubmission_does_not_write_the_event_twice()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Apply Idempotent Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);
        var body = new { apply = true, events = new object[] { new { clientEventId = "once", eventType = "Goal", isOpponent = true } } };

        (await keyClient.PostAsJsonAsync($"/api/ingest/matches/{s.MatchId}/events", body)).EnsureSuccessStatusCode();
        var again = (await (await keyClient.PostAsJsonAsync($"/api/ingest/matches/{s.MatchId}/events", body))
            .Content.ReadFromJsonAsync<JsonElement>()).GetProperty("results");

        again[0].GetProperty("duplicate").GetBoolean().Should().BeTrue();
        (await GetMatchAsync(admin, s)).GetProperty("awayScore").GetInt32().Should().Be(1);
    }

    [Fact]
    public async Task Apply_that_cannot_be_written_stays_a_proposal_with_the_reason()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Apply Fail Season");
        // A season user without an entry in this match: the goal can't be credited to them.
        var userResp = await admin.PostAsJsonAsync("/api/users", new { name = "Apply Fail Late Player" });
        var lateUserId = (await userResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
        (await admin.PostAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{lateUserId}", new { position = "LW" })).EnsureSuccessStatusCode();
        var (_, key) = await CreateApiKeyAsync(admin);

        var resp = await CreateKeyClient(key).PostAsJsonAsync($"/api/ingest/matches/{s.MatchId}/events", new
        {
            apply = true,
            events = new object[] { new { clientEventId = "late", eventType = "Goal", userId = lateUserId, rosterPlayerId = s.RosterPlayerId } }
        });
        var result = (await resp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("results")[0];
        result.GetProperty("proposalId").GetInt32().Should().BePositive();
        result.GetProperty("applied").GetBoolean().Should().BeFalse();
        result.GetProperty("applyError").GetString().Should().NotBeNullOrEmpty();

        var proposals = await (await admin.GetAsync($"/api/matches/{s.MatchId}/proposals?status=Proposed")).Content.ReadFromJsonAsync<JsonElement>();
        proposals.GetArrayLength().Should().Be(1);
    }

    // ── review ───────────────────────────────────────────────────────────────

    [Fact]
    public async Task Confirming_player_goal_creates_goal_event_and_bumps_hosted_score()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Confirm Goal Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "g1", eventType = "Goal", userId = s.UserId, rosterPlayerId = s.RosterPlayerId, confidence = "Medium", period = 2, gameClock = "05:07" });
        var proposalId = results[0].GetProperty("proposalId").GetInt32();

        var confirm = await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { });
        confirm.StatusCode.Should().Be(HttpStatusCode.OK);
        var confirmed = await confirm.Content.ReadFromJsonAsync<JsonElement>();
        confirmed.GetProperty("status").GetString().Should().Be("Confirmed");
        var matchEventId = confirmed.GetProperty("matchEventId").GetInt32();

        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        var evt = events.EnumerateArray().Single(e => e.GetProperty("id").GetInt32() == matchEventId);
        evt.GetProperty("eventType").GetString().Should().Be("Goal");
        evt.GetProperty("rosterPlayerId").GetInt32().Should().Be(s.RosterPlayerId);
        evt.GetProperty("period").GetInt32().Should().Be(2);
        evt.GetProperty("gameClock").GetString().Should().Be("05:07");

        (await GetMatchAsync(admin, s)).GetProperty("homeScore").GetInt32().Should().Be(1);

        // A second confirm is refused.
        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
    }

    [Fact]
    public async Task Confirming_with_clear_user_records_unattributed_team_goal()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Clear User Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "cpu-goal", eventType = "Goal", userId = s.UserId, rosterPlayerId = s.RosterPlayerId });
        var proposalId = results[0].GetProperty("proposalId").GetInt32();

        var confirm = await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { clearUser = true });
        confirm.StatusCode.Should().Be(HttpStatusCode.OK);

        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events.GetArrayLength().Should().Be(1);
        events[0].GetProperty("userMatchGoalId").ValueKind.Should().Be(JsonValueKind.Null);
        (await GetMatchAsync(admin, s)).GetProperty("homeScore").GetInt32().Should().Be(1);
    }

    [Fact]
    public async Task Confirming_player_penalty_creates_penalty_for_user()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Confirm Penalty Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "p1", eventType = "Penalty", userId = s.UserId, rosterPlayerId = s.RosterPlayerId });
        var proposalId = results[0].GetProperty("proposalId").GetInt32();

        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { }))
            .StatusCode.Should().Be(HttpStatusCode.OK);

        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events.GetArrayLength().Should().Be(1);
        events[0].GetProperty("eventType").GetString().Should().Be("Penalty");
        events[0].GetProperty("userMatchPenaltyId").ValueKind.Should().Be(JsonValueKind.Number);
    }

    [Fact]
    public async Task Rejecting_creates_nothing_and_shows_status_to_the_client()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Reject Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);

        var results = await SubmitAsync(keyClient, s.MatchId, new { clientEventId = "r1", eventType = "Goal", isOpponent = true });
        var proposalId = results[0].GetProperty("proposalId").GetInt32();

        (await admin.PostAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/reject", null)).StatusCode.Should().Be(HttpStatusCode.OK);

        (await GetMatchAsync(admin, s)).GetProperty("awayScore").GetInt32().Should().Be(0);
        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events.GetArrayLength().Should().Be(0);

        var mine = await (await keyClient.GetAsync($"/api/ingest/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        mine[0].GetProperty("status").GetString().Should().Be("Rejected");

        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
    }

    [Fact]
    public async Task Proposal_review_requires_admin()
    {
        var resp = await Factory.CreateClient().GetAsync("/api/matches/1/proposals");
        resp.StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    // ── assists and fights (statistics only) ─────────────────────────────────

    private async Task<(int userId, int rosterPlayerId)> AddSecondPlayerAsync(HttpClient admin, Setup s, string name)
    {
        var userResp = await admin.PostAsJsonAsync("/api/users", new { name });
        var userId = (await userResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
        (await admin.PostAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{userId}", new { position = "LD" })).EnsureSuccessStatusCode();
        var rosterResp = await admin.PostAsJsonAsync($"/api/seasons/{s.SeasonId}/roster", new { firstName = "Cale", surname = "Makar", position = "D", teamId = 1 });
        var rosterPlayerId = (await rosterResp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
        (await admin.PostAsync($"/api/seasons/{s.SeasonId}/matches/{s.MatchId}/usermatches/initialize", null)).EnsureSuccessStatusCode();
        return (userId, rosterPlayerId);
    }

    private static async Task<int> CountPointsAsync(HttpClient admin, Setup s)
    {
        var ums = await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/matches/{s.MatchId}/usermatches/details")).Content.ReadFromJsonAsync<JsonElement>();
        return ums.EnumerateArray().Sum(u => u.GetProperty("points").GetArrayLength());
    }

    [Fact]
    public async Task Confirmed_goal_with_assists_records_assists_as_stats_only()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Assist Season");
        var (user2, makar) = await AddSecondPlayerAsync(admin, s, "Assist Season Defender");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId, new
        {
            clientEventId = "goal-with-assist", eventType = "Goal", userId = s.UserId, rosterPlayerId = s.RosterPlayerId,
            assists = new[] { new { userId = user2, rosterPlayerId = makar } }
        });
        var proposalId = results[0].GetProperty("proposalId").GetInt32();

        var proposals = await (await admin.GetAsync($"/api/matches/{s.MatchId}/proposals")).Content.ReadFromJsonAsync<JsonElement>();
        proposals[0].GetProperty("assists")[0].GetProperty("playerName").GetString().Should().Be("Cale Makar");

        var pointsBefore = await CountPointsAsync(admin, s);
        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { })).StatusCode.Should().Be(HttpStatusCode.OK);
        (await CountPointsAsync(admin, s)).Should().Be(pointsBefore, "assists are statistics only");

        var stats = await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/collector-stats")).Content.ReadFromJsonAsync<JsonElement>();
        var scorer = stats.EnumerateArray().Single(x => x.GetProperty("userId").GetInt32() == s.UserId);
        var assister = stats.EnumerateArray().Single(x => x.GetProperty("userId").GetInt32() == user2);
        scorer.GetProperty("goals").GetInt32().Should().Be(1);
        assister.GetProperty("assists").GetInt32().Should().Be(1);
        assister.GetProperty("points").GetInt32().Should().Be(1);

        // Deleting the goal event removes its assist too.
        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        (await admin.DeleteAsync($"/api/matches/{s.MatchId}/events/{events[0].GetProperty("id").GetInt32()}")).EnsureSuccessStatusCode();
        stats = await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/collector-stats")).Content.ReadFromJsonAsync<JsonElement>();
        stats.EnumerateArray().Single(x => x.GetProperty("userId").GetInt32() == user2).GetProperty("assists").GetInt32().Should().Be(0);
    }

    private static async Task<int> AddAiRosterPlayerAsync(HttpClient admin, Setup s)
    {
        var resp = await admin.PostAsJsonAsync($"/api/seasons/{s.SeasonId}/roster", new { firstName = "Mackenzie", surname = "Blackwood", position = "G", teamId = 1 });
        resp.EnsureSuccessStatusCode();
        return (await resp.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt32();
    }

    [Fact]
    public async Task Assist_by_computer_controlled_player_is_kept_as_ai_assist_without_points()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "AI Assist Season");
        var (user2, makar) = await AddSecondPlayerAsync(admin, s, "AI Assist Season Defender");
        var blackwood = await AddAiRosterPlayerAsync(admin, s);
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId, new
        {
            clientEventId = "goal-ai-assist", eventType = "Goal", userId = s.UserId, rosterPlayerId = s.RosterPlayerId,
            assists = new object[] { new { rosterPlayerId = blackwood }, new { userId = user2, rosterPlayerId = makar } }
        });
        results[0].GetProperty("error").ValueKind.Should().Be(JsonValueKind.Null);
        var proposalId = results[0].GetProperty("proposalId").GetInt32();

        var proposals = await (await admin.GetAsync($"/api/matches/{s.MatchId}/proposals")).Content.ReadFromJsonAsync<JsonElement>();
        var proposedAssists = proposals[0].GetProperty("assists");
        proposedAssists.GetArrayLength().Should().Be(2);
        proposedAssists[0].GetProperty("userId").ValueKind.Should().Be(JsonValueKind.Null);
        proposedAssists[0].GetProperty("isAi").GetBoolean().Should().BeTrue();
        proposedAssists[0].GetProperty("playerName").GetString().Should().Be("Mackenzie Blackwood");

        var pointsBefore = await CountPointsAsync(admin, s);
        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { })).StatusCode.Should().Be(HttpStatusCode.OK);
        (await CountPointsAsync(admin, s)).Should().Be(pointsBefore, "AI assists are statistics only");

        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events[0].GetProperty("isAi").GetBoolean().Should().BeFalse();
        var assists = events[0].GetProperty("assists");
        assists.GetArrayLength().Should().Be(2);
        assists[0].GetProperty("playerName").GetString().Should().Be("Mackenzie Blackwood");
        assists[0].GetProperty("isAi").GetBoolean().Should().BeTrue();
        assists[0].GetProperty("userName").ValueKind.Should().Be(JsonValueKind.Null);
        assists[1].GetProperty("playerName").GetString().Should().Be("Cale Makar");
        assists[1].GetProperty("isAi").GetBoolean().Should().BeFalse();
        assists[1].GetProperty("userName").GetString().Should().Be("AI Assist Season Defender");

        // No user is credited with the AI assist.
        var stats = await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/collector-stats")).Content.ReadFromJsonAsync<JsonElement>();
        stats.EnumerateArray().Sum(x => x.GetProperty("assists").GetInt32()).Should().Be(1);
    }

    [Fact]
    public async Task Goal_by_computer_controlled_player_is_an_ai_goal_named_after_the_player()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "AI Goal Season");
        var blackwood = await AddAiRosterPlayerAsync(admin, s);
        var (_, key) = await CreateApiKeyAsync(admin);

        var pointsBefore = await CountPointsAsync(admin, s);
        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId, new
        {
            clientEventId = "ai-goal", eventType = "Goal", rosterPlayerId = blackwood,
            assists = new[] { new { rosterPlayerId = s.RosterPlayerId } }
        });
        var proposalId = results[0].GetProperty("proposalId").GetInt32();
        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{proposalId}/confirm", new { })).StatusCode.Should().Be(HttpStatusCode.OK);

        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events.GetArrayLength().Should().Be(1);
        events[0].GetProperty("userMatchGoalId").ValueKind.Should().Be(JsonValueKind.Null);
        events[0].GetProperty("isAi").GetBoolean().Should().BeTrue();
        events[0].GetProperty("rosterPlayerId").GetInt32().Should().Be(blackwood);
        events[0].GetProperty("playerName").GetString().Should().Be("Mackenzie Blackwood");
        events[0].GetProperty("assists")[0].GetProperty("isAi").GetBoolean().Should().BeTrue();
        (await GetMatchAsync(admin, s)).GetProperty("homeScore").GetInt32().Should().Be(1);
        (await CountPointsAsync(admin, s)).Should().Be(pointsBefore, "AI goals give no points");

        var stats = await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/collector-stats")).Content.ReadFromJsonAsync<JsonElement>();
        stats.EnumerateArray().Sum(x => x.GetProperty("goals").GetInt32()).Should().Be(0);

        // Deleting the goal takes its AI assist and scorer with it.
        (await admin.DeleteAsync($"/api/matches/{s.MatchId}/events/{events[0].GetProperty("id").GetInt32()}")).EnsureSuccessStatusCode();
        (await GetMatchAsync(admin, s)).GetProperty("homeScore").GetInt32().Should().Be(0);
    }

    [Fact]
    public async Task Team_goal_entered_without_a_player_is_an_ai_goal_and_opponent_goal_is_not()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "AI Team Goal Season");
        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/events", new { eventType = "Goal", isOpponent = false })).EnsureSuccessStatusCode();
        (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/events", new { eventType = "Goal", isOpponent = true })).EnsureSuccessStatusCode();

        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events[0].GetProperty("isAi").GetBoolean().Should().BeTrue();
        events[0].GetProperty("assists").GetArrayLength().Should().Be(0);
        events[1].GetProperty("isAi").GetBoolean().Should().BeFalse();
    }

    [Fact]
    public async Task Ai_assist_must_be_a_roster_player_of_the_season()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "AI Assist Validation Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "bad-ai", eventType = "Goal", assists = new[] { new { rosterPlayerId = 999999 } } });
        results[0].GetProperty("error").GetString().Should().Contain("999999");
    }

    [Fact]
    public async Task Assists_on_opponent_goal_or_more_than_two_are_refused()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Assist Validation Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var a = new { userId = s.UserId, rosterPlayerId = s.RosterPlayerId };

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "opp", eventType = "Goal", isOpponent = true, assists = new[] { a } },
            new { clientEventId = "three", eventType = "Goal", assists = new[] { a, a, a } });
        results[0].GetProperty("error").GetString().Should().Contain("our goals");
        results[1].GetProperty("error").GetString().Should().Contain("2 assists");
    }

    [Fact]
    public async Task Confirmed_fight_is_counted_by_outcome_as_fight_event_without_points()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Fight Season");
        var (_, key) = await CreateApiKeyAsync(admin);

        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "fight-1", eventType = "Fight", userId = s.UserId, rosterPlayerId = s.RosterPlayerId, fightOutcome = "Won" },
            new { clientEventId = "fight-2", eventType = "Fight", userId = s.UserId, fightOutcome = "Lost" },
            new { clientEventId = "fight-bad", eventType = "Fight", userId = s.UserId });
        results[2].GetProperty("error").GetString().Should().Contain("outcome");

        var pointsBefore = await CountPointsAsync(admin, s);
        foreach (var r in results.EnumerateArray().Take(2))
            (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{r.GetProperty("proposalId").GetInt32()}/confirm", new { }))
                .StatusCode.Should().Be(HttpStatusCode.OK);

        (await CountPointsAsync(admin, s)).Should().Be(pointsBefore);
        // Each confirmed fight is a match event with its outcome; the score stays.
        var events = (await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>())
            .EnumerateArray().ToList();
        events.Select(e => e.GetProperty("eventType").GetString()).Should().Equal("Fight", "Fight");
        events.Select(e => e.GetProperty("fightOutcome").GetString()).Should().Equal("Won", "Lost");
        events.Should().OnlyContain(e => e.GetProperty("userMatchFightId").ValueKind == JsonValueKind.Number);
        (await GetMatchAsync(admin, s)).GetProperty("homeScore").GetInt32().Should().Be(0);

        var stats = await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/collector-stats")).Content.ReadFromJsonAsync<JsonElement>();
        var me = stats.EnumerateArray().Single(x => x.GetProperty("userId").GetInt32() == s.UserId);
        me.GetProperty("fightsWon").GetInt32().Should().Be(1);
        me.GetProperty("fightsLost").GetInt32().Should().Be(1);
        me.TryGetProperty("fightsDraw", out _).Should().BeFalse("fights have no draw");
    }

    [Fact]
    public async Task Admin_can_correct_fight_outcome_on_confirm()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Fight Fix Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "f", eventType = "Fight", userId = s.UserId, fightOutcome = "Won" });

        var confirm = await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{results[0].GetProperty("proposalId").GetInt32()}/confirm",
            new { fightOutcome = "Lost" });
        confirm.StatusCode.Should().Be(HttpStatusCode.OK);
        (await confirm.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("fightOutcome").GetString().Should().Be("Lost");
    }

    [Fact]
    public async Task A_fight_cannot_end_in_a_draw()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Fight No Draw Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);

        var submitDraw = await keyClient.PostAsJsonAsync($"/api/ingest/matches/{s.MatchId}/events",
            new { events = new[] { new { clientEventId = "d", eventType = "Fight", userId = s.UserId, fightOutcome = "Draw" } } });
        submitDraw.StatusCode.Should().Be(HttpStatusCode.BadRequest);

        var results = await SubmitAsync(keyClient, s.MatchId,
            new { clientEventId = "f", eventType = "Fight", userId = s.UserId, fightOutcome = "Won" });
        var confirmDraw = await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{results[0].GetProperty("proposalId").GetInt32()}/confirm",
            new { fightOutcome = "Draw" });
        confirmDraw.StatusCode.Should().Be(HttpStatusCode.BadRequest);

        var userMatchId = (await admin.GetFromJsonAsync<JsonElement>($"/api/seasons/{s.SeasonId}/matches/{s.MatchId}/usermatches/details"))
            .EnumerateArray().Select(d => d.GetProperty("userMatch"))
            .Single(um => um.GetProperty("userId").GetInt32() == s.UserId).GetProperty("id").GetInt32();
        var manualDraw = await admin.PostAsJsonAsync($"/api/usermatches/{userMatchId}/fights", new { rosterPlayerId = s.RosterPlayerId, outcome = "Draw" });
        manualDraw.StatusCode.Should().Be(HttpStatusCode.BadRequest);
    }

    [Fact]
    public async Task Confirming_shootout_match_end_awards_the_extra_goal_to_the_shootout_winner()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Shootout End Season");
        var (_, key) = await CreateApiKeyAsync(admin);
        var results = await SubmitAsync(CreateKeyClient(key), s.MatchId,
            new { clientEventId = "so1", eventType = "ShootoutGoal", userId = s.UserId, rosterPlayerId = s.RosterPlayerId },
            new { clientEventId = "end", eventType = "MatchEnd", eventSubtype = "SO" });

        foreach (var r in results.EnumerateArray())
            (await admin.PostAsJsonAsync($"/api/matches/{s.MatchId}/proposals/{r.GetProperty("proposalId").GetInt32()}/confirm", new { }))
                .StatusCode.Should().Be(HttpStatusCode.OK);

        var match = await GetMatchAsync(admin, s);
        match.GetProperty("homeScore").GetInt32().Should().Be(1); // hosted team is home and won the shootout
        match.GetProperty("awayScore").GetInt32().Should().Be(0);
        var events = await (await admin.GetAsync($"/api/matches/{s.MatchId}/events")).Content.ReadFromJsonAsync<JsonElement>();
        events.EnumerateArray().Count(e => e.GetProperty("eventType").GetString() == "MatchEnd").Should().Be(1);
    }

    // ── position colours ─────────────────────────────────────────────────────

    [Fact]
    public async Task Position_colours_are_defaults_that_can_be_changed()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var all = await (await admin.GetAsync("/api/admin/position-colors")).Content.ReadFromJsonAsync<JsonElement>();
        all.GetArrayLength().Should().Be(5);
        all.EnumerateArray().Single(c => c.GetProperty("position").GetString() == "RW").GetProperty("color").GetString().Should().Be("red");

        var put = await admin.PutAsJsonAsync("/api/admin/position-colors",
            new { colors = new Dictionary<string, string?> { ["RW"] = "#FFCC00" } });
        put.StatusCode.Should().Be(HttpStatusCode.OK);
        all = await put.Content.ReadFromJsonAsync<JsonElement>();
        all.EnumerateArray().Single(c => c.GetProperty("position").GetString() == "RW").GetProperty("color").GetString().Should().Be("#ffcc00");
        (await admin.PutAsJsonAsync("/api/admin/position-colors", new { colors = new Dictionary<string, string?> { ["RW"] = "red" } }))
            .StatusCode.Should().Be(HttpStatusCode.OK);
    }

    [Fact]
    public async Task Season_user_colour_follows_the_position_unless_set_and_reaches_the_collector()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Colour Season"); // user is C → yellow by default
        var (_, key) = await CreateApiKeyAsync(admin);
        var keyClient = CreateKeyClient(key);

        async Task<string?> SeasonColor()
        {
            var users = await (await admin.GetAsync($"/api/seasons/{s.SeasonId}/users")).Content.ReadFromJsonAsync<JsonElement>();
            var c = users.EnumerateArray().Single(u => u.GetProperty("id").GetInt32() == s.UserId).GetProperty("color");
            return c.ValueKind == JsonValueKind.Null ? null : c.GetString();
        }
        async Task<string?> ContextColor()
        {
            var ctx = await (await keyClient.GetAsync($"/api/ingest/matches/{s.MatchId}/context")).Content.ReadFromJsonAsync<JsonElement>();
            var c = ctx.GetProperty("users").EnumerateArray().Single(u => u.GetProperty("userId").GetInt32() == s.UserId).GetProperty("color");
            return c.ValueKind == JsonValueKind.Null ? null : c.GetString();
        }

        (await SeasonColor()).Should().Be("yellow");
        (await ContextColor()).Should().Be("yellow");

        // a new position brings its colour
        (await admin.PutAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{s.UserId}/position", new { position = "LD" })).EnsureSuccessStatusCode();
        (await SeasonColor()).Should().Be("green");

        // a colour set by hand stays when the position changes
        (await admin.PutAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{s.UserId}/color", new { color = "Pink" }))
            .StatusCode.Should().Be(HttpStatusCode.OK);
        (await admin.PutAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{s.UserId}/position", new { position = "RD" })).EnsureSuccessStatusCode();
        (await SeasonColor()).Should().Be("pink");
        (await ContextColor()).Should().Be("pink");

        // clearing goes back to the position's colour
        (await admin.PutAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{s.UserId}/color", new { color = (string?)null }))
            .StatusCode.Should().Be(HttpStatusCode.OK);
        (await SeasonColor()).Should().Be("cyan");

        (await admin.PutAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{s.UserId}/color", new { color = "plaid" }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
    }

    [Fact]
    public async Task Match_colour_overrides_the_season_colour_for_that_match_only()
    {
        var admin = await CreateAuthenticatedClientAsync();
        var s = await CreateMatchSetupAsync(admin, "Match Colour Season"); // C → yellow
        var (_, key) = await CreateApiKeyAsync(admin);

        async Task<JsonElement> Colors() =>
            (await (await admin.GetAsync($"/api/matches/{s.MatchId}/colors")).Content.ReadFromJsonAsync<JsonElement>())
                .EnumerateArray().Single(u => u.GetProperty("userId").GetInt32() == s.UserId);

        var c = await Colors();
        c.GetProperty("color").GetString().Should().Be("yellow");
        c.GetProperty("source").GetString().Should().Be("position");
        c.GetProperty("seasonColor").GetString().Should().Be("yellow");

        (await admin.PutAsJsonAsync($"/api/seasons/{s.SeasonId}/users/{s.UserId}/color", new { color = "blue" })).EnsureSuccessStatusCode();
        (await Colors()).GetProperty("source").GetString().Should().Be("season");

        var put = await admin.PutAsJsonAsync($"/api/matches/{s.MatchId}/users/{s.UserId}/color", new { color = "red" });
        put.StatusCode.Should().Be(HttpStatusCode.OK);
        c = await Colors();
        c.GetProperty("color").GetString().Should().Be("red");
        c.GetProperty("source").GetString().Should().Be("match");
        c.GetProperty("seasonColor").GetString().Should().Be("blue");

        var ctx = await (await CreateKeyClient(key).GetAsync($"/api/ingest/matches/{s.MatchId}/context")).Content.ReadFromJsonAsync<JsonElement>();
        ctx.GetProperty("users").EnumerateArray().Single(u => u.GetProperty("userId").GetInt32() == s.UserId)
            .GetProperty("color").GetString().Should().Be("red");

        // back to the season colour
        (await admin.PutAsJsonAsync($"/api/matches/{s.MatchId}/users/{s.UserId}/color", new { color = (string?)null })).EnsureSuccessStatusCode();
        (await Colors()).GetProperty("color").GetString().Should().Be("blue");

        (await admin.PutAsJsonAsync($"/api/matches/{s.MatchId}/users/{s.UserId}/color", new { color = "plaid" }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
        (await admin.PutAsJsonAsync($"/api/matches/{s.MatchId}/users/999999/color", new { color = "red" }))
            .StatusCode.Should().Be(HttpStatusCode.NotFound);
    }

    [Fact]
    public async Task Position_colours_reject_unknown_colours_and_positions_and_need_admin()
    {
        var admin = await CreateAuthenticatedClientAsync();
        (await admin.PutAsJsonAsync("/api/admin/position-colors", new { colors = new Dictionary<string, string?> { ["C"] = "plaid" } }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
        (await admin.PutAsJsonAsync("/api/admin/position-colors", new { colors = new Dictionary<string, string?> { ["G"] = "red" } }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
        (await Factory.CreateClient().GetAsync("/api/admin/position-colors")).StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }
}
